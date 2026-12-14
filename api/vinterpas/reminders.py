"""Who gets a reminder now (spec 8 rules and caps), the restart invitation (R6) and the Monday mail. Owner: notify.

Why it looks like this:

* ``decide()`` is a **pure** function over a ``FamilyContext`` (no DB, no clock): every cap in spec 8
  is testable with plain objects and a fake ``now``. The DB wrapper only loads the context, calls it
  and writes ``notification_log`` rows.
* Caps are counted per *recipient* (``notification_log.recipient_key``) and only for push, in the
  ISO week of the domain clock. The restart invitation is logged as a push too, so it counts.
* Nothing here reads the system time: ``now`` is always ``clock.now()`` from the caller, so fake
  time drives reminders (spec 15).

Rules implemented (spec 8):

* Reminders go out on the family's two anchor days at the family time (default weekdays 17:30,
  weekends 12:30), at most 1 per anchor day and 2 per week per recipient.
* None if the recipient already logged (or took part in) a pas today, or all sailors the reminder
  is about are 2/2.
* None between 20:30 and 08:00. A child's device never gets one after 19:30 or on weekdays
  08:00-14:30 (school), and only if a guardian set ``push_allowed``.
* One signal per pas: a parent isn't reminded about a child who got a push the same day.
* Youth 15+ steer their own push with the same caps as parents.

"Lidt hver dag" (ADR-020, optional, off by default, ``family.daily_reminders``):

* Parents and youth 15+ may also get a reminder on non-anchor days, at the family's time, with all
  the rules above (window, quiet hours, 1 per day, not after logging, none when all are 2/2, one
  signal per pas).
* Never the day after a push (``sent_yesterday``, incl. the restart invitation) and never the day
  before an anchor day, so "never two days running" holds (anchors Tue/Sat give Tue, Thu, Sat).
* An extra day never uses up the cap the family's later anchor days of the week need.
* The weekly cap is then ``DAILY_WEEK_CAP`` (4), anchor days included. Without daily it is
  ``WEEK_CAP`` (2). A child's device is unchanged: anchor days only and 2 a week.
"""

from __future__ import annotations

import logging
from collections import defaultdict
from dataclasses import dataclass, field
from datetime import date, datetime, time, timedelta
from typing import Any

from vinterpas import clock, db, i18n, mailer, push, tours

log = logging.getLogger(__name__)

GOAL = 2  # R2: two pas a week is the goal
WEEK_CAP = 2
DAILY_WEEK_CAP = 4  # with "Lidt hver dag" (ADR-020), parents and youth only
QUIET_FROM = time(20, 30)
QUIET_UNTIL = time(8, 0)
CHILD_LATEST = time(19, 30)
SCHOOL_FROM = time(8, 0)
SCHOOL_UNTIL = time(14, 30)
DEFAULT_WEEKDAY_TIME = time(17, 30)
DEFAULT_WEEKEND_TIME = time(12, 30)
# A reminder is sent in the two hours after the family's time, so a late worker catches up
# but "17:30" never turns into a message at 20:00.
SEND_WINDOW = timedelta(hours=2)
LOCK_ID = 7_001_001  # pg advisory lock: only one worker sends at a time
RESTART_QUIET_DAYS = 14  # R6: quiet for 2 weeks or more

PARENT, CHILD, YOUTH = "parent", "child", "youth"


# ── Pure decision ────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Recipient:
    """One person or device that can get a push. ``sailor_ids`` are the sailors it is about."""

    key: str  # guardian:<id> | device:<id> | youth:<id>  (notification_log.recipient_key)
    role: str  # parent | child | youth
    sailor_ids: tuple[str, ...]
    subscriptions: tuple[dict[str, Any], ...] = ()
    logged_today: bool = False  # took part in or logged a pas today
    sent_today: bool = False  # already got a push today
    sent_this_week: int = 0  # pushes in this ISO week (restart invitation included)
    sent_yesterday: bool = False  # got a push yesterday (ADR-020: no extra day two days running)


@dataclass(frozen=True)
class FamilyContext:
    family_id: str
    locale: str
    enabled: bool
    anchor_dows: tuple[int, ...]
    time_weekday: time = DEFAULT_WEEKDAY_TIME
    time_weekend: time = DEFAULT_WEEKEND_TIME
    sessions: dict[str, int] = field(default_factory=dict)  # sailor id -> pas this week
    recipients: tuple[Recipient, ...] = ()
    daily: bool = False  # "Lidt hver dag": also remind on non-anchor days (ADR-020)


