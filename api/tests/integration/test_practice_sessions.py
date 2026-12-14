"""ADR-021 prøvepas: sessions before the FIRST tour (T1 note). They are saved like any session, count in
Træningsdage, and give no points, streak, joker, badges, sea miles or crew score. Harbour stays between
tours stay closed."""

from datetime import date, datetime

from tests.conftest import post
from tests.integration.core_helpers import new_client, require_stats, second_client, send, session_body
from vinterpas import clock, db, jobs, reminders, seed

BEFORE = "2026-12-14T17:30:00+01:00"  # Monday; Ven Rundt starts 16.12 (the first tour)


def _clean():
    with db.conn() as c:
        c.execute("DELETE FROM session_log")
        c.execute("DELETE FROM badge_award")


def _count(sql, *args):
    with db.conn() as c:
        return int(db.value(c, sql, args) or 0)


def test_T1_practice_session_is_accepted_before_the_first_tour(make_app, seeded):
    parent = new_client(make_app, "parent-anna", fake_now=BEFORE)
    _clean()
    enrolled = _count("SELECT count(*) FROM tour_enrollment")
    body = session_body([seed.P_IDA, seed.P_ANNA], day="2026-12-13")
    r = post(parent, "/api/sessions", body)
    assert r.status_code == 201
    assert _count("SELECT count(*) FROM tour_enrollment") == enrolled  # a prøvepas doesn't enrol
    assert r.get_json()["celebration"] == {"goal_reached": [], "new_badges": [], "practice": True}
    assert _count("SELECT count(*) FROM session_log WHERE id = %s", body["id"]) == 1
    # Idempotent, as always.
    assert post(parent, "/api/sessions", body).status_code == 200
    assert _count("SELECT count(*) FROM session_log WHERE id = %s", body["id"]) == 1


def test_T1_practice_limits_future_and_too_old(make_app, seeded):
    parent = new_client(make_app, "parent-anna", fake_now=BEFORE)
    _clean()
    r = post(parent, "/api/sessions", session_body([seed.P_IDA], day="2026-12-15"))
    assert r.status_code == 400 and r.get_json()["error"] == "future_date"
    r = post(parent, "/api/sessions", session_body([seed.P_IDA], day="2026-12-06"))
    assert r.status_code == 400 and r.get_json()["error"] == "too_old"
    assert post(parent, "/api/sessions", session_body([seed.P_IDA], day="2026-12-07")).status_code == 201


def test_T1_harbour_stay_between_tours_is_still_closed(make_app, seeded):
    parent = new_client(make_app, "parent-anna", fake_now="2027-01-07T12:00:00+01:00")
    r = post(parent, "/api/sessions", session_body([seed.P_IDA], day="2027-01-07"))
    assert r.status_code == 409 and r.get_json()["error"] == "no_tour_on_date"
    r = post(parent, "/api/sessions", session_body([seed.P_IDA], day="2027-01-05"))
    assert r.status_code == 409 and r.get_json()["error"] == "harbour_stay"


def test_T1_practice_session_synced_after_the_tour_started_is_judged_by_logged_on(make_app, seeded):
    parent = new_client(make_app, "parent-anna")  # today is 18.12, the tour runs
    _clean()
    body = session_body([seed.P_IDA], day="2026-12-14", logged_on="2026-12-14")
    r = post(parent, "/api/sessions", body)
    assert r.status_code == 201 and r.get_json()["celebration"]["practice"] is True


def test_T1_practice_sessions_give_no_badges_points_or_chart(make_app, seeded):
    require_stats()
    parent = new_client(make_app, "parent-anna", fake_now=BEFORE)
    _clean()
    for kind in ("A", "long"):
        body = session_body([seed.P_IDA, seed.P_ANNA], day="2026-12-14", kind=kind)
        assert post(parent, "/api/sessions", body).status_code == 201
    with db.conn() as c:
        assert jobs.award_badges_after_session(c, body["id"]) == []
    assert _count("SELECT count(*) FROM badge_award") == 0
    weeks, miles = _count("SELECT count(*) FROM sailor_week"), _count("SELECT count(*) FROM club_progress")
    home = parent.get("/api/home").get_json()
    ida = next(s for s in home["sailors"] if s["participant_id"] == seed.P_IDA)
    assert home["mode"] == "before_first_tour" and home["week"] is None and home["chart"] is None
    assert ida["sessions"] == 0 and ida["streak"] == 0 and ida["weeks_total"] == 0 and ida["joker"] is None
    assert ida["active_days_total"] == 1 and ida["days_trained"] == ["2026-12-14"]  # Træningsdage count it
    assert home["practice"] == {"first_day": "2026-12-14", "last_day": "2026-12-20"}
    assert (_count("SELECT count(*) FROM sailor_week"), _count("SELECT count(*) FROM club_progress")) == (weeks, miles)


def test_T1_first_session_badge_waits_for_the_first_real_tour_session(make_app, seeded):
    parent = new_client(make_app, "parent-anna", fake_now=BEFORE)
    _clean()
    post(parent, "/api/sessions", session_body([seed.P_IDA], day="2026-12-14"))
    tour_parent = new_client(make_app, "parent-anna")  # 18.12, in the tour
    r = post(tour_parent, "/api/sessions", session_body([seed.P_IDA], day="2026-12-18"))
    keys = {b["key"] for b in r.get_json()["celebration"]["new_badges"]}
    assert "first_session" in keys and "comeback" not in keys
    home = tour_parent.get("/api/home").get_json()
    assert {"key": "home.notice.tour_started", "name": "Ven Rundt"} in home["notices"]
    ida = next(s for s in home["sailors"] if s["participant_id"] == seed.P_IDA)
    assert ida["sessions"] == 1 and ida["active_days_total"] == 2


