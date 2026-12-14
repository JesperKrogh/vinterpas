"""Surprise badges (rule S7). Owner: scoring. Criteria are never sent to the UI.

Badges are awarded right after a session is logged (``badges_for_session``) and at the week close
(``badges_for_week``, a safety net plus the badges that need a closed week). Awarding is one
idempotent insert, so running either twice never gives a badge twice, and a badge is never taken
back (not even when the session is undone): badges are a gift, not a ledger.

The criteria themselves are small pure functions (``*_rule``) so they can be unit-tested without a
database. Sailor badges go to sailors only (``participant.kind = 'sailor'``); family badges to the
family. Port badges are ``havn_<slug of the Danish port name>`` and go to the families that took part
in the stage (R4) in which the club boat reached the port.
"""

from __future__ import annotations

import re
import unicodedata
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from datetime import date
from typing import Any

from vinterpas import clock, db

# Badge keys of the starting set (S7). Tour badges are the tour key with "_" ("ven_rundt").
SAILOR_BADGES = (
    "first_session",
    "julefart",
    "nytaarsfart",
    "ven_rundt",
    "sjaelland_rundt",
    "pilot",
    "stormvejr",
    "lang_kurs",
    "langtur_3",
    "comeback",
    "med_far_mor",
    "solosejler",
    "egen_kurs",
)
FAMILY_BADGES = ("hele_besaetningen", "faelles_3")
PORT_PREFIX = "havn_"

LONG_SESSIONS_FOR_LANGTUR = 3
SOLO_WEEKS_FOR_SOLOSEJLER = 3
JOINT_WEEKS_FOR_FAELLES = 3


# ── Keys ─────────────────────────────────────────────────────────────────────


def tour_badge_key(tour_key: str) -> str:
    """S7 tour badge: 'ven-rundt' → 'ven_rundt'."""
    return tour_key.replace("-", "_")


_TRANSLIT = str.maketrans({"æ": "ae", "ø": "o", "å": "aa", "Æ": "ae", "Ø": "o", "Å": "aa"})


def port_badge_key(port_name_da: str) -> str:
    """S7 port badge key: 'Helsingør' → 'havn_helsingor', 'Bäckviken' → 'havn_backviken'."""
    s = port_name_da.translate(_TRANSLIT)
    s = unicodedata.normalize("NFKD", s).encode("ascii", "ignore").decode("ascii").lower()
    s = re.sub(r"[^a-z0-9]+", "_", s).strip("_")
    return PORT_PREFIX + s


# ── Pure rules ───────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class SessionFacts:
    """What the session-time rules need to know about one session and one sailor in it."""

    performed_on: date
    kind: str
    is_joint: bool
    logged_by_self: bool
    logged_via: str
    sailor_account_type: str
    has_adult: bool  # an adult participant took part
    whole_family: bool  # every active member of the family took part (and at least two)
    tour_key: str | None
    in_restart_week: bool  # the week is a restart week of the tour (Sjælland Rundt: winter holiday)
    long_in_tour: int  # long sessions by this sailor in the tour, this one included
    previous_week_empty: bool  # the previous measuring week of the tour had 0 sessions for the sailor
    had_session_before_previous_week: bool
    solo_weeks: int  # distinct measuring weeks (all tours) with a solo session, this one included
    family_joint_weeks_in_tour: int  # distinct weeks of this tour with a joint family session


def julefart_rule(day: date) -> bool:
    """S7 julefart: a session on 24-26 December."""
    return day.month == 12 and 24 <= day.day <= 26


def nytaarsfart_rule(day: date) -> bool:
    """S7 nytaarsfart: a session on 31 December or 1 January."""
    return (day.month == 12 and day.day == 31) or (day.month == 1 and day.day == 1)


def egen_kurs_rule(f: SessionFacts) -> bool:
    """S7 egen_kurs: the first session the sailor logged from their own device: a paired child
    device, or a youth 15+ logging in with their own account."""
    if not f.logged_by_self:
        return False
    return f.logged_via == "child_device" or (f.logged_via == "sso" and f.sailor_account_type == "youth")


def comeback_rule(f: SessionFacts) -> bool:
    """S7 comeback: a session after at least one measuring week with 0 sessions (and the sailor
    had trained before that, so a first session is not a comeback)."""
    return f.previous_week_empty and f.had_session_before_previous_week


