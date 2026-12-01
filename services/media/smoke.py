"""Smoke test of the whole edit → compose path with synthetic assets (no models, ~10 s).

  uv run python -m services.media.smoke            # builds projects/_smoke and renders final.mp4

Checks on a new machine (e.g. WSL2) that ffmpeg filters, the filter-script syntax for
this ffmpeg version, Vietnamese fonts, overlays and loudness all work — without
downloading TTS/image models. Voice = sine tones, images = Pillow gradients.
"""

from __future__ import annotations

import shutil
import subprocess
import sys

from PIL import Image, ImageDraw

from libs.platform.env import save_json
from libs.platform.platform import data_dir

JOB = "_smoke"
SECTIONS = [
    ("hook", "hook", 2.0, "Thức tới 2 giờ sáng, phản xạ của bạn kém đi.", "Thức tới 2h sáng?", 440),
    ("f01", "value", 2.4, "Kết quả: ngang người có nồng độ cồn 0,05%.", "≈ nồng độ cồn 0,05%", 523),
    ("cta", "cta", 1.6, "Comment giờ bạn ngủ tối qua nhé!", "Comment giờ bạn ngủ ⬇️", 660),
]


def _ffmpeg() -> str:
    exe = shutil.which("ffmpeg")
    if not exe:
        raise SystemExit("ffmpeg not found")
    return exe


def build_fixture() -> None:
    job = data_dir() / JOB
    if job.exists():
        shutil.rmtree(job)
    for sub in ("assets/voice", "assets/images", "assets/music"):
        (job / sub).mkdir(parents=True)

    sections, scenes, timings, t = [], [], [], 0.0
    for i, (sid, kind, dur, sub, ost, freq) in enumerate(SECTIONS):
        sections.append({"id": sid, "kind": kind, "start_s": round(t, 2), "end_s": round(t + dur, 2),
                         "narration": sub, "subtitle_text": sub, "on_screen_text": ost, "curiosity_beat": i > 0})
        wav = job / "assets" / "voice" / f"{sid}.wav"
        subprocess.run([_ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency={freq}:duration={dur}",
                        "-ar", "48000", "-ac", "1", str(wav)], check=True)
        timings.append({"section_id": sid, "file": f"assets/voice/{sid}.wav", "duration_s": dur})
        t += dur + 0.25
    t -= 0.25

    motions = ["zoom_in", None, "pan_right"]
    for i, (sec, motion) in enumerate(zip(sections, motions), 1):
        scene = {"id": f"s{i:02d}", "section_id": sec["id"], "start_s": sec["start_s"], "end_s": sec["end_s"],
                 "visual_type": "text_card" if motion is None else "ai_image",
                 "description": "smoke", "motion": motion or "zoom_in", "highlight_words": ["0,05%"] if motion is None else []}
        scenes.append(scene)
        if motion:
            img = Image.new("RGB", (576, 1024))
            d = ImageDraw.Draw(img)
            for y in range(1024):
                d.line([(0, y), (576, y)], fill=(20 + i * 40, 60 + y // 12, 90))
            img.save(job / "assets" / "images" / f"s{i:02d}.png")

    subprocess.run([_ffmpeg(), "-v", "error", "-y", "-f", "lavfi", "-i", f"anoisesrc=d={t + 2}:c=pink:a=0.3",
                    "-ar", "48000", "-ac", "2", str(job / "assets" / "music" / "music.wav")], check=True)

    save_json(job / "script.json", {"title": "smoke", "duration_s": round(t, 2), "sections": sections})
    save_json(job / "scene_plan.json", {"style_bible": {"look": "smoke"}, "scenes": scenes})
    save_json(job / "assets" / "voice" / "timings.json", {"provider": "sine", "voice": "-", "sections": timings,
                                                         "total_voice_s": round(sum(x[2] for x in SECTIONS), 2)})
    save_json(job / "assets" / "music" / "music.json", {"tool": "smoke noise"})


def main() -> int:
    from services.media import compose, edit, manifest

    build_fixture()
    manifest.build(JOB)
    edit.build(JOB)
    rc = compose.main([JOB])
    # duration check in QA expects brief.duration_s ±10 %; for the 7 s smoke clip only the other checks matter
    report = (data_dir() / JOB / "render_report.json")
    import json
    data = json.loads(report.read_text(encoding="utf-8"))
    others = [c for c in data["checks"] if not c["name"].startswith("Thời lượng")]
    ok = all(c["pass"] for c in others)
    print(f"\n{'✅ SMOKE OK' if ok else '✘ SMOKE FAIL'} — {len(others)} kiểm tra (bỏ qua độ dài) · exit compose {rc}")
    return 0 if ok else 1


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("smoke", lambda _argv: main()))
