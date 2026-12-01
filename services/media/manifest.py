"""Collect generated assets into asset_manifest.json + a contact sheet for review.

  uv run python -m services.media.manifest 0001

Marks the `assets` stage awaiting_human when everything is present, so the user
reviews the contact sheet before edit/compose.
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import tempfile
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from libs.platform import result
from libs.common import ports                      # checkpoint writes: orchestrator (ADR-0018)
from libs.contracts import checkpoints as checkpoint   # reads
from libs.platform.env import ffprobe, job_path, load_json, save_json
from libs.contracts.schemas import validate
from libs.platform import artifacts

THUMB_W, THUMB_H, COLS = 216, 384, 5


def _font(size: int):
    for name in ("Arial Unicode.ttf", "Arial.ttf", "DejaVuSans.ttf"):
        try:
            return ImageFont.truetype(name, size)
        except OSError:
            continue
    return ImageFont.load_default()


def _thumb(scene: dict, job: Path) -> Image.Image:
    tile = Image.new("RGB", (THUMB_W, THUMB_H), (15, 61, 76))
    file = scene.get("file")
    img = None
    if file and file.endswith(".png"):
        img = Image.open(job / file).convert("RGB")
    elif file and file.endswith(".mp4") and shutil.which("ffmpeg"):
        with tempfile.TemporaryDirectory() as tmp:
            frame = Path(tmp) / "f.png"
            subprocess.run([shutil.which("ffmpeg"), "-v", "error", "-ss", "1", "-i", str(job / file),
                            "-frames:v", "1", str(frame)], check=False)
            if frame.is_file():
                img = Image.open(frame).convert("RGB")
                img.load()
    if img is not None:
        img.thumbnail((THUMB_W, THUMB_H))
        tile.paste(img, ((THUMB_W - img.width) // 2, (THUMB_H - img.height) // 2))
    draw = ImageDraw.Draw(tile)
    label = f"{scene['scene_id']} · {scene['visual_type']}"
    if not file:
        label += "\n(chưa có)" if scene["visual_type"] != "text_card" else "\n(vẽ lúc compose)"
    elif file.endswith(".mp4"):
        label += "\nvideo stock"
    draw.rectangle([0, THUMB_H - 44, THUMB_W, THUMB_H], fill=(0, 0, 0))
    draw.multiline_text((6, THUMB_H - 42), label, fill=(245, 241, 232), font=_font(15))
    return tile


def contact_sheet(scenes: list[dict], job: Path) -> Path:
    rows = (len(scenes) + COLS - 1) // COLS
    sheet = Image.new("RGB", (COLS * THUMB_W, rows * THUMB_H), (0, 0, 0))
    for i, sc in enumerate(scenes):
        sheet.paste(_thumb(sc, job), ((i % COLS) * THUMB_W, (i // COLS) * THUMB_H))
    out = job / "assets" / "contact_sheet.jpg"
    sheet.save(out, quality=88)
    return out


def build(job_id: str) -> dict:
    job = job_path(job_id)
    plan = load_json(job / "scene_plan.json")
    missing: list[str] = []

    timings_file = job / "assets" / "voice" / "timings.json"
    voice = load_json(timings_file) if timings_file.is_file() else {"sections": [], "total_voice_s": 0}
    if not voice["sections"]:
        missing.append("voice")

    credits_file = job / "assets" / "stock" / "credits.json"
    credits = load_json(credits_file) if credits_file.is_file() else {}
    scenes = []
    for sc in plan["scenes"]:
        entry = {"scene_id": sc["id"], "visual_type": sc["visual_type"], "file": None}
        rel = {"ai_image": f"assets/images/{sc['id']}.png", "stock_video": f"assets/stock/{sc['id']}.mp4"}.get(sc["visual_type"])
        if rel and (job / rel).is_file():
            entry["file"] = rel
            info = ffprobe(job / rel)
            entry.update({k: info[k] for k in ("width", "height") if k in info})
            if rel.endswith(".mp4"):
                entry["duration_s"] = info.get("duration")
                c = credits.get(sc["id"], {})
                if c:
                    entry["credit"] = f"{c.get('author')} / Pexels {c.get('url')}"
        elif rel:
            missing.append(sc["id"])
        scenes.append(entry)

    music = None
    for name in ("music.wav", "music.mp3"):
        f = job / "assets" / "music" / name
        if f.is_file():
            meta_file = job / "assets" / "music" / "music.json"
            meta = load_json(meta_file) if meta_file.is_file() else {}
            music = {"file": f"assets/music/{name}", "duration_s": ffprobe(f).get("duration", 0),
                     "source": meta.get("tool", "người dùng cung cấp (chưa cắt)")}
            break
    if music is None:
        missing.append("music")

    manifest = {"job_id": job_id, "complete": not missing, "missing": missing, "voice": voice,
                "scenes": scenes, "music": music}
    manifest["contact_sheet"] = str(contact_sheet(scenes, job).relative_to(job))
    artifacts.store().write_json(job_id, "asset_manifest.json", manifest, schema="asset_manifest")
    return manifest


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("job_id")
    args = ap.parse_args(argv)
    m = build(args.job_id)
    prev = checkpoint.read(args.job_id, "assets") or {}
    already_approved = checkpoint.is_approved(prev)               # by the user, or automatically (assets outside line.gates)
    if already_approved and m["complete"]:
        pass  # re-running (e.g. from render.sh) must not drop an approval the user already gave
    else:
        status = "awaiting_human" if m["complete"] else "in_progress"
        ports.orchestrator().checkpoint_write(args.job_id, "assets", status, artifacts={"asset_manifest": "asset_manifest.json"},
                         gated=True, notes=f"missing: {', '.join(m['missing']) or 'none'}")
    print(f"▶ asset_manifest.json · giọng {m['voice']['total_voice_s']}s · nhạc {'có' if m['music'] else 'CHƯA'}")
    print(f"  contact sheet: {m['contact_sheet']}")
    if m["missing"]:
        print(f"⚠ Còn thiếu: {', '.join(m['missing'])}")
        result.data(complete=False, missing=m["missing"])
        result.fail("incomplete", f"Còn thiếu: {', '.join(m['missing'])}")
        return 1
    print("✅ Đủ asset — chờ duyệt contact sheet")
    result.wrote("asset_manifest.json")
    result.data(complete=True, scenes=len(m["scenes"]), voice_s=m["voice"]["total_voice_s"], music=bool(m["music"]))
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("manifest", main))
