"""Edit / restore one step of a job from the web UI (docs/STEP-EDIT-PLAN.md E2), plus bản nháp / phát hành.

Every change goes the same way: check → (dry run: say what it would do) → before_change (open a draft on a released
job, keep the old files as a version) → write → checkpoint `completed` by a person → after_change (later steps →
"chưa làm", stale media → versions/). Runner jobs then wait at the first open step (state paused, reason draft_edit)
until "Chạy tiếp". The editors themselves come in E3+; this module is what they call.
"""

from __future__ import annotations

import json

from services.orchestrator import checkpoint, invalidate, releases, versions
from libs.common import ports                      # creative (ADR-0018)
from libs.platform.env import save_json
from libs.platform.platform import data_dir
from libs.contracts.schemas import validate
from services.orchestrator import job as jobcli

EDITABLE = {"intake": ("brief", "brief.json"), "research": ("research_brief", "research_brief.json"),
            "proposal": ("proposal", "proposal.json"), "script": ("script", "script.json"),
            "scene_plan": ("scene_plan", "scene_plan.json"), "package": ("captions", "captions.md"),
            "lines": ("script", "script.json")}       # story-dub (ADR-0059): the words read, line by line


from libs.contracts.versions import StepError  # noqa: F401 (moved, ADR-0018)


def _spec(stage: str, job: str | None = None) -> dict:
    spec = next((s for s in jobcli.pipeline(job)["stages"] if s["name"] == stage), None)
    if not spec:
        raise StepError(f"Không có bước {stage}")
    return spec


def _load(job: str, rel: str):
    f = data_dir() / job / rel
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
    except ValueError:
        return None


def _qa(job: str, script: dict) -> dict | None:
    from libs.common import ports                  # qa (ADR-0018)
    try:
        from libs.contracts.proposal import brief_for_qa       # + the chosen angle (job 0064)
        qa = ports.qa().script_review(script, brief_for_qa(_load(job, "brief.json"), _load(job, "proposal.json")),
                                      _load(job, "research_brief.json"))
    except (KeyError, TypeError, ValueError) as exc:
        return {"score": None, "passed": False, "issues": [f"không chấm được: {exc}"]}
    return {"score": qa["score"], "min_score": qa["min_score"], "passed": qa["passed"],
            "issues": [f"[{i['level']}] {i['message']}" for i in qa["issues"]]}


def _check(job: str, stage: str, data):
    if stage not in EDITABLE:
        raise StepError(f"Bước {invalidate.LABEL.get(stage, stage)} không sửa tay được — dùng công cụ của bước đó")
    name, rel = EDITABLE[stage]
    if rel.endswith(".json"):
        if not isinstance(data, dict):
            raise StepError("Dữ liệu phải là object JSON")
        try:
            validate(name, data)
        except ValueError as exc:
            raise StepError(f"Sai schema {name}: {str(exc)[:500]}") from exc
    elif not isinstance(data, str) or not data.strip():
        raise StepError("Caption không được trống")
    for need in _spec(stage, job).get("inputs", []):
        if not (data_dir() / job / ("captions.md" if need == "captions" else f"{need}.json")).is_file():
            raise StepError(f"Chưa có {need} — làm bước trước trước đã")
    return name, rel


def _writes(job: str, stage: str, rel: str, data) -> dict:
    """{file: content} a save would write — computed without touching the disk (StepError when it cannot be done).

    script / scene_plan get their timings from syllables, like after a model run. A script edit whose sections no longer
    match the scene plan leaves that plan alone: it becomes "chưa làm" as a later step.
    """
    if stage not in ("script", "scene_plan"):
        return {rel: data}
    script = data if stage == "script" else _load(job, "script.json")
    plan = data if stage == "scene_plan" else _load(job, "scene_plan.json")
    try:
        filled, filled_plan, _ = jobcli.compute_fill(script, plan, "if_matches" if stage == "script" else "require",
                                                     jobcli.job_language(job), jobcli.job_tempo(job))
    except (SystemExit, ValueError, KeyError, TypeError) as exc:
        raise StepError(f"Không lưu — không tính được thời lượng: {exc}") from exc
    if stage == "scene_plan":
        return {"scene_plan.json": filled_plan}
    out = {"script.json": filled}
    if filled_plan is not None:
        out["scene_plan.json"] = filled_plan                         # same sections: scene times follow the new text
    return out


