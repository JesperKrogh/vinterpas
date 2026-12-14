"""Local/test seed data (build contract section 7, spec section 15). ``make seed`` runs this.

Wipes every table (except ``schema_migrations``) and inserts:

* Ven Rundt (pilot, 16.12.2026-05.01.2027) and Sjælland Rundt (10.01-31.03.2027) with their
  measuring weeks (rule T2), ports and 3 crews each (Optimist, Feva, Wayfarer).
* Six families matching spec 15, a trainer, an admin and a parent without a family (onboarding).
* Sessions in the first pilot week, so Home is alive at ``FAKE_NOW=2026-12-18T17:00:00+01:00``.

All ids are fixed, so dev-login personas, tests and bookmarks survive a ``make reset``.
Port coordinates are in an SVG ``viewBox="0 0 1000 700"``; distances are placeholders until they
are measured on a real chart (LAES-FOERST). Avatar keys used: seal, gull, opti-blue, anchor,
star, sailboat, whale, crab, lighthouse (the set in web/src/ui/avatar.ts).

Run: ``python -m vinterpas.seed`` (refuses to run when APP_ENV=prod).
"""

from __future__ import annotations

import logging
import math
import sys
from datetime import date, datetime, timedelta
from typing import Any

from psycopg.types.json import Jsonb

from vinterpas import auth, clock, db, tours
from vinterpas.config import Settings

log = logging.getLogger("vinterpas.seed")


def _id(prefix: str, n: int) -> str:
    """Readable fixed UUIDs: ``<prefix>0000000-0000-4000-8000-<n>``."""
    return f"{prefix}0000000-0000-4000-8000-{n:012d}"


# ── Fixed ids ────────────────────────────────────────────────────────────────

TOUR_VEN = _id("e", 1)
TOUR_SJ = _id("e", 2)

# SSO users (main-site user ids).
U_ANNA, U_BO, U_SOFIE, U_KAREN, U_MAGNUS, U_SARA, U_PETER, U_TOM, U_ALICE, U_NINA = (_id("a", n) for n in range(1, 11))

F_HOLM, F_BERG, F_LUND, F_DAHL, F_SARA, F_KRAG = (_id("f", n) for n in range(1, 7))
G_ANNA, G_BO, G_SOFIE, G_KAREN, G_PETER = (_id("c", n) for n in range(1, 6))

P_ANNA, P_IDA, P_FAR = _id("b", 1), _id("b", 2), _id("b", 3)
P_BO, P_NOAH, P_FREJA, P_ALMA = _id("b", 11), _id("b", 12), _id("b", 13), _id("b", 14)
P_SOFIE, P_ELLA = _id("b", 21), _id("b", 22)
P_KAREN, P_MAGNUS = _id("b", 31), _id("b", 32)
P_SARA = _id("b", 41)
P_PETER, P_LIVA = _id("b", 51), _id("b", 52)

# Known invitation token for trying /invite/<token> locally (matches parent-new's e-mail).
DEV_INVITE_TOKEN = "velkommen-nina"

PERSONAS: dict[str, dict[str, Any]] = {
    "parent-anna": {"kind": "guardian", "name": "Anna", "user_id": U_ANNA, "email": "anna@example.com"},
    "parent-bo": {"kind": "guardian", "name": "Bo", "user_id": U_BO, "email": "bo@example.com"},
    "child-ida": {"kind": "child", "name": "Ida", "participant_id": P_IDA, "device_label": "Idas iPad (dev)"},
    "child-noah": {"kind": "child", "name": "Noah", "participant_id": P_NOAH, "device_label": "Noahs telefon (dev)"},
    "child-solo-ella": {
        "kind": "child",
        "name": "Ella",
        "participant_id": P_ELLA,
        "device_label": "Ellas tablet (dev)",
    },
    "parent-solo": {"kind": "guardian", "name": "Sofie", "user_id": U_SOFIE, "email": "sofie@example.com"},
    "youth-in-family": {"kind": "youth", "name": "Magnus", "user_id": U_MAGNUS, "email": "magnus@example.com"},
    "youth-alone": {"kind": "youth", "name": "Sara", "user_id": U_SARA, "email": "sara@example.com"},
    "parent-karen": {"kind": "guardian", "name": "Karen", "user_id": U_KAREN, "email": "karen@example.com"},
    "parent-paused": {"kind": "guardian", "name": "Peter", "user_id": U_PETER, "email": "peter@example.com"},
    "parent-new": {"kind": "guardian", "name": "Nina", "user_id": U_NINA, "email": "nina@example.com"},
    "trainer-tom": {
        "kind": "trainer",
        "name": "Tom",
        "user_id": U_TOM,
        "email": "tom@example.com",
        "roles": ("vinterpas:traener",),
    },
    "admin-alice": {
        "kind": "admin",
        "name": "Alice",
        "user_id": U_ALICE,
        "email": "alice@example.com",
        "roles": ("vinterpas:admin",),
    },
}

