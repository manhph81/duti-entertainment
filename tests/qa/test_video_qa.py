import json
import shutil
import subprocess
from pathlib import Path

import pytest

from services.qa import video_qa

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")


def test_parse_intervals_closes_open_ones():
    log = ("[blackdetect @ 0x1] black_start:2 black_end:3.04 black_duration:1.04\n"
           "[freezedetect @ 0x2] lavfi.freezedetect.freeze_start: 3.1\n"
           "[freezedetect @ 0x2] lavfi.freezedetect.freeze_end: 7.0\n"
           "[silencedetect @ 0x3] silence_start: -0.01\n[silencedetect @ 0x3] silence_end: 0.5 | silence_duration: 0.5\n"
           "[silencedetect @ 0x3] silence_start: 9.2\n")
    got = video_qa.parse_intervals(log, 10.0)
    assert got["black"] == [(2.0, 3.04)]
    assert got["freeze"] == [(3.1, 7.0)]
    assert got["silence"] == [(0.0, 0.5), (9.2, 10.0)]          # still silent at the end → closes at the duration


def _bad_video(path: Path) -> None:
    """10 s: moving 0–2 · BLACK 2–3 · static blue 3–7 · moving 7–10; sound 0–3 · SILENT 3–5.5 · sound 5.5–10."""
    vid = ("testsrc2=s=320x568:r=30:d=2[a];color=black:s=320x568:r=30:d=1[b];color=blue:s=320x568:r=30:d=4[c];"
           "testsrc2=s=320x568:r=30:d=3[d];[a][b][c][d]concat=n=4:v=1:a=0,format=yuv420p[v];"
           "sine=f=440:d=3[s1];anullsrc=r=48000:cl=stereo:d=2.5[s2];sine=f=440:d=4.5[s3];"
           "[s1]aformat=sample_rates=48000:channel_layouts=stereo[t1];[s3]aformat=sample_rates=48000:channel_layouts=stereo[t3];"
           # asetnsamples: frames of 1024 for AAC — ffmpeg 5.1 (Docker image) does not re-chunk a filter_complex output
           # and refuses the short frame at each joint ("Error submitting audio frame to the encoder")
           "[t1][s2][t3]concat=n=3:v=0:a=1,asetnsamples=n=1024[au]")
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-filter_complex", vid, "-map", "[v]", "-map", "[au]",
                    "-c:v", "libx264", "-c:a", "aac", "-movflags", "+faststart", str(path)], check=True)


CLIPS = [{"scene_id": "s01", "visual_type": "ai_image", "start_s": 0.0, "end_s": 3.0},
         {"scene_id": "s02", "visual_type": "ai_image", "start_s": 3.0, "end_s": 7.0},
         {"scene_id": "s03", "visual_type": "ai_image", "start_s": 7.0, "end_s": 10.0}]


@needs_ffmpeg
def test_finds_black_silence_freeze_with_scene(tmp_path: Path):
    v = tmp_path / "bad.mp4"
    _bad_video(v)
    res = {c["name"].split(" ≥")[0].split(" >")[0]: c for c in video_qa.checks(v, 10.0, CLIPS)}
    assert not res["Không có khung đen"]["pass"] and "(s01)" in res["Không có khung đen"]["value"]
    assert not res["Không mất tiếng"]["pass"] and "(s02)" in res["Không mất tiếng"]["value"]
    frozen = res["Hình không đứng yên"]
    assert frozen["pass"] and frozen["warn"] and "(s02)" in frozen["value"]   # a note, not a failure
    assert res["Định dạng đăng TikTok · Reels · Shorts"]["pass"]

    cards = [dict(c, visual_type="text_card") if c["scene_id"] == "s02" else c for c in CLIPS]
    assert not [c for c in video_qa.checks(v, 10.0, cards) if c.get("warn")]  # a still text card is on purpose

    sheet = video_qa.contact_sheet(v, 10.0, tmp_path / "qa" / "sheet.jpg")
    assert sheet.is_file() and sheet.stat().st_size > 1000


@needs_ffmpeg
def test_format_check_needs_faststart(tmp_path: Path):
    v = tmp_path / "slow.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=160x284:d=1", "-f", "lavfi",
                    "-i", "sine=d=1", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", str(v)], check=True)
    assert video_qa.mp4_top_boxes(v).index("mdat") < video_qa.mp4_top_boxes(v).index("moov")
    fmt = next(c for c in video_qa.checks(v, 1.0, []) if c["name"].startswith("Định dạng"))
    assert not fmt["pass"] and "KHÔNG faststart" in fmt["value"]


def test_failed_video_qa_offers_accept(tmp_path: Path, monkeypatch):
    from services.orchestrator import fixes
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job = tmp_path / "0009"
    job.mkdir()
    (job / "brief.json").write_text(json.dumps({"duration_s": 60}), encoding="utf-8")
    (job / "render_report.json").write_text(json.dumps({"passed": False, "duration_s": 60.0, "checks": [
        {"name": "Thời lượng 54–66s", "pass": True, "value": "60s"},
        {"name": "Không có khung đen ≥ 0.5s", "pass": False, "value": "12.0–13.0s (s04)"}]}), encoding="utf-8")
    opts = fixes.options("0009", "compose", "qa_failed")
    assert [o["id"] for o in opts] == ["accept"] and "s04" in opts[0]["effect"]


@needs_ffmpeg
def test_dark_night_picture_is_not_a_black_frame(tmp_path: Path):
    """Moody night looks (deep teal, one small warm light) are pictures, not holes — only true black blocks the render."""
    v = tmp_path / "night.mp4"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i",
                    "color=c=0x0a1418:s=320x568:r=30:d=2,drawbox=x=120:y=180:w=40:h=40:color=0xF2A541:t=fill,noise=alls=6:allf=t",
                    "-f", "lavfi", "-i", "sine=f=440:d=2", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
                    "-movflags", "+faststart", str(v)], check=True)
    clips = [{"scene_id": "s01", "visual_type": "ai_image", "start_s": 0.0, "end_s": 2.0}]
    black = next(c for c in video_qa.checks(v, 2.0, clips) if c["name"].startswith("Không có khung đen"))
    assert black["pass"], black["value"]
