"""Invitations and creating a family (ADR-005, spec user stories 1-4)."""

import pytest

from tests.conftest import post
from tests.integration.core_helpers import count, new_client, second_client
from vinterpas import db, seed
from vinterpas.routes.onboarding import email_hint

BODY = {
    "privacy_version": "2026-12-13",
    "display_name": "Familien Nina",
    "anchor1_dow": 2,
    "anchor1_text": "Tirsdag, når opvasken er sat over",
    "anchor2_dow": 6,
    "anchor2_text": "Lørdag efter morgenmaden",
}


def test_email_hint():
    assert email_hint("jesper@gmail.com") == "j***@g***.com"
    assert email_hint("a.b@mail.co.uk") == "a***@m***.uk"


def test_invitation_lookup_is_public_and_masked(make_app, seeded):
    anon = make_app().test_client()
    ok = anon.get(f"/api/invite/{seed.DEV_INVITE_TOKEN}").get_json()
    assert ok == {"valid": True, "email_hint": "n***@e***.com", "coparent": False}
    assert "nina" not in str(ok)
    assert anon.get("/api/invite/unknown-token").get_json()["valid"] is False
    with db.conn() as c:
        c.execute("UPDATE invitation SET expires_at = now() - interval '1 second'")
    assert anon.get(f"/api/invite/{seed.DEV_INVITE_TOKEN}").get_json()["valid"] is False


def test_new_family_from_the_pilot_invitation(make_app, seeded):
    nina = new_client(make_app, "parent-new")
    assert nina.get("/api/me").get_json()["needs_onboarding"] is True
    info = nina.get("/api/onboarding").get_json()
    assert info["privacy_version"] and info["has_family"] is False and info["invitation"] == {"coparent": False}
    assert info["tour"]["name"] == "Ven Rundt"

    r = post(nina, "/api/onboarding", BODY | {"invite_token": seed.DEV_INVITE_TOKEN})
    assert r.status_code == 201, r.get_json()
    fid = r.get_json()["family"]["id"]
    me = nina.get("/api/me").get_json()
    assert me["needs_onboarding"] is False and me["family"] == {"id": fid, "display_name": "Familien Nina"}
    fam = nina.get("/api/family").get_json()
    assert [g["role"] for g in fam["guardians"]] == ["primary"]
    assert [(p["nickname"], p["account_type"]) for p in fam["participants"]] == [("Nina", "guardian")]
    assert fam["family"]["pledge_at"] and fam["family"]["anchor1_dow"] == 2 and fam["family"]["locale"] == "da"
    # Smallest crew (a three-way tie in the seed: first by key) and the pilot tour enrolment.
    assert fam["family"]["crew"]["key"] == "feva"
    assert count("SELECT count(*) FROM tour_enrollment WHERE family_id = %s AND tour_id = %s", fid, seed.TOUR_VEN) == 1
    assert count("SELECT count(*) FROM audit_event WHERE action = 'privacy_accepted'") >= 1
    with db.conn() as c:
        used = db.one(c, "SELECT used_at, used_by_user_id FROM invitation WHERE lower(email) = 'nina@example.com'")
    assert used["used_at"] and str(used["used_by_user_id"]) == seed.U_NINA
    # Again: she already has a family. The invitation is used up.
    again = post(nina, "/api/onboarding", BODY)
    assert again.status_code == 409 and again.get_json()["error"] == "already_onboarded"
    assert nina.application.test_client().get(f"/api/invite/{seed.DEV_INVITE_TOKEN}").get_json()["valid"] is False


def test_crews_are_filled_evenly(make_app, seeded):
    with db.conn() as c:  # make Feva and Optimist fuller than Wayfarer
        c.execute("UPDATE family SET crew_id = %s WHERE id = %s", (seed.crew_id(1, "optimist"), seed.F_SARA))
        c.execute("UPDATE family SET crew_id = %s WHERE id = %s", (seed.crew_id(1, "optimist"), seed.F_KRAG))
        c.execute(
            "UPDATE family SET crew_id = %s WHERE id IN (%s, %s)", (seed.crew_id(1, "feva"), seed.F_LUND, seed.F_DAHL)
        )
    nina = new_client(make_app, "parent-new")
    post(nina, "/api/onboarding", BODY | {"invite_token": seed.DEV_INVITE_TOKEN})
    assert nina.get("/api/family").get_json()["family"]["crew"]["key"] == "wayfarer"


@pytest.mark.parametrize(
    ("changes", "status", "error"),
    [
        ({"privacy_version": ""}, 400, "privacy_required"),
        ({"privacy_version": None}, 400, "privacy_required"),
        ({"display_name": ""}, 400, "invalid_name"),
        ({"display_name": "x" * 61}, 400, "invalid_name"),
        ({"anchor1_dow": 9}, 400, "invalid_anchor"),
        ({"anchor2_text": "x" * 121}, 400, "invalid_anchor"),
        ({"avatar_key": "dragon"}, 400, "invalid_avatar"),
        ({"invite_token": "wrong"}, 400, "invalid_invite"),
    ],
)
def test_onboarding_validation(make_app, seeded, changes, status, error):
    nina = new_client(make_app, "parent-new")
    r = post(nina, "/api/onboarding", BODY | changes)
    assert r.status_code == status and r.get_json()["error"] == error
    assert count("SELECT count(*) FROM family") == 6


def test_the_pilot_is_for_invited_families_only(make_app, seeded):
    with db.conn() as c:
        c.execute("DELETE FROM invitation")
    nina = new_client(make_app, "parent-new")
    r = post(nina, "/api/onboarding", BODY)
    assert r.status_code == 403 and r.get_json()["error"] == "invite_required"


def test_open_tour_needs_no_invitation(make_app, seeded):
    with db.conn() as c:
        c.execute("DELETE FROM invitation")
    nina = new_client(make_app, "parent-new", fake_now="2027-01-12T12:00:00+01:00")  # Sjælland Rundt is open
    assert post(nina, "/api/onboarding", BODY).status_code == 201
    assert count("SELECT count(*) FROM tour_enrollment WHERE tour_id = %s", seed.TOUR_SJ) == 7


def test_someone_elses_invitation_token_is_refused(make_app, seeded):
    """The invitation is tied to the login e-mail (ADR-005): a leaked link is not enough."""
    anna_like = new_client(make_app, "parent-new")
    with db.conn() as c:  # a second open invitation for a different address
        c.execute("UPDATE invitation SET email = 'someone.else@example.com' WHERE lower(email) = 'nina@example.com'")
    nina = second_client(anna_like, "parent-new")  # no invitation matches her e-mail any more
    r = post(nina, "/api/onboarding", BODY | {"invite_token": seed.DEV_INVITE_TOKEN})
    assert r.status_code == 403 and r.get_json()["error"] == "invite_mismatch"
    assert count("SELECT count(*) FROM family") == 6


def test_existing_guardians_cannot_onboard_and_children_cannot(make_app, seeded):
    anna = new_client(make_app, "parent-anna")
    assert post(anna, "/api/onboarding", BODY).status_code == 409
    ida = second_client(anna, "child-ida")
    assert post(ida, "/api/onboarding", BODY).status_code == 403
    assert make_app().test_client().get("/api/onboarding").status_code == 401
