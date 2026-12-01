"""G4.2a (ADR-0022): the Temporal shell around the runner.

- next_action: the decision table, every job state (no server).
- one job through both lanes on a real dev server (the CLI pinned in G4.1, .temporal/bin/temporal — skipped when it is
  not installed: ./scripts/temporal.sh install): agent lane → handed to the runner lane → waits for a person → signal →
  paused until a time (durable timer) → done. Then its history is replayed (the workflow stays deterministic).
- the committed histories in tests/orchestrator/histories/ replay too (AGENTS.md rule 5: workflow code changes keep
  old histories replayable, or use workflow.patched()).
"""
from __future__ import annotations

import asyncio
import json
import threading
import time
from pathlib import Path

import pytest

from services.orchestrator import temporal_dev
from services.orchestrator.temporal_worker import WORKFLOW_RUNNER
from services.orchestrator.workflows import (END, QUEUE, Snapshot, StudioStartWorkflow, StudioTickWorkflow,
                                             VideoProductionWorkflow, next_action)

HISTORIES = Path(__file__).with_name("histories")
needs_cli = pytest.mark.skipif(not temporal_dev.BIN.is_file(), reason="Temporal CLI missing: ./scripts/temporal.sh install")


# ---------------------------------------------------------------- decision table
@pytest.mark.parametrize(("snap", "lane", "want"), [
    (Snapshot("done"), "runner", ("end", None)),
    (Snapshot("cancelled"), "agent", ("end", None)),
    (Snapshot("gone"), "agent", ("end", None)),
    (Snapshot("queued", lane="runner", runnable=True), "agent", ("switch", None)),   # agent lane handed a real step back
    (Snapshot("queued", lane="agent", runnable=True), "runner", ("switch", None)),   # the next step is a chat hand-off
    (Snapshot("paused", resume_at=900.0, lane="runner", runnable=True), "agent", ("switch", None)),  # timer done, runner step
    (Snapshot("queued", lane="runner"), "agent", ("wait", None)),         # not runnable (blocked by a UI task…)
    (Snapshot("queued", lane="runner", runnable=True), "runner", ("wait", None)),   # GPU busy: the tick wakes it
    (Snapshot("paused", resume_at=1060.0), "runner", ("until", 60.0)),     # quota / daily limit: durable timer
    (Snapshot("paused", resume_at=900.0), "runner", ("until", 0.0)),
    (Snapshot("paused"), "runner", ("wait", None)),                        # paused by the person
    (Snapshot("waiting_user"), "runner", ("wait", None)),
    (Snapshot("waiting_agent"), "agent", ("wait", None)),
    (Snapshot("failed"), "runner", ("wait", None)),
])
def test_next_action(snap, lane, want):
    assert next_action(snap, lane, 1000.0) == want


def test_every_store_state_has_an_action():
    from services.orchestrator.repo import STATES
    for st in (*STATES, "gone"):
        action, _ = next_action(Snapshot(st), "runner", 0.0)
        assert action in ("end", "wait", "until", "switch")
        assert (action == "end") == (st in END)


# ---------------------------------------------------------------- one job, a real dev server
class FakeRunner:
    """What temporal_worker's activities use of Runner — scripted: each run is (lane, what the step leaves)."""

    def __init__(self, store, steps):
        self.store, self.steps, self.ran = store, list(steps), []
        self._cmd_lock = threading.RLock()
        self.next_stage = "script"
        self.on_change = None

    def _pickup_agent_work(self): pass
    def _music_timeouts(self): pass
    def _release_daily_holds(self): pass
    def _resume_after_orphans(self): pass
    def _series_tick(self): pass
    def _blocked(self, jid): return None
    def _next_stage(self, jid): return self.next_stage
    def _agent_step(self, jid, stage): return stage == "script"

    _active_lock = threading.Lock()

    @property
    def _active(self):
        return self.__dict__.setdefault("_active_set", set())

    def _run_once(self, job, agent_lane=False):            # G4.2a histories (`advance`)
        self.begin(job)
        self.step(job["job_id"], agent_lane, None, 0)
        return True

    # G4.2b (ADR-0023): one run = begin + steps; scripted: each run is one step that ends it
    def begin(self, job):
        return True

    def step(self, jid, agent_lane, last, repeats, lane=None):          # lane: ADR-0054
        lane, after = self.steps.pop(0)
        assert lane == ("agent" if agent_lane else "runner"), (lane, agent_lane)
        self.ran.append(lane)
        self.next_stage = after.pop("next_stage", self.next_stage)
        if after.get("resume_at") == "soon":
            after["resume_at"] = time.time() + 2
        self.store.update(jid, **after)
        return False, self.next_stage, 0

    def step_kind(self, jid):
        return "creative" if self.next_stage == "script" else self.next_stage


