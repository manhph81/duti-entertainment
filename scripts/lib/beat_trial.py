"""B0 of docs/BEAT-PLAN.md: try source-separation models on a few songs and write what to listen to.

Runs in the separator venv (models/venvs/separator: audio-separator + torch / onnxruntime) — stdlib + audio_separator
only, nothing of studio/ (its deps are not in that venv). Started by scripts/beat_trial.sh:

  python scripts/lib/beat_trial.py --out <dir> --models-dir <dir> [--vocal a,b,c] [--crowd m] [--denoise m] file…

Three phases, each model loaded once for every song:
  A · remove vocals  — every --vocal model on every song            → beat (instrumental) + removed (vocals)
  B · remove crowd   — --crowd on every beat of A                   → beat without applause / crowd
  C · denoise        — --denoise on every output of B               → beat without noise
Result: <out>/<song>/listen/*.mp3 (what to compare by ear) + <out>/report.md / report.json (time, VRAM, errors).
"""

from __future__ import annotations

import argparse
import json
import platform
import re
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

VOCAL = ["htdemucs.yaml", "UVR-MDX-NET-Inst_HQ_3.onnx", "model_bs_roformer_ep_317_sdr_12.9755.ckpt"]
CROWD = "UVR-MDX-NET_Crowd_HQ_1.onnx"
DENOISE = "UVR-DeNoise.pth"
SHORT = {"htdemucs.yaml": "demucs", "UVR-MDX-NET-Inst_HQ_3.onnx": "mdx-inst-hq3",
         "model_bs_roformer_ep_317_sdr_12.9755.ckpt": "bs-roformer", CROWD: "crowd", DENOISE: "denoise"}
REMOVED = {"vocals", "crowd", "noise", "echo", "reverb"}        # stems that are what we take OUT
MAX_S = 15 * 60
STEM_RE = re.compile(r"_\(([^)]+)\)")


def short(model: str) -> str:
    return SHORT.get(model) or re.sub(r"[^\w.-]+", "-", Path(model).stem)[:40]


def slug(path: Path) -> str:
    return (re.sub(r"[^\w-]+", "-", path.stem, flags=re.ASCII).strip("-").lower() or "song")[:40]


def run(cmd: list[str]) -> str:
    return subprocess.run(cmd, check=True, capture_output=True, text=True).stdout


def duration(path: Path) -> float:
    out = run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(path)]).strip()
    return float(out or 0)


def to_mp3(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", "alimiter=limit=0.95",
                    "-c:a", "libmp3lame", "-b:a", "320k", str(dst)], check=True)


def mix(files: list[Path], dst: Path) -> None:
    """Sum stems back (Demucs: drums + bass + other = everything but the vocals)."""
    if len(files) == 1:
        shutil.copyfile(files[0], dst)
        return
    cmd = ["ffmpeg", "-y", "-v", "error"]
    for f in files:
        cmd += ["-i", str(f)]
    cmd += ["-filter_complex", f"amix=inputs={len(files)}:normalize=0", "-c:a", "pcm_f32le", str(dst)]
    subprocess.run(cmd, check=True)


class Vram:
    """Peak GPU memory used while a model runs (nvidia-smi every 0.5 s, minus what was used before). None: no NVIDIA."""

    def __init__(self):
        self.smi = shutil.which("nvidia-smi")
        self.base = self.peak = self._used()
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._poll, daemon=True)

    def _used(self) -> int | None:
        if not self.smi:
            return None
        try:
            out = run([self.smi, "--query-gpu=memory.used", "--format=csv,noheader,nounits"])
            return int(out.split()[0])
        except (subprocess.SubprocessError, ValueError, IndexError, OSError):
            return None

    def _poll(self):
        while not self._stop.wait(0.5):
            u = self._used()
            if u is not None and (self.peak is None or u > self.peak):
                self.peak = u

    def __enter__(self):
        self._t.start()
        return self

    def __exit__(self, *a):
        self._stop.set()
        self._t.join(2)

    def mb(self) -> int | None:
        return None if self.base is None or self.peak is None else max(0, self.peak - self.base)


