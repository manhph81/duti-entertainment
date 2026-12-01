"""Series tự đăng (docs/PUBLISH-PLAN.md §7, PB8): the episodes go online one after another, `interval_h` apart.

Only a person switches it on (settings.publish.enabled_by = "human", set by the web UI after the checklist was read) —
that is the consent for every episode of THIS series (§1). The checks of a single post still run for each episode
(services/publish/preflight.py); an episode that does not pass, or a post that fails, PAUSES the series' publishing (not
its production), and the later episodes wait: they never go out of order.

  settings(data)              settings.publish over DEFAULTS
  check(p)                    validate what the UI sends
  enable(sid, p) / disable    switch on (by a person) / off
  state(sid) / save_state     projects/_series/<sid>/publish.json: {slots: {"n": {job, at, shifted_from}}, playlist,
                              paused, skipped} — the plan and the playlist only; the posts are in each job's publish.json
  plan(data, st, now)         when each episode goes out (stored slots stay; the rest are computed, shifted when late)
  next_episode(data, st, now) the episode to schedule now, or None (waiting for videos / for the previous episode)
  episode_posts(job)          {platform: latest post of the current release}
  links(...)                  the "Phần trước / phần tiếp" line of the YouTube description

Times: slot(k) = start + (k − 1) × interval. Late (the video is ready after its slot − 15 min) → now + 15 min (5-minute
mark) and every later slot keeps the interval after it. Night hours are not skipped (decision Q7).
"""

from __future__ import annotations

import datetime as dt
import json
import os
import re
from zoneinfo import ZoneInfo

from libs.contracts import accepted_risks          # chấp nhận rủi ro QA (ADR-0064)
from libs.contracts import releases
from libs.common import ports                      # creative: series.save (ADR-0018)
from libs.contracts import series                 # read side + the series lock
from libs.platform.env import save_json
from services.publish import PLATFORMS, config as pconfig, record
from services.publish.draft import DraftError, parse_at

from services.publish import repo  # noqa: E402 (_series/<id>/publish.json: ADR-0021)
FILE = repo.FILE
DEFAULTS = {"auto": False, "platforms": list(PLATFORMS), "start": None, "interval_h": 3, "when": "all_done",
            "playlist": True, "enabled_by": None, "enabled_at": None}
LEAD = dt.timedelta(minutes=15)
FIRST_LEAD = dt.timedelta(minutes=30)
ACTIVE = ("uploading", "processing", "scheduled", "inbox", "published")
PLACEHOLDER = re.compile(r"^.*Phần trước\s*/\s*phần tiếp.*$", re.M | re.I)


from libs.contracts.publishing import SeriesPublishError  # noqa: F401 (moved, ADR-0018)


def settings(data: dict) -> dict:
    return {**DEFAULTS, **((data.get("settings") or {}).get("publish") or {})}


def on(data: dict) -> bool:
    s = settings(data)
    return bool(s["auto"]) and s.get("enabled_by") == "human"


def check(p: dict) -> dict:
    plats = [x for x in PLATFORMS if x in (p.get("platforms") or [])]
    if not plats:
        raise SeriesPublishError("Chọn ít nhất 1 nền tảng")
    try:
        interval = float(p.get("interval_h", 3))
    except (TypeError, ValueError):
        raise SeriesPublishError("Khoảng cách là số giờ") from None
    if not 0.5 <= interval <= 48:
        raise SeriesPublishError("Khoảng cách giữa 2 tập: 0,5–48 giờ")
    when = p.get("when") or "all_done"
    if when not in ("all_done", "rolling"):
        raise SeriesPublishError("Lúc lên lịch: all_done | rolling")
    start = None
    if p.get("start"):
        try:
            start = parse_at(str(p["start"])).isoformat()
        except DraftError as exc:
            raise SeriesPublishError(str(exc)) from None
    return {"platforms": plats, "interval_h": interval, "when": when, "start": start, "playlist": bool(p.get("playlist", True))}


