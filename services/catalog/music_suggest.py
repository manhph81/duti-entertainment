"""Suggest which part of a music file to use as the background of a job (no numpy).

  uv run python -m services.catalog.music_suggest 0003            # every track in the library
  uv run python -m services.catalog.music_suggest 0003 --src ~/Downloads/lofi.mp3

Library = one common folder for all jobs: library/music/ (config music.library_dir).
  uv run python -m services.catalog.music_suggest 0003 --pick 1   # machine output: path<TAB>from<TAB>length

The suggested cut is the window of the needed length whose loudness is high and
steady (score = mean dB − 0.5·std dB), skipping a quiet first 3 s so the hook has music.
"""

from __future__ import annotations

import argparse
import array
import math
import os
import shutil
import subprocess
from pathlib import Path

import yaml

from libs.platform import PROJECT_ROOT
from libs.platform.env import ffprobe, job_path
from libs.common.timecode import fmt                       # shared kernel (ADR-0018)
from libs.contracts.job_media import video_length          # read side (ADR-0018)
# Where the library is + its tracks: read side in libs (ADR-0018), re-exported here.
from libs.contracts.music_library import AUDIO_EXT, DEFAULT_LIBRARY, display_name, library, library_dir  # noqa: F401
# The result type crosses the catalog RPC (ADR-0024): moved to the contract word for word, re-exported here.
from libs.contracts.music_library import Suggestion  # noqa: F401

RATE = 2000            # Hz, mono — enough for a loudness curve
MARGIN_S = 4.0         # extra music after the voice ends (tail + fade-out)
TIE_DB = 0.25          # windows this close in score are equally good → earliest wins


def needed_length(job_id: str) -> float:
    return math.ceil(video_length(job_path(job_id)) + MARGIN_S)


def loudness_curve(src: Path) -> list[float]:
    """dB per second of the whole file."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("ffmpeg not found")
    raw = subprocess.run([ffmpeg, "-v", "error", "-i", str(src), "-ac", "1", "-ar", str(RATE), "-f", "s16le", "-"],
                         check=True, capture_output=True).stdout
    pcm = array.array("h")
    pcm.frombytes(raw[: len(raw) // 2 * 2])
    db = []
    for i in range(0, len(pcm) - RATE + 1, RATE):
        chunk = pcm[i:i + RATE]
        rms = math.sqrt(sum(x * x for x in chunk) / RATE) or 1.0
        db.append(20 * math.log10(rms / 32768))
    return db


def best_window(db: list[float], length: int) -> tuple[int, str]:
    """Start second of the loud, steady window; reason text in Vietnamese."""
    if len(db) <= length:
        return 0, "bài ngắn hơn video → dùng từ đầu, tự lặp lại cho đủ"
    scores = []
    for t in range(0, len(db) - length + 1):
        w = db[t:t + length]
        mean = sum(w) / length
        std = math.sqrt(sum((x - mean) ** 2 for x in w) / length)
        score = mean - 0.5 * std
        if sum(w[:3]) / 3 < mean - 6:                  # quiet start → hook would have no music
            score -= 3
        scores.append(score)
    # Windows within TIE_DB of the best sound the same: take the EARLIEST (keeps the song's build-up).
    # Strict ">" let float noise pick a later window (0:34 instead of 0:21 on a flat tone with ffmpeg 6.1).
    top = max(scores)
    best = next(t for t, sc in enumerate(scores) if sc >= top - TIE_DB)
    return best, ("đoạn đều và sôi động nhất" if best > 0 else "từ đầu bài đã đều và sôi động")


def suggest(job_id: str, src: Path) -> Suggestion:
    length = needed_length(job_id)
    total = ffprobe(src).get("duration", 0.0)
    start, reason = best_window(loudness_curve(src), int(length))
    return Suggestion(src, total, float(start), float(min(length, max(0.0, total - start))), reason)


def preview(src: Path, start: float, out: Path, seconds: float = 20.0) -> float:
    """Short m4a for a LINE audio message; returns its duration."""
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([shutil.which("ffmpeg") or "ffmpeg", "-y", "-v", "error", "-ss", f"{start:.2f}", "-t", f"{seconds:.2f}",
                    "-i", str(src), "-vn", "-ac", "2", "-c:a", "aac", "-b:a", "128k",
                    "-af", f"afade=t=in:d=0.3,afade=t=out:st={max(0.0, seconds - 1.5):.2f}:d=1.5", str(out)], check=True)
    return ffprobe(out).get("duration", seconds)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Gợi ý đoạn nhạc nền cho job")
    ap.add_argument("job_id")
    ap.add_argument("--src", type=Path)
    ap.add_argument("--pick", type=int, help="in 'đường dẫn<TAB>từ giây<TAB>dài' của bài số N (cho assets.sh)")
    args = ap.parse_args(argv)
    tracks = [args.src.expanduser().resolve()] if args.src else library()
    if not tracks:
        print(f"Chưa có bài nào. Chép file nhạc vào {library_dir()}/")
        return 1
    if args.pick:
        if not 1 <= args.pick <= len(tracks):
            return 1
        s = suggest(args.job_id, tracks[args.pick - 1])
        print(f"{s.src}\t{int(s.from_s)}\t{int(s.length_s)}")
        return 0
    print(f"Thư viện: {library_dir()} · video cần ~{needed_length(args.job_id):.0f}s nhạc")
    for n, p in enumerate(tracks, 1):
        s = suggest(args.job_id, p)
        print(f"{n}. {display_name(p)} · dài {fmt(s.total_s)[:-2]} · gợi ý {s.label()} — {s.reason}")
        print(f"   ./scripts/music_cut.sh {args.job_id} --src \"{p}\" --from {int(s.from_s)} --length {int(s.length_s)}")
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("music_suggest", main))
