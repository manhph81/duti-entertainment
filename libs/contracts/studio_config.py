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


def platform_max() -> dict[str, float]:
    try:
        cfg = yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        cfg = {}
    got = (cfg.get("platforms") or {}).get("max_s") or {}
    return {k: float(got.get(k) or v) for k, v in PLATFORM_MAX_S.items()}


def speaking_rate(config_path: Path | None = None) -> float:
    """tts.syllables_per_s (measured with VieNeu in P0)."""
    cfg = yaml.safe_load((config_path or PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8"))
    return float(cfg["tts"]["syllables_per_s"])
