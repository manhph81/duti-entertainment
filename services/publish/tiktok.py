"""TikTok — Content Posting API, FILE_UPLOAD in chunks.

Two modes (config publish.tiktok.mode, decision Q3):
  inbox   /v2/post/publish/inbox/video/init/ — the video lands in the TikTok inbox; the person writes the caption and
          posts in the app (no audit needed for public). The API takes no caption: the studio shows it to copy.
  direct  /v2/post/publish/video/init/ — posts at once with post_info (caption, privacy, is_aigc). Needs the audit
          (PB6); before it TikTok allows SELF_ONLY only. creator_info/query must be read first (privacy options).
No scheduling in the API: a scheduled TikTok post waits in the runner's queue (PB7).

  login_url / finish_connect   Login Kit for Web (redirect <public URL>/publish/oauth/tiktok/callback, services/edge/public_url.py) → refresh
                               token. No PKCE (TikTok describes it for Desktop / mobile apps only): the code is exchanged
                               with the client secret of this machine; the single-use state guards the public callback
  access_token(c)              2-hour token from the refresh token (180 days, a new one on every refresh — written back
                               to .env, under a lock shared by the gateway and the publish task)
  upload(job, rec, post, c)    init → PUT the chunks (offset saved after each; the upload URL lives 1 hour)
  refresh(job, rec, c)         status/fetch: processing → inbox (in the drafts) / published / failed
"""

from __future__ import annotations

import fcntl
import time
from contextlib import contextmanager
from urllib.parse import urlencode

import httpx

from libs.platform.platform import data_dir
from services.publish import config, http, oauth, record, state, tokens
from services.publish.draft import TIKTOK_PRIVACY, Post
from services.publish.http import PublishHTTPError, request

API = "https://open.tiktokapis.com/v2"
SCOPES = {"inbox": ("user.info.basic", "video.upload"), "direct": ("user.info.basic", "video.publish")}
CAPTION_MAX = 2200
MiB = 1024 * 1024
CHUNK_MIN, CHUNK_MAX, CHUNK = 5 * MiB, 64 * MiB, 10 * MiB


