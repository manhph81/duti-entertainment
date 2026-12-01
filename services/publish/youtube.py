"""YouTube Shorts — Data API v3, resumable upload (docs/PUBLISH-PLAN.md §2, PB2).

  preview(post)                 the exact requests an upload sends (dry run, no network)
  connect(c) / disconnect(c)    OAuth (Desktop client, loopback 127.0.0.1 + PKCE) → refresh token in .env
  access_token(c)               a fresh 1-hour token from the refresh token (never stored)
  upload(job, rec, post, c)     resumable upload: session URL + offset saved in publish.json after every chunk, so a
                                Ctrl+C / lost network / closed laptop continues where it stopped
  refresh(job, rec, c)          processing → published / scheduled / failed, from videos.list

A vertical video ≤ 3 minutes becomes a Short by itself; "#Shorts" is already in the titles of captions.md.
Longer (ADR-0050, a story up to 12 minutes): the same upload as a normal video — no "#Shorts" (draft.no_shorts),
URL /watch?v= instead of /shorts/.
Scheduling: status.privacyStatus = private + status.publishAt → YouTube makes it public at that time.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable
from urllib.parse import urlencode

import httpx

from services.publish import config, oauth, record, state, tokens
from services.publish.draft import Post
from services.publish.http import PublishHTTPError, request

UPLOAD_URL = "https://www.googleapis.com/upload/youtube/v3/videos?uploadType=resumable&part=snippet,status"
SCOPE = "https://www.googleapis.com/auth/youtube"
TITLE_MAX = 100              # API limit (the 60 of captions.md is our own content rule)
DESCRIPTION_MAX_BYTES = 5000
TAGS_MAX_CHARS = 500


def video_url(video_id: str, long: bool = False) -> str:
    """A Short (≤ 3 minutes) → /shorts/<id>; a normal video (ADR-0050) → /watch?v=<id>."""
    return f"https://www.youtube.com/watch?v={video_id}" if long else f"https://www.youtube.com/shorts/{video_id}"


def tags(post: Post) -> list[str]:
    out, total = [], 0
    for t in (h.lstrip("#") for h in post.hashtags):
        if t and t not in out and total + len(t) + 1 <= TAGS_MAX_CHARS:
            out.append(t)
            total += len(t) + 1
    return out


def metadata(post: Post) -> dict:
    status = {"privacyStatus": post.privacy, "selfDeclaredMadeForKids": bool(post.made_for_kids),   # ADR-0053 K5
              "containsSyntheticMedia": bool(post.ai_label)}
    if post.publish_at:
        status["privacyStatus"] = "private"          # required by publishAt; public at that time (Q9)
        status["publishAt"] = post.publish_at
    return {"snippet": {"title": post.title, "description": post.text, "tags": tags(post),
                        "categoryId": str(config()["youtube"]["category_id"]),
                        "defaultLanguage": "vi", "defaultAudioLanguage": "vi"},
            "status": status}


def problems(post: Post) -> list[str]:
    out = []
    if not post.title.strip():
        out.append("Tiêu đề YouTube trống")
    if len(post.title) > TITLE_MAX:
        out.append(f"Tiêu đề YouTube dài {len(post.title)} ký tự (tối đa {TITLE_MAX})")
    if len(post.text.encode("utf-8")) > DESCRIPTION_MAX_BYTES:
        out.append(f"Mô tả YouTube quá {DESCRIPTION_MAX_BYTES} byte")
    if any(c in post.title + post.text for c in "<>"):
        out.append("YouTube không nhận dấu < hoặc > trong tiêu đề / mô tả")
    if post.privacy not in ("private", "unlisted", "public"):
        out.append(f"Quyền xem YouTube không hợp lệ: {post.privacy!r} (private | unlisted | public)")
    return out


def preview(post: Post) -> list[dict]:
    steps = [
        {"step": "Mở phiên tải lên (resumable)" + (" — video thường, không phải Shorts" if post.long else ""), "method": "POST", "url": UPLOAD_URL,
         "headers": {"X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": post.size},
         "json": metadata(post)},
        {"step": "Tải video lên phiên vừa mở", "method": "PUT", "url": "<địa chỉ phiên do YouTube trả về>",
         "body": f"{post.video} ({post.size} byte)"},
    ]
    if post.thumbnail_file:
        steps.append({"step": f"Đặt hình thu nhỏ = ảnh cảnh {post.thumbnail}", "method": "POST",
                      "url": f"{THUMB_URL}?videoId=<video_id>", "body": f"{post.thumbnail_file} (JPEG ≤ 2 MB)"})
    if (post.playlist or {}).get("new"):
        steps.append({"step": "Tạo danh sách phát", "method": "POST", "url": f"{API}/playlists?part=snippet,status",
                      "json": {"snippet": {"title": post.playlist["new"]}, "status": {"privacyStatus": post.privacy}}})
    if post.playlist:
        steps.append({"step": "Thêm video vào danh sách phát", "method": "POST", "url": f"{API}/playlistItems?part=snippet",
                      "json": {"snippet": {"playlistId": post.playlist.get("id") or "<id vừa tạo>",
                                           "resourceId": {"kind": "youtube#video", "videoId": "<video_id>"}}}})
    return steps


AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
TOKEN_URL = "https://oauth2.googleapis.com/token"
REVOKE_URL = "https://oauth2.googleapis.com/revoke"
API = "https://www.googleapis.com/youtube/v3"
CHUNK = 8 * 1024 * 1024            # a multiple of 256 KiB, as the resumable protocol wants
QUANTUM = 256 * 1024


NeedsReconnect = oauth.NeedsReconnect      # refresh token gone (revoked, expired, app still in Testing → 7 days)


# ── login ────────────────────────────────────────────────────────────────────────────────────────────────────────
def _app() -> tuple[str, str]:
    miss = tokens.missing_app("youtube")
    if miss:
        raise oauth.OAuthError(f"chưa có {', '.join(miss)} trong .env (docs/PUBLISH-SETUP.md mục 1)")
    keys = tokens.app("youtube")
    return keys["YOUTUBE_CLIENT_ID"], keys["YOUTUBE_CLIENT_SECRET"]


def auth_url(client_id: str, redirect_uri: str, state_: str, challenge: str) -> str:
    return AUTH_URL + "?" + urlencode({
        "client_id": client_id, "redirect_uri": redirect_uri, "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent", "include_granted_scopes": "true", "state": state_,
        "code_challenge": challenge, "code_challenge_method": "S256"})


def exchange(c: httpx.Client, code: str, redirect_uri: str, verifier: str) -> str:
    cid, secret = _app()
    resp = request(c, "POST", TOKEN_URL, retries=1, data={
        "code": code, "client_id": cid, "client_secret": secret, "redirect_uri": redirect_uri,
        "grant_type": "authorization_code", "code_verifier": verifier})
    refresh_token = resp.json().get("refresh_token")
    if not refresh_token:
        raise oauth.OAuthError("Google không trả refresh token — vào myaccount.google.com/permissions gỡ AI Film Studio "
                               "rồi chạy connect lại")
    return refresh_token


def access_token(c: httpx.Client) -> str:
    refresh_token = tokens.token("youtube")
    if not refresh_token:
        raise NeedsReconnect("YouTube chưa kết nối — chạy ./scripts/publish.sh connect youtube")
    cid, secret = _app()
    try:
        resp = request(c, "POST", TOKEN_URL, data={"client_id": cid, "client_secret": secret,
                                                     "refresh_token": refresh_token, "grant_type": "refresh_token"})
    except PublishHTTPError as exc:
        if exc.status in (400, 401) and "invalid_grant" in exc.body:
            raise NeedsReconnect("Token YouTube hết hiệu lực (bị gỡ quyền, đổi mật khẩu, hoặc app còn ở Testing → "
                                 "7 ngày) — chạy ./scripts/publish.sh connect youtube") from None
        raise
    return resp.json()["access_token"]


def _auth(access: str) -> dict:
    return {"Authorization": f"Bearer {access}"}


def channel(c: httpx.Client, access: str) -> dict:
    data = request(c, "GET", f"{API}/channels?part=snippet&mine=true", headers=_auth(access)).json()
    items = data.get("items") or []
    if not items:
        raise oauth.OAuthError("tài khoản Google này chưa có kênh YouTube — tạo kênh rồi connect lại")
    return {"id": items[0]["id"], "name": items[0]["snippet"]["title"]}


def login_url(redirect_uri: str, state_: str, challenge: str) -> str:
    return auth_url(_app()[0], redirect_uri, state_, challenge)


def finish_connect(c: httpx.Client, code: str, redirect_uri: str, verifier: str) -> dict:
    """code → refresh token in .env + the channel in accounts.json → {id, name}."""
    tokens.save_token("youtube", exchange(c, code, redirect_uri, verifier))
    acc = channel(c, access_token(c))
    state.set_account("youtube", acc)
    return acc


def connect(c: httpx.Client, *, say: Callable[[str], None] = print, timeout_s: float = 300.0,
            paste: bool = True) -> dict:
    """Terminal login: a loopback server on 127.0.0.1:<free port> catches Google's redirect."""
    verifier, challenge = oauth.pkce()
    st = oauth.new_state()
    with oauth.LoopbackServer() as srv:
        say("Mở link sau trong trình duyệt, đăng nhập Google của kênh và bấm Cho phép:\n\n"
            f"{login_url(srv.redirect_uri, st, challenge)}\n")
        say("Google báo \"Google hasn't verified this app\" → Advanced → Go to AI Film Studio (unsafe) → Continue.")
        if paste:
            say("Trình duyệt báo không mở được trang 127.0.0.1 → chép cả địa chỉ trên thanh địa chỉ, dán vào đây, Enter.")
        code = srv.wait(st, timeout_s=timeout_s, paste=paste)
        return finish_connect(c, code, srv.redirect_uri, verifier)


