"""Family, participants, pairing codes, devices, co-parent, pause, delete, export. Owner: core-api.

Everything here is for guardians (``auth.require_guardian``); a child or a youth gets 403 and an
anonymous caller 401, so a child can never reach settings, other families, export or deletion
(spec 2.2, R2b). Every query is scoped by ``principal.family_id``: an id from another family is
simply "not found", so the API never confirms that another family's participant exists.
"""

from __future__ import annotations

import csv
import io
import logging
import secrets
from datetime import timedelta
from typing import Any

import segno
from flask import Blueprint, Response, current_app, jsonify, request

from vinterpas import auth, clock, db, i18n, mailer
from vinterpas.errors import ApiError
from vinterpas.routes import _util as u
from vinterpas.routes._util import audit, json_body

log = logging.getLogger(__name__)
bp = Blueprint("family", __name__)

PAIRING_TTL = timedelta(minutes=10)
INVITE_TTL = timedelta(days=14)
MAX_PARTICIPANTS = 12
FAMILY_STATUSES = ("active", "paused", "left")
# Rate-limit keys "<prefix>:<family id>" in login_attempt; a family delete removes them.
FAMILY_LIMIT_KEYS = ("coparent", "paircode")


# ── Reading ──────────────────────────────────────────────────────────────────


def _crew_json(c: Any, crew_id: Any) -> dict[str, Any] | None:
    if not crew_id:
        return None
    row = db.one(c, "SELECT id, key, name_da, name_en, color FROM crew WHERE id = %s", (crew_id,))
    if not row:
        return None
    return {
        "id": str(row["id"]),
        "key": row["key"],
        "name_da": row["name_da"],
        "name_en": row["name_en"],
        "color": row["color"],
    }


def _family_json(c: Any, fid: str) -> dict[str, Any]:
    row = db.one(c, "SELECT * FROM family WHERE id = %s", (fid,))
    if row is None:
        raise ApiError(404, "not_found")
    return {
        "id": str(row["id"]),
        "display_name": row["display_name"],
        "status": row["status"],
        "locale": row["locale"],
        "pledge_at": row["pledge_at"],
        "anchor1_dow": row["anchor1_dow"],
        "anchor1_text": row["anchor1_text"],
        "anchor2_dow": row["anchor2_dow"],
        "anchor2_text": row["anchor2_text"],
        "reminders_enabled": row["reminders_enabled"],
        "daily_reminders": row["daily_reminders"],
        "reminder_time_weekday": row["reminder_time_weekday"].strftime("%H:%M")
        if row["reminder_time_weekday"]
        else None,
        "reminder_time_weekend": row["reminder_time_weekend"].strftime("%H:%M")
        if row["reminder_time_weekend"]
        else None,
        "weekly_email_enabled": row["weekly_email_enabled"],
        "crew": _crew_json(c, row["crew_id"]),
        "created_at": row["created_at"],
    }


def _participants_json(c: Any, fid: str) -> list[dict[str, Any]]:
    today = clock.today()
    rows = db.all(
        c,
        "SELECT id, kind, account_type, nickname, avatar_key, birth_year, birth_month, status, crew_id, "
        " shares_with_family, user_id IS NOT NULL AS has_user FROM participant "
        "WHERE family_id = %s AND status <> 'left' ORDER BY created_at, nickname",
        (fid,),
    )
    devices: dict[str, list[dict[str, Any]]] = {}
    for d in db.all(
        c,
        "SELECT d.id, d.participant_id, d.label, d.created_at, d.last_seen_at, d.push_allowed "
        "FROM child_device d JOIN participant p ON p.id = d.participant_id "
        "WHERE p.family_id = %s AND d.revoked_at IS NULL ORDER BY d.created_at",
        (fid,),
    ):
        devices.setdefault(str(d["participant_id"]), []).append(
            {
                "id": str(d["id"]),
                "label": d["label"],
                "created_at": d["created_at"],
                "last_seen_at": d["last_seen_at"],
                "push_allowed": d["push_allowed"],
            }
        )
    out = []
    for r in rows:
        pid = str(r["id"])
        is_child = r["account_type"] == "child"
        out.append(
            {
                "id": pid,
                "kind": r["kind"],
                "account_type": r["account_type"],
                "nickname": r["nickname"],
                "avatar_key": r["avatar_key"],
                "birth_year": r["birth_year"],
                "birth_month": r["birth_month"],
                "status": r["status"],
                "crew_id": str(r["crew_id"]) if r["crew_id"] else None,
                "devices": devices.get(pid, []),
                "age": u.age_on(r["birth_year"], r["birth_month"], today),
                "offer_own_account": is_child and u.offer_own_account(r["birth_year"], r["birth_month"], today),
            }
        )
    return out


