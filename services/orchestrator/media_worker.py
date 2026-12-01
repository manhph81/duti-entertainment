"""The studio machine as the hosting's media worker (ADR-0014, PLAN G8.7) — connects OUT to the hosting's Temporal, no
port opened on the machine, no tunnel.

  uv run python -m services.orchestrator.media_worker --connect <host:7233> [--namespace <ns>]
      TEMPORAL_API_KEY in .env (Temporal Cloud). Polls the activity queue media-local until Ctrl+C: the hosting sees the
      machine online (GET /api/workers, the app's pill, capability media.local_worker).

What runs here today: `media_ping` (what this machine can do). Handing the assets step itself to the worker (inputs
pulled from R2, results pushed back through ArtifactStore, idempotent by hash) comes with the R2 bucket of G8.5 —
until then a hosted job waits with reason `worker_offline` / is told the hand-off is not ready (Runner._assets).
The creative steps never run here: ai.local stays off on hosting (ADR-0014 §1).
"""

from __future__ import annotations

import argparse
import asyncio
import os
import platform
import socket

from temporalio import activity
from temporalio.worker import Worker

from libs.platform import capabilities
from services.orchestrator.temporal_worker import connect_temporal, temporal_namespace
from services.orchestrator.workflows import QUEUE

MEDIA_CAPS = ("media.local_models", "media.gpu_models", "media.cpu")


def identity() -> str:
    return f"{socket.gethostname()}-media-{os.getpid()}"


@activity.defn(name="media_ping")
def media_ping() -> dict:
    """What this machine offers (the hosting decides what to hand it)."""
    return {"host": socket.gethostname(), "system": platform.system(),
            "capabilities": {c: capabilities.enabled(c, "local") for c in MEDIA_CAPS}}


async def serve(address: str, namespace: str, stop: asyncio.Event | None = None) -> None:
    from concurrent.futures import ThreadPoolExecutor
    client = await connect_temporal(address, namespace)
    async with Worker(client, task_queue=QUEUE["media_local"], activities=[media_ping], identity=identity(),
                      activity_executor=ThreadPoolExecutor(1, thread_name_prefix="media"), max_concurrent_activities=1):
        await (stop or asyncio.Event()).wait()


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m services.orchestrator.media_worker",
                                 description="Máy studio làm worker media cho bản hosting (ADR-0014)")
    ap.add_argument("--connect", required=True, help="địa chỉ Temporal của hosting, vd. <ns>.tmprl.cloud:7233")
    ap.add_argument("--namespace", default="", help="namespace Temporal (mặc định TEMPORAL_NAMESPACE)")
    a = ap.parse_args(argv)
    ns = a.namespace.strip() or temporal_namespace()
    print(f"▶ worker media {identity()} → {a.connect} (namespace {ns}, hàng đợi {QUEUE['media_local']}) — Ctrl+C để dừng", flush=True)
    try:
        asyncio.run(serve(a.connect, ns))
    except KeyboardInterrupt:
        print("■ đã dừng worker media", flush=True)
    return 0


if __name__ == "__main__":
    from libs.platform import result
    raise SystemExit(result.run("media_worker", main))
