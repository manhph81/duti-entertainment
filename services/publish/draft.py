"""What would go to each platform — built from the CURRENT RELEASE of a job, never from a draft being edited.

  source(job)                         → (release v | None, folder holding that release's files)
  build(job, platform, caption=…)     → Post (title, text, hashtags, privacy, AI label, video file…)

Which text goes where (captions.md, services/qa/captions.py):
  youtube   title = "YouTube Shorts" item i · description = the "Mô tả YouTube" section (without the "Hashtags:"
            label) · tags = its hashtags
  facebook  text  = "Facebook Reels" item i + its "Hashtags:" line
  tiktok    text  = "TikTok" item i + its "Hashtags:" line. In inbox mode (decision Q3) the API takes the video only:
            the person pastes this text in the TikTok app, the studio shows it to copy.
A person may edit title / text before posting (`edits`) — the post then records edited=true.
Longer than the Shorts limit (ADR-0050, a 📖 story up to 12 minutes): Post.long — YouTube / Facebook post a normal
video; YouTube's title / description / tags lose "#Shorts".
"""

from __future__ import annotations

import datetime as dt
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

from libs.contracts import captions                # the captions.md format (ADR-0018)
from libs.contracts import releases
from libs.contracts import studio_config           # platforms.max_s / long_max_s (ADR-0050)
from libs.platform.platform import data_dir
from services.publish import CAPTION_KEY, LABEL, config

_NUM = re.compile(r"^\s*(\d+)[.)]\s+(.+?)\s*$")
_TAGS = re.compile(r"^\s*hashtags?\s*:\s*(.+)$", re.I)
_TAG = re.compile(r"#([^\s#.,;:!?()\[\]{}\"'“”]+)")
from libs.contracts.publishing import EDIT_FIELDS, TIKTOK_PRIVACY, YOUTUBE_PRIVACY  # noqa: E402,F401  (ADR-0018)
PLAYLIST_ID = re.compile(r"^[A-Za-z0-9_-]{10,64}$")
PLAYLIST_TITLE_MAX = 150


# DraftError + source (which folder is posted): read side in libs since ADR-0018 (media reads it too)
from libs.contracts.drafts import DraftError, source  # noqa: E402,F401


@dataclass
class Post:
    platform: str
    label: str
    job: str
    release: int | None
    video: str
    size: int
    caption: int
    title: str
    text: str
    hashtags: list[str] = field(default_factory=list)
    privacy: str | None = None
    ai_label: bool = False
    publish_at: str | None = None
    mode: str | None = None              # tiktok: inbox | direct
    edited: bool = False
    thumbnail: str | None = None         # youtube: scene id of the picture set as thumbnail (assets/images/<id>.*)
    thumbnail_file: str | None = None    #          its file (absolute; the API shows it relative)
    playlist: dict | None = None         # youtube: {"id": …} an existing playlist | {"new": "title"} to create
    long: bool = False                   # youtube / facebook: a NORMAL video, not a Short / Reel (ADR-0050, > 180 s)
    made_for_kids: bool = False          # youtube: the channel is "Dành cho trẻ em" (ADR-0053 K5) → selfDeclaredMadeForKids

    def as_dict(self) -> dict:
        d = asdict(self)
        d.pop("long")                    # not in the API (P-2): preflight says it in a warning
        if not d["made_for_kids"]:       # ADR-0053 K5: only said when true — every other post keeps its shape (P-2)
            d.pop("made_for_kids")
        return d


def sections(folder: Path) -> dict[str, str]:
    f = folder / "captions.md"
    if not f.is_file():
        raise DraftError("Chưa có captions.md (bước Caption chưa xong)")
    return captions.parse(f.read_text(encoding="utf-8"))


def items(body: str) -> list[str]:
    return [m.group(2) for ln in (body or "").splitlines() if (m := _NUM.match(ln))]


def hashtags(body: str) -> list[str]:
    for ln in (body or "").splitlines():
        if m := _TAGS.match(ln):
            return ["#" + t for t in _TAG.findall(m.group(1))]
    return []


def checklist(body: str) -> list[str]:
    """The "- [ ] …" lines of the checklist section that are not ticked yet (text without the box)."""
    out = []
    for ln in (body or "").splitlines():
        m = re.match(r"^\s*[-*]\s*\[( |x|X)\]\s*(.+)$", ln)
        if m and m.group(1) == " ":
            out.append(m.group(2).strip())
    return out


def parse_at(value: str | None) -> dt.datetime | None:
    """ISO 8601 with a timezone ("2026-11-26T19:00:00+07:00") → aware datetime; naive → publish.timezone."""
    if not value:
        return None
    try:
        when = dt.datetime.fromisoformat(value)
    except ValueError:
        raise DraftError(f"Giờ hẹn không hợp lệ: {value!r} (dạng 2026-11-26T19:00:00+07:00)") from None
    if when.tzinfo is None:
        from zoneinfo import ZoneInfo
        when = when.replace(tzinfo=ZoneInfo(config()["timezone"]))
    return when


