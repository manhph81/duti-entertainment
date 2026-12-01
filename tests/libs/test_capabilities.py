"""Profile × capability matrix, 5-layer blocking in `hosted`, and `engine_unavailable` saga (ADR-0011, PLAN G8.1–8.3)."""
from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from libs.platform import capabilities
from services.bff import api
from services.creative import engine, lab, local_agent
from services.notify import line_api
from services.orchestrator import checkpoint, job as jobcli, tasks as task_mod
from services.orchestrator.runner import Runner
from services.orchestrator.store import Store

ROOT = Path(__file__).resolve().parents[2]
UI_TOK = "t"


@pytest.fixture
def hosted_app(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DUTI_PROFILE", "hosted")
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "local")
    api._CATALOG.update(at=0.0, profile=None, data=None)
    store = Store(tmp_path / "studio.db")
    sent: list[dict] = []

    class FakeLine(line_api.LineClient):
        def __init__(self):
            super().__init__(None)

        def push(self, to, messages):
            sent.append({"to": to, "messages": messages})
            return True

    runner = Runner(store, FakeLine(), "https://x", "k", claude=lambda p, t: None, script=lambda a, l: 0)
    tm = task_mod.TaskManager(tmp_path / "t.db", tmp_path / "_tasks")
    app = FastAPI()
    app.include_router(api.router(store, runner, line_configured=lambda: True, token=UI_TOK, tasks=tm))
    jobcli.main(["new", "Ngủ ngon mỗi tối", "--audience", "Gen Z", "--id", "0001"])
    store.add("0001", "Uowner")
    client = TestClient(app, base_url="http://127.0.0.1:8080")
    client.get("/api/session")
    return client, store, runner, sent, tmp_path


def test_profile_capability_matrix():
    assert capabilities.enabled("ai.local", "local") is True
    assert capabilities.enabled("ops.machine", "local") is True
    assert capabilities.enabled("ai.claude_cli", "local") is True
    assert capabilities.enabled("media.local_models", "local") is True
    assert capabilities.enabled("ai.claude_api", "local") is False

    assert capabilities.enabled("ai.local", "hosted") is False
    assert capabilities.enabled("ops.machine", "hosted") is False
    assert capabilities.enabled("ai.claude_cli", "hosted") is False
    assert capabilities.enabled("media.local_models", "hosted") is False
    assert capabilities.enabled("ai.claude_api", "hosted") is False
    assert capabilities.enabled("ai.chat", "hosted") is True
    assert capabilities.enabled("media.cpu", "hosted") is True
    assert capabilities.enabled("core.studio", "hosted") is True

    with pytest.raises(ValueError, match="DUTI_PROFILE"):
        with pytest.MonkeyPatch.context() as mp:
            mp.setenv("DUTI_PROFILE", "bogus")
            capabilities.profile()


def test_every_inventory_ep_tk_ui_cli_and_task_kind_has_a_known_capability():
    known = capabilities.known_capabilities()
    inv = (ROOT / "docs" / "port" / "BASELINE-INVENTORY.md").read_text(encoding="utf-8")
    tagged = 0
    for line in inv.splitlines():
        m = re.match(r"^\|\s*((?:EP|TK|UI|CLI)-\d{3})\s*\|", line)
        if not m:
            continue
        cap_m = re.search(r"\[cap:\s*([a-z0-9_.]+)\]", line)
        assert cap_m, f"{m.group(1)} missing [cap: ...] in BASELINE-INVENTORY.md"
        assert cap_m.group(1) in known, f"{m.group(1)} unknown capability {cap_m.group(1)}"
        tagged += 1
    assert tagged == 205

    for k in task_mod.KINDS:
        assert capabilities.task_capability(k) in known, k


def test_hosted_never_calls_local_ai_agent_or_ollama_layer_1(tmp_path, monkeypatch):
    monkeypatch.setenv("DUTI_PROFILE", "hosted")
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))

    def boom(*a, **kw):
        raise AssertionError("hosted profile must never open a network request to local-ai-agent / Ollama")

    monkeypatch.setattr(urllib.request, "urlopen", boom)
    assert local_agent.agent_get("/api/providers/models") is None
    assert api._ollama() == {"up": False, "loaded": [], "disabled": True}
    assert api._ollama_tags() == []

    with pytest.raises(capabilities.CapabilityDisabled):
        local_agent._complete_http("hi", 10, "qwen3:8b", None, None)
    with pytest.raises(capabilities.CapabilityDisabled):
        local_agent._run_chat_sh("hi", 10)
    with pytest.raises(capabilities.CapabilityDisabled):
        lab.try_stage("0001", "script", "qwen3:8b")


