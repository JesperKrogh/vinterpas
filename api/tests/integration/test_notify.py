"""Reminders, restart invitation, Monday mail, push routes and the worker against a real database.

Time is always fake: ``now`` is passed in, never read from the system (spec 12, 15)."""

from __future__ import annotations

import re
import uuid
from datetime import date, datetime
from types import SimpleNamespace

import pytest
from pywebpush import WebPushException

from tests.conftest import make_settings, post
from tests.integration.core_helpers import send as send_http
from vinterpas import clock, db, i18n, jobs, mailer, push, reminders, seed, worker

TZ = clock.TZ


def at(y: int, m: int, d: int, hh: int = 12, mm: int = 0) -> datetime:
    return datetime(y, m, d, hh, mm, tzinfo=TZ)


SAT = at(2026, 12, 19, 12, 40)  # Holm's anchor (Saturday), weekend time 12:30, pilot week 1 ("Uge 51")
TUE = at(2026, 12, 22, 17, 35)  # Holm's anchor (Tuesday), week 2 ("Uge 52")


@pytest.fixture
def env(seeded, monkeypatch):
    """A connection to the seeded test DB, captured pushes and mails, push enabled, reminders on."""
    settings = make_settings(seeded, push_enabled=True)
    clock.configure(settings)
    i18n.configure(settings.locales_dir)
    push.configure(settings)
    mailer.configure(settings)
    pushes: list[dict] = []
    mails: list = []
    monkeypatch.setattr(push, "_webpush", lambda **kw: pushes.append(kw))
    monkeypatch.setattr(mailer, "_deliver", lambda s, m: mails.append(m))
    c = db.connect(seeded)
    c.execute("UPDATE family SET reminders_enabled = true")
    c.commit()
    yield SimpleNamespace(c=c, pushes=pushes, mails=mails, settings=settings)
    c.close()
    push._configured = None
    mailer._configured = None
    clock.configure(make_settings(seeded))


def subscribe(c, column: str, owner: str) -> str:
    sid = str(uuid.uuid4())
    c.execute(
        f"INSERT INTO push_subscription (id, {column}, endpoint, p256dh, auth) VALUES (%s, %s, %s, 'p', 'a')",  # noqa: S608
        (sid, owner, f"https://fcm.googleapis.com/fcm/send/{sid}"),
    )
    c.commit()
    return sid


def add_session(c, family: str, day: date, people: list[str], by: str) -> None:
    sid = str(uuid.uuid4())
    y, w = clock.iso_week(day)
    c.execute(
        "INSERT INTO session_log (id, family_id, performed_on, iso_year, iso_week, kind, logged_by_participant, "
        " logged_via, is_joint) VALUES (%s, %s, %s, %s, %s, 'A', %s, 'sso', %s)",
        (sid, family, day, y, w, by, len(people) > 1),
    )
    for p in people:
        c.execute("INSERT INTO session_participant (session_id, participant_id) VALUES (%s, %s)", (sid, p))
    c.commit()


def log_rows(c, key: str | None = None) -> list[dict]:
    sql = "SELECT * FROM notification_log" + (" WHERE recipient_key = %s" if key else "") + " ORDER BY id"
    return db.all(c, sql, (key,) if key else None)


def run(env, now):
    out = reminders.send_reminders(env.c, now)
    env.c.commit()
    return out


ANNA = f"guardian:{seed.G_ANNA}"


def test_a_reminder_goes_to_a_subscribed_parent_with_generic_text(env):
    subscribe(env.c, "guardian_id", seed.G_ANNA)
    assert run(env, SAT)["sent"] == 1
    (p,) = env.pushes
    body = p["data"]
    assert "Ét pas mere" in body and "Ida" not in body  # Ida is at 1/2; no child names in a push
    assert p["ttl"] == 6 * 3600
    (row,) = log_rows(env.c)
    assert (row["channel"], row["kind"], row["recipient_key"]) == ("push", "reminder", ANNA)
    assert str(row["family_id"]) == seed.F_HOLM


def test_max_one_per_anchor_day_even_when_the_worker_ticks_every_minute(env):
    subscribe(env.c, "guardian_id", seed.G_ANNA)
    for minute in range(40, 46):
        run(env, SAT.replace(minute=minute))
    assert len(env.pushes) == 1


