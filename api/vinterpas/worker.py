"""Background scheduler (``python -m vinterpas.worker``). Owner: notify.

Planned jobs: close_week Monday 03:00, reminders, daily chart update in the pilot, cleanup, Monday
mail. All "when" decisions use ``clock.now()`` so fake time drives the worker too.
"""

from __future__ import annotations

import logging
import signal
import sys
import time
from datetime import datetime

from vinterpas import clock, db, i18n
from vinterpas.config import Settings

log = logging.getLogger("vinterpas.worker")
_stop = False


def tick(now: datetime) -> None:
    """Run whatever is due at ``now`` (domain clock). Must be idempotent and quick."""
    raise NotImplementedError("worker.tick: notify owner")


def _handle_stop(signum: int, frame: object) -> None:
    global _stop
    _stop = True


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    settings = Settings.from_env().validate()
    db.init(settings.database_url, max_size=3)
    clock.configure(settings)
    i18n.configure(settings.locales_dir)
    signal.signal(signal.SIGTERM, _handle_stop)
    signal.signal(signal.SIGINT, _handle_stop)
    log.info("worker started (env=%s)", settings.app_env)
    idle_logged = False
    while not _stop:
        try:
            tick(clock.now())
        except NotImplementedError:
            if not idle_logged:
                log.info("worker.tick is not implemented yet; idling")
                idle_logged = True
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
