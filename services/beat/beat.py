"""Tách beat (docs/BEAT-PLAN.md): one song (file or YouTube link) → its beat, without the voice — optional: without
applause / crowd and noise too. Every song is a folder projects/_beat/<id>/:

  beat.json      what it is (schemas/beat.schema.json): title, source, result of the last separation
  source.<ext>   the song (uploaded, or the mp3 of the YouTube video)
  beat.wav / beat.mp3 / removed.mp3   the beat in use (one of the versions)
  versions/<model>/beat.flac · beat.mp3 · removed.mp3   each model you separated with (Demucs, Demucs FT, MDX, RoFormer)
  video.mp4      the YouTube video itself (fetch --video) · karaoke.mp4 = its picture + the beat (made after a separation)
  takes/<n>.*    karaoke: a recording of you singing, <n>.json its start + score (docs/KARAOKE-PLAN.md)

  ./scripts/beat.sh status                                  # tool installed? model downloaded?
  ./scripts/beat.sh install                                 # venv models/venvs/separator + Demucs model (1 lần, ~3 GB)
  ./scripts/beat.sh run <file | link youtube> [--crowd] [--denoise]   # add + (fetch) + separate, all at once
  ./scripts/beat.sh new <file | link>                       # add only → id
  ./scripts/beat.sh fetch <id> [--video] [--split …]        # YouTube song: download the mp3 / the video (and separate)
  ./scripts/beat.sh score <id> <n>                          # karaoke: score take n against the original voice
  ./scripts/beat.sh lyrics <id>                             # karaoke: lyrics + their times from the YouTube subtitles
  ./scripts/beat.sh split <id> [--model demucs|demucs_ft|mdx|roformer] [--crowd] [--denoise]   # separate (again)
  ./scripts/beat.sh use <id> <model>                        # use another version (already separated) as the beat
  ./scripts/beat.sh list

Separation runs in the separator venv (services/beat/beat_worker.py, Demucs `htdemucs`, chosen in B0). Web UI: tab
*Tách beat* (services/bff/api.py /api/beat/*, background tasks beat_install / beat_fetch / beat_split in services/orchestrator/tasks.py).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import secrets
import shutil
import subprocess
import tempfile
import time
from pathlib import Path

from libs.platform.platform import PROJECT_ROOT, data_dir, has_cuda

VENV = PROJECT_ROOT / "models" / "venvs" / "separator"
PY = VENV / "bin" / "python"
MODELS = PROJECT_ROOT / "models" / "separator"
WORKER = Path(__file__).with_name("beat_worker.py")
MODEL = "htdemucs.yaml"
from libs.contracts.beats import DEFAULT_SEP, SEPARATORS, VERSIONS  # noqa: E402,F401 (moved, ADR-0018: tasks + bff read them)
from libs.contracts.beats import ID_RE, BeatError, folder, read, root, source_file  # noqa: E402,F401  (read side in libs, ADR-0018)
AUDIO_EXT = (".mp3", ".wav", ".m4a", ".aac", ".flac", ".ogg")
MAX_S = 15 * 60
from libs.contracts.beats import MAX_MB, MAX_TAKE_MB, slug  # noqa: F401 (moved, ADR-0018)
BASS_GUARD_HZ = 150
from services.beat import repo  # noqa: E402 (beat.json: ADR-0021)
_write = repo.write


def new_id() -> str:
    return f"{dt.datetime.now():%Y%m%d-%H%M%S}-{secrets.token_hex(2)}"




OUTPUTS = ("beat.mp3", "beat.wav", "removed.mp3", "video.mp4", "karaoke.mp4", "karaoke.m4a")


def files(d: Path) -> dict:
    """Which outputs exist (name → size in bytes)."""
    return {n: (d / n).stat().st_size for n in OUTPUTS if (d / n).is_file()}


def item(d: Path) -> dict:
    data = repo.read(d)
    src = source_file(d, data)
    tk = takes(d)
    scores = [t["score"]["total"] for t in tk if t.get("score")]
    return {**data, "has_source": bool(src), "has_beat": (d / "beat.mp3").is_file(), "files": files(d),
            "source_size": src.stat().st_size if src else 0, "has_video": (d / "video.mp4").is_file(),
            "has_karaoke": (d / "karaoke.mp4").is_file(), "has_karaoke_audio": (d / "karaoke.m4a").is_file(), "takes": len(tk), "best_score": max(scores) if scores else None,
            "has_lyrics": (d / "lyrics.json").is_file(),
            "active_version": sep_key((data.get("result") or {}).get("model")) if data.get("result") else None}


def items() -> list[dict]:
    if not root().is_dir():
        return []
    out = []
    for d in (p for p in root().iterdir() if p.is_dir() and ID_RE.match(p.name)):
        try:
            out.append(item(d))
        except (OSError, ValueError, KeyError):
            continue                                       # half-written folder: not shown
    return sorted(out, key=lambda it: (it["created_at"], it["id"]), reverse=True)   # newest first (ms: same second too)


def _duration(f: Path) -> float:
    from libs.platform.env import ffprobe
    try:
        return round(float(ffprobe(f).get("duration") or 0), 2)
    except (subprocess.SubprocessError, ValueError, OSError):
        return 0.0


def _title(name: str) -> str:
    t = re.sub(r"\s+", " ", Path(name).stem.replace("_", " ")).strip()
    return (t or "Bài không tên")[:200]


def _check_length(f: Path) -> float:
    d = _duration(f)
    if d <= 0:
        raise BeatError("File không phải nhạc (ffprobe không đọc được)")
    if d > MAX_S:
        raise BeatError(f"Bài dài {d / 60:.0f} phút — tối đa {MAX_S // 60} phút")
    return d


def _new_folder() -> tuple[str, Path]:
    root().mkdir(parents=True, exist_ok=True)
    for _ in range(5):
        bid = new_id()
        d = root() / bid
        try:
            d.mkdir()
            return bid, d
        except FileExistsError:
            time.sleep(0.01)
    raise BeatError("Không tạo được thư mục mới")


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="milliseconds")


def add_file(name: str, data: bytes) -> dict:
    """An uploaded song (bytes) → new folder. Refuses what is not audio, or longer than MAX_S."""
    ext = Path(name or "").suffix.lower()
    if ext not in AUDIO_EXT:
        raise BeatError(f"Chỉ nhận file nhạc ({', '.join(e[1:] for e in AUDIO_EXT)})")
    if len(data) > MAX_MB * 1024 * 1024:
        raise BeatError(f"File lớn hơn {MAX_MB} MB")
    bid, d = _new_folder()
    try:
        src = d / f"source{ext}"
        src.write_bytes(data)
        dur = _check_length(src)
        _write(d, {"id": bid, "title": _title(Path(name).name), "created_at": _now(),
                   "source": {"kind": "upload", "name": Path(name).name[:200], "file": src.name, "duration_s": dur}})
        return item(d)
    except BaseException:
        shutil.rmtree(d, ignore_errors=True)
        raise


def add_path(path: Path) -> dict:
    if not path.is_file():
        raise BeatError(f"Không thấy file {path}")
    return add_file(path.name, path.read_bytes())


def add_link(link: str) -> dict:
    """A YouTube or Facebook Reel link → folder (the mp3 comes with fetch()). Same video twice → the folder made the first time."""
    from services.beat.beat_fetch import LinkError, source_link
    try:
        kind, sid, url = source_link(link)
    except LinkError as exc:
        raise BeatError(str(exc)) from exc
    for it in items():
        if it["source"].get("url") == url or (kind == "youtube" and it["source"].get("video_id") == sid):
            return it
    bid, d = _new_folder()
    src = {"kind": "youtube", "video_id": sid, "url": url} if kind == "youtube" else {"kind": "facebook", "source_id": sid, "url": url}
    title = f"YouTube {sid}" if kind == "youtube" else f"Facebook {sid}"
    _write(d, {"id": bid, "title": title, "created_at": _now(), "source": src})
    return item(d)


def _audio_of(video: Path, d: Path) -> Path:
    """The sound of video.mp4 as the song: copied as is when it is AAC (no re-encoding), else mp3."""
    m4a = d / "source.m4a"
    if subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vn", "-map", "0:a:0", "-c:a", "copy", str(m4a)]).returncode == 0:
        return m4a
    m4a.unlink(missing_ok=True)
    mp3 = d / "source.mp3"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(video), "-vn", "-map", "0:a:0", "-c:a", "libmp3lame", "-q:a", "0", str(mp3)], check=True)
    return mp3


def fetch(bid: str, video: bool = False) -> dict:
    """Download the mp3 of a YouTube song into its folder (once) — or, video=True, the video (once): the song is then
    the sound of the video (no second download) and, when the beat exists already, karaoke.mp4 is made."""
    d = folder(bid)
    data = read(bid)
    if data["source"]["kind"] not in ("youtube", "facebook"):
        raise BeatError("Bài này không phải link video (YouTube / Facebook Reel)")
    have_src = source_file(d, data)
    if video and (d / "video.mp4").is_file() or not video and have_src:
        print(f"✔ đã có {'video' if video else 'nhạc'}: {data['title']}", flush=True)
        return item(d)
    from services.beat import beat_fetch
    dl = d / "_dl"
    got = beat_fetch.fetch(data["source"].get("url") or data["source"]["video_id"], dl, video=video)
    dur = _check_length(got)
    if video:
        shutil.move(str(got), str(d / "video.mp4"))
        src = have_src or _audio_of(d / "video.mp4", d)
        data["source"]["video"] = "video.mp4"
    else:
        src = d / "source.mp3"
        shutil.move(str(got), str(src))
    shutil.rmtree(dl, ignore_errors=True)
    title = re.sub(r"\s*\[[A-Za-z0-9_-]{6,32}\]$", "", got.stem).strip() or data["title"]
    data.update(title=title[:200], source={**data["source"], "file": src.name, "duration_s": dur})
    _write(d, data)
    print(f"✔ {title} ({dur / 60:.1f} phút){' · video' if video else ''}", flush=True)
    if video and (d / "beat.wav").is_file():
        make_karaoke(d)
    if video and not lyrics(d):
        try:
            make_lyrics(bid)
        except (BeatError, OSError, ValueError, SystemExit) as exc:   # no subtitles / offline: the sing page offers the rest
            print(f"  ⚠ chưa có lời: {exc}", flush=True)
    return item(d)


KARAOKE_LUFS = -12.0            # the loudness of the original songs (measured −12.5 / −12.6 LUFS); a beat is ~2.5 dB less
MAX_LIFT_DB = 6.0


from libs.platform.env import loudness  # noqa: E402,F401  (moved word for word: media's puppets use it too, ADR-0018)


def karaoke_lift(beat: Path) -> float:
    """dB to add to the beat so the karaoke plays as loud as the original song (never quieter, at most +6 dB)."""
    i = loudness(beat)
    return 0.0 if i is None else round(max(0.0, min(MAX_LIFT_DB, KARAOKE_LUFS - i)), 1)


def make_karaoke(d: Path) -> Path | None:
    """The sound you sing on, as loud as the original (the beat lifted to −12 LUFS, peaks held under −1 dB):
    karaoke.mp4 = the picture of video.mp4 (not re-encoded) + that sound; a song without video → karaoke.m4a."""
    if not (d / "beat.wav").is_file():
        return None
    lift = karaoke_lift(d / "beat.wav")
    af = f"volume={lift}dB,alimiter=limit=0.89:level=false"
    if (d / "video.mp4").is_file():
        out, tmp = d / "karaoke.mp4", d / ".karaoke.mp4"
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(d / "video.mp4"), "-i", str(d / "beat.wav"),
               "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy", "-af", af, "-c:a", "aac", "-b:a", "192k", "-shortest",
               "-movflags", "+faststart", str(tmp)]
    else:
        out, tmp = d / "karaoke.m4a", d / ".karaoke.m4a"
        cmd = ["ffmpeg", "-y", "-v", "error", "-i", str(d / "beat.wav"), "-af", af, "-c:a", "aac", "-b:a", "192k",
               "-movflags", "+faststart", str(tmp)]
    subprocess.run(cmd, check=True)
    os.replace(tmp, out)
    print(f"✅ Karaoke ({'video' if out.suffix == '.mp4' else 'tiếng'}, +{lift} dB cho bằng bản gốc): {out}", flush=True)
    return out


def installed() -> bool:
    return PY.is_file() and (VENV / "bin" / "audio-separator").is_file()


def sep_key(model: str | None) -> str:
    """Key of a model file (result.model of beat.json) — an old separation without one was Demucs."""
    return next((k for k, v in SEPARATORS.items() if v["model"] == model), DEFAULT_SEP)


def separators() -> list[dict]:
    return [{"key": k, "label": v["label"], "note": v["note"], "downloaded": (MODELS / v["model"]).is_file()} for k, v in SEPARATORS.items()]


def status() -> dict:
    return {"separators": separators(), "installed": installed(), "yt_dlp": (VENV / "bin" / "yt-dlp").is_file(),
            "model": any(MODELS.glob("*.th")) and (MODELS / MODEL).is_file(), "venv": str(VENV.relative_to(PROJECT_ROOT)),
            "max_minutes": MAX_S // 60, "max_mb": MAX_MB}


def install() -> None:
    """venv + audio-separator (+ CUDA libs) + yt-dlp, then the Demucs model. Again = update (yt-dlp changes often)."""
    uv = shutil.which("uv") or "uv"
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    cuda = has_cuda()
    pkgs = ["audio-separator[gpu]", "nvidia-curand"] if cuda else ["audio-separator[cpu]"]
    pkgs.append("yt-dlp[default]")
    if not PY.is_file():
        print(f"▶ Tạo venv {VENV}", flush=True)
        subprocess.run([uv, "venv", "--python", "3.11", str(VENV)], check=True, env=env)
    print(f"▶ Cài {' '.join(pkgs)} (lần đầu tải ~3 GB nếu có CUDA)", flush=True)
    subprocess.run([uv, "pip", "install", "--python", str(PY), "--upgrade", *pkgs], check=True, env=env)
    print(f"▶ Tải model {MODEL}", flush=True)
    subprocess.run([str(PY), str(WORKER), "--download", "--models-dir", str(MODELS)], check=True, env=env)
    print("✅ Cài xong" + ("" if cuda else " (không có GPU NVIDIA: tách bằng CPU, chậm hơn)"), flush=True)


def _to_mp3(src: Path, dst: Path) -> None:
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-af", "alimiter=limit=0.89:level=false",
                    "-c:a", "libmp3lame", "-b:a", "320k", str(dst)], check=True)


def run_worker(src_wav: Path, out: Path, crowd: bool, denoise: bool, model: str = MODEL) -> dict:
    """The separation itself, in the separator venv → its JSON summary (last stdout line)."""
    argv = [str(PY), str(WORKER), "--in", str(src_wav), "--out", str(out), "--models-dir", str(MODELS), "--model", model,
            "--bass-guard", str(BASS_GUARD_HZ)] + (["--crowd"] if crowd else []) + (["--denoise"] if denoise else [])
    env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
    p = subprocess.Popen(argv, stdout=subprocess.PIPE, text=True, env=env)
    last = ""
    for line in p.stdout or []:
        line = line.rstrip("\n")
        if line.startswith("{"):
            last = line
        else:
            print(line, flush=True)
    if p.wait() != 0 or not last:
        raise SystemExit(f"✘ Tách beat lỗi (mã {p.returncode}) — xem log phía trên")
    return json.loads(last)


def _version_dir(d: Path, key: str) -> Path:
    return d / VERSIONS / key


def _keep_current(d: Path, data: dict) -> None:
    """A separation made before versions existed (beat.* only): kept as the version of its model, so a new one does
    not overwrite it."""
    res = data.get("result")
    if not res or not (d / "beat.wav").is_file():
        return
    key = sep_key(res.get("model"))
    vd = _version_dir(d, key)
    if (data.get("versions") or {}).get(key) and (vd / "beat.flac").is_file():
        return
    vd.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(d / "beat.wav"), "-c:a", "flac", str(vd / "beat.flac")], check=True)
    for n in ("beat.mp3", "removed.mp3"):
        if (d / n).is_file():
            shutil.copyfile(d / n, vd / n)
    data.setdefault("versions", {})[key] = {**res, "key": key, "label": SEPARATORS[key]["label"]}


def _activate(d: Path, data: dict, key: str) -> None:
    """Version `key` becomes the beat: beat.wav / .mp3 / removed.mp3, karaoke.mp4 rebuilt, the original voice measured
    again for the scoring (it is that version's removed part)."""
    vd = _version_dir(d, key)
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(vd / "beat.flac"), "-c:a", "pcm_s24le", str(d / "beat.wav")], check=True)
    shutil.copyfile(vd / "beat.mp3", d / "beat.mp3")
    shutil.copyfile(vd / "removed.mp3", d / "removed.mp3")
    data["result"] = dict(data["versions"][key])
    _write(d, data)
    (d / REF_PITCH).unlink(missing_ok=True)
    make_karaoke(d)


