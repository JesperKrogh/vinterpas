"""Web push with VAPID (spec 8): keys, sending, 404/410 cleanup, caps. Owner: notify."""

from __future__ import annotations

from typing import Any


def ensure_vapid_keys(conn: Any) -> tuple[str, str]:
    """(public, private) keys: from env, or generated once and kept in app_setting locally (spec 15)."""
    raise NotImplementedError("push.ensure_vapid_keys: notify owner")


def public_key(conn: Any) -> str | None:
    """The VAPID public key for the browser, or None when push is disabled."""
    raise NotImplementedError("push.public_key: notify owner")


def send(conn: Any, subscription: dict[str, Any], payload: dict[str, Any], *, ttl_s: int = 6 * 3600) -> bool:
    """Send one push; deletes the subscription on 404/410. Returns True on success."""
    raise NotImplementedError("push.send: notify owner")