def preload_cuda() -> None:
    """onnxruntime-gpu looks for libcublasLt / libcudnn / libcurand on the system path, but pip put them in
    site-packages/nvidia/*: without this, MDX models (.onnx) silently ran on the CPU (B0 run 1)."""
    try:
        import onnxruntime
        if hasattr(onnxruntime, "preload_dlls"):
            onnxruntime.preload_dlls()
    except Exception:                                       # noqa: BLE001 — CPU then; env_info says so
        pass


def onnx_gpu(models_dir: Path) -> bool | None:
    """Does an .onnx model really get the CUDA provider (available ≠ loadable)? None: no .onnx model yet."""
    try:
        import onnxruntime
        model = next(iter(sorted(models_dir.glob("*.onnx"))), None)
        if model is None:
            return None
        if "CUDAExecutionProvider" not in onnxruntime.get_available_providers():
            return False
        onnxruntime.set_default_logger_severity(4)
        sess = onnxruntime.InferenceSession(str(model), providers=["CUDAExecutionProvider", "CPUExecutionProvider"])
        return "CUDAExecutionProvider" in sess.get_providers()
    except Exception:                                       # noqa: BLE001
        return False


def env_info() -> dict:
    info: dict = {"python": sys.version.split()[0], "platform": platform.platform()}
    try:
        from importlib.metadata import version
        info["audio_separator"] = version("audio-separator")
    except Exception as exc:                                # noqa: BLE001 — report, do not stop
        info["audio_separator"] = f"? ({exc})"
    try:
        import torch
        info["torch"] = torch.__version__
        info["cuda"] = torch.cuda.is_available()
        info["gpu"] = torch.cuda.get_device_name(0) if info["cuda"] else None
        info["mps"] = bool(getattr(torch.backends, "mps", None) and torch.backends.mps.is_available())
    except Exception as exc:                                # noqa: BLE001
        info["torch"] = f"? ({exc})"
    try:
        import onnxruntime
        info["onnx_providers"] = onnxruntime.get_available_providers()
    except Exception as exc:                                # noqa: BLE001
        info["onnx_providers"] = f"? ({exc})"
    return info


def supported(cli: Path) -> str:
    try:
        return run([str(cli), "--list_models"])
    except (subprocess.SubprocessError, OSError) as exc:
        return f"(không liệt kê được model: {exc})"


FAST = {"use_autocast": True,                                          # fp16 on the GPU
        "mdxc_params": {"segment_size": 256, "override_model_segment_size": False, "batch_size": 1, "overlap": 2, "pitch_shift": 0},
        "demucs_params": {"segment_size": "Default", "shifts": 1, "overlap": 0.25, "segments_enabled": True}}


def separate(sep_cls, model: str, models_dir: Path, out_dir: Path, inputs: list[Path], fast: bool = False) -> tuple[dict, dict[Path, list[Path]]]:
    """Load `model` once, run it on every input → (stats, {input: output files})."""
    out_dir.mkdir(parents=True, exist_ok=True)
    import logging
    stats: dict = {"model": model, "load_s": None, "runs": [], "error": None}
    outputs: dict[Path, list[Path]] = {}
    try:
        sep = sep_cls(log_level=logging.WARNING, model_file_dir=str(models_dir), output_dir=str(out_dir), output_format="WAV",
                      **(FAST if fast else {}))
        t0 = time.monotonic()
        with Vram() as v:
            sep.load_model(model_filename=model)
        stats["load_s"] = round(time.monotonic() - t0, 1)
    except Exception as exc:                                # noqa: BLE001 — one model failing must not stop the trial
        stats["error"] = f"{type(exc).__name__}: {exc}"
        print(f"  ✘ {model}: {stats['error']}", flush=True)
        return stats, outputs
    for f in inputs:
        t0 = time.monotonic()
        try:
            with Vram() as v:
                files = sep.separate(str(f))
            got = [Path(x) if Path(x).is_absolute() else out_dir / x for x in files]
            outputs[f] = [p for p in got if p.is_file()]
            run_s = round(time.monotonic() - t0, 1)
            stats["runs"].append({"input": f.name, "seconds": run_s, "vram_mb": v.mb(), "stems": [stem_of(p) for p in got]})
            print(f"  ✔ {short(model)} · {f.name}: {run_s}s" + (f" · VRAM +{v.mb()} MB" if v.mb() is not None else ""), flush=True)
        except Exception as exc:                            # noqa: BLE001
            stats["runs"].append({"input": f.name, "error": f"{type(exc).__name__}: {exc}"})
            print(f"  ✘ {short(model)} · {f.name}: {type(exc).__name__}: {exc}", flush=True)
    return stats, outputs


