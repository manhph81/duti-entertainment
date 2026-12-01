"""Watch and fix one cartoon episode line by line (docs/ANIMATION-PLAN.md A7) — what the tab "Làm hoạt hình 2D" uses.

  episode(job)            the lines (script.json sections + where each is said in animation.json), the cast with the
                          poses / expressions each puppet has, the steps, whether the page / the video exist
  save_lines(job, edits)  change who says a line, its words, face, arms, move → script.json AND animation.json in one go,
                          kept as versions first; then the steps after them become "chưa làm" like any edited step
                          (services/orchestrator/invalidate.py): only the lines whose words / speaker changed are read again
                          (voice hash, services/media/anim_job.py); a page is rebuilt at once when every voice is still there

A person editing the lines is a person approving them (script + animation_plan completed, human_approved), as in the
step editor of the other jobs (services/orchestrator/steps.py).
"""

from __future__ import annotations

import copy
import json
from pathlib import Path

from libs.common import ports                       # orchestrator: checkpoints, invalidate, fill · qa: reviews (ADR-0018)
from libs.contracts import pipeline as jobcli         # read side of the pipeline (ADR-0018)
from libs.contracts.animation import EditError  # noqa: F401  (read side: other services catch it, ADR-0018)
from libs.platform.env import load_json, save_json
from services.media import anim_job
from services.media import puppet as P

TEXT_MAX = 600
FIELDS = ("who", "narration", "subtitle_text", "emotion", "pose", "action")


def _job(job: str) -> Path:
    d = anim_job.job_dir(job)                            # ADR-0021: the job as real files (voices, page, video)
    if not (d / "script.json").is_file() or not (d / "animation.json").is_file():
        raise EditError(f"Job {job} chưa có kịch bản hội thoại + phân cảnh")
    if jobcli.pipeline_name(job) != "animation":
        raise EditError(f"Job {job} không phải job hoạt hình")
    return d


def _where(anim: dict) -> dict[str, tuple[int, int]]:
    """section id → (scene index, line index) in animation.json."""
    return {ln.get("section"): (si, li) for si, sc in enumerate(anim["scenes"]) for li, ln in enumerate(sc["lines"]) if ln.get("section")}


def episode(job: str) -> dict:
    d = _job(job)
    script, anim = load_json(d / "script.json"), load_json(d / "animation.json")
    where = _where(anim)
    cast = []
    for c in script.get("cast") or []:
        meta = P.load_puppet(c["puppet"])[0]
        cast.append({"puppet": c["puppet"], "name": meta["name"], "role": c.get("role", ""), "voice": meta.get("voice"),
                     "status": meta.get("status"), "poses": list(meta["poses"]), "expressions": list(meta["expressions"])})
    timings = {}
    t = d / "assets" / "voice" / "timings.json"
    if t.is_file():
        timings = {x["section_id"]: x for x in load_json(t).get("sections", [])}
    lines = []
    for s in script["sections"]:
        si, li = where.get(s["id"], (None, None))
        ln = anim["scenes"][si]["lines"][li] if si is not None else {}
        lines.append({"id": s["id"], "kind": s["kind"], "who": s.get("who"), "narration": s["narration"],
                      "subtitle_text": s.get("subtitle_text") or s["narration"], "emotion": ln.get("expression") or s.get("emotion"),
                      "pose": ln.get("pose") or s.get("pose"), "action": ln.get("action") or s.get("action"),
                      "scene": si, "line": li, "background": anim["scenes"][si].get("background") if si is not None else None,
                      "voice_s": (timings.get(s["id"]) or {}).get("duration_s"),
                      "voice_ok": (d / "assets" / "voice" / f"{s['id']}.wav").is_file()})
    steps = [{"stage": r["stage"], "status": r["status"], "by": r["by"], "gate": r["gate"]} for r in jobcli.rows(job)]
    page = d / "build" / "anim" / "index.html"
    return {"job": job, "title": script.get("title"), "cast": cast, "lines": lines, "steps": steps,
            "scenes": [{"background": sc.get("background"), "label": sc.get("label"), "lines": len(sc["lines"])} for sc in anim["scenes"]],
            "actions": list(P.ACTIONS), "width": anim.get("width", 1080), "height": anim.get("height", 1920),
            "page": page.is_file(), "page_v": int(page.stat().st_mtime) if page.is_file() else 0,
            "final": (d / "final.mp4").is_file()}


def _check(edit: dict, cast: dict[str, dict]) -> dict:
    out = {k: edit[k] for k in FIELDS if k in edit}
    if "who" in out and out["who"] not in cast:
        raise EditError(f"{edit['id']}: {out['who']!r} không có trong dàn nhân vật")
    for k in ("narration", "subtitle_text"):
        if k in out:
            out[k] = " ".join(str(out[k]).split())
            if not out[k] or len(out[k]) > TEXT_MAX:
                raise EditError(f"{edit['id']}: lời thoại trống hoặc dài quá {TEXT_MAX} ký tự")
    if out.get("action") == "":
        out["action"] = None
    if out.get("action") is not None and "action" in out and out["action"] not in P.ACTIONS:
        raise EditError(f"{edit['id']}: hành động {out['action']!r} không có")
    return out


