"""Scheduled jobs (spec 6-7, 11.10). Owner: scoring. Called by the worker and by admin buttons.

Every job is idempotent: running it twice gives identical tables (acceptance criterion 12).
That is why ``close_week`` recomputes weeks 1..seq from the sessions on every run (an undone
session, ADR-009, is picked up at the next close), keeps the first ``closed_at`` and only ever
raises the club boat's distance (R5: never backwards).

Time: ``today`` / ``clock.now()`` is domain time (FAKE_NOW in local/test), so a whole tour can be
played through in one evening. Security windows (expired sessions, codes, login attempts) use
``clock.wall_now()``.
"""

from __future__ import annotations

import logging
from datetime import date, timedelta
from typing import Any

from vinterpas import badges, clock, db, scoring, stats, tours

log = logging.getLogger(__name__)

# Spec 11.10 retention.
INVITATION_RETENTION_DAYS = 30
NOTIFICATION_LOG_MONTHS = 6
INACTIVE_FAMILY_MONTHS = 12
# How long after a tour ends the daily close keeps re-closing its last week (late undo, late job,
# and offline sessions synced up to 14 days late: sessions.MAX_SYNC_DELAY_DAYS, ADR-016).
CLOSE_GRACE_DAYS = 15


def _tour(conn: Any, tour_id: str) -> dict[str, Any]:
    tour = db.one(conn, "SELECT * FROM tour WHERE id = %s", (tour_id,))
    if tour is None:
        raise ValueError(f"unknown tour {tour_id}")
    return tour


def _months_back(d: date, months: int) -> date:
    """``d`` minus whole calendar months (31 March - 1 month = 28/29 February)."""
    y, m = divmod(d.year * 12 + (d.month - 1) - months, 12)
    m += 1
    for day in (d.day, 30, 29, 28):
        try:
            return date(y, m, day)
        except ValueError:
            continue
    raise AssertionError("unreachable")


# ── Week close ───────────────────────────────────────────────────────────────


