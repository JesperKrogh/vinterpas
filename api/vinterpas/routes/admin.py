"""Admin: tours, weeks, ports, crews, week texts, invitations, pilot status, feedback CSV, clock, jobs.

Owner: admin-api. Every route needs the ``admin`` role seen in a main-site login less than one hour
old (``auth.require_admin``); guardians, trainers and children get 403.

Admins may see family display names (crew assignment) and invitation e-mail addresses (they imported
them). The pilot status and the feedback export are aggregated or pseudonymous: no per-family scores,
no names (spec 1b.7, 11).
"""

from __future__ import annotations

import csv
import io
import json
import logging
import re
from datetime import date, timedelta
from typing import Any

import psycopg.errors as pgerr
from flask import Blueprint, Response, current_app, jsonify, request
from psycopg.types.json import Jsonb

from vinterpas import auth, clock, db, jobs, mailer, reminders, tours
from vinterpas.errors import ApiError
from vinterpas.routes import _util as u

log = logging.getLogger("vinterpas.admin")

bp = Blueprint("admin", __name__)

JOKER_POLICIES = ("per_tour", "per_month")
KEY_RE = re.compile(r"^[a-z0-9][a-z0-9-]{1,39}$")
COLOR_RE = re.compile(r"^#[0-9a-fA-F]{6}$")
INVITE_TTL = timedelta(days=14)  # the invitation mail promises 14 days
MAX_IMPORT_ROWS = 1000
WEEK_TEXT_MAX = 200
LATEST_FEEDBACK = 20
LATEST_BUGS = 10

_EMAIL_HEADERS = {"email", "e-mail", "mail", "e-mailadresse", "emailadresse"}


# ── Small validators ─────────────────────────────────────────────────────────


def _clock_allowed() -> bool:
    """Fake time only exists in local and test (ADR-007); in production every clock write is refused."""
    return bool(current_app.config["SETTINGS"].fake_time_allowed)


def _date(value: Any, code: str = "invalid_date") -> date:
    if not isinstance(value, str):
        raise ApiError(400, code)
    try:
        return date.fromisoformat(value)
    except ValueError:
        raise ApiError(400, code) from None


def _int(value: Any, lo: int, hi: int, code: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or not lo <= value <= hi:
        raise ApiError(400, code)
    return value


def _number(value: Any, lo: float, hi: float, code: str) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float)) or not lo <= value <= hi:
        raise ApiError(400, code)
    return float(value)


def _name(value: Any, code: str = "invalid_name") -> str:
    return u.clean_text(value, lo=1, hi=80, code=code)


def _tour_json(row: dict[str, Any]) -> dict[str, Any]:
    keys = (
        "id key name_da name_en start_date end_date is_pilot invite_only features crew_competition_from_week "
        "restart_week_seqs joker_policy participation_target route_total_nm min_crew_sailors backfill_until"
    ).split()
    out = {k: row[k] for k in keys}
    out["id"] = str(row["id"])
    return out


def _tour_row(c: Any, tid: str, *, lock: bool = False) -> dict[str, Any]:
    row = db.one(c, "SELECT * FROM tour WHERE id = %s" + (" FOR UPDATE" if lock else ""), (u.path_uuid(tid),))
    if row is None:
        raise ApiError(404, "not_found")
    return row


def _closed_weeks(c: Any, tid: str) -> bool:
    """True once any week of the tour has been closed: its dates must not move under the scores."""
    return bool(db.value(c, "SELECT 1 FROM sailor_week WHERE tour_id = %s LIMIT 1", (tid,)))


def _tour_fields(body: dict[str, Any], *, partial: bool) -> dict[str, Any]:
    """Validated tour columns from a request body (only the keys present when ``partial``)."""
    out: dict[str, Any] = {}

    def has(k: str) -> bool:
        return k in body or not partial

    if not partial:
        key = body.get("key")
        if not isinstance(key, str) or not KEY_RE.match(key):
            raise ApiError(400, "invalid_key")
        out["key"] = key
    if has("name_da"):
        out["name_da"] = _name(body.get("name_da"))
    if has("name_en"):
        out["name_en"] = _name(body.get("name_en"))
    if has("start_date"):
        out["start_date"] = _date(body.get("start_date"))
    if has("end_date"):
        out["end_date"] = _date(body.get("end_date"))
    if has("joker_policy"):
        if body.get("joker_policy") not in JOKER_POLICIES:
            raise ApiError(400, "invalid_tour")
        out["joker_policy"] = body["joker_policy"]
    if has("route_total_nm"):
        out["route_total_nm"] = _number(body.get("route_total_nm"), 0.1, 9999.9, "invalid_tour")
    for flag in ("is_pilot", "invite_only"):
        if flag in body:
            if not isinstance(body[flag], bool):
                raise ApiError(400, "invalid_tour")
            out[flag] = body[flag]
    if "features" in body:
        feats = body["features"]
        if not isinstance(feats, dict) or not all(
            isinstance(k, str) and isinstance(v, bool) and 1 <= len(k) <= 40 for k, v in feats.items()
        ):
            raise ApiError(400, "invalid_tour")
        out["features"] = Jsonb(feats)
    if "crew_competition_from_week" in body:
        v = body["crew_competition_from_week"]
        out["crew_competition_from_week"] = None if v is None else _int(v, 1, 60, "invalid_tour")
    if "restart_week_seqs" in body:
        seqs = body["restart_week_seqs"]
        if not isinstance(seqs, list):
            raise ApiError(400, "invalid_tour")
        out["restart_week_seqs"] = sorted({_int(s, 1, 60, "invalid_tour") for s in seqs})
    if "participation_target" in body:
        out["participation_target"] = _number(body["participation_target"], 0.01, 1.0, "invalid_tour")
    if "min_crew_sailors" in body:
        out["min_crew_sailors"] = _int(body["min_crew_sailors"], 1, 100, "invalid_tour")
    if "backfill_until" in body:
        v = body["backfill_until"]
        out["backfill_until"] = None if v is None else _date(v)
    return out


def _check_tour_dates(fields: dict[str, Any], current: dict[str, Any] | None = None) -> None:
    start = fields.get("start_date", current and current["start_date"])
    end = fields.get("end_date", current and current["end_date"])
    if start is None or end is None or end < start:
        raise ApiError(400, "invalid_dates")