def disconnect(c: httpx.Client) -> bool:
    """Revoke at Google (best effort) and empty the token in .env. → True if Google confirmed the revoke."""
    refresh_token = tokens.token("youtube")
    ok = False
    if refresh_token:
        try:
            request(c, "POST", REVOKE_URL, retries=1, data={"token": refresh_token})
            ok = True
        except PublishHTTPError:
            ok = False
    tokens.save_token("youtube", None)
    state.set_account("youtube", None)
    return ok


# ── upload ───────────────────────────────────────────────────────────────────────────────────────────────────────
def reason(exc: PublishHTTPError) -> str:
    """A readable cause of a failed YouTube call (quota, upload limit…)."""
    body = exc.body or ""
    for key, msg in (("quotaExceeded", "Hết quota YouTube hôm nay — reset lúc 0h giờ Thái Bình Dương (~14–15h VN)"),
                     ("uploadLimitExceeded", "Kênh đã chạm giới hạn số video tải lên trong ngày của YouTube"),
                     ("youtubeSignupRequired", "Tài khoản chưa có kênh YouTube"),
                     ("forbidden", "YouTube từ chối (kiểm quyền youtube khi connect)")):
        if key in body:
            return msg
    return str(exc)


def _range_end(resp: httpx.Response) -> int:
    """308 Range "bytes=0-1048575" → next offset 1048576; no Range = nothing stored yet → 0."""
    rng = resp.headers.get("Range", "")
    try:
        return int(rng.rsplit("-", 1)[1]) + 1 if rng else 0
    except (IndexError, ValueError):
        return 0


