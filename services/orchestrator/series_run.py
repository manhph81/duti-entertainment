"""Chạy series (docs/SERIES-PLAN.md S2): tập k xong → tạo job tập k+1; tập lỗi / bị huỷ → series tạm dừng.

Called from the runner's tick (one thread: an episode job is fully set up before the runner can pick it):
  tick(runner)          every approved / running series: sync each episode with its job, start the next, finish
  start_next(runner, s) create the job of the next planned episode from the plan + the series settings

An episode job = a normal job made like "Tạo video": brief (topic = episode title), then studio writes what the plan
already knows — research_brief.json from the series research (Research step done, no model call), voice, character,
engine / model, tự duyệt, music — and projects/<job>/series_episode.json (Phần k/N, previous / next episode) that the
creative prompts and QA read (services/creative/series.prompt_block, script_issues, caption_issues).
"""

from __future__ import annotations

import re
import time

from libs.common import line_messages as line_api         # message builders (ADR-0018)
from libs.contracts.commands import Command
from libs.platform import PROJECT_ROOT
from services.orchestrator import auto_approve, checkpoint
from libs.contracts import engines, series        # read side + the series lock (ADR-0018)
from libs.common import ports                      # media: voice + character (ADR-0018)
from libs.platform.env import load_json, save_json
from libs.platform.platform import data_dir
from libs.contracts.schemas import validate
from libs.platform import artifacts

RUN_STATES = ("approved", "running")
RETRY_DELAY_S = 60          # a failed episode is run again after this pause (a provider hiccup / rate limit has time to clear)
DEFAULT_RETRY = 2


def _owner(runner, data: dict) -> str:
    """Who gets the LINE messages of the episodes: the studio owner (LINE_OWNER_USER_ID), else a real LINE user of an
    earlier episode, else "ui" (the runner's _push maps "ui" to the owner too)."""
    if getattr(runner, "owner", ""):
        return runner.owner
    for e in data["episodes"]:
        row = runner.store.get(e["job"]) if e.get("job") else None
        if row and str(row.get("user_id") or "").startswith("U"):
            return row["user_id"]
    return "ui"


@series.locked
def start_next(runner, sid: str) -> str | None:
    """Create the job of the next planned episode. → job id, or None (nothing left / series not running).

    The new job waits (paused, reason series_setup) until research / voice / character / music are in place, and is
    written into series.json right away: a failure in between cancels it and pauses the series — before, a half-made
    job ran as a normal job (no series research) and the next tick created another one for the same episode.
    """
    data = series.load(sid)
    if data["state"] not in RUN_STATES:
        return None
    ep = next((e for e in data["episodes"] if e.get("status", "planned") == "planned"), None)
    if not ep:
        return None
    st = data["settings"]
    try:
        reply = runner.handle(Command("video", args={"topic": ep["title"], "audience": st["audience"], "duration": st["duration_s"]}),
                              _owner(runner, data))
    except (Exception, SystemExit) as exc:                       # SystemExit: job id taken (new_job.sh at the same time)
        reply = f"lỗi: {exc}"
    m = re.search(r"#(\d{4})", reply)
    if not m:
        ports.creative().series_set_state(sid, "paused", plan_issues=[f"Không tạo được tập {ep['n']}: {reply[:300]}"])
        return None
    jid = m.group(1)
    row0 = runner.store.get(jid) or {}
    runner.store.update(jid, state="paused", reason="series_setup", resume_at=None)   # not runnable until set up
    for e in data["episodes"]:
        if e["n"] == ep["n"]:
            e["job"], e["status"] = jid, "created"
    ports.creative().series_save(data)
    try:
        _setup_episode(runner, data, ep, jid)
    except (Exception, SystemExit) as exc:
        runner.store.update(jid, state="cancelled", reason="series_setup_failed")
        for e in data["episodes"]:
            if e["n"] == ep["n"]:
                e["job"], e["status"] = None, "planned"
        data["state"], data["paused_reason"] = "paused", "setup_failed"
        data["plan_issues"] = [f"Không chuẩn bị được tập {ep['n']} (#{jid} đã huỷ): {str(exc)[:300]} — sửa rồi Chạy tiếp"]
        ports.creative().series_save(data)
        return None
    runner.store.update(jid, state=row0.get("state") or "queued", reason=row0.get("reason"), resume_at=row0.get("resume_at"))
    data = series.load(sid)
    data["state"] = "running"
    ports.creative().series_save(data)
    return jid


