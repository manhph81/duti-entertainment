"""Mouths from Vietnamese syllables (services/media/viseme.py, docs/ANIMATION-PLAN.md A8)."""

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from services.media import puppet as P
from services.media import puppet_kit
from services.media import viseme as V


def test_numbers_and_tags_are_read_as_syllables():
    assert V.spell_number(21) == ["hai", "mươi", "mốt"]
    assert V.spell_number(15) == ["mười", "lăm"]
    assert V.spell_number(105) == ["một", "trăm", "linh", "năm"]
    assert V.spell_number(2026) == ["hai", "nghìn", "không", "trăm", "hai", "mươi", "sáu"]
    assert V.spoken("Có 25% [cười] hamster!") == ["có", "hai", "mươi", "lăm", "phần", "trăm", "hamster"]
    assert V.spoken("3,5 kg · 1.500 hạt") == ["ba", "phẩy", "năm", "kg", "một", "nghìn", "năm", "trăm", "hạt"]
    assert V.groups("Sao thế? Cùng đi nha, nhanh lên!") == [2, 3, 2]


@pytest.mark.parametrize("syl, want", [
    ("ba", ["closed", "open"]), ("mẹ", ["closed", "ee"]), ("phải", ["fv", "open", "ee"]), ("vậy", ["fv", "open", "ee"]),
    ("quà", ["u", "open"]), ("hoa", ["o", "open"]), ("gì", ["ee"]), ("gia", ["open"]), ("tiếng", ["ee"]),
    ("thương", ["mid"]), ("ngủ", ["u"]), ("ông", ["o"]), ("em", ["ee", "closed"]), ("bạn", ["closed", "open", "mid"]),
    ("uống", ["u", "o"]), ("khuyên", ["u", "ee", "mid"]), ("xyz", ["ee"]), ("kg", ["mid"]),
])
def test_syllable_shapes(syl, want):
    got = V.shapes(syl)
    assert [s for s, _ in got] == want
    assert abs(sum(x for _, x in got) - 1) < 1e-9


def test_every_speech_shape_is_in_the_kit():
    assert set(V.SHAPES) <= set(puppet_kit.MOUTHS)
    meta, svg = P.load_puppet("niblet")
    for m in ("ee", "u", "fv"):
        assert m in meta["layers"]["mouth"] and f'class="mouth mouth-{m}"' in svg


def _speech(n: int, on: float = 0.18, off: float = 0.06, gap_after: int | None = None, rate: int = V.RATE) -> list[float]:
    """A fake loudness curve: n syllables of `on` s with dips of `off` s (a long pause after syllable `gap_after`)."""
    env = [0.0] * int(0.1 * rate)
    for i in range(n):
        env += [0.8] * int(on * rate) + [0.05] * int(off * rate)
        if gap_after is not None and i == gap_after:
            env += [0.0] * int(0.4 * rate)
    return env + [0.0] * int(0.1 * rate)


def test_estimate_finds_the_syllables_in_the_voice():
    env = _speech(4)
    times = V.estimate(env, 4)
    assert len(times) == 4 and times[0][0] == pytest.approx(0.1, abs=0.02)
    for (s, e), k in zip(times, range(4)):                   # each cut lands in the dip after syllable k
        assert s < e and e == pytest.approx(0.1 + 0.24 * (k + 1) - 0.06, abs=0.07)
    # a pause splits the line; the comma's groups (2 + 3) put the right syllables on each side
    env = _speech(5, gap_after=1)
    times = V.estimate(env, 5, [2, 3])
    assert times[1][1] < 0.65 < times[2][0]
    assert V.estimate([], 3) == [] or len(V.estimate([0.0] * 100, 3)) == 3
    assert V.estimate(env, 0) == []


