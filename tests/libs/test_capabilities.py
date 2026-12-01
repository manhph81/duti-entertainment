"""Profile × capability matrix, 5-layer blocking in `hosted`, and `engine_unavailable` saga (ADR-0011, PLAN G8.1–8.3)."""
from __future__ import annotations

import json
import re
import urllib.request
from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from libs.platform import capabilities, owner_settings, presence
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
    # hosting: nobody is "this machine" (auth.trust_machine off, G8.4) — the owner's browser has a login session
    from services.bff import remote
    import os
    monkeypatch.setattr(remote, "get_secret", lambda k: os.environ.get(k) or None)   # conftest: None; never .env
    monkeypatch.setenv("STUDIO_REMOTE_PASSWORD", "mat-khau-chu-studio-dai")
    monkeypatch.setenv("STUDIO_REMOTE_TOTP", remote.new_totp_secret())
    client = TestClient(app, base_url="http://127.0.0.1:8080")
    client.cookies.set(remote.COOKIE, remote.make_cookie())
    assert client.get("/api/session").status_code == 200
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
    assert capabilities.enabled("agent.mcp", "local") is True               # ADR-0051: MCP stdio on the studio machine
    assert capabilities.enabled("agent.mcp", "hosted") is False

    # compose = docker compose up on a studio machine: every capability as local (ADR-0044) — a missing GPU / a stopped
    # local-ai-agent shows a clear error at run time, like the native studio; no env decides it any more
    with pytest.MonkeyPatch.context() as mp:
        for env in ("STUDIO_GPU", "STUDIO_LOCAL_AGENT_URL"):
            mp.delenv(env, raising=False)
        for cid in capabilities.known_capabilities():
            assert capabilities.enabled(cid, "compose") == capabilities.enabled(cid, "local"), cid
    assert capabilities.enabled("ai.local", "hosted") is False
    assert capabilities.engine_capability("claude", "compose") == "ai.claude_cli"
    assert capabilities.engine_capability("claude", "local") == "ai.claude_cli"
    assert capabilities.engine_capability("claude", "hosted") == "ai.claude_api"
    assert capabilities.enabled("media.gpu_models", "local") is True
    assert capabilities.enabled("media.gpu_models", "hosted") is False
    assert capabilities.task_capability("anim_voices") == "media.local_models"
    assert capabilities.task_capability("char_train") == "media.gpu_models"
    assert capabilities.task_capability("assets") == "media.gpu_models"
    for cid in capabilities.known_capabilities():                # every capability says what each profile does
        for p in capabilities.PROFILES:
            v = capabilities._spec()["capabilities"][cid]["profiles"].get(p)
            assert isinstance(v, bool) or (isinstance(v, str) and re.fullmatch(r"env:[A-Z][A-Z0-9_]*", v)) \
                or (isinstance(v, str) and v.startswith("owner:") and v[6:] in owner_settings.NAMES) \
                or v == f"worker:{presence.MEDIA_QUEUE}", (cid, p, v)   # G8.6 owner switch · G8.7 media worker presence

    with pytest.raises(ValueError, match="DUTI_PROFILE"):
        with pytest.MonkeyPatch.context() as mp:
            mp.setenv("DUTI_PROFILE", "bogus")
            capabilities.profile()


def test_every_inventory_ep_tk_ui_cli_and_task_kind_has_a_known_capability():
    import sys
    sys.path.insert(0, str(ROOT / "tools"))
    from port import layout                                 # DELTA_PENDING_ROWS: delta rows not ported yet (PLAN Δ1.5)
    known = capabilities.known_capabilities()
    inv = (ROOT / "docs" / "port" / "BASELINE-INVENTORY.md").read_text(encoding="utf-8")
    tagged = 0
    for line in inv.splitlines():
        m = re.match(r"^\|\s*((?:EP|TK|UI|CLI)-\d{3})\s*\|", line)
        if not m or m.group(1) in layout.DELTA_PENDING_ROWS:
            continue
        cap_m = re.search(r"\[cap:\s*([a-z0-9_.]+)\]", line)
        assert cap_m, f"{m.group(1)} missing [cap: ...] in BASELINE-INVENTORY.md"
        assert cap_m.group(1) in known, f"{m.group(1)} unknown capability {cap_m.group(1)}"
        tagged += 1
    assert tagged == 225                                    # 205 at aa7dd88 + EP-107 (PLAN Δ1.3) + CLI-060…062 (Δ1.5 (3))
                                                            # + EP-108…117, TK-026…028, CLI-058/059 (Δ1.5 (4)) + UI-018 (Δ1.5 (5))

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


