"""The studio's MCP server for agents (ADR-0051): the tool table, the bff's agent policy, and the tools run against the
real bff (TestClient) — an agent reads jobs, never approves / publishes / starts long work, and what it does is logged
as an agent's (AgentActed), not a person's."""
from __future__ import annotations

import asyncio
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from libs.contracts import messages
from libs.platform import capabilities
from services.bff import agent_policy, api
from services.bff.mcp import tools as T
from services.notify import line_api
from services.orchestrator import checkpoint
from services.orchestrator import job as jobcli
from services.orchestrator.runner import Runner
from services.orchestrator.store import Store

ROOT = Path(__file__).resolve().parents[2]
TOKEN = "t0kenM"                  # the session token: must never reach the agent's tool output
AGENT = {agent_policy.HEADER: agent_policy.CLIENT}


class FakeTasks:
    """The UI task queue, without starting ./scripts/stage.sh."""

    def __init__(self):
        self.submitted: list[tuple[str, dict]] = []

    def submit(self, kind, params, busy_jobs=None):
        self.submitted.append((kind, dict(params)))
        return {"id": len(self.submitted), "kind": kind, "state": "queued"}

    def active(self):
        return []

    def summary(self):
        return {"running": [], "queued": len(self.submitted)}


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_MUSIC_DIR", str(tmp_path / "music"))
    monkeypatch.setattr(api, "_ollama", lambda: {"up": False, "loaded": []})
    monkeypatch.setattr(api, "_gpu", lambda: None)
    store = Store(tmp_path / "studio.db")
    runner = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: None, script=lambda a, l: 0)
    runner.creative_mode = "local"
    tasks = FakeTasks()
    app = FastAPI()
    router = api.router(store, runner, line_configured=lambda: True, token=TOKEN, tasks=tasks)
    app.include_router(router)
    jobcli.main(["new", "Thức trắng 1 đêm", "--audience", "Gen Z", "--id", "0001"])      # made with stage.sh, no store row
    checkpoint.write("0001", "intake", "completed", artifacts={"brief": "brief.json"})
    jobcli.main(["new", "Mẹo ngủ ngon", "--audience", "Gen Z", "--id", "0002"])          # from LINE, runner running
    store.add("0002", "U1")
    store.update("0002", state="running", stage="research")
    client = TestClient(app, base_url="http://127.0.0.1:8080")                       # a person (the app)
    studio = T.Studio("http://127.0.0.1:8080", client=TestClient(app, base_url="http://127.0.0.1:8080"))   # the agent
    return SimpleNamespace(app=app, router=router, client=client, store=store, tasks=tasks, root=tmp_path,
                           read=T.Tools(studio), write=T.Tools(studio, write=True))


def _agent(env):
    """A raw client of the agent: session cookie + the MCP header (to call routes no tool calls)."""
    c = env.client
    c.headers.update(AGENT)
    assert c.get("/api/session").status_code == 200
    return c


# ---------------------------------------------------------------- the table
def test_every_tool_calls_only_routes_of_the_agent_policy_and_every_route_is_used():
    used = {call for t in T.TOOLS for call in t.calls}
    assert used == set(agent_policy.ROUTES)
    assert {t.name for t in T.TOOLS if t.group == "read"} == {
        "studio_status", "jobs_list", "job_get", "job_artifact", "job_next", "job_trace", "script_qa"}
    assert {t.name for t in T.TOOLS if t.group == "write"} == {
        "job_create", "job_feedback", "job_pause", "job_resume", "job_cancel", "stage_run"}


def test_no_tool_and_no_route_of_a_decision_of_the_person():
    for t in T.TOOLS:
        assert not any(w in t.name for w in ("approve", "pick", "publish", "auto", "delete", "fix", "render", "assets"))
    for method, path in agent_policy.ROUTES:
        assert not any(w in path for w in ("approve", "publish", "/auto", "/steps", "/draft", "/discard", "/devices",
                                           "/owner", "/config", "/fs/", "/series", "/post")), path
        assert method in ("GET", "POST")
    assert agent_policy.ACTIONS == {"feedback", "pause", "resume", "cancel"}
    assert agent_policy.TASKS == {"stage_run"} and "auto" not in agent_policy.TASK_PARAMS


def test_every_route_of_the_policy_exists_in_the_bff(env):
    have = {(m, r.path[len("/api"):]) for r in env.router.routes for m in (getattr(r, "methods", None) or ())}
    assert set(agent_policy.ROUTES) <= have


def test_write_tools_only_when_turned_on():
    assert all(t.group == "read" for t in T.tools_for(False))
    assert len(T.tools_for(True)) == len(T.TOOLS)
    assert T.write_enabled({"DUTI_MCP_WRITE": "1"}) and not T.write_enabled({}) and not T.write_enabled({"DUTI_MCP_WRITE": "true"})


