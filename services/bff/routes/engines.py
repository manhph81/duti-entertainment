"""Engine & model (docs/ENGINE-PLAN.md), creative config, Lab.

Endpoints moved word for word from services/bff/api.py router() (PLAN G3.3); api.router() registers them in this order."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from libs.common import ports
from libs.contracts import engines
from libs.platform.platform import data_dir
from services.bff import api
from services.bff.api import check_plan_capabilities, ClaudeApiSettings, EnginePlan, engines_catalog, JOB_RE, LabTry, require_capability, set_creative
from services.bff.routes import Ctx


def register(r: APIRouter, c: Ctx) -> None:
    g, runner = c.g, c.runner

    @r.get("/engines", dependencies=g)
    def get_engines(refresh: bool = False) -> dict:
        cat = engines_catalog(refresh)
        return {**cat, "default": {"engine": runner.creative_mode, "detected": ports.creative().engine_detected_engine(runner.cfg),
                                   "creative": ports.creative().engine_check_plan(runner.cfg.get("creative") or {}),
                                   "local_model": (runner.cfg.get("line") or {}).get("local_model") or ""},
                "stages": {st: runner.engine_for(None, st) for st in engines.CREATIVE}}

    @r.put("/config/creative", dependencies=g)
    def put_creative(body: EnginePlan) -> dict:
        try:
            clean = ports.creative().engine_check_plan(body.model_dump(exclude_none=True))
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        check_plan_capabilities(clean)
        full = {"engine": clean.get("engine", ""), "claude_model": clean.get("claude_model", ""), "model": clean.get("model", ""),
                "stages": clean.get("stages", {}),
                # model dự phòng: from the request when given, else the ones already in config (never dropped by a save)
                "fallback_models": clean.get("fallback_models") if body.fallback_models is not None
                else (runner.cfg.get("creative") or {}).get("fallback_models") or []}
        runner.cfg["creative"] = set_creative(api.CONFIG_FILE, full)
        return {"creative": ports.creative().engine_check_plan(runner.cfg["creative"]),
                "stages": {st: runner.engine_for(None, st) for st in engines.CREATIVE}}

    @r.get("/config/claude-api", dependencies=g)
    def get_claude_api() -> dict:
        """Claude API (ADR-0013, G8.6): on / off, budget caps, spent today / this month, key present (never the key)."""
        return ports.creative().claude_api_status()

    @r.put("/config/claude-api", dependencies=g)
    def put_claude_api(body: ClaudeApiSettings) -> dict:
        try:
            return ports.creative().claude_api_save_settings(body.enabled, body.daily_budget_usd, body.monthly_budget_usd, "app")
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc

    @r.put("/jobs/{job_id}/engine", dependencies=g)
    def put_job_engine(job_id: str, body: EnginePlan) -> dict:
        if not JOB_RE.match(job_id) or not (data_dir() / job_id).is_dir():
            raise HTTPException(status_code=404, detail=f"Không thấy job {job_id}")
        raw_plan = body.model_dump(exclude_none=True)
        try:
            ports.creative().engine_check_plan(raw_plan)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        check_plan_capabilities(raw_plan)
        try:
            plan = ports.creative().engine_save_job_plan(job_id, raw_plan)
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        return {"engine_plan": plan, "stages": {st: runner.engine_for(job_id, st) for st in engines.CREATIVE}}

    @r.post("/lab/try", dependencies=g)
    def post_lab_try(body: LabTry) -> dict:
        """Try one creative stage of a job with a local-ai model — nothing written to the job (services/creative/lab.py)."""
        from libs.contracts import engines
        require_capability("ai.local")
        try:
            return ports.creative().lab_try_stage(body.job, body.stage, body.model.strip(), body.timeout_s)
        except engines.LabError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
