"""ADR-0053 K1 (2026-12-09): smaller characters, scenes that come in over each other instead of a hard cut, soft
subtitles, picture cards that stay until the scene changes."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest

from libs.contracts import schemas
from services.media import puppet as P

pytestmark = pytest.mark.skipif(not shutil.which("ffmpeg"), reason="ffmpeg")


def _tone(p: Path, d: float) -> None:
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f=220:d={d}", "-ac", "1", str(p)], check=True)


def _scene(transition: str | None = None, **more) -> dict:
    sc = {"background": "park", "characters": [{"puppet": "niblet", "x": 0.3}, {"puppet": "biscuit", "x": 0.72, "facing": "left"}],
          "lines": [{"who": 0, "audio": "a.wav", "text": "Chim trĩ có cái đuôi dài lắm đó."},
                    {"who": 1, "audio": "a.wav", "text": "Thật hả?"}], **more}
    return {**sc, "transition": transition} if transition else sc


def _build(tmp_path: Path, anim: dict, name: str = "out") -> tuple[dict, str]:
    s = P.build({"width": 1080, "height": 1920, **anim}, tmp_path / name, base=tmp_path)
    return s, (tmp_path / name / "index.html").read_text(encoding="utf-8")


def _clips(page: str) -> list[tuple[str, float, float, str]]:
    return [(i, float(a), float(d), k) for i, a, d, k in
            re.findall(r'<section id="(s\d+)" class="clip scene" data-start="([\d.]+)" data-duration="([\d.]+)" data-track-index="(\d)"', page)]


def test_characters_are_a_quarter_of_the_frame(tmp_path):
    _tone(tmp_path / "a.wav", 0.6)
    _, page = _build(tmp_path, {"scenes": [_scene()]})
    h = [float(x) for x in re.findall(r'id="s0c\d" class="char[^"]*" style="[^"]*height:(\d+)px', page)]
    assert h == [pytest.approx(0.24 * 1920, abs=1)] * 2
    _, big = _build(tmp_path, {"char_height": 0.36, "scenes": [_scene()]}, "big")              # the old size, on purpose
    assert re.findall(r'id="s0c0" class="char[^"]*" style="[^"]*height:(\d+)px', big) == ["691"]


def test_a_scene_comes_in_over_the_one_before_and_the_voices_do_not_move(tmp_path):
    _tone(tmp_path / "a.wav", 0.6)
    scenes = [_scene(), _scene(), _scene("slide"), _scene("cut"), _scene("wipe", transition_s=0.8)]
    s, page = _build(tmp_path, {"scenes": scenes})
    clips = _clips(page)
    assert [k for *_, k in clips] == ["0", "2", "0", "2", "0"]           # overlapping clips never share a track
    starts = [a for _, a, _, _ in clips]
    ends = starts[1:] + [s["duration_s"]]
    over = [d - (e - a) for (_, a, d, _), e in zip(clips, ends)]
    assert over == pytest.approx([0.5, 0.5, 0.0, 0.8, 0.0], abs=0.01)    # stays on through the next one's transition; "cut" = none
    assert "tl.fromTo('#s1', {opacity: 0}, {opacity: 1, duration: 0.5" in page                  # fade (when not said)
    assert "tl.fromTo('#s2', {xPercent: 100}" in page and "tl.fromTo('#s1', {xPercent: 0}, {xPercent: -30" in page
    assert "tl.fromTo('#s3'" not in page and "clipPath: 'inset(0% 0% 0% 100%)'" in page
    assert "tl.fromTo('#s0'" not in page                                  # the first scene is simply there
    _, cut = _build(tmp_path, {"scenes": [{**sc, "transition": "cut"} for sc in scenes]}, "cut")
    voices = lambda p: re.findall(r'<audio id="(s\d+a\d+)" data-start="([\d.]+)"', p)       # noqa: E731
    assert voices(page) == voices(cut)                                   # a transition never shifts a voice


def test_subtitles_fade_and_cards_stay_until_the_scene_changes(tmp_path):
    _tone(tmp_path / "a.wav", 1.2)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=orange:s=64x48", "-frames:v", "1",
                    str(tmp_path / "trĩ.png")], check=True)
    cards = [{"image": "trĩ.png", "caption": "Chim trĩ", "credit": "Ảnh: X · CC BY-SA 4.0 · Wikimedia Commons",
              "source_url": "https://commons.wikimedia.org/wiki/File:x.jpg"}]
    _, page = _build(tmp_path, {"scenes": [_scene(cards=cards), _scene(cards=[{**cards[0], "until": 1.5}])]})
    assert "tl.fromTo('#s0l0k0', {opacity: 0}, {opacity: 1, duration: 0.1" in page and "tl.to('#s0l0k0', {opacity: 0" in page
    assert "tl.to('#s0card0'" not in page                                 # stays: the next scene comes in over it
    assert "tl.to('#s1card0', {opacity: 0" in page                        # "until": taken away on purpose


def test_an_unknown_transition_is_refused(tmp_path):
    _tone(tmp_path / "a.wav", 0.6)
    with pytest.raises(schemas.ArtifactInvalid):
        _build(tmp_path, {"scenes": [_scene(), _scene("spin")]})