def split(bid: str, crowd: bool = False, denoise: bool = False, sep: str = DEFAULT_SEP) -> dict:
    """Separate with model `sep` (SEPARATORS) → version versions/<sep>/ (replaces the same model's previous one), which
    becomes the beat in use. Other models' versions stay, to compare (choose_version)."""
    if sep not in SEPARATORS:
        raise BeatError(f"Model tách {sep!r} không có — chọn: {', '.join(SEPARATORS)}")
    d = folder(bid)
    data = read(bid)
    src = source_file(d, data)
    if not src:
        raise BeatError("Chưa có nhạc — bài YouTube: lấy nhạc trước (fetch)")
    if not installed():
        raise SystemExit("✘ Chưa cài công cụ tách beat — ./scripts/beat.sh install (hoặc nút Cài ở tab Tách beat)")
    spec = SEPARATORS[sep]
    print(f"▶ Tách beat: {data['title']} · {spec['label']}" + (" · bỏ vỗ tay" if crowd else "") + (" · giảm tạp âm" if denoise else ""),
          flush=True)
    if not (MODELS / spec["model"]).is_file():
        print(f"  ⤓ lần đầu dùng {spec['label']}: tải model…", flush=True)
    _keep_current(d, data)
    work = d / "_split"
    shutil.rmtree(work, ignore_errors=True)
    work.mkdir()
    vd = _version_dir(d, sep)
    try:
        wav = work / "in.wav"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-ac", "2", "-ar", "44100", "-c:a", "pcm_s16le", str(wav)], check=True)
        res = run_worker(wav, work, crowd, denoise, model=spec["model"])
        vd.mkdir(parents=True, exist_ok=True)
        # FLAC (lossless, about half a wav) for the versions; the beat in use is a 24-bit wav
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(work / "beat.wav"), "-af", "alimiter=limit=0.89:level=false",
                        "-c:a", "flac", "-sample_fmt", "s32", str(vd / "beat.flac")], check=True)
        _to_mp3(vd / "beat.flac", vd / "beat.mp3")
        _to_mp3(work / "removed.wav", vd / "removed.mp3")
    finally:
        shutil.rmtree(work, ignore_errors=True)
    data.setdefault("versions", {})[sep] = {"model": spec["model"], "key": sep, "label": spec["label"], "at": _now(),
                                            "seconds": float(res.get("seconds") or 0), "crowd": crowd, "denoise": denoise,
                                            "bass_guard_hz": BASS_GUARD_HZ}
    _activate(d, data, sep)
    print(f"✅ Beat ({spec['label']}): {d / 'beat.mp3'} ({data['result']['seconds']:.0f} s)", flush=True)
    return item(d)