@dataclass(frozen=True)
class Decision:
    recipient: Recipient
    send: bool
    reason: str  # "ok" or why not (for tests, logs and the admin)
    text_key: str | None = None


def in_quiet_hours(t: time) -> bool:
    """No push between 20:30 and 08:00 (spec 8)."""
    return t >= QUIET_FROM or t < QUIET_UNTIL


def blocked_for_role(role: str, now: datetime) -> str | None:
    """Reason a push to this kind of recipient can't go out at ``now``, or None. Spec 8:
    quiet hours for everyone; children also never after 19:30 and never 08:00-14:30 on weekdays."""
    t = now.time().replace(tzinfo=None)
    if in_quiet_hours(t):
        return "quiet_hours"
    if role == CHILD:
        if t > CHILD_LATEST:
            return "child_evening"
        if now.isoweekday() <= 5 and SCHOOL_FROM <= t < SCHOOL_UNTIL:
            return "school_time"
    return None


def reminder_time(ctx: FamilyContext, day: date) -> time:
    """The family's chosen time for ``day`` (weekend = Saturday and Sunday)."""
    return ctx.time_weekend if day.isoweekday() >= 6 else ctx.time_weekday


def in_send_window(due: time, now: datetime) -> bool:
    start = datetime.combine(now.date(), due, tzinfo=now.tzinfo)
    return start <= now < start + SEND_WINDOW


def decide(ctx: FamilyContext, now: datetime) -> list[Decision]:
    """One decision per recipient of the family at ``now``. Children and youth are decided first
    so a parent isn't reminded about a child who got a push (one signal per pas)."""
    covered: set[str] = set()
    out: list[Decision] = []
    for r in sorted(ctx.recipients, key=lambda x: x.role == PARENT):
        d = _decide_one(ctx, r, now, covered)
        if r.role != PARENT and (d.send or r.sent_today):
            covered.update(r.sailor_ids)
        out.append(d)
    return out


def _decide_one(ctx: FamilyContext, r: Recipient, now: datetime, covered: set[str]) -> Decision:
    def no(reason: str) -> Decision:
        return Decision(r, False, reason)

    if not ctx.enabled:
        return no("disabled")
    extra_day = now.isoweekday() not in ctx.anchor_dows
    if extra_day and not ctx.daily:
        return no("not_anchor_day")
    if extra_day and r.role == CHILD:
        return no("not_anchor_day")  # child devices: anchor days only
    if not in_send_window(reminder_time(ctx, now.date()), now):
        return no("not_due")
    if not r.subscriptions:
        return no("no_push")
    blocked = blocked_for_role(r.role, now)
    if blocked:
        return no(blocked)
    if r.sent_today:
        return no("day_cap")
    if extra_day and (r.sent_yesterday or (now.date() + timedelta(days=1)).isoweekday() in ctx.anchor_dows):
        return no("not_two_days_running")  # nor the day before an anchor day: that one reminder is coming
    cap = DAILY_WEEK_CAP if ctx.daily and r.role != CHILD else WEEK_CAP
    if r.sent_this_week >= cap:
        return no("week_cap")
    if extra_day:  # an extra day must not use up the cap the family's later anchor days this week need
        later = sum(1 for d in set(ctx.anchor_dows) if d and d > now.isoweekday())
        if r.sent_this_week + later >= cap:
            return no("reserved_for_anchor")
    if r.logged_today:
        return no("logged_today")
    open_ = [s for s in r.sailor_ids if ctx.sessions.get(s, 0) < GOAL]
    if not open_:
        return no("all_done")
    if r.role == PARENT:
        open_ = [s for s in open_ if s not in covered]
        if not open_:
            return no("covered_by_child")
        one_more = any(ctx.sessions.get(s, 0) == 1 for s in open_)
        if one_more:
            return Decision(r, True, "ok", "push.reminder.parent_one_more")
        return Decision(r, True, "ok", "push.reminder.parent_daily" if extra_day else "push.reminder.parent_start")
    return Decision(r, True, "ok", "push.reminder.child" if r.role == CHILD else "push.reminder.youth")