CREWS = (("optimist", "Optimist", "#1a56db"), ("feva", "Feva", "#f97316"), ("wayfarer", "Wayfarer", "#0d9488"))


def crew_id(tour_n: int, key: str) -> str:
    return _id("d", tour_n * 10 + [c[0] for c in CREWS].index(key) + 1)


# ── Route geometry ───────────────────────────────────────────────────────────

# (name_da, name_en, cumulative_nm, lat, lon) – contract 7 (placeholder distances).
VEN_PORTS = (
    ("Tuborg Havn", "Tuborg Harbour", 6.0, 55.7275, 12.5870),
    ("Kyrkbacken", "Kyrkbacken", 13.0, 55.9005, 12.6575),
    ("Bäckviken", "Bäckviken", 20.0, 55.9120, 12.7300),
    ("KØS", "KØS", 30.0, 55.7190, 12.5960),
)
VEN_EXTENT = ((55.70, 12.52), (55.95, 12.80))  # extra point: start/finish KØS lies inside

# Leg lengths from design/skitser-kilde/chart.py, scaled to the 390 nm placeholder of contract 7.
_SJ_LEGS = (
    ("Helsingør", "Helsingør", 20, 56.035, 12.640),
    ("Gilleleje", "Gilleleje", 13, 56.142, 12.312),
    ("Hundested", "Hundested", 17, 55.988, 11.825),
    ("Odden", "Odden", 15, 55.990, 11.380),
    ("Kalundborg", "Kalundborg", 28, 55.678, 11.070),
    ("Korsør", "Korsør", 26, 55.335, 11.100),
    ("Vordingborg", "Vordingborg", 32, 54.995, 11.905),
    ("Rødvig", "Rødvig", 26, 55.250, 12.385),
    ("Køge", "Køge", 17, 55.455, 12.215),
    ("KØS", "KØS", 26, 55.700, 12.668),
)
SJ_TOTAL_NM = 390.0
SJ_EXTENT = ((54.93, 10.80), (56.20, 12.80))


def _project(lat: float, lon: float, extent: tuple[tuple[float, float], tuple[float, float]]) -> tuple[float, float]:
    """Lat/lon → SVG coordinates in a 1000×700 viewBox (equirectangular, aspect kept, 60 px margin)."""
    (lat0, lon0), (lat1, lon1) = extent
    k = math.cos(math.radians((lat0 + lat1) / 2))
    w, h, pad = 1000.0, 700.0, 60.0
    span_x, span_y = (lon1 - lon0) * k, (lat1 - lat0)
    scale = min((w - 2 * pad) / span_x, (h - 2 * pad) / span_y)
    off_x = (w - span_x * scale) / 2
    off_y = (h - span_y * scale) / 2
    return round(off_x + (lon - lon0) * k * scale, 1), round(off_y + (lat1 - lat) * scale, 1)


def sjaelland_ports() -> list[tuple[str, str, float, float, float]]:
    total = sum(leg[2] for leg in _SJ_LEGS)
    out, run = [], 0
    for i, (da, en, nm, lat, lon) in enumerate(_SJ_LEGS):
        run += nm
        cum = SJ_TOTAL_NM if i == len(_SJ_LEGS) - 1 else round(run * SJ_TOTAL_NM / total, 1)
        out.append((da, en, cum, lat, lon))
    return out


