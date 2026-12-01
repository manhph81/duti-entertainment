"""Lồng tiếng truyện (ADR-0059, pipelines/story-dub.yaml): the steps of a story-dub job the runner runs itself.

  uv run python -m services.media.dub source <job> [--model demucs_ft]   # video + its sound without the voice → assets/source/
  uv run python -m services.media.dub lines <job> [--force]              # story.md → script.json + lines.json, word for word
  uv run python -m services.media.dub align <job>                        # Whisper → assets/voice/words.json (or the estimate)
  uv run python -m services.media.dub render <job>                       # video + karaoke + mix → final.mp4 (services/media/dub_render.py)
  ./scripts/dub.sh voices <job>                                          # the voices: services/media/tts.py as it is (VieNeu / Kokoro)

source  The video comes from the Tách beat tab (services/beat): brief.dub.beat_id, or the song of brief.dub.video_id
        (BeatPort beat_add_link: the same video twice is the same song). What it lacks is made by its own command
        (./scripts/beat.sh fetch <id> --video · split <id> --model …: minutes, the GPU — the runner holds gpu-lock for
        the step); what it has is read through the beat read side (libs/contracts/beats.py), then COPIED into the job
        (assets/source/video.mp4, bed.wav, removed.mp3): the job keeps everything it was made from. Same song + same
        separation already copied → nothing to do.
lines   story.md (already cleaned by libs/contracts/dub.clean_story) → paragraphs → sentences → pieces of at most
        MAX_SYL syllables (cut at a comma, then evenly by words); a quote is not cut at its inner dots while it fits.
        One section per piece: subtitle_text = the story's words as written, narration = the same with numbers spelled
        out ("2 giờ" → "hai giờ"). Nothing is rewritten: the joined subtitle_text is the story (checked). lines.json
        says the paragraph of each section and the pause after it. A script.json edited by a person (its sha differs
        from what this step wrote) is kept while the story is the same.
align   services/media/align.py as it is (Whisper); not installed → an empty words.json and the render places the
        syllables by estimate (said in its notes).
"""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
import re
import shutil
import subprocess
from pathlib import Path

from libs.common.script_timing import count_units
from libs.contracts import beats, dub as contract
from libs.contracts.studio_config import speaking_rate
from libs.platform import PROJECT_ROOT, artifacts
from libs.platform.env import ffprobe

STEPS = ("source", "lines", "align", "render")
MAX_SYL = 45                  # a TTS piece: VieNeu reads a long sentence worse (ADR-0059 §2)
MAX_WORDS = 30                # an English piece (ADR-0062): words, not syllables
SRC = Path("assets") / "source"
LINES = "lines.json"
BEAT_SH = PROJECT_ROOT / "scripts" / "beat.sh"


class DubError(ValueError):
    """Bad job / source state — shown to the person as it is."""


def _now() -> str:
    return dt.datetime.now().astimezone().isoformat(timespec="seconds")


def _sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _brief(job: str) -> dict:
    brief = artifacts.store().read_json(job, "brief.json", default=None)
    if not contract.is_dub(brief):
        raise DubError(f"Job {job} không phải job lồng tiếng truyện (brief.pipeline = {contract.PIPELINE})")
    return brief


# ---------------------------------------------------------------- source
def _run_beat(argv: list[str]) -> None:
    """One command of the Tách beat tab (its own CLI: download / separate), its output shown as it goes."""
    print("▶ " + " ".join(argv[1:]), flush=True)
    p = subprocess.run([str(BEAT_SH), *argv], check=False)
    if p.returncode != 0:
        raise DubError(f"Tách beat lỗi (beat.sh {' '.join(argv)}, mã {p.returncode}) — xem log phía trên")


def _song(dub: dict) -> str:
    """The Tách beat song of the job: brief.dub.beat_id, or the one of its YouTube video (made once)."""
    if dub.get("beat_id"):
        return str(dub["beat_id"])
    from libs.common import ports
    try:
        return ports.beat().beat_add_link(dub.get("video_id") or dub["url"])["id"]
    except ValueError as exc:                                  # BeatError: the link
        raise DubError(str(exc)) from exc


def _active(data: dict) -> dict:
    res = data.get("result") or {}
    key = next((k for k, v in beats.SEPARATORS.items() if v["model"] == res.get("model")), res.get("key") or "")
    return {"key": key, **({"label": res["label"]} if res.get("label") else {}), **({"at": res["at"]} if res.get("at") else {})}


def _copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    tmp = dst.with_name(f".{dst.name}.tmp")
    shutil.copyfile(src, tmp)
    os.replace(tmp, dst)


