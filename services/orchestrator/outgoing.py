"""Commands the orchestrator sends to another service (ADR-0020), as messages of libs/contracts/messages/.

The producer side of their contract tests (tests/contracts/test_commands.py). In process the message goes straight
to the port; from G4 it is the input of a Temporal activity.
"""

from __future__ import annotations

VERSION = 1


def render_job(job_id: str, preview_s: int | None = None) -> dict:
    """RenderJob v1 → media: build + render the video of a job (preview_s: only the first seconds, 5–60)."""
    msg: dict = {"version": VERSION, "job_id": job_id}
    if preview_s is not None:
        msg["preview_s"] = int(preview_s)
    return msg