def _participant_json(c: Any, fid: str, pid: str) -> dict[str, Any]:
    for p in _participants_json(c, fid):
        if p["id"] == pid:
            return p
    raise ApiError(404, "not_found")


def _own_participant(c: Any, pid: str) -> dict[str, Any]:
    """A participant of the caller's family, or 404 (also for another family's id)."""
    row = db.one(
        c,
        "SELECT * FROM participant WHERE id = %s AND family_id = %s AND status <> 'left'",
        (pid, auth.current().family_id),
    )
    if row is None:
        raise ApiError(404, "not_found")
    return row


@bp.get("/api/family")
@auth.require_guardian
def get_family():
    """The whole family: settings, guardians, participants with their paired devices."""
    fid = auth.current().family_id
    with db.conn() as c:
        guardians = db.all(
            c, "SELECT id, first_name, role FROM guardian WHERE family_id = %s ORDER BY role, first_name", (fid,)
        )
        return jsonify(
            {
                "family": _family_json(c, fid),
                "guardians": [
                    {"id": str(g["id"]), "first_name": g["first_name"], "role": g["role"]} for g in guardians
                ],
                "participants": _participants_json(c, fid),
            }
        )


# ── Settings ─────────────────────────────────────────────────────────────────


def _time_of_day(value: Any) -> str:
    try:
        hh, mm = str(value).split(":")[:2]
        if not (0 <= int(hh) <= 23 and 0 <= int(mm) <= 59):
            raise ValueError
    except ValueError:
        raise ApiError(400, "invalid_time") from None
    return f"{int(hh):02d}:{int(mm):02d}"


@bp.patch("/api/family")
@auth.require_guardian
def patch_family():
    """Pledge, anchor days and their if-then texts, reminders, weekly e-mail, language, name."""
    body = json_body()
    sets: dict[str, Any] = {}
    if "display_name" in body:
        sets["display_name"] = u.clean_text(body["display_name"], lo=1, hi=60, code="invalid_name")
    if "locale" in body:
        if body["locale"] not in i18n.LOCALES:
            raise ApiError(400, "invalid_locale")
        sets["locale"] = body["locale"]
    for n in (1, 2):
        if f"anchor{n}_dow" in body:
            sets[f"anchor{n}_dow"] = u.anchor_dow(body[f"anchor{n}_dow"])
        if f"anchor{n}_text" in body:
            sets[f"anchor{n}_text"] = u.anchor_text(body[f"anchor{n}_text"])
    for flag in ("reminders_enabled", "daily_reminders", "weekly_email_enabled"):
        if flag in body:
            if not isinstance(body[flag], bool):
                raise ApiError(400, "bad_request")
            sets[flag] = body[flag]
    for col in ("reminder_time_weekday", "reminder_time_weekend"):
        if col in body:
            sets[col] = _time_of_day(body[col])
    fid = auth.current().family_id
    with db.conn() as c:
        if body.get("pledge") is True:
            sets["pledge_at"] = clock.now()
        elif body.get("pledge") is False:
            sets["pledge_at"] = None
        if sets:
            cols = ", ".join(f"{k} = %s" for k in sets)  # keys are fixed above, never user input
            db.execute(c, f"UPDATE family SET {cols} WHERE id = %s", (*sets.values(), fid))
        return jsonify({"family": _family_json(c, fid)})


