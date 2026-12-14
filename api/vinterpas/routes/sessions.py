"""Log / list / undo sessions, idempotent offline sync (R1, R2b, T1, backfill). Owner: core-api.

``POST /api/sessions`` is an upsert keyed on the client's uuid, so the offline queue can resend
the same session any number of times and only one row ever exists (spec 12). Everything that
decides the score is computed here, never trusted from the client: the ISO week, ``is_joint`` and
the measuring week (via ``performed_on``).

Who may log what (R2b): a guardian logs for anyone in the family; a child or a young person only
sessions they are in themselves, and may mark family members as taking part.
"""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Any

from flask import Blueprint, jsonify, request

from vinterpas import auth, clock, db, jobs, tours
from vinterpas.errors import ApiError
from vinterpas.routes import _util as u
from vinterpas.routes._util import json_body
from vinterpas.routes.me import request_locale

log = logging.getLogger(__name__)
bp = Blueprint("sessions", __name__)

KINDS = ("A", "B", "long", "micro", "bonus")
MAX_DAYS_BACK = 7  # R1
# ADR-016: a session queued offline is judged against the day it was logged (``logged_on``), as long
# as that day is at most this many days ago. Beyond that it is too stale to trust.
MAX_SYNC_DELAY_DAYS = 14
GUARDIAN_UNDO = timedelta(days=7)  # ADR-009
LOGGER_UNDO = timedelta(hours=24)
MAX_PARTICIPANTS_PER_SESSION = 20
WEEKLY_GOAL = 2  # R2

LOGGERS = ("guardian", "child", "youth")


def _can_undo(p: auth.Principal, row: dict[str, Any], now: datetime) -> bool:
    """ADR-009: a guardian can undo for 7 days, the child or young person who logged it for 24 hours."""
    age = now - row["created_at"]
    if p.kind == "guardian":
        return age <= GUARDIAN_UNDO
    return str(row["logged_by_participant"]) == p.participant_id and age <= LOGGER_UNDO