def _check_week_refs(c: Any, tid: str) -> None:
    """Restart and crew-contest weeks must point at weeks that exist."""
    last = db.value(c, "SELECT max(seq) FROM tour_week WHERE tour_id = %s", (tid,)) or 0
    row = db.one(c, "SELECT crew_competition_from_week AS cw, restart_week_seqs AS rs FROM tour WHERE id = %s", (tid,))
    refs = list(row["rs"] or []) + ([row["cw"]] if row["cw"] else [])
    if any(r > last for r in refs):
        raise ApiError(400, "invalid_tour")


def _audit(c: Any, action: str, target: str | None = None) -> None:
    u.audit(c, action, target)


# ── Tours and weeks ──────────────────────────────────────────────────────────


@bp.get("/api/admin/tours")
@auth.require_admin
def list_tours():
    """All tours, oldest first, with how many weeks, ports, crews and enrolled families each has."""
    with db.conn() as c:
        rows = db.all(
            c,
            "SELECT t.*, "
            " (SELECT count(*) FROM tour_week w WHERE w.tour_id = t.id) AS week_count, "
            " (SELECT count(*) FROM route_port p WHERE p.tour_id = t.id) AS port_count, "
            " (SELECT count(*) FROM crew x WHERE x.tour_id = t.id) AS crew_count, "
            " (SELECT count(*) FROM tour_enrollment e WHERE e.tour_id = t.id) AS enrollment_count, "
            " EXISTS (SELECT 1 FROM sailor_week s WHERE s.tour_id = t.id) AS has_closed_weeks "
            "FROM tour t ORDER BY t.start_date",
        )
    return jsonify(
        {
            "tours": [
                {
                    **_tour_json(r),
                    "week_count": r["week_count"],
                    "port_count": r["port_count"],
                    "crew_count": r["crew_count"],
                    "enrollment_count": r["enrollment_count"],
                    "has_closed_weeks": r["has_closed_weeks"],
                }
                for r in rows
            ]
        }
    )


@bp.post("/api/admin/tours")
@auth.require_admin
def create_tour():
    """Create a tour; its measuring weeks (rule T2) are generated in the same transaction."""
    body = u.json_body()
    f = _tour_fields(body, partial=False)
    _check_tour_dates(f)
    for required in ("joker_policy", "route_total_nm"):
        if required not in f:
            raise ApiError(400, "invalid_tour")
    try:
        with db.conn() as c:
            tid = tours.create_tour(
                c,
                key=f["key"],
                name_da=f["name_da"],
                name_en=f["name_en"],
                start_date=f["start_date"],
                end_date=f["end_date"],
                joker_policy=f["joker_policy"],
                route_total_nm=f["route_total_nm"],
                is_pilot=f.get("is_pilot", False),
                invite_only=f.get("invite_only", False),
                features=body.get("features") or {},
                crew_competition_from_week=f.get("crew_competition_from_week"),
                restart_week_seqs=f.get("restart_week_seqs", ()),
                participation_target=f.get("participation_target", 0.60),
                min_crew_sailors=f.get("min_crew_sailors", 5),
                backfill_until=f.get("backfill_until"),
            )
            _check_week_refs(c, tid)
            _audit(c, "admin.tour.create", tid)
            row = _tour_row(c, tid)
            weeks = tours.tour_weeks(c, tid)
    except pgerr.ExclusionViolation:
        raise ApiError(409, "tour_overlap") from None
    except pgerr.UniqueViolation:
        raise ApiError(409, "tour_key_taken") from None
    return jsonify({"tour": _tour_json(row), "weeks": weeks}), 201


@bp.get("/api/admin/tours/<tid>")
@auth.require_admin
def get_tour(tid: str):
    """One tour with its weeks, ports, crews (with counts) and week texts."""
    with db.conn() as c:
        row = _tour_row(c, tid)
        tid = str(row["id"])
        out = {
            "tour": _tour_json(row),
            "weeks": tours.tour_weeks(c, tid),
            "ports": _ports(c, tid),
            "crews": _crews(c, tid),
            "week_texts": db.all(
                c, "SELECT week_seq, text_da, text_en FROM week_text WHERE tour_id = %s ORDER BY week_seq", (tid,)
            ),
            "has_closed_weeks": _closed_weeks(c, tid),
        }
    return jsonify(out)


@bp.patch("/api/admin/tours/<tid>")
@auth.require_admin
def update_tour(tid: str):
    """Edit a tour. The key never changes. Moving the dates regenerates the weeks, but only while no
    week has been closed (closed weeks hold scores that belong to the old week boundaries)."""
    f = _tour_fields(u.json_body(), partial=True)
    try:
        with db.conn() as c:
            row = _tour_row(c, tid, lock=True)
            tid = str(row["id"])
            _check_tour_dates(f, row)
            dates_changed = any(f.get(k, row[k]) != row[k] for k in ("start_date", "end_date"))
            if dates_changed and _closed_weeks(c, tid):
                raise ApiError(409, "weeks_closed")
            if f:
                cols = ", ".join(f"{k} = %s" for k in f)  # keys come from _tour_fields, never the request
                db.execute(c, f"UPDATE tour SET {cols} WHERE id = %s", (*f.values(), tid))  # noqa: S608
            if dates_changed:
                new = db.one(c, "SELECT start_date, end_date FROM tour WHERE id = %s", (tid,))
                tours.write_tour_weeks(c, tid, new["start_date"], new["end_date"])
                db.execute(
                    c,
                    "DELETE FROM week_text WHERE tour_id = %s AND week_seq > "
                    "(SELECT COALESCE(max(seq), 0) FROM tour_week WHERE tour_id = %s)",
                    (tid, tid),
                )
            _check_week_refs(c, tid)
            _audit(c, "admin.tour.update", tid)
            out = _tour_json(_tour_row(c, tid))
    except pgerr.ExclusionViolation:
        raise ApiError(409, "tour_overlap") from None
    return jsonify({"tour": out, "weeks_regenerated": dates_changed})


@bp.post("/api/admin/tours/<tid>/weeks/regenerate")
@auth.require_admin
def regenerate_weeks(tid: str):
    """Rebuild ``tour_week`` from the tour's dates (rule T2). Refused once a week has been closed."""
    with db.conn() as c:
        row = _tour_row(c, tid, lock=True)
        tid = str(row["id"])
        if _closed_weeks(c, tid):
            raise ApiError(409, "weeks_closed")
        tours.write_tour_weeks(c, tid, row["start_date"], row["end_date"])
        _check_week_refs(c, tid)
        _audit(c, "admin.tour.regenerate_weeks", tid)
        weeks = tours.tour_weeks(c, tid)
    return jsonify({"weeks": weeks})


# ── Week texts ───────────────────────────────────────────────────────────────


