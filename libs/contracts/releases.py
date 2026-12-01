"""Read side of a job's releases (ADR-0018): projects/<job>/release.json + releases/v<n>/.

Moved word for word from services/orchestrator/releases.py (AI-film-studio studio/releases.py), which re-exports these
names; snapshotting / drafts / publishing a release stay there.
"""

from __future__ import annotations

import json

from libs.contracts import checkpoints as checkpoint
from libs.platform import artifacts

FILE = "release.json"
DIR = "releases"


class ReleaseError(ValueError):
    """Not possible right now (no draft, steps left…) — shown as-is."""


def info(job: str) -> dict:
    """{current, releases, draft, corrupt}. corrupt = release.json exists but cannot be read: nothing may be
    snapshotted over the releases then (before, it read as "no release" and v1 was replaced)."""
    corrupt = False
    try:
        data = artifacts.store().read_json(job, FILE, default={})
    except ValueError:
        data, corrupt = {}, True
    return {"current": data.get("current"), "releases": data.get("releases", []), "draft": data.get("draft"),
            "corrupt": corrupt}


def stage_names(job: str | None = None) -> list[str]:
    from libs.contracts import pipeline
    return pipeline.stage_names(job)                               # the job's own pipeline (shorts-viral / animation)


def all_done(job: str) -> bool:
    return all((checkpoint.read(job, st) or {}).get("status") == "completed" for st in stage_names(job))


def left(job: str) -> list[str]:
    return [st for st in stage_names(job) if (checkpoint.read(job, st) or {}).get("status") != "completed"]
