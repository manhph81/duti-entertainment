"""What an agent may do through the studio's MCP server (ADR-0051) — one table, read by both sides.

The MCP server (services/bff/mcp/) sends `X-Studio-Client: mcp` on every /api call. The bff guard then lets that
request reach only the routes below (anything else: 403 [agent_forbidden]), and the route itself narrows the body:
an action, a task kind, the fields of a new job. Approving, editing a step, publishing, turning on auto-approve or
auto-publish, paid capabilities, device pairing: never — those are the person's (AGENTS.md rule 7, ADR-0036).
Long work (render, assets, LoRA training, model installs) is never started here either (rule 3).

This is a guard against an agent approving by mistake on the easy path, not against an agent that sets out to
bypass it: one with a shell can still call /api without the header, and AGENTS.md forbids that.
"""

from __future__ import annotations

from fastapi import HTTPException, Request

HEADER = "x-studio-client"
CLIENT = "mcp"
CAPABILITY = "agent.mcp"
PREFIX = "/api"

# (method, route path under /api) the MCP server calls
ROUTES = frozenset({
    ("GET", "/status"),
    ("GET", "/capabilities"),
    ("GET", "/jobs"),
    ("GET", "/jobs/{job_id}"),
    ("GET", "/jobs/{job_id}/file/{path:path}"),
    ("GET", "/jobs/{job_id}/trace"),
    ("POST", "/jobs"),                     # create — never with auto_approve / publish_auto (NEW_JOB_FORBIDDEN)
    ("POST", "/jobs/{job_id}/action"),      # only ACTIONS
    ("POST", "/tasks"),                     # only TASKS, only TASK_PARAMS
})
ACTIONS = frozenset({"feedback", "pause", "resume", "cancel"})    # never approve / pick / fix / music / music_switch / reopen
TASKS = frozenset({"stage_run"})                                    # a creative step on local AI; GPU lease as from the UI
TASK_PARAMS = frozenset({"job", "stage", "feedback", "model"})      # never "auto" (stage.sh --auto approves)
NEW_JOB_FORBIDDEN = ("auto_approve", "publish_auto")


def is_agent(request: Request) -> bool:
    return (request.headers.get(HEADER) or "").strip().lower() == CLIENT


def forbidden(what: str) -> HTTPException:
    return HTTPException(status_code=403, detail=f"[agent_forbidden] {what} — việc của người (ADR-0051), làm trên app / LINE")


def check_route(request: Request) -> None:
    """Called by the guard for every /api request: an agent's request must be on ROUTES, with agent.mcp on."""
    if not is_agent(request):
        return
    from libs.platform import capabilities
    if not capabilities.enabled(CAPABILITY):
        raise HTTPException(status_code=409, detail=f"[feature_disabled] {capabilities.reason(CAPABILITY)}")
    route = request.scope.get("route")
    path = getattr(route, "path", "") or ""
    path = path[len(PREFIX):] if path.startswith(PREFIX + "/") else path
    if (request.method.upper(), path) not in ROUTES:
        raise forbidden(f"{request.method.upper()} {PREFIX}{path}")


def check_action(request: Request, action: str) -> None:
    if is_agent(request) and action not in ACTIONS:
        raise forbidden(f"Hành động {action!r}")


def check_task(request: Request, kind: str, params: dict) -> None:
    if not is_agent(request):
        return
    if kind not in TASKS:
        raise forbidden(f"Tác vụ {kind!r}")
    extra = sorted(set(params) - TASK_PARAMS)
    if extra:
        raise forbidden(f"Tham số {', '.join(extra)} của tác vụ {kind}")


def check_new_job(request: Request, body) -> None:
    if not is_agent(request):
        return
    on = [f for f in NEW_JOB_FORBIDDEN if getattr(body, f, None)]
    if on:
        raise forbidden(f"Bật {', '.join(on)} khi tạo job")
