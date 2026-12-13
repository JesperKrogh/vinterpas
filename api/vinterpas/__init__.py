"""KØS Vinterpas API (Flask). ``create_app()`` wires config, DB, clock, i18n, auth and every blueprint.

Run locally: ``flask --app vinterpas:create_app run`` (docker compose does this with reload).
Production: ``gunicorn 'vinterpas:create_app()'``.
"""

from __future__ import annotations

import logging
import uuid
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from flask import Flask, jsonify, request
from flask.json.provider import DefaultJSONProvider
from werkzeug.exceptions import HTTPException
from werkzeug.middleware.proxy_fix import ProxyFix

from vinterpas import auth, clock, content, db, i18n, logredact
from vinterpas.config import Settings
from vinterpas.errors import ApiError

log = logging.getLogger("vinterpas")

MAX_BODY_BYTES = 256 * 1024


class JSONProvider(DefaultJSONProvider):
    """Dates as ISO ``YYYY-MM-DD`` (contract 5), datetimes ISO 8601, UUIDs as text, numerics as floats."""

    sort_keys = False
    ensure_ascii = False

    @staticmethod
    def default(o: Any) -> Any:
        if isinstance(o, datetime):
            return o.isoformat()
        if isinstance(o, date):
            return o.isoformat()
        if isinstance(o, uuid.UUID):
            return str(o)
        if isinstance(o, Decimal):
            return float(o)
        if isinstance(o, (set, frozenset, tuple)):
            return list(o)
        return DefaultJSONProvider.default(o)


def _register_blueprints(app: Flask, settings: Settings) -> None:
    from vinterpas.routes import (
        admin,
        auth_routes,
        child,
        content_routes,
        family,
        feedback,
        home,
        me,
        onboarding,
        push_routes,
        sessions,
    )

    for module in (
        auth_routes,
        me,
        onboarding,
        family,
        child,
        sessions,
        home,
        content_routes,
        feedback,
        push_routes,
        admin,
    ):
        app.register_blueprint(module.bp)
    if settings.dev_login_enabled:
        # Only exists outside production (spec 15: "route findes ikke").
        app.register_blueprint(auth_routes.dev_bp)


def _register_errors(app: Flask) -> None:
    @app.errorhandler(ApiError)
    def _api_error(e: ApiError):
        resp = jsonify(e.to_json())
        resp.status_code = e.status
        for k, v in e.headers.items():
            resp.headers[k] = v
        return resp

    @app.errorhandler(db.DbUnavailable)
    def _db_down(e: db.DbUnavailable):
        return jsonify({"error": "db_unavailable", "message": "errors.db_unavailable"}), 503

    @app.errorhandler(NotImplementedError)
    def _not_implemented(e: NotImplementedError):
        # Parallel build: a stub that is not filled in yet answers 501 instead of a stack trace.
        log.warning("not implemented: %s", e)
        return jsonify({"error": "not_implemented", "message": "errors.not_implemented"}), 501

    @app.errorhandler(HTTPException)
    def _http(e: HTTPException):
        code = {
            400: "bad_request",
            404: "not_found",
            405: "method_not_allowed",
            413: "too_large",
            429: "rate_limited",
        }.get(e.code or 500, "http_error")
        return jsonify({"error": code, "message": f"errors.{code}"}), e.code or 500

    @app.errorhandler(Exception)
    def _unexpected(e: Exception):
        log.exception("unhandled error on %s %s", request.method, request.path)
        return jsonify({"error": "server_error", "message": "errors.server_error"}), 500


def create_app(settings: Settings | None = None) -> Flask:
    """Build the Flask app. Refuses to start with unsafe settings (``ConfigError``)."""
    settings = (settings or Settings.from_env()).validate()
    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
    logredact.install("werkzeug", "vinterpas")  # no invitation tokens or codes from URLs in the logs

    app = Flask(__name__)
    app.json_provider_class = JSONProvider
    app.json = JSONProvider(app)
    app.config["SETTINGS"] = settings
    app.config["MAX_CONTENT_LENGTH"] = MAX_BODY_BYTES

    db.init(settings.database_url, max_size=settings.db_pool_max)
    clock.configure(settings)
    i18n.configure(settings.locales_dir)
    content.configure(settings.content_dir)

    if settings.proxy_hops > 0:
        # nginx / Vite (and Caddy before them on feva) set X-Forwarded-*; trust exactly that many hops.
        h = settings.proxy_hops
        app.wsgi_app = ProxyFix(app.wsgi_app, x_for=h, x_proto=1, x_host=1)  # type: ignore[method-assign]

    @app.before_request
    def _before() -> None:
        auth.check_csrf()
        auth.load_principal()

    @app.after_request
    def _after(response):
        auth.apply_cookies(response)
        if request.path.startswith(("/api/", "/auth/", "/dev/")):
            response.headers.setdefault("Cache-Control", "no-store")
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        return response

    @app.get("/api/health")
    def health():
        status = db.status()
        return jsonify({"ok": status == "ok", "db": status, "version": settings.app_version}), (
            200 if status == "ok" else 503
        )

    _register_blueprints(app, settings)
    _register_errors(app)
    log.info(
        "vinterpas api ready (env=%s, auth=%s, fake_now=%s)",
        settings.app_env,
        settings.auth_mode,
        settings.fake_now or "-",
    )
    return app
