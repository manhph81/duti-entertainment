"""A 2D puppet episode from animation.json to final.mp4 (pipelines/animation.yaml, docs/ANIMATION-PLAN.md A4).

  voices   every line read by ITS character's VieNeu voice (puppet.json "voice"; an English cartoon, ADR-0062: its Kokoro
           voice "voice_en") → assets/voice/<section>.wav +
           timings.json; a line is read again only when its words or its voice changed (hash, like services/media/tts.py);
           a newly read line loses the TTS's long silence at its start / end (trim_edges)
  compose  animation.json (QA'd) + the voices → build/anim/index.html (services/media/puppet.build) — seconds, agent runs it
  finish   build/anim/video.mp4 (HyperFrames render: the dialogue) + background music ducked under the dialogue,
           −14 LUFS → final.mp4 + render_report.json (format, length, loudness, black / silent frames, contact sheet)

  uv run --with vieneu --with soundfile python -m services.media.anim_job voices <job> [--force]   (./scripts/anim.sh voices)
  uv run python -m services.media.anim_job compose <job>
  ./scripts/anim.sh job-render <job>      # compose → hyperframes render → finish (the user runs it: minutes)

Music: assets/music/music.(wav|mp3) of the job if there is one (your own file, or ACE-Step: services.media.music), else
--music <file> from library/music/, else the track of library/music/ the other jobs used least (least_used). choice.json
says which one and its licence.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import time
from pathlib import Path

from libs.common import ports                       # qa: plan review, video checks (ADR-0018)
from libs.contracts.animation import JobError  # noqa: F401  (read side: other services catch it, ADR-0018)
from libs.platform import PROJECT_ROOT, artifacts
from libs.platform.env import ffprobe, load_json, save_json
from libs.platform.platform import display_paths
from services.media import puppet as P
from services.media.voice_hash import clean, voice_hash

BUILD = Path("build") / "anim"
MUSIC_GAIN_DB = -10.0          # before ducking; job 0031 at −16: music 21 dB under the voice in pauses, hardly heard
MUSIC_FADE_S = 2.5
MUSIC_EXT = (".wav", ".mp3", ".m4a", ".flac", ".ogg")
DURATION_TOLERANCE = 0.15      # a dialogue's real voice length moves more than one narrator's: ±15 % of the brief


def job_dir(job_id: str) -> Path:
    """projects/<job>/ as real files: ffmpeg, Chrome and the TTS read / write them (ADR-0021 local_path escape)."""
    return artifacts.store().local_path(job_id)


def _job(job_id: str) -> Path:
    d = job_dir(job_id)
    if not (d / "brief.json").is_file():
        raise JobError(f"Không thấy job {job_id}")
    return d


def _tts_cfg() -> dict:
    import yaml
    return yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8"))["tts"]


# ---------------------------------------------------------------- voices
def voice_tempo(job: Path) -> float:
    """1.0, or slower for a video for children (ADR-0053 K4, libs/contracts/kids.tempo) — the job's brief decides."""
    from libs.contracts import kids
    try:
        return kids.tempo(load_json(job / "brief.json"))
    except (OSError, ValueError):
        return 1.0


def slow_down(wav: Path, tempo: float) -> None:
    """The voice file read at `tempo` (ffmpeg atempo: same pitch, same sample rate), in place."""
    tmp = wav.with_name(f".{wav.stem}.tempo{wav.suffix}")
    try:
        rate = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate",
                               "-of", "default=nw=1:nk=1", str(wav)], capture_output=True, text=True, check=True).stdout.strip()
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-filter:a", f"atempo={tempo:.4f}", "-ar", rate or "48000",
                        str(tmp)], check=True)
        tmp.replace(wav)
    finally:
        tmp.unlink(missing_ok=True)


# A line's own silence at its start / end (VieNeu: ~0.07 s before, ~0.17 s after the words — 77 lines of jobs 0056–0059)
# adds up to ~5 s on a 60 s cartoon that the syllable budget never counted; the composer puts its own pause between lines
# (puppet.PAUSE). Cut down to KEEP_IN / KEEP_OUT, so a soft first consonant and the last word's decay stay.
EDGE_DB = -45.0
KEEP_IN, KEEP_OUT = 0.05, 0.10
MIN_CUT_S = 0.03                       # less to cut than this: the file is left as it is


