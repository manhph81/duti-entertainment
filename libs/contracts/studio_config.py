"""Read side of config/studio.yaml used by more than one service (ADR-0018 §1: reading data goes through libs).

Moved word for word from services/qa/script_timing.py (speaking_rate), services/orchestrator/runner.py (config) and
services/orchestrator/fixes.py (platform_max) — AI-film-studio studio/script_timing.py, gateway/runner.py,
studio/fixes.py — which re-export these names.
"""

from __future__ import annotations

from pathlib import Path

import yaml

from libs.platform import PROJECT_ROOT

PLATFORM_MAX_S = {"tiktok": 600.0, "reels": 90.0, "shorts": 180.0}   # config/studio.yaml platforms.max_s overrides


def config() -> dict:
    return yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8"))


def _platforms_cfg() -> dict:
    try:
        cfg = yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        cfg = {}
    return cfg.get("platforms") or {}


def platform_max() -> dict[str, float]:
    got = _platforms_cfg().get("max_s") or {}
    return {k: float(got.get(k) or v) for k, v in PLATFORM_MAX_S.items()}


# A normal (not Shorts / Reels) video — ADR-0050 §8: a 📖 story longer than the Shorts limit (180 s) goes out as a
# normal video on YouTube / Facebook (still 9:16); TikTok keeps max_s.tiktok. config/studio.yaml platforms.long_max_s.
PLATFORM_LONG_MAX_S = {"youtube": 3600.0, "facebook": 3600.0}
SHORT_KEY = {"youtube": "shorts", "facebook": "reels", "tiktok": "tiktok"}   # publish platform → its max_s key


def platform_long_max() -> dict[str, float]:
    got = _platforms_cfg().get("long_max_s") or {}
    return {k: float(got.get(k) or v) for k, v in PLATFORM_LONG_MAX_S.items()}


def is_long(platform: str, duration_s: float | None, short_max: dict[str, float] | None = None) -> bool:
    """Does `platform` (youtube | facebook | tiktok) take this video as a NORMAL video? True when the platform has a
    normal-video kind and the video is longer than the Shorts limit (ADR-0050: > 180 s; Facebook 91–180 s stays a
    Reel that is too long)."""
    if platform not in PLATFORM_LONG_MAX_S or not duration_s:
        return False
    return float(duration_s) > (short_max or platform_max())["shorts"]


def platform_limit(platform: str, duration_s: float | None) -> tuple[float, bool]:
    """→ (the longest video `platform` takes for a video this long, posted as a normal video?)."""
    short = platform_max()
    if is_long(platform, duration_s, short):
        return platform_long_max()[platform], True
    return short[SHORT_KEY[platform]], False


EN_WORDS_PER_S = 2.5          # tts.en.words_per_s when the config has none (ADR-0049; measured again in the spike)


def speaking_rate(config_path: Path | None = None, language: str = "vi") -> float:
    """tts.syllables_per_s (measured with VieNeu in P0); an English video (ADR-0049): tts.en.words_per_s — words, not
    syllables (libs/common/script_timing.count_units)."""
    cfg = yaml.safe_load((config_path or PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8"))
    if language == "en":
        return float(((cfg["tts"].get("en") or {}).get("words_per_s")) or EN_WORDS_PER_S)
    return float(cfg["tts"]["syllables_per_s"])
