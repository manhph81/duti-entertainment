"""Session cookie, status, GPU, public URL + LINE webhook, orphan processes, config, events.

Endpoints moved word for word from services/bff/api.py router() (PLAN G3.3); api.router() registers them in this order."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request, Response

from libs.common import ports
from libs.platform import capabilities
from libs.platform.platform import data_dir
from services.bff import api
from services.bff.api import allowed, COOKIE, free_vram, line_webhook, PublicUrlBody, require_capability, status
from services.bff.routes import Ctx


def register(r: APIRouter, c: Ctx) -> None:
    g, line_configured, runner, store, tasks, token = c.g, c.line_configured, c.runner, c.store, c.tasks, c.token
    service_status = c.service_status or (lambda: {})

    @r.get("/session")
    def session(request: Request, response: Response) -> dict:
        if not allowed(request):
            raise HTTPException(status_code=403, detail="UI/API chỉ dùng trên máy local, hoặc đăng nhập từ xa (/remote/login)")
        response.set_cookie(COOKIE, token, httponly=True, samesite="strict", path="/", secure=request.url.scheme == "https")
        return {"ok": True}

    @r.get("/capabilities", dependencies=g)
    def get_capabilities() -> dict:
        return {"profile": capabilities.profile(), "capabilities": capabilities.all_capabilities(),
                "tasks": capabilities.task_capabilities(), "warnings": capabilities.startup_warnings(runner.cfg)}

    @r.get("/workers", dependencies=g)
    def get_workers() -> dict:
        """The studio machines connected to hosting as media workers (ADR-0014, G8.7) — the app's pill."""
        from libs.platform import presence
        return {**presence.status(presence.MEDIA_QUEUE), "needed": not capabilities.enabled("media.gpu_models")}

    @r.get("/status", dependencies=g)
    def get_status() -> dict:
        return status(store, runner, line_configured(), tasks)

    @r.get("/services", dependencies=g)
    def get_services() -> dict:
        return {"services": service_status()}

    @r.post("/ollama/unload", dependencies=g)
    def post_free_vram() -> dict:
        require_capability("ai.local")
        return free_vram(store, runner, tasks)

    @r.get("/public-url", dependencies=g)
    def get_public_url() -> dict:
        return {**api.tunnel(fresh=True), "line_webhook": line_webhook(runner, fresh=True) if line_configured() else None}

    @r.put("/public-url", dependencies=g)
    def put_public_url(body: PublicUrlBody) -> dict:
        """VS Code → Ports gave a new address: keep it (no restart) and, by default, point the LINE webhook at it."""
        require_capability("ops.machine")
        try:
            url = ports.edge().public_url_save(body.url)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        store.log(None, "public_url", url or "(xoá)")
        out = {**api.tunnel(fresh=True), "line": None}
        if url and body.line and line_configured():
            out["line"] = runner.line.set_webhook(ports.edge().public_url_webhook_url(url))
        out["line_webhook"] = line_webhook(runner, fresh=True) if line_configured() else None
        return out

    @r.get("/orphans", dependencies=g)
    def get_orphans() -> dict:
        """assets.sh / render.sh / ACE-Step / mflux running OUTSIDE this gateway (left by a stopped one, or by hand)."""
        require_capability("ops.machine")
        ports.orchestrator().orphans_forget()
        return {"items": ports.orchestrator().orphans_scan()}

    @r.post("/orphans/{pid}/stop", dependencies=g)
    def post_orphan_stop(pid: int) -> dict:
        """Stop one tree found by GET /orphans (TERM, then KILL after a few seconds). Never an arbitrary pid."""
        require_capability("ops.machine")
        try:
            out, waits = runner.stop_orphan(pid)                 # job state: Runner (AGENTS.md 7), not here
        except ValueError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
        return {"stopped": out, "reply": f"⏹ Đã dừng {out['what']} (pid {pid}"
                + (f", job #{out['job']}" if out.get("job") else "") + ")"
                + (" — phải ép dừng (KILL)" if out["forced"] else "")
                + (f". Job #{out['job']} đang chờ: bấm Chạy tiếp ở trang video để làm lại bước đó." if waits else ".")}

    @r.get("/config", dependencies=g)
    def get_config() -> dict:
        # config/studio.yaml has no secrets (those live in .env, never returned); plus where things are on disk
        from libs.contracts.music_library import library_dir
        return {"config": runner.cfg, "paths": {"project": str(api.PROJECT_ROOT), "data": str(data_dir()),
                                                "music": str(library_dir()), "characters": str(api.PROJECT_ROOT / "library" / "characters")}}

    @r.get("/events", dependencies=g)
    def get_events(limit: int = 100, job: str = "") -> list[dict]:
        return store.events(max(1, min(limit, 500)), job or None)
