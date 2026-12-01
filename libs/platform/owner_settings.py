"""Settings the studio owner turns on in the app (ADR-0013: Claude API + budget; PLAN G8.6).

projects/_owner/<name>.json — in the data dir (the container volume on hosting, never in the image or in git), so every
process (bff, orchestrator, creative) reads the same value at once. Read fresh on every call; a write takes a lock and
replaces the file atomically. Only names in NAMES exist: a capability "owner:<name>" is on when <name>.enabled is true
(libs/platform/capabilities.py). Never holds a secret (keys stay in .env / the secret store).
"""

from __future__ import annotations

import datetime as dt
import fcntl
import json
import os
import tempfile
from pathlib import Path

NAMES = ("claude_api",)
DIR = "_owner"


def path(name: str) -> Path:
    if name not in NAMES:
        raise KeyError(f"Unknown owner setting: {name!r}")
    from libs.platform.platform import data_dir          # lazy: platform imports capabilities, which imports this
    return data_dir() / DIR / f"{name}.json"


def read(name: str) -> dict:
    f = path(name)
    try:
        data = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except (OSError, ValueError):
        return {}                                          # unreadable = nothing set (off)
    return data if isinstance(data, dict) else {}


def enabled(name: str) -> bool:
    return read(name).get("enabled") is True


def write(name: str, values: dict, by: str) -> dict:
    """Merge values into the setting, stamp who / when, write atomically. → the new setting."""
    f = path(name)
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f.with_name(f".{f.name}.lock"), "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = {**read(name), **values, "set_by": by,
                "set_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}
        fd, tmp = tempfile.mkstemp(dir=f.parent, prefix=f".{f.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(data, out, ensure_ascii=False, indent=2)
            os.replace(tmp, f)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
    return data
