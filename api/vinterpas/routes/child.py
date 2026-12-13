"""Child pairing (/api/child/pair) and later the picture code. Owner: core-api.

A child never logs in with e-mail: a guardian shows a 6-digit code (or QR) and the child enters it
on their own device, which then holds a ``vp_device`` cookie bound to that one child (spec 2.3).
The picture code for shared devices (spec 2.3 point 2) is not built yet.
"""

from __future__ import annotations

import ipaddress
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
# Addresses are also grouped per network (IPv4 /24, IPv6 /64): one IPv6 host owns a whole /64, so
# counting single addresses would hand an attacker billions of fresh "IPs".
PAIR_NET_LIMIT = 20
PAIR_GLOBAL_SOFT = 100
# Hard backstop. 300 wrong codes per 15 min, with codes living 10 min and only a few open at once,
# keeps the chance of hitting any open code around 0.1 % per window.
PAIR_GLOBAL_HARD = 300
_CODE = re.compile(r"^\d{6}$")
_TOKEN = re.compile(r"^[A-Za-z0-9_-]{20,64}$")
PAIR_QR_LIMIT = 20  # wrong QR tokens per IP per window: only against junk traffic


def network_of(ip: str) -> str:
    """The rate-limit network of an address: IPv4 /24, IPv6 /64 (an IPv4-mapped IPv6 counts as IPv4)."""
    try:
        addr = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if isinstance(addr, ipaddress.IPv6Address) and addr.ipv4_mapped:
        addr = addr.ipv4_mapped
    prefix = 24 if addr.version == 4 else 64
    return str(ipaddress.ip_network(f"{addr}/{prefix}", strict=False))


def _check_global_limit(net_key: str) -> None:
    """429 when wrong codes from everywhere pile up (see PAIR_GLOBAL_SOFT / PAIR_GLOBAL_HARD).
    Above the soft cap only a network without any wrong code in the window may still try."""
    total = auth.attempts("pair:all", PAIR_WINDOW_S)
    if total < PAIR_GLOBAL_SOFT:
        return
    if total >= PAIR_GLOBAL_HARD or auth.attempts(net_key, PAIR_WINDOW_S) > 0:
        log.warning("pairing under pressure: %d wrong codes in %d s", total, PAIR_WINDOW_S)
        raise ApiError(429, "rate_limited", headers={"Retry-After": str(PAIR_WINDOW_S)})


@bp.post("/api/child/pair")
def pair_device():
    """Exchange a pairing code for a long-lived device cookie.

    Two ways in: the QR's 128-bit ``token`` (unguessable, so only a loose per-IP limit, and never
    blocked by the global limits an attacker could fill), or the 6 typed digits ``code``:

    Wrong, expired or already used codes all give the same answer, and every failure counts
    against the caller's IP (5 per 15 minutes), its network (/24 or /64: 20) and a global count, so
    the 6 digits cannot be brute-forced; under pressure each network gets a single try per window.
    The code is consumed in the same transaction that creates the device, so it can only be used
    once even when two devices race."""
    p = auth.current()
    if p.kind not in ("anon", "child"):
        raise ApiError(409, "logout_first")
    body = json_body()
    ip = auth.client_ip()
    ip_key, net_key = f"pair:{ip}", f"pairnet:{network_of(ip)}"
    label_raw = body.get("label")
    if label_raw is not None and not isinstance(label_raw, str):
        raise ApiError(400, "bad_request")
    token = body.get("token")
    if token is not None:
        # Scanned QR: a 128-bit token can't be guessed, so only a loose per-IP limit applies and the
        # global pressure limits (which an attacker can fill) never block scanning.
        auth.check_rate_limit(f"pairqr:{ip}", PAIR_QR_LIMIT, PAIR_WINDOW_S)

        def reject() -> ApiError:
            auth.record_attempt(f"pairqr:{ip}")
            return ApiError(400, "invalid_code")

        if not isinstance(token, str) or not _TOKEN.match(token):
            raise reject()
        column, secret = "qr_token_hash", token
    else:
        auth.check_rate_limit(ip_key, PAIR_LIMIT, PAIR_WINDOW_S)
        auth.check_rate_limit(net_key, PAIR_NET_LIMIT, PAIR_WINDOW_S)
        _check_global_limit(net_key)

        def reject() -> ApiError:
            auth.record_attempt(ip_key)
            auth.record_attempt(net_key)
            auth.record_attempt("pair:all")
            return ApiError(400, "invalid_code")

        secret = str(body.get("code", "")).replace(" ", "")
        if not _CODE.match(secret):
            raise reject()
        column = "code_hash"
    with db.conn() as c:
        row = db.one(
            c,
            f"UPDATE pairing_code SET used_at = %s WHERE {column} = %s AND used_at IS NULL "  # noqa: S608
            "AND expires_at > %s RETURNING id, participant_id, created_by",
            (clock.wall_now(), auth.hash_token(secret), clock.wall_now()),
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
