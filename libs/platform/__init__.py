"""AI Film Studio — tools and persistence for the local video pipeline."""

import os
from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]

# Per-machine settings that may live in .env (AGENTS.md rule 4.6). Only these names are copied into
# os.environ — never secrets (those are read on demand with libs.platform.env.get_secret).
MACHINE_KEYS = ("TTS_DEVICE", "TTS_PROVIDER", "STUDIO_DATA_DIR", "STUDIO_FONT", "IMAGE_LOW_RAM", "STUDIO_MUSIC_DIR",
                "STUDIO_MAX_VIDEOS_PER_DAY",
                "STUDIO_MODEL_LANE_SLOTS",       # model calls at once on the `model` lane (ADR-0054; default 2, 0 = off)
                # ports of the native Temporal dev server (ADR-0001; DUTI_ORCHESTRATOR gone with ADR-0030)
                "DUTI_TEMPORAL_PORT", "DUTI_TEMPORAL_UI_PORT",
                # optional remote Temporal endpoint for a local worker; API key stays in get_secret
                "TEMPORAL_ADDRESS", "TEMPORAL_NAMESPACE",
                # service processes the gateway starts (ADR-0024; config/services.yaml is the default)
                "DUTI_SERVICES_REMOTE",
                # which UI /ui/ serves: legacy (ui/, default) or expo (apps/app/dist) — PLAN U0, ADR-0010 §4
                "DUTI_UI_APP")


def daily_limit() -> int | None:
    """Videos the runner may START per day: STUDIO_MAX_VIDEOS_PER_DAY in .env. Empty / unset / 0 / not a number → None
    = no limit (decision 2026-11-23: the old fixed 3/day from config/studio.yaml is gone)."""
    raw = os.environ.get("STUDIO_MAX_VIDEOS_PER_DAY", "").strip()
    try:
        n = int(raw)
    except ValueError:
        return None
    return n if n > 0 else None


def daily_limit_warning() -> str | None:
    """A value daily_limit() silently reads as "no limit" although it was surely meant as a number (shown by
    `make doctor` and when the gateway starts). Empty and 0 are the documented "no limit" → no warning."""
    raw = os.environ.get("STUDIO_MAX_VIDEOS_PER_DAY", "").strip()
    if not raw or raw == "0":
        return None
    try:
        if int(raw) > 0:
            return None
    except ValueError:
        pass
    return (f"STUDIO_MAX_VIDEOS_PER_DAY={raw!r} không phải số nguyên dương → đang chạy KHÔNG giới hạn video/ngày. "
            "Đặt số video/ngày (vd 3), hoặc để trống / 0 nếu muốn không giới hạn.")


def load_machine_env(path: Path | None = None, environ: "os._Environ[str] | dict[str, str] | None" = None) -> dict[str, str]:
    """Copy MACHINE_KEYS from .env into the environment without overriding values already set.

    Empty values (`STUDIO_DATA_DIR=` in .env.example) are ignored. Returns the keys that were applied.
    DUTI_DOTENV=0 (tests and the processes they start): this machine's .env is not read (libs/platform/env.py).
    """
    if path is None and os.environ.get("DUTI_DOTENV") == "0":
        return {}
    path = path or PROJECT_ROOT / ".env"
    environ = os.environ if environ is None else environ
    applied: dict[str, str] = {}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return applied
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip("'\"")
        if key in MACHINE_KEYS and value and not environ.get(key):
            environ[key] = value
            applied[key] = value
    return applied


load_machine_env()
