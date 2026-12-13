"""Pilot feedback: the fun tap, the weekly question, bug reports and the final survey (spec 1b)."""

from __future__ import annotations

import uuid

import pytest

from tests.conftest import post
from tests.integration.core_helpers import count, new_client, send, session_body
from vinterpas import seed

FRIDAY = "2026-12-18T17:00:00+01:00"  # week 1 of Ven Rundt
SUNDAY_EVENING = "2026-12-20T19:00:00+01:00"
SUNDAY_NOON = "2026-12-20T12:00:00+01:00"
MONDAY = "2026-12-21T10:00:00+01:00"
TUESDAY = "2026-12-22T10:00:00+01:00"
FINAL_DAY = "2027-01-04T12:00:00+01:00"


def log_session(client, who: list[str]) -> str:
    body = session_body(who)
    r = post(client, "/api/sessions", body)
    assert r.status_code in (200, 201), r.get_json()
    return body["id"]


def test_fun_is_saved_by_the_family_children_included(make_app, seeded):
    parent = new_client(make_app, "parent-anna")
    sid = log_session(parent, [seed.P_IDA])
    child = parent.application.test_client()
    from tests.conftest import login_as

    login_as(child, "child-ida")
    r = post(child, "/api/feedback/fun", {"session_id": sid, "fun": 3})
    assert r.status_code == 200, r.get_json()
    assert count("SELECT fun FROM session_log WHERE id = %s", sid) == 3
    # A second tap simply replaces the answer.
    assert post(parent, "/api/feedback/fun", {"session_id": sid, "fun": 1}).status_code == 200
    assert count("SELECT fun FROM session_log WHERE id = %s", sid) == 1


@pytest.mark.parametrize("fun", [0, 4, "2", None, True])
def test_fun_must_be_one_to_three(make_app, seeded, fun):
    parent = new_client(make_app, "parent-anna")
    sid = log_session(parent, [seed.P_IDA])
    assert post(parent, "/api/feedback/fun", {"session_id": sid, "fun": fun}).status_code == 400


