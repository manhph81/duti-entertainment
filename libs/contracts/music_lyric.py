"""Lồng nhạc + chạy lyric (ADR-0065, pipelines/music-lyric.yaml) — shared contract for music-lyric jobs.

Background: a video (YouTube/Reel link, Tách beat song, or uploaded video) OR a single uploaded image.
Audio: the video's own audio (with vocals kept), a track of library/music/, or an uploaded audio file.
Lyrics: pasted text / .lrc / .srt / auto-extracted, rendered with one of the 5 ASS presets (LYRIC_STYLES).
"""

from __future__ import annotations

import re
import unicodedata

from libs.contracts import dub as dub_contract
from libs.contracts.youtube import LinkError, source_link

PIPELINE = "music-lyric"
LYRICS_FILE = "lyrics.txt"
LYRICS_MAX = 20000

BG_KINDS = ("youtube", "beat", "upload_video", "upload_image")
AUDIO_KINDS = ("video", "library", "upload")
LYRIC_STYLES = ("typewriter_left", "karaoke_amber", "scroll_3line", "pop_center", "minimal_box")
LYRIC_STYLE_LABELS = {
    "typewriter_left": "Đánh máy giữa-trái (như video mẫu)",
    "karaoke_amber": "Karaoke tô vàng (đáy màn hình)",
    "scroll_3line": "Cuộn 3 dòng (giữa màn hình)",
    "pop_center": "Nhấn từng cụm (giữa màn hình)",
    "minimal_box": "Chữ mảnh + hộp nền mờ",
}
LYRIC_POSITIONS = ("auto", "top", "middle", "bottom")
IMAGE_EXT_RE = re.compile(r"^[\w .()-]{1,120}\.(jpg|jpeg|png|webp)$", re.I)
VIDEO_EXT_RE = re.compile(r"^[\w .()-]{1,120}\.(mp4|mov|webm|mkv)$", re.I)
AUDIO_EXT_RE = dub_contract.TRACK_RE
AUDIO_UPLOAD_EXT_RE = re.compile(r"^[\w .()-]{1,120}\.(wav|mp3|m4a|flac|ogg|mp4|mov|webm)$", re.I)


class MusicLyricError(ValueError):
    """Bad music-lyric input / option — shown to the person as it is."""


def is_music_lyric(brief: dict | None) -> bool:
    return bool(brief and brief.get("pipeline") == PIPELINE)


def strip_vi_accents(text: str) -> str:
    """Remove Vietnamese tone/diacritic marks for aesthetic lyric presets (e.g. 'màn đêm' -> 'man dem')."""
    nfd = unicodedata.normalize("NFD", text.replace("đ", "d").replace("Đ", "D"))
    return "".join(ch for ch in nfd if not unicodedata.combining(ch))


# What Whisper "hears" in music without words: sign-offs of the videos it was trained on (job 0068, 2026-12-21: "Hãy
# subscribe cho kênh Ghiền Mì Gõ…" burned twice into the outro). Whole phrases only, no diacritics — never one common word.
_OUTROS = re.compile(r"\b(?:" + "|".join((
    r"(?:hay )?(?:subscribe|dang ky|dang ki)(?: cho)? kenh(?: \w+){0,4}? de khong bo lo(?: nhung)? video(?: hap dan| moi nhat| moi)?",
    r"(?:hay )?subscribe cho kenh(?: ghien mi go)?",
    r"ghien mi go(?: de khong bo lo(?: nhung)? video(?: hap dan)?)?",
    r"cam on (?:cac ban|quy vi) da (?:theo doi|xem|lang nghe)(?: video(?: nay)?)?",
    r"hen gap lai(?: cac ban)?(?: trong| o)?(?: nhung)? video (?:tiep theo|sau)",
    r"subtitles by the amaraorg community", r"thanks for watching")) + r")\b")
_COLLAPSED_RUN = 6                              # this many words in a row lasting no time at all: nobody sang them


def drop_invented(heard: list[dict]) -> tuple[list[dict], list[str]]:
    """Whisper words [{w, start, end}] → (words really sung, the invented phrases left out)."""
    text, owner = "", []                       # the words without diacritics in one string · char → index of its word
    for i, w in enumerate(heard):
        k = re.sub(r"[^a-z0-9]", "", strip_vi_accents(str(w.get("w") or "")).lower())
        if k:
            text += k + " "
            owner += [i] * (len(k) + 1)
    spans = [(owner[m.start()], owner[m.end() - 1]) for m in _OUTROS.finditer(text)]
    run = 0
    for i in range(len(heard) + 1):
        if i < len(heard) and float(heard[i]["end"]) - float(heard[i]["start"]) <= 0.02:
            run += 1
            continue
        if run >= _COLLAPSED_RUN:
            spans.append((i - run, i - 1))
        run = 0
    bad = {i for a, b in spans for i in range(a, b + 1)}
    dropped, last = [], -2
    for i in sorted(bad):
        if i == last + 1:
            dropped[-1] += f" {heard[i]['w']}"
        else:
            dropped.append(str(heard[i]["w"]))
        last = i
    return [w for i, w in enumerate(heard) if i not in bad], dropped


def lyric_lines(words_doc: dict | None) -> list[str]:
    """The lines on screen (assets/voice/words.json, hand edits included)."""
    return [t for ln in (words_doc or {}).get("lines") or [] if (t := " ".join(str(ln.get("text") or "").split()))]


