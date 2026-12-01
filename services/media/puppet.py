"""Hoạt hình rối 2D (docs/ANIMATION-PLAN.md): animation.json → ONE HyperFrames page (HTML + a paused GSAP timeline in
window.__timelines) that `npx hyperframes render` turns into mp4 — flat vector puppets (library/puppets/<id>/), a flat
background, the voice lines, mouths moving with the voice, blinks, poses / expressions per line, "ẢNH THẬT" cards,
a place label and subtitles.

  uv run python -m services.media.puppet compose <animation.json> --out <dir>     # → <dir>/index.html (+ media/)
  ./scripts/anim.sh trial                                                  # A0: Niblet, 2 lines read by the studio TTS

animation.json (schemas/animation.schema.json) — paths are relative to the file:
  {"width": 1080, "height": 1920, "scenes": [{"background": "room", "label": "…",
     "characters": [{"puppet": "niblet", "x": 0.5, "y": 0.8, "facing": "right"}],
     "lines": [{"who": 0, "audio": "voice/1.wav", "text": "…", "pose": "wave", "expression": "happy"}],
     "cards": [{"image": "media/x.jpg", "caption": "…", "credit": "…", "at": 1.0, "until": 6.0}]}]}

A card with "video" (ADR-0053 K2b, a clip of ≤ 6 s) plays it in its frame: the clip becomes one grid picture of its
frames (ffmpeg, 15 a second) and the GSAP timeline steps through them — HyperFrames seeks the timeline, so every frame
of the render shows the right one, no <video> to keep in time; it stops on the last frame.

The page also seeks itself to ?t=<seconds> (preview: a screenshot of any moment in a normal browser).
"""

from __future__ import annotations

import argparse
import html
import json
import random
import re
import shutil
import struct
import subprocess
from pathlib import Path

from libs.platform import PROJECT_ROOT

LIB = PROJECT_ROOT / "library"
PUPPETS = LIB / "puppets"
from libs.contracts.animation import BACKGROUNDS, AnimError  # noqa: E402,F401  (read side, ADR-0018)
GSAP = LIB / "animation" / "vendor" / "gsap-3.12.5.min.js"
# The studio preview (tab Hoạt hình, index.html?preview=1): play / pause / seek with the voices, one scene at a time.
# HyperFrames never opens the page like this (it seeks the timeline and plays the <audio> clips itself), and it lints the
# page: wall-clock playback (performance.now, requestAnimationFrame) inline in index.html = 2 lint errors in every render
# (jobs 0056–0059). It lives in media/preview.js, which the page adds only with ?preview: the lint also reads the
# scripts a page names in <script src>, so the page never names it outside that branch.
PREVIEW_JS = "preview.js"
PREVIEW_SCRIPT = """(function () {
  const q = new URLSearchParams(location.search);
  if (!q.has('preview')) return;
  const stage = document.getElementById('stage');
  const tl = (window.__timelines || {})[stage && stage.dataset.compositionId];
  if (!tl) return;
  const scenes = [...document.querySelectorAll('.scene')].map((el) => ({ el, a: +el.dataset.start, d: +el.dataset.duration }));
  const voices = [...document.querySelectorAll('audio')].map((el) => ({ el, a: +el.dataset.start, d: +el.dataset.duration }));
  const show = (t) => scenes.forEach((s) => { s.el.style.display = t >= s.a && t < s.a + s.d ? '' : 'none'; });
  let playing = false, from = 0, wall = 0, raf = 0;
  const end = () => tl.duration();
  const hush = () => voices.forEach((v) => v.el.pause());
  // 0.001, not 0: seeking a fresh timeline to 0 does not apply the sets placed AT 0 (the faces a scene opens with)
  const seek = (t) => { t = Math.max(0.001, Math.min(+t || 0, end())); tl.seek(t, false); show(t); hush(); from = t; wall = performance.now(); };
  const step = () => {
    if (!playing) return;
    const t = from + (performance.now() - wall) / 1000;
    if (t >= end()) { pause(); seek(end() - 0.01); return; }
    tl.seek(t, false); show(t);
    voices.forEach((v) => {
      const on = t >= v.a && t < v.a + v.d;
      if (on && v.el.paused) { v.el.currentTime = t - v.a; v.el.play().catch(() => {}); }
      else if (!on && !v.el.paused) v.el.pause();
    });
    raf = requestAnimationFrame(step);
  };
  const play = () => { if (playing) return; playing = true; from = tl.time(); wall = performance.now(); raf = requestAnimationFrame(step); };
  const pause = () => { playing = false; cancelAnimationFrame(raf); hush(); from = tl.time(); };
  window.__preview = { play, pause, seek, time: () => tl.time(), duration: end, playing: () => playing,
                       scenes: scenes.map((s) => ({ start: s.a, duration: s.d })) };
  seek(+q.get('t') || 0);
})();
"""
FONTS = LIB / "animation" / "fonts"                # Be Vietnam Pro (OFL), with the Vietnamese subset
FONT = "Be Vietnam Pro"
FONT_RANGES = {                                     # unicode-range of each subset (fontsource)
    "vietnamese": "U+0102-0103,U+0110-0111,U+0128-0129,U+0168-0169,U+01A0-01A1,U+01AF-01B0,U+0300-0301,U+0303-0304,"
                  "U+0308-0309,U+0323,U+0329,U+1EA0-1EF9,U+20AB",
    "latin-ext": "U+0100-02BA,U+02BD-02C5,U+02C7-02CC,U+02CE-02D7,U+02DD-02FF,U+0304,U+0308,U+0329,U+1D00-1DBF,"
                 "U+1E00-1E9F,U+1EF2-1EFF,U+2020,U+20A0-20AB,U+20AD-20C0,U+2113,U+2C60-2C7F,U+A720-A7FF",
    "latin": "U+0000-00FF,U+0131,U+0152-0153,U+02BB-02BC,U+02C6,U+02DA,U+02DC,U+0304,U+0308,U+0329,U+2000-206F,U+20AC,"
             "U+2122,U+2191,U+2193,U+2212,U+2215,U+FEFF,U+FFFD",
}


def font_faces(media: Path) -> str:
    """@font-face for every vendored weight × subset, files copied next to the page: the renderer has no
    "Be Vietnam Pro" of its own (HyperFrames lint: font_family_without_font_face → a generic font)."""
    out = []
    dst = media / "fonts"
    dst.mkdir(parents=True, exist_ok=True)
    for f in sorted(FONTS.glob("be-vietnam-pro-*-normal.woff2")):
        m = re.match(r"be-vietnam-pro-(vietnamese|latin-ext|latin)-(\d+)-normal\.woff2$", f.name)
        if not m:
            continue
        shutil.copyfile(f, dst / f.name)
        out.append(f"@font-face{{font-family:'{FONT}';font-style:normal;font-weight:{m.group(2)};font-display:block;"
                   f"src:url(media/fonts/{f.name}) format('woff2');unicode-range:{FONT_RANGES[m.group(1)]}}}")
    return "\n".join(out)
FPS = 30
COMPOSITION = "anim"
SUB_WORDS = 7                    # words per subtitle chunk
LEAD_IN, TAIL, PAUSE = 0.5, 0.8, 0.25
VOICE_LUFS = -14.0                                    # Shorts / Reels / TikTok play at about −14 LUFS
ACTIONS = {"bounce": 0.64, "hop": 0.48, "shake": 0.5, "nod": 0.6, "lean": 1.2, "tremble": 0.96}   # name → seconds
ENTRANCES = ("left", "right", "bottom", "fade", "pop")
MOVE = 0.7                                            # seconds an entrance / exit takes


# ---------------------------------------------------------------- puppets
UNSAFE_SVG = re.compile(r"<\s*(script|foreignObject|iframe|object|embed|image|use)\b|\son\w+\s*=|javascript:|(?:xlink:)?href\s*=", re.I)


