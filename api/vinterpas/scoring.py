"""The competition rules as pure functions (spec 6 and 7). Owner: scoring.

No database and no clock in here: every function gets plain values and dataclasses and returns new
ones, so each rule can be unit-tested on its own (``tests/unit/test_scoring_*.py``) and the week-close
job (``jobs.close_week``) and the live Home screen (``stats``) are guaranteed to agree.

Rule ids in comments and docstrings refer to ``docs/scoring.md``:

* R1 a session belongs to the measuring week (``tour_week``) its ``performed_on`` lies in.
* R2 points per sailor per week = min(sessions, 2); goal met at 2. Joint and solo count the same.
* R2a the family week (active sailors, joint week) is for the family view and badges only.
* R3 crew score = points_sum / (2 × counted sailors), NULL below ``min_crew_sailors``.
* R4 stage standing = mean of the non-NULL weekly crew scores inside a stage.
* R5 the club boat: nm per week scaled so 60 % participation reaches home exactly; never backwards.
* S1-S5 streak per sailor; joker auto-used after a missed week (per tour or per calendar month).

Numbers that are shown or stored with one decimal (nm) are computed exactly with ``Fraction`` and
rounded half-up only at the end, so rounding never makes the boat miss the harbour by 0.1 nm.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal
from fractions import Fraction

# R2: the weekly goal, and the cap on points.
GOAL = 2
SESSION_KINDS = ("A", "B", "long", "micro", "bonus")
JOKER_POLICIES = ("per_tour", "per_month")


# ── Plain data ───────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class Week:
    """A measuring week of a tour (rule T2), as stored in ``tour_week``."""

    seq: int
    first_day: date
    last_day: date

    def contains(self, day: date) -> bool:
        return self.first_day <= day <= self.last_day


@dataclass(frozen=True)
class Session:
    """One ``session_log`` row with its participants (rule R1: one row is one session)."""

    id: str
    performed_on: date
    kind: str
    participant_ids: frozenset[str]
    is_joint: bool
    family_id: str | None = None
    logged_by: str | None = None
    logged_via: str = "sso"


@dataclass(frozen=True)
class WeekInput:
    """What one sailor did in one measuring week, before the S-rules are applied."""

    seq: int
    sessions: int = 0
    joint_sessions: int = 0
    enrolled: bool = True  # False for weeks before the sailor joined (S2: they don't count)
    paused: bool = False  # S2: a pause week is neutral; R3: not counted in the crew


@dataclass(frozen=True)
class SailorWeek:
    """The result for one sailor and week; the columns of ``sailor_week``."""

    seq: int
    sessions: int
    joint_sessions: int
    points: int
    goal_met: bool
    joker_used: bool
    pause_week: bool
    streak_after: int
    counted_in_crew: bool
    enrolled: bool = True

    @property
    def measured(self) -> bool:
        """S1: a week counts for the streak when the goal was met or the joker took over."""
        return self.goal_met or self.joker_used


@dataclass(frozen=True)
class StreakState:
    """What carries from one week to the next inside a tour (T3: nothing carries to a new tour)."""

    streak: int = 0
    used_joker_periods: frozenset[str] = field(default_factory=frozenset)


@dataclass(frozen=True)
class FamilyWeek:
    """The columns of ``family_week`` (R2a)."""

    sailors_active: int
    sailors_goal_met: int
    joint_sessions: int
    joint_week: bool


@dataclass(frozen=True)
class Port:
    seq: int
    cumulative_nm: Decimal
    name: str = ""


@dataclass(frozen=True)
class ChartPosition:
    """Where the club boat is (R5): reached ports, the next one and any extra lap."""

    nm_total: Decimal
    reached_seqs: tuple[int, ...]
    next_port_seq: int | None
    nm_to_next: Decimal | None
    extra_lap_nm: Decimal | None


# ── R1 / R2: sessions and points ─────────────────────────────────────────────


def week_for_day(weeks: Iterable[Week], day: date) -> Week | None:
    """R1: the measuring week a session date belongs to, or None outside the tour."""
    for w in weeks:
        if w.contains(day):
            return w
    return None


def points_for(sessions: int) -> int:
    """R2: points are capped at 2, so a third session in a week adds nothing to any score."""
    return max(0, min(sessions, GOAL))


def goal_met_for(sessions: int) -> bool:
    """R2: the weekly goal is 2 sessions; a long session is still one session (spec 1c)."""
    return sessions >= GOAL


def count_sessions(sessions: Iterable[Session], participant_id: str, week: Week) -> tuple[int, int]:
    """R2: (sessions, joint sessions) a participant took part in during ``week``.

    Solo and joint count alike; ``is_joint`` is only reported so the family view can show it.
    Every kind (A, B, long, micro, bonus) counts as exactly one session."""
    n = joint = 0
    for s in sessions:
        if participant_id in s.participant_ids and week.contains(s.performed_on):
            n += 1
            if s.is_joint:
                joint += 1
    return n, joint


def sessions_by_week(sessions: Iterable[Session], weeks: Sequence[Week]) -> dict[int, list[Session]]:
    """R1: group sessions by measuring week seq; sessions outside every week are dropped."""
    out: dict[int, list[Session]] = {w.seq: [] for w in weeks}
    for s in sessions:
        w = week_for_day(weeks, s.performed_on)
        if w is not None:
            out[w.seq].append(s)
    return out


# ── Enrollment and pause (S2, R3) ────────────────────────────────────────────


def enrolled_from_seq(weeks: Sequence[Week], join_day: date | None) -> int | None:
    """S2/R3: the first measuring week a sailor counts in.

    Joining any day of a week makes that whole week count (R3 says ``joined_week <= week``). Joining
    before the tour gives week 1; joining after the last week gives None."""
    if join_day is None:
        return weeks[0].seq if weeks else None
    for w in weeks:
        if join_day <= w.last_day:
            return w.seq
    return None


def is_pause_week(
    week: Week,
    status: str,
    changed_on: date | None,
    stored_pause: bool | None = None,
) -> bool:
    """R3/S2: is ``week`` a pause week for a sailor (or family) with this status?

    Pausing or leaving takes effect from the week the change happens. Resuming counts again only
    from the following week, so the week of the resume itself is still a pause week. Only the
    current status and the time of the last change are stored, so for older weeks after a resume
    we fall back to what the week-close job stored (``stored_pause``). That also holds for weeks
    that ended before the current pause began: an earlier pause (pause, resume, pause again) keeps
    its stored pause flag, so already closed weeks never change after the fact."""
    if status in ("paused", "left"):
        if changed_on is None:
            return True if stored_pause is None else bool(stored_pause)
        if changed_on > week.last_day:
            return bool(stored_pause)  # an earlier pause (if any); we only know what was stored
        return True
    # active
    if changed_on is None:
        return bool(stored_pause)
    if week.first_day <= changed_on <= week.last_day:
        return True  # resumed during this week: counted again from next week
    if changed_on > week.last_day:
        return bool(stored_pause)  # the pause (if any) started earlier; we only know what was stored
    return False


# ── S1-S5: streak and joker ──────────────────────────────────────────────────


def joker_period(policy: str, week: Week) -> str:
    """S3: which joker a week may use. ``per_tour``: one for the whole tour. ``per_month``: one per
    calendar month, and a week belongs to the month of its **last** day (ADR-009)."""
    if policy == "per_tour":
        return "tour"
    if policy == "per_month":
        return f"{week.last_day.year:04d}-{week.last_day.month:02d}"
    raise ValueError(f"unknown joker policy {policy!r}")


def joker_available(state: StreakState, policy: str, week: Week) -> bool:
    """S3: is the joker for ``week``'s period still unused? Unused jokers never carry over."""
    return joker_period(policy, week) not in state.used_joker_periods


