"""Pillow-rendered text: subtitles, headlines, text cards (ffmpeg here has no drawtext/libass).

All layouts keep text inside the platform safe zone of a 1080×1920 frame
(x 90–990, y 250–1500): TikTok/Reels/Shorts put buttons on the right and the
caption at the bottom.
"""

from __future__ import annotations

import os
import re
from functools import cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

W, H = 1080, 1920
SAFE_X0, SAFE_X1 = 90, 990
SUB_Y = 1330          # top of subtitle block
HEAD_Y = 260          # top of headline block
WHITE = (245, 241, 232, 255)
AMBER = (242, 165, 65, 255)
TEAL = (15, 61, 76)

_FONT_CANDIDATES = [
    os.environ.get("STUDIO_FONT", ""),
    "/System/Library/Fonts/Supplemental/Arial Bold.ttf",            # macOS
    "/System/Library/Fonts/Supplemental/Arial Unicode.ttf",
    "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",          # Ubuntu / WSL2
    "/usr/share/fonts/truetype/noto/NotoSans-Bold.ttf",
]


@cache
def font_path() -> str:
    for p in _FONT_CANDIDATES:
        if p and Path(p).is_file():
            return p
    raise SystemExit("Không tìm thấy font hỗ trợ tiếng Việt. Trên Ubuntu: sudo apt install fonts-dejavu-core, "
                     "hoặc đặt STUDIO_FONT=/đường/dẫn/font.ttf")


@cache
def font(size: int) -> ImageFont.FreeTypeFont:
    return ImageFont.truetype(font_path(), size)


# Emoji & pictographs (incl. ⬇ U+2B07, ⏱ U+23F1, keycaps). Arrows like → (U+2192) are kept: Arial has them.
_EMOJI = re.compile("[\U0001F000-\U0001FAFF\u2600-\u27BF\u2B00-\u2BFF\u2300-\u23FF\uFE0F\u200D\u20E3]")


def clean(text: str) -> str:
    """Drop emoji: the system fonts used here have no color emoji glyphs (would render as boxes)."""
    return re.sub(r"\s+", " ", _EMOJI.sub("", text)).strip()


def _wrap(words: list[str], fnt, max_w: int) -> list[list[str]]:
    lines, cur = [], []
    for w in words:
        trial = " ".join(cur + [w])
        if cur and fnt.getlength(trial) > max_w:
            lines.append(cur)
            cur = [w]
        else:
            cur.append(w)
    if cur:
        lines.append(cur)
    return lines


_PUNCT = ",.:!?;\"'()…"


def _norm(word: str) -> str:
    return word.strip(_PUNCT).lower()


def highlight_mask(words: list[str], highlights: list[str]) -> set[int]:
    """Indices of words to highlight. Multi-word highlights must match as a consecutive
    phrase ("ngủ bù" lights "ngủ bù", not every "ngủ"); single tokens match exactly."""
    norm = [_norm(w) for w in words]
    hit: set[int] = set()
    for h in highlights:
        phrase = [_norm(x) for x in h.split() if _norm(x)]
        n = len(phrase)
        for i in range(len(norm) - n + 1):
            if n and norm[i:i + n] == phrase:
                hit.update(range(i, i + n))
    return hit


def _is_hl(word: str, highlights: list[str]) -> bool:
    return bool(highlight_mask([word], highlights))


def _draw_words(draw, lines, fnt, top: int, highlights: list[str], stroke: int, line_gap: int) -> None:
    space = fnt.getlength(" ")
    mask = highlight_mask([w for line in lines for w in line], highlights)
    y, k = top, 0
    for line in lines:
        width = sum(fnt.getlength(w) for w in line) + space * (len(line) - 1)
        x = (W - width) / 2
        for w in line:
            fill = AMBER if k in mask else WHITE
            k += 1
            draw.text((x, y), w, font=fnt, fill=fill, stroke_width=stroke, stroke_fill=(0, 0, 0, 255))
            x += fnt.getlength(w) + space
        y += fnt.size + line_gap


