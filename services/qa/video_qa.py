"""Deeper QA of a rendered video: black frames, frozen picture, lost sound, upload format, a 3×3 sheet.

  uv run python -m services.qa.video_qa 0002            # print the checks for projects/0002/final.mp4
  uv run python -m services.qa.video_qa 0002 --json

compose.qa() adds these checks to render_report.json. One ffmpeg pass (blackdetect + freezedetect +
silencedetect, ~7 s for a 60 s video on M1) — every problem is reported with its time AND its scene
(edit_decisions.json), so the fix is "redo picture s03", not "something at 0:12".

Levels:
  block  khung đen ≥ BLACK_MIN_S · mất tiếng ≥ SILENCE_MIN_S (outside the last TAIL_S) · wrong upload format
  warn   picture frozen ≥ FREEZE_WARN_S on a picture scene (text cards are still on purpose) — pass stays True,
         the check carries "warn": true (preflight / UI treat it as a note, posting is not blocked)
"""

from __future__ import annotations

import argparse
import json
import re
import shutil
import struct
import subprocess
from pathlib import Path

from libs.platform.env import job_path, load_json

BLACK_MIN_S = 0.5          # a black flash shorter than this is a cut, not a hole
BLACK_PIX_TH = 0.02        # ≈ true black only: 0.10 flagged deep-night pictures (teal #0a1418 + a small light) as black
FREEZE_WARN_S = 3.0        # a still picture this long on a Short loses viewers
FREEZE_NOISE = "-50dB"
SILENCE_MIN_S = 1.5        # voice gaps are 0.25 s and music runs under them → 1.5 s quiet = lost sound
SILENCE_DB = "-45dB"
TAIL_S = 1.5               # the music fades out at the very end: quiet there is fine
SHEET_TILES = (3, 3)

_PAIR = {"black": (r"black_start:\s*([\d.]+)", r"black_end:\s*([\d.]+)"),
         "freeze": (r"freeze_start:\s*([\d.]+)", r"freeze_end:\s*([\d.]+)"),
         "silence": (r"silence_start:\s*(-?[\d.]+)", r"silence_end:\s*([\d.]+)")}


def ff() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise SystemExit("ffmpeg not found")
    return exe


def parse_intervals(log: str, duration: float) -> dict[str, list[tuple[float, float]]]:
    """ffmpeg detect log → {kind: [(start, end)]}; an interval still open at the end closes at `duration`."""
    out: dict[str, list[tuple[float, float]]] = {}
    for kind, (s_re, e_re) in _PAIR.items():
        if kind == "black":                                 # blackdetect prints start and end on one line
            out[kind] = [(float(a), float(b)) for a, b in re.findall(s_re + r".*?" + e_re, log)]
            continue
        starts = [max(0.0, float(x)) for x in re.findall(s_re, log)]
        ends = [float(x) for x in re.findall(e_re, log)]
        ends += [duration] * (len(starts) - len(ends))
        out[kind] = list(zip(starts, ends))
    return out


def detect(video: Path, duration: float) -> dict[str, list[tuple[float, float]]]:
    vf = f"blackdetect=d={BLACK_MIN_S}:pix_th={BLACK_PIX_TH},freezedetect=n={FREEZE_NOISE}:d={FREEZE_WARN_S}"
    r = subprocess.run([ff(), "-hide_banner", "-nostats", "-i", str(video), "-vf", vf,
                        "-af", f"silencedetect=n={SILENCE_DB}:d={SILENCE_MIN_S}", "-f", "null", "-"],
                       capture_output=True, text=True)
    return parse_intervals(r.stderr, duration)


def scene_at(clips: list[dict], t: float) -> dict | None:
    return next((c for c in clips if c["start_s"] <= t < c["end_s"]), clips[-1] if clips and t >= clips[-1]["start_s"] else None)


def _where(clips: list[dict], a: float, b: float) -> str:
    sc = scene_at(clips, (a + b) / 2)
    return f"{a:.1f}–{b:.1f}s" + (f" ({sc['scene_id']})" if sc else "")


def mp4_top_boxes(path: Path, limit: int = 12) -> list[str]:
    """Top-level MP4 boxes in file order (moov before mdat = faststart: plays while uploading / streaming)."""
    boxes, off, size = [], 0, path.stat().st_size
    with open(path, "rb") as f:
        while off < size and len(boxes) < limit:
            f.seek(off)
            head = f.read(16)
            if len(head) < 8:
                break
            n, kind = struct.unpack(">I4s", head[:8])
            if n == 1 and len(head) == 16:
                n = struct.unpack(">Q", head[8:16])[0]
            boxes.append(kind.decode("latin-1"))
            if n < 8:
                break
            off += n
    return boxes


