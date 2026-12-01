"""Commands media receives (ADR-0020): the consumer side of their contract (tests/contracts/test_commands.py).

RenderJob v1 → the argv of scripts/render.sh, the same the orchestrator built itself before G3.4 (runner._compose,
the UI task "render"). The caller still runs it (the long subprocess, its log, cancel) until G4 makes it an activity.
"""

from __future__ import annotations


def render_argv(cmd: dict) -> list[str]:
    if cmd.get("version") != 1:
        raise ValueError(f"RenderJob version {cmd.get('version')!r} is not read here (reads 1)")
    argv = ["./scripts/render.sh", cmd["job_id"]]
    if cmd.get("preview_s") is not None:
        argv += ["--preview", str(int(cmd["preview_s"]))]
    return argv