def test_track_follows_syllables_never_flickers_and_closes():
    env = _speech(4)
    tr = V.track("Ba mẹ ơi, vui!", env, fps=30)
    shapes = [s for _, s in tr]
    assert shapes[0] == "closed" and shapes[-1] == "closed"
    assert "open" in shapes and "ee" in shapes and "u" in shapes and "fv" in shapes      # ba · mẹ · vui
    frames = [round(t * 30) for t, _ in tr]
    assert all(b - a >= 2 for a, b in zip(frames, frames[1:]))                          # ≥ 2 frames each
    assert all(a != b for a, b in zip(shapes, shapes[1:]))
    assert V.track("", env) == [(0.0, "closed")]
    # Whisper times win over the estimate; a quiet syllable opens less
    words = [{"w": "ba", "start": 0.5, "end": 0.8}, {"w": "ba", "start": 1.5, "end": 1.8}]
    loud_then_quiet = [0.0] * 50 + [0.9] * 30 + [0.0] * 70 + [0.1] * 30 + [0.0] * 20
    tr = V.track("ba ba", loud_then_quiet, fps=30, words=words)
    # "b" closes the lips (= the closed mouth already shown), then "a" opens just after its 22 % share of 0.5–0.8 s
    assert tr[1][1] == "open" and tr[1][0] == pytest.approx(0.566, abs=0.035)
    late = [s for t, s in tr if t >= 1.5]
    assert "open" not in late and "mid" in late


def test_whisper_words_with_numbers():
    syls, times = V.from_words([{"w": "25%", "start": 1.0, "end": 2.0}])
    assert syls == ["hai", "mươi", "lăm", "phần", "trăm"] and times[0] == (1.0, 1.2) and times[-1][1] == pytest.approx(2.0)


def tone(path: Path, seconds: float) -> Path:
    # ~4 syllables a second: a tone switched on and off
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f=220:d={seconds}",
                    "-af", "volume='gt(sin(2*PI*4*t),-0.3)':eval=frame", "-ac", "1", str(path)], check=True)
    return path


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")
def test_page_mouths_follow_syllables_or_loudness(tmp_path, monkeypatch):
    tone(tmp_path / "l0.wav", 1.5)
    anim = {"width": 1080, "height": 1920, "scenes": [{"background": "room", "characters": [{"puppet": "niblet"}],
            "lines": [{"who": 0, "section": "l01", "audio": "l0.wav", "text": "Bé uống sữa với mẹ"}]}]}
    s = P.build(anim, tmp_path / "out", base=tmp_path)
    page = (tmp_path / "out" / "index.html").read_text(encoding="utf-8")
    assert s["lipsync"] == {"estimate": 1}
    assert "#s0c0 .mouth-u" in page and "#s0c0 .mouth-ee" in page and "#s0c0 .mouth-fv" in page
    # Whisper heard this line (words.json fresh for its voice file): its times are used
    from services.media import align
    voice = tmp_path / "assets" / "voice"
    voice.mkdir(parents=True)
    shutil.copy(tmp_path / "l0.wav", voice / "l01.wav")
    row = {"section_id": "l01", "file": "assets/voice/l01.wav", "duration_s": 1.5, "hash": "h"}
    (voice / "timings.json").write_text(json.dumps({"sections": [row]}))
    words = [{"w": w, "start": 0.2 + 0.25 * i, "end": 0.4 + 0.25 * i} for i, w in enumerate("bé uống sữa với mẹ".split())]
    (voice / "words.json").write_text(json.dumps({"sections": {"l01": {"key": align._key(row, voice / "l01.wav"),
                                                                        "matched": 1.0, "words": words}}}))
    anim["scenes"][0]["lines"][0]["audio"] = "assets/voice/l01.wav"
    s = P.build(anim, tmp_path / "out2", base=tmp_path)
    assert s["lipsync"] == {"whisper": 1}
    # the old way when asked for
    monkeypatch.setenv("STUDIO_LIPSYNC", "level")
    s = P.build(anim, tmp_path / "out3", base=tmp_path)
    page = (tmp_path / "out3" / "index.html").read_text(encoding="utf-8")
    assert s["lipsync"] == {"level": 1} and "#s0c0 .mouth-ee" not in page
