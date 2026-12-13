"""Admin: tours, weeks, ports, crews, week texts, invitations, pilot status, feedback CSV, clock, jobs.

Owner: admin-api.

Stub created by foundation: fill in the routes on ``bp`` (full paths, e.g. ``@bp.get("/api/admin/tours")``).
Use ``auth.require(...)`` / ``auth.require_guardian`` / ``auth.require_admin``, ``db.conn()`` and
``clock.today()``; raise ``errors.ApiError`` for failures.
"""

from flask import Blueprint

bp = Blueprint("admin", __name__)
