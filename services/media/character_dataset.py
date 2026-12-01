"""Build a LoRA dataset for one character: many shots of the SAME face, varied on purpose.

  uv run python -m services.media.character_dataset library/characters/an-kinh-den            # 20 shots
  uv run python -m services.media.character_dataset library/characters/an-kinh-den --n 4 --dry-run
  uv run python -m services.media.character_dataset library/characters/an-kinh-den --only 1 --force --quantize 8

Each shot = FLUX.2 [klein] 4B edit (mflux-generate-flux2-edit, 4-bit, local) of the character's reference picture
(`ref` in character.json) with an instruction "same person, same face … now <shot>". An edit model keeps the person and
changes pose/place/light — unlike text-to-image (new face every seed) or image-to-image (copies the selfie layout).
Outputs: <preset>/dataset/shot_XX.png + shot_XX.txt ("photo of <trigger> <man|woman>, <what changed>"), plus the reference
pictures themselves (ref_XX.*). Existing shots are skipped (re-run after Ctrl+C); --force redoes them.
Review the pictures and DELETE the ones whose face drifted before `character_lora.sh prepare`.
Man / woman (services/media/character.noun: `gender` in character.json, else read from the identity) sets the pronouns, the
captions and nothing else: the shots and clothes are the same for everyone; glasses are kept only when the identity has them.
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from services.media.character import PRONOUN, noun
from libs.platform.env import setup_hf_cache
from services.media.character_lora import default_trigger, preset_dir
from services.media.images import EXE, ensure_venv, is_blank, run_mflux

EDIT_EXE = EXE.parent / "mflux-generate-flux2-edit"
EDIT_MODEL = "flux2-klein-4b"
WIDTH, HEIGHT = 576, 1024
# Job 0001 / An, shot_01: "same woman" alone turned her into a green-eyed Western face (the model's default when it
# re-draws a face bigger than in the reference). Name the identity explicitly and forbid changing it.
# Mạnh (2026-11-25): "the same glasses" for a man without glasses put glasses on every shot → only when the identity has them.
KEEP = ("Edit the reference photo(s). Keep exactly the same person: {identity}, East Asian facial features, dark brown eyes, "
        "the same face shape, eyes, eyelids, nose, lips, eyebrows and jawline, the same age and skin tone, "
        "{glasses}, the same hair colour, hair length and hairstyle as in the reference. "
        "Do not change {his} ethnicity, face or eye colour; do not make {him} look Western. "
        "Do not add glasses, makeup or jewellery that are not in the reference. Photorealistic photo, natural skin texture.")
MAX_REFS = 3                                                    # more reference pictures = steadier face, more memory

# (instruction, caption tail). Mix of framing, places, light and clothes so the LoRA learns the FACE, not one photo.
SHOTS = [
    ("close-up portrait facing the camera, soft daylight from a window, neutral grey background", "close-up portrait, window light"),
    ("close-up portrait, head turned three-quarters to the left, gentle smile, warm golden hour light outdoors", "close-up, three-quarter view, smiling, golden hour"),
    ("close-up, looking up at the camera from below, surprised expression, bright white studio light", "close-up from below, surprised"),
    ("extreme close-up of {his} face, laughing, soft pink background", "extreme close-up, laughing"),
    ("close-up side profile looking to the right, calm expression, dark background with rim light", "side profile, rim light"),
    ("close-up, thoughtful expression, chin resting on {his} hand, cozy cafe background blurred", "close-up, thoughtful, cafe"),
    ("half body, sitting at a desk with a laptop in a dorm room at night, blue screen light on {his} face", "half body, desk, laptop, night"),
    ("half body, holding a cup of coffee in a sunny cafe, wearing a beige knit sweater", "half body, cafe, beige sweater"),
    ("half body, reading a book in a library, wearing a navy cardigan, soft overhead light", "half body, library, navy cardigan"),
    ("half body, standing on a city street at night with neon lights, wearing a black leather jacket", "half body, street at night, neon, leather jacket"),
    ("half body, lying on a bed looking at {his} phone, dim warm bedside lamp, wearing a grey hoodie", "half body, bed, phone, grey hoodie"),
    ("half body, in a bright classroom writing on a whiteboard, wearing a light blue button-up shirt", "half body, classroom, whiteboard"),
    ("half body, yawning and rubbing {his} eyes in a kitchen in the early morning, wearing pajamas", "half body, kitchen, morning, tired"),
    ("half body, outdoors in a park under trees, wearing a light blue denim shirt, overcast daylight", "half body, park, denim shirt"),
    ("full body, walking on a sidewalk in the daytime, wearing a white shirt, dark trousers and sneakers", "full body, walking, street, daytime"),
    ("full body, sitting on a sofa in a living room, wearing a casual t-shirt and jeans, evening lamp light", "full body, sofa, living room"),
    ("full body, standing at a bus stop in the rain holding an umbrella, wearing a trench coat", "full body, rain, umbrella, trench coat"),
    ("full body, jogging in a park in the morning, wearing sportswear", "full body, jogging, sportswear"),
    ("full body, standing in front of a bathroom mirror at night, wearing an oversized white shirt", "full body, mirror, night"),
    ("full body, sitting cross-legged on the floor with notebooks around {him}, studying late at night", "full body, floor, studying, night"),
]


def reference(preset: Path, ch: dict) -> Path:
    ref = ch.get("ref")
    if not ref:
        raise SystemExit("character.json chưa có \"ref\" (ảnh tham chiếu đã ưng) — tạo bằng character_preview.sh --ref")
    p = Path(ref) if Path(ref).is_absolute() else preset / ref
    if not p.is_file():
        raise SystemExit(f"Không thấy ảnh tham chiếu {p}")
    return p


def identity(ch: dict) -> str:
    """Short who-is-it phrase from the description: "An, a 24-year-old Vietnamese woman with …" → "a 24-year-old Vietnamese woman"."""
    if ch.get("identity"):
        return ch["identity"]
    head = ch["description"].split(" with ", 1)[0]
    return head.split(",", 1)[1].strip() if "," in head else head


def keep_text(who: str, gender: str = "woman") -> str:
    """The "keep the same person" part of every edit prompt, with the character's pronouns and glasses (or none)."""
    p = PRONOUN.get(gender, PRONOUN["person"])
    wears = re.search(r"\b(glasses|spectacles)\b", re.sub(r"\b(no|without)\s+(glasses|spectacles)\b", "", who, flags=re.I), re.I)
    glasses = "the same glasses" if wears else "no glasses"
    return KEEP.format(identity=who, glasses=glasses, **p)


