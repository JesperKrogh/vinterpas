"""close_week / update_chart / close_due_weeks against the seeded test database (spec 6, 7, 12).

Seed (vinterpas.seed): Ven Rundt week 1 (16.-20.12.2026) has Ida 1 session (joint with Anna), Noah 2
(one joint with Freja and Bo, one solo), Freja 1, Ella 1, Magnus 2 (one long), Sara 0. Familien Krag
(Liva) paused on 17.12. Six sailors count; Liva's week is a pause week.
"""

from __future__ import annotations

from datetime import date
from decimal import Decimal

import pytest

from vinterpas import db, jobs, seed

VEN = seed.TOUR_VEN
SJ = seed.TOUR_SJ
TABLES = ("sailor_week", "family_week", "crew_week", "club_progress", "badge_award")


@pytest.fixture
def c(seeded):
    with db.connect(seeded) as conn:
        yield conn
        conn.rollback()


def snapshot(c) -> dict[str, list]:
    out = {}
    for t in TABLES:
        rows = db.all(c, f"SELECT * FROM {t}")  # noqa: S608 - fixed names
        out[t] = sorted(tuple(sorted((k, str(v)) for k, v in r.items())) for r in rows)
    return out


def sw(c, pid, tour=VEN):
    return {
        r["week_seq"]: r
        for r in db.all(c, "SELECT * FROM sailor_week WHERE participant_id = %s AND tour_id = %s", (pid, tour))
    }


def add(c, n, fid, day, people, logged_by, kind="A", via="sso"):
    seed._session(c, n, fid, day, kind, people, logged_by, via)


def test_R2_R3_close_week_values_from_seed(c):
    summary = jobs.close_week(c, VEN, 1)
    assert summary["sailors"] == 7  # Ida, Noah, Freja, Ella, Magnus, Sara, Liva
    ida, noah, freja, liva = sw(c, seed.P_IDA)[1], sw(c, seed.P_NOAH)[1], sw(c, seed.P_FREJA)[1], sw(c, seed.P_LIVA)[1]
    assert (ida["sessions"], ida["joint_sessions"], ida["points"], ida["goal_met"]) == (1, 1, 1, False)
    assert (noah["sessions"], noah["joint_sessions"], noah["points"], noah["goal_met"]) == (2, 1, 2, True)
    assert noah["streak_after"] == 1 and ida["streak_after"] == 0
    assert not ida["joker_used"]  # nothing to protect yet (S4)
    assert freja["sessions"] == 1 and freja["counted_in_crew"]
    assert liva["pause_week"] and not liva["counted_in_crew"]  # paused 17.12: from the week of the change
    magnus = sw(c, seed.P_MAGNUS)[1]
    assert magnus["sessions"] == 2  # the long session is one session (spec 1c)
    # Adults never get a sailor_week row (R2: no points for adults).
    assert not sw(c, seed.P_ANNA) and not sw(c, seed.P_BO)


def test_R2a_family_week_joint(c):
    jobs.close_week(c, VEN, 1)
    fw = {str(r["family_id"]): r for r in db.all(c, "SELECT * FROM family_week WHERE tour_id = %s", (VEN,))}
    assert fw[seed.F_HOLM]["joint_week"] and fw[seed.F_HOLM]["sailors_active"] == 1
    berg = fw[seed.F_BERG]
    assert (berg["sailors_active"], berg["sailors_goal_met"], berg["joint_sessions"]) == (2, 1, 1)
    assert not fw[seed.F_LUND]["joint_week"]  # Ella trains solo


def test_R3_crew_score_null_with_too_few_sailors(c):
    jobs.close_week(c, VEN, 1)
    rows = db.all(c, "SELECT * FROM crew_week WHERE tour_id = %s AND week_seq = 1", (VEN,))
    assert len(rows) == 3
    assert all(r["score"] is None for r in rows)  # every pilot crew has fewer than 5 sailors
    assert sum(r["sailors_counted"] for r in rows) == 6


def test_R5_club_progress_week_1(c):
    jobs.close_week(c, VEN, 1)
    row = db.one(c, "SELECT * FROM club_progress WHERE tour_id = %s AND week_seq = 1", (VEN,))
    # 7 of 12 possible points: 30/3 × (7/12) / 0.6 = 9.72 → 9.7 nm.
    assert row["nm_total"] == Decimal("9.7") and row["nm_added"] == Decimal("9.7")