@series.locked
def enable(sid: str, p: dict, by: str = "human") -> dict:
    data = series.load(sid)
    cfg = check(p)
    if cfg["start"] and parse_at(cfg["start"]) - dt.datetime.now(dt.timezone.utc) < LEAD and not state(sid)["slots"]:
        raise SeriesPublishError("Giờ đăng tập 1 phải sau bây giờ ít nhất 15 phút")
    data["settings"]["publish"] = {**DEFAULTS, **cfg, "auto": True, "enabled_by": by,
                                   "enabled_at": dt.datetime.now().astimezone().isoformat(timespec="seconds")}
    ports.creative().series_save(data)
    st = state(sid)
    st["paused"] = None
    save_state(sid, st)
    return data


@series.locked
def disable(sid: str) -> dict:
    data = series.load(sid)
    pub = settings(data)
    data["settings"]["publish"] = {**pub, "auto": False}
    return ports.creative().series_save(data)


def state(sid: str) -> dict:
    st = repo.series_plan_load(sid)
    return {"slots": st.get("slots") or {}, "playlist": st.get("playlist"), "paused": st.get("paused"),
            "skipped": st.get("skipped") or [], "retry": st.get("retry") or [],
            "wait_quota": st.get("wait_quota"),          # {n, day}: YouTube quota used up that (Pacific) day
            "wait_limit": st.get("wait_limit")}          # {n, until, tries}: the channel's own upload limit reached


def save_state(sid: str, st: dict) -> dict:
    return repo.series_plan_save(sid, st)


def pause(sid: str, reason: str) -> dict:
    st = state(sid)
    st["paused"] = reason[:600]
    return save_state(sid, st)


# ── plan ─────────────────────────────────────────────────────────────────────────────────────────────────────────
def _mark(t: dt.datetime, minutes: int = 5) -> dt.datetime:
    """UP to the next `minutes` mark — never earlier than t (12:10:30 → 12:15, not 12:10: the slot would then be
    under the 15 minutes lead the platform check wants, and the series would pause)."""
    if t.second or t.microsecond:
        t = t.replace(second=0, microsecond=0) + dt.timedelta(minutes=1)
    extra = (-t.minute) % minutes
    return t + dt.timedelta(minutes=extra) if extra else t


def _first(now: dt.datetime) -> dt.datetime:
    t = now + FIRST_LEAD
    return t.replace(minute=0, second=0, microsecond=0) + dt.timedelta(hours=1) if t.minute or t.second else t


def ready(ep: dict) -> bool:
    """The episode has a finished video that can be posted (a release, or a finished job that will become v1)."""
    job = ep.get("job")
    if not job or ep.get("status") != "done":
        return False
    try:
        info = releases.info(job)
    except OSError:
        return False
    return info["current"] is not None or releases.all_done(job)


def episodes(data: dict, st: dict) -> list[dict]:
    """The episodes that go online, in order (skipped ones — by the series or by the person here — left out)."""
    return [e for e in data["episodes"] if e.get("status") != "skipped" and e["n"] not in st["skipped"]]


def plan(data: dict, st: dict, now: dt.datetime | None = None) -> list[dict]:
    """[{n, title, job, ready, at, planned, shifted_from, fixed}] for every episode that goes online."""
    now = now or dt.datetime.now(dt.timezone.utc)
    cfg = settings(data)
    step = dt.timedelta(hours=float(cfg["interval_h"]))
    eps = episodes(data, st)
    fixed = {int(k): v for k, v in st["slots"].items()}
    first_fixed = next((fixed[e["n"]] for e in eps if e["n"] in fixed), None)
    if cfg["start"]:
        start = parse_at(cfg["start"])
    elif first_fixed:
        start = dt.datetime.fromisoformat(first_fixed["planned"] or first_fixed["at"])
    else:
        start = _first(now)
    out, prev = [], None
    for k, e in enumerate(eps):
        planned = start + k * step
        if e["n"] in fixed:
            at = dt.datetime.fromisoformat(fixed[e["n"]]["at"])
        else:
            at = planned
            if prev is not None:
                at = max(at, prev + step)
            at = max(at, _mark(now + LEAD))
        out.append({"n": e["n"], "title": e.get("title", ""), "job": e.get("job"), "ready": ready(e),
                    "at": at.isoformat(), "planned": planned.isoformat(), "fixed": e["n"] in fixed,
                    "shifted_from": planned.isoformat() if abs((at - planned).total_seconds()) >= 60 else None})
        prev = at
    return out