def _start(c: httpx.Client, access: str, post: Post) -> str:
    resp = request(c, "POST", UPLOAD_URL, headers={
        **_auth(access), "Content-Type": "application/json; charset=UTF-8",
        "X-Upload-Content-Type": "video/mp4", "X-Upload-Content-Length": str(post.size)}, json=metadata(post))
    session = resp.headers.get("Location")
    if not session:
        raise PublishHTTPError("YouTube không trả địa chỉ phiên tải lên (Location)")
    state.add_quota(int(config()["youtube"]["upload_units"]))
    return session


def _probe(c: httpx.Client, access: str, session: str, size: int) -> int | dict | None:
    """Where did the session stop? → next offset (int), the finished video (dict), or None (session gone)."""
    try:
        resp = request(c, "PUT", session, headers={**_auth(access), "Content-Length": "0",
                                                   "Content-Range": f"bytes */{size}"})
    except PublishHTTPError as exc:
        if exc.status in (404, 410):
            return None
        raise
    if resp.status_code in (200, 201):
        return resp.json()
    return _range_end(resp)


def upload(job: str, rec: dict, post: Post, c: httpx.Client, *, chunk: int | None = None,
           progress: Callable[[int, int], None] | None = None) -> dict:
    """Upload (or continue) the post `rec` of publish.json. → the fields to store when done."""
    size = post.size
    chunk = chunk or CHUNK
    chunk = max(QUANTUM, chunk - chunk % QUANTUM)
    access = access_token(c)
    up = dict(rec.get("upload") or {})
    session, offset, video = up.get("session"), 0, None
    if session and up.get("size") == size:
        got = _probe(c, access, session, size)
        if isinstance(got, dict):
            video = got
        elif got is None:
            session = None                                        # expired (about a week) → a new session
        else:
            offset = got
    if not video and not session:
        session = _start(c, access, post)
        offset = 0
    record.update(job, rec["id"], upload={"session": session, "offset": offset, "size": size}, error=None)
    stuck = 0
    renewed = 0                                                   # 401 in a row: a new token did not help → stop
    with open(post.video, "rb") as fh:
        while video is None:
            fh.seek(offset)
            data = fh.read(chunk)
            end = offset + len(data) - 1
            headers = {"Content-Length": str(len(data)), "Content-Range": f"bytes {offset}-{end}/{size}"}
            try:
                resp = request(c, "PUT", session, headers={**_auth(access), **headers}, content=data)
            except PublishHTTPError as exc:
                if exc.status != 401 or renewed >= 2:
                    raise
                renewed += 1
                access = access_token(c)                          # the 1-hour token ran out mid-upload
                continue
            renewed = 0
            if resp.status_code in (200, 201):
                video = resp.json()
                offset = size
            else:
                nxt = _range_end(resp)
                stuck = stuck + 1 if nxt <= offset else 0
                if stuck >= 3:
                    raise PublishHTTPError(f"YouTube không nhận thêm dữ liệu (dừng ở byte {offset}) — thử lại sau")
                offset = nxt
            record.update(job, rec["id"], upload={"session": session, "offset": offset, "size": size})
            if progress:
                progress(offset, size)
    vid = video["id"]
    return {"remote_id": vid, "url": video_url(vid, post.long),
            "state": "scheduled" if post.publish_at else "processing",
            "upload": {"session": None, "offset": size, "size": size}}


