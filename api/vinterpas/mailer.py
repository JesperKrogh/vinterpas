"""Outgoing mail over SMTP (Mailpit locally), texts from ``locales/<lang>/email.json``. Owner: notify.

Why it looks like this:

* Every mail is multipart (plain text + simple HTML) and built from i18n keys
  ``email.<template>.subject`` / ``.body`` / optional ``.cta``; a body is paragraphs split by a blank
  line, and a paragraph that is exactly ``{lines}`` becomes a list from the ``lines`` variable.
  No UI text is hard-coded here (CLAUDE.md section 9).
* In ``APP_ENV=test`` only addresses matching ``MAIL_ALLOW`` receive mail; the rest is logged and
  dropped (spec 15). Locally everything goes to Mailpit; in production there is no filter.
* We store no e-mail addresses (ADR-005). For reminders the address is looked up at send time from
  the main site's user API (``USERS_API_URL`` + service token) and never kept.
* The unsubscribe link carries an HMAC-signed family id, so it works without login and can't be
  guessed. The signing key lives in ``app_setting`` (generated once), so the API and the worker agree.
"""

from __future__ import annotations

import base64
import fnmatch
import hashlib
import hmac
import html
import json
import logging
import secrets
import smtplib
import ssl
import urllib.error
import urllib.request
import uuid
from email.message import EmailMessage
from email.utils import formatdate, make_msgid, parseaddr
from typing import Any

from psycopg.types.json import Jsonb

from vinterpas import db, i18n
from vinterpas.config import Settings

log = logging.getLogger(__name__)

SMTP_TIMEOUT_S = 10
_KEY_SETTING = "mail_signing_key"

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


# ── Rendering ────────────────────────────────────────────────────────────────

_STYLE = (
    "font-family:Inter,Helvetica,Arial,sans-serif;color:#0b1f3a;line-height:1.5;"
    "max-width:560px;margin:0 auto;padding:16px"
)
_BUTTON = (
    "display:inline-block;background:#1a56db;color:#ffffff;text-decoration:none;font-weight:600;"
    "padding:12px 22px;border-radius:12px"
)


def render(template: str, locale: str, **vars: Any) -> tuple[str, str, str | None]:
    """(subject, text, html) for a mail template (``email.<template>.*`` keys) in ``locale``.

    ``vars`` fill ``{placeholders}``. Special variables: ``url`` (shown as a button with the
    ``.cta`` text, when the template has one), ``lines`` (list of strings for a ``{lines}``
    paragraph) and ``unsubscribe_url`` (adds the unsubscribe link to the footer)."""
    scalars = {k: v for k, v in vars.items() if not isinstance(v, list)}
    lines: list[str] = list(vars.get("lines") or [])
    t = i18n.t
    subject = t(locale, f"email.{template}.subject", **scalars)
    body = t(locale, f"email.{template}.body", **scalars)
    cta = t(locale, f"email.{template}.cta", **scalars) if i18n.has(locale, f"email.{template}.cta") else None
    url = vars.get("url")
    unsub = vars.get("unsubscribe_url")
    greeting = t(locale, "email.greeting", name=vars["name"]) if vars.get("name") else t(locale, "email.greeting_plain")
    signature = t(locale, "email.signature")
    footer = t(locale, "email.footer")

    paragraphs = [p.strip() for p in body.split("\n\n") if p.strip()]
    text_parts = [greeting]
    html_parts = [f"<p>{html.escape(greeting)}</p>"]
    for p in paragraphs:
        if p == "{lines}":
            if lines:
                text_parts.append("\n".join(f"- {x}" for x in lines))
                html_parts.append("<ul>" + "".join(f"<li>{html.escape(x)}</li>" for x in lines) + "</ul>")
            continue
        text_parts.append(p)
        html_parts.append("<p>" + html.escape(p).replace("\n", "<br>") + "</p>")
    if url and cta:
        text_parts.append(f"{cta}: {url}")
        html_parts.append(
            f'<p><a href="{html.escape(str(url), quote=True)}" style="{_BUTTON}">{html.escape(cta)}</a></p>'
        )
    elif url:
        text_parts.append(str(url))
    text_parts.append(signature)
    html_parts.append("<p>" + html.escape(signature).replace("\n", "<br>") + "</p>")

    small = [footer]
    html_small = [html.escape(footer)]
    if unsub:
        label = t(locale, "email.unsubscribe")
        small.append(f"{label}: {unsub}")
        html_small.append(
            f'<a href="{html.escape(str(unsub), quote=True)}" style="color:#5a6b85">{html.escape(label)}</a>'
        )
    text = "\n\n".join(text_parts) + "\n\n-- \n" + "\n".join(small) + "\n"
    page = (
        f'<!doctype html><html lang="{html.escape(locale)}"><body style="margin:0;background:#f4f7fb">'
        f'<div style="{_STYLE}">{"".join(html_parts)}'
        f'<p style="font-size:13px;color:#5a6b85">{"<br>".join(html_small)}</p></div></body></html>'
    )
    return subject, text, page


