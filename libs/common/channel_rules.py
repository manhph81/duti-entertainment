"""Shared kernel (ADR-0018 §3): rules on a channel profile — pure functions of the profile, no IO.

Owner: catalog (services/catalog/channel.py re-exports these); qa applies them to scripts and captions.
Moved word for word from AI-film-studio studio/channel.py.
"""

from __future__ import annotations

import re
import unicodedata


def _norm(text: str) -> str:
    return unicodedata.normalize("NFC", text or "").lower()


def banned_hits(text: str, profile: dict | None) -> list[str]:
    """words_never found in text (whole words / phrases, case-insensitive)."""
    t = _norm(text)
    return [w for w in (profile or {}).get("voice", {}).get("words_never", [])
            if re.search(r"(?<!\w)" + re.escape(_norm(w)) + r"(?!\w)", t)]


def brand_tags(profile: dict | None) -> list[str]:
    return [h.lstrip("#").lower() for h in (profile or {}).get("hashtags", [])]
