"""Admin API: access, tours, ports, crews, invitations, pilot status, feedback export, clock, jobs."""

from __future__ import annotations

import csv
import io

import pytest

from tests.conftest import post
from tests.integration.core_helpers import count, new_client, send
from vinterpas import clock, db, mailer, seed

ADMIN_GETS = [
    "/api/admin/tours",
    "/api/admin/pilot",
    "/api/admin/invitations",
    "/api/admin/clock",
    "/api/admin/feedback.csv",
]


@pytest.fixture
def admin(make_app, seeded):
    return new_client(make_app, "admin-alice")


@pytest.fixture
def mails(monkeypatch):
    sent: list[tuple[str, str, str]] = []

    def fake(to, url, *, locale="da"):
        sent.append((to, url, locale))
        return True

    monkeypatch.setattr(mailer, "send_invitation", fake)
    return sent


# ── Access ───────────────────────────────────────────────────────────────────


@pytest.mark.parametrize("persona", ["parent-anna", "youth-in-family", "child-ida", "trainer-tom", "parent-new"])
def test_only_admin_may_use_admin_routes(make_app, seeded, persona):
    c = new_client(make_app, persona)
    for path in ADMIN_GETS:
        assert c.get(path).status_code == 403, (persona, path)
    assert post(c, "/api/admin/jobs/update-chart", {}).status_code == 403
    assert post(c, "/api/admin/invitations/import", {"csv": "a@example.com"}).status_code == 403
    assert send(c, "put", "/api/admin/clock", {"at": None}).status_code == 403
    assert post(c, "/api/admin/tours", {}).status_code == 403


def test_anonymous_gets_401(client):
    assert client.get("/api/admin/tours").status_code == 401


def test_admin_passes(admin):
    for path in ADMIN_GETS:
        assert admin.get(path).status_code == 200, path


# ── Tours, weeks, texts ──────────────────────────────────────────────────────

NEW_TOUR = {
    "key": "foraar-rundt",
    "name_da": "Forår Rundt",
    "name_en": "Spring Round",
    "start_date": "2027-04-05",
    "end_date": "2027-04-25",
    "joker_policy": "per_tour",
    "route_total_nm": 42.5,
    "features": {"crews": False},
}


def test_list_tours_has_the_seeded_tours(admin):
    keys = [t["key"] for t in admin.get("/api/admin/tours").get_json()["tours"]]
    assert keys == ["ven-rundt", "sjaelland-rundt"]


def test_create_tour_generates_weeks_and_refuses_overlap(admin):
    r = post(admin, "/api/admin/tours", NEW_TOUR)
    assert r.status_code == 201, r.get_json()
    body = r.get_json()
    assert [w["seq"] for w in body["weeks"]] == [1, 2, 3]
    assert body["weeks"][0]["label_da"] == "Uge 14"
    assert post(admin, "/api/admin/tours", {**NEW_TOUR, "key": "andet"}).status_code == 409  # overlaps
    r = post(admin, "/api/admin/tours", {**NEW_TOUR, "start_date": "2027-05-03", "end_date": "2027-05-09"})
    assert (r.status_code, r.get_json()["error"]) == (409, "tour_key_taken")


@pytest.mark.parametrize(
    "change",
    [
        {"key": "Bad Key"},
        {"end_date": "2027-04-01"},
        {"start_date": "yesterday"},
        {"joker_policy": "always"},
        {"route_total_nm": 0},
        {"features": {"crews": "yes"}},
    ],
)
def test_create_tour_validates(admin, change):
    assert post(admin, "/api/admin/tours", {**NEW_TOUR, **change}).status_code == 400


def test_update_tour_moves_dates_and_regenerates_weeks(admin):
    tid = post(admin, "/api/admin/tours", NEW_TOUR).get_json()["tour"]["id"]
    r = send(admin, "patch", f"/api/admin/tours/{tid}", {"end_date": "2027-04-18", "name_en": "Spring Tour"})
    assert r.status_code == 200, r.get_json()
    assert r.get_json()["weeks_regenerated"] is True
    detail = admin.get(f"/api/admin/tours/{tid}").get_json()
    assert detail["tour"]["name_en"] == "Spring Tour"
    assert len(detail["weeks"]) == 2
    # Dates that run into the next tour are refused.
    r = send(admin, "patch", f"/api/admin/tours/{tid}", {"start_date": "2027-03-01"})
    assert (r.status_code, r.get_json()["error"]) == (409, "tour_overlap")