# ── Loading the context ──────────────────────────────────────────────────────


def _week_bounds(today: date) -> tuple[datetime, datetime]:
    """ISO week (Monday 00:00 to next Monday) of ``today`` in Copenhagen."""
    monday = today - timedelta(days=today.isoweekday() - 1)
    return clock.start_of_day(monday), clock.start_of_day(monday + timedelta(days=7))


def _counts(conn: Any, keys: list[str], today: date) -> dict[str, tuple[int, bool, bool]]:
    """recipient_key -> (pushes this ISO week, got one today, got one yesterday).

    The look-back starts at yesterday (it may fall in last week on a Monday), but the weekly count only
    counts this ISO week. Bounded above too, so rewinding fake time is safe."""
    if not keys:
        return {}
    wk0, wk1 = _week_bounds(today)
    d0, d1 = clock.start_of_day(today), clock.start_of_day(today + timedelta(days=1))
    y0 = clock.start_of_day(today - timedelta(days=1))
    rows = db.all(
        conn,
        "SELECT recipient_key, count(*) FILTER (WHERE sent_at >= %s AND sent_at < %s) AS n, "
        " bool_or(sent_at >= %s AND sent_at < %s) AS today, bool_or(sent_at >= %s AND sent_at < %s) AS yesterday "
        "FROM notification_log WHERE channel = 'push' AND recipient_key = ANY(%s) "
        " AND sent_at >= %s AND sent_at < %s GROUP BY recipient_key",
        (wk0, wk1, d0, d1, y0, d0, keys, min(wk0, y0), wk1),
    )
    return {r["recipient_key"]: (int(r["n"]), bool(r["today"]), bool(r["yesterday"])) for r in rows}


def _subscriptions(conn: Any, fids: list[str]) -> dict[str, list[dict[str, Any]]]:
    """recipient_key -> push_subscription rows, for guardians, child devices (allowed + not revoked) and youth."""
    subs: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in db.all(
        conn,
        "SELECT s.*, g.family_id, 'guardian:' || g.id AS rkey FROM push_subscription s "
        "JOIN guardian g ON g.id = s.guardian_id WHERE g.family_id = ANY(%s)",
        (fids,),
    ):
        subs[r["rkey"]].append(r)
    for r in db.all(
        conn,
        "SELECT s.*, p.family_id, 'device:' || d.id AS rkey FROM push_subscription s "
        "JOIN child_device d ON d.id = s.child_device_id AND d.revoked_at IS NULL AND d.push_allowed "
        "JOIN participant p ON p.id = d.participant_id AND p.status = 'active' WHERE p.family_id = ANY(%s)",
        (fids,),
    ):
        subs[r["rkey"]].append(r)
    for r in db.all(
        conn,
        "SELECT s.*, p.family_id, 'youth:' || p.id AS rkey FROM push_subscription s "
        "JOIN participant p ON p.id = s.youth_participant_id AND p.status = 'active' WHERE p.family_id = ANY(%s)",
        (fids,),
    ):
        subs[r["rkey"]].append(r)
    return subs


def _time(value: Any, default: time) -> time:
    return value.replace(tzinfo=None, second=0, microsecond=0) if isinstance(value, time) else default


