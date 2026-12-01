"""Post for real — the one path every caller uses (CLI, web UI task, gateway scheduler; series in PB8).

  post(job, platform, …)          preflight must have passed (shown + confirmed by a person). Creates or continues the
                                  publish.json line, uploads, refreshes the state once → the post.
                                  TikTok + a time: nothing is sent yet — the post waits as "scheduled" (TikTok has no
                                  scheduling API); the gateway posts it at that time (post_due, services/publish/schedule.py)
  post_due(job, post_id)          the scheduled TikTok post, now
  cancel(job, post_id)            a scheduled post: YouTube stays private without publishAt, Facebook's scheduled Reel
                                  is deleted, TikTok leaves the queue
  reschedule(job, post_id, at)    a new time (YouTube, TikTok; Facebook: cancel + schedule again)
  refresh(job, post_id)           ask the platform again (processing → published / scheduled / inbox / failed)

Account: a job posts with its channel's own account on that platform when one is connected (connect.account_for),
else the studio's; the post line keeps it (`account.channel`) and every later call on that post (cancel, reschedule,
refresh, the queued TikTok post) uses the SAME account, even if the channel changes later.

Errors:
  - lost network / 5xx / Ctrl+C during the upload: the post stays "uploading" with its session + offset, and the
    next post() for the same release continues it instead of starting a second one.
  - anything else (4xx, quota, token gone): the post becomes "failed" with a readable reason; a failed post does not
    block posting again.
"""

from __future__ import annotations

import datetime as dt

import httpx

from libs.common import ports                      # snapshots: orchestrator (ADR-0018)
from libs.contracts import releases               # info: read side
from libs.platform.platform import data_dir
from services.publish import LABEL, connect, draft, http, oauth, publisher, record, state, tokens
from services.publish.draft import DraftError, Post

LIVE = ("youtube", "facebook", "tiktok")      # platforms that can post for real
MIN_LEAD = dt.timedelta(minutes=15)
QUEUED_NOTE = ("Chờ tới giờ: studio tự đẩy lên TikTok đúng giờ hẹn — máy và gateway (./run.sh) phải đang bật lúc đó")


class NotYet(RuntimeError):
    """The platform cannot post for real yet."""


from libs.contracts.publishing import ScheduleError  # noqa: F401 (moved, ADR-0018)


def _find(job: str, post_id: str) -> dict:
    rec = next((x for x in record.load(job)["posts"] if x["id"] == post_id), None)
    if rec is None:
        raise KeyError(f"Không có bài {post_id} trong job {job}")
    return rec


slot_of = record.slot_of


def resumable(job: str, platform: str, release: int | None) -> dict | None:
    """The unfinished upload of this release on this platform (continue it, do not start another)."""
    for post in reversed(record.load(job)["posts"]):
        if post["platform"] == platform and post["release"] == release:
            return post if post["state"] == "uploading" else None
    return None


def _upload(job: str, rec: dict, p: Post, client: httpx.Client | None, progress=None) -> dict:
    mod = publisher(p.platform)
    own = client is None
    c = client or http.client()
    try:
        try:
            fields = mod.upload(job, rec, p, c, progress=progress)
        except http.PublishHTTPError as exc:
            cur = _find(job, rec["id"])
            if (exc.status is None or exc.status >= 500) and (cur.get("upload") or {}).get("session"):
                record.update(job, rec["id"], state="uploading", error=f"Đứt giữa chừng, chạy lại để tải tiếp: {exc}")
            else:
                reason = mod.reason(exc) if hasattr(mod, "reason") else str(exc)
                record.update(job, rec["id"], state="failed", error=reason)
            raise
        except (oauth.OAuthError, DraftError, OSError) as exc:
            record.update(job, rec["id"], state="failed", error=str(exc))
            raise
        done = record.update(job, rec["id"], **fields, error=None)
        if hasattr(mod, "after_upload"):                     # YouTube: thumbnail + playlist (never fails the post)
            try:
                done = mod.after_upload(job, done, p, c)
            except (http.PublishHTTPError, oauth.OAuthError, OSError) as exc:
                done = record.update(job, rec["id"], note=f"Video đã lên; chưa đặt được hình thu nhỏ / danh sách phát: {exc}"[:500])
        try:
            return mod.refresh(job, done, c)
        except (http.PublishHTTPError, oauth.OAuthError):
            return done                                      # uploaded; the state is read again by `status --refresh`
    finally:
        if own:
            c.close()


def post(job: str, platform: str, *, caption: int | None = None, privacy: str | None = None,
         edit: dict | None = None, at: str | None = None, again: bool = False, by: str = "human",
         client: httpx.Client | None = None, progress=None) -> dict:
    if platform not in LIVE:
        raise NotYet(f"Đăng thật lên {LABEL[platform]} chưa có")
    info = releases.info(job)
    if info["current"] is None:
        ports.orchestrator().releases_ensure_release(job)                         # a finished job without release.json becomes v1 first
    p = draft.build(job, platform, caption=caption, privacy=privacy, edit=edit, at=at)
    rec = resumable(job, platform, p.release)
    from services.publish.preflight import resume_time_block, resume_time_ok
    if rec is not None and not resume_time_ok(rec, p.publish_at):
        raise DraftError(resume_time_block(rec))                  # never post now what the person asked for later
    slot = slot_of(rec) if rec is not None else connect.account_for(job, platform)
    with tokens.using(slot):
        return _post(job, platform, p, rec, slot, by=by, again=again, client=client, progress=progress)


