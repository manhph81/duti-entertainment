"""Scheduled posts the platform does not keep for us (docs/PUBLISH-PLAN.md §7.3, PB7).

YouTube and Facebook hold a scheduled post themselves (publishAt / SCHEDULED): the machine may be off at that time.
TikTok has no scheduling API: the post waits in publish.json as "scheduled" and the gateway sends it at its time.

  due(now)        TikTok posts whose time has come → [(job, post, late)]
  LATE_OK         late by more than this (machine / gateway was off) → not sent: marked failed "lỡ giờ hẹn", the
                  person decides again (posting hours later than chosen is not what they asked for)
  miss(job, post) mark it so
  to_refresh(now) posts whose state the platform will change by itself → [(job, post, every_s)]: YouTube / Facebook
                  scheduled for a time that has passed (→ published), any post still "processing" after the upload
                  (→ published / failed), a TikTok draft in the inbox (→ published once the person posts it in the app)
"""

from __future__ import annotations

import datetime as dt

from services.publish import record
from services.publish.run import job_ids

from libs.contracts.publishing import LATE_OK  # noqa: E402,F401  (ADR-0018)
REFRESH_AFTER = dt.timedelta(minutes=2)       # give the platform a moment to flip it to public


def _when(post: dict) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(post["publish_at"]) if post.get("publish_at") else None
    except ValueError:
        return None


def _posts(states: tuple[str, ...]) -> list[tuple[str, dict]]:
    out = []
    for job in job_ids():
        try:
            posts = record.load(job)["posts"]
        except (OSError, ValueError):
            continue                                       # a broken publish.json must not stop the others
        out += [(job, p) for p in posts if p["state"] in states]
    return out


def _scheduled() -> list[tuple[str, dict]]:
    return _posts(("scheduled",))


# how often to ask again, by the age of the post: processing usually ends in minutes; an inbox draft waits for a person
PROCESSING_EVERY = ((dt.timedelta(hours=1), 60), (dt.timedelta(days=1), 600), (dt.timedelta(days=3), 3600))
INBOX_EVERY, INBOX_FOR = 1800, dt.timedelta(days=7)
SCHEDULED_EVERY = 600


def _age(post: dict, now: dt.datetime) -> dt.timedelta:
    try:
        return now - dt.datetime.fromisoformat(post.get("updated") or post["at"])
    except (KeyError, ValueError):
        return dt.timedelta(0)


def due(now: dt.datetime | None = None) -> list[tuple[str, dict, dt.timedelta]]:
    now = now or dt.datetime.now(dt.timezone.utc)
    out = []
    for job, post in _scheduled():
        when = _when(post)
        if post["platform"] == "tiktok" and when and when <= now:
            out.append((job, post, now - when))
    return sorted(out, key=lambda x: -x[2])                # the oldest first


CUT_AFTER = dt.timedelta(minutes=5)        # an upload writes publish.json after every chunk: quiet this long = cut


def cut(now: dt.datetime | None = None) -> list[tuple[str, dict]]:
    """TikTok posts cut while they were being sent at their time (gateway restarted, task stopped): "uploading", a
    time that has passed, nothing written for CUT_AFTER → [(job, post)] (services/orchestrator/publish_tick.py sends them again)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    out = []
    for job, p in _posts(("uploading",)):
        when = _when(p)
        if str(p.get("by", "")).startswith("series:"):
            continue                                       # a series episode: services/orchestrator/series_publish.py resends + tells
        if p["platform"] == "tiktok" and when and when <= now and _age(p, now) >= CUT_AFTER:
            out.append((job, p))
    return out


def miss(job: str, post: dict, late: dt.timedelta) -> dict:
    h = int(late.total_seconds() // 3600)
    m = int(late.total_seconds() % 3600 // 60)
    return record.update(job, post["id"], state="failed", note=None,
                         error=f"Lỡ giờ hẹn ({h} giờ {m} phút trước) — máy / gateway tắt lúc đó, chưa gửi gì. "
                               "Đăng lại hoặc hẹn giờ mới trong hộp thoại Đăng bài")


def to_refresh(now: dt.datetime | None = None) -> list[tuple[str, dict, int]]:
    now = now or dt.datetime.now(dt.timezone.utc)
    out = []
    for job, p in _posts(("scheduled", "processing", "inbox")):
        if p["state"] == "scheduled":
            if p["platform"] in ("youtube", "facebook") and (w := _when(p)) and w + REFRESH_AFTER <= now:
                out.append((job, p, SCHEDULED_EVERY))
        elif p["state"] == "processing":
            age = _age(p, now)
            every = next((s for limit, s in PROCESSING_EVERY if age <= limit), None)
            if every:                                      # after 3 days: the button "Làm mới trạng thái" only
                out.append((job, p, every))
        elif p["platform"] == "tiktok" and _age(p, now) <= INBOX_FOR:
            out.append((job, p, INBOX_EVERY))
    return out


def thumbnails_due(now: dt.datetime | None = None) -> list[tuple[str, dict]]:
    """YouTube posts whose thumbnail failed for a passing reason (429 / 5xx) and whose retry time has come — and the
    older posts that only have the note (before thumbnail_retry_at existed: tried once more)."""
    now = now or dt.datetime.now(dt.timezone.utc)
    out = []
    for job, p in _posts(("processing", "scheduled", "published")):
        if p["platform"] != "youtube" or not p.get("remote_id") or not p.get("thumbnail") or p.get("thumbnail_set"):
            continue
        at = p.get("thumbnail_retry_at")
        if at:
            try:
                if dt.datetime.fromisoformat(at) <= now:
                    out.append((job, p))
            except ValueError:
                continue
        elif "thumbnail_tries" not in p and "hình thu nhỏ" in (p.get("note") or "") and "verify" not in (p.get("note") or ""):
            out.append((job, p))
    return out
