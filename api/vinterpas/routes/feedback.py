"""Pilot feedback: fun score, weekly question, bug report, final survey (spec 1b). Owner: admin-api.

Stub created by foundation: fill in the routes on ``bp`` (full paths, e.g. ``@bp.get("/api/feedback")``).
Use ``auth.require(...)`` / ``auth.require_guardian`` / ``auth.require_admin``, ``db.conn()`` and
``clock.today()``; raise ``errors.ApiError`` for failures.
"""

from flask import Blueprint

bp = Blueprint("feedback", __name__)
