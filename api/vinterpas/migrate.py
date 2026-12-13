"""Migration runner: applies ``api/migrations/NNN_name.sql`` in order, each once.

``schema_migrations`` records what has run. Each file runs in its own transaction, under an
advisory lock, so two containers starting at once cannot apply the same file twice.

Usage: ``python -m vinterpas.migrate [--status]``
"""

from __future__ import annotations

import argparse
import logging
import re
import sys
from pathlib import Path

import psycopg

from vinterpas.config import Settings

log = logging.getLogger("vinterpas.migrate")

_FILE = re.compile(r"^(\d{3})_[a-z0-9_]+\.sql$")
_LOCK_ID = 4_211_2026  # arbitrary, constant advisory-lock key for this app


def migration_files(directory: Path) -> list[tuple[str, Path]]:
    """(version, path) for every migration file, sorted. Rejects duplicate numbers."""
    found: dict[str, Path] = {}
    for p in sorted(directory.glob("*.sql")):
        m = _FILE.match(p.name)
        if not m:
            raise RuntimeError(f"bad migration file name: {p.name} (want NNN_name.sql)")
        if m.group(1) in found:
            raise RuntimeError(f"two migrations with number {m.group(1)}")
        found[m.group(1)] = p
    return [(v, found[v]) for v in sorted(found)]


def _ensure_table(c: psycopg.Connection) -> None:
    c.execute(
        "CREATE TABLE IF NOT EXISTS schema_migrations ("
        " version text PRIMARY KEY, name text NOT NULL, applied_at timestamptz NOT NULL DEFAULT now())"
    )


def applied(c: psycopg.Connection) -> set[str]:
    _ensure_table(c)
    return {r[0] for r in c.execute("SELECT version FROM schema_migrations").fetchall()}


def migrate(conninfo: str, directory: Path) -> list[str]:
    """Apply all pending migrations; returns the names applied (empty when up to date)."""
    done: list[str] = []
    with psycopg.connect(conninfo, autocommit=True) as c:
        c.execute("SELECT pg_advisory_lock(%s)", (_LOCK_ID,))
        try:
            have = applied(c)
            for version, path in migration_files(directory):
                if version in have:
                    continue
                sql = path.read_text(encoding="utf-8")
                with c.transaction():
                    c.execute(sql)
                    c.execute("INSERT INTO schema_migrations (version, name) VALUES (%s, %s)", (version, path.name))
                log.info("applied %s", path.name)
                done.append(path.name)
        finally:
            c.execute("SELECT pg_advisory_unlock(%s)", (_LOCK_ID,))
    return done


def main(argv: list[str] | None = None) -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--status", action="store_true", help="only list applied and pending files")
    args = ap.parse_args(argv)
    settings = Settings.from_env()
    if args.status:
        with psycopg.connect(settings.database_url, autocommit=True) as c:
            have = applied(c)
        for version, path in migration_files(settings.migrations_dir):
            print(f"{'applied' if version in have else 'PENDING'}  {path.name}")
        return 0
    names = migrate(settings.database_url, settings.migrations_dir)
    print("migrations: " + (", ".join(names) if names else "up to date"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
