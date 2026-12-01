"""Model lab: try ONE creative stage of a job with a local-ai model and judge the answer — nothing is written to the job.

Used by local-ai-agent's "AI Film" tab (A/B: same prompt, 2–3 models) through POST /api/lab/try. Same prompt the runner
would send (local_agent.build_prompt), same parsing (extract_outputs), then: JSON schema of every output, script QA
(score, blocking issues), share of AI-image scenes for scene_plan. Claude is not offered here: `claude -p` writes the
files itself, so a dry run is not possible.
"""

from __future__ import annotations

import json
import threading
import time

from services.creative import local_agent
from services.creative import engine
from libs.common import ports
from libs.platform import capabilities
from libs.platform.platform import data_dir
from libs.contracts.schemas import has_schema, validate
from libs.contracts import pipeline as jobcli          # manifest: read side (ADR-0018)

_busy = threading.Lock()                 # one try at a time: Ollama on a 6 GB GPU runs one model anyway
PREVIEW_CHARS = 2500


from libs.contracts.engines import LabError  # noqa: F401 (moved, ADR-0018)


def _stage_spec(stage: str) -> dict:
    spec = next((s for s in jobcli.pipeline()["stages"] if s["name"] == stage), None)
    if not spec or stage not in engine.CREATIVE:
        raise LabError(f"Bước {stage!r} không phải bước sáng tạo ({', '.join(engine.CREATIVE)})")
    return spec


def _load(job: str, rel: str):
    f = data_dir() / job / rel
    try:
        return json.loads(f.read_text(encoding="utf-8")) if f.is_file() else None
    except ValueError:
        return None


def try_stage(job: str, stage: str, model: str, timeout_s: int | None = None) -> dict:
    """{ok, model, used_model, elapsed_s, error_kind, error, problems, schema_ok, qa, scenes, preview}."""
    capabilities.require("ai.local")
    if not (data_dir() / job / "brief.json").is_file():
        raise LabError(f"Không thấy job {job}")
    spec = _stage_spec(stage)
    if model and not engine.MODEL_RE.match(model):
        raise LabError("Model không hợp lệ")
    missing = [i for i in spec.get("inputs", []) if not (data_dir() / job / local_agent._rel(i)).is_file()]
    if missing:
        raise LabError(f"Job {job} chưa có {', '.join(missing)} — chọn job đã làm tới bước trước {stage}")
    if not _busy.acquire(blocking=False):
        raise LabError("Đang thử một model khác — đợi xong rồi bấm lại")
    api = (model or "").startswith("api:")                  # a model behind an API key does not use this GPU
    if not api and not ports.orchestrator().gpu_claim("lab"):
        _busy.release()
        raise LabError(f"GPU đang bận ({ports.orchestrator().gpu_holder()}) — đợi xong rồi bấm lại")
    try:
        timeout = int(timeout_s or local_agent._line_cfg().get("local_timeout_s", 1800))
        prompt = local_agent.build_prompt(job, spec)
        t0 = time.time()
        with engine.using("local", model or "", job, f"lab:{stage}") as call:
            r = local_agent.complete(prompt, timeout)
        out = {"ok": False, "job": job, "stage": stage, "model": model or "auto", "used_model": call.get("used_model") or model or "auto",
               "elapsed_s": round(r.get("elapsed_s") or (time.time() - t0), 1), "error_kind": r.get("error_kind"),
               "error": r.get("error"), "problems": [], "schema_ok": None, "qa": None, "scenes": None, "preview": "",
               "prompt_chars": len(prompt)}
        if not r.get("ok"):
            return out
        parsed, problems = local_agent.extract_outputs(job, spec, r.get("text") or "")
        for name, rel in ((o, local_agent._rel(o)) for o in spec["outputs"]):
            if rel.endswith(".json") and rel in parsed and has_schema(name):
                try:
                    validate(name, parsed[rel])
                except ValueError as exc:
                    problems.append(f"Schema {name}: {str(exc)[:300]}")
        out["problems"] = problems
        out["schema_ok"] = not problems
        main = local_agent._rel(spec["outputs"][0])
        if stage == "script" and isinstance(parsed.get(main), dict):
            try:
                from libs.contracts.proposal import brief_for_qa       # + the chosen angle (job 0064)
                qa = ports.qa().script_review(parsed[main], brief_for_qa(_load(job, "brief.json"), _load(job, "proposal.json")),
                                              _load(job, "research_brief.json"))
                out["qa"] = {"score": qa["score"], "min_score": qa["min_score"], "passed": qa["passed"],
                             "issues": [f"[{i['level']}] {i['message']}" for i in qa["issues"]][:8]}
            except (KeyError, TypeError, ValueError) as exc:
                out["qa"] = {"score": None, "passed": False, "issues": [f"không chấm được: {exc}"]}
        if stage == "package" and isinstance(parsed.get(main), str):    # same QA as a real run, on the assembled file
            from libs.contracts import captions    # the captions.md format (ADR-0018)
            cq = ports.qa().captions_review(job, ports.qa().captions_render(job, captions.parse(parsed[main])))
            out["qa"] = {"score": None, "passed": cq["passed"], "issues": (cq["issues"] + [f"[lưu ý] {w}" for w in cq["warnings"]])[:8]}
        if stage == "scene_plan" and isinstance(parsed.get(main), dict):
            scenes = parsed[main].get("scenes") or []
            ai = sum(1 for s in scenes if isinstance(s, dict) and s.get("visual_type") == "ai_image")
            out["scenes"] = {"total": len(scenes), "ai_image": ai, "min_share": local_agent.ai_image_min()}
        body = parsed.get(main)
        out["preview"] = (json.dumps(body, ensure_ascii=False, indent=2) if isinstance(body, (dict, list)) else str(body or r.get("text") or ""))[:PREVIEW_CHARS]
        out["ok"] = out["schema_ok"] and (out["qa"] is None or bool(out["qa"].get("passed")))
        return out
    finally:
        if not api:
            ports.orchestrator().gpu_release("lab")
        _busy.release()
