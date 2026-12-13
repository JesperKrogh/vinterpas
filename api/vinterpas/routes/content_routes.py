"""/api/content: content/pas.json for the exercise screens. Owner: core-api.

Public: the exercises are the same for everybody and contain no personal data, so the service
worker may cache them for offline use.
"""

from __future__ import annotations

from flask import Blueprint, jsonify, request

from vinterpas import content

bp = Blueprint("content_routes", __name__)


@bp.get("/api/content")
def get_content():
    """The whole ``pas.json``. Revalidated with an ETag, so a trainer's edit shows within minutes."""
    resp = jsonify(content.get())
    resp.headers["Cache-Control"] = "public, max-age=300"
    resp.add_etag()
    return resp.make_conditional(request)
