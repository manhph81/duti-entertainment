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


# English video (ADR-0049): the spoken length is counted in WORDS ("don't" = 1), read at tts.en.words_per_s
LANGS = ("vi", "en")
_EN_WORD = re.compile(r"[0-9A-Za-zÀ-ỹĐđ]+(?:['’][A-Za-z]+)*")


def count_words(text: str) -> int:
    return len(_EN_WORD.findall(_TAG.sub(" ", text)))


def brief_language(brief: dict | None) -> str:
    """brief.language of a job: "vi" (default, also for an unknown value) or "en"."""
    lang = str((brief if isinstance(brief, dict) else {}).get("language") or "vi")
    return lang if lang in LANGS else "vi"


def count_units(text: str, language: str = "vi") -> int:
    """What the speaking rate counts: words for an English video, syllables for a Vietnamese one."""
    return count_words(text) if language == "en" else count_syllables(text)


def assign_timings(sections: list[dict[str, Any]], rate: float, gap_s: float = 0.25, language: str = "vi") -> float:
    """Fill start_s/end_s on each section in place; return total duration."""
    t = 0.0
    for i, sec in enumerate(sections):
        dur = count_units(sec["narration"], language) / rate
        sec["start_s"] = round(t, 2)
        t += dur
        sec["end_s"] = round(t, 2)
        if i < len(sections) - 1:
            t += gap_s
    return round(t, 2)


# A cartoon (pipelines/animation.yaml) is longer than its voices: every scene starts LEAD_IN before its first line and
# ends TAIL after the last (studio/puppet.py: 0.5 + 0.8 s); a scene holds about LINES_PER_SCENE lines (job 0032: 9 lines,
# 2 scenes → 61.9 s video for 57.4 s of voice + 2.0 s of pauses).
SCENE_IN_OUT_S = 1.3
LINES_PER_SCENE = 6


def is_dialogue(script: dict | None = None, brief: dict | None = None) -> bool:
    """A cartoon episode: the brief says pipeline animation, or the script has a cast (a dialogue)."""
    return (brief or {}).get("pipeline") == "animation" or bool((script or {}).get("cast"))


def scene_overhead(n_lines: int) -> float:
    """Seconds a cartoon adds around its lines: the scenes' lead-in + tail."""
    return round(SCENE_IN_OUT_S * max(1, round(n_lines / LINES_PER_SCENE)), 2)


# A cartoon's line is read longer than its syllables at tts.syllables_per_s: 77 lines of jobs 0056–0059 (the voices'
# silence at the ends already cut, services/media/anim_job.trim_edges) came to ~0.3 s a line more — a breath, the last
# word drawn out; short lines most. Every cartoon was ~10–20 % over its brief and failed the render QA's length.
LINE_EXTRA_S = 0.3


def cartoon_overhead(n_lines: int) -> float:
    """Seconds a cartoon's real length has over its syllables read at the speaking rate (+ the pauses between lines):
    the scenes' lead-in + tail (scene_overhead) and LINE_EXTRA_S for every line."""
    return round(scene_overhead(n_lines) + LINE_EXTRA_S * n_lines, 2)


def check_length(total_s: float, target_s: float, tolerance: float = 0.10) -> tuple[bool, str]:
    lo, hi = target_s * (1 - tolerance), target_s * (1 + tolerance)
    ok = lo <= total_s <= hi
    return ok, f"{total_s:.1f}s (mục tiêu {target_s:.0f}s, cho phép {lo:.0f}–{hi:.0f}s)"


def curiosity_gaps(sections: list[dict[str, Any]]) -> list[float]:
    """Seconds between consecutive curiosity beats (including the hook at 0)."""
    beats = [s["start_s"] for s in sections if s.get("curiosity_beat") or s["kind"] == "hook"]
    return [round(b - a, 2) for a, b in zip(beats, beats[1:])]
