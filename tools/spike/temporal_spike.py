"""PLAN G4.1 / ADR-0001: is `temporal server start-dev` light enough to sit next to mflux / TTS on this machine?

  ./scripts/temporal.sh spike --fresh [--jobs 200] [--idle 60]

Needs the Temporal CLI (./scripts/temporal.sh install) and the Python SDK (uv sync after temporalio was added).
Measures the dev server process (RSS MB, CPU % of one core):
  1. idle      after start, nothing running, `--idle` seconds (--fresh: a new server on a new DB, the old DB renamed)
  2. single    5 jobs one after the other: latency of one job, minus its timer
  3. load      a worker + `--jobs` HelloJob workflows at once (3 activities, a timer, a signal each), until all end
  4. after     idle again 30 s (does memory come back?)
plus the worker process, and a verdict against the thresholds of SPEC (G4.1). Writes .temporal/spike-<platform>.json
and prints it; nothing else on the machine changes.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
import threading
import time
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT), str(Path(__file__).resolve().parent)]

from libs.platform.platform import detect  # noqa: E402
from services.orchestrator import temporal_dev as td  # noqa: E402


class Sampler(threading.Thread):
    """Samples the server while the load runs (measure() blocks, the load is asyncio)."""

    def __init__(self, pid: int, every: float = 1.0):
        super().__init__(daemon=True)
        self.pid, self.every, self.rss, self.cpu, self.stop = pid, every, [], [], threading.Event()

    def run(self) -> None:
        last_t, (_, last_c) = time.monotonic(), td.sample(self.pid)
        while not self.stop.wait(self.every):
            now = time.monotonic()
            r, c = td.sample(self.pid)
            self.rss.append(r)
            self.cpu.append(100 * (c - last_c) / max(1e-6, now - last_t))
            last_t, last_c = now, c

    def result(self) -> dict:
        return {"samples": len(self.rss), "rss_mb_avg": round(sum(self.rss) / max(1, len(self.rss)), 1),
                "rss_mb_max": round(max(self.rss, default=0), 1), "cpu_pct_avg": round(sum(self.cpu) / max(1, len(self.cpu)), 2),
                "cpu_pct_max": round(max(self.cpu, default=0), 2)}


async def load(n: int, pid: int) -> dict:
    from temporalio.client import Client
    from temporalio.worker import Worker

    import hello_flow

    grpc, _ = td.ports()
    client = await Client.connect(f"127.0.0.1:{grpc}")
    queue = f"spike-{uuid.uuid4().hex[:8]}"
    sampler = Sampler(pid)
    sampler.start()
    t0 = time.monotonic()
    async with Worker(client, task_queue=queue, workflows=[hello_flow.HelloJob], activities=[hello_flow.step]):
        gate = asyncio.Semaphore(20)                                  # a burst, but not 200 gRPC calls in one instant
        errors: list[str] = []

        async def one(i: int):
            async with gate:
                try:
                    h = await client.start_workflow(hello_flow.HelloJob.run, f"{i:04d}", id=f"{queue}-{i}", task_queue=queue)
                    await h.signal(hello_flow.HelloJob.approve)   # any time: the workflow checks it after its timer
                    return h
                except Exception as exc:                          # counted in the result, the measure goes on
                    errors.append(f"{type(exc).__name__}: {exc}"[:200])
                    return None

        handles = [h for h in await asyncio.gather(*(one(i) for i in range(n))) if h]
        started = time.monotonic() - t0
        results = await asyncio.gather(*(h.result() for h in handles), return_exceptions=True)
        errors += [f"{type(r).__name__}: {r}"[:200] for r in results if isinstance(r, BaseException)]
        results = [r for r in results if not isinstance(r, BaseException)]
    sampler.stop.set()
    sampler.join()
    ok = sum(1 for r in results if r[-1] != "not-approved")
    return {"jobs": n, "approved": ok, "errors": len(errors), "first_errors": errors[:3],
            "start_s": round(started, 1), "total_s": round(time.monotonic() - t0, 1),
            "server": sampler.result(), "worker_rss_mb": round(td.sample(os.getpid())[0], 1)}


async def single(runs: int = 5) -> dict:
    """One job alone, `runs` times in a row: seconds from start to result, minus the workflow's 1 s timer."""
    from temporalio.client import Client
    from temporalio.worker import Worker

    import hello_flow

    grpc, _ = td.ports()
    client = await Client.connect(f"127.0.0.1:{grpc}")
    queue = f"single-{uuid.uuid4().hex[:8]}"
    lat = []
    async with Worker(client, task_queue=queue, workflows=[hello_flow.HelloJob], activities=[hello_flow.step]):
        for i in range(runs):
            t = time.monotonic()
            h = await client.start_workflow(hello_flow.HelloJob.run, f"s{i}", id=f"{queue}-{i}", task_queue=queue)
            await h.signal(hello_flow.HelloJob.approve)
            await h.result()
            lat.append(time.monotonic() - t - hello_flow.TIMER_S)
    return {"runs": runs, "latency_s_avg": round(sum(lat) / len(lat), 2), "latency_s_max": round(max(lat), 2)}


