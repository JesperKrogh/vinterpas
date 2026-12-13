"""run_cleanup: retention rules of spec 11.10 and 1b.6."""

from __future__ import annotations

from datetime import date

import pytest

from vinterpas import db, jobs, seed


@pytest.fixture
def c(seeded):
    with db.connect(seeded) as conn:
        yield conn
        conn.rollback()


def count(c, sql, params=()):
    return int(db.value(c, sql, params))


def test_feedback_deleted_on_delete_after(c):
    assert count(c, "SELECT count(*) FROM feedback") == 2
    jobs.run_cleanup(c, date(2027, 3, 30))
    assert count(c, "SELECT count(*) FROM feedback") == 2
    out = jobs.run_cleanup(c, date(2027, 3, 31))  # spec 1b.6: deleted automatically 31.03.2027
    assert out["feedback"] == 2
    assert count(c, "SELECT count(*) FROM feedback") == 0


def test_invitations_deleted_30_days_after_use_or_expiry(c):
    db.execute(
        c,
        "INSERT INTO invitation (email, token_hash, expires_at, used_at) VALUES "
        "('old@example.com', 'h1', '2026-11-01T00:00:00+01', NULL), "
        "('used@example.com', 'h2', '2027-06-01T00:00:00+01', '2026-11-10T00:00:00+01'), "
        "('fresh@example.com', 'h3', '2026-12-01T00:00:00+01', NULL)",
    )
    jobs.run_cleanup(c, date(2026, 12, 18))
    emails = {r["email"] for r in db.all(c, "SELECT email FROM invitation")}
    assert "old@example.com" not in emails and "used@example.com" not in emails
    assert "fresh@example.com" in emails  # expired 17 days ago: kept until day 30
    assert "nina@example.com" in emails


def test_notification_log_deleted_after_6_months(c):
    db.execute(
        c,
        "INSERT INTO notification_log (family_id, channel, kind, sent_at) VALUES "
        "(%s, 'push', 'reminder', '2026-06-10T12:00:00+02'), (%s, 'push', 'reminder', '2026-06-20T12:00:00+02')",
        (seed.F_HOLM, seed.F_HOLM),
    )
    out = jobs.run_cleanup(c, date(2026, 12, 18))  # cut-off 18.06.2026
    assert out["notification_log"] == 1
    assert count(c, "SELECT count(*) FROM notification_log") == 1


def test_inactive_family_deleted_after_12_months_without_a_trace(c):
    fid = seed.F_KRAG
    db.execute(c, "DELETE FROM session_log WHERE family_id = %s", (fid,))
    db.execute(
        c,
        "UPDATE family SET created_at = '2025-11-01T12:00:00+01', status_changed_at = '2025-11-02T12:00:00+01' "
        "WHERE id = %s",
        (fid,),
    )
    # Every other family was active recently (seed sessions / created_at = now).
    out = jobs.run_cleanup(c, date(2026, 12, 18))
    assert out["families"] == 1
    tables = [
        r["table_name"]
        for r in db.all(
            c,
            "SELECT table_name FROM information_schema.tables "
            "WHERE table_schema = 'public' AND table_type = 'BASE TABLE'",
        )
    ]
    for t in tables:
        text = db.value(c, f'SELECT count(*) FROM "{t}" WHERE "{t}"::text LIKE %s', (f"%{fid}%",))  # noqa: S608
        assert text == 0, t
    assert count(c, "SELECT count(*) FROM audit_event WHERE action = 'family_deleted_inactive'") == 1
    assert count(c, "SELECT count(*) FROM family") == 5


def test_cleanup_is_idempotent(c):
    jobs.run_cleanup(c, date(2027, 4, 1))
    again = jobs.run_cleanup(c, date(2027, 4, 1))
    assert all(v == 0 for v in again.values())
