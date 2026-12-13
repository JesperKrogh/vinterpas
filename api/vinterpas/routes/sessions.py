"""Log / list / undo sessions, idempotent offline sync (R1, R2b, T1, backfill). Owner: core-api.

Stub created by foundation: fill in the routes on ``bp`` (full paths, e.g. ``@bp.get("/api/sessions")``).
Use ``auth.require(...)`` / ``auth.require_guardian`` / ``auth.require_admin``, ``db.conn()`` and
``clock.today()``; raise ``errors.ApiError`` for failures.
"""

from flask import Blueprint

bp = Blueprint("sessions", __name__)
