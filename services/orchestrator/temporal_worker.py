"""Profile `local`, the default orchestrator (ADR-0022, G4.2a; the only one since ADR-0030): the Temporal workers that replace the runner and
agent-lane threads of services/edge/app.py, around the SAME Runner object.

  Engine(runner).start()     dev server (temporal_dev) → client → 3 workers in one background thread with its own
                             asyncio loop: workflows · runner lane · agent lane (1 activity at a time each = the two
                             threads of before) → the two StudioTickWorkflow
  engine.notify(job_id)      signal-with-start `changed` to job-<id> (Runner.handle calls it through runner.on_change)

Activities (sync, each worker has a 1-thread executor):
  housekeeping(lane)         runner: the global part of Runner.tick · agent: of Runner.tick_agent — then wakes the
                             workflow of every runnable job (what tick() did by scanning store.runnable())
  advance(job, lane)         Runner._run_once(job, agent_lane=…) when the job is runnable, not blocked, on that lane;
                             heartbeats every 10 s while it runs (assets / render take hours) — type R, 1 attempt
"""

from __future__ import annotations

import asyncio
import contextlib
import contextvars
import os
import threading
import time
import traceback

from libs.platform import trace
from concurrent.futures import ThreadPoolExecutor

from temporalio import activity
from temporalio.client import Client, WorkflowHandle
from temporalio.common import WorkflowIDConflictPolicy, WorkflowIDReusePolicy
from temporalio.exceptions import WorkflowAlreadyStartedError
from temporalio.worker import Worker
from temporalio.worker.workflow_sandbox import SandboxedWorkflowRunner, SandboxRestrictions

from services.orchestrator import temporal_dev
from libs.platform.env import get_secret
from libs.contracts.commands import to_message
from services.orchestrator.workflows import (QUEUE, STEP_KINDS, OpsTaskWorkflow, Snapshot, StepResult,
                                             StudioStartWorkflow, StudioTickWorkflow, VideoProductionWorkflow)

HEARTBEAT_S = 10
# Importing services / libs loads .env (libs.platform, as AI-film-studio did): done once outside the sandbox. The
# workflow module itself holds only constants and pure code (services/orchestrator/workflows.py).
WORKFLOW_RUNNER = SandboxedWorkflowRunner(restrictions=SandboxRestrictions.default.with_passthrough_modules("services", "libs"))




def temporal_address() -> str:
    """TEMPORAL_ADDRESS (compose/hosted, e.g. temporal:7233), else local native server 127.0.0.1:<DUTI_TEMPORAL_PORT>."""
    raw = os.environ.get("TEMPORAL_ADDRESS", "").strip()
    if raw:
        return raw
    return f"127.0.0.1:{temporal_dev.ports()[0]}"


def temporal_namespace() -> str:
    return os.environ.get("TEMPORAL_NAMESPACE", "").strip() or "default"


async def connect_temporal(address: str, namespace: str) -> Client:
    api_key = get_secret("TEMPORAL_API_KEY")
    return await Client.connect(address, namespace=namespace, api_key=api_key, tls=True if api_key else None)


async def wait_namespace(client: Client, namespace: str, wait_s: float = 60.0) -> None:
    """compose: Temporal answers its health check before it has created the `default` namespace — the first start
    failed with "Namespace default is not found". Wait for it (bounded) instead of failing the gateway."""
    from temporalio.api.workflowservice.v1 import DescribeNamespaceRequest
    from temporalio.service import RPCError, RPCStatusCode
    deadline = time.monotonic() + wait_s
    while True:
        try:
            await client.workflow_service.describe_namespace(DescribeNamespaceRequest(namespace=namespace))
            return
        except RPCError as exc:
            if exc.status not in (RPCStatusCode.NOT_FOUND, RPCStatusCode.UNAVAILABLE):
                return                                          # e.g. a cloud key without that permission: go on
            if time.monotonic() >= deadline:
                raise
        await asyncio.sleep(1.0)


