"""Spec 12: "log in as family X and search for family Y's name in every API response".

Spec 11.6: other families never see a family's name, data or ids. This walks every read endpoint
as every kind of user and looks for anything that belongs to another family: display names,
nicknames, guardians' first names and every id (family, participant, guardian, session, device,
SSO user)."""

import re

import pytest

from tests.integration.core_helpers import new_client, second_client, send, stats_ready
from vinterpas import db, seed

# persona -> the family it belongs to
PERSONAS = {
    "parent-anna": seed.F_HOLM,
    "child-ida": seed.F_HOLM,
    "parent-bo": seed.F_BERG,
    "child-noah": seed.F_BERG,
    "parent-solo": seed.F_LUND,
    "child-solo-ella": seed.F_LUND,
    "youth-in-family": seed.F_DAHL,
    "youth-alone": seed.F_SARA,
    "parent-paused": seed.F_KRAG,
}
FAMILIES = [seed.F_HOLM, seed.F_BERG, seed.F_LUND, seed.F_DAHL, seed.F_SARA, seed.F_KRAG]
GUARDIAN_READS = ["/api/family", "/api/family/export?format=json", "/api/family/export?format=csv", "/api/onboarding"]
READS = [
    "/api/me",
    "/api/home",
    "/api/chart",
    "/api/badges",
    "/api/content",
    *(f"/api/sessions?week_seq={n}" for n in (1, 2, 3)),
    "/api/sessions",
]


def _secrets_of(fid: str) -> tuple[set[str], set[str]]:
    """(names, ids) that identify one family."""
    with db.conn() as c:
        names = {r["display_name"] for r in db.all(c, "SELECT display_name FROM family WHERE id = %s", (fid,))}
        names |= {r["nickname"] for r in db.all(c, "SELECT nickname FROM participant WHERE family_id = %s", (fid,))}
        names |= {r["first_name"] for r in db.all(c, "SELECT first_name FROM guardian WHERE family_id = %s", (fid,))}
        ids = {fid}
        for sql in (
            "SELECT id FROM participant WHERE family_id = %s",
            "SELECT id FROM guardian WHERE family_id = %s",
            "SELECT id FROM session_log WHERE family_id = %s",
            "SELECT d.id FROM child_device d JOIN participant p ON p.id = d.participant_id WHERE p.family_id = %s",
            "SELECT user_id AS id FROM guardian WHERE family_id = %s",
            "SELECT user_id AS id FROM participant WHERE family_id = %s AND user_id IS NOT NULL",
        ):
            ids |= {str(r["id"]) for r in db.all(c, sql, (fid,))}
    return names, ids


def _mentions(text: str, name: str) -> bool:
    return re.search(rf"(?<![\w]){re.escape(name)}(?![\w])", text) is not None


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_no_response_contains_another_familys_names_or_ids(make_app, seeded, persona):
    mine = PERSONAS[persona]
    client = new_client(make_app, persona)  # first: it also points db at the test database
    own_names, own_ids = _secrets_of(mine)
    is_guardian = persona.startswith("parent")
    paths = READS + (GUARDIAN_READS if is_guardian else [])
    bodies: dict[str, tuple[int, str]] = {}
    for path in paths:
        r = client.get(path)
        bodies[path] = (r.status_code, r.get_data(as_text=True))
    # The week's own data is really there, so the search isn't vacuous.
    assert own_names & {n for _, text in bodies.values() for n in own_names if _mentions(text, n)}
    for other in FAMILIES:
        if other == mine:
            continue
        names, ids = _secrets_of(other)
        for path, (status, text) in bodies.items():
            for name in names - own_names:
                assert not _mentions(text, name), f"{persona}: {path} ({status}) shows {name!r} of another family"
            for i in ids - own_ids:
                assert i not in text, f"{persona}: {path} ({status}) shows id {i} of another family"
    if stats_ready():  # the scoring payloads are part of the promise once they exist
        assert all(bodies[p][0] == 200 for p in ("/api/home", "/api/chart", "/api/badges")), bodies["/api/home"]


@pytest.mark.parametrize("persona", sorted(PERSONAS))
def test_ids_of_another_family_are_not_found(make_app, seeded, persona):
    """Guessing another family's ids gets the same 404 as an id that never existed."""
    mine = PERSONAS[persona]
    other = seed.F_BERG if mine != seed.F_BERG else seed.F_HOLM
    client = new_client(make_app, persona)
    _, ids = _secrets_of(other)
    is_guardian = persona.startswith("parent")
    with db.conn() as c:
        sid = str(db.value(c, "SELECT id FROM session_log WHERE family_id = %s LIMIT 1", (other,)))
        pid = str(db.value(c, "SELECT id FROM participant WHERE family_id = %s AND kind = 'sailor' LIMIT 1", (other,)))
    assert send(client, "delete", f"/api/sessions/{sid}").status_code == 404
    if is_guardian:
        assert send(client, "patch", f"/api/family/participants/{pid}", {"nickname": "xx"}).status_code == 404
        assert send(client, "delete", f"/api/family/participants/{pid}").status_code == 404
    assert pid in ids


def test_anonymous_sees_no_family_data_at_all(make_app, seeded):
    anon = make_app().test_client()
    for path in ("/api/me", "/api/content", "/api/invite/whatever", "/api/home", "/api/family", "/api/sessions"):
        text = anon.get(path).get_data(as_text=True)
        for fid in FAMILIES:
            names, ids = _secrets_of(fid)
            assert not any(_mentions(text, n) for n in names) and not any(i in text for i in ids), path


def test_youth_alone_is_invisible_to_the_other_families(make_app, seeded):
    """A young person training independently is a household of one: nobody else sees them."""
    sara = new_client(make_app, "youth-alone")
    names, _ = _secrets_of(seed.F_SARA)
    for persona in ("parent-anna", "parent-bo"):
        other = second_client(sara, persona)
        text = "".join(other.get(p).get_data(as_text=True) for p in ("/api/family", "/api/sessions", "/api/me"))
        assert not any(_mentions(text, n) for n in names)