def choose_version(bid: str, key: str) -> dict:
    """Use another version (already separated) as the beat."""
    d = folder(bid)
    data = read(bid)
    _keep_current(d, data)
    v = (data.get("versions") or {}).get(key)
    if not v or not (_version_dir(d, key) / "beat.flac").is_file():
        raise BeatError(f"Chưa có bản tách {SEPARATORS.get(key, {}).get('label', key)!r} — bấm Tách beat với model đó trước")
    _activate(d, data, key)
    print(f"✅ Đang dùng bản {v['label']}", flush=True)
    return item(d)


def _free(path: Path) -> Path:
    n, out = 2, path
    while out.exists():
        out, n = path.with_name(f"{path.stem}-{n}{path.suffix}"), n + 1
    return out


def to_library(bid: str, note: str = "") -> str:
    """Copy the beat into the music library (+ a .txt note saying where it comes from) → its file name there.
    No licence is written: a beat taken from someone's song is still theirs — the checklist before posting asks."""
    from libs.contracts.music_library import library_dir      # read side (ADR-0018)
    d = folder(bid)
    data = read(bid)
    if not (d / "beat.mp3").is_file():
        raise BeatError("Chưa có beat — bấm Tách beat trước")
    lib = library_dir()
    lib.mkdir(parents=True, exist_ok=True)
    dst = _free(lib / f"{slug(data['title'])}-beat.mp3")
    shutil.copyfile(d / "beat.mp3", dst)
    src = data["source"]
    origin = src.get("url") or f"file {src.get('name') or data['title']}"
    lines = [f"Beat tách từ: {data['title']} ({origin})", f"Tách bằng Demucs trong studio, {data.get('result', {}).get('at', _now())[:10]}."]
    if note.strip():
        lines.append(note.strip()[:1500])
    lines.append("Nhạc gốc của người khác thì beat vẫn thuộc về tác giả: điền giấy phép trước khi đăng.")
    dst.with_suffix(".txt").write_text("\n".join(lines) + "\n", encoding="utf-8")
    data["library"] = dst.name
    _write(d, data)
    return dst.name


