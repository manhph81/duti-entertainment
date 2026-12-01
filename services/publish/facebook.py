"""Facebook Reels on a Page — Graph API /{page-id}/video_reels: start → upload to rupload → finish (PB3).

  preview(post)                         the exact requests (dry run, no network)
  login_url / finish_connect            Facebook Login → user token → long-lived (60 days) → the Page's token (a Page
                                        token from a long-lived user token does not expire) → FACEBOOK_PAGE_TOKEN
  upload(job, rec, post, c)             start (video_id) → upload the bytes (resumable by offset) → finish
  refresh(job, rec, c)                  processing / published / scheduled / failed from the video's status

A video longer than 3 minutes (a 📖 story, ADR-0050) is not a Reel: upload_long() posts a normal Page video —
graph-video …/{page-id}/videos resumable: start (file_size) → transfer chunks → finish (published /
scheduled_publish_time). Reels (≤ 90 s) are unchanged.

Only a Page, never a personal profile. App in development mode ("Chưa đăng"): its admin may use every permission.
Scheduling: video_state = SCHEDULED + scheduled_publish_time (≥ 10 minutes, ≤ ~29 days ahead).
There is no AI-label field in this API: the checklist asks the person to turn it on in Meta Business Suite.
"""

from __future__ import annotations

import datetime as dt
import re
from urllib.parse import urlencode

import httpx

from services.publish import config, oauth, record, state, tokens
from services.publish.draft import Post
from services.publish.http import PublishHTTPError, request

SCOPES = ("pages_show_list", "pages_read_engagement", "pages_manage_posts")
TEXT_MAX = 2200              # kept like TikTok's: a Reel description is shown short anyway
TITLE_MAX = 255              # a Page video's title (normal video, ADR-0050)
SCHEDULE_MIN = dt.timedelta(minutes=10)
SCHEDULE_MAX = dt.timedelta(days=29)


def _graph() -> str:
    return f"https://graph.facebook.com/{config()['facebook']['graph_version']}"


def page_id() -> str:
    return tokens.app("facebook").get("FACEBOOK_PAGE_ID") or "<FACEBOOK_PAGE_ID>"


def finish_params(post: Post) -> dict:
    p = {"upload_phase": "finish", "video_state": "PUBLISHED", "description": post.text}
    if post.publish_at:
        p["video_state"] = "SCHEDULED"
        p["scheduled_publish_time"] = int(dt.datetime.fromisoformat(post.publish_at).timestamp())
    return p


def problems(post: Post) -> list[str]:
    out = []
    if not post.text.strip():
        out.append("Caption Facebook trống")
    if len(post.text) > TEXT_MAX:
        out.append(f"Caption Facebook dài {len(post.text)} ký tự (tối đa {TEXT_MAX})")
    if post.publish_at:
        ahead = dt.datetime.fromisoformat(post.publish_at) - dt.datetime.now(dt.timezone.utc)
        if ahead < SCHEDULE_MIN or ahead > SCHEDULE_MAX:
            out.append("Facebook chỉ hẹn giờ từ 10 phút tới 29 ngày tới")
    return out


def _graph_video() -> str:
    return f"https://graph-video.facebook.com/{config()['facebook']['graph_version']}"


def title(post: Post) -> str:
    """A Page video has a title: the caption's first line without its hashtags."""
    first = (post.text or "").strip().splitlines()[0] if (post.text or "").strip() else ""
    return " ".join(w for w in first.split() if not w.startswith("#"))[:TITLE_MAX]


def long_finish_params(post: Post) -> dict:
    """finish of a Page video (/{page}/videos): published now, or published=false + scheduled_publish_time."""
    p = {"upload_phase": "finish", "title": title(post), "description": post.text, "published": "true"}
    if post.publish_at:
        p["published"] = "false"
        p["scheduled_publish_time"] = int(dt.datetime.fromisoformat(post.publish_at).timestamp())
    return p


