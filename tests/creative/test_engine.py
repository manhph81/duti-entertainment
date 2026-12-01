"""Engine & model per creative stage (services/creative/engine.py, docs/ENGINE-PLAN.md P2): precedence, job plan, calls to the
local-ai-agent gateway (POST /api/complete) with chat.sh fallback, how errors stop a job."""
import io
import json
import urllib.error
from pathlib import Path

import pytest

from services.creative import local_agent
from services.orchestrator import runner as runner_mod
from services.creative import engine
from services.orchestrator import job as jobcli


@pytest.fixture
def data(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.delenv("STUDIO_CREATIVE_MODE", raising=False)
    jobcli.main(["new", "Thức trắng", "--audience", "Gen Z", "--id", "0003"])
    return tmp_path


def test_precedence_run_job_stage_config_machine(data, monkeypatch):
    cfg = {"line": {"creative_mode": "claude", "local_model": "qwen3:4b"}}
    assert engine.resolve("0003", "script", cfg) == {"engine": "claude", "model": "", "source": "máy", "model_source": None, "fallbacks": []}
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "local")                                     # run.sh found no Claude login
    assert engine.resolve("0003", "script", cfg)["model"] == "qwen3:4b"
    cfg["creative"] = {"engine": "claude", "claude_model": "sonnet", "model": "qwen3:14b",
                       "stages": {"research": {"engine": "local", "model": "api:acc:gemini-flash"}}}
    assert engine.resolve("0003", "script", cfg) == {"engine": "claude", "model": "sonnet", "source": "config", "model_source": "config", "fallbacks": []}
    r = engine.resolve("0003", "research", cfg)
    assert (r["engine"], r["model"], r["source"]) == ("local", "api:acc:gemini-flash", "config · bước")
    engine.save_job_plan("0003", {"engine": "local", "stages": {"script": {"engine": "claude", "claude_model": "opus"}}})
    assert engine.resolve("0003", "proposal", cfg)["model"] == "qwen3:14b"                    # job: local, model from config
    assert engine.resolve("0003", "script", cfg)["model"] == "opus"
    r = engine.resolve("0003", "script", cfg, override={"engine": "local", "model": "qwen3:8b"})      # this run wins
    assert (r["engine"], r["model"], r["source"]) == ("local", "qwen3:8b", "lần chạy")
    assert engine.save_job_plan("0003", {}) == {} and not (data / "0003" / "engine_plan.json").exists()
    for bad in ({"engine": "gpt"}, {"claude_model": "claude-9"}, {"model": "a b"}, {"stages": {"assets": {"engine": "local"}}}):
        with pytest.raises(ValueError):
            engine.check_plan(bad)


def _urlopen(answer=None, exc=None, seen=None):
    def fake(req, timeout=None):
        if seen is not None:
            seen.append((req.full_url, req.headers.get("X-agent-token"), json.loads(req.data)))
        if exc:
            raise exc
        return io.BytesIO(json.dumps(answer).encode())
    return fake


def test_complete_goes_through_the_gateway_with_token_and_tags(data, monkeypatch, tmp_path):
    agent = tmp_path / "agent"
    (agent / ".logs").mkdir(parents=True)
    (agent / ".logs" / "complete-token").write_text("tok123\n")
    monkeypatch.setenv("STUDIO_LOCAL_AGENT_DIR", str(agent))
    seen = []
    monkeypatch.setattr("urllib.request.urlopen", _urlopen({"ok": True, "text": "<think>x</think>{\"a\": 1}", "model": "gemini-x"}, seen=seen))
    with engine.using("local", "api:acc:gemini-x", "0003", "script") as call:
        r = local_agent.complete("/no_think\nViết kịch bản", 600)
    assert r["ok"] and r["text"] == '{"a": 1}' and call["used_model"] == "gemini-x"
    url, token, body = seen[0]
    assert url.endswith("/api/complete") and token == "tok123"
    assert body["prompt"] == "Viết kịch bản" and body["model"] == "api:acc:gemini-x"              # /no_think dropped for API models
    assert (body["client"], body["job"], body["stage"]) == ("ai-film", "0003", "script")
    assert local_agent.run_local_agent("x", 5) == (True, '{"a": 1}')


