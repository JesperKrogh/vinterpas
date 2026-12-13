"""VAPID public key, push subscribe/unsubscribe and the Monday-mail unsubscribe link. Owner: notify.

A subscription belongs to exactly one owner: a guardian, a child's paired device (only when a guardian
set ``push_allowed``) or a youth account (spec 8). The browser's endpoint is unique, so subscribing
again from the same browser just moves it to the current owner.
"""

from __future__ import annotations

import html
from typing import Any
from urllib.parse import urlsplit

from flask import Blueprint, Response, jsonify, request

from vinterpas import auth, clock, db, i18n, mailer, push
from vinterpas.errors import ApiError
from vinterpas.routes._util import json_body

bp = Blueprint("push_routes", __name__)

MAX_FIELD = 600
ALLOWED = ("guardian", "youth", "child")


def _owner_column(c: Any, p: auth.Principal) -> tuple[str, str]:
    """(column, id) that owns the subscription of the caller; 403 for a child without permission."""
    if p.kind == "child":
        allowed = db.value(
            c,
            "SELECT push_allowed FROM child_device WHERE id = %s AND revoked_at IS NULL",
            (p.device_id,),
        )
        if not allowed:
            raise ApiError(403, "push_not_allowed")
        return "child_device_id", str(p.device_id)
    if p.kind == "youth":
        return "youth_participant_id", str(p.participant_id)
    if not p.guardian_id:
        raise ApiError(409, "needs_onboarding")
    return "guardian_id", str(p.guardian_id)


@bp.get("/api/push/key")
@auth.require(ALLOWED)
def push_key():
    """``{enabled, public_key}``; ``enabled`` is false when the server has push switched off."""
    p = auth.current()
    with db.conn() as c:
        _owner_column(c, p)  # children only when allowed
        key = push.public_key(c)
    return jsonify({"enabled": key is not None, "public_key": key})


def _clean_subscription(body: dict[str, Any]) -> tuple[str, str, str]:
    """endpoint, p256dh, auth from the browser's ``PushSubscription.toJSON()``; 400 if malformed."""
    sub = body.get("subscription", body)
    keys = sub.get("keys") if isinstance(sub, dict) else None
    if not isinstance(sub, dict) or not isinstance(keys, dict):
        raise ApiError(400, "invalid_subscription")
    endpoint, p256dh, secret = sub.get("endpoint"), keys.get("p256dh"), keys.get("auth")
    for v in (endpoint, p256dh, secret):
        if not isinstance(v, str) or not v or len(v) > MAX_FIELD:
            raise ApiError(400, "invalid_subscription")
    if not _is_push_service(endpoint):
        raise ApiError(400, "invalid_subscription")
    return endpoint, p256dh, secret


# The server POSTs to whatever endpoint is stored, so only the browsers' own push services are
# accepted (SSRF): a forged subscription must not make Vinterpas call internal or arbitrary hosts.
PUSH_SERVICE_HOSTS = ("fcm.googleapis.com", "web.push.apple.com")
PUSH_SERVICE_SUFFIXES = (".push.services.mozilla.com", ".notify.windows.com", ".push.apple.com")


def _is_push_service(endpoint: str) -> bool:
    """True for an https URL on a known Web Push service (Chrome/Edge FCM, Firefox, Safari, Windows),
    on the default port and without credentials."""
    try:
        parts = urlsplit(endpoint)
        port = parts.port
    except ValueError:
        return False
    host = (parts.hostname or "").lower()
    if parts.scheme != "https" or port not in (None, 443) or parts.username or parts.password:
        return False
    return host in PUSH_SERVICE_HOSTS or any(host.endswith(s) for s in PUSH_SERVICE_SUFFIXES)