def load_contexts(conn: Any, now: datetime, tour: dict[str, Any], week: dict[str, Any]) -> list[FamilyContext]:
    """FamilyContexts of every active, enrolled family with reminders on whose anchor day is today (or that has
    "Lidt hver dag" on)."""
    today = now.date()
    dow = now.isoweekday()
    fams = db.all(
        conn,
        "SELECT f.* FROM family f WHERE f.status = 'active' AND f.reminders_enabled AND "
        "(f.daily_reminders OR %s IN (f.anchor1_dow, f.anchor2_dow)) "
        " AND EXISTS (SELECT 1 FROM tour_enrollment e WHERE e.tour_id = %s AND (e.family_id = f.id OR "
        "e.participant_id IN "
        "   (SELECT id FROM participant WHERE family_id = f.id)))",
        (dow, tour["id"]),
    )
    if not fams:
        return []
    fids = [str(f["id"]) for f in fams]
    sailors = db.all(
        conn,
        "SELECT id, family_id, account_type FROM participant WHERE family_id = ANY(%s) AND kind = 'sailor' "
        "AND status = 'active'",
        (fids,),
    )
    week_sessions = {
        str(r["participant_id"]): int(r["n"])
        for r in db.all(
            conn,
            "SELECT sp.participant_id, count(*) AS n FROM session_participant sp JOIN session_log s ON s.id = "
            "sp.session_id "
            "WHERE s.family_id = ANY(%s) AND s.deleted_at IS NULL AND s.performed_on BETWEEN %s AND %s "
            "GROUP BY sp.participant_id",
            (fids, week["first_day"], week["last_day"]),
        )
    }
    involved: dict[str, set[str]] = defaultdict(set)  # family -> participants who logged or took part today
    for r in db.all(
        conn,
        "SELECT s.family_id, s.logged_by_participant AS logger, sp.participant_id AS pid FROM session_log s "
        "LEFT JOIN session_participant sp ON sp.session_id = s.id "
        "WHERE s.family_id = ANY(%s) AND s.deleted_at IS NULL AND s.performed_on = %s",
        (fids, today),
    ):
        involved[str(r["family_id"])].add(str(r["logger"]))
        if r["pid"]:
            involved[str(r["family_id"])].add(str(r["pid"]))
    guardians = db.all(
        conn,
        "SELECT g.id, g.family_id, (SELECT p.id FROM participant p WHERE p.user_id = g.user_id AND "
        "p.account_type = 'guardian') AS pid "
        "FROM guardian g WHERE g.family_id = ANY(%s)",
        (fids,),
    )
    devices = db.all(
        conn,
        "SELECT d.id, d.participant_id, p.family_id FROM child_device d JOIN participant p ON p.id = d.participant_id "
        "WHERE p.family_id = ANY(%s) AND d.revoked_at IS NULL AND d.push_allowed AND p.status = 'active'",
        (fids,),
    )
    subs = _subscriptions(conn, fids)

    by_family_sailors: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for s in sailors:
        by_family_sailors[str(s["family_id"])].append(s)

    cands: list[tuple[str, str, str, tuple[str, ...], str | None]] = []  # family, key, role, sailors, own participant
    for g in guardians:
        f = str(g["family_id"])
        kids = tuple(str(s["id"]) for s in by_family_sailors[f] if s["account_type"] == "child")
        cands.append((f, f"guardian:{g['id']}", PARENT, kids, str(g["pid"]) if g["pid"] else None))
    for d in devices:
        pid = str(d["participant_id"])
        cands.append((str(d["family_id"]), f"device:{d['id']}", CHILD, (pid,), pid))
    for f, ss in by_family_sailors.items():
        for s in ss:
            if s["account_type"] == "youth":
                pid = str(s["id"])
                cands.append((f, f"youth:{pid}", YOUTH, (pid,), pid))
    counts = _counts(conn, [c[1] for c in cands], today)

    by_fam: dict[str, list[Recipient]] = defaultdict(list)
    for f, key, role, ids, own in cands:
        n, sent_today, sent_yesterday = counts.get(key, (0, False, False))
        by_fam[f].append(
            Recipient(
                key=key,
                role=role,
                sailor_ids=ids,
                subscriptions=tuple(subs.get(key, ())),
                logged_today=own is not None and own in involved[f],
                sent_today=sent_today,
                sent_this_week=n,
                sent_yesterday=sent_yesterday,
            )
        )
    out = []
    for f in fams:
        fid = str(f["id"])
        out.append(
            FamilyContext(
                family_id=fid,
                locale=f["locale"],
                enabled=True,
                anchor_dows=tuple(a for a in (f["anchor1_dow"], f["anchor2_dow"]) if a),
                time_weekday=_time(f["reminder_time_weekday"], DEFAULT_WEEKDAY_TIME),
                time_weekend=_time(f["reminder_time_weekend"], DEFAULT_WEEKEND_TIME),
                sessions={str(s["id"]): week_sessions.get(str(s["id"]), 0) for s in by_family_sailors[fid]},
                recipients=tuple(by_fam[fid]),
                daily=bool(f["daily_reminders"]),
            )
        )
    return out


def _current_week(conn: Any, today: date) -> tuple[dict[str, Any], dict[str, Any]] | None:
    tour = tours.active_tour(conn, today)
    week = tours.week_for_day(conn, str(tour["id"]), today) if tour else None
    return (tour, week) if tour and week else None


