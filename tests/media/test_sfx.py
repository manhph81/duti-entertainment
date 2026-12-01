import shutil
from pathlib import Path

import pytest

from services.media import sfx

needs_ffmpeg = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")

CLIPS = [{"scene_id": "s01", "visual_type": "ai_image", "start_s": 0.0},
         {"scene_id": "s02", "visual_type": "ai_image", "start_s": 3.0},    # same section → swish
         {"scene_id": "s03", "visual_type": "ai_image", "start_s": 6.0},    # new section → whoosh
         {"scene_id": "s04", "visual_type": "text_card", "start_s": 6.5},   # card 0.5 s later → pop replaces the whoosh
         {"scene_id": "s05", "visual_type": "ai_image", "start_s": 9.0},
         {"scene_id": "s06", "visual_type": "ai_image", "start_s": 19.8}]   # too close to the end → none
SECTION = {"s01": "hook", "s02": "hook", "s03": "v1", "s04": "v1", "s05": "v2", "s06": "cta"}


def test_plan_places_one_sound_per_cut_with_rules():
    ev = sfx.plan(CLIPS, SECTION, 20.0, sfx.DEFAULTS)
    assert [(e["kind"], e["at_s"]) for e in ev] == [("swish", 3.0), ("pop", 6.5), ("whoosh", 9.0)]
    assert ev[0]["start_s"] == pytest.approx(3.0 - sfx.LEAD_S["swish"])      # the peak lands on the cut
    assert ev[1]["gain_db"] == sfx.DEFAULTS["gain_db"]["pop"]
    off = {**sfx.DEFAULTS, "scene_cuts": False, "cards": False}
    assert [e["kind"] for e in sfx.plan(CLIPS, SECTION, 20.0, off)] == ["whoosh", "whoosh"]
    assert sfx.plan(CLIPS, SECTION, 20.0, {**sfx.DEFAULTS, "enabled": False}) == []


@needs_ffmpeg
def test_builtin_sounds_are_made_and_your_file_wins(tmp_path: Path):
    made = sfx.make_builtin()
    assert set(made) == set(sfx.KINDS) and all(f.stat().st_size > 1000 for f in made.values())
    assert sfx.source("pop") == made["pop"]
    mine = sfx.LIB / "pop.mp3"
    shutil.copy(made["pop"], mine)                        # any audio file named pop.* in library/sfx/
    assert sfx.source("pop") == mine
    job = tmp_path / "0005"
    placed = sfx.place(job, [{"kind": "pop", "at_s": 1.0, "start_s": 1.0, "gain_db": -16.0},
                             {"kind": "whoosh", "at_s": 3.0, "start_s": 2.7, "gain_db": -20.0}])
    assert [p["file"] for p in placed] == ["assets/sfx/pop.mp3", "assets/sfx/whoosh.wav"]
    assert (job / "assets" / "sfx" / "pop.mp3").is_file()
    mine.unlink()
    assert sfx.place(job, [{"kind": "pop", "at_s": 1.0, "start_s": 1.0, "gain_db": -16.0}])[0]["file"] == "assets/sfx/pop.wav"
    assert not (job / "assets" / "sfx" / "pop.mp3").exists()                 # the old copy does not linger


def _media(job: Path, with_music: bool) -> dict:
    """A 2-second job: one picture, one text card, one voice section, sounds at the cut (+ music)."""
    import subprocess
    (job / "assets" / "images").mkdir(parents=True)
    (job / "assets" / "voice").mkdir(parents=True)
    ff = lambda *a: subprocess.run(["ffmpeg", "-v", "error", "-y", *a], check=True)   # noqa: E731
    ff("-f", "lavfi", "-i", "color=c=0x224466:s=288x512:d=1", "-frames:v", "1", str(job / "assets/images/s01.png"))
    ff("-f", "lavfi", "-i", "sine=f=330:d=1.8:r=24000", str(job / "assets/voice/hook.wav"))
    events = sfx.place(job, [{"kind": "pop", "at_s": 1.0, "start_s": 1.0, "gain_db": -16.0}])
    edit = {"fps": 30, "duration_s": 2.0,
            "clips": [{"scene_id": "s01", "visual_type": "ai_image", "file": "assets/images/s01.png", "start_s": 0.0, "end_s": 1.0, "motion": "zoom_in"},
                      {"scene_id": "s02", "visual_type": "text_card", "file": None, "start_s": 1.0, "end_s": 2.0, "motion": "none",
                       "card_big": "20%", "card_small": "thử"}],
            "subtitles": [{"text": "Xin chào", "start_s": 0.1, "end_s": 1.0, "highlight": []}], "headlines": [],
            "voice": [{"section_id": "hook", "file": "assets/voice/hook.wav", "start_s": 0.0, "duration_s": 1.8}],
            "music": None, "sfx": [{k: e[k] for k in ("kind", "file", "start_s", "gain_db")} for e in events]}
    if with_music:
        (job / "assets" / "music").mkdir(parents=True)
        ff("-f", "lavfi", "-i", "sine=f=220:d=3:r=48000", "-ac", "2", str(job / "assets/music/music.wav"))
        edit["music"] = {"file": "assets/music/music.wav", "gain_db": -12.0, "fade_out_s": 1.0}
    return edit


@needs_ffmpeg
@pytest.mark.parametrize("with_music", [True, False])
def test_render_mixes_sound_effects_with_and_without_music(tmp_path: Path, with_music):
    """The real ffmpeg graph of compose.final_pass: voice (+ ducked music) + sfx → 48 kHz stereo, right length."""
    import json
    import subprocess
    from services.media import compose
    job = tmp_path / "0009"
    edit = _media(job, with_music)
    build = job / "build"
    out = job / "final.mp4"
    compose.final_pass(job, edit, compose.concat(compose.build_clips(job, edit, build, 2.0), build), build, 2.0, out)
    probe = json.loads(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "stream=codec_type,channels,sample_rate:format=duration",
                                       "-of", "json", str(out)], capture_output=True, text=True, check=True).stdout)
    audio = next(s for s in probe["streams"] if s["codec_type"] == "audio")
    assert audio["channels"] == 2 and audio["sample_rate"] == "48000"
    assert abs(float(probe["format"]["duration"]) - 2.0) < 0.15
    graph = (build / "filter.txt").read_text(encoding="utf-8")
    assert "[fxall]" in graph and ("sidechaincompress" in graph) == with_music
