"""DB reads → scoring → payloads for Home, the chart and badges. Owner: scoring.

The rules live in ``scoring`` (pure); this module only loads rows, turns them into scoring's
dataclasses and shapes the JSON of build contract 5 and 5.1. ``jobs.close_week`` uses the same
loader and the same per-week computation, so what Home shows during a week is exactly what the
week close will store.

Home combines the closed weeks (``sailor_week`` rows, authoritative: they hold the joker that was
used) with a **live** computation of the current week straight from ``session_log``, so the buoys
fill the moment a session is logged. ``today`` always comes from ``clock.today()`` in the caller.

Privacy (spec 2.5 and 11.6): a family only ever sees its own members; a child (and a youth in the
family) sees their own numbers in full and the rest of the family as dots; a youth who trains
independently (``shares_with_family = false``) is invisible to the family. Crew scores and the club
distance are aggregates over many families; a crew below ``min_crew_sailors`` shows no score.
"""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass, field, replace
from datetime import date, datetime, timedelta
from decimal import Decimal
from typing import Any

from vinterpas import badges, clock, db, scoring, tours

# ── Loading one tour ─────────────────────────────────────────────────────────


@dataclass
class Sailor:
    """A sailor (``participant.kind = 'sailor'``) as the rules need them for one tour."""

    id: str
    family_id: str
    nickname: str
    avatar_key: str
    account_type: str
    shares_with_family: bool
    status: str
    status_changed_on: date | None
    family_status: str
    family_status_changed_on: date | None
    crew_id: str | None  # resolved to a crew of this tour (own crew, else the family's), or None
    join_day: date | None
    in_tour: bool  # enrolled in this tour (family or own enrollment)


@dataclass
class TourData:
    tour: dict[str, Any]
    weeks: list[scoring.Week]
    week_rows: dict[int, dict[str, Any]]
    sailors: dict[str, Sailor]
    sessions: list[scoring.Session]
    by_week: dict[int, list[scoring.Session]]
    stored: dict[tuple[str, int], dict[str, Any]]
    crews: dict[str, dict[str, Any]]
    enrolled_families: dict[str, date | None] = field(default_factory=dict)
    # (participant_id, seq) → (sessions, joint sessions); built once so Home stays cheap (R2).
    counts: dict[tuple[str, int], tuple[int, int]] = field(default_factory=dict)

    @property
    def policy(self) -> str:
        return self.tour["joker_policy"]

    @property
    def n_weeks(self) -> int:
        return len(self.weeks)

    def week(self, seq: int) -> scoring.Week:
        return next(w for w in self.weeks if w.seq == seq)


def _local_date(ts: datetime | None) -> date | None:
    return None if ts is None else ts.astimezone(clock.TZ).date()


def _iso_monday(year: int | None, week: int | None) -> date | None:
    if not year or not week:
        return None
    try:
        return date.fromisocalendar(int(year), int(week), 1)
    except ValueError:
        return None


def load_tour(conn: Any, tour: dict[str, Any], *, family_id: str | None = None) -> TourData:
    """Everything the rules need for one tour: weeks, enrolled sailors, sessions, closed weeks.

    ``family_id`` also loads that family's sailors when the family is not enrolled, so a family
    always sees its own numbers (they just don't count in crews or on the chart)."""
    tid = str(tour["id"])
    week_rows = {r["seq"]: r for r in tours.tour_weeks(conn, tid)}
    weeks = [scoring.Week(r["seq"], r["first_day"], r["last_day"]) for r in week_rows.values()]
    crews = {str(r["id"]): r for r in db.all(conn, "SELECT * FROM crew WHERE tour_id = %s ORDER BY key", (tid,))}
    enrolled_families = {
        str(r["family_id"]): _local_date(r["enrolled_at"])
        for r in db.all(
            conn,
            "SELECT family_id, enrolled_at FROM tour_enrollment WHERE tour_id = %s AND family_id IS NOT NULL",
            (tid,),
        )
    }
    rows = db.all(
        conn,
        "SELECT DISTINCT ON (p.id) p.id, p.family_id, p.nickname, p.avatar_key, p.account_type, "
        " p.shares_with_family, p.status, p.status_changed_at, p.crew_id, p.joined_iso_year, p.joined_iso_week, "
        " f.crew_id AS family_crew_id, f.status AS family_status, f.status_changed_at AS family_status_changed_at, "
        " f.joined_iso_year AS f_year, f.joined_iso_week AS f_week, "
        " COALESCE(ep.enrolled_at, ef.enrolled_at) AS enrolled_at "
        "FROM participant p JOIN family f ON f.id = p.family_id "
        "LEFT JOIN tour_enrollment ef ON ef.tour_id = %(tour)s AND ef.family_id = p.family_id "
        "LEFT JOIN tour_enrollment ep ON ep.tour_id = %(tour)s AND ep.participant_id = p.id "
        "WHERE p.kind = 'sailor' AND (ef.id IS NOT NULL OR ep.id IS NOT NULL OR p.family_id = %(family)s) "
        "ORDER BY p.id",
        {"tour": tid, "family": family_id},
    )
    sailors: dict[str, Sailor] = {}
    for r in rows:
        crew = str(r["crew_id"]) if r["crew_id"] and str(r["crew_id"]) in crews else None
        if crew is None and r["family_crew_id"] and str(r["family_crew_id"]) in crews:
            crew = str(r["family_crew_id"])
        joined = _iso_monday(r["joined_iso_year"], r["joined_iso_week"]) or _iso_monday(r["f_year"], r["f_week"])
        enrolled_on = _local_date(r["enrolled_at"])
        candidates = [d for d in (joined, enrolled_on) if d is not None]
        sailors[str(r["id"])] = Sailor(
            id=str(r["id"]),
            family_id=str(r["family_id"]),
            nickname=r["nickname"],
            avatar_key=r["avatar_key"],
            account_type=r["account_type"],
            shares_with_family=bool(r["shares_with_family"]),
            status=r["status"],
            status_changed_on=_local_date(r["status_changed_at"]),
            family_status=r["family_status"],
            family_status_changed_on=_local_date(r["family_status_changed_at"]),
            crew_id=crew,
            join_day=max(candidates) if candidates else None,
            in_tour=r["enrolled_at"] is not None,
        )
    sessions = [
        scoring.Session(
            id=str(r["id"]),
            performed_on=r["performed_on"],
            kind=r["kind"],
            participant_ids=frozenset(str(p) for p in r["people"]),
            is_joint=r["is_joint"],
            family_id=str(r["family_id"]),
            logged_by=str(r["logged_by_participant"]),
            logged_via=r["logged_via"],
        )
        for r in db.all(
            conn,
            "SELECT s.id, s.family_id, s.performed_on, s.kind, s.is_joint, s.logged_by_participant, s.logged_via, "
            " array_agg(sp.participant_id) AS people "
            "FROM session_log s JOIN session_participant sp ON sp.session_id = s.id "
            "WHERE s.deleted_at IS NULL AND s.performed_on BETWEEN %s AND %s GROUP BY s.id",
            (tour["start_date"], tour["end_date"]),
        )
    ]
    stored = {
        (str(r["participant_id"]), r["week_seq"]): r
        for r in db.all(conn, "SELECT * FROM sailor_week WHERE tour_id = %s", (tid,))
    }
    by_week = scoring.sessions_by_week(sessions, weeks)
    counts: dict[tuple[str, int], tuple[int, int]] = {}
    for seq, week_sessions in by_week.items():
        for sess in week_sessions:
            for pid in sess.participant_ids:
                n, joint = counts.get((pid, seq), (0, 0))
                counts[(pid, seq)] = (n + 1, joint + (1 if sess.is_joint else 0))
    return TourData(
        tour=tour,
        weeks=weeks,
        week_rows=week_rows,
        sailors=sailors,
        sessions=sessions,
        by_week=by_week,
        stored=stored,
        crews=crews,
        enrolled_families=enrolled_families,
        counts=counts,
    )