def source(job: str, model: str | None = None, run_beat=_run_beat) -> dict:
    """→ source.json (written, validated). Makes what the song lacks (video, separation with `model`), copies it in.
    Music from the library (ADR-0061): the video only — its sound is not used, so nothing is separated."""
    brief = _brief(job)
    d = brief["dub"]
    library = contract.music_kind(brief) == "library"
    if library and model:
        raise DubError("Nhạc nền là nhạc thư viện — tiếng của video không dùng, không cần tách lời")
    bid = _song(d)
    try:
        folder, data = beats.folder(bid), beats.read(bid)
    except beats.BeatError as exc:
        raise DubError(f"{exc} (Tách beat)") from exc
    if model and model not in beats.SEPARATORS:
        raise DubError(f"Model tách {model!r} không có — chọn: {', '.join(beats.SEPARATORS)}")
    if not (folder / "video.mp4").is_file():
        if data["source"].get("kind") not in ("youtube", "facebook"):
            raise DubError(f"Bài Tách beat {bid} không có video (bài tải lên từ file) — chọn link YouTube / Facebook Reel hoặc bài có video")
        run_beat(["fetch", bid, "--video"])
    data = beats.read(bid)
    if not library and (not (folder / "beat.wav").is_file() or (model and _active(data)["key"] != model)):
        run_beat(["split", bid, "--model", model or beats.DEFAULT_SEP])
        data = beats.read(bid)
    needs = ("video.mp4",) if library else ("video.mp4", "beat.wav")
    for need in needs:
        if not (folder / need).is_file():
            raise DubError(f"Bài Tách beat {bid} vẫn thiếu {need} sau khi tải / tách")
    sep = None if library else _active(data)
    kind = "library" if library else "video"
    st = artifacts.store()
    old = st.read_json(job, "source.json", default=None)
    jdir = st.local_path(job)
    mine = ("video.mp4",) if library else ("video.mp4", "bed.wav")
    same = (old and old.get("beat_id") == bid and old.get("music", "video") == kind and old.get("separator") == sep
            and all((jdir / SRC / f).is_file() for f in mine))
    if same:
        print(f"✔ đã có video{'' if library else ' + tiếng đã tách'} của bài {bid}" + (f" ({sep['key']})" if sep else "")
              + " — không chép lại", flush=True)
        return old
    _copy(folder / "video.mp4", jdir / SRC / "video.mp4")
    v = ffprobe(jdir / SRC / "video.mp4")
    out = {"beat_id": bid, "title": str(data.get("title") or bid)[:200], "music": kind,
           "video": {"file": "assets/source/video.mp4", "duration_s": float(v.get("duration") or 0),
                     **{k: v[k] for k in ("width", "height", "fps") if k in v}}, "made_at": _now()}
    if library:
        for f in ("bed.wav", "removed.mp3"):                  # a separation of before: not this job's sound any more
            (jdir / SRC / f).unlink(missing_ok=True)
    else:
        _copy(folder / "beat.wav", jdir / SRC / "bed.wav")
        if (folder / "removed.mp3").is_file():
            _copy(folder / "removed.mp3", jdir / SRC / "removed.mp3")
        b = ffprobe(jdir / SRC / "bed.wav")
        out["separator"] = sep
        out["bed"] = {"file": "assets/source/bed.wav", "duration_s": float(b.get("duration") or 0)}
        if (jdir / SRC / "removed.mp3").is_file():
            out["removed"] = "assets/source/removed.mp3"
        if abs(out["video"]["duration_s"] - out["bed"]["duration_s"]) > 0.5:
            print(f"⚠ video {out['video']['duration_s']:.1f} s, tiếng đã tách {out['bed']['duration_s']:.1f} s — lệch > 0,5 s", flush=True)
    if data["source"].get("video_id"):
        out["video_id"] = data["source"]["video_id"]
    if data["source"].get("url") or out.get("video_id"):
        out["url"] = data["source"].get("url") or f"https://www.youtube.com/watch?v={out['video_id']}"
    out["licence"] = d["licence"]
    st.write_json(job, "source.json", out, schema="source")
    print(f"✅ Nguồn: {out['title']} · {out['video']['duration_s'] / 60:.1f} phút · "
          + ("nhạc thư viện (không tách lời)" if library else f"tách bằng {sep.get('label') or sep['key']}"), flush=True)
    return out


# ---------------------------------------------------------------- lines
_NUM = re.compile(r"\d+(?:[.,]\d+)*%?")
_OPEN, _CLOSE = "\"“", "\"”"