def test_gateway_down_falls_back_to_chat_sh_only_for_ollama(data, monkeypatch, tmp_path):
    agent = tmp_path / "agent"
    (agent / ".logs").mkdir(parents=True)
    (agent / ".logs" / "complete-token").write_text("tok")
    monkeypatch.setenv("STUDIO_LOCAL_AGENT_DIR", str(agent))
    monkeypatch.setattr("urllib.request.urlopen", _urlopen(exc=urllib.error.URLError("refused")))
    used = []
    monkeypatch.setattr(local_agent, "_run_chat_sh", lambda p, t, m="": used.append(m) or (True, "trả lời"))
    with engine.using("local", "qwen3:8b"):
        assert local_agent.complete("x", 5)["text"] == "trả lời" and used == ["qwen3:8b"]
    with engine.using("local", "api:acc:m"):
        r = local_agent.complete("x", 5)
    assert not r["ok"] and r["error_kind"] == "network" and "dev_ui.sh" in r["error"] and used == ["qwen3:8b"]


def test_chat_sh_found_in_scripts_folder(tmp_path, monkeypatch):
    (tmp_path / "scripts").mkdir()
    (tmp_path / "scripts" / "chat.sh").write_text("#!/bin/bash\n")
    monkeypatch.setenv("STUDIO_LOCAL_AGENT_DIR", str(tmp_path / "scripts"))                      # old setting pointed at scripts/
    assert local_agent.agent_dir() == tmp_path and local_agent.chat_script() == tmp_path / "scripts" / "chat.sh"
    assert local_agent.available()


def test_run_local_maps_error_kinds_and_claude_gets_its_model(monkeypatch):
    monkeypatch.setattr(local_agent, "complete", lambda p, t: {"ok": False, "error_kind": "quota_day", "error": "hết quota"})
    r = runner_mod.run_local("x", 5)
    assert not r.ok and r.quota and r.kind == "quota_day" and "hết quota" in r.text
    monkeypatch.setattr(local_agent, "complete", lambda p, t: {"ok": False, "error_kind": "auth", "error": "401"})
    assert runner_mod.run_local("x", 5).auth
    seen = []
    monkeypatch.setattr(runner_mod.shutil, "which", lambda n: "/bin/claude")
    monkeypatch.setattr(runner_mod.subprocess, "run", lambda cmd, **kw: seen.append(cmd) or type("P", (), {"stdout": '{"result": "ok"}', "stderr": "", "returncode": 0})())
    with engine.using("claude", "opus"):
        runner_mod.run_claude("x", 5)
    runner_mod.run_claude("x", 5)
    assert seen[0][-2:] == ["--model", "opus"] and "--model" not in seen[1]


def test_runner_uses_the_job_plan_and_pauses_on_model_quota(data):
    from services.notify import line_api
    from services.orchestrator.runner import ClaudeResult, Runner
    from services.orchestrator.store import Store
    store = Store(data / "studio.db")
    store.add("0003", "U1")
    store.update("0003", state="running", stage="intake")
    engine.save_job_plan("0003", {"engine": "local", "model": "api:acc:gemini-x"})
    calls, line = [], line_api.LineClient(None)
    r = Runner(store, line, "https://x", "k", claude=lambda p, t: calls.append("claude"),
               local=lambda p, t: (calls.append(dict(engine.current())), ClaudeResult(False, "[quota_day] hết", quota=True, kind="quota_day"))[1])
    assert r._creative(store.get("0003"), "intake", None) is False
    row = store.get("0003")
    assert row["state"] == "paused" and row["reason"] == "model_quota" and row["resume_at"]
    assert calls[0]["engine"] == "local" and calls[0]["model"] == "api:acc:gemini-x" and calls[0]["stage"] == "intake"
    assert "hết quota model api:acc:gemini-x" in json.dumps(line.sent[-1], ensure_ascii=False)
    assert engine.current() == {}                                                       # context cleared after the stage