# ── Reminders ────────────────────────────────────────────────────────────────


def due_reminders(conn: Any, now: datetime) -> list[dict[str, Any]]:
    """Reminders that may be sent at ``now`` (anchor days, quiet hours, 2/week cap, already trained).

    Each item: ``{family_id, recipient_key, role, locale, text_key, subscriptions}``. Nothing is sent
    or written."""
    cw = _current_week(conn, now.date())
    if cw is None:
        return []
    out = []
    for ctx in load_contexts(conn, now, *cw):
        for d in decide(ctx, now):
            if d.send:
                out.append(
                    {
                        "family_id": ctx.family_id,
                        "recipient_key": d.recipient.key,
                        "role": d.recipient.role,
                        "locale": ctx.locale,
                        "text_key": d.text_key,
                        "subscriptions": list(d.recipient.subscriptions),
                    }
                )
    return out


def _log(conn: Any, family_id: str, channel: str, kind: str, key: str, now: datetime) -> None:
    db.execute(
        conn,
        "INSERT INTO notification_log (family_id, channel, kind, sent_at, recipient_key) VALUES (%s, %s, %s, %s, %s)",
        (family_id, channel, kind, now, key),
    )


def payload(locale: str, text_key: str, kind: str = "reminder") -> dict[str, Any]:
    """Generic push content: no names (spec 8). ``badge`` is for the Badging API in the service worker."""
    return {
        "title": i18n.t(locale, "push.title"),
        "body": i18n.t(locale, text_key),
        "url": "/",
        "tag": kind,
        "badge": 1,
    }


def _deliver(conn: Any, item: dict[str, Any], kind: str, now: datetime) -> bool:
    ok = False
    for sub in item["subscriptions"]:
        ok = push.send(conn, sub, payload(item["locale"], item["text_key"], kind)) or ok
    if ok:
        _log(conn, item["family_id"], "push", kind, item["recipient_key"], now)
    return ok


def send_reminders(conn: Any, now: datetime) -> dict[str, int]:
    """Send the due reminders (push) and log them in notification_log; returns counts.

    Includes the restart invitation (R6). A try-lock keeps two workers from sending twice; a push
    that fails is not logged, so the next run may retry within the caps."""
    if not db.value(conn, "SELECT pg_try_advisory_xact_lock(%s)", (LOCK_ID,)):
        return {"sent": 0, "failed": 0, "locked": 1}
    counts = {"sent": 0, "failed": 0}
    for item in due_reminders(conn, now):
        counts["sent" if _deliver(conn, item, "reminder", now) else "failed"] += 1
    counts.update(send_restart_invitations(conn, now))
    return counts


# ── Restart invitation (R6) ──────────────────────────────────────────────────


def is_restart_week(conn: Any, tour: dict[str, Any], week: dict[str, Any], today: date) -> bool:
    """R6: the tour's restart weeks, and the first week of any new tour ("ny tur = altid genstart")."""
    if week["seq"] in (tour["restart_week_seqs"] or []):
        return True
    return week["seq"] == 1 and tours.previous_tour(conn, today) is not None


