"""Cookie-mode login (ADR-002), sessions, devices, roles and rate limits."""

import json
import time
from datetime import timedelta
from urllib.parse import parse_qs, urlsplit

import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from jwt.algorithms import OKPAlgorithm

from tests.conftest import login_as, post
from vinterpas import auth, clock, db, seed
from vinterpas.auth import TokenVerifier
from vinterpas.errors import ApiError

ISS = "https://www.test.kossejlsport.dk"
LOGIN = "https://www.test.kossejlsport.dk/auth/refresh"
KEY = Ed25519PrivateKey.generate()


def token(**over):
    now = int(time.time())
    claims = {
        "iss": ISS,
        "aud": ["www", "logbog", "vinterpas"],
        "sub": seed.U_ANNA,
        "name": "Anna Holm",
        "email": "anna@example.com",
        "roles": [],
        "iat": now,
        "exp": now + 900,
    }
    claims.update(over)
    return jwt.encode(claims, KEY, algorithm="EdDSA", headers={"kid": "k1"})


@pytest.fixture
def cookie_app(make_app, seeded):
    app = make_app(
        auth_mode="cookie",
        auth_issuer=ISS,
        auth_jwks_url=ISS + "/.well-known/jwks.json",
        auth_login_url=LOGIN,
        auth_cookie_name="kos_auth_test",
    )
    jwk = json.loads(OKPAlgorithm.to_jwk(KEY.public_key()))
    jwk["kid"] = "k1"
    app.extensions["vinterpas.verifier"] = TokenVerifier.from_jwks({"keys": [jwk]}, issuer=ISS, audience="vinterpas")
    return app


def test_login_without_token_redirects_to_main_site(cookie_app):
    r = cookie_app.test_client().get("/auth/login?next=/sokort")
    assert r.status_code == 302
    loc = urlsplit(r.headers["Location"])
    assert f"{loc.scheme}://{loc.netloc}{loc.path}" == LOGIN
    q = parse_qs(loc.query)
    assert q["prefer"] == ["code"]
    assert q["return_to"] == ["http://localhost:8080/auth/callback?next=%2Fsokort"]


def test_login_with_valid_token_creates_session(cookie_app):
    client = cookie_app.test_client()
    client.set_cookie("kos_auth_test", token())
    r = client.get("/auth/login?next=/sokort")
    assert r.status_code == 302 and r.headers["Location"] == "/sokort"
    set_cookie = r.headers.get("Set-Cookie", "")
    assert "vp_session=" in set_cookie and "HttpOnly" in set_cookie and "SameSite=Lax" in set_cookie
    assert "Domain" not in set_cookie
    client.delete_cookie("kos_auth_test")  # our own session must work without the main-site cookie
    p = client.get("/api/me").get_json()["principal"]
    assert p["kind"] == "guardian" and p["family_id"] == seed.F_HOLM


def test_spec_11_11_login_replaces_own_session_and_is_rate_limited(cookie_app):
    """Spec 11.11: logging in again replaces the browser's session row, and /auth/login and
    /auth/callback are rate-limited per IP."""
    from vinterpas.routes import auth_routes

    client = cookie_app.test_client()
    client.set_cookie("kos_auth_test", token())
    for _ in range(3):
        assert client.get("/auth/login").status_code == 302
    with db.conn() as c:
        assert db.value(c, "SELECT count(*) FROM app_session WHERE user_id = %s", (seed.U_ANNA,)) == 1
    for _ in range(auth_routes.LOGIN_LIMIT - 4):
        client.get("/auth/callback")
    assert client.get("/auth/login").status_code == 302  # the 30th call
    r = client.get("/auth/callback")
    assert r.status_code == 429 and r.get_json()["error"] == "rate_limited"
    other_ip = cookie_app.test_client()
    other_ip.set_cookie("kos_auth_test", token())
    assert other_ip.get("/auth/login", headers={"X-Forwarded-For": "203.0.113.5"}).status_code == 302


@pytest.mark.parametrize(
    "bad",
    [
        {"exp": int(time.time()) - 300, "iat": int(time.time()) - 1300},
        {"aud": ["www", "logbog"]},
        {"iss": "https://www.kossejlsport.dk"},
    ],
    ids=["expired", "wrong-aud", "wrong-iss"],
)
def test_callback_rejects_bad_tokens(cookie_app, bad):
    client = cookie_app.test_client()
    client.set_cookie("kos_auth_test", token(**bad))
    r = client.get("/auth/callback?next=/")
    assert r.status_code == 302 and r.headers["Location"] == "/?login=failed"
    assert "vp_session=" not in r.headers.get("Set-Cookie", "")


