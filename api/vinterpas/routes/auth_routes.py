"""/auth/login, /auth/callback, /auth/logout and the dev login /dev/login-as. Owner: foundation.

Cookie mode (test/prod, ADR-002): a valid main-site JWT becomes a ``vp_session``; without one the
browser goes to ``AUTH_LOGIN_URL?return_to=<PUBLIC_BASE_URL>/auth/callback?next=…&prefer=code``.
``AUTH_LOGIN_URL`` may point at the main site's ``/auth/refresh`` (it falls back to its login page),
so a user with a live main-site session comes straight back without typing anything.

Dev mode (local/test only): ``/dev/login-as`` logs in as a seed persona with a real session or, for
a child, a real paired device, so the production code path is what gets tested (spec 15). The
blueprint is only registered when dev login is enabled; in production the route does not exist.
On the test site with real login (``DEV_LOGIN_BEHIND_ADMIN=true``) every /dev route first requires a
session with a fresh admin role (spec 15: "Ja, bag admin-login").
"""

from __future__ import annotations

from urllib.parse import quote, urlsplit

from flask import Blueprint, current_app, jsonify, redirect, request

from vinterpas import auth, db, seed
from vinterpas.errors import ApiError

bp = Blueprint("auth_routes", __name__)
dev_bp = Blueprint("dev", __name__)

# Spec 11.11: login endpoints are rate-limited (per IP; each call may verify a JWT and write a session).
LOGIN_LIMIT = 30
LOGIN_WINDOW_S = 15 * 60


def _limit_login() -> None:
    auth.rate_limit(f"login:{auth.client_ip()}", LOGIN_LIMIT, LOGIN_WINDOW_S)


def safe_next(value: str | None) -> str:
    """Only a relative path on this site; anything else becomes "/" (no open redirect)."""
    if not value or not value.startswith("/") or value.startswith("//") or "\\" in value:
        return "/"
    u = urlsplit(value)
    if u.scheme or u.netloc:
        return "/"
    return value


def _is_pwa(nxt: str) -> bool:
    return request.args.get("pwa") == "1" or "source=pwa" in nxt


def main_site_login_url(nxt: str) -> str:
    """Where to send a browser without a valid main-site login."""
    s = current_app.config["SETTINGS"]
    callback = f"{s.public_base_url}/auth/callback?next={quote(nxt, safe='')}"
    sep = "&" if "?" in s.auth_login_url else "?"
    return f"{s.auth_login_url}{sep}return_to={quote(callback, safe='')}&prefer=code"


@bp.get("/auth/login")
def login():
    s = current_app.config["SETTINGS"]
    nxt = safe_next(request.args.get("next"))
    if s.auth_mode == "dev":
        return redirect(f"/dev/login?next={quote(nxt, safe='')}")
    _limit_login()
    ident = auth.identity_from_request()
    if ident is None:
        return redirect(main_site_login_url(nxt))
    with db.conn() as c:
        auth.start_sso_session(c, ident, is_pwa=_is_pwa(nxt))
    return redirect(nxt)


@bp.get("/auth/callback")
def callback():
    s = current_app.config["SETTINGS"]
    nxt = safe_next(request.args.get("next"))
    if s.auth_mode == "dev":
        return redirect(f"/dev/login?next={quote(nxt, safe='')}")
    _limit_login()
    ident = auth.identity_from_request()
    if ident is None:
        # Never bounce back to the main site from here: that could loop forever.
        return redirect("/?login=failed")
    with db.conn() as c:
        auth.start_sso_session(c, ident, is_pwa=_is_pwa(nxt))
    return redirect(nxt)


@bp.post("/auth/logout")
def logout():
    s = current_app.config["SETTINGS"]
    auth.end_session()
    return jsonify({"ok": True, "redirect": s.auth_logout_url or "/"})


# ── Dev login ────────────────────────────────────────────────────────────────


@dev_bp.before_request
def _dev_guard():
    s = current_app.config["SETTINGS"]
    if s.dev_login_mode == "admin":
        _limit_login()
        p = auth.current()
        if not p.is_admin:
            if p.admin_stale:
                # Same as require_admin: the role is there but over 1 hour old; renew via the main site.
                raise ApiError(401, "reauth_required", extra={"login_url": "/auth/login"})
            raise ApiError(403, "admin_required")


@dev_bp.get("/dev/login-as")
def dev_personas():
    return jsonify(
        {
            "personas": [
                {
                    "key": key,
                    "kind": p["kind"],
                    "name": p["name"],
                    "roles": list(p.get("roles", ())),
                    "description_key": f"dev.persona.{key.replace('-', '_')}",
                }
                for key, p in seed.PERSONAS.items()
            ]
        }
    )


@dev_bp.post("/dev/login-as")
def dev_login_as():
    body = request.get_json(silent=True) or {}
    key = body.get("persona")
    persona = seed.PERSONAS.get(key) if isinstance(key, str) else None
    if persona is None:
        raise ApiError(400, "unknown_persona")
    nxt = safe_next(body.get("next"))
    with db.conn() as c:
        if persona["kind"] == "child":
            part = db.one(
                c,
                "SELECT p.id, p.family_id FROM participant p WHERE p.id = %s AND p.account_type = 'child'",
                (persona["participant_id"],),
            )
            if not part:
                raise ApiError(409, "seed_missing")
            guardian = db.one(
                c,
                "SELECT id FROM guardian WHERE family_id = %s ORDER BY role = 'primary' DESC LIMIT 1",
                (part["family_id"],),
            )
            auth.create_child_device(
                c,
                participant_id=str(part["id"]),
                label=persona.get("device_label", "Dev-login"),
                created_by=str(guardian["id"]) if guardian else None,
            )
        else:
            auth.create_session(
                c,
                user_id=persona["user_id"],
                first_name=persona["name"],
                roles=persona.get("roles", ()),
                invitation_id=None
                if db.value(c, "SELECT 1 FROM guardian WHERE user_id = %s", (persona["user_id"],))
                else auth.match_invitation(c, persona.get("email", "")),
            )
    return jsonify({"ok": True, "kind": persona["kind"], "redirect": nxt})
