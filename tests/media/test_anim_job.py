"""Hoạt hình A4 (services/media/anim_job.py): a voice per character, compose, music ducked under the dialogue, report."""
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from libs.platform import PROJECT_ROOT
from services.media import anim_job as J

# library/music/ is gitignored (licensing): the music tests need the machine's track, skipped on a fresh clone / CI
LIB_TRACK = PROJECT_ROOT / "library" / "music" / "lofi-chillhop-dem-khuya_acestep-ai.wav"
needs_library_music = pytest.mark.skipif(not LIB_TRACK.is_file(), reason="needs the local music library (library/music/)")

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")

SCRIPT = {"title": "t", "duration_s": 4, "cast": [{"puppet": "niblet"}, {"puppet": "biscuit"}], "sections": [
    {"id": "l01", "kind": "hook", "start_s": 0, "end_s": 1.2, "who": "biscuit", "narration": "Ê Niblet!", "subtitle_text": "Ê Niblet!",
     "emotion": "surprised", "pose": "point"},
    {"id": "l02", "kind": "cta", "start_s": 1.4, "end_s": 2.6, "who": "niblet", "narration": "Chào cả nhà!", "subtitle_text": "Chào cả nhà!",
     "emotion": "happy", "pose": "wave"}]}
ANIM = {"width": 1080, "height": 1920, "scenes": [{"background": "burrow", "characters": [
    {"puppet": "niblet", "x": 0.3, "expression": "stuffed"}, {"puppet": "biscuit", "x": 0.72, "facing": "left"}], "lines": [
    {"section": "l01", "who": 1, "audio": "assets/voice/l01.wav", "text": "Ê Niblet!", "pose": "point", "expression": "surprised"},
    {"section": "l02", "who": 0, "audio": "assets/voice/l02.wav", "text": "Chào cả nhà!", "pose": "wave", "expression": "happy"}]}]}


def tone(path: Path, seconds: float = 1.0, f: int = 440) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f={f}:d={seconds}", "-ac", "1", str(path)], check=True)


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    d = tmp_path / "0201"
    d.mkdir()
    (d / "brief.json").write_text(json.dumps({"topic": "t", "audience": "a", "duration_s": 4, "platforms": ["tiktok"], "goal": "g",
                                              "pipeline": "animation", "cast": ["niblet", "biscuit"]}), encoding="utf-8")
    (d / "script.json").write_text(json.dumps(SCRIPT, ensure_ascii=False), encoding="utf-8")
    (d / "animation.json").write_text(json.dumps(ANIM, ensure_ascii=False), encoding="utf-8")
    return d


def fake_speak(log: list):
    def speak(text, voice, out):
        log.append((text, voice))
        tone(Path(out), 1.0)
    return speak


def test_each_line_is_read_by_its_characters_voice_and_only_again_when_it_changed(job):
    said: list = []
    r = J.voices("0201", speak=fake_speak(said), log=lambda m: None)
    assert r["read"] == 2 and said == [("Ê Niblet!", "Thùy Dung"), ("Chào cả nhà!", "Trúc Ly")]      # biscuit, niblet
    t = json.loads((job / "assets" / "voice" / "timings.json").read_text(encoding="utf-8"))
    assert t["voices"] == {"biscuit": "Thùy Dung", "niblet": "Trúc Ly"} and [s["who"] for s in t["sections"]] == ["biscuit", "niblet"]
    assert J.voices("0201", speak=fake_speak(said), log=lambda m: None)["read"] == 0                # nothing changed
    s = json.loads((job / "script.json").read_text(encoding="utf-8"))
    s["sections"][1]["narration"] = "Chào các bạn!"
    (job / "script.json").write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    assert [x["state"] for x in J.plan_voices(job, "vieneu")] == ["ok", "stale"]
    assert J.voices("0201", speak=fake_speak(said), log=lambda m: None)["read"] == 1