def close_week(conn: Any, tour_id: str, week_seq: int) -> dict[str, Any]:
    """Materialise ``sailor_week``, ``family_week``, ``crew_week`` and ``club_progress`` for weeks
    1..``week_seq`` of a tour (R2-R5, S1-S5, joker S4) and award week badges (S7). Runs Monday 03:00
    for the week before (``close_due_weeks``); safe to re-run after an undo (ADR-009).

    Weeks are recomputed from week 1 because the streak of week n depends on every week before it;
    stored ``pause_week`` flags are kept where the current status can't tell (``is_pause_week``)."""
    tour = _tour(conn, tour_id)
    td = stats.load_tour(conn, tour)
    if not any(w.seq == week_seq for w in td.weeks):
        raise ValueError(f"tour {tour_id} has no week {week_seq}")
    now = clock.now()
    weeks = [w for w in td.weeks if w.seq <= week_seq]

    # 1. sailor_week (S1-S5) for every sailor enrolled in the tour.
    results: dict[str, list[scoring.SailorWeek]] = {}
    for s in td.sailors.values():
        if s.in_tour:
            results[s.id] = stats.sailor_series(td, s, upto_seq=week_seq, open_seq=None, use_stored=False)
    keep = {(sid, r.seq) for sid, rs in results.items() for r in rs}
    for (sid, seq), _row in list(td.stored.items()):
        if seq <= week_seq and (sid, seq) not in keep:
            db.execute(
                conn,
                "DELETE FROM sailor_week WHERE participant_id = %s AND tour_id = %s AND week_seq = %s",
                (sid, tour_id, seq),
            )
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO sailor_week (participant_id, tour_id, week_seq, sessions, joint_sessions, points, goal_met, "
            " joker_used, pause_week, streak_after, counted_in_crew, closed_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
            "ON CONFLICT (participant_id, tour_id, week_seq) DO UPDATE SET sessions = EXCLUDED.sessions, "
            " joint_sessions = EXCLUDED.joint_sessions, points = EXCLUDED.points, goal_met = EXCLUDED.goal_met, "
            " joker_used = EXCLUDED.joker_used, pause_week = EXCLUDED.pause_week, "
            " streak_after = EXCLUDED.streak_after, counted_in_crew = EXCLUDED.counted_in_crew",
            [
                (
                    sid,
                    tour_id,
                    r.seq,
                    r.sessions,
                    r.joint_sessions,
                    r.points,
                    r.goal_met,
                    r.joker_used,
                    r.pause_week,
                    r.streak_after,
                    r.counted_in_crew,
                    now,
                )
                for sid, rs in results.items()
                for r in rs
            ],
        )

    # 2. family_week (R2a) for every enrolled family, from the week it joined.
    fam_rows = []
    for fid, enrolled_on in td.enrolled_families.items():
        start = scoring.enrolled_from_seq(td.weeks, enrolled_on)
        for w in weeks:
            fam_sessions = [x for x in td.by_week.get(w.seq, []) if x.family_id == fid]
            sailor_res = [
                r for sid, rs in results.items() if td.sailors[sid].family_id == fid for r in rs if r.seq == w.seq
            ]
            if (start is None or w.seq < start) and not fam_sessions:
                continue
            fw = scoring.family_week(sailor_res, fam_sessions)
            fam_rows.append((fid, w.seq, fw))
    fam_closed = _closed_at_map(conn, "family_week", "family_id", tour_id)
    db.execute(conn, "DELETE FROM family_week WHERE tour_id = %s AND week_seq <= %s", (tour_id, week_seq))
    _insert_keep_closed_at(
        conn,
        "family_week",
        ("family_id", "tour_id", "week_seq", "sailors_active", "sailors_goal_met", "joint_sessions", "joint_week"),
        [
            (fid, tour_id, seq, fw.sailors_active, fw.sailors_goal_met, fw.joint_sessions, fw.joint_week)
            for fid, seq, fw in fam_rows
        ],
        now,
        closed=fam_closed,
    )

    # 3. crew_week (R3): one row per crew and week; the joker never changes points.
    crew_rows = []
    for w in weeks:
        pairs = [(td.sailors[sid].crew_id, r) for sid, rs in results.items() for r in rs if r.seq == w.seq]
        totals = scoring.crew_totals(pairs)
        for cid in td.crews:
            pts, n = totals.get(cid, (0, 0))
            score = scoring.crew_score(pts, n, tour["min_crew_sailors"])
            crew_rows.append((cid, tour_id, w.seq, n, pts, scoring.stored_score(score)))
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO crew_week (crew_id, tour_id, week_seq, sailors_counted, points_sum, score) "
            "VALUES (%s, %s, %s, %s, %s, %s) ON CONFLICT (crew_id, tour_id, week_seq) DO UPDATE SET "
            " sailors_counted = EXCLUDED.sailors_counted, points_sum = EXCLUDED.points_sum, score = EXCLUDED.score",
            crew_rows,
        )

    # 4. club_progress (R5) – never backwards – and the port badges.
    totals = _write_progress(conn, td, week_seq)
    new_badges = badges.port_badges(conn, tour, [(t["seq"], t["nm_total"]) for t in totals], _restarts(tour))
    new_badges += badges.badges_for_week(conn, tour_id, week_seq)

    summary = {
        "tour_id": tour_id,
        "week_seq": week_seq,
        "sailors": len(results),
        "families": len({fid for fid, _, _ in fam_rows}),
        "crews": len(td.crews),
        "jokers_used": sum(1 for rs in results.values() for r in rs if r.seq == week_seq and r.joker_used),
        "nm_total": totals[-1]["nm_total"] if totals else 0,
        "new_badges": new_badges,
    }
    brief = {k: v for k, v in summary.items() if k != "new_badges"}
    log.info("close_week %s week %s: %s", tour["key"], week_seq, brief)
    return summary