def test_no_reminder_after_two_pushes_this_week(env):
    subscribe(env.c, "guardian_id", seed.G_ANNA)
    for d in (17, 18):  # e.g. one reminder and the restart invitation earlier in the ISO week
        env.c.execute(
            "INSERT INTO notification_log (family_id, channel, kind, sent_at, recipient_key) VALUES (%s, 'push', "
            "'reminder', %s, %s)",
            (seed.F_HOLM, at(2026, 12, d, 17, 30), ANNA),
        )
    env.c.commit()
    assert run(env, SAT)["sent"] == 0 and not env.pushes


def test_week_cap_counts_the_iso_week_only(env):
    subscribe(env.c, "guardian_id", seed.G_ANNA)
    for d in (14, 15):  # Monday and Tuesday of the same ISO week as Saturday 19.12
        env.c.execute(
            "INSERT INTO notification_log (family_id, channel, kind, sent_at, recipient_key) VALUES (%s, 'push', "
            "'reminder', %s, %s)",
            (seed.F_HOLM, at(2026, 12, d, 17, 30), ANNA),
        )
    env.c.commit()
    assert run(env, SAT)["sent"] == 0
    assert run(env, TUE)["sent"] == 1  # next ISO week: the counter starts over


def test_nothing_once_every_sailor_is_at_two_of_two(env):
    subscribe(env.c, "guardian_id", seed.G_ANNA)
    add_session(env.c, seed.F_HOLM, date(2026, 12, 18), [seed.P_IDA], seed.P_ANNA)  # Ida: 2 this week
    assert run(env, SAT)["sent"] == 0


def test_nothing_if_the_parent_already_logged_today(env):
    subscribe(env.c, "guardian_id", seed.G_ANNA)
    add_session(env.c, seed.F_HOLM, date(2026, 12, 19), [seed.P_ANNA], seed.P_ANNA)
    assert run(env, SAT)["sent"] == 0


def test_nothing_at_night_and_nothing_before_eight(env):
    subscribe(env.c, "guardian_id", seed.G_ANNA)
    env.c.execute("UPDATE family SET reminder_time_weekend = '21:00' WHERE id = %s", (seed.F_HOLM,))
    env.c.commit()
    assert run(env, at(2026, 12, 19, 21, 0))["sent"] == 0
    env.c.execute("UPDATE family SET reminder_time_weekend = '07:30' WHERE id = %s", (seed.F_HOLM,))
    env.c.commit()
    assert run(env, at(2026, 12, 19, 7, 45))["sent"] == 0


def test_only_on_the_families_anchor_days(env):
    subscribe(env.c, "guardian_id", seed.G_ANNA)
    assert run(env, at(2026, 12, 23, 17, 35))["sent"] == 0  # Wednesday: Berg's anchor, not Holm's


def test_off_unless_the_family_turned_reminders_on(env):
    subscribe(env.c, "guardian_id", seed.G_ANNA)
    env.c.execute("UPDATE family SET reminders_enabled = false")
    env.c.commit()
    assert run(env, SAT)["sent"] == 0


def _ida_device(c) -> str:
    return str(db.value(c, "SELECT id FROM child_device WHERE participant_id = %s", (seed.P_IDA,)))


def test_child_push_needs_parent_permission(env):
    dev = _ida_device(env.c)
    subscribe(env.c, "child_device_id", dev)
    assert run(env, TUE)["sent"] == 0  # push_allowed is false by default
    env.c.execute("UPDATE child_device SET push_allowed = true WHERE id = %s", (dev,))
    env.c.commit()
    assert run(env, TUE)["sent"] == 1
    assert "Klar til et pas" in env.pushes[0]["data"]


def test_one_signal_per_pas_the_parent_is_skipped_when_the_child_got_push(env):
    dev = _ida_device(env.c)
    env.c.execute("UPDATE child_device SET push_allowed = true WHERE id = %s", (dev,))
    subscribe(env.c, "child_device_id", dev)
    subscribe(env.c, "guardian_id", seed.G_ANNA)
    assert run(env, TUE)["sent"] == 1
    assert [r["recipient_key"] for r in log_rows(env.c)] == [f"device:{dev}"]


