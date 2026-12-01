"""Notify's own store (ADR-0004 / ADR-0021): the Expo push tokens of the paired phones (PLAN U4).

`projects/_notify/app_push.json` in the data dir: {device_id: {"token", "platform", "at"}}. The bff owns WHO is paired
(services/bff/repo.py) and tells notify when a phone registers / is unpaired; notify owns WHERE to send. A push token is
not a secret that grants access (it only lets the studio send to that phone) but is still never logged.
"""

from __future__ import annotations

import fcntl
import json
import os
import tempfile
import time
from pathlib import Path

from libs.platform.platform import data_dir

STORE = "app_push.json"


def path() -> Path:
    return data_dir() / "_notify" / STORE


def read() -> dict:
    f = path()
    try:
        data = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def _change(fn) -> None:
    f = path()
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f.with_name(f".{f.name}.lock"), "w", encoding="utf-8") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        data = read()
        fn(data)
        fd, tmp = tempfile.mkstemp(dir=f.parent, prefix=f".{f.name}.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as out:
                json.dump(data, out, ensure_ascii=False, indent=2)
            os.replace(tmp, f)
        except BaseException:
            Path(tmp).unlink(missing_ok=True)
            raise


def put(device_id: str, token: str, platform: str) -> None:
    _change(lambda d: d.__setitem__(device_id, {"token": token, "platform": platform, "at": time.time()}))


def drop(device_id: str) -> None:
    _change(lambda d: d.pop(device_id, None))


def drop_tokens(tokens: set[str]) -> None:
    """Expo said DeviceNotRegistered (app removed, token rotated): stop sending there."""
    _change(lambda d: [d.pop(k) for k in [k for k, v in d.items() if v.get("token") in tokens]])
