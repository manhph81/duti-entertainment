"""A gateway stand-in for tests/orchestrator/test_crash.py: the Temporal engine around a runner whose stages only
leave files — run as its own process, so the test can kill -9 it (G4.4, ADR-0023).

  python crash_child.py <dir> <temporal address> <scenario: crash | quota>

<dir>/runs.jsonl   one line per stage a process started: {"stage", "pid"}
<dir>/done.json    the stages that finished
<dir>/assets.started  written when assets begins; the first process then blocks there (crash) — the second finishes
"""
from __future__ import annotations

import json
import os
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

from services.orchestrator.repo import Store  # noqa: E402
from services.orchestrator.temporal_worker import Engine  # noqa: E402

STAGES = ["intake", "research", "assets", "edit", "compose"]


class DiskRunner:
    def __init__(self, d: Path, scenario: str):
        self.d, self.scenario = d, scenario
        self.store = Store(d / "studio.db")
        self._cmd_lock = threading.RLock()
        self._active_lock = threading.Lock()
        self._active: set[str] = set()
        self.on_change = None

    def _done(self) -> list[str]:
        f = self.d / "done.json"
        return json.loads(f.read_text()) if f.is_file() else []

    def _mark(self, stage: str) -> None:
        (self.d / "done.json").write_text(json.dumps([*self._done(), stage]))

    def _log(self, stage: str) -> None:
        with open(self.d / "runs.jsonl", "a") as fh:
            fh.write(json.dumps({"stage": stage, "pid": os.getpid()}) + "\n")

    # what the activities use of Runner
    def _pickup_agent_work(self): pass
    def _music_timeouts(self): pass
    def _release_daily_holds(self): pass
    def _resume_after_orphans(self): pass
    def _series_tick(self): pass
    def _blocked(self, jid): return None
    def _agent_step(self, jid, stage): return False

    def _next_stage(self, jid):
        return next((s for s in STAGES if s not in self._done()), None)

    def step_kind(self, jid):
        s = self._next_stage(jid)
        return "finish" if s is None else ("creative" if s in ("intake", "research") else s)

    def begin(self, job):
        self.store.update(job["job_id"], state="running", resume_at=None)
        return True

    def step(self, jid, agent_lane, last, repeats, lane=None):          # lane: ADR-0054
        stage = self._next_stage(jid)
        if stage is None:
            self.store.update(jid, state="done")
            self._log("finish")
            return False, last, repeats
        self._log(stage)
        if stage == "assets" and self.scenario == "crash" and not (self.d / "assets.started").exists():
            (self.d / "assets.started").write_text(str(os.getpid()))
            while True:                                   # a long render: the test kills -9 this process here
                time.sleep(1)
        if stage == "research" and self.scenario == "quota" and not (self.d / "quota.hit").exists():
            (self.d / "quota.hit").write_text("1")        # model quota: paused until a time 2 s from now
            self.store.update(jid, state="paused", reason="claude_quota", resume_at=time.time() + 2)
            return False, stage, repeats
        self._mark(stage)
        return True, stage, 0


def main() -> None:
    d, address, scenario = Path(sys.argv[1]), sys.argv[2], sys.argv[3]
    runner = DiskRunner(d, scenario)
    if runner.store.get("0001") is None:
        runner.store.add("0001", "U1")
    Engine(runner, address=address, tick_s=0.2, heartbeat_s=0.5).start(start_server=False)
    (d / f"ready-{os.getpid()}").write_text("1")
    while True:
        time.sleep(1)


if __name__ == "__main__":
    main()