@needs_cli
def test_one_job_through_both_lanes_a_gate_and_a_timer(tmp_path, monkeypatch):
    from temporalio.client import WorkflowHistory
    from temporalio.testing import WorkflowEnvironment
    from temporalio.worker import Replayer

    from services.orchestrator.repo import Store
    from services.orchestrator.temporal_worker import Engine, workflow_id

    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    store = Store(tmp_path / "studio.db")
    store.add("0001", "U1")
    runner = FakeRunner(store, [("agent", {"state": "queued", "next_stage": "assets"}),     # chat hand-off done
                                ("runner", {"state": "waiting_user"}),                      # gate: contact sheet
                                ("runner", {"state": "paused", "resume_at": "soon"}),       # quota: until a time
                                ("runner", {"state": "done"})])

    async def scenario():
        async with await WorkflowEnvironment.start_local(dev_server_existing_path=str(temporal_dev.BIN)) as env:
            engine = Engine(runner, address=env.client.service_client.config.target_host).start(start_server=False)
            try:
                h = env.client.get_workflow_handle(workflow_id("0001"))
                for _ in range(100):                                       # the tick starts it within seconds
                    if runner.ran == ["agent", "runner"]:
                        break
                    await asyncio.sleep(0.2)
                assert runner.ran == ["agent", "runner"] and store.get("0001")["state"] == "waiting_user"
                assert (await h.query(VideoProductionWorkflow.state))["state"] == "waiting_user"
                await asyncio.sleep(1.5)
                assert runner.ran == ["agent", "runner"]                   # waiting: nothing runs by itself
                store.update("0001", state="queued")                       # what Runner.handle("approve") writes …
                await asyncio.to_thread(engine.notify, "0001")             # … then its façade signal
                try:
                    res = await asyncio.wait_for(h.result(), 30)
                except asyncio.TimeoutError:
                    raise AssertionError(f"stuck: ran={runner.ran} row={store.get('0001')} q={await h.query(VideoProductionWorkflow.state)}")
                assert res == "done"
                assert runner.ran == ["agent", "runner", "runner", "runner"]
                history = await h.fetch_history()
            finally:
                await asyncio.to_thread(engine.stop)
        await Replayer(workflows=[VideoProductionWorkflow, StudioTickWorkflow], workflow_runner=WORKFLOW_RUNNER).replay_workflow(history)
        return history

    history = asyncio.run(scenario())
    assert isinstance(history, WorkflowHistory)
    acts = [e.activity_task_scheduled_event_attributes.activity_type.name for e in history.events
            if e.HasField("activity_task_scheduled_event_attributes")]
    assert "advance" not in acts and acts[0] == "begin" and {"step_creative", "step_assets"} <= set(acts), acts   # G4.2b
    # job-gate-timer.json = a G4.2a history (one `advance` per run): it must keep replaying (workflow.patched). The
    # first run of this test records the per-step one next to it.
    if not (HISTORIES / "job-per-step.json").is_file():
        HISTORIES.mkdir(exist_ok=True)
        (HISTORIES / "job-per-step.json").write_text(history.to_json(), encoding="utf-8")


@needs_cli
def test_scheduled_posts_tick_on_their_own_lane(tmp_path, monkeypatch):
    """G4.3a (ADR-0023): the 30 s thread of scheduled posts is the "publish" StudioTickWorkflow, on its own task queue —
    it keeps ticking while the runner lane is busy with a long step."""
    from temporalio.testing import WorkflowEnvironment

    from services.orchestrator.repo import Store
    from services.orchestrator.temporal_worker import Engine

    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    runner = FakeRunner(Store(tmp_path / "studio.db"), [])
    release = threading.Event()
    runner._music_timeouts = lambda: release.wait(30)       # the runner lane's housekeeping blocks (a long step)
    ticks = []

    async def scenario():
        async with await WorkflowEnvironment.start_local(dev_server_existing_path=str(temporal_dev.BIN)) as env:
            engine = Engine(runner, address=env.client.service_client.config.target_host, tick_s=0.2,
                            publish=lambda: ticks.append(time.monotonic())).start(start_server=False)
            try:
                for _ in range(100):
                    if len(ticks) >= 3:
                        break
                    await asyncio.sleep(0.1)
                d = await env.client.get_workflow_handle("studio-tick-publish").describe()
                return d.status.name
            finally:
                release.set()
                await asyncio.to_thread(engine.stop)

    assert asyncio.run(scenario()) == "RUNNING"
    assert len(ticks) >= 3                                   # while the runner lane was blocked