@bp.get("/api/admin/tours/<tid>/week-texts")
@auth.require_admin
def list_week_texts(tid: str):
    """The "knot of the week" texts, one per measuring week (blank when none was written)."""
    with db.conn() as c:
        tid = str(_tour_row(c, tid)["id"])
        weeks = tours.tour_weeks(c, tid)
        texts = {
            r["week_seq"]: r
            for r in db.all(c, "SELECT week_seq, text_da, text_en FROM week_text WHERE tour_id = %s", (tid,))
        }
    return jsonify(
        {
            "week_texts": [
                {
                    "week_seq": w["seq"],
                    "label_da": w["label_da"],
                    "label_en": w["label_en"],
                    "text_da": texts[w["seq"]]["text_da"] if w["seq"] in texts else "",
                    "text_en": texts[w["seq"]]["text_en"] if w["seq"] in texts else "",
                }
                for w in weeks
            ]
        }
    )


@bp.put("/api/admin/tours/<tid>/week-texts/<int:seq>")
@auth.require_admin
def put_week_text(tid: str, seq: int):
    """Set the text of one week (both languages). Two empty texts remove it."""
    body = u.json_body()
    text_da = u.clean_text(body.get("text_da", ""), lo=0, hi=WEEK_TEXT_MAX, code="invalid_week_text")
    text_en = u.clean_text(body.get("text_en", ""), lo=0, hi=WEEK_TEXT_MAX, code="invalid_week_text")
    if bool(text_da) != bool(text_en):
        raise ApiError(400, "invalid_week_text")  # a text in one language only would show a blank in the other
    with db.conn() as c:
        tid = str(_tour_row(c, tid)["id"])
        if tours.tour_weeks(c, tid) and not db.value(
            c, "SELECT 1 FROM tour_week WHERE tour_id = %s AND seq = %s", (tid, seq)
        ):
            raise ApiError(404, "not_found")
        if not text_da:
            db.execute(c, "DELETE FROM week_text WHERE tour_id = %s AND week_seq = %s", (tid, seq))
        else:
            db.execute(
                c,
                "INSERT INTO week_text (tour_id, week_seq, text_da, text_en) VALUES (%s, %s, %s, %s) "
                "ON CONFLICT (tour_id, week_seq) DO UPDATE SET text_da = EXCLUDED.text_da, text_en = EXCLUDED.text_en",
                (tid, seq, text_da, text_en),
            )
    return jsonify({"week_seq": seq, "text_da": text_da, "text_en": text_en})


# ── Ports ────────────────────────────────────────────────────────────────────


def _ports(c: Any, tid: str) -> list[dict[str, Any]]:
    rows = db.all(
        c,
        "SELECT id, seq, name_da, name_en, cumulative_nm, x, y FROM route_port WHERE tour_id = %s ORDER BY seq",
        (tid,),
    )
    for r in rows:
        r["id"] = str(r["id"])
    return rows


def _port_fields(body: dict[str, Any], route_total: float, *, partial: bool) -> dict[str, Any]:
    out: dict[str, Any] = {}
    spec = {
        "seq": lambda v: _int(v, 1, 99, "invalid_port"),
        "name_da": lambda v: _name(v, "invalid_port"),
        "name_en": lambda v: _name(v, "invalid_port"),
        "cumulative_nm": lambda v: _number(v, 0, route_total, "invalid_port"),
        "x": lambda v: _number(v, 0, 1000, "invalid_port"),  # the chart is a viewBox of 1000 x 700
        "y": lambda v: _number(v, 0, 700, "invalid_port"),
    }
    for k, check in spec.items():
        if k in body:
            out[k] = check(body[k])
        elif not partial:
            raise ApiError(400, "invalid_port")
    return out


@bp.get("/api/admin/tours/<tid>/ports")
@auth.require_admin
def list_ports(tid: str):
    with db.conn() as c:
        tid = str(_tour_row(c, tid)["id"])
        return jsonify({"ports": _ports(c, tid)})


@bp.post("/api/admin/tours/<tid>/ports")
@auth.require_admin
def create_port(tid: str):
    body = u.json_body()
    try:
        with db.conn() as c:
            row = _tour_row(c, tid)
            tid = str(row["id"])
            f = _port_fields(body, float(row["route_total_nm"]), partial=False)
            port = db.one(
                c,
                "INSERT INTO route_port (tour_id, seq, name_da, name_en, cumulative_nm, x, y) "
                "VALUES (%s, %s, %s, %s, %s, %s, %s) RETURNING id",
                (tid, f["seq"], f["name_da"], f["name_en"], f["cumulative_nm"], f["x"], f["y"]),
            )
            ports = _ports(c, tid)
    except pgerr.UniqueViolation:
        raise ApiError(409, "port_seq_taken") from None
    return jsonify({"port": next(p for p in ports if p["id"] == str(port["id"])), "ports": ports}), 201


@bp.patch("/api/admin/tours/<tid>/ports/<pid>")
@auth.require_admin
def update_port(tid: str, pid: str):
    body = u.json_body()
    try:
        with db.conn() as c:
            row = _tour_row(c, tid)
            tid = str(row["id"])
            f = _port_fields(body, float(row["route_total_nm"]), partial=True)
            pid = u.path_uuid(pid)
            if not db.value(c, "SELECT 1 FROM route_port WHERE id = %s AND tour_id = %s", (pid, tid)):
                raise ApiError(404, "not_found")
            if f:
                cols = ", ".join(f"{k} = %s" for k in f)  # keys from _port_fields only
                db.execute(c, f"UPDATE route_port SET {cols} WHERE id = %s", (*f.values(), pid))  # noqa: S608
            ports = _ports(c, tid)
    except pgerr.UniqueViolation:
        raise ApiError(409, "port_seq_taken") from None
    return jsonify({"port": next(p for p in ports if p["id"] == pid), "ports": ports})


@bp.delete("/api/admin/tours/<tid>/ports/<pid>")
@auth.require_admin
def delete_port(tid: str, pid: str):
    with db.conn() as c:
        tid = str(_tour_row(c, tid)["id"])
        n = db.execute(c, "DELETE FROM route_port WHERE id = %s AND tour_id = %s", (u.path_uuid(pid), tid))
        if not n:
            raise ApiError(404, "not_found")
        ports = _ports(c, tid)
    return jsonify({"ports": ports})


# ── Crews ────────────────────────────────────────────────────────────────────


