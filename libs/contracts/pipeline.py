"""Read side of the pipeline manifest and of a job's progress (ADR-0018).

pipelines/shorts-viral.yaml + every checkpoint of a job → rows / one-line summary. Moved word for word from
services/orchestrator/job.py (AI-film-studio studio/tools/job.py), which re-exports these names.
"""

from __future__ import annotations

import json

import yaml

from libs.contracts import checkpoints as checkpoint
from libs.platform import PROJECT_ROOT
from libs.platform import artifacts

PIPELINE = PROJECT_ROOT / "pipelines" / "shorts-viral.yaml"
PIPELINES = ("shorts-viral", "animation", "story-dub", "music-lyric")   # brief.pipeline picks one; jobs without it are shorts-viral (story-dub: ADR-0059, music-lyric: ADR-0065)
CREATIVE = {"intake", "research", "proposal", "script", "scene_plan", "package", "animation_plan"}     # (services/orchestrator/runner.py)


def pipeline_name(job_id: str | None = None) -> str:
    """The job's pipeline (brief.pipeline); shorts-viral for jobs made before there was a choice."""
    if not job_id:
        return "shorts-viral"
    try:
        brief = artifacts.store().read_json(job_id, "brief.json", default=None)
    except ValueError:
        brief = None
    name = (brief or {}).get("pipeline") or "shorts-viral"
    return name if name in PIPELINES else "shorts-viral"


def pipeline(job_id: str | None = None) -> dict:
    """pipelines/<name>.yaml of the job (no job: the default shorts-viral, which the LINE runner drives)."""
    return yaml.safe_load((PROJECT_ROOT / "pipelines" / f"{pipeline_name(job_id)}.yaml").read_text(encoding="utf-8"))


def stage_names(job_id: str | None = None) -> list[str]:
    return [s["name"] for s in pipeline(job_id)["stages"]]


def load(name: str) -> dict:
    """pipelines/<name>.yaml by name (one of PIPELINES), without a job."""
    if name not in PIPELINES:
        raise ValueError(f"pipeline {name!r} không có ({', '.join(PIPELINES)})")
    return yaml.safe_load((PROJECT_ROOT / "pipelines" / f"{name}.yaml").read_text(encoding="utf-8"))


def stage_tool(spec: dict, stage: str) -> dict | None:
    """The `tool:` of a stage of a loaded manifest (ADR-0059): a step the runner runs itself, no model —
    {argv, gpu?, native?: {task, program, made}, artifacts?, video?}. None = not such a step."""
    st = next((s for s in spec.get("stages", []) if s["name"] == stage), None)
    tool = (st or {}).get("tool")
    return dict(tool) if tool else None


def tool(job_id: str | None, stage: str) -> dict | None:
    """The `tool:` of a stage of the job's own pipeline (shorts-viral declares none: its tools are the runner's own)."""
    return stage_tool(pipeline(job_id), stage)


def own_gates(job_id: str | None) -> set[str]:
    """Gates the job's pipeline asks a person to open on top of line.gates (story-dub: hear the source, read the lines)."""
    return set(pipeline(job_id).get("gates") or [])


def video_stage(job_id: str | None) -> str:
    """The step that makes final.mp4 + render_report.json: a pipeline's `tool.video` step, shorts-viral's compose."""
    spec = pipeline(job_id)
    return next((s["name"] for s in spec["stages"] if (s.get("tool") or {}).get("video")), "compose")


def stage_artifact(job: str, stage: str) -> dict | None:
    """The JSON a creative stage wrote (services/orchestrator/invalidate.py `_artifact`)."""
    rel = {"intake": "brief.json", "research": "research_brief.json", "proposal": "proposal.json",
           "script": "script.json", "scene_plan": "scene_plan.json", "lines": "script.json"}.get(stage)   # lines: story-dub
    if rel is None:
        return None
    try:
        return artifacts.store().read_json(job, rel, default=None)
    except ValueError:
        return None


def rows(job_id: str) -> list[dict]:
    out = []
    for st in pipeline(job_id)["stages"]:
        cp = checkpoint.read(job_id, st["name"])
        out.append({"stage": st["name"], "status": cp["status"] if cp else None, "by": st.get("by", "agent"),
                    "gate": st.get("gate", False), "approved": checkpoint.is_approved(cp),
                    "approved_by": (cp.get("approved_by") or ("human" if cp.get("human_approved") else None)) if cp else None,
                    "updated": cp["updated_at"][:16].replace("T", " ") if cp else "", "spec": st})
    return out


STATUS_VI = {"completed": "xong", "awaiting_human": "chờ duyệt", "in_progress": "đang làm",
             "paused": "tạm dừng", "failed": "lỗi", None: "chưa làm"}


def summary(job_id: str) -> dict:
    """One-line view of a job: topic, progress, current stage and who must act."""
    rs = rows(job_id)
    done = sum(r["status"] == "completed" for r in rs)
    cur = next((r for r in rs if r["status"] != "completed"), None)
    st = artifacts.store()
    brief = st.read_json(job_id, "brief.json", default={})
    if cur is None:
        now, who = "hoàn thành", ""
    else:
        now = f"{cur['stage']} · {STATUS_VI[cur['status']]}"
        who = "bạn duyệt" if cur["status"] == "awaiting_human" else ("bạn chạy" if cur["by"] == "user" else "agent")
    return {"job": job_id, "done": done, "total": len(rs), "now": now, "who": who,
            "topic": brief.get("topic", "(chưa có brief)"), "duration_s": brief.get("duration_s"),
            "audience": brief.get("audience", ""), "final": st.exists(job_id, "final.mp4")}