def test_closed_weeks_block_date_changes(admin):
    ven = next(t for t in admin.get("/api/admin/tours").get_json()["tours"] if t["key"] == "ven-rundt")
    with db.conn() as c:
        db.execute(
            c,
            "INSERT INTO sailor_week (participant_id, tour_id, week_seq, sessions, joint_sessions, points, goal_met, "
            " streak_after, counted_in_crew, closed_at) VALUES (%s, %s, 1, 2, 0, 2, true, 1, true, now())",
            (seed.P_IDA, ven["id"]),
        )
    r = send(admin, "patch", f"/api/admin/tours/{ven['id']}", {"end_date": "2027-01-06"})
    assert (r.status_code, r.get_json()["error"]) == (409, "weeks_closed")
    assert post(admin, f"/api/admin/tours/{ven['id']}/weeks/regenerate", {}).status_code == 409
    # Fields that do not move weeks stay editable.
    assert send(admin, "patch", f"/api/admin/tours/{ven['id']}", {"name_da": "Ven Rundt!"}).status_code == 200


def test_regenerate_weeks(admin):
    tid = post(admin, "/api/admin/tours", NEW_TOUR).get_json()["tour"]["id"]
    r = post(admin, f"/api/admin/tours/{tid}/weeks/regenerate", {})
    assert r.status_code == 200 and len(r.get_json()["weeks"]) == 3


def test_restart_week_must_exist(admin):
    r = post(admin, "/api/admin/tours", {**NEW_TOUR, "restart_week_seqs": [9]})
    assert (r.status_code, r.get_json()["error"]) == (400, "invalid_tour")
    assert count("SELECT count(*) FROM tour WHERE key = 'foraar-rundt'") == 0  # rolled back


def test_week_texts(admin):
    tid = _sj(admin)
    texts = admin.get(f"/api/admin/tours/{tid}/week-texts").get_json()["week_texts"]
    assert texts[0]["text_da"].startswith("Ugens knob") and texts[3]["text_da"] == ""
    r = send(admin, "put", f"/api/admin/tours/{tid}/week-texts/4", {"text_da": "Fri leg", "text_en": "Free play"})
    assert r.status_code == 200
    assert send(admin, "put", f"/api/admin/tours/{tid}/week-texts/4", {"text_da": "Kun dansk"}).status_code == 400
    assert (
        send(admin, "put", f"/api/admin/tours/{tid}/week-texts/59", {"text_da": "a", "text_en": "b"}).status_code == 404
    )
    assert send(admin, "put", f"/api/admin/tours/{tid}/week-texts/4", {"text_da": "", "text_en": ""}).status_code == 200
    assert count("SELECT count(*) FROM week_text WHERE tour_id = %s AND week_seq = 4", tid) == 0


# ── Ports ────────────────────────────────────────────────────────────────────


def test_ports_crud(admin):
    tid = admin.get("/api/admin/tours").get_json()["tours"][0]["id"]
    ports = admin.get(f"/api/admin/tours/{tid}/ports").get_json()["ports"]
    assert [p["name_da"] for p in ports][-1] == "KØS"
    new = {"seq": 5, "name_da": "Nord", "name_en": "North", "cumulative_nm": 29.5, "x": 100, "y": 100}
    r = post(admin, f"/api/admin/tours/{tid}/ports", new)
    assert r.status_code == 201, r.get_json()
    pid = r.get_json()["port"]["id"]
    assert post(admin, f"/api/admin/tours/{tid}/ports", new).status_code == 409  # seq taken
    assert post(admin, f"/api/admin/tours/{tid}/ports", {**new, "seq": 6, "cumulative_nm": 31}).status_code == 400
    assert post(admin, f"/api/admin/tours/{tid}/ports", {**new, "seq": 6, "x": 1001}).status_code == 400
    r = send(admin, "patch", f"/api/admin/tours/{tid}/ports/{pid}", {"name_da": "Nordhavn"})
    assert r.get_json()["port"]["name_da"] == "Nordhavn"
    assert send(admin, "patch", f"/api/admin/tours/{tid}/ports/{pid}", {"seq": 4}).status_code == 409
    assert send(admin, "delete", f"/api/admin/tours/{tid}/ports/{pid}").status_code == 200
    assert send(admin, "delete", f"/api/admin/tours/{tid}/ports/{pid}").status_code == 404


# ── Crews ────────────────────────────────────────────────────────────────────


