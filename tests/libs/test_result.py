import json
import subprocess
import sys
from pathlib import Path

from libs.platform import PROJECT_ROOT, result


def _tool_ok(argv):
    print("human line")
    result.wrote("/x/projects/0007/edit_decisions.json")
    result.data(duration_s=59.5)
    return 0


def _tool_exit(argv):
    raise SystemExit("Không thấy script.json — chạy bước Kịch bản trước")


def _tool_crash(argv):
    raise RuntimeError("boom")


def _tool_qa(argv):
    result.fail("qa_failed", "QA video chưa đạt: Thời lượng 54–66s: 70s")
    return 2


def test_records_go_to_the_result_file(tmp_path: Path, monkeypatch):
    f = tmp_path / "r.jsonl"
    monkeypatch.setenv("STUDIO_RESULT", str(f))
    assert result.run("edit", _tool_ok, ["0007"]) == 0
    assert result.run("edit", _tool_exit, ["0007"]) == 1
    assert result.run("compose", _tool_crash, ["0007"]) == 1
    assert result.run("compose", _tool_qa, ["0007"]) == 2
    recs = result.read(f)
    assert [r["ok"] for r in recs] == [True, False, False, False]
    assert recs[0]["wrote"] == ["edit_decisions.json"] and recs[0]["data"] == {"duration_s": 59.5} and recs[0]["job"] == "0007"
    assert recs[1]["kind"] == "missing_input" and recs[1]["message"].startswith("Không thấy script.json")
    assert recs[2]["kind"] == "tool_error" and "RuntimeError: boom" in recs[2]["message"]
    assert recs[3]["kind"] == "qa_failed" and recs[3]["rc"] == 2
    assert result.explain(recs) == "edit: Không thấy script.json — chạy bước Kịch bản trước (+2 bước lỗi khác)"
    assert result.explain(recs[:1]) is None


def test_ok_rc_and_helpers_outside_run_are_noops(tmp_path: Path, monkeypatch):
    f = tmp_path / "r.jsonl"
    monkeypatch.setenv("STUDIO_RESULT", str(f))

    def warn_short(argv):
        result.warn("Nhạc ngắn hơn video")
        return 2
    assert result.run("music_cut", warn_short, ["0007"], ok_rc=(0, 2)) == 2
    r = result.read(f)[-1]
    assert r["ok"] and r["warnings"] == ["Nhạc ngắn hơn video"]
    result.wrote("x")
    result.fail("tool_error", "x")                           # no tool running: nothing happens, nothing breaks


def test_json_flag_prints_one_document_on_stdout():
    """A real tool from the command line: --json = human text on stderr, the record alone on stdout."""
    p = subprocess.run([sys.executable, "-m", "services.media.edit", "9999", "--json"], cwd=PROJECT_ROOT,
                       capture_output=True, text=True, env={"PATH": "/usr/bin:/bin", "STUDIO_DATA_DIR": "/nonexistent-studio"})
    rec = json.loads(p.stdout.strip())
    assert p.returncode == 1 and rec["tool"] == "edit" and rec["job"] == "9999" and not rec["ok"]
    assert rec["kind"] == "missing_input" and "9999" in rec["message"] and p.stdout.strip().count("\n") == 0
    assert result._kind_of_exit("ffmpeg not found") == "missing_tool" and result._kind_of_exit("boom") == "tool_error"


