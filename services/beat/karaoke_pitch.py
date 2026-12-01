"""Pitch + loudness of a voice, for the karaoke score (services/beat/karaoke_score.py) — runs in the separator venv (librosa
comes with audio-separator), so stdlib + numpy + librosa only, nothing of studio/.

  python services/beat/karaoke_pitch.py --in voice.wav --out track.json

  → {"hop_s": 0.02, "f0": [Hz or 0 per 20 ms frame], "rms": [loudness per frame]}

librosa.pyin (probabilistic YIN, 65–1000 Hz): ~8× faster than real time at 16 kHz — a 4-minute song ≈ 30 s.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

SR = 16000
HOP = 320                    # 20 ms
FRAME = 1024
FMIN, FMAX = 65.0, 1000.0


def track(path: Path) -> dict:
    import librosa
    import numpy as np
    y, _ = librosa.load(str(path), sr=SR, mono=True)
    if len(y) < FRAME:
        return {"hop_s": HOP / SR, "f0": [], "rms": []}
    f0, voiced, _ = librosa.pyin(y, fmin=FMIN, fmax=FMAX, sr=SR, frame_length=FRAME, hop_length=HOP)
    rms = librosa.feature.rms(y=y, frame_length=FRAME, hop_length=HOP)[0]
    n = min(len(f0), len(rms))
    f0 = np.where(voiced[:n] & np.isfinite(f0[:n]), f0[:n], 0.0)
    return {"hop_s": HOP / SR, "f0": [round(float(x), 1) for x in f0], "rms": [round(float(x), 5) for x in rms[:n]]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    a = ap.parse_args(argv)
    t = track(a.src)
    tmp = a.out.with_name(a.out.name + ".tmp")
    tmp.write_text(json.dumps(t), encoding="utf-8")
    tmp.replace(a.out)
    print(json.dumps({"ok": True, "frames": len(t["f0"])}), flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
