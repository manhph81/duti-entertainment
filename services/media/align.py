"""Word-level subtitle timing: listen to each voice section with Whisper, put every spoken syllable at its real time.

  uv run python -m services.media.align 0002            # → assets/voice/words.json (sections whose voice changed)
  uv run python -m services.media.align 0002 --force
  uv run python -m services.media.align --install       # venv + model (./run.sh does this when missing)
  uv run python -m services.media.align --status

Whisper (faster-whisper, CPU int8) lives in its own venv models/venvs/whisper, the model in the project HF cache —
like mflux, nothing heavy in the main env. The text is KNOWN (script narration), so Whisper is only a clock:
  1. hear the section (the narration as prompt) → words with times
  2. match heard syllables to the narration's syllables (difflib); unmatched ones (a number heard as "10%" while the
     narration says "mười phần trăm") are spread evenly between their matched neighbours
  3. services/media/edit.py maps each subtitle chunk (subtitle_text, digits) onto those narration times
A section where too few syllables matched (< MIN_MATCH) keeps the old syllable estimate — never worse than before.
Missing venv / model, or STUDIO_ALIGN=0: edit uses the estimate and says so in its notes.
"""

from __future__ import annotations

import argparse
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import unicodedata
from pathlib import Path

import yaml

from libs.platform import PROJECT_ROOT
from libs.platform.env import HF_CACHE, job_path, load_json, save_json

VENV = PROJECT_ROOT / "models" / "venvs" / "whisper"
PY = VENV / "bin" / "python"
WORKER = Path(__file__).with_name("align_worker.py")
PACKAGE = "faster-whisper"
MIN_MATCH = 0.5            # share of narration syllables Whisper must confirm before its times are trusted


def cfg() -> dict:
    try:
        c = (yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}).get("align") or {}
    except OSError:
        c = {}
    return {"enabled": c.get("enabled", True), "model": c.get("model", "small"), "device": c.get("device", "cpu"),
            "compute_type": c.get("compute_type", "int8"), "language": c.get("language", "vi")}


def _env() -> dict:
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    env.setdefault("HF_HUB_CACHE", str(HF_CACHE))
    env.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")
    return env


def model_dir(model: str) -> Path:
    return Path(_env()["HF_HUB_CACHE"]) / f"models--Systran--faster-whisper-{model}"


def installed() -> bool:
    return PY.is_file() and subprocess.run([str(PY), "-c", "import faster_whisper"], capture_output=True).returncode == 0


def ready() -> bool:
    """Whisper can be used now (venv + model on disk, not switched off)."""
    if os.environ.get("STUDIO_ALIGN") == "0" or not cfg()["enabled"]:
        return False
    m = model_dir(cfg()["model"])
    return installed() and any(m.glob("snapshots/*/model.bin"))


def uses_gpu() -> bool:
    """Whisper will run on the GPU (config align.device: cuda) — the step that runs it must hold services/orchestrator/gpu.py's lock
    like assets / render (a 6 GB card cannot hold Whisper beside an image model or ACE-Step)."""
    return str(cfg()["device"]).lower().startswith("cuda") and ready()


def install() -> None:
    """venv + faster-whisper + model (one time; ~150 MB packages + the model, `small` ≈ 480 MB)."""
    uv = shutil.which("uv") or "uv"
    if not installed():
        print(f"  ⤓ Cài {PACKAGE} vào {VENV} (1 lần)…", flush=True)
        subprocess.run([uv, "venv", "--python", "3.11", str(VENV)], check=True, env=_env())
        subprocess.run([uv, "pip", "install", "--python", str(PY), PACKAGE], check=True, env=_env())
    model = cfg()["model"]
    if not any(model_dir(model).glob("snapshots/*/model.bin")):
        print(f"  ⤓ Tải model Whisper “{model}” vào {Path(_env()['HF_HUB_CACHE'])} (1 lần)…", flush=True)
        subprocess.run([str(PY), str(WORKER), "--download", model], check=True, env=_env())


# ---------- matching (pure, tested without Whisper) ----------
def syllables(text: str) -> list[str]:
    t = unicodedata.normalize("NFC", text).lower()
    return [w for w in re.findall(r"[\w%]+(?:['’][\w%]+)*", t) if w]     # English: don't = 1 word (ADR-0062)


def narration_times(narration: str, heard: list[dict], duration: float) -> tuple[list[dict], float]:
    """Each narration syllable with (start, end) from the heard words → ([{w, start, end, heard}], matched share)."""
    narr = syllables(narration)
    hs: list[tuple[str, float, float]] = []
    for h in heard:                                   # a heard "word" may hold several syllables: split its time
        parts = syllables(h["w"])
        if not parts:
            continue
        step = (h["end"] - h["start"]) / len(parts)
        hs += [(p, h["start"] + i * step, h["start"] + (i + 1) * step) for i, p in enumerate(parts)]
    times: list[list | None] = [None] * len(narr)
    sm = difflib.SequenceMatcher(a=narr, b=[x[0] for x in hs], autojunk=False)
    for blk in sm.get_matching_blocks():
        for k in range(blk.size):
            _, s, e = hs[blk.b + k]
            times[blk.a + k] = [s, e]
    matched = sum(1 for t in times if t) / len(narr) if narr else 0.0
    # spread unmatched syllables evenly between the matched neighbours (or the section edges)
    i = 0
    while i < len(narr):
        if times[i]:
            i += 1
            continue
        j = i
        while j < len(narr) and not times[j]:
            j += 1
        a = times[i - 1][1] if i > 0 else 0.0
        b = times[j][0] if j < len(narr) else max(a, duration)
        step = max(0.0, b - a) / (j - i)
        for k in range(i, j):
            times[k] = [a + (k - i) * step, a + (k - i + 1) * step]
        i = j
    return ([{"w": w, "start": round(t[0], 3), "end": round(t[1], 3)} for w, t in zip(narr, times)], round(matched, 3))


