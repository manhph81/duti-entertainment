"""Jobs: list / detail / files, create, act, settings, delete; steps (edit / versions / restore) and releases.

Endpoints moved word for word from services/bff/api.py router() (PLAN G3.3); api.router() registers them in this order."""

from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse

from libs.common import ports
from libs.contracts.commands import Command
from libs.contracts.tasks import KOKORO_VOICE_RE, VOICE_RE
from libs.platform.platform import data_dir
from services.bff import agent_policy, api
from services.bff.api import _load, act, AutoMode, channel_id, CHANNEL_RE, delete_job, FILE_HEADERS, job_card, job_detail, JOB_RE, JobAction, JobChannel, JobCharacter, list_jobs, MEDIA_TYPES, music_file, NewJob, safe_file, StepEdit, TABS
from services.bff.routes import Ctx
from libs.platform import artifacts
from libs.contracts import publish_auto, releases
from libs.contracts import series as series_c


def _check_publish_auto(pa) -> None:
    """Tự đăng (ADR-0036): known platforms, the privacy values the platforms have, a time the Đăng bài dialog accepts."""
    from libs.contracts.drafts import DraftError
    from libs.contracts.publishing import TIKTOK_PRIVACY, YOUTUBE_PRIVACY
    bad = set(pa.platforms) - set(publish_auto.PLATFORMS)
    if bad:
        raise HTTPException(status_code=400, detail=f"Nền tảng không hợp lệ: {', '.join(sorted(bad))}")
    allowed = {"youtube": YOUTUBE_PRIVACY, "tiktok": TIKTOK_PRIVACY}
    for plat, val in pa.privacy.items():
        if plat not in allowed or (val and val not in allowed[plat]):
            raise HTTPException(status_code=400, detail=f"Quyền xem {plat} không hợp lệ: {val!r}")
    if pa.at:
        try:
            ports.publish().parse_at(pa.at)
        except (DraftError, ValueError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc


def register(r: APIRouter, c: Ctx) -> None:
    g, job_or_404, not_busy, owner, runner, runner_waits, store, tasks = c.g, c.job_or_404, c.not_busy, c.owner, c.runner, c.runner_waits, c.store, c.tasks

    @r.get("/jobs", dependencies=g)
    def get_jobs(view: str = "", q: str = "", page: int = 1, size: int = 50, series: str = "", channel: str = "") -> dict:
        if view and view not in (*TABS, "all"):
            raise HTTPException(status_code=400, detail=f"view phải là một trong: all, {', '.join(TABS)}")
        if series and not re.fullmatch(r"S[0-9]{2,3}", series):
            raise HTTPException(status_code=400, detail="series dạng S01")
        if channel and not re.fullmatch(CHANNEL_RE, channel):
            raise HTTPException(status_code=400, detail="Mã kênh không hợp lệ")
        return list_jobs(store, view, q, page, size, series, channel)

    @r.get("/jobs/{job_id}", dependencies=g)
    def get_job(job_id: str) -> dict:
        if not JOB_RE.match(job_id) or not (data_dir() / job_id).is_dir():
            raise HTTPException(status_code=404, detail=f"Không thấy job {job_id}")
        d = job_detail(store, job_id, plan=lambda st: runner.engine_for(job_id, st))
        # background tasks of this job (assets / render…): the drawer keeps reloading until they end, even for a done job
        d["tasks"] = [{"id": t["id"], "kind": t["kind"], "title": t["title"], "state": t["state"]}
                      for t in (tasks.active() if tasks else []) if t.get("job_id") == job_id]
        d["queue"] = runner.queue_info(job_id) if hasattr(runner, "queue_info") else None   # queued: next step + what it waits for
        return d

    @r.get("/jobs/{job_id}/file/{path:path}", dependencies=g)
    def get_job_file(job_id: str, path: str):
        if not JOB_RE.match(job_id):
            raise HTTPException(status_code=404)
        f = safe_file(data_dir() / job_id, path)
        # no-cache: the browser asks again each time (304 when unchanged) — pictures / voices / video are redone in place
        return FileResponse(f, media_type=MEDIA_TYPES.get(f.suffix.lower()), headers={"Cache-Control": "no-cache", **FILE_HEADERS})

    @r.get("/jobs/{job_id}/trace", dependencies=g)
    def get_job_trace(job_id: str, days: int | None = None) -> dict:
        """Time / model calls / tokens / cost per stage from the job's trace (ADR-0031) — read by the MCP server (ADR-0051)."""
        return ports.orchestrator().trace_summary(job_or_404(job_id), max(1, min(days, 90)) if days else None)

    @r.post("/jobs", dependencies=g)
    def post_job(body: NewJob, request: Request) -> dict:
        agent_policy.check_new_job(request, body)                 # an agent: no auto-approve / auto-publish (ADR-0051)
        voice = " ".join((body.voice or "").split())
        if voice and not VOICE_RE.match(voice):
            raise HTTPException(status_code=400, detail="Tên giọng không hợp lệ")
        if body.music_track:
            if body.music == "ai":
                raise HTTPException(status_code=400, detail="Chọn AI tạo nhạc hoặc một bài trong thư viện, không phải cả hai")
            music_file(body.music_track)                           # 400/404 before a job exists
        channel_id(body.channel)
        if body.publish_auto:                                      # 400 before a job exists (ADR-0036)
            _check_publish_auto(body.publish_auto)
        try:
            job_engine = ports.creative().engine_check_plan({"engine": body.engine, "model": body.model, "claude_model": body.claude_model})
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        args = {"topic": body.topic.strip()}
        if body.audience and body.audience.strip():
            args["audience"] = body.audience.strip()
        if body.duration:
            args["duration"] = body.duration
        cartoon = body.pipeline == "animation"
        story = body.mode == "story"                              # truyện ngắn hư cấu (ADR-0043)
        if cartoon and story:
            raise HTTPException(status_code=400, detail="Hoạt hình 2D không chọn loại Truyện — chọn một loại video")
        if (body.duration or 0) > api.SHORT_MAX_S and not story:      # ADR-0050: only a single story runs long
            raise HTTPException(status_code=400, detail=f"Chỉ 📖 Truyện ngắn được dài hơn {api.SHORT_MAX_S} giây")
        english = body.language == "en"                           # video tiếng Anh (ADR-0049): đợt 1 chỉ truyện lẻ
        if english and (cartoon or not story):
            raise HTTPException(status_code=400, detail="Video tiếng Anh hiện chỉ làm được 📖 Truyện ngắn hư cấu (video lẻ)")
        if english and voice and not KOKORO_VOICE_RE.match(voice):
            raise HTTPException(status_code=400, detail="Video tiếng Anh đọc bằng giọng Kokoro (vd af_heart, am_michael, bf_emma)")
        if story:
            args["mode"] = "story"                                    # the brief is born a story (duration > 180 s valid)
        if english:
            args["language"] = "en"
        try:
            outline = series_c.clean_outline(body.outline)      # sườn kịch bản & nhân vật (ADR-0048); 400 before a job exists
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if cartoon and outline:
            raise HTTPException(status_code=400, detail="Hoạt hình 2D chưa nhận sườn kịch bản — bỏ trống ô sườn hoặc chọn loại khác")
        if cartoon:
            try:
                cast = ports.creative().series_cast_check(list(body.cast or []))      # 2–4 approved puppets with a voice
            except ValueError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        with runner.exclusive():                                   # a cartoon / a story is one before any step can start
            reply = runner.handle(Command("video", args=args), owner or "ui")
            m = re.search(r"#(\d{4})", reply)
            if not m:
                raise HTTPException(status_code=409, detail=reply)
            jid = m.group(1)
            if cartoon or story:
                st = artifacts.store()
                try:
                    brief = st.read_json(jid, "brief.json", default=None) or {}
                except ValueError:                                   # _load(): unreadable = none
                    brief = {}
                extra = {"pipeline": "animation", "cast": cast, "aspect": body.aspect or "9:16"} if cartoon else {"mode": "story"}
                if english:                                          # before the first step reads it (ADR-0049)
                    extra["language"] = "en"
                st.write_json(jid, "brief.json", {**brief, **extra}, schema="brief")
            if outline:                                            # before the first step reads it
                artifacts.store().write_text(jid, series_c.JOB_OUTLINE, outline + "\n")
        notes = [f"🎭 hoạt hình · {', '.join(cast)} · {body.aspect or '9:16'}"] if cartoon else []
        if story:
            notes.append("📖 truyện ngắn hư cấu")
        if english:
            notes.append("🇬🇧 video tiếng Anh (lời đọc, phụ đề, caption)")
        if outline:
            notes.append(f"📝 sườn kịch bản ({len(outline)} ký tự)")
        if body.channel:
            st = artifacts.store()
            try:
                brief = st.read_json(jid, "brief.json", default=None) or {}
            except ValueError:                                   # _load(): unreadable = none
                brief = {}
            brief["channel"] = body.channel
            if not (body.audience and body.audience.strip()):         # none typed: the audience of the picked channel
                from libs.contracts import channels
                brief["audience"] = channels.audience_of(body.channel) or brief.get("audience")
            st.write_json(jid, "brief.json", brief, schema="brief")
            notes.append(f"📺 kênh {body.channel}")
        if body.character:
            try:
                ports.media().character_attach(jid, api.PROJECT_ROOT / "library" / "characters" / body.character)
                notes.append(f"👤 nhân vật {body.character}")
            except (OSError, ValueError) as exc:
                notes.append(f"⚠ không gắn được nhân vật: {exc}")
        if body.music == "ai":
            notes.append(runner.handle(Command("music", job=jid, args={"pick": "ai"}), owner or "ui").splitlines()[0])
        elif body.music_track:
            try:
                notes.append(runner.preselect_music(jid, body.music_track))
            except ValueError as exc:
                notes.append(f"⚠ {exc} — sẽ hỏi nhạc khi tới bước nhạc")
        if voice:
            ports.media().voice_choose(jid, voice, by="UI (Tạo video)")
            notes.append(f"🎙 giọng {voice}")
        if body.auto_approve:
            ports.orchestrator().auto_approve_set_mode(jid, True, "UI (Tạo video)")
            notes.append("🤖 tự duyệt: tự chọn góc đề xuất, tự duyệt kịch bản / cảnh / ảnh / video khi QA đạt")
        if job_engine:
            ports.creative().engine_save_job_plan(jid, job_engine)
            notes.append(f"🧠 {job_engine.get('engine') or 'mặc định'}" + (f" · {job_engine.get('model') or job_engine.get('claude_model')}"
                                                                         if job_engine.get("model") or job_engine.get("claude_model") else ""))
        if body.publish_auto:
            pa = publish_auto.enable(jid, body.publish_auto.platforms, body.publish_auto.privacy, body.publish_auto.at)
            notes.append(f"📤 tự đăng: {', '.join(pa['platforms'])} — sau khi bạn bấm “Duyệt & đăng” bản cuối")
        if agent_policy.is_agent(request):
            store.log(jid, "agent", "create")
        return {"job": jid, "reply": reply, "notes": notes}

    # ---- tự đăng chọn lúc tạo (ADR-0036): only from the app (this guard), never from LINE / an agent
    def _job_dir_or_404(job_id: str) -> str:
        if not JOB_RE.match(job_id) or not artifacts.store().exists(job_id, "brief.json"):
            raise HTTPException(status_code=404, detail=f"Không thấy job {job_id}")
        return job_id

    def _auto_view(job_id: str) -> dict:
        data = publish_auto.load(job_id)
        if not data:
            return {"job": job_id, "enabled": False, "state": None}
        return {"job": job_id, **{k: data.get(k) for k in ("enabled", "platforms", "privacy", "at", "state", "approved_by", "note")},
                "done": releases.all_done(job_id), "final_by_human": publish_auto.final_by_human(job_id, data)}

    @r.get("/jobs/{job_id}/publish-auto", dependencies=g)
    def get_publish_auto(job_id: str) -> dict:
        return _auto_view(_job_dir_or_404(job_id))

    @r.put("/jobs/{job_id}/publish-auto", dependencies=g)
    def put_publish_auto(job_id: str, body: api.PublishAuto) -> dict:
        _job_dir_or_404(job_id)
        _check_publish_auto(body)
        if (publish_auto.load(job_id) or {}).get("state") == "started":
            raise HTTPException(status_code=409, detail="Đã giao đăng rồi — đổi trong Đăng bài")
        publish_auto.enable(job_id, body.platforms, body.privacy, body.at)
        return _auto_view(job_id)

    @r.delete("/jobs/{job_id}/publish-auto", dependencies=g)
    def delete_publish_auto(job_id: str) -> dict:
        publish_auto.disable(_job_dir_or_404(job_id))
        return _auto_view(job_id)

    @r.post("/jobs/{job_id}/publish-auto/approve", dependencies=g)
    def post_publish_auto_approve(job_id: str) -> dict:
        """"Duyệt & đăng": the person watched the finished video — the gateway posts it on its next tick (≤ 30 s)."""
        _job_dir_or_404(job_id)
        if not releases.all_done(job_id):
            raise HTTPException(status_code=409, detail=f"Job chưa xong (còn: {', '.join(releases.left(job_id))})")
        try:
            publish_auto.approve(job_id)
        except publish_auto.AutoPublishError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return _auto_view(job_id)

    @r.put("/jobs/{job_id}/auto", dependencies=g)
    def put_job_auto(job_id: str, body: AutoMode) -> dict:
        """Chế độ tự duyệt của job: bật khi đang chờ duyệt → chạy tiếp ngay (services/orchestrator/runner.py set_auto)."""
        if not JOB_RE.match(job_id) or not (data_dir() / job_id).is_dir():
            raise HTTPException(status_code=404, detail=f"Không thấy job {job_id}")
        reply = runner.set_auto(job_id, body.on)
        return {"job": job_id, "auto_approve": body.on, "reply": reply}

    @r.post("/jobs/{job_id}/action", dependencies=g)
    def post_action(job_id: str, body: JobAction, request: Request) -> dict:
        agent_policy.check_action(request, body.action)          # an agent never approves / picks (ADR-0051)
        if not JOB_RE.match(job_id) or not (data_dir() / job_id).is_dir():
            raise HTTPException(status_code=404, detail=f"Không thấy job {job_id}")
        reply = act(store, runner, owner or "ui", job_id, body)
        if agent_policy.is_agent(request):
            store.log(job_id, "agent", body.action)
        return {"reply": reply, "card": job_card(job_id, store.get(job_id), store)}

    @r.put("/jobs/{job_id}/character", dependencies=g)
    def put_character(job_id: str, body: JobCharacter) -> dict:
        if not JOB_RE.match(job_id) or not (data_dir() / job_id).is_dir():
            raise HTTPException(status_code=404, detail=f"Không thấy job {job_id}")
        row = store.get(job_id)
        if row and row["state"] == "running":
            raise HTTPException(status_code=409, detail=f"Job #{job_id} đang chạy — đổi nhân vật sau")
        f = data_dir() / job_id / "character.json"
        if not body.preset:
            f.unlink(missing_ok=True)
            return {"character": None}
        try:
            ch = ports.media().character_attach(job_id, api.PROJECT_ROOT / "library" / "characters" / body.preset)
        except (OSError, ValueError) as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        return {"character": ch}

    @r.put("/jobs/{job_id}/channel", dependencies=g)
    def put_job_channel(job_id: str, body: JobChannel) -> dict:
        """Kênh của job (docs/CHANNEL-PLAN.md P1). Brief chưa xong: chỉ ghi brief.channel. Brief đã xong: cần redo=true —
        lưu Brief như sửa tay (services/orchestrator/steps.py) → Research … Caption về "chưa làm", job chờ "Chạy tiếp"."""
        from libs.contracts import versions as versions_c
        from libs.contracts import channels
        from libs.contracts import checkpoints as checkpoint
        from libs.platform.env import save_json
        from libs.contracts.schemas import validate
        job_or_404(job_id)
        cid = channel_id(body.channel)
        bf = data_dir() / job_id / "brief.json"
        brief = _load(bf)
        if not brief:
            raise HTTPException(status_code=409, detail=f"Job #{job_id} chưa có brief.json")
        new = {**brief, "channel": cid} if cid else {k: v for k, v in brief.items() if k != "channel"}
        label = (channels.load(cid) or {}).get("name", cid) if cid else "kênh mặc định"
        with runner.exclusive():                                   # no runner step starts in between
            row = store.get(job_id)
            if row and row["state"] in ("running", "waiting_agent"):
                raise HTTPException(status_code=409, detail=f"Runner đang chạy job #{job_id} — đổi kênh sau khi bước này xong")
            if tasks and any(t["job_id"] == job_id for t in tasks.active()):
                raise HTTPException(status_code=409, detail=f"Job #{job_id} đang có tác vụ chạy — đợi xong hoặc huỷ trước")
            if new == brief:
                return {"job": job_id, "channel": cid, "redo": False, "reply": f"📺 Job #{job_id} đã thuộc {label}"}
            if (checkpoint.read(job_id, "intake") or {}).get("status") != "completed":
                validate("brief", new)
                save_json(bf, new)
                return {"job": job_id, "channel": cid, "redo": False, "reply": f"📺 Job #{job_id}: kênh {label}"}
            if not body.redo:
                raise HTTPException(status_code=409, detail="Job đã qua bước Brief — đổi kênh thì Research → Caption làm lại "
                                                            "theo kênh mới. Xác nhận để đổi.")
            if row and row["state"] == "queued":
                raise HTTPException(status_code=409, detail=f"Job #{job_id} sắp chạy — tạm dừng rồi đổi kênh")
            try:
                ports.orchestrator().steps_save(job_id, "intake", new, by="UI (đổi kênh)")
            except versions_c.StepError as exc:
                raise HTTPException(status_code=400, detail=str(exc)) from exc
        runner_waits(job_id)
        return {"job": job_id, "channel": cid, "redo": True,
                "reply": f"📺 Job #{job_id}: kênh {label} — Research → Caption làm lại, bấm Chạy tiếp"}

    @r.delete("/jobs/{job_id}", dependencies=g)
    def del_job(job_id: str) -> dict:
        if not JOB_RE.match(job_id) or not (data_dir() / job_id).is_dir():
            raise HTTPException(status_code=404, detail=f"Không thấy job {job_id}")
        with runner.exclusive():                             # no LINE command / runner housekeeping in between
            not_busy(job_id)                                 # runner queued/running/agent, or a UI task on it
            return {"trashed": delete_job(store, job_id)}

    def step_name(stage: str) -> str:
        from libs.contracts import checkpoints
        if stage not in checkpoints.ORDER:
            raise HTTPException(status_code=404, detail=f"Không có bước {stage}")
        return stage

    @r.get("/jobs/{job_id}/steps/{stage}/impact", dependencies=g)
    def get_step_impact(job_id: str, stage: str, change: str = "structure") -> dict:
        return ports.orchestrator().invalidate_impact(job_or_404(job_id), step_name(stage), "text" if change == "text" else "structure")

    @r.put("/jobs/{job_id}/steps/{stage}", dependencies=g)
    def put_step(job_id: str, stage: str, body: StepEdit) -> dict:
        from libs.contracts import versions as versions_c
        job_or_404(job_id)
        try:
            if body.dry_run:
                return ports.orchestrator().steps_preview(job_id, step_name(stage), body.data)
            not_busy(job_id)
            out = ports.orchestrator().steps_save(job_id, stage, body.data)
        except versions_c.StepError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        runner_waits(job_id)
        return out

    @r.get("/jobs/{job_id}/steps/{stage}/versions", dependencies=g)
    def get_step_versions(job_id: str, stage: str) -> list[dict]:
        from libs.contracts import versions
        return versions.list_versions(job_or_404(job_id), step_name(stage))

    @r.post("/jobs/{job_id}/steps/{stage}/versions/{vid}/restore", dependencies=g)
    def post_restore_version(job_id: str, stage: str, vid: str) -> dict:
        job_or_404(job_id)
        not_busy(job_id)
        try:
            out = ports.orchestrator().steps_restore(job_id, step_name(stage), vid)
        except (ValueError, OSError) as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        runner_waits(job_id)
        return out

    @r.post("/jobs/{job_id}/draft", dependencies=g)
    def post_open_draft(job_id: str) -> dict:
        job_or_404(job_id)
        not_busy(job_id)                                     # a snapshot in the middle of a render would be half-written
        data = ports.orchestrator().releases_open_draft(job_id, by="UI")
        if not data["current"]:
            raise HTTPException(status_code=409, detail="Job chưa xong lần nào — chưa có bản phát hành để mở nháp")
        return data

    @r.post("/jobs/{job_id}/publish", dependencies=g)
    def post_publish(job_id: str) -> dict:
        from libs.contracts import releases as releases_c
        job_or_404(job_id)
        not_busy(job_id)
        try:
            data = ports.orchestrator().releases_publish(job_id, by="UI")
        except releases_c.ReleaseError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if store.get(job_id):
            store.log(job_id, "release", f"phát hành v{data['current']}")
        return data

    @r.post("/jobs/{job_id}/discard", dependencies=g)
    def post_discard(job_id: str) -> dict:
        from libs.contracts import releases as releases_c
        job_or_404(job_id)
        not_busy(job_id)
        try:
            data = ports.orchestrator().releases_discard(job_id)
        except releases_c.ReleaseError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        runner_waits(job_id)
        return data
