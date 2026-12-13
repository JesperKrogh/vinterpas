"""/api/home, /api/chart, /api/badges (who may ask; payloads once scoring is in) and /api/content."""

from tests.conftest import post
from tests.integration.core_helpers import new_client, require_stats, second_client, send
from vinterpas import db, seed


def test_home_needs_a_family_and_a_login(make_app, seeded):
    anon = make_app().test_client()
    assert anon.get("/api/home").status_code == 401
    assert anon.get("/api/badges").status_code == 401
    assert anon.get("/api/chart").status_code == 401
    nina = new_client(make_app, "parent-new")
    r = nina.get("/api/home")
    assert r.status_code == 409 and r.get_json()["error"] == "needs_onboarding"


def test_admin_without_family_has_no_home_but_may_see_the_chart(make_app, seeded):
    alice = new_client(make_app, "admin-alice")
    assert alice.get("/api/home").status_code == 409
    assert alice.get("/api/chart").status_code in (200, 501)  # 501 while stats.chart_payload is a stub


def test_home_is_built_for_the_viewer(make_app, seeded):
    require_stats()
    bo = new_client(make_app, "parent-bo")
    home = bo.get("/api/home").get_json()
    assert home["viewer"]["kind"] == "guardian" and {s["nickname"] for s in home["sailors"]} == {"Noah", "Freja"}
    noah = second_client(bo, "child-noah")
    home = noah.get("/api/home").get_json()
    assert home["viewer"] == {"participant_id": seed.P_NOAH, "kind": "child"}
    assert [s["nickname"] for s in home["sailors"]] == ["Noah"] and home["sailors"][0]["is_viewer"] is True
    assert {o["nickname"] for o in home["others"]} >= {"Bo"}
    assert "birth_year" not in str(home) and "devices" not in str(home)


def test_badges_seen_marks_only_what_the_viewer_may_see(make_app, seeded):
    with db.conn() as c:
        c.execute("UPDATE badge_award SET seen_at = now()")  # start clean: the seed has some unseen ones
        for who, key in ((seed.P_IDA, "julefart"), (seed.P_NOAH, "julefart")):
            c.execute("INSERT INTO badge_award (participant_id, badge_key) VALUES (%s, %s)", (who, key))
        c.execute("INSERT INTO badge_award (family_id, badge_key) VALUES (%s, 'faelles_3')", (seed.F_HOLM,))
    ida = new_client(make_app, "child-ida")
    r = post(ida, "/api/badges/seen")
    assert r.status_code == 200 and r.get_json() == {"ok": True, "marked": 2}  # her own + the family's
    with db.conn() as c:
        left = db.value(c, "SELECT count(*) FROM badge_award WHERE seen_at IS NULL")
    assert left == 1  # Noah's badge is untouched
    assert post(ida, "/api/badges/seen", {"keys": "x"}).status_code == 400


def test_content_is_public_and_cacheable(make_app, seeded):
    anon = make_app().test_client()
    r = anon.get("/api/content")
    assert r.status_code == 200 and "pas" in r.get_json() and "max-age" in r.headers["Cache-Control"]
    again = anon.get("/api/content", headers={"If-None-Match": r.headers["ETag"]})
    assert again.status_code == 304
    assert send(anon, "post", "/api/content").status_code == 405