# ── Helpers ──────────────────────────────────────────────────────────────────


def _at(d: date, hh: int, mm: int = 0) -> datetime:
    return datetime(d.year, d.month, d.day, hh, mm, tzinfo=clock.TZ)


def wipe(c: Any) -> None:
    """Empty every app table (schema stays)."""
    names = [
        r["tablename"]
        for r in db.all(
            c, "SELECT tablename FROM pg_tables WHERE schemaname = 'public' AND tablename <> 'schema_migrations'"
        )
    ]
    if names:
        c.execute("TRUNCATE " + ", ".join(f'"{n}"' for n in names) + " RESTART IDENTITY CASCADE")


def _family(c: Any, fid: str, name: str, crew: str, *, status: str = "active", anchors=None, locale: str = "da"):
    a = anchors or ((2, "Tirsdag, når opvasken er sat over"), (6, "Lørdag efter morgenmaden"))
    db.execute(
        c,
        "INSERT INTO family (id, crew_id, display_name, pledge_at, anchor1_dow, anchor1_text, anchor2_dow, "
        " anchor2_text, reminders_enabled, locale, status, status_changed_at, joined_iso_year, joined_iso_week, "
        " created_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 2026, 50, %s)",
        (
            fid,
            crew,
            name,
            _at(date(2026, 12, 13), 20),
            a[0][0],
            a[0][1],
            a[1][0],
            a[1][1],
            False,
            locale,
            status,
            _at(date(2026, 12, 17), 9) if status != "active" else None,
            _at(date(2026, 12, 13), 20),
        ),
    )


def _guardian(c: Any, gid: str, fid: str, uid: str, first: str, role: str = "primary") -> None:
    db.execute(
        c,
        "INSERT INTO guardian (id, family_id, user_id, first_name, role, privacy_version, privacy_accepted_at) "
        "VALUES (%s, %s, %s, %s, %s, '2026-12-13', %s)",
        (gid, fid, uid, first, role, _at(date(2026, 12, 13), 20)),
    )


def _participant(
    c: Any,
    pid: str,
    fid: str,
    kind: str,
    nickname: str,
    avatar: str,
    *,
    account: str = "none",
    user_id: str | None = None,
    birth: tuple[int, int] | None = None,
    crew: str | None = None,
    consent_by: str | None = None,
    status: str = "active",
) -> None:
    consent_at = _at(date(2026, 12, 13), 20, 5) if account == "child" else None
    own_privacy = _at(date(2026, 12, 13), 21) if account == "youth" else None
    db.execute(
        c,
        "INSERT INTO participant (id, family_id, kind, account_type, user_id, nickname, avatar_key, birth_year, "
        " birth_month, crew_id, consent_by_guardian, consent_at, own_privacy_accepted_at, status, "
        " joined_iso_year, joined_iso_week) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, 2026, 50)",
        (
            pid,
            fid,
            kind,
            account,
            user_id,
            nickname,
            avatar,
            birth[0] if birth else None,
            birth[1] if birth else None,
            crew,
            consent_by,
            consent_at,
            own_privacy,
            status,
        ),
    )
    if account == "child":
        db.execute(
            c,
            "INSERT INTO audit_event (actor_user_id, action, target, at) "
            "SELECT user_id, 'child_consent', %s, %s FROM guardian WHERE id = %s",
            (pid, consent_at, consent_by),
        )


def _device(c: Any, n: int, pid: str, label: str, created_by: str, created: date) -> None:
    db.execute(
        c,
        "INSERT INTO child_device (id, participant_id, token_hash, label, created_by, created_at, last_seen_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s)",
        (_id("7", n), pid, auth.hash_token(auth.new_token()), label, created_by, _at(created, 19), _at(created, 19)),
    )


