"""What a UI task request may contain (ADR-0018): the error shown as-is, the TTS providers / voice names / character
ids / image types the whitelist accepts, and where TTS samples land.

Moved word for word from services/orchestrator/tasks.py (AI-film-studio gateway/tasks.py), which re-exports these
names; the whitelist of kinds, building argv and running tasks stay there.
"""

from __future__ import annotations

import re
from pathlib import Path

from libs.platform.platform import data_dir


class TaskError(ValueError):
    """Bad kind/params — shown to the user as-is (HTTP 400/409)."""


TTS_PROVIDERS = ("vieneu", "zerotts")
VOICE_RE = re.compile(r"^[\w][\w .'-]{0,39}$")                  # VieNeu "Trúc Ly", ZeroTTS "maichi" (\w = Unicode)


def tts_dir() -> Path:
    """Where tts_test.sh / tts_ab.py write (same rule as the scripts: data_dir()/_tts_ab)."""
    return data_dir() / "_tts_ab"


CHAR_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
