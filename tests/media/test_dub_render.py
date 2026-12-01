"""Lồng tiếng truyện D3 (ADR-0059): the render — loop / cut the source, frame it, karaoke from the voice's syllables, mix.
Real ffmpeg on 3-second lavfi clips at a small frame size; the karaoke / plans are checked as pure functions."""
import json
import shutil
import subprocess
import wave
from pathlib import Path

import pytest

from libs.contracts.schemas import validate
from libs.platform.platform import has_ffmpeg_filter
from services.media import dub_render as R

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")


# ---------------------------------------------------------------- plans
def test_plan_fit_cuts_a_long_video_and_loops_a_short_one():
    assert R.plan_fit(600, 540) == {"mode": "cut", "loops": 1, "clip_s": 600}
    p = R.plan_fit(180, 540)
    assert p["mode"] == "loop" and p["loops"] == 4                     # 0.5 + 4 × 179.5 ≥ 540, 3 passes would not
    assert R.XFADE_S + p["loops"] * p["unit_s"] >= 540 > R.XFADE_S + (p["loops"] - 1) * p["unit_s"]
    assert R.plan_fit(540, 540)["mode"] == "cut"
    with pytest.raises(R.RenderError):
        R.plan_fit(1.2, 60)


def test_fit_filter_blurs_or_crops_only_when_the_shape_differs():
    assert R.fit_filter(1920, 1080, (1920, 1080), "blur") == "scale=1920:1080:force_original_aspect_ratio=increase,crop=1920:1080,setsar=1"
    blur = R.fit_filter(1920, 1080, (1080, 1920), "blur")
    assert "boxblur" in blur and "overlay=(W-w)/2:(H-h)/2" in blur
    assert "boxblur" not in R.fit_filter(1920, 1080, (1080, 1920), "crop")


def test_timeline_puts_each_line_after_the_one_before_and_its_pause():
    script = {"sections": [{"id": "p01-01", "narration": "a"}, {"id": "p01-02", "narration": "b"}, {"id": "p02-01", "narration": "c"}]}
    timings = {"sections": [{"section_id": s, "file": f"assets/voice/{s}.wav", "duration_s": 2.0} for s in ("p01-01", "p01-02", "p02-01")]}
    lines = {"lines": [{"id": "p01-01", "pause_after_s": 0.25}, {"id": "p01-02", "pause_after_s": 0.7}, {"id": "p02-01", "pause_after_s": 0}]}
    tl = R.timeline(script, timings, lines)
    assert [x["start"] for x in tl] == [1.0, 3.25, 5.95]
    assert R.total_s(tl) == 8.95                                         # 1 s + 6 s voice + 0.95 s pauses + 1 s
    with pytest.raises(R.RenderError):
        R.timeline(script, {"sections": timings["sections"][:2]}, lines)


# ---------------------------------------------------------------- karaoke
def test_digits_shown_take_the_syllables_they_are_read_with():
    syl = [(i * 0.2, i * 0.2 + 0.2) for i in range(5)]                  # "thức đến hai giờ sáng" heard
    ws = R.word_times("thức đến 2 giờ sáng.", "thức đến hai giờ sáng.", syl, 1.0)
    assert [w["w"] for w in ws] == ["thức", "đến", "2", "giờ", "sáng."]
    assert [round(w["start"], 2) for w in ws] == [0.0, 0.2, 0.4, 0.6, 0.8]
    ws = R.word_times("năm 2026", "năm hai nghìn không trăm hai mươi sáu", [(i * 0.1, i * 0.1 + 0.1) for i in range(8)], 1.0)
    assert ws[1] == {"w": "2026", "start": 0.1, "end": pytest.approx(0.8)}        # 7 syllables read
    dash = R.word_times("Group - chuyên", "Group - chuyên", None, 2.0)  # "-" is read as nothing: rides on "Group"
    assert [w["w"] for w in dash] == ["Group -", "chuyên"]


def test_without_whisper_the_words_are_spread_over_the_voice():
    ws = R.word_times("một hai ba bốn", "một hai ba bốn", None, 2.0)
    assert [w["start"] for w in ws] == [0.0, 0.5, 1.0, 1.5] and ws[-1]["end"] == 2.0


def test_events_are_short_never_overlap_and_ass_colours_each_word():
    tl = [{"id": "a", "start": 1.0, "dur": 6.0, "subtitle": "Lâm Duệ và An Nhiên đã từng yêu nhau ba năm đắm say, rồi một ngày kia mọi thứ đổi khác hẳn.", "narration": "x"},
          {"id": "b", "start": 7.2, "dur": 1.0, "subtitle": "Hết.", "narration": "hết"}]
    evs = R.events(tl, {}, "9:16")
    assert len(evs) == 3 and all(len(e["text"]) <= 2 * R.STYLE["9:16"]["line_chars"] for e in evs)
    assert all(a["end"] <= b["start"] for a, b in zip(evs, evs[1:]))
    assert evs[0]["start"] == pytest.approx(1.0 - R.LEAD_IN_S) and evs[-1]["text"] == "Hết."
    text = R.ass(evs, "9:16", (1080, 1920), "DejaVu Sans")
    assert "PlayResY: 1920" in text and f"{R.AMBER},{R.WHITE}" in text
    assert "Dialogue: 0,0:00:00.85," in text and "{\\k15}{\\kf" in text and "{\\kf" in text.splitlines()[-1]
    srt = R.srt(evs)
    assert srt.startswith("1\n00:00:00,850 --> ") and "Hết." in srt


