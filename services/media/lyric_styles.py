"""ASS / SRT lyric preset renderer for `music-lyric` (ADR-0065).

Five presets on 9:16 (1080x1920) and 16:9 (1920x1080):
  - typewriter_left : mid-left white text, word-by-word fade-in reveal (matches sample mau.mp4)
  - karaoke_amber   : bottom-center classic white -> studio amber \\kf fill
  - scroll_3line    : center 3-layer Apple Music / Spotify style (prev dim, current bright, next dim)
  - pop_center      : center bold phrase with pop-in scale + \\kf highlight
  - minimal_box     : bottom safe-zone thin text with translucent dark box (BorderStyle=3)
"""

from __future__ import annotations

from libs.contracts.music_lyric import LYRIC_STYLES, strip_vi_accents

SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080)}
WHITE = "&H00FFFFFF"
AMBER = "&H0041A5F2"
SOFT_WHITE = "&H00E8F1F5"
BLACK_BOX = "&H96000000"


def _ts(t: float) -> str:
    cs = max(0, round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _srt_ts(t: float) -> str:
    ms = max(0, round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def _esc(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def _clean_word(w: str, strip_accents: bool) -> str:
    t = strip_vi_accents(w) if strip_accents else w
    return _esc(t)


def _normalize_lines(lines: list[dict], strip_accents: bool) -> list[dict]:
    out = []
    for ln in lines:
        start = float(ln.get("start", 0.0))
        end = max(start + 0.2, float(ln.get("end", start + 1.0)))
        words = ln.get("words") or []
        if not words and ln.get("text"):
            toks = str(ln["text"]).split()
            dur = (end - start) / max(1, len(toks))
            words = [{"w": tok, "start": start + i * dur, "end": start + (i + 1) * dur} for i, tok in enumerate(toks)]
        norm_words = [
            {
                "w": _clean_word(str(w["w"]), strip_accents),
                "start": float(w.get("start", start)),
                "end": max(float(w.get("start", start)) + 0.05, float(w.get("end", end))),
            }
            for w in words
            if str(w.get("w", "")).strip()
        ]
        if norm_words:
            text = " ".join(w["w"] for w in norm_words)
            out.append({"start": start, "end": end, "text": text, "words": norm_words})
    return out


def _align_margin(default_pos: str, pos: str, horizontal: str, aspect: str, scale: float) -> tuple[int, int]:
    """Resolve ASS Alignment (numpad 1..9) and MarginV for top/middle/bottom."""
    eff = default_pos if pos not in ("top", "middle", "bottom") else pos
    s = lambda px: max(1, round(px * scale))  # noqa: E731
    if eff == "top":
        an = 7 if horizontal == "left" else 8
        mv = s(220 if aspect == "9:16" else 90)
    elif eff == "bottom":
        an = 1 if horizontal == "left" else 2
        mv = s(380 if aspect == "9:16" else 100)
    else:
        an = 4 if horizontal == "left" else 5
        mv = s(40)
    return an, mv


def _style_header(style_id: str, aspect: str, size: tuple[int, int], font_name: str, lyric_pos: str = "auto") -> list[str]:
    W, H = size
    scale = H / SIZES[aspect][1]
    s = lambda px: max(1, round(px * scale))  # noqa: E731
    if style_id == "typewriter_left":
        sz = s(52 if aspect == "9:16" else 46)
        ml, mr = s(84), s(180 if aspect == "9:16" else 280)
        an, mv = _align_margin("middle", lyric_pos, "left", aspect, scale)
        line = f"Style: Lyric,{font_name},{sz},{WHITE},{WHITE},&H00000000,&H64000000,0,0,0,0,100,100,1,0,1,{s(2)},{s(3)},{an},{ml},{mr},{mv},1"
    elif style_id == "scroll_3line":
        sz = s(58 if aspect == "9:16" else 52)
        ml, mr = s(80), s(80)
        an, mv = _align_margin("middle", lyric_pos, "center", aspect, scale)
        line = f"Style: Lyric,{font_name},{sz},{WHITE},{WHITE},&H00000000,&H80000000,-1,0,0,0,100,100,0,0,1,{s(3)},{s(2)},{an},{ml},{mr},{mv},1"
    elif style_id == "pop_center":
        sz = s(74 if aspect == "9:16" else 64)
        ml, mr = s(90), s(90)
        an, mv = _align_margin("middle", lyric_pos, "center", aspect, scale)
        line = f"Style: Lyric,{font_name},{sz},{AMBER},{WHITE},&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,{s(5)},{s(2)},{an},{ml},{mr},{mv},1"
    elif style_id == "minimal_box":
        sz = s(52 if aspect == "9:16" else 46)
        ml, mr = s(90), s(90)
        an, mv = _align_margin("bottom", lyric_pos, "center", aspect, scale)
        line = f"Style: Lyric,{font_name},{sz},{SOFT_WHITE},{SOFT_WHITE},{BLACK_BOX},{BLACK_BOX},0,0,0,0,100,100,0.5,0,3,{s(12)},0,{an},{ml},{mr},{mv},1"
    else:  # karaoke_amber
        sz = s(68 if aspect == "9:16" else 58)
        ml, mr = s(90 if aspect == "9:16" else 160), s(90 if aspect == "9:16" else 160)
        an, mv = _align_margin("bottom", lyric_pos, "center", aspect, scale)
        line = f"Style: Lyric,{font_name},{sz},{AMBER},{WHITE},&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,{s(5)},{s(2)},{an},{ml},{mr},{mv},1"

    return [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {W}",
        f"PlayResY: {H}",
        "WrapStyle: 0",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
        "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        line,
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]


def build_ass(
    lines: list[dict],
    aspect: str = "9:16",
    size: tuple[int, int] | None = None,
    font_name: str = "DejaVu Sans",
    style_id: str = "typewriter_left",
    strip_accents: bool = False,
    lyric_pos: str = "auto",
) -> str:
    """Build an ASS subtitle script for the selected `style_id` and `lyric_pos`."""
    if style_id not in LYRIC_STYLES:
        style_id = "typewriter_left"
    if aspect not in SIZES:
        aspect = "9:16"
    target_size = size or SIZES[aspect]
    W, H = target_size
    norm = _normalize_lines(lines, strip_accents)
    head = _style_header(style_id, aspect, target_size, font_name, lyric_pos=lyric_pos)
    rows: list[str] = []

    if style_id == "typewriter_left":
        for ln in norm:
            t0 = ln["start"]
            parts = []
            for w in ln["words"]:
                ms_a = max(0, round((w["start"] - t0) * 1000))
                ms_b = max(ms_a + 40, min(ms_a + 180, round((w["end"] - t0) * 1000)))
                parts.append(f"{{\\alpha&HFF&\\t({ms_a},{ms_b},\\alpha&H00&)}}{w['w']}")
            rows.append(f"Dialogue: 0,{_ts(ln['start'])},{_ts(ln['end'])},Lyric,,0,0,0,,{' '.join(parts)}")

    elif style_id == "scroll_3line":
        cx = W // 2
        cy = round(H * 0.22) if lyric_pos == "top" else round(H * 0.72) if lyric_pos == "bottom" else H // 2
        dy = round(H * 0.055)
        for i, ln in enumerate(norm):
            st, en = ln["start"], ln["end"]
            if i > 0:
                prev_txt = norm[i - 1]["text"]
                rows.append(f"Dialogue: 0,{_ts(st)},{_ts(en)},Lyric,,0,0,0,,{{\\an5\\pos({cx},{cy - dy})\\alpha&H8C&\\fscx88\\fscy88}}{prev_txt}")
            rows.append(f"Dialogue: 1,{_ts(st)},{_ts(en)},Lyric,,0,0,0,,{{\\an5\\pos({cx},{cy})\\alpha&H00&\\fscx106\\fscy106}}{ln['text']}")
            if i + 1 < len(norm):
                next_txt = norm[i + 1]["text"]
                rows.append(f"Dialogue: 0,{_ts(st)},{_ts(en)},Lyric,,0,0,0,,{{\\an5\\pos({cx},{cy + dy})\\alpha&H8C&\\fscx88\\fscy88}}{next_txt}")

    elif style_id == "pop_center":
        for ln in norm:
            ws = ln["words"]
            k_parts = []
            for idx, w in enumerate(ws):
                nxt = ws[idx + 1]["start"] if idx + 1 < len(ws) else w["end"]
                cs = max(1, round((nxt - w["start"]) * 100))
                k_parts.append(f"{{\\kf{cs}}}{w['w']}")
            pop = "{\\fscx85\\fscy85\\t(0,120,\\fscx100\\fscy100)}"
            rows.append(f"Dialogue: 0,{_ts(ln['start'])},{_ts(ln['end'])},Lyric,,0,0,0,,{pop}{' '.join(k_parts)}")

    elif style_id == "minimal_box":
        for ln in norm:
            rows.append(f"Dialogue: 0,{_ts(ln['start'])},{_ts(ln['end'])},Lyric,,0,0,0,,{ln['text']}")

    else:  # karaoke_amber
        for ln in norm:
            ws = ln["words"]
            k_parts = []
            for idx, w in enumerate(ws):
                nxt = ws[idx + 1]["start"] if idx + 1 < len(ws) else w["end"]
                cs = max(1, round((nxt - w["start"]) * 100))
                k_parts.append(f"{{\\kf{cs}}}{w['w']}")
            rows.append(f"Dialogue: 0,{_ts(ln['start'])},{_ts(ln['end'])},Lyric,,0,0,0,,{' '.join(k_parts)}")

    return "\n".join(head + rows) + "\n"


def build_srt(lines: list[dict], strip_accents: bool = False) -> str:
    norm = _normalize_lines(lines, strip_accents)
    return "\n".join(f"{i}\n{_srt_ts(ln['start'])} --> {_srt_ts(ln['end'])}\n{ln['text']}\n" for i, ln in enumerate(norm, 1))
