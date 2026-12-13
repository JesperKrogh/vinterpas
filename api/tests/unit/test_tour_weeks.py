"""Rule T2 (spec 1a): short ISO weeks merge into their neighbour inside the tour."""

from datetime import date

from vinterpas.tours import generate_tour_weeks, seq_for_iso_week


def test_t2_ven_rundt_three_weeks_53_plus_1():
    weeks = generate_tour_weeks(date(2026, 12, 16), date(2027, 1, 5))
    assert [w.label_da for w in weeks] == ["Uge 51", "Uge 52", "Uge 53 + 1"]
    assert [w.label_en for w in weeks] == ["Week 51", "Week 52", "Week 53 + 1"]
    assert weeks[0].first_day == date(2026, 12, 16) and weeks[0].days == 5
    assert weeks[2].first_day == date(2026, 12, 28) and weeks[2].last_day == date(2027, 1, 5)
    assert weeks[2].days == 9


def test_t2_sjaelland_rundt_eleven_weeks():
    weeks = generate_tour_weeks(date(2027, 1, 10), date(2027, 3, 31))
    assert len(weeks) == 11
    # Sunday 10.1 (ISO week 1) belongs to week 2; one day is not worth a "1 +" in the label.
    assert weeks[0].label_da == "Uge 2"
    assert weeks[0].first_day == date(2027, 1, 10) and weeks[0].last_day == date(2027, 1, 17)
    assert weeks[-1].label_da == "Uge 12 + 13"
    assert weeks[-1].first_day == date(2027, 3, 22) and weeks[-1].days == 10
    assert seq_for_iso_week(weeks, 3) == 2  # crew competition starts
    assert seq_for_iso_week(weeks, 7) == 6  # restart (winter holiday)


def test_t2_weeks_cover_every_day_once():
    start, end = date(2026, 12, 16), date(2027, 3, 31)
    weeks = generate_tour_weeks(start, end)
    days = sum(w.days for w in weeks)
    assert days == (end - start).days + 1
    for a, b in zip(weeks, weeks[1:], strict=False):
        assert (b.first_day - a.last_day).days == 1
    assert [w.seq for w in weeks] == list(range(1, len(weeks) + 1))


def test_t2_tiny_tour_is_one_week():
    weeks = generate_tour_weeks(date(2027, 1, 2), date(2027, 1, 5))  # Sat-Tue: 2 + 2 days
    assert len(weeks) == 1
    assert weeks[0].days == 4
    assert weeks[0].label_da == "Uge 53 + 1"


def test_t2_full_week_alone():
    weeks = generate_tour_weeks(date(2027, 1, 4), date(2027, 1, 10))
    assert len(weeks) == 1 and weeks[0].label_da == "Uge 1"