def stem_of(p: Path) -> str:
    m = STEM_RE.findall(p.stem)
    return m[-1] if m else "?"


def split_keep(files: list[Path]) -> tuple[list[Path], list[Path]]:
    keep = [p for p in files if stem_of(p).lower() not in REMOVED]
    gone = [p for p in files if stem_of(p).lower() in REMOVED]
    return keep, gone


def mix_guarded(keep: list[Path], gone: list[Path], beat: Path, removed: Path, hz: int) -> None:
    """Stage B / C (crowd, noise): what the model took out below `hz` goes back into the beat. Applause and hiss live
    above it; in B0 run 1 both models took mostly the bass / 808 of a studio song (removed part loudest < 200 Hz).
    4th-order crossover (two 2-pole filters each side): low + high of the removed part ≈ the removed part."""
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


LISTEN = [("mdx-inst-hq3", "mdx-net"), ("bs-roformer", "bs-roformer"), ("demucs", "demucs")]   # (tag, clip name), in this order
CLIP_S = 30


def loudest_window(wav: Path, seconds: int = CLIP_S) -> float:
    """Start (s) of the `seconds` where `wav` (the removed vocals) is loudest — the hardest part for the models."""
    out = subprocess.run(["ffmpeg", "-nostats", "-i", str(wav), "-af",
                          "aresample=8000,asetnsamples=8000,astats=metadata=1:reset=1,"
                          "ametadata=print:key=lavfi.astats.Overall.RMS_level", "-f", "null", "-"],
                         capture_output=True, text=True).stderr
    db = []
    for m in re.finditer(r"RMS_level=(-?[\d.]+|-inf)", out):
        v = m.group(1)
        db.append(-120.0 if v == "-inf" else float(v))
    if len(db) <= seconds:
        return 0.0
    power = [10 ** (d / 10) for d in db]
    best, start, cur = -1.0, 0, sum(power[:seconds])
    for i in range(len(power) - seconds + 1):
        if i:
            cur += power[i + seconds - 1] - power[i - 1]
        if cur > best:
            best, start = cur, i
    return float(start)


def clip(src: Path, dst: Path, start: float, seconds: int = CLIP_S) -> None:
    """`seconds` from `start`, same loudness for every clip (a louder file sounds 'better'), short fades."""
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{start:g}", "-t", str(seconds), "-i", str(src), "-af",
                    f"loudnorm=I=-16:TP=-1.5:LRA=11,afade=t=in:d=0.3,afade=t=out:st={seconds - 0.5}:d=0.5",
                    "-ar", "44100", "-c:a", "libmp3lame", "-b:a", "256k", str(dst)], check=True)