def delete(bid: str) -> str:
    """Move the folder to projects/_trash/ (never a hard delete) → where it went, relative to data_dir()."""
    d = folder(bid)
    trash = data_dir() / "_trash"
    trash.mkdir(exist_ok=True)
    dst = _free(trash / f"beat-{bid}-{time.strftime('%Y%m%d-%H%M%S')}")
    shutil.move(str(d), str(dst))
    return str(dst.relative_to(data_dir()))


# ---------------------------------------------------------------- karaoke (docs/KARAOKE-PLAN.md)
REF_PITCH = "ref_pitch.json"                     # pitch of the original voice (removed.mp3), measured once per separation
PITCH_WORKER = Path(__file__).with_name("karaoke_pitch.py")
TAKE_EXT = (".webm", ".ogg", ".m4a", ".mp4", ".mp3", ".wav")
MIN_TAKE_S = 2.0


def takes(d: Path) -> list[dict]:
    """The recordings of a song, oldest first: {n, created_at, file, start_s, duration_s[, score, scored_at]} + has_mix."""
    td = d / "takes"
    out = []
    for f in sorted(td.glob("*.json"), key=lambda p: int(p.stem) if p.stem.isdigit() else 0) if td.is_dir() else []:
        if not f.stem.isdigit():
            continue
        try:
            t = json.loads(f.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        out.append({**t, "has_mix": (td / f"{t['n']}.mix.mp3").is_file()})
    return out


def _take(d: Path, n: int) -> dict:
    f = d / "takes" / f"{int(n)}.json"
    if not f.is_file():
        raise BeatError(f"Không thấy lần hát #{n}")
    return json.loads(f.read_text(encoding="utf-8"))


def _write_take(d: Path, t: dict) -> dict:
    from libs.contracts import schemas
    schemas.validate("karaoke_take", t)
    td = d / "takes"
    fd, tmp = tempfile.mkstemp(dir=td, prefix=".take.")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(t, fh, ensure_ascii=False)
    os.replace(tmp, td / f"{t['n']}.json")
    return t


def _seal(f: Path) -> None:
    """A browser recording (Chrome / Edge MediaRecorder webm) is written as a stream: no duration, no index — ffprobe says
    N/A, so every take looked "too short" (HTTP 400). Rewritten once by ffmpeg (same audio, no re-encoding) it has both."""
    tmp = f.with_name(f".seal-{f.name}")
    ok = subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(f), "-map", "0:a:0", "-c", "copy", str(tmp)]).returncode == 0
    if ok and tmp.is_file() and tmp.stat().st_size > 0:
        os.replace(tmp, f)
    else:
        tmp.unlink(missing_ok=True)