def load_puppet(pid: str) -> tuple[dict, str]:
    """puppet.json (schema `puppet`) + its SVG: built from the kit (services/media/puppet_kit.py) + the character's art.svg
    when it has a "rig", else its own hand-made SVG. Every layer must exist; the SVG goes INTO the render page, so
    nothing active is allowed in it (scripts, event handlers, links, embedded documents)."""
    from libs.contracts import schemas
    from services.media import puppet_kit
    d = PUPPETS / pid
    if not re.fullmatch(r"[a-z0-9_-]{1,40}", pid) or not (d / "puppet.json").is_file():
        raise AnimError(f"Không thấy nhân vật rối {pid!r} (library/puppets/<id>/puppet.json)")
    meta = json.loads((d / "puppet.json").read_text(encoding="utf-8"))
    schemas.validate("puppet", meta)
    if meta.get("rig"):
        art = (d / meta.get("art", "art.svg")).read_text(encoding="utf-8")
        try:
            svg = puppet_kit.build_svg(pid, meta, art)
        except (KeyError, ValueError, TypeError) as exc:
            raise AnimError(f"{pid}: rig / art.svg lỗi — {exc}") from exc
        meta = {**meta, "layers": puppet_kit.layers(), "defaults": {**puppet_kit.DEFAULTS, **meta.get("defaults", {})},
                "expressions": {**puppet_kit.EXPRESSIONS, **meta.get("expressions", {})},
                "poses": {**puppet_kit.POSES, **meta.get("poses", {})}}
    else:
        svg = (d / meta["svg"]).read_text(encoding="utf-8")
    if UNSAFE_SVG.search(svg):
        raise AnimError(f"{pid}: SVG có phần tử / thuộc tính không cho phép ({UNSAFE_SVG.search(svg).group(0).strip()})")
    missing = [f"{part}-{name}" for part, names in meta["layers"].items() for name in names
               if f'class="{part} {part}-{name}"' not in svg]
    if missing:
        raise AnimError(f"{pid}: SVG thiếu lớp {', '.join(missing)}")
    return meta, svg


def puppet_dir(pid: str) -> Path:
    """library/puppets/<id>/ (the bff serves its preview / compare / avatar)."""
    return PUPPETS / pid


def puppets() -> list[str]:
    return sorted(p.parent.name for p in PUPPETS.glob("*/puppet.json"))


# ---------------------------------------------------------------- preview sheet
def sheet_html(pid: str) -> tuple[str, int, int]:
    """One page showing every pose, expression and mouth of a puppet (like a character sheet) → (html, width, height)."""
    meta, svg = load_puppet(pid)
    cells: list[tuple[str, dict]] = []
    rows = [
        ("Tư thế", [(k, {"arms": v}) for k, v in meta["poses"].items()]),
        ("Biểu cảm", [(k, {k2: v2 for k2, v2 in ex.items()}) for k, ex in meta["expressions"].items()]),
        ("Miệng", [(m, {"mouth": m}) for m in meta["layers"]["mouth"]]),
    ]
    cw, ch, top = 200, 270, 90
    width = cw * max(len(r[1]) for r in rows) + 40
    height = top + ch * len(rows) + 20
    css, body = [], []
    for ri, (title, items) in enumerate(rows):
        body.append(f'<div class="row" style="top:{top + ri * ch}px"><div class="rt">{_q(title)}</div>')
        for ci, (label, show) in enumerate(items):
            cid = f"c{ri}_{ci}"
            state = {**meta["defaults"], **show}
            rules = [f"#{cid} .{part}-{state[part]}{{opacity:1}}" for part in ("eyes", "mouth", "arms", "brows", "fx") if state.get(part)]
            css.append("".join(rules))
            body.append(f'<div class="cell" id="{cid}" style="left:{20 + ci * cw}px">{svg}<div class="lb">{_q(label)}</div></div>')
        body.append("</div>")
    page = (f"<!doctype html><html><head><meta charset='utf-8'><style>{font_faces_inline()}"
            f"body{{margin:0;width:{width}px;height:{height}px;background:#fbf6ec;font-family:'Be Vietnam Pro',sans-serif;position:relative}}"
            f"h1{{position:absolute;left:24px;top:14px;margin:0;font-size:40px;color:#3b2a1f}}"
            f".row{{position:absolute;left:0;width:100%}} .rt{{position:absolute;left:24px;top:-4px;font-weight:800;color:#8a7766;font-size:18px}}"
            f".cell{{position:absolute;top:18px;width:{cw - 10}px;height:{ch - 40}px}} .cell svg{{width:100%;height:{ch - 70}px;overflow:visible}}"
            f".lb{{text-align:center;font-weight:700;color:#3b2a1f;font-size:17px}}"
            f".eyes,.mouth,.arms,.brows,.fx{{opacity:0}} {''.join(css)}</style></head><body>"
            f"<h1>{_q(meta['name'])} <small style='font-size:20px;color:#8a7766'>{_q(meta.get('description', ''))[:90]}</small></h1>"
            f"{''.join(body)}</body></html>")
    return page, width, height


def font_faces_inline() -> str:
    """@font-face pointing at the vendored files directly (for pages opened from disk: sheet previews)."""
    out = []
    for f in sorted(FONTS.glob("be-vietnam-pro-*-normal.woff2")):
        m = re.match(r"be-vietnam-pro-(vietnamese|latin-ext|latin)-(\d+)-normal\.woff2$", f.name)
        if m:
            out.append(f"@font-face{{font-family:'{FONT}';font-weight:{m.group(2)};src:url({f.as_uri()}) format('woff2');"
                       f"unicode-range:{FONT_RANGES[m.group(1)]}}}")
    return "".join(out)


def screenshot(html_file: Path, png: Path, width: int, height: int) -> None:
    from libs.platform.platform import headless_chrome
    found = headless_chrome()
    if not found:
        raise AnimError("Chưa có Chrome chạy ẩn — ./scripts/anim.sh install")
    chrome, env = found
    subprocess.run([str(chrome), "--headless", "--no-sandbox", "--hide-scrollbars", "--allow-file-access-from-files",
                    f"--window-size={width},{height}", f"--screenshot={png}", "--virtual-time-budget=3000", html_file.as_uri()],
                   check=True, env=env, capture_output=True, timeout=120)


AVATAR_W, AVATAR_H = 200, 240


def avatar(pid: str) -> Path:
    """library/puppets/<id>/avatar.png: the puppet standing, resting, neutral face — a small picture for pickers."""
    d = PUPPETS / pid
    meta, svg = load_puppet(pid)
    dflt = meta["defaults"]
    on = "".join(f".{part}-{name}{{opacity:1}}" for part, name in dflt.items())
    page = (f"<!doctype html><html><head><meta charset='utf-8'><style>html,body{{margin:0;width:{AVATAR_W}px;height:{AVATAR_H}px;"
            f"background:#fbf6ec;overflow:hidden}} svg{{width:{AVATAR_W}px;height:{AVATAR_H}px}}"
            f".eyes,.mouth,.arms,.brows,.fx{{opacity:0}}{on}</style></head><body>{svg}</body></html>")
    html_file = d / ".avatar.html"
    html_file.write_text(page, encoding="utf-8")
    try:
        screenshot(html_file, d / "avatar.png", AVATAR_W, AVATAR_H)
    finally:
        html_file.unlink(missing_ok=True)
    return d / "avatar.png"


def sheet(pid: str, out: Path | None = None) -> Path:
    """library/puppets/<id>/preview.png (+ puppet.svg, the built SVG, for reading)."""
    d = PUPPETS / pid
    page, w, h = sheet_html(pid)
    _, svg = load_puppet(pid)
    (d / "puppet.svg").write_text(svg, encoding="utf-8")
    html_file = d / ".preview.html"
    html_file.write_text(page, encoding="utf-8")
    png = out or d / "preview.png"
    try:
        screenshot(html_file, png, w, h)
        if out is None:
            avatar(pid)
    finally:
        html_file.unlink(missing_ok=True)
    return png


# ---------------------------------------------------------------- audio → mouth
def duration(path: Path) -> float:
    from libs.platform.env import ffprobe
    return round(float(ffprobe(path).get("duration") or 0), 3)


def loudness_per_frame(path: Path, fps: int = FPS) -> list[float]:
    """RMS of the voice in each video frame (mono 16 kHz)."""
    raw = subprocess.run(["ffmpeg", "-v", "error", "-i", str(path), "-ac", "1", "-ar", "16000", "-f", "s16le", "-"],
                         capture_output=True, check=True).stdout
    n = len(raw) // 2
    x = struct.unpack(f"<{n}h", raw[: n * 2])
    step = 16000 // fps
    out = []
    for i in range(0, n, step):
        seg = x[i:i + step]
        out.append((sum(v * v for v in seg) / len(seg)) ** 0.5 / 32768 if seg else 0.0)
    return out


def mouth_track(rms: list[float], fps: int = FPS, hold: int = 2) -> list[tuple[float, str]]:
    """Frames of loudness → mouth changes [(seconds, closed|mid|open)]: thresholds relative to this voice's loud level,
    a shape kept ≥ `hold` frames (no flicker), closed at the end."""
    if not rms:
        return [(0.0, "closed")]
    ref = sorted(rms)[int(len(rms) * 0.9)] or max(rms) or 1.0

    def shape(r: float) -> str:
        return "open" if r > 0.55 * ref else "mid" if r > 0.18 * ref else "closed"
    out: list[tuple[float, str]] = [(0.0, shape(rms[0]))]
    last = 0
    for i, r in enumerate(rms[1:], 1):
        s = shape(r)
        if s != out[-1][1] and i - last >= hold:
            out.append((round(i / fps, 3), s))
            last = i
    if out[-1][1] != "closed":
        out.append((round(len(rms) / fps, 3), "closed"))
    return out


def lipsync_mode() -> str:
    """How mouths move: "syllable" (default, A8: the shapes of the Vietnamese syllables said) or "level" (how loud
    the voice is, A0–A7). $STUDIO_LIPSYNC > config anim.lipsync."""
    import os
    raw = os.environ.get("STUDIO_LIPSYNC")
    if not raw:
        import yaml
        try:
            raw = ((yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}).get("anim") or {}).get("lipsync")
        except OSError:
            raw = None
    return "level" if str(raw or "").strip().lower() == "level" else "syllable"


def _words(base: Path | None) -> dict[str, dict]:
    """Whisper times of each line's syllables (services/media/align.py words.json), only for voices it actually heard."""
    if base is None or not (base / "assets" / "voice" / "timings.json").is_file():
        return {}
    from services.media import align
    try:
        return align.fresh_words(base)
    except (OSError, ValueError, KeyError):
        return {}


def chunks(text: str, n: int = SUB_WORDS) -> list[str]:
    """Subtitle pieces: cut at the end of sentences / clauses first, then long pieces into ~n words — and never a piece
    of 1–2 words left on its own ("…Niblet, chú" / "hamster mê ăn vặt…" was split mid phrase)."""
    pieces = [p.strip() for p in re.split(r"(?<=[.!?…,;:])\s+", text.strip()) if p.strip()]
    out: list[str] = []
    for p in pieces:
        w = p.split()
        if len(w) <= n + 2:                               # a clause stays whole when it nearly fits
            out.append(p)
            continue
        k = -(-len(w) // n)                               # else as many pieces as needed, of even length
        size = -(-len(w) // k)
        out += [" ".join(w[i:i + size]) for i in range(0, len(w), size)]
    merged: list[str] = []
    for p in out:                                         # short clauses together ("Chào cả nhà! Mình là Niblet,")
        if merged and len((merged[-1] + " " + p).split()) <= n:
            merged[-1] = merged[-1] + " " + p
        else:
            merged.append(p)
    return merged or [text]


# ---------------------------------------------------------------- page
def _q(s) -> str:
    return html.escape(str(s), quote=True)


def _js(v) -> str:
    return json.dumps(v, ensure_ascii=False)


CSS = """
*{box-sizing:border-box;margin:0;padding:0}
html,body{width:%(W)dpx;height:%(H)dpx;overflow:hidden;background:#000}
#stage{position:relative;width:%(W)dpx;height:%(H)dpx;overflow:hidden;font-family:"Be Vietnam Pro",sans-serif}
.scene{position:absolute;inset:0}
.bg{position:absolute;inset:0;width:100%%;height:100%%;object-fit:cover;object-position:50%% %(bgy)s}
.char{position:absolute}
.char .act{width:100%%;height:100%%}
.char svg{width:100%%;height:100%%;overflow:visible}
.char.left svg{transform:scaleX(-1)}
.char .eyes,.char .mouth,.char .arms,.char .brows,.char .fx{opacity:0}
.label{position:absolute;left:5%%;top:4%%;padding:.35em .9em;border-radius:.6em;background:#fffdf7;color:#3b2a1f;font-weight:700;
  font-size:%(label)dpx;box-shadow:0 4px 0 #3b2a1f22;border:3px solid #3b2a1f;opacity:0}
.card{position:absolute;left:22%%;top:12%%;width:56%%;background:#fff;padding:2.2%% 2.2%% 1.6%%;box-shadow:0 18px 40px #0003;opacity:0}
.card img{display:block;width:100%%;aspect-ratio:4/3;object-fit:cover}
.card .clipf{display:block;width:100%%;aspect-ratio:4/3;background-repeat:no-repeat}
.card .tag{position:absolute;left:-2%%;top:-3%%;background:#e63946;color:#fff;font-weight:800;font-size:%(tag)dpx;padding:.2em .6em;transform:rotate(-8deg)}
.card .tape{position:absolute;top:-2.2%%;width:22%%;height:5%%;background:#f2d16bcc;transform:rotate(-6deg)}
.card .tape.r{right:6%%;transform:rotate(7deg)}.card .tape.l{left:30%%}
.card .cap{margin-top:.6em;font-weight:700;font-size:%(cap)dpx;color:#3b2a1f;text-align:center}
.card .credit{margin-top:.25em;font-size:%(credit)dpx;color:#8a7766;text-align:center}
.note{position:absolute;left:8%%;right:8%%;top:14%%;padding:.45em .7em;border-radius:.7em;background:#fffdf7;color:#3b2a1f;
  font-weight:800;font-size:%(note)dpx;line-height:1.2;text-align:center;border:4px solid #3b2a1f;box-shadow:0 8px 0 #3b2a1f33;opacity:0}
.sub{position:absolute;left:6%%;right:6%%;top:%(subtop)d%%;text-align:center;color:#fff;font-weight:800;font-size:%(sub)dpx;line-height:1.25;
  text-shadow:0 0 6px #000,0 3px 0 #000,3px 0 0 #000,-3px 0 0 #000,0 -3px 0 #000;opacity:0}
"""


SPRITE_FPS = 15                                     # K2b: frames a second of a clip on a card
SPRITE_W, SPRITE_H = 640, 480                       # one frame (4:3, the card's picture box)
SPRITE_COLS = 10


def clip_sprite(video: Path, out: Path) -> dict:
    """K2b: the clip's frames in one grid picture (≤ 6 s × 15 = 90 frames, 640×480 each, 10 a row) → {frames, cols, rows}."""
    secs = float(subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1",
                                 str(video)], capture_output=True, text=True, check=True).stdout.strip() or 0)
    n = max(1, min(int(round(min(secs, 6.0) * SPRITE_FPS)), 6 * SPRITE_FPS))
    cols = min(SPRITE_COLS, n)
    rows = -(-n // cols)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(video), "-frames:v", "1", "-q:v", "4", "-vf",
                    f"fps={SPRITE_FPS},scale={SPRITE_W}:{SPRITE_H}:force_original_aspect_ratio=increase,"
                    f"crop={SPRITE_W}:{SPRITE_H},tile={cols}x{rows}", str(out)], check=True, capture_output=True)
    return {"frames": n, "cols": cols, "rows": rows}


def _clip_steps(sel: str, sp: dict, at: float) -> list[str]:
    """The timeline steps of a clip card: frame i at at + i / 15 (background-position in % of the grid)."""
    cols, rows = sp["cols"], sp["rows"]
    out = []
    for i in range(sp["frames"]):
        x = (i % cols) * 100 / (cols - 1) if cols > 1 else 0
        y = (i // cols) * 100 / (rows - 1) if rows > 1 else 0
        out.append(f"tl.set('{sel}', {{backgroundPosition: '{x:.4g}% {y:.4g}%'}}, {at + i / SPRITE_FPS:.3f});")
    return out


def _resolve(base: Path, p: str) -> Path:
    f = Path(p)
    return f if f.is_absolute() else (base / f)


def _face(c: str, meta: dict, name: str | None, t: float) -> tuple[list[str], str]:
    """timeline calls showing expression `name` at t (eyes, brows, effect, resting mouth) + that resting mouth."""
    if name and name not in meta["expressions"]:
        raise AnimError(f"{meta['name']} không có biểu cảm {name!r} (có: {', '.join(meta['expressions'])})")
    ex = meta["expressions"][name or "neutral"]
    dflt = meta["defaults"]
    rest = ex.get("mouth") or dflt["mouth"]
    js = [f"tl.set('{c} .eyes:not(.eyes-blink)', {{opacity: 0}}, {t:.3f}); "
          f"tl.set('{c} .eyes-{ex.get('eyes', dflt['eyes'])}', {{opacity: 1}}, {t:.3f});",
          f"tl.set('{c} .brows', {{opacity: 0}}, {t:.3f}); tl.set('{c} .fx', {{opacity: 0}}, {t:.3f});",
          f"tl.set('{c} .mouth', {{opacity: 0}}, {t:.3f}); tl.set('{c} .mouth-{rest}', {{opacity: 1}}, {t:.3f});"]
    if ex.get("brows"):
        js.append(f"tl.set('{c} .brows-{ex['brows']}', {{opacity: 1}}, {t:.3f});")
    if ex.get("fx"):
        js.append(f"tl.fromTo('{c} .fx-{ex['fx']}', {{opacity: 0, scale: 0.6, transformOrigin: '50% 50%'}}, "
                  f"{{opacity: 1, scale: 1, duration: 0.25, ease: 'back.out(2)', immediateRender: false}}, {t:.3f});")
    return js, rest


def _pose(c: str, meta: dict, name: str | None, t: float) -> list[str]:
    if name and name not in meta["poses"]:
        raise AnimError(f"{meta['name']} không có tư thế {name!r} (có: {', '.join(meta['poses'])})")
    arms = meta["poses"][name or "rest"]
    return [f"tl.set('{c} .arms', {{opacity: 0}}, {t:.3f}); tl.set('{c} .arms-{arms}', {{opacity: 1}}, {t:.3f});",
            f"tl.fromTo('{c} .arms-{arms}', {{scale: 0.9, transformOrigin: '50% 60%'}}, "
            f"{{scale: 1, duration: 0.18, ease: 'back.out(3)', immediateRender: false}}, {t:.3f});"]


def _action(c: str, name: str | None, t: float, h: float, busy: dict) -> list[str]:
    """a body move on the character's .act wrapper (nod moves the head), after the last move of that part ended
    (busy: (character, part) → end time), so two moves never fight over the same property."""
    if not name:
        return []
    key = (c, "head" if name == "nod" else "act")
    t = max(t, busy.get(key, 0.0))
    busy[key] = t + ACTIONS[name]
    a = f"{c} > .act"
    return {
        "bounce": [f"tl.to('{a}', {{y: {-h * 0.045:.1f}, duration: 0.16, yoyo: true, repeat: 3, ease: 'sine.out'}}, {t:.3f});"],
        "hop": [f"tl.to('{a}', {{y: {-h * 0.16:.1f}, duration: 0.24, yoyo: true, repeat: 1, ease: 'power2.out'}}, {t:.3f});",
                f"tl.fromTo('{a}', {{scaleY: 0.92, transformOrigin: '50% 100%'}}, {{scaleY: 1, duration: 0.2, immediateRender: false}}, {t:.3f});"],
        "shake": [f"tl.to('{a}', {{x: {h * 0.025:.1f}, duration: 0.06, yoyo: true, repeat: 7, ease: 'none'}}, {t:.3f});",
                  f"tl.set('{a}', {{x: 0}}, {t + 0.5:.3f});"],
        "nod": [f"tl.to('{c} .head', {{y: {h * 0.03:.1f}, duration: 0.15, yoyo: true, repeat: 3, ease: 'sine.inOut'}}, {t:.3f});"],
        "lean": [f"tl.to('{a}', {{rotation: 7, transformOrigin: '50% 100%', duration: 0.3, yoyo: true, repeat: 1, "
                 f"repeatDelay: 0.6, ease: 'sine.inOut'}}, {t:.3f});"],
        "tremble": [f"tl.to('{a}', {{x: {h * 0.008:.1f}, duration: 0.04, yoyo: true, repeat: 23, ease: 'none'}}, {t:.3f});",
                    f"tl.set('{a}', {{x: 0}}, {t + 0.96:.3f});"],
    }[name]


def _move(c: str, how: str, t: float, left: float, w: float, h: float, W: float, out: bool, busy: dict) -> list[str]:
    """entrance (out=False) or exit of a whole character."""
    off = {"left": f"x: {-(left + w + 40):.0f}", "right": f"x: {W - left + 40:.0f}", "bottom": f"y: {h * 1.1:.0f}",
           "fade": "opacity: 0", "pop": "scale: 0, transformOrigin: '50% 100%'"}[how]
    on = {"left": "x: 0", "right": "x: 0", "bottom": "y: 0", "fade": "opacity: 1", "pop": "scale: 1"}[how]
    js = ([f"tl.to('{c}', {{{off}, duration: {MOVE}, ease: 'power2.in'}}, {t:.3f});"] if out else
          [f"tl.fromTo('{c}', {{{off}}}, {{{on}, duration: {MOVE}, ease: '{'back.out(1.6)' if how == 'pop' else 'power2.out'}'}}, {t:.3f});"])
    if how in ("left", "right"):                        # little steps while walking
        busy[(c, "act")] = max(busy.get((c, "act"), 0.0), t + MOVE)
        js.append(f"tl.to('{c} > .act', {{y: {-h * 0.035:.1f}, duration: {MOVE / 6:.3f}, yoyo: true, repeat: 5, ease: 'sine.out'}}, {t:.3f});")
    return js


TRANSITION_S = 0.5      # ADR-0053: a scene comes in over the one before, never a hard cut (unless the plan says "cut")
SOFT_S = 0.1            # subtitles fade in / out this fast (a hard switch flickers)


def _soft(el: str, t0: float, t1: float) -> list[str]:
    """el shows from t0 to t1, fading in and out (just switched when the piece is too short to fade)."""
    if t1 - t0 < 3 * SOFT_S:
        return [f"tl.set('{el}', {{opacity: 1}}, {t0:.3f}); tl.set('{el}', {{opacity: 0}}, {t1:.3f});"]
    return [f"tl.fromTo('{el}', {{opacity: 0}}, {{opacity: 1, duration: {SOFT_S}, ease: 'none', immediateRender: false}}, {t0:.3f}); "
            f"tl.to('{el}', {{opacity: 0, duration: {SOFT_S}, ease: 'none'}}, {t1 - SOFT_S:.3f});"]


def _transition(prev: str, cur: str, how: str, t: float, d: float) -> list[str]:
    """scene `cur` comes in over `prev` from t (prev stays on screen until t + d: its clip is longer by d)."""
    ease = "power2.inOut"
    if how == "cut":
        return []
    if how == "slide":                                  # pushes the old one aside
        return [f"tl.fromTo('{cur}', {{xPercent: 100}}, {{xPercent: 0, duration: {d}, ease: '{ease}'}}, {t:.3f});",
                f"tl.fromTo('{prev}', {{xPercent: 0}}, {{xPercent: -30, duration: {d}, ease: '{ease}', immediateRender: false}}, {t:.3f});"]
    if how == "zoom":
        return [f"tl.fromTo('{cur}', {{opacity: 0, scale: 1.12, transformOrigin: '50% 50%'}}, "
                f"{{opacity: 1, scale: 1, duration: {d}, ease: '{ease}'}}, {t:.3f});"]
    if how == "wipe":                                   # uncovered from the right edge to the left
        return [f"tl.fromTo('{cur}', {{clipPath: 'inset(0% 0% 0% 100%)'}}, {{clipPath: 'inset(0% 0% 0% 0%)', duration: {d}, "
                f"ease: '{ease}'}}, {t:.3f});"]
    if how != "fade":
        raise AnimError(f"Không có kiểu chuyển cảnh {how!r} (fade · slide · zoom · wipe · cut)")
    return [f"tl.fromTo('{cur}', {{opacity: 0}}, {{opacity: 1, duration: {d}, ease: 'power1.inOut'}}, {t:.3f});"]


def level_voice(src: Path, dst: Path, target: float = VOICE_LUFS) -> float:
    """dst = src lifted (or lowered) to `target` LUFS, peaks held under −1 dB → the gain in dB (0 when it cannot be measured)."""
    from libs.platform.env import loudness                # (beat's, shared: ADR-0018)
    i = loudness(src)
    gain = 0.0 if i is None else round(max(-12.0, min(15.0, target - i)), 1)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-af", f"volume={gain}dB,alimiter=limit=0.89:level=false",
                    "-ar", "48000", "-ac", "1", str(dst)], check=True)
    return gain


# A tall frame (9:16) is ~2 characters wide: 3–4 side by side hide each other's faces (owner 2026-12-06). When the heads
# of a scene overlap too much, the characters stand like a group photo instead: a front row at the sides, a back row a
# step higher and smaller between them — every face shows. (x, y, scale, z) by the order of the plan's own x.
GROUP_ROWS = {
    2: [(0.27, 0.8, 0.85, 2), (0.73, 0.8, 0.85, 2)],
    3: [(0.24, 0.82, 0.82, 2), (0.5, 0.72, 0.72, 1), (0.76, 0.82, 0.82, 2)],
    4: [(0.22, 0.82, 0.8, 2), (0.37, 0.7, 0.68, 1), (0.63, 0.7, 0.68, 1), (0.78, 0.82, 0.8, 2)],
}
HEAD_PART = 0.4         # the top of a character's box holds its head
CROWDED = 0.3           # two heads sharing more than this part of the narrower one's width (and the same height) = crowded
# ADR-0053 (2026-12-09): characters stand in the lower third (~24 % of the frame's height) so the top half holds the
# picture cards / the map. puppet.json "height_ratio" stays as drawn (0.36 for all of them) and now only says how tall a
# character is next to the others: 0.36 = the standard size.
CHAR_HEIGHT = 0.24
REF_HEIGHT = 0.36


def _box(meta: dict, ch: dict, W: float, H: float, size: float = CHAR_HEIGHT) -> tuple[float, float, float, float]:
    h = size * meta.get("height_ratio", REF_HEIGHT) / REF_HEIGHT * H * float(ch.get("scale", 1))
    w = h * meta["view_box"][0] / meta["view_box"][1]
    return float(ch.get("x", 0.5)) * W - w / 2, float(ch.get("y", 0.8)) * H - h, w, h


def crowded(chars: list[dict], metas: list[dict], W: float, H: float, size: float = CHAR_HEIGHT) -> bool:
    """Do two characters' heads cover each other (as the plan places them)?"""
    boxes = [_box(m, c, W, H, size) for c, m in zip(chars, metas)]
    for i, (l1, t1, w1, h1) in enumerate(boxes):
        for l2, t2, w2, h2 in boxes[i + 1:]:
            dx = min(l1 + w1, l2 + w2) - max(l1, l2)
            dy = min(t1 + h1 * HEAD_PART, t2 + h2 * HEAD_PART) - max(t1, t2)
            if dy > 0 and dx > CROWDED * min(w1, w2):
                return True
    return False


def arrange(chars: list[dict], metas: list[dict], W: float, H: float, size: float = CHAR_HEIGHT) -> list[dict]:
    """The characters of one scene with x / y / scale / z to use: the plan's own, or the group rows (tall frame, crowded)."""
    n = len(chars)
    if H <= W or n not in GROUP_ROWS or not crowded(chars, metas, W, H, size):
        return [{**c, "z": 1} for c in chars]
    order = sorted(range(n), key=lambda i: (float(chars[i].get("x", 0.5)), i))
    out = [dict(c) for c in chars]
    for slot, i in enumerate(order):
        x, y, scale, z = GROUP_ROWS[n][slot]
        out[i].update(x=x, y=y, scale=scale, z=z)
    return out


def build(anim: dict, out: Path, base: Path | None = None, fps: int = FPS, language: str = "vi") -> dict:
    """animation dict → out/index.html + out/media/* → summary {duration_s, scenes, lines, page}. language "en" (ADR-0062):
    the mouths follow English words (services/media/viseme.py)."""
    from libs.contracts import schemas
    schemas.validate("animation", anim)
    base = base or out
    W, H = int(anim.get("width", 1080)), int(anim.get("height", 1920))
    media = out / "media"
    media.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(GSAP, media / GSAP.name)
    unit = min(W, H) / 1080
    fonts = font_faces(media)
    css = fonts + CSS % {"W": W, "H": H, "label": 40 * unit, "tag": 34 * unit, "cap": 40 * unit, "credit": 26 * unit, "note": 58 * unit,
                 "sub": 54 * unit, "subtop": 84 if H > W else 89,     # wide: under the characters' feet
                 # square backgrounds: a tall frame shows their full height, a wide one their band y 640..1720 of 1920
                 "bgy": "100%" if H > W else "76%"}
    size = float(anim.get("char_height", CHAR_HEIGHT))
    body, tl = [], ["const tl = gsap.timeline({paused: true});"]
    clips = []                                              # (sid, start, end, inner html, audio tags) of each scene
    from services.media import viseme
    lipsync = lipsync_mode()
    words = _words(base) if lipsync == "syllable" else {}
    lip = {"whisper": 0, "estimate": 0, "level": 0}
    cursor, n_lines, used, busy = 0.0, 0, {}, {}
    map_css = False
    for si, sc in enumerate(anim["scenes"]):
        start = cursor
        sid = f"s{si}"
        is_map = sc.get("background") == "map"
        if is_map != ("map" in sc):
            raise AnimError(f"Cảnh {si + 1}: phông \"map\" đi cùng khối \"map\" (nơi được nhắc tới) — thiếu một trong hai")
        if not is_map:
            bg = BACKGROUNDS / f"{sc.get('background', 'room')}.svg"
            if not bg.is_file():
                raise AnimError(f"Không có phông {sc.get('background')!r} (library/animation/backgrounds/)")
            shutil.copyfile(bg, media / bg.name)
        # timing of the lines (the voice files decide)
        t = start + float(sc.get("lead_in", LEAD_IN))
        timed = []
        for ln in sc["lines"]:
            a = _resolve(base, ln["audio"])
            if not a.is_file():
                raise AnimError(f"Không thấy file giọng {ln['audio']}")
            d = duration(a)
            name = f"{sid}-l{len(timed)}.wav"               # every voice at the same loudness (the mouth still reads the original)
            level_voice(a, media / name)
            timed.append((t, d, ln, a, name))
            t += d + float(ln.get("pause_after", PAUSE))
        end = max(t + float(sc.get("tail", TAIL)), start + float(sc.get("min_duration_s", 0)))
        if is_map:                                         # ADR-0053 K3: zoom to the places, pins drop, the route draws
            from services.media import maps
            spec = sc["map"]
            mhtml, mtl, _ = maps.scene(sid, spec, W, H, start + float(spec.get("at", 0)), unit)
            parts = [mhtml]
            tl.extend(mtl)
            if not map_css:
                css += maps.css(unit)
                map_css = True
        else:
            parts = [f'<img class="bg" src="media/{bg.name}" alt="">']
        # characters
        sel = []
        for ch in sc["characters"]:
            used[ch["puppet"]] = used.get(ch["puppet"]) or load_puppet(ch["puppet"])
        placed = arrange(sc["characters"], [used[ch["puppet"]][0] for ch in sc["characters"]], W, H, size)
        rows = any(p["z"] != 1 for p in placed)
        for ci, ch in enumerate(placed):
            meta, svg = used[ch["puppet"]]
            left, top, w, h = _box(meta, ch, W, H, size)
            cid = f"{sid}c{ci}"
            c = f"#{cid}"
            parts.append(f'<div id="{cid}" class="char {"left" if ch.get("facing") == "left" else "right"}" '
                         f'style="left:{left:.0f}px;top:{top:.0f}px;width:{w:.0f}px;height:{h:.0f}px'
                         + (f';z-index:{ch["z"]}' if rows else "")       # the group rows: the back row behind
                         + f'"><div class="act">{svg}</div></div>')
            tl.extend(_pose(c, meta, ch.get("pose"), start)[:1])
            face, rest = _face(c, meta, ch.get("expression"), start)
            tl.extend(face)
            sel.append((c, meta, rest, h))
            if ch.get("enter"):
                at = start + float(ch.get("enter_at", 0))
                if "enter_line" in ch:                        # arrives just as that line starts
                    k = int(ch["enter_line"])
                    if k >= len(timed):
                        raise AnimError(f"Cảnh {si + 1}: enter_line {k} — cảnh chỉ có {len(timed)} câu")
                    at = max(start, timed[k][0] - MOVE - 0.05)
                tl.extend(_move(c, ch["enter"], at, left, w, h, W, out=False, busy=busy))
            if ch.get("exit"):
                tl.extend(_move(c, ch["exit"], start + float(ch.get("exit_at", end - start - MOVE - 0.1)), left, w, h, W, out=True, busy=busy))
            reps = max(1, int((end - start) / 1.1))
            tl.append(f"tl.to('{c} .breath', {{scaleY: 1.022, transformOrigin: '50% 100%', duration: 1.1, yoyo: true, "
                      f"repeat: {reps}, ease: 'sine.inOut'}}, {start:.3f});")
            rnd = random.Random(1000 * si + ci)
            b = start + rnd.uniform(1.2, 2.5)
            while b < end - 0.3:                          # blinks: the eyelid layer covers whatever eyes are shown
                tl.append(f"tl.set('{c} .eyes-blink', {{opacity: 1}}, {b:.3f}); tl.set('{c} .eyes-blink', {{opacity: 0}}, {b + 0.12:.3f});")
                b += rnd.uniform(2.8, 4.6)
        # lines: pose + expression, mouth with the voice, talk bob, subtitles, the voice itself
        audio_tags, subs = [], []
        for li, (t0, d, ln, a, name) in enumerate(timed):
            n_lines += 1
            who = int(ln.get("who", 0))
            if who >= len(sel):
                raise AnimError(f"Câu {li + 1} của cảnh {si + 1}: không có nhân vật số {who}")
            c, meta, _, h = sel[who]
            tl.extend(_pose(c, meta, ln.get("pose"), t0))
            if ln.get("expression"):
                face, rest = _face(c, meta, ln["expression"], t0)
                tl.extend(face)
                sel[who] = (c, meta, rest, h)
            rest = sel[who][2]
            tl.extend(_action(c, ln.get("action"), t0, h, busy))
            if lipsync == "syllable" and ln.get("text"):  # A8: the mouth follows the syllables (services/media/viseme.py)
                w = words.get(ln.get("section") or "")
                track = viseme.track(ln["text"], loudness_per_frame(a, viseme.RATE), fps, words=w["words"] if w else None,
                                     language=language)
                lip["whisper" if w else "estimate"] += 1
            else:
                track = mouth_track(loudness_per_frame(a, fps), fps)
                lip["level"] += 1
            for tt, st in track:                           # the expression's own mouth stands in for "closed"
                st = rest if st == "closed" else st
                tl.append(f"tl.set('{c} .mouth', {{opacity: 0}}, {t0 + tt:.3f}); tl.set('{c} .mouth-{st}', {{opacity: 1}}, {t0 + tt:.3f});")
            tl.append(f"tl.set('{c} .mouth', {{opacity: 0}}, {t0 + d:.3f}); tl.set('{c} .mouth-{rest}', {{opacity: 1}}, {t0 + d:.3f});")
            for r in ln.get("reactions", []):              # the others react while this one talks
                rw = int(r["who"])
                if rw >= len(sel):
                    raise AnimError(f"Câu {li + 1} của cảnh {si + 1}: không có nhân vật số {rw} để phản ứng")
                rc, rmeta, _, rh = sel[rw]
                at = t0 + float(r.get("at", 0.3))
                if r.get("pose"):
                    tl.extend(_pose(rc, rmeta, r["pose"], at))
                if r.get("expression"):
                    face, rrest = _face(rc, rmeta, r["expression"], at)
                    tl.extend(face)
                    sel[rw] = (rc, rmeta, rrest, rh)
                tl.extend(_action(rc, r.get("action"), at, rh, busy))
            bobs = max(1, int(d / 0.44))
            tl.append(f"tl.to('{c} .head', {{rotation: 2.2, transformOrigin: '50% 75%', duration: 0.22, yoyo: true, "
                      f"repeat: {bobs * 2 - 1}, ease: 'sine.inOut'}}, {t0:.3f});")
            audio_tags.append(f'<audio id="{sid}a{li}" data-start="{t0:.3f}" data-duration="{d:.3f}" data-track-index="1" '
                              f'src="media/{name}"></audio>')
            parts_ = chunks(ln.get("text", ""))
            total_chars = sum(len(p) for p in parts_) or 1
            ct = t0
            for k, p in enumerate(parts_):
                cd = d * len(p) / total_chars
                sub_id = f"{sid}l{li}k{k}"
                subs.append(f'<div id="{sub_id}" class="sub">{_q(p)}</div>')
                tl.extend(_soft(f"#{sub_id}", ct, ct + cd))
                ct += cd
        for c, meta, _, _ in sel:                          # back to rest after the last line
            tl.append(f"tl.set('{c} .arms', {{opacity: 0}}, {t - 0.1:.3f}); tl.set('{c} .arms-{meta['defaults']['arms']}', {{opacity: 1}}, {t - 0.1:.3f});")
        # cards, label
        for k, cd in enumerate(sc.get("cards", [])):
            kid = f"{sid}card{k}"
            a0 = start + float(cd.get("at", 0.6))
            if cd.get("kind") == "note":                   # a line of big text (ADR-0053): pops in
                parts.append(f'<div id="{kid}" class="note">{_q(cd["text"])}</div>')
                tl.append(f"tl.fromTo('#{kid}', {{scale: 0.6, opacity: 0, transformOrigin: '50% 50%'}}, {{scale: 1, opacity: 1, "
                          f"duration: 0.45, ease: 'back.out(2)'}}, {a0:.3f});")
            else:
                img = _resolve(base, cd["image"])
                if not img.is_file():
                    raise AnimError(f"Không thấy ảnh {cd['image']}")
                iname = f"{sid}-card{k}{img.suffix.lower()}"
                shutil.copyfile(img, media / iname)
                shot = f'<img src="media/{iname}" alt="">'
                if cd.get("video"):                        # K2b: the clip plays in the frame (one grid of its frames)
                    vid = _resolve(base, cd["video"])
                    if not vid.is_file():
                        raise AnimError(f"Không thấy đoạn phim {cd['video']}")
                    sname = f"{sid}-card{k}-clip.jpg"
                    sp = clip_sprite(vid, media / sname)
                    shot = (f'<div id="{kid}c" class="clipf" style="background-image:url(media/{sname});'
                            f'background-size:{sp["cols"] * 100}% {sp["rows"] * 100}%;background-position:0% 0%"></div>')
                    tl.extend(_clip_steps(f"#{kid}c", sp, a0))
                parts.append(f'<div id="{kid}" class="card"><span class="tape l"></span><span class="tape r"></span>'
                             f'<span class="tag">{_q(cd.get("tag", "PHIM THẬT" if cd.get("video") else "ẢNH THẬT"))}</span>{shot}'
                             f'<div class="cap">{_q(cd.get("caption", ""))}</div><div class="credit">{_q(cd.get("credit", ""))}</div></div>')
                tl.append(f"tl.fromTo('#{kid}', {{xPercent: 120, rotation: 14, opacity: 0}}, {{xPercent: 0, rotation: -3, opacity: 1, "
                          f"duration: 0.6, ease: 'back.out(1.5)'}}, {a0:.3f});")
            if "until" in cd:          # taken away on purpose; otherwise the card stays and the scene change takes it
                a1 = start + float(cd["until"])
                tl.append(f"tl.to('#{kid}', {{opacity: 0, y: -40, duration: 0.35}}, {max(a0 + 0.6, a1 - 0.35):.3f});")
        if sc.get("label"):
            parts.append(f'<div id="{sid}label" class="label">{_q(sc["label"])}</div>')
            tl.append(f"tl.fromTo('#{sid}label', {{opacity: 0, y: -20}}, {{opacity: 1, y: 0, duration: 0.4}}, {start + 0.2:.3f});")
        if si:
            tl.extend(_transition(f"#s{si - 1}", f"#{sid}", sc.get("transition", "fade"), start,
                                  float(sc.get("transition_s", TRANSITION_S))))
        clips.append((sid, start, end, "".join(parts) + "".join(subs), audio_tags))
        cursor = end
    for si, (sid, start, end, inner, audio_tags) in enumerate(clips):
        # the scene after this one comes in over it (ADR-0053): this one stays on screen through that transition. Clips
        # that overlap cannot share a track (HyperFrames), so scenes take tracks 0 and 2 in turn (1 = the voices); the
        # later scene is on top as it comes later in the page (the track number does not layer).
        nxt = anim["scenes"][si + 1] if si + 1 < len(clips) else None
        over = float(nxt.get("transition_s", TRANSITION_S)) if nxt and nxt.get("transition", "fade") != "cut" else 0.0
        body.append(f'<section id="{sid}" class="clip scene" data-start="{start:.3f}" data-duration="{end - start + over:.3f}" '
                    f'data-track-index="{2 if si % 2 else 0}">{inner}</section>')
        body.extend(audio_tags)
    tl.append(f"tl.set({{}}, {{}}, {cursor:.3f});")        # the timeline lasts the whole video
    page = f"""<!doctype html>
<html lang="vi"><head><meta charset="utf-8"><title>{_q(anim.get('title', 'Hoạt hình rối'))}</title>
<style>{css}</style><script src="media/{GSAP.name}"></script></head>
<body>
<div id="stage" data-composition-id="{COMPOSITION}" data-start="0" data-duration="{cursor:.3f}" data-width="{W}" data-height="{H}">
{chr(10).join(body)}
</div>
<script>
{chr(10).join(tl)}
window.__timelines = window.__timelines || {{}};
window.__timelines[{_js(COMPOSITION)}] = tl;
// preview: index.html?t=3.5 shows that moment (HyperFrames seeks the timeline itself when rendering)
const _t = new URLSearchParams(location.search).get('t');
if (_t !== null) {{
  const t = parseFloat(_t) || 0;
  document.querySelectorAll('.scene').forEach((s) => {{
    const a = parseFloat(s.dataset.start), d = parseFloat(s.dataset.duration);
    s.style.display = t >= a && t < a + d ? '' : 'none';
  }});
  tl.seek(t, false);
  document.fonts.ready.then(() => {{ document.body.dataset.ready = '1'; }});
}}
// studio preview (index.html?preview=1): window.__preview comes from media/{PREVIEW_JS} (wall-clock playback), added
// only then — HyperFrames lints the page and the scripts it names, and never opens it with ?preview
if (new URLSearchParams(location.search).has('preview')) {{
  const s = document.createElement('script');
  s.src = 'media/{PREVIEW_JS}';
  document.body.appendChild(s);
}}
</script>
</body></html>
"""
    (media / PREVIEW_JS).write_text(PREVIEW_SCRIPT, encoding="utf-8")
    (out / "index.html").write_text(page, encoding="utf-8")
    summary = {"page": str(out / "index.html"), "duration_s": round(cursor, 2), "scenes": len(anim["scenes"]), "lines": n_lines,
               "width": W, "height": H, "lipsync": {k: v for k, v in lip.items() if v}}
    (out / "animation.json").write_text(json.dumps(anim, ensure_ascii=False, indent=2), encoding="utf-8")
    return summary


# ---------------------------------------------------------------- A0 trial
TRIAL_LINES = [
    ("Chào cả nhà! Mình là Niblet, chú hamster mê ăn vặt nhất khu vườn.", "wave", "happy"),
    ("Các bạn biết không? Má hamster nhét được đồ ăn to gần bằng cả cái đầu đấy!", "point", "surprised"),
]
SHEET_BAG_CROP = "crop=iw*0.24:ih*0.135:iw*0.502:ih*0.596"        # "chi tiết túi hạt" of Niblet's sheet


def trial(out: Path, voice: str | None = None) -> dict:
    """A0: Niblet in the room, 2 lines read by the studio TTS (VieNeu), the seed-bag detail of the sheet as a card."""
    meta, _ = load_puppet("niblet")
    out.mkdir(parents=True, exist_ok=True)
    vd = out / "voice"
    vd.mkdir(exist_ok=True)
    todo = [(i, text) for i, (text, _, _) in enumerate(TRIAL_LINES) if not (vd / f"l{i}.wav").is_file()]
    if todo:
        from services.media.tts import _engine, _tts_config         # imports set up the HF cache (libs.platform.env)
        cfg = _tts_config()
        provider, v = cfg.get("provider", "vieneu"), voice or cfg["voice"]
        print(f"▶ Đọc {len(todo)} câu bằng {provider} · {v}", flush=True)
        speak = _engine(provider)
        for i, text in todo:
            speak(text, v, vd / f"l{i}.wav")
            print(f"  ✔ câu {i + 1}", flush=True)
    cards = []
    from libs.platform.platform import local_path
    sheet = local_path(meta.get("source_sheet", ""))
    if sheet.is_file():
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(sheet), "-vf", SHEET_BAG_CROP, str(out / "card.jpg")], check=True)
        cards = [{"image": "card.jpg", "tag": "ẢNH MẪU", "caption": "Túi đựng hạt hướng dương của Niblet",
                  "credit": "Bảng nhân vật Niblet", "at": 4.2, "until": 9.5}]
    anim = {"title": "A0 · Niblet", "width": 1080, "height": 1920, "scenes": [{
        "background": "room", "label": "Hang của Niblet · sáng thứ Hai",
        "characters": [{"puppet": "niblet", "x": 0.42, "y": 0.8, "scale": 1.25, "facing": "right"}],
        "lines": [{"who": 0, "audio": f"voice/l{i}.wav", "text": text, "pose": pose, "expression": ex}
                  for i, (text, pose, ex) in enumerate(TRIAL_LINES)],
        "cards": cards}]}
    return build(anim, out, base=out)


