"""Narration: synthesize each script section with VieNeu (fallback ZeroTTS); an English job with Kokoro-82M (ADR-0049).

  uv run --with vieneu --with soundfile python -m services.media.tts 0001 [--force] [--voice "Mai Anh" | --voice @default]
  uv run python -m services.media.tts 0001 --provider      # which engine reads the job (scripts/assets.sh)

Voice: the job's own > its character's > config tts.voice (services/media/voice_choice.py); English: the job's own
Kokoro voice > config tts.en.voice.

Writes assets/voice/<section_id>.wav and assets/voice/timings.json with the REAL
duration of every section (used by edit/compose instead of the estimate).

Each section's entry keeps a hash of (engine, voice, cleaned narration): an existing wav is reused only while its hash
still matches — a section whose words changed (script edited on the UI) or a new voice is read again, the others are
kept (docs/STEP-EDIT-PLAN.md E3). Old timings without hashes: existing files are reused as before. --force: all again.
"""

from __future__ import annotations

import argparse
import re
import time

from libs.platform import result
from libs.platform.env import job_path, load_json, save_json, setup_hf_cache

setup_hf_cache()

import yaml  # noqa: E402

from libs.platform import PROJECT_ROOT
from services.media import voice_choice  # noqa: E402


def _tts_config() -> dict:
    return yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8"))["tts"]


KOKORO_REPO = "hexgrad/Kokoro-82M"
KOKORO_RATE = 24000


def _kokoro():
    """Kokoro-82M (English video, ADR-0049) — the API of the spike (scripts/tts_en.py): one pipeline per accent
    (voice "af_heart" → lang "a" American, "bf_emma" → "b" British), 24 kHz chunks joined into one wav."""
    import numpy as np
    import soundfile as sf
    from kokoro import KPipeline

    pipes: dict[str, object] = {}

    def speak(text: str, voice: str, out) -> None:
        text = " ".join(re.sub(r"\[[^\]]*\]", " ", text).split())     # VieNeu emotion tags ([cười]) would be read aloud
        lang = voice[0]
        if lang not in pipes:
            pipes[lang] = KPipeline(lang_code=lang, repo_id=KOKORO_REPO)
        parts = [a.detach().cpu().numpy() if hasattr(a, "detach") else np.asarray(a)
                 for _gs, _ps, a in pipes[lang](text, voice=voice, speed=1) if a is not None]
        sf.write(str(out), np.concatenate(parts) if parts else np.zeros(0, dtype="float32"), KOKORO_RATE)

    return speak


def _engine(provider: str):
    if provider == "kokoro":
        return _kokoro()
    if provider == "vieneu":
        from vieneu import Vieneu

        tts = Vieneu()
        return lambda text, voice, out: tts.save(tts.infer(text, voice=voice), str(out))
    from zerotts import ZeroTTS

    tts = ZeroTTS.from_pretrained("zeroweight-ai/ZeroTTS")
    return lambda text, voice, out: tts.save_audio(tts.synthesize(text, voice=voice), str(out))


from services.media.voice_hash import clean as _clean, stale_sections, voice_hash  # noqa: E402,F401  (kept here for callers)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("job_id")
    ap.add_argument("--force", action="store_true", help="re-synthesize existing files")
    ap.add_argument("--voice", help="giọng riêng cho job này (lưu vào voice.json); @default = bỏ, về giọng nhân vật / config")
    ap.add_argument("--provider", action="store_true",
                    help="chỉ in engine sẽ đọc job này (vieneu | zerotts | kokoro) — assets.sh chọn gói cài theo đó")
    args = ap.parse_args(argv)

    if args.provider:                                      # no model loaded: assets.sh asks before `uv run --with …`
        print(voice_choice.resolve(args.job_id, _tts_config())["provider"])
        return 0

    import soundfile as sf

    job = job_path(args.job_id)
    script = load_json(job / "script.json")
    cfg = _tts_config()
    if args.voice is not None:
        rep = voice_choice.choose(args.job_id, args.voice, by="assets.sh --voice", tts=cfg)
        if rep["changed"]:
            print(f"  🎙 đổi giọng: {rep['before']['voice']} → {rep['after']['voice']}"
                  + (f" · bản nháp v{rep['draft']['v']}" if rep["draft"] else "")
                  + (f" · chưa làm lại: {', '.join(rep['reset'])}" if rep["reset"] else ""))
    chosen = voice_choice.resolve(args.job_id, cfg)
    provider, voice = chosen["provider"], chosen["voice"]
    out_dir = job / "assets" / "voice"
    out_dir.mkdir(parents=True, exist_ok=True)

    print(f"▶ TTS {provider} · voice={voice} ({voice_choice.SOURCE_LABEL[chosen['source']]}) · {len(script['sections'])} sections")
    speak = _engine(provider)
    redo = {s["id"] for s in script["sections"]} if args.force else set(stale_sections(job, script, provider, voice))
    if not args.force and redo:
        print(f"  ↻ đọc lại {len(redo)}/{len(script['sections'])} đoạn (mới / lời đã đổi / đổi giọng): {', '.join(sorted(redo))}")
    timings, total_elapsed = [], 0.0
    for sec in script["sections"]:
        out = out_dir / f"{sec['id']}.wav"
        if sec["id"] in redo:
            t0 = time.perf_counter()
            speak(_clean(sec["narration"]), voice, out)
            total_elapsed += time.perf_counter() - t0
        info = sf.info(str(out))
        dur = round(info.frames / info.samplerate, 3)
        timings.append({"section_id": sec["id"], "file": f"assets/voice/{out.name}", "duration_s": dur,
                        "estimated_s": round(sec["end_s"] - sec["start_s"], 2),
                        "hash": voice_hash(provider, voice, sec["narration"])})
        print(f"  {'✔' if sec['id'] in redo else '↷'} {sec['id']:<6} {dur:6.2f}s (ước tính {timings[-1]['estimated_s']:.2f}s)"
              + ("" if sec["id"] in redo else " · giữ file cũ"))

    total = round(sum(t["duration_s"] for t in timings), 2)
    save_json(out_dir / "timings.json", {"provider": provider, "voice": voice, "sections": timings,
                                         "total_voice_s": total, "synth_elapsed_s": round(total_elapsed, 1)})
    print(f"✅ Giọng đọc: {total:.1f}s tổng (chưa tính khoảng nghỉ) · xử lý {total_elapsed:.0f}s")
    result.data(sections=len(timings), total_voice_s=total, synth_elapsed_s=round(total_elapsed, 1))
    result.wrote("assets/voice/timings.json")
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("tts", main))
