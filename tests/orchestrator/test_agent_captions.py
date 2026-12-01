"""Engine Agent chat, step package: the studio scores the agent's captions.md like a model's (qa/captions_review.json).
Jobs 0057, 0058, 0060, 0061: the agent wrote captions.md + the checkpoint but never saved the review → publish
preflight blocked every platform ("Chưa chấm caption")."""

import json
from pathlib import Path

import pytest

from services.notify import line_api
from services.orchestrator import checkpoint
from services.orchestrator.runner import ClaudeResult, Runner
from services.orchestrator.store import Store
from services.qa import captions


@pytest.fixture
def data(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    return tmp_path


def _agent_done_package(data: Path, jid: str) -> Runner:
    (data / jid).mkdir()
    (data / jid / "captions.md").write_text("## Tiêu đề\n1. x\n", encoding="utf-8")
    store = Store(data / "studio.db")
    store.add(jid, "U1")
    store.update(jid, state="waiting_agent", stage="package")
    checkpoint.write(jid, "package", "completed", artifacts={"captions": "captions.md"})
    return Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True),
                  script=lambda a, l: 0)


def test_chat_agent_captions_are_scored_and_the_review_kept(data, monkeypatch):
    done = []
    monkeypatch.setattr(captions, "finalize", lambda job: done.append(job) or "md")
    monkeypatch.setattr(captions, "review", lambda job, md=None: {"passed": True, "issues": [], "warnings": ["w"]})
    r = _agent_done_package(data, "0061")
    r._pickup_agent_work()
    assert done == ["0061"]                                                  # the studio's sections written first
    assert json.loads((data / "0061" / "qa" / "captions_review.json").read_text(encoding="utf-8"))["passed"]
    assert r.store.get("0061")["state"] == "queued"
    assert checkpoint.read("0061", "package")["status"] == "completed"


def test_chat_agent_captions_that_fail_go_back_to_the_agent(data, monkeypatch):
    monkeypatch.setattr(captions, "finalize", lambda job: "md")
    monkeypatch.setattr(captions, "review", lambda job, md=None: {"passed": False, "issues": ["Thiếu mục TikTok"],
                                                                  "warnings": []})
    r = _agent_done_package(data, "0062")
    r._pickup_agent_work()
    row = r.store.get("0062")
    assert (row["state"], row["stage"]) == ("waiting_agent", "package") and "Thiếu mục TikTok" in row["feedback"]
    assert checkpoint.read("0062", "package") is None
    assert not json.loads((data / "0062" / "qa" / "captions_review.json").read_text(encoding="utf-8"))["passed"]