def preview(post: Post) -> list[dict]:
    ver = config()["facebook"]["graph_version"]
    if post.long:                                       # > 3 minutes: a normal Page video, not a Reel (ADR-0050)
        url = f"{_graph_video()}/{page_id()}/videos"
        return [
            {"step": "Bắt đầu video thường trên Page (không phải Reels) — lấy upload_session_id", "method": "POST",
             "url": url, "data": {"upload_phase": "start", "file_size": post.size}},
            {"step": "Tải video lên theo từng phần (start_offset → end_offset Facebook trả về)", "method": "POST",
             "url": url, "data": {"upload_phase": "transfer", "upload_session_id": "<upload_session_id>",
                                  "start_offset": "<start_offset>"},
             "body": f"video_file_chunk: {post.video} ({post.size} byte)"},
            {"step": "Kết thúc + đăng" + (" (hẹn giờ)" if post.publish_at else ""), "method": "POST", "url": url,
             "data": {"upload_session_id": "<upload_session_id>", **long_finish_params(post)}},
        ]
    return [
        {"step": "Bắt đầu (lấy video_id)", "method": "POST", "url": f"{_graph()}/{page_id()}/video_reels",
         "data": {"upload_phase": "start"}},
        {"step": "Tải video lên", "method": "POST",
         "url": f"https://rupload.facebook.com/video-upload/{ver}/<video_id>",
         "headers": {"offset": 0, "file_size": post.size}, "body": f"{post.video} ({post.size} byte)"},
        {"step": "Kết thúc + đăng" + (" (hẹn giờ)" if post.publish_at else ""), "method": "POST",
         "url": f"{_graph()}/{page_id()}/video_reels", "data": {"video_id": "<video_id>", **finish_params(post)}},
    ]


# ── login ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _app() -> tuple[str, str, str]:
    miss = tokens.missing_app("facebook")
    if miss:
        raise oauth.OAuthError(f"chưa có {', '.join(miss)} trong .env (docs/PUBLISH-SETUP.md mục 2)")
    k = tokens.app("facebook")
    return k["FACEBOOK_APP_ID"], k["FACEBOOK_APP_SECRET"], k["FACEBOOK_PAGE_ID"]


def _call(c: httpx.Client, method: str, url: str, **kw) -> dict:
    """A Graph call; error 190 (token invalid / expired / revoked) → NeedsReconnect."""
    try:
        return request(c, method, url, **kw).json()
    except PublishHTTPError as exc:
        if re.search(r'"code"\s*:\s*190\b', exc.body or ""):
            raise oauth.NeedsReconnect("Token Facebook hết hiệu lực (gỡ quyền app / đổi mật khẩu / bỏ quyền Page) — "
                                       "bấm Kết nối Facebook lại") from None
        raise


def login_url(redirect_uri: str, state_: str, _challenge: str = "") -> str:
    app_id = _app()[0]
    ver = config()["facebook"]["graph_version"]
    return f"https://www.facebook.com/{ver}/dialog/oauth?" + urlencode({
        "client_id": app_id, "redirect_uri": redirect_uri, "state": state_, "response_type": "code",
        "scope": ",".join(SCOPES)})


def finish_connect(c: httpx.Client, code: str, redirect_uri: str, _verifier: str = "") -> dict:
    app_id, secret, page = _app()
    short = _call(c, "GET", f"{_graph()}/oauth/access_token", retries=1, params={
        "client_id": app_id, "client_secret": secret, "redirect_uri": redirect_uri, "code": code})["access_token"]
    long = _call(c, "GET", f"{_graph()}/oauth/access_token", params={
        "grant_type": "fb_exchange_token", "client_id": app_id, "client_secret": secret,
        "fb_exchange_token": short})["access_token"]
    pages = _call(c, "GET", f"{_graph()}/me/accounts", params={
        "fields": "id,name,access_token", "limit": 100, "access_token": long}).get("data") or []
    mine = next((x for x in pages if str(x.get("id")) == str(page)), None)
    if not mine or not mine.get("access_token"):
        names = ", ".join(f"{x.get('name')} ({x.get('id')})" for x in pages) or "không có Page nào"
        raise oauth.OAuthError(f"lần đăng nhập này không cấp quyền Page {page} (FACEBOOK_PAGE_ID). Thấy: {names} — "
                               "Kết nối lại và tick đúng Page, hoặc sửa FACEBOOK_PAGE_ID")
    tokens.save_token("facebook", mine["access_token"])
    acc = {"id": str(mine["id"]), "name": mine.get("name") or str(mine["id"])}
    state.set_account("facebook", acc)
    return acc


def disconnect(_c: httpx.Client) -> bool:
    """Empty the token here. A Page token cannot revoke the app: remove it in Facebook → Settings → Business
    integrations (docs/PUBLISH-SETUP.md data deletion). → False = not revoked on Facebook's side."""
    tokens.save_token("facebook", None)
    state.set_account("facebook", None)
    return False