# ── after the upload: thumbnail + playlist (docs/PUBLISH-PLAN.md §7.3) ─────────────────────────────────────────────
THUMB_URL = "https://www.googleapis.com/upload/youtube/v3/thumbnails/set"
THUMB_MAX_BYTES = 2 * 1024 * 1024          # YouTube: JPEG / PNG ≤ 2 MB
THUMB_UNITS = 50                           # thumbnails.set
PLAYLIST_UNITS = 50                        # playlists.insert / playlistItems.insert (playlists.list = 1)
PLAYLIST_PAGES = 4                         # ≤ 200 playlists listed


def playlists(c: httpx.Client) -> list[dict]:
    """The channel's playlists → [{id, title, count, privacy}] (newest first, as YouTube lists them)."""
    access = access_token(c)
    out, token = [], None
    for _ in range(PLAYLIST_PAGES):
        q = {"part": "snippet,status,contentDetails", "mine": "true", "maxResults": 50, **({"pageToken": token} if token else {})}
        data = request(c, "GET", f"{API}/playlists", headers=_auth(access), params=q).json()
        state.add_quota(1)
        for it in data.get("items") or []:
            out.append({"id": it["id"], "title": (it.get("snippet") or {}).get("title") or it["id"],
                        "count": (it.get("contentDetails") or {}).get("itemCount"),
                        "privacy": (it.get("status") or {}).get("privacyStatus")})
        token = data.get("nextPageToken")
        if not token:
            break
    return out


