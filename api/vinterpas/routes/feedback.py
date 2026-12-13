"""Pilot feedback: fun score, weekly question, bug report, final survey (spec 1b). Owner: admin-api.

* ``POST /api/feedback/fun``: one tap after a logged session, for every role including children
  (spec 1b.1). Stored in ``session_log.fun``.
* ``POST /api/feedback``: weekly question, bug report and final survey. Guardians and youth only;
  children under 15 never write free text (spec 1b.5), so they get a 403 here.
* ``GET /api/feedback/prompts``: what is due now (delegates to ``stats.feedback_prompts``, so Home
  and this endpoint can never disagree).

Every row in ``feedback`` is pilot data and is deleted automatically on ``DELETE_AFTER`` (spec 1b.6,
``jobs.run_cleanup`` does the deleting). No e-mail or name is ever stored with a row.
"""

from __future__ import annotations

import re
from datetime import date
from typing import Any

from flask import Blueprint, jsonify
from psycopg.types.json import Jsonb

from vinterpas import auth, clock, db, stats, tours
from vinterpas.errors import ApiError
from vinterpas.routes import _util as u
from vinterpas.routes.sessions import _load_session

# Spec 1b.6: all feedback disappears on this day, whatever the kind.
DELETE_AFTER = date(2027, 3, 31)

WEEKLY_MAX_CHARS = 280
LONG_TEXT_MAX_CHARS = 500  # bug report and the free text of the final survey

# Spec 1b.2: the fixed answers to "What was hardest this week?". Labels: feedback.choice.<code>.
WEEKLY_CHOICES = ("no_time", "forgot", "child_unwilling", "app_trouble", "too_easy", "too_hard", "nothing")

# Spec 1b.4: the six 1-5 questions of the final survey. Labels: feedback.final.<code>.
FINAL_QUESTIONS = ("onboarding", "log", "reminders", "pairing", "chart", "continue")

# Spec 1b.3: the technical context a bug report may carry. Anything else is dropped.
TECH_KEYS = ("app_version", "browser", "os", "standalone", "last_screen", "locale", "online")
TECH_VALUE_MAX = 200

_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

bp = Blueprint("feedback", __name__)


def _text(value: Any, limit: int, *, required: bool = False) -> str | None:
    """Free text: trimmed, control characters removed, at most ``limit`` characters.

    Newlines are kept (a bug report may have paragraphs). Empty text is None unless ``required``."""
    if value is None:
        value = ""
    if not isinstance(value, str):
        raise ApiError(400, "invalid_feedback")
    text = _CONTROL.sub("", value).strip()
    if len(text) > limit:
        raise ApiError(400, "feedback_text_too_long")
    if not text:
        if required:
            raise ApiError(400, "invalid_feedback")
        return None
    return text


def _tech_context(value: Any) -> dict[str, Any] | None:
    """Only the known technical fields, short strings or booleans (no screenshots, no identifiers)."""
    if value is None:
        return None
    if not isinstance(value, dict):
        raise ApiError(400, "invalid_feedback")
    out: dict[str, Any] = {}
    for key in TECH_KEYS:
        v = value.get(key)
        if isinstance(v, bool):
            out[key] = v
        elif isinstance(v, str) and v.strip():
            out[key] = _CONTROL.sub("", v).strip()[:TECH_VALUE_MAX]
    return out or None


def _scores(value: Any) -> dict[str, int]:
    """The final survey: known questions only, each answered 1-5."""
    if not isinstance(value, dict) or not value:
        raise ApiError(400, "invalid_feedback")
    out: dict[str, int] = {}
    for key, score in value.items():
        if key not in FINAL_QUESTIONS or isinstance(score, bool) or not isinstance(score, int) or not 1 <= score <= 5:
            raise ApiError(400, "invalid_feedback")
        out[key] = score
    return out