def _sj(admin) -> str:
    return next(t["id"] for t in admin.get("/api/admin/tours").get_json()["tours"] if t["key"] == "sjaelland-rundt")


def test_crews_crud(admin):
    tid = _sj(admin)
    crew = {"key": "ilca", "name_da": "ILCA", "name_en": "ILCA", "color": "#8b5cf6"}
    assert post(admin, f"/api/admin/tours/{tid}/crews", crew).status_code == 201
    assert post(admin, f"/api/admin/tours/{tid}/crews", crew).status_code == 409
    assert post(admin, f"/api/admin/tours/{tid}/crews", {**crew, "key": "x1", "color": "red"}).status_code == 400
    crews = admin.get(f"/api/admin/tours/{tid}/crews").get_json()["crews"]
    cid = next(c["id"] for c in crews if c["key"] == "ilca")
    r = send(admin, "patch", f"/api/admin/tours/{tid}/crews/{cid}", {"name_da": "ILCA 4"})
    assert any(c["name_da"] == "ILCA 4" for c in r.get_json()["crews"])
    assert send(admin, "delete", f"/api/admin/tours/{tid}/crews/{cid}").status_code == 200
    assert send(admin, "delete", f"/api/admin/tours/{tid}/crews/{cid}").status_code == 404


def _spread(crews) -> int:
    sizes = [c["sailor_count"] for c in crews]
    return max(sizes) - min(sizes)


def test_automatic_assignment_makes_crews_equal_in_size(admin):
    tid = _sj(admin)
    with db.conn() as c:
        db.execute(c, "UPDATE family SET crew_id = NULL")
        db.execute(c, "UPDATE participant SET crew_id = NULL")
        db.execute(
            c,
            "INSERT INTO tour_enrollment (tour_id, family_id) SELECT %s, id FROM family ON CONFLICT DO NOTHING",
            (tid,),
        )
    r = post(admin, f"/api/admin/tours/{tid}/crews/assign", {})
    assert r.status_code == 200, r.get_json()
    body = r.get_json()
    assert body["assigned"] > 0
    sizes = sorted(c["sailor_count"] for c in body["crews"])
    assert sizes[-1] - sizes[0] <= 2  # never more apart than the biggest family
    # A second run places nobody, and reassign=true makes the same spread again.
    assert post(admin, f"/api/admin/tours/{tid}/crews/assign", {}).get_json()["assigned"] == 0
    again = post(admin, f"/api/admin/tours/{tid}/crews/assign", {"reassign": True}).get_json()
    assert _spread(again["crews"]) <= 2


def test_assignment_with_synthetic_families_is_exactly_balanced(admin):
    """Nine one-sailor families over three crews: three in each."""
    tid = _sj(admin)
    with db.conn() as c:
        db.execute(c, "UPDATE family SET crew_id = NULL")
        db.execute(c, "UPDATE participant SET crew_id = NULL")
        db.execute(c, "DELETE FROM tour_enrollment WHERE tour_id = %s", (tid,))
        db.execute(c, "UPDATE participant SET status = 'left'")
        for i in range(9):
            fam = db.one(
                c,
                "INSERT INTO family (display_name, joined_iso_year, joined_iso_week) "
                "VALUES (%s, 2026, 50) RETURNING id",
                (f"Test {i}",),
            )
            db.execute(
                c,
                "INSERT INTO participant (family_id, kind, account_type, nickname, avatar_key, "
                " birth_year, birth_month, "
                " consent_at) VALUES (%s, 'sailor', 'child', %s, 'seal', 2016, 5, now())",
                (fam["id"], f"Sejler{i}"),
            )
            db.execute(c, "INSERT INTO tour_enrollment (tour_id, family_id) VALUES (%s, %s)", (tid, fam["id"]))
    body = post(admin, f"/api/admin/tours/{tid}/crews/assign", {}).get_json()
    assert [c["sailor_count"] for c in body["crews"]] == [3, 3, 3]
    assert [c["family_count"] for c in body["crews"]] == [3, 3, 3]