def _crews(c: Any, tid: str) -> list[dict[str, Any]]:
    """Crews with how many families and sailors each has (counts only, no names)."""
    rows = db.all(
        c,
        "SELECT cr.id, cr.key, cr.name_da, cr.name_en, cr.color, "
        " (SELECT count(*) FROM family f JOIN tour_enrollment e ON e.family_id = f.id AND e.tour_id = cr.tour_id "
        "   WHERE f.crew_id = cr.id) AS family_count, "
        " (SELECT count(*) FROM participant p JOIN family f ON f.id = p.family_id "
        "   JOIN tour_enrollment e ON e.family_id = f.id AND e.tour_id = cr.tour_id "
        "   WHERE p.kind = 'sailor' AND p.status <> 'left' AND COALESCE(p.crew_id, f.crew_id) = cr.id) "
        "   AS sailor_count "
        "FROM crew cr WHERE cr.tour_id = %s ORDER BY cr.key",
        (tid,),
    )
    for r in rows:
        r["id"] = str(r["id"])
    return rows


def _crew_fields(body: dict[str, Any], *, partial: bool) -> dict[str, Any]:
    out: dict[str, Any] = {}
    if "key" in body or not partial:
        key = body.get("key")
        if not isinstance(key, str) or not KEY_RE.match(key):
            raise ApiError(400, "invalid_crew")
        out["key"] = key
    for k in ("name_da", "name_en"):
        if k in body or not partial:
            out[k] = _name(body.get(k), "invalid_crew")
    if "color" in body or not partial:
        color = body.get("color")
        if not isinstance(color, str) or not COLOR_RE.match(color):
            raise ApiError(400, "invalid_crew")
        out["color"] = color.lower()
    return out


@bp.get("/api/admin/tours/<tid>/crews")
@auth.require_admin
def list_crews(tid: str):
    """Crews of a tour with counts. ``?members=1`` adds the enrolled families (admin only) so a
    family or a sibling can be moved by hand."""
    with db.conn() as c:
        tid = str(_tour_row(c, tid)["id"])
        out: dict[str, Any] = {"crews": _crews(c, tid)}
        if request.args.get("members") == "1":
            out["families"] = _family_members(c, tid)
    return jsonify(out)


def _family_members(c: Any, tid: str) -> list[dict[str, Any]]:
    fams = db.all(
        c,
        "SELECT f.id, f.display_name, f.crew_id FROM family f JOIN tour_enrollment e "
        " ON e.family_id = f.id AND e.tour_id = %s ORDER BY lower(f.display_name), f.id",
        (tid,),
    )
    sailors = db.all(
        c,
        "SELECT p.id, p.family_id, p.nickname, p.crew_id FROM participant p JOIN tour_enrollment e "
        " ON e.family_id = p.family_id AND e.tour_id = %s "
        "WHERE p.kind = 'sailor' AND p.status <> 'left' ORDER BY p.created_at, p.id",
        (tid,),
    )
    by_family: dict[str, list[dict[str, Any]]] = {}
    for s in sailors:
        by_family.setdefault(str(s["family_id"]), []).append(
            {"id": str(s["id"]), "nickname": s["nickname"], "crew_id": str(s["crew_id"]) if s["crew_id"] else None}
        )
    return [
        {
            "id": str(f["id"]),
            "display_name": f["display_name"],
            "crew_id": str(f["crew_id"]) if f["crew_id"] else None,
            "sailors": by_family.get(str(f["id"]), []),
        }
        for f in fams
    ]


@bp.post("/api/admin/tours/<tid>/crews")
@auth.require_admin
def create_crew(tid: str):
    f = _crew_fields(u.json_body(), partial=False)
    try:
        with db.conn() as c:
            tid = str(_tour_row(c, tid)["id"])
            db.execute(
                c,
                "INSERT INTO crew (tour_id, key, name_da, name_en, color) VALUES (%s, %s, %s, %s, %s)",
                (tid, f["key"], f["name_da"], f["name_en"], f["color"]),
            )
            crews = _crews(c, tid)
    except pgerr.UniqueViolation:
        raise ApiError(409, "crew_key_taken") from None
    return jsonify({"crews": crews}), 201


@bp.patch("/api/admin/tours/<tid>/crews/<cid>")
@auth.require_admin
def update_crew(tid: str, cid: str):
    f = _crew_fields(u.json_body(), partial=True)
    try:
        with db.conn() as c:
            tid = str(_tour_row(c, tid)["id"])
            cid = u.path_uuid(cid)
            if not db.value(c, "SELECT 1 FROM crew WHERE id = %s AND tour_id = %s", (cid, tid)):
                raise ApiError(404, "not_found")
            if f:
                cols = ", ".join(f"{k} = %s" for k in f)  # keys from _crew_fields only
                db.execute(c, f"UPDATE crew SET {cols} WHERE id = %s", (*f.values(), cid))  # noqa: S608
            crews = _crews(c, tid)
    except pgerr.UniqueViolation:
        raise ApiError(409, "crew_key_taken") from None
    return jsonify({"crews": crews})


@bp.delete("/api/admin/tours/<tid>/crews/<cid>")
@auth.require_admin
def delete_crew(tid: str, cid: str):
    """Remove a crew; families and sailors in it become unassigned (``ON DELETE SET NULL``)."""
    with db.conn() as c:
        tid = str(_tour_row(c, tid)["id"])
        if not db.execute(c, "DELETE FROM crew WHERE id = %s AND tour_id = %s", (u.path_uuid(cid), tid)):
            raise ApiError(404, "not_found")
        crews = _crews(c, tid)
    return jsonify({"crews": crews})