def test_alg_none_cookie_rejected(cookie_app):
    client = cookie_app.test_client()
    client.set_cookie("kos_auth_test", jwt.encode({"sub": seed.U_ANNA}, None, algorithm="none"))
    assert client.get("/auth/callback").headers["Location"] == "/?login=failed"


@pytest.mark.parametrize("nxt", ["//evil.example/x", "https://evil.example/", "/\\evil", "javascript:alert(1)"])
def test_no_open_redirect(cookie_app, nxt):
    client = cookie_app.test_client()
    client.set_cookie("kos_auth_test", token())
    r = client.get("/auth/login", query_string={"next": nxt})
    assert r.headers["Location"] == "/"


def test_dev_login_absent_in_cookie_mode(cookie_app):
    assert cookie_app.test_client().get("/dev/login-as").status_code == 404


def test_admin_role_expires_after_one_hour(cookie_app):
    client = cookie_app.test_client()
    client.set_cookie("kos_auth_test", token(sub=seed.U_ALICE, name="Alice", roles=["vinterpas:admin"]))
    client.get("/auth/login")
    client.delete_cookie("kos_auth_test")
    assert client.get("/api/me").get_json()["principal"]["is_admin"] is True
    with db.conn() as c:
        c.execute(
            "UPDATE app_session SET roles_checked_at = %s WHERE user_id = %s",
            (clock.wall_now() - timedelta(hours=2), seed.U_ALICE),
        )
    p = client.get("/api/me").get_json()["principal"]
    assert p["is_admin"] is False and p["roles_stale"] is True
    assert p["admin_stale"] is True  # the web app offers "Skift til admin" via /auth/login
    # A fresh kos_auth refreshes the roles on any request.
    client.set_cookie("kos_auth_test", token(sub=seed.U_ALICE, name="Alice", roles=["vinterpas:admin"]))
    assert client.get("/api/me").get_json()["principal"]["is_admin"] is True


def test_logout_ends_session(make_app, seeded):
    client = make_app().test_client()
    login_as(client, "parent-anna")
    r = post(client, "/auth/logout")
    assert r.status_code == 200 and r.get_json()["redirect"] == "/"
    assert client.get("/api/me").get_json()["principal"]["kind"] == "anon"
    with db.conn() as c:
        assert db.value(c, "SELECT count(*) FROM app_session WHERE user_id = %s", (seed.U_ANNA,)) == 0


def test_expired_session_is_anonymous(make_app, seeded):
    client = make_app().test_client()
    login_as(client, "parent-bo")
    with db.conn() as c:
        c.execute(
            "UPDATE app_session SET expires_at = %s WHERE user_id = %s",
            (clock.wall_now() - timedelta(seconds=1), seed.U_BO),
        )
    assert client.get("/api/me").get_json()["principal"]["kind"] == "anon"


def test_rolling_session_extends(make_app, seeded):
    client = make_app().test_client()
    login_as(client, "parent-bo")
    old = clock.wall_now() - timedelta(days=2)
    with db.conn() as c:
        c.execute(
            "UPDATE app_session SET last_seen_at = %s, expires_at = %s WHERE user_id = %s",
            (old, old + timedelta(days=90), seed.U_BO),
        )
    r = client.get("/api/me")
    assert "vp_session=" in r.headers.get("Set-Cookie", "")
    with db.conn() as c:
        exp = db.value(c, "SELECT expires_at FROM app_session WHERE user_id = %s", (seed.U_BO,))
    assert exp > clock.wall_now() + timedelta(days=89)


def test_revoked_device_gets_401_on_next_request(make_app, seeded):
    client = make_app().test_client()
    login_as(client, "child-noah")
    assert client.get("/api/me").get_json()["principal"]["kind"] == "child"
    with db.conn() as c:
        c.execute(
            "UPDATE child_device SET revoked_at = now() WHERE participant_id = %s AND label LIKE '%%(dev)'",
            (seed.P_NOAH,),
        )
    r = client.get("/api/me")
    assert r.status_code == 401 and r.get_json()["error"] == "device_revoked"
    # The cookie is cleared, so the device is simply logged out afterwards.
    assert client.get("/api/me").get_json()["principal"]["kind"] == "anon"


def test_require_decorators(make_app, seeded):
    app = make_app()

    @app.get("/api/_test/guardian")
    @auth.require_guardian
    def _g():
        return {"ok": True}

    @app.get("/api/_test/admin")
    @auth.require_admin
    def _a():
        return {"ok": True}

    @app.get("/api/_test/sailor")
    @auth.require(("guardian", "child", "youth"), family=True)
    def _s():
        return {"ok": True}

    c = app.test_client()
    assert c.get("/api/_test/guardian").status_code == 401
    login_as(c, "child-ida")
    assert c.get("/api/_test/guardian").status_code == 403
    assert c.get("/api/_test/admin").status_code == 403
    assert c.get("/api/_test/sailor").status_code == 200
    login_as(c, "parent-new")
    assert c.get("/api/_test/sailor").status_code == 409
    login_as(c, "parent-anna")
    assert c.get("/api/_test/guardian").status_code == 200
    assert c.get("/api/_test/admin").status_code == 403
    login_as(c, "admin-alice")
    assert c.get("/api/_test/admin").status_code == 200


