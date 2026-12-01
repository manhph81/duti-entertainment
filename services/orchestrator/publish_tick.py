"""Gateway side of scheduled posts (PB7, services/publish/schedule.py) — called every ~30 s from services/edge/app.py.

  - a TikTok post whose time came → background task "publish_due" (logged like every task; the job's other tasks
    and the runner are respected: a busy job is tried again next tick)
  - later than schedule.LATE_OK (machine / gateway was off) → not sent, marked "lỡ giờ hẹn", the owner is told
  - posts the platform changes by itself (scheduled past its time, still "processing", a TikTok inbox draft) → asked
    again at the interval schedule.to_refresh gives (1 min at first, then slower)
"""

from __future__ import annotations

import datetime as dt
import time
from collections.abc import Callable

from libs.common import ports                       # the publish service (ADR-0018): schedule, records, refresh
from libs.contracts.publishing import LATE_OK
from services.orchestrator.auto_publish import tick as auto_tick  # noqa: F401 — ADR-0036, reached by the gateway (ADR-0019 root)
from services.orchestrator.tasks import TaskError, TaskManager

_asked: dict[str, float] = {}
_resent: dict[str, int] = {}          # cut TikTok posts sent again (per gateway run)
RESEND_TRIES = 2


def tick(tasks: TaskManager, *, notify: Callable[[str, str], None] = lambda job, text: None,
         busy_jobs: Callable[[], set[str]] = set, now: dt.datetime | None = None) -> dict:
    out = {"started": [], "missed": [], "refreshed": []}
    pub = ports.publish()
    for job, post, late in pub.schedule_due(now):
        if late > LATE_OK:
            pub.schedule_miss(job, post, late)
            out["missed"].append(post["id"])
            notify(job, f"⚠ #{job}: lỡ giờ hẹn đăng TikTok ({post['publish_at'][:16].replace('T', ' ')}) vì máy / "
                        "gateway tắt — chưa gửi gì. Mở Đăng bài để đăng lại hoặc hẹn giờ mới.")
            continue
        try:
            tasks.submit("publish_due", {"job": job, "post": post["id"]}, busy_jobs=busy_jobs)
        except TaskError:
            continue                                        # job busy right now → next tick
        out["started"].append(post["id"])
        notify(job, f"⏰ #{job}: tới giờ hẹn — đang đẩy video lên TikTok (hộp nháp). Xong mở app TikTok → hộp thư, "
                    "dán caption, bật nhãn AI rồi bấm đăng.")
    for job, post in pub.schedule_cut(now):                 # a TikTok post cut while being sent at its time
        tries = _resent.get(post["id"], 0)
        if tries >= RESEND_TRIES:
            if tries == RESEND_TRIES:
                _resent[post["id"]] = tries + 1
                pub.record_update(job, post["id"], state="failed",
                              error="Bị ngắt khi đang đẩy lên TikTok (đã thử lại) — chưa có gì trên TikTok, mở Đăng bài để đăng lại")
                notify(job, f"⚠ #{job}: đẩy video lên TikTok bị ngắt nhiều lần — mở Đăng bài để đăng lại.")
            continue
        try:
            tasks.submit("publish_due", {"job": job, "post": post["id"]}, busy_jobs=busy_jobs)
        except TaskError:
            continue                                        # a task works on it / the job is busy → next tick
        _resent[post["id"]] = tries + 1
        out["started"].append(post["id"])
    mono = time.monotonic()
    for job, post, every in pub.schedule_to_refresh(now):
        if post["id"] in _asked and mono - _asked[post["id"]] < every:
            continue
        _asked[post["id"]] = mono
        if pub.refresh_post(job, post["id"]):               # False: a publish / network error → asked again in 10 minutes
            out["refreshed"].append(post["id"])
    for job, post in pub.schedule_thumbnails_due(now):      # a thumbnail YouTube refused for a while (429 / 5xx)
        done = pub.retry_thumbnail(job, post)               # None: a publish / network error → next tick
        if done is not None:
            out.setdefault("thumbnails", []).append((post["id"], bool(done.get("thumbnail_set"))))
    return out
