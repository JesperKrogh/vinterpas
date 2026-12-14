"""The family API: who may reach it, participants, settings, co-parent, export and hard delete."""

import csv
import io
import json

import pytest

from tests.conftest import post
from tests.integration.core_helpers import count, new_client, second_client, send, session_body
from vinterpas import db, seed


def _family(client):
    return client.get("/api/family").get_json()


# ── Authorization matrix (spec 2.2, R2b) ─────────────────────────────────────

GUARDIAN_ONLY = [
    ("get", "/api/family", None),
    ("patch", "/api/family", {"display_name": "Hack"}),
    ("post", "/api/family/status", {"status": "paused"}),
    ("post", "/api/family/participants", {"kind": "guest", "nickname": "Kim", "avatar_key": "seal"}),
    ("patch", f"/api/family/participants/{seed.P_IDA}", {"nickname": "Idaa"}),
    ("delete", f"/api/family/participants/{seed.P_IDA}", None),
    ("post", f"/api/family/participants/{seed.P_IDA}/pairing-code", None),
    ("patch", "/api/devices/70000000-0000-4000-8000-000000000001", {"push_allowed": True}),
    ("delete", "/api/devices/70000000-0000-4000-8000-000000000001", None),
    ("post", "/api/family/coparent-invite", {"email": "x@example.com"}),
    ("get", "/api/family/export?format=json", None),
    ("delete", "/api/family", {"confirm_name": "Familien Holm"}),
]


def _call(client, method, path, body):
    return post(client, path, body) if method == "post" else (
        client.get(path) if method == "get" else send(client, method, path, body)
    )  # fmt: skip


@pytest.mark.parametrize(("method", "path", "body"), GUARDIAN_ONLY)
def test_child_and_youth_never_reach_family_settings(make_app, seeded, method, path, body):
    child = new_client(make_app, "child-ida")
    youth = second_client(child, "youth-in-family")
    assert _call(child, method, path, body).status_code == 403
    assert _call(youth, method, path, body).status_code == 403
    assert _call(make_app().test_client(), method, path, body).status_code == 401
    assert count("SELECT count(*) FROM family WHERE id = %s", seed.F_HOLM) == 1  # nothing happened


@pytest.mark.parametrize(("method", "path", "body"), GUARDIAN_ONLY[:1])
def test_child_gets_403_not_data(make_app, seeded, method, path, body):
    r = _call(new_client(make_app, "child-ida"), method, path, body)
    assert r.get_json() == {"error": "forbidden", "message": "errors.forbidden"}


def test_guardian_before_onboarding_is_asked_to_onboard(make_app, seeded):
    nina = new_client(make_app, "parent-new")
    r = nina.get("/api/family")
    assert r.status_code == 409 and r.get_json()["error"] == "needs_onboarding"


# ── Reading ──────────────────────────────────────────────────────────────────