def server_up(wait_s: float = 0.0) -> bool:
    """A Temporal server listens on the configured gRPC port already (native, compose, or TEMPORAL_ADDRESS)."""
    import socket
    host, _, port_raw = temporal_address().rpartition(":")
    host = host or "127.0.0.1"
    try:
        port = int(port_raw)
    except ValueError:
        return False
    deadline = time.monotonic() + max(0.0, wait_s)
    while True:
        with socket.socket() as s:
            s.settimeout(0.5)
            if s.connect_ex((host, port)) == 0:
                return True
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.25)


PRESENCE_S = 15


async def media_workers(client: Client, namespace: str) -> list[dict]:
    """The workers that polled the media-local activity queue lately, as Temporal knows them (no channel of our own)."""
    from temporalio.api.enums.v1 import TaskQueueType
    from temporalio.api.taskqueue.v1 import TaskQueue
    from temporalio.api.workflowservice.v1 import DescribeTaskQueueRequest
    resp = await client.workflow_service.describe_task_queue(DescribeTaskQueueRequest(
        namespace=namespace, task_queue=TaskQueue(name=QUEUE["media_local"]),
        task_queue_type=TaskQueueType.TASK_QUEUE_TYPE_ACTIVITY))
    return [{"identity": p.identity, "last_seen": p.last_access_time.ToSeconds()} for p in resp.pollers]


def workflow_id(job_id: str) -> str:
    return f"job-{job_id}"