def _restarts(tour: dict[str, Any]) -> list[int]:
    return list(tour["restart_week_seqs"] or [])


def _closed_at_map(conn: Any, table: str, key_col: str, tour_id: str) -> dict[tuple[str, int], Any]:
    return {
        (str(r[key_col]), r["week_seq"]): r["closed_at"]
        for r in db.all(conn, f"SELECT {key_col}, week_seq, closed_at FROM {table} WHERE tour_id = %s", (tour_id,))  # noqa: S608
    }


def _insert_keep_closed_at(
    conn: Any,
    table: str,
    cols: tuple[str, ...],
    rows: list[tuple[Any, ...]],
    now: Any,
    *,
    closed: dict[tuple[str, int], Any],
) -> None:
    """Insert rows, re-using the ``closed_at`` a previous run gave the same key (idempotency)."""
    sql = f"INSERT INTO {table} ({', '.join(cols)}, closed_at) VALUES ({', '.join(['%s'] * (len(cols) + 1))})"  # noqa: S608
    with conn.cursor() as cur:
        cur.executemany(sql, [(*r, closed.get((str(r[0]), r[2]), now)) for r in rows])


def _write_progress(conn: Any, td: stats.TourData, upto_seq: int) -> list[dict[str, Any]]:
    """R5: upsert ``club_progress`` for weeks 1..upto from the live sessions, floored by what was
    published before, so the boat only ever moves forward."""
    totals = stats.chart_totals(conn, td, upto_seq, live=True)
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO club_progress (tour_id, week_seq, nm_added, nm_total) VALUES (%s, %s, %s, %s) "
            "ON CONFLICT (tour_id, week_seq) DO UPDATE SET nm_added = EXCLUDED.nm_added, nm_total = EXCLUDED.nm_total",
            [(td.tour["id"], t["seq"], t["nm_added"], t["nm_total"]) for t in totals],
        )
    return totals


def close_due_weeks(conn: Any, today: date) -> list[dict[str, Any]]:
    """Close the latest finished week of every tour that is running or just ended.

    Meant to run **daily** at 03:00 (cheap and idempotent): merged weeks don't always end on a
    Sunday (Ven Rundt's "Uge 53 + 1" ends Tuesday 5.1, Sjælland Rundt ends Wednesday 31.3), and a
    missed run catches up the next night."""
    out = []
    for tour in db.all(
        conn,
        "SELECT * FROM tour WHERE start_date < %s AND end_date >= %s ORDER BY start_date",
        (today, today - timedelta(days=CLOSE_GRACE_DAYS)),
    ):
        seq = db.value(conn, "SELECT max(seq) FROM tour_week WHERE tour_id = %s AND last_day < %s", (tour["id"], today))
        if seq is not None:
            out.append(close_week(conn, str(tour["id"]), int(seq)))
    return out


# ── Chart ────────────────────────────────────────────────────────────────────


def update_chart(conn: Any, tour_id: str, today: date) -> dict[str, Any]:
    """Recompute the club boat's position (R5) including the open week; daily in the pilot.

    Writes ``club_progress`` for every week that has started (the open week too), never lowering a
    published total, and awards the port badges of ports the boat has now reached (S7)."""
    tour = _tour(conn, tour_id)
    td = stats.load_tour(conn, tour)
    started = [w.seq for w in td.weeks if w.first_day <= today]
    if not started:
        return {"tour_id": tour_id, "weeks": 0, "nm_total": 0, "new_badges": []}
    totals = _write_progress(conn, td, max(started))
    new_badges = badges.port_badges(conn, tour, [(t["seq"], t["nm_total"]) for t in totals], _restarts(tour))
    return {"tour_id": tour_id, "weeks": len(totals), "nm_total": totals[-1]["nm_total"], "new_badges": new_badges}