SINGER_MAX = 40
GUEST = "Khách"


def clean_singer(name: str | None) -> str:
    """Who sang: spaces folded, no control characters, ≤ 40 characters; empty → "Khách"."""
    t = "".join(c for c in str(name or "") if c.isprintable())
    t = re.sub(r"\s+", " ", t).strip()[:SINGER_MAX].strip()
    return t or GUEST


def add_take(bid: str, name: str, data: bytes, start_s: float = 0.0, singer: str = "") -> dict:
    """A recording of you singing (browser mic: webm / mp4; or a file) from second `start_s` of the song, by `singer`."""
    d = folder(bid)
    if not (d / "removed.mp3").is_file():
        raise BeatError("Chưa tách beat — chấm điểm cần giọng gốc của bài")
    ext = Path(name or "").suffix.lower()
    if ext not in TAKE_EXT:
        raise BeatError(f"Bản thu phải là {', '.join(e[1:] for e in TAKE_EXT)}")
    if len(data) > MAX_TAKE_MB * 1024 * 1024:
        raise BeatError(f"Bản thu lớn hơn {MAX_TAKE_MB} MB")
    if not 0 <= start_s <= MAX_S:
        raise BeatError("Thời điểm bắt đầu không hợp lệ")
    td = d / "takes"
    td.mkdir(exist_ok=True)
    counter = td / ".last"                                 # numbers never come back after a delete
    last = int(counter.read_text().strip() or 0) if counter.is_file() and counter.read_text().strip().isdigit() else 0
    n = max([t["n"] for t in takes(d)] + [last]) + 1
    f = td / f"{n}{ext}"
    f.write_bytes(data)
    _seal(f)
    dur = _duration(f)
    if dur < MIN_TAKE_S or dur > MAX_S:
        f.unlink(missing_ok=True)
        raise BeatError(f"Bản thu quá ngắn (cần ≥ {MIN_TAKE_S:.0f} giây) hoặc không đọc được" if dur < MIN_TAKE_S
                        else "Bản thu dài hơn cả bài")
    counter.write_text(str(n))                             # only for a take that was kept
    return _write_take(d, {"n": n, "created_at": _now(), "file": f.name, "start_s": round(float(start_s), 2), "duration_s": dur,
                           "singer": clean_singer(singer)})


def set_singer(bid: str, n: int, singer: str) -> dict:
    """Name who sang take n (forgotten before singing, or a typo)."""
    d = folder(bid)
    t = {k: v for k, v in _take(d, n).items() if k != "has_mix"}
    t["singer"] = clean_singer(singer)
    return _write_take(d, t)


DAY_RE = re.compile(r"^\d{4}-\d{2}-\d{2}\Z")


