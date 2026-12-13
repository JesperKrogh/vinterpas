"""DB reads → scoring → payloads for Home, the chart and badges. Owner: scoring.

Stubs with the agreed signatures (build contract 5 and 5.1). ``principal`` is ``auth.Principal``;
``today`` comes from ``clock.today()`` (never compute it here).
"""

from __future__ import annotations

from datetime import date
from typing import Any


def home_payload(conn: Any, principal: Any, today: date) -> dict[str, Any]:
    """The ``/api/home`` payload (contract 5.1) for a guardian, child or youth.

    For a child, ``sailors`` holds only the child (``is_viewer: true``) and ``others`` the rest of the
    family as dots (spec 2.5). Youth with ``shares_with_family=false`` are invisible to the family."""
    raise NotImplementedError("stats.home_payload: scoring owner")


def chart_payload(conn: Any, principal: Any, today: date) -> dict[str, Any]:
    """The ``/api/chart`` payload: route, ports (reached or not), club distance (R5), the family's own
    contribution (only for that family) and nm per week."""
    raise NotImplementedError("stats.chart_payload: scoring owner")


def badges_payload(conn: Any, principal: Any) -> dict[str, Any]:
    """The ``/api/badges`` payload: earned badges (sailor + family) and ``locked_count``, no criteria (S7)."""
    raise NotImplementedError("stats.badges_payload: scoring owner")
