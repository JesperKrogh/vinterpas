"""/api/me (who am I, which tour, which week, which language) and /api/locale. Owner: foundation."""

from __future__ import annotations

from typing import Any

from flask import Blueprint, current_app, jsonify, request

from vinterpas import auth, clock, db, i18n, tours
from vinterpas.errors import ApiError

bp = Blueprint("me", __name__)


def tour_json(c: Any, tour: dict[str, Any], locale: str, today: Any) -> dict[str, Any]:
    """The tour object of /api/me (contract 5), including the measuring week of ``today``."""
    week = tours.week_for_day(c, str(tour["id"]), today)
    return {
        "id": str(tour["id"]),
        "key": tour["key"],
        "name": tour["name_en"] if locale == "en" else tour["name_da"],
        "start_date": tour["start_date"],
        "end_date": tour["end_date"],
        "backfill_until": tour.get("backfill_until"),
        "is_pilot": tour["is_pilot"],
        "features": tour["features"],
        "week": None
        if week is None
        else {
            "seq": week["seq"],
            "label": week["label_en"] if locale == "en" else week["label_da"],
            "first_day": week["first_day"],
            "last_day": week["last_day"],
        },
    }


def request_locale(family_locale: str | None, principal: auth.Principal) -> str:
    """The device's ``vp_locale`` cookie (the user's explicit choice) wins for every role, then the
    family's locale, then Accept-Language, else Danish. Guardian/youth choices also update the
    family locale (mail/push); a child's never does, so the parents' language is untouched."""
    cookie = request.cookies.get(auth.LOCALE_COOKIE)
    return i18n.negotiate(cookie, family_locale, accept_language=request.headers.get("Accept-Language"))


@bp.get("/api/me")
def me():
    s = current_app.config["SETTINGS"]
    p = auth.current()
    today = clock.today()
    with db.conn() as c:
        family = (
            db.one(c, "SELECT id, display_name, locale FROM family WHERE id = %s", (p.family_id,))
            if p.family_id
            else None
        )
        locale = request_locale(family["locale"] if family else None, p)
        tour = tours.active_tour(c, today)
        mode = tours.mode_for_day(c, today)
        harbour = None
        if tour is None:
            nxt = tours.next_tour(c, today)
            if nxt:
                harbour = {
                    "next_tour": {
                        "name": nxt["name_en"] if locale == "en" else nxt["name_da"],
                        "start_date": nxt["start_date"],
                    }
                }
        tour_payload = tour_json(c, tour, locale, today) if tour else None
    if p.kind != "anon" and request.cookies.get(auth.LOCALE_COOKIE) not in i18n.LOCALES:
        auth.set_locale_cookie(locale)  # remember the family's language on this device
    return jsonify(
        {
            "principal": p.to_json(),
            "locale": locale,
            "env": {
                "app_env": s.app_env,
                "auth_mode": s.auth_mode,
                "dev_login": s.dev_login_mode,
                "fake_now": clock.fake_now_iso(),
                "now": clock.now().isoformat(),
                "today": today,
            },
            "mode": mode,
            "tour": tour_payload,
            "harbour_stay": harbour,
            "needs_onboarding": p.kind == "guardian"
            and p.family_id is None
            and not (p.is_admin or p.is_trainer or p.roles_stale),
            "family": {"id": str(family["id"]), "display_name": family["display_name"]} if family else None,
            "login_url": "/auth/login",
            "version": s.app_version,
        }
    )


@bp.post("/api/locale")
def set_locale():
    body = request.get_json(silent=True) or {}
    locale = body.get("locale")
    if locale not in i18n.LOCALES:
        raise ApiError(400, "invalid_locale")
    p = auth.current()
    if p.kind in ("guardian", "youth") and p.family_id:
        with db.conn() as c:
            db.execute(c, "UPDATE family SET locale = %s WHERE id = %s", (locale, p.family_id))
    auth.set_locale_cookie(locale)
    return jsonify({"locale": locale})
