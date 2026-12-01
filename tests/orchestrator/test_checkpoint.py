import json
from pathlib import Path

import pytest

from services.orchestrator import checkpoint as cp
from libs.contracts.schemas import ArtifactInvalid

BRIEF = {
    "topic": "5 sự thật về giấc ngủ",
    "audience": "Gen Z Việt Nam",
    "duration_s": 60,
    "platforms": ["tiktok", "shorts"],
    "goal": "comment giờ đi ngủ của mình",
}


def _job(tmp_path: Path, artifacts: dict[str, object]) -> Path:
    jdir = tmp_path / "0001"
    jdir.mkdir()
    for name, data in artifacts.items():
        (jdir / f"{name}.json").write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    return jdir


def test_write_and_read_roundtrip(tmp_path: Path):
    _job(tmp_path, {"brief": BRIEF})
    rec = cp.write("0001", "intake", "completed", artifacts={"brief": "brief.json"}, root=tmp_path)
    assert rec["status"] == "completed"
    assert cp.read("0001", "intake", root=tmp_path) == rec


def test_gated_stage_requires_approval(tmp_path: Path):
    _job(tmp_path, {})
    with pytest.raises(cp.CheckpointError, match="human approval"):
        cp.write("0001", "script", "completed", gated=True, root=tmp_path)
    rec = cp.write("0001", "script", "completed", gated=True, human_approved=True, root=tmp_path)
    assert rec["human_approved"] is True


def test_invalid_artifact_rejected(tmp_path: Path):
    _job(tmp_path, {"brief": {**BRIEF, "duration_s": 5}})
    with pytest.raises(ArtifactInvalid, match="duration_s"):
        cp.write("0001", "intake", "completed", artifacts={"brief": "brief.json"}, root=tmp_path)


def test_missing_artifact_rejected(tmp_path: Path):
    _job(tmp_path, {})
    with pytest.raises(cp.CheckpointError, match="not found"):
        cp.write("0001", "intake", "completed", artifacts={"brief": "brief.json"}, root=tmp_path)


def test_paused_needs_reason(tmp_path: Path):
    _job(tmp_path, {})
    with pytest.raises(cp.CheckpointError, match="reason"):
        cp.write("0001", "assets", "paused", root=tmp_path)
    rec = cp.write("0001", "assets", "paused", reason="claude_quota", root=tmp_path)
    assert rec["reason"] == "claude_quota"


def test_history_keeps_superseded_versions(tmp_path: Path):
    jdir = _job(tmp_path, {})
    cp.write("0001", "assets", "in_progress", root=tmp_path)
    cp.write("0001", "assets", "paused", reason="claude_quota", root=tmp_path)
    cp.write("0001", "assets", "in_progress", root=tmp_path)
    assert len(list((jdir / "history").glob("assets-*.json"))) == 2
    assert cp.read("0001", "assets", root=tmp_path)["status"] == "in_progress"


def test_resume_point(tmp_path: Path):
    _job(tmp_path, {"brief": BRIEF})
    order = ["intake", "research", "proposal"]
    assert cp.resume_point("0001", order, root=tmp_path) == "intake"
    cp.write("0001", "intake", "completed", artifacts={"brief": "brief.json"}, root=tmp_path)
    cp.write("0001", "research", "paused", reason="claude_quota", root=tmp_path)
    assert cp.resume_point("0001", order, root=tmp_path) == "research"


@pytest.mark.parametrize("bad", ["", "../x", "a/b", "a\\b"])
def test_job_id_cannot_escape_data_dir(tmp_path: Path, bad: str):
    with pytest.raises(cp.CheckpointError):
        cp.job_dir(bad, root=tmp_path)


def test_auto_approval_is_recorded_as_auto_not_human(tmp_path: Path):
    _job(tmp_path, {})
    rec = cp.write("0001", "script", "completed", gated=True, approved_by="auto", root=tmp_path)
    assert (rec["human_approved"], rec["approved_by"]) == (False, "auto") and cp.is_approved(rec)
    rec = cp.write("0001", "proposal", "completed", gated=True, human_approved=True, root=tmp_path)
    assert rec["approved_by"] == "human"
    with pytest.raises(cp.CheckpointError, match="contradicts"):
        cp.write("0001", "script", "completed", gated=True, human_approved=True, approved_by="auto", root=tmp_path)
    with pytest.raises(cp.CheckpointError, match="approved_by"):
        cp.write("0001", "script", "completed", gated=True, approved_by="robot", root=tmp_path)


def test_is_approved_reads_old_checkpoints_and_ignores_pending():
    assert cp.is_approved({"status": "completed", "human_approved": True})          # written before approved_by existed
    assert not cp.is_approved({"status": "awaiting_human", "human_approved": False})
    assert not cp.is_approved(None)