def _setup_episode(runner, data: dict, ep: dict, jid: str) -> None:
    """Everything the episode's job gets from the series before it may run."""
    sid, st = data["id"], data["settings"]
    store = artifacts.store()
    last = ep["n"] == len(data["episodes"])
    brief = store.read_json(jid, "brief.json")
    from libs.contracts import kids
    kind = kids.variant_of({"pipeline": st.get("pipeline"), "mode": st.get("mode")})   # story / lesson / values cartoon (K6)
    brief["goal"] = series.episode_goal(ep["n"], last, for_children=bool(kind))[:200]
    if (data.get("settings") or {}).get("channel"):          # every episode speaks / looks like the series' channel
        brief["channel"] = data["settings"]["channel"]
    if series.is_story(data):                              # truyện hư cấu: tone of the story, no "numbers need sources"
        brief = ports.creative().story_brief_patch(data, brief)
    cartoon = st.get("pipeline") == "animation"
    if cartoon:                                           # hoạt hình rối: the same cast in every episode (pipelines/animation.yaml)
        brief.update(pipeline="animation", cast=list(st["cast"]), aspect=st.get("aspect") or "9:16")
        if kind:                                          # its kind's steps + QA (ADR-0053 K4 / K6, libs/contracts/kids.py)
            brief["mode"] = kind
            if kind == "lesson":
                brief["lesson_kind"] = st.get("lesson_kind") or "letters"
    store.write_json(jid, "brief.json", brief, schema="brief")
    store.write_json(jid, "research_brief.json", ports.creative().series_episode_research(data, ep))
    checkpoint.write(jid, "research", "completed", artifacts={"research_brief": "research_brief.json"},
                     notes=f"từ {'bối cảnh truyện' if series.is_story(data) else 'giáo trình' if series.is_lesson(data) else 'research chung'} của series {sid} "
                           f"(tập {ep['n']}/{len(data['episodes'])})")
    if st.get("voice"):
        ports.media().voice_choose(jid, st["voice"], by=f"series {sid}")
    if st.get("character"):
        try:
            ports.media().character_attach(jid, PROJECT_ROOT / "library" / "characters" / st["character"])
        except (OSError, ValueError):
            pass
    plan = {k: st.get(k) for k in ("engine", "model", "claude_model", engines.FALLBACK_FIELD) if st.get(k)}
    if plan:
        ports.creative().engine_save_job_plan(jid, plan)
    auto_approve.set_mode(jid, bool(st.get("auto_approve")), f"series {sid}")
    if cartoon:                                           # a cartoon mixes ONE library track itself (anim_job): only a named track
        if st.get("music") not in (None, "ai", series.MUSIC_LIBRARY):
            try:
                runner.preselect_music(jid, st["music"])
            except ValueError:
                pass
    elif st.get("music") == "ai":
        runner.handle(Command("music", job=jid, args={"pick": "ai"}), _owner(runner, data))
    elif st.get("music") == series.MUSIC_LIBRARY:                # the track is picked at the music step (needs the script)
        runner.pick_library_music(jid, by=f"series {sid}")
    elif st.get("music"):
        try:
            runner.preselect_music(jid, st["music"])
        except ValueError:
            pass
    ports.creative().series_write_episode(jid, data, ep)


def _status_of(runner, jid: str) -> str:
    row = runner.store.get(jid)
    if row is None:                                              # deleted on the web UI: the series must not wait forever
        return "failed"
    state = row.get("state")
    if state == "done":
        return "done"
    if state in ("failed", "cancelled"):
        return "failed"
    return "running" if state else "created"


def tick(runner) -> None:
    for sid in [d["id"] for d in ports.creative().series_list_all()]:
        with series.LOCK:                                    # re-read under the lock: no stale copy saved over a pause
            try:
                data = series.load(sid)
            except (FileNotFoundError, ValueError):
                continue
            _tick_series(runner, data)


