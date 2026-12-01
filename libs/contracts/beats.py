"""Read side of the beat tab (ADR-0018): <data_dir>/_beat/<id>/beat.json and its source file.

Moved word for word from services/beat/beat.py (AI-film-studio studio/tools/beat.py), which re-exports these names;
importing / separating / karaoke stay there.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

from libs.platform.platform import data_dir

ID_RE = re.compile(r"^\d{8}-\d{6}-[0-9a-f]{4}\Z")


class BeatError(ValueError):
    """Bad input / state — shown to the user as-is."""


def root() -> Path:
    return data_dir() / "_beat"


def folder(bid: str) -> Path:
    d = root() / str(bid)
    if not ID_RE.match(str(bid)) or not (d / "beat.json").is_file():
        raise BeatError(f"Không thấy bài {bid!r}")
    return d


def read(bid: str) -> dict:
    return json.loads((folder(bid) / "beat.json").read_text(encoding="utf-8"))


def source_file(d: Path, data: dict) -> Path | None:
    f = d / str(data["source"].get("file") or "")
    return f if data["source"].get("file") and f.is_file() else None


# moved from services.beat.beat (ADR-0018)
MAX_MB = 50


def slug(text: str) -> str:
    import unicodedata
    t = unicodedata.normalize("NFKD", text.replace("đ", "d").replace("Đ", "D"))
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"[^A-Za-z0-9]+", "-", t).strip("-").lower()[:60] or "beat"


MAX_TAKE_MB = 30
