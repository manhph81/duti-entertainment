"""Lồng tiếng truyện (ADR-0059, pipelines/story-dub.yaml) — what every side shares about a story-dub job: the story text
(cleaned, ≤ STORY_MAX), its spoken length, and the brief keys. The work (download + separate, split into lines, voices,
render) is services/media/dub.py; the API and `job new` only check and write the brief + story.md.
"""

from __future__ import annotations

import re

from libs.common.script_timing import count_units
from libs.contracts.youtube import LinkError, source_link

PIPELINE = "story-dub"
STORY_FILE = "story.md"           # projects/<job>/story.md — read word for word
STORY_MAX = 40000                 # characters after cleaning (≈ 9 000 syllables ≈ 32–38 phút giọng)
LICENCES = ("mine", "licensed", "private")
LICENCE_LABELS = {"mine": "video của tôi", "licensed": "có giấy phép", "private": "chỉ dùng riêng (không đăng)"}
FIT_MODES = ("blur", "crop")
MUSIC_KINDS = ("video", "library")  # ADR-0061: the video's own sound (voice removed) · a track of library/music/
MUSIC_LABELS = {"video": "tiếng của video", "library": "nhạc thư viện"}
TRACK_RE = re.compile(r"^[\w .()-]{1,120}\.(wav|mp3|m4a|flac|ogg)$", re.I)
SENTENCE_PAUSE_S = 0.25
PARAGRAPH_PAUSE_S = 0.7
MIN_S, MAX_S = 15, 720            # brief.duration_s (schemas/brief.schema.json): the estimate is clamped into it

_MD = re.compile(r"^\s{0,3}(#{1,6}\s+|>\s?|[-*+]\s+(?=\S))")      # heading / quote / list markers at a line start
_EMPH = re.compile(r"(\*\*|__|\*|_|`)(?=\S)(.+?)(?<=\S)\1")       # **bold** _italic_ `code` → the words
_SENT = re.compile(r"[.!?…]+[\"”’)]*(?=\s|$)")


class StoryError(ValueError):
    """Bad story / link / option — shown to the person as it is."""


def clean_story(text: str | None) -> str:
    """The story as it is read: LF, no markdown markers, no trailing spaces, at most one empty line between paragraphs.
    StoryError when empty or longer than STORY_MAX."""
    lines = []
    for raw in (text or "").replace("\r\n", "\n").replace("\r", "\n").split("\n"):
        line = _EMPH.sub(r"\2", _MD.sub("", raw)).strip()
        lines.append(line)
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    if not out:
        raise StoryError("Truyện trống")
    if len(out) > STORY_MAX:
        raise StoryError(f"Truyện dài {len(out)} ký tự — tối đa {STORY_MAX}")
    return out


def paragraphs(story: str) -> list[str]:
    return [p.strip() for p in re.split(r"\n\s*\n", story) if p.strip()]


def sentences(paragraph: str) -> int:
    return max(1, len(_SENT.findall(paragraph)))


def estimate_s(story: str, syllables_per_s: float = 4.75, language: str = "vi") -> float:
    """Spoken length: syllables (English, ADR-0062: words) at the voice's rate + a pause after each sentence and each
    paragraph."""
    paras = paragraphs(story)
    n_sent = sum(sentences(p) for p in paras)
    return count_units(story, language) / syllables_per_s + n_sent * SENTENCE_PAUSE_S + len(paras) * PARAGRAPH_PAUSE_S


def brief_duration(story: str, syllables_per_s: float = 4.75, language: str = "vi") -> int:
    return int(min(MAX_S, max(MIN_S, round(estimate_s(story, syllables_per_s, language)))))


def dub_block(link: str | None = None, beat_id: str | None = None, licence: str = "", *, start_s: float | None = None,
              end_s: float | None = None, fit_mode: str | None = None, music_db: float | None = None,
              subtitles: bool | None = None, music: str | None = None, music_track: str | None = None) -> dict:
    """brief.dub from what the person gave (schemas/brief.schema.json `dub`) — StoryError on a bad value."""
    if bool(link) == bool(beat_id):
        raise StoryError("Cần đúng một nguồn video: link YouTube / Facebook Reel hoặc một bài Tách beat có video")
    if licence not in LICENCES:
        raise StoryError("Chọn nguồn quyền dùng của video: " + " · ".join(LICENCE_LABELS[k] for k in LICENCES))
    out: dict = {"licence": licence}
    if link:
        try:
            kind, sid, url = source_link(link)
        except LinkError as exc:
            raise StoryError(str(exc)) from exc
        if kind == "youtube":
            out["video_id"] = sid
        else:
            out["url"] = url
    else:
        out["beat_id"] = str(beat_id)
    if start_s is not None:
        if start_s < 0:
            raise StoryError("Bỏ đầu video: số giây ≥ 0")
        out["start_s"] = float(start_s)
    if end_s is not None:
        if end_s <= (start_s or 0):
            raise StoryError("Bỏ cuối video: phải sau điểm bắt đầu")
        out["end_s"] = float(end_s)
    if fit_mode is not None:
        if fit_mode not in FIT_MODES:
            raise StoryError("Khung khác video gốc: blur (phông mờ) hoặc crop (cắt giữa)")
        out["fit_mode"] = fit_mode
    if music_db is not None:
        if not -24 <= music_db <= 0:
            raise StoryError("Nhạc nền: −24 … 0 dB")
        out["music_db"] = float(music_db)
    if subtitles is not None:
        out["subtitles"] = bool(subtitles)
    out.update(music_block(music, music_track))
    return out


def music_block(music: str | None, music_track: str | None) -> dict:
    """brief.dub music keys (ADR-0061) — {} = the video's sound (the default); StoryError on a bad value."""
    if music is None and not music_track:
        return {}
    if music not in MUSIC_KINDS and not (music is None and music_track):
        raise StoryError("Nhạc nền: video (tiếng của video) hoặc library (nhạc thư viện)")
    if music_track and music == "video":
        raise StoryError("Chọn bài thư viện chỉ khi nhạc nền là nhạc thư viện")
    if music_track and not TRACK_RE.match(music_track):
        raise StoryError(f"Tên bài nhạc không hợp lệ: {music_track!r}")
    return {"music": music or "library", **({"music_track": music_track} if music_track else {})}


def music_kind(brief: dict | None) -> str:
    return ((brief or {}).get("dub") or {}).get("music") or "video"


def brief_fields(story: str, block: dict, aspect: str | None, syllables_per_s: float, goal: str | None = None,
                 language: str = "vi") -> dict:
    """What a story-dub job puts in its brief (`job new` and POST /api/jobs say the same). language "en" (ADR-0062): an
    English story read word for word — `syllables_per_s` is then words / s (studio_config.speaking_rate(language="en"))."""
    return {"pipeline": PIPELINE, "dub": block, "aspect": aspect or "9:16", "language": "en" if language == "en" else "vi",
            "duration_s": brief_duration(story, syllables_per_s, language),
            "goal": goal or "Nghe trọn câu chuyện, comment cảm nghĩ", "tone": "Kể chuyện chậm rãi, giàu cảm xúc",
            "constraints": ["Đọc nguyên văn truyện trong story.md, không viết lại",
                            "Video gốc chỉ đăng khi là của mình / có giấy phép"]}


def is_dub(brief: dict | None) -> bool:
    return (brief or {}).get("pipeline") == PIPELINE


def may_post(brief: dict | None) -> bool:
    """A story-dub video is posted only when its source video is the person's own or licensed (ADR-0059 §9)."""
    return not is_dub(brief) or ((brief or {}).get("dub") or {}).get("licence") in ("mine", "licensed")