def sailor_badges_for_session(f: SessionFacts) -> list[str]:
    """S7: every sailor badge one session may give (already earned ones are skipped on insert)."""
    keys = ["first_session"]
    if julefart_rule(f.performed_on):
        keys.append("julefart")
    if nytaarsfart_rule(f.performed_on):
        keys.append("nytaarsfart")
    if f.tour_key:
        keys.append(tour_badge_key(f.tour_key))
    if f.in_restart_week:
        keys.append("stormvejr")
    if f.kind == "long":
        keys.append("lang_kurs")
        if f.long_in_tour >= LONG_SESSIONS_FOR_LANGTUR:
            keys.append("langtur_3")
    if comeback_rule(f):
        keys.append("comeback")
    if f.is_joint and f.has_adult:
        keys.append("med_far_mor")
    if f.solo_weeks >= SOLO_WEEKS_FOR_SOLOSEJLER:
        keys.append("solosejler")
    if egen_kurs_rule(f):
        keys.append("egen_kurs")
    return keys


def family_badges_for_session(whole_family: bool, joint_weeks_in_tour: int) -> list[str]:
    """S7 family badges: hele_besaetningen (everyone in one session), faelles_3 (3 joint weeks)."""
    keys = []
    if whole_family:
        keys.append("hele_besaetningen")
    if joint_weeks_in_tour >= JOINT_WEEKS_FOR_FAELLES:
        keys.append("faelles_3")
    return keys


# ── DB ───────────────────────────────────────────────────────────────────────


def award(conn: Any, *, badge_key: str, participant_id: str | None = None, family_id: str | None = None) -> bool:
    """Give a badge once to a sailor or a family; returns True when it is new.

    ``awarded_at`` is domain time, so a tour played through with fake time shows sensible dates."""
    if (participant_id is None) == (family_id is None):
        raise ValueError("exactly one of participant_id / family_id")
    col = "participant_id" if participant_id else "family_id"
    n = db.execute(
        conn,
        f"INSERT INTO badge_award ({col}, badge_key, awarded_at) VALUES (%s, %s, %s) ON CONFLICT DO NOTHING",
        (participant_id or family_id, badge_key, clock.now()),
    )
    return n == 1


def _award_all(conn: Any, items: Iterable[tuple[str, str, str]]) -> list[dict[str, Any]]:
    """Award ``(scope, id, key)`` items; returns the new ones as ``{"key", "participant_id"|"family_id"}``."""
    new: list[dict[str, Any]] = []
    seen: set[tuple[str, str, str]] = set()
    for scope, oid, key in items:
        if (scope, oid, key) in seen:
            continue
        seen.add((scope, oid, key))
        if scope == "participant":
            if award(conn, badge_key=key, participant_id=oid):
                new.append({"key": key, "participant_id": oid})
        elif award(conn, badge_key=key, family_id=oid):
            new.append({"key": key, "family_id": oid})
    return new


_SAILOR_SESSIONS_SQL = """
SELECT s.id, s.performed_on, s.kind, s.is_joint, t.id AS tour_id, tw.seq
FROM session_participant sp
JOIN session_log s ON s.id = sp.session_id AND s.deleted_at IS NULL
LEFT JOIN tour t ON s.performed_on BETWEEN t.start_date AND t.end_date
LEFT JOIN tour_week tw ON tw.tour_id = t.id AND s.performed_on BETWEEN tw.first_day AND tw.last_day
WHERE sp.participant_id = %s
"""


