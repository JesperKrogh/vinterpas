"""Who is calling: principals, Vinterpas' own cookies, the main site's JWT, CSRF and rate limits.

Login model (ADR-002, build contract section 4):

* The main site (www.kossejlsport.dk) is the identity provider. It sets a 15-minute Ed25519 JWT in
  ``AUTH_COOKIE_NAME`` (``kos_auth`` / ``kos_auth_test``) on the parent domain. We verify it against
  its JWKS exactly like Logbog does (``../logbog/backend/src/logbog/auth.py``), but only at login
  and to refresh roles, never as the session itself.
* From a valid JWT we create our **own** host-only session (``vp_session``, 90 days rolling), so
  parents stay logged in when the main site is down and in an installed iOS PWA.
* Children never touch SSO: a paired device holds ``vp_device`` (180 days rolling) bound to one
  child participant. Revoking the device makes the very next request fail with 401.
* Admin/trainer rights come from the JWT roles and are trusted for at most 1 hour after the last
  JWT we saw; guardian rights do not expire (contract section 4, ADR-004).
"""

from __future__ import annotations

import functools
import hashlib
import logging
import secrets
from collections.abc import Callable, Iterable
from dataclasses import asdict, dataclass, field
from datetime import timedelta
from typing import Any
from urllib.parse import urlsplit

import jwt
from flask import current_app, g, request

from vinterpas import clock, db
from vinterpas.errors import ApiError

log = logging.getLogger(__name__)

SESSION_COOKIE = "vp_session"
DEVICE_COOKIE = "vp_device"
LOCALE_COOKIE = "vp_locale"
SESSION_TTL = timedelta(days=90)
DEVICE_TTL = timedelta(days=180)
ROLLING_AFTER = timedelta(days=1)
ROLE_TTL = timedelta(hours=1)

ALLOWED_ALGORITHMS = frozenset({"EdDSA", "RS256"})
ADMIN_ROLES = frozenset({"admin", "vinterpas:admin"})
TRAINER_ROLES = frozenset({"vinterpas:traener"})

CSRF_HEADER = "X-Requested-With"
CSRF_VALUE = "vinterpas"
_SAFE_METHODS = frozenset({"GET", "HEAD", "OPTIONS"})

KINDS = ("anon", "guardian", "child", "youth")


# ── Main-site JWT ────────────────────────────────────────────────────────────


class InvalidToken(Exception):
    """The main site's JWT is missing, forged, for another audience/issuer or malformed."""


class TokenExpired(InvalidToken):
    """The JWT was valid but is older than ``exp`` + leeway."""


@dataclass(frozen=True)
class Identity:
    """What a verified main-site JWT tells us about the user (login contract v1.3, section 3)."""

    sub: str
    name: str
    email: str
    locale: str
    roles: tuple[str, ...] = ()

    @property
    def first_name(self) -> str:
        """Only the first name is stored in Vinterpas (spec 0a)."""
        return (self.name.split() or [""])[0][:40] or "?"