@bp.post("/api/admin/tours/<tid>/crews/assign")
@auth.require_admin
def assign_crews(tid: str):
    """Spread the enrolled families over the crews so the crews get (nearly) the same number of sailors.

    By default only families without a crew are placed, around the ones already placed. With
    ``{"reassign": true}`` everybody is placed again from scratch (sibling splits are reset). Large
    families go first, each to the crew with the fewest sailors, which keeps the sizes within one
    family of each other."""
    reassign = u.json_body().get("reassign") is True
    with db.conn() as c:
        tid = str(_tour_row(c, tid, lock=True)["id"])
        crews = db.all(c, "SELECT id, key FROM crew WHERE tour_id = %s ORDER BY key", (tid,))
        if not crews:
            raise ApiError(409, "no_crews")
        crew_ids = {str(x["id"]) for x in crews}
        fams = db.all(
            c,
            "SELECT f.id, f.crew_id, "
            " (SELECT count(*) FROM participant p WHERE p.family_id = f.id AND p.kind = 'sailor' "
            "   AND p.status <> 'left') AS sailors "
            "FROM family f JOIN tour_enrollment e ON e.family_id = f.id AND e.tour_id = %s "
            "WHERE f.status <> 'left' ORDER BY f.id",
            (tid,),
        )
        sailors_in = {cid: 0 for cid in crew_ids}
        families_in = {cid: 0 for cid in crew_ids}
        if reassign:
            todo = fams
        else:
            todo = [f for f in fams if not f["crew_id"] or str(f["crew_id"]) not in crew_ids]
            todo_ids = {str(f["id"]) for f in todo}
            for f in fams:
                if str(f["id"]) not in todo_ids:
                    families_in[str(f["crew_id"])] += 1
                    sailors_in[str(f["crew_id"])] += f["sailors"]
        order = sorted(todo, key=lambda f: (-f["sailors"], str(f["id"])))
        key_of = {str(x["id"]): x["key"] for x in crews}
        for f in order:
            target = min(crew_ids, key=lambda cid: (sailors_in[cid], families_in[cid], key_of[cid]))
            sailors_in[target] += f["sailors"]
            families_in[target] += 1
            db.execute(c, "UPDATE family SET crew_id = %s WHERE id = %s", (target, f["id"]))
            if reassign:
                db.execute(
                    c, "UPDATE participant SET crew_id = NULL WHERE family_id = %s AND kind = 'sailor'", (f["id"],)
                )
        _audit(c, "admin.crews.assign", tid)
        out = _crews(c, tid)
    return jsonify({"assigned": len(order), "crews": out})


@bp.put("/api/admin/families/<fid>/crew")
@auth.require_admin
def move_family(fid: str):
    """Move a whole family to a crew (or ``null`` for none). Sailors with their own crew go along."""
    crew_id = u.json_body().get("crew_id")
    with db.conn() as c:
        fid = u.path_uuid(fid)
        if not db.value(c, "SELECT 1 FROM family WHERE id = %s", (fid,)):
            raise ApiError(404, "not_found")
        cid = None if crew_id is None else _existing_crew(c, crew_id)
        db.execute(c, "UPDATE family SET crew_id = %s WHERE id = %s", (cid, fid))
        db.execute(c, "UPDATE participant SET crew_id = NULL WHERE family_id = %s AND kind = 'sailor'", (fid,))
        _audit(c, "admin.crew.move_family", fid)
    return jsonify({"family_id": fid, "crew_id": cid})


@bp.put("/api/admin/participants/<pid>/crew")
@auth.require_admin
def move_sailor(pid: str):
    """Put one sailor in another crew than the family's (siblings may differ), or ``null`` to follow the family."""
    crew_id = u.json_body().get("crew_id")
    with db.conn() as c:
        pid = u.path_uuid(pid)
        if not db.value(c, "SELECT 1 FROM participant WHERE id = %s AND kind = 'sailor'", (pid,)):
            raise ApiError(404, "not_found")
        cid = None if crew_id is None else _existing_crew(c, crew_id)
        db.execute(c, "UPDATE participant SET crew_id = %s WHERE id = %s", (cid, pid))
        _audit(c, "admin.crew.move_sailor", pid)
    return jsonify({"participant_id": pid, "crew_id": cid})


def _existing_crew(c: Any, crew_id: Any) -> str:
    cid = u.parse_uuid(crew_id, "invalid_crew")
    if not db.value(c, "SELECT 1 FROM crew WHERE id = %s", (cid,)):
        raise ApiError(404, "not_found")
    return cid


# ── Invitations ──────────────────────────────────────────────────────────────


def _status(row: dict[str, Any], wall: Any) -> str:
    """used > expired > sent > pending. Expiry is real time: fake time must not revive an invitation."""
    if row["used_at"]:
        return "used"
    if row["expires_at"] <= wall:
        return "expired"
    return "sent" if row["sent_at"] else "pending"


def _invitation_json(row: dict[str, Any], wall: Any) -> dict[str, Any]:
    return {
        "id": str(row["id"]),
        "email": row["email"],
        "status": _status(row, wall),
        "tour_id": str(row["tour_id"]) if row["tour_id"] else None,
        "created_at": row["created_at"],
        "sent_at": row["sent_at"],
        "used_at": row["used_at"],
        "expires_at": row["expires_at"],
    }


def parse_emails(text: str) -> tuple[list[str], list[int], int]:
    """Read e-mail addresses out of pasted or uploaded text.

    Accepts one address per line, or a table (comma, semicolon or tab separated) with a column named
    ``email``. Returns the valid addresses (lower-cased, de-duplicated, in file order), the line numbers
    that held nothing usable, and how many valid rows the file had before de-duplication. Blank lines
    are ignored."""
    text = text.lstrip("﻿")
    lines = text.splitlines()
    sample = next((ln for ln in lines if ln.strip()), "")
    delim = next((d for d in (";", "\t", ",") if d in sample), ",")
    rows = list(csv.reader(io.StringIO("\n".join(lines)), delimiter=delim))
    column: int | None = None
    if rows and rows[0]:
        heads = [h.strip().lower() for h in rows[0]]
        for i, h in enumerate(heads):
            if h in _EMAIL_HEADERS:
                column = i
        if column is not None:
            rows = rows[1:]
            offset = 2
        else:
            offset = 1
    else:
        offset = 1
    found: list[str] = []
    seen: set[str] = set()
    invalid: list[int] = []
    valid_rows = 0
    for n, row in enumerate(rows, start=offset):
        cells = [c.strip() for c in row]
        if not any(cells):
            continue
        candidates = [cells[column]] if column is not None and column < len(cells) else cells
        email = None
        for cell in candidates:
            try:
                email = u.valid_email(cell)
                break
            except ApiError:
                continue
        if email is None:
            invalid.append(n)
        else:
            valid_rows += 1
            if email not in seen:
                seen.add(email)
                found.append(email)
    return found, invalid, valid_rows


def _default_invite_tour(c: Any) -> str | None:
    """The tour a new invitation is for: the running or next pilot tour, else the running or next tour."""
    today = clock.today()
    row = (
        db.one(c, "SELECT id FROM tour WHERE is_pilot AND end_date >= %s ORDER BY start_date LIMIT 1", (today,))
        or tours.active_tour(c, today)
        or tours.next_tour(c, today)
    )
    return str(row["id"]) if row else None


def _send_invitation(email: str, token: str, locale: str) -> bool:
    """Mail the link; any trouble is logged and reported as not sent, never raised."""
    url = f"{current_app.config['SETTINGS'].public_origin}/invite/{token}"
    try:
        return bool(mailer.send_invitation(email, url, locale=locale))
    except Exception:
        log.exception("sending an invitation failed")
        return False


