"""Logging, listing and undoing sessions: idempotent sync, R1/R2b/T1, joint sessions, undo (ADR-009)."""

import threading
import uuid
from datetime import timedelta

import pytest

from tests.conftest import post
from tests.integration.core_helpers import (
    count,
    new_client,
    require_badges,
    require_stats,
    second_client,
    send,
    session_body,
)
from vinterpas import clock, db, seed


def test_same_uuid_three_times_gives_one_row(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    body = session_body([seed.P_IDA, seed.P_ANNA], day="2026-12-17")
    answers = [post(parent, "/api/sessions", body) for _ in range(3)]
    assert [r.status_code for r in answers] == [201, 200, 200]
    assert answers[1].get_json()["duplicate"] is True
    assert answers[1].get_json()["celebration"] == {"goal_reached": [], "new_badges": []}
    assert count("SELECT count(*) FROM session_log WHERE id = %s", body["id"]) == 1
    assert count("SELECT count(*) FROM session_participant WHERE session_id = %s", body["id"]) == 2


def test_concurrent_resends_of_one_uuid_give_one_row(make_app, seeded):
    app = make_app(fake_now="2026-12-18T17:00:00+01:00")
    body = session_body([seed.P_IDA, seed.P_ANNA], day="2026-12-17")
    codes: list[int] = []

    def go():
        c = app.test_client()
        post(c, "/dev/login-as", {"persona": "parent-anna"})
        codes.append(post(c, "/api/sessions", body).status_code)

    threads = [threading.Thread(target=go) for _ in range(4)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    assert sorted(codes) == [200, 200, 200, 201]
    assert count("SELECT count(*) FROM session_log WHERE id = %s", body["id"]) == 1


def test_someone_elses_uuid_is_a_conflict_and_leaks_nothing(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    bo = second_client(anna, "parent-bo")
    theirs = "50000000-0000-4000-8000-000000000002"  # seeded Berg session
    r = post(bo, "/api/sessions", session_body([seed.P_NOAH]) | {"id": theirs})
    assert r.status_code == 200  # Bo's own family: replay
    r = post(anna, "/api/sessions", session_body([seed.P_IDA]) | {"id": theirs})
    assert r.status_code == 409 and r.get_json()["error"] == "id_conflict"


def test_server_computes_week_and_joint(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    solo = post(parent, "/api/sessions", session_body([seed.P_IDA], day="2026-12-17")).get_json()["session"]
    joint = post(parent, "/api/sessions", session_body([seed.P_IDA, seed.P_ANNA], day="2026-12-18")).get_json()[
        "session"
    ]
    assert (solo["iso_year"], solo["iso_week"], solo["is_joint"]) == (2026, 51, False)
    assert joint["is_joint"] is True
    assert solo["logged_by"]["nickname"] == "Anna" and solo["logged_via"] == "sso"
    # A lying client cannot set the computed fields.
    forged = session_body([seed.P_IDA], day="2026-12-17", is_joint=True, iso_week=1, logged_by_participant=seed.P_FAR)
    row = post(parent, "/api/sessions", forged).get_json()["session"]
    assert row["is_joint"] is False and row["iso_week"] == 51 and row["logged_by"]["nickname"] == "Anna"


def test_joint_session_two_siblings_and_a_parent(make_app, seeded):
    """Spec 12: every sibling gets the session, the parent is only a participant, the week is joint."""
    bo = new_client(make_app, "parent-bo")
    body = session_body([seed.P_NOAH, seed.P_FREJA, seed.P_BO], day="2026-12-18", kind="B")
    r = post(bo, "/api/sessions", body)
    assert r.status_code == 201
    s = r.get_json()["session"]
    assert s["is_joint"] is True
    assert {p["nickname"] for p in s["participants"]} == {"Noah", "Freja", "Bo"}
    with db.conn() as c:
        per = {
            r["nickname"]: r["n"]
            for r in db.all(
                c,
                "SELECT p.nickname, count(*) AS n FROM session_participant sp "
                "JOIN session_log l ON l.id = sp.session_id "
                "JOIN participant p ON p.id = sp.participant_id WHERE l.iso_week = 51 AND l.family_id = %s "
                "AND l.deleted_at IS NULL GROUP BY p.nickname",
                (seed.F_BERG,),
            )
        }
    # Seed: Noah 2 (joint 16.12 + micro 17.12), Freja 1, Bo 1 -> plus this joint session.
    assert per == {"Noah": 3, "Freja": 2, "Bo": 2}


def test_goal_reached_celebrated_exactly_once(make_app, seeded):
    ida = new_client(make_app, "child-ida")  # Ida has 1 seeded session this week
    first = post(ida, "/api/sessions", session_body([seed.P_IDA], day="2026-12-18", kind="micro")).get_json()
    assert first["celebration"]["goal_reached"] == [seed.P_IDA]
    second = post(ida, "/api/sessions", session_body([seed.P_IDA], day="2026-12-18", kind="micro")).get_json()
    assert second["celebration"]["goal_reached"] == []  # the 3rd session is not a new goal


def test_celebration_has_new_badges_when_scoring_is_ready(make_app, seeded):
    require_badges()
    ida = new_client(make_app, "child-ida")
    r = post(ida, "/api/sessions", session_body([seed.P_IDA], day="2026-12-18")).get_json()
    assert isinstance(r["celebration"]["new_badges"], list)


def test_child_must_take_part_in_what_they_log(make_app, seeded):
    ida = new_client(make_app, "child-ida")
    r = post(ida, "/api/sessions", session_body([seed.P_ANNA]))
    assert r.status_code == 403 and r.get_json()["error"] == "must_take_part"
    # ... but may mark family members as taking part, which makes it a joint session.
    r = post(ida, "/api/sessions", session_body([seed.P_IDA, seed.P_FAR]))
    assert r.status_code == 201
    s = r.get_json()["session"]
    assert s["is_joint"] is True and s["logged_via"] == "child_device" and s["logged_by"]["nickname"] == "Ida"


def test_cannot_log_for_another_familys_participants(make_app, seeded):
    for persona, mine in (("parent-anna", seed.P_IDA), ("child-ida", seed.P_IDA)):
        client = new_client(make_app, persona)
        r = post(client, "/api/sessions", session_body([mine, seed.P_NOAH]))
        assert r.status_code == 400 and r.get_json()["error"] == "invalid_participants"


def test_youth_logs_for_themselves_and_family(make_app, seeded):
    magnus = new_client(make_app, "youth-in-family")
    assert post(magnus, "/api/sessions", session_body([seed.P_KAREN])).status_code == 403
    r = post(magnus, "/api/sessions", session_body([seed.P_MAGNUS, seed.P_KAREN]))
    assert r.status_code == 201 and r.get_json()["session"]["is_joint"] is True


@pytest.mark.parametrize(
    ("body", "error"),
    [
        ({"id": "nope"}, "invalid_id"),
        ({"kind": "yoga"}, "invalid_kind"),
        ({"kind": "A", "long_base": "A"}, "invalid_long_base"),
        ({"kind": "long", "long_base": "C"}, "invalid_long_base"),
        ({"fun": 4}, "invalid_fun"),
        ({"performed_on": "18-12-2026"}, "invalid_date"),
        ({"participant_ids": []}, "invalid_participants"),
        ({"participant_ids": ["x"]}, "invalid_participants"),
        ({"performed_on": "2026-12-19"}, "future_date"),
    ],
)
def test_validation(make_app, seeded, body, error):
    parent = new_client(make_app, "parent-anna")
    r = post(parent, "/api/sessions", session_body([seed.P_IDA]) | body)
    assert r.status_code == 400 and r.get_json()["error"] == error


def test_long_session_keeps_its_base(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    s = post(parent, "/api/sessions", session_body([seed.P_IDA], kind="long", long_base="B", fun=3)).get_json()[
        "session"
    ]
    assert (s["kind"], s["long_base"], s["fun"]) == ("long", "B", 3)


def test_at_most_seven_days_back_after_the_backfill_window(make_app, seeded):
    # Ven Rundt: backfill_until = 30.12. On 31.12. only 24.12. and later is allowed (R1).
    parent = new_client(make_app, "parent-anna", fake_now="2026-12-31T12:00:00+01:00")
    assert post(parent, "/api/sessions", session_body([seed.P_IDA], day="2026-12-24")).status_code == 201
    r = post(parent, "/api/sessions", session_body([seed.P_IDA], day="2026-12-23"))
    assert r.status_code == 400 and r.get_json()["error"] == "too_old"


def test_backfill_until_allows_back_to_the_tour_start(make_app, seeded):
    # Sjælland Rundt starts 10.1.; backfill_until = 24.1. so on 20.1. the 10.1. is fine, on 26.1. it is not.
    parent = new_client(make_app, "parent-anna", fake_now="2027-01-20T12:00:00+01:00")
    assert post(parent, "/api/sessions", session_body([seed.P_IDA], day="2027-01-10")).status_code == 201
    late = new_client(make_app, "parent-anna", fake_now="2027-01-26T12:00:00+01:00")
    r = post(late, "/api/sessions", session_body([seed.P_IDA], day="2027-01-10"))
    assert r.status_code == 400 and r.get_json()["error"] == "too_old"
    assert post(late, "/api/sessions", session_body([seed.P_IDA], day="2027-01-19")).status_code == 201


def test_r1_offline_session_is_judged_against_the_day_it_was_logged(make_app, seeded):
    # ADR-016: logged offline on 4.1. for 2.1., synced in the harbour stay on 9.1. -> kept.
    parent = new_client(make_app, "parent-anna", fake_now="2027-01-09T12:00:00+01:00")
    body = {**session_body([seed.P_IDA], day="2027-01-02"), "logged_on": "2027-01-04"}
    assert post(parent, "/api/sessions", body).status_code == 201
    # Without logged_on the same session would be refused (harbour stay, T1).
    r = post(parent, "/api/sessions", session_body([seed.P_IDA], day="2027-01-02"))
    assert r.status_code == 409 and r.get_json()["error"] == "harbour_stay"
    # 7 days back from the logged day still applies (R1).
    r = post(parent, "/api/sessions", {**session_body([seed.P_IDA], day="2026-12-27"), "logged_on": "2027-01-04"})
    assert r.status_code == 400 and r.get_json()["error"] == "too_old"
    # Not after the logged day.
    r = post(parent, "/api/sessions", {**session_body([seed.P_IDA], day="2027-01-05"), "logged_on": "2027-01-04"})
    assert r.status_code == 400 and r.get_json()["error"] == "future_date"


@pytest.mark.parametrize("logged_on", ["2027-02-01", "2026-12-20", "nonsense", 20270104])
def test_r1_untrusted_logged_on_falls_back_to_today(make_app, seeded, logged_on):
    # Future, more than 14 days ago, or malformed: judged against today (9.1. = harbour stay).
    parent = new_client(make_app, "parent-anna", fake_now="2027-01-09T12:00:00+01:00")
    r = post(parent, "/api/sessions", {**session_body([seed.P_IDA], day="2027-01-02"), "logged_on": logged_on})
    assert r.status_code == 409 and r.get_json()["error"] == "harbour_stay"


def test_no_logging_in_harbour_stay_or_outside_tours(make_app, seeded):
    harbour = new_client(make_app, "parent-anna", fake_now="2027-01-07T12:00:00+01:00")
    r = post(harbour, "/api/sessions", session_body([seed.P_IDA], day="2027-01-07"))
    assert r.status_code == 409 and r.get_json()["error"] == "no_tour_on_date"
    # T1: back-dating into Ven Rundt's last week must not work either while the fleet is in harbour
    r = post(harbour, "/api/sessions", session_body([seed.P_IDA], day="2027-01-05"))
    assert r.status_code == 409 and r.get_json()["error"] == "harbour_stay"
    before = new_client(make_app, "parent-anna")
    r = post(before, "/api/sessions", session_body([seed.P_IDA], day="2026-12-10"))
    assert r.status_code == 409 and r.get_json()["error"] == "no_tour_on_date"


def test_paused_family_cannot_log(make_app, seeded):
    peter = new_client(make_app, "parent-paused")
    r = post(peter, "/api/sessions", session_body([seed.P_LIVA]))
    assert r.status_code == 409 and r.get_json()["error"] == "family_not_active"


def test_enrolment_pilot_needs_it_open_tour_creates_it(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    with db.conn() as c:
        c.execute("DELETE FROM tour_enrollment WHERE family_id = %s", (seed.F_HOLM,))
        c.execute("UPDATE tour SET invite_only = true WHERE id = %s", (seed.TOUR_VEN,))  # opt-in flag (ADR-024)
    r = post(parent, "/api/sessions", session_body([seed.P_IDA]))
    assert r.status_code == 403 and r.get_json()["error"] == "not_enrolled"
    sj = new_client(make_app, "parent-anna", fake_now="2027-01-12T12:00:00+01:00")
    assert post(sj, "/api/sessions", session_body([seed.P_IDA], day="2027-01-12")).status_code == 201
    assert (
        count("SELECT count(*) FROM tour_enrollment WHERE family_id = %s AND tour_id = %s", seed.F_HOLM, seed.TOUR_SJ)
        == 1
    )


def test_anonymous_and_unonboarded(make_app, seeded):
    anon = make_app().test_client()
    assert post(anon, "/api/sessions", session_body([seed.P_IDA])).status_code == 401
    assert anon.get("/api/sessions").status_code == 401
    nina = new_client(make_app, "parent-new")
    r = post(nina, "/api/sessions", session_body([seed.P_IDA]))
    assert r.status_code == 409 and r.get_json()["error"] == "needs_onboarding"


# ── Listing ──────────────────────────────────────────────────────────────────


def test_list_week_for_guardian_and_child(make_app, seeded):
    bo = new_client(make_app, "parent-bo")
    listed = bo.get("/api/sessions").get_json()
    assert listed["week"]["seq"] == 1 and listed["week"]["label"] == "Uge 51"
    assert len(listed["sessions"]) == 2  # two seeded Berg sessions this week
    first = listed["sessions"][0]
    assert first["logged_by"]["nickname"] and "can_undo" in first and first["participants"]
    freja = second_client(bo, "child-noah")
    mine = freja.get("/api/sessions").get_json()["sessions"]
    assert {s["id"] for s in mine} == {s["id"] for s in listed["sessions"]}  # Noah is in both
    assert bo.get("/api/sessions?week_seq=2").get_json()["sessions"] == []
    assert bo.get("/api/sessions?week_seq=99").status_code == 404
    assert bo.get("/api/sessions?week_seq=x").status_code == 400


def test_child_sees_only_sessions_they_are_in(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    post(anna, "/api/sessions", session_body([seed.P_ANNA, seed.P_FAR]))  # Ida is not in this one
    ida = second_client(anna, "child-ida")
    sessions = ida.get("/api/sessions").get_json()["sessions"]
    assert sessions and all(seed.P_IDA in s["participant_ids"] for s in sessions)
    assert len(anna.get("/api/sessions").get_json()["sessions"]) == len(sessions) + 1


# ── Undo (ADR-009) ───────────────────────────────────────────────────────────


def _age(session_id: str, **delta) -> None:
    with db.conn() as c:
        c.execute(
            "UPDATE session_log SET created_at = %s WHERE id = %s", (clock.now() - timedelta(**delta), session_id)
        )


def test_guardian_undo_within_seven_days(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    sid = post(anna, "/api/sessions", session_body([seed.P_IDA])).get_json()["session"]["id"]
    _age(sid, days=6)
    assert send(anna, "delete", f"/api/sessions/{sid}").status_code == 200
    assert send(anna, "delete", f"/api/sessions/{sid}").status_code == 200  # twice is fine
    assert sid not in {s["id"] for s in anna.get("/api/sessions").get_json()["sessions"]}
    # A late re-sync of the same uuid never brings it back.
    again = post(anna, "/api/sessions", session_body([seed.P_IDA]) | {"id": sid})
    assert again.status_code == 200
    assert count("SELECT count(*) FROM session_log WHERE id = %s AND deleted_at IS NULL", sid) == 0


def test_guardian_cannot_undo_after_seven_days(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    sid = post(anna, "/api/sessions", session_body([seed.P_IDA])).get_json()["session"]["id"]
    _age(sid, days=8)
    r = send(anna, "delete", f"/api/sessions/{sid}")
    assert r.status_code == 403 and r.get_json()["error"] == "undo_not_allowed"


def test_child_undoes_only_their_own_log_within_24_hours(make_app, seeded):
    ida = new_client(make_app, "child-ida")
    mine = post(ida, "/api/sessions", session_body([seed.P_IDA])).get_json()["session"]
    assert mine["can_undo"] is True
    _age(mine["id"], hours=25)
    r = send(ida, "delete", f"/api/sessions/{mine['id']}")
    assert r.status_code == 403
    fresh = post(ida, "/api/sessions", session_body([seed.P_IDA])).get_json()["session"]
    assert send(ida, "delete", f"/api/sessions/{fresh['id']}").status_code == 200
    # Seeded: Anna logged Ida's session on the 16th. Ida can see it, but not undo it.
    seeded_one = "50000000-0000-4000-8000-000000000001"
    listed = {s["id"]: s for s in ida.get("/api/sessions").get_json()["sessions"]}
    assert listed[seeded_one]["can_undo"] is False
    assert send(ida, "delete", f"/api/sessions/{seeded_one}").status_code == 403


def test_cannot_undo_other_families_sessions(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    assert send(anna, "delete", "/api/sessions/50000000-0000-4000-8000-000000000002").status_code == 404
    assert send(anna, "delete", "/api/sessions/not-a-uuid").status_code == 404


@pytest.mark.parametrize("persona", ["parent-anna", "child-ida"])
def test_undo_needs_csrf(make_app, seeded, persona):
    client = new_client(make_app, persona)
    assert client.delete("/api/sessions/50000000-0000-4000-8000-000000000001").status_code == 403


def test_home_after_logging_when_scoring_is_ready(make_app, seeded):
    require_stats()
    ida = new_client(make_app, "child-ida")
    post(ida, "/api/sessions", session_body([seed.P_IDA]))
    home = ida.get("/api/home").get_json()
    assert [s["participant_id"] for s in home["sailors"]] == [seed.P_IDA]
    assert home["sailors"][0]["sessions"] == 2 and uuid.UUID(home["viewer"]["participant_id"])


def test_independent_youth_is_hidden_from_family_sessions(make_app, seeded):
    """Spec 2.4/2.5: a youth who chose "Træn selvstændigt" (shares_with_family=false) logs alone,
    can't be marked by the family, and their sessions and name never reach the family."""
    with db.conn() as c:
        db.execute(c, "UPDATE participant SET shares_with_family = false WHERE id = %s", (seed.P_MAGNUS,))
    magnus = new_client(make_app, "youth-in-family")
    karen = second_client(magnus, "parent-karen")

    own = session_body([seed.P_MAGNUS], day="2026-12-17")
    assert post(magnus, "/api/sessions", own).status_code == 201
    # the youth can't pull the family into a session, and the family can't mark the youth
    assert post(magnus, "/api/sessions", session_body([seed.P_MAGNUS, seed.P_KAREN])).status_code == 400
    assert post(karen, "/api/sessions", session_body([seed.P_KAREN, seed.P_MAGNUS])).status_code == 400

    listing = karen.get("/api/sessions")
    assert listing.status_code == 200
    text = listing.get_data(as_text=True)
    assert own["id"] not in text and seed.P_MAGNUS not in text and "Magnus" not in text
    assert send(karen, "delete", f"/api/sessions/{own['id']}").status_code == 404
    # the youth still sees their own session
    assert own["id"] in magnus.get("/api/sessions").get_data(as_text=True)


def test_no_undo_in_harbour_stay(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    sid = post(parent, "/api/sessions", session_body([seed.P_IDA])).get_json()["session"]["id"]
    harbour = new_client(make_app, "parent-anna", fake_now="2027-01-07T12:00:00+01:00")
    r = send(harbour, "delete", f"/api/sessions/{sid}")
    assert r.status_code == 409 and r.get_json()["error"] == "harbour_stay"
