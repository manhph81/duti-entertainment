"""Cut a music file you added yourself to the length the video needs.

  python -m services.media.music_cut 0001 --from 0:30 [--length 1:02] [--src path] [--fade-in 0.5] [--fade-out 2]
                                         [--no-loop] [--crossfade 2]

Times accept seconds (`90`, `12.5`), `m:ss` (`1:30`), `h:mm:ss`, or `1m30s` / `45s` / `2m`.
--length defaults to the video length (edit_decisions.json, else script.json + 1s).
Cut shorter than the video (a 58 s track, a 75 s video) → the cut is repeated, each seam a --crossfade, until it covers
the video + LOOP_TAIL_S (fade-out). --no-loop: keep it short (the end of the video has no music).

The original is kept as assets/music/music_source.<ext> (never overwritten);
the cut result is assets/music/music.wav (48 kHz stereo), which edit/compose use.
"""

from __future__ import annotations

import argparse
import math
import re
import shutil
import subprocess
from pathlib import Path

from libs.platform import result
from libs.platform.env import ffprobe, job_path, load_json, save_json

from libs.contracts.music_library import AUDIO_EXT  # noqa: E402,F401  (shared with catalog / beat / orchestrator, ADR-0018)
LOOP_TAIL_S = 3.0          # looped music runs this long past the video (fade-out, like music_suggest.MARGIN_S)
LOOP_MIN_S = 8.0           # a shorter cut is not looped (a 3 s jingle repeated 20× is not background music)


from libs.common.timecode import fmt, parse_time  # noqa: E402,F401  (shared kernel, ADR-0018)
from libs.contracts.job_media import video_length  # noqa: E402,F401  (read side, ADR-0018)


def find_source(music_dir: Path) -> Path | None:
    """Prefer a kept original; else a user file that is not our own cut output."""
    for p in sorted(music_dir.glob("music_source.*")):
        if p.suffix.lower() in AUDIO_EXT:
            return p
    for p in sorted(music_dir.iterdir()) if music_dir.is_dir() else []:
        if p.suffix.lower() in AUDIO_EXT and p.name != "music.wav":
            return p
    return None


def keep_original(src: Path, music_dir: Path) -> Path:
    """Copy src to music_source.<ext> once, so cutting never destroys the original."""
    if src.parent == music_dir and src.stem == "music_source":
        return src
    dst = music_dir / f"music_source{src.suffix.lower()}"
    for old in music_dir.glob("music_source.*"):        # new track replaces the old original (any extension)
        old.unlink()
    shutil.copy2(src, dst)
    if src.parent == music_dir and src.name.startswith("music."):
        src.unlink()                    # old 'music.mp3' would shadow music.wav in the manifest
    return dst


def loop_plan(length: float, target: float, crossfade: float) -> tuple[int, float]:
    """How many copies of a `length` s cut cover `target` s when each seam overlaps `crossfade` s → (copies, crossfade).
    1 copy = no loop. The crossfade is kept under a third of the cut (a 10 s cut does not fade for 5 s)."""
    if length + 0.05 >= target or length < LOOP_MIN_S:
        return 1, 0.0
    d = max(0.0, min(crossfade, length / 3))
    return 1 + math.ceil((target - length) / (length - d)), d