@bp.post("/api/family/status")
@auth.require_guardian
def set_family_status():
    """Pause, resume or leave. From the week the change happens the family is not counted (R3)."""
    status = json_body().get("status")
    if status not in FAMILY_STATUSES:
        raise ApiError(400, "invalid_status")
    fid = auth.current().family_id
    with db.conn() as c:
        db.execute(c, "UPDATE family SET status = %s, status_changed_at = %s WHERE id = %s", (status, clock.now(), fid))
        return jsonify({"family": _family_json(c, fid)})


# ── Participants ─────────────────────────────────────────────────────────────


def _checked_crew(c: Any, fid: str, crew_id: Any) -> str | None:
    """A crew id from the body, which must belong to the same tour as the family's crew."""
    if crew_id is None:
        return None
    cid = u.parse_uuid(crew_id, "invalid_crew")
    ok = db.value(
        c,
        "SELECT 1 FROM crew x JOIN family f ON f.id = %s JOIN crew own ON own.id = f.crew_id "
        "WHERE x.id = %s AND x.tour_id = own.tour_id",
        (fid, cid),
    )
    if not ok:
        raise ApiError(400, "invalid_crew")
    return cid


@bp.post("/api/family/participants")
@auth.require_guardian
def add_participant():
    """Add a sailor (child account, needs the guardian's consent), an adult or a guest.

    A sailor is a club member under 15 with an account of their own; the guardian's consent is
    logged in ``audit_event`` (spec 2.3, 11.1). Adults and guests have no account and no points."""
    body = json_body()
    p = auth.current()
    kind = body.get("kind")
    if kind not in ("sailor", "adult", "guest"):
        raise ApiError(400, "invalid_kind")
    nickname = u.clean_text(body.get("nickname"), lo=2, hi=20, code="invalid_nickname")
    avatar = body.get("avatar_key")
    if avatar not in u.AVATAR_KEYS:
        raise ApiError(400, "invalid_avatar")
    today = clock.today()
    with db.conn() as c:
        count = db.value(
            c, "SELECT count(*) FROM participant WHERE family_id = %s AND status <> 'left'", (p.family_id,)
        )
        if count >= MAX_PARTICIPANTS:
            raise ApiError(409, "too_many_participants")
        birth_year = birth_month = crew_id = consent_by = consent_at = None
        account = "none"
        if kind == "sailor":
            if body.get("consent") is not True:
                raise ApiError(400, "consent_required")
            birth_year, birth_month = u.birth_fields(body, required=True)
            if (u.age_on(birth_year, birth_month, today) or 0) > u.CHILD_ACCOUNT_MAX_AGE:
                raise ApiError(400, "too_old_for_child_account")
            account, consent_by, consent_at = "child", p.guardian_id, clock.now()
            own_crew = db.value(c, "SELECT crew_id FROM family WHERE id = %s", (p.family_id,))
            crew_id = _checked_crew(c, p.family_id, body.get("crew_id")) or own_crew
        elif kind == "guest":
            birth_year, birth_month = u.birth_fields(body, required=False)
        iso_year, iso_week = clock.iso_week(today)
        row = db.one(
            c,
            "INSERT INTO participant (family_id, kind, account_type, nickname, avatar_key, birth_year, birth_month, "
            " crew_id, consent_by_guardian, consent_at, joined_iso_year, joined_iso_week, created_at) "
            "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
            (
                p.family_id, kind, account, nickname, avatar, birth_year, birth_month, crew_id, consent_by,
                consent_at, iso_year, iso_week, clock.now(),
            ),
        )  # fmt: skip
        pid = str(row["id"])
        if kind == "sailor":
            audit(c, "child_consent", pid)
        return jsonify({"participant": _participant_json(c, p.family_id, pid)}), 201