def _tick_series(runner, data: dict) -> None:
    notify_plan(runner, data)
    if data["state"] not in RUN_STATES + ("paused",):
        return
    sid = data["id"]
    changed = False
    failed = None
    for e in data["episodes"]:
        if e.get("job") and e.get("status") in ("created", "running", "failed"):
            now = _status_of(runner, e["job"])
            if now != e["status"]:
                e["status"] = now
                changed = True
            if now == "failed" and failed is None:
                failed = e
    if changed:
        ports.creative().series_save(data)
    if data["state"] == "paused":
        # paused because an episode failed, and that episode is being made again (job "Chạy tiếp") or is done:
        # the series runs again right away — the next episode still waits for this one (only one episode at a time)
        if data.get("paused_reason") == "episode_failed" and not any(e.get("status") == "failed" for e in data["episodes"]):
            ports.creative().series_set_state(sid, "running", paused_reason=None, plan_issues=[])
        # paused by a failure that still has retries left (series made before auto_retry, or the limit was raised)
        elif data.get("paused_reason") == "episode_failed" and failed is not None \
                and int(failed.get("retries") or 0) < int(data["settings"].get("auto_retry", DEFAULT_RETRY)) \
                and (runner.store.get(failed["job"]) or {}).get("state") == "failed":
            ports.creative().series_set_state(sid, "running", paused_reason=None, plan_issues=[])
        return
    if failed is not None:
        row = runner.store.get(failed["job"]) or {}
        st = data["settings"]
        tries, limit = int(failed.get("retries") or 0), int(st.get("auto_retry", DEFAULT_RETRY))
        if row.get("state") == "failed" and tries < limit:            # cancelled by a person: never re-run by itself
            if time.time() - float(row.get("updated") or 0) < RETRY_DELAY_S:
                return                                              # wait a little before the next try
            failed["retries"], failed["status"] = tries + 1, "running"
            ports.creative().series_save(data)
            runner.handle(Command("resume", job=failed["job"]), _owner(runner, data))
            _notify(runner, series.load(sid), f"retry-{failed['job']}-{tries + 1}", line_api.text(
                f"🔁 Series {sid}: tập {failed['n']}/{len(data['episodes'])} (#{failed['job']}) lỗi"
                + (f" ({row['reason']})" if row.get("reason") else "") + f" → tự chạy lại lần {tries + 1}/{limit}."))
            return
        if row.get("state") == "failed" and st.get("on_fail") == "skip":
            failed["status"] = "skipped"
            ports.creative().series_save(data)
            _notify(runner, series.load(sid), f"skip-{failed['job']}", line_api.text(
                f"⏭ Series {sid}: tập {failed['n']} (#{failed['job']}) vẫn lỗi sau {tries} lần chạy lại → bỏ qua, chạy tập sau. "
                "Làm lại tập đó sau ở trang video."))
            return
        ports.creative().series_set_state(sid, "paused", paused_reason="episode_failed",
                         plan_issues=[f"Tập {failed['n']} (#{failed['job']}) {row.get('state') or 'đã bị xoá'}"
                                      + (f": {row['reason']}" if row.get("reason") else "")
                                      + (f" (đã tự chạy lại {tries} lần)" if tries else "")
                                      + " — chạy tiếp job đó (series chạy lại ngay) hoặc bỏ qua tập"])
        runner._push(row or {"job_id": failed["job"], "user_id": _owner(runner, data)},
                     line_api.text(f"⏸ Series {sid} tạm dừng: tập {failed['n']}/{len(data['episodes'])} (#{failed['job']}) "
                                   f"{'bị huỷ' if row.get('state') == 'cancelled' else 'lỗi'}. Sửa / làm lại tập đó, hoặc bỏ qua "
                                   "trên trang Series rồi bấm Chạy tiếp."))
        return
    if any(e.get("status") in ("created", "running") for e in data["episodes"]):
        return                                           # an episode is being made
    if any(e.get("status", "planned") == "planned" for e in data["episodes"]):
        over = budget_left(runner, data)
        if over is not None and over <= 0:                   # S4: token budget of the series used up
            limit = data["settings"]["max_tokens"]
            ports.creative().series_set_state(sid, "paused", paused_reason="budget",
                             plan_issues=[f"Hết ngân sách token: đã dùng ≥ {limit:,} token — tăng giới hạn hoặc bỏ giới hạn rồi Chạy tiếp"])
            _notify(runner, series.load(sid), f"budget-{limit}", line_api.text(
                f"⏸ Series {sid} tạm dừng: đã dùng hết ngân sách {limit:,} token. Tăng / bỏ giới hạn ở trang Series rồi Chạy tiếp."))
            return
        start_next(runner, sid)
        return
    done = [e for e in data["episodes"] if e.get("status") == "done"]
    ports.creative().series_set_state(sid, "done")
    row = runner.store.get(done[-1]["job"]) if done else None
    if row:
        runner._push(row, line_api.text(done_message(runner, data, done)))