def _locale(body: dict[str, Any]) -> str:
    locale = body.get("locale", "da")
    if locale not in ("da", "en"):
        raise ApiError(400, "invalid_locale")
    return locale


@bp.post("/api/admin/invitations/import")
@auth.require_admin
def import_invitations():
    """Import pilot invitations from CSV and (by default) mail them.

    Body: ``{"csv": "<text>", "tour_id"?, "send"?: true, "locale"?: "da"|"en"}``, or a raw ``text/csv``
    body. Addresses are de-duplicated inside the file and against open and used invitations. Only a
    hash of each token is stored (the link exists only in the mail). Answers with the counts and, in
    local, the links, so the flow can be tried without reading Mailpit."""
    if request.mimetype == "text/csv":
        text = request.get_data(as_text=True)
        body: dict[str, Any] = {}
    else:
        body = u.json_body()
        text = body.get("csv")
        if not isinstance(text, str):
            raise ApiError(400, "invalid_csv")
    emails, invalid, valid_rows = parse_emails(text)
    if len(emails) + len(invalid) > MAX_IMPORT_ROWS:
        raise ApiError(400, "csv_too_large")
    if not emails and not invalid:
        raise ApiError(400, "invalid_csv")
    send = body.get("send", True) is not False
    locale = _locale(body)
    p = auth.current()
    wall = clock.wall_now()
    created: list[tuple[str, str, str]] = []  # (id, email, token)
    already_invited = already_used = 0
    with db.conn() as c:
        tour_id = body.get("tour_id")
        tour_id = str(_tour_row(c, tour_id)["id"]) if tour_id else _default_invite_tour(c)
        for email in emails:
            rows = db.all(
                c,
                "SELECT id, used_at, expires_at FROM invitation WHERE lower(email) = %s AND family_id IS NULL",
                (email,),
            )
            if any(r["used_at"] for r in rows):
                already_used += 1
                continue
            if any(r["expires_at"] > wall for r in rows):
                already_invited += 1
                continue
            if rows:  # only expired ones: replace them with one fresh invitation
                db.execute(c, "DELETE FROM invitation WHERE lower(email) = %s AND family_id IS NULL", (email,))
            token = auth.new_token()
            row = db.one(
                c,
                "INSERT INTO invitation (email, token_hash, expires_at, created_by, created_at, tour_id) "
                "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                (email, auth.hash_token(token), wall + INVITE_TTL, p.user_id, wall, tour_id),
            )
            created.append((str(row["id"]), email, token))
        _audit(c, "admin.invitations.import", tour_id)
    sent_ids: list[str] = []
    if send:
        sent_ids = [iid for iid, email, token in created if _send_invitation(email, token, locale)]
        if sent_ids:
            with db.conn() as c:
                db.execute(c, "UPDATE invitation SET sent_at = %s WHERE id = ANY(%s::uuid[])", (wall, sent_ids))
    out: dict[str, Any] = {
        "created": len(created),
        "sent": len(sent_ids),
        "send_failed": len(created) - len(sent_ids) if send else 0,
        "already_invited": already_invited,
        "already_used": already_used,
        "duplicate_in_file": valid_rows - len(emails),
        "invalid_lines": invalid,
    }
    if current_app.config["SETTINGS"].app_env == "local":
        base = current_app.config["SETTINGS"].public_origin
        out["dev_links"] = [{"id": iid, "url": f"{base}/invite/{token}"} for iid, _e, token in created]
    return jsonify(out), 201


@bp.get("/api/admin/invitations")
@auth.require_admin
def list_invitations():
    """Pilot invitations (not co-parent ones) with a status: pending, sent, used or expired."""
    status = request.args.get("status")
    if status is not None and status not in ("pending", "sent", "used", "expired"):
        raise ApiError(400, "bad_request")
    wall = clock.wall_now()
    with db.conn() as c:
        sql = "SELECT * FROM invitation WHERE family_id IS NULL"
        params: list[Any] = []
        if request.args.get("tour_id"):
            sql += " AND tour_id = %s"
            params.append(u.parse_uuid(request.args["tour_id"]))
        rows = db.all(c, sql + " ORDER BY created_at DESC, id", params)
    items = [_invitation_json(r, wall) for r in rows]
    counts = {k: 0 for k in ("pending", "sent", "used", "expired")}
    for it in items:
        counts[it["status"]] += 1
    if status:
        items = [it for it in items if it["status"] == status]
    return jsonify({"invitations": items, "counts": counts})


@bp.post("/api/admin/invitations/<iid>/send")
@auth.require_admin
def resend_invitation(iid: str):
    """Send (or send again) an unused invitation. Tokens are stored hashed, so this makes a new link
    and the old one stops working."""
    locale = _locale(u.json_body() if request.data else {})
    wall = clock.wall_now()
    token = auth.new_token()
    with db.conn() as c:
        row = db.one(c, "SELECT * FROM invitation WHERE id = %s AND family_id IS NULL FOR UPDATE", (u.path_uuid(iid),))
        if row is None:
            raise ApiError(404, "not_found")
        if row["used_at"]:
            raise ApiError(409, "invitation_used")
        db.execute(
            c,
            "UPDATE invitation SET token_hash = %s, expires_at = %s WHERE id = %s",
            (auth.hash_token(token), wall + INVITE_TTL, row["id"]),
        )
        email = row["email"]
    sent = _send_invitation(email, token, locale)
    with db.conn() as c:
        if sent:
            db.execute(c, "UPDATE invitation SET sent_at = %s WHERE id = %s", (wall, iid))
        item = _invitation_json(db.one(c, "SELECT * FROM invitation WHERE id = %s", (iid,)), wall)
    out: dict[str, Any] = {"invitation": item, "mail_sent": sent}
    if current_app.config["SETTINGS"].app_env == "local":
        out["dev_url"] = f"{current_app.config['SETTINGS'].public_origin}/invite/{token}"
    return jsonify(out)


@bp.delete("/api/admin/invitations/<iid>")
@auth.require_admin
def delete_invitation(iid: str):
    """Withdraw an invitation that has not been used."""
    with db.conn() as c:
        n = db.execute(
            c,
            "DELETE FROM invitation WHERE id = %s AND family_id IS NULL AND used_at IS NULL",
            (u.path_uuid(iid),),
        )
    if not n:
        raise ApiError(404, "not_found")
    return jsonify({"ok": True})


# ── Pilot status (spec 1b.7) ─────────────────────────────────────────────────


