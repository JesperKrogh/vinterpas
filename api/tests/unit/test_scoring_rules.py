"""Rules R1-R5 (spec 6) on the pure functions in ``vinterpas.scoring``. Rule ids are in the names."""

from datetime import date
from decimal import Decimal
from fractions import Fraction

import pytest

from vinterpas import scoring
from vinterpas.scoring import Port, Session, Week, WeekInput
from vinterpas.tours import generate_tour_weeks

VEN = [Week(w.seq, w.first_day, w.last_day) for w in generate_tour_weeks(date(2026, 12, 16), date(2027, 1, 5))]
SJ = [Week(w.seq, w.first_day, w.last_day) for w in generate_tour_weeks(date(2027, 1, 10), date(2027, 3, 31))]


def sess(n, day, people, joint=None, kind="A"):
    people = frozenset(people)
    return Session(id=f"s{n}", performed_on=day, kind=kind, participant_ids=people, is_joint=joint or len(people) > 1)


# ── R1 ──


def test_R1_session_belongs_to_its_measuring_week():
    assert scoring.week_for_day(VEN, date(2026, 12, 16)).seq == 1
    assert scoring.week_for_day(VEN, date(2026, 12, 27)).seq == 2
    # Week 53/2026 and the year change: 28.12.2026-5.1.2027 is one week.
    assert scoring.week_for_day(VEN, date(2026, 12, 31)).seq == 3
    assert scoring.week_for_day(VEN, date(2027, 1, 1)).seq == 3
    assert scoring.week_for_day(VEN, date(2027, 1, 5)).seq == 3
    assert scoring.week_for_day(VEN, date(2027, 1, 6)) is None  # harbour stay
    assert scoring.week_for_day(VEN, date(2026, 12, 15)) is None


def test_R1_year_change_week_53_counts_as_one_week():
    w3 = VEN[2]
    sessions = [sess(1, date(2026, 12, 30), ["ida"]), sess(2, date(2027, 1, 2), ["ida"])]
    n, _ = scoring.count_sessions(sessions, "ida", w3)
    assert n == 2
    assert scoring.goal_met_for(n)


def test_R1_long_session_counts_as_exactly_one():
    w = VEN[0]
    sessions = [sess(1, date(2026, 12, 17), ["ida"], kind="long")]
    n, _ = scoring.count_sessions(sessions, "ida", w)
    assert n == 1
    assert scoring.points_for(n) == 1
    assert not scoring.goal_met_for(n)


def test_R1_every_kind_counts_once_and_same_day_counts_separately():
    w = VEN[0]
    day = date(2026, 12, 17)
    sessions = [sess(i, day, ["ida"], kind=k) for i, k in enumerate(scoring.SESSION_KINDS)]
    n, _ = scoring.count_sessions(sessions, "ida", w)
    assert n == 5


def test_R1_sessions_by_week_drops_days_outside_the_tour():
    sessions = [sess(1, date(2026, 12, 16), ["a"]), sess(2, date(2027, 1, 7), ["a"])]
    grouped = scoring.sessions_by_week(sessions, VEN)
    assert [s.id for s in grouped[1]] == ["s1"]
    assert sum(len(v) for v in grouped.values()) == 1


# ── R2 ──


def test_R2_cap_two():
    assert [scoring.points_for(n) for n in range(5)] == [0, 1, 2, 2, 2]
    assert [scoring.goal_met_for(n) for n in range(4)] == [False, False, True, True]


def test_R2_joint_and_solo_count_the_same():
    w = VEN[0]
    sessions = [sess(1, date(2026, 12, 16), ["ida", "far"]), sess(2, date(2026, 12, 17), ["ida"])]
    n, joint = scoring.count_sessions(sessions, "ida", w)
    assert (n, joint) == (2, 1)
    assert scoring.points_for(n) == 2