def done_message(runner, data: dict, done: list[dict]) -> str:
    """LINE summary when a series ends: episodes, machine time, tokens (bff port: job_timing / job_usage)."""
    work = toks = 0
    for e in done:
        row = runner.store.get(e["job"])
        if not row:
            continue
        t = ports.bff().job_timing(runner.store, e["job"], row["created"], row) or {}
        u = ports.bff().job_usage(e["job"], row["created"]) or {}
        work += t.get("work_s") or 0
        toks += u.get("tokens") or 0
    skipped = [e for e in data["episodes"] if e.get("status") == "skipped"]
    return (f"✅ Series {data['id']} “{data.get('title') or data['theme']}” xong: {len(done)}/{len(data['episodes'])} tập "
            f"({', '.join('#' + e['job'] for e in done)})"
            + (f", bỏ qua {len(skipped)}" if skipped else "")
            + f"\n⏱ máy làm ~{max(1, round(work / 60))} phút · 🔤 ~{round(toks / 1000)}k token"
            + "\nTrên máy: trang Series → Sao chép caption cả bộ (theo thứ tự đăng). Trước khi đăng: bật nhãn AI.")


def budget_left(runner, data: dict) -> int | None:
    """Tokens left of settings.max_tokens (planning + episodes so far), None = no budget."""
    limit = (data.get("settings") or {}).get("max_tokens")
    if not limit:
        return None
    used = {}
    for e in data["episodes"]:
        row = runner.store.get(e["job"]) if e.get("job") else None
        if row:
            used[e["job"]] = ports.bff().job_usage(e["job"], row["created"])
    return limit - ports.creative().series_tokens_used(data["id"], used)


@series.locked
def act(sid: str, action: str, runner=None) -> dict:
    """pause | resume | skip (the failed / current episode) — the runner's tick does the rest.

    Skipping an episode whose job is still being made cancels that job (runner given) — before, it kept running
    outside the series and the next episode read its half-made script as "the previous part"."""
    data = series.load(sid)
    if action == "pause":
        if data["state"] not in RUN_STATES:
            raise ValueError(f"Series {sid} đang “{data['state']}” — không tạm dừng được")
        data["state"] = "paused"
        data["paused_reason"] = "user"
    elif action == "resume":
        if data["state"] != "paused":
            raise ValueError(f"Series {sid} đang “{data['state']}” — chỉ chạy tiếp được khi tạm dừng")
        bad = next((e for e in data["episodes"] if e.get("status") == "failed"), None)
        if bad:
            raise ValueError(f"Tập {bad['n']} (#{bad['job']}) còn lỗi — chạy tiếp job đó (trang video) hoặc bấm Bỏ qua tập lỗi")
        if data.get("paused_reason") == "budget":
            data["notified"] = [k for k in (data.get("notified") or []) if not k.startswith("budget")]
        data.update(state="running", plan_issues=[], paused_reason=None)
    elif action == "skip":
        bad = next((e for e in data["episodes"] if e.get("status") in ("failed", "created", "running")), None)
        if not bad:
            raise ValueError("Không có tập nào đang chạy / lỗi để bỏ qua")
        if bad.get("status") in ("created", "running") and bad.get("job"):
            if runner is None:
                raise ValueError(f"Tập {bad['n']} (#{bad['job']}) đang làm — huỷ job đó trước rồi bỏ qua")
            row = runner.store.get(bad["job"])
            if row and row["state"] not in ("done", "failed", "cancelled"):
                runner.handle(Command("cancel", job=bad["job"], args={"confirm": "1"}), row["user_id"])
        bad["status"] = "skipped"
        data.update(state="running", plan_issues=[], paused_reason=None)
    else:
        raise ValueError(f"Không có thao tác {action}")
    return ports.creative().series_save(data)