def send_restart_invitations(conn: Any, now: datetime) -> dict[str, int]:
    """On the first day of a restart week, each sailor quiet for 2+ weeks gets one invitation: to the
    parents for children under 15, to the young person for 15+. By push when they have push (it
    counts in the weekly cap), otherwise by e-mail. Sent at the family's time; once per recipient."""
    today = now.date()
    cw = _current_week(conn, today)
    out = {"restart_push": 0, "restart_email": 0}
    if cw is None or cw[1]["first_day"] != today or not is_restart_week(conn, *cw, today):
        return out
    tour, week = cw
    since = today - timedelta(days=RESTART_QUIET_DAYS)
    quiet = db.all(
        conn,
        "SELECT p.id, p.family_id, p.account_type, p.user_id, f.locale, f.weekly_email_enabled, f.reminders_enabled, "
        "  f.daily_reminders, "
        "  f.reminder_time_weekday, f.reminder_time_weekend FROM participant p JOIN family f ON f.id = p.family_id "
        "WHERE p.kind = 'sailor' AND p.status = 'active' AND f.status = 'active' "
        " AND EXISTS (SELECT 1 FROM tour_enrollment e WHERE e.tour_id = %(tour)s AND (e.family_id = f.id OR "
        "e.participant_id = p.id)) "
        " AND NOT EXISTS (SELECT 1 FROM session_participant sp JOIN session_log s ON s.id = sp.session_id "
        "   WHERE sp.participant_id = p.id AND s.deleted_at IS NULL AND s.performed_on >= %(since)s AND "
        "s.performed_on < %(today)s)",
        {"tour": tour["id"], "since": since, "today": today},
    )
    if not quiet:
        return out
    fids = sorted({str(q["family_id"]) for q in quiet})
    subs = _subscriptions(conn, fids)
    guardians = db.all(conn, "SELECT id, family_id, user_id FROM guardian WHERE family_id = ANY(%s)", (fids,))
    # recipient key -> (family, role, locale, family row, user id for the e-mail lookup)
    targets: dict[str, dict[str, Any]] = {}
    for q in quiet:
        fid = str(q["family_id"])
        if q["account_type"] == "youth":
            targets[f"youth:{q['id']}"] = {"family": q, "role": YOUTH, "user_id": q["user_id"]}
        else:
            for g in guardians:
                if str(g["family_id"]) == fid:
                    targets[f"guardian:{g['id']}"] = {"family": q, "role": PARENT, "user_id": g["user_id"]}
    keys = list(targets)
    counts = _counts(conn, keys, today)
    done = {
        r["recipient_key"]
        for r in db.all(
            conn,
            "SELECT recipient_key FROM notification_log WHERE kind = 'restart_invite' AND recipient_key = "
            "ANY(%s) AND sent_at >= %s",
            (keys, clock.start_of_day(today)),
        )
    }
    for key, tg in targets.items():
        f = tg["family"]
        locale = f["locale"]
        due = _time(
            f["reminder_time_weekend" if today.isoweekday() >= 6 else "reminder_time_weekday"], DEFAULT_WEEKDAY_TIME
        )
        if key in done or not in_send_window(due, now) or blocked_for_role(PARENT, now):
            continue
        fid = str(f["family_id"])
        if subs.get(key) and f["reminders_enabled"]:
            n, sent_today, _ = counts.get(key, (0, False, False))
            if n >= (DAILY_WEEK_CAP if f["daily_reminders"] else WEEK_CAP) or sent_today:
                continue
            item = {
                "family_id": fid,
                "recipient_key": key,
                "locale": locale,
                "text_key": "push.restart.body",
                "subscriptions": subs[key],
            }
            if _deliver(conn, item, "restart_invite", now):
                out["restart_push"] += 1
        elif f["weekly_email_enabled"]:
            email = mailer.resolve_email(tg["user_id"]) if tg["user_id"] else None
            if email and mailer.send_template(
                email, "restart", locale, url=mailer.app_url(), tour_name=tour["name_" + locale]
            ):
                _log(conn, fid, "email", "restart_invite", key, now)
                out["restart_email"] += 1
    return out


# ── Monday e-mail ────────────────────────────────────────────────────────────


def _fmt_nm(locale: str, value: Any) -> str:
    text = f"{float(value):.1f}"
    return text.replace(".", ",") if locale == "da" else text


def _last_closed_week(conn: Any, today: date) -> dict[str, Any] | None:
    """The newest tour week that ended in the last 7 days and has been closed (sailor_week rows)."""
    return db.one(
        conn,
        "SELECT tw.tour_id, tw.seq, tw.label_da, tw.label_en, t.features, t.name_da, t.name_en FROM tour_week tw "
        "JOIN tour t ON t.id = tw.tour_id WHERE tw.last_day < %s AND tw.last_day >= %s "
        " AND EXISTS (SELECT 1 FROM sailor_week sw WHERE sw.tour_id = tw.tour_id AND sw.week_seq = tw.seq) "
        "ORDER BY tw.last_day DESC LIMIT 1",
        (today, today - timedelta(days=7)),
    )