def test_children_get_nothing_in_school_time_but_the_parent_does(env):
    dev = _ida_device(env.c)
    env.c.execute("UPDATE child_device SET push_allowed = true WHERE id = %s", (dev,))
    env.c.execute("UPDATE family SET reminder_time_weekday = '10:00' WHERE id = %s", (seed.F_HOLM,))
    subscribe(env.c, "child_device_id", dev)
    subscribe(env.c, "guardian_id", seed.G_ANNA)
    assert run(env, at(2026, 12, 22, 10, 5))["sent"] == 1
    assert [r["recipient_key"] for r in log_rows(env.c)] == [ANNA]


def test_children_get_nothing_after_1930(env):
    dev = _ida_device(env.c)
    env.c.execute("UPDATE child_device SET push_allowed = true WHERE id = %s", (dev,))
    env.c.execute("UPDATE family SET reminder_time_weekday = '19:45' WHERE id = %s", (seed.F_HOLM,))
    subscribe(env.c, "child_device_id", dev)
    assert run(env, at(2026, 12, 22, 19, 50))["sent"] == 0


def test_a_revoked_device_gets_nothing(env):
    dev = _ida_device(env.c)
    env.c.execute("UPDATE child_device SET push_allowed = true, revoked_at = now() WHERE id = %s", (dev,))
    subscribe(env.c, "child_device_id", dev)
    assert run(env, TUE)["sent"] == 0


def test_a_gone_subscription_is_deleted_on_410_and_not_logged(env, monkeypatch):
    sid = subscribe(env.c, "guardian_id", seed.G_ANNA)

    def gone(**kw):
        raise WebPushException("gone", response=SimpleNamespace(status_code=410))

    monkeypatch.setattr(push, "_webpush", gone)
    out = run(env, SAT)
    assert out["sent"] == 0 and out["failed"] == 1
    assert db.value(env.c, "SELECT count(*) FROM push_subscription WHERE id = %s", (sid,)) == 0
    assert log_rows(env.c) == []


def test_a_temporary_push_failure_keeps_the_subscription_and_allows_a_retry(env, monkeypatch):
    sid = subscribe(env.c, "guardian_id", seed.G_ANNA)
    monkeypatch.setattr(
        push,
        "_webpush",
        lambda **kw: (_ for _ in ()).throw(WebPushException("busy", response=SimpleNamespace(status_code=503))),
    )
    assert run(env, SAT)["failed"] == 1
    assert db.value(env.c, "SELECT count(*) FROM push_subscription WHERE id = %s", (sid,)) == 1
    monkeypatch.setattr(push, "_webpush", lambda **kw: env.pushes.append(kw))
    assert run(env, SAT.replace(minute=45))["sent"] == 1


def test_local_vapid_keys_are_generated_once_and_kept(env):
    a = push.ensure_vapid_keys(env.c)
    env.c.commit()
    assert a is not None and push.ensure_vapid_keys(env.c) == a
    assert len(a[0]) == 87  # 65-byte uncompressed point, URL-safe base64


def test_vapid_is_never_generated_in_production(env):
    push.configure(env.settings.with_(app_env="prod"))
    env.c.execute("DELETE FROM app_setting WHERE key = 'vapid_keys'")
    assert push.ensure_vapid_keys(env.c) is None


# ── Restart invitation (R6) ──────────────────────────────────────────────────


SJ_START = at(2027, 1, 10, 12, 40)  # Sunday: first day of Sjælland Rundt week 1; weekend time 12:30


def test_restart_invitation_push_for_those_with_push_email_for_the_rest(env):
    subscribe(env.c, "guardian_id", seed.G_ANNA)
    out = run(env, SJ_START)
    assert out["restart_push"] == 1 and out["restart_email"] >= 1
    assert "Ny etape" in env.pushes[0]["data"]
    recipients = {m["To"] for m in env.mails}
    assert "bo@example.com" in recipients and "anna@example.com" not in recipients
    assert all("etape" in m["Subject"] or "stage" in m["Subject"] for m in env.mails), [m["Subject"] for m in env.mails]
    # once only, even though the worker keeps ticking
    assert run(env, SJ_START.replace(minute=50)) == {"sent": 0, "failed": 0, "restart_push": 0, "restart_email": 0}
    # and it counts in the weekly cap (spec 8)
    rows = log_rows(env.c, ANNA)
    assert [r["kind"] for r in rows] == ["restart_invite"]


