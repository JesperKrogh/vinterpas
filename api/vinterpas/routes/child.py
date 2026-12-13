"""Child pairing (/api/child/pair) and later the picture code. Owner: core-api.

A child never logs in with e-mail: a guardian shows a 6-digit code (or QR) and the child enters it
on their own device, which then holds a ``vp_device`` cookie bound to that one child (spec 2.3).
The picture code for shared devices (spec 2.3 point 2) is not built yet.
"""

from __future__ import annotations

import logging
import re

from flask import Blueprint, jsonify

from vinterpas import auth, clock, db, i18n
from vinterpas.errors import ApiError
from vinterpas.routes import _util as u
from vinterpas.routes._util import json_body
from vinterpas.routes.me import request_locale

log = logging.getLogger(__name__)
bp = Blueprint("child", __name__)

PAIR_LIMIT = 5  # wrong codes per IP ...
PAIR_WINDOW_S = 15 * 60  # ... per 15 minutes (spec 11.5)
# Guessing across many IPs is capped too (10^6 codes, a handful open at a time), but a handful of
# IPs must not be able to switch pairing off for every family. Above the soft cap only an IP with
# no wrong code in the window may try (a family typing its code right still gets in); the hard cap
# is a backstop against a large botnet and blocks everyone. Both are logged for the operator.
PAIR_GLOBAL_SOFT = 100
PAIR_GLOBAL_HARD = 2000
_CODE = re.compile(r"^\d{6}$")


def _check_global_limit(ip_key: str) -> None:
    """429 when wrong codes from everywhere pile up (see PAIR_GLOBAL_SOFT / PAIR_GLOBAL_HARD)."""
    total = auth.attempts("pair:all", PAIR_WINDOW_S)
    if total < PAIR_GLOBAL_SOFT:
        return
    if total >= PAIR_GLOBAL_HARD or auth.attempts(ip_key, PAIR_WINDOW_S) > 0:
        log.warning("pairing under pressure: %d wrong codes in %d s", total, PAIR_WINDOW_S)
        raise ApiError(429, "rate_limited", headers={"Retry-After": str(PAIR_WINDOW_S)})


@bp.post("/api/child/pair")
def pair_device():
    """Exchange a pairing code for a long-lived device cookie.

    Wrong, expired or already used codes all give the same answer, and every failure counts
    against the caller's IP (5 per 15 minutes) and against a global count, so the 6 digits cannot
    be brute-forced: under pressure each IP gets a single try per window. The code is consumed in
    the same transaction that creates the device, so it can only be used once even when two
    devices race."""
    p = auth.current()
    if p.kind not in ("anon", "child"):
        raise ApiError(409, "logout_first")
    body = json_body()
    ip_key = f"pair:{auth.client_ip()}"
    auth.check_rate_limit(ip_key, PAIR_LIMIT, PAIR_WINDOW_S)
    _check_global_limit(ip_key)
    code = str(body.get("code", "")).replace(" ", "")
    label_raw = body.get("label")
    if label_raw is not None and not isinstance(label_raw, str):
        raise ApiError(400, "bad_request")

    def reject() -> ApiError:
        auth.record_attempt(ip_key)
        auth.record_attempt("pair:all")
        return ApiError(400, "invalid_code")

    if not _CODE.match(code):
        raise reject()
    with db.conn() as c:
        row = db.one(
            c,
            "UPDATE pairing_code SET used_at = %s WHERE code_hash = %s AND used_at IS NULL AND expires_at > %s "
            "RETURNING id, participant_id, created_by",
            (clock.wall_now(), auth.hash_token(code), clock.wall_now()),
        )
        part = (
            db.one(
                c,
                "SELECT id, nickname, avatar_key FROM participant WHERE id = %s AND account_type = 'child' "
                "AND status <> 'left'",
                (row["participant_id"],),
            )
            if row
            else None
        )
        if part is None:
            raise reject()
        if p.kind == "child":  # re-pairing a device that already belongs to a child: retire the old pairing
            db.execute(c, "UPDATE child_device SET revoked_at = %s WHERE id = %s", (clock.wall_now(), p.device_id))
        label = " ".join((label_raw or "").split())[:40] or i18n.t(
            request_locale(None, p), "child.default_device_label"
        )
        auth.create_child_device(c, participant_id=str(part["id"]), label=label, created_by=row["created_by"])
    return jsonify({"participant": u.public_participant({**part, "kind": "sailor"})})