def _session(
    c: Any,
    n: int,
    fid: str,
    day: date,
    kind: str,
    people: list[str],
    logged_by: str,
    via: str,
    *,
    fun: int | None = None,
    long_base: str | None = None,
    hh: int = 18,
) -> None:
    iso_year, iso_week = clock.iso_week(day)
    sid = _id("5", n)
    db.execute(
        c,
        "INSERT INTO session_log (id, family_id, performed_on, iso_year, iso_week, kind, long_base, fun, "
        " logged_by_participant, logged_via, is_joint, created_at) "
        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)",
        (sid, fid, day, iso_year, iso_week, kind, long_base, fun, logged_by, via, len(people) >= 2, _at(day, hh, 15)),
    )
    with c.cursor() as cur:
        cur.executemany(
            "INSERT INTO session_participant (session_id, participant_id) VALUES (%s, %s)", [(sid, p) for p in people]
        )


# ── Seed ─────────────────────────────────────────────────────────────────────


def seed(c: Any) -> dict[str, int]:
    """Insert all seed data into an empty (or wiped) database. Returns row counts per table."""
    wipe(c)

    # Tours (T2 weeks are generated by tours.create_tour).
    tours.create_tour(
        c,
        tour_id=TOUR_VEN,
        key="ven-rundt",
        name_da="Ven Rundt",
        name_en="Around Ven",
        start_date=date(2026, 12, 16),
        end_date=date(2027, 1, 5),
        is_pilot=True,
        invite_only=False,  # ADR-024: everyone with an account is welcome; invitations are optional
        features={"crews": False, "feedback": True, "picture_code": False},
        joker_policy="per_tour",
        route_total_nm=30.0,
        crew_competition_from_week=None,
    )
    sj_weeks = tours.generate_tour_weeks(date(2027, 1, 10), date(2027, 3, 31))
    tours.create_tour(
        c,
        tour_id=TOUR_SJ,
        key="sjaelland-rundt",
        name_da="Sjælland Rundt",
        name_en="Around Zealand",
        start_date=date(2027, 1, 10),
        end_date=date(2027, 3, 31),
        features={"crews": True, "feedback": False, "picture_code": True},
        joker_policy="per_month",
        route_total_nm=SJ_TOTAL_NM,
        crew_competition_from_week=tours.seq_for_iso_week(sj_weeks, 3),
        restart_week_seqs=[tours.seq_for_iso_week(sj_weeks, 7)],
    )

    for tour_id, ports, extent in (
        (TOUR_VEN, VEN_PORTS, VEN_EXTENT),
        (TOUR_SJ, sjaelland_ports(), SJ_EXTENT),
    ):
        for seq, (da, en, nm, lat, lon) in enumerate(ports, start=1):
            x, y = _project(lat, lon, extent)
            db.execute(
                c,
                "INSERT INTO route_port (tour_id, seq, name_da, name_en, cumulative_nm, x, y) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s)",
                (tour_id, seq, da, en, nm, x, y),
            )

    for n, tour_id in ((1, TOUR_VEN), (2, TOUR_SJ)):
        for key, name, color in CREWS:
            db.execute(
                c,
                "INSERT INTO crew (id, tour_id, key, name_da, name_en, color) VALUES (%s, %s, %s, %s, %s, %s)",
                (crew_id(n, key), tour_id, key, name, name, color),
            )
    opti, feva, way = crew_id(1, "optimist"), crew_id(1, "feva"), crew_id(1, "wayfarer")

    # 1. One child (parent-anna, child-ida).
    _family(c, F_HOLM, "Familien Holm", opti)
    _guardian(c, G_ANNA, F_HOLM, U_ANNA, "Anna")
    _participant(c, P_ANNA, F_HOLM, "adult", "Anna", "gull", account="guardian", user_id=U_ANNA)
    _participant(
        c, P_IDA, F_HOLM, "sailor", "Ida", "seal", account="child", birth=(2015, 4), crew=opti, consent_by=G_ANNA
    )
    _participant(c, P_FAR, F_HOLM, "adult", "Far", "anchor")

    # 2. Two siblings in different crews (parent-bo, child-noah) + a guest sibling.
    _family(c, F_BERG, "Familien Berg", opti, anchors=((3, "Onsdag før aftensmaden"), (7, "Søndag efter frokost")))
    _guardian(c, G_BO, F_BERG, U_BO, "Bo")
    _participant(c, P_BO, F_BERG, "adult", "Bo", "whale", account="guardian", user_id=U_BO)
    _participant(
        c, P_NOAH, F_BERG, "sailor", "Noah", "opti-blue", account="child", birth=(2013, 9), crew=opti, consent_by=G_BO
    )
    _participant(
        c, P_FREJA, F_BERG, "sailor", "Freja", "star", account="child", birth=(2016, 2), crew=feva, consent_by=G_BO
    )
    _participant(c, P_ALMA, F_BERG, "guest", "Alma", "crab")

    # 3. The child trains solo (parent-solo, child-solo-ella).
    _family(c, F_LUND, "Familien Lund", way)
    _guardian(c, G_SOFIE, F_LUND, U_SOFIE, "Sofie")
    _participant(c, P_SOFIE, F_LUND, "adult", "Sofie", "lighthouse", account="guardian", user_id=U_SOFIE)
    _participant(
        c, P_ELLA, F_LUND, "sailor", "Ella", "sailboat", account="child", birth=(2014, 11), crew=way, consent_by=G_SOFIE
    )

    # 4. A youth 15+ in the family (youth-in-family).
    _family(c, F_DAHL, "Familien Dahl", way, locale="en")
    _guardian(c, G_KAREN, F_DAHL, U_KAREN, "Karen")
    _participant(c, P_KAREN, F_DAHL, "adult", "Karen", "gull", account="guardian", user_id=U_KAREN)
    _participant(
        c, P_MAGNUS, F_DAHL, "sailor", "Magnus", "whale", account="youth", user_id=U_MAGNUS, birth=(2010, 3), crew=way
    )

    # 5. A youth 15+ on their own (youth-alone): a household of one, no guardian.
    _family(c, F_SARA, "Sara", feva)
    _participant(
        c, P_SARA, F_SARA, "sailor", "Sara", "star", account="youth", user_id=U_SARA, birth=(2009, 8), crew=feva
    )

    # 6. A family on pause (parent-paused).
    _family(c, F_KRAG, "Familien Krag", feva, status="paused")
    _guardian(c, G_PETER, F_KRAG, U_PETER, "Peter")
    _participant(c, P_PETER, F_KRAG, "adult", "Peter", "anchor", account="guardian", user_id=U_PETER)
    _participant(
        c, P_LIVA, F_KRAG, "sailor", "Liva", "seal", account="child", birth=(2015, 6), crew=feva, consent_by=G_PETER
    )

    for fid in (F_HOLM, F_BERG, F_LUND, F_DAHL, F_SARA, F_KRAG):
        for tour_id in (TOUR_VEN, TOUR_SJ):
            db.execute(
                c,
                "INSERT INTO tour_enrollment (tour_id, family_id, enrolled_at) VALUES (%s, %s, %s)",
                (tour_id, fid, _at(date(2026, 12, 13), 20)),
            )

    # Paired devices (tokens unknown on purpose; dev login pairs a fresh one).
    _device(c, 1, P_IDA, "Idas iPad", G_ANNA, date(2026, 12, 14))
    _device(c, 2, P_NOAH, "Noahs telefon", G_BO, date(2026, 12, 14))
    _device(c, 3, P_ELLA, "Ellas tablet", G_SOFIE, date(2026, 12, 15))

    # Trainer and admin.
    for n in (1, 2):
        db.execute(
            c,
            "INSERT INTO trainer_crew (user_id, crew_id) VALUES (%s, %s), (%s, %s)",
            (U_TOM, crew_id(n, "optimist"), U_TOM, crew_id(n, "wayfarer")),
        )

    # Sessions in the first pilot week (16.-20.12): alive at FAKE_NOW=2026-12-18T17:00.
    d16, d17, d18 = date(2026, 12, 16), date(2026, 12, 17), date(2026, 12, 18)
    _session(c, 1, F_HOLM, d16, "A", [P_IDA, P_ANNA], P_ANNA, "sso", fun=3)
    _session(c, 2, F_BERG, d16, "B", [P_NOAH, P_FREJA, P_BO], P_BO, "sso", fun=2)
    _session(c, 3, F_BERG, d17, "micro", [P_NOAH], P_NOAH, "child_device", fun=3, hh=16)
    _session(c, 4, F_LUND, d17, "A", [P_ELLA], P_ELLA, "child_device", fun=3, hh=15)
    _session(c, 5, F_DAHL, d16, "A", [P_MAGNUS], P_MAGNUS, "sso")
    _session(c, 6, F_DAHL, d18, "long", [P_MAGNUS, P_KAREN], P_KAREN, "sso", long_base="A", fun=2, hh=7)

    for pid, key, seen in (
        (P_IDA, "first_session", False),
        (P_NOAH, "first_session", True),
        (P_FREJA, "first_session", True),
        (P_ELLA, "first_session", True),
        (P_MAGNUS, "first_session", True),
        (P_NOAH, "egen_kurs", False),
        (P_ELLA, "egen_kurs", True),
    ):
        db.execute(
            c,
            "INSERT INTO badge_award (participant_id, badge_key, awarded_at, seen_at) VALUES (%s, %s, %s, %s)",
            (pid, key, _at(d17, 12), _at(d17, 19) if seen else None),
        )

    week_texts = (
        (TOUR_VEN, 1, "Ugens knob: pælestik", "Knot of the week: bowline"),
        (TOUR_VEN, 2, "Juleleg: trillebør-stafet i stuen", "Christmas game: wheelbarrow relay in the living room"),
        (TOUR_VEN, 3, "Ugens knob: råbåndsknob", "Knot of the week: reef knot"),
        (TOUR_SJ, 1, "Ugens knob: ottetalsknob", "Knot of the week: figure-eight knot"),
    )
    for tour_id, seq, da, en in week_texts:
        db.execute(
            c,
            "INSERT INTO week_text (tour_id, week_seq, text_da, text_en) VALUES (%s, %s, %s, %s)",
            (tour_id, seq, da, en),
        )

    real = clock.wall_now()
    invitations = (
        ("nina@example.com", DEV_INVITE_TOKEN, None, None),
        ("ny.familie@example.com", auth.new_token(), None, None),
        ("anna@example.com", auth.new_token(), _at(date(2026, 12, 13), 20), U_ANNA),
    )
    for email, token, used_at, used_by in invitations:
        db.execute(
            c,
            "INSERT INTO invitation (email, token_hash, expires_at, used_at, used_by_user_id, created_by, tour_id, "
            " created_at, sent_at) VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)",
            (
                email,
                auth.hash_token(token),
                real + timedelta(days=30),
                used_at,
                used_by,
                U_ALICE,
                TOUR_VEN,
                _at(date(2026, 12, 13), 12),
                _at(date(2026, 12, 13), 12),
            ),
        )

    db.execute(
        c,
        "INSERT INTO feedback (tour_id, participant_id, kind, choice, week_seq, created_at) "
        "VALUES (%s, %s, 'weekly', 'no_time', 1, %s)",
        (TOUR_VEN, P_ANNA, _at(d18, 8)),
    )
    db.execute(
        c,
        "INSERT INTO feedback (tour_id, participant_id, kind, free_text, tech_context, created_at) "
        "VALUES (%s, %s, 'bug', %s, %s, %s)",
        (
            TOUR_VEN,
            P_BO,
            "Knappen hoppede lidt, da jeg gemte passet.",
            Jsonb({"app_version": "dev", "standalone": False, "last_screen": "/"}),
            _at(d17, 21),
        ),
    )
    db.execute(c, "INSERT INTO family_flag (family_id, flag) VALUES (%s, 'pwa_seen')", (F_BERG,))

    counts = {}
    for t in ("tour", "tour_week", "route_port", "crew", "family", "participant", "session_log", "invitation"):
        counts[t] = int(db.value(c, f"SELECT count(*) FROM {t}"))  # noqa: S608 - fixed table names
    return counts


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    settings = Settings.from_env()
    if settings.is_prod:
        print("refusing to seed: APP_ENV=prod", file=sys.stderr)
        return 2
    with db.connect(settings.database_url) as c:
        counts = seed(c)
        c.commit()
    print("seeded: " + ", ".join(f"{k}={v}" for k, v in counts.items()))
    for key in PERSONAS:
        print(f"  persona {key}")
    print(f"  invite token: /invite/{DEV_INVITE_TOKEN}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