def test_manual_moves(admin):
    tid = _sj(admin)
    data = admin.get(f"/api/admin/tours/{tid}/crews?members=1").get_json()
    crews = {c["key"]: c["id"] for c in data["crews"]}
    holm = next(f for f in data["families"] if f["id"] == seed.F_HOLM)
    assert holm["display_name"]
    r = send(admin, "put", f"/api/admin/families/{seed.F_HOLM}/crew", {"crew_id": crews["wayfarer"]})
    assert r.status_code == 200
    assert count("SELECT count(*) FROM family WHERE id = %s AND crew_id = %s", seed.F_HOLM, crews["wayfarer"]) == 1
    r = send(admin, "put", f"/api/admin/participants/{seed.P_IDA}/crew", {"crew_id": crews["feva"]})
    assert r.status_code == 200
    assert count("SELECT count(*) FROM participant WHERE id = %s AND crew_id = %s", seed.P_IDA, crews["feva"]) == 1
    assert send(admin, "put", f"/api/admin/families/{seed.F_HOLM}/crew", {"crew_id": "nonsense"}).status_code == 400
    assert (
        send(admin, "put", f"/api/admin/participants/{seed.P_ANNA}/crew", {"crew_id": crews["feva"]}).status_code == 404
    )


# ── Invitations ──────────────────────────────────────────────────────────────

CSV_WITH_HEADER = (
    "navn,email,klub\n"
    "Lise,lise@example.com,KØS\n"
    "Lars,LARS@example.com,KØS\n"
    "Lise igen,Lise@Example.com,KØS\n"  # duplicate (case-insensitive)
    "Nina,nina@example.com,KØS\n"  # already invited (seed)
    "Anna,anna@example.com,KØS\n"  # already used (seed)
    "Fejl,ikke-en-mail,KØS\n"
    "\n"
)


def test_import_with_header_dedupes_and_sends(admin, mails):
    r = post(admin, "/api/admin/invitations/import", {"csv": CSV_WITH_HEADER})
    assert r.status_code == 201, r.get_json()
    out = r.get_json()
    assert out["created"] == 2 and out["sent"] == 2
    assert out["duplicate_in_file"] == 1
    assert out["already_invited"] == 1 and out["already_used"] == 1
    assert out["invalid_lines"] == [7]
    assert sorted(m[0] for m in mails) == ["lars@example.com", "lise@example.com"]
    assert all("/invite/" in m[1] for m in mails)
    # The link works, and only a hash is stored.
    token = mails[0][1].rsplit("/", 1)[1]
    assert admin.get(f"/api/invite/{token}").get_json()["valid"] is True
    assert count("SELECT count(*) FROM invitation WHERE token_hash = %s", token) == 0
    # Importing the same file again creates nothing.
    again = post(admin, "/api/admin/invitations/import", {"csv": CSV_WITH_HEADER}).get_json()
    assert again["created"] == 0 and again["already_invited"] == 3


def test_import_one_address_per_line(admin, mails):
    text = "a@example.com\r\n b@example.com \r\nA@example.com\r\n\r\nc@example.com\r\n"
    out = post(admin, "/api/admin/invitations/import", {"csv": text, "send": False, "locale": "en"}).get_json()
    assert (out["created"], out["sent"], out["duplicate_in_file"]) == (3, 0, 1)
    assert mails == []
    items = admin.get("/api/admin/invitations").get_json()
    assert items["counts"]["pending"] == 3
    assert {i["email"] for i in items["invitations"] if i["status"] == "pending"} == {
        "a@example.com",
        "b@example.com",
        "c@example.com",
    }


def test_import_accepts_raw_csv_and_semicolons(admin, mails):
    r = admin.post(
        "/api/admin/invitations/import",
        data="Email;Navn\nx@example.com;X\n",
        content_type="text/csv",
        headers={"X-Requested-With": "vinterpas", "Origin": "http://localhost:8080"},
    )
    assert r.status_code == 201 and r.get_json()["created"] == 1


@pytest.mark.parametrize("body", [{}, {"csv": 5}, {"csv": ""}, {"csv": "   \n\n"}])
def test_import_needs_csv(admin, body):
    assert post(admin, "/api/admin/invitations/import", body).status_code == 400


def test_mail_failure_keeps_invitation_pending(admin, monkeypatch):
    monkeypatch.setattr(mailer, "send_invitation", lambda *a, **k: False)
    out = post(admin, "/api/admin/invitations/import", {"csv": "z@example.com"}).get_json()
    assert (out["created"], out["sent"], out["send_failed"]) == (1, 0, 1)
    assert admin.get("/api/admin/invitations?status=pending").get_json()["counts"]["pending"] == 1