def _jpeg(path: str) -> bytes:
    """The scene picture as JPEG ≤ 2 MB (the pictures are PNG, often 1–3 MB)."""
    import io

    from PIL import Image
    img = Image.open(path).convert("RGB")
    for q in (92, 85, 75, 60):
        buf = io.BytesIO()
        img.save(buf, "JPEG", quality=q, optimize=True)
        if buf.tell() <= THUMB_MAX_BYTES:
            return buf.getvalue()
    raise PublishHTTPError("Ảnh hình thu nhỏ vẫn lớn hơn 2 MB sau khi nén")


THUMB_RETRY_H = (1, 3, 6, 12, 24)          # after a 429 / 5xx: try again after these hours, then give up
THUMB_NOTE = "Chưa đặt được hình thu nhỏ"


def _api_message(exc: PublishHTTPError) -> str:
    """The platform's own message ("error.message" of the JSON body), not the whole body."""
    import json as _json
    try:
        err = _json.loads(exc.body or "{}").get("error") or {}
        msg = err.get("message") if isinstance(err, dict) else str(err)
    except ValueError:
        msg = None
    return (msg or str(exc))[:200]


def thumb_retryable(exc: PublishHTTPError) -> bool:
    return exc.status is None or exc.status == 429 or exc.status >= 500


def thumb_reason(exc: PublishHTTPError) -> str:
    body = exc.body or ""
    if exc.status == 403 or "forbidden" in body:
        return (f"{THUMB_NOTE}: kênh chưa được bật ảnh thu nhỏ tuỳ chỉnh — xác minh kênh bằng số điện thoại "
                "(youtube.com/verify) rồi đặt lại trong YouTube Studio")
    if exc.status == 429 or "uploadRateLimitExceeded" in body:
        return f"{THUMB_NOTE}: YouTube giới hạn số lần tải hình thu nhỏ trong thời gian ngắn"
    return f"{THUMB_NOTE}: {_api_message(exc)}"


def _note_with(note: str | None, part: str | None) -> str | None:
    """The note without its old thumbnail part, plus `part` (None = just drop it)."""
    keep = [x for x in (note or "").split(" · ") if x and not x.startswith(THUMB_NOTE)]
    return " · ".join([*keep, *([part] if part else [])])[:500] or None


def _thumb_failed(job: str, rec: dict, exc: PublishHTTPError) -> dict:
    tries = int(rec.get("thumbnail_tries") or 0) + 1
    again = thumb_retryable(exc) and tries <= len(THUMB_RETRY_H)
    when = (dt.datetime.now().astimezone() + dt.timedelta(hours=THUMB_RETRY_H[tries - 1])) if again else None
    msg = thumb_reason(exc) + (f" — studio tự thử lại lúc {when.strftime('%H:%M %d/%m')}" if when
                               else " — đặt tay trong YouTube Studio")
    return record.update(job, rec["id"], thumbnail_tries=tries, thumbnail_retry_at=when.isoformat(timespec="seconds") if when else None,
                         note=_note_with(rec.get("note"), msg))


def _thumb_file(job: str, rec: dict) -> str | None:
    """The picture of the scene chosen for this post, from the release it was posted from."""
    from libs.contracts import releases
    from libs.platform.platform import data_dir
    from services.publish import draft
    jdir = data_dir() / job
    folder = jdir / releases.DIR / f"v{rec['release']}" if rec.get("release") else jdir
    if not folder.is_dir():
        folder = draft.source(job)[1]
    pic = next((x for x in draft.scene_pictures(folder) if x["id"] == rec.get("thumbnail")), None)
    return str(folder / pic["file"]) if pic else None


