"""YouTube link → mp3 on this machine, the input of the *Tách beat* tab (docs/BEAT-PLAN.md).

  uv run python -m services.beat.beat_fetch <link youtube> [--out <dir>] [--json]

yt-dlp (installed in the separator venv by ./scripts/beat_trial.sh install) downloads the audio of ONE video and ffmpeg
turns it into mp3. The link is never handed to yt-dlp as typed: only the 11-character video id is taken from it
(youtube.com/watch?v=… · youtu.be/… · /shorts/… · music.youtube.com · m.youtube.com) and a canonical
https://www.youtube.com/watch?v=<id> is rebuilt — no playlist, no other site, no option smuggled in the URL.
Limits: ≤ 15 minutes, not a live stream, ≤ 200 MB.

Only for audio you may use (your own upload, Creative Commons, licensed): YouTube's terms do not allow downloading
other people's videos, and a beat taken from someone's song is still theirs (Content ID).
"""

from __future__ import annotations

import argparse
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

from libs.platform.platform import PROJECT_ROOT, data_dir

VENV = PROJECT_ROOT / "models" / "venvs" / "separator"
MAX_S = 15 * 60
MAX_MB = 200
ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}\Z")
HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
PATH_ID = re.compile(r"^/(shorts|embed|live|v)/([A-Za-z0-9_-]{11})/?\Z")


class LinkError(ValueError):
    pass


def video_id(link: str) -> str:
    """The video id of a YouTube link, or LinkError (other site, playlist only, malformed)."""
    raw = (link or "").strip()
    if ID_RE.match(raw):
        return raw
    if raw and "://" not in raw:
        raw = "https://" + raw
    try:
        u = urlsplit(raw)
    except ValueError as exc:
        raise LinkError("link không hợp lệ") from exc
    host = (u.hostname or "").lower()
    if u.scheme not in ("http", "https") or u.username or u.password:
        raise LinkError("link phải là https://www.youtube.com/… hoặc https://youtu.be/…")
    vid = ""
    if host == "youtu.be":
        vid = u.path.strip("/")
    elif host in HOSTS:
        if u.path == "/watch":
            vid = (parse_qs(u.query).get("v") or [""])[0]
        elif m := PATH_ID.match(u.path):
            vid = m.group(2)
    else:
        raise LinkError("chỉ nhận link YouTube (youtube.com, youtu.be)")
    if not ID_RE.match(vid):
        raise LinkError("không thấy mã video trong link (link playlist / kênh không dùng được — mở 1 video rồi copy link)")
    return vid


def canonical(vid: str) -> str:
    return f"https://www.youtube.com/watch?v={vid}"


def ytdlp() -> Path | None:
    exe = VENV / "bin" / "yt-dlp"
    return exe if exe.is_file() else None


def js_runtime() -> list[str]:
    """yt-dlp needs a JavaScript runtime for YouTube; it uses deno by itself, node only when told."""
    if shutil.which("deno"):
        return []
    return ["--js-runtimes", "node"] if shutil.which("node") else []


MAX_VIDEO_MB = 500
MAX_HEIGHT = 1080


def argv(exe: Path, vid: str, out: Path, video: bool = False) -> list[str]:
    """video: mp4 ≤ 1080p, H.264 + AAC preferred (plays in every browser, Safari too); else the audio as mp3."""
    what = (["-f", "bv*+ba/b", "-S", f"res:{MAX_HEIGHT},vcodec:h264,acodec:m4a", "--merge-output-format", "mp4"] if video
            else ["-f", "bestaudio/best", "-x", "--audio-format", "mp3", "--audio-quality", "0"])
    return [str(exe), "--no-playlist", "--no-config", "--windows-filenames",
            "--match-filter", f"duration <= {MAX_S} & !is_live", "--max-filesize", f"{MAX_VIDEO_MB if video else MAX_MB}M",
            *what, *js_runtime(),
            "-o", str(out / "%(title).80B [%(id)s].%(ext)s"),
            "--print", "after_move:filepath", "--progress", "--newline",
            "--", canonical(vid)]


