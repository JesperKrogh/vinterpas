"""/api/home, /api/chart, /api/badges (payloads from stats). Owner: core-api.

The numbers come from ``vinterpas.stats`` (scoring); these routes only decide who may ask and pass
the principal on, so a child's payload is built for that child and nobody else.
"""

from __future__ import annotations

from typing import Any

from flask import Blueprint, jsonify, request

from vinterpas import auth, clock, db, i18n, stats
from vinterpas.errors import ApiError
from vinterpas.routes._util import json_body
from vinterpas.routes.me import request_locale

bp = Blueprint("home", __name__)

VIEWERS = ("guardian", "child", "youth")


@bp.get("/api/home")
@auth.require(VIEWERS, family=True)
def home():
    """Home for a guardian, child or youth (contract 5.1)."""
    p = auth.current()
    with db.conn() as c:
        # Labels and the week text come back in the language on screen. The app sends ``locale`` so a
        # language switch shows up at once, before the family's saved language has been updated.
        locale = request.args.get("locale")
        if locale not in i18n.LOCALES:
            family_locale = db.value(c, "SELECT locale FROM family WHERE id = %s", (p.family_id,))
            locale = request_locale(family_locale, p)
        return jsonify(stats.home_payload(c, p, clock.today(), locale))


@bp.get("/api/chart")
@auth.require()
def chart():
    """The sea chart: route, ports, club distance (R5). Aggregated, the same for every family except
    that a family's own contribution is only filled in for that family."""
    p = auth.current()
    with db.conn() as c:
        # Port names and week labels in the language on screen (the app sends ``locale``).
        locale = request.args.get("locale")
        if locale not in i18n.LOCALES:
            family_locale = None
            if p.family_id:
                family_locale = db.value(c, "SELECT locale FROM family WHERE id = %s", (p.family_id,))
            locale = request_locale(family_locale, p)
        return jsonify(stats.chart_payload(c, p, clock.today(), locale))


@bp.get("/api/badges")
@auth.require(VIEWERS, family=True)
def badges():
    """Earned badges (no criteria) and how many are still locked."""
    with db.conn() as c:
        return jsonify(stats.badges_payload(c, auth.current()))


def _visible_badges_sql(p: auth.Principal) -> tuple[str, list[Any]]:
    """WHERE clause (on ``badge_award b``) for the badges this principal may mark as seen: the
    family's own, plus all sailors' for a guardian or only their own for a child or youth."""
    if p.kind == "guardian":
        return "(b.family_id = %s OR b.participant_id IN (SELECT id FROM participant WHERE family_id = %s))", [
            p.family_id,
            p.family_id,
        ]
    return "(b.family_id = %s OR b.participant_id = %s)", [p.family_id, p.participant_id]


@bp.post("/api/badges/seen")
@auth.require(VIEWERS, family=True)
def badges_seen():
    """Mark the caller's unseen badges as seen (all, or only ``{"keys": [...]}``)."""
    p = auth.current()
    body = json_body() if _has_body() else {}
    keys = body.get("keys")
    if keys is not None and (not isinstance(keys, list) or not all(isinstance(k, str) for k in keys)):
        raise ApiError(400, "bad_request")
    where, args = _visible_badges_sql(p)
    sql = f"UPDATE badge_award b SET seen_at = %s WHERE b.seen_at IS NULL AND {where}"
    params: list[Any] = [clock.now(), *args]
    if keys is not None:
        sql += " AND b.badge_key = ANY(%s)"
        params.append(keys)
    with db.conn() as c:
        n = db.execute(c, sql, params)
    return jsonify({"ok": True, "marked": n})


def _has_body() -> bool:
    return bool(request.get_data(cache=True))
