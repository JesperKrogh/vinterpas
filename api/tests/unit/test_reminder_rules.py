"""Spec 8 / 12: reminder caps with fake time. ``decide`` is pure, so each rule is a plain example."""

from __future__ import annotations

from datetime import date, datetime, time

import pytest

from vinterpas import clock
from vinterpas.reminders import CHILD, PARENT, YOUTH, FamilyContext, Recipient, decide

IDA, NOAH = "ida", "noah"
SUB = ({"id": "s1", "endpoint": "https://push.example/x", "p256dh": "p", "auth": "a"},)


def at(day: date, hh: int, mm: int = 0) -> datetime:
    return datetime(day.year, day.month, day.day, hh, mm, tzinfo=clock.TZ)


TUE = date(2026, 12, 22)  # anchor day (ISO weekday 2)
WED = date(2026, 12, 23)
SAT = date(2026, 12, 19)  # anchor day (6), weekend time


def parent(**kw) -> Recipient:
    base = dict(key="guardian:g1", role=PARENT, sailor_ids=(IDA, NOAH), subscriptions=SUB)
    return Recipient(**{**base, **kw})


def child(**kw) -> Recipient:
    base = dict(key="device:d1", role=CHILD, sailor_ids=(IDA,), subscriptions=SUB)
    return Recipient(**{**base, **kw})


def ctx(*recipients: Recipient, sessions=None, **kw) -> FamilyContext:
    base = dict(
        family_id="f1",
        locale="da",
        enabled=True,
        anchor_dows=(2, 6),
        sessions=sessions if sessions is not None else {IDA: 0, NOAH: 0},
        recipients=tuple(recipients),
    )
    return FamilyContext(**{**base, **kw})


def one(c: FamilyContext, now: datetime):
    (d,) = decide(c, now)
    return d


def test_sent_on_anchor_day_at_the_family_time():
    d = one(ctx(parent()), at(TUE, 17, 30))
    assert d.send and d.reason == "ok" and d.text_key == "push.reminder.parent_start"


def test_default_times_weekday_1730_weekend_1230():
    assert one(ctx(parent()), at(TUE, 17, 29)).reason == "not_due"
    assert one(ctx(parent()), at(SAT, 12, 30)).send
    assert one(ctx(parent()), at(SAT, 17, 30)).reason == "not_due"  # the weekday time doesn't apply on Saturday


def test_only_on_anchor_days():
    assert one(ctx(parent()), at(WED, 17, 30)).reason == "not_anchor_day"


def test_off_when_the_family_has_not_enabled_reminders():
    assert one(ctx(parent(), enabled=False), at(TUE, 17, 30)).reason == "disabled"


def test_a_late_worker_catches_up_for_two_hours_only():
    assert one(ctx(parent()), at(TUE, 19, 20)).send
    assert one(ctx(parent()), at(TUE, 19, 31)).reason == "not_due"


def test_max_one_per_anchor_day():
    assert one(ctx(parent(sent_today=True)), at(TUE, 17, 30)).reason == "day_cap"


def test_max_two_per_week_and_the_restart_invitation_counts():
    # two earlier pushes this week (e.g. one reminder + the restart invitation) -> nothing more
    assert one(ctx(parent(sent_this_week=2)), at(TUE, 17, 30)).reason == "week_cap"
    assert one(ctx(parent(sent_this_week=1)), at(TUE, 17, 30)).send


def test_nothing_when_all_sailors_are_at_two_of_two():
    c = ctx(parent(), sessions={IDA: 2, NOAH: 3})
    assert one(c, at(TUE, 17, 30)).reason == "all_done"
    assert one(ctx(parent(), sessions={IDA: 2, NOAH: 1}), at(TUE, 17, 30)).send


def test_text_asks_for_one_more_when_somebody_is_at_one():
    d = one(ctx(parent(), sessions={IDA: 1, NOAH: 0}), at(TUE, 17, 30))
    assert d.text_key == "push.reminder.parent_one_more"


def test_nothing_when_the_recipient_logged_today():
    assert one(ctx(parent(logged_today=True)), at(TUE, 17, 30)).reason == "logged_today"


@pytest.mark.parametrize("hh,mm", [(20, 30), (21, 0), (23, 59), (0, 0), (7, 59)])
def test_nothing_at_night(hh, mm):
    # family time set to the night hour so only the quiet-hours rule is in play
    c = ctx(parent(), time_weekday=time(hh, mm), time_weekend=time(hh, mm))
    assert one(c, at(TUE, hh, mm)).reason == "quiet_hours"


def test_just_before_the_night_is_fine_for_a_parent():
    c = ctx(parent(), time_weekday=time(20, 0))
    assert one(c, at(TUE, 20, 29)).send