def test_list_status_resend_and_delete(admin, mails):
    items = admin.get("/api/admin/invitations").get_json()
    assert items["counts"] == {"pending": 0, "sent": 2, "used": 1, "expired": 0}
    with db.conn() as c:
        db.execute(
            c, "UPDATE invitation SET expires_at = now() - interval '1 day' WHERE lower(email) = 'nina@example.com'"
        )
    items = admin.get("/api/admin/invitations").get_json()
    assert items["counts"]["expired"] == 1
    assert [i["email"] for i in admin.get("/api/admin/invitations?status=expired").get_json()["invitations"]] == [
        "nina@example.com"
    ]
    iid = next(i["id"] for i in items["invitations"] if i["email"] == "nina@example.com")
    r = post(admin, f"/api/admin/invitations/{iid}/send", {})
    assert r.status_code == 200 and r.get_json()["invitation"]["status"] == "sent"
    assert mails[-1][0] == "nina@example.com"
    used = next(i["id"] for i in items["invitations"] if i["status"] == "used")
    assert post(admin, f"/api/admin/invitations/{used}/send", {}).status_code == 409
    assert send(admin, "delete", f"/api/admin/invitations/{used}").status_code == 404
    assert send(admin, "delete", f"/api/admin/invitations/{iid}").status_code == 200
    assert admin.get("/api/admin/invitations?status=bogus").status_code == 400


def test_expired_invitation_can_be_reimported(admin, mails):
    with db.conn() as c:
        db.execute(
            c, "UPDATE invitation SET expires_at = now() - interval '1 day' WHERE lower(email) = 'nina@example.com'"
        )
    out = post(admin, "/api/admin/invitations/import", {"csv": "nina@example.com"}).get_json()
    assert out["created"] == 1
    assert count("SELECT count(*) FROM invitation WHERE lower(email) = 'nina@example.com'") == 1


# ── Pilot status ─────────────────────────────────────────────────────────────


def test_pilot_status_is_aggregated(admin):
    r = admin.get("/api/admin/pilot")
    assert r.status_code == 200
    body = r.get_json()
    assert body["tour"]["key"] == "ven-rundt"
    assert body["families"] >= 5
    assert 0 <= body["activation"]["share"] <= 1
    assert body["child_devices"]["families_with_child_account"] >= 1
    assert "share" in body["push"]
    assert body["bug_reports"]["count"] == 1
    assert body["bug_reports"]["latest"][0]["free_text"].startswith("Knappen")
    assert body["feedback"]["weekly_choices"] == {"no_time": 1}
    assert body["invitations"] == {"pending": 0, "sent": 2, "used": 1, "expired": 0}
    text = r.get_data(as_text=True)
    for private in ("Holm", "Anna", "Ida", "participant_id", "family_id", "example.com"):
        assert private not in text, private


def test_pilot_status_other_tour_and_unknown(admin):
    assert admin.get("/api/admin/pilot?tour_id=" + _sj(admin)).status_code == 200
    assert admin.get("/api/admin/pilot?tour_id=nonsense").status_code == 404


# ── Feedback export ──────────────────────────────────────────────────────────


def test_feedback_csv(admin):
    with db.conn() as c:
        db.execute(
            c,
            "INSERT INTO feedback (tour_id, participant_id, kind, free_text, created_at) "
            "SELECT id, NULL, 'bug', '=HYPERLINK("
            "http://x"
            ")', now() FROM tour WHERE key = 'ven-rundt'",
        )
    r = admin.get("/api/admin/feedback.csv")
    assert r.status_code == 200 and r.mimetype == "text/csv"
    assert "attachment" in r.headers["Content-Disposition"]
    rows = list(csv.DictReader(io.StringIO(r.get_data(as_text=True).lstrip("﻿"))))
    assert len(rows) == 3
    assert {r["kind"] for r in rows} == {"weekly", "bug"}
    assert any(r["free_text"].startswith("'=") for r in rows)  # formula neutralised
    assert set(rows[0]) == {
        "created_at",
        "tour",
        "kind",
        "week_seq",
        "choice",
        "scores",
        "free_text",
        "tech_context",
        "delete_after",
    }
    assert admin.get("/api/admin/feedback.csv?tour_id=" + _sj(admin)).get_data(as_text=True).count("\n") == 1


# ── Clock ────────────────────────────────────────────────────────────────────