def episode_posts(job: str | None) -> dict:
    """{platform: the latest post of the current release} (failed / cancelled ones included, to show them)."""
    if not job:
        return {}
    try:
        v = releases.info(job)["current"]
        posts = record.load(job)["posts"]
    except (OSError, ValueError):
        return {}
    out = {}
    for p in posts:
        if p["release"] in (v, None) or v is None:
            out[p["platform"]] = p
    return out


def complete(job: str | None, platforms: list[str]) -> bool:
    """Every platform of the series has a scheduled / online post of this episode (none still uploading)."""
    posts = episode_posts(job)
    return all(posts.get(p) and posts[p]["state"] in ACTIVE and posts[p]["state"] != "uploading" for p in platforms)


def next_episode(data: dict, st: dict, now: dt.datetime | None = None) -> dict | None:
    """The plan row of the episode to schedule now, or None. Nothing while paused / off. In order: an episode is only
    taken when every earlier one has its slot and none of its posts is still uploading."""
    if not on(data) or st["paused"]:
        return None
    cfg = settings(data)
    rows = plan(data, st, now)
    if cfg["when"] == "all_done" and not all(r["ready"] for r in rows if not r["fixed"]):
        return None
    for r in rows:
        if r["fixed"]:
            if not complete(r["job"], cfg["platforms"]):
                return None                                 # an earlier episode is still on its way / has a problem
            continue
        return r if r["ready"] else None
    return None


def youtube_url(post: dict | None) -> str | None:
    return post.get("url") if post and post.get("state") in ACTIVE and post.get("url") else None


def playlist_url(st: dict) -> str | None:
    pid = (st.get("playlist") or {}).get("id")
    return f"https://www.youtube.com/playlist?list={pid}" if pid else None


_LINK = re.compile(r"(Phần trước|Phần tiếp|Cả series):\s*(https://\S+)")


def links(text: str, prev_url: str | None = None, next_url: str | None = None, list_url: str | None = None) -> str:
    """The description with one "Phần trước: … · Phần tiếp: … · Cả series: …" line (the caption step writes a
    placeholder "Phần trước / phần tiếp: (dán link khi đăng)"). Links already in the text stay unless given again."""
    old = {k: v for k, v in _LINK.findall(text or "")}
    vals = {"Phần trước": prev_url or old.get("Phần trước"), "Phần tiếp": next_url or old.get("Phần tiếp"),
            "Cả series": list_url or old.get("Cả series")}
    line = " · ".join(f"{k}: {v}" for k, v in vals.items() if v)
    body = re.sub(r"^.*(Phần trước|Phần tiếp|Cả series):\s*https://\S+.*$\n?", "", text or "", flags=re.M).rstrip()
    if PLACEHOLDER.search(body):
        return PLACEHOLDER.sub(line, body, count=1) if line else PLACEHOLDER.sub("", body, count=1).rstrip()
    return f"{body}\n{line}" if line else body


def slot_hours(at_iso: str) -> str:
    """"22:00 26/11" in publish.timezone (giờ Việt Nam)."""
    t = dt.datetime.fromisoformat(at_iso).astimezone(ZoneInfo(pconfig()["timezone"]))
    return t.strftime("%H:%M %d/%m")