def clean_lyrics(text: str | None) -> str:
    """Normalize line endings and strip excessive blank lines; empty string allowed when auto-extracting."""
    if not text:
        return ""
    lines = [ln.strip() for ln in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    if len(out) > LYRICS_MAX:
        raise MusicLyricError(f"Lời bài hát dài {len(out)} ký tự — tối đa {LYRICS_MAX}")
    return out


def music_lyric_block(
    *,
    bg_kind: str,
    licence: str,
    link: str | None = None,
    beat_id: str | None = None,
    bg_file: str | None = None,
    audio_kind: str = "video",
    music_track: str | None = None,
    audio_file: str | None = None,
    lyric_style: str = "typewriter_left",
    lyric_pos: str = "auto",
    strip_accents: bool = False,
    overlay_dim: float = 0.35,
    ken_burns: bool = True,
    fit_mode: str = "blur",
    music_db: float = 0.0,
    start_s: float | None = None,
    end_s: float | None = None,
) -> dict:
    """Validate and build `brief.music_lyric` (schemas/brief.schema.json)."""
    if bg_kind not in BG_KINDS:
        raise MusicLyricError(f"Nguồn nền không hợp lệ: {bg_kind}")
    if licence not in dub_contract.LICENCES:
        raise MusicLyricError("Chọn nguồn quyền dùng của nền/nhạc: " + " · ".join(dub_contract.LICENCE_LABELS[k] for k in dub_contract.LICENCES))
    if audio_kind not in AUDIO_KINDS:
        raise MusicLyricError(f"Nguồn nhạc không hợp lệ: {audio_kind}")
    if lyric_style not in LYRIC_STYLES:
        raise MusicLyricError(f"Mẫu hiển thị lyrics không hợp lệ: {lyric_style}")
    if lyric_pos not in LYRIC_POSITIONS:
        raise MusicLyricError(f"Vị trí lyrics không hợp lệ: {lyric_pos}")
    if fit_mode not in dub_contract.FIT_MODES:
        raise MusicLyricError("Khung khác gốc: blur (phông mờ) hoặc crop (cắt giữa)")
    if not 0.0 <= overlay_dim <= 0.7:
        raise MusicLyricError("Độ tối nền: 0 … 0.7 (0% – 70%)")
    if not -24.0 <= music_db <= 0.0:
        raise MusicLyricError("Âm lượng nhạc: −24 … 0 dB")

    out: dict = {
        "bg_kind": bg_kind,
        "licence": licence,
        "audio_kind": audio_kind,
        "lyric_style": lyric_style,
        "lyric_pos": lyric_pos,
        "strip_accents": bool(strip_accents),
        "overlay_dim": round(float(overlay_dim), 2),
        "ken_burns": bool(ken_burns),
        "fit_mode": fit_mode,
        "music_db": float(music_db),
    }

    if bg_kind == "youtube":
        if not link:
            raise MusicLyricError("Cần link YouTube / Facebook Reel cho nền video")
        try:
            kind, sid, url = source_link(link)
        except LinkError as exc:
            raise MusicLyricError(str(exc)) from exc
        if kind == "youtube":
            out["video_id"] = sid
        else:
            out["url"] = url
    elif bg_kind == "beat":
        if not beat_id:
            raise MusicLyricError("Chọn một bài ở tab Tách beat")
        out["beat_id"] = str(beat_id)
    elif bg_kind == "upload_image":
        if not bg_file or not IMAGE_EXT_RE.match(bg_file):
            raise MusicLyricError("Nền ảnh cần file .jpg, .jpeg, .png hoặc .webp")
        out["bg_file"] = bg_file
        if audio_kind == "video":
            raise MusicLyricError("Nền là ảnh tĩnh nên không có tiếng gốc — chọn nhạc thư viện hoặc tải file nhạc")
    elif bg_kind == "upload_video":
        if not bg_file or not VIDEO_EXT_RE.match(bg_file):
            raise MusicLyricError("Nền video tải lên cần file .mp4, .mov, .webm hoặc .mkv")
        out["bg_file"] = bg_file

    if audio_kind == "library":
        if music_track and not AUDIO_EXT_RE.match(music_track):
            raise MusicLyricError("Tên bài nhạc thư viện không hợp lệ")
        if music_track:
            out["music_track"] = music_track
    elif audio_kind == "upload":
        if not audio_file or not AUDIO_UPLOAD_EXT_RE.match(audio_file):
            raise MusicLyricError("File nhạc tải lên cần .wav, .mp3, .m4a, .flac, .ogg hoặc .mp4")
        out["audio_file"] = audio_file

    if start_s is not None:
        if start_s < 0:
            raise MusicLyricError("Bỏ đầu video: số giây ≥ 0")
        out["start_s"] = float(start_s)
    if end_s is not None:
        if end_s <= (start_s or 0):
            raise MusicLyricError("Chỉ dùng tới giây: phải sau điểm bắt đầu")
        out["end_s"] = float(end_s)

    return out


def brief_fields(block: dict, aspect: str | None, duration_s: int = 180, language: str = "vi") -> dict:
    """Fields merged into brief.json for a music-lyric job."""
    dur = max(dub_contract.MIN_S, min(dub_contract.MAX_S, int(duration_s)))
    return {
        "pipeline": PIPELINE,
        "aspect": aspect if aspect in ("9:16", "16:9") else "9:16",
        "language": "en" if language == "en" else "vi",
        "duration_s": dur,
        "music_lyric": block,
    }


def may_post(brief: dict | None) -> bool:
    if not is_music_lyric(brief):
        return True
    return ((brief or {}).get("music_lyric") or {}).get("licence") in ("mine", "licensed")