# ── Sending ──────────────────────────────────────────────────────────────────


def _allowed(settings: Settings, to: str) -> bool:
    """Test environment: only whitelisted addresses (``*@example.com`` works); otherwise everything."""
    if settings.app_env != "test":
        return True
    addr = parseaddr(to)[1].lower()
    patterns = [p.strip().lower() for p in settings.mail_allow.split(",") if p.strip()]
    return any(fnmatch.fnmatchcase(addr, p) for p in patterns)


def _deliver(settings: Settings, msg: EmailMessage) -> None:
    """One SMTP conversation. Separate so tests can replace it."""
    if settings.smtp_security == "ssl":
        smtp: smtplib.SMTP = smtplib.SMTP_SSL(
            settings.smtp_host, settings.smtp_port, timeout=SMTP_TIMEOUT_S, context=ssl.create_default_context()
        )
    else:
        smtp = smtplib.SMTP(settings.smtp_host, settings.smtp_port, timeout=SMTP_TIMEOUT_S)
    with smtp:
        if settings.smtp_security == "starttls":
            smtp.starttls(context=ssl.create_default_context())
        if settings.smtp_user:
            smtp.login(settings.smtp_user, settings.smtp_password)
        smtp.send_message(msg)


def send(to: str, subject: str, text: str, html: str | None = None, *, headers: dict[str, str] | None = None) -> bool:
    """Send one mail; returns False when it was blocked by MAIL_ALLOW or SMTP failed (logged).

    Never raises for delivery problems: a mail glitch must not fail a request or stop the worker.
    The address is deliberately not written to the log (privacy)."""
    s = _settings()
    if not _allowed(s, to):
        log.info("mail to a non-whitelisted address dropped (APP_ENV=test): %r", subject)
        return False
    msg = EmailMessage()
    msg["From"] = s.mail_from
    msg["To"] = to
    msg["Subject"] = subject
    msg["Date"] = formatdate(localtime=False)
    msg["Message-ID"] = make_msgid(domain="vinterpas")
    if s.mail_reply_to:
        msg["Reply-To"] = s.mail_reply_to
    for k, v in (headers or {}).items():
        msg[k] = v
    msg.set_content(text)
    if html:
        msg.add_alternative(html, subtype="html")
    try:
        _deliver(s, msg)
    except OSError, smtplib.SMTPException:
        log.exception("sending mail failed: %r", subject)
        return False
    return True


def send_template(to: str, template: str, locale: str, **vars: Any) -> bool:
    """render() + send(); an ``unsubscribe_url`` also becomes the List-Unsubscribe header."""
    subject, text, page = render(template, locale, **vars)
    headers = {}
    if vars.get("unsubscribe_url"):
        headers["List-Unsubscribe"] = f"<{vars['unsubscribe_url']}>"
    return send(to, subject, text, page, headers=headers)


def send_invitation(to: str, url: str, *, locale: str = "da") -> bool:
    """The invitation to the pilot (ADR-005): a link to ``/invite/<token>``."""
    return send_template(to, "invitation", locale, url=url)