class Activities:
    """The activities, bound to the runner of this process (and to the engine, to wake workflows)."""

    def __init__(self, runner, wake, heartbeat_s: float = HEARTBEAT_S, publish=None, recover=None):
        self.runner, self.wake, self.heartbeat_s = runner, wake, heartbeat_s
        self.publish = publish                          # the scheduled posts' tick of the gateway (lane "publish")
        self.recover_fn = recover                       # runner.recover_interrupted(store, busy=…) of the gateway
        self.busy = 0                                   # activities running now (past the gate)
        self.housekept: dict[str, float] = {}           # lane → time.monotonic() its last housekeeping ended
        self._lock = threading.Lock()
        self.gate = threading.Event()                   # always open in the studio; the golden closes it between
        self.gate.set()                                 # the steps of a scenario (Engine.hold / settle)
        self.budget: int | None = None                  # golden: job runs left in this step (None = no limit)
        # golden step = one runner.tick(): housekeeping and the run one after the other, never the agent lane's own
        # housekeeping (the threads' golden never called tick_agent) — the studio keeps both lanes concurrent
        self.serial = threading.RLock()
        self.step_t0 = 0.0                              # golden: when this step began (a run waits for a housekeeping after it)
        self.step_housework = False                     # golden: the runner lane's housework ran in this step (once, like tick())
        self.running: set[str] = set()                  # jobs between `begin` and their last `step_<kind>` (G4.2b)
        self.stopping = False                           # Engine.stop: what passes the gate now does nothing

    def _enter(self) -> None:
        self.gate.wait()
        with self._lock:
            self.busy += 1

    def _leave(self) -> None:
        with self._lock:
            self.busy -= 1

    @contextlib.contextmanager
    def _alive(self, name: str):
        """Heartbeats for the whole activity, the wait at the gate included: a task the server handed to a worker that
        then died (gateway killed, the golden rebinding its engine on the same server) times out on its heartbeat and
        is retried in seconds — not after its start_to_close (30 min for housekeeping)."""
        stop = threading.Event()
        ctx = contextvars.copy_context()                        # activity.heartbeat needs this activity's context

        def beat():
            while not stop.wait(self.heartbeat_s):
                ctx.run(activity.heartbeat)
        threading.Thread(target=beat, name=f"heartbeat-{name}", daemon=True).start()
        try:
            yield
        finally:
            stop.set()

    def _snapshot(self, job_id: str, ran: bool) -> Snapshot:
        row = self.runner.store.get(job_id)
        if not row:
            return Snapshot(state="gone", ran=ran)
        stage = self.runner._next_stage(job_id)
        lane_for = getattr(self.runner, "lane_for", None)        # agent · model (ADR-0054) · runner
        lane = lane_for(job_id, stage) if callable(lane_for) else (
            "agent" if (stage is None or self.runner._agent_step(job_id, stage)) else "runner")
        runnable = job_id in {j["job_id"] for j in self.runner.store.runnable()}
        return Snapshot(state=row["state"], resume_at=row.get("resume_at"), lane=lane, ran=ran, runnable=runnable)

    @activity.defn(name="recover")
    def recover(self) -> list[str]:
        """StudioStartWorkflow (G4.5): no gate (the golden never passes a recover) — it runs once, at start."""
        return list(self.recover_fn()) if self.recover_fn else []

    @activity.defn(name="housekeeping")
    def housekeeping(self, lane: str) -> list[str]:
        with self._alive(f"housekeeping-{lane}"):
            self._enter()
            try:
                if self.stopping:                               # the engine stops (gateway shutdown, golden rebinds)
                    return []
                return self._housekeeping(lane)
            finally:
                self.housekept[lane] = time.monotonic()
                self._leave()

    def _housekeeping(self, lane: str) -> list[str]:
        r = self.runner
        if lane == "publish":                                   # scheduled posts (PB7 / PB8) — what the 30 s thread did
            if self.publish:
                self.publish()
            return []
        if self.budget is not None:                             # golden step (Engine.settle(runs=…))
            with self.serial:
                if lane == "runner" and not self.step_housework:   # once per step, before the run — a later tick of
                    self._housework(lane)                           # the same step only wakes (else _series_tick could
                    self.step_housework = True                      # make the next episode one step early)
                jobs = [j["job_id"] for j in r.store.runnable()]
            for jid in jobs:
                self.wake(jid)
            return jobs
        self._housework(lane)
        jobs = [j["job_id"] for j in r.store.runnable()]
        for jid in jobs:
            self.wake(jid)
        return jobs

    def _housework(self, lane: str) -> None:
        r = self.runner
        try:
            with r._cmd_lock:                                   # the same steps, in the same order, as tick / tick_agent
                r._pickup_agent_work()
                if lane == "runner":
                    r._music_timeouts()
                    r._release_daily_holds()
                    r._resume_after_orphans()
                    r._settle_drafts()
                r._series_tick()
        except Exception:                                       # like the threads: logged, the next tick tries again
            traceback.print_exc()
            r.store.log(None, "agent_lane_error" if lane == "agent" else "runner_error", traceback.format_exc()[-1500:])

    @activity.defn(name="advance")
    def advance(self, job_id: str, lane: str) -> Snapshot:
        self._enter()
        try:
            return self._advance(job_id, lane)
        finally:
            self._leave()

    def _advance(self, job_id: str, lane: str) -> Snapshot:
        r = self.runner
        job = r.store.get(job_id)
        if not job or job_id not in {j["job_id"] for j in r.store.runnable()} or r._blocked(job_id):
            return self._snapshot(job_id, ran=False)
        snap = self._snapshot(job_id, ran=False)
        if snap.lane != lane:                                   # not this lane's step: tell the workflow where it goes
            return snap
        stop = threading.Event()
        ctx = contextvars.copy_context()                        # activity.heartbeat needs this activity's context

        def beat():
            while not stop.wait(self.heartbeat_s):
                ctx.run(activity.heartbeat)
        threading.Thread(target=beat, name=f"heartbeat-{job_id}", daemon=True).start()
        golden = self.budget is not None
        if golden:                                              # golden step = one runner.tick(): one job, the oldest
            self.serial.acquire()
            with self._lock:
                first = next((j["job_id"] for j in r.store.runnable() if not r._blocked(j["job_id"])), None)
                fresh = self.housekept.get("runner", 0) > self.step_t0     # tick(): housekeeping first, then the job
                if self.budget <= 0 or job_id != first or not fresh:
                    stop.set()
                    self.serial.release()
                    return self._snapshot(job_id, ran=False)
                self.budget -= 1
        try:
            r._run_once(job, agent_lane=(lane == "agent"))
        except Exception:                                       # the runner thread logged and went on: same here
            traceback.print_exc()
            r.store.log(None, "agent_lane_error" if lane == "agent" else "runner_error", traceback.format_exc()[-1500:])
        finally:
            stop.set()
            if golden:
                self.serial.release()
        return self._snapshot(job_id, ran=True)


    # ---- G4.2b (ADR-0023): one run = begin, then one activity per stage — Runner.begin / Runner.step, the same code
    #      the threads run. The type of each (AGENTS.md rule 5) is in workflows.STEP_KINDS.
    def _kind(self, job_id: str) -> str:
        k = self.runner.step_kind(job_id)
        return k if k in STEP_KINDS else "other"

    @activity.defn(name="begin")
    def begin(self, job_id: str, lane: str) -> StepResult:
        with self._alive(f"begin-{job_id}"):
            self._enter()
            try:
                if self.stopping:                               # no new run while the engine stops
                    return StepResult(False, self._snapshot(job_id, ran=False))
                with trace.job_span(job_id, "activity begin", lane=lane):      # ADR-0031
                    return self._begin(job_id, lane)
            finally:
                self._leave()

    def _begin(self, job_id: str, lane: str) -> StepResult:
        r = self.runner
        job = r.store.get(job_id)
        if not job or job_id not in {j["job_id"] for j in r.store.runnable()} or r._blocked(job_id):
            return StepResult(False, self._snapshot(job_id, ran=False))
        snap = self._snapshot(job_id, ran=False)
        if snap.lane != lane:                                   # not this lane's step: tell the workflow where it goes
            return StepResult(False, snap)
        if self.budget is not None:                             # golden step = one runner.tick(): one job, the oldest,
            with self.serial, self._lock:                       # after this step's housekeeping
                first = next((j["job_id"] for j in r.store.runnable() if not r._blocked(j["job_id"])), None)
                fresh = self.housekept.get("runner", 0) > self.step_t0
                if self.budget <= 0 or job_id != first or not fresh:
                    return StepResult(False, self._snapshot(job_id, ran=False))
                self.budget -= 1
        with r._active_lock:                                    # like _run_once: never two runs of one job
            if job_id in r._active:
                return StepResult(False, snap)
            r._active.add(job_id)
        try:
            go = r.begin(job)
        except Exception:                                       # the runner thread logged and went on: same here
            traceback.print_exc()
            r.store.log(None, "agent_lane_error" if lane == "agent" else "runner_error", traceback.format_exc()[-1500:])
            go = False
        if not go:
            self._end_run(job_id)
            return StepResult(False, self._snapshot(job_id, ran=True))
        self.running.add(job_id)
        return StepResult(True, self._snapshot(job_id, ran=True), kind=self._kind(job_id))

    def _end_run(self, job_id: str) -> None:
        self.running.discard(job_id)
        with self.runner._active_lock:
            self.runner._active.discard(job_id)

    def _step(self, job_id: str, lane: str, last: str | None, repeats: int) -> StepResult:
        r = self.runner
        stop = threading.Event()
        ctx = contextvars.copy_context()                        # activity.heartbeat needs this activity's context

        def beat():
            while not stop.wait(self.heartbeat_s):
                ctx.run(activity.heartbeat)
        threading.Thread(target=beat, name=f"heartbeat-{job_id}", daemon=True).start()
        with r._active_lock:                                    # a retry after a crash: this process never ran begin
            r._active.add(job_id)
        self.running.add(job_id)
        try:
            go, last, repeats = r.step(job_id, lane == "agent", last, repeats, lane=lane)
        except Exception:
            traceback.print_exc()
            r.store.log(None, "agent_lane_error" if lane == "agent" else "runner_error", traceback.format_exc()[-1500:])
            go = False
        finally:
            stop.set()
        if not go:
            self._end_run(job_id)
            return StepResult(False, self._snapshot(job_id, ran=True), last, repeats)
        return StepResult(True, self._snapshot(job_id, ran=True), last, repeats, kind=self._kind(job_id))