def test_R2_joint_session_two_siblings_and_parent():
    """Acceptance (spec 12): each sibling gets 1 session, the parent 0 points, the week is joint."""
    w = VEN[0]
    s = sess(1, date(2026, 12, 16), ["noah", "freja", "bo"])
    noah = scoring.close_sailor_week(
        scoring.StreakState(), WeekInput(1, *scoring.count_sessions([s], "noah", w)), w, "per_tour"
    )[0]
    freja = scoring.close_sailor_week(
        scoring.StreakState(), WeekInput(1, *scoring.count_sessions([s], "freja", w)), w, "per_tour"
    )[0]
    assert noah.sessions == 1 and freja.sessions == 1
    assert noah.points == 1 and freja.points == 1
    # The parent is an adult: no sailor_week row, no points (stats/jobs only score kind='sailor').
    fw = scoring.family_week([noah, freja], [s])
    assert fw.joint_week and fw.joint_sessions == 1 and fw.sailors_active == 2 and fw.sailors_goal_met == 0


def test_R2a_family_week_counts_active_and_goal_met():
    a = scoring.SailorWeek(1, 2, 0, 2, True, False, False, 1, True)
    b = scoring.SailorWeek(1, 0, 0, 0, False, False, False, 0, True)
    fw = scoring.family_week([a, b], [sess(1, date(2026, 12, 16), ["a"])])
    assert fw == scoring.FamilyWeek(sailors_active=1, sailors_goal_met=1, joint_sessions=0, joint_week=False)


# ── R3 ──


def test_R3_crew_score_share_of_possible_points():
    assert scoring.crew_score(14, 10, 5) == Fraction(14, 20)
    assert scoring.score_pct(scoring.crew_score(14, 10, 5)) == 70


def test_R3_score_null_below_min_crew_sailors():
    assert scoring.crew_score(8, 4, 5) is None
    assert scoring.crew_score(0, 0, 5) is None
    assert scoring.score_pct(None) is None


@pytest.mark.parametrize(
    ("score", "pct"),
    [(Fraction(0), 0), (Fraction(68, 100), 70), (Fraction(675, 1000), 70), (Fraction(674, 1000), 65), (1, 100)],
)
def test_R3_rounded_to_nearest_5_percent(score, pct):
    assert scoring.score_pct(score) == pct


def test_R3_counted_in_crew_rules_and_own_crew():
    r_active = scoring.close_sailor_week(scoring.StreakState(), WeekInput(1, 2, 0), VEN[0], "per_tour")[0]
    r_paused = scoring.close_sailor_week(scoring.StreakState(), WeekInput(1, 2, 0, paused=True), VEN[0], "per_tour")[0]
    r_late = scoring.close_sailor_week(scoring.StreakState(), WeekInput(1, 2, 0, enrolled=False), VEN[0], "per_tour")[0]
    assert r_active.counted_in_crew and not r_paused.counted_in_crew and not r_late.counted_in_crew
    # Siblings in different crews each count in their own crew.
    totals = scoring.crew_totals([("opti", r_active), ("feva", r_active), ("feva", r_paused), (None, r_active)])
    assert totals == {"opti": (2, 1), "feva": (2, 1)}


def test_R3_joker_does_not_change_crew_score():
    st = scoring.StreakState(streak=3)
    res, _ = scoring.close_sailor_week(st, WeekInput(1, 1, 0), VEN[0], "per_tour")
    assert res.joker_used
    assert res.points == 1  # the joker protects the streak only
    assert scoring.crew_totals([("c", res)]) == {"c": (1, 1)}


def test_R3_pause_from_the_week_of_the_change_resume_from_next_week():
    w1, w2, w3 = VEN
    # Paused on Thursday of week 2: week 1 normal, week 2 and 3 pause weeks.
    assert not scoring.is_pause_week(w1, "paused", date(2026, 12, 24))
    assert scoring.is_pause_week(w2, "paused", date(2026, 12, 24))
    assert scoring.is_pause_week(w3, "paused", date(2026, 12, 24))
    # Resumed on Wednesday of week 3: week 3 is still a pause week (counted from the next week).
    assert scoring.is_pause_week(w3, "active", date(2026, 12, 30))
    # Before the resume we only know what the week close stored.
    assert scoring.is_pause_week(w2, "active", date(2026, 12, 30), stored_pause=True)
    assert not scoring.is_pause_week(w2, "active", date(2026, 12, 30), stored_pause=False)
    # After the resume week: counted.
    assert not scoring.is_pause_week(SJ[1], "active", date(2027, 1, 12))
    assert not scoring.is_pause_week(w1, "active", None)


