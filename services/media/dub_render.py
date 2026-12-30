"""Lồng tiếng truyện — the render (ADR-0059, docs/STORY-DUB-PLAN.md D3): `uv run python -m services.media.dub render <job>`.

  voice   assets/voice/<id>.wav one after another, LEAD_S of quiet first, each line's pause after it (lines.json), TAIL_S
          at the end → build/dub/voice.wav. That length is the video's length.
  video   the source between brief.dub.start_s / end_s. Shorter than the voice → looped: one "unit" = the clip whose
          end cross-fades (XFADE_S) into its own start, encoded once, then concatenated N times (no N-way filter graph:
          a 20 s clip under a 10-minute story would hold every frame in memory). Longer → cut, faded out.
          Another shape than brief.aspect → `blur` (the frame over a blurred, zoomed copy of itself) or `crop` (centre).
  sound   the video's sound without its voice (assets/source/bed.wav, looped with the video) at brief.dub.music_db,
          pushed down while the story is read (sidechaincompress), then −14 LUFS like every studio video. Or (ADR-0061,
          brief.dub.music = library) a track of library/music/ instead — the video's sound is not used; the track is
          looped with a MUSIC_XFADE_S cross-fade, faded out MUSIC_FADE_S at the end; assets/music/choice.json says which
          (the checklist before posting asks its author / licence, as for any video).
  words   karaoke: one ASS event per piece of 1–2 lines, every word `\\kf` coloured as it is read — times from
          assets/voice/words.json (Whisper), else spread evenly over the line's voice. Shown words are subtitle_text (the
          story's own digits), timed by the narration's syllables (English, ADR-0062: its words). Also build/dub/subs.srt.
  QA      render_report.json (schemas/render_report): size, length = voice + 2 s ± 1, 30 fps, 48 kHz, loudness, peak, the
          deep checks of services/qa (black / silent / format), karaoke burnt (libass).
"""

from __future__ import annotations

import math
import shutil
import subprocess
import time
import wave
from pathlib import Path

from libs.common import ports
from libs.contracts import dub as contract
from libs.contracts import schemas
from libs.platform.env import ffprobe, load_json, save_json
from libs.platform.platform import display_paths, has_ffmpeg_filter

BUILD = Path("build") / "dub"
FPS = 30
SIZES = {"9:16": (1080, 1920), "16:9": (1920, 1080)}
LEAD_S, TAIL_S = 1.0, 1.0          # quiet before the first word / after the last: the video is the voice + 2 s
XFADE_S = 0.5                      # loop seam
FADE_OUT_S = 1.5                   # end of a cut video (picture + sound)
DEFAULT_MUSIC_DB = -12.0
MUSIC_XFADE_S = 2.0                # a library track looped (ADR-0061)
MUSIC_FADE_S = 2.5                 # its end (as a cartoon's music)
MUSIC_MAX_PASSES = 30              # a very short track: looped without cross-fades past this
LOOPS_WARN = 3                     # more passes of the same clip: a note in the report (the app warns before)
DURATION_TOL_S = 1.0
# karaoke look (services/media/overlays.py: white text, studio amber once read; safe zone of a 9:16 frame x 90–990,
# text above y 1500 — TikTok / Reels put their own caption below)
WHITE, AMBER = "&H00E8F1F5", "&H0041A5F2"           # ASS = &HAABBGGRR
STYLE = {"9:16": {"size": 68, "margin_x": 90, "margin_v": 420, "line_chars": 24},
         "16:9": {"size": 58, "margin_x": 160, "margin_v": 100, "line_chars": 48}}
LEAD_IN_S, HOLD_S = 0.15, 0.3      # an event shows a little before its first word, stays a little after its last


class RenderError(ValueError):
    """Missing input / bad state — shown to the person as it is."""


