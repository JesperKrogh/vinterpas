"""days_trained / active_days_total on /api/home sailors (guided-training plan)."""

from tests.conftest import post
from tests.integration.core_helpers import new_client, require_stats, second_client, send, session_body
from vinterpas import db, seed


def _clean():
    with db.conn() as c:
        c.execute("DELETE FROM session_log")  # cascades to session_participant


def _sailor(client, pid):
    return next(s for s in client.get("/api/home").get_json()["sailors"] if s["participant_id"] == pid)


def test_home_days_trained_counts_only_sessions_the_sailor_was_in(make_app, seeded):
    require_stats()
    bo = new_client(make_app, "parent-bo")
    _clean()
    post(bo, "/api/sessions", session_body([seed.P_NOAH], day="2026-12-18"))
    post(bo, "/api/sessions", session_body([seed.P_FREJA], day="2026-12-17"))
    home = bo.get("/api/home").get_json()
    assert home["week"]["first_day"] and home["week"]["last_day"]
    assert _sailor(bo, seed.P_NOAH)["days_trained"] == ["2026-12-18"]
    assert _sailor(bo, seed.P_FREJA)["days_trained"] == ["2026-12-17"]
    assert _sailor(bo, seed.P_NOAH)["active_days_total"] == 1


def test_home_days_trained_two_sessions_same_day_is_one_day_and_undo_removes_it(make_app, seeded):
    require_stats()
    bo = new_client(make_app, "parent-bo")
    _clean()
    post(bo, "/api/sessions", session_body([seed.P_NOAH]))
    sid = post(bo, "/api/sessions", session_body([seed.P_NOAH], kind="B")).get_json()["session"]["id"]
    noah = _sailor(bo, seed.P_NOAH)
    assert noah["days_trained"] == ["2026-12-18"] and noah["active_days_total"] == 1
    assert noah["sessions"] == 2
    post(bo, "/api/sessions", session_body([seed.P_NOAH], day="2026-12-17"))
    assert _sailor(bo, seed.P_NOAH)["days_trained"] == ["2026-12-17", "2026-12-18"]
    # undo the 18th (both sessions that day are needed to remove the day)
    first = next(
        s["id"]
        for s in bo.get("/api/sessions").get_json()["sessions"]
        if s["id"] != sid and s["performed_on"] == "2026-12-18"
    )
    send(bo, "delete", f"/api/sessions/{sid}")
    assert _sailor(bo, seed.P_NOAH)["days_trained"] == ["2026-12-17", "2026-12-18"]
    send(bo, "delete", f"/api/sessions/{first}")
    assert _sailor(bo, seed.P_NOAH)["days_trained"] == ["2026-12-17"]
    assert _sailor(bo, seed.P_NOAH)["active_days_total"] == 1


def test_home_days_trained_child_view_has_the_fields(make_app, seeded):
    require_stats()
    bo = new_client(make_app, "parent-bo")
    _clean()
    post(bo, "/api/sessions", session_body([seed.P_NOAH]))
    noah = second_client(bo, "child-noah")
    me = noah.get("/api/home").get_json()["sailors"][0]
    assert me["days_trained"] == ["2026-12-18"] and me["active_days_total"] == 1


def test_home_days_trained_merged_week_covers_both_iso_weeks(make_app, seeded):
    require_stats()
    bo = new_client(make_app, "parent-bo", fake_now="2027-01-04T17:00:00+01:00")
    _clean()
    for day in ("2026-12-28", "2027-01-03", "2027-01-04"):
        assert post(bo, "/api/sessions", session_body([seed.P_NOAH], day=day)).status_code in (200, 201)
    home = bo.get("/api/home").get_json()
    assert (home["week"]["first_day"], home["week"]["last_day"]) == ("2026-12-28", "2027-01-05")
    assert _sailor(bo, seed.P_NOAH)["days_trained"] == ["2026-12-28", "2027-01-03", "2027-01-04"]


def test_home_days_trained_active_days_total_spans_tours(make_app, seeded):
    require_stats()
    bo = new_client(make_app, "parent-bo", fake_now="2027-01-12T17:00:00+01:00")
    _clean()
    with db.conn() as c:  # a pilot-tour day written directly (backfill window would refuse it now)
        for i, day in enumerate(("2026-12-20", "2026-12-22")):
            sid = f"00000000-0000-4000-8000-00000000000{i + 1}"
            c.execute(
                "INSERT INTO session_log (id, family_id, performed_on, iso_year, iso_week, kind, fun, "
                "logged_by_participant, logged_via, is_joint) "
                "SELECT %s, family_id, %s, 2026, 52, 'A', NULL, id, 'sso', false FROM participant WHERE id = %s",
                (sid, day, seed.P_NOAH),
            )
            c.execute(
                "INSERT INTO session_participant (session_id, participant_id) VALUES (%s, %s)", (sid, seed.P_NOAH)
            )
    post(bo, "/api/sessions", session_body([seed.P_NOAH], day="2027-01-11"))
    noah = _sailor(bo, seed.P_NOAH)
    assert noah["active_days_total"] == 3 and noah["days_trained"] == ["2027-01-11"]
