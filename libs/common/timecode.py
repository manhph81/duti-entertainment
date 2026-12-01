"""Shared kernel (ADR-0018 §3): seconds ↔ "m:ss" as the studio writes and reads them — pure, no IO.

Owner: media (services/media/music_cut.py re-exports these). Moved word for word from AI-film-studio
studio/tools/music_cut.py.
"""

from __future__ import annotations

import re


def parse_time(value: str) -> float:
    """'90' → 90, '1:30' → 90, '1:02:03' → 3723, '1m30s' → 90, '45s' → 45, '2m' → 120."""
    v = value.strip().lower()
    m = re.fullmatch(r"(?:(\d+(?:\.\d+)?)m)?\s*(?:(\d+(?:\.\d+)?)s)?", v)
    if m and (m.group(1) or m.group(2)):
        return float(m.group(1) or 0) * 60 + float(m.group(2) or 0)
    if re.fullmatch(r"\d+(?:\.\d+)?", v):
        return float(v)
    parts = v.split(":")
    if 2 <= len(parts) <= 3 and all(re.fullmatch(r"\d+(?:\.\d+)?", p) for p in parts):
        total = 0.0
        for p in parts:
            total = total * 60 + float(p)
        return total
    raise ValueError(f"Không hiểu thời gian {value!r} — dùng 90, 1:30, 1m30s")


def fmt(sec: float) -> str:
    return f"{int(sec // 60)}:{sec % 60:04.1f}"