# ── post one episode (task "series_publish" → ./scripts/publish.sh series-post <sid> <n>) ─────────────────────────────
def _prev_row(data: dict, st: dict, n: int) -> dict | None:
    eps = episodes(data, st)
    k = next((i for i, e in enumerate(eps) if e["n"] == n), None)
    return eps[k - 1] if k else None


def _summary(res: dict) -> str:
    from services.publish import LABEL
    bits = list(res["blocks"]) + [f"{LABEL[p]}: {b}" for p, r in res["posts"].items() for b in r["blocks"]]
    return "; ".join(bits)[:500]


def post_episode(sid: str, n: int, *, client=None) -> dict:
    """Schedule episode n on every platform of the series (those already scheduled / online are left alone; an upload
    that was cut — gateway restarted, task stopped — is continued, see _resume_cut). Any problem → the series'
    publishing pauses with the reason, then the error is raised. YouTube quota used up → no pause: the episode waits for
    the quota reset ({"waiting": "quota"}; services/orchestrator/series_publish.py takes it again after 0h Pacific time)."""
    from services.publish import LABEL, http, oauth, preflight, publisher, run, state as pstate, tokens
    data = series.load(sid)
    st = state(sid)
    cfg = settings(data)
    if not on(data):
        raise SeriesPublishError("Series này chưa bật tự đăng")
    slot = st["slots"].get(str(n))
    ep = next((e for e in data["episodes"] if e["n"] == n), None)
    if not slot or not ep or not ep.get("job"):
        raise SeriesPublishError(f"Tập {n} chưa được xếp lịch")
    job = ep["job"]
    at = dt.datetime.fromisoformat(slot["at"])
    now = dt.datetime.now(dt.timezone.utc)
    if at - now < LEAD:                                   # the task waited (job busy, gateway restarted…): a bit later
        new = _mark(now + LEAD)
        slot = {**slot, "at": new.isoformat(), "shifted_from": slot.get("shifted_from") or slot["at"]}
        st["slots"][str(n)] = slot
        save_state(sid, st)
    at_iso = slot["at"]
    privacy = {"youtube": "public", "tiktok": "PUBLIC_TO_EVERYONE"}
    posted = []
    own = client is None
    c = client or http.client()
    try:
        posted += _resume_cut(sid, n, job, cfg, now, c)
        have = episode_posts(job)
        todo = [p for p in cfg["platforms"] if not (have.get(p) and have[p]["state"] in DONE)]
        if not todo:
            return {"n": n, "job": job, "posted": posted}
        prev = _prev_row(data, st, n)
        prev_yt = episode_posts(prev["job"]).get("youtube") if prev else None
        edits: dict = {}
        if "youtube" in todo:
            y: dict = {}
            if cfg["playlist"]:
                pl = st.get("playlist") or {}
                y = {"playlist_id": pl["id"], "playlist_title": pl.get("title", "")} if pl.get("id") \
                    else {"playlist_new": " ".join(str(data.get("title") or sid).split())[:150]}
            edits["youtube"] = y
        risk = accepted_risks.summary(job)                # ADR-0064: never posted by itself — the person posts this one
        if risk:
            pause(sid, f"Tập {n}: có bước chấp nhận rủi ro QA ({risk}) — không tự đăng, đăng tay ở trang job")
            raise SeriesPublishError(f"Tập {n} có bước chấp nhận rủi ro QA ({risk}) — không tự đăng")
        try:
            res = preflight.check(job, todo, at=at_iso, confirmed=True, privacy=privacy, edits=edits)
        except (ValueError, DraftError) as exc:
            pause(sid, f"Tập {n}: {exc}")
            raise
        if not res["ok"]:
            if quota_only(res):                           # a normal limit, not a problem: wait for the reset
                st = state(sid)
                st["wait_quota"] = {"n": n, "day": pstate.youtube_day()}
                save_state(sid, st)
                return {"n": n, "job": job, "posted": posted, "waiting": "quota"}
            why = _summary(res)
            pause(sid, f"Tập {n}: {why}")
            raise SeriesPublishError(f"Tập {n} chưa đăng được: {why}")
        if "youtube" in todo:
            text = res["posts"]["youtube"]["post"]["text"]
            edits["youtube"]["text"] = links(text, youtube_url(prev_yt), None, playlist_url(st))
        for p in todo:
            try:
                post = run.post(job, p, privacy=privacy.get(p) if p != "facebook" else None, edit=edits.get(p) or None,
                                at=at_iso, by=f"series:{sid}", client=c)
            except (http.PublishHTTPError, oauth.OAuthError, DraftError, run.NotYet) as exc:
                if p == "youtube" and upload_limit(exc):  # the channel's daily limit: wait, then try again by itself
                    st = state(sid)
                    tries = int((st.get("wait_limit") or {}).get("tries") or 0) + 1
                    if tries <= LIMIT_TRIES:
                        until = dt.datetime.now(dt.timezone.utc) + LIMIT_WAIT
                        st["wait_limit"] = {"n": n, "until": until.isoformat(timespec="seconds"), "tries": tries}
                        save_state(sid, st)
                        return {"n": n, "job": job, "posted": posted, "waiting": "upload_limit", "until": st["wait_limit"]["until"]}
                mod = publisher(p)
                why = mod.reason(exc) if isinstance(exc, http.PublishHTTPError) and hasattr(mod, "reason") else str(exc)
                pause(sid, f"Tập {n} · {LABEL[p]}: {why}"[:600])
                raise
            posted.append(p)
            if p != "youtube":
                continue
            pl = post.get("playlist") or {}
            if pl.get("id") and not (st.get("playlist") or {}).get("id"):
                st["playlist"] = {"id": pl["id"], "title": pl.get("title", "")}
                save_state(sid, st)
            url = post.get("url")
            if prev_yt and url and prev_yt.get("remote_id"):          # the previous episode now points here
                try:
                    new = links(prev_yt.get("text") or "", None, url, playlist_url(st))
                    if new != (prev_yt.get("text") or ""):
                        with tokens.using(record.slot_of(prev_yt)):            # the account that posted it
                            publisher("youtube").set_description(c, prev_yt, new)
                        record.update(prev["job"], prev_yt["id"], text=new)
                except (http.PublishHTTPError, oauth.OAuthError) as exc:
                    record.update(prev["job"], prev_yt["id"], note=f"Chưa thêm được link phần tiếp: {exc}"[:500])
    finally:
        if own:
            c.close()
    st = state(sid)
    if (st.get("wait_limit") or {}).get("n") == n:        # it went up: the next limit starts a fresh count
        st["wait_limit"] = None
        save_state(sid, st)
    return {"n": n, "job": job, "at": at_iso, "posted": posted}