class TokenVerifier:
    """Verifies the main site's access token: signature via JWKS, ``iss``, ``aud`` ∋ our audience,
    ``exp`` with leeway, and only EdDSA/RS256 (so ``alg: none`` and ``HS256`` can never pass)."""

    def __init__(self, *, issuer: str, audience: str, leeway: int, resolve_key: Callable[[str], Any]):
        self.issuer = issuer
        self.audience = audience
        self.leeway = leeway
        self._resolve_key = resolve_key

    @classmethod
    def from_jwks_url(cls, url: str, *, issuer: str, audience: str, leeway: int) -> TokenVerifier:
        """Production: keys fetched from the main site, cached 1 h; an unknown kid refetches once
        (key rotation, login contract section 5)."""
        client = jwt.PyJWKClient(url, cache_keys=True, lifespan=3600, timeout=5)
        return cls(
            issuer=issuer,
            audience=audience,
            leeway=leeway,
            resolve_key=lambda kid: client.get_signing_key(kid).key,
        )

    @classmethod
    def from_jwks(cls, jwks: dict[str, Any], *, issuer: str, audience: str, leeway: int = 60) -> TokenVerifier:
        """A verifier over an in-memory JWKS document (tests, offline tools)."""
        keyset = jwt.PyJWKSet.from_dict(jwks)

        def resolve(kid: str) -> Any:
            for k in keyset.keys:
                if k.key_id == kid:
                    return k.key
            raise KeyError(kid)

        return cls(issuer=issuer, audience=audience, leeway=leeway, resolve_key=resolve)

    def verify(self, token: str) -> Identity:
        """Return the identity in ``token`` or raise ``InvalidToken`` / ``TokenExpired``."""
        try:
            header = jwt.get_unverified_header(token)
        except jwt.PyJWTError as exc:
            raise InvalidToken("malformed token") from exc
        alg = header.get("alg")
        kid = header.get("kid")
        if alg not in ALLOWED_ALGORITHMS:
            raise InvalidToken(f"algorithm not allowed: {alg!r}")
        if not isinstance(kid, str) or not kid:
            raise InvalidToken("missing kid")
        try:
            key = self._resolve_key(kid)
        except Exception as exc:
            raise InvalidToken("unknown kid") from exc
        try:
            claims = jwt.decode(
                token,
                key,
                algorithms=[alg],
                audience=self.audience,
                issuer=self.issuer,
                leeway=self.leeway,
                options={"require": ["exp", "iat", "iss", "aud", "sub"]},
            )
        except jwt.ExpiredSignatureError as exc:
            raise TokenExpired("token expired") from exc
        except jwt.PyJWTError as exc:
            raise InvalidToken(str(exc)) from exc
        roles = claims.get("roles") or []
        if not isinstance(roles, list):
            roles = []
        return Identity(
            sub=str(claims["sub"]),
            name=str(claims.get("name") or ""),
            email=str(claims.get("email") or ""),
            locale="en" if claims.get("locale") == "en" else "da",
            roles=tuple(str(r) for r in roles),
        )


def verifier() -> TokenVerifier:
    """The app's verifier (tests may put their own in ``app.extensions``)."""
    ext = current_app.extensions
    v = ext.get("vinterpas.verifier")
    if v is None:
        s = current_app.config["SETTINGS"]
        v = TokenVerifier.from_jwks_url(
            s.auth_jwks_url, issuer=s.auth_issuer, audience=s.auth_audience, leeway=s.auth_leeway_s
        )
        ext["vinterpas.verifier"] = v
    return v


def identity_from_request() -> Identity | None:
    """The verified main-site identity of this request, or None. Never logs the cookie."""
    s = current_app.config["SETTINGS"]
    if s.auth_mode != "cookie":
        return None
    token = request.cookies.get(s.auth_cookie_name)
    if not token:
        return None
    try:
        return verifier().verify(token)
    except InvalidToken as exc:
        log.info("main-site token rejected: %s", exc)
        return None


# ── Principal ────────────────────────────────────────────────────────────────


@dataclass
class Principal:
    """The caller of the current request (``g.principal``).

    ``kind`` is anon | guardian | child | youth. An SSO user without a guardian or youth row is a
    ``guardian`` with ``family_id=None`` and goes through onboarding."""

    kind: str = "anon"
    is_admin: bool = False
    is_trainer: bool = False
    user_id: str | None = None
    participant_id: str | None = None
    family_id: str | None = None
    guardian_id: str | None = None
    first_name: str | None = None
    via: str | None = None  # sso | child_device | picture_code
    roles: tuple[str, ...] = ()
    roles_stale: bool = False  # has admin/trainer roles, but needs a fresh main-site login for them
    admin_stale: bool = False  # has the admin role, but needs a fresh main-site login for it
    session_id: str | None = None
    device_id: str | None = None
    invitation_id: str | None = None
    shares_with_family: bool = True
    extra: dict[str, Any] = field(default_factory=dict)

    @property
    def is_anon(self) -> bool:
        return self.kind == "anon"

    @property
    def is_child(self) -> bool:
        return self.kind == "child"

    def to_json(self) -> dict[str, Any]:
        """The public shape in /api/me (no session ids, no roles list)."""
        d = asdict(self)
        for k in ("roles", "session_id", "device_id", "invitation_id", "extra", "shares_with_family"):
            d.pop(k, None)
        return d


ANON = Principal()


