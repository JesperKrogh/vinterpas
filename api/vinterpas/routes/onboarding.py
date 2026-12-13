"""Invitations (public), privacy accept, pledge, family create (contract 5). Owner: core-api.

A guardian logs in with the main site's account (ADR-002) and then has no family yet. Two kinds of
invitation lead here (ADR-005): the club's pilot invitation (``family_id`` NULL: creates a new
family) and a co-parent invitation (``family_id`` set: joins that family). The e-mail address in
the JWT is matched against the open invitations *at login*; Vinterpas never stores the login
e-mail, so ``principal.invitation_id`` (one invitation to that address) is the proof of the
address. A token the user followed is accepted when its invitation went to the same address.

Joining someone else's family needs the co-parent token itself, never only the e-mail match:
anyone can invite any address, so a stranger's invitation must not decide where you end up. The
screen first asks ``POST /api/onboarding/invite`` which family and who invited, and the guardian
confirms before ``POST /api/onboarding``.
"""

from __future__ import annotations

from typing import Any

from flask import Blueprint, jsonify
from psycopg import errors as pg_errors

from vinterpas import auth, clock, db, i18n, tours
from vinterpas.errors import ApiError
from vinterpas.routes import _util as u
from vinterpas.routes._util import audit, json_body
from vinterpas.routes.me import request_locale

bp = Blueprint("onboarding", __name__)

# The privacy text the web app shows; the accepted version is stored per guardian.
PRIVACY_VERSION = "2026-12-13"
DEFAULT_AVATAR = "anchor"


def email_hint(email: str) -> str:
    """``jesper@gmail.com`` -> ``j***@g***.com``: enough to recognise your own address."""
    local, _, domain = email.partition("@")
    host, _, tld = domain.rpartition(".")
    return f"{local[:1]}***@{host[:1]}***.{tld}" if host else f"{local[:1]}***@{domain[:1]}***"


def _open_invitation(c: Any, *, token: str | None = None, invitation_id: str | None = None) -> dict[str, Any] | None:
    """An unused, unexpired invitation by token or id (expiry is wall-clock, never fake time)."""
    if token is not None:
        where, arg = "token_hash = %s", auth.hash_token(token)
    else:
        where, arg = "id = %s", invitation_id
    return db.one(
        c,
        f"SELECT * FROM invitation WHERE {where} AND used_at IS NULL AND expires_at > %s FOR UPDATE",
        (arg, clock.wall_now()),
    )


def _invitation_for_token(c: Any, p: auth.Principal, token: str) -> dict[str, Any]:
    """The open invitation behind ``token``, if it went to the e-mail address this login proved.

    400 ``invalid_invite`` for an unknown, used or expired token; 403 ``invite_mismatch`` when it
    went to another address than the one matched at login (a leaked link is not enough)."""
    inv = _open_invitation(c, token=token)
    if inv is None:
        raise ApiError(400, "invalid_invite")
    same = p.invitation_id is not None and db.value(
        c, "SELECT lower(email) = lower(%s) FROM invitation WHERE id = %s", (inv["email"], p.invitation_id)
    )
    if not same:
        raise ApiError(403, "invite_mismatch")
    return inv


def _token_from_body(body: dict[str, Any]) -> str | None:
    token = body.get("invite_token")
    if token is not None and not isinstance(token, str):
        raise ApiError(400, "bad_request")
    return token or None


@bp.get("/api/invite/<token>")
def get_invite(token: str):
    """Is this invitation link still good? Anyone may ask; the answer reveals only a masked hint."""
    auth.rate_limit(f"invite:{auth.client_ip()}", 60, 900)
    with db.conn() as c:
        inv = db.one(
            c,
            "SELECT email, family_id FROM invitation WHERE token_hash = %s AND used_at IS NULL AND expires_at > %s",
            (auth.hash_token(token), clock.wall_now()),
        )
    if inv is None:
        return jsonify({"valid": False, "email_hint": None, "coparent": False})
    return jsonify({"valid": True, "email_hint": email_hint(inv["email"]), "coparent": inv["family_id"] is not None})


@bp.get("/api/onboarding")
@auth.require("guardian")
def onboarding_info():
    """What the onboarding screen needs: the privacy version to accept and what the invitation is for."""
    p = auth.current()
    today = clock.today()
    with db.conn() as c:
        inv = _open_invitation(c, invitation_id=p.invitation_id) if p.invitation_id else None
        if inv is not None and inv["family_id"] is not None:
            inv = None  # a co-parent invitation only counts with its token (see /api/onboarding/invite)
        tour = tours.active_tour(c, today) or tours.next_tour(c, today)
        locale = request_locale(None, p)
        return jsonify(
            {
                "has_family": p.family_id is not None,
                "privacy_version": PRIVACY_VERSION,
                "invitation": None if inv is None else {"coparent": False},
                "tour": None
                if tour is None
                else {
                    "name": tour["name_en"] if locale == "en" else tour["name_da"],
                    "start_date": tour["start_date"],
                    "invite_only": tour["invite_only"],
                },
            }
        )


