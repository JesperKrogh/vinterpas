"""Tours and measuring weeks (spec 1a, rules T1-T4). Owner: scoring.

The foundation implemented ``generate_tour_weeks`` (rule T2), ``create_tour`` and the read helpers
(``tour_for_day``, ``active_tour``, ``next_tour``, ``previous_tour``, ``week_for_day``,
``tour_weeks``) because seed and ``/api/me`` need them. The scoring owner may refine them, but must
keep the signatures. Nothing here hardcodes week numbers: everything comes from ``tour_week``.
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from dataclasses import asdict, dataclass
from datetime import date, timedelta
from typing import Any

from psycopg.types.json import Jsonb

from vinterpas import db

# T2: an ISO week with fewer days than this inside the tour is merged into its neighbour.
MIN_DAYS_OWN_WEEK = 4
# A merged fragment this short is not named in the label ("Uge 2" for Sun 10.1 + week 2).
MIN_DAYS_IN_LABEL = 2


@dataclass(frozen=True)
class TourWeek:
    seq: int
    first_day: date
    last_day: date
    label_da: str
    label_en: str
    iso_weeks: tuple[int, ...]  # the ISO weeks it covers, in order (display/debug only)

    @property
    def days(self) -> int:
        return (self.last_day - self.first_day).days + 1

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)


def _iso_chunks(start: date, end: date) -> list[list[date]]:
    """Days of [start, end] grouped by ISO week, in order."""
    chunks: list[list[date]] = []
    d = start
    while d <= end:
        key = d.isocalendar()[:2]
        if chunks and chunks[-1][0].isocalendar()[:2] == key:
            chunks[-1].append(d)
        else:
            chunks.append([d])
        d += timedelta(days=1)
    return chunks


def _label(parts: Sequence[list[date]]) -> tuple[str, str, tuple[int, ...]]:
    weeks = tuple(p[0].isocalendar()[1] for p in parts)
    shown = [p[0].isocalendar()[1] for p in parts if len(p) >= MIN_DAYS_IN_LABEL or len(parts) == 1]
    if not shown:  # every fragment is tiny (a 2-day tour over a week boundary): name them all
        shown = list(weeks)
    joined = " + ".join(str(w) for w in shown)
    return f"Uge {joined}", f"Week {joined}", weeks


def generate_tour_weeks(start: date, end: date) -> list[TourWeek]:
    """Measuring weeks of a tour after rule T2.

    ISO weeks are clipped to the tour. The first and the last clipped week, when they have fewer
    than 4 days inside the tour, are merged into the neighbouring week inside the tour, so no week
    is unreasonably hard. Examples (spec 1a): Ven Rundt 16.12.2026-05.01.2027 → "Uge 51" (5 days),
    "Uge 52", "Uge 53 + 1" (9 days); Sjælland Rundt 10.01-31.03.2027 → "Uge 2" (includes Sun 10.1),
    "Uge 3" … "Uge 11", "Uge 12 + 13" (10 days) = 11 weeks."""
    if end < start:
        raise ValueError("end before start")
    chunks = _iso_chunks(start, end)
    groups: list[list[list[date]]] = [[c] for c in chunks]
    if len(groups) > 1 and len(chunks[0]) < MIN_DAYS_OWN_WEEK:
        groups[1] = groups[0] + groups[1]
        groups.pop(0)
    if len(groups) > 1 and len(chunks[-1]) < MIN_DAYS_OWN_WEEK:
        groups[-2] = groups[-2] + groups[-1]
        groups.pop()
    weeks: list[TourWeek] = []
    for i, parts in enumerate(groups, start=1):
        label_da, label_en, iso = _label(parts)
        weeks.append(
            TourWeek(
                seq=i,
                first_day=parts[0][0],
                last_day=parts[-1][-1],
                label_da=label_da,
                label_en=label_en,
                iso_weeks=iso,
            )
        )
    return weeks


def seq_for_iso_week(weeks: Iterable[TourWeek], iso_week: int) -> int | None:
    """The measuring week containing an ISO week number (e.g. restart in "week 7")."""
    for w in weeks:
        if iso_week in w.iso_weeks:
            return w.seq
    return None


def create_tour(
    conn: Any,
    *,
    key: str,
    name_da: str,
    name_en: str,
    start_date: date,
    end_date: date,
    joker_policy: str,
    route_total_nm: float,
    is_pilot: bool = False,
    invite_only: bool = False,
    features: dict[str, Any] | None = None,
    crew_competition_from_week: int | None = None,
    restart_week_seqs: Sequence[int] = (),
    participation_target: float = 0.60,
    min_crew_sailors: int = 5,
    backfill_until: date | None = None,
    tour_id: str | None = None,
) -> str:
    """Insert a tour and its generated ``tour_week`` rows; returns the tour id.

    ``backfill_until`` defaults to start + 14 days (user story 14). Overlapping tours are refused by
    the ``tour_no_overlap`` exclusion constraint."""
    if backfill_until is None:
        backfill_until = start_date + timedelta(days=14)
    row = db.one(
        conn,
        "INSERT INTO tour (id, key, name_da, name_en, start_date, end_date, is_pilot, invite_only, features, "
        " crew_competition_from_week, restart_week_seqs, joker_policy, participation_target, route_total_nm, "
        " min_crew_sailors, backfill_until) "
        "VALUES (COALESCE(%s::uuid, gen_random_uuid()), %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) "
        "RETURNING id",
        (
            tour_id,
            key,
            name_da,
            name_en,
            start_date,
            end_date,
            is_pilot,
            invite_only,
            Jsonb(features or {}),
            crew_competition_from_week,
            list(restart_week_seqs),
            joker_policy,
            participation_target,
            route_total_nm,
            min_crew_sailors,
            backfill_until,
        ),
    )
    tid = str(row["id"])
    write_tour_weeks(conn, tid, start_date, end_date)
    return tid


def write_tour_weeks(conn: Any, tour_id: str, start_date: date, end_date: date) -> list[TourWeek]:
    """(Re)generate ``tour_week`` for a tour (admin "regenerate weeks")."""
    weeks = generate_tour_weeks(start_date, end_date)
    db.execute(conn, "DELETE FROM tour_week WHERE tour_id = %s", (tour_id,))
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO tour_week (tour_id, seq, first_day, last_day, label_da, label_en) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            [(tour_id, w.seq, w.first_day, w.last_day, w.label_da, w.label_en) for w in weeks],
        )
    return weeks


def tour_for_day(conn: Any, day: date) -> dict[str, Any] | None:
    """The tour whose [start_date, end_date] contains ``day`` (T1), or None."""
    return db.one(conn, "SELECT * FROM tour WHERE start_date <= %s AND end_date >= %s", (day, day))


def active_tour(conn: Any, day: date) -> dict[str, Any] | None:
    """The tour active on ``day`` (pass ``clock.today()``); None in a harbour stay."""
    return tour_for_day(conn, day)


def next_tour(conn: Any, day: date) -> dict[str, Any] | None:
    """The first tour starting after ``day``, or None."""
    return db.one(conn, "SELECT * FROM tour WHERE start_date > %s ORDER BY start_date LIMIT 1", (day,))


def previous_tour(conn: Any, day: date) -> dict[str, Any] | None:
    """The last tour that ended before ``day``, or None."""
    return db.one(conn, "SELECT * FROM tour WHERE end_date < %s ORDER BY end_date DESC LIMIT 1", (day,))


def week_for_day(conn: Any, tour_id: str, day: date) -> dict[str, Any] | None:
    """The ``tour_week`` row containing ``day`` (R1: a session belongs to this week)."""
    return db.one(
        conn,
        "SELECT * FROM tour_week WHERE tour_id = %s AND first_day <= %s AND last_day >= %s",
        (tour_id, day, day),
    )


def tour_weeks(conn: Any, tour_id: str) -> list[dict[str, Any]]:
    """All measuring weeks of a tour, by seq."""
    return db.all(conn, "SELECT * FROM tour_week WHERE tour_id = %s ORDER BY seq", (tour_id,))


def mode_for_day(conn: Any, day: date) -> str:
    """What Home shows on ``day``: 'tour' | 'harbour_stay' | 'before_first_tour' | 'after_last_tour'.

    A harbour stay (T1) is the gap between two tours: logging is off and streaks are frozen."""
    if active_tour(conn, day):
        return "tour"
    nxt = next_tour(conn, day)
    prev = previous_tour(conn, day)
    if nxt and prev:
        return "harbour_stay"
    if nxt:
        return "before_first_tour"
    return "after_last_tour"
