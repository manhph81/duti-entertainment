"""Edit stage: build edit_decisions.json from REAL voice timings.

  uv run python -m services.media.edit 0001

- Sections are laid end to end using assets/voice/timings.json (+ a short gap).
- Scenes of a section share the section's real span; clips are contiguous (no black).
- Subtitles: each section's subtitle_text is cut into short chunks, timed by the REAL spoken words when Whisper heard
  the voice (services/media/align.py → assets/voice/words.json), else by syllables (estimate).
- Headlines: each section's on_screen_text (skipped while a text card is on screen).
"""

from __future__ import annotations

import argparse
import re
import subprocess

from libs.platform import result
from libs.common import ports                      # checkpoint writes: orchestrator (ADR-0018)
from libs.platform.env import job_path, load_json, save_json
from libs.contracts.schemas import validate
from libs.common.script_timing import count_syllables
from libs.platform import artifacts

GAP_S = 0.25          # pause between sections (matches the estimate used for the script)
TAIL_S = 0.8          # hold the last frame after the CTA
MIN_GAP_S = 0.08      # the real voice is longer than the script's estimate → pauses shrink down to these
MIN_TAIL_S = 0.3      #   so the video stays inside the brief's ±10 % (compose QA): job 0009 66.8 s → 65.8 s
MAX_TAIL_S = 2.5      # too SHORT (job 0014: voice 51.0 s → 53.87 s < 54 s): hold the last frame longer first,
MAX_GAP_S = 0.45      #   then a little more pause between sections
FIT_MARGIN_S = 0.2
DURATION_TOLERANCE = 0.10   # = services/media/compose.py
MAX_WORDS = 6         # words per subtitle chunk
MUSIC_GAIN_DB = -12.0