def stream_format(video: Path) -> dict:
    exe = shutil.which("ffprobe") or "ffprobe"
    r = subprocess.run([exe, "-v", "error", "-show_entries", "stream=codec_type,codec_name,pix_fmt", "-of", "json", str(video)],
                       capture_output=True, text=True, check=True)
    fmt: dict = {}
    for s in json.loads(r.stdout).get("streams", []):
        if s.get("codec_type") in ("video", "audio"):
            fmt.setdefault(s["codec_type"], s.get("codec_name"))
            if s.get("codec_type") == "video":
                fmt["pix_fmt"] = s.get("pix_fmt")
    return fmt


def contact_sheet(video: Path, duration: float, out: Path, tiles: tuple[int, int] = SHEET_TILES) -> Path:
    """Evenly spaced frames in one image (qa/sheet.jpg) — to look at the whole video at once."""
    n = tiles[0] * tiles[1]
    out.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run([ff(), "-y", "-v", "error", "-i", str(video),
                    "-vf", f"fps={n}/{max(duration, 1):.3f},scale=360:-2,tile={tiles[0]}x{tiles[1]}:padding=6:color=white",
                    "-frames:v", "1", "-q:v", "4", str(out)], check=True)
    return out


def checks(video: Path, duration: float, clips: list[dict]) -> list[dict]:
    """The deeper checks (same shape as render_report checks; warn-only ones keep pass=True)."""
    found = detect(video, duration)
    cards = {c["scene_id"] for c in clips if c.get("visual_type") == "text_card"}
    black = [(a, b) for a, b in found["black"] if b - a >= BLACK_MIN_S]
    silent = [(a, min(b, duration - TAIL_S)) for a, b in found["silence"] if a < duration - TAIL_S]
    silent = [(a, b) for a, b in silent if b - a >= SILENCE_MIN_S]
    frozen = [(a, b) for a, b in found["freeze"]
              if b - a >= FREEZE_WARN_S and (scene_at(clips, (a + b) / 2) or {}).get("scene_id") not in cards]
    fmt = stream_format(video)
    boxes = mp4_top_boxes(video)
    faststart = "moov" in boxes and "mdat" in boxes and boxes.index("moov") < boxes.index("mdat")
    fmt_ok = fmt.get("video") == "h264" and fmt.get("pix_fmt") == "yuv420p" and fmt.get("audio") == "aac" and faststart
    out = [
        {"name": f"Không có khung đen ≥ {BLACK_MIN_S:g}s", "pass": not black,
         "value": "không có" if not black else "; ".join(_where(clips, a, b) for a, b in black[:5])},
        {"name": f"Không mất tiếng ≥ {SILENCE_MIN_S:g}s", "pass": not silent,
         "value": "không có" if not silent else "; ".join(_where(clips, a, b) for a, b in silent[:5])},
        {"name": f"Hình không đứng yên > {FREEZE_WARN_S:g}s", "pass": True, "warn": bool(frozen),
         "value": "không có" if not frozen else "⚠ " + "; ".join(_where(clips, a, b) for a, b in frozen[:5])
                  + " — người xem dễ lướt qua, cân nhắc thêm chuyển động / chia cảnh"},
        {"name": "Định dạng đăng TikTok · Reels · Shorts", "pass": fmt_ok,
         "value": f"{fmt.get('video')} {fmt.get('pix_fmt')} · {fmt.get('audio')} · {'faststart' if faststart else 'KHÔNG faststart'}"},
    ]
    return out


def main(argv: list[str] | None = None) -> int:
    from libs.platform.env import ffprobe
    ap = argparse.ArgumentParser(description="Soát kỹ video đã render: khung đen, hình đứng yên, mất tiếng, định dạng")
    ap.add_argument("job_id")
    ap.add_argument("--file", default="final.mp4")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args(argv)
    job = job_path(args.job_id)
    video = job / args.file
    if not video.is_file():
        raise SystemExit(f"Không thấy {video}")
    dur = float(ffprobe(video).get("duration") or 0)
    edit_f = job / "edit_decisions.json"
    clips = load_json(edit_f)["clips"] if edit_f.is_file() else []
    res = checks(video, dur, clips)
    sheet = contact_sheet(video, dur, job / "qa" / "sheet.jpg")
    if args.json:
        print(json.dumps({"checks": res, "sheet": str(sheet.relative_to(job))}, ensure_ascii=False, indent=1))
    else:
        for c in res:
            mark = "⚠" if c.get("warn") else ("✔" if c["pass"] else "✘")
            print(f"  {mark} {c['name']}: {c['value']}")
        print(f"  🖼 {sheet}")
    return 0 if all(c["pass"] for c in res) else 2


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("video_qa", main, own_json=True))
