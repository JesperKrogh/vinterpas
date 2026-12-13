"""Small helpers shared by the family, session, onboarding and child routes. Owner: core-api.

Kept in one place so every route validates input the same way and answers with the same shapes
(participants, ages, audit events).
"""

from __future__ import annotations

import re
import uuid
from datetime import date
from typing import Any

from flask import request

from vinterpas import auth, clock, db
from vinterpas.errors import ApiError

# The fixed avatar set (web/src/ui/avatar.ts). A child cannot pick anything else.
AVATAR_KEYS = frozenset(
    {
        "opti-blue",
        "opti-red",
        "seal",
        "gull",
        "crab",
        "fish",
        "whale",
        "anchor",
        "star",
        "lighthouse",
        "sailboat",
        "turtle",
    }
)

# Spec 2.4: the child account can go on until the young person chooses their own; a parent can no
# longer add devices after the 16th birthday.
CHILD_ACCOUNT_MAX_AGE = 14
NEW_DEVICE_MAX_AGE = 15

_EMAIL = re.compile(r"^[^@\s]{1,64}@[^@\s]{1,255}\.[^@\s.]{2,}$")


def json_body() -> dict[str, Any]:
    """The request body as a dict. Anything else is a 400, never a crash."""
    body = request.get_json(silent=True)
    if not isinstance(body, dict):
        raise ApiError(400, "bad_request")
    return body


def parse_uuid(value: Any, code: str = "bad_request") -> str:
    """Normalise a uuid string; ``ApiError(400, code)`` when it isn't one."""
    try:
        return str(uuid.UUID(str(value)))
    except ValueError, AttributeError, TypeError:
        raise ApiError(400, code) from None


def path_uuid(value: str) -> str:
    """A uuid taken from the URL: a malformed one is simply not found."""
    try:
        return str(uuid.UUID(value))
    except ValueError:
        raise ApiError(404, "not_found") from None


def clean_text(value: Any, *, lo: int, hi: int, code: str) -> str:
    """A trimmed string with ``lo <= length <= hi``, else ``ApiError(400, code)``."""
    if not isinstance(value, str):
        raise ApiError(400, code)
    text = " ".join(value.split())
    if not lo <= len(text) <= hi:
        raise ApiError(400, code)
    return text


def valid_email(value: Any) -> str:
    """A plausible e-mail address (lower-cased), or ``ApiError(400, invalid_email)``."""
    if not isinstance(value, str) or not _EMAIL.match(value.strip()):
        raise ApiError(400, "invalid_email")
    return value.strip().lower()


def anchor_dow(value: Any) -> int | None:
    """An anchor day: ISO weekday 1-7 or None."""
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int) or not 1 <= value <= 7:
        raise ApiError(400, "invalid_anchor")
    return value


def anchor_text(value: Any) -> str | None:
    """The if-then sentence (the only free text in the app, max 120 characters), or None."""
    if value is None:
        return None
    return clean_text(value, lo=0, hi=120, code="invalid_anchor") or None


def birth_fields(body: dict[str, Any], *, required: bool) -> tuple[int | None, int | None]:
    """``birth_year`` / ``birth_month`` from a body (only used to compute the 15-year transition)."""
    year, month = body.get("birth_year"), body.get("birth_month")
    if year is None and month is None and not required:
        return None, None
    if isinstance(year, bool) or isinstance(month, bool) or not isinstance(year, int) or not isinstance(month, int):
        raise ApiError(400, "invalid_birth")
    if not (2005 <= year <= 2024 and 1 <= month <= 12):
        raise ApiError(400, "invalid_birth")
    return year, month


def age_on(birth_year: int | None, birth_month: int | None, today: date) -> int | None:
    """Completed years on ``today``, month precision (the day of birth is never stored)."""
    if birth_year is None or birth_month is None:
        return None
    return today.year - birth_year - (1 if today.month < birth_month else 0)


def offer_own_account(birth_year: int | None, birth_month: int | None, today: date) -> bool:
    """Spec 2.4: from the first day of the month after the 15th-birthday month."""
    if birth_year is None or birth_month is None:
        return False
    month_index = (birth_year + 15) * 12 + (birth_month - 1) + 1
    return today >= date(month_index // 12, month_index % 12 + 1, 1)


def audit(c: Any, action: str, target: str | None = None) -> None:
    """Record consent, export, deletion... without any content (spec 11.9)."""
    db.execute(
        c,
        "INSERT INTO audit_event (actor_user_id, action, target, at) VALUES (%s, %s, %s, %s)",
        (auth.current().user_id, action, target, clock.now()),
    )


def public_participant(row: dict[str, Any]) -> dict[str, Any]:
    """What a family member may see of another member in lists: no birth data, no devices."""
    return {
        "id": str(row["id"]),
        "kind": row["kind"],
        "nickname": row["nickname"],
        "avatar_key": row["avatar_key"],
    }
