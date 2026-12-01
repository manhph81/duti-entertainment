"""One GPU-heavy job at a time in the gateway process: runner long steps, web UI tasks and the model Lab.

A 6 GB card cannot hold FLUX / TTS / an Ollama model / a LoRA training at once — before, each part only knew its own
work (TaskManager ran one GPU task at a time, the runner and Lab ignored it) and two of them could start together → OOM.

Owners are strings: "task:<id>", "runner:<job>", "lab". A claim is not re-entrant across owners and can be released
from another thread (TaskManager claims when it starts a process and releases when it reaps it).
"""

from __future__ import annotations

import threading
from contextlib import contextmanager
from typing import Iterator

_lock = threading.Lock()
_holder: str | None = None
_by: dict[str, str] = {}            # owner → the service process that claimed it over RPC (ADR-0028)


def claim(owner: str) -> bool:
    """Take the GPU for `owner`. True also when `owner` holds it already."""
    global _holder
    with _lock:
        if _holder in (None, owner):
            _holder = owner
            return True
        return False


def release(owner: str) -> None:
    """Give the GPU back — only if `owner` holds it (a late or double release is harmless)."""
    global _holder
    with _lock:
        if _holder == owner:
            _holder = None
            _by.pop(owner, None)


def note_caller(owner: str, service: str) -> None:
    """`owner` was claimed over RPC by `service` (another process: libs/common/rpc.py caller())."""
    with _lock:
        if _holder == owner:
            _by[owner] = service


def release_caller(service: str) -> list[str]:
    """`service`'s process died (services/edge/supervisor.py): give back what it held → the owners freed."""
    global _holder
    with _lock:
        freed = [o for o, s in _by.items() if s == service]
        for o in freed:
            _by.pop(o, None)
            if _holder == o:
                _holder = None
        return freed


def transfer(owner: str, new: str) -> bool:
    """Hand the GPU from `owner` to `new` in one step (nobody can take it in between). False = `owner` did not hold it."""
    global _holder
    with _lock:
        if _holder == owner:
            _holder = new
            if owner in _by:                                # the same process keeps it (ADR-0028)
                _by[new] = _by.pop(owner)
            return True
        return False


def holder() -> str | None:
    with _lock:
        return _holder


def busy_for(owner: str) -> bool:
    """Held by someone else."""
    h = holder()
    return h is not None and h != owner


@contextmanager
def hold(owner: str) -> Iterator[bool]:
    """`with hold("lab") as ok:` — ok False = someone else has the GPU (nothing to release then)."""
    ok = claim(owner)
    try:
        yield ok
    finally:
        if ok:
            release(owner)


def _reset_for_tests() -> None:
    global _holder
    with _lock:
        _holder = None
    _by.clear()