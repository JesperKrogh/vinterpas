"""Streak and joker (spec 7, S0-S6) and the tour rules T1, T3, T4 on ``vinterpas.scoring``."""

from datetime import date

from vinterpas import scoring
from vinterpas.scoring import StreakState, Week, WeekInput
from vinterpas.tours import generate_tour_weeks

VEN = [Week(w.seq, w.first_day, w.last_day) for w in generate_tour_weeks(date(2026, 12, 16), date(2027, 1, 5))]
SJ = [Week(w.seq, w.first_day, w.last_day) for w in generate_tour_weeks(date(2027, 1, 10), date(2027, 3, 31))]


def run(sessions, weeks, policy, **kw):
    """Series from a list of session counts (or WeekInput) for weeks 1..n."""
    inputs = [s if isinstance(s, WeekInput) else WeekInput(i, s) for i, s in enumerate(sessions, start=1)]
    return scoring.streak_series(inputs, weeks, policy, **kw)


def streaks(series):
    return [r.streak_after for r in series]


def jokers(series):
    return [r.seq for r in series if r.joker_used]


# ── S1 / S2 ──


def test_S1_measured_week_is_goal_or_joker():
    assert scoring.SailorWeek(1, 2, 0, 2, True, False, False, 1, True).measured
    assert scoring.SailorWeek(1, 0, 0, 0, False, True, False, 1, True).measured
    assert not scoring.SailorWeek(1, 1, 0, 1, False, False, False, 0, True).measured


def test_S2_streak_counts_measured_weeks_in_a_row():
    assert streaks(run([2, 2, 3, 2], SJ, "per_month")) == [1, 2, 3, 4]


def test_S2_pause_weeks_are_neutral():
    series = run([2, WeekInput(2, 0, paused=True), WeekInput(3, 0, paused=True), 2], SJ, "per_month")
    assert streaks(series) == [1, 1, 1, 2]
    assert jokers(series) == []  # no joker is spent on a pause week
    assert [r.pause_week for r in series] == [False, True, True, False]
    assert not series[1].counted_in_crew


def test_S2_pause_and_resume_keeps_the_streak():
    """Pause/resume (spec 12): paused in week 3, resumed during week 4 (still a pause week), back in week 5."""
    inputs = [
        WeekInput(1, 2),
        WeekInput(2, 2),
        WeekInput(3, 0, paused=True),
        WeekInput(4, 1, paused=True),
        WeekInput(5, 2),
    ]
    series = scoring.streak_series(inputs, SJ, "per_month")
    assert streaks(series) == [1, 2, 2, 2, 3]
    assert [r.counted_in_crew for r in series] == [True, True, False, False, True]


def test_S2_late_enrollment_weeks_before_do_not_count():
    """Late enrollment (spec 12): joined in week 4; weeks 1-3 neither reset nor use the joker."""
    start = scoring.enrolled_from_seq(SJ, date(2027, 2, 2))  # Tuesday of ISO week 5 = seq 4
    assert start == 4
    inputs = [WeekInput(s, 0, enrolled=s >= start) for s in range(1, 4)] + [WeekInput(4, 2), WeekInput(5, 2)]
    series = scoring.streak_series(inputs, SJ, "per_month")
    assert streaks(series) == [0, 0, 0, 1, 2]
    assert jokers(series) == []
    assert [r.counted_in_crew for r in series] == [False, False, False, True, True]


def test_S2_late_enrollment_backfilled_weeks_are_credited_not_counted_in_crew():
    """User story 14: sessions typed in from paper before enrollment still count for the sailor."""
    inputs = [WeekInput(1, 2, enrolled=False), WeekInput(2, 0, enrolled=False), WeekInput(3, 2)]
    series = scoring.streak_series(inputs, SJ, "per_month")
    assert streaks(series) == [1, 1, 2]
    assert not series[0].counted_in_crew


def test_S2_enrolled_from_seq():
    assert scoring.enrolled_from_seq(VEN, date(2026, 12, 13)) == 1  # before the tour
    assert scoring.enrolled_from_seq(VEN, date(2026, 12, 23)) == 2
    assert scoring.enrolled_from_seq(VEN, date(2027, 1, 4)) == 3
    assert scoring.enrolled_from_seq(VEN, date(2027, 1, 9)) is None  # after the tour
    assert scoring.enrolled_from_seq(VEN, None) == 1


# ── S3 / S4 ──


def test_S3_joker_period_is_month_of_last_day():
    assert scoring.joker_period("per_tour", SJ[0]) == "tour"
    # Seq 3 = ISO week 4 (25.-31.1): January. Seq 4 = ISO week 5 (1.-7.2): February.
    assert scoring.joker_period("per_month", SJ[2]) == "2027-01"
    assert scoring.joker_period("per_month", SJ[3]) == "2027-02"
    w = next(w for w in SJ if w.first_day == date(2027, 2, 22))
    assert scoring.joker_period("per_month", w) == "2027-02"
    # A week spanning two months belongs to the month of its last day.
    span = Week(99, date(2027, 1, 25), date(2027, 2, 2))
    assert scoring.joker_period("per_month", span) == "2027-02"


def test_S4_joker_once_per_month():
    # January: seq 1-3. February: seq 4-7. March: seq 8-11 (12+13 ends 31.3).
    months = [scoring.joker_period("per_month", w) for w in SJ]
    assert months == ["2027-01"] * 3 + ["2027-02"] * 4 + ["2027-03"] * 4
    series = run([2, 0, 0, 2, 1, 0, 2, 2, 0, 2, 0], SJ, "per_month")
    # Week 2 (Jan) uses January's joker; week 3 (Jan) has none left → new streak.
    # Week 5 (Feb) uses February's; week 6 (Feb) → new streak. Week 9 (Mar) uses March's; week 11 → new.
    assert jokers(series) == [2, 5, 9]
    assert streaks(series) == [1, 2, 0, 1, 2, 0, 1, 2, 3, 4, 0]