def fetch_subs(link: str, out: Path) -> dict:
    """Subtitles + description of one video, no media (a few KB, seconds) → {"manual", "auto", "description"} (None = none).
    manual = made by the uploader (Vietnamese, else English): on lyric videos the lyrics, sometimes timed per line;
    auto = YouTube's own speech recognition in the video's language (`-orig`), with a time per word."""
    vid = video_id(link)
    exe = ytdlp()
    if not exe:
        raise SystemExit("Chưa có yt-dlp — chạy ./scripts/beat.sh install")
    out.mkdir(parents=True, exist_ok=True)
    got: dict = {}
    for kind, flag, langs in (("manual", "--write-subs", "vi.*,vi,en.*,en"), ("auto", "--write-auto-subs", "vi-orig,en-orig,.*-orig")):
        have = sorted(out.glob(f"{kind}.*.vtt"))
        if not have:
            subprocess.run([str(exe), "--no-playlist", "--no-config", "--skip-download", flag, "--sub-langs", langs,
                            "--sub-format", "vtt", *js_runtime(), "-o", str(out / f"{kind}.%(ext)s"), "--", canonical(vid)],
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            have = sorted(out.glob(f"{kind}.*.vtt"))
        pick = next((f for pref in (".vi", ".en", "") for f in have if pref in f.name), None)
        got[kind] = pick.read_text(encoding="utf-8") if pick else None
    desc = out / "description.txt"                      # lyrics are often written there ("Lời bài hát:")
    if not desc.is_file():
        p = subprocess.run([str(exe), "--no-playlist", "--no-config", "--skip-download", "--print", "description", *js_runtime(),
                            "--", canonical(vid)], capture_output=True, text=True)
        if p.returncode == 0:
            desc.write_text(p.stdout, encoding="utf-8")
    got["description"] = desc.read_text(encoding="utf-8") if desc.is_file() else None
    return got


def default_out() -> Path:
    return data_dir() / "_beat" / "_in"


def fetch(link: str, out: Path, video: bool = False) -> Path:
    """→ the mp3 (or, video=True, the mp4) of one video, in `out`; the same video is not downloaded twice."""
    vid = video_id(link)
    ext = ".mp4" if video else ".mp3"
    exe = ytdlp()
    if not exe:
        raise SystemExit("Chưa có yt-dlp — chạy ./scripts/beat_trial.sh install")
    out.mkdir(parents=True, exist_ok=True)
    have = sorted(out.glob(f"*[[]{vid}[]]{ext}"))
    if have:
        print(f"✔ đã tải trước đó: {have[0].name}", flush=True)
        return have[0]
    p = subprocess.run(argv(exe, vid, out, video), stdout=subprocess.PIPE, text=True)
    lines = [ln.strip() for ln in (p.stdout or "").splitlines() if ln.strip()]
    for ln in lines:
        if not ln.endswith(ext):
            print(ln, flush=True)                                  # progress lines
    got = [Path(ln) for ln in lines if ln.endswith(ext) and Path(ln).is_file()]
    if p.returncode != 0 or not got:
        raise SystemExit(f"✘ Không tải được {canonical(vid)} (yt-dlp mã {p.returncode}) — video riêng tư / giới hạn tuổi / "
                         f"dài hơn {MAX_S // 60} phút / đang live, hoặc yt-dlp cũ: chạy lại ./scripts/beat_trial.sh install")
    return got[0]


def main(args: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Link YouTube → mp3 (đầu vào của Tách beat)")
    ap.add_argument("link")
    ap.add_argument("--out", type=Path, default=None, help="thư mục lưu (mặc định <data_dir>/_beat/_in)")
    a = ap.parse_args(args)
    try:
        f = fetch(a.link, a.out or default_out())
    except LinkError as exc:
        raise SystemExit(f"✘ {exc}") from exc
    from libs.platform import result
    result.data(file=str(f), video_id=video_id(a.link))
    print(f"✅ {f}", flush=True)
    return 0


if __name__ == "__main__":
    from libs.platform import result   # --json · STUDIO_RESULT (libs/platform/result.py)
    raise SystemExit(result.run("beat_fetch", main))