def week_input(td: TourData, s: Sailor, w: scoring.Week) -> scoring.WeekInput | None:
    """The week as the rules see it for one sailor; None for a week before enrollment without
    sessions (nothing to store, nothing to count)."""
    n, joint = td.counts.get((s.id, w.seq), (0, 0))  # same as scoring.count_sessions (R2)
    start = scoring.enrolled_from_seq(td.weeks, s.join_day)
    # A family that is not enrolled still sees its own numbers; it never counts (``Sailor.in_tour``).
    enrolled = start is not None and w.seq >= start
    if not enrolled and n == 0:
        return None
    row = td.stored.get((s.id, w.seq))
    stored_pause = row["pause_week"] if row else None
    paused = scoring.is_pause_week(w, s.status, s.status_changed_on, stored_pause) or scoring.is_pause_week(
        w, s.family_status, s.family_status_changed_on, stored_pause
    )
    return scoring.WeekInput(seq=w.seq, sessions=n, joint_sessions=joint, enrolled=enrolled, paused=paused)


def _row_result(row: dict[str, Any]) -> scoring.SailorWeek:
    return scoring.SailorWeek(
        seq=row["week_seq"],
        sessions=row["sessions"],
        joint_sessions=row["joint_sessions"],
        points=row["points"],
        goal_met=row["goal_met"],
        joker_used=row["joker_used"],
        pause_week=row["pause_week"],
        streak_after=row["streak_after"],
        counted_in_crew=row["counted_in_crew"],
    )


def sailor_series(
    td: TourData, s: Sailor, *, upto_seq: int, open_seq: int | None, use_stored: bool
) -> list[scoring.SailorWeek]:
    """S1-S5 for one sailor, weeks 1..``upto_seq`` of the tour.

    With ``use_stored`` the closed weeks are taken from ``sailor_week`` as long as they form an
    unbroken run from week 1, and the rest is computed. ``open_seq`` is the running week (Home)."""
    by_seq = {w.seq: w for w in td.weeks}
    state = scoring.StreakState()
    out: list[scoring.SailorWeek] = []
    from_store = use_stored
    for w in td.weeks:
        if w.seq > upto_seq:
            break
        row = td.stored.get((s.id, w.seq))
        if from_store and row is not None and w.seq != open_seq:
            res = _row_result(row)
            out.append(res)
            used = set(state.used_joker_periods)
            if res.joker_used:
                used.add(scoring.joker_period(td.policy, by_seq[w.seq]))
            state = scoring.StreakState(res.streak_after, frozenset(used))
            continue
        inp = week_input(td, s, w)
        if inp is None:
            continue  # S2: a week before enrollment without sessions does not exist for the sailor
        from_store = False
        if w.seq == open_seq:
            res = scoring.open_sailor_week(state, inp)
            out.append(_not_counted(res) if not s.in_tour else res)
            break
        res, state = scoring.close_sailor_week(state, inp, w, td.policy)
        out.append(_not_counted(res) if not s.in_tour else res)
    return out