@bp.post("/api/push/subscription")
@auth.require(ALLOWED)
def subscribe():
    """Store (or move) the browser's push subscription for the caller. A guardian's first one is
    also recorded as their opt-in (``guardian.push_opt_in_at``)."""
    body = json_body()
    endpoint, p256dh, secret = _clean_subscription(body)
    p = auth.current()
    ua = (request.headers.get("User-Agent") or "")[:200]
    with db.conn() as c:
        if push.public_key(c) is None:
            raise ApiError(409, "push_off")
        column, owner = _owner_column(c, p)
        db.execute(
            c,
            f"INSERT INTO push_subscription ({column}, endpoint, p256dh, auth, user_agent) VALUES (%s, %s, %s, %s, %s) "
            "ON CONFLICT (endpoint) DO UPDATE SET guardian_id = EXCLUDED.guardian_id, "
            "child_device_id = EXCLUDED.child_device_id, youth_participant_id = EXCLUDED.youth_participant_id, "
            "p256dh = EXCLUDED.p256dh, auth = EXCLUDED.auth, user_agent = EXCLUDED.user_agent",
            (owner, endpoint, p256dh, secret, ua),
        )
        if column == "guardian_id":
            db.execute(
                c,
                "UPDATE guardian SET push_opt_in_at = COALESCE(push_opt_in_at, %s) WHERE id = %s",
                (clock.now(), owner),
            )
    return jsonify({"ok": True}), 201


@bp.delete("/api/push/subscription")
@auth.require(ALLOWED)
def unsubscribe():
    """Remove the caller's subscription for ``{endpoint}`` (or all of theirs without a body). Only
    their own rows can be removed."""
    p = auth.current()
    body = request.get_json(silent=True)
    endpoint = body.get("endpoint") if isinstance(body, dict) else None
    if endpoint is not None and not isinstance(endpoint, str):
        raise ApiError(400, "invalid_subscription")
    with db.conn() as c:
        if p.kind == "child":
            column, owner = "child_device_id", str(p.device_id)  # may always remove, even after permission is withdrawn
        else:
            column, owner = _owner_column(c, p)
        sql = f"DELETE FROM push_subscription WHERE {column} = %s"
        params: tuple = (owner,)
        if endpoint:
            sql += " AND endpoint = %s"
            params += (endpoint,)
        removed = db.execute(c, sql, params)
        if column == "guardian_id" and not endpoint:
            db.execute(c, "UPDATE guardian SET push_opt_in_at = NULL WHERE id = %s", (owner,))
    return jsonify({"ok": True, "removed": removed})


# ── Unsubscribe from the Monday e-mail ───────────────────────────────────────

_PAGE = (
    '<!doctype html><html lang="{lang}"><head><meta charset="utf-8">'
    '<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title></head>'
    '<body style="font-family:Inter,Helvetica,Arial,sans-serif;color:#0b1f3a;background:#f4f7fb;margin:0">'
    '<main style="max-width:480px;margin:12vh auto;padding:24px;background:#fff;border-radius:16px">'
    '<h1 style="font-size:22px">{title}</h1><p>{body}</p></main></body></html>'
)


@bp.get("/api/email/unsubscribe")
def unsubscribe_email():
    """One click from the Monday mail: turns ``weekly_email_enabled`` off for the family named in the
    signed token. No login (the link lives in an e-mail). Answers a small HTML page in the family's
    language (Accept-Language when the token is invalid)."""
    token = request.args.get("t", "")
    with db.conn() as c:
        family_id = mailer.verify_unsubscribe_token(c, token) if token else None
        locale = None
        if family_id:
            locale = db.value(c, "SELECT locale FROM family WHERE id = %s", (family_id,))
            if locale is not None:
                db.execute(c, "UPDATE family SET weekly_email_enabled = false WHERE id = %s", (family_id,))
    ok = family_id is not None and locale is not None
    locale = locale or i18n.negotiate(accept_language=request.headers.get("Accept-Language"))
    prefix = "email.unsubscribed." + ("" if ok else "invalid_")
    page = _PAGE.format(
        lang=locale,
        title=html.escape(i18n.t(locale, prefix + "title")),
        body=html.escape(i18n.t(locale, prefix + "body")),
    )
    resp = Response(page, status=200 if ok else 400, mimetype="text/html")
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["Referrer-Policy"] = "no-referrer"
    return resp