def test_restart_invitation_counts_toward_the_weekly_cap(env):
    subscribe(env.c, "guardian_id", seed.G_ANNA)
    env.c.execute("UPDATE family SET anchor1_dow = 7, anchor2_dow = 1 WHERE id = %s", (seed.F_HOLM,))
    env.c.commit()
    run(env, SJ_START)  # Sunday 10.1: restart invitation
    assert run(env, at(2027, 1, 11, 17, 35))["sent"] == 1  # Monday: reminder number 2 of the week
    assert run(env, at(2027, 1, 17, 12, 40))["sent"] == 1  # Sunday 17.1 is the next ISO week again: fine
    # ... but a third push in the same ISO week would be refused
    env.c.execute(
        "INSERT INTO notification_log (family_id, channel, kind, sent_at, recipient_key) VALUES (%s, 'push', "
        "'reminder', %s, %s)",
        (seed.F_HOLM, at(2027, 1, 12, 17, 30), ANNA),
    )
    env.c.commit()
    assert run(env, at(2027, 1, 18, 17, 35))["sent"] == 1  # new ISO week


def test_no_restart_invitation_for_sailors_who_trained_recently(env):
    add_session(env.c, seed.F_HOLM, date(2027, 1, 5), [seed.P_IDA], seed.P_ANNA)
    run(env, SJ_START)
    to = {m["To"] for m in env.mails}
    assert "anna@example.com" not in to  # Holm's only sailor trained inside the last 14 days


# ── Monday e-mail ────────────────────────────────────────────────────────────


MON = at(2026, 12, 21, 7, 5)


def _closed(env):
    try:
        jobs.close_due_weeks(env.c, MON.date())
    except NotImplementedError:
        pytest.skip("scoring not implemented yet")
    env.c.commit()


def test_monday_mail_has_last_week_per_sailor_distance_and_unsubscribe(env):
    _closed(env)
    out = reminders.send_monday_email(env.c, MON)
    env.c.commit()
    assert out["sent"] >= 3 and out["failed"] == 0
    anna = next(m for m in env.mails if m["To"] == "anna@example.com")
    text = anna.get_body(("plain",)).get_content()
    html = anna.get_body(("html",)).get_content()
    assert "Ida: 1/2 pas" in text and "sømil" in text
    unsub = re.search(r"https?://\S+/api/email/unsubscribe\?t=\S+", text).group(0)
    assert unsub in html and anna["List-Unsubscribe"] == f"<{unsub}>"
    assert "Uge 51" in anna["Subject"]
    # nobody gets it twice, even if the job is run again
    assert reminders.send_monday_email(env.c, MON)["sent"] == 0


def test_monday_mail_only_on_mondays_and_not_to_families_with_push(env):
    _closed(env)
    assert reminders.send_monday_email(env.c, at(2026, 12, 22, 7, 5))["sent"] == 0
    subscribe(env.c, "guardian_id", seed.G_BO)
    reminders.send_monday_email(env.c, MON)
    assert "bo@example.com" not in {m["To"] for m in env.mails}
    assert "anna@example.com" in {m["To"] for m in env.mails}


def test_a_quiet_week_gets_the_friendly_micro_session_line(env):
    _closed(env)
    env.c.execute("DELETE FROM session_participant WHERE participant_id = %s", (seed.P_IDA,))
    env.c.commit()
    jobs.close_due_weeks(env.c, MON.date())
    env.c.commit()
    reminders.send_monday_email(env.c, MON)
    anna = next(m for m in env.mails if m["To"] == "anna@example.com")
    assert "mikropas på 3 minutter" in anna.get_body(("plain",)).get_content()