def test_close_week_is_idempotent(c):
    """Acceptance (spec 12): two runs of the week close give identical tables."""
    jobs.close_week(c, VEN, 1)
    first = snapshot(c)
    jobs.close_week(c, VEN, 1)
    assert snapshot(c) == first
    add(c, 101, seed.F_HOLM, date(2026, 12, 22), [seed.P_IDA], seed.P_ANNA)
    jobs.close_week(c, VEN, 2)
    second = snapshot(c)
    jobs.close_week(c, VEN, 2)
    assert snapshot(c) == second


def test_R5_never_backwards_after_undo(c):
    jobs.close_week(c, VEN, 1)
    before = db.value(c, "SELECT nm_total FROM club_progress WHERE tour_id = %s AND week_seq = 1", (VEN,))
    # Undo Noah's solo micro session (ADR-009: the closed week is recomputed at the next close).
    db.execute(c, "UPDATE session_log SET deleted_at = now() WHERE id = %s", (seed._id("5", 3),))
    jobs.close_week(c, VEN, 1)
    assert sw(c, seed.P_NOAH)[1]["sessions"] == 1
    assert sw(c, seed.P_NOAH)[1]["streak_after"] == 0
    after = db.value(c, "SELECT nm_total FROM club_progress WHERE tour_id = %s AND week_seq = 1", (VEN,))
    assert after == before  # the boat never sails backwards


def test_T4_ven_rundt_christmas_joker_and_new_streak(c):
    """Ven Rundt: Noah meets week 51, has no session at Christmas (joker), and meets 53+1."""
    add(c, 110, seed.F_BERG, date(2026, 12, 29), [seed.P_NOAH], seed.P_NOAH, via="child_device")
    add(c, 111, seed.F_BERG, date(2027, 1, 3), [seed.P_NOAH], seed.P_NOAH, via="child_device")
    for seq in (1, 2, 3):
        jobs.close_week(c, VEN, seq)
    noah = sw(c, seed.P_NOAH)
    assert [noah[s]["streak_after"] for s in (1, 2, 3)] == [1, 2, 3]
    assert [noah[s]["joker_used"] for s in (1, 2, 3)] == [False, True, False]
    ella = sw(c, seed.P_ELLA)
    assert [ella[s]["streak_after"] for s in (1, 2, 3)] == [0, 0, 0]


def test_S2_pause_resume_from_following_week(c):
    """Pause/resume: Krag paused 17.12 (week 1); resumed 23.12 (week 2) → week 2 still a pause week,
    counted again from week 3."""
    jobs.close_week(c, VEN, 1)
    db.execute(
        c,
        "UPDATE family SET status = 'active', status_changed_at = '2026-12-23T10:00:00+01' WHERE id = %s",
        (seed.F_KRAG,),
    )
    add(c, 120, seed.F_KRAG, date(2026, 12, 23), [seed.P_LIVA], seed.P_PETER)
    add(c, 121, seed.F_KRAG, date(2026, 12, 28), [seed.P_LIVA], seed.P_PETER)
    add(c, 122, seed.F_KRAG, date(2026, 12, 29), [seed.P_LIVA], seed.P_PETER)
    jobs.close_week(c, VEN, 3)
    liva = sw(c, seed.P_LIVA)
    assert [liva[s]["pause_week"] for s in (1, 2, 3)] == [True, True, False]
    assert [liva[s]["counted_in_crew"] for s in (1, 2, 3)] == [False, False, True]
    assert liva[3]["streak_after"] == 1


def test_R3_S2_pause_resume_pause_again_keeps_first_pause(c):
    """R3/S2: Ella pauses 17.12 (week 1), resumes 22.12 (week 2, still a pause week) and pauses again
    29.12 (week 3). Both Ella and Familien Lund have a status_changed_at, so neither masks the other.
    Re-closing must keep weeks 1-2 as neutral pause weeks (idempotent close_week, spec 12)."""
    db.execute(c, "UPDATE family SET status_changed_at = '2026-11-01T10:00:00+01' WHERE id = %s", (seed.F_LUND,))

    def ella_status(status, at):
        db.execute(
            c, "UPDATE participant SET status = %s, status_changed_at = %s WHERE id = %s", (status, at, seed.P_ELLA)
        )

    ella_status("paused", "2026-12-17T10:00:00+01")
    jobs.close_week(c, VEN, 1)
    ella_status("active", "2026-12-22T10:00:00+01")
    jobs.close_week(c, VEN, 2)
    ella_status("paused", "2026-12-29T10:00:00+01")
    jobs.close_week(c, VEN, 3)
    ella = sw(c, seed.P_ELLA)
    assert [(ella[s]["pause_week"], ella[s]["counted_in_crew"]) for s in (1, 2, 3)] == [(True, False)] * 3
    before = snapshot(c)
    jobs.close_week(c, VEN, 3)
    assert snapshot(c) == before