def chunk_starts(chunks: list[str], narration: str, words: list[dict]) -> list[float]:
    """Start time (in the section) of each subtitle chunk: chunk words matched onto narration syllables.
    Chunks come from subtitle_text (digits) — "10%" has no syllable of its own, its neighbours anchor it."""
    narr = [w["w"] for w in words]
    sub: list[str] = []
    first: list[int] = []
    for c in chunks:
        first.append(len(sub))
        sub += syllables(c) or ["·"]
    # subtitle token k → narration index (anchors from matching, linear between them)
    idx: list[float | None] = [None] * len(sub)
    for blk in difflib.SequenceMatcher(a=sub, b=narr, autojunk=False).get_matching_blocks():
        for k in range(blk.size):
            idx[blk.a + k] = float(blk.b + k)
    anchors = [(k, v) for k, v in enumerate(idx) if v is not None]
    if not anchors or not narr:
        return []
    anchors = [(-1, -1.0)] + anchors + [(len(sub), float(len(narr)))]
    for k in range(len(sub)):
        if idx[k] is None:
            (k0, v0), (k1, v1) = next((p, q) for p, q in zip(anchors, anchors[1:]) if p[0] < k < q[0])
            idx[k] = v0 + (v1 - v0) * (k - k0) / (k1 - k0)
    out = []
    for f in first:
        n = min(len(narr) - 1, max(0, int(round(idx[f]))))
        out.append(words[n]["start"])
    for a in range(1, len(out)):                      # never go back in time
        out[a] = max(out[a], out[a - 1])
    return out


# ---------- job ----------
def _key(t: dict, wav: Path) -> str:
    st = wav.stat()
    return f"{t.get('hash', '')}:{st.st_size}:{st.st_mtime_ns}"


def words_file(job: Path) -> Path:
    return job / "assets" / "voice" / "words.json"


def fresh_words(job: Path) -> dict[str, dict]:
    """{section_id: {words, matched}} for sections whose voice file is the one Whisper heard; trusted ones only."""
    f, t_f = words_file(job), job / "assets" / "voice" / "timings.json"
    if not f.is_file() or not t_f.is_file():
        return {}
    data = load_json(f).get("sections", {})
    out = {}
    for t in load_json(t_f)["sections"]:
        wav = job / t["file"]
        d = data.get(t["section_id"])
        if d and wav.is_file() and d.get("key") == _key(t, wav) and d.get("matched", 0) >= MIN_MATCH:
            out[t["section_id"]] = d
    return out


def align(job_id: str, force: bool = False, runner=subprocess.run) -> dict:
    job = job_path(job_id)
    script = {s["id"]: s for s in load_json(job / "script.json")["sections"]}
    timings = load_json(job / "assets" / "voice" / "timings.json")["sections"]
    f = words_file(job)
    old = load_json(f).get("sections", {}) if f.is_file() and not force else {}
    todo = [t for t in timings if (job / t["file"]).is_file() and old.get(t["section_id"], {}).get("key") != _key(t, job / t["file"])]
    c = cfg()
    if todo:
        from libs.common.script_timing import brief_language
        brief = load_json(job / "brief.json") if (job / "brief.json").is_file() else {}
        lang = "en" if brief_language(brief) == "en" else c["language"]     # English video (ADR-0049): brief.language
        req = {"model": c["model"], "device": c["device"], "compute_type": c["compute_type"], "language": lang,
               "items": [{"id": t["section_id"], "file": str(job / t["file"]), "prompt": script.get(t["section_id"], {}).get("narration", "")}
                         for t in todo]}
        r = runner([str(PY), str(WORKER)], input=json.dumps(req, ensure_ascii=False), capture_output=True, text=True, env=_env())
        if r.returncode != 0:
            raise RuntimeError(f"Whisper lỗi: {(r.stderr or '')[-800:]}")
        heard = json.loads(r.stdout)
        for t in todo:
            words, matched = narration_times(script.get(t["section_id"], {}).get("narration", ""), heard.get(t["section_id"], []),
                                             float(t["duration_s"]))
            old[t["section_id"]] = {"key": _key(t, job / t["file"]), "matched": matched, "words": words}
    keep = {t["section_id"] for t in timings}
    data = {"model": f"faster-whisper-{c['model']}", "sections": {k: v for k, v in old.items() if k in keep}}
    save_json(f, data)
    return {"aligned": [t["section_id"] for t in todo], "low": [k for k, v in data["sections"].items() if v["matched"] < MIN_MATCH]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Phụ đề khớp từng từ bằng Whisper")
    ap.add_argument("job_id", nargs="?")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--install", action="store_true")
    ap.add_argument("--status", action="store_true")
    args = ap.parse_args(argv)
    if args.install:
        install()
        print(f"✅ Whisper sẵn sàng ({cfg()['model']})" if ready() else "⚠ Whisper chưa sẵn sàng")
        return 0 if ready() else 1
    if args.status or not args.job_id:
        print("✅ sẵn sàng" if ready() else f"✘ chưa có (cài: uv run python -m services.media.align --install) · venv {VENV}")
        return 0 if ready() else 1
    if not ready():
        print("⚠ Whisper chưa cài — phụ đề dùng ước lượng theo âm tiết. Cài: uv run python -m services.media.align --install")
        return 1
    r = align(args.job_id, args.force)
    print(f"✅ words.json · khớp lại {len(r['aligned'])} đoạn" + (f" · ⚠ nghe kém (dùng ước lượng): {', '.join(r['low'])}" if r["low"] else ""))
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("align", main))