def edge_cut(silences: list[tuple[float, float | None]], duration: float,
             keep_in: float = KEEP_IN, keep_out: float = KEEP_OUT) -> tuple[float, float] | None:
    """The part of a voice file to keep, (start, end) in seconds, from ffmpeg silencedetect's (start, end) stretches
    (end None = silent up to the end of the file); None = nothing worth cutting, or nothing but silence."""
    if duration <= 0:
        return None
    a, b = 0.0, duration
    for s, e in silences:
        e = duration if e is None else e
        if s <= 0.001 and e < duration - 0.001:
            a = max(a, e - keep_in)                   # the silence before the first word
        if e >= duration - 0.01 and s > 0.001:
            b = min(b, s + keep_out)                  # the silence after the last word
    if b - a <= keep_in + keep_out or (a + duration - b) < MIN_CUT_S:
        return None
    return round(a, 3), round(b, 3)


def trim_edges(wav: Path) -> float:
    """The voice file without its long silence at the start / end (edge_cut), in place → seconds cut (0.0: left alone)."""
    import re
    probe = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries", "stream=sample_rate:format=duration",
                            "-of", "default=nw=1:nk=1", str(wav)], capture_output=True, text=True, check=True).stdout.split()
    rate, duration = probe[0], float(probe[-1])
    err = subprocess.run(["ffmpeg", "-hide_banner", "-nostats", "-i", str(wav), "-af", f"silencedetect=noise={EDGE_DB:g}dB:d=0.02",
                          "-f", "null", "-"], capture_output=True, text=True, check=True).stderr
    starts = [float(x) for x in re.findall(r"silence_start: (-?[\d.]+)", err)]
    ends = [float(x) for x in re.findall(r"silence_end: ([\d.]+)", err)]
    cut = edge_cut([(max(0.0, s), ends[i] if i < len(ends) else None) for i, s in enumerate(starts)], duration)
    if cut is None:
        return 0.0
    tmp = wav.with_name(f".{wav.stem}.trim{wav.suffix}")
    try:
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wav), "-af", f"atrim=start={cut[0]}:end={cut[1]},asetpts=PTS-STARTPTS",
                        "-ar", rate or "48000", str(tmp)], check=True)
        tmp.replace(wav)
    finally:
        tmp.unlink(missing_ok=True)
    return round(duration - (cut[1] - cut[0]), 3)


def job_language(job: Path) -> str:
    """"en" for an English cartoon (brief.language, ADR-0062), else "vi"."""
    from libs.common.script_timing import brief_language
    try:
        return brief_language(load_json(job / "brief.json"))
    except (OSError, ValueError):
        return "vi"


def provider_for(job: Path) -> str:
    """The TTS engine of a cartoon: Kokoro for an English one (ADR-0062), else config tts.provider (VieNeu)."""
    return "kokoro" if job_language(job) == "en" else _tts_cfg().get("provider", "vieneu")


