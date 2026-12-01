"""Đăng video lên YouTube Shorts · Facebook Reels (Page) · TikTok (docs/PUBLISH-PLAN.md).

  draft.py      what goes to each platform, from captions.md of the current release
  preflight.py  checks before posting → blocks / warnings per platform
  record.py     projects/<job>/publish.json — every post, its state, resumable upload info
  tokens.py     app keys + long-lived tokens in .env (the only writer of .env)
  http.py       one httpx client: timeouts, retry 429/5xx, secrets never in messages
  youtube.py · facebook.py · tiktok.py   request preview now (PB1); upload in PB2–PB4

Posting is outward and cannot be undone: a single job is posted only after a person confirms; a series only when a
person switched its auto-publish on (docs/PUBLISH-PLAN.md §1). Nothing in this package posts on its own.
"""

from __future__ import annotations

import copy
import importlib
import json
import secrets
import time
from pathlib import Path
from types import ModuleType

import yaml

from libs.platform import PROJECT_ROOT
from libs.platform.platform import data_dir

from libs.contracts.publishing import LABEL, PLATFORMS  # noqa: E402,F401  (shared with the orchestrator, ADR-0018)
# section of captions.md and platform id of services/orchestrator/fixes.py (platforms.max_s) for each publisher
CAPTION_KEY = {"youtube": "shorts", "facebook": "reels", "tiktok": "tiktok"}

DEFAULTS = {
    "platforms": list(PLATFORMS),
    "caption": 1,
    "privacy": {"youtube": "private", "tiktok": None},
    "timezone": "Asia/Ho_Chi_Minh",
    "youtube": {"category_id": "27", "upload_units": 1600, "daily_units": 10000, "thumbnail": "s01"},
    "facebook": {"graph_version": "v26.0"},
    "tiktok": {"mode": "inbox", "audited": False},
}


def _merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in (over or {}).items():
        out[k] = _merge(out[k], v) if isinstance(out.get(k), dict) and isinstance(v, dict) else v
    return out


_override: dict | None = None        # tests: monkeypatch.setattr(services.publish, "_override", {...})


def config() -> dict:
    """config/studio.yaml → publish, over DEFAULTS (a missing or broken file = the defaults)."""
    try:
        cfg = yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):
        cfg = {}
    return _merge(_merge(DEFAULTS, cfg.get("publish") or {}), _override or {})


def parse_platforms(value: str | list[str] | None) -> list[str]:
    """"youtube,tiktok" / ["youtube"] / None (= config) → known platforms in a fixed order. Unknown → ValueError."""
    if value is None:
        wanted = config()["platforms"]
    elif isinstance(value, str):
        wanted = [p.strip().lower() for p in value.split(",") if p.strip()]
    else:
        wanted = [str(p).strip().lower() for p in value]
    bad = [p for p in wanted if p not in PLATFORMS]
    if bad:
        raise ValueError(f"Nền tảng không hỗ trợ: {', '.join(bad)} (chỉ {', '.join(PLATFORMS)})")
    if not wanted:
        raise ValueError("Chưa chọn nền tảng nào")
    return [p for p in PLATFORMS if p in wanted]


EDITS_DIR = "_publish/edits"          # under data_dir(): hand edits handed from the web UI task to the CLI
EDITS_KEEP_S = 24 * 3600


def edits_dir() -> Path:
    return data_dir() / EDITS_DIR


def edit_file(job: str, edits: dict) -> Path:
    """Write the hand edits of one post request to a file of its own (the CLI reads it with --edit, then removes it).
    Left-overs (a task refused after this was written) older than a day are removed here."""
    d = edits_dir()
    d.mkdir(parents=True, exist_ok=True)
    now = time.time()
    for old in d.glob("*.json"):
        try:
            if now - old.stat().st_mtime > EDITS_KEEP_S:
                old.unlink()
        except OSError:
            pass
    f = d / f"{job}-{secrets.token_hex(6)}.json"
    f.write_text(json.dumps(edits, ensure_ascii=False, indent=2), encoding="utf-8")
    return f


def take_edit_file(path: Path) -> None:
    """After the CLI read --edit: remove it when it is one of edit_file()'s (a file of the person's own stays)."""
    try:
        if path.resolve().parent == edits_dir().resolve():
            path.unlink(missing_ok=True)
    except OSError:
        pass


def publisher(platform: str) -> ModuleType:
    if platform not in PLATFORMS:
        raise ValueError(f"Nền tảng không hỗ trợ: {platform}")
    return importlib.import_module(f"services.publish.{platform}")
