"""Tour rules T1-T2 (spec 1a) as scoring uses them: measuring weeks, the year change, DST."""

from datetime import UTC, date, timedelta

from vinterpas import clock, scoring
from vinterpas.tours import generate_tour_weeks, seq_for_iso_week


def test_T2_ven_53_plus_1():
    weeks = generate_tour_weeks(date(2026, 12, 16), date(2027, 1, 5))
    assert [w.label_da for w in weeks] == ["Uge 51", "Uge 52", "Uge 53 + 1"]
    assert [w.days for w in weeks] == [5, 7, 9]
    assert weeks[2].iso_weeks == (53, 1)


def test_T2_sjaelland_sunday_10_1_in_week_2_and_12_plus_13():
    weeks = generate_tour_weeks(date(2027, 1, 10), date(2027, 3, 31))
    assert len(weeks) == 11
    assert weeks[0].first_day == date(2027, 1, 10) and weeks[0].iso_weeks == (1, 2) and weeks[0].label_da == "Uge 2"
    assert weeks[-1].label_da == "Uge 12 + 13" and weeks[-1].days == 10
    assert seq_for_iso_week(weeks, 7) == 6


def test_T2_week_53_of_2026_exists_and_year_change():
    assert clock.iso_week(date(2026, 12, 31)) == (2026, 53)
    assert clock.iso_week(date(2027, 1, 1)) == (2026, 53)
    assert clock.iso_week(date(2027, 1, 4)) == (2027, 1)
    weeks = [
        scoring.Week(w.seq, w.first_day, w.last_day) for w in generate_tour_weeks(date(2026, 12, 16), date(2027, 1, 5))
    ]
    assert scoring.week_for_day(weeks, date(2026, 12, 31)).seq == scoring.week_for_day(weeks, date(2027, 1, 4)).seq


def test_T2_dst_week_13_2027():
    """Summer time starts Sunday 28.3.2027 (02:00 → 03:00) inside the merged "Uge 12 + 13"."""
    weeks = [
        scoring.Week(w.seq, w.first_day, w.last_day) for w in generate_tour_weeks(date(2027, 1, 10), date(2027, 3, 31))
    ]
    last = weeks[-1]
    assert (last.first_day, last.last_day) == (date(2027, 3, 22), date(2027, 3, 31))
    # Local midnights on both sides of the switch: +01:00 before, +02:00 after.
    assert clock.start_of_day(date(2027, 3, 28)).utcoffset() == timedelta(hours=1)
    assert clock.start_of_day(date(2027, 3, 29)).utcoffset() == timedelta(hours=2)
    # The Sunday of the switch is 23 hours long (in real time), but it is still one calendar day.
    real = clock.start_of_day(date(2027, 3, 29)).astimezone(UTC) - clock.start_of_day(date(2027, 3, 28)).astimezone(UTC)
    assert real == timedelta(hours=23)
    assert clock.days_between(date(2027, 3, 28), date(2027, 3, 29)) == 1
    # Sessions just before and after local midnight land on the right local day and in the same week.
    for utc_text, local_day in (
        ("2027-03-27T22:30:00+00:00", date(2027, 3, 27)),  # 23:30 CET Saturday
        ("2027-03-28T22:30:00+00:00", date(2027, 3, 29)),  # 00:30 CEST Monday
        ("2027-03-31T21:59:00+00:00", date(2027, 3, 31)),  # 23:59 CEST, last day of the tour
    ):
        day = clock.parse_instant(utc_text).date()
        assert day == local_day
        assert scoring.week_for_day(weeks, day) is last
    assert scoring.week_for_day(weeks, date(2027, 4, 1)) is None
    # Two sessions across the switch complete the week.
    sessions = [
        scoring.Session("a", date(2027, 3, 28), "A", frozenset({"ida"}), False),
        scoring.Session("b", date(2027, 3, 29), "B", frozenset({"ida"}), False),
    ]
    assert scoring.count_sessions(sessions, "ida", last) == (2, 0)
