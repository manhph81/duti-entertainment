"""Series: list / create / plan (model or agent chat) / act, captions, publish settings, outline file.

Endpoints moved word for word from services/bff/api.py router() (PLAN G3.3); api.router() registers them in this order."""

from __future__ import annotations

import re
from pathlib import Path
from xml.etree.ElementTree import ParseError as ElementTreeError

from fastapi import APIRouter, HTTPException, Request

from libs.common import ports
from libs.contracts import engines
from libs.contracts.tasks import TaskError, VOICE_RE
from libs.platform.platform import data_dir
from services.bff import api
from services.bff.api import _content_length, channel_id, CHANNEL_RE, job_card, LINK_BUDGET_S, music_file, NewSeries, PlanAnswer, series_captions, series_card, series_channel, series_estimate, series_totals, SeriesAction, SeriesPlanEdit, SeriesPublishAct, SeriesPublishBody
from services.bff.routes import Ctx


def register(r: APIRouter, c: Ctx) -> None:
    g, need_tasks, runner, store, tasks = c.g, c.need_tasks, c.runner, c.store, c.tasks

    @r.put("/outline/extract", dependencies=g)
    async def extract_outline(request: Request, name: str) -> dict:
        """Nhân vật & phác thảo from a file (.txt / .md / .docx), raw body like /music/upload: → its text, for the
        textarea. Nothing is saved (services/creative/outline_file.py)."""
        from libs.contracts import series as series_c
        limit = series_c.MAX_FILE_BYTES
        if _content_length(request) > limit:
            raise HTTPException(status_code=413, detail=f"File lớn hơn {limit // 1024 // 1024} MB")
        data = bytearray()
        async for chunk in request.stream():
            data.extend(chunk)
            if len(data) > limit:
                raise HTTPException(status_code=413, detail=f"File lớn hơn {limit // 1024 // 1024} MB")
        try:
            text = ports.creative().outline_file_extract(Path(name).name, bytes(data))
        except (series_c.OutlineFileError, ElementTreeError) as exc:
            raise HTTPException(status_code=400, detail=str(exc) if isinstance(exc, ValueError) else f"File .docx lỗi XML: {exc}") from exc
        return {"name": Path(name).name, "text": text, "chars": len(text), "max": series_c.OUTLINE_MAX}

    # what "Xem prompt mẫu" of a story outline shows (owner 2026-12-07): read-only, a fixed list — never a path from the
    # browser. A single story: example outlines for the person (60 s · 8 min vi · 12 min en), not the director skill.
    OUTLINE_SKILLS = {"story_single": "docs/prompts/outline-story-single.md", "series_story": "skills/directors/series_story.md"}

    @r.get("/outline/skill/{which}", dependencies=g)
    def outline_skill(which: str) -> dict:
        """The example outlines of a single story / the director skill of a story series, to read on the outline box.
        Only the files of OUTLINE_SKILLS."""
        rel = OUTLINE_SKILLS.get(which)
        if not rel:
            raise HTTPException(status_code=404)
        f = api.PROJECT_ROOT / rel
        if not f.is_file():
            raise HTTPException(status_code=404)
        text = f.read_text(encoding="utf-8")
        return {"name": f.name, "path": rel, "text": text, "chars": len(text)}

    # ---- series (docs/SERIES-PLAN.md S1: plan = research chung + danh sách tập; S2 chạy các tập)
    def series_or_404(sid: str) -> dict:
        from libs.contracts import series as series_c
        try:
            return series_c.load(sid)
        except (FileNotFoundError, ValueError) as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc

    def series_tasks(sid: str) -> list[dict]:
        return [{"id": t["id"], "kind": t["kind"], "title": t["title"], "state": t["state"]}
                for t in (tasks.active() if tasks else []) if t["kind"] == "series_plan" and t["params"].get("series") == sid]

    @r.get("/series", dependencies=g)
    def get_series_list(channel: str = "") -> dict:
        if channel and not re.fullmatch(CHANNEL_RE, channel):
            raise HTTPException(status_code=400, detail="Mã kênh không hợp lệ")
        items = [series_card(x) for x in ports.creative().series_list_all()]
        if channel:
            items = [x for x in items if (x["settings"] or {}).get("channel") == channel]
        return {"items": items, "estimate": series_estimate(store, runner)}

    @r.post("/series", dependencies=g)
    def post_series(body: NewSeries) -> dict:
        if body.music_track:
            if body.music in ("ai", "library"):
                raise HTTPException(status_code=400, detail="Chọn một: AI tạo nhạc, thư viện (tự chọn bài) hoặc một bài cụ thể")
            music_file(body.music_track)
        voice = " ".join((body.voice or "").split())
        if voice and not VOICE_RE.match(voice):
            raise HTTPException(status_code=400, detail="Tên giọng không hợp lệ")
        if body.character and not (api.PROJECT_ROOT / "library" / "characters" / body.character / "character.json").is_file():
            raise HTTPException(status_code=400, detail=f"Không có nhân vật {body.character}")
        try:
            plan = ports.creative().engine_check_plan({"engine": body.engine, "model": body.model, "claude_model": body.claude_model})
            settings = ports.creative().series_check_settings({"episodes": body.episodes, "mode": body.mode, "duration_s": body.duration, "audience": body.audience,
                                              "character": body.character, "voice": voice or None,
                                              "channel": channel_id(body.channel),
                                              "music": body.music_track or (body.music or None), **(plan or {}),
                                              "fallback_models": body.fallback_models,
                                              "auto_approve": body.auto_approve, "review_plan": body.review_plan,
                                              "max_tokens": body.max_tokens, "auto_retry": body.auto_retry,
                                              "on_fail": body.on_fail,
                                              "pipeline": body.pipeline, "cast": body.cast, "aspect": body.aspect,
                                              "lesson_kind": body.lesson_kind})
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        chat = ports.creative().series_plan_engine(settings, runner.cfg)["engine"] == "chat"      # no model: the agent in the chat plans
        try:
            data = ports.creative().series_create(body.theme, settings, body.outline)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        task = None
        if body.start and not chat:
            try:
                task = need_tasks().submit("series_plan", {"series": data["id"]})
            except TaskError as exc:
                raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"series": series_card(data), "task": task, "chat": chat}

    def plan_chat(sid: str, data: dict) -> dict | None:
        """Engine Agent chat: what to paste into the agent chat to plan this series (None = a model plans / no new plan)."""
        from libs.contracts import series as series_c
        if ports.creative().series_plan_engine(data["settings"], runner.cfg)["engine"] != "chat" or ports.creative().series_replan_blocker(data):
            return None
        return {"agent_prompt": ports.creative().series_plan_agent_prompt(sid), "answer_file": f"projects/{series_c.DIR}/{sid}/{series_c.AGENT_ANSWER}"}

    def agent_chat(sid: str, data: dict) -> dict | None:
        """Engine Agent chat, plan approved: one prompt that makes the agent do every episode's creative steps."""
        if not is_chat(data) or data["state"] not in ("approved", "running", "paused"):
            return None
        mine = {e["job"] for e in data["episodes"] if e.get("job")}
        return {"prompt": ports.orchestrator().agent_work_series_prompt(sid), "waiting": ports.orchestrator().agent_work_waiting(store, mine)}

    def runner_busy(data: dict) -> dict | None:
        """Approved but no episode made yet: the runner does one thing at a time — which job holds it (“chờ chạy”)."""
        if data["state"] != "approved" or any(e.get("job") for e in data["episodes"]) or is_chat(data):
            return None                                        # Agent chat: made by the agent lane, never behind the runner
        mine = {e.get("job") for e in data["episodes"]}
        r = next((j for j in store.in_state("running") if j["job_id"] not in mine), None)
        return {"job": r["job_id"], "stage": r.get("stage")} if r else None

    def is_chat(data: dict) -> bool:
        return ports.creative().series_plan_engine(data["settings"], runner.cfg)["engine"] == "chat"

    CHAT_NEXT = " — engine Agent chat: dán prompt ở khung “Lập kế hoạch bằng Agent chat” vào agent chat để lập kế hoạch."

    @r.get("/series/{sid}/plan/prompt", dependencies=g)
    def get_series_plan_prompt(sid: str) -> dict:
        """The full planning task (the same text a model gets) — for an agent chat without this repo (paste the answer back)."""
        series_or_404(sid)
        try:
            return {"prompt": ports.creative().series_plan_chat_prompt(sid)}
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc

    @r.post("/series/{sid}/plan/answer", dependencies=g)
    def post_series_plan_answer(sid: str, body: PlanAnswer) -> dict:
        """The agent chat's answer (<<<FILE series_plan.json>>>), pasted on the UI → QA → plan (review / approved)."""
        from libs.contracts import series as series_c
        series_or_404(sid)
        if series_tasks(sid):
            raise HTTPException(status_code=409, detail="Đang lập kế hoạch bằng model — chờ xong")
        try:
            out = ports.creative().series_plan_submit(sid, body.text, by="agent chat (dán trên UI)", budget_s=LINK_BUDGET_S)   # a person waits
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        data = series_c.load(sid)
        return {**out, "series": data, "card": series_card(data)}

    @r.get("/series/{sid}", dependencies=g)
    def get_series(sid: str) -> dict:
        from libs.contracts import series as series_c
        from libs.contracts import series as story          # story.is_story / bible: read side (ADR-0018)
        data = series_or_404(sid)
        jobs = {}
        for e in data["episodes"]:                                   # S2: the job of each episode (state, step, progress)
            if e.get("job") and (data_dir() / e["job"]).is_dir():
                c = job_card(e["job"], store.get(e["job"]), store)
                jobs[e["job"]] = {k: c.get(k) for k in ("view", "state", "stage", "done", "total", "thumbnail", "files_v",
                                                        "duration_s", "progress", "timing", "usage")}
        plan_usage = ports.creative().usage_summary(f"{series_c.DIR}/{sid}")
        est = series_estimate(store, runner)
        totals = series_totals(data, jobs, plan_usage, est)
        limit = data["settings"].get("max_tokens")
        return {"series": data, "card": series_card(data), "research": ports.creative().series_pool(sid),
                "story": story.bible(sid) if story.is_story(data) else None, "advice_rev": ports.creative().series_advice_rev(data), "tasks": series_tasks(sid), "jobs": jobs,
                "usage": plan_usage, "estimate": est, "totals": totals, "link_warnings": ports.creative().series_link_warnings(sid),
                "music_label": ports.creative().series_music_label(data["settings"], (runner.cfg.get("music") or {}).get("default_source", "ai")),
                "channel": series_channel(data),
                "plan_chat": plan_chat(sid, data), "agent_chat": agent_chat(sid, data), "runner_busy": runner_busy(data),
                "budget": {"max_tokens": limit, "used": totals["tokens"], "left": (limit - totals["tokens"]) if limit else None}}

    # ---- series tự đăng (PB8, services/publish/series_publish.py; the posting itself: services/orchestrator/series_publish.py + task)
    def _series_publish_view(sid: str) -> dict:
        return {**ports.publish().series_publish_view(sid), "accounts": ports.publish().connect_overview()}

    @r.get("/series/{sid}/publish", dependencies=g)
    def get_series_publish(sid: str) -> dict:
        series_or_404(sid)
        return _series_publish_view(sid)

    @r.put("/series/{sid}/publish", dependencies=g)
    def put_series_publish(sid: str, body: SeriesPublishBody) -> dict:
        from libs.contracts import publishing
        series_or_404(sid)
        try:
            if body.auto:
                if not body.confirmed:
                    raise HTTPException(status_code=400, detail="Đọc và xác nhận checklist trước khi bật tự đăng")
                ports.publish().series_publish_enable(sid, body.model_dump(), by="human")
            else:
                ports.publish().series_publish_disable(sid)
        except publishing.SeriesPublishError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return _series_publish_view(sid)

    @r.post("/series/{sid}/publish/{action}", dependencies=g)
    def post_series_publish(sid: str, action: str, body: SeriesPublishAct) -> dict:
        from libs.contracts import publishing
        series_or_404(sid)
        if action not in ("pause", "resume", "retry", "skip", "cancel"):
            raise HTTPException(status_code=404, detail=f"Không có hành động {action}")
        try:
            result = ports.publish().series_publish_act(sid, action, body.n)
        except publishing.SeriesPublishError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {**_series_publish_view(sid), "result": result}

    @r.get("/series/{sid}/captions", dependencies=g)
    def get_series_captions(sid: str) -> dict:
        series_or_404(sid)
        return series_captions(sid)

    @r.put("/series/{sid}/plan", dependencies=g)
    def put_series_plan(sid: str, body: SeriesPlanEdit) -> dict:
        series_or_404(sid)
        if series_tasks(sid):
            raise HTTPException(status_code=409, detail="Đang lập kế hoạch — chờ xong rồi sửa")
        try:
            data = ports.creative().series_edit_plan(sid, body.title, body.hashtag, [e.model_dump() for e in body.episodes])
        except ValueError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"series": data, "card": series_card(data)}

    @r.post("/series/{sid}/action", dependencies=g)
    def post_series_action(sid: str, body: SeriesAction) -> dict:
        from libs.contracts import series as series_c
        data = series_or_404(sid)
        try:
            if body.action == "approve_plan":
                data = ports.creative().series_approve(sid)
                return {"series": data, "card": series_card(data),
                        "reply": "✔ Đã duyệt kế hoạch — runner tạo và chạy tập 1 trong vài giây, xong tập nào làm tập sau."}
            if body.action == "set_retry":
                st0 = data["settings"]
                data = ports.orchestrator().series_run_set_retry(sid, body.auto_retry if body.auto_retry is not None else st0.get("auto_retry", 2),
                                            body.on_fail or st0.get("on_fail", "pause"))
                st1 = data["settings"]
                return {"series": data, "card": series_card(data),
                        "reply": f"Tập lỗi tự chạy lại {st1['auto_retry']} lần; vẫn lỗi thì "
                                 + ("bỏ qua tập, chạy tiếp" if st1["on_fail"] == "skip" else "tạm dừng series")}
            if body.action == "set_outline":                 # nhân vật & phác thảo: the next planning follows it
                data = ports.creative().series_set_outline(sid, body.outline)
                task = None
                if body.replan:
                    if series_tasks(sid):
                        raise HTTPException(status_code=409, detail="Đã lưu phác thảo — đang lập kế hoạch rồi, chờ xong rồi lập lại")
                    blocker = ports.creative().series_replan_blocker(data)
                    if blocker:
                        raise HTTPException(status_code=409, detail="Đã lưu phác thảo. " + blocker)
                    task = None if is_chat(data) else need_tasks().submit("series_plan", {"series": sid})
                return {"series": data, "card": series_card(data), "task": task,
                        "reply": "Đã lưu nhân vật & phác thảo" + (" — đang lập lại kế hoạch theo phác thảo…" if task
                                                                   else CHAT_NEXT if body.replan else " — dùng ở lần lập kế hoạch tới.")}
            if body.action == "fix_advice":                  # the person agrees to the recommended fix(es) of the warnings
                if series_tasks(sid):
                    raise HTTPException(status_code=409, detail="Đang lập kế hoạch — chờ xong rồi sửa")
                blocker = ports.creative().series_replan_blocker(data)
                if blocker:
                    raise HTTPException(status_code=409, detail=blocker.replace("không lập lại kế hoạch", "không tự sửa kế hoạch"))
                if body.advice_rev and body.advice_rev != ports.creative().series_advice_rev(data):
                    raise HTTPException(status_code=409, detail="Các đề xuất đã đổi từ lúc bạn mở trang — tải lại trang Series rồi chọn lại")
                if is_chat(data):
                    raise HTTPException(status_code=409, detail="Engine Agent chat không tự sửa theo đề xuất: nhờ agent chat sửa "
                                                                "(dán prompt ở khung “Lập kế hoạch bằng Agent chat” kèm các đề xuất), hoặc sửa tay từng tập")
                ids = list(dict.fromkeys(body.advice or []))
                n = len(ids) or len(data.get("plan_advice") or [])
                task = need_tasks().submit("series_plan", {"series": sid, "fix": ids})
                return {"series": series_c.load(sid), "card": series_card(data), "task": task,
                        "reply": f"Đang sửa kế hoạch theo {n} đề xuất — xong sẽ chờ bạn duyệt lại."}
            if body.action == "set_engine":                  # provider down (503) / model weak: change it, plan again
                try:
                    plan = ports.creative().engine_check_plan({"engine": body.engine, "model": body.model, "claude_model": body.claude_model,
                                              engines.FALLBACK_FIELD: body.fallback_models})
                except ValueError as exc:
                    raise HTTPException(status_code=400, detail=str(exc)) from exc
                eng = ports.creative().series_plan_engine(plan, runner.cfg)
                data, jobs = ports.orchestrator().series_run_set_engine(runner, sid, plan)
                task = None
                if body.replan and eng["engine"] != "chat":
                    if series_tasks(sid):
                        raise HTTPException(status_code=409, detail="Đã đổi engine — đang lập kế hoạch rồi, chờ xong")
                    task = need_tasks().submit("series_plan", {"series": sid, "feedback": body.feedback or ""})
                label = {"claude": "Claude", "local": "Local-AI", "chat": "Agent chat"}.get(eng["engine"], eng["engine"])
                return {"series": data, "card": series_card(data), "task": task,
                        "reply": f"🧠 Engine của series: {label}" + (f" · {eng['model'].split(':')[-1]}" if eng["model"] else "")
                                 + (f" · dự phòng: {', '.join(m.split(':')[-1] for m in eng['fallbacks'])}" if eng.get("fallbacks") else "")
                                 + (f" (job {', '.join('#' + j for j in jobs)} cũng đổi — bấm Chạy tiếp ở job đó)" if jobs else "")
                                 + (" — đang lập lại kế hoạch…" if task else CHAT_NEXT if body.replan and not ports.creative().series_replan_blocker(data) else "")}
            if body.action == "set_channel":                 # tập chưa làm theo kênh mới; tập đã có job giữ kênh cũ
                cid = channel_id(body.channel)
                data, pinned = ports.orchestrator().series_run_set_channel(sid, cid)
                from libs.contracts import channels
                name = (channels.load(cid) or {}).get("name", cid) if cid else "kênh mặc định"
                return {"series": data, "card": series_card(data),
                        "reply": f"📺 Kênh của series: {name} — các tập chưa có kênh riêng dùng kênh này"
                                 + (f"; {len(pinned)} tập đã có ({', '.join('#' + j for j in pinned)}) giữ kênh cũ" if pinned else "")}
            if body.action == "set_music":
                if body.music_track:
                    if body.music:
                        raise HTTPException(status_code=400, detail="Chọn một: AI, thư viện (tự chọn) hoặc một bài cụ thể")
                    music_file(body.music_track)                     # 400/404 for a name that is not in the library
                data = ports.orchestrator().series_run_set_music(sid, body.music_track or body.music or None)
                label = ports.creative().series_music_label(data["settings"], (runner.cfg.get("music") or {}).get("default_source", "ai"))
                return {"series": data, "card": series_card(data),
                        "reply": f"🎵 Nhạc các tập chưa làm: {label}" + (" (tập đang làm giữ nhạc đã chọn)"
                                                                       if any(e.get("status") in ("created", "running") for e in data["episodes"]) else "")}
            if body.action == "set_budget":
                data = ports.orchestrator().series_run_set_budget(sid, body.max_tokens)
                return {"series": data, "card": series_card(data),
                        "reply": f"Giới hạn token: {body.max_tokens:,}" if body.max_tokens else "Đã bỏ giới hạn token"}
            if body.action in ("pause", "resume", "skip"):
                data = ports.orchestrator().series_run_act(sid, body.action, runner)      # skip cancels the episode job still running
                return {"series": data, "card": series_card(data),
                        "reply": {"pause": "⏸ Đã tạm dừng — tập đang làm vẫn chạy xong, tập sau chưa tạo.",
                                  "resume": "▶ Chạy tiếp series.", "skip": "⏭ Đã bỏ qua tập đó — chạy tập sau."}[body.action]}
            if body.action == "cancel":
                data = ports.creative().series_set_state(sid, "cancelled")
                return {"series": data, "card": series_card(data), "reply": f"Đã huỷ series {sid}."}
            if body.action == "set_mode":                    # facts ⇄ story: old plan → versions/, then plan again
                if series_tasks(sid):
                    raise HTTPException(status_code=409, detail="Đang lập kế hoạch — chờ xong rồi đổi loại series")
                if not body.mode:
                    raise HTTPException(status_code=400, detail="Thiếu “mode”: facts | story")
                chat = is_chat(data)
                data = ports.creative().series_set_mode(sid, body.mode)
                if chat and body.feedback:
                    data = ports.creative().series_set_state(sid, data["state"], feedback=body.feedback.strip() or None)
                task = tasks.submit("series_plan", {"series": sid, "feedback": body.feedback or ""}) if tasks and not chat else None
                return {"series": data, "card": series_card(data), "task": task,
                        "reply": f"Đã đổi sang series {series_c.MODE_LABEL[body.mode]} (kế hoạch cũ cất ở versions/) — "
                                 + ("đang lập kế hoạch mới…" if task else CHAT_NEXT.lstrip(" —") if chat else "bấm Lập kế hoạch.")}
            if series_tasks(sid):                                                    # replan
                raise HTTPException(status_code=409, detail="Đang lập kế hoạch rồi")
            if is_chat(data):
                blocker = ports.creative().series_replan_blocker(data)
                if blocker:
                    raise HTTPException(status_code=409, detail=blocker)
                data = ports.creative().series_set_state(sid, data["state"], feedback=(body.feedback or "").strip() or None)
                return {"series": data, "card": series_card(data), "task": None, "reply": "Đã lưu góp ý" + CHAT_NEXT}
            task = need_tasks().submit("series_plan", {"series": sid, "feedback": body.feedback or ""})
            return {"series": series_c.load(sid), "card": series_card(data), "task": task, "reply": "Đang lập lại kế hoạch…"}
        except (ValueError, TaskError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
