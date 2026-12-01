import json
from pathlib import Path

from services.creative import stage_cli
from services.orchestrator import checkpoint
from services.orchestrator import job as jobcli


def _job(tmp_path: Path, monkeypatch) -> str:
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    jobcli.main(["new", "Thức trắng 1 đêm, não mất gì?", "--audience", "Gen Z", "--id", "0003"])
    return "0003"


def test_run_intake_writes_checkpoint_and_retries(tmp_path: Path, monkeypatch, capsys):
    job = _job(tmp_path, monkeypatch)
    brief = (tmp_path / job / "brief.json").read_text(encoding="utf-8")
    prompts = []

    def fake(prompt: str, _t: int):
        prompts.append(prompt)
        return (True, "xin lỗi") if len(prompts) == 1 else (True, f"<<<FILE brief.json>>>\n{brief}\n<<<END>>>")

    assert stage_cli.run_stage(job, call=fake) == 0
    assert len(prompts) == 2 and "Thiếu khối <<<FILE brief.json>>>" in prompts[1]      # problem fed back
    assert checkpoint.read(job, "intake")["status"] == "completed"
    nxt = []
    assert stage_cli.run_stage(job, call=lambda p, t: nxt.append(p) or (False, "dừng")) == 1   # next stage is research
    assert "stage `research`" in nxt[0]


def test_run_fails_after_retries_and_non_creative_stage(tmp_path: Path, monkeypatch, capsys):
    job = _job(tmp_path, monkeypatch)
    assert stage_cli.run_stage(job, retries=1, call=lambda p, t: (True, "không có khối nào")) == 1
    assert checkpoint.read(job, "intake")["status"] == "failed"
    assert stage_cli.run_stage(job, "assets", call=lambda p, t: (True, "")) == 2          # script stage: just prints the command
    assert "assets.sh" in capsys.readouterr().out
    assert stage_cli.run_stage(job, call=lambda p, t: (False, "Ollama chưa chạy")) == 1


def test_approve_proposal_picks_angle(tmp_path: Path, monkeypatch):
    job = _job(tmp_path, monkeypatch)
    prop = {"concept_options": [{"id": "a1", "title": "t", "hook": "h"}], "selected_concept": "a1", "approval": {"status": "pending"}}
    (tmp_path / job / "proposal.json").write_text(json.dumps(prop), encoding="utf-8")
    assert stage_cli.approve(job, "proposal") == 1                                      # not awaiting_human yet


def test_reuse_log_skips_model(tmp_path: Path, monkeypatch):
    job = _job(tmp_path, monkeypatch)
    brief = (tmp_path / job / "brief.json").read_text(encoding="utf-8")
    (tmp_path / job / "line").mkdir()
    (tmp_path / job / "line" / "local_intake.log").write_text(f"<<<FILE brief.json>>>\n{brief}\n<<<END>>>", encoding="utf-8")
    assert stage_cli.run_stage(job, "intake", reuse_log=True, call=lambda p, t: (_ for _ in ()).throw(AssertionError("model called"))) == 0
    assert checkpoint.read(job, "intake")["status"] == "completed"


def test_caption_step_with_a_local_ai_model(tmp_path: Path, monkeypatch):
    """Bước Caption (package) bằng model của local-ai-agent: model viết 6 mục sáng tạo, studio điền thông số / checklist /
    nguồn (services/qa/captions.py) rồi chấm QA — lần đầu sai (thiếu tiêu đề, "giảm 30%") → gọi lại với lỗi, lần 2 đạt."""
    from services.creative import engine
    from tests.qa.test_captions import GOOD, _job as caption_job
    j = caption_job(tmp_path, monkeypatch)
    for st in jobcli.stage_names():
        if st != "package":
            checkpoint.write("0042", st, "completed", gated=st in ("proposal", "script", "scene_plan", "assets", "compose"), human_approved=True)
    bad = GOOD.replace("## Tiêu đề\nThức trắng 1 đêm: não bạn mất gì?\n", "").replace("giảm xuống còn 30%", "giảm 30%")
    prompts = []

    def model(prompt, _t):
        prompts.append(prompt)
        return True, f"<<<FILE captions.md>>>\n{bad if len(prompts) == 1 else GOOD}\n<<<END>>>"
    rc = stage_cli.run_stage("0042", "package", model="api:acc1:gemini-3.5-flash-lite", call=model)
    assert rc == 0 and len(prompts) == 2 and "stage `package`" in prompts[0]
    assert "Thiếu mục “Tiêu đề”" in prompts[1] and "giảm XUỐNG còn 30%" in prompts[1]      # QA issues fed back
    md = (j / "captions.md").read_text(encoding="utf-8")
    assert md.startswith("## Tiêu đề\nThức trắng 1 đêm") and "61.2s · 1080×1920 · -14.2 LUFS" in md and "## Nguồn nghiên cứu" in md
    assert json.loads((j / "qa" / "captions_review.json").read_text(encoding="utf-8"))["passed"]
    assert checkpoint.read("0042", "package")["status"] == "completed"
    rec = engine.read("0042").get("package") or {}
    assert rec.get("engine") == "local" and rec.get("model") == "api:acc1:gemini-3.5-flash-lite"