LIMIT_WAIT = dt.timedelta(hours=3)      # YouTube's per-channel upload limit is over a rolling day: try every 3 h …
LIMIT_TRIES = 8                         # … for a day, then pause and tell the person


def upload_limit(exc) -> bool:
    return "uploadLimitExceeded" in (getattr(exc, "body", "") or "")


DONE = tuple(s for s in ACTIVE if s != "uploading")      # a post in these states needs nothing more from the series


def quota_only(res: dict) -> bool:
    """The check failed only because YouTube's daily quota is used up (services/publish/preflight.py)."""
    if res["blocks"]:
        return False
    bad = {p: r for p, r in res["posts"].items() if not r["ok"]}
    return bool(bad) and all(p == "youtube" and r.get("quota") and len(r["blocks"]) == 1 for p, r in bad.items())


CUT_LATE = "Bị ngắt khi đang tải và giờ hẹn đã qua — studio tải lại cho giờ mới (bản tải dở chưa lên mạng)"


def _resume_cut(sid: str, n: int, job: str, cfg: dict, now: dt.datetime, c) -> list[str]:
    """Posts of this episode left "uploading" (the task was stopped half-way). Each is continued exactly as it was
    started — a resumable upload keeps its own time:
      tiktok             it was being sent at its time → send it now (run.post_due)
      youtube/facebook   its time is still ≥ 15 min ahead → continue with that time; else it is marked failed (nothing
                         of it is online: an unfinished upload publishes nothing) and posted again for the new slot
    → the platforms continued. Errors pause the series (like a new post)."""
    from services.publish import LABEL, http, oauth, run
    out = []
    for p, rec in episode_posts(job).items():
        if p not in cfg["platforms"] or rec["state"] != "uploading":
            continue
        try:
            if p == "tiktok":
                run.post_due(job, rec["id"], client=c)
            else:
                when = rec.get("publish_at")
                if not when or dt.datetime.fromisoformat(when) - now < LEAD:
                    record.update(job, rec["id"], state="failed", error=CUT_LATE)
                    continue
                run.post(job, p, privacy=rec.get("privacy"), at=when, by=f"series:{sid}", client=c)
        except (http.PublishHTTPError, oauth.OAuthError, DraftError, run.NotYet, run.ScheduleError) as exc:
            pause(sid, f"Tập {n} · {LABEL[p]} (tải tiếp): {exc}")
            raise
        out.append(p)
    return out


