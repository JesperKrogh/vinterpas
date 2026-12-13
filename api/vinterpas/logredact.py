"""Keep secrets that travel in URLs out of the logs (spec 11.5, 11.10). Owner: foundation.

The database only stores hashes of invitation tokens, pairing codes and unsubscribe tokens, but
the links themselves carry them in clear: ``/invite/<token>``, ``/api/invite/<token>``,
``/barn?code=<6 digits>`` and ``/api/email/unsubscribe?t=<token>``. Access logs (werkzeug locally,
gunicorn in production, nginx in front) would otherwise keep them for as long as the logs live.
nginx has its own ``map`` in web/nginx.conf; this module covers the Python side.
"""

from __future__ import annotations

import logging
import re

REDACTED = "[redacted]"

_PATTERNS = (
    # /invite/<token> and /api/invite/<token> (the page and the API lookup)
    (re.compile(r"(/(?:api/)?invite/)[^\s?#\"']+"), r"\g<1>" + REDACTED),
    # the pairing link from the QR code and the unsubscribe link: drop the whole query
    (re.compile(r"(/barn\?)[^\s#\"']*"), r"\g<1>" + REDACTED),
    (re.compile(r"(/api/email/unsubscribe\?)[^\s#\"']*"), r"\g<1>" + REDACTED),
)


def redact(text: str) -> str:
    """``GET /invite/abc123 HTTP/1.1`` -> ``GET /invite/[redacted] HTTP/1.1`` (and the others)."""
    for pattern, repl in _PATTERNS:
        text = pattern.sub(repl, text)
    return text


class RedactFilter(logging.Filter):
    """A logging filter that redacts the rendered message of every record it sees."""

    def filter(self, record: logging.LogRecord) -> bool:
        try:
            msg = record.getMessage()
        except Exception:  # a broken format string is not ours to fix here
            return True
        clean = redact(msg)
        if clean != msg:
            record.msg, record.args = clean, ()
        return True


def install(*logger_names: str) -> None:
    """Add one RedactFilter to each named logger (idempotent: create_app runs many times in tests)."""
    for name in logger_names:
        lg = logging.getLogger(name)
        if not any(isinstance(f, RedactFilter) for f in lg.filters):
            lg.addFilter(RedactFilter())


try:  # gunicorn only exists in the API images, not necessarily where the unit tests run
    from gunicorn.glogging import Logger as _GunicornLogger
except ImportError:  # pragma: no cover
    _GunicornLogger = None

if _GunicornLogger is not None:

    class GunicornLogger(_GunicornLogger):
        """``gunicorn --logger-class vinterpas.logredact.GunicornLogger``: redacted access log."""

        def setup(self, cfg):  # type: ignore[no-untyped-def]
            super().setup(cfg)
            self.access_log.addFilter(RedactFilter())
            self.error_log.addFilter(RedactFilter())