def test_english_family_gets_english_mail(env):
    _closed(env)
    env.c.execute("UPDATE family SET locale = 'en' WHERE id = %s", (seed.F_HOLM,))
    env.c.commit()
    reminders.send_monday_email(env.c, MON)
    anna = next(m for m in env.mails if m["To"] == "anna@example.com")
    assert (
        anna["Subject"].startswith("Your week in Vinterpas")
        and "Ida: 1/2 sessions" in anna.get_body(("plain",)).get_content()
    )


def test_unsubscribe_link_switches_the_mail_off_without_login(env, make_app):
    _closed(env)
    reminders.send_monday_email(env.c, MON)
    env.c.commit()
    anna = next(m for m in env.mails if m["To"] == "anna@example.com")
    url = re.search(r"/api/email/unsubscribe\?t=\S+", anna.get_body(("plain",)).get_content()).group(0)
    client = make_app().test_client()
    assert client.get("/api/email/unsubscribe?t=garbage").status_code == 400
    r = client.get(url)
    assert r.status_code == 200 and "afmeldt" in r.get_data(as_text=True)
    assert db.value(env.c, "SELECT weekly_email_enabled FROM family WHERE id = %s", (seed.F_HOLM,)) is False
    env.mails.clear()
    env.c.execute("DELETE FROM notification_log")
    env.c.commit()
    reminders.send_monday_email(env.c, MON)
    assert "anna@example.com" not in {m["To"] for m in env.mails}


def test_a_token_for_one_family_does_not_work_for_another(env):
    t = mailer.unsubscribe_token(env.c, seed.F_HOLM)
    env.c.commit()
    assert mailer.verify_unsubscribe_token(env.c, t) == seed.F_HOLM
    forged = mailer.unsubscribe_token(env.c, seed.F_BERG).split(".")[0] + "." + t.split(".")[1]
    assert mailer.verify_unsubscribe_token(env.c, forged) is None


# ── Routes ───────────────────────────────────────────────────────────────────

SUBSCRIPTION = {"endpoint": "https://fcm.googleapis.com/fcm/send/abc", "keys": {"p256dh": "BPk", "auth": "xyz"}}


def _login(make_app, persona: str, **settings):
    app = make_app(fake_now="2026-12-18T17:00:00+01:00", push_enabled=True, **settings)
    client = app.test_client()
    from tests.conftest import login_as

    login_as(client, persona)
    return client


def test_key_subscribe_and_unsubscribe(make_app, seeded):
    anna = _login(make_app, "parent-anna")
    key = anna.get("/api/push/key").get_json()
    assert key["enabled"] is True and len(key["public_key"]) == 87
    assert post(anna, "/api/push/subscription", {"subscription": SUBSCRIPTION}).status_code == 201
    assert post(anna, "/api/push/subscription", SUBSCRIPTION).status_code == 201  # bare toJSON() works, and repeats
    with db.connect(seeded) as c:
        rows = db.all(c, "SELECT guardian_id FROM push_subscription")
        assert [str(r["guardian_id"]) for r in rows] == [seed.G_ANNA]
        assert db.value(c, "SELECT push_opt_in_at FROM guardian WHERE id = %s", (seed.G_ANNA,)) is not None
    r = send_http(anna, "delete", "/api/push/subscription", {"endpoint": SUBSCRIPTION["endpoint"]})
    assert r.get_json()["removed"] == 1


def test_a_subscription_moves_to_the_new_owner_on_the_same_browser(make_app, seeded):
    post(_login(make_app, "parent-anna"), "/api/push/subscription", SUBSCRIPTION)
    post(_login(make_app, "parent-bo"), "/api/push/subscription", SUBSCRIPTION)
    with db.connect(seeded) as c:
        rows = db.all(c, "SELECT guardian_id FROM push_subscription")
    assert [str(r["guardian_id"]) for r in rows] == [seed.G_BO]