def test_puppet_make_engine_claude_is_local_only(tmp_path, monkeypatch):
    """Δ1.5 (4), ADR-0011: the puppet drawer's engine claude (`claude -p` on the machine) = capability ai.claude_cli —
    the worker refuses it (layer 1), the default engine is chat (layer 2), the task anim_character refuses it (layer 3)."""
    from libs.contracts import animation
    from services.media import puppet_make
    (tmp_path / "goc5.jpg").write_bytes(b"jpg")
    monkeypatch.setenv("STUDIO_PROMPT_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "claude")
    monkeypatch.setattr(animation.shutil, "which", lambda name: "/usr/bin/claude")
    monkeypatch.setenv("DUTI_PROFILE", "local")
    assert animation.default_engine() == "claude"
    monkeypatch.setenv("DUTI_PROFILE", "hosted")
    assert animation.default_engine() == "chat"
    with pytest.raises(animation.MakeError, match="feature_disabled"):
        puppet_make.run_claude("p")
    with pytest.raises(task_mod.TaskError, match="feature_disabled"):
        task_mod.KINDS["anim_character"].build({"sheet": "goc5.jpg", "engine": "claude"})
    assert task_mod.KINDS["anim_character"].build({"sheet": "goc5.jpg"}).argv[3:5] == ["--engine", "chat"]


def test_api_409_feature_disabled_and_capabilities_endpoint_layers_3_4(hosted_app, monkeypatch):
    c, _store, runner, _sent, _tmp = hosted_app

    def boom(*a, **kw):
        raise AssertionError("hosted must never hit :8888 or :11434")

    monkeypatch.setattr(urllib.request, "urlopen", boom)

    # Layer 4: GET /api/capabilities (requires guard)
    unauth = TestClient(c.app, base_url="http://127.0.0.1:8080")
    assert unauth.get("/api/capabilities").status_code == 403        # hosting: 127.0.0.1 is not trusted, no login → 403
    from services.bff import remote
    unauth.cookies.set(remote.COOKIE, remote.make_cookie())
    assert unauth.get("/api/capabilities").status_code == 401        # logged in, no UI token yet (GET /api/session)
    caps = c.get("/api/capabilities").json()
    assert caps["profile"] == "hosted"
    assert caps["capabilities"]["ai.local"]["enabled"] is False
    assert caps["capabilities"]["ops.machine"]["enabled"] is False
    assert caps["capabilities"]["ai.chat"]["enabled"] is True
    assert caps["capabilities"]["ai.local"]["reason"]                # the app shows why on Trạng thái
    assert caps["tasks"]["beat_split"] == "media.local_models"       # the app hides a task's button by its capability
    assert caps["tasks"]["char_train"] == "media.gpu_models" and caps["tasks"]["doctor"] == "ops.machine"

    st = c.get("/api/status").json()
    assert st["ollama"]["disabled"] is True
    engs = c.get("/api/engines").json()
    by_id = {e["id"]: e for e in engs["engines"]}
    assert by_id["local"]["available"] is False and by_id["claude"]["available"] is False and by_id["chat"].get("available", True) is True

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


def test_saga_engine_unavailable_end_to_end_through_the_runner_lanes(hosted_app):
    """PLAN 8.3 scenario (ADR-0011): a job made on `local` (engine_plan = local) moved to `hosted`. The runner's own
    lanes, not _creative() alone: the job stops for a person (no model is called, ticking again runs nothing), the
    owner picks `chat` on the web app and resumes, the agent lane hands the step to the agent, the agent's finished
    step is taken back and the job goes on to its next step."""
    c, store, runner, sent, tmp = hosted_app
    engine.save_job_plan("0001", {"engine": "local"})
    stage = runner._next_stage("0001")
    assert stage in ("intake", "research")
    assert store.get("0001")["state"] == "queued"

    assert runner.tick()                                                  # the runner lane takes the job…
    row = store.get("0001")
    assert (row["state"], row["reason"], row["stage"]) == ("waiting_user", "engine_unavailable", stage)
    assert checkpoint.read("0001", stage)["status"] == "awaiting_human"
    assert not (tmp / "0001" / "engines.json").exists()                  # …and no engine ran the step
    pushed = len(sent)
    assert "Web UI" in json.dumps(sent[-1], ensure_ascii=False)          # LINE says where to pick another engine
    assert not runner.tick() and not runner.tick_agent()                 # waits for a person: nothing runs by itself
    assert len(sent) == pushed

    assert c.put("/api/jobs/0001/engine", json={"engine": "chat"}).status_code == 200
    assert c.post("/api/jobs/0001/action", json={"action": "resume"}).status_code == 200
    assert runner.tick_agent()                                            # a chat step: the agent lane, at once
    row = store.get("0001")
    assert (row["state"], row["stage"]) == ("waiting_agent", stage)
    made = json.loads((tmp / "0001" / "engines.json").read_text(encoding="utf-8"))
    assert made[stage]["engine"] == "chat"

    checkpoint.write("0001", stage, "completed")                         # the agent in the chat did the step
    runner.tick_agent()
    nxt = runner._next_stage("0001")
    assert nxt != stage
    row = store.get("0001")
    assert row["state"] in ("queued", "waiting_agent") and row["reason"] != "engine_unavailable"


def test_local_ai_in_docker_is_the_machines_ollama_and_warns_how_to_fix(monkeypatch):
    """ADR-0041: Ollama address from env (Docker: host.docker.internal); start-up says why local-ai does not answer."""
    monkeypatch.delenv("STUDIO_OLLAMA_URL", raising=False)
    assert api.ollama_url() == "http://localhost:11434"
    monkeypatch.setenv("STUDIO_OLLAMA_URL", "http://host.docker.internal:11434/")
    assert api.ollama_url() == "http://host.docker.internal:11434"

    monkeypatch.setenv("DUTI_PROFILE", "compose")
    monkeypatch.delenv("STUDIO_LOCAL_AGENT_URL", raising=False)
    monkeypatch.setattr(capabilities, "http_status", lambda *a, **k: (_ for _ in ()).throw(AssertionError("no call when off")))
    assert capabilities.local_ai_warnings() == []
    monkeypatch.setenv("STUDIO_LOCAL_AGENT_URL", "http://host.docker.internal:8888")
    for code, hint in ((None, "run.sh"), (400, "UI_ALLOWED_HOSTS=host.docker.internal"), (404, None), (200, None)):
        monkeypatch.setattr(capabilities, "http_status", lambda *a, _c=code, **k: _c)
        w = capabilities.local_ai_warnings()
        assert (hint in w[0]) if hint else w == [], (code, w)


def test_local_ai_address_typed_without_scheme_or_port_still_works(monkeypatch):
    """.env "DUTI_LOCAL_AGENT_URL=host.docker.internal" (2026-12-07): no scheme / port → only Ollama models were listed."""
    from libs.platform.env import http_url
    assert http_url("host.docker.internal", 8888) == "http://host.docker.internal:8888"
    assert http_url("http://host.docker.internal:9000/", 8888) == "http://host.docker.internal:9000"
    assert http_url("https://ai.example", 8888) == "https://ai.example:8888"
    assert http_url("  ", 8888) == ""
    monkeypatch.setenv("STUDIO_LOCAL_AGENT_URL", "host.docker.internal")
    assert local_agent.agent_url() == "http://host.docker.internal:8888"
    monkeypatch.setenv("STUDIO_OLLAMA_URL", "host.docker.internal")
    assert api.ollama_url() == "http://host.docker.internal:11434"