def _not_counted(r: scoring.SailorWeek) -> scoring.SailorWeek:
    return replace(r, counted_in_crew=False)


def week_totals(td: TourData, seq: int) -> tuple[dict[str, tuple[int, int]], int, int, dict[str, int]]:
    """R3/R5 inputs for one week over every sailor in the tour:
    ``(per crew (points_sum, counted), all points, all counted, points per family)``."""
    w = td.week(seq)
    pairs: list[tuple[str | None, scoring.SailorWeek]] = []
    total_pts = total_n = 0
    per_family: dict[str, int] = {}
    for s in td.sailors.values():
        if not s.in_tour:
            continue
        inp = week_input(td, s, w)
        if inp is None:
            continue
        res = scoring.open_sailor_week(scoring.StreakState(), inp)  # points/counted don't need the streak
        pairs.append((s.crew_id, res))
        if res.counted_in_crew:
            total_pts += res.points
            total_n += 1
            per_family[s.family_id] = per_family.get(s.family_id, 0) + res.points
    return scoring.crew_totals(pairs), total_pts, total_n, per_family


def chart_totals(conn: Any, td: TourData, upto_seq: int, *, live: bool) -> list[dict[str, Any]]:
    """R5: ``[{seq, nm_added, nm_total, points, counted, family_points}]`` for weeks 1..upto.

    ``live`` computes from the sessions (pilot: the boat moves daily, and at once after a logged
    session) with the stored totals as a floor, so it never goes backwards. Otherwise only what the
    week close has stored in ``club_progress`` is shown."""
    tid = str(td.tour["id"])
    stored = {r["week_seq"]: r for r in db.all(conn, "SELECT * FROM club_progress WHERE tour_id = %s", (tid,))}
    seqs = [w.seq for w in td.weeks if w.seq <= upto_seq]
    per_week = []
    for seq in seqs:
        _, pts, n, fam = week_totals(td, seq)
        per_week.append((seq, pts, n, fam))
    if live:
        series = scoring.chart_series(
            td.tour["route_total_nm"],
            td.n_weeks,
            td.tour["participation_target"],
            [(pts, n) for _, pts, n, _ in per_week],
            [stored[seq]["nm_total"] if seq in stored else None for seq in seqs],
        )
    else:
        series = []
        prev = Decimal("0.0")
        for seq in seqs:
            if seq not in stored:
                series.append((Decimal("0.0"), prev))
                continue
            total = max(Decimal(stored[seq]["nm_total"]), prev)
            series.append((total - prev, total))
            prev = total
    return [
        {"seq": seq, "nm_added": added, "nm_total": total, "points": pts, "counted": n, "family_points": fam}
        for (seq, pts, n, fam), (added, total) in zip(per_week, series, strict=True)
    ]


def is_live_chart(tour: dict[str, Any]) -> bool:
    """R5: in the pilot the chart is computed daily and live; later tours move at the week close.
    ``features.chart_live`` can switch it on or off per tour without a deploy (spec 1b.8)."""
    feats = tour.get("features") or {}
    return bool(feats.get("chart_live", tour.get("is_pilot")))


# ── Shared helpers ───────────────────────────────────────────────────────────


def _str(v: Any) -> str | None:
    return None if v is None else str(v)


def _name(row: dict[str, Any], locale: str) -> str:
    return row["name_en"] if locale == "en" else row["name_da"]


def _label(row: dict[str, Any], locale: str) -> str:
    return row["label_en"] if locale == "en" else row["label_da"]


def _tour_json(tour: dict[str, Any], locale: str) -> dict[str, Any]:
    return {
        "id": str(tour["id"]),
        "key": tour["key"],
        "name": _name(tour, locale),
        "start_date": tour["start_date"],
        "end_date": tour["end_date"],
        "backfill_until": tour.get("backfill_until"),
        "is_pilot": tour["is_pilot"],
        "features": tour["features"],
    }


def display_tour(conn: Any, today: date) -> tuple[str, dict[str, Any] | None]:
    """Which tour Home and the chart are about: the active one; in a harbour stay or after the last
    tour the one just finished (its numbers are frozen, T1); before the first tour the next one."""
    mode = tours.mode_for_day(conn, today)
    if mode == "tour":
        return mode, tours.active_tour(conn, today)
    if mode == "before_first_tour":
        return mode, tours.next_tour(conn, today)
    return mode, tours.previous_tour(conn, today)


def _history(conn: Any, sailor_ids: list[str], tour: dict[str, Any] | None) -> dict[str, dict[str, int]]:
    """S5/T3 numbers from earlier tours: weeks with the goal met, longest streak, tours taken part in."""
    out: dict[str, dict[str, int]] = {sid: {"weeks": 0, "longest": 0, "tours": 0} for sid in sailor_ids}
    if not sailor_ids:
        return out
    before = tour["start_date"] if tour else date.max
    for r in db.all(
        conn,
        "SELECT sw.participant_id, count(*) FILTER (WHERE sw.goal_met) AS weeks, max(sw.streak_after) AS longest "
        "FROM sailor_week sw JOIN tour t ON t.id = sw.tour_id "
        "WHERE sw.participant_id = ANY(%s::uuid[]) AND t.start_date < %s GROUP BY sw.participant_id",
        (sailor_ids, before),
    ):
        out[str(r["participant_id"])].update(weeks=int(r["weeks"]), longest=int(r["longest"] or 0))
    for r in db.all(
        conn,
        "SELECT sp.participant_id, count(DISTINCT t.id) AS tours FROM session_participant sp "
        "JOIN session_log s ON s.id = sp.session_id AND s.deleted_at IS NULL "
        "JOIN tour t ON s.performed_on BETWEEN t.start_date AND t.end_date "
        "WHERE sp.participant_id = ANY(%s::uuid[]) AND t.start_date < %s GROUP BY sp.participant_id",
        (sailor_ids, before),
    ):
        out[str(r["participant_id"])]["tours"] = int(r["tours"])
    return out