def close_sailor_week(state: StreakState, inp: WeekInput, week: Week, policy: str) -> tuple[SailorWeek, StreakState]:
    """S1-S5 for one closed week. Returns the ``sailor_week`` values and the state for next week.

    * Goal met (S1) → the streak grows by one.
    * Goal missed and the period's joker unused (S4) → the joker is used automatically and the week
      counts as measured, so the streak grows. The joker only protects a streak that exists: with a
      streak of 0 there is nothing to protect and the joker is kept for later (docs/scoring.md, S4).
    * Goal missed and no joker (S5) → a new streak starts (0). The UI says "Ny streak starter nu".
    * Pause week (S2) → neutral: the streak neither grows nor falls and no joker is used.
    * Week before enrollment (S2) → does not count, except that a met goal there (backfilled from
      paper, user story 14) is still credited; it is never counted in the crew (R3).
    """
    pts = points_for(inp.sessions)
    met = goal_met_for(inp.sessions)
    joker = False
    streak = state.streak
    used = state.used_joker_periods
    if inp.paused:
        pass
    elif not inp.enrolled:
        if met:
            streak += 1
    elif met:
        streak += 1
    elif streak > 0 and joker_available(state, policy, week):
        joker = True
        streak += 1
        used = used | {joker_period(policy, week)}
    else:
        streak = 0
    result = SailorWeek(
        seq=inp.seq,
        sessions=inp.sessions,
        joint_sessions=inp.joint_sessions,
        points=pts,
        goal_met=met,
        joker_used=joker,
        pause_week=inp.paused,
        streak_after=streak,
        counted_in_crew=inp.enrolled and not inp.paused,
        enrolled=inp.enrolled,
    )
    return result, StreakState(streak=streak, used_joker_periods=frozenset(used))


