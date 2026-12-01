"""Gateway side of series tự đăng (PB8, services/publish/series_publish.py) — every ~30 s from services/edge/app.py.

For each series a person switched on and that is not paused:
  1. an episode already given a slot but not complete (a post failed, or its task stopped half-way) → pause the series'
     publishing and tell the owner; "Thử lại" (retry) sends that episode again, "Bỏ qua" (skip) leaves it out
  2. else the next episode (services/publish/series_publish.next_episode) → reserve its slot, start the task "series_publish"
     (./scripts/publish.sh series-post <sid> <n>: YouTube publishAt + playlist, Facebook SCHEDULED, TikTok queued)
Nothing is posted out of order: an episode waits for every earlier one.
"""

from __future__ import annotations

import datetime as dt
from collections.abc import Callable

from services.orchestrator.tasks import TaskError, TaskManager
from libs.contracts import series
from libs.common import ports                       # the publish service (ADR-0018)
from libs.contracts.publishing import LABEL

RESUME_TRIES = 2                 # a cut upload is sent again this many times, then the series' publishing pauses


def _series_ids() -> list[str]:
    root = series.root()
    return sorted(p.name for p in root.iterdir() if p.is_dir() and series.ID_RE.match(p.name)) if root.is_dir() else []


def _job_busy(tasks, job: str) -> bool:
    return any(t.get("job_id") == job for t in (getattr(tasks, "active", lambda: [])() or []))


def _submit(tasks, sid: str, n: int, busy_jobs) -> bool:
    try:
        tasks.submit("series_publish", {"sid": sid, "n": n}, busy_jobs=busy_jobs)
        return True
    except TaskError:
        return False                                          # job busy → next tick


def tick(tasks: TaskManager, *, notify: Callable[[str | None, str], None] = lambda job, text: None,
         busy_jobs: Callable[[], set[str]] = set, now: dt.datetime | None = None) -> dict:
    out = {"scheduled": [], "paused": [], "retried": []}
    for sid in _series_ids():
        try:
            data = series.load(sid)
        except (OSError, ValueError):
            continue
        if not ports.publish().series_on(data):
            continue
        st = ports.publish().series_state(sid)
        if st["paused"]:
            continue
        wq = st.get("wait_quota")
        if wq:                                                # YouTube quota used up: wait for 0h Pacific, then go on
            if wq.get("day") == ports.publish().youtube_day(now):
                continue
            st["wait_quota"] = None
            st["retry"] = sorted(set(st["retry"] + [int(wq["n"])]))
            ports.publish().series_save_state(sid, st)
        wl = st.get("wait_limit")
        if wl and wl.get("until"):                            # the channel's upload limit: wait, then send it again
            if dt.datetime.fromisoformat(wl["until"]) > (now or dt.datetime.now(dt.timezone.utc)):
                continue
            st["wait_limit"] = {**wl, "until": None}          # the count of tries stays until the episode goes up
            st["retry"] = sorted(set(st["retry"] + [int(wl["n"])]))
            ports.publish().series_save_state(sid, st)
        cfg = ports.publish().series_settings(data)
        title = data.get("title") or sid
        stop = False
        for k, slot in sorted(st["slots"].items(), key=lambda kv: int(kv[0])):
            n, job = int(k), slot.get("job")
            if ports.publish().series_complete(job, cfg["platforms"]) or _job_busy(tasks, job):
                continue
            if n in st["retry"]:                               # the person asked (Thử lại / Tiếp tục): a fresh count
                if _submit(tasks, sid, n, busy_jobs):
                    st["retry"] = [x for x in st["retry"] if x != n]
                    st["slots"][k] = {**slot, "resumes": 0}
                    ports.publish().series_save_state(sid, st)
                    out["retried"].append(f"{sid}:{n}")
                stop = True
                break
            posts = ports.publish().series_episode_posts(job)
            if any(p["state"] == "uploading" for p in posts.values()):
                # cut half-way (gateway restarted, task stopped) and no task on it now: send the episode again — the
                # task continues the upload (services/publish/series_publish._resume_cut); still cut after RESUME_TRIES → pause
                tries = int(slot.get("resumes") or 0)
                if tries >= RESUME_TRIES:
                    why = f"Tập {n}: tải lên bị ngắt {tries} lần — kiểm mạng / máy rồi bấm Thử lại"
                    ports.publish().series_pause(sid, why)
                    out["paused"].append(sid)
                    notify(job, f"⚠ Series {title}: dừng tự đăng — {why}.")
                elif _submit(tasks, sid, n, busy_jobs):
                    st["slots"][k] = {**slot, "resumes": tries + 1}
                    ports.publish().series_save_state(sid, st)
                    out["retried"].append(f"{sid}:{n}")
                stop = True
                break
            failed = [f"{LABEL[p]}: {posts[p].get('error') or 'lỗi'}" for p in cfg["platforms"]
                      if posts.get(p) and posts[p]["state"] == "failed"]
            why = "; ".join(failed) or "tác vụ lên lịch dừng giữa chừng"
            ports.publish().series_pause(sid, f"Tập {n}: {why}"[:600])
            out["paused"].append(sid)
            notify(job, f"⚠ Series {title}: dừng tự đăng ở tập {n} — {why[:300]}. Mở trang Series → Lịch đăng: "
                        "Thử lại / Bỏ qua tập.")
            stop = True
            break
        if stop:
            continue
        row = ports.publish().series_next_episode(data, st, now)
        if not row:
            continue
        st["slots"][str(row["n"])] = {"job": row["job"], "at": row["at"], "planned": row["planned"],
                                      "shifted_from": row["shifted_from"]}
        ports.publish().series_save_state(sid, st)
        if not _submit(tasks, sid, row["n"], busy_jobs):
            st["slots"].pop(str(row["n"]), None)
            ports.publish().series_save_state(sid, st)
            continue
        out["scheduled"].append(f"{sid}:{row['n']}")
        total = len(ports.publish().series_episodes(data, st))
        when = ports.publish().series_slot_hours(row["at"])
        notify(row["job"], f"📺 {title} · tập {row['n']}/{total} lên lịch {when}: "
                           + " · ".join(LABEL[p] for p in cfg["platforms"])
                           + (" (TikTok: studio tự đăng đúng giờ, máy phải bật)" if "tiktok" in cfg["platforms"] else "")
                           + (f" — dời từ {ports.publish().series_slot_hours(row['shifted_from'])}" if row["shifted_from"] else ""))
    return out
