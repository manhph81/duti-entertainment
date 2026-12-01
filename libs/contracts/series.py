"""Read side of series (ADR-0018): <data_dir>/_series/<id>/series.json (+ story_bible.json) and
projects/<job>/series_episode.json.

Moved word for word from services/creative/series.py and services/creative/story.py (AI-film-studio studio/series.py,
studio/story.py), which re-export these names; creating / planning / approving a series stays there.
"""

from __future__ import annotations

import functools
import json
import re
import threading
from pathlib import Path

from libs.platform.platform import data_dir

# Every read-modify-write of a series.json in this process holds LOCK (runner tick, web UI, LINE, series publishing):
# one lock shared by every service of profile `local` (services/creative/series.py re-exports it, ADR-0018).
LOCK = threading.RLock()


def locked(fn):
    @functools.wraps(fn)
    def wrapper(*a, **kw):
        with LOCK:
            return fn(*a, **kw)
    return wrapper


CHAT_BLOCK = ("Máy đang ở chế độ Agent chat (không thấy Claude CLI đã đăng nhập hay local-ai-agent) — không có model để tự "
              "lập kế hoạch: mở series trên web UI → “Lập kế hoạch bằng Agent chat” (prompt để dán vào agent chat), hoặc chọn "
              "engine Claude / Local-AI cho series (Trạng thái & cấu hình → Engine & model)")
MUSIC_LIBRARY = "library"          # settings.music: each episode takes a track of the library, cut where it fits

DIR = "_series"
ID_RE = re.compile(r"^S[0-9]{2,3}$")
EPISODE_FILE = "series_episode.json"
MODE = "story"                         # story series (S5): fiction in episodes
BIBLE = "story_bible.json"


def root() -> Path:
    return data_dir() / DIR


def sdir(sid: str) -> Path:
    if not ID_RE.match(sid or ""):
        raise ValueError(f"Mã series không hợp lệ: {sid!r}")
    return root() / sid


def load(sid: str) -> dict:
    f = sdir(sid) / "series.json"
    if not f.is_file():
        raise FileNotFoundError(f"Không có series {sid}")
    return json.loads(f.read_text(encoding="utf-8"))


def episode_of(job: str) -> dict | None:
    """{series, n, total, title, hashtag, episode{…}, prev{job, title, open_loop} | None, next{title, question} | None}."""
    from libs.platform import artifacts
    try:
        return artifacts.store().read_json(job, EPISODE_FILE, default=None)
    except ValueError:
        return None


def is_story(data: dict) -> bool:
    return (data.get("settings") or {}).get("mode") == MODE


def is_story_job(job: str) -> bool:
    """The job is fiction: an episode of a story series (projects/<job>/series_episode.json says so), or a single video
    made as a short story (brief.mode, ADR-0043)."""
    info = episode_of(job)
    if info:
        return info.get("mode") == MODE
    return is_single_story(job)


def is_single_story(job: str) -> bool:
    """A single video (no series) created as 📖 Truyện ngắn hư cấu: brief.mode == "story" (ADR-0043). An episode of a
    series never is (the series decides what it is)."""
    from libs.platform import artifacts
    if episode_of(job):
        return False
    try:
        brief = artifacts.store().read_json(job, "brief.json", default=None) or {}
    except ValueError:
        return False
    # a cartoon's "story" is a children's story with the puppets (ADR-0053 K4, libs/contracts/kids.py), not this
    return brief.get("mode") == MODE and brief.get("pipeline") != "animation"


def bible(sid: str) -> dict | None:
    f = sdir(sid) / BIBLE
    return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None


# moved from services.creative.outline_file (ADR-0018)
MAX_FILE_BYTES = 2 * 1024 * 1024


class OutlineFileError(ValueError):
    pass


# moved from services.creative.series (ADR-0018)
OUTLINE_MAX = 12000          # owner 2026-12-09 (SPEC): a whole short novel fits (was 6000)


def clean_outline(text: str | None) -> str | None:
    """Nhân vật & phác thảo as the person wrote it: line breaks kept, trailing spaces / runs of blank lines dropped.
    (Moved from services.creative.series, which re-exports it; also the sườn of a single video, ADR-0048.)"""
    lines = [ln.rstrip() for ln in str(text or "").replace("\r\n", "\n").split("\n")]
    out = re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()
    if len(out) > OUTLINE_MAX:
        raise ValueError(f"Nhân vật & phác thảo tối đa {OUTLINE_MAX} ký tự (đang có {len(out)})")
    return out or None


# the sườn kịch bản & nhân vật of a single video, typed on Tạo video (ADR-0048): projects/<job>/outline.md
JOB_OUTLINE = "outline.md"


def job_outline(job: str) -> str | None:
    """The person's outline of a single video, or None (none typed / an episode of a series: the series has its own)."""
    from libs.platform import artifacts
    if episode_of(job):
        return None
    try:
        text = artifacts.store().read_text(job, JOB_OUTLINE, default=None)
    except (OSError, ValueError):
        return None
    return (text or "").strip() or None


MODE_LABEL = {"facts": "kiến thức có nguồn", MODE: "truyện nhiều tập",
              # a cartoon series for children (ADR-0053 K6, libs/contracts/kids.py)
              "lesson": "dạy học (giáo trình nhiều bài)", "values": "đạo đức & an toàn"}
LESSON = "lesson"
CARTOON_ONLY = ("lesson", "values")      # only a cartoon series (pipeline animation) may be one of these


def episode_goal(n: int, last: bool, for_children: bool = False) -> str:
    """brief.goal of episode n (set by the series, kept by intake). For children (ADR-0053 K6) no call to comment —
    YouTube turns comments off on a video made for kids."""
    if last:
        return "Follow để xem trọn bộ series" if not for_children else "Xem lại trọn bộ cùng bé"
    return f"Comment và follow để xem phần {n + 1}" if not for_children else f"Theo dõi để cùng bé xem phần {n + 1}"


def is_lesson(data: dict) -> bool:
    """A cartoon lesson course (ADR-0053 K6): episodes = lessons in a row, no research pool, no story bible."""
    return (data.get("settings") or {}).get("mode") == LESSON


# moved from services.creative.series_plan (ADR-0018)
AGENT_ANSWER = "plan_answer.md"          # projects/_series/<id>/ — where the chat agent writes its answer