@pytest.mark.parametrize("url", ["http://10.0.0.5:8080", "https://studio.example.com", "http://127.0.0.1:8080/api",
                                 "ftp://127.0.0.1", "http://127.0.0.1.evil.com:8080"])
def test_api_base_is_this_machine_only(url):
    with pytest.raises(T.StudioError):
        T.api_base({"DUTI_MCP_API": url})
    assert T.api_base({}) == "http://127.0.0.1:8080"
    assert T.api_base({"DUTI_MCP_API": "http://localhost:8090/"}) == "http://localhost:8090"


def test_mcp_json_registers_the_read_only_server_without_secrets():
    cfg = json.loads((ROOT / ".mcp.json").read_text(encoding="utf-8"))
    srv = cfg["mcpServers"]["duti-studio"]
    assert srv["command"] == "uv" and srv["args"][-2:] == ["-m", "services.bff.mcp"] and "agent" in srv["args"]
    assert srv.get("env", {}) == {}                               # no token, no DUTI_MCP_WRITE in the committed file


# ---------------------------------------------------------------- read tools against the real bff
def test_read_tools_go_through_the_guard(env):
    jobs = env.read.jobs_list()
    assert {j["id"] for j in jobs["items"]} >= {"0001", "0002"} if "items" in jobs else jobs
    got = env.read.job_get("0001")
    assert [s["stage"] for s in got["stages"]][:2] == ["intake", "research"] and "brief.json" in got["artifacts"]
    nxt = env.read.job_next("#0001")
    assert (nxt["stage"], nxt["who"], nxt["done"]) == ("research", "agent", False)
    assert nxt["skill"] == "skills/directors/research.md" and "research_brief" in nxt["outputs"]
    art = env.read.job_artifact("0001", "brief.json")
    assert art["content"]["topic"] == "Thức trắng 1 đêm"
    assert env.read.script_qa("0001")["hint"].startswith("Chưa chấm script")
    trace = env.read.job_trace("0001")
    assert trace["job"] == "0001" and trace["spans"] == 0 and trace["total"]["model_calls"] == 0
    status = env.read.studio_status()
    assert status["capabilities"]["agent.mcp"] is True and status["mcp_write_tools"] is False
    # the session token never reaches the agent
    for out in (jobs, got, nxt, art, trace, status):
        assert TOKEN not in json.dumps(out, ensure_ascii=False)


def test_job_next_says_a_waiting_gate_is_the_persons(env):
    checkpoint.write("0001", "research", "completed")
    checkpoint.write("0001", "proposal", "awaiting_human", gated=True)
    nxt = env.read.job_next("0001")
    assert (nxt["stage"], nxt["who"], nxt["gate"]) == ("proposal", "human", True)
    assert "Agent không duyệt" in nxt["what_now"]


def test_artifact_names_are_a_whitelist(env):
    for bad in ("../studio.db", "final.mp4", "qa/hook.jpg", ".env", "/etc/passwd"):
        with pytest.raises(T.StudioError):
            env.read.job_artifact("0001", bad)
    with pytest.raises(T.StudioError, match="0017"):
        env.read.job_get("17; rm -rf /")


def test_studio_down_is_a_clear_error():
    studio = T.Studio("http://127.0.0.1:1")
    with pytest.raises(T.StudioError, match="Studio chưa bật"):
        T.Tools(studio).job_get("0001")


# ---------------------------------------------------------------- the bff refuses the agent the person's decisions
@pytest.mark.parametrize(("method", "path", "body"), [
    ("POST", "/api/jobs/0001/action", {"action": "approve"}),
    ("POST", "/api/jobs/0001/action", {"action": "pick", "angle": "a1"}),
    ("POST", "/api/jobs/0001/action", {"action": "fix", "fix": "redo_script"}),
    ("PUT", "/api/jobs/0001/auto", {"on": True}),
    ("POST", "/api/jobs/0001/publish", None),
    ("PUT", "/api/jobs/0001/publish-auto", {"platforms": ["youtube"]}),
    ("POST", "/api/jobs/0001/publish-auto/approve", None),
    ("PUT", "/api/jobs/0001/steps/script", {"data": {}}),
    ("DELETE", "/api/jobs/0001", None),
    ("GET", "/api/config", None),
    ("GET", "/api/events", None),
    ("POST", "/api/tasks", {"kind": "render", "params": {"job": "0001"}}),
    ("POST", "/api/tasks", {"kind": "char_train", "params": {}}),
    ("POST", "/api/tasks", {"kind": "stage_run", "params": {"job": "0001", "auto": True}}),
    ("POST", "/api/jobs", {"topic": "Ngủ đủ giấc", "auto_approve": True}),
    ("POST", "/api/jobs", {"topic": "Ngủ đủ giấc", "publish_auto": {"platforms": ["youtube"]}}),
])
def test_the_bff_refuses_the_agent_what_is_the_persons(env, method, path, body):
    c = _agent(env)
    r = c.request(method, path, json=body)
    assert r.status_code == 403, (path, r.status_code, r.text)
    assert "[agent_forbidden]" in r.json()["detail"]
    assert env.tasks.submitted == []
    assert not [e for e in env.store.events(50) if e["kind"] == "agent"]