def current() -> Principal:
    """The principal of this request (anon outside a request or before load)."""
    return getattr(g, "principal", ANON)


def hash_token(token: str) -> str:
    """Tokens and codes are only stored as sha256 (spec 11.5)."""
    return hashlib.sha256(token.encode("utf-8")).hexdigest()


def new_token() -> str:
    """A 256-bit random token for cookies and invitations (never stored in clear)."""
    return secrets.token_urlsafe(32)


def _uuid(v: Any) -> str | None:
    return None if v is None else str(v)


def principal_for_user(
    c: Any, *, user_id: str, first_name: str, roles: Iterable[str], roles_fresh: bool, via: str = "sso"
) -> Principal:
    """Build the principal for an SSO user from Vinterpas' own tables."""
    roles = tuple(roles)
    has_admin = bool(ADMIN_ROLES.intersection(roles))
    has_trainer = bool(TRAINER_ROLES.intersection(roles))
    p = Principal(
        kind="guardian",
        user_id=str(user_id),
        first_name=first_name,
        via=via,
        roles=roles,
        is_admin=has_admin and roles_fresh,
        is_trainer=(has_trainer or has_admin) and roles_fresh,
        roles_stale=(has_admin or has_trainer) and not roles_fresh,
        admin_stale=has_admin and not roles_fresh,
    )
    guardian = db.one(c, "SELECT id, family_id, first_name FROM guardian WHERE user_id = %s", (user_id,))
    part = db.one(
        c,
        "SELECT id, family_id, account_type, shares_with_family, status FROM participant WHERE user_id = %s",
        (user_id,),
    )
    if guardian:
        p.guardian_id = _uuid(guardian["id"])
        p.family_id = _uuid(guardian["family_id"])
        if part and str(part["family_id"]) == p.family_id:
            p.participant_id = _uuid(part["id"])
    elif part and part["account_type"] == "youth" and part["status"] != "left":
        p.kind = "youth"
        p.participant_id = _uuid(part["id"])
        p.family_id = _uuid(part["family_id"])
        p.shares_with_family = bool(part["shares_with_family"])
    return p


def _principal_for_device(c: Any, device: dict[str, Any]) -> Principal | None:
    part = db.one(
        c,
        "SELECT p.id, p.family_id, p.nickname, p.status, p.account_type FROM participant p WHERE p.id = %s",
        (device["participant_id"],),
    )
    if not part or part["account_type"] != "child" or part["status"] == "left":
        return None
    return Principal(
        kind="child",
        participant_id=_uuid(part["id"]),
        family_id=_uuid(part["family_id"]),
        first_name=part["nickname"],
        via="child_device",
        device_id=_uuid(device["id"]),
    )


# ── Cookies ──────────────────────────────────────────────────────────────────


def _queue_cookie(name: str, value: str | None, max_age: timedelta | None = None) -> None:
    ops = g.setdefault("cookie_ops", [])
    ops.append((name, value, max_age))


def set_session_cookie(token: str) -> None:
    """Queue ``vp_session`` (90 days); written by ``apply_cookies``."""
    _queue_cookie(SESSION_COOKIE, token, SESSION_TTL)


def set_device_cookie(token: str) -> None:
    """Queue ``vp_device`` (180 days) for a paired child device."""
    _queue_cookie(DEVICE_COOKIE, token, DEVICE_TTL)


def clear_session_cookie() -> None:
    """Queue deletion of ``vp_session``."""
    _queue_cookie(SESSION_COOKIE, None)


def clear_device_cookie() -> None:
    """Queue deletion of ``vp_device``."""
    _queue_cookie(DEVICE_COOKIE, None)


def set_locale_cookie(locale: str) -> None:
    """Remember the language switch for callers without a family (and for children)."""
    _queue_cookie(LOCALE_COOKIE, locale, timedelta(days=365))


def apply_cookies(response: Any) -> Any:
    """after_request: write the queued cookies. Host-only (no Domain), HttpOnly, SameSite=Lax,
    Secure except locally over http (contract section 4)."""
    s = current_app.config["SETTINGS"]
    for name, value, max_age in g.get("cookie_ops", []):
        if value is None:
            response.delete_cookie(name, path="/", secure=s.secure_cookies, httponly=True, samesite="Lax")
        else:
            response.set_cookie(
                name,
                value,
                max_age=int(max_age.total_seconds()) if max_age else None,
                path="/",
                secure=s.secure_cookies,
                httponly=True,
                samesite="Lax",
            )
    return response


