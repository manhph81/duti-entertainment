"""Gateway side of tự đăng chọn lúc tạo video (ADR-0036) — every ~30 s from services/edge/app.py, next to PB7 / PB8.

For each job whose publish_auto.json a person turned on in the app:
  1. the job is not finished yet → wait
  2. finished, the final cut not approved by a person → "chờ duyệt bản cuối", tell the owner once (LINE)
  3. approved ("Duyệt & đăng" / the build stage approved by a person) → the same checks as the Đăng bài dialog
     (services/publish/preflight.py, checklist counted as agreed when the person turned it on — like PB8); a block →
     "blocked" + tell the owner; else the task "publish" with the platforms / privacy / time chosen when the job was made
Nothing is posted twice: once the task is given the state is "started" and the tick leaves the job alone.
"""

from __future__ import annotations

from collections.abc import Callable

from libs.common import ports                       # the publish service (ADR-0018)
from libs.contracts import accepted_risks          # chấp nhận rủi ro QA (ADR-0064)
from libs.contracts import publish_auto as auto
from libs.contracts import releases
from libs.contracts.publishing import LABEL
from libs.platform import artifacts
from services.orchestrator.tasks import TaskError, TaskManager


def _names(plats: list[str]) -> str:
    return " · ".join(LABEL.get(p, p) for p in plats)


def tick(tasks: TaskManager, *, jobs: Callable[[], list[str]] = list, notify: Callable[[str, str], None] = lambda job, text: None,
         busy_jobs: Callable[[], set[str]] = set, now=None) -> dict:
    """jobs: the job ids to look at (the gateway: every job of its store — a job made in the app is always there)."""
    out = {"started": [], "waiting_approval": [], "blocked": []}
    st = artifacts.store()
    for job in sorted(set(jobs())):
        try:
            if not st.exists(job, auto.FILE):
                continue
        except ValueError:                              # not a job folder name
            continue
        data = auto.load(job)
        if not auto.active(data) or data["state"] in ("started", "blocked", "off"):
            continue
        if not releases.all_done(job):
            continue
        if not auto.final_by_human(job, data):
            if data["state"] != "awaiting_approval":
                auto.update(job, state="awaiting_approval")
                out["waiting_approval"].append(job)
                notify(job, f"🎬 #{job} xong — mở app xem video rồi bấm “Duyệt & đăng” để đăng lên {_names(data['platforms'])}.")
            continue
        risk = accepted_risks.summary(job)              # ADR-0064: a step accepted with its QA failing → a person posts it
        if risk:
            auto.update(job, state="blocked", note=f"Có bước chấp nhận rủi ro QA ({risk}) — không tự đăng: mở Đăng bài "
                                                   "xem cảnh báo rồi bấm Đăng"[:1000])
            out["blocked"].append(job)
            notify(job, f"⚠ #{job}: có bước chấp nhận rủi ro QA ({risk}) → không tự đăng, chờ bạn bấm Đăng.")
            continue
        try:
            res = ports.publish().preflight_check(job, data["platforms"], privacy=data.get("privacy") or {},
                                                  at=data.get("at") or None, confirmed=True)
        except Exception as exc:                        # noqa: BLE001 — a draft / publish error stops this job only
            res = {"ok": False, "blocks": [str(exc)]}
        if not res.get("ok"):
            why = "; ".join(res.get("blocks") or [b for p in (res.get("posts") or {}).values() for b in p.get("blocks") or []])
            auto.update(job, state="blocked", note=(why or "kiểm tra trước khi đăng chưa đạt")[:1000])
            out["blocked"].append(job)
            notify(job, f"⚠ #{job}: tự đăng dừng — {why[:300]}. Mở Đăng bài để xử lý.")
            continue
        try:
            t = tasks.submit("publish", auto.task_params(job, data), busy_jobs=busy_jobs)
        except TaskError:
            continue                                    # job busy right now → next tick
        auto.update(job, state="started", task=t.get("id"), note=None)
        out["started"].append(job)
        notify(job, f"📤 #{job}: đang đăng lên {_names(data['platforms'])} (tự đăng).")
    return out