def _training_days(
    conn: Any, sailor_ids: list[str], week: scoring.Week | None
) -> dict[str, tuple[list[str], int]]:
    """Per sailor: the days of the current measuring week with a session, and distinct days overall.

    One query for all sailors; undone sessions never count. The week bounds come from the tour week
    (T2), so a merged week such as "Uge 53 + 1" covers both ISO weeks."""
    out: dict[str, tuple[list[str], int]] = {sid: ([], 0) for sid in sailor_ids}
    if not sailor_ids:
        return out
    first = week.first_day if week else None
    last = week.last_day if week else None
    for r in db.all(
        conn,
        "SELECT sp.participant_id, "
        "  coalesce(array_agg(DISTINCT s.performed_on ORDER BY s.performed_on) "
        "    FILTER (WHERE %s::date IS NOT NULL AND s.performed_on BETWEEN %s::date AND %s::date), '{}') AS days, "
        "  count(DISTINCT s.performed_on) AS total "
        "FROM session_participant sp JOIN session_log s ON s.id = sp.session_id AND s.deleted_at IS NULL "
        "WHERE sp.participant_id = ANY(%s::uuid[]) GROUP BY sp.participant_id",
        (first, first, last, sailor_ids),
    ):
        out[str(r["participant_id"])] = ([d.isoformat() for d in r["days"]], int(r["total"]))
    return out


def _visible_participants(conn: Any, principal: Any) -> list[dict[str, Any]]:
    """Members of the viewer's family the viewer may see (spec 2.5): everyone not 'left', minus a
    youth who trains independently (unless that youth is the viewer)."""
    rows = db.all(
        conn,
        "SELECT * FROM participant WHERE family_id = %s AND status <> 'left' ORDER BY created_at, nickname",
        (principal.family_id,),
    )
    return [r for r in rows if r["shares_with_family"] or str(r["id"]) == principal.participant_id]


# ── /api/home ────────────────────────────────────────────────────────────────


