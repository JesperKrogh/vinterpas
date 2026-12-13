"""Scheduled jobs (spec 6-7, 11.10). Owner: scoring. Called by the worker and by admin buttons.

Every job is idempotent: running it twice gives identical tables (acceptance criterion 12).
"""

from __future__ import annotations

from datetime import date
from typing import Any


def close_week(conn: Any, tour_id: str, week_seq: int) -> dict[str, Any]:
    """Materialise ``sailor_week``, ``family_week``, ``crew_week`` and ``club_progress`` for one
    measuring week (R2-R5, S1-S5, joker S4) and award week badges (S7). Runs Monday 03:00 for the
    week before; safe to re-run after an undo (ADR-009)."""
    raise NotImplementedError("jobs.close_week: scoring owner")


def update_chart(conn: Any, tour_id: str, today: date) -> dict[str, Any]:
    """Recompute the club boat's position (R5) including the open week; daily in the pilot."""
    raise NotImplementedError("jobs.update_chart: scoring owner")


def award_badges_after_session(conn: Any, session_id: str) -> list[dict[str, Any]]:
    """Badges earned by one logged session (S7), as ``[{"key", "participant_id"|"family_id"}]``."""
    raise NotImplementedError("jobs.award_badges_after_session: scoring owner")


def run_cleanup(conn: Any, today: date) -> dict[str, int]:
    """Retention (spec 11.10): invitations after 30 days, notification_log after 6 months, feedback at
    ``delete_after``, inactive families after 12 months, expired sessions/codes/login attempts."""
    raise NotImplementedError("jobs.run_cleanup: scoring owner")