def test_S4_joker_once_per_tour_in_ven_rundt():
    """T4: one joker for the whole pilot, so one Christmas week without sessions keeps the streak."""
    series = run([2, 0, 0], VEN, "per_tour")
    assert jokers(series) == [2]
    assert streaks(series) == [1, 2, 0]
    series = run([2, 1, 2], VEN, "per_tour")
    assert jokers(series) == [2] and streaks(series) == [1, 2, 3]


def test_S4_joker_only_protects_an_existing_streak():
    # Nothing to protect in week 1, so the joker is kept for week 3.
    series = run([1, 2, 0], VEN, "per_tour")
    assert jokers(series) == [3]
    assert streaks(series) == [0, 1, 2]


def test_S4_unused_jokers_do_not_carry_over():
    # January's joker is unused; February still has exactly one.
    series = run([2, 2, 2, 2, 0, 0], SJ, "per_month")
    assert jokers(series) == [5]
    assert streaks(series)[-1] == 0


def test_S4_state_from_rows_rebuilds_used_jokers():
    series = run([2, 0], SJ, "per_month")
    state = scoring.state_from_rows(series, {w.seq: w for w in SJ}, "per_month")
    assert state == StreakState(streak=2, used_joker_periods=frozenset({"2027-01"}))
    assert not scoring.joker_available(state, "per_month", SJ[2])
    assert scoring.joker_available(state, "per_month", SJ[3])


# ── S5 ──


def test_S5_new_streak_after_missed_week_without_joker():
    series = run([2, 0, 0, 2], VEN + [Week(4, date(2027, 1, 6), date(2027, 1, 12))], "per_tour")
    assert streaks(series) == [1, 2, 0, 1]


def test_S5_weeks_total_and_longest_streak():
    series = run([2, 0, 0, 2, 2, 2, 0, 2], SJ, "per_month")
    assert scoring.weeks_total(series) == 5  # joker weeks are not trained weeks
    # 1, 2 (Jan joker), 0, 1, 2, 3, 4 (Feb joker), 5
    assert streaks(series) == [1, 2, 0, 1, 2, 3, 4, 5]
    assert scoring.longest_streak(series) == 5
    assert scoring.longest_streak([]) == 0


def test_S5_weeks_total_never_decreases_across_tours():
    ven = run([2, 2, 0], VEN, "per_tour")
    sj = run([0, 2], SJ, "per_month")  # new tour: fresh streak (T3)
    totals = []
    running = 0
    for r in ven + sj:
        running += 1 if r.goal_met else 0
        totals.append(running)
    assert totals == sorted(totals)
    assert scoring.weeks_total(ven) + scoring.weeks_total(sj) == 3


# ── Open week (Home) ──


def test_S2_open_week_only_goes_up():
    st = StreakState(streak=3)
    assert scoring.open_sailor_week(st, WeekInput(4, 0)).streak_after == 3  # no reset before the close
    assert scoring.open_sailor_week(st, WeekInput(4, 1)).streak_after == 3
    assert scoring.open_sailor_week(st, WeekInput(4, 2)).streak_after == 4
    assert not scoring.open_sailor_week(st, WeekInput(4, 0)).joker_used
    series = run([2, 2, 0], VEN, "per_tour", open_seq=3)
    assert streaks(series) == [1, 2, 2] and jokers(series) == []


# ── T1 / T3 / T4 ──


def test_T1_harbour_stay_frozen():
    """Between tours there are no measuring weeks: nothing can be logged and the streak stays put."""
    ven = run([2, 2, 2], VEN, "per_tour")
    for day in (date(2027, 1, 6), date(2027, 1, 7), date(2027, 1, 8), date(2027, 1, 9)):
        assert scoring.week_for_day(VEN, day) is None
        assert scoring.week_for_day(SJ, day) is None
    # The frozen value shown in the harbour stay is the last closed week's streak.
    assert ven[-1].streak_after == 3


def test_T3_new_tour_resets_streak_and_jokers():
    ven = run([2, 0, 2], VEN, "per_tour")
    assert ven[-1].streak_after == 3
    sj = run([0], SJ, "per_month")  # a fresh StreakState: no carried streak, no carried joker
    assert sj[0].streak_after == 0
    sj2 = run([2], SJ, "per_month")
    assert sj2[0].streak_after == 1


def test_T3_tours_total_counts_distinct_tours():
    assert scoring.tours_total(["ven", "ven", "sj"]) == 2
    assert scoring.tours_total([]) == 0


def test_T4_christmas_week_without_sessions_keeps_streak():
    # Week 51 met, week 52 (Christmas) empty, week 53+1 met: one joker covers Christmas.
    series = run([2, 0, 2], VEN, "per_tour")
    assert streaks(series) == [1, 2, 3]
    assert jokers(series) == [2]


# ── S0 / S6 ──


def test_S0_streak_is_per_sailor():
    """Siblings have their own streaks: one sibling's missed week never lowers the other's."""
    ida = run([2, 2, 2], VEN, "per_tour")
    noah = run([2, 0, 0], VEN, "per_tour")
    assert streaks(ida) == [1, 2, 3]
    assert streaks(noah) == [1, 2, 0]


def test_S6_week_with_zero_sessions_is_recorded_even_when_the_joker_takes_over():
    """The Monday message after a week with 0 sessions (notify) reads ``sessions == 0``, joker or not."""
    series = run([2, 0], VEN, "per_tour")
    assert series[1].sessions == 0 and series[1].joker_used