def test_runner_reports_the_failing_tool_not_just_the_exit_code(tmp_path: Path, monkeypatch):
    from services.notify import line_api
    from services.orchestrator.runner import ClaudeResult, Runner
    from services.orchestrator.store import Store
    from services.orchestrator import checkpoint
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0002" / "assets" / "music").mkdir(parents=True)
    (tmp_path / "0002" / "assets" / "music" / "choice.json").write_text('{"source": "ai"}', encoding="utf-8")
    for st in ("intake", "research", "proposal", "script", "scene_plan"):
        checkpoint.write("0002", st, "completed", gated=st in ("proposal", "script", "scene_plan"), human_approved=True)

    def fake_assets(args, log, result_file=None):          # assets.sh: images failed at s03
        with open(result_file, "a", encoding="utf-8") as fh:
            fh.write(json.dumps({"tool": "tts", "ok": True}) + "\n")
            fh.write(json.dumps({"tool": "images", "ok": False, "kind": "tool_error", "message": "ảnh s03 lỗi (mflux exit 1)"}) + "\n")
        return 1

    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1")
    line = line_api.LineClient(None)
    r = Runner(store, line, "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=fake_assets)
    r.tick()
    assert store.get("0002")["state"] == "failed"
    sent = json.dumps(line.sent, ensure_ascii=False)
    assert "images: ảnh s03 lỗi (mflux exit 1)" in sent


def test_last_fail_line_and_argparse_errors_become_the_message(tmp_path: Path, monkeypatch):
    import argparse
    f = tmp_path / "r.jsonl"
    monkeypatch.setenv("STUDIO_RESULT", str(f))

    def says_why(argv):
        print("▶ đang làm")
        print("✘ Job 0007 không có stage nào đang chờ duyệt.")
        return 1

    def strict(argv):
        ap = argparse.ArgumentParser(prog="publish")
        ap.add_argument("job")
        ap.parse_args(argv)
        return 0

    assert result.run("stage", says_why, ["0007"]) == 1
    assert result.run("publish", strict, []) == 2
    assert result.run("stage", lambda a: 2, ["0007"], rc_kinds={2: "user_input"}) == 2
    a, b, c = result.read(f)
    assert a["kind"] == "tool_error" and a["message"] == "Job 0007 không có stage nào đang chờ duyệt."
    assert b["kind"] == "user_input" and "the following arguments are required" in b["message"]
    assert c["kind"] == "user_input"


def test_shell_scripts_report_their_own_failures(tmp_path: Path):
    """render.sh before any tool runs (no asset_manifest.json): the script itself writes the result line."""
    rf = tmp_path / "r.jsonl"
    (tmp_path / "jobs" / "9998").mkdir(parents=True)
    import os
    env = {**os.environ, "STUDIO_DATA_DIR": str(tmp_path / "jobs"), "STUDIO_RESULT": str(rf)}
    p = subprocess.run(["./scripts/render.sh", "9998"], cwd=PROJECT_ROOT, capture_output=True, text=True, env=env)
    assert p.returncode == 1
    (rec,) = result.read(rf)
    assert rec["tool"] == "render" and rec["job"] == "9998" and rec["kind"] == "missing_input" and "asset_manifest" in rec["message"]


def test_every_cli_entry_point_reports_a_result():
    """No `python -m` entry point of studio/ or gateway/ skips libs.platform.result (align_worker runs in the Whisper venv,
    services/bff/serve is the server)."""
    skip = {"align_worker.py", "beat_worker.py", "karaoke_pitch.py", "serve.py"}
    files = [p for p in [*(PROJECT_ROOT / "services").rglob("*.py"), *(PROJECT_ROOT / "libs").rglob("*.py")]
             if p.name not in skip and '__name__ == "__main__"' in p.read_text(encoding="utf-8")]
    missing = [str(p.relative_to(PROJECT_ROOT)) for p in files if "result.run(" not in p.read_text(encoding="utf-8")]
    assert files and not missing, missing


def test_wrote_is_relative_to_the_job_even_under_a_dated_data_dir(tmp_path: Path, monkeypatch):
    f = tmp_path / "r.jsonl"
    monkeypatch.setenv("STUDIO_RESULT", str(f))

    def w(argv):
        result.wrote("/mnt/d/Videos/2026/projects/0007/assets/music/music.wav")   # "2026" is not the job
        result.wrote("assets/voice/timings.json")                                   # already relative
        return 0
    result.run("music_cut", w, ["0007"])

    def no_job(argv):
        result.wrote("/data/2026/projects/0042/final.mp4")
        return 0
    result.run("x", no_job, [])
    a, b = result.read(f)
    assert a["wrote"] == ["assets/music/music.wav", "assets/voice/timings.json"]
    assert b["wrote"] == ["final.mp4"]                                               # no job given: the last 4-digit folder


def test_own_json_is_explicit(tmp_path: Path, monkeypatch, capsys):
    monkeypatch.setenv("STUDIO_RESULT", str(tmp_path / "r.jsonl"))
    seen = []

    def tool(argv):
        seen.append(list(argv))
        return 0
    result.run("publish", tool, ["post", "0042", "--json"], own_json=True)            # the tool's own --json reaches it
    result.run("edit", tool, ["0042", "--json"])                                     # ours: stripped, record on stdout
    assert seen == [["post", "0042", "--json"], ["0042"]]
    out = capsys.readouterr().out.strip().splitlines()
    assert json.loads(out[-1])["tool"] == "edit"


def test_runner_keeps_only_the_last_result_files(tmp_path: Path, monkeypatch):
    from services.notify import line_api
    from services.orchestrator import runner as R
    from services.orchestrator.store import Store
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(R, "RESULTS_KEEP", 3)
    res = tmp_path / "0002" / "build" / "results"
    res.mkdir(parents=True)
    for k in range(6):
        (res / f"2026010{k}-000000-x-1.jsonl").write_text("{}\n")
    r = R.Runner(Store(tmp_path / "studio.db"), line_api.LineClient(None), "https://x", "k",
                 claude=lambda p, t: None, script=lambda a, l: 0)
    r._run(["./scripts/render.sh", "0002"], tmp_path / "0002" / "build" / "runner.log")
    assert len(list(res.glob("*.jsonl"))) <= 3 and not (res / "20260100-000000-x-1.jsonl").exists()
