"""The /api endpoints of the bff by domain (PLAN G3.3), moved word for word from services/bff/api.py router().

api.router() builds one Ctx — what the endpoints share: the job store, the runner, the UI task queue, the guard
dependency `g` and four helpers several domains use — and calls register_all(). Each module's register(r, c) unpacks
the names it needs from c on its first line, so the endpoint bodies are the ones of AI-film-studio gateway/api.py.

Order: no route of one method matches a URL of another (tests/harness/test_bff_routes.py), so the order of the
domains does not change which endpoint answers.
"""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from libs.contracts.runtime import JobStore, TaskQueue


@dataclass(frozen=True)
class Ctx:
    store: JobStore
    runner: Any                                   # services/orchestrator/runner.py Runner (handle(), cfg, engine_for…)
    tasks: TaskQueue | None
    owner: str
    token: str
    line_configured: Callable[[], bool]
    g: list                                       # [Depends(guard)]: local-only + token (AGENTS.md rule 10)
    job_or_404: Callable[[str], str]
    not_busy: Callable[[str], None]
    runner_waits: Callable[[str], None]
    need_tasks: Callable[[], TaskQueue]
    service_status: Callable[[], dict] | None = None


def register_all(r, c: Ctx) -> None:
    from services.bff.routes import (anim, beat, channels, characters, devices, engines, jobs, music, publish, series,
                                     system, ui_tasks, voices)
    for m in (system, jobs, characters, channels, music, beat, anim, engines, voices, series, ui_tasks, publish, devices):
        m.register(r, c)
