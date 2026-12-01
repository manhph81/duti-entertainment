"""ADR-0028 (G5.7): one gpu-lock for every process — the gateway serves the orchestrator port on its internal socket.

- a service process (named creative, whose Lab took the GPU in its own process before) claims through RPC: the
  gateway's lock — refused while the runner holds it, and the runner is refused while it holds it;
- killed -9 while holding the GPU: the supervisor tells the gateway, the GPU is free again;
- the orchestrator port over RPC answers like in-process (checkpoint, versions, gpu, run_claude's ClaudeResult).
"""
from __future__ import annotations

import os
import signal
import sys
import time
from pathlib import Path

import pytest

from libs.common import ports, rpc
from libs.contracts.engines import ClaudeResult
from libs.contracts.ports.orchestrator import OrchestratorPort
from services.edge.supervisor import Supervisor
from services.orchestrator import gpu

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX processes (macOS / WSL2)")
CHILD = Path(__file__).with_name("gpu_child.py")


def _wait(cond, timeout_s: float = 15.0) -> bool:
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.1)
    return False


@pytest.fixture
def gateway(tmp_path, monkeypatch):
    """This test process plays the gateway: it is orchestrator, serves it, and watches one child."""
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})
    monkeypatch.setenv(rpc.REMOTE_ENV, "orchestrator,creative")
    monkeypatch.setenv(rpc.SELF_ENV, "edge,orchestrator")
    monkeypatch.setattr(ports, "_made", {})
    sup = Supervisor(["creative"], log=lambda job, msg: None, poll_s=0.2, max_restarts=0,
                     command=lambda name, port: [sys.executable, str(CHILD), "--port", str(port)],
                     on_death=lambda name: ports.orchestrator().gpu_release_caller(name))
    sup.host("orchestrator", ports.orchestrator(), OrchestratorPort)
    assert sup.start() == []
    from tests.orchestrator.gpu_child import GpuProbe
    yield sup, rpc.remote_adapter("creative", GpuProbe)
    sup.stop()


def test_a_service_process_takes_the_gateways_gpu_lock(gateway):
    sup, child = gateway
    assert child.orchestrator_kind() == "RemoteOrchestratorPort"          # over RPC, not its own copy
    assert gpu.claim("runner:0001")                                          # the runner holds it (gateway)
    assert child.claim("lab") is False and child.holder() == "runner:0001"   # Lab refused: the same lock
    gpu.release("runner:0001")
    assert child.claim("lab") is True and gpu.holder() == "lab"
    assert gpu.claim("runner:0001") is False                                 # and the runner is refused now
    child.release("lab")
    assert gpu.holder() is None


def test_a_dead_process_gives_the_gpu_back(gateway):
    sup, child = gateway
    assert child.claim("lab") and gpu.holder() == "lab"
    os.kill(sup.status()["creative"]["pid"], signal.SIGKILL)                 # dies holding it
    assert _wait(lambda: gpu.holder() is None), gpu.holder()
    assert gpu.claim("runner:0001")                                          # the runner can go on
    gpu.release("runner:0001")


def test_a_claim_made_here_is_never_freed_by_a_childs_death():
    assert gpu.claim("runner:0002")
    assert gpu.release_caller("creative") == [] and gpu.holder() == "runner:0002"
    gpu.release("runner:0002")


def test_the_orchestrator_port_over_rpc_answers_like_in_process(gateway, tmp_path, monkeypatch):
    remote = rpc.remote_adapter("orchestrator", OrchestratorPort)
    local = ports.orchestrator()
    assert not isinstance(local, rpc.RemoteAdapter)
    (tmp_path / "0003").mkdir()
    from libs.contracts.checkpoints import CheckpointError
    with pytest.raises(CheckpointError, match="not found"):                 # the orchestrator's own error, over RPC
        remote.checkpoint_write("0003", "intake", "completed", artifacts={"brief.json": "brief.json"})
    (tmp_path / "0003" / "brief.json").write_text('{"topic": "x"}', encoding="utf-8")
    w = remote.checkpoint_write("0003", "intake", "completed", artifacts={"brief.json": "brief.json"})
    assert w["status"] == "completed" and local.checkpoint_reset("0003", "intake", "test") is True
    assert remote.task_kind_labels() == local.task_kind_labels()
    assert remote.gpu_holder() == local.gpu_holder() is None
    from services.orchestrator import runner
    monkeypatch.setattr(runner, "run_claude", lambda prompt, timeout_s: ClaudeResult(True, f"đã chạy: {prompt}"))
    r = remote.run_claude("lập kế hoạch series", 30)
    assert isinstance(r, ClaudeResult) and r == ClaudeResult(True, "đã chạy: lập kế hoạch series")
    with pytest.raises(TypeError, match="RPC cannot send"):
        remote.series_run_act("S01", "pause", runner=object())               # objects stay in the gateway