# ── Sessions and devices ─────────────────────────────────────────────────────


def match_invitation(c: Any, email: str) -> str | None:
    """An open invitation for this e-mail (ADR-005), stored on the session as proof of the address.

    The id proves "this login owns e-mail X" and nothing more: onboarding accepts any invitation
    whose token the user presents if it went to the same address as this one, and it only joins a
    family when a co-parent token was presented. The club's pilot invitation (``family_id`` NULL)
    is preferred, so a co-parent invitation from a stranger can never stand in for it."""
    if not email:
        return None
    row = db.one(
        c,
        "SELECT id FROM invitation WHERE lower(email) = lower(%s) AND used_at IS NULL AND expires_at > %s "
        "ORDER BY family_id IS NULL DESC, created_at DESC LIMIT 1",
        (email, clock.wall_now()),
    )
    return _uuid(row["id"]) if row else None


def create_session(
    c: Any,
    *,
    user_id: str,
    first_name: str,
    roles: Iterable[str],
    is_pwa: bool = False,
    invitation_id: str | None = None,
) -> str:
    """Create a ``vp_session`` row and queue the cookie. Returns the raw token (only in the cookie)."""
    token = new_token()
    now = clock.wall_now()
    db.execute(
        c,
        "INSERT INTO app_session (token_hash, user_id, first_name, roles, roles_checked_at, created_at, "
        " last_seen_at, expires_at, is_pwa, invitation_id) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (hash_token(token), user_id, first_name, list(roles), now, now, now, now + SESSION_TTL, is_pwa, invitation_id),
    )
    set_session_cookie(token)
    clear_device_cookie()
    return token


def start_sso_session(c: Any, ident: Identity, *, is_pwa: bool = False) -> str:
    """A verified main-site identity becomes a Vinterpas session (login and callback).

    A session cookie this browser already holds for the same user is replaced, not kept next to
    the new one, so logging in again and again doesn't pile up ``app_session`` rows."""
    old = request.cookies.get(SESSION_COOKIE)
    if old:
        db.execute(c, "DELETE FROM app_session WHERE token_hash = %s AND user_id = %s", (hash_token(old), ident.sub))
    has_family = db.value(c, "SELECT 1 FROM guardian WHERE user_id = %s", (ident.sub,))
    invitation_id = None if has_family else match_invitation(c, ident.email)
    return create_session(
        c,
        user_id=ident.sub,
        first_name=ident.first_name,
        roles=ident.roles,
        is_pwa=is_pwa,
        invitation_id=invitation_id,
    )


def create_child_device(c: Any, *, participant_id: str, label: str, created_by: str | None) -> str:
    """Pair a device to a child account and queue ``vp_device``. Returns the raw token."""
    token = new_token()
    db.execute(
        c,
        "INSERT INTO child_device (participant_id, token_hash, label, created_by, created_at, last_seen_at) "
        "VALUES (%s, %s, %s, %s, %s, %s)",
        (participant_id, hash_token(token), label[:40], created_by, clock.wall_now(), clock.wall_now()),
    )
    set_device_cookie(token)
    clear_session_cookie()
    return token


def end_session() -> None:
    """Log out: delete our session row and clear both cookies (the device row stays for the parent)."""
    token = request.cookies.get(SESSION_COOKIE)
    if token:
        with db.conn() as c:
            db.execute(c, "DELETE FROM app_session WHERE token_hash = %s", (hash_token(token),))
    clear_session_cookie()
    clear_device_cookie()