def history(day_from: str = "", day_to: str = "", singer: str = "") -> dict:
    """Every take of every song, newest first, between two days (YYYY-MM-DD, included) and / or by one singer →
    {rows, singers: [{singer, takes, scored, avg, best, last_at}], names}. The averages count scored takes only."""
    for v in (day_from, day_to):
        if v and not DAY_RE.match(v):
            raise BeatError("Ngày phải dạng YYYY-MM-DD")
    rows, names = [], set()
    for it in items():
        d = root() / it["id"]
        for t in takes(d):
            who = t.get("singer") or GUEST
            names.add(who)
            day = str(t.get("created_at", ""))[:10]
            if (day_from and day < day_from) or (day_to and day > day_to) or (singer and who != singer):
                continue
            sc = t.get("score") or {}
            rows.append({"id": it["id"], "title": it["title"], "n": t["n"], "singer": who, "created_at": t.get("created_at"),
                         "start_s": t.get("start_s"), "duration_s": t.get("duration_s"), "has_mix": t.get("has_mix", False),
                         "total": sc.get("total"), "pitch": sc.get("pitch"), "rhythm": sc.get("rhythm"),
                         "completeness": sc.get("completeness")})
    rows.sort(key=lambda r: str(r["created_at"]), reverse=True)
    stats: dict[str, dict] = {}
    for r in rows:
        s_ = stats.setdefault(r["singer"], {"singer": r["singer"], "takes": 0, "scored": 0, "sum": 0, "best": None, "last_at": r["created_at"]})
        s_["takes"] += 1
        if r["total"] is not None:
            s_["scored"] += 1
            s_["sum"] += r["total"]
            s_["best"] = r["total"] if s_["best"] is None else max(s_["best"], r["total"])
    singers = [{k: v for k, v in s_.items() if k != "sum"} | {"avg": round(s_["sum"] / s_["scored"], 1) if s_["scored"] else None}
               for s_ in stats.values()]
    singers.sort(key=lambda x: (x["avg"] is None, -(x["avg"] or 0), x["singer"]))
    return {"rows": rows, "singers": singers, "names": sorted(names)}


def delete_take(bid: str, n: int) -> str:
    """Move the recording (+ its score, mix) to projects/_trash/ → where it went."""
    d = folder(bid)
    t = _take(d, n)
    dst = _free(data_dir() / "_trash" / f"beat-{bid}-take{t['n']}-{time.strftime('%Y%m%d-%H%M%S')}")
    dst.mkdir(parents=True)
    for f in (d / "takes").glob(f"{t['n']}.*"):
        shutil.move(str(f), str(dst / f.name))
    return str(dst.relative_to(data_dir()))


def run_pitch(src: Path, out: Path) -> dict:
    """Pitch + loudness of a voice file (services/beat/karaoke_pitch.py in the separator venv) → its track."""
    if not installed():
        raise SystemExit("✘ Chưa cài công cụ tách beat — ./scripts/beat.sh install")
    with tempfile.TemporaryDirectory() as tmp:
        wav = Path(tmp) / "v.wav"
        subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src), "-ac", "1", "-ar", "16000", str(wav)], check=True)
        env = {k: v for k, v in os.environ.items() if k != "VIRTUAL_ENV"}
        subprocess.run([str(PY), str(PITCH_WORKER), "--in", str(wav), "--out", str(out)], check=True, env=env,
                       stdout=subprocess.DEVNULL)
    return json.loads(out.read_text(encoding="utf-8"))


def ref_track(d: Path) -> dict:
    f = d / REF_PITCH
    if f.is_file() and f.stat().st_mtime >= (d / "removed.mp3").stat().st_mtime:
        return json.loads(f.read_text(encoding="utf-8"))
    print("▶ Đo cao độ giọng gốc (1 lần cho mỗi lần tách, ~30 giây)…", flush=True)
    return run_pitch(d / "removed.mp3", f)


def _mix(d: Path, t: dict, offset_ms: int) -> None:
    """takes/<n>.mix.mp3: you + the beat, lined up (latency removed) — what you hear when you play a take back."""
    song_t0 = t["start_s"] + offset_ms / 1000
    beat_ss, take_trim = (song_t0, 0.0) if song_t0 >= 0 else (0.0, -song_t0)
    out = d / "takes" / f"{t['n']}.mix.mp3"
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-ss", f"{beat_ss:.3f}", "-i", str(d / "beat.wav"),
                    "-i", str(d / "takes" / t["file"]), "-filter_complex",
                    # the voice levelled first: a browser mic without AGC records ~ −40 dB, it vanished under the beat
                    f"[0:a]volume=0.7[b];[1:a]atrim=start={take_trim:.3f},asetpts=PTS-STARTPTS,aresample=44100,highpass=f=80,"
                    "acompressor=threshold=-28dB:ratio=3:attack=5:release=120,loudnorm=I=-16:TP=-2:LRA=11,aresample=44100,"
                    "pan=stereo|c0=c0|c1=c0[v];"
                    "[b][v]amix=inputs=2:normalize=0:duration=shortest,alimiter=limit=0.89:level=false",
                    "-c:a", "libmp3lame", "-b:a", "192k", str(out)], check=True)


def pitch_scored(data: dict) -> bool:
    """Score the pitch of this song (default) — off for a rap / spoken song (set on the sing page)."""
    return bool((data.get("karaoke") or {}).get("pitch", True))


def set_pitch_scored(bid: str, on: bool) -> dict:
    d = folder(bid)
    data = read(bid)
    data["karaoke"] = {**(data.get("karaoke") or {}), "pitch": bool(on)}
    _write(d, data)
    return item(d)


def score_take(bid: str, n: int) -> dict:
    from services.beat import karaoke_score
    d = folder(bid)
    t = _take(d, n)
    if not (d / "removed.mp3").is_file():
        raise BeatError("Chưa tách beat — chấm điểm cần giọng gốc của bài")
    print(f"▶ Chấm lần hát #{t['n']} · {read(bid)['title']}", flush=True)
    ref = ref_track(d)
    print("▶ Đo cao độ bản thu…", flush=True)
    with tempfile.TemporaryDirectory() as tmp:
        take = run_pitch(d / "takes" / t["file"], Path(tmp) / "take.json")
    res = karaoke_score.score(ref, take, t["start_s"], pitched=pitch_scored(read(bid)))
    t = {k: v for k, v in t.items() if k != "has_mix"}
    t.update(score=res, scored_at=_now())
    _write_take(d, t)
    if (d / "beat.wav").is_file():
        _mix(d, t, res["offset_ms"])
    print(f"✅ {res['total']} điểm — {res['comment']}" + (f" · lệch micro {res['offset_ms']} ms" if res["offset_ms"] else ""), flush=True)
    return t


