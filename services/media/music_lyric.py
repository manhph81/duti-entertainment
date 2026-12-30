"""Lồng nhạc + chạy lyric (`music-lyric`, ADR-0065): source, align, render.

  uv run python -m services.media.music_lyric source <job>
  uv run python -m services.media.music_lyric align <job>
  uv run python -m services.media.music_lyric render <job>
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path

from libs.common import ports
from libs.contracts import beats, music_lyric as contract
from libs.contracts import music_library
from libs.platform import PROJECT_ROOT, artifacts
from libs.platform.env import ffprobe, load_json, save_json
from libs.platform.platform import has_ffmpeg_filter
from services.media import dub_render, lyric_styles

SRC = Path("assets") / "source"
BUILD = Path("build") / "lyric"
BEAT_SH = PROJECT_ROOT / "scripts" / "beat.sh"
LRC_LINE_RE = re.compile(r"^\s*\[(\d{1,3}):(\d{2})(?:[.:](\d{1,3}))?\]\s*(.*)$")


class MusicLyricRunError(ValueError):
    """Missing input / bad state — shown to the person as it is."""


def _ff() -> str:
    from services.media.compose import ff
    return ff()


def _brief(job: str) -> dict:
    brief = artifacts.store().read_json(job, "brief.json", default=None)
    if not contract.is_music_lyric(brief):
        raise MusicLyricRunError(f"Job {job} không phải job lồng nhạc + lyric (brief.pipeline = {contract.PIPELINE})")
    return brief


def _job_dir(job: str) -> Path:
    return artifacts.store().local_path(job)


def _probe_dur(path: Path) -> float:
    info = ffprobe(path)
    return float(info.get("duration") or 0.0)


def _picture_s(path: Path) -> float:
    """Length of the video STREAM: the file's own length is the song's even when the picture stopped earlier."""
    out = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries", "stream=duration", "-of", "csv=p=0", str(path)],
                         capture_output=True, text=True).stdout.strip().strip(",")
    try:
        return float(out)
    except ValueError:
        return 0.0


def _run(argv: list[str]) -> None:
    p = subprocess.run(argv, check=False, capture_output=True, text=True)
    if p.returncode != 0:
        raise MusicLyricRunError(f"Lệnh lỗi ({p.returncode}): {' '.join(argv[:4])} — {p.stderr[-400:]}")


# ---------------------------------------------------------------- source
def source(job: str) -> dict:
    brief = _brief(job)
    ml = brief["music_lyric"]
    jdir = _job_dir(job)
    src_dir = jdir / SRC
    src_dir.mkdir(parents=True, exist_ok=True)

    bg_kind = ml["bg_kind"]
    bg_type = "image" if bg_kind == "upload_image" else "video"
    bg_rel: str

    if bg_kind in ("youtube", "beat"):
        bid = ml.get("beat_id") or ports.beat().beat_add_link(ml.get("video_id") or ml["url"])["id"]
        folder = beats.folder(bid)
        vid = folder / "video.mp4"
        if not vid.is_file():
            p = subprocess.run([str(BEAT_SH), "fetch", bid, "--video"], check=False)
            if p.returncode != 0 or not vid.is_file():
                raise MusicLyricRunError(f"Không tải được video cho bài {bid}")
        dst = src_dir / "video.mp4"
        shutil.copyfile(vid, dst)
        bg_rel = str(SRC / "video.mp4")
    elif bg_kind == "upload_video":
        cand = src_dir / ml["bg_file"]
        if not cand.is_file():
            raise MusicLyricRunError(f"Không thấy file video nền {cand.name} trong assets/source/")
        bg_rel = str(SRC / cand.name)
    else:  # upload_image
        cand = src_dir / ml["bg_file"]
        if not cand.is_file():
            raise MusicLyricRunError(f"Không thấy file ảnh nền {cand.name} trong assets/source/")
        bg_rel = str(SRC / cand.name)

    audio_kind = ml["audio_kind"]
    if audio_kind == "video":
        vid_path = jdir / bg_rel
        aud_out = src_dir / "audio.wav"
        _run([_ff(), "-y", "-v", "error", "-i", str(vid_path), "-vn", "-ac", "2", "-ar", "48000", str(aud_out)])
        aud_rel = str(SRC / "audio.wav")
    elif audio_kind == "library":
        track_name = ml.get("music_track")
        if not track_name:
            tracks = music_library.list_tracks()
            if not tracks:
                raise MusicLyricRunError("Thư viện nhạc đang trống")
            track_name = tracks[0]["name"]
        lib_file = music_library.MUSIC_DIR / track_name
        if not lib_file.is_file():
            raise MusicLyricRunError(f"Không thấy bài nhạc {track_name} trong thư viện")
        dst = src_dir / f"audio{lib_file.suffix.lower()}"
        shutil.copyfile(lib_file, dst)
        aud_rel = str(SRC / dst.name)
    else:  # upload
        cand = src_dir / ml["audio_file"]
        if not cand.is_file():
            raise MusicLyricRunError(f"Không thấy file nhạc {cand.name} trong assets/source/")
        if cand.suffix.lower() in (".mp4", ".mov", ".webm"):
            aud_out = src_dir / "audio.wav"
            trim = []
            if ml.get("start_s"):
                trim += ["-ss", f"{float(ml['start_s']):.3f}"]
            if ml.get("end_s"):
                trim += ["-to", f"{float(ml['end_s']):.3f}"]
            _run([_ff(), "-y", "-v", "error", *trim, "-i", str(cand), "-vn", "-ac", "2", "-ar", "48000", str(aud_out)])
            aud_rel = str(SRC / "audio.wav")
        else:
            if ml.get("start_s") or ml.get("end_s"):
                aud_out = src_dir / "audio.wav"
                trim = (["-ss", f"{float(ml['start_s']):.3f}"] if ml.get("start_s") else []) + (
                    ["-to", f"{float(ml['end_s']):.3f}"] if ml.get("end_s") else []
                )
                _run([_ff(), "-y", "-v", "error", *trim, "-i", str(cand), "-vn", "-ac", "2", "-ar", "48000", str(aud_out)])
                aud_rel = str(SRC / "audio.wav")
            else:
                aud_rel = str(SRC / cand.name)

    dur = _probe_dur(jdir / aud_rel)
    if dur <= 1.0:
        raise MusicLyricRunError("File nhạc quá ngắn hoặc không đọc được thời lượng")

    out = {"bg_type": bg_type, "bg_file": bg_rel, "audio_file": aud_rel, "duration_s": round(dur, 3)}
    save_json(jdir / "source.json", out)
    return out


# ---------------------------------------------------------------- align
def _parse_lrc(text: str, total_dur: float) -> list[dict]:
    entries: list[tuple[float, str]] = []
    for raw in text.splitlines():
        m = LRC_LINE_RE.match(raw)
        if not m:
            continue
        mm, ss, frac, body = m.groups()
        t = int(mm) * 60 + int(ss) + int((frac or "0").ljust(3, "0")[:3]) / 1000.0
        if body.strip():
            entries.append((t, body.strip()))
    if not entries:
        return []
    lines = []
    for i, (t, body) in enumerate(entries):
        end = entries[i + 1][0] - 0.05 if i + 1 < len(entries) else min(total_dur, t + 4.0)
        end = max(t + 0.3, end)
        toks = body.split()
        step = (end - t) / max(1, len(toks))
        words = [{"w": w, "start": round(t + j * step, 3), "end": round(t + (j + 1) * step, 3)} for j, w in enumerate(toks)]
        lines.append({"start": round(t, 3), "end": round(end, 3), "text": body, "words": words})
    return lines


def _spread_plain(text: str, total_dur: float) -> list[dict]:
    raw_lines = [ln.strip() for ln in text.splitlines() if ln.strip()]
    if not raw_lines:
        return []
    span = max(1.0, total_dur - 2.0)
    step_ln = span / len(raw_lines)
    lines = []
    for i, body in enumerate(raw_lines):
        st = 1.0 + i * step_ln
        en = max(st + 0.4, st + step_ln - 0.1)
        toks = body.split()
        step_w = (en - st) / max(1, len(toks))
        words = [{"w": w, "start": round(st + j * step_w, 3), "end": round(st + (j + 1) * step_w, 3)} for j, w in enumerate(toks)]
        lines.append({"start": round(st, 3), "end": round(en, 3), "text": body, "words": words})
    return lines


def _group_sentences(heard: list[dict]) -> list[dict]:
    """Split Whisper words at sentence boundaries (punctuation or lowercase -> Capitalized word) before grouping."""
    if not heard:
        return []
    chunks: list[list[dict]] = [[heard[0]]]
    for prev, curr in zip(heard, heard[1:]):
        pw = str(prev.get("w") or "").strip()
        cw = str(curr.get("w") or "").strip()
        end_punct = pw.endswith((".", "!", "?", "…"))
        cap_start = bool(pw and cw and pw[0].islower() and cw[0].isupper() and not cw.isupper())
        if end_punct or cap_start:
            chunks.append([curr])
        else:
            chunks[-1].append(curr)
    out: list[dict] = []
    for ch in chunks:
        out.extend(ports.beat().lyrics_group(ch))
    return out


def align(job: str) -> dict:
    brief = _brief(job)
    jdir = _job_dir(job)
    src = load_json(jdir / "source.json")
    if not src:
        raise MusicLyricRunError("Chưa có source.json — chạy bước source trước")
    aud = jdir / src["audio_file"]
    dur = float(src.get("duration_s") or _probe_dur(aud))
    lyrics_path = jdir / contract.LYRICS_FILE
    raw_text = lyrics_path.read_text(encoding="utf-8") if lyrics_path.is_file() else ""

    lrc_lines = _parse_lrc(raw_text, dur)
    if lrc_lines:
        out = {"lines": lrc_lines, "source": "lrc"}
    else:
        heard: list[dict] = []
        whisper_err = ""
        try:
            from services.media import align as whisper_align
            if not whisper_align.ready() and os.environ.get("STUDIO_ALIGN") != "0":
                whisper_align.install()
            if whisper_align.ready():
                c = whisper_align.cfg()
                lang = "en" if brief.get("language") == "en" else c["language"]
                req = {
                    "model": c["model"], "device": c["device"], "compute_type": c["compute_type"],
                    "language": lang, "items": [{"id": "song", "file": str(aud), "prompt": raw_text[:400]}],
                }
                r = subprocess.run(
                    [str(whisper_align.PY), str(whisper_align.WORKER)],
                    input=json.dumps(req, ensure_ascii=False), capture_output=True, text=True, env=whisper_align._env(),
                )
                if r.returncode == 0 and r.stdout.strip():
                    heard = json.loads(r.stdout).get("song", [])
                else:
                    whisper_err = (r.stderr or "")[-300:]
        except Exception as exc:
            whisper_err = str(exc)

        heard, invented = contract.drop_invented(heard)
        if invented:
            print("⚠ Bỏ câu Whisper tự bịa (không có trong bài hát): " + " · ".join(invented), file=sys.stderr)

        if heard and raw_text.strip():
            plain_lines = [ln.strip() for ln in raw_text.splitlines() if ln.strip()]
            aligned, _ = ports.beat().lyrics_align(plain_lines, heard)
            out = {"lines": aligned, "source": "whisper_align"}
        elif heard:
            out = {"lines": _group_sentences(heard), "source": "whisper"}
        elif raw_text.strip():
            out = {"lines": _spread_plain(raw_text, dur), "source": "estimate"}
        else:
            raise MusicLyricRunError(
                "Chưa có lời bài hát và Whisper không tách được lời"
                + (f" ({whisper_err})" if whisper_err else " — hãy dán lời bài hát hoặc file .lrc")
            )

    vdir = jdir / "assets" / "voice"
    vdir.mkdir(parents=True, exist_ok=True)
    save_json(vdir / "words.json", out)
    return out


# ---------------------------------------------------------------- render
def render(job: str) -> dict:
    brief = _brief(job)
    ml = brief["music_lyric"]
    aspect = brief.get("aspect") or "9:16"
    W, H = lyric_styles.SIZES.get(aspect, (1080, 1920))
    jdir = _job_dir(job)
    src = load_json(jdir / "source.json")
    words_doc = load_json(jdir / "assets" / "voice" / "words.json") or {"lines": []}
    if not src:
        raise MusicLyricRunError("Chưa có source.json")
    if not has_ffmpeg_filter("ass"):
        raise MusicLyricRunError("ffmpeg trên máy thiếu libass nên không đốt được lyric — cài bản ffmpeg có libass (kiểm bằng make doctor)")

    t0 = time.time()
    bg_path = jdir / src["bg_file"]
    aud_path = jdir / src["audio_file"]
    dur = float(src.get("duration_s") or _probe_dur(aud_path))
    bdir = jdir / BUILD
    bdir.mkdir(parents=True, exist_ok=True)

    ass_text = lyric_styles.build_ass(
        words_doc.get("lines") or [],
        aspect=aspect,
        size=(W, H),
        style_id=ml.get("lyric_style", "typewriter_left"),
        strip_accents=bool(ml.get("strip_accents", False)),
        lyric_pos=ml.get("lyric_pos", "auto"),
    )
    ass_path = bdir / "subs.ass"
    ass_path.write_text(ass_text, encoding="utf-8")
    (bdir / "subs.srt").write_text(
        lyric_styles.build_srt(words_doc.get("lines") or [], strip_accents=bool(ml.get("strip_accents", False))),
        encoding="utf-8",
    )

    dim = float(ml.get("overlay_dim", 0.35))
    dim_filter = f",drawbox=x=0:y=0:w=iw:h=ih:color=black@{dim:.2f}:t=fill" if dim > 0 else ""
    ass_esc = str(ass_path).replace("\\", "/").replace(":", "\\:")
    sub_filter = f",ass='{ass_esc}'"
    db = float(ml.get("music_db", 0.0))
    vol_filter = f"volume={db:.1f}dB," if abs(db) > 0.05 else ""
    afade_out = max(0.0, dur - 2.0)
    afilter = f"[1:a]{vol_filter}afade=t=in:st=0:d=0.15,afade=t=out:st={afade_out:.2f}:d=2.0,loudnorm=I=-14:TP=-1.5:LRA=11[a]"

    out_mp4 = jdir / "final.mp4"
    if src["bg_type"] == "image":
        if ml.get("ken_burns", True):
            v_core = (f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},"
                      f"zoompan=z='min(1+0.0004*on,1.10)':d=1:x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)':s={W}x{H}:fps=30")
        else:
            v_core = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H},fps=30"
        vfilter = f"[0:v]{v_core},format=yuv420p{dim_filter}{sub_filter}[v]"
        cmd = [
            _ff(), "-y", "-v", "error", "-loop", "1", "-framerate", "30", "-t", f"{dur:.3f}", "-i", str(bg_path),
            "-i", str(aud_path), "-filter_complex", f"{vfilter};{afilter}",
            "-map", "[v]", "-map", "[a]", "-t", f"{dur:.3f}",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out_mp4),
        ]
    else:
        info = ffprobe(bg_path)
        fit = dub_render.fit_filter(info.get("width"), info.get("height"), (W, H), ml.get("fit_mode", "blur"))
        start_s = float(ml.get("start_s") or 0.0)
        end_s = float(ml.get("end_s") or _probe_dur(bg_path))
        clip_s = max(1.0, end_s - start_s)
        if clip_s >= dur:
            v_in = ["-ss", f"{start_s:.3f}", "-t", f"{dur:.3f}", "-i", str(bg_path)]
        else:                                          # shorter than the song: looped until the song ends (output -t)
            loop = bg_path
            if ml.get("start_s") or ml.get("end_s"):   # only the chosen part goes round: -ss would cut the first pass only
                loop = bdir / "clip.mp4"
                _run([_ff(), "-y", "-v", "error", "-ss", f"{start_s:.3f}", "-t", f"{clip_s:.3f}", "-i", str(bg_path), "-an",
                      "-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", str(loop)])
            v_in = ["-stream_loop", "-1", "-i", str(loop)]
        vfilter = f"[0:v]fps=30,{fit},format=yuv420p{dim_filter}{sub_filter}[v]"
        cmd = [
            _ff(), "-y", "-v", "error", *v_in, "-i", str(aud_path),
            "-filter_complex", f"{vfilter};{afilter}", "-map", "[v]", "-map", "[a]", "-t", f"{dur:.3f}",
            "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out_mp4),
        ]

    _run(cmd)
    lines = words_doc.get("lines") or []
    shown = _picture_s(out_mp4)
    extra = [{"name": "Hình chạy hết bài nhạc", "pass": shown >= dur - dub_render.DURATION_TOL_S, "value": f"{shown:.2f}s"},
             {"name": "Lyric đốt vào hình (libass)", "pass": bool(lines),
              "value": f"{len(lines)} dòng · {ml.get('lyric_style', 'typewriter_left')}" if lines else "không có dòng lời nào"}]
    return dub_render.report(jdir, out_mp4, dur, (W, H), extra, time.time() - t0, length_of="bài nhạc")


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="services.media.music_lyric")
    p.add_argument("step", choices=("source", "align", "render"))
    p.add_argument("job")
    args = p.parse_args(argv)
    from libs.platform import result
    try:
        if args.step == "source":
            out = source(args.job)
            result.data(bg_type=out["bg_type"], duration_s=out["duration_s"])
            result.wrote("source.json")
        elif args.step == "align":
            out = align(args.job)
            result.data(lines=len(out["lines"]), source=out["source"])
            result.wrote("assets/voice/words.json")
        else:
            out = render(args.job)
            result.data(passed=out["passed"], duration_s=out["duration_s"])
            result.wrote("final.mp4")
            result.wrote("render_report.json")
            if not out["passed"]:
                bad = "; ".join(f"{c['name']}: {c['value']}" for c in out["checks"] if not c["pass"])
                print(f"✘ QA video chưa đạt: {bad}")
                return 1
        print(json.dumps(out, ensure_ascii=False))
    except MusicLyricRunError as exc:
        raise SystemExit(f"✘ {exc}") from exc
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("music_lyric", main, rc_kinds={2: "user_input"}))