def _load_from_session(c: Any, token: str) -> Principal | None:
    s = current_app.config["SETTINGS"]
    now = clock.wall_now()
    row = db.one(
        c,
        "SELECT id, user_id, first_name, roles, roles_checked_at, last_seen_at, expires_at, invitation_id "
        "FROM app_session WHERE token_hash = %s AND expires_at > %s",
        (hash_token(token), now),
    )
    if not row:
        return None
    roles = tuple(row["roles"] or ())
    checked = row["roles_checked_at"]
    first_name = row["first_name"]
    ident = identity_from_request()
    if ident and ident.sub == str(row["user_id"]):
        # Roles are refreshed from kos_auth whenever one is present.
        roles, checked, first_name = ident.roles, now, ident.first_name
        db.execute(
            c,
            "UPDATE app_session SET roles = %s, roles_checked_at = %s, first_name = %s WHERE id = %s",
            (list(roles), now, first_name, row["id"]),
        )
    if now - row["last_seen_at"] > ROLLING_AFTER:
        db.execute(
            c,
            "UPDATE app_session SET last_seen_at = %s, expires_at = %s WHERE id = %s",
            (now, now + SESSION_TTL, row["id"]),
        )
        set_session_cookie(token)
    # Dev mode has no kos_auth to refresh from: persona roles stay valid.
    fresh = s.auth_mode == "dev" or (now - checked) <= ROLE_TTL
    p = principal_for_user(c, user_id=str(row["user_id"]), first_name=first_name, roles=roles, roles_fresh=fresh)
    p.session_id = str(row["id"])
    p.invitation_id = _uuid(row["invitation_id"])
    return p


def _load_from_device(c: Any, token: str) -> tuple[Principal | None, bool]:
    """(principal, rejected). ``rejected`` = a device cookie was sent but is revoked or unknown."""
    now = clock.wall_now()
    dev = db.one(
        c,
        "SELECT id, participant_id, created_at, last_seen_at, revoked_at FROM child_device WHERE token_hash = %s",
        (hash_token(token),),
    )
    if not dev or dev["revoked_at"] is not None:
        return None, True
    seen = dev["last_seen_at"] or dev["created_at"]
    if now - seen > DEVICE_TTL:
        return None, True
    p = _principal_for_device(c, dev)
    if p is None:
        return None, True
    if now - seen > ROLLING_AFTER:
        db.execute(c, "UPDATE child_device SET last_seen_at = %s WHERE id = %s", (now, dev["id"]))
        set_device_cookie(token)
    return p, False


def load_principal() -> None:
    """before_request: set ``g.principal`` from ``vp_session`` or else ``vp_device``.

    A revoked/unknown device cookie on an /api/ request is answered with 401 ``device_revoked``
    (acceptance criterion: the next request after revoking fails) and the cookie is cleared."""
    g.principal = ANON
    sess = request.cookies.get(SESSION_COOKIE)
    dev = request.cookies.get(DEVICE_COOKIE)
    if not sess and not dev:
        return
    rejected = False
    with db.conn() as c:
        if sess:
            p = _load_from_session(c, sess)
            if p is not None:
                g.principal = p
                return
            clear_session_cookie()
        if dev:
            p, rejected = _load_from_device(c, dev)
            if p is not None:
                g.principal = p
                return
    if rejected:
        clear_device_cookie()
        if request.path.startswith("/api/") and request.path != "/api/child/pair":
            raise ApiError(401, "device_revoked")


# ── Decorators ───────────────────────────────────────────────────────────────


def _kinds(kind: str | Iterable[str] | None) -> frozenset[str] | None:
    if kind is None:
        return None
    if isinstance(kind, str):
        return frozenset({kind})
    return frozenset(kind)


def require(kind: str | Iterable[str] | None = None, *, family: bool = False) -> Callable:
    """Allow only logged-in principals of ``kind`` (default: any logged-in kind).

    ``family=True`` also needs a family (a guardian before onboarding gets 409 needs_onboarding).
    Children get 403 for anything not explicitly allowing ``child``."""
    allowed = _kinds(kind)

    def deco(fn: Callable) -> Callable:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            p = current()
            if p.is_anon:
                raise ApiError(401, "not_logged_in")
            if allowed is not None and p.kind not in allowed:
                raise ApiError(403, "forbidden")
            if family and not p.family_id:
                raise ApiError(409, "needs_onboarding")
            return fn(*args, **kwargs)

        return wrapper

    return deco


def require_guardian(fn: Callable) -> Callable:
    """A guardian with a family (settings, family, export, delete). Never a child (403)."""
    return require("guardian", family=True)(fn)


