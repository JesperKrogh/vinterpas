"""stats payloads (contract 5.1) on the seeded database: live Home, privacy (spec 2.5, 11.6),
harbour stay (T1), new tour (T3), the chart (R5) and badges (S7)."""

from __future__ import annotations

import json
from datetime import date
from decimal import Decimal

import pytest

from vinterpas import auth, db, jobs, seed, stats

VEN, SJ = seed.TOUR_VEN, seed.TOUR_SJ
D18 = date(2026, 12, 18)

ANNA = auth.Principal(
    kind="guardian", user_id=seed.U_ANNA, family_id=seed.F_HOLM, participant_id=seed.P_ANNA, guardian_id=seed.G_ANNA
)
BO = auth.Principal(
    kind="guardian", user_id=seed.U_BO, family_id=seed.F_BERG, participant_id=seed.P_BO, guardian_id=seed.G_BO
)
NOAH = auth.Principal(kind="child", family_id=seed.F_BERG, participant_id=seed.P_NOAH, via="child_device")
KAREN = auth.Principal(
    kind="guardian", user_id=seed.U_KAREN, family_id=seed.F_DAHL, participant_id=seed.P_KAREN, guardian_id=seed.G_KAREN
)
MAGNUS = auth.Principal(kind="youth", user_id=seed.U_MAGNUS, family_id=seed.F_DAHL, participant_id=seed.P_MAGNUS)


@pytest.fixture
def c(seeded):
    with db.connect(seeded) as conn:
        yield conn
        conn.rollback()


def dump(payload) -> str:
    return json.dumps(payload, default=str, ensure_ascii=False)


def add(c, n, fid, day, people, logged_by, kind="A", via="sso"):
    seed._session(c, n, fid, day, kind, people, logged_by, via)


def by_id(items, pid):
    return next(i for i in items if i["participant_id"] == pid)


def test_home_guardian_live_week(c):
    h = stats.home_payload(c, ANNA, D18)
    assert h["mode"] == "tour" and h["tour"]["key"] == "ven-rundt"
    assert h["week"]["seq"] == 1 and h["week"]["label"] == "Uge 51" and h["week"]["days_left"] == 2
    assert [s["nickname"] for s in h["sailors"]] == ["Ida"]
    ida = h["sailors"][0]
    assert (ida["sessions"], ida["goal"], ida["joint_sessions"], ida["streak"]) == (1, 2, 1, 0)
    assert ida["joker"]["available"] and ida["joker"]["label_key"] == "home.joker.ready"
    assert {o["nickname"]: o["trained_this_week"] for o in h["others"]} == {"Anna": True, "Far": False}
    assert h["family"] == {"joint_weeks_total": 1, "joint_this_week": True}
    assert h["week_text"] == "Ugens knob: pælestik"
    assert h["crew"] is None  # Ven Rundt: crews are off
    assert {"key": "first_session", "participant_id": seed.P_IDA} in h["badges_unseen"]


def test_R2_home_updates_immediately_after_logging(c):
    add(c, 200, seed.F_HOLM, D18, [seed.P_IDA], seed.P_IDA, via="child_device")
    ida = stats.home_payload(c, ANNA, D18)["sailors"][0]
    assert ida["sessions"] == 2 and ida["goal_met"] and ida["streak"] == 1 and ida["weeks_total"] == 1
    add(c, 201, seed.F_HOLM, D18, [seed.P_IDA], seed.P_IDA, via="child_device")
    ida = stats.home_payload(c, ANNA, D18)["sailors"][0]
    assert ida["sessions"] == 3 and ida["streak"] == 1  # R2: the third session adds nothing
    assert stats.goal_reached_by_session(c, seed._id("5", 200)) == []  # the week now has 3
    db.execute(c, "UPDATE session_log SET deleted_at = now() WHERE id = %s", (seed._id("5", 201),))
    assert stats.goal_reached_by_session(c, seed._id("5", 200)) == [seed.P_IDA]