@bp.post("/api/onboarding/invite")
@auth.require("guardian")
def onboarding_invite():
    """What the invitation link the user followed leads to, before anything is saved.

    For a co-parent invitation: the family's name and the inviter's first name, so the guardian can
    see whose family they are about to join and confirm it (or start their own family instead)."""
    p = auth.current()
    if p.family_id:
        raise ApiError(409, "already_onboarded")
    token = _token_from_body(json_body())
    if token is None:
        raise ApiError(400, "invalid_invite")
    with db.conn() as c:
        inv = _invitation_for_token(c, p, token)
        if inv["family_id"] is None:
            return jsonify({"coparent": False, "family_name": None, "inviter": None})
        fam = db.one(c, "SELECT display_name, status FROM family WHERE id = %s", (inv["family_id"],))
        if fam is None or fam["status"] == "left":
            raise ApiError(400, "invalid_invite")
        inviter = db.value(
            c,
            "SELECT first_name FROM guardian WHERE family_id = %s AND user_id = %s",
            (inv["family_id"], inv["created_by"]),
        )
    return jsonify({"coparent": True, "family_name": fam["display_name"], "inviter": inviter})


def _smallest_crew(c: Any, tour_id: str) -> str | None:
    """Automatic crew assignment: the tour's crew with the fewest families (ties by key)."""
    row = db.one(
        c,
        "SELECT cr.id FROM crew cr LEFT JOIN family f ON f.crew_id = cr.id WHERE cr.tour_id = %s "
        "GROUP BY cr.id, cr.key ORDER BY count(f.id), cr.key LIMIT 1",
        (tour_id,),
    )
    return str(row["id"]) if row else None


@bp.post("/api/onboarding")
@auth.require("guardian")
def onboard():
    """Create the family (or join one via a co-parent invitation) for a guardian without a family.

    Creates family, guardian, the guardian's adult participant and the tour enrolment, and
    assigns the smallest crew when the tour has crews. Accepting the privacy text is logged."""
    p = auth.current()
    if p.family_id:
        raise ApiError(409, "already_onboarded")
    body = json_body()
    privacy = u.clean_text(body.get("privacy_version"), lo=1, hi=20, code="privacy_required")
    token = _token_from_body(body)
    avatar = body.get("avatar_key", DEFAULT_AVATAR)
    if avatar not in u.AVATAR_KEYS:
        raise ApiError(400, "invalid_avatar")
    today = clock.today()
    locale = request_locale(None, p)
    nickname = (p.first_name or "")[:20]
    if len(nickname) < 2:
        nickname = i18n.t(locale, "onboarding.default_nickname")
    try:
        with db.conn() as c:
            inv = None
            if token:
                inv = _invitation_for_token(c, p, token)
            elif p.invitation_id:
                inv = _open_invitation(c, invitation_id=p.invitation_id)
                if inv is not None and inv["family_id"] is not None:
                    inv = None  # never join a family on the e-mail match alone: that needs its token
            now, (iso_year, iso_week) = clock.now(), clock.iso_week(today)
            if inv is not None and inv["family_id"] is not None:
                fid = str(inv["family_id"])
                role = "secondary"
            else:
                role = "primary"
                tour = tours.active_tour(c, today) or tours.next_tour(c, today)
                if tour is not None and tour["invite_only"] and inv is None:
                    raise ApiError(403, "invite_required")
                name = u.clean_text(body.get("display_name"), lo=1, hi=60, code="invalid_name")
                pledge = body.get("pledge") is not False
                fid = str(
                    db.one(
                        c,
                        "INSERT INTO family (crew_id, display_name, pledge_at, anchor1_dow, anchor1_text, anchor2_dow, "
                        " anchor2_text, locale, joined_iso_year, joined_iso_week, created_at) "
                        "VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s) RETURNING id",
                        (
                            _smallest_crew(c, str(tour["id"])) if tour else None,
                            name,
                            now if pledge else None,
                            u.anchor_dow(body.get("anchor1_dow")),
                            u.anchor_text(body.get("anchor1_text")),
                            u.anchor_dow(body.get("anchor2_dow")),
                            u.anchor_text(body.get("anchor2_text")),
                            locale,
                            iso_year,
                            iso_week,
                            now,
                        ),
                    )["id"]
                )
                if tour is not None:
                    db.execute(
                        c,
                        "INSERT INTO tour_enrollment (tour_id, family_id, enrolled_at) VALUES (%s, %s, %s)",
                        (tour["id"], fid, now),
                    )
            fam = db.one(c, "SELECT display_name, status FROM family WHERE id = %s", (fid,))
            if fam is None or fam["status"] == "left":
                raise ApiError(400, "invalid_invite")
            gid = db.one(
                c,
                "INSERT INTO guardian (family_id, user_id, first_name, role, privacy_version, privacy_accepted_at) "
                "VALUES (%s, %s, %s, %s, %s, %s) RETURNING id",
                (fid, p.user_id, p.first_name or nickname, role, privacy, now),
            )["id"]
            part = db.one(
                c,
                "INSERT INTO participant (family_id, kind, account_type, user_id, nickname, avatar_key, "
                " joined_iso_year, joined_iso_week, created_at) "
                "VALUES (%s, 'adult', 'guardian', %s, %s, %s, %s, %s, %s) "
                "RETURNING id, kind, nickname, avatar_key",
                (fid, p.user_id, nickname, avatar, iso_year, iso_week, now),
            )
            if inv is not None:
                db.execute(
                    c,
                    "UPDATE invitation SET used_at = %s, used_by_user_id = %s WHERE id = %s",
                    (clock.wall_now(), p.user_id, inv["id"]),
                )
            audit(c, "privacy_accepted", str(gid))
            db.execute(c, "UPDATE app_session SET invitation_id = NULL WHERE id = %s", (p.session_id,))
    except pg_errors.UniqueViolation:
        raise ApiError(409, "already_onboarded") from None
    return (
        jsonify(
            {"family": {"id": fid, "display_name": fam["display_name"]}, "participant": u.public_participant(part)}
        ),
        201,
    )