def preview(job: str, stage: str, data) -> dict:
    """Dry run: is it valid, what would become "chưa làm", QA of a script (a warning, never blocking)."""
    _, rel = _check(job, stage, data)
    _writes(job, stage, rel, data)                                    # same refusal as save (e.g. orphan scenes)
    change = invalidate.classify(job, stage, invalidate._artifact(job, stage), data if isinstance(data, dict) else None)
    old = invalidate._artifact(job, stage)
    out = {"impact": invalidate.impact(job, stage, change, old, data if isinstance(data, dict) else None),
           "qa": _qa(job, data) if stage == "script" else None}
    return out


def save(job: str, stage: str, data, by: str = "UI") -> dict:
    name, rel = _check(job, stage, data)
    if stage == "proposal":                                          # you chose / wrote the angle yourself = approved
        import datetime as dt
        data = {**data, "approval": {"status": "approved", "by": "chủ studio (UI)", "at": dt.date.today().isoformat(),
                                     "notes": f"sửa tay trên UI — góc {data.get('selected_concept')}"}}
        ids = [o.get("id") for o in data.get("concept_options", [])]
        if data.get("selected_concept") not in ids:
            raise StepError(f"Góc đã chọn {data.get('selected_concept')!r} không có trong danh sách ({', '.join(map(str, ids))})")
    old = invalidate._artifact(job, stage)
    change = invalidate.classify(job, stage, old, data if isinstance(data, dict) else None)
    # 1. compute everything first — a failure here changes nothing on disk (before: the file was written, then
    #    `fill` failed, so no checkpoint / no reset of later steps, and a mismatched draft could be published)
    writes = _writes(job, stage, rel, data)
    spec = _spec(stage, job)
    # 2. keep every file about to change, then write; any error → put the old files back
    jdir = data_dir() / job
    keep = sorted(set(versions.STAGE_FILES.get(stage, [])) | set(writes))
    existed = {r for r in writes if (jdir / r).exists()}
    before = invalidate.before_change(job, stage, by=by, note="sửa tay trên UI", files=keep)
    try:
        for r, content in writes.items():
            if r.endswith(".json"):
                save_json(jdir / r, content)
            else:
                (jdir / r).write_text(content.rstrip() + "\n", encoding="utf-8")
        checkpoint.write(job, stage, "completed", artifacts={name: rel}, gated=bool(spec.get("gate")), human_approved=True,
                         feedback="sửa tay trên UI")
    except BaseException:
        _rollback(job, stage, before["version"], new_files=set(writes) - existed)
        raise
    ports.creative().engine_record(job, stage, "human")
    report = invalidate.after_change(job, stage, change, by="sửa tay", old=old)
    return {"saved": True, "impact": report, "qa": _qa(job, _load(job, rel)) if stage == "script" else None,
            "release": releases.info(job)}


def _rollback(job: str, stage: str, vid: str | None, new_files: set[str]) -> None:
    """Undo a half-done save: files that did not exist are removed, the others come back from the version just kept."""
    jdir = data_dir() / job
    for r in new_files:
        (jdir / r).unlink(missing_ok=True)
    if vid:
        versions.restore(job, stage, vid)


def restore(job: str, stage: str, vid: str) -> dict:
    meta_files = versions.files_of(job, stage, vid)
    old = invalidate._artifact(job, stage)
    # keep the current copy of EVERYTHING the restore overwrites (an assets version holds assets/voice + voice.json,
    # not only the step's default files) — before, the current voices were deleted for good
    keep = sorted(set(versions.STAGE_FILES.get(stage, [])) | set(meta_files))
    invalidate.before_change(job, stage, by="khôi phục", note=f"trước khi khôi phục {vid}", files=keep)
    versions.restore(job, stage, vid)
    new = invalidate._artifact(job, stage)
    if stage in EDITABLE:
        name, rel = EDITABLE[stage]
        if (data_dir() / job / rel).is_file():
            checkpoint.write(job, stage, "completed", artifacts={name: rel}, gated=bool(_spec(stage, job).get("gate")),
                             human_approved=True, feedback=f"khôi phục phiên bản {vid}")
    report = invalidate.after_change(job, stage, invalidate.classify(job, stage, old, new), by="khôi phục", old=old)
    return {"restored": meta_files, "impact": report, "release": releases.info(job)}