@bp.patch("/api/family/participants/<pid>")
@auth.require_guardian
def patch_participant(pid: str):
    """Edit nickname, avatar, birth month/year, crew, or pause/resume (``status``).

    The accounts of young people (15+) and of other guardians belong to them: a guardian can't edit
    those (spec 2.4), only their own nickname and avatar."""
    pid = u.path_uuid(pid)
    body = json_body()
    p = auth.current()
    with db.conn() as c:
        row = _own_participant(c, pid)
        is_self = pid == p.participant_id
        if row["account_type"] == "youth" or (row["account_type"] == "guardian" and not is_self):
            raise ApiError(403, "forbidden")
        sets: dict[str, Any] = {}
        if "nickname" in body:
            sets["nickname"] = u.clean_text(body["nickname"], lo=2, hi=20, code="invalid_nickname")
        if "avatar_key" in body:
            if body["avatar_key"] not in u.AVATAR_KEYS:
                raise ApiError(400, "invalid_avatar")
            sets["avatar_key"] = body["avatar_key"]
        if row["account_type"] != "guardian":
            if "birth_year" in body or "birth_month" in body:
                merged = {
                    "birth_year": body.get("birth_year", row["birth_year"]),
                    "birth_month": body.get("birth_month", row["birth_month"]),
                }
                sets["birth_year"], sets["birth_month"] = u.birth_fields(
                    merged, required=row["account_type"] == "child"
                )
            if "crew_id" in body and row["kind"] == "sailor":
                sets["crew_id"] = _checked_crew(c, p.family_id, body["crew_id"])
            if "status" in body:
                if body["status"] not in ("active", "paused"):
                    raise ApiError(400, "invalid_status")
                if body["status"] != row["status"]:
                    sets["status"] = body["status"]
                    sets["status_changed_at"] = clock.now()
        elif "status" in body or "crew_id" in body:
            raise ApiError(400, "bad_request")
        if sets:
            cols = ", ".join(f"{k} = %s" for k in sets)
            db.execute(c, f"UPDATE participant SET {cols} WHERE id = %s", (*sets.values(), pid))
        return jsonify({"participant": _participant_json(c, p.family_id, pid)})


@bp.delete("/api/family/participants/<pid>")
@auth.require_guardian
def remove_participant(pid: str):
    """Remove a participant from the family.

    The row stays as ``status='left'`` without birth data: sessions the person shared with others
    must keep counting for those others, and deleting the row would cascade away every session
    they logged. Devices and codes are revoked at once; only a family delete erases the row."""
    pid = u.path_uuid(pid)
    with db.conn() as c:
        row = _own_participant(c, pid)
        if row["account_type"] in ("guardian", "youth"):
            raise ApiError(403, "forbidden")
        now = clock.now()
        db.execute(
            c,
            "UPDATE participant SET status = 'left', status_changed_at = %s, birth_year = NULL, birth_month = NULL "
            "WHERE id = %s",
            (now, pid),
        )
        db.execute(
            c,
            "UPDATE child_device SET revoked_at = %s WHERE participant_id = %s AND revoked_at IS NULL",
            (clock.wall_now(), pid),
        )
        db.execute(c, "DELETE FROM pairing_code WHERE participant_id = %s", (pid,))
        db.execute(c, "DELETE FROM picture_code WHERE participant_id = %s", (pid,))
        audit(c, "participant_removed", pid)
    return jsonify({"ok": True})


# ── Co-parents ───────────────────────────────────────────────────────────────


