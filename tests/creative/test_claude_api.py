"""Engine claude through the Claude API (ADR-0013, PLAN G8.6): off until the owner turns it on, never instead of the
machine's Claude CLI, shared prompt builder, web search only for research, real cost recorded, daily / monthly budget →
`budget_exceeded` → the job waits for a human. No network: the SDK client is a fake."""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from libs.contracts import engines
from libs.contracts.engines import ClaudeResult
from libs.platform import capabilities, owner_settings
from services.bff import api, remote
from services.creative import claude_api, engine, local_agent, usage
from services.notify import line_api
from services.orchestrator import checkpoint, job as jobcli
from services.orchestrator.runner import Runner
from services.orchestrator.store import Store

FAKE_KEY = "-".join(("fake", "anthropic", "test", "value"))     # made at run time: nothing secret-looking in the repo


@pytest.fixture
def world(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("DUTI_PROFILE", "hosted")
    monkeypatch.setattr(claude_api, "get_secret", lambda k: FAKE_KEY if k == claude_api.KEY else None)
    jobcli.main(["new", "Ngủ ngon mỗi tối", "--audience", "Gen Z", "--id", "0001"])
    return tmp_path


def _msg(text: str, stop: str = "end_turn", model: str = "claude-opus-5-5", inp: int = 1000, out: int = 500, searches: int = 0):
    return SimpleNamespace(model=model, stop_reason=stop, content=[SimpleNamespace(type="text", text=text)],
                           usage={"input_tokens": inp, "output_tokens": out,
                                  "server_tool_use": {"web_search_requests": searches}})


class FakeClient:
    def __init__(self, *answers):
        self.answers, self.calls = list(answers), []
        self.messages = SimpleNamespace(stream=self._stream)
        self.beta = SimpleNamespace(messages=SimpleNamespace(stream=self._stream))

    def _stream(self, **kw):
        self.calls.append(kw)
        msg = self.answers.pop(0)
        if isinstance(msg, Exception):
            raise msg

        class S:
            def __enter__(s):
                return s

            def __exit__(s, *a):
                return False

            def get_final_message(s):
                return msg
        return S()


def _enable(daily: float = 2.0, monthly: float = 20.0) -> dict:
    return claude_api.save_settings(True, daily, monthly, by="test")


def test_claude_api_is_off_until_the_owner_turns_it_on_and_never_replaces_the_cli(world, monkeypatch):
    for prof in capabilities.PROFILES:                                 # default: off everywhere
        assert capabilities.enabled("ai.claude_api", prof) is False
    assert capabilities.engine_capability("claude", "hosted") == "ai.claude_api"
    assert not capabilities.engine_enabled("claude", "hosted")
    assert engine.resolve("0001", "script", {}, override={"engine": "claude"})["unavailable"] is True

    _enable()
    assert owner_settings.read("claude_api")["set_by"] == "test"
    assert capabilities.enabled("ai.claude_api", "hosted") and capabilities.engine_enabled("claude", "hosted")
    assert engine.resolve("0001", "script", {}, override={"engine": "claude"})["engine"] == "claude"
    # where the machine has Claude CLI, engine claude stays `claude -p`: the paid API is never picked on its own
    assert capabilities.engine_capability("claude", "local") == "ai.claude_cli"
    assert capabilities.engine_capability("claude", "compose") == "ai.claude_cli"

    claude_api.save_settings(False, 2, 20, by="test")
    assert not capabilities.enabled("ai.claude_api", "hosted")
    with engines.using("claude", "", "0001", "script"):
        r = claude_api.complete("x", 60)
    assert r["ok"] is False and r["error_kind"] == "disabled"


def test_settings_are_checked_and_the_key_never_leaves(world):
    with pytest.raises(ValueError):
        claude_api.save_settings(True, 0, 20, by="t")
    with pytest.raises(ValueError):
        claude_api.save_settings(True, 30, 20, by="t")                   # day above month
    st = _enable(1.5, 12)
    assert st["enabled"] and st["key_set"] is True and st["daily_budget_usd"] == 1.5 and st["monthly_budget_usd"] == 12
    assert st["models"]["opus"] == "claude-opus-5-5" and st["cli_first"] is False
    assert FAKE_KEY not in json.dumps(st) and FAKE_KEY not in (world / "_owner" / "claude_api.json").read_text(encoding="utf-8")


def test_a_call_uses_the_alias_table_records_the_real_cost_and_web_search_only_for_research(world, monkeypatch):
    _enable()
    fake = FakeClient(_msg("<<<FILE research_brief.json>>>\n{}\n<<<END>>>", stop="pause_turn", searches=3),
                      _msg(" tiếp", searches=2), _msg("script ok", model="claude-sonnet-5-5"))
    monkeypatch.setattr(claude_api, "_client", lambda t: fake)
    with engines.using("claude", "", "0001", "research"):
        r = claude_api.complete("prompt nghiên cứu", 600)
    assert r["ok"] and r["model"] == "claude-opus-5-5"
    first, second = fake.calls[0], fake.calls[1]
    assert first["model"] == "claude-opus-5-5" and first["thinking"] == {"type": "adaptive"}
    assert first["tools"][0]["type"] == "web_search_20260209" and first["fallbacks"] == "default"
    assert second["messages"][1]["role"] == "assistant"                   # paused web search turn sent back to go on
    # 2 rounds × (1000 in · $4 + 500 out · $20) / 1M + 5 searches × $0.01
    assert r["cost_usd"] == pytest.approx(2 * (1000 * 4 + 500 * 20) / 1e6 + 0.05)
    row = usage.rows("0001")[-1]
    assert row["engine"] == "claude" and row["stage"] == "research" and row["cost_usd"] == pytest.approx(r["cost_usd"], abs=1e-4)

    with engines.using("claude", "sonnet", "0001", "script"):
        r = claude_api.complete("viết script", 600)
    assert r["ok"] and "tools" not in fake.calls[-1] and fake.calls[-1]["model"] == "claude-sonnet-5-5"
    assert r["cost_usd"] == pytest.approx((1000 * 2 + 500 * 10) / 1e6)
    day, month = claude_api.spent()
    assert day == pytest.approx(month) and day == pytest.approx(2 * 0.014 + 0.05 + 0.007, abs=1e-3)


def test_budget_is_checked_before_the_call_and_counts_calls_still_running(world, monkeypatch):
    _enable(daily=0.5, monthly=1.0)
    fake = FakeClient()
    monkeypatch.setattr(claude_api, "_client", lambda t: fake)
    # opus, 12k output tokens assumed: ≈ $0.24 + prompt → a second reserve while the first runs goes over $0.5
    rid, why = claude_api.reserve(claude_api.estimate_usd("claude-opus-5-5", "x" * 2000, False), "0001", "script", "claude-opus-5-5")
    assert rid and not why
    rid2, _ = claude_api.reserve(0.2, "0001", "script", "claude-opus-5-5")
    assert rid2
    with engines.using("claude", "", "0001", "script"):
        r = claude_api.complete("x" * 2000, 600)
    assert r["ok"] is False and r["error_kind"] == "budget_exceeded" and "ngày" in r["error"] and fake.calls == []

    claude_api.settle(rid, 0.01, "0001", "script", "claude-opus-5-5")   # the first call cost little after all
    claude_api.settle(rid2, 0.01, "0001", "script", "claude-opus-5-5")
    assert claude_api.spent()[0] == pytest.approx(0.02)
    old = (dt.datetime.now(dt.timezone.utc) - dt.timedelta(seconds=claude_api.RESERVE_TTL_S + 60)).isoformat()
    with claude_api._ledger().open("a", encoding="utf-8") as f:           # a reserve of a killed process expires
        f.write(json.dumps({"id": "dead", "kind": "reserve", "at": old, "usd": 0.4}) + "\n")
    assert claude_api.spent()[0] == pytest.approx(0.02)

    now = dt.datetime(2026, 12, 7, 12, tzinfo=dt.timezone.utc)            # the month cap: today is far from its own cap
    claude_api._ledger().write_text(json.dumps({"id": "x", "kind": "settle", "at": "2026-12-03T12:00:00+00:00", "usd": 0.9}) + "\n",
                                    encoding="utf-8")
    claude_api.save_settings(True, 1.0, 1.0, by="t")
    rid, why = claude_api.reserve(0.2, "0001", "script", "claude-opus-5-5", now=now)
    assert rid is None and "tháng" in why
    rows = [{"id": "a", "kind": "settle", "at": "2026-11-30T12:00:00+00:00", "usd": 3.0},     # last month
            {"id": "b", "kind": "settle", "at": "2026-12-01T12:00:00+00:00", "usd": 1.0},     # this month, not today
            {"id": "c", "kind": "settle", "at": "2026-12-07T11:00:00+00:00", "usd": 0.5}]     # today
    assert claude_api._spent(rows, now) == (0.5, 1.5)


def test_errors_map_to_reasons_and_never_crash(world, monkeypatch):
    anthropic = pytest.importorskip("anthropic")
    _enable()
    try:                                                                # anthropic ≥ 1.0 is built on httpx2, older on httpx
        import httpx2 as http
    except ImportError:                                                 # pragma: no cover
        import httpx as http
    resp = http.Response(401, request=http.Request("POST", "https://api.anthropic.com/v1/messages"))
    fake = FakeClient(anthropic.AuthenticationError("bad key", response=resp, body=None))
    monkeypatch.setattr(claude_api, "_client", lambda t: fake)
    with engines.using("claude", "", "0001", "script"):
        r = claude_api.complete("x", 60)
    assert r["ok"] is False and r["error_kind"] == "auth" and FAKE_KEY not in json.dumps(r)


def test_refusal_and_truncated_answers_are_errors(world, monkeypatch):
    _enable()
    monkeypatch.setattr(claude_api, "_client", lambda t: FakeClient(_msg("", stop="refusal")))
    with engines.using("claude", "haiku", "0001", "script"):
        r = claude_api.complete("x", 60)
    assert r["ok"] is False and r["error_kind"] == "refusal"
    fake = FakeClient(_msg("{ nửa", stop="max_tokens"))
    monkeypatch.setattr(claude_api, "_client", lambda t: fake)
    with engines.using("claude", "haiku", "0001", "script"):
        r = claude_api.complete("x", 60)
    assert r["ok"] is False and "max_tokens" in r["error"] and "fallbacks" not in fake.calls[0]   # Haiku: no server fallback


def test_shared_prompt_builder_gives_claude_api_web_search_only_for_research(world):
    spec = {s["name"]: s for s in jobcli.pipeline()["stages"]}
    local = local_agent.build_prompt("0001", spec["research"])
    api_research = local_agent.build_prompt("0001", spec["research"], engine="claude_api")
    api_script = local_agent.build_prompt("0001", spec["script"], engine="claude_api")
    assert "không lên web" in local and "web search" not in local.split("# SKILL")[0]
    assert "web search" in api_research.split("# SKILL")[0] and not api_research.startswith("/no_think")
    assert "không lên web" in api_script and "<<<FILE" in api_script
    # same skill, inputs, schema and answer format as local
    assert local.split("# SKILL", 1)[1] == api_research.split("# SKILL", 1)[1]


@pytest.fixture
def hosted_runner(world, monkeypatch):
    store = Store(world / "studio.db")
    sent: list = []

    class FakeLine(line_api.LineClient):
        def __init__(self):
            super().__init__(None)

        def push(self, to, messages):
            sent.append(messages)
            return True

    calls: list = []

    def fake_api(prompt, timeout_s):
        calls.append(prompt)
        return ClaudeResult(False, "Claude API sắp vượt trần ngân sách ngày: đã dùng $2.00 / trần $2.00", kind="budget_exceeded")

    runner = Runner(store, FakeLine(), "https://x", "k", claude=lambda p, t: pytest.fail("claude -p on hosting"),
                    script=lambda a, l: 0, claude_api=fake_api)
    store.add("0001", "Uowner")
    return store, runner, sent, calls


def test_budget_exceeded_waits_for_a_human(hosted_runner):
    store, runner, sent, calls = hosted_runner
    _enable()
    engine.save_job_plan("0001", {"engine": "claude"})
    store.update("0001", state="running", stage="research")
    assert runner._creative(store.get("0001"), "research", None) is False
    assert calls and "web search" in calls[0].split("# SKILL")[0]          # the shared builder, research with web search
    row = store.get("0001")
    assert row["state"] == "waiting_user" and row["reason"] == "budget_exceeded"
    cp = checkpoint.read("0001", "research")
    assert cp["status"] == "awaiting_human" and cp["reason"] == "budget_exceeded" and cp.get("human_approved") is not True
    assert any("trần" in json.dumps(m, ensure_ascii=False) for m in sent)


def test_app_endpoints_show_and_set_the_budget(world, monkeypatch):
    monkeypatch.setattr(remote, "get_secret", lambda k: os.environ.get(k) or None)
    monkeypatch.setenv("STUDIO_REMOTE_PASSWORD", "mat-khau-chu-studio-dai")
    monkeypatch.setenv("STUDIO_REMOTE_TOTP", remote.new_totp_secret())
    store = Store(world / "studio.db")
    runner = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: None, script=lambda a, l: 0)
    app = FastAPI()
    app.include_router(api.router(store, runner, line_configured=lambda: True, token="tok"))
    c = TestClient(app, base_url="http://127.0.0.1:8080")
    assert c.get("/api/config/claude-api").status_code == 403              # hosting: needs the owner's login
    c.cookies.set(remote.COOKIE, remote.make_cookie())
    assert c.get("/api/session").status_code == 200
    got = c.get("/api/config/claude-api").json()
    assert got["enabled"] is False and got["key_set"] is True and FAKE_KEY not in json.dumps(got)
    assert c.put("/api/config/claude-api", json={"enabled": True, "daily_budget_usd": 0, "monthly_budget_usd": 5}).status_code == 422
    assert c.put("/api/config/claude-api", json={"enabled": True, "daily_budget_usd": 9, "monthly_budget_usd": 5}).status_code == 400
    r = c.put("/api/config/claude-api", json={"enabled": True, "daily_budget_usd": 1, "monthly_budget_usd": 5})
    assert r.status_code == 200 and r.json()["enabled"] is True and capabilities.enabled("ai.claude_api")
    assert c.get("/api/capabilities").json()["capabilities"]["ai.claude_api"]["enabled"] is True
