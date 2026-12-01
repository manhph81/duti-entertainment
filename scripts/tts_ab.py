"""A/B test Vietnamese TTS engines on the same text (P0).

Each engine runs in its own throwaway environment via `uv run --with`, so their
dependencies never touch the project environment:

  uv run --with vieneu --with soundfile python scripts/tts_ab.py --provider vieneu
  uv run --with zerotts --with soundfile python scripts/tts_ab.py --provider zerotts

Output: projects/_tts_ab/<provider>[-<voice>].wav + result.json (timing, RTF);
--list-voices also writes projects/_tts_ab/voices-<provider>.json (read by the web UI's Kho giọng).
First run downloads model weights (hundreds of MB) — this is a long-running step
the user runs themselves (AGENTS.md rule 2).
"""

from __future__ import annotations

import argparse
import json
import os
import shutil
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TEXT = ROOT / "context" / "tts_sample_vi.txt"
# Same place as libs.platform.platform.data_dir() (STUDIO_DATA_DIR or ./projects) — not imported: this script runs
# in a throwaway `uv run --with <engine>` env.
OUT_DIR = Path(os.environ.get("STUDIO_DATA_DIR", "").strip() or ROOT / "projects").expanduser() / "_tts_ab"
DEFAULT_VOICE = {"vieneu": None, "zerotts": "maichi"}  # None = first preset voice

# onnxruntime >= 1.2x rejects ONNX "external data" (.data) whose real path is outside
# the model's folder. The default HF cache stores files as symlinks into blobs/, so
# VieNeu's backbone (.onnx + .data) fails to load. Keep a project-local cache that
# holds real files. Must be set before huggingface_hub is imported.
HF_CACHE = ROOT / "models" / "hf-cache"
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS", "1")
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
os.environ.setdefault("HF_HUB_CACHE", str(HF_CACHE))

HF_REPOS = {
    "vieneu": ["pnnbao-ump/VieNeu-TTS-v3-Turbo", "OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano-ONNX"],
    "zerotts": ["zeroweight-ai/ZeroTTS", "OpenMOSS-Team/MOSS-Audio-Tokenizer-Nano-ONNX"],
}


def _default_hf_cache() -> Path:
    if os.environ.get("HF_HOME"):
        return Path(os.environ["HF_HOME"]) / "hub"
    return Path.home() / ".cache" / "huggingface" / "hub"


def _seed_cache(provider: str) -> None:
    """Reuse models already downloaded to the default (symlinked) HF cache.

    Copies refs/ + snapshots/ with symlinks resolved into the project cache, so a
    previous download is not repeated. Fully downloaded repos only; anything missing
    is downloaded normally by the engine.
    """
    src_root = _default_hf_cache()
    if Path(os.environ["HF_HUB_CACHE"]).resolve() == src_root.resolve():
        return
    for repo in HF_REPOS[provider]:
        name = "models--" + repo.replace("/", "--")
        src, dst = src_root / name, Path(os.environ["HF_HUB_CACHE"]) / name
        if dst.exists() or not (src / "snapshots").is_dir():
            continue
        print(f"♻️  Reusing cached {repo} → {dst}")
        dst.mkdir(parents=True)
        try:
            for part in ("refs", "snapshots"):
                if (src / part).is_dir():
                    shutil.copytree(src / part, dst / part, symlinks=False)
        except (OSError, shutil.Error) as exc:  # e.g. a dangling symlink from an interrupted download
            shutil.rmtree(dst, ignore_errors=True)
            print(f"   (skip reuse: {exc}; will download instead)")


def _load_engine(provider: str):
    _seed_cache(provider)
    try:
        if provider == "vieneu":
            from vieneu import Vieneu

            return Vieneu()
        from zerotts import ZeroTTS

        return ZeroTTS.from_pretrained("zeroweight-ai/ZeroTTS")
    except ImportError:
        sys.exit(f"'{provider}' is not installed in this run. Use: uv run --with {provider} --with soundfile python {__file__} --provider {provider}")


def _voices(provider: str, engine) -> list[tuple[str, str]]:
    """[(voice_id, label)] — voice_id is what synthesis accepts (and what --voice takes)."""
    if provider == "vieneu":
        return [(voice_id, label) for label, voice_id in engine.list_preset_voices()]
    return [(str(v), str(v)) for v in engine.list_voices()]


def _synthesize(provider: str, engine, text: str, voice: str, out: Path) -> tuple[float, float]:
    """Return (elapsed_s, audio_s)."""
    import soundfile as sf

    start = time.perf_counter()
    if provider == "vieneu":
        audio = engine.infer(text, voice=voice)
        engine.save(audio, str(out))
    else:
        audio = engine.synthesize(text, voice=voice)
        engine.save_audio(audio, str(out))
    elapsed = time.perf_counter() - start
    info = sf.info(str(out))
    return elapsed, info.frames / info.samplerate


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--provider", required=True, choices=["vieneu", "zerotts"])
    parser.add_argument("--text-file", type=Path, default=DEFAULT_TEXT)
    parser.add_argument("--voice", help="voice name; default: engine's default/first preset")
    parser.add_argument("--list-voices", action="store_true")
    args = parser.parse_args(argv)

    engine = _load_engine(args.provider)
    voices = _voices(args.provider, engine)
    if args.list_voices:
        OUT_DIR.mkdir(parents=True, exist_ok=True)
        (OUT_DIR / f"voices-{args.provider}.json").write_text(json.dumps(
            {"provider": args.provider, "listed": time.time(), "voices": [{"id": v, "label": lb} for v, lb in voices]},
            ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print("--voice <id>    mô tả")
        for voice_id, label in voices:
            print(f"{voice_id:<14} {label}" if voice_id != label else voice_id)
        return 0

    voice = args.voice or DEFAULT_VOICE[args.provider] or voices[0][0]
    text = args.text_file.read_text(encoding="utf-8").strip()
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    safe_voice = "".join(c if c.isalnum() else "_" for c in voice)
    out = OUT_DIR / f"{args.provider}-{safe_voice}.wav"

    elapsed, audio_s = _synthesize(args.provider, engine, text, voice, out)
    result = {
        "provider": args.provider,
        "voice": voice,
        "file": str(out),
        "chars": len(text),
        "elapsed_s": round(elapsed, 2),
        "audio_s": round(audio_s, 2),
        "rtf": round(elapsed / audio_s, 3) if audio_s else None,
    }
    results_file = OUT_DIR / "result.json"
    results = json.loads(results_file.read_text(encoding="utf-8")) if results_file.is_file() else []
    results = [r for r in results if r["file"] != result["file"]] + [result]
    results_file.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"\n✅ Saved {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