def listening_set(sd: Path) -> Path | None:
    """<song>/nghe-thu/: the original + one beat per model, 30 s where the singing is loudest, same loudness —
    4–5 files instead of the ~19 of listen/. + HUONG-DAN.txt."""
    base = sd / f"{sd.name}.wav"
    beats = [(name, sd / f"{sd.name}__1-{tag}.wav", sd / f"{sd.name}__1-{tag}-removed.wav") for tag, name in LISTEN]
    beats = [b for b in beats if b[1].is_file()]
    if not base.is_file() or not beats:
        return None
    vocals = next((r for _, _, r in beats if r.is_file()), None)
    start = loudest_window(vocals) if vocals else 0.0
    nd = sd / "nghe-thu"
    shutil.rmtree(nd, ignore_errors=True)
    nd.mkdir()
    clip(base, nd / "1-ban-goc.mp3", start)
    files = ["1-ban-goc.mp3"]
    for i, (name, beat, _) in enumerate(beats, 2):
        clip(beat, nd / f"{i}-beat-{name}.mp3", start)
        files.append(f"{i}-beat-{name}.mp3")
    crowd = sd / f"{sd.name}__1-bs-roformer+2-crowd.wav"
    if crowd.is_file():
        n = len(files) + 1
        clip(crowd, nd / f"{n}-beat-bs-roformer-bo-vo-tay.mp3", start)
        files.append(f"{n}-beat-bs-roformer-bo-vo-tay.mp3")
    mm, ss = divmod(int(start), 60)
    guide = [f"Nghe thử — {sd.name}", "",
             f"Mỗi file là cùng 1 đoạn {CLIP_S} giây (từ {mm}:{ss:02d} của bài, chỗ hát to nhất = chỗ khó tách nhất),",
             "đã chỉnh cho to bằng nhau. Nghe theo thứ tự:", ""]
    guide += [f"  {f}" for f in files]
    guide += ["", "Trả lời 2 câu:",
              "  1. File beat nào còn nghe tiếng hát / rap ít nhất?",
              "  2. File đó trống, bass, giai điệu có bị méo hay rè không?"]
    if crowd.is_file():
        guide += ["  3. (Chỉ bản live) File 'bo-vo-tay' có bớt tiếng vỗ tay mà không làm nhạc tệ đi không?",
                  "     Bài thu phòng (không có vỗ tay) thì bỏ qua file này."]
    (nd / "HUONG-DAN.txt").write_text("\n".join(guide) + "\n", encoding="utf-8")
    return nd


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="*", type=Path)
    ap.add_argument("--listen-only", action="store_true", help="chỉ làm lại <bài>/nghe-thu/ từ kết quả đã có trong --out")
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--models-dir", type=Path, required=True)
    ap.add_argument("--vocal", default=",".join(VOCAL))
    ap.add_argument("--crowd", default=CROWD, help="'' = bỏ qua")
    ap.add_argument("--denoise", default=DENOISE, help="'' = bỏ qua")
    ap.add_argument("--fast", action="store_true", help="fp16 + overlap 2 (RoFormer) / shifts 1 (Demucs)")
    ap.add_argument("--bass-guard", type=int, default=150, help="pha B/C: trả lại phần bị bỏ dưới N Hz (0 = tắt)")
    a = ap.parse_args(argv)
    if a.listen_only:
        made = [nd for sd in sorted(p for p in a.out.iterdir() if p.is_dir() and not p.name.startswith("_"))
                if (nd := listening_set(sd))]
        for nd in made:
            print(f"🎧 {nd}", flush=True)
        return 0 if made else 1
    if not a.files:
        ap.error("thiếu file nhạc")
    preload_cuda()
    from audio_separator.separator import Separator

    out, mdir = a.out, a.models_dir
    out.mkdir(parents=True, exist_ok=True)
    mdir.mkdir(parents=True, exist_ok=True)
    report: dict = {"at": time.strftime("%Y-%m-%d %H:%M:%S"), "env": {**env_info(), "onnx_gpu": onnx_gpu(mdir)},
                    "fast": a.fast, "bass_guard_hz": a.bass_guard, "songs": [], "phases": []}
    print("▶ Môi trường: " + json.dumps(report["env"], ensure_ascii=False), flush=True)
    listing = supported(Path(sys.executable).with_name("audio-separator"))
    vocal = [m.strip() for m in a.vocal.split(",") if m.strip()]
    for m in vocal + [a.crowd, a.denoise]:
        if m and m not in listing:
            print(f"  ⚠ {m} không có trong --list_models của bản audio-separator này (vẫn thử; xem ./scripts/beat_trial.sh models)", flush=True)

    # 0 · source → wav 44.1 kHz stereo, one folder per song
    songs: dict[Path, Path] = {}                     # source wav → song folder
    for f in a.files:
        if not f.is_file():
            print(f"  ✘ không thấy {f}", flush=True)
            continue
        d = duration(f)
        if d <= 0 or d > MAX_S:
            print(f"  ✘ {f.name}: dài {d:.0f}s — cần 0–{MAX_S // 60} phút", flush=True)
            continue
        name = slug(f)
        while (out / name) in songs.values():
            name += "-2"
        sd = out / name
        (sd / "listen").mkdir(parents=True, exist_ok=True)
        wav = sd / f"{name}.wav"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(f), "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", str(wav)], check=True)
        to_mp3(wav, sd / "listen" / "0-goc.mp3")
        songs[wav] = sd
        report["songs"].append({"file": str(f), "slug": name, "seconds": round(d, 1)})
    if not songs:
        print("✘ Không có bài nào để tách", flush=True)
        return 1

    def place(stage: str, model: str, outputs: dict[Path, list[Path]], owner: dict[Path, Path]) -> dict[Path, Path]:
        """Outputs of one model → <song>/<stage>-<model>-beat.wav (+ removed); → {beat wav: song folder}."""
        beats: dict[Path, Path] = {}
        for src, files in outputs.items():
            sd = owner[src]
            keep, gone = split_keep(files)
            if not keep:
                continue
            tag = f"{stage}-{short(model)}" if stage == "1" else f"{src.stem.split('__')[-1]}+{stage}-{short(model)}"
            tag = tag[:90]
            beat = sd / f"{sd.name}__{tag}.wav"
            rem = sd / f"{sd.name}__{tag}-removed.wav"
            if stage != "1" and gone and a.bass_guard > 0:
                mix_guarded(keep, gone, beat, rem, a.bass_guard)
            else:
                mix(keep, beat)
                if gone:
                    mix(gone, rem)
            to_mp3(beat, sd / "listen" / f"{tag}-beat.mp3")
            if gone:
                to_mp3(rem, sd / "listen" / f"{tag}-da-bo.mp3")
            beats[beat] = sd
        return beats

    # A · vocals
    print("\n▶ A · Bỏ lời (mỗi model chạy trên mọi bài)", flush=True)
    stage_a: dict[Path, Path] = {}
    for m in vocal:
        stats, outs = separate(Separator, m, mdir, out / "_raw" / f"1-{short(m)}", list(songs), a.fast)
        report["phases"].append({"phase": "A", **stats})
        stage_a.update(place("1", m, outs, songs))
    # B · crowd / applause
    stage_b: dict[Path, Path] = {}
    if a.crowd and stage_a:
        print("\n▶ B · Bỏ vỗ tay / đám đông", flush=True)
        stats, outs = separate(Separator, a.crowd, mdir, out / "_raw" / "2-crowd", list(stage_a), a.fast)
        report["phases"].append({"phase": "B", **stats})
        stage_b = place("2", a.crowd, outs, stage_a)
    # C · noise
    if a.denoise and (stage_b or stage_a):
        print("\n▶ C · Giảm tạp âm", flush=True)
        base = stage_b or stage_a
        stats, outs = separate(Separator, a.denoise, mdir, out / "_raw" / "3-denoise", list(base), a.fast)
        report["phases"].append({"phase": "C", **stats})
        place("3", a.denoise, outs, base)

    (out / "report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    lines = [f"# Thử tách beat — {report['at']}", "", "```", json.dumps(report["env"], ensure_ascii=False, indent=1), "```", "",
             "| Pha | Model | Nạp (s) | Bài | Thời gian (s) | VRAM thêm (MB) | Phần ra / lỗi |", "|---|---|---|---|---|---|---|"]
    for ph in report["phases"]:
        if ph["error"]:
            lines.append(f"| {ph['phase']} | {ph['model']} | — | — | — | — | ✘ {ph['error'][:200]} |")
        for r in ph["runs"]:
            lines.append(f"| {ph['phase']} | {ph['model']} | {ph['load_s']} | {r['input']} | {r.get('seconds', '—')} | "
                         f"{r.get('vram_mb', '—')} | {('✘ ' + r['error'][:200]) if r.get('error') else ', '.join(r['stems'])} |")
    lines += ["", "**Nghe thử: chỉ cần `<bài>/nghe-thu/`** (bản gốc + 1 beat mỗi model, cùng 1 đoạn 30 s, to bằng nhau; "
              "câu hỏi trong `HUONG-DAN.txt`). `<bài>/listen/` là mọi file, chỉ để soi thêm."]
    (out / "report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"\n✅ Xong · báo cáo: {out / 'report.md'}", flush=True)
    for sd in sorted(set(songs.values())):
        nd = listening_set(sd)
        print(f"   🎧 nghe thử: {nd or sd / 'listen'}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