def plan_voices(job: Path, provider: str) -> list[dict]:
    """[{id, who, voice, text, hash, file, state: ok | missing | stale}] for every line of the dialogue. Kokoro (an
    English cartoon, ADR-0062): each character's puppet.json voice_en."""
    script = load_json(job / "script.json")
    if not script.get("cast"):
        raise JobError("script.json chưa phải kịch bản hội thoại (thiếu cast)")
    tempo = voice_tempo(job)
    key = "voice_en" if provider == "kokoro" else "voice"
    voices: dict[str, str] = {}
    for c in script["cast"]:
        meta = P.load_puppet(c["puppet"])[0]
        if not meta.get(key):
            raise JobError(f"{meta['name']} chưa có giọng tiếng Anh (voice_en trong puppet.json — chọn ở Hoạt hình 2D → Nhân vật)"
                           if key == "voice_en" else f"{meta['name']} chưa có giọng (voice trong puppet.json)")
        voices[c["puppet"]] = meta[key]
    t = job / "assets" / "voice" / "timings.json"
    old = {x["section_id"]: x.get("hash") for x in (load_json(t).get("sections", []) if t.is_file() else [])}
    out = []
    for s in script["sections"]:
        if s.get("who") not in voices:
            raise JobError(f"{s['id']}: {s.get('who')!r} không có trong cast")
        v = voices[s["who"]]
        h = voice_hash(provider, v if tempo == 1.0 else f"{v}@{tempo:g}", s["narration"])   # another tempo = read again
        f = job / "assets" / "voice" / f"{s['id']}.wav"
        state = "missing" if not f.is_file() else ("ok" if old.get(s["id"]) == h else "stale")
        out.append({"id": s["id"], "who": s["who"], "voice": v, "text": s["narration"], "hash": h, "file": f,
                    "estimated_s": round(s.get("end_s", 0) - s.get("start_s", 0), 2), "state": state})
    return out


def voices(job_id: str, force: bool = False, speak=None, log=print) -> dict:
    job = _job(job_id)
    provider = provider_for(job)
    lines = plan_voices(job, provider)
    todo = [x for x in lines if force or x["state"] != "ok"]
    log(f"▶ Giọng đọc {job_id}: {provider} · {len(lines)} câu · đọc {len(todo)} câu"
        + (f" ({', '.join(x['id'] for x in todo[:12])}{' …' if len(todo) > 12 else ''})" if todo else " — giữ hết file cũ"))
    if todo and speak is None:
        from services.media.tts import _engine                    # sets up the model cache (libs.platform.env)
        speak = _engine(provider)
    (job / "assets" / "voice").mkdir(parents=True, exist_ok=True)
    tempo = voice_tempo(job)
    if todo and tempo != 1.0:
        log(f"  · Video cho bé: đọc chậm ×{tempo:g} (ADR-0053)")
    t0 = time.perf_counter()
    trimmed = 0.0
    for x in todo:
        speak(clean(x["text"]), x["voice"], x["file"])
        if tempo != 1.0:
            slow_down(x["file"], tempo)
        trimmed += trim_edges(x["file"])                         # after the tempo: KEEP_IN / KEEP_OUT are real seconds
        log(f"  ✔ {x['id']:<5} {x['who']:<10} {x['voice']}")
    elapsed = round(time.perf_counter() - t0, 1)
    if trimmed:
        log(f"  · Cắt {trimmed:.1f}s im lặng ở đầu / cuối các câu")
    rows = [{"section_id": x["id"], "who": x["who"], "voice": x["voice"], "file": f"assets/voice/{x['id']}.wav",
             "duration_s": P.duration(x["file"]), "estimated_s": x["estimated_s"], "hash": x["hash"]} for x in lines]
    total = round(sum(r["duration_s"] for r in rows), 2)
    save_json(job / "assets" / "voice" / "timings.json",
              {"provider": provider, "voices": {x["who"]: x["voice"] for x in lines}, "sections": rows,
               "total_voice_s": total, "synth_elapsed_s": elapsed})
    log(f"✅ Giọng đọc: {total:.1f}s tổng (chưa tính khoảng nghỉ) · đọc {len(todo)} câu trong {elapsed:.0f}s")
    return {"lines": len(rows), "read": len(todo), "total_voice_s": total, "synth_elapsed_s": elapsed,
            "words": words(job_id, force=force, log=log)}


def words(job_id: str, force: bool = False, log=print) -> dict:
    """Whisper hears each line (services/media/align.py → assets/voice/words.json, only lines whose voice changed) so the
    mouths follow the real syllable times (A8). No Whisper, lipsync "level" or STUDIO_ALIGN=0 → the composer estimates
    the times from the voice; a Whisper error never stops the voices step."""
    from services.media import align
    if P.lipsync_mode() != "syllable":
        return {"skipped": "lipsync level"}
    if not align.ready():
        log("  · Miệng theo âm tiết: chưa có Whisper → ước lượng giờ từng tiếng từ giọng (cài: uv run python -m services.media.align --install)")
        return {"skipped": "no whisper"}
    try:
        r = align.align(job_id, force=force)
    except (RuntimeError, OSError, ValueError) as exc:
        log(f"  ⚠ Whisper lỗi — miệng dùng giờ ước lượng: {str(exc)[:300]}")
        return {"error": str(exc)[:300]}
    log(f"  ✔ Whisper nghe {len(r['aligned'])} câu (giờ từng tiếng cho miệng)"
        + (f" · khớp thấp: {', '.join(r['low'])} → ước lượng" if r["low"] else ""))
    return r