def _require_role(check: Callable[[Principal], bool]) -> Callable:
    def deco(fn: Callable) -> Callable:
        @functools.wraps(fn)
        def wrapper(*args: Any, **kwargs: Any) -> Any:
            p = current()
            if p.is_anon:
                raise ApiError(401, "not_logged_in")
            if p.is_child:
                raise ApiError(403, "forbidden")
            if not check(p):
                if p.roles_stale:
                    # Admin/trainer rights need a main-site login less than 1 hour old.
                    raise ApiError(401, "reauth_required", extra={"login_url": "/auth/login"})
                raise ApiError(403, "forbidden")
            return fn(*args, **kwargs)

        return wrapper

    return deco


require_admin = _require_role(lambda p: p.is_admin)
require_admin.__doc__ = "Admin (role admin or vinterpas:admin, seen in a JWT less than 1 h ago)."
require_trainer = _require_role(lambda p: p.is_trainer or p.is_admin)
require_trainer.__doc__ = "Trainer (vinterpas:traener) or admin."


# ── CSRF ─────────────────────────────────────────────────────────────────────


def _origin_of(url: str) -> str | None:
    try:
        u = urlsplit(url)
    except ValueError:
        return None
    if not u.scheme or not u.netloc:
        return None
    return f"{u.scheme}://{u.netloc}"


def check_csrf() -> None:
    """before_request: state-changing requests need ``X-Requested-With: vinterpas`` and an
    Origin (or, failing that, Referer) equal to PUBLIC_BASE_URL. Cookies are SameSite=Lax, so
    this is defence in depth against cross-site form posts and same-site subdomains."""
    if request.method in _SAFE_METHODS:
        return
    s = current_app.config["SETTINGS"]
    if request.headers.get(CSRF_HEADER) != CSRF_VALUE:
        raise ApiError(403, "csrf")
    origin = request.headers.get("Origin")
    if origin:
        if origin.rstrip("/") not in s.csrf_origins:
            raise ApiError(403, "csrf")
        return
    referer = request.headers.get("Referer")
    if not referer or _origin_of(referer) not in s.csrf_origins:
        raise ApiError(403, "csrf")


# ── Rate limits (login_attempt) ──────────────────────────────────────────────


def client_ip() -> str:
    """The caller's IP (ProxyFix in create_app makes this the address nginx saw)."""
    return request.remote_addr or "unknown"


def attempts(key: str, window_s: int) -> int:
    """How many attempts were recorded for ``key`` in the last ``window_s`` seconds (wall clock)."""
    with db.autocommit_conn() as c:
        return int(
            db.value(
                c,
                "SELECT count(*) FROM login_attempt WHERE key = %s AND at > %s",
                (key, clock.wall_now() - timedelta(seconds=window_s)),
            )
            or 0
        )


def record_attempt(key: str) -> None:
    """Record one attempt. Committed at once, so it counts even if the request then fails."""
    now = clock.wall_now()
    with db.autocommit_conn() as c:
        db.execute(c, "INSERT INTO login_attempt (key, at) VALUES (%s, %s)", (key, now))
        db.execute(c, "DELETE FROM login_attempt WHERE key = %s AND at < %s", (key, now - timedelta(days=1)))


def clear_attempts(key: str) -> None:
    """Forget the attempts for ``key`` (e.g. after a successful code entry)."""
    with db.autocommit_conn() as c:
        db.execute(c, "DELETE FROM login_attempt WHERE key = %s", (key,))


def check_rate_limit(key: str, limit: int, window_s: int) -> None:
    """Raise 429 ``rate_limited`` when ``key`` already has ``limit`` attempts in the window.

    Typical use (pairing, 5 per 15 min per IP)::

        key = f"pair:{auth.client_ip()}"
        auth.check_rate_limit(key, 5, 900)
        if not code_ok:
            auth.record_attempt(key)
    """
    if attempts(key, window_s) >= limit:
        raise ApiError(429, "rate_limited", headers={"Retry-After": str(window_s)})


def rate_limit(key: str, limit: int, window_s: int) -> None:
    """Check, then count this call as an attempt (for endpoints where every call counts)."""
    check_rate_limit(key, limit, window_s)
    record_attempt(key)