# ── upload ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _token() -> str:
    t = tokens.token("facebook")
    if not t:
        raise oauth.NeedsReconnect("Facebook chưa kết nối — bấm Kết nối Facebook (cần gateway đang chạy)")
    return t


def reason(exc: PublishHTTPError) -> str:
    """A readable cause from the Graph error code."""
    m = re.search(r'"code"\s*:\s*(\d+)', exc.body or "")
    msg = {368: "Facebook tạm chặn đăng bài của Page (vi phạm / spam) — xem Page Quality",
           200: "Thiếu quyền pages_manage_posts, hoặc app đã chuyển sang Đăng (Live) mà chưa duyệt",
           10: "Thiếu quyền — Kết nối Facebook lại và cho đủ quyền Page",
           4: "Facebook giới hạn số lần gọi — thử lại sau ít phút",
           6000: "Video không hợp lệ cho Reels (độ dài / tỉ lệ / định dạng)"}.get(int(m.group(1)) if m else -1)
    return msg or str(exc)


def _status(c: httpx.Client, token: str, video_id: str) -> dict:
    return _call(c, "GET", f"{_graph()}/{video_id}", params={"fields": "status,permalink_url", "access_token": token})


def upload(job: str, rec: dict, post: Post, c: httpx.Client, *, progress=None) -> dict:
    if post.long:
        return upload_long(job, rec, post, c, progress=progress)
    token = _token()
    page = page_id()
    size = post.size
    ver = config()["facebook"]["graph_version"]
    up = dict(rec.get("upload") or {})
    video_id, offset = up.get("session"), int(up.get("offset") or 0)
    if video_id and up.get("size") == size:
        try:
            ph = (_status(c, token, video_id).get("status") or {}).get("uploading_phase") or {}
            offset = size if ph.get("status") == "complete" else int(ph.get("bytes_transferred")
                                                                     or ph.get("bytes_transfered") or 0)
        except PublishHTTPError as exc:
            if exc.status is None or exc.status >= 500:
                raise
            video_id, offset = None, 0                        # the started video is gone → start again
    else:
        video_id, offset = None, 0
    if not video_id:
        video_id = str(_call(c, "POST", f"{_graph()}/{page}/video_reels",
                             data={"upload_phase": "start", "access_token": token})["video_id"])
        offset = 0
    record.update(job, rec["id"], upload={"session": video_id, "offset": offset, "size": size}, error=None)
    if offset < size:
        with open(post.video, "rb") as fh:
            fh.seek(offset)
            data = fh.read()
        got = _call(c, "POST", f"https://rupload.facebook.com/video-upload/{ver}/{video_id}", content=data,
                    headers={"Authorization": f"OAuth {token}", "offset": str(offset), "file_size": str(size)})
        if got.get("success") is False:
            raise PublishHTTPError(f"Facebook không nhận video: {got}")
        offset = size
        record.update(job, rec["id"], upload={"session": video_id, "offset": size, "size": size})
        if progress:
            progress(size, size)
    done = _call(c, "POST", f"{_graph()}/{page}/video_reels",
                 data={"video_id": video_id, **finish_params(post), "access_token": token})
    if done.get("success") is False:
        raise PublishHTTPError(f"Facebook không đăng Reel: {done}", 400, str(done))
    return {"remote_id": video_id, "url": f"https://www.facebook.com/reel/{video_id}",
            "state": "scheduled" if post.publish_at else "processing",
            "note": "Bật nhãn nội dung AI cho Reel này trong Meta Business Suite (API Facebook không có trường này)",
            "upload": {"session": None, "offset": size, "size": size}}


def _session(up: dict, size: int) -> tuple[str, str, int, int] | None:
    """publish.json upload.session of a Page video = "<video_id>:<upload_session_id>:<end_offset>" (the schema has one
    string for it) → (video_id, upload_session_id, start_offset, end_offset); None = nothing to continue."""
    parts = str(up.get("session") or "").split(":")
    if len(parts) != 3 or up.get("size") != size or not parts[2].isdigit():
        return None
    return parts[0], parts[1], int(up.get("offset") or 0), int(parts[2])


def _transfer(c: httpx.Client, url: str, token: str, sess: str, start: int, end: int, fh) -> tuple[int, int]:
    fh.seek(start)
    data = fh.read(max(0, end - start))
    got = _call(c, "POST", url, data={"upload_phase": "transfer", "upload_session_id": sess, "start_offset": str(start),
                                      "access_token": token},
                files={"video_file_chunk": ("chunk.mp4", data, "application/octet-stream")})
    if "start_offset" not in got:
        raise PublishHTTPError(f"Facebook không nhận phần video: {got}", 400, str(got))
    return int(got["start_offset"]), int(got["end_offset"])