@bp.post("/api/feedback/fun")
@auth.require(("guardian", "child", "youth"), family=True)
def post_fun():
    """The one-tap "How was it?" after a session (1 = great, 2 = fine, 3 = hard).

    A guardian may answer for any session of the family; a child or a youth only for sessions they
    took part in (R2b), and a session logged by a youth who trains independently stays hidden from
    the family (spec 2.5): the same visibility as ``GET /api/sessions/<id>``. Anything else is a
    404, exactly like a missing session. Answering again simply replaces the answer, so an offline
    retry is harmless."""
    body = u.json_body()
    p = auth.current()
    session_id = u.parse_uuid(body.get("session_id"))
    fun = body.get("fun")
    if isinstance(fun, bool) or not isinstance(fun, int) or not 1 <= fun <= 3:
        raise ApiError(400, "invalid_fun")
    with db.conn() as c:
        row = _load_session(c, p, session_id)
        # Another family's session, or one the caller may not see, looks exactly like a missing one.
        if row is None or row["deleted_at"] is not None:
            raise ApiError(404, "not_found")
        db.execute(c, "UPDATE session_log SET fun = %s WHERE id = %s", (fun, session_id))
    return jsonify({"ok": True, "session_id": session_id, "fun": fun})


@bp.get("/api/feedback/prompts")
@auth.require(("guardian", "youth"))
def get_prompts():
    """What the app should ask now: ``weekly_due`` (Sunday evening to Monday end, once per week and
    person) and ``final_due`` (4-6 January for pilot adults). Also the fixed answers and questions,
    so the screen has nothing to hard-code."""
    with db.conn() as c:
        prompts = stats.feedback_prompts(c, auth.current(), clock.today())
    return jsonify({**prompts, "choices": list(WEEKLY_CHOICES), "questions": list(FINAL_QUESTIONS)})


@bp.post("/api/feedback")
@auth.require(("guardian", "youth"), family=True)
def post_feedback():
    """Weekly answer, bug report or final survey from an adult or a young person (15+).

    Children get 403 from the decorator: they never write free text (spec 1b.5). ``weekly`` and
    ``final`` must be open (see ``/api/feedback/prompts``) and can be given once; ``bug`` can be sent
    any time (rate limited)."""
    body = u.json_body()
    p = auth.current()
    if not p.participant_id:
        raise ApiError(403, "forbidden")
    kind = body.get("kind")
    if kind not in ("weekly", "bug", "final"):
        raise ApiError(400, "invalid_feedback")

    choice: str | None = None
    scores: dict[str, int] | None = None
    tech: dict[str, Any] | None = None
    week_seq: int | None = None
    if kind == "weekly":
        choice = body.get("choice")
        if choice not in WEEKLY_CHOICES:
            raise ApiError(400, "invalid_feedback")
        text = _text(body.get("free_text"), WEEKLY_MAX_CHARS)
    elif kind == "bug":
        text = _text(body.get("free_text"), LONG_TEXT_MAX_CHARS, required=True)
        tech = _tech_context(body.get("tech_context"))
        auth.rate_limit(f"bug:{p.user_id or p.participant_id}", 10, 3600)
    else:
        scores = _scores(body.get("scores"))
        text = _text(body.get("free_text"), LONG_TEXT_MAX_CHARS)

    with db.conn() as c:
        tour_id: str | None
        if kind == "bug":
            # A bug belongs to the tour running now, else the one that ended last; null is fine too.
            tour = tours.active_tour(c, clock.today()) or tours.previous_tour(c, clock.today())
            tour_id = str(tour["id"]) if tour else None
        else:
            prompts = stats.feedback_prompts(c, p, clock.today())
            tour_id = prompts["tour_id"]
            if kind == "weekly":
                if prompts["weekly_week_seq"] is not None and not prompts["weekly_due"]:
                    raise ApiError(409, "feedback_already_sent")
                if not prompts["weekly_due"]:
                    raise ApiError(409, "feedback_not_due")
                week_seq = prompts["weekly_week_seq"]
            else:
                if not prompts["final_due"]:
                    done = db.value(
                        c,
                        "SELECT 1 FROM feedback WHERE participant_id = %s AND kind = 'final' AND tour_id = %s",
                        (p.participant_id, tour_id),
                    )
                    raise ApiError(409, "feedback_already_sent" if done else "feedback_not_due")
        row = db.one(
            c,
            "INSERT INTO feedback (tour_id, participant_id, kind, choice, scores, free_text, tech_context, "
            " week_seq, created_at, delete_after) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (
                tour_id,
                p.participant_id,
                kind,
                choice,
                Jsonb(scores) if scores is not None else None,
                text,
                Jsonb(tech) if tech is not None else None,
                week_seq,
                clock.now(),
                DELETE_AFTER,
            ),
        )
    return jsonify({"ok": True, "id": str(row["id"]), "kind": kind}), 201
