"""Compose: render final.mp4 from edit_decisions.json with FFmpeg (+ Pillow overlays).

  uv run python -m services.media.compose 0001 [--preview 10] [--keep-build]

1. One clip per scene → build/clips/<scene>.mp4 (1080×1920, 30 fps, zoom/pan on stills)
2. Concatenate → build/base.mp4
3. Overlay subtitle/headline PNGs, mix voice + ducked music, loudnorm −14 LUFS → final.mp4
4. QA → render_report.json (+ frames in qa/)

--preview N renders only the first N seconds to preview.mp4 (quick check of style).
"""

from __future__ import annotations

import argparse
import shutil
import subprocess
import time
from pathlib import Path

from libs.platform import result
from services.media import overlays
from libs.common import ports                      # video QA: qa service (ADR-0018)
from libs.platform.env import ffprobe, job_path, load_json, save_json
from libs.platform.platform import display_paths
from libs.contracts.schemas import validate
from libs.platform import artifacts

ZOOM = 0.12           # how much stills zoom/pan over a clip
X264 = ["-c:v", "libx264", "-pix_fmt", "yuv420p", "-preset", "medium"]


def ff() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise SystemExit("ffmpeg not found — run ./scripts/tts_test.sh --check-only first")
    return exe


def ffmpeg_major() -> int:
    out = subprocess.run([ff(), "-version"], capture_output=True, text=True).stdout.split()
    try:
        return int(out[2].lstrip("n").split(".")[0])
    except (IndexError, ValueError):
        return 7


def filter_script_args(path: Path) -> list[str]:
    """ffmpeg ≥7 reads option values from a file with `-/opt`; older (Ubuntu 24.04 ships 6.1) uses -filter_complex_script."""
    return ["-/filter_complex", str(path)] if ffmpeg_major() >= 7 else ["-filter_complex_script", str(path)]


def run(cmd: list[str]) -> None:
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        tail = "\n".join(result.stderr.strip().splitlines()[-15:])
        raise SystemExit(f"ffmpeg lỗi:\n{tail}")


def zoompan_expr(motion: str, frames: int) -> str:
    p = f"(on/{max(frames - 1, 1)})"
    center = "x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
    exprs = {
        "zoom_in": f"z='1+{ZOOM}*{p}':{center}",
        "zoom_out": f"z='{1 + ZOOM}-{ZOOM}*{p}':{center}",
        "pan_left": f"z='{1 + ZOOM}':x='(iw-iw/zoom)*(1-{p})':y='ih/2-(ih/zoom/2)'",
        "pan_right": f"z='{1 + ZOOM}':x='(iw-iw/zoom)*{p}':y='ih/2-(ih/zoom/2)'",
        "none": f"z='1+0.03*{p}':{center}",                 # barely moving, avoids a frozen look
    }
    return exprs.get(motion, exprs["none"])


def still_clip(image: Path, motion: str, dur: float, fps: int, out: Path) -> None:
    frames = max(1, round(dur * fps))
    vf = (f"scale=2160:3840:force_original_aspect_ratio=increase:flags=lanczos,crop=2160:3840,"
          f"zoompan={zoompan_expr(motion, frames)}:d=1:s=1080x1920:fps={fps},setsar=1,format=yuv420p")
    run([ff(), "-y", "-v", "error", "-loop", "1", "-framerate", str(fps), "-i", str(image),
         "-vf", vf, "-frames:v", str(frames), *X264, "-crf", "18", "-an", str(out)])


def video_clip(video: Path, dur: float, fps: int, out: Path) -> None:
    vf = (f"scale=1080:1920:force_original_aspect_ratio=increase,crop=1080:1920,fps={fps},"
          f"setsar=1,format=yuv420p")
    run([ff(), "-y", "-v", "error", "-stream_loop", "-1", "-i", str(video), "-t", f"{dur:.3f}",
         "-vf", vf, *X264, "-crf", "18", "-an", str(out)])


def build_clips(job: Path, edit: dict, build: Path, limit: float) -> list[Path]:
    clip_dir = build / "clips"
    clip_dir.mkdir(parents=True, exist_ok=True)
    paths = []
    for c in edit["clips"]:
        if c["start_s"] >= limit:
            break
        dur = min(c["end_s"], limit) - c["start_s"]
        out = clip_dir / f"{c['scene_id']}.mp4"
        if c["visual_type"] == "text_card":
            card = overlays.text_card_png(c.get("card_big", ""), c.get("card_small", ""), build / f"{c['scene_id']}_card.png")
            still_clip(card, c["motion"], dur, edit["fps"], out)
        elif c["file"].endswith(".mp4"):
            video_clip(job / c["file"], dur, edit["fps"], out)
        else:
            still_clip(job / c["file"], c["motion"], dur, edit["fps"], out)
        print(f"  ✔ {c['scene_id']} {c['visual_type']:<11} {dur:5.2f}s", flush=True)
        paths.append(out)
    return paths


