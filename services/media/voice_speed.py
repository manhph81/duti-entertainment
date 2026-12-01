"""Read the voice faster (or slower) without a new TTS run — the cheap fix of a video too long for its brief.

  uv run python -m services.media.voice_speed <job> --factor 1.2

Job 0017: the voice "Ngọc Trân" reads ~27 % slower than the one speaking rate the script was written for (tts.
syllables_per_s), so the video was 78.8 s for a 60 s brief and the render QA failed. Rewriting the script costs tokens
and a new voice; this changes the tempo of the voice files (ffmpeg atempo: same pitch) in a few seconds:

  - the voice as it was → versions/assets/<id>/ (restorable, never deleted)
  - each assets/voice/<section>.wav: atempo=factor, same sample rate
  - timings.json: new duration_s per section, total_voice_s, speed (product of every change)
  - asset_manifest.json made again (services.media.manifest) — the edit step reads the durations there

Then the edit + render steps run again (the runner resets them: Runner._fix "voice_faster"). A cartoon job
(pipelines/animation.yaml) has no asset manifest: its voices step runs again instead (no new TTS — same words, same
hash — only the timings and the Whisper syllable times), then the page and the video.
"""

from __future__ import annotations

import argparse
import subprocess
import sys

from libs.platform import result
from libs.common import ports                      # versions: orchestrator (ADR-0018)
from libs.platform.env import job_path, load_json, save_json
from libs.contracts.pipeline import pipeline_name

from libs.contracts.job_media import MAX_FACTOR, MIN_FACTOR  # noqa: E402,F401  (read side, ADR-0018)


def _duration(path) -> float:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "default=nw=1:nk=1", str(path)],
                         capture_output=True, text=True, check=True).stdout.strip()
    return round(float(out), 3)


def speed(job_id: str, factor: float, by: str = "voice_speed") -> dict:
    if not MIN_FACTOR <= factor <= MAX_FACTOR:
        raise ValueError(f"Hệ số tốc độ {factor} ngoài {MIN_FACTOR}–{MAX_FACTOR} (nhanh hơn nữa giọng nghe vội, méo)")
    job = job_path(job_id)
    tf = job / "assets" / "voice" / "timings.json"
    timings = load_json(tf)
    ports.orchestrator().versions_save(job_id, "assets", by=by, note=f"giọng trước khi đọc nhanh ×{factor:g}", files=["assets/voice"])
    # all sections into temp files first, the voice files are replaced only when EVERY one worked: a failure half way
    # must not leave some sections sped up (a second try would speed those up twice)
    made: list[tuple] = []
    temps: list = []
    try:
        for sec in timings["sections"]:
            src = job / sec["file"]
            tmp = src.with_name(f".{src.stem}.speed{src.suffix}")
            temps.append(tmp)
            rate = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate",
                                   "-of", "default=nw=1:nk=1", str(src)], capture_output=True, text=True, check=True).stdout.strip()
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(src), "-filter:a", f"atempo={factor:.4f}", "-ar", rate or "48000", str(tmp)],
                           check=True)
            made.append((sec, src, tmp, _duration(tmp)))
        for sec, src, tmp, dur in made:
            tmp.replace(src)
            sec["duration_s"] = dur
    finally:
        for tmp in temps:
            tmp.unlink(missing_ok=True)
    timings["total_voice_s"] = round(sum(s["duration_s"] for s in timings["sections"]), 2)
    timings["speed"] = round(float(timings.get("speed") or 1.0) * factor, 4)
    save_json(tf, timings)
    # a cartoon (pipelines/animation.yaml, job 0056) has no scene plan / asset manifest: its voices step reads the files
    if pipeline_name(job_id) != "animation":
        subprocess.run([sys.executable, "-m", "services.media.manifest", job_id], check=True)
    return timings


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="services.media.voice_speed")
    ap.add_argument("job_id")
    ap.add_argument("--factor", type=float, required=True, help="1.2 = đọc nhanh hơn 20%% (0.8–1.3)")
    a = ap.parse_args(argv)
    try:
        t = speed(a.job_id, a.factor)
    except (ValueError, FileNotFoundError, subprocess.CalledProcessError) as exc:
        print(f"✘ {exc}")
        result.fail("user_input", str(exc))
        return 1
    print(f"✔ Giọng đọc ×{a.factor:g} → {t['total_voice_s']}s (tốc độ so với bản đầu ×{t['speed']:g})")
    result.data(factor=a.factor, total_voice_s=t["total_voice_s"], speed=t["speed"])
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("voice_speed", main))