def chunks(size: int, chunk: int = CHUNK) -> dict:
    """source_info for FILE_UPLOAD. < 5 MB → one chunk of the whole file; else chunks of `chunk`, the last one takes
    the rest (count = size // chunk, so the last chunk is between chunk and 2 × chunk)."""
    if size <= 0:
        raise ValueError("video rỗng")
    if size < CHUNK_MIN:
        return {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": size, "total_chunk_count": 1}
    chunk = max(CHUNK_MIN, min(chunk, CHUNK_MAX))
    return {"source": "FILE_UPLOAD", "video_size": size, "chunk_size": chunk, "total_chunk_count": max(1, size // chunk)}


def post_info(post: Post) -> dict:
    return {"title": post.text, "privacy_level": post.privacy, "disable_comment": False, "disable_duet": False,
            "disable_stitch": False, "brand_content_toggle": False, "brand_organic_toggle": False,
            "is_aigc": bool(post.ai_label)}


def problems(post: Post) -> list[str]:
    out = []
    if len(post.text) > CAPTION_MAX:
        out.append(f"Caption TikTok dài {len(post.text)} ký tự (tối đa {CAPTION_MAX})")
    if post.mode == "direct":
        cfg = config()["tiktok"]
        if not cfg.get("audited"):
            out.append("TikTok đăng thẳng (direct) cần qua audit — chưa audit thì đặt publish.tiktok.mode: inbox")
        if post.privacy not in TIKTOK_PRIVACY:
            out.append("TikTok: phải tự chọn quyền xem (PUBLIC_TO_EVERYONE | MUTUAL_FOLLOW_FRIENDS | "
                       "FOLLOWER_OF_CREATOR | SELF_ONLY), không đặt sẵn")
    elif post.mode != "inbox":
        out.append(f"publish.tiktok.mode không hợp lệ: {post.mode!r} (inbox | direct)")
    return out


def preview(post: Post) -> list[dict]:
    src = chunks(post.size)
    if post.mode == "direct":
        steps = [{"step": "Đọc thông tin tài khoản (quyền xem được phép, độ dài tối đa)", "method": "POST",
                  "url": f"{API}/post/publish/creator_info/query/"},
                 {"step": "Khởi tạo bài đăng", "method": "POST", "url": f"{API}/post/publish/video/init/",
                  "json": {"post_info": post_info(post), "source_info": src}}]
    else:
        steps = [{"step": "Khởi tạo tải vào hộp nháp", "method": "POST", "url": f"{API}/post/publish/inbox/video/init/",
                  "json": {"source_info": src}}]
    steps.append({"step": f"Tải video ({src['total_chunk_count']} phần)", "method": "PUT",
                  "url": "<upload_url do TikTok trả về>", "body": f"{post.video} ({post.size} byte)"})
    steps.append({"step": "Theo dõi trạng thái", "method": "POST", "url": f"{API}/post/publish/status/fetch/",
                  "json": {"publish_id": "<publish_id>"}})
    if post.mode != "direct":
        steps.append({"step": "Anh/chị mở app TikTok → hộp thư → dán caption này rồi bấm đăng", "caption": post.text})
    return steps


AUTH_URL = "https://www.tiktok.com/v2/auth/authorize/"
TOKEN_URL = f"{API}/oauth/token/"
REVOKE_URL = f"{API}/oauth/revoke/"


def _mode() -> str:
    return config()["tiktok"]["mode"]


def _app() -> tuple[str, str]:
    miss = tokens.missing_app("tiktok")
    if miss:
        raise oauth.OAuthError(f"chưa có {', '.join(miss)} trong .env (docs/PUBLISH-SETUP.md mục 3)")
    k = tokens.app("tiktok")
    return k["TIKTOK_CLIENT_KEY"], k["TIKTOK_CLIENT_SECRET"]


# ── login ────────────────────────────────────────────────────────────────────────────────────────────────────────
def login_url(redirect_uri: str, state_: str, _challenge: str = "") -> str:
    return AUTH_URL + "?" + urlencode({"client_key": _app()[0], "scope": ",".join(SCOPES[_mode()]),
                                       "response_type": "code", "redirect_uri": redirect_uri, "state": state_})


def _token_call(c: httpx.Client, data: dict) -> dict:
    key, secret = _app()
    try:
        got = request(c, "POST", TOKEN_URL, data={"client_key": key, "client_secret": secret, **data},
                      headers={"Content-Type": "application/x-www-form-urlencoded"}).json()
    except PublishHTTPError as exc:
        if "invalid_grant" in exc.body:
            raise oauth.NeedsReconnect("Token TikTok hết hiệu lực — bấm Kết nối TikTok lại") from None
        raise
    if got.get("error"):
        if got["error"] in ("invalid_grant", "invalid_request") and data.get("grant_type") == "refresh_token":
            raise oauth.NeedsReconnect("Token TikTok hết hiệu lực — bấm Kết nối TikTok lại")
        raise oauth.OAuthError(f"TikTok: {got['error']} — {got.get('error_description', '')}")
    return got


def finish_connect(c: httpx.Client, code: str, redirect_uri: str, _verifier: str = "") -> dict:
    got = _token_call(c, {"code": code, "grant_type": "authorization_code", "redirect_uri": redirect_uri})
    need = SCOPES[_mode()][1]
    if need not in (got.get("scope") or ""):
        raise oauth.OAuthError(f"TikTok chưa cấp quyền {need} — kiểm Scopes của app (docs/PUBLISH-SETUP.md 3.1)")
    tokens.save_token("tiktok", got["refresh_token"])
    acc = {"id": got.get("open_id", ""), "name": _user_name(c, got["access_token"]) or "TikTok"}
    state.set_account("tiktok", acc)
    return acc


def _user_name(c: httpx.Client, access: str) -> str | None:
    try:
        data = request(c, "GET", f"{API}/user/info/?fields=open_id,display_name", headers=_auth(access)).json()
    except PublishHTTPError:
        return None
    return ((data.get("data") or {}).get("user") or {}).get("display_name")


@contextmanager
def _refreshing():
    """One refresh at a time across processes (gateway: status / schedule · a publish task): TikTok may rotate the
    refresh token, and two refreshes with the same old one would make the second fail (invalid_grant)."""
    f = data_dir() / state.DIR / ".tiktok_refresh.lock"
    f.parent.mkdir(parents=True, exist_ok=True)
    with open(f, "a", encoding="utf-8") as fh:
        if http.is_interactive():                      # a person waits: do not stand behind a publish task for minutes
            end = time.monotonic() + http.LOCK_WAIT_INTERACTIVE_S
            while True:
                try:
                    fcntl.flock(fh, fcntl.LOCK_EX | fcntl.LOCK_NB)
                    break
                except BlockingIOError:
                    if time.monotonic() > end:
                        raise oauth.OAuthError("TikTok đang được tác vụ đăng bài dùng (làm mới token) — thử lại sau ít "
                                               "phút") from None
                    time.sleep(0.2)
        else:
            fcntl.flock(fh, fcntl.LOCK_EX)
        try:
            yield
        finally:
            fcntl.flock(fh, fcntl.LOCK_UN)


def access_token(c: httpx.Client) -> str:
    with _refreshing():                                  # read the token INSIDE the lock: maybe rotated by the other one
        refresh_token = tokens.token("tiktok")
        if not refresh_token:
            raise oauth.NeedsReconnect("TikTok chưa kết nối — bấm Kết nối TikTok (cần gateway + địa chỉ public VS Code → Ports đang mở)")
        try:
            got = _token_call(c, {"grant_type": "refresh_token", "refresh_token": refresh_token})
        except oauth.NeedsReconnect:
            now = tokens.token("tiktok")                 # changed meanwhile (connect again / a process outside the lock)
            if not now or now == refresh_token:
                raise
            got, refresh_token = _token_call(c, {"grant_type": "refresh_token", "refresh_token": now}), now
        if got.get("refresh_token") and got["refresh_token"] != refresh_token:
            tokens.save_token("tiktok", got["refresh_token"])   # TikTok may rotate it
        return got["access_token"]


def disconnect(c: httpx.Client) -> bool:
    ok = False
    if tokens.token("tiktok"):
        try:
            key, secret = _app()
            request(c, "POST", REVOKE_URL, retries=1, data={"client_key": key, "client_secret": secret,
                                                            "token": access_token(c)})
            ok = True
        except (PublishHTTPError, oauth.OAuthError):
            ok = False
    tokens.save_token("tiktok", None)
    state.set_account("tiktok", None)
    return ok


# ── upload ───────────────────────────────────────────────────────────────────────────────────────────────────────
def _auth(access: str) -> dict:
    return {"Authorization": f"Bearer {access}"}


def _api(c: httpx.Client, path: str, access: str, body: dict | None = None) -> dict:
    """POST to the Content Posting API; a non-"ok" error code is an error even with HTTP 200."""
    resp = request(c, "POST", f"{API}/{path}", headers={**_auth(access), "Content-Type": "application/json; charset=UTF-8"},
                   json=body or {})
    got = resp.json()
    err = got.get("error") or {}
    if err.get("code") not in (None, "ok"):
        raise PublishHTTPError(f"TikTok {path}: {err.get('code')} — {err.get('message', '')}", 400, resp.text)
    return got.get("data") or {}


def reason(exc: PublishHTTPError) -> str:
    body = exc.body or ""
    for key, msg in (("spam_risk_too_many_posts", "TikTok: đã chạm giới hạn số bài trong ngày của tài khoản"),
                     ("spam_risk_user_banned_from_posting", "TikTok: tài khoản đang bị chặn đăng bài"),
                     ("unaudited_client_can_only_post_to_private_accounts",
                      "TikTok: app chưa audit chỉ đăng được khi tài khoản để riêng tư — dùng publish.tiktok.mode: inbox"),
                     ("url_ownership_unverified", "TikTok: domain chưa xác minh (docs/PUBLISH-SETUP.md 3.1.4)"),
                     ("privacy_level_option_mismatch", "TikTok: quyền xem đã chọn không có trong tài khoản này"),
                     ("scope_not_authorized", "TikTok: thiếu quyền video.upload / video.publish — Kết nối lại"),
                     ("rate_limit_exceeded", "TikTok giới hạn số lần gọi — thử lại sau 1 phút"),
                     ("access_token_invalid", "Token TikTok hết hiệu lực — Kết nối lại")):
        if key in body:
            return msg
    return str(exc)


def _init(c: httpx.Client, access: str, post: Post) -> dict:
    src = chunks(post.size)
    if post.mode == "direct":
        info = _api(c, "post/publish/creator_info/query/", access)
        if post.privacy not in (info.get("privacy_level_options") or []):
            raise PublishHTTPError(f"TikTok: tài khoản không cho quyền xem {post.privacy} "
                                   f"(được: {', '.join(info.get('privacy_level_options') or [])})", 400)
        data = _api(c, "post/publish/video/init/", access, {"post_info": post_info(post), "source_info": src})
    else:
        data = _api(c, "post/publish/inbox/video/init/", access, {"source_info": src})
    return {**data, **src}


def upload(job: str, rec: dict, post: Post, c: httpx.Client, *, progress=None) -> dict:
    access = access_token(c)
    size = post.size
    up = dict(rec.get("upload") or {})
    url, offset = up.get("session"), int(up.get("offset") or 0)
    publish_id = rec.get("remote_id")
    src = chunks(size)
    fresh = not (url and publish_id and up.get("size") == size and offset < size)
    for attempt in range(2):
        if fresh:
            got = _init(c, access, post)
            url, publish_id, offset = got["upload_url"], got["publish_id"], 0
            record.update(job, rec["id"], remote_id=publish_id, upload={"session": url, "offset": 0, "size": size},
                          error=None)
        try:
            with open(post.video, "rb") as fh:
                for i in range(src["total_chunk_count"]):
                    start = i * src["chunk_size"]
                    end = size - 1 if i == src["total_chunk_count"] - 1 else start + src["chunk_size"] - 1
                    if end < offset:
                        continue                                  # this chunk is already there
                    fh.seek(start)
                    data = fh.read(end - start + 1)
                    request(c, "PUT", url, content=data, headers={
                        "Content-Type": "video/mp4", "Content-Length": str(len(data)),
                        "Content-Range": f"bytes {start}-{end}/{size}"})
                    offset = end + 1
                    record.update(job, rec["id"], upload={"session": url, "offset": offset, "size": size})
                    if progress:
                        progress(offset, size)
            break
        except PublishHTTPError as exc:
            # the upload URL lives 1 hour: an old one answers 4xx → init again once, from the first byte
            if fresh or attempt or exc.status is None or exc.status >= 500:
                raise
            fresh = True
    return {"remote_id": publish_id, "state": "processing", "url": None,
            "upload": {"session": None, "offset": size, "size": size}}


def refresh(job: str, rec: dict, c: httpx.Client) -> dict:
    if not rec.get("remote_id"):
        return rec
    data = _api(c, "post/publish/status/fetch/", access_token(c), {"publish_id": rec["remote_id"]})
    status = data.get("status")
    if status == "FAILED":
        return record.update(job, rec["id"], state="failed", error=f"TikTok: {data.get('fail_reason') or 'lỗi'}")
    if status == "SEND_TO_USER_INBOX":
        return record.update(job, rec["id"], state="inbox",
                             note="Đã vào hộp nháp TikTok — mở app → hộp thư, dán caption rồi bấm đăng (bật nhãn AI)")
    if status == "PUBLISH_COMPLETE":
        return record.update(job, rec["id"], state="published", note=None)
    return record.update(job, rec["id"], state="processing")
