from tests.conftest import login_as, post
from vinterpas import clock, db, seed

FAKE = "2026-12-18T17:00:00+01:00"


def test_health(client, seeded):
    r = client.get("/api/health")
    assert r.status_code == 200 and r.get_json()["db"] == "ok"


def test_me_anonymous(make_app, seeded):
    client = make_app(fake_now=FAKE).test_client()
    body = client.get("/api/me").get_json()
    assert body["principal"]["kind"] == "anon"
    assert body["locale"] == "da"
    assert body["env"]["fake_now"].startswith("2026-12-18T17:00")
    assert body["env"]["today"] == "2026-12-18"
    assert body["tour"]["key"] == "ven-rundt"
    assert body["tour"]["week"] == {"seq": 1, "label": "Uge 51", "first_day": "2026-12-16", "last_day": "2026-12-20"}
    assert body["mode"] == "tour"
    assert body["harbour_stay"] is None
    assert body["needs_onboarding"] is False


def test_me_accept_language_english(make_app, seeded):
    client = make_app(fake_now=FAKE).test_client()
    body = client.get("/api/me", headers={"Accept-Language": "en-GB,en;q=0.9"}).get_json()
    assert body["locale"] == "en"
    assert body["tour"]["name"] == "Around Ven"
    assert body["tour"]["week"]["label"] == "Week 51"


def test_me_guardian(make_app, seeded):
    client = make_app(fake_now=FAKE).test_client()
    login_as(client, "parent-anna")
    body = client.get("/api/me").get_json()
    p = body["principal"]
    assert p["kind"] == "guardian" and p["via"] == "sso"
    assert p["family_id"] == seed.F_HOLM and p["participant_id"] == seed.P_ANNA
    assert body["family"] == {"id": seed.F_HOLM, "display_name": "Familien Holm"}
    assert body["needs_onboarding"] is False


def test_me_child_via_device(make_app, seeded):
    client = make_app(fake_now=FAKE).test_client()
    login_as(client, "child-ida")
    p = client.get("/api/me").get_json()["principal"]
    assert p["kind"] == "child" and p["via"] == "child_device"
    assert p["participant_id"] == seed.P_IDA and p["user_id"] is None


def test_me_youth_and_family_locale(make_app, seeded):
    client = make_app(fake_now=FAKE).test_client()
    login_as(client, "youth-in-family")
    body = client.get("/api/me").get_json()
    assert body["principal"]["kind"] == "youth"
    assert body["locale"] == "en"  # Familien Dahl has locale en


def test_me_new_parent_needs_onboarding(make_app, seeded):
    client = make_app().test_client()
    login_as(client, "parent-new")
    body = client.get("/api/me").get_json()
    assert body["principal"]["kind"] == "guardian" and body["principal"]["family_id"] is None
    assert body["needs_onboarding"] is True


def test_me_admin_and_trainer(make_app, seeded):
    client = make_app().test_client()
    login_as(client, "admin-alice")
    body = client.get("/api/me").get_json()
    assert body["principal"]["is_admin"] is True and body["needs_onboarding"] is False
    login_as(client, "trainer-tom")
    p = client.get("/api/me").get_json()["principal"]
    assert p["is_trainer"] is True and p["is_admin"] is False


def test_harbour_stay_via_admin_override(make_app, seeded):
    app = make_app()
    with app.app_context(), db.conn() as c:
        clock.set_override(c, "2027-01-07T12:00:00+01:00")
    body = app.test_client().get("/api/me").get_json()
    assert body["tour"] is None
    assert body["mode"] == "harbour_stay"
    assert body["harbour_stay"]["next_tour"] == {"name": "Sjælland Rundt", "start_date": "2027-01-10"}
    with db.conn() as c:
        clock.set_override(c, None)
    assert app.test_client().get("/api/me").get_json()["env"]["fake_now"] is None


def test_set_locale_guardian_saves_on_family(make_app, seeded):
    client = make_app().test_client()
    login_as(client, "parent-anna")
    r = post(client, "/api/locale", {"locale": "en"})
    assert r.status_code == 200 and r.get_json() == {"locale": "en"}
    assert client.get("/api/me").get_json()["locale"] == "en"
    with db.conn() as c:
        assert db.value(c, "SELECT locale FROM family WHERE id = %s", (seed.F_HOLM,)) == "en"


def test_set_locale_child_does_not_change_family(make_app, seeded):
    client = make_app().test_client()
    login_as(client, "child-ida")
    assert post(client, "/api/locale", {"locale": "en"}).status_code == 200
    assert client.get("/api/me").get_json()["locale"] == "en"
    with db.conn() as c:
        assert db.value(c, "SELECT locale FROM family WHERE id = %s", (seed.F_HOLM,)) == "da"


def test_set_locale_invalid(client, seeded):
    r = post(client, "/api/locale", {"locale": "de"})
    assert r.status_code == 400
    assert r.get_json() == {"error": "invalid_locale", "message": "errors.invalid_locale"}


def test_dev_personas_listed(client, seeded):
    personas = client.get("/dev/login-as").get_json()["personas"]
    keys = {p["key"] for p in personas}
    assert {
        "parent-anna",
        "parent-bo",
        "child-ida",
        "child-noah",
        "child-solo-ella",
        "parent-solo",
        "youth-in-family",
        "youth-alone",
        "parent-paused",
        "trainer-tom",
        "admin-alice",
    } <= keys


def test_unknown_api_path_is_json_404(client, seeded):
    r = client.get("/api/nope")
    assert r.status_code == 404 and r.get_json()["error"] == "not_found"


def test_cookie_locale_beats_family_locale_for_guardian(make_app, seeded):
    client = make_app().test_client()
    login_as(client, "parent-anna")  # family locale da
    client.set_cookie("vp_locale", "en")
    assert client.get("/api/me").get_json()["locale"] == "en"


def test_no_cookie_uses_family_locale_and_sets_cookie(make_app, seeded):
    client = make_app().test_client()
    login_as(client, "parent-anna")
    client.delete_cookie("vp_locale")
    r = client.get("/api/me")
    assert r.get_json()["locale"] == "da"
    assert any(h.startswith("vp_locale=da") for h in r.headers.getlist("Set-Cookie"))


def test_child_cookie_locale_unchanged_behaviour(make_app, seeded):
    client = make_app().test_client()
    login_as(client, "child-ida")
    client.set_cookie("vp_locale", "en")
    assert client.get("/api/me").get_json()["locale"] == "en"