def spoken_text(text: str, language: str = "vi") -> str:
    """The words the voice reads: numbers spelled out (2 giờ → hai giờ, 3,5% → ba phẩy năm phần trăm; English, ADR-0062:
    3.5% → three point five percent); the rest as is."""
    from services.media.viseme import spell_en, spoken
    if language == "en":
        return spell_en(text)
    return _NUM.sub(lambda m: " ".join(spoken(m.group(0))), text)


def _max(language: str) -> int:
    return MAX_WORDS if language == "en" else MAX_SYL


def _sentences(par: str, language: str = "vi") -> list[str]:
    """A paragraph → sentences, cut after . ! ? … (and a closing quote / bracket after them) — not inside a quote that
    is still open, unless the quote has grown longer than MAX_SYL syllables."""
    out, cur, quote = [], "", False
    i = 0
    while i < len(par):
        ch = par[i]
        cur += ch
        if ch in "“":
            quote = True
        elif ch in "”":
            quote = False
        elif ch == '"':
            quote = not quote
        if ch in ".!?…":
            while i + 1 < len(par) and par[i + 1] in ".!?…\"”’)":
                i += 1
                cur += par[i]
                if par[i] in "\"”":
                    quote = False if par[i] == "”" else not quote
            at_end = i + 1 >= len(par) or par[i + 1].isspace()
            if at_end and (not quote or count_units(cur, language) > _max(language)):
                out.append(cur.strip())
                cur = ""
        i += 1
    if cur.strip():
        out.append(cur.strip())
    return [s for s in out if s]


