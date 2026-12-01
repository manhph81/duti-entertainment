"""English voice spike (ADR-0049 §6): Kokoro-82M on this machine — speed, words/s, RAM, a few voices.

Runs in a throwaway env so Kokoro never touches the project environment (scripts/tts_en.sh builds the command):

  uv run --with "kokoro>=0.9.4" --with soundfile --with psutil --with "en_core_web_sm @ <wheel>" \
      python scripts/tts_en.py --install
  ... python scripts/tts_en.py --voices af_heart,am_michael,bf_emma [--text-file f.txt]

Output: projects/_tts_en/kokoro-<voice>.wav + result.json. The first run downloads the model (~330 MB, Hugging Face
hexgrad/Kokoro-82M) — a long step the user runs (AGENTS.md rule 3).
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import re
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_TEXT = ROOT / "context" / "tts_sample_en.txt"
# Same place as libs.platform.platform.data_dir() — not imported: this script runs in a throwaway env.
OUT_DIR = Path(os.environ.get("STUDIO_DATA_DIR", "").strip() or ROOT / "projects").expanduser() / "_tts_en"
REPO = "hexgrad/Kokoro-82M"
SAMPLE_RATE = 24000
DEFAULT_VOICES = ("af_heart", "am_michael", "bf_emma")   # US woman · US man · UK woman


def words(text: str) -> int:
    return len(re.findall(r"[A-Za-z0-9']+", text))


class PeakRss:
    """Peak resident memory of this process, sampled (psutil works the same on macOS and Linux)."""

    def __init__(self) -> None:
        import psutil
        self._p = psutil.Process()
        self.peak = self._p.memory_info().rss
        self._stop = threading.Event()
        self._t = threading.Thread(target=self._run, daemon=True)
        self._t.start()

    def _run(self) -> None:
        while not self._stop.wait(0.2):
            self.peak = max(self.peak, self._p.memory_info().rss)

    def mb(self) -> int:
        self.peak = max(self.peak, self._p.memory_info().rss)
        return round(self.peak / 1024 / 1024)

    def stop(self) -> None:
        self._stop.set()


def pipeline(lang: str):
    from kokoro import KPipeline
    return KPipeline(lang_code=lang, repo_id=REPO)


def synth(pipe, text: str, voice: str):
    import numpy as np
    parts = []
    for _gs, _ps, audio in pipe(text, voice=voice, speed=1):
        if audio is None:
            continue
        parts.append(audio.detach().cpu().numpy() if hasattr(audio, "detach") else np.asarray(audio))
    return np.concatenate(parts) if parts else np.zeros(0, dtype="float32")


def try_voice(voice: str, text: str) -> int:
    """Kho giọng → Đọc thử: one voice into projects/_tts_ab/kokoro-<voice>.wav + an entry of _tts_ab/result.json in the
    shape of scripts/tts_ab.py (provider, voice, file, chars, elapsed_s, audio_s, rtf) — the web UI lists it with the
    VieNeu / ZeroTTS tries."""
    import soundfile as sf

    out_dir = OUT_DIR.parent / "_tts_ab"
    out_dir.mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()
    audio = synth(pipeline(voice[0]), text, voice)
    elapsed = time.perf_counter() - t0
    audio_s = len(audio) / SAMPLE_RATE
    out = out_dir / f"kokoro-{voice}.wav"
    sf.write(out, audio, SAMPLE_RATE)
    result = {"provider": "kokoro", "voice": voice, "file": str(out), "chars": len(text), "elapsed_s": round(elapsed, 2),
              "audio_s": round(audio_s, 2), "rtf": round(elapsed / audio_s, 3) if audio_s else None}
    f = out_dir / "result.json"
    results = json.loads(f.read_text(encoding="utf-8")) if f.is_file() else []
    results = [r for r in results if r.get("file") != result["file"]] + [result]
    f.write_text(json.dumps(results, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, ensure_ascii=False, indent=2))
    print(f"\n✅ Saved {out}")
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--install", action="store_true", help="download the model + one voice per accent, read one line")
    ap.add_argument("--try", dest="try_", action="store_true", help="read one voice for Kho giọng (projects/_tts_ab/)")
    ap.add_argument("--voices", default=",".join(DEFAULT_VOICES))
    ap.add_argument("--text-file", type=Path, default=DEFAULT_TEXT)
    a = ap.parse_args()
    if a.try_:
        return try_voice(a.voices.split(",")[0].strip(), a.text_file.read_text(encoding="utf-8").strip())

    import soundfile as sf
    import torch

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    rss = PeakRss()
    text = "The cake slid off my scooter one minute before the wedding." if a.install else \
        a.text_file.read_text(encoding="utf-8").strip()
    voices = list(DEFAULT_VOICES[::2]) if a.install else [v.strip() for v in a.voices.split(",") if v.strip()]
    device = "cuda" if torch.cuda.is_available() else ("mps" if getattr(torch.backends, "mps", None)
                                                       and torch.backends.mps.is_available() else "cpu")
    result = {"engine": "kokoro", "repo": REPO, "device": device, "machine": platform.platform(),
              "words": words(text), "runs": []}
    pipes: dict[str, object] = {}
    for voice in voices:
        lang = voice[0]                                          # a… = American English, b… = British English
        t0 = time.perf_counter()
        if lang not in pipes:
            pipes[lang] = pipeline(lang)
        load_s = time.perf_counter() - t0
        t1 = time.perf_counter()
        audio = synth(pipes[lang], text, voice)
        synth_s = time.perf_counter() - t1
        audio_s = len(audio) / SAMPLE_RATE
        out = OUT_DIR / f"kokoro-{voice}.wav"
        sf.write(out, audio, SAMPLE_RATE)
        run = {"voice": voice, "file": str(out), "load_s": round(load_s, 2), "synth_s": round(synth_s, 2),
               "audio_s": round(audio_s, 2), "rtf": round(synth_s / audio_s, 3) if audio_s else None,
               "words_per_s": round(words(text) / audio_s, 2) if audio_s else None}
        result["runs"].append(run)
        print(f"  ✔ {voice}: {audio_s:.1f}s audio in {synth_s:.1f}s (RTF {run['rtf']}), {run['words_per_s']} words/s")
    result["peak_rss_mb"] = rss.mb()
    rss.stop()
    (OUT_DIR / "result.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"  ✔ RAM peak {result['peak_rss_mb']} MB · {OUT_DIR / 'result.json'}")
    if a.install:
        print("  ✔ Kokoro sẵn sàng")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
