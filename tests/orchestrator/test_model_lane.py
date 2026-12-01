"""ADR-0054: the `model` lane — creative steps that call a model over the network (local + api:…, claude) run there, so
a render / compose / voices of another job never waits behind them (2026-12-09: job 0058's 64 s render waited 10 min
behind job 0059's Gemini calls on the one-slot runner lane)."""
from __future__ import annotations

import asyncio
import time
from pathlib import Path

import pytest

from libs.contracts.studio_config import config
from services.notify import line_api
from services.notify.commands import parse_text
from services.orchestrator.runner import ClaudeResult, Runner
from services.orchestrator.store import Store
from services.orchestrator.workflows import QUEUE
from tests.orchestrator.test_workflows import FakeRunner, needs_cli

API = {"engine": "local", "model": "api:acc:gemini-3.7-flash"}
OLLAMA = {"engine": "local", "model": "qwen3:14b"}
CLAUDE = {"engine": "claude", "model": None}
CHAT = {"engine": "chat", "model": None}


def _runner(tmp_path: Path, monkeypatch, slots: int = 2) -> Runner:
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0001").mkdir()
    store = Store(tmp_path / "studio.db")
    cfg = {**config(), "orchestrator": {"model_lane_slots": slots}}
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True),
               script=lambda a, l: 0, cfg=cfg)
    r.handle(parse_text("video Một"), "Uowner")                 # 0002
    r.handle(parse_text("video Hai"), "Uowner")                 # 0003
    return r


@pytest.mark.parametrize(("stage", "engine", "lane"), [
    (None, API, "agent"),                                        # every step done: _finish on the agent lane
    ("script", CHAT, "agent"),                                   # Agent chat: a hand-off
    ("script", API, "model"),                                    # Gemini through local-ai-agent
    ("package", CLAUDE, "model"),                                # the claude CLI waits on the network too
    ("intake", OLLAMA, "runner"),                                # Ollama: the GPU, gpu-lock on the runner lane
    ("assets", API, "runner"),                                   # not creative
    ("render", CLAUDE, "runner"),
])
def test_the_lane_of_a_step(tmp_path, monkeypatch, stage, engine, lane):
    r = _runner(tmp_path, monkeypatch)
    monkeypatch.setattr(r, "engine_for", lambda jid, st: engine)
    assert r.lane_for("0002", stage) == lane


def test_no_model_lane_when_its_slots_are_0(tmp_path, monkeypatch):
    r = _runner(tmp_path, monkeypatch, slots=0)
    monkeypatch.setattr(r, "engine_for", lambda jid, st: API)
    assert r.model_lane_slots() == 0 and r.lane_for("0002", "script") == "runner"


def test_a_lane_hands_back_a_step_of_the_other_lane(tmp_path, monkeypatch):
    """The runner lane never runs a model-lane step and the model lane runs nothing else: the job goes back to queued,
    its workflow moves it (switch). The tick (lane None) runs every step as before."""
    r = _runner(tmp_path, monkeypatch)
    monkeypatch.setattr(r, "engine_for", lambda jid, st: API)
    assert r._next_stage("0002") == "intake"
    r.store.update("0002", state="running")
    assert r.step("0002", False, None, 0, lane="runner") == (False, "intake", 0)
    assert r.store.get("0002")["state"] == "queued"
    monkeypatch.setattr(r, "engine_for", lambda jid, st: OLLAMA)
    r.store.update("0002", state="running")
    assert r.step("0002", False, None, 0, lane="model") == (False, "intake", 0)
    assert r.store.get("0002")["state"] == "queued"


def test_a_job_on_the_model_lane_waits_for_no_render(tmp_path, monkeypatch):
    """queue_info (the app's "đang xếp hàng sau …"): only the runner lane is one at a time."""
    r = _runner(tmp_path, monkeypatch)
    monkeypatch.setattr(r, "engine_for", lambda jid, st: API)
    r.store.update("0002", state="running", stage="render")      # 0002 renders on the runner lane
    q = r.queue_info("0003")
    assert q["lane"] == "model" and q["busy"] is None and q["ahead"] == [] and not q["agent"]
    monkeypatch.setattr(r, "engine_for", lambda jid, st: OLLAMA)
    q = r.queue_info("0003")
    assert q["lane"] == "runner" and q["busy"] == {"job": "0002", "stage": "render"}
    r.store.update("0002", stage="script")                       # 0002 calls Gemini: not in the runner lane's way
    monkeypatch.setattr(r, "engine_for", lambda jid, st: API if jid == "0002" else OLLAMA)
    assert r.queue_info("0003")["busy"] is None


class TwoJobs(FakeRunner):
    """0002 calls a model for 3 s (model lane), 0001 renders (runner lane)."""

    def __init__(self, store):
        super().__init__(store, [])
        self.stage = {"0001": "render", "0002": "script"}
        self.runs: dict[str, tuple] = {}

    def _next_stage(self, jid): return self.stage.get(jid)
    def _agent_step(self, jid, stage): return False
    def model_lane_slots(self): return 2
    def lane_for(self, jid, stage): return "agent" if stage is None else ("model" if stage == "script" else "runner")

    def step_kind(self, jid):
        s = self.stage.get(jid)
        return "finish" if s is None else ("creative" if s == "script" else "other")

    def step(self, jid, agent_lane, last, repeats, lane=None):
        stage, t0 = self.stage[jid], time.monotonic()
        if stage == "script":
            time.sleep(3)                                        # the Gemini call
        self.runs[jid] = (lane, t0, time.monotonic())
        self.stage[jid] = None
        self.store.update(jid, state="done")
        return False, stage, 0


@needs_cli
def test_a_render_does_not_wait_for_a_model_call_of_another_job(tmp_path, monkeypatch):
    from temporalio.testing import WorkflowEnvironment
    from temporalio.worker import Replayer

    from services.orchestrator import temporal_dev
    from services.orchestrator.temporal_worker import WORKFLOW_RUNNER, Engine, workflow_id
    from services.orchestrator.workflows import StudioTickWorkflow, VideoProductionWorkflow

    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1")                                      # the model call first …
    store.add("0001", "U1")                                      # … the render after it
    runner = TwoJobs(store)

    async def scenario():
        async with await WorkflowEnvironment.start_local(dev_server_existing_path=str(temporal_dev.BIN)) as env:
            engine = Engine(runner, address=env.client.service_client.config.target_host, tick_s=0.2).start(start_server=False)
            try:
                for _ in range(150):                                 # the tick starts both workflows within seconds
                    if len(runner.runs) == 2:
                        break
                    await asyncio.sleep(0.2)
                assert len(runner.runs) == 2, runner.runs
                for jid in ("0001", "0002"):
                    assert await asyncio.wait_for(env.client.get_workflow_handle(workflow_id(jid)).result(), 30) == "done"
                return await env.client.get_workflow_handle(workflow_id("0002")).fetch_history()
            finally:
                await asyncio.to_thread(engine.stop)

    history = asyncio.run(scenario())
    (lane_r, start_r, _), (lane_m, _, end_m) = runner.runs["0001"], runner.runs["0002"]
    assert (lane_r, lane_m) == ("runner", "model")
    assert start_r < end_m, runner.runs                          # the render ran while the model call was going on
    asyncio.run(Replayer(workflows=[VideoProductionWorkflow, StudioTickWorkflow], workflow_runner=WORKFLOW_RUNNER).replay_workflow(history))
    queues = [e.activity_task_scheduled_event_attributes.task_queue.name for e in history.events
              if e.HasField("activity_task_scheduled_event_attributes")]
    assert QUEUE["model"] in queues, queues