def test_the_job_page_sees_a_cartoons_voices_by_character(job):
    """Job 0056 (2026-12-09): the page checked every line against ONE voice (config tts.voice) and said 20/20 lines
    “cần đọc lại” right after the voices step read them in each character's voice."""
    from services.media import asset_status
    cfg = {"tts": {"provider": "vieneu", "voice": "Ngọc"}, "music": {"default_source": "file"}}
    assert asset_status.status("0201", cfg)["voice"]["missing"] == ["l01", "l02"]
    J.voices("0201", speak=fake_speak([]), log=lambda m: None)
    v = asset_status.status("0201", cfg)["voice"]
    assert (v["ok"], v["stale"], v["missing"]) == (["l01", "l02"], [], [])
    assert v["voice"] == "Thùy Dung, Trúc Ly" and v["made_with"]["voice"] == "Thùy Dung, Trúc Ly" and v["seconds"]
    s = json.loads((job / "script.json").read_text(encoding="utf-8"))
    s["sections"][1]["narration"] = "Chào các bạn!"                    # words changed: that line only
    (job / "script.json").write_text(json.dumps(s, ensure_ascii=False), encoding="utf-8")
    assert asset_status.status("0201", cfg)["todo"]["voice"] == ["l02"]


def test_compose_needs_the_voices_then_builds_the_page(job):
    with pytest.raises(J.JobError, match="voices"):
        J.compose("0201")
    for sid in ("l01", "l02"):
        tone(job / "assets" / "voice" / f"{sid}.wav", 1.0)
    r = J.compose("0201")
    page = (job / r["page"]).read_text(encoding="utf-8")
    assert r["page"] == "build/anim/index.html" and r["lines"] == 2 and "#s0c0 .fx-stuffed" in page   # Niblet starts with full cheeks


def test_the_subtitles_are_always_the_lines_the_voice_reads(job):
    """Job 0031: the scene plan kept the OLD script's words for its last scene — the voice read the new lines, the
    subtitles showed the old ones. The page now takes every subtitle from script.json."""
    for sid in ("l01", "l02"):
        tone(job / "assets" / "voice" / f"{sid}.wav", 1.0)
    anim = json.loads((job / "animation.json").read_text(encoding="utf-8"))
    anim["scenes"][0]["lines"][1]["text"] = "Tập sau nhé! Comment và follow để xem tiếp!"      # stale words of an older script
    (job / "animation.json").write_text(json.dumps(anim, ensure_ascii=False), encoding="utf-8")
    from services.qa import qa_animation as QA
    res = QA.plan_review(anim, json.loads((job / "script.json").read_text(encoding="utf-8")),
                         json.loads((job / "brief.json").read_text(encoding="utf-8")), job)
    assert any(i["rule"] == "lines" and "lời kịch bản" in i["message"] for i in res["issues"])
    r = J.compose("0201")
    page = (job / r["page"]).read_text(encoding="utf-8")
    assert r["text_from_script"] == ["l02"] and "Chào cả nhà!" in page and "Comment và follow" not in page
    built = json.loads((job / "build" / "anim" / "animation.json").read_text(encoding="utf-8"))
    assert built["scenes"][0]["lines"][1]["text"] == "Chào cả nhà!"
    assert "Comment" in (job / "animation.json").read_text(encoding="utf-8")          # the step's own file is left as it is


def test_a_plan_made_for_an_older_script_is_not_shown_to_the_model(job):
    import os
    import time as _t
    from services.creative import local_agent as la
    from services.orchestrator import job as jobcli
    spec = next(s for s in jobcli.pipeline("0201")["stages"] if s["name"] == "animation_plan")
    assert "BẢN HIỆN CÓ của animation.json" in la.build_prompt("0201", spec)        # a retry on its own plan: shown
    later = _t.time() + 5
    os.utime(job / "script.json", (later, later))                                 # the script was rewritten after it
    assert "BẢN HIỆN CÓ của animation.json" not in la.build_prompt("0201", spec)


@needs_library_music
def test_music_is_the_jobs_own_file_else_the_library(job):
    m = J.music_file("0201")
    lib = sorted(p.name for p in (PROJECT_ROOT / "library" / "music").iterdir() if p.suffix in J.MUSIC_EXT)
    assert m["source"] == "library" and m["name"] == lib[0] and m["licence"] == {"kind": "ai", "tool": "ACE-Step 1.5"}
    tone(job / "assets" / "music" / "music.wav", 2.0)
    assert J.music_file("0201")["source"] == "job"
    with pytest.raises(J.JobError, match="library/music"):
        J.music_file("0201", "../../etc/passwd.wav")


