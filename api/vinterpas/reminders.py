"""Who gets a reminder now (spec 8 rules and caps) and the Monday status e-mail. Owner: notify."""

from __future__ import annotations

from datetime import datetime
from typing import Any


def due_reminders(conn: Any, now: datetime) -> list[dict[str, Any]]:
    """Reminders that may be sent at ``now`` (anchor days, quiet hours, 2/week cap, already trained)."""
    raise NotImplementedError("reminders.due_reminders: notify owner")


def send_reminders(conn: Any, now: datetime) -> dict[str, int]:
    """Send the due reminders (push) and log them in notification_log; returns counts."""
    raise NotImplementedError("reminders.send_reminders: notify owner")


def send_monday_email(conn: Any, now: datetime) -> dict[str, int]:
    """Monday 07:00 status mail to families without push and with weekly_email_enabled."""
    raise NotImplementedError("reminders.send_monday_email: notify owner")