# ---------------------------------------------------------------- the real render (small frame)
def _lavfi(out: Path, args: list[str]) -> None:
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", *args, str(out)], check=True)


def _voice(path: Path, seconds: float) -> None:
    _lavfi(path, ["-f", "lavfi", "-i", f"sine=f=220:d={seconds}", "-ac", "1", "-ar", "24000", "-c:a", "pcm_s16le"])


@pytest.fixture
def job(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(R, "SIZES", {"9:16": (180, 320), "16:9": (320, 180)})
    j = tmp_path / "0001"
    brief = {"topic": "Truyện thử", "audience": "x", "duration_s": 15, "platforms": ["tiktok"], "goal": "x",
             "pipeline": "story-dub", "aspect": "9:16", "dub": {"video_id": "dQw4w9WgXcQ", "licence": "mine"}}
    j.mkdir()
    (j / "brief.json").write_text(json.dumps(brief), encoding="utf-8")
    _lavfi(j / "assets/source/video.mp4", ["-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:d=3", "-c:v", "libx264", "-pix_fmt", "yuv420p"])
    _lavfi(j / "assets/source/bed.wav", ["-f", "lavfi", "-i", "anoisesrc=d=3:a=0.2", "-ac", "2", "-ar", "44100"])
    (j / "source.json").write_text(json.dumps({
        "beat_id": "20261209-101500-ab12", "title": "t", "separator": {"key": "demucs"}, "made_at": "x",
        "video": {"file": "assets/source/video.mp4", "duration_s": 3.0, "width": 320, "height": 180},
        "bed": {"file": "assets/source/bed.wav", "duration_s": 3.0}}), encoding="utf-8")
    secs = [("p01-01", "Một hai ba bốn năm.", 2.0), ("p01-02", "Sáu bảy 8 chín.", 1.5)]
    (j / "script.json").write_text(json.dumps({"title": "t", "duration_s": 4, "sections": [
        {"id": i, "kind": "value", "start_s": 0, "end_s": 1, "narration": t.replace("8", "tám"), "subtitle_text": t} for i, t, _ in secs]}),
        encoding="utf-8")
    for i, _, d in secs:
        _voice(j / f"assets/voice/{i}.wav", d)
    (j / "assets/voice/timings.json").write_text(json.dumps({"sections": [
        {"section_id": i, "file": f"assets/voice/{i}.wav", "duration_s": d} for i, _, d in secs]}), encoding="utf-8")
    (j / "lines.json").write_text(json.dumps({"story_sha": "0" * 64, "lines": [
        {"id": "p01-01", "para": 1, "syllables": 5, "pause_after_s": 0.25}, {"id": "p01-02", "para": 1, "syllables": 4, "pause_after_s": 0}]}),
        encoding="utf-8")
    return j


@needs_ffmpeg
def test_a_short_video_is_looped_under_the_whole_story(job):
    rep = R.render("0001", log=lambda *_: None)
    validate("render_report", rep)
    need = 1.0 + 2.0 + 0.25 + 1.5 + 1.0
    assert abs(rep["duration_s"] - need) <= 0.2 and (rep["width"], rep["height"]) == (180, 320)
    named = {c["name"]: c for c in rep["checks"]}
    assert named["Lặp video"]["value"] == "3 vòng"                       # 0.5 + 3 × 2.5 ≥ 5.75
    assert named["Chữ khớp giọng (Whisper)"]["value"] == "0/2 câu" and named["Chữ khớp giọng (Whisper)"].get("warn")
    assert abs(rep["integrated_lufs"] + 14) <= 1.5
    srt = (job / "build/dub/subs.srt").read_text(encoding="utf-8")
    assert "Sáu bảy 8 chín." in srt                                      # the story's own digits on screen
    with wave.open(str(job / "build/dub/voice.wav")) as w:
        assert abs(w.getnframes() / w.getframerate() - need) < 0.01
    if has_ffmpeg_filter("subtitles"):
        assert named["Phụ đề karaoke (libass)"]["pass"] and "\\kf" in (job / "build/dub/subs.ass").read_text(encoding="utf-8")
    assert not (job / "build/dub/unit.mkv").exists() and (job / "final.mp4").is_file()


@needs_ffmpeg
def test_a_long_enough_video_is_cut_and_16x9_crop_has_its_frame(job):
    b = json.loads((job / "brief.json").read_text())
    b["aspect"], b["dub"] = "16:9", {**b["dub"], "fit_mode": "crop", "subtitles": False, "music_db": -18}
    (job / "brief.json").write_text(json.dumps(b), encoding="utf-8")
    s = json.loads((job / "script.json").read_text())
    s["sections"] = s["sections"][:1]                                    # 1 + 2 + 1 = 4 s < 3 s clip? no: make the clip longer
    (job / "script.json").write_text(json.dumps(s), encoding="utf-8")
    _lavfi(job / "assets/source/video.mp4", ["-f", "lavfi", "-i", "testsrc=size=320x180:rate=25:d=6", "-c:v", "libx264", "-pix_fmt", "yuv420p"])
    _lavfi(job / "assets/source/bed.wav", ["-f", "lavfi", "-i", "anoisesrc=d=6:a=0.2", "-ac", "2", "-ar", "44100"])
    src = json.loads((job / "source.json").read_text())
    src["video"]["duration_s"] = src["bed"]["duration_s"] = 6.0
    (job / "source.json").write_text(json.dumps(src), encoding="utf-8")
    rep = R.render("0001", log=lambda *_: None)
    named = {c["name"]: c for c in rep["checks"]}
    assert named["Lặp video"]["value"] == "không lặp (cắt)" and "Phụ đề karaoke (libass)" not in named
    assert (rep["width"], rep["height"]) == (320, 180) and abs(rep["duration_s"] - 4.0) <= 0.2
    assert not (job / "build/dub/subs.ass").exists() and (job / "build/dub/subs.srt").is_file()


def test_render_refuses_a_job_without_voices(job):
    (job / "assets/voice/timings.json").unlink()
    with pytest.raises(R.RenderError, match="timings.json"):
        R.render("0001", log=lambda *_: None)


# ---------------------------------------------------------------- ADR-0061: a library track instead of the video's sound
def test_music_cmd_cuts_a_long_track_cross_fades_a_short_one_and_hard_loops_a_tiny_one(tmp_path):
    t, out = tmp_path / "a.mp3", tmp_path / "m.wav"
    assert "acrossfade" not in " ".join(R.music_cmd(t, 120.0, 60.0, out))
    three = R.music_cmd(t, 30.0, 70.0, out)                              # 30 + 2 × 28 = 86 ≥ 70 → 3 passes, 2 seams
    assert three.count("-i") == 3 and " ".join(three).count("acrossfade=d=2") == 2
    tiny = R.music_cmd(t, 3.0, 600.0, out)                               # ≤ 2 × the cross-fade: looped as is
    assert "-stream_loop" in tiny and "acrossfade" not in " ".join(tiny)


@needs_ffmpeg
def test_library_music_drops_the_videos_sound_and_says_which_track(job, tmp_path, monkeypatch):
    lib = tmp_path / "lib"
    _lavfi(lib / "nhac-thu.wav", ["-f", "lavfi", "-i", "sine=f=440:d=4.5", "-ac", "2", "-ar", "44100"])
    monkeypatch.setenv("STUDIO_MUSIC_DIR", str(lib))
    b = json.loads((job / "brief.json").read_text())
    b["dub"] = {**b["dub"], "music": "library", "music_track": "nhac-thu.wav"}
    (job / "brief.json").write_text(json.dumps(b), encoding="utf-8")
    src = json.loads((job / "source.json").read_text())
    for k in ("bed", "separator"):
        src.pop(k)
    (job / "source.json").write_text(json.dumps({**src, "music": "library"}), encoding="utf-8")
    validate("source", json.loads((job / "source.json").read_text()))
    (job / "assets/source/bed.wav").unlink()
    rep = R.render("0001", log=lambda *_: None)
    named = {c["name"]: c for c in rep["checks"]}
    assert named["Nhạc nền"]["value"] == "thư viện · nhac-thu.wav" and named["Lặp video"]["value"] == "3 vòng"
    assert abs(rep["duration_s"] - 5.75) <= 0.2 and abs(rep["integrated_lufs"] + 14) <= 1.5
    choice = json.loads((job / "assets/music/choice.json").read_text())
    assert choice["from"] == "library" and choice["name"] == "nhac-thu.wav" and choice["source"] == "file"
    assert not (job / "build/dub/music.wav").exists()


def test_library_music_with_a_track_not_in_the_library_is_refused(job, tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_MUSIC_DIR", str(tmp_path / "empty"))
    b = json.loads((job / "brief.json").read_text())
    b["dub"] = {**b["dub"], "music": "library", "music_track": "khong-co.mp3"}
    (job / "brief.json").write_text(json.dumps(b), encoding="utf-8")
    with pytest.raises(R.RenderError, match="khong-co.mp3"):
        R.render("0001", log=lambda *_: None)