def send_monday_email(conn: Any, now: datetime) -> dict[str, int]:
    """Monday 07:00 status mail to families without push and with weekly_email_enabled.

    Content (spec 8): last week x/2 per sailor, the club boat's distance, the crew percentage when
    crews are on, an unsubscribe link, and (S6) an extra friendly line when a sailor had no pas.
    Runs only on Mondays; once per recipient per day (notification_log), so a re-run is harmless."""
    out = {"families": 0, "sent": 0, "failed": 0}
    today = now.date()
    if today.isoweekday() != 1:
        return out
    wk = _last_closed_week(conn, today)
    if wk is None:
        return out
    fams = db.all(
        conn,
        "SELECT f.* FROM family f WHERE f.status = 'active' AND f.weekly_email_enabled "
        " AND EXISTS (SELECT 1 FROM sailor_week sw JOIN participant p ON p.id = sw.participant_id "
        "   WHERE p.family_id = f.id AND sw.tour_id = %(t)s AND sw.week_seq = %(s)s) "
        " AND NOT EXISTS (SELECT 1 FROM push_subscription s LEFT JOIN guardian g ON g.id = s.guardian_id "
        "   LEFT JOIN participant y ON y.id = s.youth_participant_id WHERE g.family_id = f.id OR y.family_id = f.id)",
        {"t": wk["tour_id"], "s": wk["seq"]},
    )
    chart = db.one(
        conn, "SELECT nm_total FROM club_progress WHERE tour_id = %s AND week_seq = %s", (wk["tour_id"], wk["seq"])
    )
    for f in fams:
        fid = str(f["id"])
        out["families"] += 1
        locale = f["locale"]
        rows = db.all(
            conn,
            "SELECT p.nickname, sw.points, sw.sessions FROM sailor_week sw JOIN participant p ON p.id = "
            "sw.participant_id "
            "WHERE p.family_id = %s AND sw.tour_id = %s AND sw.week_seq = %s ORDER BY p.created_at, p.nickname",
            (fid, wk["tour_id"], wk["seq"]),
        )
        lines = [i18n.t(locale, "email.weekly.line", name=r["nickname"], done=r["points"], goal=GOAL) for r in rows]
        crew_line = ""
        if (wk["features"] or {}).get("crews") and f["crew_id"]:
            crew = db.one(
                conn,
                "SELECT c.name_da, c.name_en, cw.score FROM crew c JOIN crew_week cw ON cw.crew_id = c.id "
                "WHERE c.id = %s AND cw.tour_id = %s AND cw.week_seq = %s",
                (f["crew_id"], wk["tour_id"], wk["seq"]),
            )
            if crew and crew["score"] is not None:
                pct = int(round(float(crew["score"]) * 20) * 5)  # whole percent rounded to 5 (R3)
                crew_line = i18n.t(locale, "email.weekly.crew", crew=crew["name_" + locale], pct=pct)
        chart_line = (
            i18n.t(locale, "email.weekly.chart", nm=_fmt_nm(locale, chart["nm_total"])) if chart is not None else ""
        )
        gentle = i18n.t(locale, "email.weekly.gentle") if any(r["sessions"] == 0 for r in rows) else ""
        recipients = db.all(
            conn,
            "SELECT 'guardian:' || id AS key, user_id, first_name FROM guardian WHERE family_id = %s "
            "UNION ALL SELECT 'youth:' || id, user_id, nickname FROM participant "
            " WHERE family_id = %s AND account_type = 'youth' AND user_id IS NOT NULL "
            "  AND NOT EXISTS (SELECT 1 FROM guardian WHERE family_id = %s)",
            (fid, fid, fid),
        )
        url = mailer.unsubscribe_url(conn, fid)
        for r in recipients:
            already = db.value(
                conn,
                "SELECT 1 FROM notification_log WHERE kind = 'weekly' AND recipient_key = %s AND sent_at >= %s",
                (r["key"], clock.start_of_day(today)),
            )
            email = None if already else mailer.resolve_email(r["user_id"])
            if not email:
                continue
            ok = mailer.send_template(
                email,
                "weekly",
                locale,
                name=r["first_name"],
                week=wk["label_" + locale],
                lines=lines,
                chart_line=chart_line,
                crew_line=crew_line,
                gentle=gentle,
                url=mailer.app_url(),
                unsubscribe_url=url,
            )
            if ok:
                _log(conn, fid, "email", "weekly", r["key"], now)
                out["sent"] += 1
            else:
                out["failed"] += 1
    return out
