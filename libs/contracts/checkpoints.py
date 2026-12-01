"""Read side of stage checkpoints (ADR-0018: data is read through libs, written only by its owner).

  <data_dir>/<job_id>/checkpoint_<stage>.json   current state of a stage (written by services/orchestrator/checkpoint.py)

Moved word for word from services/orchestrator/checkpoint.py (AI-film-studio studio/checkpoint.py), which re-exports
these names: writing / resetting stays there (AGENTS.md rule 7).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from libs.platform import artifacts

STATUSES = ("in_progress", "awaiting_human", "completed", "paused", "failed")


class CheckpointError(ValueError):
    pass


def job_dir(job_id: str, root: Path | None = None) -> Path:
    if not job_id or any(sep in job_id for sep in ("/", "\\", "..")):
        raise CheckpointError(f"Invalid job id {job_id!r}")
    return artifacts.store(root).local_path(job_id)


def checkpoint_path(job_id: str, stage: str, root: Path | None = None) -> Path:
    return job_dir(job_id, root) / f"checkpoint_{stage}.json"


def read(job_id: str, stage: str, root: Path | None = None) -> dict[str, Any] | None:
    job_dir(job_id, root)                             # CheckpointError for a bad id, as before
    return artifacts.store(root).read_json(job_id, f"checkpoint_{stage}.json", default=None)


def is_approved(cp: dict[str, Any] | None) -> bool:
    """A completed checkpoint whose gate was opened — by a person or automatically.

    Old checkpoints (before approved_by existed) carry only human_approved.
    """
    return bool(cp and cp.get("status") == "completed" and (cp.get("human_approved") or cp.get("approved_by")))


def resume_point(job_id: str, stage_order: list[str], root: Path | None = None) -> str | None:
    """First stage (in pipeline order) that is not completed; None when all are done."""
    for stage in stage_order:
        cp = read(job_id, stage, root)
        if not cp or cp["status"] != "completed":
            return stage
    return None


# moved from services.orchestrator.invalidate (ADR-0018)
ORDER = ["intake", "research", "proposal", "script", "scene_plan", "assets", "edit", "compose", "package"]
