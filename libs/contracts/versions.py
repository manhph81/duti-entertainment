"""Read side of a step's saved versions (ADR-0018): projects/<job>/versions/<stage>/<id>/meta.json.

Moved word for word from services/orchestrator/versions.py (AI-film-studio studio/versions.py), which re-exports these
names; saving / restoring a version stays there.
"""

from __future__ import annotations

import json

from libs.platform import artifacts

DIR = "versions"


def list_versions(job: str, stage: str) -> list[dict]:
    st = artifacts.store()
    vids = sorted({rel.split("/")[2] for rel in st.list(job, f"{DIR}/{stage}") if rel.count("/") >= 3}, reverse=True)
    out = []
    for vid in vids:                                  # versions/<stage>/<vid>/meta.json, newest first
        try:
            out.append(st.read_json(job, f"{DIR}/{stage}/{vid}/meta.json"))
        except (OSError, ValueError):
            continue
    return out


# moved from services.orchestrator.steps (ADR-0018)
class StepError(ValueError):
    """Bad edit / not possible now — shown as-is (HTTP 400 / 409)."""
