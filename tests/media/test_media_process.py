"""Media as its own process (ADR-0028, PLAN G5.7): the 12 calls of the media port — characters, voice, asset status,
the render argv, the music licence — answer over RPC like in-process (the real `python -m services.media.serve`).
The heavy work (assets.sh / render.sh) is not here: it stays the runner's child processes."""
from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from libs.common import rpc
from libs.contracts.ports.media import MediaPort
from services.edge.supervisor import Supervisor
from services.media.port import MediaAdapter

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX processes (macOS / WSL2)")


@pytest.fixture
def remote(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    j = tmp_path / "0004"
    (j / "assets" / "images").mkdir(parents=True)
    (j / "brief.json").write_text(json.dumps({"topic": "Giấc ngủ", "audience": "Gen Z", "duration_s": 60}), encoding="utf-8")
    (j / "scene_plan.json").write_text(json.dumps({"scenes": [{"id": "s01", "visual_type": "ai_image"},
                                                              {"id": "s02", "visual_type": "text_card"}]}), encoding="utf-8")
    (j / "assets" / "images" / "s01.png").write_bytes(b"x")
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})
    sup = Supervisor(["media"], log=lambda job, msg: None)
    assert sup.start() == []
    yield rpc.remote_adapter("media", MediaPort)
    sup.stop()


def _outcome(fn, *a, **kw):
    try:
        return "ok", fn(*a, **kw)
    except Exception as exc:
        return type(exc).__name__, str(exc)


def test_media_contract_in_process_and_over_rpc_are_the_same(remote, tmp_path):
    local = MediaAdapter()
    calls = [
        ("voice_cfg_tts", (), {}), ("align_uses_gpu", (), {}),
        ("asset_status_status", ("0004",), {}), ("asset_status_progress", ("0004",), {}),
        ("character_for_job", ("0004",), {}), ("character_for_job", ("0004",), {"fresh": False}),
        ("character_uses", ("An đi dạo trong công viên", {"name": "An", "description": "An, a woman"}), {}),
        ("character_enforce_plan", ({"scenes": [{"id": "s01", "prompt": "An smiles"}]}, {"name": "An", "description": "An, a woman"}), {}),
        ("character_lora_latest_checkpoint", (tmp_path / "no-preset",), {}),
        ("character_attach", ("0004", "no-such-preset"), {}),
        ("render_argv", ({"version": 1, "job_id": "0004"},), {}),
        ("render_argv", ({"nope": 1},), {}),
        ("voice_choose", ("9999", "Trúc Ly"), {}),
        ("asset_status_status", ("9999",), {}),
    ]
    for name, a, kw in calls:
        want = _outcome(getattr(local, name), *a, **kw)
        assert _outcome(getattr(remote, name), *a, **kw) == want, name