def build(job: str, platform: str, *, caption: int | None = None, privacy: str | None = None,
          edit: dict | None = None, at: str | None = None) -> Post:
    cfg = config()
    v, folder = source(job)
    video = folder / "final.mp4"
    if not video.is_file():
        raise DraftError(f"Chưa có video {video.relative_to(data_dir())}")
    secs = sections(folder)
    n = int(caption or cfg["caption"])
    if not 1 <= n <= 5:
        raise DraftError(f"Số caption phải từ 1 đến 5, đang là {n}")
    key = CAPTION_KEY[platform]
    body = secs.get(key, "")
    lines = items(body)
    if len(lines) < n:
        raise DraftError(f"captions.md mục “{captions.LABEL[key]}” chỉ có {len(lines)} dòng, không có caption số {n}")
    pick = lines[n - 1]
    tags = hashtags(body)
    when = parse_at(at)
    post = Post(platform=platform, label=LABEL[platform], job=job, release=v, video=str(video),
                size=video.stat().st_size, caption=n, title="", text="", hashtags=tags,
                publish_at=when.isoformat() if when else None,
                long=studio_config.is_long(platform, _duration(folder)))
    if platform == "youtube":
        desc = secs.get("description", "")
        post.hashtags = hashtags(desc)
        # "Hashtags: #a #b" → "#a #b": YouTube links hashtags in a description, the label is only for captions.md
        post.title, post.text = pick, "\n".join(_TAGS.sub(lambda m: m.group(1), ln) for ln in desc.splitlines()).strip()
        post.privacy = privacy or cfg["privacy"].get("youtube") or "private"
        post.ai_label = True                         # status.containsSyntheticMedia: voice / pictures are made by AI
        from libs.contracts import channels          # the channel's flag, set by its owner on the app (ADR-0053 K5)
        post.made_for_kids = channels.job_made_for_kids(job)
    elif platform == "facebook":
        post.text = pick + (f"\n\n{' '.join(tags)}" if tags else "")
        post.privacy = None                          # a Page Reel is public (or scheduled) — no privacy field
        post.ai_label = False                        # no API field: the person turns the label on (checklist)
    else:
        mode = cfg["tiktok"]["mode"]
        post.mode = mode
        post.text = pick + (f" {' '.join(tags)}" if tags else "")
        post.privacy = (privacy or cfg["privacy"].get("tiktok")) if mode == "direct" else None
        post.ai_label = mode == "direct"             # post_info.is_aigc; inbox: the person turns it on in the app
    if post.long and platform == "youtube":          # > 3 minutes is not a Short: no "#Shorts" (ADR-0050)
        post.title, post.text = no_shorts(post.title), no_shorts(post.text)
        post.hashtags = [h for h in post.hashtags if h.lower() != "#shorts"]
    for k in ("title", "text"):
        if edit and edit.get(k) is not None and str(edit[k]).strip() != getattr(post, k):
            setattr(post, k, str(edit[k]).strip())
            post.edited = True
    if post.long and platform == "youtube":          # also from a hand edit
        post.title, post.text = no_shorts(post.title), no_shorts(post.text)
    if platform == "youtube":
        post.thumbnail, post.thumbnail_file = _thumbnail(folder, (edit or {}).get("thumbnail"), cfg)
        post.playlist = _playlist(edit or {})
    return post


_SHORTS = re.compile(r"(^|[ \t])#shorts(?=[ \t]|$)", re.I | re.M)


def no_shorts(text: str) -> str:
    """Drop the "#Shorts" hashtag (title / description of a normal YouTube video); other text and lines stay."""
    def drop(ln: str) -> str:
        out = _SHORTS.sub(r"\1", ln)
        # a line that began with it ("#shorts #truyendaitap", #0054) must not keep the space before the next tag
        return re.sub(r"[ \t]{2,}", " ", out).strip() if out != ln else ln.rstrip()
    return "\n".join(drop(ln) for ln in (text or "").splitlines()).strip()


def _duration(folder: Path) -> float | None:
    """render_report.json duration_s of the posted release (None: no report — preflight blocks that anyway)."""
    try:
        import json
        return float(json.loads((folder / "render_report.json").read_text(encoding="utf-8")).get("duration_s") or 0) or None
    except (OSError, ValueError, TypeError):
        return None


def scene_pictures(folder: Path) -> list[dict]:
    """[{id, file}] — the scenes with a picture (asset_manifest.json), in order: what a thumbnail can be."""
    try:
        import json
        man = json.loads((folder / "asset_manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return []
    out = []
    for s in man.get("scenes") or []:
        f = s.get("file")
        if f and str(s.get("scene_id", "")).strip() and Path(f).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp") \
                and (folder / f).is_file():
            out.append({"id": s["scene_id"], "file": f})
    return out


def _thumbnail(folder: Path, want: str | None, cfg: dict) -> tuple[str | None, str | None]:
    """want: None = config publish.youtube.thumbnail (default "s01"; missing → the first scene with a picture) ·
    "none" = keep YouTube's own frame · "sNN" = that scene's picture."""
    pics = scene_pictures(folder)
    by_id = {p["id"]: p for p in pics}
    if want is None:
        want = str(cfg["youtube"].get("thumbnail") or "none")
        if want != "none" and want not in by_id:
            want = pics[0]["id"] if pics else "none"
    want = str(want).strip()
    if want in ("", "none"):
        return None, None
    if want not in by_id:
        raise DraftError(f"Không có ảnh cảnh {want!r} để làm hình thu nhỏ (có: {', '.join(by_id) or 'không có ảnh nào'})")
    return want, str(folder / by_id[want]["file"])


def _playlist(edit: dict) -> dict | None:
    pid, new = str(edit.get("playlist_id") or "").strip(), " ".join(str(edit.get("playlist_new") or "").split())
    if pid and new:
        raise DraftError("Chọn một: danh sách phát có sẵn hoặc tạo mới")
    if pid:
        if not PLAYLIST_ID.match(pid):
            raise DraftError(f"Mã danh sách phát không hợp lệ: {pid!r}")
        title = " ".join(str(edit.get("playlist_title") or "").split())[:200] or pid
        return {"id": pid, "title": title}
    if new:
        if len(new) > PLAYLIST_TITLE_MAX or any(c in new for c in "<>"):
            raise DraftError(f"Tên danh sách phát tối đa {PLAYLIST_TITLE_MAX} ký tự, không có < >")
        return {"new": new, "title": new}
    return None