class TaskActivities:
    """run_task (G4.3b): what TaskManager.tick() did, for one task — several of them at once on the tasks queue."""

    def __init__(self, tasks, heartbeat_s: float = HEARTBEAT_S, poll_s: float = 0.5):
        self.tasks, self.heartbeat_s, self.poll_s = tasks, heartbeat_s, poll_s

    @activity.defn(name="run_task")
    def run_task(self, tid: int) -> str:
        tm, last_beat = self.tasks, 0.0
        while True:
            with tm.lock:                                       # the same lock as submit / cancel / tick
                t = tm.get(tid)
                if t is None:
                    return "gone"
                p = tm.procs.get(tid)
                if p is not None:
                    tm.reap(tid, p)
                elif t["state"] == "queued":
                    tm.try_start(t)
                t = tm.get(tid)
                if t["state"] not in ("queued", "running") and tid not in tm.procs:
                    return t["state"]
                if t["state"] == "running" and tid not in tm.procs:
                    return "interrupted"                        # running in a gateway that is gone
            if time.monotonic() - last_beat >= self.heartbeat_s:
                activity.heartbeat()
                last_beat = time.monotonic()
            time.sleep(self.poll_s)


def _step_activity(kind: str):
    @activity.defn(name=f"step_{kind}")
    def run(self, job_id: str, lane: str, last: str | None, repeats: int) -> StepResult:
        self._enter()
        try:
            with trace.job_span(job_id, f"activity step_{kind}", lane=lane, kind=kind):   # ADR-0031
                return self._step(job_id, lane, last, repeats)
        finally:
            self._leave()
    run.__name__ = run.__qualname__ = f"step_{kind}"
    return run


