"""local-ai-agent /api/complete stream (owner 2026-12-07, series S11): an API model that keeps writing is not cut at
line.api_timeout_s — only that long a SILENCE, or line.model_total_timeout_s in all, ends the call."""
import io
import json
from pathlib import Path

import pytest

from services.creative import engine, local_agent


class _Stream(io.BytesIO):
    def __init__(self, rows, ctype="application/x-ndjson"):
        super().__init__("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows).encode())
        self.headers = {"Content-Type": ctype}


@pytest.fixture
def agent(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    a = tmp_path / "agent"
    (a / ".logs").mkdir(parents=True)
    (a / ".logs" / "complete-token").write_text("tok")
    monkeypatch.setenv("STUDIO_LOCAL_AGENT_DIR", str(a))
    monkeypatch.setattr("services.creative.usage.record", lambda *a, **k: None)
    return a


def _serve(monkeypatch, rows, seen=None):
    def fake(req, timeout=None):
        if seen is not None:
            seen.append((json.loads(req.data), timeout))
        return _Stream(rows)
    monkeypatch.setattr("urllib.request.urlopen", fake)


def test_api_model_streams_with_a_silence_limit_and_a_total_cap(agent, monkeypatch):
    seen = []
    _serve(monkeypatch, [{"type": "progress", "chars": 0, "elapsed_s": 10.0, "idle_s": 10.0},
                         {"type": "progress", "chars": 5200, "elapsed_s": 410.0, "idle_s": 1.2},
                         {"type": "done", "ok": True, "text": "<think>x</think>Kế hoạch", "model": "api:acc:gemini-x",
                          "elapsed_s": 420.5}], seen)
    with engine.using("local", "api:acc:gemini-x"):
        r = local_agent.complete("x", 1800)
    assert r["ok"] and r["text"] == "Kế hoạch" and "type" not in r and r["elapsed_s"] == 420.5     # 420 s > 300 s: kept
    body, timeout = seen[0]
    assert body["stream"] is True and body["timeout_s"] == local_agent.api_timeout_s() == 300
    assert body["total_s"] == local_agent.model_total_timeout_s() == 1800 and timeout == 330


def test_ollama_keeps_its_own_limit_and_config_changes_both(agent, monkeypatch):
    seen = []
    _serve(monkeypatch, [{"type": "done", "ok": True, "text": "ok", "model": "qwen3:8b"}], seen)
    with engine.using("local", "qwen3:8b"):
        assert local_agent.complete("x", 1800)["ok"]
    assert (seen[-1][0]["timeout_s"], seen[-1][0]["total_s"]) == (1800, 1800)
    monkeypatch.setattr(local_agent, "_line_cfg", lambda: {"api_timeout_s": 120, "model_total_timeout_s": 2400})
    with engine.using("local", "api:acc:m"):
        local_agent.complete("x", 1800)
    assert (seen[-1][0]["timeout_s"], seen[-1][0]["total_s"]) == (120, 2400)


def test_silence_and_a_cut_stream_are_errors(agent, monkeypatch):
    _serve(monkeypatch, [{"type": "progress", "chars": 7, "elapsed_s": 300.0, "idle_s": 300.0},
                         {"type": "done", "ok": False, "text": "", "model": "api:acc:m", "error_kind": "timeout",
                          "error": "Model im lặng quá 300s (không trả thêm chữ nào)"}])
    with engine.using("local", "api:acc:m"):
        r = local_agent.complete("x", 1800)
    assert not r["ok"] and r["error_kind"] == "timeout" and "im lặng" in r["error"]
    _serve(monkeypatch, [{"type": "progress", "chars": 7, "elapsed_s": 10.0, "idle_s": 1.0}, "không phải json"])
    with engine.using("local", "api:acc:m"):
        r = local_agent.complete("x", 1800)
    assert not r["ok"] and r["error_kind"] == "network" and "đóng kết nối" in r["error"]


def test_old_gateway_without_stream_still_answers_one_json(agent, monkeypatch):
    monkeypatch.setattr("urllib.request.urlopen",
                        lambda req, timeout=None: _Stream([{"ok": True, "text": "cũ", "model": "m"}], "application/json"))
    with engine.using("local", "api:acc:m"):
        assert local_agent.complete("x", 1800)["text"] == "cũ"