def retry_thumbnail(job: str, rec: dict, c: httpx.Client) -> dict:
    """The gateway's second (third…) try after a 429 / 5xx (services/orchestrator/publish_tick.py, schedule.thumbnails_due)."""
    path = _thumb_file(job, rec)
    if not path:
        return record.update(job, rec["id"], thumbnail_retry_at=None,
                             note=_note_with(rec.get("note"), f"{THUMB_NOTE}: không còn ảnh cảnh {rec.get('thumbnail')}"))
    try:
        set_thumbnail(c, access_token(c), rec["remote_id"], path)
    except PublishHTTPError as exc:
        return _thumb_failed(job, rec, exc)
    return record.update(job, rec["id"], thumbnail_set=True, thumbnail_retry_at=None, note=_note_with(rec.get("note"), None))


def set_thumbnail(c: httpx.Client, access: str, video_id: str, path: str) -> None:
    request(c, "POST", THUMB_URL, params={"videoId": video_id}, content=_jpeg(path),
            headers={**_auth(access), "Content-Type": "image/jpeg"})
    state.add_quota(THUMB_UNITS)


def create_playlist(c: httpx.Client, access: str, title: str, privacy: str | None) -> str:
    body = {"snippet": {"title": title, "defaultLanguage": "vi"},
            "status": {"privacyStatus": privacy if privacy in ("private", "unlisted", "public") else "private"}}
    data = request(c, "POST", f"{API}/playlists", params={"part": "snippet,status"},
                   headers={**_auth(access), "Content-Type": "application/json"}, json=body).json()
    state.add_quota(PLAYLIST_UNITS)
    return data["id"]


def add_to_playlist(c: httpx.Client, access: str, playlist_id: str, video_id: str) -> None:
    request(c, "POST", f"{API}/playlistItems", params={"part": "snippet"},
            headers={**_auth(access), "Content-Type": "application/json"},
            json={"snippet": {"playlistId": playlist_id, "resourceId": {"kind": "youtube#video", "videoId": video_id}}})
    state.add_quota(PLAYLIST_UNITS)


def after_upload(job: str, rec: dict, post: Post, c: httpx.Client) -> dict:
    """Thumbnail + playlist once the video exists. Each part is done once (thumbnail_set / playlist.added kept in
    publish.json, a created playlist's id is saved BEFORE the video is added: a re-run never makes a second one).
    A failure here does not fail the post — the video is online; the reason goes to the note."""
    vid = rec.get("remote_id")
    if not vid or not (post.thumbnail_file or post.playlist):
        return rec
    access = access_token(c)
    notes = []
    if post.thumbnail_file and not rec.get("thumbnail_set"):
        try:
            set_thumbnail(c, access, vid, post.thumbnail_file)
            rec = record.update(job, rec["id"], thumbnail_set=True)
        except PublishHTTPError as exc:
            rec = _thumb_failed(job, rec, exc)                # its own note part + when the gateway tries again
    pl = dict(rec.get("playlist") or {})
    if pl and not pl.get("added"):
        try:
            if not pl.get("id"):
                pl["id"] = create_playlist(c, access, pl["title"], post.privacy)
                rec = record.update(job, rec["id"], playlist=pl)
            add_to_playlist(c, access, pl["id"], vid)
            pl["added"] = True
            rec = record.update(job, rec["id"], playlist=pl)
        except PublishHTTPError as exc:
            notes.append(f"Chưa thêm được vào danh sách phát “{pl.get('title', '')}”: {exc}"[:240])
    if notes:
        rec = record.update(job, rec["id"], note=" · ".join([*(n for n in [rec.get("note")] if n), *notes])[:500])
    return rec


def extra_units(post: Post) -> int:
    """Quota units a post needs on top of the upload (thumbnail, playlist)."""
    return ((THUMB_UNITS if post.thumbnail_file else 0)
            + (PLAYLIST_UNITS * (2 if (post.playlist or {}).get("new") else 1) if post.playlist else 0))