def _pieces(sentence: str, language: str = "vi") -> list[str]:
    """A sentence of at most MAX_SYL syllables (English: MAX_WORDS words) stays whole; a longer one is cut after commas /
    ; / : into pieces that fit, and a clause still too long evenly by words."""
    def units(t: str) -> int:
        return count_units(t, language)
    top = _max(language)
    if units(sentence) <= top:
        return [sentence]
    clauses = [c for c in re.split(r"(?<=[,;:])\s+", sentence) if c]
    out, cur = [], ""
    for c in clauses:
        if units(c) > top:
            if cur:
                out.append(cur)
                cur = ""
            words = c.split()
            n = -(-units(c) // top)                                # pieces needed
            size = -(-len(words) // n)
            out += [" ".join(words[k:k + size]) for k in range(0, len(words), size)]
            continue
        joined = f"{cur} {c}".strip()
        if cur and units(joined) > top:
            out.append(cur)
            cur = c
        else:
            cur = joined
    if cur:
        out.append(cur)
    return out


def split_story(story: str, language: str = "vi") -> list[dict]:
    """story.md → [{id, para, text, syllables, pause_after_s}] in order; text is the story's own words. English
    (ADR-0062): "syllables" counts words (the unit the voice rate is measured in)."""
    out = []
    paras = contract.paragraphs(story)
    for p, par in enumerate(paras, 1):
        pieces = [piece for s in _sentences(" ".join(par.split()), language) for piece in _pieces(s, language)]
        for k, text in enumerate(pieces, 1):
            last = k == len(pieces)
            out.append({"id": f"p{p:02d}-{k:02d}", "para": p, "text": text, "syllables": max(1, count_units(text, language)),
                        "pause_after_s": 0.0 if last and p == len(paras) else
                        contract.PARAGRAPH_PAUSE_S if last else contract.SENTENCE_PAUSE_S})
    return out


def _words(text: str) -> str:
    return " ".join(text.split())


def lines(job: str, force: bool = False) -> dict:
    """→ script.json (+ lines.json). Keeps a script.json a person edited, while story.md is the same."""
    brief = _brief(job)
    st = artifacts.store()
    raw = st.read_text(job, contract.STORY_FILE) if st.exists(job, contract.STORY_FILE) else None
    if raw is None:
        raise DubError(f"Job {job} chưa có {contract.STORY_FILE}")
    story = contract.clean_story(raw)
    story_sha = _sha(story)
    old = st.read_json(job, LINES, default=None)
    if old and not force and old.get("story_sha") == story_sha and st.exists(job, "script.json"):
        cur = st.read_json(job, "script.json")
        edited = old.get("script_sha") and _sha(json.dumps(cur, ensure_ascii=False, sort_keys=True)) != old["script_sha"]
        print(f"✔ {contract.STORY_FILE} không đổi — giữ script.json" + (" (đã sửa tay)" if edited else ""), flush=True)
        return cur
    language = "en" if brief.get("language") == "en" else "vi"
    pieces = split_story(story, language)
    if _words(" ".join(x["text"] for x in pieces)) != _words(" ".join(contract.paragraphs(story))):
        raise DubError("Chia câu làm mất / lặp chữ của truyện — báo lỗi này cho người làm studio")   # never: guard
    rate = speaking_rate(language=language)
    t, sections = 0.0, []
    for n, x in enumerate(pieces):
        dur = round(x["syllables"] / rate, 2)
        sec = {"id": x["id"], "kind": "hook" if n == 0 else "value", "start_s": round(t, 2),
               "end_s": round(t + max(dur, 0.3), 2), "narration": spoken_text(x["text"], language), "subtitle_text": x["text"]}
        sections.append(sec)
        t = sec["end_s"] + x["pause_after_s"]
    script = {"title": brief["topic"], "duration_s": round(max(t, 0.1), 2),
              "voice_direction": "Kể chuyện chậm rãi, giàu cảm xúc; nghỉ ngắn sau mỗi câu, nghỉ dài hơn giữa các đoạn",
              "sections": sections}
    st.write_json(job, "script.json", script, schema="script")
    script_sha = _sha(json.dumps(st.read_json(job, "script.json"), ensure_ascii=False, sort_keys=True))
    st.write_json(job, LINES, {"story_sha": story_sha, "script_sha": script_sha,
                               "lines": [{k: x[k] for k in ("id", "para", "syllables", "pause_after_s")} for x in pieces]},
                  schema="dub_lines")
    longest = max(x["syllables"] for x in pieces)
    print(f"✅ {len(sections)} câu · {len(contract.paragraphs(story))} đoạn · ≈ {script['duration_s'] / 60:.1f} phút giọng"
          f" · câu dài nhất {longest} {'từ' if language == 'en' else 'âm tiết'}", flush=True)
    return script


# ---------------------------------------------------------------- align
def align(job: str) -> dict:
    """Whisper on every voice section (services/media/align.py); not installed → an empty words.json (estimate)."""
    _brief(job)
    from services.media import align as A
    st = artifacts.store()
    if not A.ready():
        st.write_json(job, "assets/voice/words.json", {"model": "estimate", "sections": {}})
        print("⚠ Whisper chưa cài — phụ đề karaoke đặt chữ theo ước lượng âm tiết. Cài: uv run python -m services.media.align --install",
              flush=True)
        return {"aligned": [], "estimate": True}
    r = A.align(job)
    print(f"✅ words.json · khớp lại {len(r['aligned'])} đoạn" + (f" · ⚠ nghe kém (ước lượng): {', '.join(r['low'])}" if r["low"] else ""),
          flush=True)
    return r


# ---------------------------------------------------------------- CLI
def _render_error():
    from services.media.dub_render import RenderError
    return RenderError


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="dub", description="Lồng tiếng truyện (ADR-0059)")
    ap.add_argument("step", choices=STEPS)
    ap.add_argument("job")
    ap.add_argument("--model", choices=list(beats.SEPARATORS), help="source: model tách lời (mặc định: bản đang dùng / Demucs)")
    ap.add_argument("--force", action="store_true", help="lines: chia lại từ story.md (bỏ bản đã sửa tay)")
    a = ap.parse_args(argv)
    from libs.platform import result
    try:
        if a.step == "source":
            out = source(a.job, a.model)
            result.data(beat_id=out["beat_id"], video_s=out["video"]["duration_s"], music=out.get("music", "video"),
                        separator=(out.get("separator") or {}).get("key"))      # library music: nothing separated (ADR-0061)
            result.wrote("source.json")
        elif a.step == "lines":
            out = lines(a.job, a.force)
            result.data(sections=len(out["sections"]), voice_s=out["duration_s"])
            result.wrote("script.json")
        elif a.step == "align":
            out = align(a.job)
            result.data(aligned=len(out.get("aligned", [])), estimate=bool(out.get("estimate")))
            result.wrote("assets/voice/words.json")
        else:
            from services.media import dub_render
            rep = dub_render.render(a.job)
            result.data(passed=rep["passed"], duration_s=rep["duration_s"])
            result.wrote("final.mp4")
            result.wrote("render_report.json")
            if not rep["passed"]:
                bad = "; ".join(f"{c['name']}: {c['value']}" for c in rep["checks"] if not c["pass"])
                print(f"✘ QA video chưa đạt: {bad}")
                return 1
            print(f"✅ final.mp4 · {rep['duration_s'] / 60:.1f} phút · {rep.get('integrated_lufs')} LUFS · QA đạt")
    except (DubError, contract.StoryError, _render_error()) as exc:
        raise SystemExit(f"✘ {exc}") from exc
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("dub", main, rc_kinds={2: "user_input"}))