def command(refs: list[Path], instruction: str, seed: int, out: Path, *, who: str, model: str = EDIT_MODEL,
            quantize: int = 4, gender: str = "woman") -> list[str]:
    p = PRONOUN.get(gender, PRONOUN["person"])
    return [str(EDIT_EXE), "--model", model, "--quantize", str(quantize), "--low-ram",
            "--image-paths", *[str(r) for r in refs],
            "--prompt", f"{keep_text(who, gender)} Now: {instruction.format(**p)}.", "--width", str(WIDTH), "--height", str(HEIGHT),
            "--seed", str(seed), "--output", str(out)]


def ref_pictures(ds: Path) -> list[Path]:
    """Every ref_XX picture in the dataset is a reference for the edit (copied from `ref` and --extra-ref)."""
    return sorted(p for p in ds.glob("ref_*") if p.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"})[:MAX_REFS]


def build(preset: Path, n: int = len(SHOTS), force: bool = False, dry_run: bool = False,
          extra_refs: list[Path] | None = None, model: str = EDIT_MODEL, quantize: int = 4,
          only: set[int] | None = None) -> list[Path]:
    ch = json.loads((preset / "character.json").read_text(encoding="utf-8"))
    trigger = ch.get("trigger") or default_trigger(ch["name"])
    gender = noun(ch)
    ref = reference(preset, ch)
    ds = preset / "dataset"
    ds.mkdir(exist_ok=True)
    for i, src in enumerate([ref, *(extra_refs or [])], 1):       # the approved pictures themselves are training data too
        dst = ds / f"ref_{i:02d}{src.suffix.lower()}"
        if not dst.is_file():
            shutil.copy(src, dst)
            dst.with_suffix(".txt").write_text(f"photo of {trigger} {gender}, {ch.get('ref_caption') or 'reference photo'}",
                                               encoding="utf-8")
    if not dry_run:
        setup_hf_cache()
        ensure_venv()
    made = []
    shots = SHOTS[:n]
    refs, who = ref_pictures(ds), identity(ch)
    print(f"▶ Dataset {ch['name']} ({gender} · {who}): {len(shots)} ảnh · {model} ({quantize}-bit) · tham chiếu "
          f"{', '.join(r.name for r in refs)} → {ds}", flush=True)
    for i, (instr, cap) in enumerate(shots, 1):
        if only and i not in only:
            continue
        out = ds / f"shot_{i:02d}.png"
        if out.is_file() and not force and is_blank(out):
            print(f"  ↻ {out.name} là ảnh đen — làm lại")
        elif out.is_file() and not force:
            print(f"  ↷ {out.name} đã có, bỏ qua")
            continue
        cmd = command(refs, instr, int(ch.get("seed", 4)) * 100 + i, out, who=who, model=model, quantize=quantize, gender=gender)
        if dry_run:
            print(f"  $ {out.name}: {instr.format(**PRONOUN[gender])}")
            continue
        print(f"  [{i}/{len(shots)}] {out.name}: {cap}", flush=True)
        t0 = time.perf_counter()
        rc, _ = run_mflux(cmd, out, int(cmd[cmd.index("--seed") + 1]))     # no _1 duplicates, black (NaN) → new seed
        if rc != 0:
            raise SystemExit(f"✘ {out.name} lỗi (exit {rc}{', ra ảnh đen nhiều lần' if rc == 2 else ''}). "
                             "Thiếu VRAM: ollama stop <model> rồi chạy lại (ảnh đã xong được giữ).")
        out.with_suffix(".txt").write_text(f"photo of {trigger} {gender}, {cap}", encoding="utf-8")
        made.append(out)
        print(f"  ✔ {time.perf_counter() - t0:.0f}s", flush=True)
    return made


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="character_dataset")
    ap.add_argument("preset")
    ap.add_argument("--n", type=int, default=len(SHOTS), help=f"số ảnh (tối đa {len(SHOTS)})")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--extra-ref", action="append", default=[], help="thêm ảnh gốc của nhân vật vào dataset (lặp được)")
    ap.add_argument("--model", default=EDIT_MODEL)
    ap.add_argument("--quantize", type=int, choices=[4, 6, 8], default=4, help="8 = giữ mặt tốt hơn, tốn bộ nhớ hơn")
    ap.add_argument("--only", help="chỉ làm các ảnh số này, vd 1,2,5 (kèm --force để làm lại)")
    a = ap.parse_args(argv)
    d = preset_dir(a.preset)
    extra = [Path(x) if Path(x).is_absolute() else d / x for x in a.extra_ref]
    for x in extra:
        if not x.is_file():
            raise SystemExit(f"Không thấy {x}")
    only = {int(x) for x in a.only.split(",")} if a.only else None
    build(d, len(SHOTS) if only else max(1, min(a.n, len(SHOTS))), a.force, a.dry_run, extra, a.model, a.quantize, only)
    if not a.dry_run:
        print(f"✅ Xong. XEM từng ảnh trong {d / 'dataset'}, XOÁ ảnh lệch mặt (xoá cả file .txt cùng tên), rồi:\n"
              f"   ./scripts/character_lora.sh {a.preset} prepare")
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("character_dataset", main))