def test_clock_get_set_and_clear(make_app, seeded):
    admin = new_client(make_app, "admin-alice", fake_now="")
    try:
        state = admin.get("/api/admin/clock").get_json()
        assert state["allowed"] is True and state["fake"] is False
        r = send(admin, "put", "/api/admin/clock", {"at": "2026-12-20T19:00:00+01:00"})
        assert r.status_code == 200, r.get_json()
        assert r.get_json()["fake"] is True and r.get_json()["today"] == "2026-12-20"
        assert admin.get("/api/me").get_json()["env"]["today"] == "2026-12-20"
        r = send(admin, "put", "/api/admin/clock", {"at": None})
        assert r.get_json()["fake"] is False
    finally:
        with db.conn() as c:
            db.execute(c, "DELETE FROM app_setting WHERE key = 'fake_now'")
        clock.invalidate()


@pytest.mark.parametrize("body", [{}, {"at": 5}, {"at": "not a time"}, {"at": None, "running": "yes"}])
def test_clock_validates(admin, body):
    assert send(admin, "put", "/api/admin/clock", body).status_code == 400


def test_clock_override_is_refused_in_production_config(admin):
    app = admin.application
    local = app.config["SETTINGS"]
    app.config["SETTINGS"] = local.with_(app_env="prod")
    clock.configure(app.config["SETTINGS"])
    try:
        r = send(admin, "put", "/api/admin/clock", {"at": "2026-12-20T19:00:00+01:00"})
        assert (r.status_code, r.get_json()["error"]) == (403, "clock_not_allowed")
        assert admin.get("/api/admin/clock").get_json()["allowed"] is False
        assert count("SELECT count(*) FROM app_setting WHERE key = 'fake_now'") == 0
    finally:
        app.config["SETTINGS"] = local
        clock.configure(local)


# ── Jobs ─────────────────────────────────────────────────────────────────────


def test_close_week_and_update_chart_jobs(make_app, seeded):
    admin = new_client(make_app, "admin-alice", fake_now="2026-12-22T10:00:00+01:00")  # week 2
    ven = next(t["id"] for t in admin.get("/api/admin/tours").get_json()["tours"] if t["key"] == "ven-rundt")
    r = post(admin, "/api/admin/jobs/close-week", {})  # previous week = week 1
    assert r.status_code == 200, r.get_json()
    assert (r.get_json()["tour_id"], r.get_json()["week_seq"]) == (ven, 1)
    assert count("SELECT count(*) FROM sailor_week WHERE tour_id = %s AND week_seq = 1", ven) > 0
    assert post(admin, "/api/admin/jobs/close-week", {"tour_id": ven, "week_seq": 59}).status_code == 404
    assert post(admin, "/api/admin/jobs/close-week", {"tour_id": ven, "week_seq": "x"}).status_code == 400
    r = post(admin, "/api/admin/jobs/update-chart", {"tour_id": ven})
    assert r.status_code == 200 and r.get_json()["tour_id"] == ven


def test_close_week_catches_up_the_pilot_after_a_clock_jump(make_app, seeded):
    """Playing through (spec 15): jump from the pilot into Sjælland Rundt and press "close week".
    The pilot's last week must be closed too, so its tour badge and frozen numbers exist."""
    admin = new_client(make_app, "admin-alice", fake_now="2027-01-12T17:00:00+01:00")
    ven = next(t["id"] for t in admin.get("/api/admin/tours").get_json()["tours"] if t["key"] == "ven-rundt")
    r = post(admin, "/api/admin/jobs/close-week", {})
    assert r.status_code == 200, r.get_json()
    assert {"tour_id": ven, "week_seq": 3} in r.get_json()["also_closed"]
    assert count("SELECT count(*) FROM sailor_week WHERE tour_id = %s AND week_seq = 3", ven) > 0
    assert count("SELECT count(*) FROM badge_award WHERE badge_key = 'ven_rundt'") > 0


def test_close_week_before_any_week_has_finished(make_app, seeded):
    admin = new_client(make_app, "admin-alice")  # Friday of week 1
    r = post(admin, "/api/admin/jobs/close-week", {})
    assert (r.status_code, r.get_json()["error"]) == (409, "no_finished_week")


def test_send_reminders_job(make_app, seeded):
    admin = new_client(make_app, "admin-alice")
    r = post(admin, "/api/admin/jobs/send-reminders", {})
    assert r.status_code == 200 and "result" in r.get_json()


def test_admin_actions_are_audited_without_content(admin):
    post(admin, "/api/admin/tours", NEW_TOUR)
    assert count("SELECT count(*) FROM audit_event WHERE action = 'admin.tour.create'") == 1