def test_family_payload(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    data = _family(anna)
    assert data["family"]["display_name"] == "Familien Holm" and data["family"]["status"] == "active"
    assert data["family"]["crew"]["key"] == "optimist"
    assert [g["first_name"] for g in data["guardians"]] == ["Anna"]
    people = {p["nickname"]: p for p in data["participants"]}
    assert set(people) == {"Anna", "Ida", "Far"}
    ida = people["Ida"]
    assert ida["account_type"] == "child" and ida["age"] == 11 and ida["offer_own_account"] is False
    assert [d["label"] for d in ida["devices"]] == ["Idas iPad"]
    assert people["Far"]["devices"] == []


def test_offer_own_account_from_the_month_after_the_15th_birthday_month(make_app, seeded):
    with db.conn() as c:  # Ida: born 6/2015 -> offer from 1.7.2030; move her birth instead
        c.execute("UPDATE participant SET birth_year = 2011, birth_month = 12 WHERE id = %s", (seed.P_IDA,))
    anna = new_client(make_app, "parent-anna", fake_now="2026-12-18T17:00:00+01:00")
    ida = next(p for p in _family(anna)["participants"] if p["id"] == seed.P_IDA)
    assert ida["age"] == 15 and ida["offer_own_account"] is False  # 15th birthday this month
    jan = new_client(make_app, "parent-anna", fake_now="2027-01-12T12:00:00+01:00")
    ida = next(p for p in _family(jan)["participants"] if p["id"] == seed.P_IDA)
    assert ida["offer_own_account"] is True
    # No new device after the 16th birthday.
    with db.conn() as c:
        c.execute("UPDATE participant SET birth_year = 2010, birth_month = 1 WHERE id = %s", (seed.P_IDA,))
    r = post(jan, f"/api/family/participants/{seed.P_IDA}/pairing-code")
    assert r.status_code == 409 and r.get_json()["error"] == "child_needs_own_account"


# ── Participants ─────────────────────────────────────────────────────────────


def test_add_a_sailor_needs_consent_and_logs_it(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    body = {"kind": "sailor", "nickname": "Emil", "avatar_key": "turtle", "birth_year": 2016, "birth_month": 3}
    r = post(anna, "/api/family/participants", body)
    assert r.status_code == 400 and r.get_json()["error"] == "consent_required"
    r = post(anna, "/api/family/participants", {**body, "consent": True})
    assert r.status_code == 201
    emil = r.get_json()["participant"]
    assert emil["account_type"] == "child" and emil["age"] == 10
    with db.conn() as c:
        row = db.one(c, "SELECT consent_at, consent_by_guardian, crew_id FROM participant WHERE id = %s", (emil["id"],))
        assert row["consent_at"] and str(row["consent_by_guardian"]) == seed.G_ANNA
        assert str(row["crew_id"]) == seed.crew_id(1, "optimist")
        ev = db.one(c, "SELECT actor_user_id, action FROM audit_event WHERE target = %s", (emil["id"],))
    assert ev["action"] == "child_consent" and str(ev["actor_user_id"]) == seed.U_ANNA


@pytest.mark.parametrize(
    ("changes", "error"),
    [
        ({"nickname": "E"}, "invalid_nickname"),
        ({"nickname": "x" * 21}, "invalid_nickname"),
        ({"avatar_key": "dragon"}, "invalid_avatar"),
        ({"kind": "pirate"}, "invalid_kind"),
        ({"birth_year": 2001}, "invalid_birth"),
        ({"birth_month": 13}, "invalid_birth"),
        ({"birth_year": 2005, "birth_month": 1}, "too_old_for_child_account"),
        ({"crew_id": seed.crew_id(2, "feva")}, "invalid_crew"),  # a crew of another tour
    ],
)
def test_add_participant_validation(make_app, seeded, changes, error):
    anna = new_client(make_app, "parent-anna")
    body = {
        "kind": "sailor",
        "nickname": "Emil",
        "avatar_key": "turtle",
        "birth_year": 2016,
        "birth_month": 3,
        "consent": True,
    }
    r = post(anna, "/api/family/participants", {**body, **changes})
    assert r.status_code == 400 and r.get_json()["error"] == error


def test_adults_and_guests_have_no_account(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    r = post(anna, "/api/family/participants", {"kind": "guest", "nickname": "Alma", "avatar_key": "crab"})
    guest = r.get_json()["participant"]
    assert guest["account_type"] == "none" and guest["birth_year"] is None
    r = post(
        anna,
        "/api/family/participants",
        {"kind": "adult", "nickname": "Mor", "avatar_key": "gull", "birth_year": 1980, "birth_month": 1},
    )
    assert r.get_json()["participant"]["birth_year"] is None  # nobody needs an adult's birth data


def test_edit_pause_resume_and_remove(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    path = f"/api/family/participants/{seed.P_IDA}"
    r = send(anna, "patch", path, {"nickname": "Idaa", "avatar_key": "whale", "status": "paused"})
    ida = r.get_json()["participant"]
    assert (ida["nickname"], ida["avatar_key"], ida["status"]) == ("Idaa", "whale", "paused")
    assert send(anna, "patch", path, {"status": "left"}).status_code == 400
    assert send(anna, "patch", path, {"status": "active"}).get_json()["participant"]["status"] == "active"
    assert send(anna, "delete", path).status_code == 200
    with db.conn() as c:
        row = db.one(c, "SELECT status, birth_year FROM participant WHERE id = %s", (seed.P_IDA,))
    assert row["status"] == "left" and row["birth_year"] is None  # history stays, birth data goes
    assert send(anna, "patch", path, {"nickname": "Back"}).status_code == 404


def test_guardian_cannot_touch_other_familys_or_accounts_of_others(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    for method in ("patch", "delete"):
        assert send(anna, method, f"/api/family/participants/{seed.P_NOAH}", {"nickname": "Hack"}).status_code == 404
    assert send(anna, "patch", "/api/family/participants/nope", {}).status_code == 404
    # Her own participant: nickname and avatar only; she can't remove or pause herself.
    assert send(anna, "patch", f"/api/family/participants/{seed.P_ANNA}", {"nickname": "Anne"}).status_code == 200
    assert send(anna, "patch", f"/api/family/participants/{seed.P_ANNA}", {"status": "paused"}).status_code == 400
    assert send(anna, "delete", f"/api/family/participants/{seed.P_ANNA}").status_code == 403


def test_parents_cannot_edit_a_youth_account(make_app, seeded):
    """Spec 2.4: once a young person has their own account, the parent can no longer edit it."""
    anna = new_client(make_app, "parent-anna")
    with db.conn() as c:
        c.execute(
            "UPDATE participant SET account_type = 'youth', user_id = gen_random_uuid(), "
            "own_privacy_accepted_at = now() "
            "WHERE id = %s",
            (seed.P_FAR,),
        )
    path = f"/api/family/participants/{seed.P_FAR}"
    assert send(anna, "patch", path, {"nickname": "Hack"}).status_code == 403
    assert send(anna, "delete", path).status_code == 403
    assert post(anna, f"{path}/pairing-code").status_code == 400


# ── Settings ─────────────────────────────────────────────────────────────────


def test_patch_family_settings(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    r = send(
        anna,
        "patch",
        "/api/family",
        {
            "display_name": "Holm-Hansen",
            "anchor1_dow": 4,
            "anchor1_text": "Torsdag efter aftensmad",
            "anchor2_text": None,
            "reminders_enabled": True,
            "reminder_time_weekday": "18:15",
            "weekly_email_enabled": False,
            "locale": "en",
            "pledge": True,
        },
    )
    fam = r.get_json()["family"]
    assert fam["display_name"] == "Holm-Hansen" and fam["anchor1_dow"] == 4 and fam["anchor2_text"] is None
    assert fam["reminders_enabled"] is True and fam["reminder_time_weekday"] == "18:15"
    assert fam["weekly_email_enabled"] is False and fam["locale"] == "en" and fam["pledge_at"]


@pytest.mark.parametrize(
    "body",
    [
        {"anchor1_dow": 8},
        {"anchor2_text": "x" * 121},
        {"reminder_time_weekend": "25:00"},
        {"locale": "de"},
        {"reminders_enabled": "yes"},
        {"display_name": ""},
    ],
)
def test_patch_family_rejects_bad_values(make_app, seeded, body):
    anna = new_client(make_app, "parent-anna")
    assert send(anna, "patch", "/api/family", body).status_code == 400


def test_pause_and_leave_family(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    assert post(anna, "/api/family/status", {"status": "paused"}).get_json()["family"]["status"] == "paused"
    assert post(anna, "/api/family/status", {"status": "bogus"}).status_code == 400
    r = post(anna, "/api/sessions", session_body([seed.P_IDA]))
    assert r.status_code == 409
    assert post(anna, "/api/family/status", {"status": "active"}).get_json()["family"]["status"] == "active"
    assert post(anna, "/api/sessions", session_body([seed.P_IDA])).status_code == 201


# ── Co-parent ────────────────────────────────────────────────────────────────


def test_coparent_invitation_flow(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    r = post(anna, "/api/family/coparent-invite", {"email": "Nina@Example.com"})
    assert r.status_code == 201
    out = r.get_json()
    assert out["ok"] is True and out["mail_sent"] is True  # goes to Mailpit locally
    token = out["dev_url"].rsplit("/", 1)[1]
    with db.conn() as c:
        inv = db.one(c, "SELECT * FROM invitation WHERE family_id = %s", (seed.F_HOLM,))
    assert (
        inv["email"] == "nina@example.com" and token not in inv["token_hash"] and str(inv["created_by"]) == seed.U_ANNA
    )
    assert anna.get(f"/api/invite/{token}").get_json() == {
        "valid": True,
        "email_hint": "n***@e***.com",
        "coparent": True,
    }

    nina = second_client(anna, "parent-new")  # logs in with nina@example.com: matches the newest invitation
    r = post(nina, "/api/onboarding", {"privacy_version": "2026-12-13", "invite_token": token})
    assert r.status_code == 201 and r.get_json()["family"]["id"] == seed.F_HOLM
    both = _family(nina)
    assert sorted(g["first_name"] for g in both["guardians"]) == ["Anna", "Nina"]
    assert {g["role"] for g in both["guardians"]} == {"primary", "secondary"}
    assert anna.get(f"/api/invite/{token}").get_json()["valid"] is False  # single use
    # The primary can remove the co-parent again; her logins end and the family keeps its history.
    gid = next(g["id"] for g in both["guardians"] if g["first_name"] == "Nina")
    assert send(anna, "delete", f"/api/family/guardians/{gid}").status_code == 200
    assert nina.get("/api/family").status_code == 401  # her sessions ended with her membership
    primary = next(g["id"] for g in both["guardians"] if g["first_name"] == "Anna")
    assert send(anna, "delete", f"/api/family/guardians/{primary}").status_code == 403


def test_coparent_invite_validation_and_limit(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    assert post(anna, "/api/family/coparent-invite", {"email": "not-an-email"}).status_code == 400
    assert post(anna, "/api/family/coparent-invite", {}).status_code == 400
    codes = [post(anna, "/api/family/coparent-invite", {"email": f"x{i}@example.com"}).status_code for i in range(6)]
    assert codes == [201] * 5 + [429]


# ── Export and delete ────────────────────────────────────────────────────────


def test_export_json_and_csv(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    post(anna, "/api/family/participants", {"kind": "guest", "nickname": "=SUM(A1)", "avatar_key": "crab"})
    r = anna.get("/api/family/export?format=json")
    assert r.status_code == 200 and "attachment" in r.headers["Content-Disposition"]
    data = json.loads(r.data)
    assert data["family"]["display_name"] == "Familien Holm"
    assert {p["nickname"] for p in data["participants"]} >= {"Ida", "Anna", "Far"}
    assert data["sessions"][0]["participants"]
    assert "Berg" not in r.get_data(as_text=True)
    r = anna.get("/api/family/export?format=csv")
    assert r.headers["Content-Type"].startswith("text/csv")
    rows = list(csv.reader(io.StringIO(r.get_data(as_text=True).lstrip("﻿"))))
    assert rows[0][:3] == ["date", "kind", "long_base"] and {r[6] for r in rows[1:]} == {"Ida", "Anna"}
    assert anna.get("/api/family/export?format=xml").status_code == 400
    assert count("SELECT count(*) FROM audit_event WHERE action = 'family_export'") == 2


def test_csv_does_not_execute_formulas(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    ida = send(anna, "patch", f"/api/family/participants/{seed.P_IDA}", {"nickname": "=cmd|' /C calc'!A0"})
    assert ida.status_code == 200
    body = anna.get("/api/family/export?format=csv").get_data(as_text=True)
    assert "'=cmd" in body and ",=cmd" not in body


def test_delete_family_removes_every_trace(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    kid = second_client(anna, "child-ida")
    # Leave rate-limit rows behind first: their keys carry the family id (login_attempt).
    assert post(anna, f"/api/family/participants/{seed.P_IDA}/pairing-code").status_code == 201
    assert post(anna, "/api/family/coparent-invite", {"email": "co@example.com"}).status_code == 201
    assert count("SELECT count(*) FROM login_attempt WHERE key LIKE %s", f"%{seed.F_HOLM}") == 2
    bad = send(anna, "delete", "/api/family", {"confirm_name": "Familien Berg"})
    assert bad.status_code == 400 and bad.get_json()["error"] == "confirm_name_mismatch"
    assert send(anna, "delete", "/api/family", {}).status_code == 400
    assert send(anna, "delete", "/api/family", {"confirm_name": " familien holm "}).status_code == 200
    # The family id is in no table (spec 12), and neither are its participants' ids.
    ids = [seed.F_HOLM, seed.P_IDA, seed.P_ANNA, seed.P_FAR, seed.G_ANNA]
    with db.conn() as c:
        tables = [r["tablename"] for r in db.all(c, "SELECT tablename FROM pg_tables WHERE schemaname = 'public'")]
        for t in tables:
            dump = db.value(c, f"SELECT coalesce(string_agg(x::text, ' '), '') FROM \"{t}\" x")
            for i in ids:
                assert i not in dump, f"{i} still in {t}"
        ev = db.one(c, "SELECT action, target FROM audit_event WHERE action = 'family_deleted'")
    assert ev["target"] is None
    assert kid.get("/api/sessions").status_code == 401  # the paired device went with the family
    assert count("SELECT count(*) FROM family") == 5  # the others are untouched
    assert count("SELECT count(*) FROM session_log WHERE family_id = %s", seed.F_BERG) > 0


# ── "Lidt hver dag" (ADR-020) ────────────────────────────────────────────────


def test_daily_reminders_default_off_and_guardian_can_toggle(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    assert _family(anna)["family"]["daily_reminders"] is False
    r = send(anna, "patch", "/api/family", {"daily_reminders": True})
    assert r.status_code == 200 and r.get_json()["family"]["daily_reminders"] is True
    assert _family(anna)["family"]["daily_reminders"] is True
    assert send(anna, "patch", "/api/family", {"daily_reminders": "yes"}).status_code == 400


def test_child_cannot_change_daily_reminders(make_app, seeded):
    ida = new_client(make_app, "child-ida")
    assert send(ida, "patch", "/api/family", {"daily_reminders": True}).status_code == 403