def test_rate_limit(app, seeded):
    key = f"test:{time.time()}"
    with app.test_request_context("/"):
        for _ in range(5):
            auth.check_rate_limit(key, 5, 900)
            auth.record_attempt(key)
        with pytest.raises(ApiError) as e:
            auth.check_rate_limit(key, 5, 900)
        assert e.value.status == 429
        auth.clear_attempts(key)
        auth.check_rate_limit(key, 5, 900)


@pytest.fixture
def admin_dev_app(cookie_app, make_app):
    """The test site: real main-site login plus dev login behind admin (spec 15)."""
    app = make_app(
        app_env="test",
        auth_mode="cookie",
        dev_login_behind_admin=True,
        auth_issuer=ISS,
        auth_jwks_url=ISS + "/.well-known/jwks.json",
        auth_login_url=LOGIN,
        auth_cookie_name="kos_auth_test",
    )
    app.extensions["vinterpas.verifier"] = cookie_app.extensions["vinterpas.verifier"]
    return app


def test_spec_15_test_site_dev_login_requires_admin(admin_dev_app):
    anon = admin_dev_app.test_client()
    assert anon.get("/dev/login-as").status_code == 403
    assert post(anon, "/dev/login-as", {"persona": "parent-anna"}).status_code == 403
    assert anon.get("/api/me").get_json()["env"]["dev_login"] == "admin"

    parent = admin_dev_app.test_client()
    parent.set_cookie("kos_auth_test", token())
    parent.get("/auth/login")
    assert post(parent, "/dev/login-as", {"persona": "admin-alice"}).status_code == 403

    admin = admin_dev_app.test_client()
    admin.set_cookie("kos_auth_test", token(sub=seed.U_ALICE, name="Alice", roles=["vinterpas:admin"]))
    admin.get("/auth/login")
    assert admin.get("/dev/login-as").status_code == 200
    r = post(admin, "/dev/login-as", {"persona": "parent-anna"})
    assert r.status_code == 200
    admin.delete_cookie("kos_auth_test")
    assert admin.get("/api/me").get_json()["principal"]["first_name"] == "Anna"


def test_dev_login_behind_admin_is_ignored_outside_test_and_refused_in_prod():
    from vinterpas.config import ConfigError, Settings

    assert Settings(app_env="local", auth_mode="cookie", dev_login_behind_admin=True).dev_login_mode == "off"
    assert Settings(app_env="local", auth_mode="dev").dev_login_mode == "open"
    with pytest.raises(ConfigError, match="DEV_LOGIN_BEHIND_ADMIN"):
        Settings(app_env="prod", auth_mode="cookie", dev_login_behind_admin=True,
                 public_base_url="https://vinterpas.kossejlsport.dk").validate()


def test_spec_15_stale_admin_on_test_site_dev_login_asks_for_reauth(admin_dev_app):
    """An admin whose role is over 1 hour old gets 401 reauth_required (renew), not 403."""
    admin = admin_dev_app.test_client()
    admin.set_cookie("kos_auth_test", token(sub=seed.U_ALICE, name="Alice", roles=["vinterpas:admin"]))
    admin.get("/auth/login")
    admin.delete_cookie("kos_auth_test")
    with db.conn() as c:
        c.execute(
            "UPDATE app_session SET roles_checked_at = %s WHERE user_id = %s",
            (clock.wall_now() - timedelta(hours=2), seed.U_ALICE),
        )
    r = admin.get("/dev/login-as")
    assert r.status_code == 401 and r.get_json()["error"] == "reauth_required"


def test_trainer_with_stale_role_is_not_admin_stale(cookie_app):
    client = cookie_app.test_client()
    client.set_cookie("kos_auth_test", token(sub=seed.U_ALICE, name="Alice", roles=["vinterpas:traener"]))
    client.get("/auth/login")
    client.delete_cookie("kos_auth_test")
    with db.conn() as c:
        c.execute(
            "UPDATE app_session SET roles_checked_at = %s WHERE user_id = %s",
            (clock.wall_now() - timedelta(hours=2), seed.U_ALICE),
        )
    p = client.get("/api/me").get_json()["principal"]
    assert p["roles_stale"] is True and p["admin_stale"] is False
