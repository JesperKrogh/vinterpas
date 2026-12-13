"""Surprise badges (S7). Owner: scoring. Criteria are never sent to the UI.

``award`` is implemented by the foundation (one idempotent insert); the rules are not.
"""

from __future__ import annotations

from typing import Any

from vinterpas import db

# Badge keys of the starting set (S7). Port badges are "havn_<port slug>".
SAILOR_BADGES = (
    "first_session",
    "julefart",
    "nytaarsfart",
    "ven_rundt",
    "sjaelland_rundt",
    "pilot",
    "stormvejr",
    "lang_kurs",
    "langtur_3",
    "comeback",
    "med_far_mor",
    "solosejler",
    "egen_kurs",
)
FAMILY_BADGES = ("hele_besaetningen", "faelles_3")


def award(conn: Any, *, badge_key: str, participant_id: str | None = None, family_id: str | None = None) -> bool:
    """Give a badge once to a sailor or a family; returns True when it is new."""
    if (participant_id is None) == (family_id is None):
        raise ValueError("exactly one of participant_id / family_id")
    col = "participant_id" if participant_id else "family_id"
    n = db.execute(
        conn,
        f"INSERT INTO badge_award ({col}, badge_key) VALUES (%s, %s) ON CONFLICT DO NOTHING",
        (participant_id or family_id, badge_key),
    )
    return n == 1


def badges_for_session(conn: Any, session_id: str) -> list[dict[str, Any]]:
    """Evaluate the session-time badges for one session (first_session, julefart, lang_kurs, ...)."""
    raise NotImplementedError("badges.badges_for_session: scoring owner")


def badges_for_week(conn: Any, tour_id: str, week_seq: int) -> list[dict[str, Any]]:
    """Evaluate the week-close badges (faelles_3, solosejler, comeback, port badges, ...)."""
    raise NotImplementedError("badges.badges_for_week: scoring owner")