def open_sailor_week(state: StreakState, inp: WeekInput) -> SailorWeek:
    """The current, still open week as Home shows it right after a session is logged.

    No joker is spent and nothing is reset before the week closes, so the streak on Home can only
    go up during a week: it is the streak so far, plus one as soon as the goal is met."""
    met = goal_met_for(inp.sessions)
    streak = state.streak + (1 if met and not inp.paused else 0)
    return SailorWeek(
        seq=inp.seq,
        sessions=inp.sessions,
        joint_sessions=inp.joint_sessions,
        points=points_for(inp.sessions),
        goal_met=met,
        joker_used=False,
        pause_week=inp.paused,
        streak_after=streak,
        counted_in_crew=inp.enrolled and not inp.paused,
        enrolled=inp.enrolled,
    )


def state_from_rows(rows: Iterable[SailorWeek], weeks: Mapping[int, Week], policy: str) -> StreakState:
    """Rebuild the carried state from stored ``sailor_week`` rows (closed weeks of one tour)."""
    streak = 0
    used: set[str] = set()
    for r in sorted(rows, key=lambda r: r.seq):
        streak = r.streak_after
        if r.joker_used and r.seq in weeks:
            used.add(joker_period(policy, weeks[r.seq]))
    return StreakState(streak=streak, used_joker_periods=frozenset(used))


def streak_series(
    inputs: Sequence[WeekInput],
    weeks: Sequence[Week],
    policy: str,
    *,
    open_seq: int | None = None,
    state: StreakState | None = None,
) -> list[SailorWeek]:
    """S1-S5 over a run of weeks of **one** tour, in order. A new tour starts from a fresh state
    (T3: streak and jokers don't carry over); a harbour stay has no weeks, so streaks are frozen (T1).

    ``open_seq`` marks the week that is still running (see ``open_sailor_week``)."""
    by_seq = {w.seq: w for w in weeks}
    st = state or StreakState()
    out: list[SailorWeek] = []
    for inp in sorted(inputs, key=lambda i: i.seq):
        if open_seq is not None and inp.seq == open_seq:
            out.append(open_sailor_week(st, inp))
            break
        res, st = close_sailor_week(st, inp, by_seq[inp.seq], policy)
        out.append(res)
    return out


def weeks_total(results: Iterable[SailorWeek]) -> int:
    """S5: "måleuger i alt" – weeks with the goal met, across tours. It can only grow.

    Joker weeks protect the streak but are not trained weeks, so they are not added here."""
    return sum(1 for r in results if r.goal_met)


def longest_streak(results: Iterable[SailorWeek]) -> int:
    """S5: the longest streak ever reached, across tours."""
    return max((r.streak_after for r in results), default=0)


def tours_total(tour_ids_with_sessions: Iterable[str]) -> int:
    """T3: "ture i alt" – the tours a sailor took part in (at least one session)."""
    return len(set(tour_ids_with_sessions))


# ── R2a: family week ─────────────────────────────────────────────────────────