def test_children_never_get_push_in_school_time():
    c = ctx(child(), time_weekday=time(10, 0), sessions={IDA: 0})
    assert one(c, at(TUE, 10, 0)).reason == "school_time"
    assert one(c, at(TUE, 14, 29)).reason in ("school_time", "not_due")


def test_children_get_push_after_school_on_weekdays_and_in_the_morning_of_a_weekend():
    assert one(ctx(child(), sessions={IDA: 0}), at(TUE, 17, 30)).send
    c = ctx(child(), sessions={IDA: 0}, time_weekend=time(9, 0))
    assert one(c, at(SAT, 9, 0)).send  # 08:00-14:30 is only school time on weekdays


def test_children_never_after_1930_but_parents_may():
    c = ctx(child(), time_weekday=time(19, 45), sessions={IDA: 0})
    assert one(c, at(TUE, 19, 45)).reason == "child_evening"
    assert one(ctx(parent(), time_weekday=time(19, 45)), at(TUE, 19, 45)).send
    assert one(ctx(child(), time_weekday=time(19, 30), sessions={IDA: 0}), at(TUE, 19, 30)).send


def test_child_without_a_subscription_gets_nothing():
    assert one(ctx(child(subscriptions=()), sessions={IDA: 0}), at(TUE, 17, 30)).reason == "no_push"


def test_one_signal_per_pas_parent_skipped_when_the_child_got_push():
    c = ctx(parent(sailor_ids=(IDA,)), child(), sessions={IDA: 0})
    by_key = {d.recipient.key: d for d in decide(c, at(TUE, 17, 30))}
    assert by_key["device:d1"].send
    assert by_key["guardian:g1"].reason == "covered_by_child"


def test_parent_still_reminded_about_a_sibling_without_push():
    c = ctx(parent(), child(), sessions={IDA: 0, NOAH: 0})
    by_key = {d.recipient.key: d for d in decide(c, at(TUE, 17, 30))}
    assert by_key["device:d1"].send and by_key["guardian:g1"].send


def test_a_child_who_already_got_push_earlier_today_still_covers_the_parent():
    c = ctx(parent(sailor_ids=(IDA,)), child(sent_today=True), sessions={IDA: 0})
    by_key = {d.recipient.key: d for d in decide(c, at(TUE, 17, 30))}
    assert by_key["device:d1"].reason == "day_cap" and by_key["guardian:g1"].reason == "covered_by_child"


def test_youth_have_the_same_caps_as_parents_and_no_school_rule():
    y = Recipient(key="youth:y1", role=YOUTH, sailor_ids=("y1",), subscriptions=SUB)
    c = ctx(y, sessions={"y1": 0}, time_weekday=time(10, 0))
    assert one(c, at(TUE, 10, 0)).send
    y2 = Recipient(key="youth:y1", role=YOUTH, sailor_ids=("y1",), subscriptions=SUB, sent_this_week=2)
    assert one(ctx(y2, sessions={"y1": 0}), at(TUE, 17, 30)).reason == "week_cap"


# ── "Lidt hver dag" (ADR-020) ────────────────────────────────────────────────

DAILY_TEXT = "push.reminder.parent_daily"


def test_daily_off_no_push_on_a_non_anchor_day_even_with_a_clean_record():
    assert one(ctx(parent(), daily=False), at(WED, 17, 30)).reason == "not_anchor_day"


def test_daily_on_sends_on_a_non_anchor_day_with_the_daily_text():
    d = one(ctx(parent(), daily=True), at(WED, 17, 30))
    assert d.send and d.text_key == DAILY_TEXT
    anchor = one(ctx(parent(), daily=True), at(TUE, 17, 30))
    assert anchor.text_key == "push.reminder.parent_start"  # anchor day unchanged


def test_daily_on_youth_gets_the_youth_text_on_a_non_anchor_day():
    y = Recipient(key="youth:y1", role=YOUTH, sailor_ids=("y1",), subscriptions=SUB)
    d = one(ctx(y, sessions={"y1": 0}, daily=True), at(WED, 17, 30))
    assert d.send and d.text_key == "push.reminder.youth"


def test_daily_never_the_day_after_a_reminder():
    assert one(ctx(parent(sent_yesterday=True), daily=True), at(WED, 17, 30)).reason == "not_two_days_running"


def test_daily_sent_yesterday_does_not_block_an_anchor_day():
    assert one(ctx(parent(sent_yesterday=True), daily=True), at(TUE, 17, 30)).send


def test_daily_week_cap_is_four_for_parents():
    assert one(ctx(parent(sent_this_week=3), daily=True, anchor_dows=(2,)), at(WED, 17, 30)).send
    assert one(ctx(parent(sent_this_week=4), daily=True, anchor_dows=(2,)), at(WED, 17, 30)).reason == "week_cap"
    assert one(ctx(parent(sent_this_week=4), daily=True), at(TUE, 17, 30)).reason == "week_cap"  # anchor days count too