def home_payload(conn: Any, principal: Any, today: date, locale: str = "da") -> dict[str, Any]:
    """The ``/api/home`` payload (contract 5.1) for a guardian, child or youth.

    For a child and a youth, ``sailors`` holds only themselves (``is_viewer: true``) and ``others``
    the rest of the family as dots (spec 2.5). A guardian sees every sailor of the family, and the
    adults and guests as ``others``. Youth with ``shares_with_family=false`` are invisible to the
    family. Numbers: closed weeks from ``sailor_week``, the current week live from the sessions."""
    mode, tour = display_tour(conn, today)
    viewer_kind = principal.kind
    own_only = viewer_kind in ("child", "youth")
    payload: dict[str, Any] = {
        "mode": mode,
        "tour": _tour_json(tour, locale) if tour and mode == "tour" else None,
        "next_tour": None,
        "week": None,
        "practice": None,
        "viewer": {"participant_id": principal.participant_id, "kind": viewer_kind},
        "sailors": [],
        "others": [],
        "family": {"joint_weeks_total": 0, "joint_this_week": False},
        "chart": None,
        "crew": None,
        "week_text": None,
        "badges_unseen": [],
        "prompts": {"weekly_due": False, "final_due": False},
        "notices": [],
    }
    if mode != "tour":
        nxt = tours.next_tour(conn, today)
        if nxt:
            payload["next_tour"] = {"name": _name(nxt, locale), "start_date": nxt["start_date"]}
    if not principal.family_id:
        return payload

    members = _visible_participants(conn, principal)
    td = load_tour(conn, tour, family_id=principal.family_id) if tour else None
    cur_week = None
    if td and mode == "tour":
        cur_week = scoring.week_for_day(td.weeks, today)
    if cur_week is not None:
        wr = td.week_rows[cur_week.seq]
        payload["week"] = {
            "seq": cur_week.seq,
            "label": _label(wr, locale),
            "first_day": cur_week.first_day,
            "last_day": cur_week.last_day,
            "days_left": (cur_week.last_day - today).days,
        }
    if td is None:
        upto, open_seq = 0, None
    elif cur_week is not None:
        upto, open_seq = cur_week.seq, cur_week.seq
    elif mode == "tour":
        upto, open_seq = 0, None
    elif mode == "before_first_tour":
        upto, open_seq = 0, None
    else:
        upto, open_seq = td.n_weeks, None  # harbour stay / after the last tour: frozen (T1)

    sailor_rows = [m for m in members if m["kind"] == "sailor"]
    if own_only:
        sailor_rows = [m for m in sailor_rows if str(m["id"]) == principal.participant_id]
    sailor_ids = [str(m["id"]) for m in sailor_rows]
    history = _history(conn, sailor_ids, tour)
    practice_week = None
    if mode == "before_first_tour":
        # ADR-021 prøvepas: the current Monday-Sunday only drives the day dots; nothing is scored.
        monday = today - timedelta(days=today.weekday())
        practice_week = scoring.Week(0, monday, monday + timedelta(days=6))
        payload["practice"] = {"first_day": practice_week.first_day, "last_day": practice_week.last_day}
    days = _training_days(conn, sailor_ids, cur_week or practice_week)
    if mode == "tour" and cur_week is not None and cur_week.seq == 1 and sailor_ids and tour:
        had_practice = db.value(
            conn,
            "SELECT 1 FROM session_participant sp JOIN session_log s ON s.id = sp.session_id AND s.deleted_at IS NULL "
            "WHERE sp.participant_id = ANY(%s::uuid[]) AND s.performed_on < %s "
            "AND NOT EXISTS (SELECT 1 FROM tour t WHERE s.performed_on BETWEEN t.start_date AND t.end_date) LIMIT 1",
            (sailor_ids, tour["start_date"]),
        )
        if had_practice:
            payload["notices"].append({"key": "home.notice.tour_started", "name": _name(tour, locale)})

    for m in sailor_rows:
        sid = str(m["id"])
        s = td.sailors.get(sid) if td else None
        series = sailor_series(td, s, upto_seq=upto, open_seq=open_seq, use_stored=True) if (td and s) else []
        entry = _sailor_json(td, m, series, history[sid], cur_week, mode, principal, open_seq)
        entry["days_trained"], entry["active_days_total"] = days[sid]
        payload["sailors"].append(entry)
        if series and cur_week is not None and cur_week.seq > 1:
            prev = next((r for r in series if r.seq == cur_week.seq - 1), None)
            if prev is not None and prev.joker_used:
                # S4: "Jokeren tog over i sidste uge. Du sejler videre." (a guardian sees it per sailor)
                key = "home.notice.joker_took_over" if own_only else "home.notice.joker_took_over_for"
                payload["notices"].append({"key": key, "participant_id": sid, "nickname": m["nickname"]})

    # Others: dots only. Who trained this week (any session in the current week).
    week_sessions = td.by_week.get(cur_week.seq, []) if (td and cur_week) else []
    trained = {p for sess in week_sessions if sess.family_id == principal.family_id for p in sess.participant_ids}
    if practice_week is not None:  # ADR-021: the dots follow the practice Monday-Sunday
        trained = {
            str(r["participant_id"])
            for r in db.all(
                conn,
                "SELECT DISTINCT sp.participant_id FROM session_participant sp "
                "JOIN session_log s ON s.id = sp.session_id AND s.deleted_at IS NULL "
                "WHERE s.family_id = %s AND s.performed_on BETWEEN %s AND %s",
                (principal.family_id, practice_week.first_day, practice_week.last_day),
            )
        }
    shown = set(sailor_ids)
    for m in members:
        mid = str(m["id"])
        if mid in shown or (not own_only and m["kind"] == "sailor"):
            continue
        payload["others"].append(
            {
                "participant_id": mid,
                "nickname": m["nickname"],
                "avatar_key": m["avatar_key"],
                "kind": m["kind"],
                "trained_this_week": mid in trained,
            }
        )

    payload["family"] = _family_json(conn, td, principal.family_id, cur_week, week_sessions)
    if td is not None and mode in ("tour", "harbour_stay", "after_last_tour"):
        payload["chart"] = _home_chart(conn, td, principal.family_id, upto if upto else 0, locale)
    if td is not None and cur_week is not None:
        payload["crew"] = crew_payload(conn, td, principal, cur_week.seq, locale)
        wt = db.one(
            conn,
            "SELECT text_da, text_en FROM week_text WHERE tour_id = %s AND week_seq = %s",
            (td.tour["id"], cur_week.seq),
        )
        if wt:
            payload["week_text"] = wt["text_en"] if locale == "en" else wt["text_da"]
        if cur_week.seq in (td.tour["restart_week_seqs"] or []):
            payload["notices"].append({"key": "home.notice.new_stage"})
    payload["badges_unseen"] = [
        {"key": b["badge_key"], "participant_id": _str(b["participant_id"])}
        for b in _badges(conn, principal, unseen=True)
    ]
    payload["prompts"] = feedback_prompts(conn, principal, today)
    return payload


def _sailor_json(
    td: TourData | None,
    m: dict[str, Any],
    series: list[scoring.SailorWeek],
    hist: dict[str, int],
    cur_week: scoring.Week | None,
    mode: str,
    principal: Any,
    open_seq: int | None,
) -> dict[str, Any]:
    sid = str(m["id"])
    current = series[-1] if (series and cur_week is not None and series[-1].seq == cur_week.seq) else None
    streak = series[-1].streak_after if series else 0
    longest = max(hist["longest"], scoring.longest_streak(series))
    total_weeks = hist["weeks"] + scoring.weeks_total(series)
    tours_now = 1 if any(r.sessions > 0 for r in series) else 0
    joker = None
    if td is not None and cur_week is not None:
        closed = [r for r in series if r.seq != open_seq]
        by_seq = {w.seq: w for w in td.weeks}
        used = {scoring.joker_period(td.policy, by_seq[r.seq]) for r in closed if r.joker_used}
        period = scoring.joker_period(td.policy, cur_week)
        available = period not in used
        joker = {
            "available": available,
            "used_this_week": bool(current and current.joker_used),
            "policy": td.policy,
            "month": cur_week.last_day.month if td.policy == "per_month" else None,
            "label_key": "home.joker.ready" if available else "home.joker.used",
        }
    note = None
    if mode in ("harbour_stay", "after_last_tour"):
        note = "home.streak.frozen"
    elif streak == 0 and (hist["weeks"] > 0 or hist["tours"] > 0) and not any(r.streak_after > 0 for r in series):
        note = "home.streak.new_tour"  # T3: "Ny tur – ny streak"
    elif streak == 0 and longest > 0:
        note = "home.streak.restart"  # S5: "Ny streak starter nu" (never "broken")
    return {
        "participant_id": sid,
        "nickname": m["nickname"],
        "avatar_key": m["avatar_key"],
        "status": m["status"],
        "sessions": current.sessions if current else 0,
        "goal": scoring.GOAL,
        "joint_sessions": current.joint_sessions if current else 0,
        "goal_met": bool(current and current.goal_met),
        "pause_week": bool(current and current.pause_week),
        "streak": streak,
        "longest_streak": longest,
        "weeks_total": total_weeks,
        "tours_total": hist["tours"] + tours_now,
        "joker": joker,
        "streak_note_key": note,
        "is_viewer": sid == principal.participant_id,
    }


