"""Invitations (public), privacy accept, pledge, family create (contract 5). Owner: core-api.

Stub created by foundation: fill in the routes on ``bp`` (full paths, e.g. ``@bp.get("/api/onboarding")``).
Use ``auth.require(...)`` / ``auth.require_guardian`` / ``auth.require_admin``, ``db.conn()`` and
``clock.today()``; raise ``errors.ApiError`` for failures.
"""

from flask import Blueprint

bp = Blueprint("onboarding", __name__)