def subtitle_png(text: str, highlights: list[str], out: Path, size: int = 68) -> Path:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    fnt = font(size)
    lines = _wrap(clean(text).split(), fnt, SAFE_X1 - SAFE_X0)
    _draw_words(ImageDraw.Draw(img), lines, fnt, SUB_Y, highlights, stroke=7, line_gap=14)
    img.save(out)
    return out


def blank_png(out: Path) -> Path:
    """Fully transparent frame: the gaps between subtitles / headlines of one overlay layer (compose.layer_list)."""
    Image.new("RGBA", (W, H), (0, 0, 0, 0)).save(out)
    return out


def headline_png(text: str, out: Path, size: int = 58) -> Path:
    img = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    fnt = font(size)
    lines = _wrap(clean(text).split(), fnt, SAFE_X1 - SAFE_X0 - 60)
    block_h = len(lines) * (size + 12) + 36
    widest = max(sum(fnt.getlength(w) for w in ln) + fnt.getlength(" ") * (len(ln) - 1) for ln in lines)
    x0 = (W - widest) / 2 - 30
    draw.rounded_rectangle([x0, HEAD_Y, W - x0, HEAD_Y + block_h], radius=28, fill=(15, 61, 76, 215))
    _draw_words(draw, lines, fnt, HEAD_Y + 18, [], stroke=0, line_gap=12)
    img.save(out)
    return out


CARD_BIG_MAX, CARD_BIG_ONE_LINE_MIN, CARD_BIG_FLOOR = 300, 80, 40


def card_big_layout(big: str, max_w: int = SAFE_X1 - SAFE_X0) -> tuple[int, list[str]]:
    """Font size + lines of a text card's big text, every line inside ``max_w``.

    One line as before when it fits at ≥ 80 px; otherwise wrap at word boundaries onto ≤ 2 lines (≤ 3 when still
    too wide), at the largest size that fits. Only an unbreakable word wider than the frame goes below 80 px
    (job 0054, 2026-12-08: "Chiếc đồng hồ không hỏng" ran past both edges at 80 px).
    """
    text = clean(big)
    for size in range(CARD_BIG_MAX, CARD_BIG_ONE_LINE_MIN - 1, -10):
        if font(size).getlength(text) <= max_w:
            return size, [text] if text else []
    words = text.split()
    for max_lines in (2, 3):
        for size in range(CARD_BIG_MAX, CARD_BIG_FLOOR - 1, -10):
            lines = _wrap(words, font(size), max_w)
            if len(lines) <= max_lines and all(font(size).getlength(" ".join(ln)) <= max_w for ln in lines):
                return size, [" ".join(ln) for ln in lines]
    size = CARD_BIG_FLOOR                                 # last resort: smallest size, as many lines as needed
    return size, [" ".join(ln) for ln in _wrap(words, font(size), max_w)]


def text_card_png(big: str, small: str, out: Path) -> Path:
    """Full-frame card: big number in amber + one line underneath, on a teal gradient."""
    img = Image.new("RGB", (W, H), TEAL)
    draw = ImageDraw.Draw(img)
    for y in range(H):                                   # vertical gradient teal → near-black
        k = y / H
        draw.line([(0, y), (W, y)], fill=(int(15 * (1 - k) + 6 * k), int(61 * (1 - k) + 18 * k), int(76 * (1 - k) + 24 * k)))
    size, big_lines = card_big_layout(big)
    fb = font(size)
    line_h = size + size // 10
    y = 720
    for line in big_lines:
        draw.text(((W - fb.getlength(line)) / 2, y), line, font=fb, fill=AMBER[:3])
        y += line_h
    if small:
        fs = font(70)
        lines = _wrap(small.split(), fs, SAFE_X1 - SAFE_X0)
        bottom = 720 + size + line_h * max(len(big_lines) - 1, 0)
        _draw_words(ImageDraw.Draw(img, "RGBA"), lines, fs, bottom + 60, [], stroke=0, line_gap=10)
    img.save(out)
    return out