# ---------------------------------------------------------------- lyrics (docs/KARAOKE-PLAN.md K6)
LYRICS = "lyrics.json"          # timed lines shown on the karaoke video (schemas/beat_lyrics.schema.json)
LYRICS_TEXT = "lyrics.txt"      # plain lyrics you pasted (no times): matched on YouTube's captions, or synced by hand


def lyrics(d: Path) -> dict | None:
    f = d / LYRICS
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
    except (OSError, ValueError):
        return None


def _write_lyrics(d: Path, data: dict) -> dict:
    from libs.contracts import schemas
    schemas.validate("beat_lyrics", data)
    fd, tmp = tempfile.mkstemp(dir=d, prefix=".lyrics.")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(data, fh, ensure_ascii=False)
    os.replace(tmp, d / LYRICS)
    return data


def _pause_fn(d: Path):
    """pause(t) from the loudness of the separated voice (the pitch track of the original voice, measured once)."""
    from services.beat import lyrics as L
    if not (d / "removed.mp3").is_file() or not installed():
        return None
    try:
        tr = ref_track(d)
        return L.pause_from(tr["rms"], tr["hop_s"])
    except (OSError, ValueError, KeyError, subprocess.SubprocessError, SystemExit):
        return None


def lyrics_text(d: Path) -> tuple[list[str], str]:
    """Lyrics text known for this song, best first → (lines, from): what you pasted, else the lyrics written in the
    YouTube description. Used to time the lyrics, and to fill the editor / tap sync."""
    from services.beat import lyrics as L
    pasted = (d / LYRICS_TEXT).read_text(encoding="utf-8") if (d / LYRICS_TEXT).is_file() else ""
    if pasted.strip():
        return L.clean_lines(pasted), "pasted"
    desc = d / "subs" / "description.txt"
    lines = L.description_lyrics(desc.read_text(encoding="utf-8")) if desc.is_file() else []
    return (lines, "description") if lines else ([], "")


def make_lyrics(bid: str) -> dict:
    """YouTube song → lyrics.json. Text, best first: what you pasted > the uploader's timed subtitles (used with their
    own times) > the uploader's untimed subtitles > lyrics in the video description. Times: YouTube's automatic
    captions (Whisper is not used: on "Mưa Đá 2.0" its line times were off by ~76 s, the captions by 0.1 s). A part the
    lyrics write once but the song sings again (chorus) is matched again (lyrics.align_repeats). No text at all: the
    captions' own words, cut into lines where the separated voice breathes."""
    from services.beat import lyrics as L
    from services.beat import beat_fetch
    d = folder(bid)
    data = read(bid)
    if data["source"]["kind"] != "youtube":
        raise BeatError("Bài tải file lên: dán lời có thời gian (LRC) hoặc canh lời bằng tay trên trang hát")
    print("▶ Lấy phụ đề / lời của video trên YouTube…", flush=True)
    subs = beat_fetch.fetch_subs(data["source"]["video_id"], d / "subs")
    heard = L.auto_words(subs["auto"]) if subs.get("auto") else []
    man_text, timed = L.subtitle_lyrics(subs["manual"]) if subs.get("manual") else ([], None)
    text, frm = lyrics_text(d)
    label = {"pasted": "lời bạn dán", "description": "lời trong mô tả video"}.get(frm, "")
    if frm == "pasted":
        timed = None                                            # yours wins over the uploader's
    elif not timed and man_text:
        text, label = man_text, "phụ đề của người đăng"
    if timed:
        lines, share = L.refine(timed, heard) if heard else (timed, 0.0)
        src, note = "youtube", f"phụ đề của người đăng, {round(share * 100)}% câu canh được từng chữ"
    elif text and heard:
        lines, share = L.align_repeats(text, heard)
        lines, extra = L.fill_gaps(lines, heard, _pause_fn(d))
        src, note = "youtube_align", (f"{label} canh theo phụ đề tự động ({round(share * 100)}% tiếng hát có lời)"
                                      + (f", {extra} câu chữ nghiêng là máy nghe (lời không có)" if extra else ""))
    elif heard:
        print("▶ Chia câu theo chỗ ca sĩ nghỉ (đo độ to giọng đã tách)…", flush=True)
        lines, share = L.group(heard, _pause_fn(d)), 1.0
        src, note = "youtube_auto", "chữ máy nghe từ phụ đề tự động (có thể sai — dán lời đúng ở Sửa lời)"
    elif text:
        raise BeatError(f"Có {label} nhưng YouTube không có phụ đề tự động để canh thời gian — dùng Canh lời bằng tay "
                        "(lời đã điền sẵn)")
    else:
        raise BeatError("Video này không có phụ đề trên YouTube — dán lời có thời gian (LRC) hoặc canh lời bằng tay")
    dur = data["source"].get("duration_s") or 0
    lines = [ln for ln in lines if not dur or ln["start"] < dur]
    # offset back to 0: it was set for the old lyrics' timing (on "Cách Em 1 Milimet" +3 s for the machine-heard lines;
    # the rebuilt ones start within 0.2 s of the voice)
    out = _write_lyrics(d, {"source": src, "note": note[:200], "made_at": _now(), "offset_s": 0.0, "lines": lines})
    print(f"✅ Lời: {len(lines)} câu · {note}", flush=True)
    return out


