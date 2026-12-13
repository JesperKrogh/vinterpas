"""Web push with VAPID (spec 8): keys, sending, 404/410 cleanup. Owner: notify.

Why it looks like this:

* No third-party SDK: standard Web Push through ``pywebpush`` with our own VAPID keys.
* Keys come from the environment. Locally (``APP_ENV`` local/test) with ``PUSH_ENABLED=true`` and no
  keys they are generated once and kept in ``app_setting`` (spec 15); in production missing keys are
  an error, because a key silently regenerated would orphan every subscription.
* Payloads are generic and never contain a child's name (spec 8). The caps (2 per week, quiet
  hours, ...) live in ``reminders.py``; this module only delivers.
* A subscription that answers 404 or 410 is gone for good and is deleted at once.
"""

from __future__ import annotations

import base64
import json
import logging
from typing import Any

from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from psycopg.types.json import Jsonb

from vinterpas import clock, db
from vinterpas.config import Settings

log = logging.getLogger(__name__)

TTL_S = 6 * 3600
_SETTING = "vapid_keys"

_configured: Settings | None = None


def configure(settings: Settings) -> None:
    """Use these settings outside a Flask request (the worker, tests)."""
    global _configured
    _configured = settings


def _settings() -> Settings:
    try:
        from flask import current_app

        return current_app.config["SETTINGS"]
    except RuntimeError, KeyError:
        return _configured or Settings.from_env()


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def generate_keys() -> tuple[str, str]:
    """A fresh VAPID pair as (public, private): URL-safe base64 of the uncompressed point and of the raw secret."""
    key = ec.generate_private_key(ec.SECP256R1())
    public = key.public_key().public_bytes(serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint)
    private = key.private_numbers().private_value.to_bytes(32, "big")
    return _b64(public), _b64(private)


def ensure_vapid_keys(conn: Any) -> tuple[str, str] | None:
    """(public, private) keys: from env, or generated once and kept in app_setting locally (spec 15).

    None when push is disabled, or when production has no keys (logged as an error)."""
    s = _settings()
    if not s.push_enabled:
        return None
    if s.vapid_public_key and s.vapid_private_key:
        return s.vapid_public_key, s.vapid_private_key
    if s.is_prod:
        log.error("PUSH_ENABLED but VAPID_PUBLIC_KEY / VAPID_PRIVATE_KEY are not set; push is off")
        return None
    row = db.one(conn, "SELECT value FROM app_setting WHERE key = %s", (_SETTING,))
    if row is None:
        public, private = generate_keys()
        # DO NOTHING + re-read: if the API and the worker start together they still agree on one pair.
        db.execute(
            conn,
            "INSERT INTO app_setting (key, value) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (_SETTING, Jsonb({"public": public, "private": private})),
        )
        row = db.one(conn, "SELECT value FROM app_setting WHERE key = %s", (_SETTING,))
        log.info("generated local VAPID keys")
    return row["value"]["public"], row["value"]["private"]


def public_key(conn: Any) -> str | None:
    """The VAPID public key for the browser, or None when push is disabled."""
    keys = ensure_vapid_keys(conn)
    return keys[0] if keys else None


def _webpush(**kwargs: Any) -> Any:
    """pywebpush call, separate so tests can replace the network."""
    from pywebpush import webpush

    return webpush(**kwargs)


def send(conn: Any, subscription: dict[str, Any], payload: dict[str, Any], *, ttl_s: int = TTL_S) -> bool:
    """Send one push; deletes the subscription on 404/410. Returns True on success.

    ``subscription`` is a ``push_subscription`` row (``id``, ``endpoint``, ``p256dh``, ``auth``).
    Other failures (network, 5xx, 429) keep the subscription and return False; the caller simply
    doesn't log a notification, so the next run may try again within the caps."""
    from .routes.push_routes import _is_push_service

    if not _is_push_service(subscription["endpoint"]):
        return False  # SSRF guard: never POST to anything but a browser push service
    keys = ensure_vapid_keys(conn)
    if keys is None:
        return False
    from pywebpush import WebPushException

    try:
        _webpush(
            subscription_info={
                "endpoint": subscription["endpoint"],
                "keys": {"p256dh": subscription["p256dh"], "auth": subscription["auth"]},
            },
            data=json.dumps(payload, ensure_ascii=False),
            vapid_private_key=keys[1],
            vapid_claims={"sub": _settings().vapid_subject},
            ttl=ttl_s,
            timeout=10,
        )
    except WebPushException as exc:
        status = getattr(exc.response, "status_code", None)
        if status in (404, 410):
            db.execute(conn, "DELETE FROM push_subscription WHERE id = %s", (subscription["id"],))
            log.info("push subscription gone (%s), deleted", status)
        else:
            log.warning("push failed (status %s)", status)
        return False
    except OSError:
        log.warning("push failed: network error")
        return False
    db.execute(
        conn, "UPDATE push_subscription SET last_success_at = %s WHERE id = %s", (clock.wall_now(), subscription["id"])
    )
    return True
