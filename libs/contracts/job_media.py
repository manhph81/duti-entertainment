"""Read side of a job's timing (ADR-0018): how long the video is / may be, how far the voice may be sped up.

Moved word for word from services/media/music_cut.py, compose.py, voice_speed.py (AI-film-studio studio/tools/…),
which re-export these names.
"""

from __future__ import annotations

from pathlib import Path

from libs.platform.env import load_json

DURATION_TOLERANCE = 0.10   # same ±10 % as the script QA (qa_script rule 4); 60 s brief → 54–66 s (SPEC P0/P1)
MIN_FACTOR, MAX_FACTOR = 0.8, 1.3        # beyond ~1.3 speech sounds rushed / chipmunk-like even with atempo


def video_length(job: Path) -> float:
    edit = job / "edit_decisions.json"
    if edit.is_file():
        return float(load_json(edit)["duration_s"])
    return float(load_json(job / "script.json")["duration_s"]) + 1.0


def duration_window(job: Path) -> tuple[float, float]:
    """Accepted final.mp4 length: brief.duration_s ±10 % (LINE accepts 15–180 s videos)."""
    brief_f = job / "brief.json"
    target = float(load_json(brief_f).get("duration_s") or 60) if brief_f.is_file() else 60.0
    return round(target * (1 - DURATION_TOLERANCE), 1), round(target * (1 + DURATION_TOLERANCE), 1)