# ---------------------------------------------------------------- compose
def script_text(anim: dict, script: dict) -> tuple[dict, list[str]]:
    """Every line's subtitle = its line in script.json, the one the voice reads (job 0031: the scene plan kept the old
    script's words for the last scene, so the subtitles said something else than the voice). → (copy, ids changed)."""
    secs = {s["id"]: s for s in script.get("sections", [])}
    out = json.loads(json.dumps(anim))
    changed = []
    for sc in out.get("scenes", []):
        for ln in sc.get("lines", []):
            s = secs.get(ln.get("section"))
            if s:
                want = s.get("subtitle_text") or s["narration"]
                if ln.get("text") != want:
                    ln["text"] = want
                    changed.append(s["id"])
    return out, changed


def compose(job_id: str) -> dict:
    job = _job(job_id)
    anim, script = load_json(job / "animation.json"), load_json(job / "script.json")
    res = ports.qa().animation_plan_review(anim, script, load_json(job / "brief.json"), job)
    if not res["passed"]:
        raise JobError("Phân cảnh còn lỗi chặn: " + "; ".join(i["message"] for i in res["issues"] if i["level"] == "BLOCK")[:600])
    missing = [ln["audio"] for sc in anim["scenes"] for ln in sc["lines"] if not (job / ln["audio"]).is_file()]
    if missing:
        raise JobError(f"Chưa có giọng đọc ({len(missing)} câu, ví dụ {missing[0]}) — chạy ./scripts/anim.sh voices {job_id}")
    anim, fixed = script_text(anim, script)
    out = job / BUILD
    s = P.build(anim, out, base=job, language=job_language(job))
    return {**s, "page": str((out / "index.html").relative_to(job)), **({"text_from_script": fixed} if fixed else {})}


# ---------------------------------------------------------------- music + finish
def least_used(tracks: list[Path], job: Path) -> Path:
    """The library track the other jobs used least (their assets/music/choice.json), ties → the first by name: every
    video got the first track of library/music/ before (jobs 0050–0059: the same lo-fi), whatever the library held.
    The job's own choice.json keeps its track when it is rendered again (music_file reads it first)."""
    names = {p.name: 0 for p in tracks}
    for c in job.parent.glob("*/assets/music/choice.json"):
        if c.parent.parent.parent == job:
            continue
        try:
            name = load_json(c).get("name")
        except (OSError, ValueError):
            continue
        if name in names:
            names[name] += 1
    return min(tracks, key=lambda p: (names[p.name], p.name))


def music_file(job_id: str, choice: str | None = None) -> dict:
    """{file (relative to the job or the project), source, licence} — see the module doc for the order."""
    job = _job(job_id)
    own = next((job / "assets" / "music" / f"music{e}" for e in MUSIC_EXT if (job / "assets" / "music" / f"music{e}").is_file()), None)
    lib = PROJECT_ROOT / "library" / "music"
    picked = job / "assets" / "music" / "choice.json"          # a track chosen for the job before (series, UI)
    pre = load_json(picked).get("src") if picked.is_file() and not choice else None
    if pre and Path(pre).is_file() and Path(pre).parent.resolve() == lib.resolve():
        choice = Path(pre).name
    if choice:
        f = lib / Path(choice).name
        if not f.is_file() or f.suffix.lower() not in MUSIC_EXT:
            raise JobError(f"Không có bài {choice!r} trong library/music/")
    elif own:
        f = own
    else:
        tracks = sorted(p for p in lib.iterdir() if p.suffix.lower() in MUSIC_EXT) if lib.is_dir() else []
        f = least_used(tracks, job) if tracks else None
    if f is None:
        return {}
    lic_f = f.with_suffix(".licence.json")
    lic = json.loads(lic_f.read_text(encoding="utf-8")) if lic_f.is_file() else None
    return {"file": str(f), "name": f.name, "source": "job" if f == own else "library", "licence": lic}


