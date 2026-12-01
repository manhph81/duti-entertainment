"""G4.4 (ADR-0023, SPEC P1 #5): the failure scenarios on Temporal, with a real dev server and a real process.

- kill -9 during assets: the gateway process dies mid-step; a new one starts → the step runs again (its heartbeat
  timed out, the retry after a crash), the stages done before never run again, the job ends done.
- model quota: a stage pauses the job until a time → the durable timer ends → it goes on by itself, done.

The process is tests/orchestrator/crash_child.py (an engine around a runner that only writes files). Skipped without
the Temporal CLI (./scripts/temporal.sh install).
"""
from __future__ import annotations

import asyncio
import json
import os
import signal
import subprocess
import sys
import time
from pathlib import Path

import pytest

from services.orchestrator import temporal_dev

CHILD = Path(__file__).with_name("crash_child.py")
pytestmark = pytest.mark.skipif(not temporal_dev.BIN.is_file(), reason="Temporal CLI missing: ./scripts/temporal.sh install")


def _start(d: Path, address: str, scenario: str) -> subprocess.Popen:
    p = subprocess.Popen([sys.executable, str(CHILD), str(d), address, scenario], stdout=subprocess.DEVNULL,
                         stderr=open(d / f"child-{time.monotonic_ns()}.log", "wb"), start_new_session=True,
                         env={**os.environ, "STUDIO_DATA_DIR": str(d)})
    _wait(lambda: (d / f"ready-{p.pid}").exists() or p.poll() is not None, 60, "child ready")
    assert p.poll() is None, "the child exited: " + "".join(f.read_text() for f in d.glob("child-*.log"))
    return p


def _wait(cond, timeout_s: float, what: str) -> None:
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        if cond():
            return
        time.sleep(0.1)
    raise AssertionError(f"timed out waiting for {what}")


def _runs(d: Path) -> list[dict]:
    f = d / "runs.jsonl"
    return [json.loads(x) for x in f.read_text().splitlines()] if f.is_file() else []


def _kill(p: subprocess.Popen) -> None:
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except ProcessLookupError:
        pass
    p.wait(10)


def _scenario(tmp_path: Path, scenario: str, during):
    from temporalio.testing import WorkflowEnvironment

    async def go():
        async with await WorkflowEnvironment.start_local(dev_server_existing_path=str(temporal_dev.BIN)) as env:
            address = env.client.service_client.config.target_host
            procs = [_start(tmp_path, address, scenario)]
            try:
                await asyncio.to_thread(during, tmp_path, address, scenario, procs)
                h = env.client.get_workflow_handle("job-0001")
                from temporalio.service import RPCError
                end = time.monotonic() + 60                 # the child process may not have started the workflow yet
                while True:                                 # (quota: `during` waits for nothing) — wait until it exists
                    try:
                        await h.describe()
                        break
                    except RPCError:
                        if time.monotonic() > end:
                            raise
                        await asyncio.sleep(0.2)
                result = await asyncio.wait_for(h.result(), 90)
                return result, await h.fetch_history()
            finally:
                for p in procs:
                    _kill(p)
    return asyncio.run(go())


def test_kill_9_during_assets_resumes_there(tmp_path):
    def during(d, address, scenario, procs):
        _wait(lambda: (d / "assets.started").exists(), 60, "assets to start")
        _kill(procs[0])                                   # kill -9 of the whole gateway, mid-step
        procs.append(_start(d, address, scenario))        # a new gateway process

    result, history = _scenario(tmp_path, "crash", during)
    assert result == "done"
    runs = _runs(tmp_path)
    stages = [r["stage"] for r in runs]
    assert stages == ["intake", "research", "assets", "assets", "edit", "compose", "finish"], stages
    first, second = runs[2]["pid"], runs[3]["pid"]
    assert first != second and {r["pid"] for r in runs[:3]} == {first} and {r["pid"] for r in runs[3:]} == {second}
    started = [e for e in history.events if e.HasField("activity_task_started_event_attributes")]
    assert max(e.activity_task_started_event_attributes.attempt for e in started) == 2    # step_assets, retried


def test_quota_pause_resumes_by_itself(tmp_path):
    def during(d, address, scenario, procs):
        pass

    result, history = _scenario(tmp_path, "quota", during)
    assert result == "done"
    assert [r["stage"] for r in _runs(tmp_path)] == ["intake", "research", "research", "assets", "edit", "compose", "finish"]
    assert any(e.HasField("timer_started_event_attributes") for e in history.events)       # the durable timer
