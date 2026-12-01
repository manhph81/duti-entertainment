"""Temporal workflows of the orchestrator, G4.2a (ADR-0022): a durable shell around services/orchestrator/runner.py.

Deterministic only (AGENTS.md rule 5): no IO, no clock, no random here — the activities (temporal_worker.py) do the
work with the same Runner as the threads did; this module decides what comes next from what they report.

  VideoProductionWorkflow  (id job-<id>)   run the job on the agent lane or the runner lane — since G4.2b one activity
                                           per stage: begin, step_<kind> … (ADR-0023; before: one `advance`) — then
                                           wait: for a signal (`command` from Runner.handle, `changed` from the tick),
                                           or until resume_at (quota, daily limit — a durable timer), or end
  StudioTickWorkflow       (id studio-tick-<lane>)   the global part of Runner.tick / tick_agent every few seconds;
                                           the activity wakes the workflow of every runnable job (signal-with-start)
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from temporalio import workflow
from temporalio.common import RetryPolicy

QUEUE = {"runner": "orchestrator-runner", "agent": "orchestrator-agent", "workflow": "orchestrator-workflows",
         "model": "orchestrator-model",                # ADR-0054: creative steps calling a model over the network
         "publish": "orchestrator-publish",            # publish: its own queue, a long render never delays a post
         "tasks": "orchestrator-tasks",                # UI tasks (OpsTask): several at once, GPU ones one by one
         "media_local": "media-local",                 # the studio machine's media worker connected to hosting (ADR-0014, G8.7)
         "start": "orchestrator-start"}                # recover at engine start: never behind a resumed long step
TICK_S = {"runner": 3.0, "agent": 2.0, "publish": 30.0}   # the threads waited 1–3 s / 0.5–2 s / 30 s between ticks
END = ("done", "cancelled", "gone")
CONTINUE_AFTER = 500                                   # iterations before continue-as-new: a bounded history
ONCE = RetryPolicy(maximum_attempts=1)                 # the runner records its own failures (failed + LINE): never twice
# ADR-0023 (4.4): a step that did not report back — its worker died (kill -9, the machine stopped), its heartbeat
# timed out — runs again, as often as needed: a stage is idempotent (checkpoints; assets.sh / render.sh skip what is
# done). An error of the work itself never reaches here: the runner records it (failed + LINE) and returns.
AFTER_CRASH = RetryPolicy(initial_interval=timedelta(seconds=5), backoff_coefficient=2.0,
                          maximum_interval=timedelta(minutes=1), maximum_attempts=0)
START_QUEUE = "start-own-queue"                        # workflow.patched(): before it, recover ran on the runner queue
PER_STEP = "g4-per-step"                             # workflow.patched(): before it, one `advance` per run (G4.2a)
# the kind of a step → its activity (C / R / P of AGENTS.md rule 5 — ADR-0023):
#   creative C (versions/ + invalidate) · assets C · edit R · compose C · finish P (the video went to LINE) · other R
STEP_KINDS = ("creative", "assets", "edit", "compose", "finish", "other")


@dataclass
class Snapshot:
    """What an `advance` activity reports (temporal_worker.advance)."""
    state: str                                         # jobs.state, or "gone" (no row any more)
    resume_at: float | None = None                     # paused until (quota reset, tomorrow)
    lane: str = "runner"                               # where the job's next step belongs
    ran: bool = False                                  # Runner.run was called
    runnable: bool = False                             # in store.runnable(): queued, or paused and its time has come


@dataclass
class StepResult:
    """What `begin` / `step_<kind>` report (temporal_worker): go on? and the job as it is now."""
    go: bool
    snap: Snapshot
    last: str | None = None                            # the stage of this run so far (Runner.step's loop state)
    repeats: int = 0
    kind: str = "finish"                               # the kind of the next step (STEP_KINDS)


def next_action(s: Snapshot, lane_used: str, now: float) -> tuple[str, float | None]:
    """→ ("end" | "switch" | "until" | "wait", seconds). Pure: the decision table of ADR-0022, tested on its own.

    switch = runnable, but its next step belongs to the other lane: run it there at once;
    until  = wait for a signal or `seconds` (paused with resume_at); wait = only a signal wakes it."""
    if s.state in END:
        return "end", None
    if s.lane != lane_used and s.runnable:
        return "switch", None
    if s.state == "paused" and s.resume_at:
        return "until", max(0.0, s.resume_at - now)
    return "wait", None


@workflow.defn
class VideoProductionWorkflow:
    def __init__(self) -> None:
        self.changes = 0
        self.last: Snapshot | None = None
        self.stage: str | None = None                  # the stage running / last run (query)
        self.last_command: dict | None = None          # the last Command v1 (ADR-0020) Runner.handle sent

    @workflow.signal
    def changed(self) -> None:                         # the tick: the job may run (nothing else to say)
        self.changes += 1

    @workflow.signal
    def command(self, msg: dict) -> None:              # Runner.handle after a LINE / UI command on this job
        self.changes += 1
        self.last_command = msg

    @workflow.query
    def state(self) -> dict | None:
        if self.last is None:
            return None
        return {"state": self.last.state, "lane": self.last.lane, "resume_at": self.last.resume_at, "stage": self.stage,
                "command": (self.last_command or {}).get("name")}

    async def _run_steps(self, job_id: str, lane: str, heartbeat: timedelta) -> Snapshot:
        """One run: begin, then one activity per stage, named by its kind (ADR-0023) — Runner.run's loop."""
        b = await workflow.execute_activity(
            "begin", args=[job_id, lane], result_type=StepResult, task_queue=QUEUE[lane],
            start_to_close_timeout=timedelta(minutes=10), heartbeat_timeout=heartbeat, retry_policy=AFTER_CRASH)
        if not b.go:
            return b.snap
        last, repeats, kind = None, 0, b.kind
        while True:
            r = await workflow.execute_activity(
                f"step_{kind}", args=[job_id, lane, last, repeats], result_type=StepResult, task_queue=QUEUE[lane],
                start_to_close_timeout=timedelta(hours=24), heartbeat_timeout=heartbeat, retry_policy=AFTER_CRASH)
            last, repeats = r.last, r.repeats
            self.stage = last
            if not r.go:
                return r.snap
            kind = r.kind

    @workflow.run
    async def run(self, job_id: str, heartbeat_timeout_s: float | None = None) -> str:
        # heartbeat_timeout_s: tests (kill -9 in seconds); the studio leaves it None = 2 minutes
        heartbeat = timedelta(seconds=heartbeat_timeout_s) if heartbeat_timeout_s else timedelta(minutes=2)
        lane = "agent"                                 # the agent lane looks first: chat hand-offs never wait
        per_step = workflow.patched(PER_STEP)          # histories from before G4.2b keep their one `advance` per run
        for _ in range(CONTINUE_AFTER):
            seen = self.changes
            if per_step:
                snap = await self._run_steps(job_id, lane, heartbeat)
            else:
                snap = await workflow.execute_activity(
                    "advance", args=[job_id, lane], result_type=Snapshot, task_queue=QUEUE[lane],
                    start_to_close_timeout=timedelta(hours=24), heartbeat_timeout=timedelta(minutes=2), retry_policy=ONCE)
            self.last = snap
            action, secs = next_action(snap, lane, workflow.now().timestamp())
            if action == "end":
                return snap.state
            if action == "switch":
                lane = snap.lane
                continue
            lane = "agent"
            if action == "until":
                try:
                    await workflow.wait_condition(lambda: self.changes > seen, timeout=timedelta(seconds=secs))
                except TimeoutError:
                    pass                               # the time has come: advance
            else:
                await workflow.wait_condition(lambda: self.changes > seen)
        workflow.continue_as_new(args=[job_id, heartbeat_timeout_s])


