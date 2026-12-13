"""/api/home, /api/chart, /api/badges (payloads from stats). Owner: core-api.

Stub created by foundation: fill in the routes on ``bp`` (full paths, e.g. ``@bp.get("/api/home")``).
Use ``auth.require(...)`` / ``auth.require_guardian`` / ``auth.require_admin``, ``db.conn()`` and
``clock.today()``; raise ``errors.ApiError`` for failures.
"""

from flask import Blueprint

bp = Blueprint("home", __name__)