for _k in STEP_KINDS:
    setattr(Activities, f"step_{_k}", _step_activity(_k))


class Engine:
    def __init__(self, runner, address: str | None = None, namespace: str | None = None, tick_s: float | None = None,
                 hold: bool = False, heartbeat_s: float | None = None, publish=None, recover=None):
        self.runner = runner
        self.address = address or temporal_address()
        self.namespace = namespace or temporal_namespace()
        self.tick_s = tick_s                                    # None = the threads' period (workflows.TICK_S)
        self.heartbeat_s = heartbeat_s                          # tests: seconds between heartbeats (timeout = 4×)
        self.publish = publish                                  # the scheduled posts' tick (G4.3a), or None
        self.recover = recover                                  # recover_interrupted of the gateway (G4.5), or None
        self.resumed: list[str] = []                            # what it put back in the queue
        self.lanes = ("runner", "agent", "publish") if publish else ("runner", "agent")
        self.acts: Activities | None = None
        self._hold = hold                                       # golden: start with the gate closed
        self.loop: asyncio.AbstractEventLoop | None = None
        self.client: Client | None = None
        self._ready = threading.Event()
        self._stop: asyncio.Event | None = None
        self._error: BaseException | None = None

    # ---- from any thread
    def notify(self, job_id: str, cmd=None) -> None:
        """Wake (or start) the workflow of a job — Runner.handle after a command (signal `command`, its Command v1),
        the tick for runnable jobs (signal `changed`)."""
        if not job_id or not self.loop or not self.client:
            return
        fut = asyncio.run_coroutine_threadsafe(self._signal(job_id, cmd), self.loop)
        if threading.current_thread() is not self._thread:
            fut.result(timeout=30)

    async def _signal(self, job_id: str, cmd=None) -> WorkflowHandle:
        sig = {"start_signal": "command", "start_signal_args": [to_message(cmd)]} if cmd else {"start_signal": "changed"}
        return await self.client.start_workflow(
            VideoProductionWorkflow.run, args=[job_id, self.heartbeat_s * 4 if self.heartbeat_s else None],
            id=workflow_id(job_id), task_queue=QUEUE["workflow"],
            id_reuse_policy=WorkflowIDReusePolicy.ALLOW_DUPLICATE, **sig)

    def start(self, start_server: bool = True, timeout_s: float = 60) -> "Engine":
        if start_server and not server_up():                    # compose's Temporal on the port already: use it
            temporal_dev.start()
        self._thread = threading.Thread(target=lambda: asyncio.run(self._main()), name="temporal-engine", daemon=True)
        self._thread.start()
        if not self._ready.wait(timeout_s) or self._error:
            why = self._error or f"chưa sẵn sàng sau {timeout_s:.0f} s"
            self.stop()                                         # nothing of a failed start keeps running on its own
            raise RuntimeError(f"Temporal engine did not start: {why!r}")
        self.runner.on_change = self.notify                     # Runner.handle → signal (façade, ADR-0022)
        return self

    def idle(self, since: float) -> bool:
        """Nothing runs, nothing is runnable, and both lanes housekept after `since` (time.monotonic()) — golden /
        tests wait for this where the threads' golden called runner.tick() once."""
        a = self.acts
        if not a or a.busy or a.running or not all(a.housekept.get(lane, 0) > since for lane in ("runner", "agent")):
            return False
        return a.budget == 0 or not [j for j in self.runner.store.runnable() if not self.runner._blocked(j["job_id"])]

    def settle(self, timeout_s: float = 180, runs: int | None = None) -> None:
        """Golden / tests: let the engine work until it is idle, then close the gate again and let what slipped
        through end. runs=1: at most one job run, the oldest runnable — exactly one runner.tick() of the threads'
        golden (ADR-0022)."""
        a = self.acts
        t0 = a.step_t0 = time.monotonic()
        a.step_housework = False
        a.budget = runs
        a.gate.set()
        while not self.idle(t0):
            if time.monotonic() - t0 > timeout_s:
                now = time.monotonic()
                raise TimeoutError(f"engine still busy after {timeout_s:.0f}s: {self._describe_ticks()}; running {a.busy}, housekept "
                                   f"{ {k: round(now - v, 1) for k, v in a.housekept.items()} } s ago, runnable "
                                   f"{[(j['job_id'], j['state'], self.runner._blocked(j['job_id'])) for j in self.runner.store.runnable()]}")
            time.sleep(0.05)
        a.gate.clear()
        while a.busy:
            time.sleep(0.05)
        a.budget = None

    def _describe_ticks(self) -> str:
        """For a stuck engine: the state of both tick workflows and what they wait for."""
        async def one(lane: str) -> str:
            try:
                d = await self.client.get_workflow_handle(f"studio-tick-{lane}").describe()
                pend = [(p.activity_type.name, p.state, p.attempt, p.last_failure.message if p.last_failure else "")
                        for p in d.raw_description.pending_activities]
                return f"{lane}={d.status.name if d.status else '?'} pending={pend}"
            except Exception as exc:                            # noqa: BLE001 — a diagnostic must not raise
                return f"{lane}=? ({exc})"
        out = []
        for lane in ("runner", "agent"):
            try:
                out.append(asyncio.run_coroutine_threadsafe(one(lane), self.loop).result(10))
            except Exception as exc:                            # noqa: BLE001
                out.append(f"{lane}=? ({exc})")
        return " · ".join(out)

    def start_task(self, tid: int, from_loop: bool = False) -> None:
        """The workflow of a UI task just inserted (TaskManager.submit) — it starts the process (or waits for the GPU)."""
        coro = self.client.start_workflow(OpsTaskWorkflow.run, tid, id=f"task-{tid}", task_queue=QUEUE["workflow"],
                                          id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING)
        if from_loop:
            asyncio.ensure_future(coro)
            return
        fut = asyncio.run_coroutine_threadsafe(coro, self.loop)
        if threading.current_thread() is not self._thread:
            fut.result(timeout=30)

    def stop(self) -> None:
        tasks = getattr(self.runner, "tasks", None)
        if tasks is not None and getattr(tasks, "engine", None) is self:
            tasks.engine = None
        if self.acts:
            self.acts.stopping = True                           # first: what the gate lets through below does nothing
            self.acts.gate.set()                                # nothing may wait at a closed gate while stopping
        if self.loop and self._stop:
            self.loop.call_soon_threadsafe(self._stop.set)
            self._thread.join(15)
        self.runner.on_change = None

    # ---- the engine thread
    def model_slots(self) -> int:
        """Activities at once on the `model` lane (ADR-0054); 0 = no model lane (a runner without the method: tests)."""
        f = getattr(self.runner, "model_lane_slots", None)
        return f() if callable(f) else 0

    async def _main(self) -> None:
        try:
            self.loop = asyncio.get_running_loop()
            self._stop = asyncio.Event()
            self.client = await connect_temporal(self.address, self.namespace)
            await wait_namespace(self.client, self.namespace)
            acts = self.acts = Activities(self.runner, self._wake_from_activity, self.heartbeat_s or HEARTBEAT_S,
                                          self.publish, self.recover)
            if self._hold:
                acts.gate.clear()
            workers = [
                Worker(self.client, task_queue=QUEUE["workflow"],
                       workflows=[VideoProductionWorkflow, StudioTickWorkflow, OpsTaskWorkflow, StudioStartWorkflow],
                       workflow_runner=WORKFLOW_RUNNER),
                *(Worker(self.client, task_queue=QUEUE[lane],
                         activities=[acts.housekeeping, acts.recover, acts.advance, acts.begin,
                                     *(getattr(acts, f"step_{k}") for k in STEP_KINDS)],
                         activity_executor=ThreadPoolExecutor(1, thread_name_prefix=f"lane-{lane}"),
                         max_concurrent_activities=1) for lane in self.lanes),
                Worker(self.client, task_queue=QUEUE["start"], activities=[acts.recover],   # StudioStartWorkflow
                       activity_executor=ThreadPoolExecutor(1, thread_name_prefix="start"), max_concurrent_activities=1),
            ]
            slots = self.model_slots()
            if slots:                                           # ADR-0054: creative steps calling a model over the network,
                workers.append(Worker(self.client, task_queue=QUEUE["model"],     # several at once, no housekeeping
                                      activities=[acts.begin, *(getattr(acts, f"step_{k}") for k in STEP_KINDS)],
                                      activity_executor=ThreadPoolExecutor(slots, thread_name_prefix="lane-model"),
                                      max_concurrent_activities=slots))
            tasks = getattr(self.runner, "tasks", None)             # the TaskManager of the gateway (UI tasks)
            if tasks is not None:
                ta = TaskActivities(tasks, self.heartbeat_s or HEARTBEAT_S)
                workers.append(Worker(self.client, task_queue=QUEUE["tasks"], activities=[ta.run_task],
                                      activity_executor=ThreadPoolExecutor(16, thread_name_prefix="task"),
                                      max_concurrent_activities=16))
            for lane in self.lanes:
                try:
                    await self.client.start_workflow(StudioTickWorkflow.run, args=[lane, self.tick_s, self.heartbeat_s * 4 if self.heartbeat_s else None], id=f"studio-tick-{lane}",
                                                      task_queue=QUEUE["workflow"],
                                                      id_conflict_policy=WorkflowIDConflictPolicy.USE_EXISTING)
                except WorkflowAlreadyStartedError:
                    pass
            async with contextlib.AsyncExitStack() as stack:
                for w in workers:
                    await stack.enter_async_context(w)
                if self.recover is not None:                    # G4.5: recover_interrupted, once, as a workflow
                    self.resumed = await self.client.execute_workflow(
                        StudioStartWorkflow.run, id=f"studio-start-{time.time_ns()}", task_queue=QUEUE["workflow"])
                if tasks is not None:
                    tasks.engine = self                         # submit → OpsTaskWorkflow (G4.3b)
                    for t in tasks.active():                    # queued before the engine was up: their workflow now
                        self.start_task(t["id"], from_loop=True)
                self._ready.set()
                presence_loop = asyncio.create_task(self._presence_loop())
                await self._stop.wait()
                presence_loop.cancel()
        except BaseException as exc:                            # noqa: BLE001 — reported by start()
            self._error = exc
            self._ready.set()

    async def _presence_loop(self, every_s: float = PRESENCE_S) -> None:
        """Where this process has no media models (hosting): which local media workers poll media-local → presence.json
        (ADR-0014, G8.7) — the capability media.local_worker and the app's pill read it. Errors never stop the engine."""
        from libs.platform import capabilities, presence
        if capabilities.enabled("media.gpu_models"):
            return                                          # the models are on this machine: no worker to wait for
        while True:
            try:
                presence.write(QUEUE["media_local"], await media_workers(self.client, self.namespace))
            except Exception as exc:                        # noqa: BLE001
                import logging
                logging.getLogger("duti.presence").warning("describe task queue failed: %s", str(exc)[:200])
            await asyncio.sleep(every_s)

    def _wake_from_activity(self, job_id: str) -> None:
        """Called inside an activity thread: hand the signal to the engine loop, wait for it."""
        asyncio.run_coroutine_threadsafe(self._signal(job_id), self.loop).result(timeout=30)

