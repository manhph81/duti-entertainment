"""More than one background track: a cartoon takes the library track used least (anim_job.least_used), and ACE-Step
writes a track straight into the library (services.media.music --library)."""
import json
from pathlib import Path

import pytest

from services.media import anim_job as J
from services.media import music as M


def _used(root: Path, job: str, name: str) -> None:
    d = root / job / "assets" / "music"
    d.mkdir(parents=True)
    (d / "choice.json").write_text(json.dumps({"source": "file", "name": name, "from": "library"}), encoding="utf-8")


def test_a_cartoon_takes_the_library_track_used_least(tmp_path):
    lib = [tmp_path / "lib" / n for n in ("a-lofi.wav", "b-ukulele.wav", "c-marimba.wav")]
    job = tmp_path / "data" / "0060"
    job.mkdir(parents=True)
    assert J.least_used(lib, job).name == "a-lofi.wav"                     # nothing used yet: the first by name
    for j in ("0050", "0051", "0052"):
        _used(tmp_path / "data", j, "a-lofi.wav")
    _used(tmp_path / "data", "0053", "b-ukulele.wav")
    assert J.least_used(lib, job).name == "c-marimba.wav"
    _used(tmp_path / "data", "0054", "c-marimba.wav")
    assert J.least_used(lib, job).name == "b-ukulele.wav"                  # ties → by name
    _used(tmp_path / "data", "0060", "b-ukulele.wav")                      # the job's own choice does not count
    assert J.least_used(lib, job).name == "b-ukulele.wav"
    (tmp_path / "data" / "0055" / "assets" / "music").mkdir(parents=True)
    (tmp_path / "data" / "0055" / "assets" / "music" / "choice.json").write_text("{", encoding="utf-8")   # broken: skipped
    assert J.least_used(lib, job).name == "b-ukulele.wav"


def test_ace_step_writes_a_track_into_the_library(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_MUSIC_DIR", str(tmp_path / "music"))
    seen = {}

    def fake_generate(caption, duration, out_dir, seed=42):
        seen.update(caption=caption, duration=duration, seed=seed)
        wav = out_dir / "acestep_out" / "x.wav"
        wav.parent.mkdir(parents=True, exist_ok=True)
        wav.write_bytes(b"RIFF")
        return wav, 1.5

    monkeypatch.setattr(M, "generate", fake_generate)
    out = M.library_track("vui-nhon-ukulele", "playful ukulele", seconds=90)
    assert out == tmp_path / "music" / "vui-nhon-ukulele_acestep-ai.wav" and out.read_bytes() == b"RIFF"
    assert json.loads(out.with_suffix(".licence.json").read_text(encoding="utf-8")) == {"kind": "ai", "tool": "ACE-Step 1.5"}
    assert out.with_suffix(".txt").read_text(encoding="utf-8") == "ACE-Step 1.5"
    assert seen["caption"] == "playful ukulele" and seen["duration"] == 90
    assert seen["seed"] == M.library_track.__globals__["zlib"].crc32(b"vui-nhon-ukulele") % 100000   # same name → same seed
    from libs.contracts import music_library
    assert [p.name for p in music_library.library()] == ["vui-nhon-ukulele_acestep-ai.wav"]   # .acestep/ is not a track
    with pytest.raises(SystemExit, match="Đã có"):
        M.library_track("vui-nhon-ukulele", "again")
    with pytest.raises(SystemExit, match="Tên bài"):
        M.library_track("../x", "c")
    with pytest.raises(SystemExit, match="20–240"):
        M.library_track("dai-qua", "c", seconds=600)
    assert M.main(["--library", "kham-pha", "--caption", "curious pizzicato", "--seconds", "60", "--seed", "7"]) == 0
    assert seen == {"caption": "curious pizzicato", "duration": 60, "seed": 7}
