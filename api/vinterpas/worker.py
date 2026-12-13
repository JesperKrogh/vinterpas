"""Background scheduler (``python -m vinterpas.worker``). Owner: notify.

A plain loop that wakes every ``WORKER_INTERVAL_S`` (60 s) and runs what is due. Why it is simple:

* All "when" decisions use ``clock.now()`` (domain time), so fake time drives the worker exactly like
  the admin's "run now" buttons (spec 15).
* Daily jobs fire once the day's time has passed and are guarded by an ``app_setting`` marker that is
  *claimed atomically* before the job runs. A restart, a second worker or a missed minute can't make a
  job run twice in a day or be skipped (idempotent anyway, see ``jobs``).
* A failed job releases its marker and is retried after ``RETRY_AFTER``.

Schedule (Europe/Copenhagen):

=================  ==============================================================  ===========
job                what                                                            when
=================  ==============================================================  ===========
``close_week``     ``jobs.close_due_weeks``: closes the week that just ended       daily 03:00
                   (Monday 03:00 for a Sunday week end; merged weeks end other days)
``update_chart``   ``jobs.update_chart`` for pilot tours that are running          daily 00:15
``cleanup``        ``jobs.run_cleanup`` (retention, spec 11.10)                    daily 04:00
``monday_email``   ``reminders.send_monday_email``                                 Monday 07:00
``reminders``      ``reminders.send_reminders`` (own caps and time windows)         every tick
=================  ==============================================================  ===========
"""

from __future__ import annotations

import logging
import signal
import sys
import time
from collections.abc import Callable
from datetime import date, datetime, timedelta
from typing import Any

from psycopg.types.json import Jsonb

from vinterpas import clock, db, i18n, jobs, mailer, push, reminders
from vinterpas.config import Settings

log = logging.getLogger("vinterpas.worker")
_stop = False

RETRY_AFTER = timedelta(minutes=10)
MARKER_PREFIX = "worker:last:"
# Monday mail may catch up until this hour if the worker was down at 07:00.
MONDAY_EMAIL_LATEST_HOUR = 18

_retry_at: dict[str, datetime] = {}


def claim(conn: Any, job: str, day: date) -> bool:
    """Atomically mark ``job`` as run for ``day``; False when it already was (or another worker just did)."""
    row = db.one(
        conn,
        "INSERT INTO app_setting (key, value) VALUES (%(k)s, %(v)s) "
        "ON CONFLICT (key) DO UPDATE SET value = EXCLUDED.value WHERE app_setting.value->>'day' <> %(d)s "
        "RETURNING key",
        {"k": MARKER_PREFIX + job, "v": Jsonb({"day": day.isoformat()}), "d": day.isoformat()},
    )
    return row is not None


def release(conn: Any, job: str) -> None:
    """Forget the marker so a failed job is tried again."""
    db.execute(conn, "DELETE FROM app_setting WHERE key = %s", (MARKER_PREFIX + job,))


def _due_daily(now: datetime, hour: int, minute: int = 0) -> bool:
    return (now.hour, now.minute) >= (hour, minute)


def _pilot_tour_ids(conn: Any, today: date) -> list[str]:
    rows = db.all(conn, "SELECT id FROM tour WHERE is_pilot AND start_date <= %s AND end_date >= %s", (today, today))
    return [str(r["id"]) for r in rows]


def _update_charts(conn: Any, today: date) -> None:
    for tour_id in _pilot_tour_ids(conn, today):
        jobs.update_chart(conn, tour_id, today)


def _daily_jobs(now: datetime) -> list[tuple[str, bool, Callable[[Any, date], Any]]]:
    """(name, due now?, function(conn, today)) for the once-a-day jobs."""
    return [
        ("update_chart", _due_daily(now, 0, 15), _update_charts),
        ("close_week", _due_daily(now, 3), jobs.close_due_weeks),
        ("cleanup", _due_daily(now, 4), jobs.run_cleanup),
        (
            "monday_email",
            now.isoweekday() == 1 and 7 <= now.hour < MONDAY_EMAIL_LATEST_HOUR,
            lambda c, _today: reminders.send_monday_email(c, now),
        ),
    ]


def run_job(name: str, fn: Callable[[Any, date], Any], now: datetime) -> bool:
    """Claim, run and (on failure) release one daily job in its own transaction. True if it ran."""
    today = now.date()
    if _retry_at.get(name, now) > now:
        return False
    with db.conn() as c:
        if not claim(c, name, today):
            return False
    try:
        with db.conn() as c:
            result = fn(c, today)
        log.info("job %s done: %s", name, result if isinstance(result, dict) else "ok")
        _retry_at.pop(name, None)
        return True
    except Exception:
        log.exception("job %s failed; retrying after %s", name, RETRY_AFTER)
        with db.conn() as c:
            release(c, name)
        _retry_at[name] = now + RETRY_AFTER
        return False


def tick(now: datetime) -> None:
    """Run whatever is due at ``now`` (domain clock). Idempotent and quick; one failing job never
    stops the others."""
    for name, due, fn in _daily_jobs(now):
        if due:
            run_job(name, fn, now)
    try:
        with db.conn() as c:
            result = reminders.send_reminders(c, now)
        if result.get("sent") or result.get("restart_push") or result.get("restart_email"):
            log.info("reminders: %s", result)
    except Exception:
        log.exception("sending reminders failed")


def _handle_stop(signum: int, frame: object) -> None:
    global _stop
    _stop = True


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings.from_env().validate()
    db.init(settings.database_url, max_size=3)
    clock.configure(settings)
    i18n.configure(settings.locales_dir)
    mailer.configure(settings)
    push.configure(settings)
    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)
    log.info("worker started (env=%s, push=%s)", settings.app_env, settings.push_enabled)
    while not _stop:
        try:
            tick(clock.now())
        except Exception:
            log.exception("worker tick failed")
        for _ in range(settings.worker_interval_s):
            if _stop:
                break
            time.sleep(1)
    db.close()
    log.info("worker stopped")
    return 0


if __name__ == "__main__":
    sys.exit(main())
