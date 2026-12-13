"""PostgreSQL access: one connection pool per process, plain SQL, rows as dicts.

Usage in a route::

    with db.conn() as c:
        row = db.one(c, "SELECT * FROM family WHERE id = %s", (family_id,))

``conn()`` is one transaction: it commits when the block ends normally and rolls back when an
exception (including ``ApiError``) leaves it. Use ``c.transaction()`` for a savepoint inside it.
"""

from __future__ import annotations

import atexit
import logging
import os
import threading
from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from typing import Any

import psycopg
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool, PoolTimeout

log = logging.getLogger(__name__)

_pool: ConnectionPool | None = None
_pool_pid: int | None = None
_conninfo: str | None = None
_max_size = 10
_lock = threading.Lock()


class DbUnavailable(RuntimeError):
    """The database could not be reached (mapped to HTTP 503)."""


def init(conninfo: str, max_size: int = 10) -> None:
    """Point the module at a database. Closes an existing pool for another database."""
    global _conninfo, _max_size
    with _lock:
        if _conninfo != conninfo:
            _close_locked()
        _conninfo = conninfo
        _max_size = max_size


def _close_locked() -> None:
    global _pool, _pool_pid
    if _pool is not None and _pool_pid == os.getpid():
        _pool.close()
    _pool = None
    _pool_pid = None


def close() -> None:
    """Close the pool (tests, worker shutdown, interpreter exit)."""
    with _lock:
        _close_locked()


# Close the pool before interpreter finalisation, so its worker threads are joined cleanly.
atexit.register(close)


def is_configured() -> bool:
    return _conninfo is not None


def _get_pool() -> ConnectionPool:
    # gunicorn forks after import: a pool inherited from the parent must not be reused.
    global _pool, _pool_pid
    pid = os.getpid()
    if _pool is not None and _pool_pid == pid:
        return _pool
    with _lock:
        if _pool is None or _pool_pid != pid:
            if _conninfo is None:
                raise DbUnavailable("database not configured (call db.init)")
            _pool = ConnectionPool(
                _conninfo,
                min_size=1,
                max_size=_max_size,
                kwargs={"row_factory": dict_row, "autocommit": False},
                check=ConnectionPool.check_connection,
                timeout=10,
                open=True,
                name="vinterpas",
            )
            _pool_pid = pid
    return _pool


@contextmanager
def conn() -> Iterator[psycopg.Connection]:
    """A pooled connection inside one transaction (commit on success, rollback on error)."""
    try:
        with _get_pool().connection() as c:
            yield c
    except (PoolTimeout, psycopg.OperationalError) as exc:
        log.warning("database unavailable: %s", exc)
        raise DbUnavailable(str(exc)) from exc


@contextmanager
def autocommit_conn() -> Iterator[psycopg.Connection]:
    """A pooled connection where every statement commits at once.

    For writes that must survive the caller's rollback, e.g. a rate-limit attempt recorded
    while the request itself fails."""
    with conn() as c:
        c.commit()
        c.autocommit = True
        try:
            yield c
        finally:
            c.autocommit = False


def connect(conninfo: str | None = None, autocommit: bool = False) -> psycopg.Connection:
    """A connection outside the pool (migrations, seed, tests)."""
    info = conninfo or _conninfo
    if info is None:
        raise DbUnavailable("database not configured")
    return psycopg.connect(info, row_factory=dict_row, autocommit=autocommit)


Params = Sequence[Any] | dict[str, Any] | None


def one(c: psycopg.Connection, sql: str, params: Params = None) -> dict[str, Any] | None:
    """First row or None."""
    return c.execute(sql, params).fetchone()


def all(c: psycopg.Connection, sql: str, params: Params = None) -> list[dict[str, Any]]:
    """All rows."""
    return c.execute(sql, params).fetchall()


def value(c: psycopg.Connection, sql: str, params: Params = None) -> Any:
    """First column of the first row, or None."""
    row = c.execute(sql, params).fetchone()
    if row is None:
        return None
    return next(iter(row.values()))


def execute(c: psycopg.Connection, sql: str, params: Params = None) -> int:
    """Run a statement; returns the affected row count."""
    return c.execute(sql, params).rowcount


def status() -> str:
    """'ok' | 'down' | 'disabled' for /api/health."""
    if not is_configured():
        return "disabled"
    try:
        with conn() as c:
            c.execute("SELECT 1")
        return "ok"
    except DbUnavailable:
        return "down"