@needs_library_music
def test_finish_ducks_the_music_under_the_dialogue_at_minus_14_lufs(job):
    J.voices("0201", speak=fake_speak([]), log=lambda m: None)
    video = job / "build" / "anim" / "video.mp4"
    video.parent.mkdir(parents=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=orange:s=1080x1920:r=30:d=4",
                    "-f", "lavfi", "-i", "sine=f=300:d=4", "-af", "volume='0.5*gt(sin(2*PI*1*t),0)':eval=frame",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(video)], check=True)
    rep = J.finish("0201", render_elapsed_s=12.3, log=lambda m: None)
    assert (job / "final.mp4").is_file() and rep["render_elapsed_s"] == 12.3 and rep["width"] == 1080
    names = {c["name"]: c for c in rep["checks"]}
    assert names["Loudness −14 ±1.5 LUFS"]["pass"] and names["True peak ≤ −1 dBTP"]["pass"] and names["Độ phân giải 1080×1920"]["pass"]
    assert (job / "qa" / "sheet.jpg").is_file() and json.loads((job / "render_report.json").read_text(encoding="utf-8"))["file"] == "final.mp4"
    choice = json.loads((job / "assets" / "music" / "choice.json").read_text(encoding="utf-8"))
    assert choice["source"] == "file" and choice["ducking"] and choice["from"] == "library"
    from services.qa import captions
    parts, music = captions.ai_parts("0201")
    assert any("Biscuit: Thùy Dung" in p for p in parts) and any("hoạt hình 2D" in p for p in parts)
    assert music["licence"] == {"kind": "ai", "tool": "ACE-Step 1.5"}


def test_tasks_only_for_cartoon_jobs(job, tmp_path):
    from services.orchestrator import tasks as T
    assert T.KINDS["anim_voices"].build({"job": "0201", "force": "1"}).argv == ["./scripts/anim.sh", "voices", "0201", "--force"]
    assert T.KINDS["anim_render"].build({"job": "0201", "music": "a b.mp3"}).argv == ["./scripts/anim.sh", "job-render", "0201", "--music", "a b.mp3"]
    with pytest.raises(T.TaskError):
        T.KINDS["anim_render"].build({"job": "0201", "music": "../x.mp3"})
    (tmp_path / "0202").mkdir()
    (tmp_path / "0202" / "brief.json").write_text(json.dumps({"topic": "t"}), encoding="utf-8")
    with pytest.raises(T.TaskError, match="hoạt hình"):
        T.KINDS["anim_voices"].build({"job": "0202"})


def test_mix_pins_the_output_audio_format_for_older_ffmpeg():
    """Docker image = ffmpeg 5.1: without a last aformat it fails "Cannot select channel layout" (job 0008, 2026-12-07)."""
    for music in (None, Path("m.wav")):
        cmd = J.mix_command(Path("v.mp4"), music, Path("o.mp4"), 27.0)
        graph = cmd[cmd.index("-filter_complex") + 1]
        assert graph.endswith("aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[aout]")


def padded(path: Path, before: float, words: float, after: float) -> None:
    """A voice file as the TTS writes it: silence, the words (a tone), silence."""
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f=440:d={words}", "-ac", "1", "-ar", "48000",
                    "-af", f"adelay={int(before * 1000)},apad=pad_dur={after}", str(path)], check=True)


def test_the_silence_at_a_lines_start_and_end_is_cut_down():
    assert J.edge_cut([(0.0, 0.3), (1.3, None)], 1.8) == (0.25, 1.4)             # keep 0.05 s before, 0.10 s after
    assert J.edge_cut([(0.0, 0.3), (0.9, 1.0), (1.3, 1.8)], 1.8) == (0.25, 1.4)   # a pause inside the line stays
    assert J.edge_cut([(0.0, 0.06)], 1.0) is None                               # too little to cut
    assert J.edge_cut([(0.0, None)], 1.0) is None                               # nothing but silence: left alone
    assert J.edge_cut([], 1.0) is None


def test_a_new_voice_file_loses_its_long_silence(job):
    def speak(text, voice, out):
        padded(Path(out), 0.3, 1.0, 0.5)
    r = J.voices("0201", speak=speak, log=lambda m: None)
    t = json.loads((job / "assets" / "voice" / "timings.json").read_text(encoding="utf-8"))
    for s in t["sections"]:
        assert 1.1 <= s["duration_s"] <= 1.2, s                                 # 1.8 s → words + 0.05 + 0.10
    assert r["total_voice_s"] == pytest.approx(sum(s["duration_s"] for s in t["sections"]), abs=0.01)
    rate = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=sample_rate", "-of", "default=nw=1:nk=1",
                           str(job / "assets" / "voice" / "l01.wav")], capture_output=True, text=True).stdout.strip()
    assert rate == "48000"
    assert J.trim_edges(job / "assets" / "voice" / "l01.wav") == 0.0           # once is enough
