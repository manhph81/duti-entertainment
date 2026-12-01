"""Per-machine settings the app writes (ADR-0035): config/studio.local.yaml — gitignored, never in a Docker image.

Read fresh on every call, so every process (bff, orchestrator tasks, media) sees a change at once without a restart.
Only the keys in ALLOWED are written; a write takes a lock and replaces the file atomically. STUDIO_LOCAL_CONFIG points
elsewhere (tests).
"""

from __future__ import annotations

import fcntl
import os
import tempfile
from pathlib import Path

from libs.platform import PROJECT_ROOT

ALLOWED = {("anim", "prompt_dir")}


def path() -> Path:
    return Path(os.environ.get("STUDIO_LOCAL_CONFIG") or PROJECT_ROOT / "config" / "studio.local.yaml")


def read() -> dict:
    import yaml
    f = path()
    try:
        data = yaml.safe_load(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except (OSError, ValueError, yaml.YAMLError):
        return {}                                            # unreadable = nothing set (studio.yaml still applies)
    return data if isinstance(data, dict) else {}


def get(section: str, key: str) -> str | None:
    value = (read().get(section) or {}).get(key)
    return str(value) if value not in (None, "") else None


def set_value(section: str, key: str, value: str | None) -> None:
    """Write one allowed key (None / "" removes it)."""
    import yaml
    if (section, key) not in ALLOWED:
        raise KeyError(f"{section}.{key} is not a per-machine setting")
    f = path()
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f.with_name(f".{f.name}.lock"), "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = read()
        sec = data.get(section) if isinstance(data.get(section), dict) else {}
        if value:
            sec[key] = value
        else:
            sec.pop(key, None)
        if sec:
            data[section] = sec
        else:
            data.pop(section, None)
        body = "# Cài đặt riêng của máy này — app ghi (ADR-0035). Không commit.\n" + (
            yaml.safe_dump(data, allow_unicode=True, sort_keys=True) if data else "")
        fd, tmp = tempfile.mkstemp(dir=f.parent, prefix=f".{f.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                out.write(body)
            os.replace(tmp, f)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise
