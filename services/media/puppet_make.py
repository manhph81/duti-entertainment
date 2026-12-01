"""Character sheet (PROMPT folder) → 2D puppet in library/puppets/<id>/ (docs/ANIMATION-PLAN.md A2).

A vision model reads the sheet and draws the character's own art (art.svg: back / body / head) + its rig (puppet.json);
the shared kit (services/media/puppet_kit.py) adds eyes, brows, mouths, effects and arms. How to draw: skills/directors/puppet_make.md.

Engines (services/creative/engine.py names):
  chat    the agent in the chat window: `make` writes the prompt, the agent answers with 2 FILE blocks → `apply`
  claude  `claude -p` (Read only) — up to 3 rounds to fix errors, then 1–2 rounds where it looks at compare.png
(local Ollama / API models through local-ai-agent take text only: they cannot see the sheet.)

Every answer goes through `apply` → `check`:
  sanitize art.svg (allow-list of shapes / attributes, ids prefixed with the puppet id so two puppets on one page never
  share a gradient id, nothing that runs or loads) · schema · rig inside the frame · the kit builds every layer ·
  preview.png (every pose / expression / mouth) + compare.png (the sheet next to the puppet).
A new puppet is "status": "draft" until approved (`approve`, later the UI tab); drafts never overwrite approved ones.

  uv run python -m services.media.puppet_make list [<folder>]
  uv run python -m services.media.puppet_make make <sheet.jpg> | --all <folder> [--engine chat|claude] [--note "…"]
  uv run python -m services.media.puppet_make apply <answer.txt> --sheet <sheet.jpg> [--force]
  uv run python -m services.media.puppet_make check <id>
  uv run python -m services.media.puppet_make approve <id> [--voice "Mai Anh"]
"""

from __future__ import annotations

import argparse
import datetime as dt
import html
import json
import os
import re
import shutil
import subprocess
import unicodedata
import xml.etree.ElementTree as ET
from pathlib import Path

from libs.platform import PROJECT_ROOT, capabilities
from libs.platform.platform import local_path
from services.media import puppet as P
from libs.contracts.animation import CLAUDE_CAP, ENGINES, MakeError, default_engine, prompt_dir  # noqa: F401 (read side, ADR-0018)

SKILL = PROJECT_ROOT / "skills" / "directors" / "puppet_make.md"
SHIPPED = PROJECT_ROOT / "library" / "puppets"          # the contract + the example puppets that come with the studio
CONTRACT = SHIPPED / "README.md"
EXAMPLES = ("biscuit", "clop")
SHEET_EXT = (".jpg", ".jpeg", ".png", ".webp")
FILE_RE = re.compile(r"<<<FILE\s+([^\s>]+)\s*>>>[ \t]*\n(.*?)\n?[ \t]*<<<END>>>", re.S)
SVG_NS = "http://www.w3.org/2000/svg"
VIEW_W, VIEW_H = 400, 480
FIX_ROUNDS, LOOK_ROUNDS = 3, 2

ALLOWED_EL = {"g", "path", "circle", "ellipse", "rect", "line", "polyline", "polygon",
              "defs", "linearGradient", "radialGradient", "stop"}
ALLOWED_ATTR = {"id", "d", "cx", "cy", "r", "rx", "ry", "x", "y", "width", "height", "x1", "y1", "x2", "y2", "points",
                "fill", "fill-opacity", "fill-rule", "stroke", "stroke-width", "stroke-linecap", "stroke-linejoin",
                "stroke-opacity", "stroke-dasharray", "opacity", "transform", "offset", "stop-color", "stop-opacity",
                "gradientUnits", "gradientTransform", "fx", "fy", "fr", "spreadMethod"}
SAFE_VALUE = re.compile(r"^[\w\s#.,%()+\-/:]*$")          # numbers, colours, transforms, url(#id)
URL_RE = re.compile(r"url\(\s*#([\w-]+)\s*\)")


# ---------------------------------------------------------------- where things are
# prompt_dir(): libs/contracts/animation.py (the task anim_character and the bff read it too)


def sheets(folder: Path) -> list[Path]:
    """Images directly in `folder` (never anything else, never sub-folders), goc2 before goc10."""
    folder = local_path(str(folder))
    if not folder.is_dir():
        raise MakeError(f"Không thấy thư mục {folder}")
    key = lambda p: ([int(t) if t.isdigit() else t for t in re.split(r"(\d+)", p.stem.lower())], p.suffix.lower())
    return sorted((p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in SHEET_EXT), key=key)


def work_dir(sheet: Path) -> Path:
    d = P.default_out("characters/" + re.sub(r"[^\w-]", "_", sheet.stem)[:60])   # projects/_anim/… (ADR-0021)
    d.mkdir(parents=True, exist_ok=True)
    return d


def made_from(sheet: Path) -> str | None:
    """id of the puppet drawn from this sheet, if any."""
    for pid in P.puppets():
        src = json.loads((P.PUPPETS / pid / "puppet.json").read_text(encoding="utf-8")).get("source_sheet") or ""
        if src and Path(src.replace("\\", "/")).name.lower() == sheet.name.lower():
            return pid
    return None


def slug(name: str) -> str:
    s = unicodedata.normalize("NFKD", name.replace("đ", "d").replace("Đ", "D"))
    s = "".join(c for c in s if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", s).strip("-")[:40]


# ---------------------------------------------------------------- SVG cleaning
def _local(tag: str) -> str:
    return tag.split("}", 1)[-1]


def _ser(el: ET.Element, pid: str, depth: int = 2) -> str:
    """Re-written by hand from the parsed tree: only allowed tags / attributes ever reach the file."""
    tag = _local(el.tag)
    own = lambda i: i if i.startswith(f"{pid}-") else f"{pid}-{i}"        # cleaning twice changes nothing
    attrs = []
    for k, v in el.attrib.items():
        k = _local(k)
        if k == "id":
            v = own(v)
        v = URL_RE.sub(lambda m: f"url(#{own(m.group(1))})", v)
        attrs.append(f' {k}="{html.escape(v, quote=True)}"')
    pad = "\n" + "  " * depth
    inner = "".join(_ser(c, pid, depth + 1) for c in el)
    if inner or tag in ("g", "defs", "linearGradient", "radialGradient"):
        return f"{pad}<{tag}{''.join(attrs)}>{inner}{pad}</{tag}>"
    return f"{pad}<{tag}{''.join(attrs)}/>"


def _clean(el: ET.Element, removed: list[str], where: str) -> None:
    for child in list(el):
        tag = _local(child.tag) if isinstance(child.tag, str) else ""
        if tag not in ALLOWED_EL:
            el.remove(child)
            removed.append(f"{where}: thẻ <{tag or 'chú thích'}>")
            continue
        for k in list(child.attrib):
            v = child.attrib[k]
            name = _local(k)
            bad_url = "url(" in URL_RE.sub("", v)                      # only url(#local-id)
            if name not in ALLOWED_ATTR or not SAFE_VALUE.match(v) or bad_url or "javascript" in v.lower():
                del child.attrib[k]
                removed.append(f"{where}: thuộc tính {name}")
        _clean(child, removed, where)


def sanitize(svg: str, pid: str) -> tuple[str, list[str]]:
    """art.svg from a model → (clean art.svg, what was removed). Raises MakeError when it cannot be used at all."""
    if re.search(r"<!DOCTYPE|<!ENTITY", svg, re.I):
        raise MakeError("SVG có DOCTYPE / ENTITY — không nhận")
    try:
        root = ET.fromstring(svg.strip())
    except ET.ParseError as exc:
        raise MakeError(f"art.svg không phải XML hợp lệ: {exc}") from exc
    if _local(root.tag) != "svg":
        raise MakeError("art.svg phải bắt đầu bằng <svg>")
    vb = re.split(r"[\s,]+", (root.get("viewBox") or "").strip())
    if vb != ["0", "0", str(VIEW_W), str(VIEW_H)]:
        raise MakeError(f'art.svg cần viewBox="0 0 {VIEW_W} {VIEW_H}" (đang là {root.get("viewBox")!r})')
    removed: list[str] = []
    groups: dict[str, ET.Element] = {}
    defs: list[ET.Element] = []
    for child in list(root):
        tag, gid = _local(child.tag) if isinstance(child.tag, str) else "", child.get("id")
        if tag == "g" and gid in ("back", "body", "head") and gid not in groups:
            groups[gid] = child
        elif tag == "defs":
            defs.append(child)
        else:
            removed.append(f"ngoài 3 nhóm: <{tag or 'chú thích'}{' id=' + gid if gid else ''}>")
    missing = [g for g in ("body", "head") if g not in groups]
    if missing:
        raise MakeError(f"art.svg thiếu nhóm {', '.join(missing)} (<g id=\"body\">, <g id=\"head\">)")
    holder = ET.Element("x")
    holder.extend(defs)
    _clean(holder, removed, "defs")
    parts = {"defs": "".join(_ser(d, pid) for d in holder)}
    renamed = any(not str(e.get("id", pid + "-")).startswith(f"{pid}-") for e in root.iter() if e.get("id")
                  and e.get("id") not in ("back", "body", "head"))
    if renamed:
        removed.append("đổi id → <id nhân vật>-…")
    for gid in ("back", "body", "head"):
        g = groups.get(gid, ET.Element("g"))
        _clean(g, removed, gid)
        parts[gid] = "".join(_ser(c, pid) for c in g)
    clean = (f'<svg xmlns="{SVG_NS}" viewBox="0 0 {VIEW_W} {VIEW_H}">\n'
             f"  <!-- the character's own art, cleaned by services/media/puppet_make.py; eyes, brows, mouths, effects, arms: the kit -->\n"
             f'  <g id="back">{parts["defs"]}{parts["back"]}\n  </g><!-- /back -->\n'
             f'  <g id="body">{parts["body"]}\n  </g><!-- /body -->\n'
             f'  <g id="head">{parts["head"]}\n  </g><!-- /head -->\n</svg>\n')
    return clean, removed


# ---------------------------------------------------------------- checks
def _rgb(c: str) -> tuple[int, int, int] | None:
    m = re.fullmatch(r"#([0-9a-fA-F]{6}|[0-9a-fA-F]{3})", (c or "").strip())
    if not m:
        return None
    h = m.group(1)
    h = "".join(ch * 2 for ch in h) if len(h) == 3 else h
    return tuple(int(h[i:i + 2], 16) for i in (0, 2, 4))


def rig_issues(meta: dict, art: str) -> tuple[list[str], list[str]]:
    """(errors, warnings) about where the rig puts things and how the art looks next to the palette."""
    errors, warns = [], []
    rig = meta.get("rig") or {}
    face, arms = rig.get("face") or {}, rig.get("arms") or {}
    pts = {"mắt trái": (face.get("eyes") or [[0, 0]])[0], "mắt phải": (face.get("eyes") or [[0, 0], [0, 0]])[-1],
           "miệng": face.get("mouth"), "đỉnh đầu (head_top)": face.get("head_top"), "thái dương (temple)": face.get("temple"),
           "vai trái": (arms.get("shoulders") or [[0, 0]])[0], "vai phải": (arms.get("shoulders") or [[0, 0], [0, 0]])[-1]}
    for name, p in pts.items():
        if p and not (0 <= p[0] <= VIEW_W and 0 <= p[1] <= VIEW_H):
            errors.append(f"{name} {p} nằm ngoài khung {VIEW_W}×{VIEW_H}")
    (lx, ly), (rx, ry) = pts["mắt trái"], pts["mắt phải"]
    r = float(face.get("eye_r", 22))
    if lx >= rx:
        errors.append("face.eyes: mắt trái phải ở bên trái mắt phải (x nhỏ hơn)")
    elif rx - lx < 2.6 * r:
        warns.append(f"2 mắt gần nhau ({rx - lx:.0f} < 2,6 × eye_r = {2.6 * r:.0f}): sẽ đè lên nhau")
    if face.get("mouth") and face["mouth"][1] <= max(ly, ry) + r * 0.6:
        errors.append(f"miệng {face['mouth']} phải nằm dưới mắt")
    if pts["vai trái"][1] <= max(ly, ry):
        errors.append("vai (arms.shoulders) phải thấp hơn mắt")
    if face.get("head_top") and face["head_top"][1] < 30:
        warns.append("head_top quá sát mép trên: chữ z / lấp lánh sẽ ra ngoài khung")
    # the art must not draw its own eyes: small dark round shapes right on the rig's eyes
    for m in re.finditer(r"<(circle|ellipse)\b([^>]*)>", art):
        a = dict(re.findall(r'([\w-]+)="([^"]*)"', m.group(2)))
        rgb = _rgb(a.get("fill", ""))
        try:
            cx, cy = float(a.get("cx", 0)), float(a.get("cy", 0))
            size = float(a.get("r") or a.get("rx") or 0)
        except ValueError:
            continue
        if rgb and sum(rgb) < 200 and size < r * 1.3 and any(abs(cx - ex) < r and abs(cy - ey) < r for ex, ey in face.get("eyes", [])):
            warns.append(f"art.svg có hình tròn sẫm ngay chỗ mắt ({cx:.0f},{cy:.0f}): đừng tự vẽ mắt, bộ chung vẽ")
            break
    pal = [c for c in (_rgb(v) for v in (meta.get("palette") or {}).values()) if c]
    fills = [c for c in (_rgb(f) for f in re.findall(r'fill="(#[0-9A-Fa-f]{3,6})"', art)) if c]
    if pal and fills:
        far = [f for f in fills if min(sum((a - b) ** 2 for a, b in zip(f, p)) ** 0.5 for p in pal) > 90
               and not (min(f) > 225 or max(f) < 50)]               # near-white highlights / near-black noses are fine
        if len(far) > len(fills) * 0.35:
            warns.append(f"{len(far)}/{len(fills)} màu trong art.svg khác xa bảng màu (palette): kiểm tra lại màu")
    return errors, warns


def compare_html(pid: str, sheet: Path | None) -> tuple[str, int, int]:
    """The sheet on the left, the puppet (rest · wave + happy · surprised · point + angry) on the right."""
    meta, svg = P.load_puppet(pid)
    looks = [("rest", "neutral"), ("wave", "happy"), ("open", "surprised"), ("point", "angry")]
    cells, css = [], []
    for i, (pose, ex) in enumerate(looks):
        e = meta["expressions"][ex]
        cid = f"k{i}"
        on = [f"eyes-{e.get('eyes', 'open')}", f"mouth-{e.get('mouth', 'closed')}", f"arms-{meta['poses'][pose]}"]
        on += [f"brows-{e['brows']}"] if e.get("brows") else []
        on += [f"fx-{e['fx']}"] if e.get("fx") else []
        css.append("".join(f"#{cid} .{c}{{opacity:1}}" for c in on))
        cells.append(f'<div class="cell" id="{cid}">{svg}<div class="lb">{html.escape(pose)} · {html.escape(ex)}</div></div>')
    img = ""
    if sheet and sheet.is_file():
        img = f'<img class="sheet" src="{sheet.resolve().as_uri()}" alt="">'
    W, H = 1700, 900
    page = (f"<!doctype html><html><head><meta charset='utf-8'><style>{P.font_faces_inline()}"
            f"body{{margin:0;width:{W}px;height:{H}px;background:#fbf6ec;font-family:'Be Vietnam Pro',sans-serif;display:flex}}"
            f".sheet{{height:{H}px;width:auto;max-width:760px;object-fit:contain;background:#222}}"
            f".right{{flex:1;display:flex;flex-direction:column;padding:16px 24px}} h1{{margin:0 0 6px;font-size:40px;color:#3b2a1f}}"
            f"small{{display:block;font-size:20px;color:#8a7766;font-weight:600}}"
            f".grid{{display:grid;grid-template-columns:1fr 1fr;gap:6px;flex:1}} .cell{{position:relative;text-align:center}}"
            f".cell svg{{width:100%;height:360px;overflow:visible}} .lb{{font-weight:700;color:#5a4636;font-size:18px}}"
            f".eyes,.mouth,.arms,.brows,.fx{{opacity:0}} {''.join(css)}</style></head><body>{img}<div class='right'>"
            f"<h1>{html.escape(meta['name'])}<small>{html.escape(' · '.join(x for x in (meta.get('species'), meta.get('tagline')) if x))}</small></h1>"
            f"<div class='grid'>{''.join(cells)}</div></div></body></html>")
    return page, W, H


def check(pid: str, sheet: Path | None = None) -> dict:
    """Sanitize art.svg in place, validate, build, preview.png + compare.png → {ok, errors, warnings, removed, …}."""
    d = P.PUPPETS / pid
    if not re.fullmatch(r"[a-z0-9_-]{1,40}", pid) or not (d / "puppet.json").is_file():
        raise MakeError(f"Không thấy nhân vật {pid!r} (library/puppets/<id>/puppet.json)")
    out = {"id": pid, "ok": False, "errors": [], "warnings": [], "removed": []}
    try:
        meta = json.loads((d / "puppet.json").read_text(encoding="utf-8"))
    except ValueError as exc:
        out["errors"].append(f"puppet.json không phải JSON: {exc}")
        return out
    from libs.contracts import schemas
    try:
        schemas.validate("puppet", meta)
    except schemas.ArtifactInvalid as exc:
        out["errors"].append(f"puppet.json sai schema: {str(exc)[:400]}")
        return out
    if meta["id"] != pid:
        out["errors"].append(f"puppet.json id {meta['id']!r} khác tên thư mục {pid!r}")
    art_file = d / meta.get("art", "art.svg")
    if not meta.get("rig") or not art_file.is_file():
        out["errors"].append("cần \"rig\" trong puppet.json và art.svg")
        return out
    try:
        raw = art_file.read_text(encoding="utf-8")
        clean, removed = sanitize(raw, pid)
    except MakeError as exc:
        out["errors"].append(str(exc))
        return out
    if removed:                                     # something unsafe / foreign went out: keep the cleaned file
        art_file.write_text(clean, encoding="utf-8")
    out["removed"] = removed
    errs, warns = rig_issues(meta, clean if removed else raw)
    out["errors"] += errs
    out["warnings"] += warns
    try:
        P.load_puppet(pid)
    except P.AnimError as exc:
        out["errors"].append(str(exc))
    if out["errors"]:
        return out
    out["preview"] = str(P.sheet(pid))
    sheet = sheet or (local_path(meta["source_sheet"]) if meta.get("source_sheet") else None)
    page, w, h = compare_html(pid, sheet)
    tmp = d / ".compare.html"
    tmp.write_text(page, encoding="utf-8")
    try:
        P.screenshot(tmp, d / "compare.png", w, h)
    finally:
        tmp.unlink(missing_ok=True)
    out["compare"] = str(d / "compare.png")
    out["ok"] = True
    return out


# ---------------------------------------------------------------- answers
FENCE_RE = re.compile(r"\A\s*```[\w-]*[ \t]*\n(.*?)\n?[ \t]*```\s*\Z", re.S)
SVG_RE = re.compile(r"<svg\b.*</svg\s*>", re.S | re.I)
COPY_HINT = ("Khung chat thường hiển thị <<<FILE …>>> và SVG thành HTML, nên bôi đen để chép sẽ làm mất chúng. "
             "Bảo agent trả lời trong MỘT khối code (```), rồi chép bằng nút Copy của khối code hoặc của tin nhắn.")


def _unfence(body: str) -> str:
    """A file body the agent wrapped in its own ``` fence → the body."""
    m = FENCE_RE.match(body)
    return (m.group(1) if m else body).strip()


def _json_object(text: str) -> str | None:
    """The first JSON object in the text that looks like a puppet.json (has "id" or "rig")."""
    dec = json.JSONDecoder()
    for m in re.finditer(r"\{", text):
        try:
            obj, end = dec.raw_decode(text, m.start())
        except ValueError:
            continue
        if isinstance(obj, dict) and ("id" in obj or "rig" in obj):
            return text[m.start():end]
    return None


def parse_answer(text: str) -> dict[str, str]:
    """The agent's answer → {"puppet.json", "art.svg"}. The 2 FILE blocks; when the markers were lost on the way (a chat
    window renders them as HTML, copying keeps only "<<>>"), the puppet.json object and the <svg>…</svg> in the text."""
    text = text or ""
    files = {name: _unfence(body) for name, body in FILE_RE.findall(text)}
    unknown = set(files) - {"puppet.json", "art.svg"}
    if unknown:
        raise MakeError(f"Khối FILE lạ: {', '.join(sorted(unknown))} (chỉ nhận puppet.json và art.svg)")
    if "puppet.json" not in files and (j := _json_object(text)):
        files["puppet.json"] = j
    if "art.svg" not in files and (m := SVG_RE.search(text)):
        files["art.svg"] = m.group(0)
    if "art.svg" not in files and "puppet.json" in files:
        raise MakeError("Có puppet.json nhưng không thấy art.svg (<svg>…</svg>) trong câu trả lời. " + COPY_HINT)
    if "puppet.json" not in files and "art.svg" in files:
        raise MakeError("Có art.svg nhưng không thấy puppet.json (khối { … } có \"id\", \"rig\") trong câu trả lời. " + COPY_HINT)
    if not files:
        raise MakeError("Cần 2 khối <<<FILE puppet.json>>> … <<<END>>> và <<<FILE art.svg>>> … <<<END>>>. " + COPY_HINT)
    return files


def apply(text: str, sheet: Path, force: bool = False, pid: str | None = None) -> dict:
    """A model's answer → library/puppets/<id>/ (draft; the old draft kept in versions/<n>/) → check()."""
    files = parse_answer(text)
    try:
        meta = json.loads(files["puppet.json"])
    except ValueError as exc:
        raise MakeError(f"puppet.json không phải JSON: {exc}") from exc
    if not isinstance(meta, dict) or not meta.get("name"):
        raise MakeError("puppet.json cần \"name\"")
    pid = pid or slug(str(meta.get("id") or meta["name"]))
    if not re.fullmatch(r"[a-z0-9_-]{1,40}", pid):
        raise MakeError(f"id {pid!r} không hợp lệ")
    d = P.PUPPETS / pid
    if (d / "puppet.json").is_file():
        old = json.loads((d / "puppet.json").read_text(encoding="utf-8"))
        if old.get("status") != "draft" and not force:
            raise MakeError(f"Đã có nhân vật {pid!r} đã duyệt — không ghi đè (thêm --force, hoặc đặt id khác)")
        n = len(list((d / "versions").glob("*"))) if (d / "versions").is_dir() else 0
        keep = d / "versions" / str(n + 1)
        keep.mkdir(parents=True, exist_ok=True)
        for f in ("puppet.json", "art.svg", "preview.png", "compare.png"):
            if (d / f).is_file():
                shutil.copy2(d / f, keep / f)
    d.mkdir(parents=True, exist_ok=True)
    meta = {**meta, "id": pid, "art": "art.svg", "view_box": [VIEW_W, VIEW_H], "status": "draft",
            "source_sheet": str(sheet)}
    meta.setdefault("height_ratio", 0.36)
    for k in ("svg", "layers", "defaults"):                          # a kit puppet: the kit owns these
        meta.pop(k, None)
    (d / "puppet.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    try:
        clean, _ = sanitize(files["art.svg"], pid)
    except MakeError:
        clean = files["art.svg"] + "\n"                             # check() reports why
    (d / "art.svg").write_text(clean, encoding="utf-8")
    return check(pid, sheet)


def approve(pid: str, voice: str | None = None) -> dict:
    d = P.PUPPETS / pid
    res = check(pid)
    if not res["ok"]:
        raise MakeError(f"{pid} còn lỗi, chưa duyệt được: {'; '.join(res['errors'])}")
    meta = json.loads((d / "puppet.json").read_text(encoding="utf-8"))
    meta["status"] = "approved"
    if voice:
        meta["voice"] = voice
    if not meta.get("voice"):
        raise MakeError(f"{pid} chưa có giọng — thêm --voice \"…\" (ví dụ Mai Anh, Thùy Dung, Hải Đăng)")
    (d / "puppet.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return {"id": pid, "status": "approved", "voice": meta["voice"]}


# ---------------------------------------------------------------- prompts + engines
def _no_voice_en(text: str) -> str:
    """puppet.json without its English voice (ADR-0062): the example shows a model what to draw; the owner picks the
    Kokoro voice on the app."""
    text = re.sub(r',\n[ \t]*"voice_en": "[^"\n]*"(?=\n)', "", text)        # the last key
    return re.sub(r'\n[ \t]*"voice_en": "[^"\n]*",', "", text)


def _files(pid: str, root: Path | None = None) -> str:
    """a puppet's two files as the answer blocks a model returns (root: another library than the current one)."""
    d = (root or P.PUPPETS) / pid
    return (f"<<<FILE puppet.json>>>\n{_no_voice_en((d / 'puppet.json').read_text(encoding='utf-8').strip())}\n<<<END>>>\n"
            f"<<<FILE art.svg>>>\n{(d / 'art.svg').read_text(encoding='utf-8').strip()}\n<<<END>>>")


def set_voice(pid: str, voice: str | None, voice_en: str | None = None) -> dict:
    """The voice of a puppet (PUT /api/anim/puppet/{pid} without approve; source gateway/api.py, here because media owns
    library/puppets — ADR-0018). voice_en (ADR-0062): its Kokoro voice for an English cartoon; "" takes it away."""
    from libs.contracts.schemas import validate
    from libs.platform.env import load_json, save_json
    f = P.PUPPETS / pid / "puppet.json"
    meta = load_json(f) if f.is_file() else {}
    if voice or voice_en is not None:
        if voice:
            meta["voice"] = voice
        if voice_en:
            meta["voice_en"] = voice_en
        elif voice_en == "":
            meta.pop("voice_en", None)
        validate("puppet", meta)
        save_json(f, meta)
    return {"id": pid, "status": meta.get("status") or "approved", "voice": meta.get("voice"), "voice_en": meta.get("voice_en")}


def build_prompt(sheet: Path, note: str = "", issues: list[str] | None = None, current: str = "") -> str:
    parts = [SKILL.read_text(encoding="utf-8"), "\n---\n# Hợp đồng nhân vật rối\n", CONTRACT.read_text(encoding="utf-8"),
             "\n---\n# Ví dụ đúng (Biscuit, từ bảng goc5)\n", _files(EXAMPLES[0], SHIPPED),
             f"\n---\n# Việc cần làm\n\nBảng thiết kế: `{sheet}`. Mở ảnh này bằng công cụ Read rồi làm theo các bước 1–4 ở trên.\n"
             f'Ghi "source_sheet": "{sheet}".']
    if note:
        parts.append(f"\n**Ghi chú của người dùng (phải làm theo):** {note}")
    if current:
        parts.append(f"\n## Bản trước của bạn\n\n{current}")
    if issues:
        parts.append("\n## Lỗi cần sửa (studio kiểm tra bản trước)\n\n" + "\n".join(f"- {i}" for i in issues) +
                     "\n\nSửa hết rồi trả lại cả 2 khối.")
    parts.append("\n**Cách trả lời:** cả 2 khối `<<<FILE …>>> … <<<END>>>` nằm trong MỘT khối code ```text … ``` "
                 "(ngoài khối code, khung chat biến SVG thành hình và người dùng chép sẽ mất nó).")
    return "\n".join(parts)


def look_prompt(pid: str, compare: str, sheet: Path) -> str:
    return (SKILL.read_text(encoding="utf-8") +
            f"\n---\n# Xem lại\n\nMở bằng Read: `{compare}` (trái: bảng gốc `{sheet}`, phải: bộ rối bạn vừa vẽ ở 4 dáng).\n"
            "Trả lời 5 câu hỏi ở mục 5. Đạt cả 5 thì trả đúng một dòng `OK`. Chưa đạt thì trả lại cả 2 khối đã sửa.\n\n"
            f"## Bản hiện tại\n\n{_files(pid)}")


# default_engine(): libs/contracts/animation.py — claude only where capability ai.claude_cli is on (ADR-0011)


def run_claude(prompt: str, model: str = "", timeout_s: int = 900) -> str:
    """One `claude -p` call that may only READ (the sheet, compare.png): the studio writes the files itself."""
    if not capabilities.enabled(CLAUDE_CAP):                       # layer 1 (worker): never on a profile without it
        raise MakeError(f"[feature_disabled] {capabilities.reason(CLAUDE_CAP)}")
    exe = shutil.which("claude")
    if not exe:
        raise MakeError("Không có lệnh `claude` (Claude Code CLI) — dùng --engine chat")
    cmd = [exe, "-p", prompt, "--output-format", "json", "--permission-mode", "default", "--allowedTools", "Read",
           "--no-session-persistence"] + (["--model", model] if model else [])
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    try:
        p = subprocess.run(cmd, cwd=PROJECT_ROOT, capture_output=True, text=True, timeout=timeout_s, env=env)
    except subprocess.TimeoutExpired as exc:
        raise MakeError(f"Claude chạy quá {timeout_s}s") from exc
    try:
        data = json.loads(p.stdout)
    except ValueError as exc:
        raise MakeError(f"Claude không trả JSON: {(p.stdout + p.stderr)[:300]}") from exc
    if data.get("is_error") or p.returncode:
        raise MakeError(f"Claude lỗi: {str(data.get('result'))[:300]}")
    return str(data.get("result") or "")


def _log(msg: str) -> None:
    print(msg, flush=True)


def make(sheet: Path, engine: str, note: str = "", model: str = "", force: bool = False, log=_log) -> dict:
    sheet = local_path(str(sheet))
    if not sheet.is_file() or sheet.suffix.lower() not in SHEET_EXT:
        raise MakeError(f"Không thấy ảnh bảng {sheet}")
    w = work_dir(sheet)
    if engine == "chat":
        prompt = build_prompt(sheet, note)
        (w / "prompt.md").write_text(prompt, encoding="utf-8")
        log(f"✍ Prompt: {w / 'prompt.md'}")
        log(f"  Nhắn agent trong chat: \"vẽ nhân vật từ {w / 'prompt.md'}\" — agent trả lời vào {w / 'answer.txt'} rồi chạy:")
        log(f"  uv run python -m services.media.puppet_make apply {w / 'answer.txt'} --sheet {sheet}")
        return {"engine": "chat", "sheet": str(sheet), "prompt": str(w / "prompt.md"), "status": "waiting_chat"}
    if engine != "claude":
        raise MakeError(f"Engine {engine!r}: chỉ có chat hoặc claude (model local không xem được ảnh)")
    issues, current, res = [], "", None
    for rnd in range(1, FIX_ROUNDS + 1):
        log(f"▶ {sheet.name}: vẽ (lượt {rnd})")
        answer = run_claude(build_prompt(sheet, note, issues, current), model)
        (w / f"answer-{rnd}.txt").write_text(answer, encoding="utf-8")
        try:
            res = apply(answer, sheet, force=force)
        except MakeError as exc:
            issues, current = [str(exc)], answer[:20000]
            continue
        if res["ok"]:
            break
        issues, current = res["errors"] + res["warnings"], answer[:20000]
    if not res or not res["ok"]:
        raise MakeError(f"Sau {FIX_ROUNDS} lượt vẫn lỗi: {'; '.join(issues)[:500]}")
    for rnd in range(1, LOOK_ROUNDS + 1):                            # it looks at its own puppet next to the sheet
        log(f"👀 {res['id']}: so với bảng gốc (lượt {rnd})")
        answer = run_claude(look_prompt(res["id"], res["compare"], sheet), model)
        (w / f"look-{rnd}.txt").write_text(answer, encoding="utf-8")
        if answer.strip().upper().startswith("OK"):
            break
        try:
            fixed = apply(answer, sheet, force=True, pid=res["id"])
        except MakeError as exc:
            log(f"  ⚠ bản sửa không dùng được ({exc}) — giữ bản trước")
            break
        if fixed["ok"]:
            res = fixed
    return {**res, "engine": "claude", "sheet": str(sheet)}


# ---------------------------------------------------------------- CLI
def _print_check(res: dict) -> None:
    mark = "✅" if res["ok"] else "✘"
    print(f"{mark} {res['id']}", flush=True)
    for e in res["errors"]:
        print(f"  ✘ {e}")
    for wn in res["warnings"]:
        print(f"  ⚠ {wn}")
    if res["removed"]:
        print(f"  🧹 đã bỏ: {', '.join(res['removed'][:8])}{' …' if len(res['removed']) > 8 else ''}")
    for k in ("preview", "compare"):
        if res.get(k):
            print(f"  🖼 {res[k]}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Bảng thiết kế nhân vật (thư mục PROMPT) → nhân vật rối 2D")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("list", help="các bảng trong thư mục + nhân vật đã vẽ từ bảng đó")
    p.add_argument("folder", nargs="?", type=Path)
    p = sub.add_parser("make", help="vẽ 1 bảng hoặc cả thư mục")
    p.add_argument("sheet", nargs="?", type=Path)
    p.add_argument("--all", type=Path, dest="folder", help="cả thư mục (bỏ qua bảng đã có nhân vật, trừ khi --force)")
    p.add_argument("--engine", choices=ENGINES, default=None)
    p.add_argument("--model", default="", help="claude: sonnet | opus | haiku")
    p.add_argument("--note", default="", help="ghi chú sửa (\"mắt to hơn\", \"thêm khăn đỏ\")")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("apply", help="câu trả lời (2 khối FILE) → library/puppets/<id>/ + kiểm tra")
    p.add_argument("answer", type=Path)
    p.add_argument("--sheet", type=Path, required=True)
    p.add_argument("--id", default=None)
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("check", help="làm sạch + kiểm tra + preview.png + compare.png")
    p.add_argument("id")
    p = sub.add_parser("approve", help="duyệt nhân vật (status approved)")
    p.add_argument("id")
    p.add_argument("--voice", default=None)
    a = ap.parse_args(argv)
    from libs.platform import result
    try:
        if a.cmd == "list":
            folder = a.folder or prompt_dir()
            if not folder:
                raise MakeError("Chưa có thư mục: thêm <folder> hoặc anim.prompt_dir trong config/studio.yaml")
            rows = [{"sheet": s.name, "puppet": made_from(s)} for s in sheets(folder)]
            result.data(folder=str(folder), sheets=rows)
            for r in rows:
                print(f"  {r['sheet']:<14} {'→ ' + r['puppet'] if r['puppet'] else '·'}")
            return 0
        if a.cmd == "make":
            engine = a.engine or default_engine()
            if a.folder:
                todo = [s for s in sheets(a.folder) if a.force or not made_from(s)]
            elif a.sheet:
                todo = [a.sheet]
            else:
                raise MakeError("Cần <ảnh bảng> hoặc --all <thư mục>")
            done = []
            for s in todo:
                try:
                    r = make(s, engine, a.note, a.model, a.force)
                except MakeError as exc:
                    print(f"✘ {Path(str(s)).name}: {exc}", flush=True)
                    done.append({"sheet": str(s), "ok": False, "error": str(exc)})
                    continue
                if "errors" in r:
                    _print_check(r)
                done.append(r)
            result.data(made=done)
            return 0 if all(r.get("ok", True) for r in done) else 1
        if a.cmd == "apply":
            res = apply(a.answer.read_text(encoding="utf-8"), a.sheet, a.force, a.id)
        elif a.cmd == "check":
            res = check(a.id)
        else:
            r = approve(a.id, a.voice)
            result.data(**r)
            print(f"✅ Đã duyệt {r['id']} · giọng {r['voice']}")
            return 0
        result.data(**res)
        _print_check(res)
        return 0 if res["ok"] else 1
    except MakeError as exc:
        raise SystemExit(f"✘ {exc}") from exc


if __name__ == "__main__":
    from libs.platform import result
    raise SystemExit(result.run("puppet_make", main))