def test_T1_practice_week_list_and_undo(make_app, seeded):
    parent = new_client(make_app, "parent-anna", fake_now=BEFORE)
    _clean()
    sid = post(parent, "/api/sessions", session_body([seed.P_IDA], day="2026-12-14")).get_json()["session"]["id"]
    post(parent, "/api/sessions", session_body([seed.P_IDA], day="2026-12-10"))  # previous week: not listed
    listed = parent.get("/api/sessions").get_json()
    assert [s["id"] for s in listed["sessions"]] == [sid]
    assert send(parent, "delete", f"/api/sessions/{sid}").status_code == 200
    assert parent.get("/api/sessions").get_json()["sessions"] == []


def test_T1_child_device_can_log_a_practice_session(make_app, seeded):
    parent = new_client(make_app, "parent-anna", fake_now=BEFORE)
    _clean()
    ida = second_client(parent, "child-ida")
    assert post(ida, "/api/sessions", session_body([seed.P_IDA], day="2026-12-14")).status_code == 201
    home = ida.get("/api/home").get_json()
    assert home["sailors"][0]["active_days_total"] == 1


def test_practice_sessions_never_enter_a_week_close(make_app, seeded):
    parent = new_client(make_app, "parent-anna", fake_now=BEFORE)
    _clean()
    post(parent, "/api/sessions", session_body([seed.P_IDA], day="2026-12-14"))
    with db.conn() as c:
        jobs.close_week(c, seed.TOUR_VEN, 1)
        row = db.one(c, "SELECT sessions FROM sailor_week WHERE participant_id = %s AND week_seq = 1", (seed.P_IDA,))
    assert row is None or row["sessions"] == 0


def test_reminders_are_not_sent_before_the_first_tour(make_app, seeded):
    new_client(make_app, "parent-anna", fake_now=BEFORE)
    with db.conn() as c:
        assert reminders._current_week(c, date(2026, 12, 14)) is None
        assert reminders.due_reminders(c, datetime(2026, 12, 14, 17, 35, tzinfo=clock.TZ)) == []


def test_T1_tour_started_notice_ignores_sessions_inside_other_tours(make_app, seeded):
    parent = new_client(make_app, "parent-anna", fake_now="2027-01-11T12:00:00+01:00")  # Sjælland Rundt week 1
    _clean()
    post_ven = new_client(make_app, "parent-anna", fake_now="2026-12-18T12:00:00+01:00")
    assert post(post_ven, "/api/sessions", session_body([seed.P_IDA], day="2026-12-18")).status_code == 201
    home = parent.get("/api/home").get_json()
    assert not [n for n in home["notices"] if n["key"] == "home.notice.tour_started"]


def test_T1_first_tour_day_boundary_and_harbour_stay_with_logged_on(make_app, seeded):
    parent = new_client(make_app, "parent-anna", fake_now="2026-12-16T12:00:00+01:00")  # tour has started
    r = post(parent, "/api/sessions", session_body([seed.P_IDA], day="2026-12-15"))
    assert r.status_code == 409 and r.get_json()["error"] == "no_tour_on_date"
    r = post(parent, "/api/sessions", session_body([seed.P_IDA], day="2026-12-15", logged_on="2026-12-16"))
    assert r.status_code == 409 and r.get_json()["error"] == "no_tour_on_date"
    stay = new_client(make_app, "parent-anna", fake_now="2027-01-09T12:00:00+01:00")
    r = post(stay, "/api/sessions", session_body([seed.P_IDA], day="2027-01-07", logged_on="2027-01-08"))
    assert r.status_code == 409 and r.get_json()["error"] == "no_tour_on_date"


def test_S7_practice_session_does_not_make_a_comeback(make_app, seeded):
    parent = new_client(make_app, "parent-anna", fake_now=BEFORE)
    _clean()
    post(parent, "/api/sessions", session_body([seed.P_IDA], day="2026-12-14"))
    later = new_client(make_app, "parent-anna", fake_now="2026-12-22T12:00:00+01:00")  # week 2, week 1 empty
    r = post(later, "/api/sessions", session_body([seed.P_IDA], day="2026-12-22"))
    assert r.status_code == 201
    assert "comeback" not in {b["key"] for b in r.get_json()["celebration"]["new_badges"]}


def test_R2b_child_must_take_part_in_a_practice_session(make_app, seeded):
    parent = new_client(make_app, "parent-anna", fake_now=BEFORE)
    ida = second_client(parent, "child-ida")
    r = post(ida, "/api/sessions", session_body([seed.P_ANNA], day="2026-12-14"))
    assert r.status_code == 403 and r.get_json()["error"] == "must_take_part"


def test_T1_practice_week_dots_for_others(make_app, seeded):
    parent = new_client(make_app, "parent-anna", fake_now=BEFORE)
    _clean()
    post(parent, "/api/sessions", session_body([seed.P_IDA, seed.P_ANNA], day="2026-12-14"))
    ida = second_client(parent, "child-ida")
    others = ida.get("/api/home").get_json()["others"]
    anna = next(o for o in others if o["participant_id"] == seed.P_ANNA)
    assert anna["trained_this_week"] is True