def _session_rows_json(c: Any, p: auth.Principal, rows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Session rows (joined with the logger's nickname) -> API objects, one query for all participants."""
    if not rows:
        return []
    ids = [r["id"] for r in rows]
    people: dict[str, list[dict[str, Any]]] = {}
    for r in db.all(
        c,
        "SELECT sp.session_id, pa.id, pa.kind, pa.nickname, pa.avatar_key, pa.shares_with_family "
        "FROM session_participant sp "
        "JOIN participant pa ON pa.id = sp.participant_id WHERE sp.session_id = ANY(%s) "
        "ORDER BY pa.created_at, pa.nickname",
        (ids,),
    ):
        # Spec 2.5: a youth who trains independently is invisible to the family (except to itself).
        if r["shares_with_family"] or str(r["id"]) == p.participant_id:
            people.setdefault(str(r["session_id"]), []).append(u.public_participant(r))
    now = clock.now()
    out = []
    for r in rows:
        sid = str(r["id"])
        out.append(
            {
                "id": sid,
                "performed_on": r["performed_on"],
                "iso_year": r["iso_year"],
                "iso_week": r["iso_week"],
                "kind": r["kind"],
                "long_base": r["long_base"],
                "fun": r["fun"],
                "is_joint": r["is_joint"],
                "participants": people.get(sid, []),
                "participant_ids": [x["id"] for x in people.get(sid, [])],
                "logged_by": {"id": str(r["logged_by_participant"]), "nickname": r["logged_by_nickname"]},
                "logged_via": r["logged_via"],
                "created_at": r["created_at"],
                "deleted_at": r["deleted_at"],
                "can_undo": r["deleted_at"] is None and _can_undo(p, r, now),
            }
        )
    return out


# Children and young people see only the sessions they took part in (spec 2.5).
_ONLY_MINE = " AND EXISTS (SELECT 1 FROM session_participant sp WHERE sp.session_id = s.id AND sp.participant_id = %s)"
_SESSION_SELECT = (
    "SELECT s.*, lb.nickname AS logged_by_nickname FROM session_log s "
    "JOIN participant lb ON lb.id = s.logged_by_participant "
)
# Spec 2.5: sessions logged by a youth who trains independently stay hidden from the family.
_NOT_HIDDEN = " AND (lb.shares_with_family OR lb.id = %s)"


def _load_session(c: Any, p: auth.Principal, sid: str) -> dict[str, Any] | None:
    """One session of the caller's family, or None. A child or youth only sees sessions they are in."""
    sql = _SESSION_SELECT + "WHERE s.id = %s AND s.family_id = %s" + _NOT_HIDDEN
    args: list[Any] = [sid, p.family_id, p.participant_id]
    if p.kind != "guardian":
        sql += _ONLY_MINE
        args.append(p.participant_id)
    row = db.one(c, sql, args)
    return _session_rows_json(c, p, [row])[0] if row else None


def _parse_day(value: Any) -> date:
    try:
        return date.fromisoformat(str(value))
    except ValueError:
        raise ApiError(400, "invalid_date") from None


def _reached_goal(c: Any, sailor_ids: list[str], week: dict[str, Any]) -> list[str]:
    """Sailors for whom this session made the week reach exactly 2 sessions (R2: celebrate once)."""
    if not sailor_ids:
        return []
    rows = db.all(
        c,
        "SELECT sp.participant_id, count(*) AS n FROM session_participant sp "
        "JOIN session_log s ON s.id = sp.session_id "
        "WHERE sp.participant_id = ANY(%s) AND s.deleted_at IS NULL AND s.performed_on BETWEEN %s AND %s "
        "GROUP BY sp.participant_id",
        (sailor_ids, week["first_day"], week["last_day"]),
    )
    return sorted(str(r["participant_id"]) for r in rows if r["n"] == WEEKLY_GOAL)


def _new_badges(c: Any, sid: str) -> list[dict[str, Any]]:
    """Badges from the scoring module. A failure there must never lose the session, so it runs in a
    savepoint and the log gets the error."""
    try:
        with c.transaction():
            return list(jobs.award_badges_after_session(c, sid))
    except Exception:
        log.exception("awarding badges for session %s failed", sid)
        return []


def _reference_day(raw: object, today: date) -> date:
    """The day R1's 7-day window and T1 are measured from (ADR-016).

    Normally today. A session that waited in the offline queue carries ``logged_on``, the app's
    today when it was saved; that day counts, so a phone that was offline over the holidays doesn't
    lose its sessions. Only a day within ``MAX_SYNC_DELAY_DAYS`` and not in the future is accepted;
    anything else (missing, malformed, too old) falls back to today."""
    if not isinstance(raw, str):
        return today
    try:
        d = date.fromisoformat(raw)
    except ValueError:
        return today
    if d > today or d < today - timedelta(days=MAX_SYNC_DELAY_DAYS):
        return today
    return d


@bp.post("/api/sessions")
@auth.require(LOGGERS, family=True)
def log_session():
    """Log a session (idempotent upsert by client uuid).

    Rules: R1/T1 the date lies inside a tour, is not in the future and at most 7 days back (or back
    to the tour start while today <= ``tour.backfill_until``); R2b see the module docstring.
    Resending a known id changes nothing and answers 200 with the stored session; a new one is 201
    with ``celebration``: sailors who just reached 2 sessions this week, and the new badges."""
    p = auth.current()
    body = json_body()
    sid = u.parse_uuid(body.get("id"), "invalid_id")
    day = _parse_day(body.get("performed_on"))
    kind = body.get("kind")
    if kind not in KINDS:
        raise ApiError(400, "invalid_kind")
    long_base = body.get("long_base")
    if long_base is not None and (kind != "long" or long_base not in ("A", "B")):
        raise ApiError(400, "invalid_long_base")
    fun = body.get("fun")
    if fun is not None and (isinstance(fun, bool) or fun not in (1, 2, 3)):
        raise ApiError(400, "invalid_fun")
    raw_ids = body.get("participant_ids")
    if not isinstance(raw_ids, list) or not 1 <= len(raw_ids) <= MAX_PARTICIPANTS_PER_SESSION:
        raise ApiError(400, "invalid_participants")
    ids = sorted({u.parse_uuid(x, "invalid_participants") for x in raw_ids})
    today = clock.today()
    ref = _reference_day(body.get("logged_on"), today)
    if day > ref:
        raise ApiError(400, "future_date")
    if not p.participant_id:
        raise ApiError(409, "no_participant")
    if p.kind != "guardian" and p.participant_id not in ids:
        raise ApiError(403, "must_take_part")  # R2b: a child can't log a session they were not in

    with db.conn() as c:
        existing = db.one(c, "SELECT family_id FROM session_log WHERE id = %s", (sid,))
        if existing is not None:
            return _replay(c, p, sid, existing)
        tour = tours.tour_for_day(c, day)
        practice = False
        if tour is None:
            # ADR-021: before the FIRST tour a "prøvepas" may be logged (no points, T1). Between tours
            # and after the last one logging stays off.
            if tours.mode_for_day(c, ref) != "before_first_tour" or day > ref:
                raise ApiError(409, "no_tour_on_date")  # T1: harbour stay and dates between tours
            practice = True
            earliest = ref - timedelta(days=MAX_DAYS_BACK)
        else:
            if tours.active_tour(c, ref) is None:
                raise ApiError(409, "harbour_stay")  # T1: logging is off between tours, also for back-dated days
            earliest = (
                tour["start_date"]
                if tour["backfill_until"] and today <= tour["backfill_until"]  # server's today, not logged_on
                else ref - timedelta(days=MAX_DAYS_BACK)
            )
        if day < earliest:
            raise ApiError(400, "too_old")
        fam = db.one(c, "SELECT status FROM family WHERE id = %s", (p.family_id,))
        if fam["status"] != "active":
            raise ApiError(409, "family_not_active")
        found = db.all(
            c,
            "SELECT id, kind, status, shares_with_family FROM participant WHERE family_id = %s AND id = ANY(%s)",
            (p.family_id, ids),
        )
        if len(found) != len(ids) or any(r["status"] == "left" for r in found):
            raise ApiError(400, "invalid_participants")
        # Spec 2.4/2.5: nobody can mark a youth who trains independently, and that youth logs alone.
        me_hidden = any(str(r["id"]) == p.participant_id and not r["shares_with_family"] for r in found)
        if any(not r["shares_with_family"] and str(r["id"]) != p.participant_id for r in found) or (
            me_hidden and len(ids) > 1
        ):
            raise ApiError(400, "invalid_participants")
        if not practice:
            _ensure_enrolled(c, tour, p.family_id)
        iso_year, iso_week = clock.iso_week(day)
        inserted = db.one(
            c,
            "INSERT INTO session_log (id, family_id, performed_on, iso_year, iso_week, kind, long_base, fun, "
            " logged_by_participant, logged_via, is_joint, created_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT (id) DO NOTHING RETURNING id",
            (sid, p.family_id, day, iso_year, iso_week, kind, long_base, fun, p.participant_id, p.via or "sso",
             len(ids) >= 2, clock.now()),
        )  # fmt: skip
        if inserted is None:  # lost a race against the same uuid: the winner's row is the answer
            return _replay(c, p, sid, db.one(c, "SELECT family_id FROM session_log WHERE id = %s", (sid,)))
        with c.cursor() as cur:
            cur.executemany(
                "INSERT INTO session_participant (session_id, participant_id) VALUES (%s, %s)", [(sid, x) for x in ids]
            )
        if practice:  # ADR-021: nothing to score, no badges, no chart
            celebration = {"goal_reached": [], "new_badges": [], "practice": True}
            return jsonify({"session": _load_session(c, p, sid), "celebration": celebration}), 201
        week = tours.week_for_day(c, str(tour["id"]), day)
        sailors = [str(r["id"]) for r in found if r["kind"] == "sailor" and r["status"] == "active"]
        celebration = {
            "goal_reached": _reached_goal(c, sailors, week) if week else [],
            "new_badges": _new_badges(c, sid),
        }
        return jsonify({"session": _load_session(c, p, sid), "celebration": celebration}), 201


def _replay(c: Any, p: auth.Principal, sid: str, existing: dict[str, Any] | None):
    """A known uuid: return what is stored (nothing is written, nothing is celebrated twice)."""
    if existing is None or str(existing["family_id"]) != p.family_id:
        raise ApiError(409, "id_conflict")  # somebody else's uuid: say nothing about whose
    session = _load_session(c, p, sid)
    if session is None:
        raise ApiError(403, "forbidden")
    return jsonify({"session": session, "celebration": {"goal_reached": [], "new_badges": []}, "duplicate": True})


def _ensure_enrolled(c: Any, tour: dict[str, Any], family_id: str) -> None:
    """A family is on the tour it logs in. Open tours enrol on the first session; an invite-only
    tour (the pilot) needs the enrolment made at onboarding."""
    enrolled = db.value(
        c, "SELECT 1 FROM tour_enrollment WHERE tour_id = %s AND family_id = %s", (tour["id"], family_id)
    )
    if enrolled:
        return
    if tour["invite_only"]:
        raise ApiError(403, "not_enrolled")
    db.execute(
        c,
        "INSERT INTO tour_enrollment (tour_id, family_id, enrolled_at) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
        (tour["id"], family_id, clock.now()),
    )


def _practice_week_sessions(c: Any, p: auth.Principal, today: date):
    """Before the first tour (ADR-021): the prøvepas of the current ISO week (Monday-Sunday)."""
    first = today - timedelta(days=today.weekday())
    sql = _SESSION_SELECT + (
        "WHERE s.family_id = %s AND s.deleted_at IS NULL AND s.performed_on BETWEEN %s AND %s" + _NOT_HIDDEN
    )
    args: list[Any] = [p.family_id, first, first + timedelta(days=6), p.participant_id]
    if p.kind != "guardian":
        sql += _ONLY_MINE
        args.append(p.participant_id)
    rows = db.all(c, sql + " ORDER BY s.performed_on DESC, s.created_at DESC", args)
    return jsonify({"tour_id": None, "week": None, "sessions": _session_rows_json(c, p, rows)})


@bp.get("/api/sessions")
@auth.require(LOGGERS, family=True)
def list_sessions():
    """The sessions of one measuring week (default: this week), newest first.

    Guardians see the whole family; a child or youth only the sessions they took part in (spec 2.5:
    siblings show as dots on Home, not as detail)."""
    p = auth.current()
    today = clock.today()
    raw = request.args.get("week_seq")
    try:
        want = int(raw) if raw is not None else None
    except ValueError:
        raise ApiError(400, "bad_request") from None
    with db.conn() as c:
        locale = request_locale(db.value(c, "SELECT locale FROM family WHERE id = %s", (p.family_id,)), p)
        tour = tours.active_tour(c, today) or tours.previous_tour(c, today)
        if tour is None:
            if want is None and tours.mode_for_day(c, today) == "before_first_tour":
                return _practice_week_sessions(c, p, today)  # ADR-021
            return jsonify({"tour_id": None, "week": None, "sessions": []})
        tid = str(tour["id"])
        week = (
            db.one(c, "SELECT * FROM tour_week WHERE tour_id = %s AND seq = %s", (tid, want))
            if want is not None
            else tours.week_for_day(c, tid, today)
        )
        if week is None:
            if want is not None:
                raise ApiError(404, "not_found")
            return jsonify({"tour_id": tid, "week": None, "sessions": []})
        sql = _SESSION_SELECT + (
            "WHERE s.family_id = %s AND s.deleted_at IS NULL AND s.performed_on BETWEEN %s AND %s" + _NOT_HIDDEN
        )
        args: list[Any] = [p.family_id, week["first_day"], week["last_day"], p.participant_id]
        if p.kind != "guardian":
            sql += _ONLY_MINE
            args.append(p.participant_id)
        rows = db.all(c, sql + " ORDER BY s.performed_on DESC, s.created_at DESC", args)
        return jsonify(
            {
                "tour_id": tid,
                "week": {
                    "seq": week["seq"],
                    "label": week["label_en"] if locale == "en" else week["label_da"],
                    "first_day": week["first_day"],
                    "last_day": week["last_day"],
                },
                "sessions": _session_rows_json(c, p, rows),
            }
        )


@bp.delete("/api/sessions/<sid>")
@auth.require(LOGGERS, family=True)
def undo_session(sid: str):
    """Undo (soft delete): a guardian within 7 days, the logger within 24 hours (ADR-009).

    The row stays with ``deleted_at`` set, and a closed week is recalculated at the next close.
    Undoing twice is fine. Not-yours and not-found look the same."""
    sid = u.path_uuid(sid)
    p = auth.current()
    with db.conn() as c:
        session = _load_session(c, p, sid)
        if session is None:
            raise ApiError(404, "not_found")
        if session["deleted_at"] is None:
            today = clock.today()
            if tours.active_tour(c, today) is None and tours.mode_for_day(c, today) != "before_first_tour":
                raise ApiError(409, "harbour_stay")  # frozen between tours: closed weeks must not change
            if not session["can_undo"]:
                raise ApiError(403, "undo_not_allowed")
            db.execute(c, "UPDATE session_log SET deleted_at = %s WHERE id = %s", (clock.now(), sid))
    return jsonify({"ok": True})