def badges_for_session(conn: Any, session_id: str) -> list[dict[str, Any]]:
    """S7 right after a session is logged: evaluate the session-time badges for every sailor in it
    and for the family, award the new ones and return them (for the celebration)."""
    s = db.one(
        conn,
        "SELECT s.*, t.id AS tour_id, t.key AS tour_key, t.restart_week_seqs, tw.seq, tw.first_day AS week_first "
        "FROM session_log s "
        "LEFT JOIN tour t ON s.performed_on BETWEEN t.start_date AND t.end_date "
        "LEFT JOIN tour_week tw ON tw.tour_id = t.id AND s.performed_on BETWEEN tw.first_day AND tw.last_day "
        "WHERE s.id = %s AND s.deleted_at IS NULL",
        (session_id,),
    )
    if s is None or s["tour_id"] is None:
        return []  # ADR-021: a prøvepas before the first tour gives no badges
    people = db.all(
        conn,
        "SELECT p.id, p.kind, p.account_type FROM session_participant sp "
        "JOIN participant p ON p.id = sp.participant_id WHERE sp.session_id = %s",
        (session_id,),
    )
    ids = {str(p["id"]) for p in people}
    family_active = {
        str(r["id"])
        for r in db.all(
            conn,
            "SELECT id FROM participant WHERE family_id = %s AND status = 'active' AND shares_with_family",
            (s["family_id"],),
        )
    }
    whole_family = len(family_active) >= 2 and family_active <= ids
    has_adult = any(p["kind"] == "adult" for p in people)
    tour_id = s["tour_id"]
    seq = s["seq"]
    prev_week = None
    if tour_id is not None and seq is not None and seq > 1:
        prev_week = db.one(conn, "SELECT * FROM tour_week WHERE tour_id = %s AND seq = %s", (tour_id, seq - 1))

    items: list[tuple[str, str, str]] = []
    for p in people:
        if p["kind"] != "sailor":
            continue
        pid = str(p["id"])
        hist = db.all(conn, _SAILOR_SESSIONS_SQL, (pid,))
        long_in_tour = sum(1 for h in hist if h["kind"] == "long" and tour_id and h["tour_id"] == tour_id)
        solo_weeks = len({(h["tour_id"], h["seq"]) for h in hist if not h["is_joint"] and h["seq"] is not None})
        prev_empty = False
        before_prev = False
        if prev_week is not None:
            prev_empty = not any(prev_week["first_day"] <= h["performed_on"] <= prev_week["last_day"] for h in hist)
            before_prev = any(
                h["performed_on"] < prev_week["first_day"] and h["tour_id"] is not None for h in hist
            )
        facts = SessionFacts(
            performed_on=s["performed_on"],
            kind=s["kind"],
            is_joint=s["is_joint"],
            logged_by_self=str(s["logged_by_participant"]) == pid,
            logged_via=s["logged_via"],
            sailor_account_type=p["account_type"],
            has_adult=has_adult,
            whole_family=whole_family,
            tour_key=s["tour_key"],
            in_restart_week=seq is not None and seq in (s["restart_week_seqs"] or []),
            long_in_tour=long_in_tour,
            previous_week_empty=prev_empty,
            had_session_before_previous_week=before_prev,
            solo_weeks=solo_weeks,
            family_joint_weeks_in_tour=0,
        )
        items += [("participant", pid, k) for k in sailor_badges_for_session(facts)]

    joint_weeks = 0
    if tour_id is not None:
        joint_weeks = int(
            db.value(
                conn,
                "SELECT count(DISTINCT tw.seq) FROM session_log s JOIN tour_week tw ON tw.tour_id = %s "
                " AND s.performed_on BETWEEN tw.first_day AND tw.last_day "
                "WHERE s.family_id = %s AND s.deleted_at IS NULL AND s.is_joint",
                (tour_id, s["family_id"]),
            )
            or 0
        )
    items += [("family", str(s["family_id"]), k) for k in family_badges_for_session(whole_family, joint_weeks)]
    return _award_all(conn, items)