def cut(src: Path, start: float, length: float, out: Path, fade_in: float, fade_out: float,
        target: float | None = None, crossfade: float = 2.0) -> int:
    """Cut [start, start+length] of src → out (48 kHz stereo, fades). target > length: the cut repeated with crossfades
    up to target s. → number of copies (1 = not looped)."""
    ffmpeg = shutil.which("ffmpeg")
    if not ffmpeg:
        raise SystemExit("ffmpeg not found")
    copies, d = loop_plan(length, target or length, crossfade)
    total = target if copies > 1 else length
    fades = []
    if fade_in > 0:
        fades.append(f"afade=t=in:st=0:d={fade_in}")
    if fade_out > 0:
        fades.append(f"afade=t=out:st={max(0.0, total - fade_out):.3f}:d={fade_out}")
    one = ["-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(src)]
    cmd = [ffmpeg, "-y", "-v", "error", *one * copies, "-vn"]
    if copies == 1:
        if fades:
            cmd += ["-af", ",".join(fades)]
    else:                                       # the cut as N inputs (asplit copies share timestamps: acrossfade eats
        graph = [f"[{i}:a]aformat=sample_rates=48000:channel_layouts=stereo[c{i}]" for i in range(copies)]   # them) →
        prev = "c0"                                                                  # crossfade one by one → trim → fades
        for i in range(1, copies):
            graph.append(f"[{prev}][c{i}]acrossfade=d={d:.3f}:c1=tri:c2=tri[x{i}]")
            prev = f"x{i}"
        graph.append(f"[{prev}]atrim=0:{total:.3f}" + "".join("," + f for f in fades) + "[out]")
        cmd += ["-filter_complex", ";".join(graph), "-map", "[out]"]
    subprocess.run(cmd + ["-ac", "2", "-ar", "48000", str(out)], check=True)
    return copies


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Cắt nhạc nền theo điểm bắt đầu và độ dài")
    ap.add_argument("job_id")
    ap.add_argument("--from", dest="start", default="0", help="bắt đầu từ (vd 0:30, 45s)")
    ap.add_argument("--length", help="độ dài (vd 1:02); mặc định = độ dài video")
    ap.add_argument("--src", type=Path, help="file nhạc gốc; mặc định tự tìm trong assets/music/")
    ap.add_argument("--fade-in", type=float, default=0.5)
    ap.add_argument("--fade-out", type=float, default=2.0)
    ap.add_argument("--no-loop", dest="loop", action="store_false", help="bài ngắn hơn video: KHÔNG lặp lại (cuối video không có nhạc)")
    ap.add_argument("--crossfade", type=float, default=2.0, help="khi lặp: số giây nối mờ ở mỗi chỗ nối (mặc định 2)")
    args = ap.parse_args(argv)

    job = job_path(args.job_id)
    music_dir = job / "assets" / "music"
    music_dir.mkdir(parents=True, exist_ok=True)
    src = args.src.expanduser().resolve() if args.src else find_source(music_dir)
    if not src or not src.is_file():
        raise SystemExit(f"Không thấy file nhạc. Thả file vào {music_dir}/ hoặc dùng --src đường/dẫn/file.mp3")
    src = keep_original(src, music_dir)

    total = ffprobe(src).get("duration", 0.0)
    try:
        start = parse_time(args.start)
        length = parse_time(args.length) if args.length else video_length(job)
    except ValueError as exc:
        raise SystemExit(str(exc))
    if start >= total:
        raise SystemExit(f"--from {fmt(start)} vượt quá độ dài bài nhạc ({fmt(total)})")
    if start + length > total:
        print(f"⚠ Bài chỉ dài {fmt(total)}: từ {fmt(start)} chỉ còn {fmt(total - start)} (< {fmt(length)} cần)")
        length = total - start

    out = music_dir / "music.wav"
    need = video_length(job)
    target = need + LOOP_TAIL_S if args.loop and length + 0.05 < need else None
    copies = cut(src, start, length, out, args.fade_in, args.fade_out, target=target, crossfade=args.crossfade)
    got = ffprobe(out).get("duration", 0.0)
    save_json(music_dir / "music.json", {"tool": "music_cut (nhạc người dùng)", "source": src.name,
                                         "from_s": round(start, 2), "length_s": round(got, 2),
                                         "cut_s": round(length, 2), "loops": copies,
                                         "crossfade_s": round(loop_plan(length, target, args.crossfade)[1], 2) if copies > 1 else 0,
                                         "fade_in_s": args.fade_in, "fade_out_s": args.fade_out})
    if copies > 1:
        print(f"✅ Đã cắt {src.name}: {fmt(start)} → {fmt(start + length)} ({length:.1f}s), lặp {copies} lần "
              f"(nối mờ {loop_plan(length, target, args.crossfade)[1]:.1f}s) → {got:.1f}s → {out.relative_to(job)}")
    else:
        print(f"✅ Đã cắt {src.name}: {fmt(start)} → {fmt(start + got)} ({got:.1f}s) → {out.relative_to(job)}")
    print(f"   Video cần {need:.1f}s · bài gốc dài {fmt(total)}")
    result.wrote(out)
    result.data(source=src.name, from_s=round(start, 2), length_s=round(got, 2), video_s=round(need, 2))
    if got + 0.05 < need:
        print("⚠ Nhạc ngắn hơn video — đoạn cuối video sẽ không có nhạc. Chọn --from sớm hơn hoặc bài dài hơn.")
        result.warn("Nhạc ngắn hơn video — đoạn cuối không có nhạc")
        return 2
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("music_cut", main, ok_rc=(0, 2)))