def test_home_english_labels(c):
    h = stats.home_payload(c, KAREN, D18, locale="en")
    assert h["week"]["label"] == "Week 51" and h["tour"]["name"] == "Around Ven"


def test_home_child_sees_self_and_family_as_dots(c):
    h = stats.home_payload(c, NOAH, D18)
    assert [s["participant_id"] for s in h["sailors"]] == [seed.P_NOAH]
    assert h["sailors"][0]["is_viewer"] and h["sailors"][0]["sessions"] == 2
    others = {o["nickname"]: o for o in h["others"]}
    assert set(others) == {"Bo", "Freja", "Alma"}
    assert others["Freja"]["trained_this_week"] is True
    assert set(others["Freja"]) == {"participant_id", "nickname", "avatar_key", "kind", "trained_this_week"}


def test_home_youth_not_sharing_is_hidden(c):
    assert [s["nickname"] for s in stats.home_payload(c, KAREN, D18)["sailors"]] == ["Magnus"]
    db.execute(c, "UPDATE participant SET shares_with_family = false WHERE id = %s", (seed.P_MAGNUS,))
    h = stats.home_payload(c, KAREN, D18)
    assert h["sailors"] == [] and "Magnus" not in dump(h)
    me_view = stats.home_payload(c, MAGNUS, D18)
    assert [s["nickname"] for s in me_view["sailors"]] == ["Magnus"]


def test_privacy_no_other_family_in_payloads(c):
    """Acceptance (spec 12): logged in as family X, family Y's names and ids appear nowhere."""
    jobs.close_week(c, VEN, 1)
    jobs.update_chart(c, VEN, D18)
    other_names = ["Familien Berg", "Noah", "Freja", "Alma", "Bo", "Ella", "Sofie", "Magnus", "Karen", "Liva", "Peter"]
    other_ids = [seed.F_BERG, seed.P_NOAH, seed.P_FREJA, seed.F_LUND, seed.P_ELLA, seed.F_DAHL, seed.P_MAGNUS]
    for payload in (
        stats.home_payload(c, ANNA, D18),
        stats.chart_payload(c, ANNA, D18),
        stats.badges_payload(c, ANNA),
        stats.home_payload(c, ANNA, date(2027, 1, 20)),
    ):
        text = dump(payload)
        for needle in other_names + other_ids:
            assert needle not in text, needle


def test_chart_week_labels_follow_locale(c):
    """The 'week by week' list is labelled in the language on screen, not always Danish."""
    jobs.close_week(c, VEN, 1)
    jobs.update_chart(c, VEN, D18)
    assert stats.chart_payload(c, ANNA, D18, "da")["week_progress"][0]["label"].startswith("Uge")
    assert stats.chart_payload(c, ANNA, D18, "en")["week_progress"][0]["label"].startswith("Week")


def test_R5_chart_live_in_pilot(c):
    ch = stats.chart_payload(c, ANNA, D18)
    assert ch["tour"]["key"] == "ven-rundt"
    assert ch["nm_total"] == Decimal("9.7") and ch["route_total_nm"] == Decimal("30.0")
    assert [p["reached"] for p in ch["ports"]] == [True, False, False, False]
    assert ch["next_port"] == {"name": "Kyrkbacken", "nm_to": Decimal("3.3")}
    # Holm: Ida's 1 of 7 points → 9.7 × 1/7 = 1.4 nm.
    assert ch["family_nm"] == Decimal("1.4")
    assert ch["week_progress"][0]["stage"] == 1 and ch["extra_lap"] is None
    home_chart = stats.home_payload(c, ANNA, D18)["chart"]
    assert home_chart["nm_total"] == Decimal("9.7") and home_chart["next_port"]["name"] == "Kyrkbacken"
    admin = auth.Principal(kind="guardian", is_admin=True)
    assert stats.chart_payload(c, admin, D18)["family_nm"] is None