@series.locked
def set_retry(sid: str, auto_retry: int, on_fail: str) -> dict:
    data = series.load(sid)
    if not 0 <= int(auto_retry) <= 3 or on_fail not in ("pause", "skip"):
        raise ValueError("Tự chạy lại 0–3 lần; khi vẫn lỗi: pause | skip")
    data["settings"].update(auto_retry=int(auto_retry), on_fail=on_fail)
    return ports.creative().series_save(data)


@series.locked
def set_music(sid: str, music: str | None) -> dict:
    """Music of the episodes NOT made yet: None (config) | "ai" | "library" | a library track."""
    data = series.load(sid)
    if data["state"] in ("done", "cancelled"):
        raise ValueError(f"Series {sid} đang “{data['state']}” — không đổi nhạc")
    data["settings"]["music"] = ports.creative().series_check_music(music)
    return ports.creative().series_save(data)


@series.locked
def set_channel(sid: str, cid: str | None) -> tuple[dict, list[str]]:
    """Channel of the series (docs/CHANNEL-PLAN.md P1): episodes NOT made yet follow the new one. An episode job that exists
    keeps the channel it was made for — its brief gets brief.channel = the old one (a job with brief.channel wins over the
    series). → (series, job ids pinned to the old channel).
    A finished or cancelled series may change channel too: there it only labels the series and its videos (list filter,
    which channel's lessons / publish accounts they use)."""
    data = series.load(sid)
    old = data["settings"].get("channel") or None
    pinned = []
    if old and old != cid:
        for e in data["episodes"]:
            brief = artifacts.store().read_json(e["job"], "brief.json", default=None) if e.get("job") else None
            if brief is not None:
                if not brief.get("channel"):
                    brief["channel"] = old
                    artifacts.store().write_json(e["job"], "brief.json", brief, schema="brief")
                    pinned.append(e["job"])
    data["settings"]["channel"] = cid
    return ports.creative().series_save(data), pinned


@series.locked
def set_engine(runner, sid: str, plan: dict) -> tuple[dict, list[str]]:
    """Engine / model of the planning and of the episodes NOT made yet (plan = engine.check_plan output; {} = config /
    máy). An episode job that is created or failed (not running) gets the same plan, so "Chạy tiếp" uses the new model
    (a provider down → 503): → (series, those job ids). A running / done episode keeps its job's plan."""
    data = series.load(sid)
    if data["state"] in ("done", "cancelled"):
        raise ValueError(f"Series {sid} đang “{data['state']}” — không đổi engine")
    for k in (*engines.KEYS, engines.FALLBACK_FIELD):
        data["settings"][k] = plan.get(k) or None
    jobs = []
    for e in data["episodes"]:
        row = runner.store.get(e["job"]) if e.get("job") else None
        if row and e.get("status") in ("created", "failed") and row.get("state") != "running":
            top = {k: v for k, v in plan.items() if k in (*engines.KEYS, engines.FALLBACK_FIELD)}
            stages = ports.creative().engine_job_plan(e["job"]).get("stages")              # per-step overrides the person set on the job stay
            ports.creative().engine_save_job_plan(e["job"], {**top, **({"stages": stages} if stages else {})})
            jobs.append(e["job"])
    return ports.creative().series_save(data), jobs


@series.locked
def set_budget(sid: str, max_tokens: int | None) -> dict:
    data = series.load(sid)
    if max_tokens is not None and max_tokens < 1000:
        raise ValueError("Giới hạn token tối thiểu 1000 (trống = không giới hạn)")
    data["settings"]["max_tokens"] = max_tokens
    return ports.creative().series_save(data)


# ---------------------------------------------------------------- S4: LINE (series <chủ đề> | <số tập>, approve buttons)
def _line_to(runner, data: dict) -> str:
    return data.get("line_user") or getattr(runner, "owner", "") or ""


def _notify(runner, data: dict, key: str, *messages: dict) -> None:
    """Send once per key (review, plan_failed, budget…); remember it in series.json."""
    if key in (data.get("notified") or []):
        return
    to = _line_to(runner, data)
    if to and to != "ui":
        runner.line.push(to, list(messages))
    data = series.load(data["id"])
    data["notified"] = [*(data.get("notified") or []), key]
    ports.creative().series_save(data)


