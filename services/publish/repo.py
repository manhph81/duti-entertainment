"""The stores of publish (ADR-0004, ADR-0021) — the only module of the service that reads / writes them. Functions
moved word for word (names kept, prefixed by store) from the modules that re-export them:

  accounts / quota   <data>/_publish/<name>.json    state.py    state_file / state_load / state_save
  posts of a job     projects/<job>/publish.json    record.py   post_path / posts_load / posts_locked / posts_save
  pending logins     <data>/_publish/pending.json   connect.py  pending_file / pending_locked / pending_load / pending_save
  series schedule    <data>/_series/<id>/publish.json  series_publish.py  series_plan_load / series_plan_save

Tokens are not here: they live in .env, written only by services/publish/tokens.py (secrets, AGENTS.md rule 8).
"""

from __future__ import annotations

import fcntl
import json
import os
import threading
import time
from contextlib import contextmanager
from pathlib import Path

from libs.contracts.schemas import validate
from libs.platform import artifacts
from libs.platform.env import save_json
from libs.platform.platform import data_dir

DIR = "_publish"
FILE = "publish.json"
PENDING_LOCK = threading.Lock()                       # this process's lock of pending.json (connect.py: _lock)


# ---------------------------------------------------------------- accounts / quota (state.py)
def state_file(name: str) -> Path:
    return data_dir() / DIR / name


def state_load(name: str) -> dict:
    f = state_file(name)
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except ValueError:
        return {}


def state_save(name: str, data: dict) -> None:
    f = state_file(name)
    tmp = f.with_name(f".{name}.tmp")
    save_json(tmp, data)
    os.replace(tmp, f)


# ---------------------------------------------------------------- posts of a job (record.py)
def post_path(job: str) -> Path:
    return artifacts.store().local_path(job, FILE)   # atomic replace + lock file next to it


def posts_load(job: str) -> dict:
    f = post_path(job)
    if not f.is_file():
        return {"posts": []}
    data = json.loads(f.read_text(encoding="utf-8"))
    validate("publish", data)
    return data


@contextmanager
def posts_locked(job: str):
    f = post_path(job)
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f.with_name(f".{FILE}.lock"), "a", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def posts_save(job: str, data: dict) -> None:
    validate("publish", data)
    f = post_path(job)
    tmp = f.with_name(f".{FILE}.tmp")
    save_json(tmp, data)
    os.replace(tmp, f)


# ---------------------------------------------------------------- pending logins (connect.py)
def pending_file() -> Path:
    return data_dir() / DIR / "pending.json"


@contextmanager
def pending_locked():
    """pending.json is read-modified-written by the gateway AND a terminal `publish.sh connect`: a file lock (+ the
    thread lock for this process)."""
    f = pending_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    with PENDING_LOCK, open(f.with_name(".pending.lock"), "a", encoding="utf-8") as fh:
        fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def pending_load() -> dict:
    try:
        data = json.loads(pending_file().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data.setdefault("pending", {})
    data.setdefault("results", {})
    now = time.time()
    data["pending"] = {k: v for k, v in data["pending"].items() if v.get("exp", 0) > now}
    return data


def pending_save(data: dict) -> None:
    f = pending_file()
    f.parent.mkdir(parents=True, exist_ok=True)
    tmp = f.with_name(".pending.json.tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False, indent=2)
    os.replace(tmp, f)


# ---------------------------------------------------------------- the posting schedule of a series (series_publish.py)
def series_plan_load(sid: str) -> dict:
    from libs.contracts import series
    f = series.sdir(sid) / FILE
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except ValueError:
        return {}


def series_plan_save(sid: str, st: dict) -> dict:
    from libs.contracts import series
    f = series.sdir(sid) / FILE
    tmp = f.with_name(f".{FILE}.tmp")
    save_json(tmp, st)
    os.replace(tmp, f)
    return st
