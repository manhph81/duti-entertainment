"""Jobs: list / detail / files, create, act, settings, delete; steps (edit / versions / restore) and releases.

Endpoints moved word for word from services/bff/api.py router() (PLAN G3.3); api.router() registers them in this order."""

from __future__ import annotations

import re

from fastapi import APIRouter, HTTPException
from fastapi.responses import FileResponse

from libs.common import ports
from libs.contracts.commands import Command
from libs.contracts.tasks import VOICE_RE
from libs.platform.platform import data_dir
from services.bff import api
from services.bff.api import _load, act, AutoMode, channel_id, CHANNEL_RE, delete_job, FILE_HEADERS, job_card, job_detail, JOB_RE, JobAction, JobChannel, JobCharacter, list_jobs, MEDIA_TYPES, music_file, NewJob, safe_file, StepEdit, TABS
from services.bff.routes import Ctx
from libs.platform import artifacts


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

    @r.post("/jobs", dependencies=g)
    def post_job(body: NewJob) -> dict:
        voice = " ".join((body.voice or "").split())
        if voice and not VOICE_RE.match(voice):
            raise HTTPException(status_code=400, detail="Tên giọng không hợp lệ")
        if body.music_track:
            if body.music == "ai":
                raise HTTPException(status_code=400, detail="Chọn AI tạo nhạc hoặc một bài trong thư viện, không phải cả hai")
            music_file(body.music_track)                           # 400/404 before a job exists
        channel_id(body.channel)
        try:
            job_engine = ports.creative().engine_check_plan({"engine": body.engine, "model": body.model, "claude_model": body.claude_model})
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        args = {"topic": body.topic.strip()}
        if body.audience and body.audience.strip():
            args["audience"] = body.audience.strip()
        if body.duration:
            args["duration"] = body.duration
        reply = runner.handle(Command("video", args=args), owner or "ui")
        m = re.search(r"#(\d{4})", reply)
        if not m:
            raise HTTPException(status_code=409, detail=reply)
        jid = m.group(1)
        notes = []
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
        return {"job": jid, "reply": reply, "notes": notes}

    @r.put("/jobs/{job_id}/auto", dependencies=g)
    def put_job_auto(job_id: str, body: AutoMode) -> dict:
        """Chế độ tự duyệt của job: bật khi đang chờ duyệt → chạy tiếp ngay (services/orchestrator/runner.py set_auto)."""
        if not JOB_RE.match(job_id) or not (data_dir() / job_id).is_dir():
            raise HTTPException(status_code=404, detail=f"Không thấy job {job_id}")
        reply = runner.set_auto(job_id, body.on)
        return {"job": job_id, "auto_approve": body.on, "reply": reply}

    @r.post("/jobs/{job_id}/action", dependencies=g)
    def post_action(job_id: str, body: JobAction) -> dict:
        if not JOB_RE.match(job_id) or not (data_dir() / job_id).is_dir():
            raise HTTPException(status_code=404, detail=f"Không thấy job {job_id}")
        reply = act(store, runner, owner or "ui", job_id, body)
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