@bp.delete("/api/family/guardians/<gid>")
@auth.require_guardian
def remove_guardian(gid: str):
    """Remove a secondary guardian (a primary removes anyone else; a secondary may leave).

    Their devices and consents stay (FKs are ``SET NULL``); their adult participant remains as a
    plain adult so past sessions keep their history, and their logins end at once."""
    gid = u.path_uuid(gid)
    p = auth.current()
    with db.conn() as c:
        g = db.one(c, "SELECT id, user_id, role FROM guardian WHERE id = %s AND family_id = %s", (gid, p.family_id))
        if g is None:
            raise ApiError(404, "not_found")
        me = db.one(c, "SELECT role FROM guardian WHERE id = %s", (p.guardian_id,))
        if g["role"] == "primary" or (str(g["id"]) != p.guardian_id and me["role"] != "primary"):
            raise ApiError(403, "forbidden")
        db.execute(
            c, "UPDATE participant SET account_type = 'none', user_id = NULL WHERE user_id = %s", (g["user_id"],)
        )
        db.execute(c, "DELETE FROM app_session WHERE user_id = %s", (g["user_id"],))
        db.execute(c, "DELETE FROM guardian WHERE id = %s", (gid,))
        audit(c, "guardian_removed", gid)
    return jsonify({"ok": True})


@bp.post("/api/family/coparent-invite")
@auth.require_guardian
def coparent_invite():
    """Invite the other parent by e-mail. The mail carries a link to ``/invite/<token>``.

    Only a hash of the token is stored; the address is deleted 30 days after use or expiry
    (spec 11.10). Mail trouble never fails the request: the caller learns ``mail_sent`` instead."""
    email = u.valid_email(json_body().get("email"))
    p = auth.current()
    s = current_app.config["SETTINGS"]
    auth.rate_limit(f"coparent:{p.family_id}", 5, 24 * 3600)
    token = auth.new_token()
    with db.conn() as c:
        locale = db.value(c, "SELECT locale FROM family WHERE id = %s", (p.family_id,)) or "da"
        db.execute(
            c,
            "INSERT INTO invitation (email, token_hash, family_id, expires_at, created_by, created_at) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (email, auth.hash_token(token), p.family_id, clock.wall_now() + INVITE_TTL, p.user_id, clock.wall_now()),
        )
    url = f"{s.public_origin}/invite/{token}"
    sent = False
    try:
        sent = bool(mailer.send_coparent_invite(email, url, inviter=p.first_name or "", locale=locale))
    except Exception:  # SMTP down must not lose the invitation
        log.exception("co-parent invitation mail failed")
    out: dict[str, Any] = {"ok": True, "mail_sent": sent}
    if s.app_env == "local":
        out["dev_url"] = url  # only locally: lets you try the flow without reading Mailpit
    return jsonify(out), 201


# ── Pairing and devices ──────────────────────────────────────────────────────


@bp.post("/api/family/participants/<pid>/pairing-code")
@auth.require_guardian
def pairing_code(pid: str):
    """A 6-digit code (and QR) for pairing the child's own device; valid 10 minutes, single use.

    Only the hash is stored. A new code replaces any unused older one for the same child."""
    pid = u.path_uuid(pid)
    p = auth.current()
    s = current_app.config["SETTINGS"]
    auth.rate_limit(f"paircode:{p.family_id}", 10, 3600)
    with db.conn() as c:
        row = _own_participant(c, pid)
        if row["account_type"] != "child":
            raise ApiError(400, "not_a_child_account")
        age = u.age_on(row["birth_year"], row["birth_month"], clock.today())
        if age is not None and age > u.NEW_DEVICE_MAX_AGE:
            raise ApiError(409, "child_needs_own_account")
        wall = clock.wall_now()
        db.execute(c, "DELETE FROM pairing_code WHERE participant_id = %s AND used_at IS NULL", (pid,))
        while True:  # a code must identify exactly one child while it is open
            code = f"{secrets.randbelow(10**6):06d}"
            taken = db.value(
                c,
                "SELECT 1 FROM pairing_code WHERE code_hash = %s AND used_at IS NULL AND expires_at > %s",
                (auth.hash_token(code), wall),
            )
            if not taken:
                break
        expires = wall + PAIRING_TTL
        qr_token = secrets.token_urlsafe(16)  # 128 bit: the QR path needs no brute-force budget
        db.execute(
            c,
            "INSERT INTO pairing_code (participant_id, code_hash, qr_token_hash, expires_at, created_by, created_at) "
            "VALUES (%s, %s, %s, %s, %s, %s)",
            (pid, auth.hash_token(code), auth.hash_token(qr_token), expires, p.guardian_id, wall),
        )
    url = f"{s.public_origin}/barn?t={qr_token}"
    qr_svg = segno.make(url, error="m").svg_inline(dark="#0b1f3a", light="#ffffff", scale=4, border=2, omitsize=True)
    return jsonify({"code": code, "qr_svg": qr_svg, "url": url, "expires_at": expires}), 201