def test_the_same_routes_still_answer_a_person(env):
    c = env.client
    assert c.get("/api/session").status_code == 200
    assert c.get("/api/config").status_code == 200
    assert c.get("/api/events").status_code == 200


def test_agent_mcp_off_is_409_feature_disabled(env, monkeypatch):
    real = capabilities.enabled
    monkeypatch.setattr(capabilities, "enabled", lambda cap, *a, **kw: False if cap == "agent.mcp" else real(cap, *a, **kw))
    c = _agent(env)
    r = c.get("/api/jobs")
    assert r.status_code == 409 and r.json()["detail"].startswith("[feature_disabled]")
    env.client.headers.pop(agent_policy.HEADER)
    assert env.client.get("/api/jobs").status_code == 200           # the app is not touched


# ---------------------------------------------------------------- write tools: allowed, logged as the agent's
def test_write_tools_act_and_are_logged_as_the_agents(env):
    out = env.write.job_pause("0002")
    assert "reply" in out
    task = env.write.stage_run("0001", stage="research", feedback="thêm nguồn tiếng Việt")
    assert task["kind"] == "stage_run"
    assert env.tasks.submitted == [("stage_run", {"job": "0001", "stage": "research", "feedback": "thêm nguồn tiếng Việt"})]
    rows = [e for e in env.store.events(50) if e["kind"] == "agent"]
    assert {(e["job_id"], e["detail"]) for e in rows} == {("0002", "pause"), ("0001", "task stage_run")}
    for msg in env.store.messages(50):
        if msg["type"] == "AgentActed":
            messages.validate(msg)
            assert msg["data"]["by"] == "agent" and msg["source"] == "bff"


def test_job_create_never_turns_on_auto_approve_or_publish(env):
    out = env.write.job_create("Uống đủ nước mỗi ngày", audience="dân văn phòng", duration_s=45)
    jid = out["job"]
    brief = json.loads((env.root / jid / "brief.json").read_text(encoding="utf-8"))
    assert brief["topic"] == "Uống đủ nước mỗi ngày"
    assert not (env.root / jid / "publish_auto.json").exists()
    assert ("agent", "create") in {(e["kind"], e["detail"]) for e in env.store.events(50, jid)}


def test_feedback_needs_text(env):
    with pytest.raises(T.StudioError):
        env.write.job_feedback("0002", "   ")


# ---------------------------------------------------------------- the MCP server (SDK, group `agent`)
def test_main_refuses_to_start_when_agent_mcp_is_off(monkeypatch, capsys):
    from services.bff.mcp import serve as m
    monkeypatch.setattr(capabilities, "enabled", lambda cap, *a, **kw: False)
    assert m.main() == 2
    assert "[feature_disabled]" in capsys.readouterr().err


def test_server_registers_the_table_with_read_only_hints():
    pytest.importorskip("mcp.server.mcpserver")
    from services.bff.mcp.serve import build

    class Fake:
        def json(self, method, path, **kw):
            raise T.StudioError(f"{method} {path} → 404: Không thấy job")

    for write in (False, True):
        listed = asyncio.run(build(T.Tools(Fake(), write=write)).list_tools())
        assert [t.name for t in listed] == [t.name for t in T.tools_for(write)]
        for t in listed:
            assert t.annotations.read_only_hint is (t.name in {x.name for x in T.TOOLS if x.group == "read"})
    from mcp.server.mcpserver.exceptions import ToolError
    with pytest.raises(ToolError, match="Không thấy job"):          # the agent sees why, not a masked error
        asyncio.run(build(T.Tools(Fake())).call_tool("job_get", {"job_id": "0009"}))


def test_stdio_server_end_to_end():
    """`python -m services.bff.mcp` as an agent client starts it: handshake, tools/list, a call while the studio is off
    (nothing on stdout but the protocol)."""
    pytest.importorskip("mcp.client.stdio")
    import sys
    from mcp.client.session import ClientSession
    from mcp.client.stdio import StdioServerParameters, stdio_client

    async def go():
        params = StdioServerParameters(command=sys.executable, args=["-m", "services.bff.mcp"], cwd=str(ROOT),
                                       env={"DUTI_MCP_API": "http://127.0.0.1:1", "DUTI_MCP_WRITE": "1",
                                            "DUTI_DOTENV": "0", "DUTI_TRACE": "0"})
        async with stdio_client(params) as (read, write), ClientSession(read, write) as s:
            await s.initialize()
            names = [t.name for t in (await s.list_tools()).tools]
            return names, await s.call_tool("job_get", {"job_id": "0001"})

    names, res = asyncio.run(go())
    assert names == [t.name for t in T.TOOLS]
    assert res.is_error and "Studio chưa bật" in res.content[0].text