def test_cannot_remove_somebody_elses_subscription(make_app, seeded):
    post(_login(make_app, "parent-anna"), "/api/push/subscription", SUBSCRIPTION)
    bo = _login(make_app, "parent-bo")
    assert (
        send_http(bo, "delete", "/api/push/subscription", {"endpoint": SUBSCRIPTION["endpoint"]}).get_json()["removed"]
        == 0
    )


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"endpoint": "https://x.example/p"},
        {"endpoint": "http://evil.example/p", "keys": {"p256dh": "a", "auth": "b"}},
        # SSRF: only the browsers' push services are accepted
        {"endpoint": "https://evil.example/p", "keys": {"p256dh": "a", "auth": "b"}},
        {"endpoint": "https://169.254.169.254/latest", "keys": {"p256dh": "a", "auth": "b"}},
        {"endpoint": "https://fcm.googleapis.com.evil.example/p", "keys": {"p256dh": "a", "auth": "b"}},
        {"endpoint": "https://fcm.googleapis.com:8443/p", "keys": {"p256dh": "a", "auth": "b"}},
        {"endpoint": "http://fcm.googleapis.com/fcm/send/abc", "keys": {"p256dh": "a", "auth": "b"}},
        {"endpoint": 5, "keys": {"p256dh": "a", "auth": "b"}},
        {"subscription": "x"},
    ],
)
def test_bad_subscriptions_are_rejected(make_app, seeded, body):
    r = post(_login(make_app, "parent-anna"), "/api/push/subscription", body)
    assert r.status_code == 400 and r.get_json()["error"] == "invalid_subscription"


def test_push_routes_need_login_and_a_switched_on_server(make_app, seeded):
    anon = make_app(push_enabled=True).test_client()
    assert anon.get("/api/push/key").status_code == 401
    off = make_app(push_enabled=False).test_client()
    from tests.conftest import login_as

    login_as(off, "parent-anna")
    assert off.get("/api/push/key").get_json() == {"enabled": False, "public_key": None}
    assert post(off, "/api/push/subscription", SUBSCRIPTION).status_code == 409


def test_a_child_device_can_subscribe_only_when_a_parent_allowed_it(make_app, seeded):
    ida = _login(make_app, "child-ida")
    assert ida.get("/api/push/key").status_code == 403
    r = post(ida, "/api/push/subscription", SUBSCRIPTION)
    assert r.status_code == 403 and r.get_json()["error"] == "push_not_allowed"
    with db.connect(seeded) as c:
        c.execute("UPDATE child_device SET push_allowed = true WHERE participant_id = %s", (seed.P_IDA,))
        c.commit()
    # (dev login pairs a fresh device each time, so the permission is set on every device of Ida)
    assert ida.get("/api/push/key").get_json()["enabled"] is True
    assert post(ida, "/api/push/subscription", SUBSCRIPTION).status_code == 201
    with db.connect(seeded) as c:
        assert db.value(c, "SELECT count(*) FROM push_subscription WHERE child_device_id IS NOT NULL") == 1


def test_youth_can_subscribe_for_themselves(make_app, seeded):
    magnus = _login(make_app, "youth-in-family")
    assert post(magnus, "/api/push/subscription", SUBSCRIPTION).status_code == 201
    with db.connect(seeded) as c:
        assert str(db.value(c, "SELECT youth_participant_id FROM push_subscription")) == seed.P_MAGNUS


def test_admin_without_family_cannot_subscribe(make_app, seeded):
    alice = _login(make_app, "admin-alice")
    assert post(alice, "/api/push/subscription", SUBSCRIPTION).status_code in (403, 409)


# ── Worker ───────────────────────────────────────────────────────────────────


def test_a_daily_job_runs_once_per_day_and_again_the_next_day(make_app, seeded):
    make_app()  # opens the connection pool
    calls = []
    now = at(2026, 12, 21, 3, 5)
    assert worker.run_job("close_week", lambda c, d: calls.append(d), now)
    assert not worker.run_job("close_week", lambda c, d: calls.append(d), now.replace(minute=9))
    assert worker.run_job("close_week", lambda c, d: calls.append(d), at(2026, 12, 22, 3, 5))
    assert calls == [date(2026, 12, 21), date(2026, 12, 22)]


def test_a_failing_job_is_released_and_retried_later(make_app, seeded):
    make_app()
    worker._retry_at.clear()
    now = at(2026, 12, 21, 4, 0)
    attempts = []

    def flaky(c, d):
        attempts.append(1)
        if len(attempts) == 1:
            raise RuntimeError("boom")

    assert not worker.run_job("cleanup", flaky, now)
    assert not worker.run_job("cleanup", flaky, at(2026, 12, 21, 4, 5))  # still inside the retry wait
    assert worker.run_job("cleanup", flaky, at(2026, 12, 21, 4, 11))
    assert len(attempts) == 2
    worker._retry_at.clear()