def test_R5_chart_not_live_outside_pilot(c):
    add(c, 210, seed.F_HOLM, date(2027, 1, 12), [seed.P_IDA], seed.P_ANNA)
    ch = stats.chart_payload(c, ANNA, date(2027, 1, 13))
    assert ch["tour"]["key"] == "sjaelland-rundt" and ch["nm_total"] == Decimal("0.0")
    jobs.close_week(c, SJ, 1)
    assert stats.chart_payload(c, ANNA, date(2027, 1, 18))["nm_total"] > 0


def test_T1_harbour_stay_frozen(c):
    """Acceptance (spec 12): in the harbour stay 6.-9.1 nothing can be logged and streaks are frozen."""
    add(c, 220, seed.F_BERG, date(2026, 12, 29), [seed.P_NOAH], seed.P_NOAH, via="child_device")
    add(c, 221, seed.F_BERG, date(2027, 1, 2), [seed.P_NOAH], seed.P_NOAH, via="child_device")
    for s in (1, 2, 3):
        jobs.close_week(c, VEN, s)
    for day in (date(2027, 1, 6), date(2027, 1, 9)):
        h = stats.home_payload(c, BO, day)
        assert h["mode"] == "harbour_stay" and h["week"] is None and h["tour"] is None
        assert h["next_tour"] == {"name": "Sjælland Rundt", "start_date": date(2027, 1, 10)}
        noah = by_id(h["sailors"], seed.P_NOAH)
        assert noah["streak"] == 3 and noah["streak_note_key"] == "home.streak.frozen"
        assert noah["weeks_total"] == 2
    ch = stats.chart_payload(c, BO, date(2027, 1, 7))
    assert ch["mode"] == "harbour_stay" and ch["tour"]["key"] == "ven-rundt"


def test_T3_new_tour_resets_streak_badges_and_totals_carry_over(c):
    from vinterpas import badges

    add(c, 230, seed.F_BERG, date(2026, 12, 29), [seed.P_NOAH], seed.P_NOAH, via="child_device")
    badges.badges_for_session(c, seed._id("5", 230))
    for s in (1, 2, 3):
        jobs.close_week(c, VEN, s)
    h = stats.home_payload(c, BO, date(2027, 1, 10))
    assert h["mode"] == "tour" and h["tour"]["key"] == "sjaelland-rundt" and h["week"]["label"] == "Uge 2"
    noah = by_id(h["sailors"], seed.P_NOAH)
    assert noah["streak"] == 0 and noah["streak_note_key"] == "home.streak.new_tour"
    assert noah["weeks_total"] == 1 and noah["longest_streak"] >= 1 and noah["tours_total"] == 1
    assert noah["joker"]["available"] and noah["joker"]["month"] == 1
    earned = {b["key"] for b in stats.badges_payload(c, BO)["earned"] if b["participant_id"] == seed.P_NOAH}
    assert "ven_rundt" in earned  # badges follow to the next tour


def test_S4_joker_notice_after_the_close(c):
    for s in (1, 2):
        jobs.close_week(c, VEN, s)
    h = stats.home_payload(c, BO, date(2026, 12, 28))
    assert {"key": "home.notice.joker_took_over_for", "participant_id": seed.P_NOAH, "nickname": "Noah"} in h["notices"]
    child = stats.home_payload(c, NOAH, date(2026, 12, 28))
    assert [n["key"] for n in child["notices"]] == ["home.notice.joker_took_over"]
    noah = by_id(h["sailors"], seed.P_NOAH)
    assert noah["streak"] == 2 and not noah["joker"]["available"] and noah["joker"]["label_key"] == "home.joker.used"


def test_R3_R4_crew_payload_in_sjaelland(c):
    h = stats.home_payload(c, BO, date(2027, 1, 12))  # seq 1: before the crew competition (from seq 2)
    assert h["crew"] is None
    db.execute(c, "UPDATE family SET crew_id = %s WHERE id = %s", (seed.crew_id(2, "feva"), seed.F_BERG))
    h = stats.home_payload(c, BO, date(2027, 1, 19))
    crew = h["crew"]
    assert crew["stage"] == 1 and crew["own"]["key"] == "feva"
    assert all(x["score_pct"] is None and x["too_few"] for x in crew["crews"])  # R3: too few sailors
    h = stats.home_payload(c, BO, date(2027, 2, 16))  # seq 6 = ISO week 7: restart
    assert h["crew"]["stage"] == 2
    assert {"key": "home.notice.new_stage"} in h["notices"]