def _family_json(
    conn: Any,
    td: TourData | None,
    family_id: str,
    cur_week: scoring.Week | None,
    week_sessions: list[scoring.Session],
) -> dict[str, Any]:
    """R2a: joint weeks of the family (never fall) and whether this week already is one."""
    closed = int(
        db.value(
            conn,
            "SELECT count(*) FROM family_week WHERE family_id = %s AND joint_week "
            + ("AND NOT (tour_id = %s AND week_seq >= %s)" if (td and cur_week) else ""),
            (family_id, td.tour["id"], cur_week.seq) if (td and cur_week) else (family_id,),
        )
        or 0
    )
    joint_now = any(s.is_joint for s in week_sessions if s.family_id == family_id)
    return {"joint_weeks_total": closed + (1 if joint_now else 0), "joint_this_week": joint_now}


def _home_chart(conn: Any, td: TourData, family_id: str, upto: int, locale: str) -> dict[str, Any]:
    totals = chart_totals(conn, td, upto, live=is_live_chart(td.tour)) if upto else []
    nm_total = totals[-1]["nm_total"] if totals else Decimal("0.0")
    ports = _ports(conn, td, locale)
    pos = scoring.chart_position(nm_total, Decimal(td.tour["route_total_nm"]), [p["port"] for p in ports])
    nxt = next((p for p in ports if p["port"].seq == pos.next_port_seq), None)
    return {
        "nm_total": nm_total,
        "route_total_nm": td.tour["route_total_nm"],
        "next_port": {"name": nxt["name"], "nm_to": pos.nm_to_next} if nxt else None,
        "extra_lap": {"nm": pos.extra_lap_nm} if pos.extra_lap_nm is not None else None,
        "family_nm": _family_nm(totals, family_id),
    }


def _family_nm(totals: list[dict[str, Any]], family_id: str | None) -> Decimal | None:
    if family_id is None:
        return None
    return scoring.family_share_nm(
        [t["nm_added"] for t in totals],
        [t["family_points"].get(family_id, 0) for t in totals],
        [t["points"] for t in totals],
    )


def _ports(conn: Any, td: TourData, locale: str) -> list[dict[str, Any]]:
    rows = db.all(conn, "SELECT * FROM route_port WHERE tour_id = %s ORDER BY seq", (td.tour["id"],))
    return [
        {
            "row": r,
            "name": _name(r, locale),
            "port": scoring.Port(seq=r["seq"], cumulative_nm=Decimal(r["cumulative_nm"]), name=r["name_da"]),
        }
        for r in rows
    ]


# ── Crews (R3, R4) ───────────────────────────────────────────────────────────


def crew_payload(conn: Any, td: TourData, principal: Any, seq: int, locale: str) -> dict[str, Any] | None:
    """The crew bar on Home (R3) and the stage standing (R4), or None when the tour has no crew
    competition (``features.crews`` off, ``crew_competition_from_week`` unset or not reached yet).

    Only aggregates: one score per crew, NULL below ``min_crew_sailors``, never a family or a rank
    number. ``own`` marks the viewer's crew (a child's own crew; a guardian's family crew)."""
    feats = td.tour.get("features") or {}
    start = td.tour["crew_competition_from_week"]
    if not feats.get("crews") or start is None or seq < start or not td.crews:
        return None
    restarts = list(td.tour["restart_week_seqs"] or [])
    min_n = td.tour["min_crew_sailors"]
    stage = scoring.stage_of(restarts, seq)
    # R4: stage averages from the exact weekly scores (points_sum / possible points), not from the
    # rounded ``crew_week.score`` column, so the average does not change when a week is closed and
    # is rounded to 5 % only once.
    stored = db.all(
        conn,
        "SELECT crew_id, week_seq, points_sum, sailors_counted FROM crew_week WHERE tour_id = %s AND week_seq < %s",
        (td.tour["id"], seq),
    )
    scores: dict[str, dict[int, Any]] = {cid: {} for cid in td.crews}
    for r in stored:
        scores.setdefault(str(r["crew_id"]), {})[r["week_seq"]] = scoring.crew_score(
            r["points_sum"], r["sailors_counted"], min_n
        )
    live, _, _, _ = week_totals(td, seq)
    week_score = {cid: scoring.crew_score(*live.get(cid, (0, 0)), min_n) for cid in td.crews}
    for cid, sc in week_score.items():
        scores[cid][seq] = sc
    in_stage = scoring.competition_seqs(restarts, td.n_weeks, stage, start, seq)
    averages = {cid: scoring.stage_average(scores[cid], in_stage) for cid in td.crews}
    prev_winner = None
    if stage > 1:
        prev_seqs = scoring.competition_seqs(restarts, td.n_weeks, stage - 1, start, td.n_weeks)
        win = scoring.stage_winner({cid: scoring.stage_average(scores[cid], prev_seqs) for cid in td.crews})
        if win:
            prev_winner = {"stage": stage - 1, "name": _name(td.crews[win], locale), "color": td.crews[win]["color"]}
    own = _own_crew(conn, td, principal)
    crews = [
        {
            "crew_id": cid,
            "key": c["key"],
            "name": _name(c, locale),
            "color": c["color"],
            "score_pct": scoring.score_pct(week_score[cid]),
            "too_few": week_score[cid] is None,
            "stage_avg_pct": scoring.score_pct(averages[cid]),
            "is_own": cid == own,
        }
        for cid, c in td.crews.items()
    ]
    crews.sort(key=lambda c: (-(c["score_pct"] if c["score_pct"] is not None else -1), c["name"]))
    mine = next((c for c in crews if c["is_own"]), None)
    return {
        "week_seq": seq,
        "stage": stage,
        "own": mine,
        "crews": crews,
        "previous_stage_winner": prev_winner,
    }


