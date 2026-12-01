"""Separation itself, for services/beat/beat.py — runs in the separator venv (models/venvs/separator: audio-separator +
torch / onnxruntime), so stdlib + audio_separator only, nothing of studio/.

  python services/beat/beat_worker.py --download --models-dir D                    # fetch the model once (install)
  python services/beat/beat_worker.py --in song.wav --out DIR --models-dir D [--crowd] [--denoise] [--bass-guard 150]
      → DIR/beat.wav (everything but the voice) + DIR/removed.wav (what was taken out); last stdout line = JSON

Default model chosen in B0 of docs/BEAT-PLAN.md: Demucs v4 `htdemucs` (MIT), fp16 + 1 shift (no audible change, 2× faster);
--model picks another (Demucs FT, MDX-Net Inst HQ3, BS-RoFormer — the list is libs/contracts/beats.py SEPARATORS).
--crowd / --denoise: one more model on the beat (applause / noise); what it takes below --bass-guard Hz goes back into
the beat — on a studio song both models took mostly the bass (B0 run 1).
"""

from __future__ import annotations

import argparse
import json
import logging
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

VOCAL = "htdemucs.yaml"
CROWD = "UVR-MDX-NET_Crowd_HQ_1.onnx"
DENOISE = "UVR-DeNoise.pth"
REMOVED = {"vocals", "crowd", "noise", "echo", "reverb"}         # stems that are what we take OUT
STEM_RE = re.compile(r"_\(([^)]+)\)")
FAST = {"use_autocast": True,
        "mdxc_params": {"segment_size": 256, "override_model_segment_size": False, "batch_size": 1, "overlap": 2, "pitch_shift": 0},
        "demucs_params": {"segment_size": "Default", "shifts": 1, "overlap": 0.25, "segments_enabled": True}}


def preload_cuda() -> None:
    """onnxruntime-gpu finds libcublasLt / libcudnn / libcurand only after this (pip puts them in site-packages)."""
    try:
        import onnxruntime
        if hasattr(onnxruntime, "preload_dlls"):
            onnxruntime.preload_dlls()
    except Exception:                                   # noqa: BLE001 — CPU then
        pass


def stem_of(p: Path) -> str:
    m = STEM_RE.findall(p.stem)
    return m[-1] if m else "?"


def split_keep(files: list[Path]) -> tuple[list[Path], list[Path]]:
    return ([p for p in files if stem_of(p).lower() not in REMOVED], [p for p in files if stem_of(p).lower() in REMOVED])


def mix(files: list[Path], dst: Path) -> None:
    if len(files) == 1:
        shutil.copyfile(files[0], dst)
        return
    cmd = ["ffmpeg", "-y", "-v", "error"]
    for f in files:
        cmd += ["-i", str(f)]
    cmd += ["-filter_complex", f"amix=inputs={len(files)}:normalize=0", "-c:a", "pcm_f32le", str(dst)]
    subprocess.run(cmd, check=True)


def mix_guarded(keep: list[Path], gone: list[Path], beat: Path, removed: Path, hz: int) -> None:
    """Beat = keep + (removed below hz); removed = removed above hz (4th-order crossover)."""
    cmd = ["ffmpeg", "-y", "-v", "error"]
    for f in keep + gone:
        cmd += ["-i", str(f)]
    k = "".join(f"[{i}:a]" for i in range(len(keep)))
    g = "".join(f"[{i + len(keep)}:a]" for i in range(len(gone)))
    graph = (f"{k}amix=inputs={len(keep)}:normalize=0[k];{g}amix=inputs={len(gone)}:normalize=0[g];[g]asplit[g1][g2];"
             f"[g1]lowpass=f={hz},lowpass=f={hz}[gl];[k][gl]amix=inputs=2:normalize=0[beat];"
             f"[g2]highpass=f={hz},highpass=f={hz}[rem]")
    cmd += ["-filter_complex", graph, "-map", "[beat]", "-c:a", "pcm_f32le", str(beat),
            "-map", "[rem]", "-c:a", "pcm_f32le", str(removed)]
    subprocess.run(cmd, check=True)


def separator(models_dir: Path, out_dir: Path, model: str):
    from audio_separator.separator import Separator
    out_dir.mkdir(parents=True, exist_ok=True)
    sep = Separator(log_level=logging.WARNING, model_file_dir=str(models_dir), output_dir=str(out_dir), output_format="WAV", **FAST)
    sep.load_model(model_filename=model)
    return sep


def run_model(models_dir: Path, work: Path, model: str, src: Path) -> list[Path]:
    od = work / Path(model).stem
    files = separator(models_dir, od, model).separate(str(src))
    got = [Path(x) if Path(x).is_absolute() else od / x for x in files]
    got = [p for p in got if p.is_file()]
    if not got:
        raise RuntimeError(f"{model} không ra file nào")
    return got


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", type=Path)
    ap.add_argument("--out", type=Path)
    ap.add_argument("--models-dir", type=Path, required=True)
    ap.add_argument("--crowd", action="store_true")
    ap.add_argument("--denoise", action="store_true")
    ap.add_argument("--bass-guard", type=int, default=150)
    ap.add_argument("--model", default=VOCAL, help="model bỏ lời (libs/contracts/beats.py SEPARATORS), mặc định Demucs")
    ap.add_argument("--download", action="store_true", help="chỉ tải model (lúc cài)")
    a = ap.parse_args(argv)
    preload_cuda()
    a.models_dir.mkdir(parents=True, exist_ok=True)
    if a.download:
        import tempfile
        with tempfile.TemporaryDirectory() as tmp:
            separator(a.models_dir, Path(tmp), a.model)
        print(json.dumps({"ok": True, "model": a.model}), flush=True)
        return 0
    if not (a.src and a.out and a.src.is_file()):
        ap.error("cần --in <wav> và --out <thư mục>")
    work = a.out / "_work"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir(parents=True)
    t0 = time.monotonic()
    print(f"▶ Bỏ lời ({a.model})…", flush=True)
    keep, gone = split_keep(run_model(a.models_dir, work, a.model, a.src))
    if not keep or not gone:
        raise SystemExit(f"✘ {a.model} không tách được phần lời")
    beat, removed = work / "beat-1.wav", [work / "removed-1.wav"]
    mix(keep, beat)
    mix(gone, removed[0])
    for flag, model, label in ((a.crowd, CROWD, "Bỏ vỗ tay / đám đông"), (a.denoise, DENOISE, "Giảm tạp âm")):
        if not flag:
            continue
        print(f"▶ {label}…", flush=True)
        k, g = split_keep(run_model(a.models_dir, work, model, beat))
        if not k or not g:
            print(f"  ⚠ {model}: không tách được, bỏ qua bước này", flush=True)
            continue
        n = len(removed) + 1
        nb, nr = work / f"beat-{n}.wav", work / f"removed-{n}.wav"
        if a.bass_guard > 0:
            mix_guarded(k, g, nb, nr, a.bass_guard)
        else:
            mix(k, nb)
            mix(g, nr)
        beat = nb
        removed.append(nr)
    shutil.move(str(beat), str(a.out / "beat.wav"))
    mix(removed, a.out / "removed.wav")
    shutil.rmtree(work, ignore_errors=True)
    print(json.dumps({"ok": True, "model": a.model, "seconds": round(time.monotonic() - t0, 1),
                      "crowd": a.crowd, "denoise": a.denoise, "bass_guard_hz": a.bass_guard}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
