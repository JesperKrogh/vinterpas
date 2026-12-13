"""Training content from ``content/pas.json`` (spec 1c-1d), editable by trainers without a deploy.

The file is re-read when it changes on disk, so a corrected text shows without a restart.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

_lock = threading.Lock()
_path: Path | None = None
_cached: tuple[float, dict[str, Any]] | None = None


def configure(content_dir: Path) -> None:
    global _path, _cached
    with _lock:
        _path = Path(content_dir) / "pas.json"
        _cached = None


def get() -> dict[str, Any]:
    """The whole content document (as in the file)."""
    global _cached
    path = _path or Path("content/pas.json")
    mtime = path.stat().st_mtime
    with _lock:
        if _cached is None or _cached[0] != mtime:
            _cached = (mtime, json.loads(path.read_text(encoding="utf-8")))
        return _cached[1]


def exercise(pas: str, exercise_id: str) -> dict[str, Any] | None:
    """One station of pas A or B by id, or None."""
    p = get().get("pas", {}).get(pas.upper())
    if not p:
        return None
    for ex in p.get("exercises", []):
        if ex.get("id") == exercise_id:
            return ex
    return None
