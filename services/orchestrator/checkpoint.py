"""Stage checkpoints: the only way pipeline state is written (AGENTS.md rule 4).

Layout per job:
  <data_dir>/<job_id>/checkpoint_<stage>.json   current state of a stage
  <data_dir>/<job_id>/history/<stage>-<ts>.json superseded versions (never deleted)
  reset(): the stage goes back to "not done" (its checkpoint moves to history/) — used when an earlier step changed

Rules enforced here:
  * status must be one of the checkpoint schema's values
  * a gated stage cannot become `completed` without human_approved=True, or approved_by="auto"
    (user decision 2026-11-13, PLAN P3: stages outside line.gates pass on automatic QA).
    human_approved stays literal: it is never true for an automatic approval.
  * every artifact listed must exist, and is validated if a schema with its name exists
  * writes are atomic (temp file + os.replace) so a crash never leaves half a file
"""

from __future__ import annotations

import json
import os
import tempfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from libs.contracts import schemas
# Read side lives in libs (ADR-0018): other services read checkpoints there; writing stays here (AGENTS.md rule 7).
from libs.contracts.checkpoints import (STATUSES, CheckpointError, checkpoint_path, is_approved, job_dir,  # noqa: F401
                                        read, resume_point)


def _now() -> str:
    return datetime.now(timezone.utc).isoformat(timespec="seconds")


def _atomic_write_json(path: Path, data: Any) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=f".{path.name}.", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
            fh.write("\n")
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise


def write(
    job_id: str,
    stage: str,
    status: str,
    *,
    artifacts: dict[str, str] | None = None,
    gated: bool = False,
    human_approved: bool = False,
    approved_by: str | None = None,
    feedback: str | None = None,
    reason: str | None = None,
    cost_usd: float | None = None,
    notes: str | None = None,
    root: Path | None = None,
) -> dict[str, Any]:
    if status not in STATUSES:
        raise CheckpointError(f"Unknown status {status!r}; expected one of {STATUSES}")
    if approved_by not in (None, "human", "auto"):
        raise CheckpointError(f"approved_by must be 'human' or 'auto', got {approved_by!r}")
    if human_approved and approved_by == "auto":
        raise CheckpointError("human_approved=True contradicts approved_by='auto'")
    if human_approved:
        approved_by = "human"
    if status == "completed" and gated and not approved_by:
        raise CheckpointError(f"Stage {stage!r} is gated: needs human approval (or approved_by='auto') before 'completed'")
    if status in ("paused", "failed") and not reason:
        raise CheckpointError(f"Status {status!r} needs a reason code (e.g. claude_quota)")

    jdir = job_dir(job_id, root)
    artifacts = dict(artifacts or {})
    for name, rel in artifacts.items():
        file = jdir / rel
        if not file.is_file():
            raise CheckpointError(f"Artifact {name!r} not found at {file}")
        if file.suffix == ".json" and schemas.has_schema(name):
            schemas.validate_file(name, file)

    record: dict[str, Any] = {
        "job_id": job_id,
        "stage": stage,
        "status": status,
        "updated_at": _now(),
        "human_approved": human_approved,
        "artifacts": artifacts,
    }
    if status == "completed" and approved_by:
        record["approved_by"] = approved_by
    for key, value in (("feedback", feedback), ("reason", reason), ("cost_usd", cost_usd), ("notes", notes)):
        if value is not None:
            record[key] = value
    schemas.validate("checkpoint", record)

    path = checkpoint_path(job_id, stage, root)
    if path.is_file():
        stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
        history = jdir / "history"
        history.mkdir(parents=True, exist_ok=True)
        os.replace(path, history / f"{stage}-{stamp}.json")
    _atomic_write_json(path, record)
    return record


def reset(job_id: str, stage: str, reason: str = "", root: Path | None = None) -> bool:
    """The stage is "not done" again (an earlier step was edited / redone): its checkpoint moves to history/ with a
    `-reset` suffix and a note of why. Returns False when there was nothing to reset."""
    path = checkpoint_path(job_id, stage, root)
    if not path.is_file():
        return False
    jdir = job_dir(job_id, root)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S%fZ")
    history = jdir / "history"
    history.mkdir(parents=True, exist_ok=True)
    try:
        old = json.loads(path.read_text(encoding="utf-8"))
        old["reset_reason"] = reason or "bước trước đã đổi"
        _atomic_write_json(history / f"{stage}-{stamp}-reset.json", old)
        path.unlink()
    except (OSError, ValueError):
        os.replace(path, history / f"{stage}-{stamp}-reset.json")
    return True