def _own_crew(conn: Any, td: TourData, principal: Any) -> str | None:
    if principal.participant_id and principal.participant_id in td.sailors and principal.kind in ("child", "youth"):
        return td.sailors[principal.participant_id].crew_id
    fam = db.one(conn, "SELECT crew_id FROM family WHERE id = %s", (principal.family_id,))
    if fam and fam["crew_id"] and str(fam["crew_id"]) in td.crews:
        return str(fam["crew_id"])
    for s in td.sailors.values():
        if s.family_id == principal.family_id and s.crew_id:
            return s.crew_id
    return None


# ── /api/chart ───────────────────────────────────────────────────────────────


def chart_payload(conn: Any, principal: Any, today: date, locale: str = "da") -> dict[str, Any]:
    """The ``/api/chart`` payload: route, ports (reached or not), club distance (R5), the family's own
    contribution (only for that family; null for admins/trainers without a family) and nm per week
    with its stage (R6: a new stage gets a new colour on the chart)."""
    mode, tour = display_tour(conn, today)
    if tour is None:
        return {
            "mode": mode,
            "tour": None,
            "route_total_nm": None,
            "nm_total": Decimal("0.0"),
            "extra_lap": None,
            "ports": [],
            "family_nm": None,
            "next_port": None,
            "week_progress": [],
        }
    td = load_tour(conn, tour, family_id=principal.family_id)
    if mode == "tour":
        cur = scoring.week_for_day(td.weeks, today)
        upto = cur.seq if cur else 0
    elif mode == "before_first_tour":
        upto = 0
    else:
        upto = td.n_weeks
    totals = chart_totals(conn, td, upto, live=is_live_chart(tour)) if upto else []
    nm_total = totals[-1]["nm_total"] if totals else Decimal("0.0")
    ports = _ports(conn, td, locale)
    route = Decimal(tour["route_total_nm"])
    pos = scoring.chart_position(nm_total, route, [p["port"] for p in ports])
    nxt = next((p for p in ports if p["port"].seq == pos.next_port_seq), None)
    restarts = list(tour["restart_week_seqs"] or [])
    return {
        "mode": mode,
        "tour": {"id": str(tour["id"]), "key": tour["key"], "name": _name(tour, locale)},
        "route_total_nm": tour["route_total_nm"],
        "nm_total": nm_total,
        "extra_lap": {"nm": pos.extra_lap_nm} if pos.extra_lap_nm is not None else None,
        "ports": [
            {
                "seq": p["row"]["seq"],
                "name": p["name"],
                "cumulative_nm": p["row"]["cumulative_nm"],
                "x": p["row"]["x"],
                "y": p["row"]["y"],
                "reached": p["port"].seq in pos.reached_seqs,
            }
            for p in ports
        ],
        "next_port": {"name": nxt["name"], "nm_to": pos.nm_to_next} if nxt else None,
        "family_nm": _family_nm(totals, principal.family_id) if principal.family_id else None,
        "week_progress": [
            {
                "seq": t["seq"],
                "label": _label(td.week_rows[t["seq"]], locale),
                "nm_added": t["nm_added"],
                "nm_total": t["nm_total"],
                "stage": scoring.stage_of(restarts, t["seq"]),
            }
            for t in totals
        ],
    }


# ── /api/badges ──────────────────────────────────────────────────────────────


def _badge_scope(conn: Any, principal: Any) -> tuple[list[str], bool]:
    """(participant ids whose badges the viewer sees, whether the family badges are included)."""
    if not principal.family_id:
        return [], False
    if principal.kind in ("child", "youth"):
        return ([principal.participant_id] if principal.participant_id else []), principal.shares_with_family
    rows = _visible_participants(conn, principal)
    return [str(r["id"]) for r in rows if r["kind"] == "sailor"], True


def _badges(conn: Any, principal: Any, *, unseen: bool = False) -> list[dict[str, Any]]:
    pids, fam = _badge_scope(conn, principal)
    if not pids and not fam:
        return []
    return db.all(
        conn,
        "SELECT b.badge_key, b.participant_id, b.family_id, b.awarded_at, b.seen_at, p.nickname "
        "FROM badge_award b LEFT JOIN participant p ON p.id = b.participant_id "
        "WHERE (b.participant_id = ANY(%s::uuid[]) OR (%s AND b.family_id = %s)) "
        + ("AND b.seen_at IS NULL " if unseen else "")
        + "ORDER BY b.awarded_at, b.badge_key",
        (pids, fam, principal.family_id),
    )