# ── Badges after a session ───────────────────────────────────────────────────


def award_badges_after_session(conn: Any, session_id: str) -> list[dict[str, Any]]:
    """Badges earned by one logged session (S7), as ``[{"key", "participant_id"|"family_id"}]``.

    Called by ``POST /api/sessions`` inside the same transaction. In a tour with a live chart
    (the pilot) the boat is moved at once too, so a port reached by this session gives its badge
    in the same celebration."""
    new = badges.badges_for_session(conn, session_id)
    s = db.one(conn, "SELECT performed_on FROM session_log WHERE id = %s", (session_id,))
    if s is not None:
        tour = tours.tour_for_day(conn, s["performed_on"])
        if tour is not None and stats.is_live_chart(tour):
            new += update_chart(conn, str(tour["id"]), clock.today())["new_badges"]
    return new


# ── Retention ────────────────────────────────────────────────────────────────


def run_cleanup(conn: Any, today: date) -> dict[str, int]:
    """Retention (spec 11.10): invitations 30 days after use or expiry, notification_log after
    6 months, feedback at ``delete_after`` (31.03.2027), families without activity for 12 months
    (hard delete with cascade; the audit event has no content, so the family id is gone from every
    table), plus expired sessions, pairing codes and old login attempts.

    Retention dates follow the domain clock (``today``); the security tables use real time."""
    start = clock.start_of_day(today)
    wall = clock.wall_now()
    counts: dict[str, int] = {}
    counts["feedback"] = db.execute(conn, "DELETE FROM feedback WHERE delete_after <= %s", (today,))
    counts["invitations"] = db.execute(
        conn,
        "DELETE FROM invitation WHERE COALESCE(used_at, expires_at) < %s",
        (start - timedelta(days=INVITATION_RETENTION_DAYS),),
    )
    counts["notification_log"] = db.execute(
        conn,
        "DELETE FROM notification_log WHERE sent_at < %s",
        (clock.start_of_day(_months_back(today, NOTIFICATION_LOG_MONTHS)),),
    )
    cutoff = clock.start_of_day(_months_back(today, INACTIVE_FAMILY_MONTHS))
    inactive = db.all(
        conn,
        "SELECT f.id FROM family f WHERE f.created_at < %(cut)s "
        " AND COALESCE(f.status_changed_at, f.created_at) < %(cut)s "
        " AND NOT EXISTS (SELECT 1 FROM session_log s WHERE s.family_id = f.id "
        "   AND (s.performed_on >= %(cutday)s OR s.created_at >= %(cut)s)) "
        " AND NOT EXISTS (SELECT 1 FROM guardian g JOIN app_session a ON a.user_id = g.user_id "
        "   WHERE g.family_id = f.id AND a.last_seen_at >= %(cut)s) "
        " AND NOT EXISTS (SELECT 1 FROM participant p JOIN child_device d ON d.participant_id = p.id "
        "   WHERE p.family_id = f.id AND d.last_seen_at >= %(cut)s)",
        {"cut": cutoff, "cutday": cutoff.date()},
    )
    for r in inactive:
        db.execute(conn, "DELETE FROM family WHERE id = %s", (r["id"],))
        db.execute(
            conn,
            "INSERT INTO audit_event (actor_user_id, action, target, at) VALUES (NULL, 'family_deleted_inactive', "
            "NULL, %s)",
            (clock.now(),),
        )
    counts["families"] = len(inactive)
    counts["app_sessions"] = db.execute(conn, "DELETE FROM app_session WHERE expires_at < %s", (wall,))
    counts["pairing_codes"] = db.execute(
        conn, "DELETE FROM pairing_code WHERE expires_at < %s", (wall - timedelta(days=1),)
    )
    counts["login_attempts"] = db.execute(conn, "DELETE FROM login_attempt WHERE at < %s", (wall - timedelta(days=1),))
    log.info("cleanup %s: %s", today, counts)
    return counts
