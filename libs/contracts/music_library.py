"""Read side of the common music library (ADR-0018): where it is and which tracks it has.

Moved word for word from services/catalog/music_suggest.py (and AUDIO_EXT from services/media/music_cut.py) —
AI-film-studio studio/tools/music_suggest.py, music_cut.py — which re-export these names. Picking the best window,
previews and cuts stay in catalog / media. `Suggestion` (the window music_suggest.suggest picks) moved here too, word
for word, because it crosses the catalog RPC (ADR-0024).
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path

import yaml

from libs.common.timecode import fmt
from libs.platform import PROJECT_ROOT

AUDIO_EXT = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg")
DEFAULT_LIBRARY = "library/music"


def library_dir() -> Path:
    """Common music library shared by every job: env STUDIO_MUSIC_DIR > config music.library_dir > library/music.

    Relative paths are from the project root. Jobs never read each other's folders: when a track is
    used, music_cut copies it into that job (assets/music/music_source.*) so the job stays reproducible.
    """
    raw = os.environ.get("STUDIO_MUSIC_DIR")
    if not raw:
        try:
            cfg = yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}
        except OSError:
            cfg = {}
        raw = (cfg.get("music") or {}).get("library_dir") or DEFAULT_LIBRARY
    p = Path(raw).expanduser()
    return p if p.is_absolute() else PROJECT_ROOT / p


def library() -> list[Path]:
    """Tracks in the common library, newest first (a file just sent on LINE is #1)."""
    lib = library_dir()
    if not lib.is_dir():
        return []
    files = [p for p in lib.iterdir() if p.is_file() and p.suffix.lower() in AUDIO_EXT and not p.name.startswith(".")]
    return sorted(files, key=lambda p: (-p.stat().st_mtime, p.name))


def display_name(p: Path) -> str:
    return p.name


@dataclass
class Suggestion:
    src: Path
    total_s: float
    from_s: float
    length_s: float
    reason: str

    def label(self) -> str:
        return f"{fmt(self.from_s)[:-2]} → {fmt(self.from_s + self.length_s)[:-2]} ({self.length_s:.0f}s)"