def test_week_cap_stays_two_when_daily_is_off():
    assert one(ctx(parent(sent_this_week=2), daily=False), at(TUE, 17, 30)).reason == "week_cap"


def test_daily_nothing_when_everyone_is_2_of_2():
    c = ctx(parent(), daily=True, sessions={IDA: 2, NOAH: 2})
    assert one(c, at(WED, 17, 30)).reason == "all_done"


def test_daily_nothing_when_the_recipient_logged_today():
    assert one(ctx(parent(logged_today=True), daily=True), at(WED, 17, 30)).reason == "logged_today"


def test_daily_nothing_in_quiet_hours_and_outside_the_window():
    c = ctx(parent(), daily=True, time_weekday=time(20, 30))
    assert one(c, at(WED, 20, 30)).reason == "quiet_hours"
    assert one(ctx(parent(), daily=True), at(WED, 17, 29)).reason == "not_due"
    assert one(ctx(parent(), daily=True), at(WED, 19, 31)).reason == "not_due"


def test_daily_max_one_per_day():
    assert one(ctx(parent(sent_today=True), daily=True), at(WED, 17, 30)).reason == "day_cap"


def test_daily_one_signal_per_pas_still_holds_on_extra_days():
    y = Recipient(key="youth:y1", role=YOUTH, sailor_ids=("y1",), subscriptions=SUB)
    c = ctx(parent(sailor_ids=("y1",)), y, sessions={"y1": 0}, daily=True)
    by_key = {d.recipient.key: d for d in decide(c, at(WED, 17, 30))}
    assert by_key["youth:y1"].send and by_key["guardian:g1"].reason == "covered_by_child"


def test_child_device_unchanged_with_daily_on_anchor_days_only_and_two_a_week():
    c = ctx(child(), sessions={IDA: 0}, daily=True)
    assert one(c, at(WED, 17, 30)).reason == "not_anchor_day"
    assert one(c, at(TUE, 17, 30)).send
    assert one(ctx(child(sent_this_week=2), sessions={IDA: 0}, daily=True), at(TUE, 17, 30)).reason == "week_cap"


THU, SUN, MON = date(2026, 12, 24), date(2026, 12, 20), date(2026, 12, 21)  # THU is a Thursday here


def test_daily_extra_day_leaves_room_for_the_later_anchor_days_of_the_week():
    c = ctx(parent(sent_this_week=2), daily=True, anchor_dows=(6, 7))
    assert one(c, at(THU, 17, 30)).reason == "reserved_for_anchor"  # 2 + two anchors left = 4
    sat = ctx(parent(sent_this_week=2), daily=True, anchor_dows=(6, 7))
    assert one(sat, at(SAT, 12, 30)).send  # anchor days themselves may still send
    assert one(ctx(parent(sent_this_week=3), daily=True, anchor_dows=(6, 7)), at(SUN, 12, 30)).send
    early = ctx(parent(sent_this_week=1), daily=True, anchor_dows=(6, 7))
    assert one(early, at(THU, 17, 30)).send


def test_daily_not_the_day_before_an_anchor_day():
    c = ctx(parent(), daily=True)  # anchors Tue + Sat
    assert one(c, at(MON, 17, 30)).reason == "not_two_days_running"
    assert one(c, at(date(2026, 12, 18), 17, 30)).reason == "not_two_days_running"  # Friday before Saturday
    assert one(c, at(WED, 17, 30)).send  # Tue, Thu, Sat pattern: Wed is after the anchor, before Thu
    assert one(c, at(date(2026, 12, 24), 17, 30)).send  # Thursday


def test_daily_off_the_day_before_an_anchor_is_still_not_anchor_day():
    assert one(ctx(parent(), daily=False), at(MON, 17, 30)).reason == "not_anchor_day"


def test_daily_extra_day_uses_one_more_text_when_a_sailor_is_at_1_of_2():
    d = one(ctx(parent(), daily=True, sessions={IDA: 1, NOAH: 0}), at(WED, 17, 30))
    assert d.send and d.text_key == "push.reminder.parent_one_more"


def test_daily_youth_cap_is_four():
    y3 = Recipient(key="youth:y1", role=YOUTH, sailor_ids=("y1",), subscriptions=SUB, sent_this_week=3)
    y4 = Recipient(key="youth:y1", role=YOUTH, sailor_ids=("y1",), subscriptions=SUB, sent_this_week=4)
    assert one(ctx(y3, sessions={"y1": 0}, daily=True, anchor_dows=(2,)), at(WED, 17, 30)).send
    assert one(ctx(y4, sessions={"y1": 0}, daily=True, anchor_dows=(2,)), at(WED, 17, 30)).reason == "week_cap"
