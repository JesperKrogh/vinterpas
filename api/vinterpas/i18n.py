"""Server-side translations (ADR-012): ``locales/<lang>/<area>.json`` merged per language.

File format (shared with the web app and ``scripts/check-i18n.mjs``): the file name is the area
and the first key segment. Inside, keys are nested objects and/or dotted keys, so
``locales/da/home.json`` with ``{"joker": {"ready": "Klar"}}`` defines ``home.joker.ready``.
A file whose only top-level key is its own area name (``{"home": {...}}``) is unwrapped.
Placeholders are ``{name}``. Plurals, as in web/src/i18n.ts: inline ``{n|# uge|# uger}`` (first form
when n == 1, ``#`` = n) or ``one``/``other`` children chosen by ``count``.
"""

from __future__ import annotations

import json
import logging
import re
import threading
from pathlib import Path
from typing import Any

log = logging.getLogger(__name__)

LOCALES = ("da", "en")
DEFAULT_LOCALE = "da"
_PLACEHOLDER = re.compile(r"\{(\w+)\}")
_PLURAL = re.compile(r"\{(\w+)\|([^|{}]*)\|([^{}]*)\}")

_lock = threading.Lock()
_dir: Path | None = None
_cache: dict[str, dict[str, str]] = {}
_stamp: dict[str, float] = {}


def configure(locales_dir: Path) -> None:
    global _dir
    with _lock:
        _dir = Path(locales_dir)
        _cache.clear()
        _stamp.clear()


def flatten(obj: Any, prefix: str = "") -> dict[str, str]:
    """Nested dict → ``{"a.b.c": "text"}``. Non-string leaves are ignored."""
    out: dict[str, str] = {}
    if isinstance(obj, dict):
        for k, v in obj.items():
            key = f"{prefix}.{k}" if prefix else str(k)
            if isinstance(v, dict):
                out.update(flatten(v, key))
            elif isinstance(v, str):
                out[key] = v
    return out


def _load_locale(lang: str) -> dict[str, str]:
    base = (_dir or Path("locales")) / lang
    merged: dict[str, str] = {}
    if not base.is_dir():
        return merged
    for f in sorted(base.glob("*.json")):
        area = f.stem
        try:
            data = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            log.error("cannot read %s: %s", f, exc)
            continue
        if isinstance(data, dict) and list(data.keys()) == [area] and isinstance(data[area], dict):
            data = data[area]
        merged.update(flatten(data, area))
    return merged


def _signature(lang: str) -> float:
    base = (_dir or Path("locales")) / lang
    try:
        return sum(p.stat().st_mtime for p in base.glob("*.json")) + len(list(base.glob("*.json")))
    except OSError:
        return 0.0


def messages(lang: str) -> dict[str, str]:
    """All keys of one language (reloaded when a file changes, so dev edits show at once)."""
    lang = lang if lang in LOCALES else DEFAULT_LOCALE
    sig = _signature(lang)
    with _lock:
        if lang not in _cache or _stamp.get(lang) != sig:
            _cache[lang] = _load_locale(lang)
            _stamp[lang] = sig
        return _cache[lang]


def has(lang: str, key: str) -> bool:
    return key in messages(lang)


def t(locale: str | None, key: str, **vars: Any) -> str:
    """Translate ``key`` into ``locale`` (falls back to Danish, then to the key itself)."""
    lang = locale if locale in LOCALES else DEFAULT_LOCALE
    msgs = messages(lang)
    text = None
    if "count" in vars:
        plural = "one" if vars["count"] == 1 else "other"
        text = msgs.get(f"{key}.{plural}")
    if text is None:
        text = msgs.get(key)
    if text is None and lang != DEFAULT_LOCALE:
        return t(DEFAULT_LOCALE, key, **vars)
    if text is None:
        log.warning("missing i18n key %s (%s)", key, lang)
        return key

    def plural(m: re.Match[str]) -> str:
        if m.group(1) not in vars:
            return m.group(0)
        n = vars[m.group(1)]
        return (m.group(2) if n == 1 else m.group(3)).replace("#", str(n))

    text = _PLURAL.sub(plural, text)
    return _PLACEHOLDER.sub(lambda m: str(vars.get(m.group(1), m.group(0))), text)


def negotiate(*candidates: str | None, accept_language: str | None = None) -> str:
    """First valid locale among ``candidates`` (family locale, cookie), then Accept-Language, then da.

    Spec section 9: family's locale, then Accept-Language, otherwise Danish."""
    for c in candidates:
        if c in LOCALES:
            return c  # type: ignore[return-value]
    if accept_language:
        best: tuple[float, str] | None = None
        for part in accept_language.split(","):
            bits = part.strip().split(";")
            tag = bits[0].strip().lower()[:2]
            q = 1.0
            for b in bits[1:]:
                b = b.strip()
                if b.startswith("q="):
                    try:
                        q = float(b[2:])
                    except ValueError:
                        q = 0.0
            if tag in LOCALES and (best is None or q > best[0]):
                best = (q, tag)
        if best:
            return best[1]
    return DEFAULT_LOCALE
