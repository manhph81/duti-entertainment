"""Docker stack + shared projects/ (ADR-0038): a cartoon's native-only steps (VieNeu voices, HyperFrames render) are never
started where they cannot run — the runner takes what the native command made, or waits for it (not a failure); a
`uv run …` tool line runs with this Python where uv is not installed (the image)."""
import json
import sys
from pathlib import Path

from libs.platform import container
from services.notify import line_api
from services.orchestrator import checkpoint, runner as R
from services.orchestrator.store import Store

SCRIPT = {"title": "t", "duration_s": 5, "cast": [{"puppet": "truffle"}], "sections": [
    {"id": "l01", "kind": "hook", "start_s": 0, "end_s": 2, "who": "truffle", "narration": "Ôi!"},
    {"id": "l02", "kind": "cta", "start_s": 2, "end_s": 4, "who": "truffle", "narration": "Vâng ạ!"}]}


def _setup(tmp_path, monkeypatch, enabled: bool, ran: list):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job = tmp_path / "0001"
    job.mkdir()
    (job / "script.json").write_text(json.dumps(SCRIPT), encoding="utf-8")
    monkeypatch.setattr(R.capabilities, "enabled", lambda cap, prof=None: enabled)
    store = Store(tmp_path / "s.db")
    store.add("0001", "U1")
    r = R.Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: None,
                 script=lambda args, log: ran.append(args) or 0)
    return r, store, job


def _voices(job: Path) -> None:
    vdir = job / "assets" / "voice"
    vdir.mkdir(parents=True)
    for i in ("l01", "l02"):
        (vdir / f"{i}.wav").write_bytes(b"RIFF")
    (vdir / "timings.json").write_text(json.dumps({"sections": [{"section_id": "l01"}, {"section_id": "l02"}]}))


def test_voices_wait_for_the_native_machine_instead_of_failing(tmp_path, monkeypatch):
    ran = []
    r, store, job = _setup(tmp_path, monkeypatch, enabled=False, ran=ran)
    assert r._anim_step({"job_id": "0001"}, "voices") is False
    row = store.get("0001")
    assert (row["state"], row["stage"], row["reason"]) == ("waiting_user", "voices", "native_step")
    assert ran == []                                                       # never started in the container
    assert checkpoint.read("0001", "voices") is None or checkpoint.read("0001", "voices")["status"] != "completed"
    from libs.contracts import events                                      # every event the runner logs has a contract
    kinds = [e["kind"] for e in store.events(job_id="0001")]               # type (kind 'waiting' broke GET /api/jobs)
    assert "state:waiting_user" in kinds
    for k in kinds:
        events._type(k)


def test_voices_made_natively_complete_the_step_without_running_it(tmp_path, monkeypatch):
    ran = []
    r, store, job = _setup(tmp_path, monkeypatch, enabled=False, ran=ran)
    _voices(job)
    assert r._anim_step({"job_id": "0001"}, "voices") is True
    assert ran == []
    assert checkpoint.read("0001", "voices")["status"] == "completed"


def test_voices_older_than_the_script_or_missing_a_line_are_not_taken(tmp_path, monkeypatch):
    ran = []
    r, store, job = _setup(tmp_path, monkeypatch, enabled=False, ran=ran)
    _voices(job)
    (job / "assets" / "voice" / "l02.wav").unlink()
    assert R.Runner._made_natively("0001", "voices") is False
    (job / "assets" / "voice" / "l02.wav").write_bytes(b"RIFF")
    assert R.Runner._made_natively("0001", "voices") is True
    import os
    t = job / "assets" / "voice" / "timings.json"
    os.utime(t, (t.stat().st_atime, (job / "script.json").stat().st_mtime - 10))   # the script changed after the voices
    assert R.Runner._made_natively("0001", "voices") is False


def test_where_the_step_can_run_the_runner_still_runs_the_tool(tmp_path, monkeypatch):
    ran = []
    r, store, job = _setup(tmp_path, monkeypatch, enabled=True, ran=ran)
    _voices(job)
    assert r._anim_step({"job_id": "0001"}, "voices") is True
    assert ran == [["./scripts/anim.sh", "voices", "0001"]]