def concat(clips: list[Path], build: Path) -> Path:
    lst = build / "clips.txt"
    lst.write_text("".join(f"file '{p.resolve().as_posix()}'\n" for p in clips), encoding="utf-8")
    base = build / "base.mp4"
    run([ff(), "-y", "-v", "error", "-f", "concat", "-safe", "0", "-i", str(lst), "-c", "copy", str(base)])
    return base


# The old graph showed each overlay with enable='between(t,a,b)', end included: hold a picture this much past b.
OVERLAY_HOLD_S = 0.0001


def overlay_layers(items: list[tuple[Path, float, float]]) -> list[list[tuple[Path, float, float]]]:
    """Spread timed overlays (in stacking order, later on top) over as few layers as possible: no two items of a layer
    show at once, and an item lands above every earlier item it overlaps — the same picture as one overlay per item."""
    layers: list[list[tuple[Path, float, float]]] = []
    placed: list[tuple[int, float, float]] = []          # (layer, start, end)
    for png, a, b in items:
        if b <= a:
            continue
        k = 1 + max((n for n, s, e in placed if s < b and a < e), default=-1)
        placed.append((k, a, b))
        while len(layers) <= k:
            layers.append([])
        layers[k].append((png, a, b))
    return [sorted(layer, key=lambda it: it[1]) for layer in layers]


def _ffconcat_file(p: Path) -> str:
    return "file '" + p.resolve().as_posix().replace("'", "'\\''") + "'"


def layer_list(layer: list[tuple[Path, float, float]], blank: Path, out: Path) -> Path:
    """One layer as an ffconcat slideshow: transparent frame in the gaps, each picture from its start to just past its
    end, the last frame (transparent) held to the end. One input per layer instead of one per subtitle — a 685 s job had
    728 full-frame PNG inputs and the final pass took > 11 GB of RAM (job 0054, 2026-12-08)."""
    lines, t = ["ffconcat version 1.0"], 0.0
    for n, (png, a, b) in enumerate(layer):
        if a - t > 1e-6:
            lines += [_ffconcat_file(blank), f"duration {a - t:.6f}"]
        end = b + OVERLAY_HOLD_S if n + 1 == len(layer) else min(b + OVERLAY_HOLD_S, layer[n + 1][1])
        lines += [_ffconcat_file(png), f"duration {end - a:.6f}"]
        t = end
    lines.append(_ffconcat_file(blank))
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out


