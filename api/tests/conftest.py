"""Shared fixtures. Integration tests get a fresh ``vinterpas_test`` database per run (dropped and
re-created, all migrations applied), a Flask test client and helpers to log in as a seed persona.

Runs inside the api container (``make test-unit``), where PG* variables point at the compose DB.
Unit tests don't touch the database and run anywhere.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from typing import Any

import psycopg
import pytest
from psycopg.conninfo import make_conninfo

from vinterpas import clock, db, migrate, seed
from vinterpas.config import Settings

TEST_DB = os.environ.get("TEST_DATABASE", "vinterpas_test")
ORIGIN = "http://localhost:8080"
CSRF_HEADERS = {"X-Requested-With": "vinterpas", "Origin": ORIGIN}


@pytest.fixture(scope="session")
def test_db_url() -> Iterator[str]:
    base = Settings.from_env()
    if TEST_DB == make_conninfo(base.database_url).split("dbname=")[-1].split()[0]:
        pytest.exit("TEST_DATABASE must not be the app database")
    admin = make_conninfo(base.database_url, dbname="postgres")
    try:
        with psycopg.connect(admin, autocommit=True, connect_timeout=5) as c:
            c.execute(f'DROP DATABASE IF EXISTS "{TEST_DB}" WITH (FORCE)')
            c.execute(f'CREATE DATABASE "{TEST_DB}"')
    except psycopg.OperationalError as exc:
        pytest.skip(f"no PostgreSQL for integration tests: {exc}")
    url = make_conninfo(base.database_url, dbname=TEST_DB)
    migrate.migrate(url, base.migrations_dir)
    yield url
    db.close()


def make_settings(url: str, **changes: Any) -> Settings:
    base = Settings.from_env().with_(
        app_env="local",
        auth_mode="dev",
        fake_now="",
        public_base_url=ORIGIN,
        database_url=url,
        proxy_hops=1,
    )
    return base.with_(**changes)


@pytest.fixture
def settings(test_db_url: str) -> Settings:
    return make_settings(test_db_url)


@pytest.fixture
def seeded(test_db_url: str) -> str:
    """Wipe and seed the test database (fixed ids from vinterpas.seed)."""
    with db.connect(test_db_url) as c:
        seed.seed(c)
        c.commit()
    clock.invalidate()
    return test_db_url


@pytest.fixture
def make_app(test_db_url: str):
    """Factory: ``make_app(fake_now="2026-12-18T17:00:00+01:00", auth_mode="cookie", ...)``."""
    from vinterpas import create_app

    def _make(**changes: Any):
        app = create_app(make_settings(test_db_url, **changes))
        app.config["TESTING"] = True
        return app

    yield _make
    clock.configure(make_settings(test_db_url))


@pytest.fixture
def app(make_app):
    return make_app()


@pytest.fixture
def client(app):
    return app.test_client()


def post(client, path: str, json: Any = None, **kw: Any):
    """POST with the CSRF header and Origin that api.ts sends."""
    headers = {**CSRF_HEADERS, **kw.pop("headers", {})}
    return client.post(path, json=json, headers=headers, **kw)


def login_as(client, persona: str):
    """Dev-login as a seed persona; asserts success and returns the response."""
    r = post(client, "/dev/login-as", {"persona": persona})
    assert r.status_code == 200, r.get_json()
    return r