def _share(part: int, whole: int) -> float | None:
    return round(part / whole, 3) if whole else None


def _pilot_tour(c: Any, tour_id: str | None) -> dict[str, Any]:
    if tour_id:
        return _tour_row(c, tour_id)
    today = clock.today()
    row = (
        db.one(c, "SELECT * FROM tour WHERE is_pilot AND start_date <= %s AND end_date >= %s", (today, today))
        or db.one(c, "SELECT * FROM tour WHERE is_pilot AND start_date > %s ORDER BY start_date LIMIT 1", (today,))
        or db.one(c, "SELECT * FROM tour WHERE is_pilot ORDER BY end_date DESC LIMIT 1")
    )
    if row is None:
        raise ApiError(404, "no_pilot_tour")
    return row


@bp.get("/api/admin/pilot")
@auth.require_admin
def pilot_status():
    """The one-page pilot overview: how many families, how many got to their first session, how many
    paired a child device or turned on push, bug reports and the latest answers.

    Everything is counted or shown without a family or person attached: no scores per family, no
    names, no e-mail. ``?tour_id=`` picks another tour than the running or next pilot tour."""
    wall = clock.wall_now()
    with db.conn() as c:
        tour = _pilot_tour(c, request.args.get("tour_id"))
        tid = str(tour["id"])
        families = db.value(
            c,
            "SELECT count(*) FROM family f JOIN tour_enrollment e ON e.family_id = f.id AND e.tour_id = %s "
            "WHERE f.status <> 'left'",
            (tid,),
        )
        active = db.one(
            c,
            "SELECT count(*) AS n, "
            " count(*) FILTER (WHERE EXISTS (SELECT 1 FROM session_log s WHERE s.family_id = f.id "
            "   AND s.deleted_at IS NULL)) AS with_session, "
            " count(*) FILTER (WHERE EXISTS (SELECT 1 FROM participant p WHERE p.family_id = f.id "
            "   AND p.account_type = 'child' AND p.status <> 'left')) AS with_child, "
            " count(*) FILTER (WHERE EXISTS (SELECT 1 FROM participant p JOIN child_device d "
            "   ON d.participant_id = p.id AND d.revoked_at IS NULL WHERE p.family_id = f.id "
            "   AND p.account_type = 'child' AND p.status <> 'left')) AS with_device, "
            " count(*) FILTER (WHERE EXISTS (SELECT 1 FROM push_subscription ps "
            "   LEFT JOIN guardian g ON g.id = ps.guardian_id "
            "   LEFT JOIN child_device d ON d.id = ps.child_device_id "
            "   LEFT JOIN participant dp ON dp.id = d.participant_id "
            "   LEFT JOIN participant yp ON yp.id = ps.youth_participant_id "
            "   WHERE f.id IN (g.family_id, dp.family_id, yp.family_id))) AS with_push "
            "FROM family f JOIN tour_enrollment e ON e.family_id = f.id AND e.tour_id = %s "
            "WHERE f.status <> 'left'",
            (tid,),
        )
        hours = db.value(
            c,
            "SELECT percentile_cont(0.5) WITHIN GROUP (ORDER BY extract(epoch FROM (first_at - created_at)) / 3600) "
            "FROM (SELECT f.created_at, (SELECT min(s.created_at) FROM session_log s WHERE s.family_id = f.id "
            "        AND s.deleted_at IS NULL) AS first_at "
            "      FROM family f JOIN tour_enrollment e ON e.family_id = f.id AND e.tour_id = %s) x "
            "WHERE first_at IS NOT NULL AND first_at >= created_at",
            (tid,),
        )
        inv = {k: 0 for k in ("pending", "sent", "used", "expired")}
        for r in db.all(
            c,
            "SELECT used_at, expires_at, sent_at FROM invitation WHERE family_id IS NULL AND "
            "(tour_id = %s OR tour_id IS NULL)",
            (tid,),
        ):
            inv[_status(r, wall)] += 1
        bugs = db.all(
            c,
            "SELECT created_at, free_text, tech_context FROM feedback WHERE kind = 'bug' "
            "AND (tour_id = %s OR tour_id IS NULL) ORDER BY created_at DESC LIMIT %s",
            (tid, LATEST_BUGS),
        )
        bug_count = db.value(
            c, "SELECT count(*) FROM feedback WHERE kind = 'bug' AND (tour_id = %s OR tour_id IS NULL)", (tid,)
        )
        latest = db.all(
            c,
            "SELECT kind, week_seq, choice, scores, free_text, created_at FROM feedback "
            "WHERE tour_id = %s AND kind IN ('weekly', 'final') ORDER BY created_at DESC LIMIT %s",
            (tid, LATEST_FEEDBACK),
        )
        choices = {
            r["choice"]: r["n"]
            for r in db.all(
                c,
                "SELECT choice, count(*) AS n FROM feedback WHERE tour_id = %s AND kind = 'weekly' "
                "AND choice IS NOT NULL GROUP BY choice ORDER BY n DESC, choice",
                (tid,),
            )
        }
        fun = {
            str(r["fun"]): r["n"]
            for r in db.all(
                c,
                "SELECT s.fun, count(*) AS n FROM session_log s JOIN tour t ON t.id = %s "
                "WHERE s.fun IS NOT NULL AND s.deleted_at IS NULL "
                "AND s.performed_on BETWEEN t.start_date AND t.end_date "
                "GROUP BY s.fun ORDER BY s.fun",
                (tid,),
            )
        }
    n = active["n"]
    return jsonify(
        {
            "tour": {"id": tid, "key": tour["key"], "name_da": tour["name_da"], "name_en": tour["name_en"]},
            "families": families,
            "invitations": inv,
            "activation": {
                "with_session": active["with_session"],
                "share": _share(active["with_session"], n),
                "median_hours_to_first_session": round(float(hours), 1) if hours is not None else None,
            },
            "child_devices": {
                "families_with_child_account": active["with_child"],
                "families_with_paired_device": active["with_device"],
                "share": _share(active["with_device"], active["with_child"]),
            },
            "push": {"families_with_push": active["with_push"], "share": _share(active["with_push"], n)},
            "bug_reports": {"count": bug_count, "latest": bugs},
            "feedback": {"latest": latest, "weekly_choices": choices, "fun": fun},
        }
    )


# ── Feedback export ──────────────────────────────────────────────────────────


def _csv_cell(value: Any) -> str:
    """One CSV cell. A leading ``= + - @`` is neutralised so a spreadsheet never runs it as a formula."""
    if value is None:
        return ""
    if isinstance(value, (dict, list)):
        value = json.dumps(value, ensure_ascii=False, sort_keys=True)
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t", "\r") else text