def final_pass(job: Path, edit: dict, base: Path, build: Path, limit: float, out: Path) -> None:
    ov_dir = build / "overlays"
    ov_dir.mkdir(exist_ok=True)
    inputs: list[str] = ["-i", str(base)]
    timed: list[tuple[Path, float, float]] = []          # (png, start, end), stacking order: headlines, then subtitles
    for k, h in enumerate(edit["headlines"]):
        if h["start_s"] < limit:
            timed.append((overlays.headline_png(h["text"], ov_dir / f"h{k:02d}.png"), h["start_s"], min(h["end_s"], limit)))
    for k, s in enumerate(edit["subtitles"]):
        if s["start_s"] < limit:
            timed.append((overlays.subtitle_png(s["text"], s.get("highlight", []), ov_dir / f"s{k:03d}.png"),
                          s["start_s"], min(s["end_s"], limit)))
    layers = overlay_layers(timed)
    blank = overlays.blank_png(ov_dir / "blank.png") if layers else None
    for n, layer in enumerate(layers):
        inputs += ["-f", "concat", "-safe", "0", "-i", str(layer_list(layer, blank, ov_dir / f"layer{n}.ffconcat"))]
    idx = 1 + len(layers)

    voices = [v for v in edit["voice"] if v["start_s"] < limit]
    first_voice = idx
    for v in voices:
        inputs += ["-i", str(job / v["file"])]
        idx += 1
    music_idx = None
    if edit.get("music"):
        inputs += ["-i", str(job / edit["music"]["file"])]
        music_idx = idx
        idx += 1
    effects = [e for e in edit.get("sfx", []) if e["start_s"] < limit and (job / e["file"]).is_file()]
    first_sfx = idx
    for e in effects:
        inputs += ["-i", str(job / e["file"])]
        idx += 1

    graph, last = [], "[0:v]"
    for n in range(len(layers)):                 # layer n = input n + 1; its frames already carry the timing
        tag = f"[v{n}]"
        graph.append(f"{last}[{n + 1}:v]overlay=0:0{tag}")
        last = tag
    graph.append(f"{last}format=yuv420p[vout]")

    for n, v in enumerate(voices):
        ms = int(round(v["start_s"] * 1000))
        graph.append(f"[{first_voice + n}:a]aresample=48000,aformat=channel_layouts=mono,adelay={ms}:all=1[a{n}]")
    graph.append("".join(f"[a{n}]" for n in range(len(voices))) +
                 f"amix=inputs={len(voices)}:normalize=0:duration=longest,apad,atrim=0:{limit:.3f}[voice]")
    if music_idx is not None:
        m = edit["music"]
        fade_st = max(0.0, limit - m.get("fade_out_s", 2.0))
        graph.append("[voice]asplit=2[vmix][vkey]")
        graph.append(f"[{music_idx}:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{limit:.3f},asetpts=PTS-STARTPTS,"
                     f"volume={m.get('gain_db', -12)}dB,afade=t=in:d=0.4,afade=t=out:st={fade_st:.3f}:d={m.get('fade_out_s', 2.0)}[mus]")
        graph.append("[mus][vkey]sidechaincompress=threshold=0.02:ratio=8:attack=15:release=350[duck]")
        graph.append("[vmix]aformat=channel_layouts=stereo[vst]")
        graph.append("[vst][duck]amix=inputs=2:normalize=0:duration=first[mix]")
        mix = "[mix]"
    else:
        graph.append("[voice]aformat=channel_layouts=stereo[vonly]")
        mix = "[vonly]"
    if effects:                                     # tiếng động at the cuts, on top of voice + (ducked) music
        for n, e in enumerate(effects):
            ms = int(round(e["start_s"] * 1000))
            graph.append(f"[{first_sfx + n}:a]aresample=48000,aformat=channel_layouts=stereo,volume={e['gain_db']}dB,"
                         f"adelay={ms}:all=1[fx{n}]")
        graph.append("".join(f"[fx{n}]" for n in range(len(effects))) +
                     f"amix=inputs={len(effects)}:normalize=0:duration=longest,apad,atrim=0:{limit:.3f}[fxall]")
        graph.append(f"{mix}[fxall]amix=inputs=2:normalize=0:duration=first[withfx]")
        mix = "[withfx]"
    # loudnorm in one pass only AIMS at its TP; resampling and AAC then add inter-sample peaks (job 0004: −0.8 dBTP,
    # QA asks ≤ −1). A hard limiter at −2 dBFS after the resample leaves ~1 dB for AAC; level=0: no make-up gain, the
    # loudness stays −14 LUFS (owner 2026-12-01, docs/port/BASELINE.md).
    # aformat stereo after the resample: ffmpeg 5.1 (Debian bookworm, the Docker image) cannot pick a channel layout
    # between aresample and alimiter on its own when there is no music ("Cannot select channel layout") — anim_job does the same
    graph.append(f"{mix}loudnorm=I=-14:TP=-2:LRA=11,aresample=48000,aformat=channel_layouts=stereo,"
                 "alimiter=limit=0.794:attack=1:release=50:level=0[aout]")

    script = build / "filter.txt"
    script.write_text(";\n".join(graph), encoding="utf-8")
    run([ff(), "-y", "-v", "error", *inputs, *filter_script_args(script),
         "-map", "[vout]", "-map", "[aout]", "-t", f"{limit:.3f}",
         *X264, "-crf", "20", "-r", str(edit["fps"]), "-c:a", "aac", "-b:a", "192k", "-ar", "48000",
         "-movflags", "+faststart", str(out)])


def loudness(path: Path) -> dict:
    res = subprocess.run([ff(), "-hide_banner", "-nostats", "-i", str(path), "-af", "ebur128=peak=true", "-f", "null", "-"],
                         capture_output=True, text=True)
    text = res.stderr[res.stderr.rfind("Summary:"):]
    out = {}
    for line in text.splitlines():
        line = line.strip()
        if line.startswith("I:"):
            out["integrated_lufs"] = float(line.split()[1])
        elif line.startswith("Peak:"):
            out["true_peak_dbtp"] = float(line.split()[1])
    return out


from libs.contracts.job_media import DURATION_TOLERANCE, duration_window  # noqa: E402,F401  (read side, ADR-0018)