def _plan_text(data: dict) -> str:
    eps = "\n".join(f"{e['n']}. {e['title']}" for e in data["episodes"])
    return f"📺 Series {data['id']} “{data.get('title') or data['theme']}” — {len(data['episodes'])} tập:\n{eps}"


def notify_plan(runner, data: dict) -> None:
    """A series made on LINE: its plan (or why planning failed) goes back to LINE, with approve buttons."""
    if data.get("origin") != "line":
        return
    if data["state"] == "review":
        _notify(runner, data, "review", line_api.buttons(
            f"Series {data['id']}: duyệt kế hoạch", f"📺 {data['id']} · Duyệt kế hoạch", _plan_text(data)[:900]
            + ("\n⚠ " + "\n⚠ ".join(data.get("plan_warnings", [])[:3]) if data.get("plan_warnings") else "")
            + "\nSửa chi tiết: trang Series trên máy.",
            [("Duyệt & chạy", f"action=series&series={data['id']}&do=approve"), ("Hủy series", f"action=series&series={data['id']}&do=cancel")]))
    elif data["state"] == "plan_failed":
        _notify(runner, data, "plan_failed", line_api.text(
            f"✘ Series {data['id']}: lập kế hoạch chưa đạt — " + "; ".join((data.get("plan_issues") or [])[:3])[:600]
            + "\nLập lại / sửa ở trang Series trên máy."))
    elif data["state"] == "approved" and not (data.get("approved_by") or "").startswith("chủ"):
        _notify(runner, data, "approved", line_api.text(_plan_text(data)[:1500] + "\n▶ Đã tự duyệt kế hoạch — chạy tập 1."))


def handle_line(runner, args: dict, user_id: str) -> str:
    do = args.get("do")
    if do == "list":
        items = ports.creative().series_list_all()[:8]
        if not items:
            return "Chưa có series nào. Tạo: series <chủ đề> | <số tập>"
        return "📺 Series:\n" + "\n".join(
            f"{x['id']} · {x.get('title') or x['theme']} · {sum(1 for e in x['episodes'] if e.get('status') == 'done')}/"
            f"{len(x['episodes']) or x['settings']['episodes']} tập · {x['state']}" for x in items)
    if do in ("approve", "cancel"):
        sid = str(args.get("series") or "")
        try:
            if do == "approve":
                ports.creative().series_approve(sid, by="chủ studio (LINE)")
                return f"▶ Đã duyệt kế hoạch series {sid} — chạy tập 1 (tự duyệt từng tập, xong tập nào làm tập sau)."
            ports.creative().series_set_state(sid, "cancelled")
            return f"Đã hủy series {sid}."
        except (FileNotFoundError, ValueError) as exc:
            return f"✘ {exc}"
    topic = " ".join(str(args.get("topic") or "").split())
    if len(topic) < 3:
        return "Thiếu chủ đề. Ví dụ: series Quản lý tiền cho Gen Z | 5"
    st = ports.creative().series_check_settings({"episodes": args.get("episodes") or 5, "duration_s": args.get("duration") or
                                int(runner.cfg.get("video", {}).get("default_duration_s", 60)),
                                "audience": args.get("audience") or runner.cfg.get("jobs", {}).get("default_audience", ""),
                                "auto_approve": True, "review_plan": True})
    if ports.creative().series_plan_engine(st, runner.cfg)["engine"] == "chat":
        return f"✘ {series.CHAT_BLOCK}"
    data = ports.creative().series_create(topic, st)
    data.update(origin="line", line_user=user_id if str(user_id).startswith("U") else None, notified=[])
    ports.creative().series_save(data)
    tasks = getattr(runner, "tasks", None)
    try:
        if tasks is None:
            raise RuntimeError("no task runner")
        tasks.submit("series_plan", {"series": data["id"]})
    except Exception:                                      # noqa: BLE001 — no task runner (tests / CLI): plan in a thread
        import threading
        threading.Thread(target=ports.creative().series_plan, args=(data["id"],), daemon=True).start()
    return (f"📺 Đã tạo series {data['id']} — “{topic}”, {st['episodes']} tập × {st['duration_s']}s.\n"
            "Đang lập kế hoạch (research chung + danh sách tập, ~1–2 phút) — xong sẽ gửi danh sách để bạn duyệt.")