@needs_cli
def test_a_housekeeping_task_a_dead_worker_took_is_retried_in_seconds(tmp_path, monkeypatch):
    """Loop finding (2026-12-01, golden daily_limit on Temporal): the server handed the runner lane's housekeeping to a
    worker that never reported it (an engine rebound on the same server; a gateway killed meanwhile). It times out on
    its heartbeat and runs again on the live engine — not after its 30 min start_to_close, the lane stuck until then."""
    from temporalio import activity
    from temporalio.testing import WorkflowEnvironment
    from temporalio.worker import Worker

    from services.orchestrator.repo import Store
    from services.orchestrator.temporal_worker import Engine
    from services.orchestrator.workflows import QUEUE

    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    runner = FakeRunner(Store(tmp_path / "studio.db"), [])
    taken = asyncio.Event()

    @activity.defn(name="housekeeping")
    async def lost(lane: str) -> list[str]:                 # takes the task, never answers, never heartbeats
        taken.set()
        await asyncio.Event().wait()
        return []

    async def scenario():
        async with await WorkflowEnvironment.start_local(dev_server_existing_path=str(temporal_dev.BIN)) as env:
            wf = Worker(env.client, task_queue=QUEUE["workflow"], workflows=[StudioTickWorkflow],
                        workflow_runner=WORKFLOW_RUNNER)
            rogue = Worker(env.client, task_queue=QUEUE["runner"], activities=[lost], max_concurrent_activities=1)
            async with wf, rogue:
                await env.client.start_workflow(StudioTickWorkflow.run, args=["runner", 0.2, 2.0],
                                                id="studio-tick-runner", task_queue=QUEUE["workflow"])
                await asyncio.wait_for(taken.wait(), 20)
                engine = Engine(runner, address=env.client.service_client.config.target_host, tick_s=0.2,
                                heartbeat_s=0.5).start(start_server=False)
                try:
                    t0 = time.monotonic()
                    while "runner" not in engine.acts.housekept and time.monotonic() - t0 < 20:
                        await asyncio.sleep(0.1)
                    return time.monotonic() - t0, "runner" in engine.acts.housekept
                finally:
                    await asyncio.to_thread(engine.stop)

    waited, ran = asyncio.run(scenario())
    assert ran and waited < 15, waited                       # heartbeat timeout 2 s + retry after 5 s, not 30 min


@needs_cli
def test_engine_start_recovers_once_as_a_workflow(tmp_path, monkeypatch):
    """G4.5 (ADR-0023): recover_interrupted is the activity of a StudioStartWorkflow, run once when the engine starts;
    what it put back in the queue comes back to the gateway (its LINE / log lines are the ones of before)."""
    from temporalio.testing import WorkflowEnvironment

    from services.orchestrator.repo import Store
    from services.orchestrator.temporal_worker import Engine

    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    runner = FakeRunner(Store(tmp_path / "studio.db"), [])
    calls = []

    async def scenario():
        async with await WorkflowEnvironment.start_local(dev_server_existing_path=str(temporal_dev.BIN)) as env:
            engine = Engine(runner, address=env.client.service_client.config.target_host, tick_s=0.2,
                            recover=lambda: calls.append(1) or ["0007"]).start(start_server=False)
            try:
                listed = [w.id async for w in env.client.list_workflows("WorkflowType = 'StudioStartWorkflow'")]
                return engine.resumed, listed
            finally:
                await asyncio.to_thread(engine.stop)

    resumed, listed = asyncio.run(scenario())
    assert resumed == ["0007"] and calls == [1] and len(listed) == 1 and listed[0].startswith("studio-start-")


