from tests.conftest import ORIGIN, login_as


def _login(client):
    login_as(client, "parent-anna")


def test_post_without_header_rejected(client, seeded):
    _login(client)
    r = client.post("/api/locale", json={"locale": "en"}, headers={"Origin": ORIGIN})
    assert r.status_code == 403 and r.get_json()["error"] == "csrf"


def test_post_with_foreign_origin_rejected(client, seeded):
    _login(client)
    r = client.post(
        "/api/locale",
        json={"locale": "en"},
        headers={"X-Requested-With": "vinterpas", "Origin": "https://evil.example"},
    )
    assert r.status_code == 403


def test_post_without_origin_uses_referer(client, seeded):
    _login(client)
    ok = client.post(
        "/api/locale",
        json={"locale": "en"},
        headers={"X-Requested-With": "vinterpas", "Referer": ORIGIN + "/indstillinger"},
    )
    assert ok.status_code == 200
    bad = client.post(
        "/api/locale",
        json={"locale": "en"},
        headers={"X-Requested-With": "vinterpas", "Referer": "https://evil.example/"},
    )
    assert bad.status_code == 403
    none = client.post("/api/locale", json={"locale": "en"}, headers={"X-Requested-With": "vinterpas"})
    assert none.status_code == 403


def test_dev_login_needs_csrf_too(client, seeded):
    r = client.post("/dev/login-as", json={"persona": "parent-anna"})
    assert r.status_code == 403


def test_get_needs_no_csrf(client, seeded):
    assert client.get("/api/me").status_code == 200
