"""Shared kernel (ADR-0018 §3): narration timing from Vietnamese syllable counts — pure functions, no IO.

Vietnamese writes one syllable per space-separated token, so a token count is a good proxy for spoken length. The
speaking rate (config tts.syllables_per_s) is read by libs/contracts/studio_config.speaking_rate. Owner: qa
(services/qa/script_timing.py re-exports these). Moved word for word from AI-film-studio studio/script_timing.py.
"""

from __future__ import annotations

import re
from typing import Any

_TAG = re.compile(r"\[[^\]]*\]")          # VieNeu emotion tags like [cười]
_WORD = re.compile(r"[0-9A-Za-zÀ-ỹĐđ]+")


def count_syllables(text: str) -> int:
    return len(_WORD.findall(_TAG.sub(" ", text)))


def assign_timings(sections: list[dict[str, Any]], rate: float, gap_s: float = 0.25) -> float:
    """Fill start_s/end_s on each section in place; return total duration."""
    t = 0.0
    for i, sec in enumerate(sections):
        dur = count_syllables(sec["narration"]) / rate
        sec["start_s"] = round(t, 2)
        t += dur
        sec["end_s"] = round(t, 2)
        if i < len(sections) - 1:
            t += gap_s
    return round(t, 2)


def check_length(total_s: float, target_s: float, tolerance: float = 0.10) -> tuple[bool, str]:
    lo, hi = target_s * (1 - tolerance), target_s * (1 + tolerance)
    ok = lo <= total_s <= hi
    return ok, f"{total_s:.1f}s (mục tiêu {target_s:.0f}s, cho phép {lo:.0f}–{hi:.0f}s)"


def curiosity_gaps(sections: list[dict[str, Any]]) -> list[float]:
    """Seconds between consecutive curiosity beats (including the hook at 0)."""
    beats = [s["start_s"] for s in sections if s.get("curiosity_beat") or s["kind"] == "hook"]
    return [round(b - a, 2) for a, b in zip(beats, beats[1:])]
