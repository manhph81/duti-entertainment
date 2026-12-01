"""LoRA for one character (library/characters/<name>/): same face in every scene, any setting.

  uv run python -m services.media.character_lora prepare library/characters/an-kinh-den [--trigger anvn] [--res 384] [--steps 600]
  uv run python -m services.media.character_lora train   library/characters/an-kinh-den [--dry-run] [--fresh]   # tự chạy tiếp từ checkpoint
  uv run python -m services.media.character_lora export  library/characters/an-kinh-den

Dataset: <preset>/dataset/*.jpg|png|webp — 15–25 pictures of the SAME character, varied on purpose (close-up /
half body / full body, different places, light, clothes, expressions). One look-alike selfie repeated teaches the
selfie, not the face. Each image gets <stem>.txt = "photo of <trigger> <man|woman>, <what varies>" (character.noun); captions you edited
are kept. Training = mflux-train (Z-Image-Turbo, same model the pipeline renders with), LoRA rank 16.
`export` takes the newest checkpoint's adapter → <preset>/lora/<name>.safetensors and writes lora, lora_scale and
trigger into character.json; services/media/images.py then loads it for every scene featuring the character.
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
import zipfile
from pathlib import Path

from libs.platform import PROJECT_ROOT
from libs.platform.env import save_json, setup_hf_cache
from services.media.images import EXE, MODEL, ensure_venv

IMAGE_EXT = {".jpg", ".jpeg", ".png", ".webp"}
from libs.contracts.characters import GOOD_IMAGES, MIN_IMAGES  # noqa: F401 (moved, ADR-0018)
# Measured on RTX 3050 6 GB (An, 22 images): 253 s per step at 512 px → 1500 steps ≈ 105 h, and the first run lost
# 18 h of work because the first checkpoint after step 0 was due at step 250. Hence: fewer steps, 384 px, a
# checkpoint every 25 steps, and `train` resumes from the newest checkpoint.
DEFAULT_STEPS = 600
DEFAULT_RES = 384
SAVE_EVERY = 25
SEC_PER_STEP_512 = 253
TRAIN_EXE = EXE.parent / "mflux-train"
TRAIN_MODEL = "z-image-turbo"
PREVIEWS = ["reading a book in a quiet library, medium shot, soft window light",
            "walking on a busy street at night, full body, neon lights, candid photo"]
LORA_TARGETS = ["layers.{block}.attention.to_q", "layers.{block}.attention.to_k", "layers.{block}.attention.to_v",
                "layers.{block}.attention.to_out.0", "layers.{block}.feed_forward.w1", "layers.{block}.feed_forward.w2",
                "layers.{block}.feed_forward.w3"]


def preset_dir(p: str | Path) -> Path:
    d = Path(p)
    d = d if d.is_absolute() else PROJECT_ROOT / d
    if not (d / "character.json").is_file():
        raise SystemExit(f"Không thấy {d}/character.json")
    return d


def default_trigger(name: str) -> str:
    """A rare token the base model has no meaning for (e.g. An → anvn)."""
    return re.sub(r"[^a-z0-9]", "", name.lower()) + "vn"


def images(dataset: Path) -> list[Path]:
    return sorted(p for p in dataset.iterdir() if p.is_file() and p.suffix.lower() in IMAGE_EXT
                  and not p.stem.startswith("preview")) if dataset.is_dir() else []


def prepare(preset: Path, trigger: str | None = None, res: int = DEFAULT_RES, rank: int = 16,
            steps: int = DEFAULT_STEPS) -> dict:
    ch = json.loads((preset / "character.json").read_text(encoding="utf-8"))
    trigger = trigger or ch.get("trigger") or default_trigger(ch["name"])
    from services.media.character import noun
    who = noun(ch)
    dataset = preset / "dataset"
    dataset.mkdir(exist_ok=True)
    imgs = images(dataset)
    written = 0
    for img in imgs:
        cap = img.with_suffix(".txt")
        if not cap.is_file() or not cap.read_text(encoding="utf-8").strip():
            cap.write_text(f"photo of {trigger} {who}", encoding="utf-8")
            written += 1
        elif trigger not in cap.read_text(encoding="utf-8"):
            cap.write_text(f"photo of {trigger} {who}, " + cap.read_text(encoding="utf-8").strip(), encoding="utf-8")
            written += 1
    for i, scene in enumerate(PREVIEWS, 1):                      # mflux renders these during training
        (dataset / f"preview{i}.txt").write_text(f"photo of {trigger} {who} {scene}", encoding="utf-8")
    epochs = max(1, round(steps / max(1, len(imgs))))
    total = epochs * max(1, len(imgs))
    preview_every = max(SAVE_EVERY, (total // 3) // SAVE_EVERY * SAVE_EVERY)
    lora = preset / "lora"
    config = {
        # mflux-train picks the trainer from "model" (must be a built-in name: a HF repo id falls through to
        # "Flux1 training is no longer supported") and loads weights from "model_path" — the same 4-bit repo the
        # pipeline renders with, already in models/hf-cache (no 2nd download).
        "model": TRAIN_MODEL,
        "model_path": MODEL,
        "data": str(dataset),
        "seed": int(ch.get("seed", 4)),
        "steps": 9,
        "guidance": 0.0,
        "quantize": None,
        "max_resolution": res,
        "low_ram": True,
        "gradient_checkpointing": True,
        "training_loop": {"num_epochs": epochs, "batch_size": 1, "timestep_low": 4, "timestep_high": 9},
        "optimizer": {"name": "AdamW", "learning_rate": 1e-4},
        "checkpoint": {"save_frequency": SAVE_EVERY, "output_path": str(lora / "training")},   # mflux adds _<date_time>
        "monitoring": {"preview_width": 384, "preview_height": 640, "plot_frequency": SAVE_EVERY,
                       "generate_image_frequency": preview_every},
        "lora_layers": {"targets": [{"module_path": m, "blocks": {"start": 0, "end": 30}, "rank": rank} for m in LORA_TARGETS]},
    }
    save_json(lora / "train.json", config)
    ch["trigger"] = trigger
    save_json(preset / "character.json", ch)
    hours = total * SEC_PER_STEP_512 * (res / 512) ** 2 / 3600
    return {"images": len(imgs), "captions_written": written, "epochs": epochs, "steps": total, "trigger": trigger,
            "config": lora / "train.json", "hours": round(hours, 1), "preview_every": preview_every}


def checkpoints(preset: Path) -> list[tuple[int, Path]]:
    """(step, zip) of every checkpoint in lora/training*/ (mflux names the run folder training_<date_time>)."""
    out = []
    for z in (preset / "lora").glob("training*/**/*_checkpoint.zip"):
        try:
            out.append((int(z.name.split("_", 1)[0]), z))
        except ValueError:
            continue
    return sorted(out, key=lambda x: (x[0], x[1].stat().st_mtime))


def latest_checkpoint(preset: Path) -> tuple[int, Path] | None:
    trained = [c for c in checkpoints(preset) if c[0] > 0]       # step 0 = untrained model: useless to resume/export
    return trained[-1] if trained else None


def train(preset: Path, dry_run: bool = False, fresh: bool = False) -> int:
    cfg = preset / "lora" / "train.json"
    if not cfg.is_file():
        raise SystemExit("Chưa có lora/train.json — chạy prepare trước")
    n = len(images(preset / "dataset"))
    if n < MIN_IMAGES:
        raise SystemExit(f"Dataset chỉ có {n} ảnh — cần ≥ {MIN_IMAGES} (tốt nhất {GOOD_IMAGES}–25), xem README nhân vật")
    setup_hf_cache()
    ensure_venv()
    model = json.loads(cfg.read_text(encoding="utf-8")).get("model")
    if model != TRAIN_MODEL:
        raise SystemExit(f"lora/train.json cũ (model = {model!r}) — chạy lại prepare (caption đã viết được giữ)")
    last = None if (fresh or dry_run) else latest_checkpoint(preset)
    if last:
        print(f"↻ Chạy tiếp từ checkpoint bước {last[0]}: {last[1]}  (train lại từ đầu: thêm --fresh)", flush=True)
        if cfg.stat().st_mtime > last[1].stat().st_mtime:
            print("  ⚠ lora/train.json mới hơn checkpoint — resume dùng config cũ trong checkpoint; muốn áp config mới: --fresh")
        cmd = [str(TRAIN_EXE), "--resume", str(last[1]), "--low-ram"]
    else:
        cmd = [str(TRAIN_EXE), "--config", str(cfg), "--low-ram"]
    if dry_run:
        cmd.append("--dry-run")
    print("$ " + " ".join(cmd), flush=True)
    rc = subprocess.run(cmd).returncode
    if dry_run and rc == 0:              # mflux's dry-run only parses the file; also check it maps to the Z-Image trainer
        probe = ("from mflux.models.common.config.model_config import ModelConfig as M; import json, sys; "
                 "c = json.load(open(sys.argv[1])); n = M.from_name(c['model']).model_name; "
                 "ok = n in {M.z_image().model_name, M.z_image_turbo().model_name}; "
                 "print(('✅ trainer Z-Image: ' if ok else '✘ không phải Z-Image: ') + n); sys.exit(0 if ok else 1)")
        rc = subprocess.run([str(EXE.parent / "python"), "-c", probe, str(cfg)]).returncode
    return rc


def export(preset: Path, scale: float = 1.0) -> Path:
    last = latest_checkpoint(preset)
    if not last:
        raise SystemExit("Chưa có checkpoint nào sau bước 0 trong lora/training_*/ — train thêm rồi export")
    step, z = last
    with zipfile.ZipFile(z) as zf:
        names = sorted(n for n in zf.namelist() if n.endswith("_adapter.safetensors"))
        if not names:
            raise SystemExit(f"{z} không có adapter")
        data = zf.read(names[-1])
    ch = json.loads((preset / "character.json").read_text(encoding="utf-8"))
    out = preset / "lora" / f"{default_trigger(ch['name'])}.safetensors"
    out.write_bytes(data)
    ch.update({"lora": str(out.relative_to(preset)), "lora_scale": scale, "trigger": ch.get("trigger") or default_trigger(ch["name"]),
               "lora_from": f"{z.parent.parent.name}/{z.name} (bước {step})"})
    save_json(preset / "character.json", ch)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="character_lora")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("prepare")
    p.add_argument("preset")
    p.add_argument("--trigger")
    p.add_argument("--res", type=int, default=DEFAULT_RES, help=f"cạnh dài tối đa khi train (mặc định {DEFAULT_RES} cho GPU 6 GB)")
    p.add_argument("--rank", type=int, default=16)
    p.add_argument("--steps", type=int, default=DEFAULT_STEPS, help=f"tổng số bước (mặc định {DEFAULT_STEPS})")
    p = sub.add_parser("train")
    p.add_argument("preset")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--fresh", action="store_true", help="bỏ qua checkpoint cũ, train lại từ đầu")
    p = sub.add_parser("export")
    p.add_argument("preset")
    p.add_argument("--scale", type=float, default=1.0)
    a = ap.parse_args(argv)
    d = preset_dir(a.preset)
    if a.cmd == "prepare":
        r = prepare(d, a.trigger, a.res, a.rank, a.steps)
        print(f"✔ Dataset: {r['images']} ảnh · trigger \"{r['trigger']}\" · {r['captions_written']} caption mới · "
              f"{r['epochs']} epoch = {r['steps']} bước · {a.res}px · checkpoint mỗi {SAVE_EVERY} bước · vẽ thử mỗi {r['preview_every']} bước")
        print(f"  Ước tính ~{r['hours']} giờ trên RTX 3050 6 GB (đo được {SEC_PER_STEP_512} s/bước ở 512px). Dừng giữa chừng: chạy lại train sẽ chạy tiếp.")
        if r["images"] < MIN_IMAGES:
            print(f"⚠ Cần ≥ {MIN_IMAGES} ảnh (tốt nhất {GOOD_IMAGES}–25) trong {d / 'dataset'} trước khi train")
        print(f"  Config: {r['config']}\n  Sửa caption nếu muốn: {d / 'dataset'}/*.txt (giữ \"photo of {r['trigger']} …\" ở đầu)")
        return 0
    if a.cmd == "train":
        return train(d, a.dry_run, a.fresh)
    out = export(d, a.scale)
    print(f"✔ LoRA: {out}\n  character.json đã có lora + trigger → ./scripts/stage.sh character <job> {a.preset}")
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("character_lora", main))