# ---------------------------------------------------------------- plans (pure)
def plan_fit(clip_s: float, need_s: float, xfade: float = XFADE_S) -> dict:
    """How the clip covers `need_s`: cut (it is long enough) or loop N passes (head of `xfade` + N units of clip − xfade)."""
    if clip_s <= 2 * xfade + 0.5:
        raise RenderError(f"Đoạn video dùng được chỉ {clip_s:.1f} s — quá ngắn để lặp (bỏ đầu / cuối ít hơn)")
    if clip_s >= need_s:
        return {"mode": "cut", "loops": 1, "clip_s": round(clip_s, 3)}
    n = math.ceil((need_s - xfade) / (clip_s - xfade))
    return {"mode": "loop", "loops": n, "clip_s": round(clip_s, 3), "unit_s": round(clip_s - xfade, 3)}


def fit_filter(src_w: int | None, src_h: int | None, size: tuple[int, int], mode: str) -> str:
    """Filter chain (may hold `;` parts) making a frame of `size`: same shape → scale; else blur | crop."""
    W, H = size
    fill = f"scale={W}:{H}:force_original_aspect_ratio=increase,crop={W}:{H}"
    if mode == "crop" or not (src_w and src_h) or abs(src_w / src_h - W / H) < 0.01:
        return f"{fill},setsar=1"
    return (f"split=2[fitbg0][fitfg0];[fitbg0]{fill},boxblur=20:2[fitbg];"
            f"[fitfg0]scale={W}:{H}:force_original_aspect_ratio=decrease[fitfg];"
            "[fitbg][fitfg]overlay=(W-w)/2:(H-h)/2,setsar=1")


def timeline(script: dict, timings: dict, lines: dict | None) -> list[dict]:
    """[{id, file, start, dur, subtitle, narration}] — where each line's voice starts in the video."""
    pause = {x["id"]: x["pause_after_s"] for x in (lines or {}).get("lines", [])}
    by_id = {t["section_id"]: t for t in timings["sections"]}
    t, out = LEAD_S, []
    for sec in script["sections"]:
        tm = by_id.get(sec["id"])
        if not tm:
            raise RenderError(f"Câu {sec['id']} chưa có giọng đọc — chạy bước voices")
        out.append({"id": sec["id"], "file": tm["file"], "start": round(t, 3), "dur": float(tm["duration_s"]),
                    "subtitle": sec.get("subtitle_text") or sec["narration"], "narration": sec["narration"]})
        t += float(tm["duration_s"]) + pause.get(sec["id"], contract.SENTENCE_PAUSE_S)
    if out:
        t -= pause.get(out[-1]["id"], contract.SENTENCE_PAUSE_S)       # nothing after the last line but the tail
    return out


def total_s(tl: list[dict]) -> float:
    return round((tl[-1]["start"] + tl[-1]["dur"] if tl else LEAD_S) + TAIL_S, 3)


# ---------------------------------------------------------------- karaoke (pure)
def _syllables(token: str, language: str = "vi") -> int:
    from services.media.viseme import spoken
    return len(spoken(token, language))


def word_times(subtitle: str, narration: str, syl_times: list[tuple[float, float]] | None, dur: float,
               language: str = "vi") -> list[dict]:
    """The shown words of a line with their (start, end) in the line's voice. A shown word takes as many of the voice's
    syllables as it is read with ("2" → hai: 1, "2026" → 6); a word read with none ("-") rides on the one before.
    syl_times: the narration's syllables as heard (align.py), or None → spread evenly over the voice.
    language "en" (ADR-0062): words instead of syllables ("2026" → two thousand twenty six: 4)."""
    toks: list[list] = []
    for w in subtitle.split():
        n = _syllables(w, language)
        if n == 0 and toks:
            toks[-1][0] += " " + w
        else:
            toks.append([w, n])
    if not toks:
        return []
    need = sum(n for _, n in toks)
    if syl_times and len(syl_times) == need:
        times = syl_times
    else:                                       # no Whisper / words edited since: share the heard span by syllables
        a, b = (syl_times[0][0], syl_times[-1][1]) if syl_times else (0.0, dur)
        k = max(need, 1)
        times = [(a + (b - a) * i / k, a + (b - a) * (i + 1) / k) for i in range(k)]
    out, i = [], 0
    for w, n in toks:
        part = times[i:i + max(n, 1)] if n else times[max(i - 1, 0):max(i, 1)]
        out.append({"w": w, "start": part[0][0], "end": part[-1][1]})
        i += n
    return out