def test_lab_tries_a_stage_without_touching_the_job(data, monkeypatch):
    from services.creative import lab
    jdir = data / "0003"
    before = sorted(p.name for p in jdir.rglob("*"))
    answer = ('<<<FILE research_brief.json>>>\n{"topic": "x"}\n<<<END>>>\n<<<FILE line/research.txt>>>\nTóm tắt\n<<<END>>>')
    seen = []
    monkeypatch.setattr(local_agent, "complete", lambda p, t: seen.append(dict(engine.current())) or {"ok": True, "text": answer, "model": "gemini-x", "elapsed_s": 2.5})
    r = lab.try_stage("0003", "research", "api:acc:gemini-x")
    assert seen[0]["stage"] == "lab:research" and seen[0]["model"] == "api:acc:gemini-x" and seen[0]["job"] == "0003"
    assert r["elapsed_s"] == 2.5 and r["schema_ok"] is False and any("Schema research_brief" in p for p in r["problems"])
    assert not r["ok"] and '"topic": "x"' in r["preview"]
    assert sorted(p.name for p in jdir.rglob("*")) == before                              # nothing written
    monkeypatch.setattr(local_agent, "complete", lambda p, t: {"ok": False, "error_kind": "quota_day", "error": "hết"})
    assert lab.try_stage("0003", "research", "")["error_kind"] == "quota_day"
    for args in (("0003", "assets", ""), ("9999", "research", ""), ("0003", "research", "a b"), ("0003", "script", "")):
        with pytest.raises(lab.LabError):
            lab.try_stage(*args)                                                           # script: needs proposal first


def test_model_names_never_look_like_an_option():
    from services.creative import engine
    assert engine.MODEL_RE.match("qwen3:8b") and engine.MODEL_RE.match("api:acc:gemini-2.5-flash")
    assert not engine.MODEL_RE.match("-x") and not engine.MODEL_RE.match("--help") and not engine.MODEL_RE.match("qwen\n")