def chunk_text(text: str, max_words: int = MAX_WORDS) -> list[str]:
    """Split on punctuation first, then into pieces of at most max_words words."""
    chunks: list[str] = []
    for part in re.split(r"(?<=[,.:!?;])\s+", text.strip()):
        words = part.split()
        if not words:
            continue
        n = max(1, -(-len(words) // max_words))           # ceil
        size = -(-len(words) // n)                         # balanced chunk size
        pieces = [words[i:i + size] for i in range(0, len(words), size)]
        # don't end a line on a word that binds to the next one ("có | thể", "của | bạn")
        for k in range(len(pieces) - 1):
            while len(pieces[k]) > 1 and pieces[k][-1].lower() in _WEAK_END:
                pieces[k + 1].insert(0, pieces[k].pop())
        chunks += [" ".join(pc) for pc in pieces if pc]
    return chunks


_WEAK_END = {"có", "của", "là", "như", "đã", "vẫn", "với", "cho", "và", "để", "không", "những", "các", "một",
             "được", "bị", "rất", "hơn", "đến", "từ", "trong", "khi", "thì", "mà", "lúc", "người", "bạn", "sự", "thứ", "bài", "kiểm", "nồng", "đồng", "sinh", "máy", "chu", "giấc", "cơ", "xử", "nhà"}


def _weight(chunk: str) -> int:
    # digits are spoken as several syllables ("0,05%" ≈ 7); count each digit group as 2
    return max(1, count_syllables(re.sub(r"[0-9][0-9,.%]*", "x x", chunk)))


def time_chunks(chunks: list[str], start: float, end: float) -> list[tuple[str, float, float]]:
    weights = [_weight(c) for c in chunks]
    total, t, out = sum(weights), start, []
    for c, w in zip(chunks, weights):
        dur = (end - start) * w / total
        out.append((c, round(t, 3), round(t + dur, 3)))
        t += dur
    return out


def highlights_for(chunk: str, words: list[str]) -> list[str]:
    hits = [w for w in words if w and w.lower() in chunk.lower()]
    hits += re.findall(r"[0-9][0-9,.%]*", chunk)
    return sorted(set(hits), key=hits.index)


def fit_pauses(voice_s: float, n_sections: int, target_s: float | None) -> tuple[float, float]:
    """(gap, tail): the normal pauses, shrunk (never below MIN_*) when voice + pauses would pass target + 10 %, or
    stretched (tail first, never above MAX_*) when they would stay under target − 10 % (compose QA ±10 %)."""
    gap, tail = GAP_S, TAIL_S
    if not target_s or n_sections < 1:
        return gap, tail
    lo = target_s * (1 - DURATION_TOLERANCE) + FIT_MARGIN_S
    short = lo - (voice_s + gap * (n_sections - 1) + tail)
    if short > 0:
        add_tail = min(short, MAX_TAIL_S - TAIL_S)
        tail, short = TAIL_S + add_tail, short - add_tail
        if short > 0 and n_sections > 1:
            gap = min(MAX_GAP_S, GAP_S + short / (n_sections - 1))
        return round(gap, 3), round(tail, 3)
    hi = target_s * (1 + DURATION_TOLERANCE) - FIT_MARGIN_S
    over = voice_s + gap * (n_sections - 1) + tail - hi
    room_gap, room_tail = (GAP_S - MIN_GAP_S) * (n_sections - 1), TAIL_S - MIN_TAIL_S
    if over <= 0 or room_gap + room_tail <= 0:
        return gap, tail
    k = min(1.0, over / (room_gap + room_tail))                   # shrink gaps and tail by the same share
    return round(GAP_S - k * (GAP_S - MIN_GAP_S), 3), round(TAIL_S - k * room_tail, 3)


def build(job_id: str) -> dict:
    job = job_path(job_id)
    script = load_json(job / "script.json")
    plan = load_json(job / "scene_plan.json")
    manifest = load_json(job / "asset_manifest.json")
    timings = {t["section_id"]: t for t in manifest["voice"]["sections"]}
    files = {s["scene_id"]: s.get("file") for s in manifest["scenes"]}
    brief_f = job / "brief.json"
    target = load_json(brief_f).get("duration_s") if brief_f.is_file() else None
    voice_s = sum(timings[sec["id"]]["duration_s"] for sec in script["sections"])
    gap_s, tail_s = fit_pauses(voice_s, len(script["sections"]), target)

    voice, spans, t = [], {}, 0.0
    for i, sec in enumerate(script["sections"]):
        dur = timings[sec["id"]]["duration_s"]
        voice.append({"section_id": sec["id"], "file": timings[sec["id"]]["file"], "start_s": round(t, 3), "duration_s": dur})
        spans[sec["id"]] = (t, t + dur)
        t += dur + (gap_s if i < len(script["sections"]) - 1 else tail_s)
    total = round(t, 3)

    # clips: scenes of a section split its span; extend each to the next clip's start
    clips = []
    for sec in script["sections"]:
        scenes = [s for s in plan["scenes"] if s["section_id"] == sec["id"]]
        a, b = spans[sec["id"]]
        step = (b - a) / len(scenes)
        for k, sc in enumerate(scenes):
            clip = {"scene_id": sc["id"], "visual_type": sc["visual_type"], "file": files.get(sc["id"]),
                    "start_s": round(a + k * step, 3), "end_s": round(a + (k + 1) * step, 3),
                    "motion": sc.get("motion", "none")}
            if sc["visual_type"] == "text_card":
                big = (sc.get("highlight_words") or [sec.get("on_screen_text", "")])[0]
                clip["card_big"] = big
                clip["card_small"] = re.sub(r"\s+", " ", sec.get("on_screen_text", "").replace(big, "")).strip(" ≈~-")
            clips.append(clip)
    clips[0]["start_s"] = 0.0
    for prev, nxt in zip(clips, clips[1:]):
        prev["end_s"] = nxt["start_s"]
    clips[-1]["end_s"] = total

    # word-level timing: Whisper listens to the voice (only sections whose voice changed); missing → estimate
    from services.media import align as aligner
    align_note = ""
    if aligner.ready():
        try:
            aligner.align(job_id)
        except Exception as exc:                          # never block the edit: the estimate still works
            align_note = f" (Whisper lỗi: {str(exc)[:120]})"
    heard = aligner.fresh_words(job)
    by_words = 0

    subtitles, headlines = [], []
    hl_words = {}
    for sc in plan["scenes"]:
        hl_words.setdefault(sc["section_id"], []).extend(sc.get("highlight_words", []))
    for sec in script["sections"]:
        a, b = spans[sec["id"]]
        chunks = chunk_text(sec.get("subtitle_text") or sec["narration"])
        timed = time_chunks(chunks, a, b)
        starts = aligner.chunk_starts(chunks, sec["narration"], heard[sec["id"]]["words"]) if sec["id"] in heard else []
        if len(starts) == len(chunks) and chunks:
            abs_s = [min(b, a + x) for x in starts] + [b]
            # each line stays inside its section (never runs into the pause / next section); ≥ 0.15 s when there is room
            timed = [(c, round(min(abs_s[i], b - 0.15), 3), round(min(b, max(abs_s[i + 1], abs_s[i] + 0.15)), 3))
                     for i, c in enumerate(chunks)]
            by_words += 1
        for text, s, e in timed:
            subtitles.append({"text": text, "start_s": s, "end_s": e, "highlight": highlights_for(text, hl_words.get(sec["id"], []))})
        if sec.get("on_screen_text"):
            # hide headline while this section's text card is showing
            cards = [c for c in clips if c["visual_type"] == "text_card" and a <= c["start_s"] < b]
            start = cards[-1]["end_s"] if cards else a
            if start < b:
                headlines.append({"text": sec["on_screen_text"], "start_s": round(start, 3), "end_s": round(b, 3)})

    # sound effects at the cuts (services/media/sfx.py): whoosh between sections, swish between scenes, pop on number cards
    from services.media import sfx
    section_of = {sc["id"]: sc["section_id"] for sc in plan["scenes"]}
    try:
        effects = sfx.place(job, sfx.plan(clips, section_of, total))
    except (OSError, subprocess.CalledProcessError, SystemExit) as exc:   # no ffmpeg / bad file: the video still renders
        effects, sfx_note = [], f"Tiếng động: bỏ qua ({str(exc)[:100]})"
    else:
        counts = {k: sum(e["kind"] == k for e in effects) for k in sfx.KINDS}
        sfx_note = ("Tiếng động: " + " · ".join(f"{n} {k}" for k, n in counts.items() if n)) if effects else "Tiếng động: tắt / không có chỗ cắt"

    music = None
    if manifest.get("music"):
        music = {"file": manifest["music"]["file"], "gain_db": MUSIC_GAIN_DB, "fade_out_s": 2.0}

    edit = {"job_id": job_id, "fps": 30, "width": 1080, "height": 1920, "duration_s": total,
            "voice": voice, "clips": clips, "subtitles": subtitles, "headlines": headlines, "music": music,
            "sfx": [{k: e[k] for k in ("kind", "file", "start_s", "gain_db")} for e in effects],
            "notes": [f"Thời lượng thật {total:.2f}s (giọng {manifest['voice']['total_voice_s']}s + nghỉ {gap_s}s/đoạn + đuôi {tail_s}s)"
                      + (f" — nghỉ rút từ {GAP_S}s / {TAIL_S}s để vừa {target}s ±10 %" if (gap_s, tail_s) != (GAP_S, TAIL_S) else ""),
                      f"Phụ đề: khớp từng từ (Whisper) {by_words}/{len(script['sections'])} đoạn" if by_words
                      else "Phụ đề: ước lượng theo âm tiết (chưa có Whisper — ./run.sh tự cài)" + align_note,
                      sfx_note]}
    artifacts.store().write_json(job_id, "edit_decisions.json", edit, schema="edit_decisions")
    return edit


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("job_id")
    args = ap.parse_args(argv)
    edit = build(args.job_id)
    missing = [c["scene_id"] for c in edit["clips"] if c["visual_type"] != "text_card" and not c["file"]]
    ports.orchestrator().checkpoint_write(args.job_id, "edit", "completed" if not missing else "in_progress",
                     artifacts={"edit_decisions": "edit_decisions.json"},
                     notes=f"{edit['duration_s']}s · {len(edit['clips'])} clips · {len(edit['subtitles'])} subtitles")
    print(f"▶ edit_decisions.json · {edit['duration_s']:.2f}s · {len(edit['clips'])} clip · "
          f"{len(edit['subtitles'])} dòng phụ đề · {len(edit['headlines'])} tiêu đề")
    result.wrote("edit_decisions.json")
    result.data(duration_s=edit["duration_s"], clips=len(edit["clips"]), subtitles=len(edit["subtitles"]), notes=edit["notes"])
    if missing:
        print(f"⚠ Thiếu file cho cảnh: {', '.join(missing)}")
        result.fail("missing_input", f"Thiếu file cho cảnh: {', '.join(missing)}")
        return 1
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("edit", main))
