"""Long UI tasks (OpsTask whitelist): list / submit / one / cancel.

Endpoints moved word for word from services/bff/api.py router() (PLAN G3.3); api.router() registers them in this order."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

from libs.common import ports
from libs.contracts.tasks import TaskError
from services.bff import agent_policy
from services.bff.api import NewTask
from services.bff.routes import Ctx


def register(r: APIRouter, c: Ctx) -> None:
    g, need_tasks, store = c.g, c.need_tasks, c.store

    @r.get("/tasks", dependencies=g)
    def get_tasks(limit: int = 50, job: str = "") -> dict:
        tm = need_tasks()
        return {"items": tm.list(max(1, min(limit, 200)), job or None),
                "kinds": ports.orchestrator().task_kind_labels()}

    @r.post("/tasks", dependencies=g)
    def post_task(body: NewTask, request: Request) -> dict:
        agent_policy.check_task(request, body.kind, body.params)     # an agent: stage_run only, never --auto (ADR-0051)
        tm = need_tasks()
        # runner works on (or is about to start) these: a UI task on the same folder would race it
        busy = lambda: {j["job_id"] for j in store.in_state("running") + store.in_state("queued")}   # noqa: E731
        try:
            out = tm.submit(body.kind, body.params, busy_jobs=busy)
        except TaskError as exc:
            raise HTTPException(status_code=409, detail=str(exc)) from exc
        if agent_policy.is_agent(request):
            store.log(str(body.params.get("job") or "") or None, "agent", f"task {body.kind}")
        return out

    @r.get("/tasks/{tid}", dependencies=g)
    def get_task(tid: int, since: int = 0) -> dict:
        tm = need_tasks()
        t = tm.get(tid)
        if not t:
            raise HTTPException(status_code=404, detail=f"Không có tác vụ {tid}")
        log, nxt = tm.read_log(tid, since)
        return {"task": t, "log": log, "next": nxt}

    @r.post("/tasks/{tid}/cancel", dependencies=g)
    def cancel_task(tid: int) -> dict:
        try:
            return need_tasks().cancel(tid)
        except TaskError as exc:
            raise HTTPException(status_code=404, detail=str(exc)) from exc