def _own_device(c: Any, did: str) -> dict[str, Any]:
    row = db.one(
        c,
        "SELECT d.id, d.participant_id FROM child_device d JOIN participant p ON p.id = d.participant_id "
        "WHERE d.id = %s AND p.family_id = %s",
        (did, auth.current().family_id),
    )
    if row is None:
        raise ApiError(404, "not_found")
    return row


@bp.patch("/api/devices/<did>")
@auth.require_guardian
def patch_device(did: str):
    """Allow or forbid push to a child's device (default: forbidden), or rename it."""
    did = u.path_uuid(did)
    body = json_body()
    with db.conn() as c:
        dev = _own_device(c, did)
        if "push_allowed" in body:
            if not isinstance(body["push_allowed"], bool):
                raise ApiError(400, "bad_request")
            db.execute(c, "UPDATE child_device SET push_allowed = %s WHERE id = %s", (body["push_allowed"], did))
            if not body["push_allowed"]:
                db.execute(c, "DELETE FROM push_subscription WHERE child_device_id = %s", (did,))
        if "label" in body:
            label = u.clean_text(body["label"], lo=1, hi=40, code="invalid_label")
            db.execute(c, "UPDATE child_device SET label = %s WHERE id = %s", (label, did))
        return jsonify({"participant": _participant_json(c, auth.current().family_id, str(dev["participant_id"]))})


@bp.delete("/api/devices/<did>")
@auth.require_guardian
def revoke_device(did: str):
    """Revoke a device: its very next request is answered 401 (see ``auth.load_principal``)."""
    did = u.path_uuid(did)
    with db.conn() as c:
        _own_device(c, did)
        db.execute(
            c, "UPDATE child_device SET revoked_at = %s WHERE id = %s AND revoked_at IS NULL", (clock.wall_now(), did)
        )
        db.execute(c, "DELETE FROM push_subscription WHERE child_device_id = %s", (did,))
    return jsonify({"ok": True})


# ── Delete and export ────────────────────────────────────────────────────────


@bp.delete("/api/family")
@auth.require_guardian
def delete_family():
    """Hard delete with cascade (spec 11.9, acceptance: afterwards the family id is in no table).

    The caller must type the family's name. The audit event says only that a deletion happened:
    no family id, no names. Consent events that point at the family's children are removed too."""
    typed = json_body().get("confirm_name")
    p = auth.current()
    with db.conn() as c:
        name = db.value(c, "SELECT display_name FROM family WHERE id = %s", (p.family_id,))
        if not isinstance(typed, str) or typed.strip().casefold() != name.strip().casefold():
            raise ApiError(400, "confirm_name_mismatch")
        pids = [str(r["id"]) for r in db.all(c, "SELECT id FROM participant WHERE family_id = %s", (p.family_id,))]
        gids = [str(r["id"]) for r in db.all(c, "SELECT id FROM guardian WHERE family_id = %s", (p.family_id,))]
        if pids or gids:
            db.execute(c, "DELETE FROM audit_event WHERE target = ANY(%s)", (pids + gids,))
        db.execute(c, "DELETE FROM family WHERE id = %s", (p.family_id,))
        # The per-family rate limits are keyed on the family id: they go too (spec 12 acceptance).
        db.execute(
            c,
            "DELETE FROM login_attempt WHERE key = ANY(%s)",
            ([f"{prefix}:{p.family_id}" for prefix in FAMILY_LIMIT_KEYS],),
        )
        audit(c, "family_deleted")
    return jsonify({"ok": True})


