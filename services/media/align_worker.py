"""Runs INSIDE models/venvs/whisper (faster-whisper) — no studio imports, stdlib + faster_whisper only.

  <venv>/bin/python align_worker.py --download small            # fetch the model into HF_HUB_CACHE
  <venv>/bin/python align_worker.py < request.json > words.json

request: {"model", "device", "compute_type", "language", "items": [{"id", "file", "prompt"}]}
answer:  {"<id>": [{"w": word, "start": s, "end": s, "p": probability}, ...], ...}
The prompt is the known narration: Whisper hears the same words, so timings land on the right syllables.
"""

import json
import sys


def main() -> int:
    from faster_whisper import WhisperModel, download_model
    if len(sys.argv) == 3 and sys.argv[1] == "--download":
        print(download_model(sys.argv[2]))
        return 0
    req = json.load(sys.stdin)
    model = WhisperModel(req.get("model", "small"), device=req.get("device", "cpu"),
                         compute_type=req.get("compute_type", "int8"))
    out = {}
    for it in req["items"]:
        segs, _ = model.transcribe(it["file"], language=req.get("language", "vi"), word_timestamps=True,
                                   initial_prompt=it.get("prompt") or None, beam_size=5,
                                   condition_on_previous_text=False, vad_filter=False)
        out[it["id"]] = [{"w": w.word.strip(), "start": round(w.start, 3), "end": round(w.end, 3),
                          "p": round(w.probability, 3)} for s in segs for w in (s.words or []) if w.word.strip()]
    json.dump(out, sys.stdout, ensure_ascii=False)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