def test_fun_on_another_familys_session_is_not_found(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    sid = log_session(anna, [seed.P_IDA])
    bo = new_client(make_app, "parent-bo")
    assert post(bo, "/api/feedback/fun", {"session_id": sid, "fun": 2}).status_code == 404
    assert post(bo, "/api/feedback/fun", {"session_id": str(uuid.uuid4()), "fun": 2}).status_code == 404


def test_fun_r2b_child_only_on_own_sessions(make_app, seeded):
    """R2b/spec 2.5: a child may only rate sessions they took part in; any other family session is a 404."""
    from tests.conftest import login_as

    anna = new_client(make_app, "parent-anna")
    sid = log_session(anna, [seed.P_FAR])  # Ida was not there
    ida = anna.application.test_client()
    login_as(ida, "child-ida")
    assert post(ida, "/api/feedback/fun", {"session_id": sid, "fun": 3}).status_code == 404
    assert count("SELECT count(*) FROM session_log WHERE id = %s AND fun IS NOT NULL", sid) == 0
    assert post(anna, "/api/feedback/fun", {"session_id": sid, "fun": 2}).status_code == 200


def test_fun_spec_2_5_hidden_youth_session_is_not_found(make_app, seeded):
    """Spec 2.5: a session logged by a youth who trains independently can't be rated or probed by the family."""
    from tests.conftest import login_as
    from vinterpas import db

    with db.conn() as c:
        db.execute(c, "UPDATE participant SET shares_with_family = false WHERE id = %s", (seed.P_MAGNUS,))
    magnus = new_client(make_app, "youth-in-family")
    sid = log_session(magnus, [seed.P_MAGNUS])
    karen = magnus.application.test_client()
    login_as(karen, "parent-karen")
    assert post(karen, "/api/feedback/fun", {"session_id": sid, "fun": 1}).status_code == 404
    assert post(magnus, "/api/feedback/fun", {"session_id": sid, "fun": 1}).status_code == 200


def test_children_cannot_post_free_text_or_read_prompts(make_app, seeded):
    child = new_client(make_app, "child-ida", fake_now=SUNDAY_EVENING)
    for body in (
        {"kind": "bug", "free_text": "hej"},
        {"kind": "weekly", "choice": "nothing", "free_text": "hej"},
        {"kind": "final", "scores": {"log": 5}},
    ):
        assert post(child, "/api/feedback", body).status_code == 403
    assert child.get("/api/feedback/prompts").status_code == 403
    assert count("SELECT count(*) FROM feedback WHERE free_text = 'hej'") == 0


def test_anonymous_is_refused(client):
    assert post(client, "/api/feedback", {"kind": "bug", "free_text": "x"}).status_code == 401


def test_weekly_only_from_sunday_evening_to_monday_and_once(make_app, seeded):
    bo = new_client(make_app, "parent-bo", fake_now=FRIDAY)
    body = {"kind": "weekly", "choice": "no_time", "free_text": "Julestress"}
    r = post(bo, "/api/feedback", body)
    assert (r.status_code, r.get_json()["error"]) == (409, "feedback_not_due")

    sunday_noon = new_client(make_app, "parent-bo", fake_now=SUNDAY_NOON)
    assert post(sunday_noon, "/api/feedback", body).status_code == 409

    evening = new_client(make_app, "parent-bo", fake_now=SUNDAY_EVENING)
    prompts = evening.get("/api/feedback/prompts").get_json()
    assert prompts["weekly_due"] is True and prompts["final_due"] is False
    assert "no_time" in prompts["choices"]
    r = post(evening, "/api/feedback", body)
    assert r.status_code == 201, r.get_json()
    row = count(
        "SELECT count(*) FROM feedback WHERE kind = 'weekly' AND participant_id = %s AND week_seq = 1", seed.P_BO
    )
    assert row == 1
    # Once per week and person, also on Monday.
    monday = new_client(make_app, "parent-bo", fake_now=MONDAY)
    assert monday.get("/api/feedback/prompts").get_json()["weekly_due"] is False
    r = post(monday, "/api/feedback", body)
    assert (r.status_code, r.get_json()["error"]) == (409, "feedback_already_sent")
    # Tuesday: the window is closed for good.
    tuesday = new_client(make_app, "parent-solo", fake_now=TUESDAY)
    assert post(tuesday, "/api/feedback", body).status_code == 409


def test_weekly_sets_delete_after_and_validates(make_app, seeded):
    bo = new_client(make_app, "parent-bo", fake_now=SUNDAY_EVENING)
    assert post(bo, "/api/feedback", {"kind": "weekly", "choice": "weird"}).status_code == 400
    assert post(bo, "/api/feedback", {"kind": "weekly"}).status_code == 400
    too_long = {"kind": "weekly", "choice": "nothing", "free_text": "x" * 281}
    assert post(bo, "/api/feedback", too_long).status_code == 400
    assert post(bo, "/api/feedback", {"kind": "weekly", "choice": "nothing", "free_text": "x" * 280}).status_code == 201
    assert (
        count("SELECT count(*) FROM feedback WHERE delete_after = '2027-03-31' AND participant_id = %s", seed.P_BO) >= 1
    )
    assert (
        count(
            "SELECT count(*) FROM feedback WHERE kind = 'weekly' AND participant_id = %s AND scores IS NOT NULL",
            seed.P_BO,
        )
        == 0
    )


def test_bug_report_length_and_tech_context(make_app, seeded):
    bo = new_client(make_app, "parent-bo")
    assert post(bo, "/api/feedback", {"kind": "bug", "free_text": ""}).status_code == 400
    assert post(bo, "/api/feedback", {"kind": "bug", "free_text": "x" * 501}).status_code == 400
    ctx = {
        "app_version": "1.0",
        "browser": "Safari",
        "standalone": True,
        "last_screen": "/",
        "evil": "x",
        "email": "a@b.c",
    }
    r = post(bo, "/api/feedback", {"kind": "bug", "free_text": "x" * 500, "tech_context": ctx})
    assert r.status_code == 201, r.get_json()
    stored = count(
        "SELECT count(*) FROM feedback WHERE id = %s AND tech_context ? 'browser' AND NOT tech_context ? 'evil' "
        "AND NOT tech_context ? 'email' AND delete_after = '2027-03-31'",
        r.get_json()["id"],
    )
    assert stored == 1


def test_weekly_and_final_never_carry_tech_context(make_app, seeded):
    bo = new_client(make_app, "parent-bo", fake_now=SUNDAY_EVENING)
    r = post(bo, "/api/feedback", {"kind": "weekly", "choice": "nothing", "tech_context": {"browser": "x"}})
    assert r.status_code == 201
    assert count("SELECT count(*) FROM feedback WHERE id = %s AND tech_context IS NULL", r.get_json()["id"]) == 1


def test_final_survey_4_to_6_january(make_app, seeded):
    scores = {"onboarding": 5, "log": 4, "reminders": 3, "pairing": 4, "chart": 5, "continue": 5}
    early = new_client(make_app, "parent-anna", fake_now=TUESDAY)
    r = post(early, "/api/feedback", {"kind": "final", "scores": scores})
    assert (r.status_code, r.get_json()["error"]) == (409, "feedback_not_due")

    anna = new_client(make_app, "parent-anna", fake_now=FINAL_DAY)
    assert anna.get("/api/feedback/prompts").get_json()["final_due"] is True
    assert post(anna, "/api/feedback", {"kind": "final", "scores": {**scores, "log": 6}}).status_code == 400
    assert post(anna, "/api/feedback", {"kind": "final", "scores": {"nope": 3}}).status_code == 400
    assert post(anna, "/api/feedback", {"kind": "final", "scores": scores, "free_text": "Tak"}).status_code == 201
    r = post(anna, "/api/feedback", {"kind": "final", "scores": scores})
    assert (r.status_code, r.get_json()["error"]) == (409, "feedback_already_sent")
    assert anna.get("/api/feedback/prompts").get_json()["final_due"] is False


def test_bad_kind(make_app, seeded):
    bo = new_client(make_app, "parent-bo")
    assert post(bo, "/api/feedback", {"kind": "other"}).status_code == 400
    assert send(bo, "put", "/api/feedback", {}).status_code == 405