def _csv_safe(value: Any) -> Any:
    """Stop spreadsheet formula injection from nicknames (a leading = + - @ becomes text)."""
    if isinstance(value, str) and value[:1] in ("=", "+", "-", "@", "\t", "\r"):
        return "'" + value
    return value


def _export_data(c: Any, fid: str) -> dict[str, Any]:
    family = _family_json(c, fid)
    participants = db.all(
        c,
        "SELECT id, kind, account_type, nickname, avatar_key, birth_year, birth_month, status, consent_at, created_at "
        "FROM participant WHERE family_id = %s ORDER BY created_at, nickname",
        (fid,),
    )
    sessions = db.all(
        c,
        "SELECT s.id, s.performed_on, s.iso_year, s.iso_week, s.kind, s.long_base, s.fun, s.is_joint, s.logged_via, "
        " s.created_at, s.deleted_at, lb.nickname AS logged_by, "
        " COALESCE((SELECT array_agg(p.nickname ORDER BY p.nickname) FROM session_participant sp "
        "           JOIN participant p ON p.id = sp.participant_id WHERE sp.session_id = s.id), '{}') AS participants "
        "FROM session_log s JOIN participant lb ON lb.id = s.logged_by_participant "
        "WHERE s.family_id = %s ORDER BY s.performed_on, s.created_at",
        (fid,),
    )
    badges = db.all(
        c,
        "SELECT b.badge_key, b.awarded_at, p.nickname FROM badge_award b "
        "LEFT JOIN participant p ON p.id = b.participant_id "
        "WHERE b.family_id = %s OR p.family_id = %s ORDER BY b.awarded_at",
        (fid, fid),
    )
    weeks = db.all(
        c,
        "SELECT p.nickname, w.tour_id, w.week_seq, w.sessions, w.joint_sessions, w.points, w.goal_met, w.joker_used, "
        " w.streak_after FROM sailor_week w JOIN participant p ON p.id = w.participant_id "
        "WHERE p.family_id = %s ORDER BY w.tour_id, w.week_seq, p.nickname",
        (fid,),
    )
    return {
        "exported_at": clock.now(),
        "family": family,
        "guardians": [
            dict(g)
            for g in db.all(
                c,
                "SELECT first_name, role, privacy_version, privacy_accepted_at FROM guardian WHERE family_id = %s",
                (fid,),
            )
        ],
        "participants": [{**r, "id": str(r["id"])} for r in participants],
        "sessions": [{**r, "id": str(r["id"])} for r in sessions],
        "badges": badges,
        "sailor_weeks": [{**r, "tour_id": str(r["tour_id"])} for r in weeks],
    }


@bp.get("/api/family/export")
@auth.require_guardian
def export_family():
    """Download everything we hold about the family: ``?format=json`` (default) or ``csv``.

    The CSV has one row per person per session, which is what a spreadsheet user wants."""
    fmt = request.args.get("format", "json")
    if fmt not in ("json", "csv"):
        raise ApiError(400, "bad_request")
    fid = auth.current().family_id
    with db.conn() as c:
        data = _export_data(c, fid)
        audit(c, "family_export")
    stamp = clock.today().isoformat()
    if fmt == "json":
        body = current_app.json.dumps(data, indent=2, ensure_ascii=False)
        return Response(
            body,
            mimetype="application/json",
            headers={"Content-Disposition": f'attachment; filename="vinterpas-{stamp}.json"'},
        )
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["date", "kind", "long_base", "fun", "joint", "logged_by", "participant", "deleted"])
    for s in data["sessions"]:
        for name in s["participants"] or [""]:
            fields = (s["performed_on"], s["kind"], s["long_base"] or "", s["fun"] or "", s["is_joint"], s["logged_by"])
            w.writerow([_csv_safe(x) for x in (*fields, name, "yes" if s["deleted_at"] else "")])
    return Response(
        "\ufeff" + out.getvalue(),  # BOM so Excel reads æøå as UTF-8
        mimetype="text/csv",
        headers={"Content-Disposition": f'attachment; filename="vinterpas-{stamp}.csv"'},
    )