def mix_command(video: Path, music: Path | None, out: Path, duration: float) -> list[str]:
    # the last aformat pins the output layout: ffmpeg 5.1 (Debian, the Docker image) cannot pick one after loudnorm +
    # aresample and fails "Cannot select channel layout" (job 0008, 2026-12-07); 6.x / 7.x picked it alone
    from services.media.compose import X264, ff
    cmd = [ff(), "-y", "-v", "error", "-i", str(video)]
    if music is None:
        graph = "[0:a]aresample=48000,aformat=channel_layouts=stereo,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[aout]"
    else:
        cmd += ["-stream_loop", "-1", "-i", str(music)]
        fade = max(0.0, duration - MUSIC_FADE_S)
        graph = ";".join([
            "[0:a]aresample=48000,aformat=channel_layouts=stereo,asplit=2[vmix][vkey]",
            f"[1:a]aresample=48000,aformat=channel_layouts=stereo,atrim=0:{duration:.3f},asetpts=PTS-STARTPTS,"
            f"volume={MUSIC_GAIN_DB}dB,afade=t=in:d=0.6,afade=t=out:st={fade:.3f}:d={MUSIC_FADE_S}[mus]",
            "[mus][vkey]sidechaincompress=threshold=0.02:ratio=8:attack=15:release=400[duck]",
            "[vmix][duck]amix=inputs=2:normalize=0:duration=first,loudnorm=I=-14:TP=-1.5:LRA=11,aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo[aout]"])
    return cmd + ["-filter_complex", graph, "-map", "0:v", "-map", "[aout]", "-t", f"{duration:.3f}",
                  *X264, "-crf", "20", "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)]


def finish(job_id: str, music: str | None = None, render_elapsed_s: float | None = None, log=print) -> dict:
    from services.media.compose import run
    job = _job(job_id)
    video = job / BUILD / "video.mp4"
    if not video.is_file():
        raise JobError(f"Chưa có {video.relative_to(job)} — chạy ./scripts/anim.sh job-render {job_id}")
    info = ffprobe(video)
    dur = float(info.get("duration") or 0)
    m = music_file(job_id, music)
    log(f"▶ Trộn tiếng: thoại + {'nhạc ' + m['name'] + ' (giảm khi có thoại)' if m else 'không có nhạc nền'} · −14 LUFS")
    out = job / "final.mp4"
    run(mix_command(video, Path(m["file"]) if m else None, out, dur))
    # where the captions' checklist looks (services/qa/captions.ai_parts → music_licence): which file, and its licence
    (job / "assets" / "music").mkdir(parents=True, exist_ok=True)
    save_json(job / "assets" / "music" / "choice.json",
              {"source": "file", "name": m["name"], "src": m["file"], "from": m["source"], "gain_db": MUSIC_GAIN_DB, "ducking": True}
              if m else {"source": None})
    return report(job, out, render_elapsed_s)


def report(job: Path, out: Path, render_elapsed_s: float | None = None) -> dict:
    from libs.contracts import schemas
    from services.media.compose import ff, loudness
    brief = load_json(job / "brief.json")
    W, H = (1920, 1080) if brief.get("aspect") == "16:9" else (1080, 1920)
    info, loud = ffprobe(out), loudness(out)
    dur = float(info.get("duration") or 0)
    target = float(brief.get("duration_s") or 60)
    lo, hi = round(target * (1 - DURATION_TOLERANCE), 1), round(target * (1 + DURATION_TOLERANCE), 1)
    checks = [
        {"name": f"Độ phân giải {W}×{H}", "pass": (info.get("width"), info.get("height")) == (W, H), "value": f"{info.get('width')}×{info.get('height')}"},
        {"name": f"Thời lượng {lo:g}–{hi:g}s", "pass": lo <= dur <= hi, "value": f"{dur:.2f}s"},
        {"name": f"Khung hình {P.FPS} fps", "pass": abs((info.get("fps") or 0) - P.FPS) < 0.01, "value": f"{info.get('fps')} fps"},
        {"name": "Có âm thanh 48 kHz", "pass": info.get("sample_rate") == 48000, "value": str(info.get("sample_rate"))},
        {"name": "Loudness −14 ±1.5 LUFS", "pass": abs(loud.get("integrated_lufs", 0) + 14) <= 1.5, "value": f"{loud.get('integrated_lufs')} LUFS"},
        {"name": "True peak ≤ −1 dBTP", "pass": loud.get("true_peak_dbtp", 0) <= -1.0, "value": f"{loud.get('true_peak_dbtp')} dBTP"},
    ]
    checks += ports.qa().video_checks(out, dur, [])
    qa_dir = job / "qa"
    qa_dir.mkdir(exist_ok=True)
    frames = []
    for name, t in (("hook", 1.5), ("middle", dur / 2), ("cta", max(0.0, dur - 2))):
        f = qa_dir / f"{name}.jpg"
        subprocess.run([ff(), "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(out), "-frames:v", "1", "-q:v", "3", str(f)])
        frames.append(str(f.relative_to(job)))
    frames.append(str(ports.qa().video_contact_sheet(out, dur, qa_dir / "sheet.jpg").relative_to(job)))
    rep = {"file": str(out.relative_to(job)), "paths": display_paths(out), "duration_s": round(dur, 2),
           "width": info.get("width"), "height": info.get("height"), **loud, "checks": checks,
           "passed": all(c["pass"] for c in checks), "frames": frames}
    if render_elapsed_s is not None:
        rep["render_elapsed_s"] = round(render_elapsed_s, 1)
    schemas.validate("render_report", rep)
    save_json(job / "render_report.json", rep)
    return rep


# ---------------------------------------------------------------- CLI
def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Tập hoạt hình rối: giọng từng nhân vật → trang dựng → final.mp4")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p = sub.add_parser("voices")
    p.add_argument("job")
    p.add_argument("--force", action="store_true")
    p = sub.add_parser("provider", help="engine đọc job này (vieneu | kokoro) — anim.sh voices chọn gói cài theo đó")
    p.add_argument("job")
    p = sub.add_parser("compose")
    p.add_argument("job")
    p = sub.add_parser("finish")
    p.add_argument("job")
    p.add_argument("--music", default=None, help="tên file trong library/music/")
    p.add_argument("--render-elapsed", type=float, default=None)
    a = ap.parse_args(argv)
    from libs.platform import result
    try:
        if a.cmd == "provider":
            print(provider_for(_job(a.job)))
            return 0
        if a.cmd == "voices":
            r = voices(a.job, a.force, log=lambda m: print(m, flush=True))
            result.wrote("assets/voice/timings.json")
        elif a.cmd == "compose":
            r = compose(a.job)
            print(f"✅ Trang dựng: {r['page']} · {r['duration_s']} s · {r['scenes']} cảnh · {r['lines']} câu", flush=True)
        else:
            r = finish(a.job, a.music, a.render_elapsed, log=lambda m: print(m, flush=True))
            for c in r["checks"]:
                print(f"  {'✔' if c['pass'] else '✘'} {c['name']}: {c['value']}")
            print(f"{'✅' if r['passed'] else '✘'} final.mp4 · {r['duration_s']} s · {r.get('integrated_lufs')} LUFS", flush=True)
            result.wrote("final.mp4")
            result.wrote("render_report.json")
    except (JobError, P.AnimError) as exc:
        raise SystemExit(f"✘ {exc}") from exc
    result.data(**{k: v for k, v in r.items() if k not in ("paths",)})
    return 0 if r.get("passed", True) else 1


if __name__ == "__main__":
    from libs.platform import result
    raise SystemExit(result.run("anim_job", main))