def _post(job: str, platform: str, p: Post, rec: dict | None, slot: str, *, by: str, again: bool, client, progress) -> dict:
    if rec is None:
        queued = platform == "tiktok" and bool(p.publish_at)
        name = (state.accounts().get(platform) or {}).get("name")
        rec = record.add(job, platform, p.release, by=by, caption=p.caption, title=p.title, text=p.text,
                         account={"channel": slot or None, **({"name": name} if name else {})},
                         privacy=p.privacy, ai_label=p.ai_label, publish_at=p.publish_at, edited=p.edited,
                         again=again, upload={"session": None, "offset": 0, "size": p.size},
                         **({"thumbnail": p.thumbnail} if p.thumbnail else {}),
                         **({"made_for_kids": True} if p.made_for_kids else {}),     # ADR-0053 K5
                         **({"playlist": {"id": p.playlist.get("id"), "title": p.playlist["title"],
                                          "new": bool(p.playlist.get("new")), "added": False}} if p.playlist else {}),
                         state="scheduled" if queued else "uploading", note=QUEUED_NOTE if queued else None)
        if queued:
            return rec
    return _upload(job, rec, p, client, progress)


def _release_post(job: str, rec: dict) -> Post:
    """The Post of a recorded line, from the release it was made for (refuses when that release changed)."""
    v, _folder = draft.source(job)
    if rec["release"] is not None and v != rec["release"]:
        raise DraftError(f"Bản phát hành đã đổi (hẹn cho v{rec['release']}, hiện là v{v}) — hẹn lại từ bản mới")
    p = draft.build(job, rec["platform"], caption=rec.get("caption"), privacy=rec.get("privacy"),
                    edit={"title": rec.get("title"), "text": rec.get("text")})
    p.publish_at = None                                      # it is that time now
    return p


def post_due(job: str, post_id: str, *, client: httpx.Client | None = None, progress=None) -> dict:
    """The scheduled TikTok post, now (the gateway calls it at its time)."""
    rec = _find(job, post_id)
    if rec["platform"] != "tiktok" or rec["state"] not in ("scheduled", "uploading"):
        raise ScheduleError(f"Bài {post_id} không còn chờ giờ đăng ({rec['state']})")
    try:
        p = _release_post(job, rec)
    except DraftError as exc:
        record.update(job, post_id, state="failed", error=str(exc), note=None)
        raise
    rec = record.update(job, post_id, state="uploading", note=None)
    with tokens.using(slot_of(rec)):
        return _upload(job, rec, p, client, progress)


def check_at(at: str) -> str:
    """A new time: ISO with timezone (naive = publish.timezone), at least 15 minutes from now → ISO."""
    when = draft.parse_at(at)
    if when - dt.datetime.now(dt.timezone.utc) < MIN_LEAD:
        raise ScheduleError(f"Giờ hẹn phải sau bây giờ ít nhất {int(MIN_LEAD.total_seconds() // 60)} phút")
    return when.isoformat()


def _with_client(client, fn, rec: dict | None = None):
    """fn(client) on the account of the post `rec` (the one it was made with)."""
    own = client is None
    c = client or http.client()
    try:
        with tokens.using(slot_of(rec) if rec else ""):
            return fn(c)
    finally:
        if own:
            c.close()


def cancel(job: str, post_id: str, *, client: httpx.Client | None = None) -> dict:
    rec = _find(job, post_id)
    if rec["state"] != "scheduled":
        raise ScheduleError("Chỉ huỷ được bài đang hẹn giờ (bài đã đăng thì xoá trên nền tảng)")
    if rec["platform"] == "tiktok":
        return record.update(job, post_id, state="cancelled", note="Đã huỷ hẹn — chưa gửi gì lên TikTok")
    note = _with_client(client, lambda c: publisher(rec["platform"]).cancel_schedule(c, rec), rec)
    return record.update(job, post_id, state="cancelled", note=note)


def reschedule(job: str, post_id: str, at: str, *, client: httpx.Client | None = None) -> dict:
    rec = _find(job, post_id)
    if rec["state"] != "scheduled":
        raise ScheduleError("Chỉ đổi giờ được bài đang hẹn giờ")
    when = check_at(at)
    if rec["platform"] == "facebook":
        raise ScheduleError("Facebook không cho đổi giờ Reel đã hẹn qua API — Huỷ hẹn rồi hẹn lại giờ mới")
    if rec["platform"] == "youtube":
        _with_client(client, lambda c: publisher("youtube").set_schedule(c, rec, when), rec)
    return record.update(job, post_id, publish_at=when)


def refresh(job: str, post_id: str, client: httpx.Client | None = None) -> dict:
    rec = _find(job, post_id)
    if rec["platform"] not in LIVE or rec["state"] not in ("processing", "scheduled", "inbox", "published"):
        return rec
    if rec["platform"] == "tiktok" and rec["state"] == "scheduled":
        return rec                                           # not sent yet: nothing to ask TikTok
    return _with_client(client, lambda c: publisher(rec["platform"]).refresh(job, rec, c), rec)


def job_ids() -> list[str]:
    root = data_dir()
    if not root.is_dir():
        return []
    return sorted(p.name for p in root.iterdir() if p.is_dir() and p.name.isdigit() and len(p.name) == 4)