def test_S2_late_enrollment_in_sjaelland_rundt(c):
    """A family enrolled in Sjælland Rundt in ISO week 5 (seq 4) only counts from that week."""
    db.execute(
        c,
        "UPDATE tour_enrollment SET enrolled_at = '2027-02-02T12:00:00+01' WHERE tour_id = %s AND family_id = %s",
        (SJ, seed.F_LUND),
    )
    add(c, 130, seed.F_LUND, date(2027, 2, 2), [seed.P_ELLA], seed.P_ELLA, via="child_device")
    add(c, 131, seed.F_LUND, date(2027, 2, 4), [seed.P_ELLA], seed.P_ELLA, via="child_device")
    jobs.close_week(c, SJ, 4)
    ella = sw(c, seed.P_ELLA, SJ)
    assert sorted(ella) == [4]  # weeks 1-3 don't exist for her
    assert ella[4]["streak_after"] == 1 and ella[4]["counted_in_crew"]
    noah = sw(c, seed.P_NOAH, SJ)
    assert sorted(noah) == [1, 2, 3, 4]  # enrolled from the start: 0 sessions, new streak each week
    assert all(not r["joker_used"] for r in noah.values())


def test_R3_crew_score_with_enough_sailors(c):
    """Five or more counted sailors in a crew give a score (rounded to 5 % in the UI)."""
    crew = seed.crew_id(2, "optimist")
    pids = []
    for i in range(5):
        fid = seed._id("f", 900 + i)
        pid = seed._id("b", 900 + i)
        seed._family(c, fid, f"Testfamilie {i}", crew)
        seed._participant(c, pid, fid, "sailor", f"Sejler{i}", "seal", crew=crew)
        db.execute(
            c, "INSERT INTO tour_enrollment (tour_id, family_id, enrolled_at) VALUES (%s, %s, '2027-01-01')", (SJ, fid)
        )
        pids.append((fid, pid))
    # Week seq 2 (ISO week 3): sailors 0-2 meet the goal, 3 has one session, 4 none → 7/10.
    n = 140
    for i, (fid, pid) in enumerate(pids):
        for d in range({0: 2, 1: 2, 2: 2, 3: 1}.get(i, 0)):
            add(c, n, fid, date(2027, 1, 19 + d), [pid], pid)
            n += 1
    jobs.close_week(c, SJ, 2)
    row = db.one(c, "SELECT * FROM crew_week WHERE crew_id = %s AND week_seq = 2", (crew,))
    # Only the five: seed sailors point at the Ven Rundt crews, which are not crews of this tour.
    assert row["sailors_counted"] == 5
    assert row["points_sum"] == 7
    assert row["score"] == Decimal("0.700")


def test_close_due_weeks_closes_finished_weeks(c):
    out = jobs.close_due_weeks(c, date(2026, 12, 21))  # Monday after week 51
    assert [(o["tour_id"], o["week_seq"]) for o in out] == [(VEN, 1)]
    out = jobs.close_due_weeks(c, date(2027, 1, 6))  # the day after Ven Rundt (Tuesday 5.1)
    assert [(o["tour_id"], o["week_seq"]) for o in out] == [(VEN, 3)]
    assert jobs.close_due_weeks(c, date(2026, 12, 16)) == []


def test_R5_update_chart_live_and_port_badges(c):
    out = jobs.update_chart(c, VEN, date(2026, 12, 18))
    assert out["nm_total"] == Decimal("9.7")
    # Tuborg Havn (6 nm) is reached: every family with a sailor session in the stage gets the badge.
    fams = {
        str(r["family_id"]) for r in db.all(c, "SELECT family_id FROM badge_award WHERE badge_key = 'havn_tuborg_havn'")
    }
    assert fams == {seed.F_HOLM, seed.F_BERG, seed.F_LUND, seed.F_DAHL}
    again = jobs.update_chart(c, VEN, date(2026, 12, 18))
    assert again["new_badges"] == []


def test_S6_zero_session_week_has_a_row(c):
    jobs.close_week(c, VEN, 1)
    sara = sw(c, seed.P_SARA)[1]
    assert sara["sessions"] == 0 and sara["counted_in_crew"] and sara["streak_after"] == 0
