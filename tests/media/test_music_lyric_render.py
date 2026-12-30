"""music-lyric render (ADR-0065): render_report.json is MEASURED on the file — a bad video never says passed."""
import json
import shutil
import subprocess

import pytest

from libs.contracts.schemas import validate
from libs.platform.platform import has_ffmpeg_filter
from services.media import lyric_styles, music_lyric as M

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")
needs_libass = pytest.mark.skipif(not has_ffmpeg_filter("ass"), reason="ffmpeg with libass")
SIZE = (180, 320)
TONE = "sine=f=440:d=5"


def _ff(*args):
    subprocess.run(["ffmpeg", "-y", "-v", "error", *map(str, args)], check=True)


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(lyric_styles, "SIZES", {"9:16": SIZE})
    j = tmp_path / "0001"
    (j / "assets/source").mkdir(parents=True)
    (j / "assets/voice").mkdir()
    ml = {"bg_kind": "upload_video", "audio_kind": "upload", "lyric_style": "pop_center", "licence": "mine", "overlay_dim": 0}
    (j / "brief.json").write_text(json.dumps({"pipeline": "music-lyric", "aspect": "9:16", "music_lyric": ml}), encoding="utf-8")
    (j / "source.json").write_text(json.dumps({"bg_type": "video", "bg_file": "assets/source/bg.mp4", "audio_file": "assets/source/a.wav",
                                               "duration_s": 5.0}), encoding="utf-8")
    line = {"start": 1.0, "end": 3.0, "text": "Màn đêm", "words": [{"w": "Màn", "start": 1.0, "end": 2.0}, {"w": "đêm", "start": 2.0, "end": 3.0}]}
    (j / "assets/voice/words.json").write_text(json.dumps({"lines": [line]}), encoding="utf-8")
    return j


def _made_by_ffmpeg(job, monkeypatch, sound: str):
    """The render without libass: ffmpeg's command is replaced by a clip with `sound`, the report is the real one."""
    monkeypatch.setattr(M, "has_ffmpeg_filter", lambda name: True)
    _ff("-f", "lavfi", "-i", "testsrc=size=180x320:rate=30:d=5", job / "assets/source/bg.mp4")
    _ff("-f", "lavfi", "-i", TONE, job / "assets/source/a.wav")
    monkeypatch.setattr(M, "_run", lambda cmd: _ff(
        "-f", "lavfi", "-i", "testsrc=size=180x320:rate=30:d=5", "-f", "lavfi", "-i", sound, "-pix_fmt", "yuv420p", "-c:a", "aac",
        "-ar", "48000", "-movflags", "+faststart", job / "final.mp4"))


@needs_ffmpeg
def test_a_silent_video_fails_its_qa_and_the_tool_says_so(job, monkeypatch, capsys):
    _made_by_ffmpeg(job, monkeypatch, "anullsrc=r=48000:cl=stereo:d=5")
    assert M.main(["render", "0001"]) == 1
    assert "✘ QA video chưa đạt" in capsys.readouterr().out
    rep = json.loads((job / "render_report.json").read_text(encoding="utf-8"))
    bad = [c["name"] for c in rep["checks"] if not c["pass"]]
    assert rep["passed"] is False and "Loudness −14 ±1.5 LUFS" in bad and any(n.startswith("Không mất tiếng") for n in bad)


@needs_ffmpeg
def test_the_report_holds_what_was_measured(job, monkeypatch):
    _made_by_ffmpeg(job, monkeypatch, f"{TONE},loudnorm=I=-14:TP=-1.5:LRA=11")
    rep = M.render("0001")
    validate("render_report", rep)
    named = {c["name"]: c for c in rep["checks"]}
    assert rep["passed"], [c for c in rep["checks"] if not c["pass"]]
    assert named["Thời lượng = bài nhạc ± 1 s (5.0 s)"]["pass"] and (rep["width"], rep["height"]) == SIZE
    assert named["Lyric đốt vào hình (libass)"]["value"] == "1 dòng · pop_center"
    assert "qa/sheet.jpg" in rep["frames"] and (job / "qa/hook.jpg").is_file()


@needs_ffmpeg
def test_a_video_without_any_lyric_line_does_not_pass(job, monkeypatch):
    _made_by_ffmpeg(job, monkeypatch, f"{TONE},loudnorm=I=-14:TP=-1.5:LRA=11")
    (job / "assets/voice/words.json").write_text('{"lines": []}', encoding="utf-8")
    rep = M.render("0001")
    assert not rep["passed"] and [c["name"] for c in rep["checks"] if not c["pass"]] == ["Lyric đốt vào hình (libass)"]


def test_without_libass_the_reason_is_told(job, monkeypatch):
    monkeypatch.setattr(M, "has_ffmpeg_filter", lambda name: False)
    with pytest.raises(M.MusicLyricRunError, match="libass"):
        M.render("0001")


@needs_ffmpeg
def test_a_picture_that_stops_before_the_song_fails(job, monkeypatch):
    _made_by_ffmpeg(job, monkeypatch, TONE)
    monkeypatch.setattr(M, "_run", lambda cmd: _ff(
        "-f", "lavfi", "-i", "testsrc=size=180x320:rate=30:d=2", "-f", "lavfi", "-i", f"{TONE},loudnorm=I=-14:TP=-1.5:LRA=11",
        "-pix_fmt", "yuv420p", "-c:a", "aac", "-ar", "48000", "-movflags", "+faststart", job / "final.mp4"))
    rep = M.render("0001")
    assert not rep["passed"] and [c["name"] for c in rep["checks"] if not c["pass"]] == ["Hình chạy hết bài nhạc"]


@needs_ffmpeg
@needs_libass
@pytest.mark.parametrize("bg", ["long", "short", "part", "image", "still"])
def test_a_real_render_passes(job, bg):
    """long / short than the song · a chosen part of the video looped · one picture, moving or not."""
    src = json.loads((job / "source.json").read_text(encoding="utf-8"))
    brief = json.loads((job / "brief.json").read_text(encoding="utf-8"))
    if bg in ("image", "still"):
        src.update(bg_type="image", bg_file="assets/source/bg.png")
        brief["music_lyric"]["ken_burns"] = bg == "image"
        _ff("-f", "lavfi", "-i", "testsrc=size=360x640", "-frames:v", "1", job / "assets/source/bg.png")
    else:
        length = {"long": 8, "short": 2, "part": 4}[bg]
        if bg == "part":
            brief["music_lyric"].update(start_s=1.0, end_s=2.5)
        _ff("-f", "lavfi", "-i", f"testsrc=size=320x180:rate=30:d={length}", "-pix_fmt", "yuv420p", job / "assets/source/bg.mp4")
    _ff("-f", "lavfi", "-i", TONE, "-ar", "48000", job / "assets/source/a.wav")
    (job / "source.json").write_text(json.dumps(src), encoding="utf-8")
    (job / "brief.json").write_text(json.dumps(brief), encoding="utf-8")
    rep = M.render("0001")
    assert rep["passed"], [c for c in rep["checks"] if not c["pass"]]
    assert M._picture_s(job / "final.mp4") == pytest.approx(5.0, abs=0.1)