def save_lines(job: str, edits: list[dict], by: str = "UI") -> dict:
    """→ {changed: [ids], voices: [ids to read again], reset: [stages], page: bool, qa: {...}}"""
    d = _job(job)
    script, anim = load_json(d / "script.json"), load_json(d / "animation.json")
    old_script = copy.deepcopy(script)
    old_who = {x["id"]: x.get("who") for x in old_script["sections"]}
    secs = {s["id"]: s for s in script["sections"]}
    cast = {c["puppet"]: P.load_puppet(c["puppet"])[0] for c in script.get("cast") or []}
    where = _where(anim)
    changed = []
    for e in edits:
        sid = str(e.get("id") or "")
        if sid not in secs or sid not in where:
            raise EditError(f"Không có câu {sid!r}")
        ch = _check(e, cast)
        s = secs[sid]
        si, li = where[sid]
        ln = anim["scenes"][si]["lines"][li]
        before = json.dumps([s, ln], ensure_ascii=False, sort_keys=True)
        who = ch.get("who", s["who"])
        meta = cast[who]
        for key, have, label in (("emotion", "expressions", "biểu cảm"), ("pose", "poses", "tư thế")):
            if ch.get(key) and ch[key] not in meta[have]:
                raise EditError(f"{sid}: {meta['name']} không có {label} {ch[key]!r}")
        if "narration" in ch and "subtitle_text" not in ch and s.get("subtitle_text") == s["narration"]:
            ch["subtitle_text"] = ch["narration"]                 # one text box: words and subtitles stay the same
        for k in ("who", "narration", "subtitle_text", "emotion", "pose"):
            if k in ch:
                s[k] = ch[k]
        if "action" in ch:
            if ch["action"]:
                s["action"] = ch["action"]
            else:
                s.pop("action", None)
        if who != old_who[sid]:                                   # the speaker moved: the right puppet says it
            pids = [c["puppet"] for c in anim["scenes"][si]["characters"]]
            if who not in pids:
                raise EditError(f"{sid}: {meta['name']} không có mặt trong cảnh {si + 1}")
            ln["who"] = pids.index(who)
        ln["text"] = s.get("subtitle_text") or s["narration"]
        ln["pose"], ln["expression"] = s.get("pose"), s.get("emotion")
        if s.get("action"):
            ln["action"] = s["action"]
        else:
            ln.pop("action", None)
        if json.dumps([s, ln], ensure_ascii=False, sort_keys=True) != before:
            changed.append(sid)
    if not changed:
        return {"changed": [], "voices": [], "reset": [], "page": False, "qa": None}
    from libs.contracts import schemas
    schemas.validate("script", script)
    schemas.validate("animation", anim)
    pq = ports.qa().animation_plan_review(anim, script, load_json(d / "brief.json"), d)
    if not pq["passed"]:
        raise EditError("Phân cảnh sau khi sửa còn lỗi: " + "; ".join(i["message"] for i in pq["issues"] if i["level"] == "BLOCK")[:400])
    # keep both files as versions, write them, approve them (a person edited), later steps → "chưa làm"
    orch = ports.orchestrator()
    orch.invalidate_before_change(job, "script", by=by, note="sửa câu thoại (tab Hoạt hình)", files=["script.json"])
    orch.invalidate_before_change(job, "animation_plan", by=by, note="sửa câu thoại (tab Hoạt hình)", files=["animation.json"])
    save_json(d / "script.json", script)
    try:
        orch.job_fill(job, plan_mode="if_matches")                # new words → new estimated timings
    except (SystemExit, ValueError, KeyError):
        pass
    orch.checkpoint_write(job, "script", "completed", artifacts={"script": "script.json"}, gated=True, human_approved=True,
                     feedback=f"sửa câu {', '.join(changed)} ({by})")
    r1 = orch.invalidate_after_change(job, "script", "text", by=by, old=old_script)
    save_json(d / "animation.json", anim)
    orch.checkpoint_write(job, "animation_plan", "completed", artifacts={"animation": "animation.json"}, gated=True, human_approved=True,
                     feedback=f"sửa câu {', '.join(changed)} ({by})")
    r2 = orch.invalidate_after_change(job, "animation_plan", by=by)
    reset = list(dict.fromkeys(s["stage"] for s in r1["reset"] + r2["reset"] if s["stage"] != "animation_plan"))
    import yaml
    from libs.platform import PROJECT_ROOT
    provider = (yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")).get("tts") or {}).get("provider", "vieneu")
    voices = [x["id"] for x in anim_job.plan_voices(d, provider) if x["state"] != "ok"]
    page = False
    if not voices:                                                # every voice still there: the page now, in seconds
        anim_job.compose(job)
        page = True
    qa = ports.qa().script_review(load_json(d / "script.json"), load_json(d / "brief.json"),
                load_json(d / "research_brief.json") if (d / "research_brief.json").is_file() else None)
    return {"changed": changed, "voices": voices, "reset": reset, "page": page,
            "qa": {"score": qa["score"], "passed": qa["passed"], "issues": [i["message"] for i in qa["issues"]][:12]}}
