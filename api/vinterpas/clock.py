"""The only source of "now" in Vinterpas (ADR-007, spec section 15 "Falsk tid").

Two clocks, on purpose:

* ``now()`` / ``today()`` are the **domain clock**: which day it is for tours, weeks, streaks,
  reminders and "may this session be logged". It can be faked outside production, so a whole tour
  can be played through in one evening. Order of precedence: the admin override in
  ``app_setting['fake_now']`` (local/test only), then ``FAKE_NOW``, then real time.
* ``wall_now()`` is real time and is never faked. Use it for security windows (session and device
  expiry, pairing-code lifetime, rate limits, JWT checks): faking the domain clock must never let
  anyone outlive a lockout or keep an expired login.

Everything is timezone-aware in Europe/Copenhagen. No other module may call ``datetime.now()``.
"""

from __future__ import annotations

import logging
import threading
import time
from datetime import UTC, date, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

log = logging.getLogger(__name__)

TZ = ZoneInfo("Europe/Copenhagen")
SETTING_KEY = "fake_now"
_CACHE_TTL_S = 1.0

# Configured by configure() (create_app / worker / tests).
_env_fake: datetime | None = None
_allow_fake = False
_use_db_override = False

_cache_lock = threading.Lock()
_cache: tuple[float, dict[str, Any] | None] | None = None


def parse_instant(value: str) -> datetime:
    """Parse an ISO-8601 timestamp. A naive value is taken as Copenhagen local time.

    Accepts a plain date too (``2026-12-18`` → midnight), which is handy in the admin time bar."""
    v = value.strip()
    if not v:
        raise ValueError("empty timestamp")
    if v.endswith("Z"):
        v = v[:-1] + "+00:00"
    if len(v) == 10:
        dt = datetime.fromisoformat(v + "T00:00:00")
    else:
        dt = datetime.fromisoformat(v)
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=TZ)
    return dt.astimezone(TZ)


def configure(settings: Any) -> None:
    """Apply FAKE_NOW and whether the DB override is honoured, from ``Settings``.

    Called once per process. In production fake time is impossible by construction: the env value
    is ignored (``Settings.validate`` refuses to start anyway) and the override is never read."""
    global _env_fake, _allow_fake, _use_db_override
    _allow_fake = bool(settings.fake_time_allowed)
    _env_fake = parse_instant(settings.fake_now) if (settings.fake_now and _allow_fake) else None
    _use_db_override = _allow_fake
    invalidate()


def invalidate() -> None:
    """Forget the cached DB override (call after changing it)."""
    global _cache
    with _cache_lock:
        _cache = None


def wall_now() -> datetime:
    """Real time in Copenhagen. Never faked: for expiry, rate limits and security checks."""
    return datetime.now(UTC).astimezone(TZ)


def _read_override() -> dict[str, Any] | None:
    global _cache
    if not _use_db_override:
        return None
    mono = time.monotonic()
    with _cache_lock:
        if _cache is not None and mono - _cache[0] < _CACHE_TTL_S:
            return _cache[1]
    value = None
    try:
        from vinterpas import db

        if db.is_configured():
            with db.conn() as c:
                row = c.execute("SELECT value FROM app_setting WHERE key = %s", (SETTING_KEY,)).fetchone()
                value = row["value"] if row else None
    except Exception as exc:  # missing table before migrate, DB down: fall back to env/real time
        log.debug("clock override not readable: %s", exc)
        value = None
    with _cache_lock:
        _cache = (mono, value)
    return value


def _override_instant(ov: dict[str, Any]) -> datetime | None:
    try:
        fake = parse_instant(str(ov["at"]))
    except KeyError, ValueError:
        return None
    if ov.get("running") and ov.get("set_at"):
        # A running fake clock moves on with real time from the moment it was set.
        try:
            set_at = parse_instant(str(ov["set_at"]))
        except ValueError:
            return fake
        return fake + (wall_now() - set_at)
    return fake


def now() -> datetime:
    """Domain "now" (Copenhagen, aware). See the module docstring for precedence."""
    if _allow_fake:
        ov = _read_override()
        if ov:
            inst = _override_instant(ov)
            if inst is not None:
                return inst
        if _env_fake is not None:
            return _env_fake
    return wall_now()


def today() -> date:
    """Domain date in Copenhagen; what "i dag" means everywhere in the app."""
    return now().date()


def is_fake() -> bool:
    """True when ``now()`` is not real time (shown in /api/me and the admin time bar)."""
    if not _allow_fake:
        return False
    return bool(_read_override()) or _env_fake is not None


def fake_now_iso() -> str | None:
    """The fake instant as ISO text, or None when time is real."""
    return now().isoformat() if is_fake() else None


def set_override(c: Any, at: datetime | str | None, running: bool = False) -> None:
    """Set (or with ``at=None`` clear) the admin override in ``app_setting``.

    Only allowed in local/test; raises ``PermissionError`` in production so a stray admin call can
    never move production time. ``running=True`` lets the fake clock tick on from ``at``."""
    if not _allow_fake:
        raise PermissionError("fake time is not allowed in this environment")
    if at is None:
        c.execute("DELETE FROM app_setting WHERE key = %s", (SETTING_KEY,))
    else:
        inst = parse_instant(at) if isinstance(at, str) else at.astimezone(TZ)
        from psycopg.types.json import Jsonb

        payload = {"at": inst.isoformat(), "running": bool(running), "set_at": wall_now().isoformat()}
        c.execute(
            "INSERT INTO app_setting (key, value) VALUES (%s, %s) "
            "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value",
            (SETTING_KEY, Jsonb(payload)),
        )
    invalidate()


def iso_week(d: date) -> tuple[int, int]:
    """(ISO year, ISO week) of a date; week 53 exists in 2026."""
    y, w, _ = d.isocalendar()
    return y, w


def start_of_day(d: date) -> datetime:
    """Local midnight of ``d`` as an aware datetime (DST-safe)."""
    return datetime(d.year, d.month, d.day, tzinfo=TZ)


def days_between(a: date, b: date) -> int:
    """Whole days from ``a`` to ``b`` (negative when b is before a)."""
    return (b - a).days


def add_days(d: date, n: int) -> date:
    """``d`` plus ``n`` calendar days (dates have no DST problems; datetimes would)."""
    return d + timedelta(days=n)