@needs_cli
def test_recover_never_waits_behind_a_long_step_on_the_runner_lane(tmp_path, monkeypatch):
    """2026-12-08 (Docker): the runner lane (1 activity at a time) took the render a crash left before recover —
    engine.start() timed out after 60 s and the gateway never served :8080. Recover has its own queue now; the
    StudioStartWorkflow history replays (workflow.patched)."""
    from temporalio.testing import WorkflowEnvironment
    from temporalio.worker import Replayer

    from services.orchestrator.repo import Store
    from services.orchestrator.temporal_worker import Engine

    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    runner = FakeRunner(Store(tmp_path / "studio.db"), [])
    release, blocked = threading.Event(), threading.Event()
    runner._music_timeouts = lambda: blocked.set() or release.wait(30)    # the runner lane is busy (a long step)

    async def scenario():
        async with await WorkflowEnvironment.start_local(dev_server_existing_path=str(temporal_dev.BIN)) as env:
            # the lane is taken before the engine asks for recover — what a resumed render does after a crash
            await env.client.start_workflow(StudioTickWorkflow.run, args=["runner", 0.2, None], id="studio-tick-runner",
                                            task_queue=QUEUE["workflow"])
            t0 = time.monotonic()
            engine = Engine(runner, address=env.client.service_client.config.target_host, tick_s=0.2,
                            recover=lambda: ["0007"]).start(start_server=False, timeout_s=20)
            try:
                took = time.monotonic() - t0
                wid = [w.id async for w in env.client.list_workflows("WorkflowType = 'StudioStartWorkflow'")][0]
                history = await env.client.get_workflow_handle(wid).fetch_history()
                return engine.resumed, took, blocked.is_set(), history
            finally:
                release.set()
                await asyncio.to_thread(engine.stop)

    resumed, took, was_blocked, history = asyncio.run(scenario())
    assert resumed == ["0007"] and took < 20
    asyncio.run(Replayer(workflows=[StudioStartWorkflow], workflow_runner=WORKFLOW_RUNNER).replay_workflow(history))
    queues = [e.activity_task_scheduled_event_attributes.task_queue.name for e in history.events
              if e.HasField("activity_task_scheduled_event_attributes")]
    assert queues == [QUEUE["start"]] and was_blocked, (queues, was_blocked)


def test_wait_namespace_retries_until_temporal_made_it(monkeypatch):
    """compose: Temporal is healthy before its `default` namespace exists ("Namespace default is not found") — the
    engine waits for it instead of failing the gateway; another error goes on (a cloud key may not describe it)."""
    from temporalio.service import RPCError, RPCStatusCode

    from services.orchestrator import temporal_worker

    calls = []

    class Svc:
        async def describe_namespace(self, req):
            calls.append(req.namespace)
            if len(calls) < 3:
                raise RPCError("Namespace default is not found.", RPCStatusCode.NOT_FOUND, b"")

    class Denied:
        async def describe_namespace(self, req):
            raise RPCError("denied", RPCStatusCode.PERMISSION_DENIED, b"")

    async def no_sleep(_s):
        return None
    monkeypatch.setattr(temporal_worker.asyncio, "sleep", no_sleep)
    asyncio.run(temporal_worker.wait_namespace(type("C", (), {"workflow_service": Svc()})(), "default"))
    assert calls == ["default"] * 3
    asyncio.run(temporal_worker.wait_namespace(type("C", (), {"workflow_service": Denied()})(), "default"))
    with pytest.raises(RPCError):
        class Never:
            async def describe_namespace(self, req):
                raise RPCError("Namespace default is not found.", RPCStatusCode.NOT_FOUND, b"")
        asyncio.run(temporal_worker.wait_namespace(type("C", (), {"workflow_service": Never()})(), "default", wait_s=0))


def test_committed_histories_replay():
    from temporalio.client import WorkflowHistory
    from temporalio.worker import Replayer
    files = sorted(HISTORIES.glob("*.json"))
    if not files:
        pytest.skip("no committed history yet (recorded by the dev-server test)")
    for f in files:
        h = WorkflowHistory.from_json(f"job-{f.stem}", json.loads(f.read_text(encoding="utf-8")))
        asyncio.run(Replayer(workflows=[VideoProductionWorkflow, StudioTickWorkflow], workflow_runner=WORKFLOW_RUNNER).replay_workflow(h))
