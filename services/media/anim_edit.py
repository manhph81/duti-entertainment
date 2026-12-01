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
from services.media import commons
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
    ill = load_json(d / commons.FILE) if (d / commons.FILE).is_file() else {}
    return {"job": job, "title": script.get("title"), "cast": cast, "lines": lines, "steps": steps,
            "cards": cards_of(anim, ill),                                  # ADR-0053 K2: đổi / bỏ ảnh trên app
            "missing_pictures": [{k: m.get(k) for k in ("section", "subject", "reason")} for m in ill.get("missing", [])],
            "scenes": [{"background": sc.get("background"), "label": sc.get("label"), "lines": len(sc["lines"])} for sc in anim["scenes"]],
            "actions": list(P.ACTIONS), "width": anim.get("width", 1080), "height": anim.get("height", 1920),
            "page": page.is_file(), "page_v": int(page.stat().st_mtime) if page.is_file() else 0,
            "final": (d / "final.mp4").is_file()}


def cards_of(anim: dict, ill: dict) -> list[dict]:
    """Every card of the scene plan as the app shows it: where (scene, index), what (a picture + its credit, or a line of
    text) and, for a picture fetched from Commons (illustrations.json), the subject — only those can change picture."""
    by_file = {i["file"]: i for i in ill.get("items", [])}
    out = []
    for si, sc in enumerate(anim.get("scenes") or []):
        for k, cd in enumerate(sc.get("cards") or []):
            it = by_file.get(cd.get("image")) if cd.get("kind") != "note" else None
            out.append({"scene": si, "index": k, "kind": cd.get("kind") or "photo",
                        **{x: cd[x] for x in ("image", "video", "text", "caption", "credit", "source_url", "license") if cd.get(x)},
                        **({"video_s": it["video_s"]} if it and it.get("video_s") else {}),
                        **({"subject": it["subject"], "section": it["section"], "query": it["query"], "commons": True,
                            **({"by": it["by"]} if it.get("by") else {})} if it else {"commons": False})})
    return out


CARD_ACTIONS = ("other", "remove", "note")