# SPEC (G4.1 thresholds, approved 2026-12-01)
LIMITS = {"idle_rss_mb": 300, "idle_cpu_pct": 2, "after_rss_mb": 450, "latency_s": 5}


def verdict(out: dict) -> dict:
    checks = {
        "idle_rss": (out["idle"]["rss_mb_avg"] <= LIMITS["idle_rss_mb"]) if out["fresh"] else None,   # only a fresh server
        "idle_cpu": out["idle"]["cpu_pct_avg"] <= LIMITS["idle_cpu_pct"],
        "after_rss": out["after"]["rss_mb_avg"] <= LIMITS["after_rss_mb"],
        "latency": out["single"]["latency_s_max"] <= LIMITS["latency_s"],
        "no_loss": out["load"]["approved"] == out["load"]["jobs"] and out["load"]["errors"] == 0,
    }
    return {"checks": checks, "pass": all(v is not False for v in checks.values()) and checks["idle_rss"] is not None,
            "limits": LIMITS}


def fresh_server() -> None:
    """Stop the server and set its DB aside (renamed, never deleted) so the idle numbers are of a new server."""
    td.stop()
    if td.DB.is_file():
        td.DB.rename(td.DB.with_name(f"dev.db.{time.strftime('%Y%m%d-%H%M%S')}.old"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--jobs", type=int, default=200)
    ap.add_argument("--idle", type=float, default=60)
    ap.add_argument("--fresh", action="store_true", help="restart the server on a new DB (old one renamed *.old)")
    a = ap.parse_args(argv)
    try:
        import temporalio  # noqa: F401
    except ImportError:
        print("✘ Thiếu SDK temporalio — chạy: uv sync", file=sys.stderr)
        return 1
    if a.fresh:
        fresh_server()
    is_fresh = td._pid() is None and not td.DB.is_file()           # this run starts the server, on an empty DB
    try:
        pid = td.start()
    except RuntimeError as exc:
        print(f"✘ {exc}", file=sys.stderr)
        return 1
    plat = detect()
    print(f"▶ idle {a.idle:.0f}s …", file=sys.stderr)
    out = {"platform": plat, "temporal_cli": td.VERSION, "cpu_count": os.cpu_count(), "fresh": is_fresh,
           "idle": td.measure(pid, a.idle)}
    print("▶ single: 5 job, từng job một …", file=sys.stderr)
    out["single"] = asyncio.run(single())
    print(f"▶ load: {a.jobs} workflow …", file=sys.stderr)
    out["load"] = asyncio.run(load(a.jobs, pid))
    print("▶ after 30s …", file=sys.stderr)
    out["after"] = td.measure(pid, 30)
    out["db_mb"] = round(td.DB.stat().st_size / 2**20, 1) if td.DB.is_file() else None
    out["verdict"] = verdict(out)
    f = td.HOME / f"spike-{plat}.json"
    f.write_text(json.dumps(out, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, ensure_ascii=False, indent=2))
    v = out["verdict"]
    print(f"✅ ghi {f} · {'ĐẠT' if v['pass'] else 'CHƯA ĐẠT'} ngưỡng SPEC G4.1: "
          + ", ".join(f"{k}={'—' if ok is None else ('✓' if ok else '✘')}" for k, ok in v["checks"].items())
          + ("" if out["fresh"] else " (idle_rss chỉ chấm khi server mới: chạy lại với --fresh)"), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
