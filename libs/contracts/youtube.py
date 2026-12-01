"""A YouTube link → its 11-character video id (ADR-0018 read side; ADR-0059: story-dub checks the link in the API and in
`job new` before the beat service downloads anything).

Moved word for word from services/beat/beat_fetch.py (AI-film-studio studio/tools/beat_fetch.py), which re-exports these
names. The link is never handed to yt-dlp as typed: only the id is kept and a canonical URL rebuilt from it.
"""

from __future__ import annotations

import re
from urllib.parse import parse_qs, urlsplit

ID_RE = re.compile(r"^[A-Za-z0-9_-]{11}\Z")
HOSTS = {"youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com"}
PATH_ID = re.compile(r"^/(shorts|embed|live|v)/([A-Za-z0-9_-]{11})/?\Z")
FB_HOSTS = {"facebook.com", "www.facebook.com", "m.facebook.com"}
FB_REEL_PATH = re.compile(r"^/reels?/(\d{5,30})/?\Z")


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


def source_link(link: str) -> tuple[str, str, str]:
    """Parse a YouTube or Facebook Reel link into (kind, id, canonical_url), or raise LinkError."""
    raw = (link or "").strip()
    if ID_RE.match(raw):
        return "youtube", raw, canonical(raw)
    if raw and "://" not in raw:
        raw = "https://" + raw
    try:
        u = urlsplit(raw)
    except ValueError as exc:
        raise LinkError("link không hợp lệ") from exc
    host = (u.hostname or "").lower()
    if u.scheme not in ("http", "https") or u.username or u.password:
        raise LinkError("link phải là https://www.youtube.com/…, https://youtu.be/… hoặc https://www.facebook.com/reel/…")
    if host in FB_HOSTS:
        m = FB_REEL_PATH.match(u.path)
        if not m:
            raise LinkError("chỉ nhận link Facebook Reel (https://www.facebook.com/reel/<id>)")
        rid = m.group(1)
        return "facebook", rid, f"https://www.facebook.com/reel/{rid}"
    vid = ""
    if host == "youtu.be":
        vid = u.path.strip("/")
    elif host in HOSTS:
        if u.path == "/watch":
            vid = (parse_qs(u.query).get("v") or [""])[0]
        elif m := PATH_ID.match(u.path):
            vid = m.group(2)
    else:
        raise LinkError("chỉ nhận link YouTube (youtube.com, youtu.be) hoặc Facebook Reel (facebook.com/reel/…)")
    if not ID_RE.match(vid):
        raise LinkError("không thấy mã video trong link (link playlist / kênh không dùng được — mở 1 video rồi copy link)")
    return "youtube", vid, canonical(vid)
