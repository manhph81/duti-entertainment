from pathlib import Path

from libs.platform.env import read_dotenv
from services.media.images import command, seed_for
from services.media.stock import pick_file


def test_read_dotenv(tmp_path: Path):
    f = tmp_path / ".env"
    f.write_text("# c\nPEXELS_API_KEY='abc'\nEMPTY=\nNOEQ\nHF_TOKEN=\"x=y\"\n", encoding="utf-8")
    assert read_dotenv(f) == {"PEXELS_API_KEY": "abc", "EMPTY": "", "HF_TOKEN": "x=y"}


def test_seed_is_stable_and_per_scene():
    assert seed_for("0001", "s01") == seed_for("0001", "s01")
    assert seed_for("0001", "s01") != seed_for("0001", "s02")


def test_image_command_is_list_without_shell():
    cmd = command("a prompt; rm -rf /", 1, "out.png")
    assert "a prompt; rm -rf /" in cmd and "out.png" in cmd
    assert "--compute-precision" in cmd and "--low-ram" not in cmd


def test_image_command_flags_per_platform():
    linux = command("p", 1, "o.png", macos=False, low_ram=True)
    assert "--compute-precision" not in linux and "--low-ram" in linux


def _vid(vid, dur, *files):
    return {"id": vid, "duration": dur,
            "video_files": [{"width": w, "height": h, "file_type": "video/mp4", "link": f"{vid}-{h}"} for w, h in files]}


def test_pick_file_prefers_portrait_near_1920_and_long_enough():
    videos = [
        _vid(1, 3, (1080, 1920)),                 # too short
        _vid(2, 10, (1920, 1080), (720, 1280)),   # landscape ignored, 1280 portrait ok
        _vid(3, 12, (1080, 1920), (2160, 3840)),  # exact 1920 best
    ]
    video, file = pick_file(videos, min_duration=5)
    assert (video["id"], file["height"]) == (3, 1920)


def test_pick_file_none_when_nothing_fits():
    assert pick_file([_vid(1, 2, (1080, 1920))], min_duration=5) is None


def test_music_parse_time():
    import pytest

    from services.media.music_cut import parse_time
    assert parse_time("90") == 90 and parse_time("12.5") == 12.5
    assert parse_time("1:30") == 90 and parse_time("1:02:03") == 3723
    assert parse_time("1m30s") == 90 and parse_time("45s") == 45 and parse_time("2m") == 120
    with pytest.raises(ValueError):
        parse_time("abc")


def test_music_loops_when_shorter_than_video(tmp_path, monkeypatch):
    """A 12 s cut, a 30 s video → 12 + 3 × (12 − 2) = 42 s ≥ 33, trimmed to 30 + 3 s; --no-loop keeps it short (exit 2)."""
    import json
    import shutil
    import subprocess

    import pytest

    from libs.platform.env import ffprobe
    from services.media import music_cut
    if not shutil.which("ffmpeg"):
        pytest.skip("ffmpeg")
    assert music_cut.loop_plan(58, 61, 2) == (2, 2) and music_cut.loop_plan(58, 50, 2) == (1, 0.0)
    assert music_cut.loop_plan(12, 33, 2) == (4, 2) and music_cut.loop_plan(9, 40, 6)[1] == 3       # fade ≤ a third
    assert music_cut.loop_plan(4, 30, 2) == (1, 0.0)                                                 # too short to loop
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job = tmp_path / "0001"
    (job / "assets" / "music").mkdir(parents=True)
    (job / "edit_decisions.json").write_text(json.dumps({"duration_s": 30}))
    src = tmp_path / "tone.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-f", "lavfi", "-i", "sine=frequency=440:duration=12", str(src)], check=True)
    assert music_cut.main(["0001", "--src", str(src)]) == 0
    out = job / "assets" / "music" / "music.wav"
    info = json.loads((job / "assets" / "music" / "music.json").read_text())
    assert abs(ffprobe(out)["duration"] - 33) < 0.2 and info["loops"] == 4 and info["cut_s"] == 12 and info["crossfade_s"] == 2
    assert music_cut.main(["0001", "--src", str(src), "--no-loop"]) == 2
    assert abs(ffprobe(out)["duration"] - 12) < 0.2 and json.loads((job / "assets" / "music" / "music.json").read_text())["loops"] == 1