def refresh(job: str, rec: dict, c: httpx.Client) -> dict:
    """Ask YouTube how the video is doing → updated post (publish.json)."""
    if not rec.get("remote_id"):
        return rec
    data = request(c, "GET", f"{API}/videos?part=status,processingDetails&id={rec['remote_id']}",
                   headers=_auth(access_token(c))).json()
    items = data.get("items") or []
    if not items:
        return record.update(job, rec["id"], state="failed", error="Video không còn trên YouTube (đã bị xoá?)")
    st = items[0].get("status") or {}
    proc = (items[0].get("processingDetails") or {}).get("processingStatus")
    upload_status = st.get("uploadStatus")
    if upload_status in ("failed", "rejected", "deleted") or proc in ("failed", "terminated"):
        why = st.get("rejectionReason") or st.get("failureReason") or proc or upload_status
        return record.update(job, rec["id"], state="failed", error=f"YouTube: {upload_status} ({why})")
    if upload_status != "processed" and proc != "succeeded":
        return record.update(job, rec["id"], state="processing")
    actual = st.get("privacyStatus")
    if st.get("publishAt") and actual == "private":
        return record.update(job, rec["id"], state="scheduled", privacy=actual)
    note = None
    if rec.get("privacy") in ("public", "unlisted") and actual == "private" and not rec.get("publish_at"):
        note = ("YouTube giữ video ở riêng tư dù đã chọn công khai: project Google chưa qua audit "
                "(docs/PUBLISH-SETUP.md mục 5.1)")
    keep = rec.get("note")                       # e.g. why the thumbnail / playlist failed: not wiped by a status read
    if note and keep and note not in keep:
        note = f"{keep} · {note}"[:500]
    return record.update(job, rec["id"], state="published", privacy=actual, note=note or keep)


# ── schedule (PB7) ───────────────────────────────────────────────────────────────────────────────────────────────
UPDATE_UNITS = 50                  # videos.update


def _status_body(rec: dict, publish_at: str | None) -> dict:
    status = {"privacyStatus": "private", "selfDeclaredMadeForKids": bool(rec.get("made_for_kids")),   # as uploaded
              "containsSyntheticMedia": bool(rec.get("ai_label"))}
    if publish_at:
        status["publishAt"] = publish_at
    return {"id": rec["remote_id"], "status": status}


def set_schedule(c: httpx.Client, rec: dict, publish_at: str | None) -> None:
    """Move publishAt (None = keep the video private, no time). videos.update part=status replaces the whole status,
    so the other fields are sent again."""
    if not rec.get("remote_id"):
        raise PublishHTTPError("Bài chưa có video trên YouTube")
    request(c, "PUT", f"{API}/videos?part=status", headers={**_auth(access_token(c)), "Content-Type": "application/json"},
            json=_status_body(rec, publish_at))
    state.add_quota(UPDATE_UNITS)


def cancel_schedule(c: httpx.Client, rec: dict) -> str:
    set_schedule(c, rec, None)
    return "Đã huỷ hẹn — video vẫn ở chế độ riêng tư trên kênh (xoá trong YouTube Studio nếu không cần)"


# ── series (PB8): the description of an episode already up gets the link of the next one ───────────────────────────
def set_description(c: httpx.Client, rec: dict, text: str) -> None:
    """videos.update part=snippet replaces the whole snippet: title, category and tags are sent again."""
    if not rec.get("remote_id"):
        raise PublishHTTPError("Bài chưa có video trên YouTube")
    import re as _re
    seen, tags_, total = set(), [], 0
    for t in _re.findall(r"#([^\s#.,;:!?()\[\]{}\"']+)", text):
        if t not in seen and total + len(t) + 1 <= TAGS_MAX_CHARS:
            seen.add(t)
            tags_.append(t)
            total += len(t) + 1
    body = {"id": rec["remote_id"], "snippet": {"title": rec.get("title") or "", "description": text, "tags": tags_,
                                                 "categoryId": str(config()["youtube"]["category_id"]),
                                                 "defaultLanguage": "vi", "defaultAudioLanguage": "vi"}}
    request(c, "PUT", f"{API}/videos?part=snippet", headers={**_auth(access_token(c)), "Content-Type": "application/json"},
            json=body)
    state.add_quota(UPDATE_UNITS)
