"""Model dự phòng: an empty answer is worth the next model (job 0064, 2026-12-10)."""
from pathlib import Path

import pytest

from services.creative import engine
from services.orchestrator import job as jobcli

GEM = "api:g:gemini-3.1-flash-lite"
GEM2 = "api:g:gemini-flash-latest"


@pytest.fixture
def data(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "local")
    jobcli.main(["new", "Lãi suất", "--audience", "Gen Z", "--id", "0003"])
    return tmp_path


def test_an_empty_answer_moves_on_to_the_next_model(data, monkeypatch):
    """Job 0064 (2026-12-10): research model 1 out of day quota, model 2 (a free one) answered nothing → the chain stopped;
    the job's model dự phòng were never called. An empty answer is now worth the next model (not a retry of the same)."""
    from services.creative import local_agent
    assert engine.should_switch("error recursive/flint-v1.1:free (tài khoản 72e66900) — Model trả lời rỗng")
    assert engine.should_switch("Empty response from model") and not engine.is_transient("Model trả lời rỗng")
    calls = []

    def fake(prompt, timeout_s, model, job, stage):
        calls.append(model)
        if model == GEM:
            return {"ok": False, "model": model, "error_kind": "quota_day", "error": "Error code: 429 — hết hạn mức NGÀY"}
        if model == GEM2:
            return {"ok": False, "model": model, "error_kind": "error", "error": "Model trả lời rỗng"}
        return {"ok": True, "model": model, "text": "OK", "usage": {"total_tokens": 10}, "elapsed_s": 1}
    monkeypatch.setattr(local_agent, "_complete_http", fake)
    with engine.using("local", GEM, "0003", "research", fallbacks=[GEM2, "api:o:flash"]) as ctx:
        r = local_agent.complete("prompt", 60)
    assert r["ok"] and calls == [GEM, GEM2, "api:o:flash"] and ctx["used_model"] == "api:o:flash"
