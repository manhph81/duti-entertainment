"""What the bff needs from the two objects the composition root hands it (ADR-0018, ADR-0019): the job store and
the UI task queue of the orchestrator. Only for type hints — services/edge/app.py passes the real
services/orchestrator/store.py Store and services/orchestrator/tasks.py TaskManager; their signatures are copied here.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Protocol


class JobStore(Protocol):
    def active(self) -> list[dict]: ...

    def all(self) -> list[dict]: ...

    def delete(self, job_id: str) -> None:
        """Forget a job (web UI delete → folder moved to _trash/). Its events stay for the history."""

    def events(self, limit: int = 100, job_id: str | None = None) -> list[dict]: ...

    def messages(self, limit: int = 100, job_id: str | None = None) -> list[dict]:
        """The same events as typed messages (ADR-0020, libs/contracts/events.py), newest first."""

    def get(self, job_id: str) -> dict | None: ...

    def in_state(self, state: str) -> list[dict]: ...

    def log(self, job_id: str | None, kind: str, detail: str = "") -> None: ...

    def update(self, job_id: str, **fields) -> bool:
        """Update a job row. Returns False when nothing changed."""


class TaskQueue(Protocol):
    def active(self) -> list[dict]: ...

    def submit(self, kind_name: str, params: dict | None = None, *, busy_jobs: Callable[[], set[str]] = set) -> dict: ...

    def cancel(self, tid: int) -> dict: ...

    def summary(self) -> dict: ...