def qa(job: Path, edit: dict, out: Path, preview: bool) -> dict:
    info = ffprobe(out)
    loud = loudness(out)
    qa_dir = job / "qa"
    qa_dir.mkdir(exist_ok=True)
    dur = info.get("duration", 0)
    frames = []
    for name, t in (("hook", 1.0), ("middle", dur / 2), ("cta", max(0, dur - 2))):
        f = qa_dir / f"{'preview_' if preview else ''}{name}.jpg"
        subprocess.run([ff(), "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(out), "-frames:v", "1", "-q:v", "3", str(f)])
        frames.append(str(f.relative_to(job)))
    target = edit["duration_s"]
    checks = [
        {"name": "Độ phân giải 1080×1920", "pass": (info.get("width"), info.get("height")) == (1080, 1920),
         "value": f"{info.get('width')}×{info.get('height')}"},
        {"name": f"Khung hình {edit['fps']} fps", "pass": abs((info.get("fps") or 0) - edit["fps"]) < 0.01,
         "value": f"{info.get('fps')} fps"},
        {"name": "Có âm thanh 48 kHz", "pass": info.get("sample_rate") == 48000, "value": str(info.get("sample_rate"))},
        {"name": "Loudness −14 ±1.5 LUFS", "pass": abs(loud.get("integrated_lufs", 0) + 14) <= 1.5,
         "value": f"{loud.get('integrated_lufs')} LUFS"},
        {"name": "True peak ≤ −1 dBTP", "pass": loud.get("true_peak_dbtp", 0) <= -1.0, "value": f"{loud.get('true_peak_dbtp')} dBTP"},
    ]
    if not preview:
        lo, hi = duration_window(job)
        checks.insert(1, {"name": f"Thời lượng {lo:g}–{hi:g}s", "pass": lo <= dur <= hi, "value": f"{dur:.2f}s (timeline {target:.2f}s)"})
        # deeper QA (services/qa/video_qa.py): black frames, lost sound, frozen picture (warn), upload format + 3×3 sheet
        checks += ports.qa().video_checks(out, dur, edit["clips"])
        frames.append(str(ports.qa().video_contact_sheet(out, dur, qa_dir / "sheet.jpg").relative_to(job)))
    return {"file": str(out.relative_to(job)), "paths": display_paths(out), "duration_s": dur,
            "width": info.get("width"), "height": info.get("height"), **loud,
            "checks": checks, "passed": all(c["pass"] for c in checks), "frames": frames}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("job_id")
    ap.add_argument("--preview", type=float, help="render only the first N seconds to preview.mp4")
    ap.add_argument("--keep-build", action="store_true")
    args = ap.parse_args(argv)

    job = job_path(args.job_id)
    edit = load_json(job / "edit_decisions.json")
    missing = [c["scene_id"] for c in edit["clips"] if c["visual_type"] != "text_card" and not c["file"]]
    limit = min(args.preview, edit["duration_s"]) if args.preview else edit["duration_s"]
    needed = [c for c in edit["clips"] if c["start_s"] < limit]
    if any(c["scene_id"] in missing for c in needed):
        raise SystemExit(f"Thiếu asset cho cảnh: {', '.join(c['scene_id'] for c in needed if c['scene_id'] in missing)} "
                         "— chạy ./scripts/assets.sh trước")

    build = job / "build"
    out = job / ("preview.mp4" if args.preview else "final.mp4")
    t0 = time.perf_counter()
    print(f"▶ Render {'preview ' + str(limit) + 's' if args.preview else 'final'} · {len(needed)} clip", flush=True)
    clips = build_clips(job, edit, build, limit)
    print("  ▶ Ghép clip + phụ đề + âm thanh…", flush=True)
    final_pass(job, edit, concat(clips, build), build, limit, out)
    elapsed = round(time.perf_counter() - t0, 1)

    report = qa(job, edit, out, bool(args.preview))
    report["render_elapsed_s"] = elapsed
    artifacts.store().write_json(args.job_id, "render_report_preview.json" if args.preview else "render_report.json", report,
                                 schema="render_report")
    if not args.preview:
        ports.orchestrator().checkpoint_write(args.job_id, "compose", "awaiting_human", artifacts={"render_report": "render_report.json"},
                         gated=True, notes=f"render {elapsed}s · QA {'đạt' if report['passed'] else 'CHƯA ĐẠT'}")
    if not args.keep_build and not args.preview:
        shutil.rmtree(build / "clips", ignore_errors=True)

    print(f"\n{'✅' if report['passed'] else '⚠'} {out.name} · {report['duration_s']:.2f}s · render {elapsed}s")
    for c in report["checks"]:
        print(f"  {'⚠' if c.get('warn') else '✔' if c['pass'] else '✘'} {c['name']}: {c['value']}")
    for p in report["paths"]:
        print(f"  🎬 {p}")
    result.wrote(out)
    result.wrote(job / ("render_report_preview.json" if args.preview else "render_report.json"))
    bad = [f"{c['name']}: {c['value']}" for c in report["checks"] if not c["pass"]]
    result.data(passed=report["passed"], duration_s=report["duration_s"], lufs=report.get("integrated_lufs"),
                render_elapsed_s=elapsed, failed_checks=bad, warnings=[c["name"] for c in report["checks"] if c.get("warn")])
    if not report["passed"]:
        result.fail("qa_failed", "QA video chưa đạt: " + "; ".join(bad))
    return 0 if report["passed"] else 2


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("compose", main))