def pieces(words: list[dict], max_chars: int) -> list[list[dict]]:
    """Words → events of at most max_chars (2 lines), cut evenly (no 1-word tail)."""
    text = " ".join(w["w"] for w in words)
    if len(text) <= max_chars:
        return [words] if words else []
    k = math.ceil(len(text) / max_chars)
    target = len(text) / k
    out, cur, n = [], [], 0
    for w in words:
        add = len(w["w"]) + (1 if cur else 0)
        if cur and (n + add > max_chars or (n >= target and len(out) < k - 1)):
            out.append(cur)
            cur, n = [], 0
            add = len(w["w"])
        cur.append(w)
        n += add
    if cur:
        out.append(cur)
    return out


def _ts(t: float) -> str:
    cs = max(0, round(t * 100))
    return f"{cs // 360000}:{cs // 6000 % 60:02d}:{cs // 100 % 60:02d}.{cs % 100:02d}"


def _srt_ts(t: float) -> str:
    ms = max(0, round(t * 1000))
    return f"{ms // 3600000:02d}:{ms // 60000 % 60:02d}:{ms // 1000 % 60:02d},{ms % 1000:03d}"


def _esc(text: str) -> str:
    return text.replace("\\", "/").replace("{", "(").replace("}", ")")


def events(tl: list[dict], words_by_id: dict, aspect: str, language: str = "vi") -> list[dict]:
    """[{start, end, text, k: [(word, cs)…], lead_cs}] in video time, never overlapping."""
    st = STYLE[aspect]
    evs = []
    for line in tl:
        heard = (words_by_id.get(line["id"]) or {}).get("words")
        syl = [(float(w["start"]), float(w["end"])) for w in heard] if heard else None
        ws = [{**w, "start": w["start"] + line["start"], "end": w["end"] + line["start"]}
              for w in word_times(line["subtitle"], line["narration"], syl, line["dur"], language)]
        for p in pieces(ws, 2 * st["line_chars"]):
            evs.append({"words": p, "start": p[0]["start"] - LEAD_IN_S, "end": p[-1]["end"] + HOLD_S})
    for a, b in zip(evs, evs[1:]):                   # one event at a time on screen
        if a["end"] > b["start"]:
            a["end"] = max(a["words"][-1]["end"], b["start"] - 0.01)
            b["start"] = max(b["start"], a["end"])
    out = []
    for e in evs:
        ws = e["words"]
        k = [(w["w"], max(1, round(((ws[i + 1]["start"] if i + 1 < len(ws) else w["end"]) - w["start"]) * 100)))
             for i, w in enumerate(ws)]
        out.append({"start": round(max(0.0, e["start"]), 2), "end": round(e["end"], 2), "text": " ".join(w["w"] for w in ws),
                    "lead_cs": max(0, round((ws[0]["start"] - max(0.0, e["start"])) * 100)), "k": k})
    return out


def ass(evs: list[dict], aspect: str, size: tuple[int, int], font_name: str) -> str:
    st = STYLE[aspect]
    W, H = size
    scale = H / SIZES[aspect][1]                    # a smaller frame (tests) keeps the same look
    head = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {W}", f"PlayResY: {H}", "WrapStyle: 0",
            "ScaledBorderAndShadow: yes", "", "[V4+ Styles]",
            "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, "
            "Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, "
            "MarginV, Encoding",
            f"Style: Karaoke,{font_name},{round(st['size'] * scale)},{AMBER},{WHITE},&H00000000,&H96000000,-1,0,0,0,100,100,0,0,1,"
            f"{max(1, round(5 * scale))},{max(1, round(2 * scale))},2,{round(st['margin_x'] * scale)},{round(st['margin_x'] * scale)},"
            f"{round(st['margin_v'] * scale)},1",
            "", "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    rows = []
    for e in evs:
        text = (f"{{\\k{e['lead_cs']}}}" if e["lead_cs"] else "") + " ".join(f"{{\\kf{cs}}}{_esc(w)}" for w, cs in e["k"])
        rows.append(f"Dialogue: 0,{_ts(e['start'])},{_ts(e['end'])},Karaoke,,0,0,0,,{text}")
    return "\n".join(head + rows) + "\n"