def badges_for_week(conn: Any, tour_id: str, week_seq: int) -> list[dict[str, Any]]:
    """S7 at the week close: the badges that need a closed week, and a safety net for the rest.

    * ``solosejler``: 3 measuring weeks (across tours) with at least one solo session.
    * ``faelles_3``: 3 joint weeks in this tour (from ``family_week``, written just before).
    * ``pilot``: the family was in a pilot tour and gave feedback (a weekly/bug/final answer or a
      fun score after a session); given to each sailor of the family who trained in that tour.
    * the tour badge (``ven_rundt`` …): normally given when the session is logged; repeated here so
      a session whose badge step failed (or seed data) still earns it before the tour is over.
    Port badges are awarded by ``port_badges`` from the chart."""
    items: list[tuple[str, str, str]] = []
    tour = db.one(conn, "SELECT * FROM tour WHERE id = %s", (tour_id,))
    if tour:
        for r in db.all(
            conn,
            "SELECT DISTINCT sp.participant_id FROM session_log s "
            "JOIN session_participant sp ON sp.session_id = s.id "
            "JOIN participant p ON p.id = sp.participant_id AND p.kind = 'sailor' "
            "JOIN tour_week cur ON cur.tour_id = %s AND cur.seq = %s "
            "WHERE s.deleted_at IS NULL AND s.performed_on BETWEEN %s AND cur.last_day",
            (tour_id, week_seq, tour["start_date"]),
        ):
            items.append(("participant", str(r["participant_id"]), tour_badge_key(tour["key"])))
    for r in db.all(
        conn,
        "SELECT sp.participant_id, count(DISTINCT (tw.tour_id, tw.seq)) AS n "
        "FROM session_participant sp JOIN participant p ON p.id = sp.participant_id AND p.kind = 'sailor' "
        "JOIN session_log s ON s.id = sp.session_id AND s.deleted_at IS NULL AND NOT s.is_joint "
        "JOIN tour_week tw ON s.performed_on BETWEEN tw.first_day AND tw.last_day "
        "JOIN tour_week cur ON cur.tour_id = %s AND cur.seq = %s AND s.performed_on <= cur.last_day "
        "GROUP BY sp.participant_id",
        (tour_id, week_seq),
    ):
        if r["n"] >= SOLO_WEEKS_FOR_SOLOSEJLER:
            items.append(("participant", str(r["participant_id"]), "solosejler"))
    for r in db.all(
        conn,
        "SELECT family_id, count(*) AS n FROM family_week WHERE tour_id = %s AND week_seq <= %s AND joint_week "
        "GROUP BY family_id",
        (tour_id, week_seq),
    ):
        if r["n"] >= JOINT_WEEKS_FOR_FAELLES:
            items.append(("family", str(r["family_id"]), "faelles_3"))
    if tour and tour["is_pilot"]:
        for r in db.all(
            conn,
            "SELECT DISTINCT sp.participant_id FROM session_log s "
            "JOIN session_participant sp ON sp.session_id = s.id "
            "JOIN participant p ON p.id = sp.participant_id AND p.kind = 'sailor' "
            "WHERE s.deleted_at IS NULL AND s.performed_on BETWEEN %(start)s AND %(end)s "
            " AND s.family_id IN ("
            "  SELECT p2.family_id FROM feedback f JOIN participant p2 ON p2.id = f.participant_id "
            "  WHERE f.tour_id = %(tour)s "
            "  UNION SELECT s2.family_id FROM session_log s2 WHERE s2.fun IS NOT NULL AND s2.deleted_at IS NULL "
            "  AND s2.performed_on BETWEEN %(start)s AND %(end)s)",
            {"tour": tour_id, "start": tour["start_date"], "end": tour["end_date"]},
        ):
            items.append(("participant", str(r["participant_id"]), "pilot"))
    return _award_all(conn, items)


def port_badges(
    conn: Any, tour: dict[str, Any], totals: Sequence[tuple[int, Any]], restart_week_seqs: Sequence[int]
) -> list[dict[str, Any]]:
    """S7 port badges: when the club boat reaches a port (``totals`` = ``[(seq, nm_total)]``), every
    family that logged a session in that stage (R4), up to and including the week the port was
    reached, gets ``havn_<port>``. Families that join the stage later get it at the next port."""
    from vinterpas import scoring  # local import: scoring is pure, badges is DB; keep the edge one-way

    ports = db.all(conn, "SELECT * FROM route_port WHERE tour_id = %s ORDER BY seq", (tour["id"],))
    weeks = {r["seq"]: r for r in db.all(conn, "SELECT * FROM tour_week WHERE tour_id = %s", (tour["id"],))}
    items: list[tuple[str, str, str]] = []
    for port in ports:
        if port["cumulative_nm"] <= 0:
            continue
        seq = scoring.first_week_reaching(totals, port["cumulative_nm"])
        if seq is None or seq not in weeks:
            continue
        stage = scoring.stage_of(restart_week_seqs, seq)
        stage_weeks = [s for s in scoring.stage_seqs(restart_week_seqs, len(weeks), stage) if s <= seq]
        first, last = weeks[min(stage_weeks)]["first_day"], weeks[seq]["last_day"]
        key = port_badge_key(port["name_da"])
        for r in db.all(
            conn,
            "SELECT DISTINCT s.family_id FROM session_log s "
            "JOIN session_participant sp ON sp.session_id = s.id "
            "JOIN participant p ON p.id = sp.participant_id AND p.kind = 'sailor' "
            "WHERE s.deleted_at IS NULL AND s.performed_on BETWEEN %s AND %s",
            (first, last),
        ):
            items.append(("family", str(r["family_id"]), key))
    return _award_all(conn, items)


def catalogue(conn: Any) -> set[str]:
    """Every badge key that exists (for ``locked_count``): the starting set, one tour badge per tour
    and one port badge per port name."""
    keys = set(SAILOR_BADGES) | set(FAMILY_BADGES)
    keys |= {tour_badge_key(r["key"]) for r in db.all(conn, "SELECT key FROM tour")}
    keys |= {
        port_badge_key(r["name_da"])
        for r in db.all(conn, "SELECT DISTINCT name_da FROM route_port WHERE cumulative_nm > 0")
    }
    return keys