def test_render_made_natively_goes_on_to_the_video_check(tmp_path, monkeypatch):
    ran = []
    r, store, job = _setup(tmp_path, monkeypatch, enabled=False, ran=ran)
    assert r._anim_step({"job_id": "0001"}, "render") is False
    assert store.get("0001")["reason"] == "native_step"
    (job / "final.mp4").write_bytes(b"mp4")
    (job / "render_report.json").write_text(json.dumps({"file": "final.mp4", "paths": [], "duration_s": 5.0, "checks": [],
                                                        "passed": True, "frames": [], "integrated_lufs": -14.0}))
    monkeypatch.setattr(r, "_gates", lambda jid: [])
    assert r._anim_step({"job_id": "0001"}, "render") is True
    assert ran == []
    assert checkpoint.read("0001", "render")["approved_by"] == "auto"


def test_a_render_that_fails_its_video_qa_is_qa_failed_not_a_broken_tool(tmp_path, monkeypatch):
    """Job 0056 (2026-12-09): job-render exits 1 when its video fails QA (77 s for 60 s) → it was told as tool_error,
    so the page had no fixes (Chấp nhận rủi ro · Đọc nhanh · Viết lại). A report this run wrote → qa_failed; no new
    report (the tool really broke) → still tool_error."""
    import os
    rep = {"file": "final.mp4", "paths": [], "duration_s": 77.25, "frames": [], "integrated_lufs": -14.1, "passed": False,
           "checks": [{"name": "Thời lượng 51–69s", "pass": False, "value": "77.25s"}]}

    def render(args, log):
        (tmp_path / "0001" / "render_report.json").write_text(json.dumps(rep))
        return 1
    r, store, job = _setup(tmp_path, monkeypatch, enabled=True, ran=[])
    r.script = render
    assert r._anim_step({"job_id": "0001"}, "render") is False
    row = store.get("0001")
    assert (row["state"], row["stage"], row["reason"]) == ("failed", "render", "qa_failed")
    rf = job / "render_report.json"
    os.utime(rf, (rf.stat().st_atime, rf.stat().st_mtime - 600))          # a report from an earlier render
    r.script = lambda args, log: 1
    assert r._anim_step({"job_id": "0001"}, "render") is False
    assert store.get("0001")["reason"] == "tool_error"


def test_a_tool_that_cannot_start_fails_the_step_instead_of_hanging_the_job(tmp_path):
    """2026-12-07: ./scripts/anim.sh lost its exec bit → PermissionError escaped, job 0008 stayed 'running' forever."""
    import os
    tool = tmp_path / "tool.sh"
    tool.write_text("#!/usr/bin/env bash\necho hi\n")
    os.chmod(tool, 0o644)
    log = tmp_path / "build" / "runner-render.log"
    assert R._run_script([str(tool), "0001"], log) == 127
    assert "không chạy được" in log.read_text(encoding="utf-8")
    assert R._run_script([str(tmp_path / "missing.sh"), "0001"], log) == 127


def test_uv_run_lines_use_this_python_where_uv_is_missing():
    line = ["uv", "run", "python", "-m", "services.media.anim_job", "compose", "0008"]
    assert container.without_uv(line, sys.executable, has_uv=True) == line
    assert container.without_uv(line, "/usr/bin/py", has_uv=False) == ["/usr/bin/py", "-m", "services.media.anim_job", "compose", "0008"]
    assert container.without_uv(["uv", "run", "--frozen", "--with", "vieneu", "python", "-m", "x"], "py", has_uv=False) == ["py", "-m", "x"]
    assert container.without_uv(["./scripts/anim.sh", "voices", "1"], "py", has_uv=False) == ["./scripts/anim.sh", "voices", "1"]


def test_a_story_dub_source_made_for_library_music_has_no_sound_to_separate(tmp_path, monkeypatch):
    """ADR-0061: library music → the video alone is enough; the brief wants the video's sound back → separate again."""
    import os
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job = tmp_path / "0001"
    (job / "assets" / "source").mkdir(parents=True)
    brief = {"pipeline": "story-dub", "dub": {"video_id": "dQw4w9WgXcQ", "licence": "mine", "music": "library"}}
    (job / "brief.json").write_text(json.dumps(brief), encoding="utf-8")
    (job / "assets" / "source" / "video.mp4").write_bytes(b"x")
    (job / "source.json").write_text(json.dumps({"music": "library"}), encoding="utf-8")
    later = (job / "brief.json").stat().st_mtime + 5
    os.utime(job / "source.json", (later, later))
    assert R.Runner._made_natively("0001", "source", "source") is True
    (job / "brief.json").write_text(json.dumps({**brief, "dub": {**brief["dub"], "music": "video"}}), encoding="utf-8")
    os.utime(job / "brief.json", (later - 1, later - 1))
    assert R.Runner._made_natively("0001", "source", "source") is False