def test_fallback_models_resolve_and_switch(tmp_path, monkeypatch):
    """Model dự phòng: S06 — gemini-3.1-flash-lite 503 on two accounts; the next model takes over at once."""
    from services.creative import local_agent
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    with pytest.raises(ValueError):
        engine.check_fallbacks(["api:a:x", "-rf"])
    with pytest.raises(ValueError):
        engine.check_fallbacks(["a", "b", "c", "d"])
    cfg = {"creative": {"engine": "local", "model": "api:a:lite", "fallback_models": ["api:a:flash"]}}
    assert engine.resolve(None, "script", cfg)["fallbacks"] == ["api:a:flash"]                      # config
    assert engine.resolve(None, "script", cfg, override={"fallback_models": ["api:b:x", "api:a:lite"]})["fallbacks"] == ["api:b:x"]
    assert engine.resolve(None, "script", {"creative": {"engine": "claude", "fallback_models": ["api:a:x"]}})["fallbacks"] == []
    calls = []

    def fake(prompt, timeout_s, model, job, stage):
        calls.append(model)
        if model == "api:a:lite":
            return {"ok": False, "model": model, "error_kind": "error", "error": "OpenAIAPIError: Error code: 503 — provider đang lỗi"}
        if model == "api:a:flash":
            return {"ok": False, "model": model, "error_kind": "quota_day", "error": "hết quota ngày"}
        return {"ok": True, "model": model, "text": "OK", "usage": {"total_tokens": 10}, "elapsed_s": 1}
    monkeypatch.setattr(local_agent, "_complete_http", fake)
    with engine.using("local", "api:a:lite", "0001", "script", fallbacks=["api:a:flash", "api:b:gpt"]) as ctx:
        r = local_agent.complete("prompt", 60)
    assert r["ok"] and calls == ["api:a:lite", "api:a:flash", "api:b:gpt"] and r["fallback_from"] == "api:a:lite"
    assert ctx["used_model"] == "api:b:gpt" and "đã dùng model dự phòng gpt" in ctx["fallback_note"] and "lite" in ctx["fallback_note"]
    calls.clear()
    monkeypatch.setattr(local_agent, "_complete_http", lambda *a: calls.append(a[2]) or {"ok": False, "model": a[2], "error_kind": "auth",
                                                                                         "error": "sai key"})
    with engine.using("local", "api:a:lite", "0001", "script", fallbacks=["api:a:flash"]) as ctx:
        assert not local_agent.complete("p", 60)["ok"]
    assert calls == ["api:a:lite"] and "fallback_note" not in ctx                                 # a wrong key: no switch
    calls.clear()

    def gone(prompt, timeout_s, model, job, stage):                # S05 0017: main 503, backup 404 → the error names both
        calls.append(model)
        if model == "api:aaaa1111bbbb:lite":
            return {"ok": False, "model": model, "error_kind": "error", "error": "OpenAIAPIError: Error code: 503 — provider đang lỗi"}
        return {"ok": False, "model": model, "error_kind": "model", "error": "OpenAIModelNotFoundError: Error code: 404"}
    monkeypatch.setattr(local_agent, "_complete_http", gone)
    with engine.using("local", "api:aaaa1111bbbb:lite", "0001", "package", fallbacks=["api:cccc2222dddd:gemini-2.5-pro"]):
        ok, text = local_agent.run_local_agent("p", 60)
    assert not ok and text.startswith("[model] gemini-2.5-pro (tài khoản cccc2222) — OpenAIModelNotFoundError: Error code: 404")
    assert "trước đó: lite (tài khoản aaaa1111): OpenAIAPIError: Error code: 503" in text


def test_the_failure_names_every_model_tried_in_order(tmp_path, monkeypatch):
    """Job 0061: main + dự phòng 1 out of day quota, dự phòng 2 timed out. The banner (split on "; ") showed the last
    model only at the head of line 1 and a cut-off "ac" line — it read as if dự phòng 2 was never called."""
    import re
    from services.creative import local_agent
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    calls = []
    quota = ("RuntimeError: Google Gemini · 43K14 · flash: ⛔ hết quota NGÀY (429 lúc 09:51) — reset khoảng 10/12 08:00; "
             "account khác có cùng model: Google Gemini · Archie, Google Gemini · Vnext — chọn account / model")

    def fake(prompt, timeout_s, model, job, stage):
        calls.append(model)
        if model.endswith("cccc3333:flash"):
            return {"ok": False, "model": model, "error_kind": "timeout", "error": "Model im lặng quá 300s"}
        return {"ok": False, "model": model, "error_kind": "quota_day", "error": quota}
    monkeypatch.setattr(local_agent, "_complete_http", fake)
    with engine.using("local", "api:aaaa1111:flash", "9061", "script", fallbacks=["api:bbbb2222:flash", "api:cccc3333:flash"]):
        ok, text = local_agent.run_local_agent("p", 60)
    assert not ok and calls == ["api:aaaa1111:flash", "api:bbbb2222:flash", "api:cccc3333:flash"]
    lines = [x.strip() for x in re.split(r";\s+(?=\S)", text) if x.strip()]          # as services.bff.api._failure
    assert len(lines) == 3 and all("account khác" not in x for x in lines)           # no cut-off tail line
    assert lines[-1] == ("đã thử lần lượt 3 model, đều lỗi: model chính flash (tài khoản aaaa1111) → "
                         "dự phòng 1 flash (tài khoản bbbb2222) → dự phòng 2 flash (tài khoản cccc3333)")