def badges_payload(conn: Any, principal: Any) -> dict[str, Any]:
    """The ``/api/badges`` payload: earned badges (sailor + family) and ``locked_count``, no criteria
    (S7: badges you don't have yet are a "?" without a hint how to get them)."""
    rows = _badges(conn, principal)
    earned_keys = {r["badge_key"] for r in rows}
    return {
        "earned": [
            {
                "key": r["badge_key"],
                "participant_id": _str(r["participant_id"]),
                "nickname": r["nickname"],
                "family": r["family_id"] is not None,
                "awarded_at": r["awarded_at"],
                "seen": r["seen_at"] is not None,
            }
            for r in rows
        ],
        "locked_count": len(badges.catalogue(conn) - earned_keys),
    }


def mark_badges_seen(conn: Any, principal: Any, keys: Iterable[str] | None = None) -> int:
    """``POST /api/badges/seen``: mark the viewer's unseen badges (all, or only ``keys``) as seen."""
    pids, fam = _badge_scope(conn, principal)
    if not pids and not fam:
        return 0
    key_list = list(keys) if keys is not None else None
    return db.execute(
        conn,
        "UPDATE badge_award SET seen_at = %s WHERE seen_at IS NULL "
        "AND (participant_id = ANY(%s::uuid[]) OR (%s AND family_id = %s)) "
        + ("AND badge_key = ANY(%s)" if key_list is not None else ""),
        (clock.now(), pids, fam, principal.family_id, *([key_list] if key_list is not None else [])),
    )


# ── Celebration and prompts ──────────────────────────────────────────────────


def goal_reached_by_session(conn: Any, session_id: str) -> list[str]:
    """Sailors for whom this session made the week 2/2 (the big celebration, spec 4.4): their
    session count in the session's measuring week is exactly the goal."""
    s = db.one(
        conn, "SELECT family_id, performed_on FROM session_log WHERE id = %s AND deleted_at IS NULL", (session_id,)
    )
    if s is None:
        return []
    tour = tours.tour_for_day(conn, s["performed_on"])
    if tour is None:
        return []
    week = tours.week_for_day(conn, str(tour["id"]), s["performed_on"])
    if week is None:
        return []
    rows = db.all(
        conn,
        "SELECT sp.participant_id, count(*) AS n FROM session_participant sp "
        "JOIN participant p ON p.id = sp.participant_id AND p.kind = 'sailor' "
        "JOIN session_log s ON s.id = sp.session_id AND s.deleted_at IS NULL "
        "WHERE s.performed_on BETWEEN %s AND %s AND sp.participant_id IN "
        " (SELECT participant_id FROM session_participant WHERE session_id = %s) "
        "GROUP BY sp.participant_id",
        (week["first_day"], week["last_day"], session_id),
    )
    return [str(r["participant_id"]) for r in rows if r["n"] == scoring.GOAL]


WEEKLY_PROMPT_FROM_HOUR = 18


def feedback_prompts(conn: Any, principal: Any, today: date) -> dict[str, Any]:
    """Spec 1b.2/1b.4: is the weekly question or the final survey due for this adult or youth?

    * weekly: tours with ``features.feedback``; from Sunday 18:00 through Monday, for the measuring
      week that Sunday belongs to, once per week and person.
    * final: pilot tours with feedback; from the day before the tour ends until the day after
      (Ven Rundt: 4-6 January), once per person.
    Children never get prompts (spec 1b.5). ``GET /api/feedback/prompts`` should return this too."""
    out: dict[str, Any] = {"weekly_due": False, "final_due": False, "weekly_week_seq": None, "tour_id": None}
    if principal.kind not in ("guardian", "youth") or not principal.participant_id:
        return out
    now = clock.now()
    # Which Sunday evening are we in? Sunday from 18:00, or the Monday after it.
    sunday = None
    if today.isoweekday() == 7 and now.hour >= WEEKLY_PROMPT_FROM_HOUR:
        sunday = today
    elif today.isoweekday() == 1:
        sunday = today - timedelta(days=1)
    if sunday is not None:
        tour = tours.tour_for_day(conn, sunday)
        if tour and (tour.get("features") or {}).get("feedback"):
            week = tours.week_for_day(conn, str(tour["id"]), sunday)
            if week:
                done = db.value(
                    conn,
                    "SELECT 1 FROM feedback WHERE participant_id = %s AND tour_id = %s AND kind = 'weekly' "
                    "AND week_seq = %s",
                    (principal.participant_id, tour["id"], week["seq"]),
                )
                out.update(weekly_due=not done, weekly_week_seq=week["seq"], tour_id=str(tour["id"]))
    final_tour = db.one(
        conn,
        "SELECT * FROM tour WHERE is_pilot AND end_date - 1 <= %s AND end_date + 1 >= %s ORDER BY end_date LIMIT 1",
        (today, today),
    )
    if final_tour and (final_tour.get("features") or {}).get("feedback"):
        done = db.value(
            conn,
            "SELECT 1 FROM feedback WHERE participant_id = %s AND tour_id = %s AND kind = 'final'",
            (principal.participant_id, final_tour["id"]),
        )
        out["final_due"] = not done
        out["tour_id"] = out["tour_id"] or str(final_tour["id"])
    return out