def family_week(sailor_results: Iterable[SailorWeek], family_sessions: Iterable[Session]) -> FamilyWeek:
    """R2a: the family's week, for the family view and badges only (never in a score).

    ``family_sessions`` are the family's sessions in the week; a joint session is one with at least
    two participants from the family (adults and guests included)."""
    res = list(sailor_results)
    joint = sum(1 for s in family_sessions if s.is_joint)
    return FamilyWeek(
        sailors_active=sum(1 for r in res if r.sessions >= 1),
        sailors_goal_met=sum(1 for r in res if r.goal_met),
        joint_sessions=joint,
        joint_week=joint >= 1,
    )


# ── R3 / R4: crews ───────────────────────────────────────────────────────────


def crew_score(points_sum: int, sailors_counted: int, min_crew_sailors: int) -> Fraction | None:
    """R3: share of possible points, 0..1. NULL (None) below ``min_crew_sailors``, so nobody can
    work out a single sailor's numbers from a tiny crew. The joker never changes points."""
    if sailors_counted <= 0 or sailors_counted < min_crew_sailors:
        return None
    return Fraction(points_sum, GOAL * sailors_counted)


def crew_totals(results: Iterable[tuple[str | None, SailorWeek]]) -> dict[str, tuple[int, int]]:
    """R3: ``{crew_id: (points_sum, sailors_counted)}`` from (crew, result) pairs of one week.

    Only sailors with ``counted_in_crew`` count; each sailor counts in their own crew, so siblings
    can help different crews."""
    out: dict[str, tuple[int, int]] = {}
    for crew_id, r in results:
        if crew_id is None or not r.counted_in_crew:
            continue
        p, n = out.get(crew_id, (0, 0))
        out[crew_id] = (p + r.points, n + 1)
    return out


def round_half_up(value: Fraction | Decimal | float | int, places: int) -> Decimal:
    """Round like people do (2.5 → 3), not like banks do (2.5 → 2)."""
    if isinstance(value, Fraction):
        d = Decimal(value.numerator) / Decimal(value.denominator)
    else:
        d = Decimal(str(value))
    q = Decimal(1).scaleb(-places)
    return d.quantize(q, rounding=ROUND_HALF_UP)


def score_pct(score: Fraction | Decimal | float | None) -> int | None:
    """R3: a score shown as whole percent, rounded to the nearest 5 % (0.68 → 70)."""
    if score is None:
        return None
    s = score if isinstance(score, Fraction) else Fraction(Decimal(str(score)))
    return int(round_half_up(s * 20, 0)) * 5


def stored_score(score: Fraction | None) -> Decimal | None:
    """R3: the score as stored in ``crew_week.score`` (numeric(4,3))."""
    return None if score is None else round_half_up(score, 3)


def stage_of(restart_week_seqs: Sequence[int], seq: int) -> int:
    """R4/R6: the stage (1-based) a week belongs to. Each restart seq starts a new stage."""
    return 1 + sum(1 for r in sorted(set(restart_week_seqs)) if r <= seq)


def stage_seqs(restart_week_seqs: Sequence[int], n_weeks: int, stage: int) -> list[int]:
    """R4: the week seqs of one stage."""
    return [s for s in range(1, n_weeks + 1) if stage_of(restart_week_seqs, s) == stage]


def stage_average(scores: Mapping[int, Fraction | Decimal | None], seqs: Iterable[int]) -> Fraction | None:
    """R4: the mean of the non-NULL weekly scores in the given weeks (None when there are none)."""
    vals = [scores[s] for s in seqs if scores.get(s) is not None]
    if not vals:
        return None
    total = sum((v if isinstance(v, Fraction) else Fraction(Decimal(str(v)))) for v in vals)
    return total / len(vals)


def competition_seqs(
    restart_week_seqs: Sequence[int], n_weeks: int, stage: int, from_week: int | None, upto_seq: int
) -> list[int]:
    """R4: the weeks of a stage that are in the crew competition so far (``from_week`` .. ``upto``)."""
    if from_week is None:
        return []
    return [s for s in stage_seqs(restart_week_seqs, n_weeks, stage) if from_week <= s <= upto_seq]


