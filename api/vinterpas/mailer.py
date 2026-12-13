"""Outgoing mail over SMTP (Mailpit locally), texts from ``locales/<lang>/email.json``. Owner: notify.

In ``APP_ENV=test`` only addresses matching ``MAIL_ALLOW`` receive mail; the rest is logged and
dropped (spec 15).
"""

from __future__ import annotations

from typing import Any


def render(template: str, locale: str, **vars: Any) -> tuple[str, str, str | None]:
    """(subject, text, html) for a mail template (``email.<template>.*`` keys) in ``locale``."""
    raise NotImplementedError("mailer.render: notify owner")


def send(to: str, subject: str, text: str, html: str | None = None, *, headers: dict[str, str] | None = None) -> bool:
    """Send one mail; returns False when it was blocked by MAIL_ALLOW or SMTP failed (logged)."""
    raise NotImplementedError("mailer.send: notify owner")


def send_template(to: str, template: str, locale: str, **vars: Any) -> bool:
    """render() + send()."""
    raise NotImplementedError("mailer.send_template: notify owner")
