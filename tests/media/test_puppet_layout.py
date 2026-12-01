"""Many characters in a tall (9:16) frame (owner 2026-12-06): side by side they hid each other's faces — when the heads
overlap, services/media/puppet.arrange puts them in two rows (front at the sides, back a step higher in between)."""
import re
import subprocess
from pathlib import Path

from services.media import puppet as P

CAST = ["niblet", "biscuit", "frost", "zip"]


def _metas(n):
    return [P.load_puppet(p)[0] for p in CAST[:n]]


def _heads(chars, metas, W, H):
    """the head box of each character: (left, top, right, bottom)"""
    out = []
    for c, m in zip(chars, metas):
        left, top, w, h = P._box(m, c, W, H)
        out.append((left + w * 0.2, top, left + w * 0.8, top + h * P.HEAD_PART))
    return out


def _covered(a, b) -> float:
    dx = min(a[2], b[2]) - max(a[0], b[0])
    dy = min(a[3], b[3]) - max(a[1], b[1])
    return max(0.0, dx) * max(0.0, dy) / ((a[2] - a[0]) * (a[3] - a[1]))


def test_two_characters_as_the_skill_places_them_stay_where_they_are():
    chars = [{"puppet": "niblet", "x": 0.3}, {"puppet": "biscuit", "x": 0.72, "facing": "left"}]
    assert not P.crowded(chars, _metas(2), 1080, 1920)
    assert P.arrange(chars, _metas(2), 1080, 1920) == [{**c, "z": 1} for c in chars]


def test_smaller_characters_side_by_side_need_no_rows():
    # ADR-0053: at 24 % of the frame three characters fit side by side (at 36 % they hid each other's faces)
    chars = [{"puppet": p, "x": x} for p, x in zip(CAST, (0.2, 0.5, 0.8))]
    assert not P.crowded(chars, _metas(3), 1080, 1920)
    assert P.crowded(chars, _metas(3), 1080, 1920, size=P.REF_HEIGHT)


def test_three_or_four_in_a_tall_frame_stand_in_two_rows_and_every_face_shows():
    # positions crowded at the ADR-0053 size (characters ~24 % of the frame's height)
    for n, xs in ((3, [0.3, 0.5, 0.7]), (4, [0.2, 0.4, 0.6, 0.8])):
        for scale in (1, 0.82):                                          # the plan's own size does not matter
            chars = [{"puppet": p, "x": x, "scale": scale} for p, x in zip(CAST, xs)]
            metas = _metas(n)
            assert P.crowded(chars, metas, 1080, 1920), (n, scale)
            placed = P.arrange(chars, metas, 1080, 1920)
            assert [c["puppet"] for c in placed] == CAST[:n]               # `who` still points at the same character
            assert sorted(placed, key=lambda c: c["x"]) == placed          # left → right as planned
            assert {c["z"] for c in placed} == {1, 2}
            heads = _heads(placed, metas, 1080, 1920)
            worst = max(_covered(a, b) for i, a in enumerate(heads) for j, b in enumerate(heads) if i != j)
            assert worst < 0.15, (n, scale, worst)
            for c, (left, top, right, bottom) in zip(placed, heads):
                assert 0 <= left and right <= 1080 and top > 0, c


def test_a_wide_frame_keeps_the_plan():
    chars = [{"puppet": p, "x": x, "scale": 1.3} for p, x in zip(CAST, (0.25, 0.5, 0.75))]
    assert P.arrange(chars, _metas(3), 1920, 1080) == [{**c, "z": 1} for c in chars]


def test_the_page_puts_the_back_row_behind(tmp_path: Path):
    wav = tmp_path / "a.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=220:d=1", "-ac", "1", str(wav)], check=True)
    chars = [{"puppet": p, "x": x, "scale": 0.82} for p, x in zip(CAST, (0.3, 0.5, 0.7))]
    anim = {"title": "t", "width": 1080, "height": 1920,
            "scenes": [{"background": "park", "characters": chars,
                        "lines": [{"who": i, "audio": "a.wav", "text": "Chào"} for i in range(3)]}]}
    P.build(anim, tmp_path / "out", base=tmp_path)
    page = (tmp_path / "out" / "index.html").read_text(encoding="utf-8")
    z = dict(re.findall(r'id="s0c(\d)"[^>]*z-index:(\d)', page))
    assert z == {"0": "2", "1": "1", "2": "2"}
    two = {**anim, "scenes": [{**anim["scenes"][0], "characters": [{"puppet": "niblet", "x": 0.3}, {"puppet": "biscuit", "x": 0.72}],
                               "lines": [{"who": 0, "audio": "a.wav", "text": "Chào"}, {"who": 1, "audio": "a.wav", "text": "Ừ"}]}]}
    P.build(two, tmp_path / "two", base=tmp_path)
    assert "z-index" not in (tmp_path / "two" / "index.html").read_text(encoding="utf-8")   # as before: nothing changed