def edit_card(job: str, edit: dict, by: str = "UI", find=None) -> dict:
    """Đổi / bỏ ảnh of one card (ADR-0053 K2 — the person checks the cards at the scene plan, before the video is built):
      other  another free Commons picture for its subject (`query` = the person's words, else the old ones)
      remove the card goes; its subject is "missing" (a person's choice: never fetched again on a redo)
      note   the card becomes a line of big text (`text`, else the subject's name)
    → like save_lines: both files kept as versions first, the scene plan approved (a person edited it), the steps after it
    "chưa làm", the page rebuilt at once when every voice is there. find: commons.another (tests pass a fake)."""
    d = _job(job)
    anim, script = load_json(d / "animation.json"), load_json(d / "script.json")
    f_ill = d / commons.FILE
    ill = load_json(f_ill) if f_ill.is_file() else {"source": "wikimedia_commons", "items": [], "missing": []}
    try:
        si, k = int(edit.get("scene")), int(edit.get("index"))
    except (TypeError, ValueError):
        raise EditError("Thiếu cảnh / thẻ") from None
    action = edit.get("action")
    if action not in CARD_ACTIONS:
        raise EditError(f"Thao tác thẻ: {' | '.join(CARD_ACTIONS)}")
    if not 0 <= si < len(anim["scenes"]) or not 0 <= k < len(anim["scenes"][si].get("cards") or []):
        raise EditError(f"Không có thẻ {k + 1} ở cảnh {si + 1}")
    cards = anim["scenes"][si]["cards"]
    card = cards[k]
    item = next((i for i in ill["items"] if i["file"] == card.get("image")), None) if card.get("kind") != "note" else None
    new_file = None
    if action == "other":
        if card.get("kind") == "note":
            raise EditError("Thẻ chữ không có ảnh để đổi")
        if not item:
            raise EditError("Ảnh của thẻ này không lấy từ Wikimedia Commons — chỉ bỏ hoặc đổi thành thẻ chữ được")
        try:
            new = (find or commons.another)(job, item, edit.get("query"), by)
        except commons.CommonsError as exc:
            raise EditError(str(exc)) from exc
        new_file = new["file"]
        ill["items"] = [new if i is item else i for i in ill["items"]]
        keep = {x: v for x, v in card.items() if x not in ("image", "video", "credit", "source_url", "license")}
        cards[k] = {**keep, "image": new["file"], **({"video": new["video"]} if new.get("video") else {}),   # K2b: a clip
                    "caption": card.get("caption") or new["caption"], "credit": new["credit"],
                    "source_url": new["source_url"], "license": new["license"]}
        what = f"đổi ảnh “{item['subject']}”"
    else:
        if action == "note":
            text = " ".join(str(edit.get("text") or (item or {}).get("subject") or card.get("caption") or card.get("text") or "").split())
            if not text or len(text) > 80:
                raise EditError("Thẻ chữ cần 1–80 ký tự")
            cards[k] = {"kind": "note", "text": text, **{x: card[x] for x in ("at", "until", "tag") if x in card}}
            what = f"thẻ {k + 1} cảnh {si + 1} → thẻ chữ “{text}”"
        else:
            del cards[k]
            what = f"bỏ thẻ {k + 1} cảnh {si + 1}"
        if not cards:
            anim["scenes"][si].pop("cards")
        if item:                                        # the subject goes to "missing", as the person's choice
            ill["items"].remove(item)
            ill["missing"].append({"section": item["section"], "subject": item["subject"], "query": item["query"],
                                   "reason": "người duyệt bỏ ảnh trên app" if action == "remove" else "người duyệt đổi thành thẻ chữ",
                                   "by": by[:40]})
    from libs.contracts import schemas
    schemas.validate("animation", anim)
    schemas.validate("illustrations", ill)
    # the scene plan QA reads illustrations.json from the job: try the new one, put the old one back on a block
    old_ill = f_ill.read_bytes() if f_ill.is_file() else None
    save_json(f_ill, ill)
    pq = ports.qa().animation_plan_review(anim, script, load_json(d / "brief.json"), d)
    if old_ill is None:
        f_ill.unlink()
    else:
        f_ill.write_bytes(old_ill)
    if not pq["passed"]:
        if new_file:
            (d / new_file).unlink(missing_ok=True)
        raise EditError("Phân cảnh sau khi sửa còn lỗi: " + "; ".join(i["message"] for i in pq["issues"] if i["level"] == "BLOCK")[:400])
    orch = ports.orchestrator()
    orch.invalidate_before_change(job, "animation_plan", by=by, note=f"{what} (tab Hoạt hình)",
                                  files=["animation.json", *([commons.FILE] if old_ill is not None else [])])
    save_json(f_ill, ill)
    save_json(d / "animation.json", anim)
    orch.checkpoint_write(job, "animation_plan", "completed", artifacts={"animation": "animation.json"}, gated=True, human_approved=True,
                          feedback=f"{what} ({by})")
    r = orch.invalidate_after_change(job, "animation_plan", by=by)
    voices, page = _page_now(job, d)
    return {"changed": what, "cards": cards_of(anim, ill), "reset": [s["stage"] for s in r["reset"]], "voices": voices, "page": page,
            "warnings": [i["message"] for i in pq["issues"] if i["level"] == "WARN"][:8]}


def _page_now(job: str, d: Path) -> tuple[list[str], bool]:
    """→ (lines still without their voice, page rebuilt): every voice there → the page now, in seconds."""
    import yaml
    from libs.platform import PROJECT_ROOT
    provider = (yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")).get("tts") or {}).get("provider", "vieneu")
    voices = [x["id"] for x in anim_job.plan_voices(d, provider) if x["state"] != "ok"]
    if voices:
        return voices, False
    anim_job.compose(job)
    return [], True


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
    voices, page = _page_now(job, d)                             # every voice still there: the page now
    qa = ports.qa().script_review(load_json(d / "script.json"), load_json(d / "brief.json"),
                load_json(d / "research_brief.json") if (d / "research_brief.json").is_file() else None)
    return {"changed": changed, "voices": voices, "reset": reset, "page": page,
            "qa": {"score": qa["score"], "passed": qa["passed"], "issues": [i["message"] for i in qa["issues"]][:12]}}
