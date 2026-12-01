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
# English video (ADR-0049): Kokoro-82M voices — a… American, b… British; f woman / m man. A fixed list (no task
# tts_voices): Kho giọng reads a try with `tts_en.sh try` and "Dùng giọng này" sets tts.en.voice; a job picks on Tạo video.
KOKORO_VOICES = ("af_heart", "af_bella", "am_michael", "am_adam", "bf_emma", "bm_george",
                 # ADR-0062: one voice per cartoon character (puppet.json voice_en) — more of Kokoro-82M's own voices
                 "af_nicole", "af_sarah", "af_sky", "af_nova", "am_eric", "am_liam", "am_puck", "bf_isabella", "bm_lewis")
KOKORO_VOICE_RE = re.compile(r"^[ab][fm]_[a-z]{2,20}$")


def tts_dir() -> Path:
    """Where tts_test.sh / tts_ab.py write (same rule as the scripts: data_dir()/_tts_ab)."""
    return data_dir() / "_tts_ab"


CHAR_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,40}$")
IMAGE_EXT = (".png", ".jpg", ".jpeg", ".webp")