def save_lyrics(bid: str, lrc: str | None = None, text: str | None = None, offset_s: float | None = None) -> dict:
    """From the sing page: an LRC (timed lines, by hand / tap sync), plain lyrics (kept in lyrics.txt), or only the
    offset (lyrics early / late). → {lyrics, text}."""
    from services.beat import lyrics as L
    d = folder(bid)
    old = lyrics(d)
    if text is not None:
        if text.strip():
            (d / LYRICS_TEXT).write_text(text.strip()[:20000] + "\n", encoding="utf-8")
        else:
            (d / LYRICS_TEXT).unlink(missing_ok=True)
    if lrc is not None:
        if not L.has_timestamps(lrc):
            raise BeatError("Lời chưa có thời gian [mm:ss.xx] — dùng Canh lời bằng tay, hoặc dán vào ô Lời không thời gian")
        lines = L.parse_lrc(lrc, (old or {}).get("lines"))
        old = _write_lyrics(d, {"source": "manual", "note": "sửa tay", "made_at": _now(),
                                "offset_s": float((old or {}).get("offset_s") or 0), "lines": lines})
    if offset_s is not None:
        if not old:
            raise BeatError("Chưa có lời để chỉnh sớm / trễ")
        if not -10 <= offset_s <= 10:
            raise BeatError("Độ lệch lời trong khoảng −10…10 giây")
        old = _write_lyrics(d, {**old, "offset_s": round(float(offset_s), 2)})
    return {"lyrics": old, "text": (d / LYRICS_TEXT).read_text(encoding="utf-8") if (d / LYRICS_TEXT).is_file() else ""}


def _is_link(s: str) -> bool:
    return s.startswith(("http://", "https://")) or "youtu.be/" in s or "youtube.com/" in s


def main(args: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Tách beat: bỏ lời (và vỗ tay, tạp âm) khỏi 1 bài nhạc")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("status")
    sub.add_parser("install")
    sub.add_parser("list")
    for name in ("new", "run"):
        p = sub.add_parser(name)
        p.add_argument("what", help="file nhạc hoặc link YouTube")
        if name == "run":
            p.add_argument("--crowd", action="store_true", help="bỏ cả tiếng vỗ tay / đám đông (bản live)")
            p.add_argument("--denoise", action="store_true", help="giảm tạp âm (bản thu kém)")
    p = sub.add_parser("fetch")
    p.add_argument("id")
    p.add_argument("--split", action="store_true", help="lấy nhạc xong thì tách beat luôn")
    p.add_argument("--crowd", action="store_true")
    p.add_argument("--denoise", action="store_true")
    p = sub.add_parser("split")
    p.add_argument("id")
    p.add_argument("--crowd", action="store_true")
    p.add_argument("--denoise", action="store_true")
    for name in ("split", "run", "fetch"):
        sub.choices[name].add_argument("--model", default=DEFAULT_SEP, choices=list(SEPARATORS),
                                       help="model bỏ lời: " + " · ".join(f"{k} = {v['label']}" for k, v in SEPARATORS.items()))
    p = sub.add_parser("use", help="dùng một bản đã tách (model khác) làm beat")
    p.add_argument("id")
    p.add_argument("model", choices=list(SEPARATORS))
    p = sub.add_parser("lyrics", help="karaoke: lấy lời + thời gian từ phụ đề YouTube")
    p.add_argument("id")
    p = sub.add_parser("score", help="karaoke: chấm 1 lần hát")
    p.add_argument("id")
    p.add_argument("take", type=int)
    for name in ("fetch", "run"):
        sub.choices[name].add_argument("--video", action="store_true", help="tải cả video (karaoke)")
    a = ap.parse_args(args)
    from libs.platform import result
    try:
        if a.cmd == "status":
            s = status()
            result.data(**s)
            print(("✅ đã cài" if s["installed"] else "✘ chưa cài (./scripts/beat.sh install)") + f" · venv {s['venv']}"
                  + (" · model Demucs có sẵn" if s["model"] else " · model chưa tải") + (" · yt-dlp có" if s["yt_dlp"] else ""))
            return 0 if s["installed"] else 3
        if a.cmd == "install":
            install()
            return 0
        if a.cmd == "list":
            for it in items():
                print(f"{it['id']}  {'✔ beat' if it['has_beat'] else ('· nhạc' if it['has_source'] else '· chưa tải')}  {it['title']}")
            return 0
        if a.cmd in ("new", "run"):
            it = add_link(a.what) if _is_link(a.what) else add_path(Path(a.what))
            print(f"✔ {it['id']} · {it['title']}", flush=True)
            result.data(id=it["id"])
            if a.cmd == "new":
                return 0
            if it["source"]["kind"] in ("youtube", "facebook"):
                fetch(it["id"], video=a.video)
            it = split(it["id"], a.crowd, a.denoise, a.model)
        elif a.cmd == "use":
            it = choose_version(a.id, a.model)
        elif a.cmd == "lyrics":
            ly = make_lyrics(a.id)
            result.data(id=a.id, lines=len(ly["lines"]), source=ly["source"])
            return 0
        elif a.cmd == "score":
            t = score_take(a.id, a.take)
            result.data(id=a.id, take=t["n"], total=t["score"]["total"])
            return 0
        elif a.cmd == "fetch":
            it = fetch(a.id, video=a.video)
            if a.split:
                it = split(a.id, a.crowd, a.denoise, a.model)
        else:
            it = split(a.id, a.crowd, a.denoise, a.model)
        result.data(id=it["id"], beat=it["has_beat"], title=it["title"])
        return 0
    except BeatError as exc:
        raise SystemExit(f"✘ {exc}") from exc


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("beat", main))
