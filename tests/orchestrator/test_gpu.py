"""One GPU job in the gateway (services/orchestrator/gpu.py) and the runner keeping off jobs a web UI task works on (review r2 🟡R1, 🟡R3)."""
import json
import sys
import time
from pathlib import Path

import pytest

from services.creative import lab
from services.notify import line_api
from services.orchestrator import tasks as T
from services.notify.commands import parse_text
from services.orchestrator.runner import ClaudeResult, Runner
from services.orchestrator.store import Store
from services.orchestrator import checkpoint, gpu


def test_claim_release_semantics():
    assert gpu.claim("task:1") and gpu.claim("task:1")          # the holder may claim again
    assert not gpu.claim("runner:0001") and gpu.busy_for("runner:0001") and not gpu.busy_for("task:1")
    gpu.release("runner:0001")                                    # not the holder: no effect
    assert gpu.holder() == "task:1"
    gpu.release("task:1")
    with gpu.hold("lab") as ok:
        assert ok and gpu.holder() == "lab"
        with gpu.hold("task:2") as ok2:
            assert not ok2
    assert gpu.holder() is None


class _Tasks:
    """Stand-in for TaskManager.active()."""
    def __init__(self):
        self.items: list[dict] = []

    def active(self):
        return self.items


def _runner(tmp_path: Path, monkeypatch, script):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    store = Store(tmp_path / "studio.db")
    calls = []

    def claude(prompt, _t):
        calls.append(prompt.split("stage `")[1].split("`")[0])
        return ClaudeResult(False, "dừng ở đây")

    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=claude, script=script)
    r.creative_mode = "claude"
    r.tasks = _Tasks()
    return r, store, calls


def test_runner_skips_a_job_a_ui_task_works_on(tmp_path: Path, monkeypatch):
    r, store, calls = _runner(tmp_path, monkeypatch, script=lambda a, l: 0)
    r.handle(parse_text("video Chủ đề"), "U1")
    r.tasks.items = [{"job_id": "0001", "kind": "render", "state": "running"}]
    assert not r.tick() and calls == []                           # queued, but a UI task writes its folder
    assert "tác vụ chạy trên web UI" in r.handle(parse_text("duyệt #0001"), "U1")
    assert "tác vụ chạy trên web UI" in r.handle(parse_text("sửa #0001 hook mạnh hơn"), "U1")
    assert store.get("0001")["feedback"] is None
    r.tasks.items = []
    assert r.tick() and calls == ["intake"]                       # the task finished: the runner goes on


def _at_assets(tmp_path: Path) -> None:
    """Job 0001 with every step before Assets done, music already chosen."""
    for st, by in (("intake", None), ("research", None), ("proposal", "human"), ("script", "auto"), ("scene_plan", "auto")):
        checkpoint.write("0001", st, "completed", gated=by is not None, human_approved=by == "human",
                         approved_by=by if by == "auto" else None)
    mdir = tmp_path / "0001" / "assets" / "music"
    mdir.mkdir(parents=True)
    (mdir / "choice.json").write_text(json.dumps({"source": "ai"}), encoding="utf-8")


def test_runner_waits_for_the_gpu_and_holds_it_during_assets(tmp_path: Path, monkeypatch):
    seen = []

    def script(args, _log):
        seen.append((args[0], gpu.holder()))
        return 1                                                  # stop after the step (no real assets)

    r, store, _ = _runner(tmp_path, monkeypatch, script)
    r.handle(parse_text("video Chủ đề"), "U1")
    _at_assets(tmp_path)
    assert gpu.claim("task:7")                                    # e.g. a LoRA training from the UI
    assert not r.tick() and seen == [] and store.get("0001")["state"] == "queued"
    gpu.release("task:7")
    assert r.tick()
    assert seen == [("./scripts/assets.sh", "runner:0001")]       # the runner had the GPU during assets.sh
    assert gpu.holder() is None                                   # and gave it back


def test_ui_gpu_task_waits_while_the_runner_holds_the_gpu(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(T, "KINDS", dict(T.KINDS))

    @T.kind("gpu_quick", "GPU ngắn")
    def _quick(p):
        return T.Spec([sys.executable, "-c", "print('ok')"], "gpu", gpu=True)

    tm = T.TaskManager(tmp_path / "studio.db", tmp_path / "_tasks", poll_s=0.05)
    assert gpu.claim("runner:0001")
    t = tm.submit("gpu_quick", {})
    tm.tick()
    assert tm.get(t["id"])["state"] == "queued"                  # waits for the runner's render
    gpu.release("runner:0001")
    end = time.time() + 15
    while tm.get(t["id"])["state"] not in ("done", "failed") and time.time() < end:
        tm.tick()
        time.sleep(0.05)
    assert tm.get(t["id"])["state"] == "done" and gpu.holder() is None   # released when reaped


def test_lab_refuses_while_the_gpu_is_busy(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0001").mkdir()
    (tmp_path / "0001" / "brief.json").write_text(json.dumps({"topic": "t"}), encoding="utf-8")
    assert gpu.claim("task:3")
    with pytest.raises(lab.LabError, match="GPU đang bận"):
        lab.try_stage("0001", "intake", "qwen3:8b")
    assert gpu.holder() == "task:3"