def srt(evs: list[dict]) -> str:
    return "\n".join(f"{i}\n{_srt_ts(e['start'])} --> {_srt_ts(e['end'])}\n{e['text']}\n" for i, e in enumerate(evs, 1))


# ---------------------------------------------------------------- commands (argv lists)
def _ff() -> str:
    from services.media.compose import ff
    return ff()


INTER = ["-c:v", "libx264", "-preset", "veryfast", "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "pcm_s16le", "-ar", "48000", "-ac", "2"]
STEREO = "aresample=48000,aformat=sample_fmts=fltp:channel_layouts=stereo"


def _bed_in(bed: Path | None, start: float, length: float) -> list[str]:
    """The input args of a piece of the bed — silence when the bed is a library track (laid in by the final pass)."""
    if bed is None:
        return ["-f", "lavfi", "-t", f"{length:.3f}", "-i", "anullsrc=r=48000:cl=stereo"]
    return ["-ss", f"{start:.3f}", "-t", f"{length:.3f}", "-i", str(bed)]


def head_cmd(video: Path, bed: Path | None, start: float, fit: str, out: Path) -> list[str]:
    """The first XFADE_S of the clip (a loop starts on the clip's own first frame)."""
    return [_ff(), "-y", "-v", "error", "-ss", f"{start:.3f}", "-t", f"{XFADE_S:.3f}", "-i", str(video),
            *_bed_in(bed, start, XFADE_S),
            "-filter_complex", f"[0:v]fps={FPS},{fit}[v];[1:a]{STEREO},apad,atrim=0:{XFADE_S:.3f}[a]",
            "-map", "[v]", "-map", "[a]", "-t", f"{XFADE_S:.3f}", *INTER, str(out)]


def unit_cmd(video: Path, bed: Path | None, start: float, clip_s: float, fit: str, out: Path) -> list[str]:
    """clip[d:L] whose last d seconds cross-fade into clip[0:d] — repeated back to back it loops without a cut."""
    d, body = XFADE_S, clip_s - XFADE_S
    graph = (f"[0:v]fps={FPS},format=yuv420p,setpts=PTS-STARTPTS[m];[1:v]fps={FPS},format=yuv420p,setpts=PTS-STARTPTS[h];"
             f"[m][h]xfade=transition=fade:duration={d:.3f}:offset={body - d:.3f},{fit}[v];"
             f"[2:a]{STEREO},apad,atrim=0:{body:.3f}[ma];[3:a]{STEREO},apad,atrim=0:{d:.3f}[ha];"
             f"[ma][ha]acrossfade=d={d:.3f}[a]")
    return [_ff(), "-y", "-v", "error",
            "-ss", f"{start + d:.3f}", "-t", f"{body:.3f}", "-i", str(video), "-ss", f"{start:.3f}", "-t", f"{d:.3f}", "-i", str(video),
            *_bed_in(bed, start + d, body), *_bed_in(bed, start, d),
            "-filter_complex", graph, "-map", "[v]", "-map", "[a]", "-t", f"{body:.3f}", *INTER, str(out)]


def final_cmd(plan: dict, video_in: list[str], bed_in: list[str], voice: Path, need: float, fit: str | None,
              subs: str | None, music_db: float, out: Path, bed_fade_s: float = FADE_OUT_S) -> list[str]:
    """video_in / bed_in: the input args of the picture / the sound bed ([] = the bed is the picture's own track)."""
    fade = max(0.0, need - FADE_OUT_S)
    vchain = ([f"fps={FPS}", fit] if fit else []) + ([subs] if subs else []) + \
        ["fade=t=in:d=0.4", f"fade=t=out:st={fade:.3f}:d={FADE_OUT_S}", "format=yuv420p"]
    bed_idx = 1 if bed_in else 0
    voice_idx = 2 if bed_in else 1
    graph = ";".join([
        f"[0:v]{','.join(vchain)}[v]",
        f"[{bed_idx}:a]{STEREO},apad,atrim=0:{need:.3f},asetpts=PTS-STARTPTS,volume={music_db:g}dB,"
        f"afade=t=in:d=0.4,afade=t=out:st={max(0.0, need - bed_fade_s):.3f}:d={bed_fade_s:g}[bed]",
        f"[{voice_idx}:a]{STEREO},apad,atrim=0:{need:.3f},asplit=2[vmix][vkey]",
        "[bed][vkey]sidechaincompress=threshold=0.02:ratio=8:attack=15:release=400[duck]",
        "[vmix][duck]amix=inputs=2:normalize=0:duration=first,loudnorm=I=-14:TP=-1.5:LRA=11," + STEREO + "[aout]"])
    from services.media.compose import X264
    return [_ff(), "-y", "-v", "error", *video_in, *bed_in, "-i", str(voice), "-filter_complex", graph,
            "-map", "[v]", "-map", "[aout]", "-t", f"{need:.3f}", *X264, "-crf", "20", "-r", str(FPS),
            "-c:a", "aac", "-b:a", "192k", "-ar", "48000", "-movflags", "+faststart", str(out)]


def music_cmd(track: Path, track_s: float, need: float, out: Path) -> list[str]:
    """The library track as long as the video: looped, each seam a MUSIC_XFADE_S cross-fade (a hard loop past
    MUSIC_MAX_PASSES passes), 48 kHz stereo wav."""
    d = MUSIC_XFADE_S
    if track_s >= need:
        return [_ff(), "-y", "-v", "error", "-i", str(track), "-af", f"{STEREO},atrim=0:{need:.3f}", "-c:a", "pcm_s16le", str(out)]
    n = math.ceil((need - d) / (track_s - d)) if track_s > 2 * d else MUSIC_MAX_PASSES + 1
    if n > MUSIC_MAX_PASSES:
        return [_ff(), "-y", "-v", "error", "-stream_loop", "-1", "-i", str(track), "-af", f"{STEREO},atrim=0:{need:.3f}",
                "-c:a", "pcm_s16le", str(out)]
    ins = [a for _ in range(n) for a in ("-i", str(track))]
    parts = [f"[{i}:a]{STEREO}[m{i}]" for i in range(n)]
    cur = "m0"
    for i in range(1, n):
        parts.append(f"[{cur}][m{i}]acrossfade=d={d:g}[x{i}]")
        cur = f"x{i}"
    parts.append(f"[{cur}]atrim=0:{need:.3f}[a]")
    return [_ff(), "-y", "-v", "error", *ins, "-filter_complex", ";".join(parts), "-map", "[a]", "-c:a", "pcm_s16le", str(out)]


def library_track(job: Path, name: str | None) -> Path:
    """brief.dub.music_track, else the track this job used before (choice.json), else the one other jobs used least."""
    from libs.contracts.music_library import AUDIO_EXT, library_dir
    lib = library_dir()
    if name:
        f = lib / Path(name).name
        if not f.is_file() or f.suffix.lower() not in AUDIO_EXT:
            raise RenderError(f"Không có bài {name!r} trong thư viện nhạc ({lib})")
        return f
    choice = job / "assets" / "music" / "choice.json"
    if choice.is_file():
        prev = load_json(choice)
        f = lib / str(prev.get("name") or "")
        if prev.get("from") == "library" and prev.get("name") and f.is_file():
            return f
    tracks = sorted(p for p in lib.iterdir() if p.suffix.lower() in AUDIO_EXT) if lib.is_dir() else []
    if not tracks:
        raise RenderError(f"Thư viện nhạc trống ({lib}) — thêm bài hoặc chọn nhạc nền = tiếng của video")
    from services.media.anim_job import least_used
    return least_used(tracks, job)


# ---------------------------------------------------------------- job
def _run(cmd: list[str], cwd: Path | None = None) -> None:
    r = subprocess.run(cmd, capture_output=True, text=True, cwd=cwd)
    if r.returncode != 0:
        tail = "\n".join((r.stderr or "").strip().splitlines()[-15:])
        raise RenderError(f"ffmpeg lỗi:\n{tail}")


def voice_track(job: Path, tl: list[dict], out: Path) -> float:
    """The lines' wavs at their times, quiet between → one wav (the same format as the voices; else made 48 kHz mono)."""
    files = [job / x["file"] for x in tl]
    for f in files:
        if not f.is_file():
            raise RenderError(f"Thiếu {f.relative_to(job)} — chạy bước voices")
    norm = out.parent / "norm"
    params = set()
    for f in files:
        try:
            with wave.open(str(f), "rb") as w:
                params.add((w.getnchannels(), w.getsampwidth(), w.getframerate()))
        except (wave.Error, EOFError):
            params.add(None)
    if len(params) != 1 or None in params:           # mixed / float wavs: one plain format first
        norm.mkdir(parents=True, exist_ok=True)
        conv = []
        for f in files:
            g = norm / f.name
            _run([_ff(), "-y", "-v", "error", "-i", str(f), "-ac", "1", "-ar", "48000", "-c:a", "pcm_s16le", str(g)])
            conv.append(g)
        files = conv
    with wave.open(str(files[0]), "rb") as w:
        ch, sw, rate = w.getnchannels(), w.getsampwidth(), w.getframerate()
    frame = ch * sw
    tmp = out.with_name(f".{out.name}.tmp")
    with wave.open(str(tmp), "wb") as o:
        o.setnchannels(ch)
        o.setsampwidth(sw)
        o.setframerate(rate)
        pos = 0
        for x, f in zip(tl, files):
            at = round(x["start"] * rate)
            if at > pos:
                o.writeframes(b"\0" * (at - pos) * frame)
                pos = at
            with wave.open(str(f), "rb") as w:
                data = w.readframes(w.getnframes())
            o.writeframes(data)
            pos += len(data) // frame
        end = round(total_s(tl) * rate)
        if end > pos:
            o.writeframes(b"\0" * (end - pos) * frame)
            pos = end
    tmp.replace(out)
    shutil.rmtree(norm, ignore_errors=True)
    return pos / rate


def _font() -> tuple[Path, str]:
    from PIL import ImageFont

    from services.media.overlays import font_path
    p = Path(font_path())
    return p, ImageFont.truetype(str(p), 20).getname()[0]


def render(job_id: str, log=print) -> dict:
    t0 = time.time()
    from libs.platform import artifacts
    st = artifacts.store()
    job = st.local_path(job_id)                       # ffmpeg reads / writes real files
    brief = st.read_json(job_id, "brief.json")
    if not contract.is_dub(brief):
        raise RenderError(f"Job {job_id} không phải job lồng tiếng truyện")
    d = brief.get("dub") or {}
    aspect = brief.get("aspect") if brief.get("aspect") in SIZES else "9:16"
    size = SIZES[aspect]
    for need_file in ("source.json", "script.json", "assets/voice/timings.json"):
        if not (job / need_file).is_file():
            raise RenderError(f"Chưa có {need_file} — làm các bước trước")
    source = load_json(job / "source.json")
    script = load_json(job / "script.json")
    timings = load_json(job / "assets" / "voice" / "timings.json")
    lines = load_json(job / "lines.json") if (job / "lines.json").is_file() else None
    words_f = job / "assets" / "voice" / "words.json"
    words = load_json(words_f).get("sections", {}) if words_f.is_file() else {}
    tl = timeline(script, timings, lines)
    need = total_s(tl)
    build = job / BUILD
    build.mkdir(parents=True, exist_ok=True)
    log(f"▶ Giọng: {len(tl)} câu → {need / 60:.1f} phút (cả {LEAD_S:g} s đầu + {TAIL_S:g} s cuối)")
    voice_track(job, tl, build / "voice.wav")

    # karaoke
    want_subs = d.get("subtitles", True)
    evs = events(tl, words, aspect, "en" if brief.get("language") == "en" else "vi")
    (build / "subs.srt").write_text(srt(evs), encoding="utf-8")
    subs, libass = None, has_ffmpeg_filter("subtitles")
    if want_subs and libass:
        fpath, fname = _font()
        (build / "fonts").mkdir(exist_ok=True)
        shutil.copyfile(fpath, build / "fonts" / fpath.name)
        (build / "subs.ass").write_text(ass(evs, aspect, size, fname), encoding="utf-8")
        subs = "subtitles=subs.ass:fontsdir=fonts"          # relative: ffmpeg runs in build/dub (no path escaping)
    elif want_subs:
        log("⚠ ffmpeg không có libass — video chưa có phụ đề karaoke (make doctor)")
    aligned = sum(1 for x in tl if (words.get(x["id"]) or {}).get("words"))

    # sound bed: the video's own (voice removed) or a library track (ADR-0061)
    library = contract.music_kind(brief) == "library"
    music_db = float(d.get("music_db", DEFAULT_MUSIC_DB))
    (job / "assets" / "music").mkdir(parents=True, exist_ok=True)
    if library:
        track = library_track(job, d.get("music_track"))
        log(f"▶ Nhạc nền: {track.name} (thư viện) · lặp nối mờ {MUSIC_XFADE_S:g} s nếu ngắn hơn lời")
        _run(music_cmd(track, float(ffprobe(track).get("duration") or 0), need, build / "music.wav"))
        bed = None
        save_json(job / "assets" / "music" / "choice.json", {"source": "file", "name": track.name, "src": str(track), "from": "library",
                                                            "gain_db": music_db, "ducking": True})
    else:
        if not source.get("bed") or not (job / source["bed"]["file"]).is_file():
            raise RenderError("Chưa có tiếng đã tách của video — chạy lại bước nguồn (nhạc nền = tiếng của video)")
        bed = job / source["bed"]["file"]
        save_json(job / "assets" / "music" / "choice.json", {"source": None})

    # picture
    video = job / source["video"]["file"]
    v_dur = float(source["video"]["duration_s"])
    start = float(d.get("start_s") or 0.0)
    end = min(float(d.get("end_s") or v_dur), v_dur)
    plan = plan_fit(end - start, need)
    fit = fit_filter(source["video"].get("width"), source["video"].get("height"), size, d.get("fit_mode") or "blur")
    out = job / "final.mp4"
    music_in = ["-i", str(build / "music.wav")] if library else []
    bed_fade = MUSIC_FADE_S if library else FADE_OUT_S
    tmp_out = build / "final.tmp.mp4"
    if plan["mode"] == "loop":
        log(f"▶ Video {plan['clip_s']:.0f} s ngắn hơn lời → lặp {plan['loops']} vòng (nối mờ {XFADE_S:g} s)")
        _run(head_cmd(video, bed, start, fit, build / "head.mkv"))
        _run(unit_cmd(video, bed, start, plan["clip_s"], fit, build / "unit.mkv"))
        (build / "loop.txt").write_text("file 'head.mkv'\n" + "file 'unit.mkv'\n" * plan["loops"], encoding="utf-8")
        cmd = final_cmd(plan, ["-f", "concat", "-safe", "0", "-i", str(build / "loop.txt")], music_in, build / "voice.wav", need,
                        None, subs, music_db, tmp_out, bed_fade)
    else:
        log(f"▶ Video {plan['clip_s']:.0f} s dài hơn lời → cắt {need:.0f} s, mờ dần cuối")
        cmd = final_cmd(plan, ["-ss", f"{start:.3f}", "-t", f"{need:.3f}", "-i", str(video)],
                        music_in or ["-ss", f"{start:.3f}", "-t", f"{need:.3f}", "-i", str(bed)], build / "voice.wav", need, fit, subs,
                        music_db, tmp_out, bed_fade)
    log(f"▶ Khung {aspect} ({d.get('fit_mode') or 'blur'}) · phụ đề {'karaoke' if subs else 'tắt' if not want_subs else 'thiếu libass'}"
        f" · {'nhạc thư viện' if library else 'tiếng video'} {music_db:g} dB, giảm khi đọc · −14 LUFS → final.mp4 (vài phút)")
    _run(cmd, cwd=build)
    tmp_out.replace(out)
    for f in ("head.mkv", "unit.mkv", "music.wav"):
        (build / f).unlink(missing_ok=True)
    extra = [{"name": "Lặp video", "pass": True, "value": f"{plan['loops']} vòng" if plan["mode"] == "loop" else "không lặp (cắt)",
              **({"warn": True} if plan["loops"] > LOOPS_WARN else {})},
             {"name": "Nhạc nền", "pass": True, "value": f"thư viện · {track.name}" if library else "tiếng của video (đã bỏ lời)"},
             {"name": "Chữ khớp giọng (Whisper)", "pass": True, "value": f"{aligned}/{len(tl)} câu",
              **({"warn": True} if aligned < len(tl) else {})}]
    if want_subs:
        extra.append({"name": "Phụ đề karaoke (libass)", "pass": bool(subs), "value": f"{len(evs)} dòng" if subs else "ffmpeg thiếu libass"})
    return report(job, out, need, size, extra, time.time() - t0)


def report(job: Path, out: Path, need: float, size: tuple[int, int], extra: list[dict], elapsed: float | None = None,
           length_of: str = f"lời + {LEAD_S + TAIL_S:g} s") -> dict:
    """Measure the rendered file → render_report.json. `length_of` = what `need` is (music-lyric: the song, ADR-0065)."""
    from services.media.compose import ff, loudness
    W, H = size
    info, loud = ffprobe(out), loudness(out)
    dur = float(info.get("duration") or 0)
    checks = [
        {"name": f"Độ phân giải {W}×{H}", "pass": (info.get("width"), info.get("height")) == (W, H), "value": f"{info.get('width')}×{info.get('height')}"},
        {"name": f"Thời lượng = {length_of} ± {DURATION_TOL_S:g} s ({need:.1f} s)", "pass": abs(dur - need) <= DURATION_TOL_S,
         "value": f"{dur:.2f}s"},
        {"name": f"Khung hình {FPS} fps", "pass": abs((info.get("fps") or 0) - FPS) < 0.01, "value": f"{info.get('fps')} fps"},
        {"name": "Có âm thanh 48 kHz", "pass": info.get("sample_rate") == 48000, "value": str(info.get("sample_rate"))},
        {"name": "Loudness −14 ±1.5 LUFS", "pass": abs(loud.get("integrated_lufs", 0) + 14) <= 1.5, "value": f"{loud.get('integrated_lufs')} LUFS"},
        {"name": "True peak ≤ −1 dBTP", "pass": loud.get("true_peak_dbtp", 0) <= -1.0, "value": f"{loud.get('true_peak_dbtp')} dBTP"},
        *extra,
    ]
    checks += ports.qa().video_checks(out, dur, [])
    qa_dir = job / "qa"
    qa_dir.mkdir(exist_ok=True)
    frames = []
    for name, t in (("hook", min(3.0, dur / 3)), ("middle", dur / 2), ("cta", max(0.0, dur - 3))):
        f = qa_dir / f"{name}.jpg"
        subprocess.run([ff(), "-y", "-v", "error", "-ss", f"{t:.2f}", "-i", str(out), "-frames:v", "1", "-q:v", "3", str(f)], check=False)
        if f.is_file():
            frames.append(f.relative_to(job).as_posix())
    frames.append(ports.qa().video_contact_sheet(out, dur, qa_dir / "sheet.jpg").relative_to(job).as_posix())
    rep = {"file": out.relative_to(job).as_posix(), "paths": display_paths(out), "duration_s": round(dur, 2),
           "width": info.get("width"), "height": info.get("height"), **loud, "checks": checks,
           "passed": all(c["pass"] for c in checks), "frames": frames}
    if elapsed is not None:
        rep["render_elapsed_s"] = round(elapsed, 1)
    schemas.validate("render_report", rep)
    save_json(job / "render_report.json", rep)
    return rep