# ── what the series page shows ─────────────────────────────────────────────────────────────────────────────────────
def view(sid: str, now: dt.datetime | None = None) -> dict:
    data = series.load(sid)
    st = state(sid)
    cfg = settings(data)
    rows = plan(data, st, now)
    for r in rows:
        posts = episode_posts(r["job"])
        r["posts"] = {p: {k: posts[p].get(k) for k in ("id", "state", "url", "publish_at", "error", "note")}
                      for p in cfg["platforms"] if p in posts}
    return {"settings": cfg, "on": on(data), "paused": st["paused"], "playlist_url": playlist_url(st),
            "wait_quota": st["wait_quota"],
            "wait_limit": st.get("wait_limit"),
            "skipped": st["skipped"], "rows": rows,
            "waiting": cfg["when"] == "all_done" and not all(r["ready"] or r["fixed"] for r in rows)}


@series.locked
def act(sid: str, action: str, n: int | None = None, *, client=None) -> dict:
    """pause · resume · retry (episode n again) · skip (episode n is not posted) · cancel (every scheduled post of the
    series that is not online yet, then off)."""
    from services.publish import http, oauth, run
    data = series.load(sid)
    st = state(sid)
    if action == "pause":
        st["paused"] = "Đã dừng tự đăng (bấm Tiếp tục để chạy lại)"
    elif action == "resume":                             # episodes left half-done are sent again
        cfg = settings(data)
        st["retry"] = sorted(set(st["retry"] + [int(k) for k, v in st["slots"].items()
                                                if not complete(v.get("job"), cfg["platforms"])]))
        st["paused"] = None
    elif action in ("retry", "skip"):
        if n is None or str(n) not in st["slots"] and action == "retry":
            raise SeriesPublishError("Chọn tập")
        if action == "retry":
            st["retry"] = sorted(set(st["retry"] + [n]))
        else:
            st["skipped"] = sorted(set(st["skipped"] + [n]))
            st["slots"].pop(str(n), None)
        st["paused"] = None
    elif action == "cancel":
        done, problems = 0, []
        for k, slot in st["slots"].items():
            for p in episode_posts(slot.get("job")).values():
                if p["state"] == "scheduled" and str(p.get("by", "")).startswith("series:"):
                    try:
                        run.cancel(slot["job"], p["id"], client=client)
                        done += 1
                    except (run.ScheduleError, http.PublishHTTPError, oauth.OAuthError) as exc:
                        problems.append(f"Tập {k}: {exc}")
        save_state(sid, {**st, "paused": None})
        disable(sid)
        return {"cancelled": done, "problems": problems}
    else:
        raise SeriesPublishError(f"Không hiểu hành động {action!r}")
    save_state(sid, st)
    return {"ok": True, "paused": st["paused"]}