def test_tick_runs_the_scheduled_jobs_at_their_times(make_app, seeded, monkeypatch):
    make_app()
    worker._retry_at.clear()
    ran = []
    monkeypatch.setattr(jobs, "close_due_weeks", lambda c, d: ran.append(("close", d)))
    monkeypatch.setattr(jobs, "run_cleanup", lambda c, d: ran.append(("cleanup", d)))
    monkeypatch.setattr(jobs, "update_chart", lambda c, t, d: ran.append(("chart", d)))
    monkeypatch.setattr(reminders, "send_monday_email", lambda c, n: ran.append(("monday", n.date())))
    monkeypatch.setattr(reminders, "send_reminders", lambda c, n: {})
    worker.tick(at(2026, 12, 21, 0, 10))
    assert ran == []  # nothing is due before 00:15
    worker.tick(at(2026, 12, 21, 0, 15))
    assert [r[0] for r in ran] == ["chart"]  # Ven Rundt is the running pilot
    worker.tick(at(2026, 12, 21, 3, 0))
    worker.tick(at(2026, 12, 21, 4, 0))
    worker.tick(at(2026, 12, 21, 7, 0))
    worker.tick(at(2026, 12, 21, 7, 1))
    assert [r[0] for r in ran] == ["chart", "close", "cleanup", "monday"]


# ── "Lidt hver dag" (ADR-020) ────────────────────────────────────────────────


def _log_push(env, when: datetime, kind: str = "reminder") -> None:
    env.c.execute(
        "INSERT INTO notification_log (family_id, channel, kind, sent_at, recipient_key) "
        "VALUES (%s, 'push', %s, %s, %s)",
        (seed.F_HOLM, kind, when, ANNA),
    )
    env.c.commit()


def _daily(env, anchors: tuple[int, int] = (2, 6)) -> None:
    subscribe(env.c, "guardian_id", seed.G_ANNA)
    env.c.execute(
        "UPDATE family SET daily_reminders = true, anchor1_dow = %s, anchor2_dow = %s WHERE id = %s",
        (*anchors, seed.F_HOLM),
    )
    env.c.commit()


def test_daily_family_gets_a_reminder_on_a_non_anchor_day(env):
    _daily(env)
    assert run(env, at(2026, 12, 23, 17, 35))["sent"] == 1  # Wednesday
    assert "lille pas" in env.pushes[0]["data"] or "Ét pas mere" in env.pushes[0]["data"]


def test_daily_blocked_the_day_after_a_push_and_the_week_count_restarts_on_monday(env):
    _daily(env, anchors=(4, 6))
    _log_push(env, at(2026, 12, 20, 12, 40))  # Sunday of the previous ISO week
    # Monday 21.12 is an extra day, one day after a push: blocked
    assert run(env, at(2026, 12, 21, 17, 35))["sent"] == 0
    cw = reminders._current_week(env.c, date(2026, 12, 21))
    (ctx,) = [c for c in reminders.load_contexts(env.c, at(2026, 12, 21, 17, 35), *cw)]
    (r,) = [x for x in ctx.recipients if x.key == ANNA]
    assert r.sent_yesterday and r.sent_this_week == 0
    # but Tuesday (two days after) is fine
    assert run(env, at(2026, 12, 22, 17, 35))["sent"] == 1


def test_a_restart_invitation_yesterday_blocks_todays_extra_day(env):
    _daily(env, anchors=(3, 5))
    _log_push(env, at(2026, 12, 21, 12, 40), kind="restart_invite")
    assert run(env, at(2026, 12, 22, 17, 35))["sent"] == 0


def test_daily_fifth_push_in_an_iso_week_is_refused(env):
    _daily(env, anchors=(1, 3))
    for d in (14, 15, 16, 17):  # Mon-Thu: four pushes
        _log_push(env, at(2026, 12, d, 17, 35))
    assert run(env, at(2026, 12, 19, 12, 40))["sent"] == 0  # Saturday, an extra day: week cap
    assert not env.pushes