def test_R3_S2_earlier_pause_keeps_stored_flag_after_pausing_again():
    """Pause → resume → pause again: weeks of the first pause end before the current change, so
    only the stored flag knows they were pause weeks. A re-close must not lose it."""
    w1, w2, w3 = VEN
    # Currently paused since 29.12 (week 3); weeks 1 and 2 were stored as pause weeks.
    assert scoring.is_pause_week(w1, "paused", date(2026, 12, 29), stored_pause=True)
    assert scoring.is_pause_week(w2, "paused", date(2026, 12, 29), stored_pause=True)
    assert not scoring.is_pause_week(w1, "paused", date(2026, 12, 29), stored_pause=False)
    assert not scoring.is_pause_week(w1, "paused", date(2026, 12, 29))  # never closed: counted
    assert scoring.is_pause_week(w3, "paused", date(2026, 12, 29), stored_pause=False)  # the week of the change
    assert scoring.is_pause_week(w3, "left", date(2026, 12, 29), stored_pause=None)
    # The case from the review: a closed pause week long before a later pause.
    assert scoring.is_pause_week(SJ[2], "paused", date(2027, 2, 16), stored_pause=True)
    # No time of change: paused for the whole tour unless a week close stored otherwise.
    assert scoring.is_pause_week(w1, "paused", None)
    assert not scoring.is_pause_week(w1, "paused", None, stored_pause=False)


# ── R4 ──


def test_R4_stages_split_at_restart_seqs():
    restarts = [6]  # Sjælland Rundt: ISO week 7 is seq 6
    assert [scoring.stage_of(restarts, s) for s in range(1, 12)] == [1] * 5 + [2] * 6
    assert scoring.stage_seqs(restarts, 11, 1) == [1, 2, 3, 4, 5]
    assert scoring.stage_seqs(restarts, 11, 2) == [6, 7, 8, 9, 10, 11]
    assert scoring.stage_of([], 3) == 1


def test_R4_stage_average_skips_null_weeks_and_competition_starts_at_from_week():
    scores = {1: Fraction(1, 2), 2: None, 3: Fraction(3, 4), 4: Fraction(1, 4)}
    seqs = scoring.competition_seqs([6], 11, 1, 2, 4)  # crew competition from seq 2 (ISO week 3)
    assert seqs == [2, 3, 4]
    assert scoring.stage_average(scores, seqs) == Fraction(1, 2)
    assert scoring.stage_average({2: None}, [2]) is None
    assert scoring.competition_seqs([6], 11, 1, None, 4) == []


def test_R4_restart_starts_a_new_stage_from_zero_and_names_the_winner():
    scores = {"feva": {2: Fraction(8, 10), 6: None}, "opti": {2: Fraction(6, 10), 6: Fraction(1, 10)}}
    stage2 = scoring.competition_seqs([6], 11, 2, 2, 6)
    assert scoring.stage_average(scores["feva"], stage2) is None  # new stage: no score carried over
    prev = {c: scoring.stage_average(v, scoring.competition_seqs([6], 11, 1, 2, 11)) for c, v in scores.items()}
    assert scoring.stage_winner(prev) == "feva"
    assert scoring.stage_winner({"a": Fraction(1, 2), "b": Fraction(1, 2)}) == "a"  # stable tie
    assert scoring.stage_winner({"a": None}) is None


# ── R5 ──


