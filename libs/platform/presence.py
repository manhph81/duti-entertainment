"""Who is online on a worker task queue (ADR-0014, PLAN G8.7): the local media worker that connects OUT to the hosting's
Temporal (`python -m services.orchestrator.media_worker --connect …`) — no port opened on the machine, no extra channel:
the orchestrator asks Temporal which workers polled the queue lately (DescribeTaskQueue) and writes the answer here.

projects/_workers/presence.json = {queue: {"workers": [{"identity", "last_seen"}], "updated_at"}} — read by the
capability "worker:<queue>" (libs/platform/capabilities.py) and GET /api/workers (the app's pill). A snapshot older than
STALE_S counts as nobody online (the orchestrator that writes it is gone).
"""

from __future__ import annotations

import json
import os
import tempfile
import time
from pathlib import Path

MEDIA_QUEUE = "media-local"   # = services/orchestrator/workflows.QUEUE["media_local"] (bff reads it here, ADR-0018)
ONLINE_S = 60          # a worker polls about every minute at most (long poll): seen within this = online
STALE_S = 120          # the snapshot itself


def path() -> Path:
    from libs.platform.platform import data_dir            # lazy: platform imports capabilities, which imports this
    return data_dir() / "_workers" / "presence.json"


def read() -> dict:
    try:
        data = json.loads(path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def write(queue: str, workers: list[dict], now: float | None = None) -> None:
    """workers: [{"identity": str, "last_seen": epoch s}] as Temporal reported them."""
    f = path()
    f.parent.mkdir(parents=True, exist_ok=True)
    data = read()
    data[queue] = {"workers": workers, "updated_at": now if now is not None else time.time()}
    fd, tmp = tempfile.mkstemp(dir=f.parent, prefix=".presence.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as out:
            json.dump(data, out, ensure_ascii=False)
        os.replace(tmp, f)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def online(queue: str, now: float | None = None) -> list[dict]:
    """The workers of `queue` seen in the last ONLINE_S, from a snapshot not older than STALE_S."""
    now = now if now is not None else time.time()
    q = read().get(queue) or {}
    if now - float(q.get("updated_at") or 0) > STALE_S:
        return []
    return [w for w in q.get("workers") or [] if now - float(w.get("last_seen") or 0) <= ONLINE_S]


def status(queue: str, now: float | None = None) -> dict:
    q = read().get(queue) or {}
    on = online(queue, now)
    return {"queue": queue, "online": bool(on), "workers": on, "updated_at": q.get("updated_at")}