def test_R4_stage_average_from_exact_scores_not_stored_rounding(c):
    """R4: the stage average is the mean of the exact weekly scores, rounded to 5 % once (R3).
    22/28 and 19/22 average 0.8247 → 80 %; the stored 3-decimal scores (0.786, 0.864) would give
    0.825 → 85 %."""
    feva = seed.crew_id(2, "feva")
    db.execute(c, "UPDATE tour SET min_crew_sailors = 5 WHERE id = %s", (SJ,))
    for week_seq, points, sailors, score in ((2, 22, 14, "0.786"), (3, 19, 11, "0.864")):
        db.execute(
            c,
            "INSERT INTO crew_week (crew_id, tour_id, week_seq, sailors_counted, points_sum, score) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (feva, SJ, week_seq, sailors, points, score),
        )
    crew = stats.home_payload(c, BO, date(2027, 2, 2))["crew"]  # seq 4, the live week has too few sailors
    assert crew["week_seq"] == 4
    row = next(x for x in crew["crews"] if x["key"] == "feva")
    assert row["too_few"] and row["stage_avg_pct"] == 80


def test_S7_badges_after_session(c):
    add(c, 240, seed.F_HOLM, date(2026, 12, 24), [seed.P_IDA, seed.P_ANNA, seed.P_FAR], seed.P_IDA, via="child_device")
    new = jobs.award_badges_after_session(c, seed._id("5", 240))
    keys = {(b["key"], b.get("participant_id") or b.get("family_id")) for b in new}
    assert ("julefart", seed.P_IDA) in keys
    assert ("ven_rundt", seed.P_IDA) in keys
    assert ("med_far_mor", seed.P_IDA) in keys
    assert ("egen_kurs", seed.P_IDA) in keys
    assert ("hele_besaetningen", seed.F_HOLM) in keys  # Ida, Anna and Far: the whole family
    assert ("first_session", seed.P_IDA) not in keys  # she already has it (seed)
    assert jobs.award_badges_after_session(c, seed._id("5", 240)) == []  # idempotent
    payload = stats.badges_payload(c, ANNA)
    assert payload["locked_count"] > 0
    assert all("criteri" not in k for k in dump(payload))
    assert stats.mark_badges_seen(c, ANNA) >= 1
    assert stats.home_payload(c, ANNA, date(2026, 12, 24))["badges_unseen"] == []


def test_S7_child_sees_own_badges_only(c):
    keys = {(b["key"], b["participant_id"]) for b in stats.badges_payload(c, NOAH)["earned"]}
    assert keys == {("first_session", seed.P_NOAH), ("egen_kurs", seed.P_NOAH)}


def test_feedback_prompts(c):
    # Sunday 20.12 at 19:00 → the weekly question for week 1 is due (pilot has feedback on).
    from vinterpas import clock
    from vinterpas.config import Settings

    settings = Settings.from_env().with_(app_env="local", fake_now="2026-12-20T19:00:00+01:00")
    clock.configure(settings)
    try:
        p = stats.feedback_prompts(c, BO, date(2026, 12, 20))
        assert p["weekly_due"] and p["weekly_week_seq"] == 1
        assert not stats.feedback_prompts(c, NOAH, date(2026, 12, 20))["weekly_due"]  # never for children
        # Anna answered week 1 in the seed.
        assert not stats.feedback_prompts(c, ANNA, date(2026, 12, 20))["weekly_due"]
        assert stats.feedback_prompts(c, BO, date(2027, 1, 4))["final_due"]
        assert not stats.feedback_prompts(c, BO, date(2027, 1, 2))["final_due"]
    finally:
        clock.configure(Settings.from_env().with_(app_env="local", fake_now=""))