def upload_long(job: str, rec: dict, post: Post, c: httpx.Client, *, progress=None) -> dict:
    """A normal Page video (> 3 minutes, ADR-0050) — Graph /{page}/videos resumable: start (file_size) → transfer the
    chunks Facebook asks for (start_offset → end_offset) → finish (title, description, published / scheduled).
    Each transferred chunk is saved in publish.json, so a cut upload continues where it stopped."""
    token = _token()
    size = post.size
    url = f"{_graph_video()}/{page_id()}/videos"
    saved = _session(rec.get("upload") or {}, size)
    with open(post.video, "rb") as fh:
        if saved:
            video_id, sess, start, end = saved
            if start < end:
                try:
                    start, end = _transfer(c, url, token, sess, start, end, fh)
                except PublishHTTPError as exc:
                    if exc.status is None or exc.status >= 500:
                        raise
                    saved = None                            # the session is gone (expired) → start again
        if not saved:
            got = _call(c, "POST", url, data={"upload_phase": "start", "file_size": str(size), "access_token": token})
            video_id, sess = str(got["video_id"]), str(got["upload_session_id"])
            start, end = int(got["start_offset"]), int(got["end_offset"])
        stuck = 0
        while True:
            record.update(job, rec["id"], upload={"session": f"{video_id}:{sess}:{end}", "offset": start, "size": size},
                          error=None)
            if progress:
                progress(min(start, size), size)
            if start >= end:                                # Facebook: start_offset == end_offset → all bytes are in
                break
            nxt, end = _transfer(c, url, token, sess, start, end, fh)
            stuck = stuck + 1 if nxt <= start else 0
            if stuck >= 3:
                raise PublishHTTPError(f"Facebook không nhận thêm dữ liệu (dừng ở byte {start}) — thử lại sau")
            start = nxt
    done = _call(c, "POST", url, data={"upload_session_id": sess, **long_finish_params(post), "access_token": token})
    if done.get("success") is False:
        raise PublishHTTPError(f"Facebook không đăng video: {done}", 400, str(done))
    return {"remote_id": video_id, "url": f"https://www.facebook.com/watch/?v={video_id}",
            "state": "scheduled" if post.publish_at else "processing",
            "note": "Bật nhãn nội dung AI cho video này trong Meta Business Suite (API Facebook không có trường này)",
            "upload": {"session": None, "offset": size, "size": size}}


def refresh(job: str, rec: dict, c: httpx.Client) -> dict:
    if not rec.get("remote_id"):
        return rec
    data = _status(c, _token(), rec["remote_id"])
    st = data.get("status") or {}
    url = data.get("permalink_url") or rec.get("url")
    if url and url.startswith("/"):
        url = "https://www.facebook.com" + url
    url = url if url and url.startswith("https://") else rec.get("url")
    proc = st.get("processing_phase") or {}
    pub = st.get("publishing_phase") or {}
    if st.get("video_status") == "error" or proc.get("status") == "error" or pub.get("status") == "error":
        errs = "; ".join(e.get("message", "") for e in (proc.get("errors") or pub.get("errors") or []))
        return record.update(job, rec["id"], state="failed", url=url, error=f"Facebook: lỗi xử lý video {errs}".strip())
    ps = (pub.get("publish_status") or "").lower()
    if ps == "published":
        return record.update(job, rec["id"], state="published", url=url)
    if ps == "scheduled" or (rec.get("publish_at") and pub.get("status") != "complete"):
        return record.update(job, rec["id"], state="scheduled", url=url)
    return record.update(job, rec["id"], state="processing", url=url)


# ── schedule (PB7) ───────────────────────────────────────────────────────────────────────────────────────────────
def cancel_schedule(c: httpx.Client, rec: dict) -> str:
    """A scheduled Reel is not public yet: delete it (Graph has no "unschedule" for Reels)."""
    if not rec.get("remote_id"):
        raise PublishHTTPError("Bài chưa có video trên Facebook")
    got = _call(c, "DELETE", f"{_graph()}/{rec['remote_id']}", params={"access_token": _token()})
    if got.get("success") is False:
        raise PublishHTTPError(f"Facebook không xoá được Reel hẹn giờ: {got}", 400, str(got))
    return "Đã huỷ hẹn — đã xoá Reel hẹn giờ khỏi Page (chưa ai thấy)"
