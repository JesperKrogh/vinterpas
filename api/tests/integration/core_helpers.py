"""Helpers for the core-api integration tests (family, sessions, pairing, onboarding, privacy)."""

from __future__ import annotations

import uuid
from typing import Any

import pytest

from tests.conftest import CSRF_HEADERS, login_as
from vinterpas import clock, db, jobs, seed, stats

PILOT_NOW = "2026-12-18T17:00:00+01:00"  # Friday of the first pilot week (seq 1)


def new_client(make_app, persona: str, *, fake_now: str | None = PILOT_NOW):
    """A fresh test client logged in as ``persona`` (its own cookie jar)."""
    app = make_app(fake_now=fake_now or "")
    client = app.test_client()
    login_as(client, persona)
    return client


def second_client(client, persona: str):
    """Another client on the same app (e.g. the child's device next to the parent's browser)."""
    other = client.application.test_client()
    login_as(other, persona)
    return other


def send(client, method: str, path: str, json: Any = None):
    """PATCH / DELETE / PUT with the CSRF headers that api.ts sends."""
    return getattr(client, method)(path, json=json, headers=CSRF_HEADERS)


def session_body(participants: list[str], *, day: str = "2026-12-18", kind: str = "A", **extra: Any) -> dict[str, Any]:
    return {"id": str(uuid.uuid4()), "performed_on": day, "kind": kind, "participant_ids": participants, **extra}


def count(sql: str, *args: Any) -> int:
    with db.conn() as c:
        return int(db.value(c, sql, args) or 0)


def stats_ready() -> bool:
    """True once the scoring module has replaced its stubs."""
    try:
        with db.conn() as c:
            stats.home_payload(
                c,
                type("P", (), {"kind": "guardian", "family_id": seed.F_HOLM, "participant_id": None})(),
                clock.today(),
            )
        return True
    except NotImplementedError:
        return False
    except Exception:
        return True  # implemented, merely unhappy with my fake principal


def badges_ready() -> bool:
    try:
        with db.conn() as c:
            jobs.award_badges_after_session(c, str(uuid.uuid4()))
        return True
    except NotImplementedError:
        return False
    except Exception:
        return True


def require_stats():
    if not stats_ready():
        pytest.skip("stats.* is still a stub (scoring agent); rerun when scoring lands")


def require_badges():
    if not badges_ready():
        pytest.skip("jobs.award_badges_after_session is still a stub (scoring agent)")
