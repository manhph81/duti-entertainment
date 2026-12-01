"""AI images for `ai_image` scenes with mflux + Z-Image-Turbo (local).

  python -m services.media.images 0001 [--only s01,s03] [--redo s03] [--force] [--dry-run]

--only: just these scenes (each still skipped while its picture matches its prompt) · --redo: draw these again even
if they match (implies --only for them) · --force: draw every selected scene again.

mflux lives in its own persistent venv at models/venvs/mflux (created on first run).
An ephemeral `uv tool run` env was deleted from the uv cache mid-run once (PIL lost
its PNG plugin while saving s07), so the tool no longer depends on the shared cache.

Speed on Apple M1 (no native bfloat16): `--compute-precision float16`, no `--low-ram`
(peak was only 4.3 GB) and 576×1024. Set IMAGE_LOW_RAM=1 to re-enable --low-ram.
macOS Apple Silicon: MLX/Metal. Linux/WSL2: mflux has an NVIDIA build (untested here).
Output: assets/images/<scene_id>.png (upscaled to 1080×1920 at compose).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import time
from pathlib import Path

from libs.platform import result
from libs.platform import PROJECT_ROOT
from services.media import character
from libs.platform.env import job_path, load_json, save_json, setup_hf_cache
from libs.platform.platform import detect

MODEL = "filipstrand/Z-Image-Turbo-mflux-4bit"
WIDTH, HEIGHT, STEPS = 576, 1024, 9
VENV = PROJECT_ROOT / "models" / "venvs" / "mflux"
EXE = VENV / "bin" / "mflux-generate-z-image-turbo"


def ensure_venv() -> None:
    """Create models/venvs/mflux once (outside the uv cache, so nothing prunes it)."""
    if EXE.is_file():
        return
    uv = shutil.which("uv") or "uv"
    print(f"  ⤓ Cài mflux vào {VENV} (1 lần)…", flush=True)
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    subprocess.run([uv, "venv", "--python", "3.11", str(VENV)], check=True, env=env)
    subprocess.run([uv, "pip", "install", "--python", str(VENV / "bin" / "python"), "mflux"], check=True, env=env)


def seed_for(job_id: str, scene_id: str) -> int:
    """Stable per-scene seed so re-runs reproduce the same image."""
    return int(hashlib.sha256(f"{job_id}:{scene_id}".encode()).hexdigest()[:8], 16)


def command(prompt: str, seed: int, out: str, *, macos: bool = True, low_ram: bool = False,
            init_image: str | None = None, strength: float = 0.4, lora: str | None = None, lora_scale: float = 1.0) -> list[str]:
    """mflux command. init_image = image-to-image: keeps the layout/face/colours of that picture
    (strength 0 = ignore it … 1 = copy it); the model never reads a file path written inside the prompt."""
    cmd = [str(EXE), "--model", MODEL, "--prompt", prompt, "--width", str(WIDTH), "--height", str(HEIGHT),
           "--steps", str(STEPS), "--seed", str(seed), "--output", out]
    if init_image:
        cmd += ["--image", init_image, str(strength)]
    if lora:                                     # character LoRA (services/media/character_lora.py)
        cmd += ["--lora", lora, str(lora_scale)]
    if macos:
        cmd += ["--compute-precision", "float16"]  # M1 has no native bf16: ~27% faster
    if low_ram:
        cmd.append("--low-ram")
    return cmd


INDEX = "index.json"      # assets/images/index.json: {scene_id: {"hash", "seed", "at"}} — what each image was made from


def image_hash(cmd: list[str]) -> str:
    """What decides the picture: prompt, seed, model, size, steps, reference image, LoRA — not the output path, the
    executable or speed flags. A scene whose hash changed (prompt edited, character / LoRA changed) is drawn again."""
    keep, skip_next = [], False
    for i, a in enumerate(cmd[1:], 1):
        if skip_next:
            skip_next = False
            continue
        if a in ("--output", "--compute-precision"):
            skip_next = True
            continue
        if a == "--low-ram":
            continue
        keep.append(a)
    return hashlib.sha1("\x1f".join(keep).encode("utf-8")).hexdigest()[:16]


def load_index(out_dir: Path) -> dict:
    f = out_dir / INDEX
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else {}
    except ValueError:
        return {}


BLANK_RETRIES = 2


def is_blank(path: Path | str) -> bool:
    """All-black output: the sampler hit NaN (mflux warns "invalid value encountered in cast"). Retrying with another
    seed fixes it — seen on 2/20 FLUX.2 edits for the An dataset."""
    from PIL import Image
    try:
        with Image.open(path) as im:
            return im.convert("L").getextrema()[1] < 8
    except OSError:
        return True


def with_seed(cmd: list[str], seed: int) -> list[str]:
    out = list(cmd)
    out[out.index("--seed") + 1] = str(seed)
    return out


def run_mflux(cmd: list[str], out: Path, seed: int, log=print) -> tuple[int, int]:
    """Run one mflux command into `out`; returns (exit code, seed used).
    mflux never overwrites (it writes out_1.png next to it), so an old file is removed first;
    a black (NaN) result is retried with a different seed."""
    for k in range(BLANK_RETRIES + 1):
        if out.exists():
            out.unlink()
        rc = subprocess.run(with_seed(cmd, seed), env=os.environ.copy()).returncode
        if rc != 0 or not out.is_file():
            return rc or 1, seed
        if not is_blank(out):
            return 0, seed
        log(f"  ⚠ {out.name} ra ảnh đen (NaN) với seed {seed} → thử seed khác ({k + 1}/{BLANK_RETRIES})")
        seed += 7919
    out.unlink(missing_ok=True)
    return 2, seed


def scene_command(job_id: str, sc: dict, out: str, ch: dict | None, *, macos: bool, low_ram: bool) -> tuple[list[str], int, bool]:
    """mflux command for one scene (its image_hash decides whether an existing picture is still valid).
    Scenes featuring the job's character get its full description,
    its fixed seed and image-to-image from its reference picture (services/media/character.py). Story-series characters: their
    face verbatim and one seed per character for the whole series (services/creative/story.scene_image)."""
    prompt, seed, with_char = sc["prompt"], seed_for(job_id, sc["id"]), False
    if ch and character.uses(prompt, ch):
        prompt, seed, with_char = character.scene_prompt(prompt, ch), int(ch.get("seed", seed)), True
    else:                                        # story series: the face verbatim + one seed per character (services/creative/story.py)
        from libs.common import ports              # creative (ADR-0018)
        prompt, char_seed = ports.creative().story_scene_image(job_id, prompt)
        seed = char_seed if char_seed is not None else seed
    strength = float(ch.get("strength", character.DEFAULT_STRENGTH)) if with_char else 0.0
    ref = ch.get("ref") if with_char and strength > 0 else None      # 0 = no image-to-image (default for scenes)
    lora = ch.get("lora") if with_char else None
    return command(prompt, seed, out, macos=macos, low_ram=low_ram, init_image=ref, strength=strength or 0.4,
                   lora=lora, lora_scale=float(ch.get("lora_scale", 1.0)) if lora else 1.0), seed, with_char


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("job_id")
    ap.add_argument("--only", help="comma-separated scene ids")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--redo", default="", help="comma-separated scene ids to draw again even when their picture matches")
    ap.add_argument("--dry-run", action="store_true", help="print commands, generate nothing")
    args = ap.parse_args(argv)

    setup_hf_cache()
    job = job_path(args.job_id)
    plan = load_json(job / "scene_plan.json")
    redo = {x for x in args.redo.split(",") if x}
    only = (set(args.only.split(",")) | redo) if args.only else (redo or None)
    scenes = [s for s in plan["scenes"] if s["visual_type"] == "ai_image" and (not only or s["id"] in only)]
    out_dir = job / "assets" / "images"
    out_dir.mkdir(parents=True, exist_ok=True)

    macos = detect() == "macos"
    low_ram = os.environ.get("IMAGE_LOW_RAM") == "1"
    ch = character.for_job(args.job_id) if args.dry_run else character.refresh(args.job_id)
    if ch and ch.get("refreshed"):
        print(f"  ↻ Nhân vật {ch['name']}: lấy bản mới trong thư viện ({', '.join(ch['refreshed'])} đã đổi so với bản lưu trong job)")
    if not args.dry_run:
        ensure_venv()
    print(f"▶ Ảnh AI: {len(scenes)} cảnh · {MODEL} · {WIDTH}×{HEIGHT} · {STEPS} steps")
    if ch:
        n = sum(character.uses(s["prompt"], ch) for s in scenes)
        print(f"  👤 Nhân vật {ch['name']}: {n}/{len(scenes)} cảnh · seed {ch.get('seed')} · "
              + (f"ảnh tham chiếu {Path(ch['ref']).name} (strength {ch.get('strength')})"
                 if ch.get("ref") and float(ch.get("strength") or 0) > 0 else "mô tả + seed (không image-to-image)")
              + (f" · LoRA {Path(ch['lora']).name} ×{ch.get('lora_scale', 1.0)}" if ch.get("lora") else ""))
    log = []
    index = load_index(out_dir)
    for i, sc in enumerate(scenes, 1):
        out = out_dir / f"{sc['id']}.png"
        cmd, seed, with_char = scene_command(args.job_id, sc, str(out), ch, macos=macos, low_ram=low_ram)
        h = image_hash(cmd)
        recorded = (index.get(sc["id"]) or {}).get("hash")
        force = args.force or sc["id"] in redo
        if out.is_file() and not force and recorded in (None, h):
            if recorded is None and not args.dry_run:          # made before the index existed: adopt it as-is
                index[sc["id"]] = {"hash": h, "seed": seed, "at": time.strftime("%Y-%m-%dT%H:%M:%S"), "adopted": True}
                save_json(out_dir / INDEX, index)
            print(f"  ↷ {sc['id']} đã có, bỏ qua")
            continue
        if out.is_file() and not force:
            print(f"  ↻ {sc['id']}: prompt / nhân vật đã đổi → vẽ lại")
        elif out.is_file():
            print(f"  ↻ {sc['id']}: vẽ lại theo yêu cầu")
        tag = f" 👤 {ch['name']}" if with_char else ""
        if args.dry_run:
            print(f"  $ {sc['id']}{tag} seed {seed}" + (f" · --image {Path(cmd[cmd.index('--image') + 1]).name}" if "--image" in cmd else ""))
            continue
        print(f"  [{i}/{len(scenes)}] {sc['id']}{tag} (seed {seed})", flush=True)
        t0 = time.perf_counter()
        rc, seed = run_mflux(cmd, out, seed)
        elapsed = round(time.perf_counter() - t0, 1)
        if rc != 0:
            print(f"  ✘ {sc['id']} lỗi (exit {rc}{', ảnh đen sau ' + str(BLANK_RETRIES + 1) + ' lần' if rc == 2 else ''})")
            result.data(failed_scene=sc["id"], scene_index=i, scenes=len(scenes))
            result.fail("tool_error", f"ảnh {sc['id']} lỗi" + (f" (ảnh đen sau {BLANK_RETRIES + 1} lần)" if rc == 2 else f" (mflux exit {rc})"))
            return 1
        log.append({"scene_id": sc["id"], "seed": seed, "elapsed_s": elapsed})
        index[sc["id"]] = {"hash": h, "seed": seed, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}
        save_json(out_dir / INDEX, index)                      # after each image: a stopped run keeps what it made
        print(f"  ✔ {sc['id']} xong sau {elapsed}s")

    if log:
        save_json(out_dir / f"timing-{int(time.time())}.json", {"model": MODEL, "steps": STEPS, "images": log})
    print("✅ Ảnh AI xong")
    result.data(scenes=len(scenes))
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("images", main))