def stage_winner(averages: Mapping[str, Fraction | None]) -> str | None:
    """R4: the crew with the best stage average (the pennant "Etape 1: Feva"). Ties: the first id in
    sorted order, so the result is stable. None when no crew has a score."""
    scored = [(v, k) for k, v in averages.items() if v is not None]
    if not scored:
        return None
    best = max(v for v, _ in scored)
    return min(k for v, k in scored if v == best)


# ── R5: the club boat on the chart ───────────────────────────────────────────


def nm_for_week(
    route_total_nm: Fraction | Decimal | float,
    n_weeks: int,
    participation_target: Fraction | Decimal | float,
    points_sum: int,
    sailors_counted: int,
) -> Fraction:
    """R5: ``(route_total / W) × (Σ points / (2 × N)) / participation_target`` for one week.

    At exactly the target participation (60 %) every week, the boat reaches home in the last week.
    A week without counted sailors adds nothing. The value is never negative."""
    if sailors_counted <= 0 or n_weeks <= 0:
        return Fraction(0)
    total = Fraction(Decimal(str(route_total_nm)))
    target = Fraction(Decimal(str(participation_target)))
    share = Fraction(points_sum, GOAL * sailors_counted)
    return max(Fraction(0), total / n_weeks * share / target)


def chart_series(
    route_total_nm: Fraction | Decimal | float,
    n_weeks: int,
    participation_target: Fraction | Decimal | float,
    weeks: Sequence[tuple[int, int]],
    floors: Sequence[Decimal | None] | None = None,
) -> list[tuple[Decimal, Decimal]]:
    """R5 for weeks 1..k: ``[(nm_added, nm_total)]`` with one decimal.

    ``weeks`` holds ``(points_sum, sailors_counted)`` per week. The total is the rounded exact sum,
    so rounding errors never add up. ``floors`` are totals published before (``club_progress``):
    the boat never sails backwards, even if a session is undone after the chart moved."""
    out: list[tuple[Decimal, Decimal]] = []
    exact = Fraction(0)
    prev = Decimal("0.0")
    for i, (pts, n) in enumerate(weeks):
        exact += nm_for_week(route_total_nm, n_weeks, participation_target, pts, n)
        total = round_half_up(exact, 1)
        floor = floors[i] if floors is not None and i < len(floors) else None
        if floor is not None:
            total = max(total, Decimal(floor).quantize(Decimal("0.1")))
        total = max(total, prev)
        out.append((total - prev, total))
        prev = total
    return out


def chart_position(nm_total: Decimal, route_total_nm: Decimal, ports: Sequence[Port]) -> ChartPosition:
    """R5: reached ports, the next port and the distance to it, and the extra lap once the boat has
    passed ``route_total_nm`` (Ven: one more lap round Ven; Sjælland: out to Hesselø)."""
    total = Decimal(nm_total)
    route = Decimal(route_total_nm)
    ordered = sorted(ports, key=lambda p: p.seq)
    reached = tuple(p.seq for p in ordered if Decimal(p.cumulative_nm) <= total)
    nxt = next((p for p in ordered if Decimal(p.cumulative_nm) > total), None)
    extra = total - route if total > route else None
    return ChartPosition(
        nm_total=total,
        reached_seqs=reached,
        next_port_seq=nxt.seq if nxt else None,
        nm_to_next=(Decimal(nxt.cumulative_nm) - total).quantize(Decimal("0.1")) if nxt else None,
        extra_lap_nm=extra.quantize(Decimal("0.1")) if extra is not None else None,
    )


def first_week_reaching(totals: Sequence[tuple[int, Decimal]], cumulative_nm: Decimal) -> int | None:
    """R5/S7: the first week seq whose total reaches a port (for the port badges)."""
    for seq, total in totals:
        if total >= cumulative_nm:
            return seq
    return None


def family_share_nm(nm_added: Sequence[Decimal], family_points: Sequence[int], all_points: Sequence[int]) -> Decimal:
    """R5 (chart screen): "I har givet 18 sm" – the family's share of each week's distance, in
    proportion to its counted sailors' points. Shown to that family only."""
    total = Fraction(0)
    for added, fam, alls in zip(nm_added, family_points, all_points, strict=False):
        if alls > 0 and fam > 0:
            total += Fraction(Decimal(added)) * Fraction(fam, alls)
    return round_half_up(total, 1)