def test_engine_resolve_skips_disabled_engines_layer_2(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    jobcli.main(["new", "Chủ đề test", "--audience", "Gen Z", "--id", "0001"])

    monkeypatch.setenv("DUTI_PROFILE", "local")
    assert engine.resolve("0001", "script", {}, override={"engine": "local"})["engine"] == "local"

    monkeypatch.setenv("DUTI_PROFILE", "hosted")
    # Explicit local in job plan -> engine_unavailable (ADR-0011 §2: local job moved to hosted)
    engine.save_job_plan("0001", {"engine": "local"})
    res = engine.resolve("0001", "script", {})
    assert res["engine"] is None and res.get("unavailable") is True and res["disabled_engine"] == "local"

    # Explicit override with enabled engine (`chat`) wins over disabled job plan
    res_ok = engine.resolve("0001", "script", {}, override={"engine": "chat"})
    assert res_ok["engine"] == "chat"

    # No explicit engine anywhere -> detected_engine falls back to chat in hosted
    engine.save_job_plan("0001", {})
    assert engine.resolve("0001", "script", {})["engine"] == "chat"


def test_api_409_feature_disabled_and_capabilities_endpoint_layers_3_4(hosted_app, monkeypatch):
    c, _store, runner, _sent, _tmp = hosted_app

    def boom(*a, **kw):
        raise AssertionError("hosted must never hit :8888 or :11434")

    monkeypatch.setattr(urllib.request, "urlopen", boom)

    # Layer 4: GET /api/capabilities (requires guard)
    unauth = TestClient(c.app, base_url="http://127.0.0.1:8080")
    assert unauth.get("/api/capabilities").status_code == 401
    caps = c.get("/api/capabilities").json()
    assert caps["profile"] == "hosted"
    assert caps["capabilities"]["ai.local"]["enabled"] is False
    assert caps["capabilities"]["ops.machine"]["enabled"] is False
    assert caps["capabilities"]["ai.chat"]["enabled"] is True

    st = c.get("/api/status").json()
    assert st["ollama"]["disabled"] is True
    engs = c.get("/api/engines").json()
    by_id = {e["id"]: e for e in engs["engines"]}
    assert by_id["local"]["available"] is False and by_id["claude"]["available"] is False and by_id["chat"]["available"] is True

    # Layer 3: 409 feature_disabled on disabled capabilities
    for method, path, kwargs in [
        ("POST", "/api/ollama/unload", {}),
        ("POST", "/api/lab/try", {"json": {"job": "0001", "stage": "script", "model": "qwen3:8b"}}),
        ("GET", "/api/orphans", {}),
        ("POST", "/api/orphans/123/stop", {}),
        ("PUT", "/api/public-url", {"json": {"url": "https://abc.devtunnels.ms"}}),
        ("PUT", "/api/config/creative", {"json": {"engine": "local"}}),
        ("PUT", "/api/jobs/0001/engine", {"json": {"engine": "local"}}),
        ("PUT", "/api/jobs/0001/engine", {"json": {"stages": {"script": {"engine": "claude"}}}}),
        ("POST", "/api/tasks", {"json": {"kind": "check"}}),
        ("POST", "/api/tasks", {"json": {"kind": "stage_run", "params": {"job": "0001", "stage": "script"}}}),
        ("POST", "/api/tasks", {"json": {"kind": "assets", "params": {"job": "0001"}}}),
    ]:
        r = c.request(method, path, **kwargs)
        assert r.status_code == 409, f"{method} {path}: {r.status_code} {r.text}"
        assert "feature_disabled" in r.text, f"{method} {path}: {r.text}"

    # Enabled capability (`chat` engine, `render` task check passes capability gate)
    assert c.put("/api/jobs/0001/engine", json={"engine": "chat"}).status_code == 200


def test_startup_warnings_layer_5():
    warns = capabilities.startup_warnings(
        {"creative": {"engine": "local", "stages": {"script": {"engine": "claude"}}}},
        prof="hosted",
    )
    assert len(warns) == 2 and any("local" in w for w in warns) and any("claude" in w for w in warns)
    assert capabilities.startup_warnings({"creative": {"engine": "chat"}}, prof="hosted") == []


def test_saga_engine_unavailable_pauses_for_human_and_resumes_with_chat(hosted_app):
    c, store, runner, sent, _tmp = hosted_app
    # Job made in local with engine_plan=local, then moved to hosted
    engine.save_job_plan("0001", {"engine": "local"})
    store.update("0001", state="running", stage="script")

    ok = runner._creative(store.get("0001"), "script", None)
    assert ok is False

    row = store.get("0001")
    assert row["state"] == "waiting_user" and row["reason"] == "engine_unavailable"
    cp = checkpoint.read("0001", "script")
    assert cp["status"] == "awaiting_human" and cp["reason"] == "engine_unavailable"
    assert sent and "engine" in json.dumps(sent[-1], ensure_ascii=False).lower()

    # Owner switches engine to `chat` and resumes
    assert c.put("/api/jobs/0001/engine", json={"engine": "chat"}).status_code == 200
    r = c.post("/api/jobs/0001/action", json={"action": "resume"})
    assert r.status_code == 200 and store.get("0001")["state"] == "queued"