@workflow.defn
class StudioTickWorkflow:
    @workflow.run
    async def run(self, lane: str, tick_s: float | None = None, heartbeat_timeout_s: float | None = None) -> None:
        # housekeeping is idempotent (type R: it only wakes jobs, its own errors are logged and swallowed): a task its
        # worker never reported (killed, or a golden engine rebound on the same server) times out on its heartbeat and
        # runs again, instead of holding the lane for its 30 min start_to_close. Options only: histories still replay.
        heartbeat = timedelta(seconds=heartbeat_timeout_s) if heartbeat_timeout_s else timedelta(minutes=2)
        for _ in range(CONTINUE_AFTER):
            await workflow.execute_activity(
                "housekeeping", lane, task_queue=QUEUE[lane], start_to_close_timeout=timedelta(minutes=30),
                heartbeat_timeout=heartbeat, retry_policy=AFTER_CRASH)
            await workflow.sleep(timedelta(seconds=tick_s or TICK_S[lane]))      # tests / golden: a short period
        workflow.continue_as_new(args=[lane, tick_s, heartbeat_timeout_s])


@workflow.defn
class OpsTaskWorkflow:
    """One UI task (G4.3b, ADR-0023; services/orchestrator/tasks.py, 25 whitelisted kinds — argv built from checked
    params, never a command line from the browser). Its activity waits for the GPU if the task needs it, runs the
    process, reaps it; a cancel is TaskManager.cancel (it kills the group, the activity then ends). Type R, one attempt:
    a gateway that dies takes its tasks with it (interrupted, like before)."""

    @workflow.run
    async def run(self, tid: int) -> str:
        return await workflow.execute_activity(
            "run_task", tid, task_queue=QUEUE["tasks"], start_to_close_timeout=timedelta(hours=48),   # LoRA training
            heartbeat_timeout=timedelta(minutes=2), retry_policy=ONCE)


@workflow.defn
class StudioStartWorkflow:
    """Once per engine start (G4.5, ADR-0023): jobs a previous gateway left `running` → queued (machine_restart), or
    paused while an orphan process of it still works on them — services/orchestrator/runner.recover_interrupted, the
    same lines and LINE messages as before; the steps themselves resume by Temporal (a retry after the crash)."""

    @workflow.run
    async def run(self) -> list[str]:
        # 2026-12-08: on the runner queue (1 activity at a time) recover waited behind the render a crash left — the
        # gateway's 60 s start timed out and :8080 never came up. Its own queue; older histories keep the runner one.
        queue = QUEUE["start"] if workflow.patched(START_QUEUE) else QUEUE["runner"]
        return await workflow.execute_activity("recover", task_queue=queue,
                                               start_to_close_timeout=timedelta(minutes=10), retry_policy=ONCE)
