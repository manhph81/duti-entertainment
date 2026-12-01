"""Text card big line stays inside the frame (job 0054, 2026-12-08: "Chiếc đồng hồ không hỏng" was drawn on one
80 px line, wider than 1080 px, so the first and last letters were cut off)."""
from __future__ import annotations

from PIL import Image

from services.media import overlays
from services.media.overlays import SAFE_X0, SAFE_X1, W, card_big_layout, font, text_card_png

LONG = "Chiếc đồng hồ không hỏng"


def _amber_columns(png) -> list[int]:
    img = Image.open(png).convert("RGB")
    px = img.load()
    return [x for x in range(W) for y in range(700, 1300, 2)
            if px[x, y][0] > 200 and 110 < px[x, y][1] < 200 and px[x, y][2] < 120]


def test_long_card_text_wraps_and_every_line_fits_the_safe_width():
    max_w = SAFE_X1 - SAFE_X0
    assert font(80).getlength(LONG) > max_w                       # the bug: one line at the old minimum is too wide
    size, lines = card_big_layout(LONG)
    assert len(lines) == 2 and " ".join(lines) == LONG
    assert size >= 80
    assert all(font(size).getlength(line) <= max_w for line in lines)


def test_short_card_text_keeps_one_big_line():
    size, lines = card_big_layout("Lãi 20%")
    assert lines == ["Lãi 20%"] and size >= 150
    assert card_big_layout("37 đến 38 độ C")[1] == ["37 đến 38 độ C"]


def test_unbreakable_word_shrinks_below_the_one_line_minimum():
    word = "Siêuuuuuuuuuuuuuudàiiiiiiiii"
    size, lines = card_big_layout(word)
    assert lines == [word] and size < 80
    assert font(size).getlength(word) <= SAFE_X1 - SAFE_X0


def test_rendered_card_has_no_amber_text_outside_the_safe_zone(tmp_path):
    cols = _amber_columns(text_card_png(LONG, "Ba tuần trước", tmp_path / "card.png"))
    assert cols, "the big text was not drawn"
    assert min(cols) >= SAFE_X0 - 2 and max(cols) <= SAFE_X1 + 2


def test_small_line_sits_below_a_wrapped_big_text(tmp_path, monkeypatch):
    tops = []
    real = overlays._draw_words
    monkeypatch.setattr(overlays, "_draw_words", lambda d, lines, f, top, *a, **k: (tops.append(top), real(d, lines, f, top, *a, **k)))
    text_card_png(LONG, "Ba tuần trước", tmp_path / "card.png")
    size, lines = card_big_layout(LONG)
    assert tops == [720 + size + (size + size // 10) * (len(lines) - 1) + 60]