@bp.get("/api/admin/feedback.csv")
@auth.require_admin
def export_feedback():
    """Every feedback row as CSV (UTF-8 with BOM for Excel). No names, e-mail or ids of people:
    the rows cannot be tied to a family. Optional ``?tour_id=``."""
    params: list[Any] = []
    where = ""
    if request.args.get("tour_id"):
        where = "WHERE f.tour_id = %s"
        params.append(u.parse_uuid(request.args["tour_id"]))
    with db.conn() as c:
        rows = db.all(
            c,
            "SELECT f.created_at, t.key AS tour, f.kind, f.week_seq, f.choice, f.scores, f.free_text, "
            " f.tech_context, f.delete_after FROM feedback f LEFT JOIN tour t ON t.id = f.tour_id "
            f"{where} ORDER BY f.created_at, f.id",  # noqa: S608
            params,
        )
        _audit(c, "admin.feedback.export")
    header = ["created_at", "tour", "kind", "week_seq", "choice", "scores", "free_text", "tech_context", "delete_after"]
    out = io.StringIO()
    w = csv.writer(out, lineterminator="\r\n")
    w.writerow(header)
    for r in rows:
        w.writerow([_csv_cell(r[h]) for h in header])
    resp = Response("﻿" + out.getvalue(), mimetype="text/csv")
    resp.headers["Content-Disposition"] = 'attachment; filename="vinterpas-feedback.csv"'
    resp.headers["Cache-Control"] = "no-store"
    return resp


# ── Clock (local/test only) ──────────────────────────────────────────────────


def _clock_state() -> dict[str, Any]:
    return {
        "allowed": _clock_allowed(),
        "fake": clock.is_fake(),
        "fake_now": clock.fake_now_iso(),
        "now": clock.now().isoformat(),
        "today": clock.today().isoformat(),
        "wall_now": clock.wall_now().isoformat(),
    }


@bp.get("/api/admin/clock")
@auth.require_admin
def get_clock():
    """The app's time, whether it is faked and whether faking is possible here at all."""
    return jsonify(_clock_state())


@bp.put("/api/admin/clock")
@auth.require_admin
def put_clock():
    """Set the fake time (``{"at": "2026-12-20T19:00:00+01:00", "running"?: bool}``) or clear it
    (``{"at": null}``). Refused with 403 outside local and test, so production time can't be moved."""
    if not _clock_allowed():
        raise ApiError(403, "clock_not_allowed")
    body = u.json_body()
    if "at" not in body:
        raise ApiError(400, "invalid_time")
    at = body["at"]
    running = body.get("running", False)
    if not isinstance(running, bool):
        raise ApiError(400, "invalid_time")
    if at is not None:
        if not isinstance(at, str):
            raise ApiError(400, "invalid_time")
        try:
            at = clock.parse_instant(at)
        except ValueError:
            raise ApiError(400, "invalid_time") from None
    try:
        with db.conn() as c:
            clock.set_override(c, at, running=running)
            _audit(c, "admin.clock.set" if at else "admin.clock.clear")
    except PermissionError:
        raise ApiError(403, "clock_not_allowed") from None
    clock.invalidate()  # the first invalidate ran before the commit
    return jsonify(_clock_state())


# ── Jobs (run by hand) ───────────────────────────────────────────────────────


def _job_tour(c: Any, tour_id: Any) -> dict[str, Any]:
    """The tour a job is for: the one given, else the running one, else the one that ended last."""
    if tour_id:
        return _tour_row(c, u.parse_uuid(tour_id))
    today = clock.today()
    row = tours.active_tour(c, today) or tours.previous_tour(c, today)
    if row is None:
        raise ApiError(404, "no_pilot_tour")
    return row


@bp.post("/api/admin/jobs/close-week")
@auth.require_admin
def run_close_week():
    """Close a week now. ``{"tour_id"?, "week_seq"?}``: without ``week_seq`` the last finished week
    (the one before today's). Safe to run again; the scores are recomputed from week 1.

    Without ``tour_id`` it first does what the worker's nightly run does (``jobs.close_due_weeks``),
    so when the fake clock jumps from Ven Rundt into Sjælland Rundt the pilot's last weeks are closed
    too; their tour badges and frozen numbers depend on it."""
    body = u.json_body() if request.data else {}
    with db.conn() as c:
        also = [] if body.get("tour_id") else jobs.close_due_weeks(c, clock.today())
        also_closed = [{"tour_id": str(r["tour_id"]), "week_seq": r["week_seq"]} for r in also]
        tour = _job_tour(c, body.get("tour_id"))
        tid = str(tour["id"])
        seq = body.get("week_seq")
        if seq is None:
            seq = db.value(
                c, "SELECT max(seq) FROM tour_week WHERE tour_id = %s AND last_day < %s", (tid, clock.today())
            )
            if seq is None:
                if also_closed:  # e.g. day 3 of Sjælland Rundt: only the pilot's last week was due
                    _audit(c, "admin.job.close_week", "due")
                    return jsonify({"tour_id": None, "week_seq": None, "result": None, "also_closed": also_closed})
                raise ApiError(409, "no_finished_week")
        else:
            seq = _int(seq, 1, 60, "invalid_week")
            if not db.value(c, "SELECT 1 FROM tour_week WHERE tour_id = %s AND seq = %s", (tid, seq)):
                raise ApiError(404, "not_found")
        result = jobs.close_week(c, tid, int(seq))
        _audit(c, "admin.job.close_week", f"{tid}:{seq}")
    return jsonify({"tour_id": tid, "week_seq": int(seq), "result": result, "also_closed": also_closed})


@bp.post("/api/admin/jobs/send-reminders")
@auth.require_admin
def run_send_reminders():
    """Send the reminders that are due at the app's current time (the same rules as the worker)."""
    with db.conn() as c:
        result = reminders.send_reminders(c, clock.now())
        _audit(c, "admin.job.send_reminders")
    return jsonify({"result": result})


@bp.post("/api/admin/jobs/update-chart")
@auth.require_admin
def run_update_chart():
    """Move the club boat now (``{"tour_id"?}``; default the running tour)."""
    body = u.json_body() if request.data else {}
    with db.conn() as c:
        tour = _job_tour(c, body.get("tour_id"))
        result = jobs.update_chart(c, str(tour["id"]), clock.today())
        _audit(c, "admin.job.update_chart", str(tour["id"]))
    return jsonify({"tour_id": str(tour["id"]), "result": result})