# ---------------------------------------------------------------- A1 demo
# scene → (background, label, characters, lines); a line = (who, text, pose, expression, action, reactions)
DEMO = [
    ("burrow", "Hang của Niblet · sáng sớm",
     [{"puppet": "niblet", "x": 0.3, "expression": "sleepy"},
      {"puppet": "biscuit", "x": 0.72, "facing": "left", "enter": "right", "enter_line": 0}],
     [(1, "Niblet ơi! Dậy đi, trời sáng rồi!", "wave", "happy", "bounce", [{"who": 0, "expression": "surprised", "action": "hop", "at": 0.7}]),
      (0, "Ơ, Biscuit à? Mình đang mơ thấy cả núi hạt hướng dương mà!", "shrug", "doubt", None, []),
      (1, "Đi công viên với mình nhé, Clop và Summit đang đợi đấy!", "point", "happy", "hop", [{"who": 0, "expression": "happy", "at": 1.0}]),
      (0, "Được luôn! Nhưng cho mình mang theo túi hạt đã!", "cheer", "laugh", "bounce", [{"who": 1, "expression": "laugh", "action": "nod"}])]),
    ("park", "Công viên · buổi sáng",
     [{"puppet": "clop", "x": 0.2}, {"puppet": "summit", "x": 0.5, "facing": "left"},
      {"puppet": "noodle", "x": 0.8, "facing": "left", "enter": "right", "enter_line": 2}],
     [(1, "Hôm nay mình sẽ leo lên ngọn đồi cao nhất!", "cheer", "proud", "hop", [{"who": 0, "action": "nod", "at": 1.2}]),
      (0, "Từ từ thôi Summit, đi chậm mà chắc nhé.", "think", "neutral", "nod", [{"who": 1, "expression": "nervous", "at": 0.8}]),
      (2, "Chờ mình với! Mình vừa tìm thấy một tổ kiến!", "wave", "surprised", "bounce",
       [{"who": 1, "expression": "laugh", "action": "bounce", "at": 0.8}, {"who": 0, "expression": "happy", "at": 1.0}])]),
]


def demo(out: Path, wide: bool = False) -> dict:
    """A1: two back-and-forth scenes (burrow, park), every character with its own voice (puppet.json "voice")."""
    out.mkdir(parents=True, exist_ok=True)
    vd = out.parent / "voice"                    # shared by the 9:16 and the 16:9 version
    vd.mkdir(exist_ok=True)
    book = vd / "lines.json"
    have = json.loads(book.read_text(encoding="utf-8")) if book.is_file() else {}
    want, todo = {}, []
    for si, (_, _, chars, lines) in enumerate(DEMO):
        for li, (who, text, *_rest) in enumerate(lines):
            voice = load_puppet(chars[who]["puppet"])[0].get("voice")
            if not voice:
                raise AnimError(f"{chars[who]['puppet']} chưa có \"voice\" trong puppet.json")
            key = f"s{si}l{li}"
            want[key] = [voice, text]
            if have.get(key) != [voice, text] or not (vd / f"{key}.wav").is_file():
                todo.append((key, voice, text))
    if todo:
        from services.media.tts import _engine, _tts_config
        cfg = _tts_config()
        provider = cfg.get("provider", "vieneu")
        print(f"▶ Đọc {len(todo)} câu bằng {provider}", flush=True)
        speak = _engine(provider)
        for key, voice, text in todo:
            speak(text, voice, vd / f"{key}.wav")
            have[key] = [voice, text]
            book.write_text(json.dumps(have, ensure_ascii=False, indent=1), encoding="utf-8")
            print(f"  ✔ {key} · {voice}", flush=True)
    W, H = (1920, 1080) if wide else (1080, 1920)
    scenes = []
    for si, (bg, label, chars, lines) in enumerate(DEMO):
        scenes.append({"background": bg, "label": label, "tail": 1.0, "lead_in": 1.2 if si == 0 else 0.6,
                       # a tall frame is narrow: three characters side by side need to be smaller
                       "characters": [{**c, "y": 0.8, "scale": 1.3 if wide else (1.0 if len(chars) < 3 else 0.82)}
                                      for c in chars],
                       "lines": [{"who": who, "audio": f"../voice/s{si}l{li}.wav", "text": text, "pose": pose, "expression": ex,
                                  **({"action": act} if act else {}), **({"reactions": re} if re else {})}
                                 for li, (who, text, pose, ex, act, re) in enumerate(lines)]})
    return build({"title": "A1 · Niblet và các bạn", "width": W, "height": H, "scenes": scenes}, out, base=out)


def default_out(name: str = "trial") -> Path:
    from libs.platform import artifacts                  # ADR-0021: a scratch folder of data_dir(), not a job
    return artifacts.store().local_path("_anim", name)


def main(args: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Hoạt hình rối 2D: animation.json → trang HyperFrames")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("compose")
    p.add_argument("animation", type=Path)
    p.add_argument("--out", type=Path, required=True)
    p = sub.add_parser("sheet", help="ảnh xem trước mọi tư thế / biểu cảm / miệng của nhân vật rối (+ avatar.png)")
    p.add_argument("puppet", nargs="*", help="id (trống: mọi nhân vật)")
    p = sub.add_parser("avatar", help="chỉ ảnh đại diện nhỏ (avatar.png) của nhân vật rối")
    p.add_argument("puppet", nargs="*", help="id (trống: mọi nhân vật)")
    p = sub.add_parser("demo", help="A1: 2 cảnh nói qua lại (hang, công viên), mỗi nhân vật 1 giọng")
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--wide", action="store_true", help="16:9 (1920×1080) thay cho 9:16")
    p = sub.add_parser("trial")
    p.add_argument("--out", type=Path, default=None)
    p.add_argument("--voice", default=None)
    a = ap.parse_args(args)
    from libs.platform import result
    try:
        if a.cmd in ("sheet", "avatar"):
            done = [str((sheet if a.cmd == "sheet" else avatar)(pid)) for pid in (a.puppet or puppets())]
            result.data(sheets=done)
            for f in done:
                print(f"✅ {f}", flush=True)
            return 0
        if a.cmd == "compose":
            anim = json.loads(a.animation.read_text(encoding="utf-8"))
            s = build(anim, a.out, base=a.animation.parent)
        elif a.cmd == "demo":
            s = demo(a.out or default_out("demo") / ("16x9" if a.wide else "9x16"), a.wide)
        else:
            s = trial(a.out or default_out(), a.voice)
    except AnimError as exc:
        raise SystemExit(f"✘ {exc}") from exc
    result.data(**s)
    print(f"✅ Trang hoạt hình: {s['page']} · {s['duration_s']} s · {s['lines']} câu · {s['width']}×{s['height']}", flush=True)
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("puppet", main))