def test_R5_hits_route_at_60_percent():
    for route, weeks in ((Decimal("30.0"), VEN), (Decimal("390.0"), SJ)):
        n = len(weeks)
        # 10 sailors, 12 of 20 possible points = 60 % participation every week.
        series = scoring.chart_series(route, n, Decimal("0.60"), [(12, 10)] * n)
        assert series[-1][1] == route
        assert sum(a for a, _ in series) == route
        assert all(t < route for _, t in series[:-1])


def test_R5_formula_per_week():
    # Ven: 30 nm / 3 weeks; 100 % participation → 10 / 0.6 = 16.67 nm in one week.
    assert scoring.nm_for_week(Decimal("30.0"), 3, Decimal("0.60"), 20, 10) == Fraction(50, 3)
    assert scoring.nm_for_week(Decimal("30.0"), 3, Decimal("0.60"), 0, 10) == 0
    assert scoring.nm_for_week(Decimal("30.0"), 3, Decimal("0.60"), 0, 0) == 0  # nobody counted


def test_R5_never_backwards():
    route = Decimal("30.0")
    first = scoring.chart_series(route, 3, Decimal("0.6"), [(12, 10), (12, 10)])
    assert first[-1][1] == Decimal("20.0")
    # A session is undone afterwards: week 1 now has fewer points. The published totals are floors.
    again = scoring.chart_series(route, 3, Decimal("0.6"), [(6, 10), (12, 10)], [t for _, t in first])
    assert [t for _, t in again] == [Decimal("10.0"), Decimal("20.0")]
    assert all(a >= 0 for a, _ in again)
    # Totals never decrease within a series either.
    totals = [t for _, t in scoring.chart_series(route, 3, Decimal("0.6"), [(5, 10), (0, 10), (3, 10)])]
    assert totals == sorted(totals)


def test_R5_extra_lap_past_route_total():
    ports = [Port(1, Decimal("6")), Port(2, Decimal("13")), Port(3, Decimal("20")), Port(4, Decimal("30"))]
    series = scoring.chart_series(Decimal("30.0"), 3, Decimal("0.60"), [(20, 10)] * 3)
    total = series[-1][1]
    assert total == Decimal("50.0")
    pos = scoring.chart_position(total, Decimal("30.0"), ports)
    assert pos.reached_seqs == (1, 2, 3, 4)
    assert pos.next_port_seq is None
    assert pos.extra_lap_nm == Decimal("20.0")


def test_R5_next_port_and_distance():
    ports = [Port(1, Decimal("6")), Port(2, Decimal("13")), Port(3, Decimal("20")), Port(4, Decimal("30"))]
    pos = scoring.chart_position(Decimal("9.8"), Decimal("30"), ports)
    assert pos.reached_seqs == (1,)
    assert pos.next_port_seq == 2 and pos.nm_to_next == Decimal("3.2")
    assert pos.extra_lap_nm is None
    assert scoring.first_week_reaching([(1, Decimal("5")), (2, Decimal("13.0"))], Decimal("13")) == 2


def test_R5_family_share_of_distance():
    # Week 1: 10 nm, the family had 2 of 8 points → 2.5 nm; week 2: 5 nm, 0 points.
    assert scoring.family_share_nm([Decimal("10"), Decimal("5")], [2, 0], [8, 4]) == Decimal("2.5")
    assert scoring.family_share_nm([Decimal("10")], [0], [0]) == Decimal("0.0")


def test_R6_restart_does_not_touch_streaks():
    # A restart week is an ordinary week for the streak.
    st = scoring.StreakState(streak=4)
    res, st2 = scoring.close_sailor_week(st, WeekInput(6, 2, 0), SJ[5], "per_month")
    assert res.streak_after == 5 and st2.streak == 5


def test_rounding_is_half_up():
    assert scoring.round_half_up(Fraction(5, 2), 0) == 3
    assert scoring.round_half_up(Fraction(1, 20), 1) == Decimal("0.1")
    assert scoring.stored_score(Fraction(2, 3)) == Decimal("0.667")