def send_coparent_invite(to: str, url: str, *, inviter: str, locale: str = "da") -> bool:
    """A parent invites the other parent into the family."""
    return send_template(to, "coparent", locale, url=url, inviter=inviter)


# ── Recipients: e-mail is looked up, never stored (ADR-005) ──────────────────


def resolve_email(user_id: str) -> str | None:
    """The e-mail of a main-site user, or None.

    Production/test: ``GET {USERS_API_URL}/users/{id}`` with the service token (login contract
    section 4). Local dev (AUTH_MODE=dev, no USERS_API_URL): the seed persona with that user id."""
    s = _settings()
    if s.users_api_url:
        if not s.users_api_url.startswith(("https://", "http://")):
            log.error("USERS_API_URL must be http(s)")
            return None
        req = urllib.request.Request(  # noqa: S310 - scheme checked above
            f"{s.users_api_url.rstrip('/')}/users/{user_id}",
            headers={"Authorization": f"Bearer {s.users_api_token}", "Accept": "application/json"},
        )
        try:
            with urllib.request.urlopen(req, timeout=SMTP_TIMEOUT_S) as r:  # noqa: S310
                data = json.load(r)
        except urllib.error.URLError, OSError, ValueError:
            log.warning("user lookup failed for %s", user_id)
            return None
        email = data.get("email") if isinstance(data, dict) else None
        return email if isinstance(email, str) and "@" in email else None
    if s.dev_login_enabled:
        from vinterpas import seed

        for persona in seed.PERSONAS.values():
            if str(persona.get("user_id")) == str(user_id):
                return persona.get("email")
    return None


# ── Unsubscribe token ────────────────────────────────────────────────────────


def _key(conn: Any) -> bytes:
    row = db.one(conn, "SELECT value FROM app_setting WHERE key = %s", (_KEY_SETTING,))
    if row is None:
        # ON CONFLICT DO NOTHING + re-read: two processes starting at once end up with the same key.
        db.execute(
            conn,
            "INSERT INTO app_setting (key, value) VALUES (%s, %s) ON CONFLICT DO NOTHING",
            (_KEY_SETTING, Jsonb({"k": secrets.token_hex(32)})),
        )
        row = db.one(conn, "SELECT value FROM app_setting WHERE key = %s", (_KEY_SETTING,))
    return bytes.fromhex(row["value"]["k"])


def _b64(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def unsubscribe_token(conn: Any, family_id: str) -> str:
    """A signed token for the Monday-mail unsubscribe link (no expiry: an old mail must still work)."""
    fid = uuid.UUID(str(family_id)).bytes
    mac = hmac.new(_key(conn), b"unsubscribe:" + fid, hashlib.sha256).digest()[:16]
    return _b64(fid) + "." + _b64(mac)


def verify_unsubscribe_token(conn: Any, token: str) -> str | None:
    """The family id a valid token belongs to, else None (constant-time comparison)."""
    try:
        fid_part, mac_part = token.split(".", 1)
        pad = lambda v: v + "=" * (-len(v) % 4)  # noqa: E731
        fid = base64.urlsafe_b64decode(pad(fid_part))
        mac = base64.urlsafe_b64decode(pad(mac_part))
        family_id = str(uuid.UUID(bytes=fid))
    except ValueError:
        return None
    good = hmac.new(_key(conn), b"unsubscribe:" + fid, hashlib.sha256).digest()[:16]
    return family_id if hmac.compare_digest(mac, good) else None


def app_url(path: str = "/") -> str:
    """Absolute link into the app (PUBLIC_BASE_URL), for buttons in mails."""
    return _settings().public_origin + path


def unsubscribe_url(conn: Any, family_id: str) -> str:
    """Absolute link to the one-click unsubscribe page served by ``routes/push_routes.py``."""
    return f"{_settings().public_origin}/api/email/unsubscribe?t={unsubscribe_token(conn, family_id)}"
