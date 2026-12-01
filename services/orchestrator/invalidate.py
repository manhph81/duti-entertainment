"""A step changed (edited by hand, redone by a model, restored) → the steps after it become "chưa làm" (docs/STEP-EDIT-PLAN.md §3).

  before_change(job, stage, by)  → call BEFORE the step's files are overwritten: opens a draft on a released job
                                    (releases.py) and keeps the current files as a version (versions.py)
  impact(job, stage, change)     → what would become "chưa làm" + which media would be made again (for the confirm box)
  after_change(job, stage, …)    → apply it: later checkpoints → checkpoint.reset(), stale media → versions/ (moved),
                                    so assets.sh / render.sh make them again

change = "structure" (default) or "text": a script edited WITHOUT adding / removing / reordering sections keeps the scene
plan and the images — only the voice, edit, render and caption are redone (decision 3, 2026-11-22).
"""

from __future__ import annotations

import json

from services.orchestrator import checkpoint, releases, versions
from libs.platform.platform import data_dir

from libs.contracts.checkpoints import ORDER  # noqa: F401 (moved, ADR-0018)
LABEL = {"intake": "Brief", "research": "Research", "proposal": "Góc video", "script": "Kịch bản", "scene_plan": "Cảnh",
         "assets": "Giọng · ảnh · nhạc", "edit": "Dựng", "compose": "Render", "package": "Caption",
         # pipelines/animation.yaml (its "compose" is the page, "render" the video)
         "animation_plan": "Phân cảnh", "voices": "Giọng nhân vật", "render": "Render",
         # pipelines/story-dub.yaml (ADR-0059)
         "source": "Video đã tách lời", "lines": "Chia câu", "align": "Căn chữ"}
# media of LATER steps that a change of a step makes stale (moved to versions/ so assets.sh / render.sh redo them);
# a step's own output is overwritten by its own redo, so it is not listed
_VIDEO = ["final.mp4", "preview.mp4"]
_ALL = ["assets/voice", "assets/images", "assets/contact_sheet.jpg", *_VIDEO]
STALE = {"intake": _ALL, "research": _ALL, "proposal": _ALL, "script": _ALL,
         "script:text": ["assets/voice", "assets/contact_sheet.jpg", *_VIDEO],        # same sections: images stay
         "scene_plan": ["assets/images", "assets/contact_sheet.jpg", *_VIDEO],        # voice stays
         "scene_plan:motion": _VIDEO,                       # only description / camera / motion / words: images stay
         "assets": _VIDEO, "edit": _VIDEO, "compose": [], "package": []}
# a cartoon job: voices = assets/voice, the page = build/anim, the video = final.mp4
_ANIM_ALL = ["assets/voice", "build/anim", "final.mp4", "render_report.json"]
STALE_ANIM = {"intake": _ANIM_ALL, "research": _ANIM_ALL, "proposal": _ANIM_ALL, "script": _ANIM_ALL,
              "script:text": _ANIM_ALL, "animation_plan": ["build/anim", "final.mp4", "render_report.json"],
              "voices": ["build/anim", "final.mp4", "render_report.json"], "compose": ["final.mp4", "render_report.json"],
              "render": [], "package": []}
# a story-dub job (ADR-0059): the source = assets/source, the lines = script.json, then voice → words → video
_DUB_AFTER_LINES = ["assets/voice", "build/dub", "final.mp4", "render_report.json"]
STALE_DUB = {"source": ["build/dub", "final.mp4", "render_report.json"],    # another video: lines + voice stay
             "lines": _DUB_AFTER_LINES, "voices": ["build/dub", "final.mp4", "render_report.json"],
             "align": ["build/dub", "final.mp4", "render_report.json"], "render": [], "package": []}
# a music-lyric job (ADR-0065): source → align → render → package
STALE_MUSIC_LYRIC = {"source": ["assets/voice", "build/lyric", "final.mp4", "render_report.json"],
                     "align": ["build/lyric", "final.mp4", "render_report.json"], "render": [], "package": []}
STALE_BY_PIPELINE = {"animation": STALE_ANIM, "story-dub": STALE_DUB, "music-lyric": STALE_MUSIC_LYRIC}


def order(job: str | None = None) -> list[str]:
    """The stages of the job's own pipeline (shorts-viral: ORDER; animation: pipelines/animation.yaml)."""
    if not job:
        return ORDER
    from libs.contracts import pipeline as jobcli                        # read side (ADR-0018)
    return ORDER if jobcli.pipeline_name(job) == "shorts-viral" else jobcli.stage_names(job)


def _anim(job: str | None) -> bool:
    return order(job) is not ORDER


def downstream(stage: str, change: str = "structure", job: str | None = None) -> list[str]:
    steps = order(job)
    after = steps[steps.index(stage) + 1:]
    if stage == "script" and change == "text":
        after = [s for s in after if s != "scene_plan"]
    if stage == "scene_plan" and change == "motion":         # nothing to draw again: the assets stay complete
        after = [s for s in after if s != "assets"]
    if stage == "source" and "lines" in after:               # story-dub (ADR-0059): another video, same story read
        after = [s for s in after if s not in ("lines", "voices", "align")]
    return after


def stale_media(stage: str, change: str = "structure", job: str | None = None) -> list[str]:
    from libs.contracts import pipeline as jobcli                        # read side (ADR-0018)
    table = STALE_BY_PIPELINE.get(jobcli.pipeline_name(job), STALE_ANIM) if _anim(job) else STALE
    return list(table.get(f"{stage}:{change}") or table.get(stage, []))


def voice_changes(old: dict | None, new: dict | None) -> list[str]:
    """Section ids (of the new script) whose spoken words differ from the old script — only these are read again."""
    before = {x.get("id"): (x.get("narration") or "").strip() for x in ((old or {}).get("sections") or [])}
    return [x.get("id") for x in ((new or {}).get("sections") or []) if before.get(x.get("id")) != (x.get("narration") or "").strip()]


def image_changes(old: dict | None, new: dict | None) -> list[str]:
    """AI-image scenes (of the new plan) that need a new picture: new scene, or prompt / visual type / reused picture
    (same_image_as, ADR-0050) changed. A scene reusing a changed source is refreshed by images.py with the source."""
    pic = lambda x: (x.get("visual_type"), (x.get("prompt") or "").strip(), x.get("same_image_as"))   # noqa: E731
    before = {x.get("id"): pic(x) for x in ((old or {}).get("scenes") or [])}
    return [x.get("id") for x in ((new or {}).get("scenes") or []) if x.get("visual_type") == "ai_image"
            and before.get(x.get("id")) != pic(x)]


def classify(job: str, stage: str, old: dict | None, new: dict | None) -> str:
    """script: 'text' = same sections in the same order (only words changed). scene_plan: 'motion' = same scenes, types
    and prompts (only description / camera / motion / highlight words). Otherwise 'structure'."""
    if not old or not new:
        return "structure"
    if stage in ("script", "lines"):                  # lines: a story-dub's script.json (ADR-0059)
        ids = lambda s: [x.get("id") for x in (s.get("sections") or [])]   # noqa: E731
        return "text" if ids(old) == ids(new) else "structure"
    if stage == "scene_plan":
        key = lambda p: [(x.get("id"), x.get("visual_type"), (x.get("prompt") or "").strip(), x.get("same_image_as"))   # noqa: E731
                         for x in (p.get("scenes") or [])]
        return "motion" if key(old) == key(new) else "structure"
    return "structure"


def impact(job: str, stage: str, change: str = "structure", old: dict | None = None, new: dict | None = None) -> dict:
    """old / new: the step's artifact before / after (a script edited by hand) — makes the voice part exact."""
    jdir = data_dir() / job
    steps = [{"stage": st, "label": LABEL[st], "status": (checkpoint.read(job, st) or {}).get("status")}
             for st in downstream(stage, change, job)]
    rel = releases.info(job)
    released = rel["current"] is not None or releases.all_done(job)
    return {"stage": stage, "change": change,
            "reset": [s for s in steps if s["status"]],                # steps that are done / waiting now → "chưa làm"
            "media": _media(jdir, stage, change, old, new),
            "voice_sections": voice_changes(old, new) if stage in ("script", "lines") and change == "text" and new else None,
            "image_scenes": image_changes(old, new) if stage == "scene_plan" and new else None,
            "draft": bool(released and not rel["draft"]),               # this change opens a new draft
            "draft_v": (rel["draft"] or {}).get("v") or ((max([r["v"] for r in rel["releases"]] or [1]) + 1) if released else None),
            "release": rel["current"] or (1 if released else None)}


def _media(jdir, stage: str, change: str, old: dict | None, new: dict | None) -> list[str]:
    media = stale_media(stage, change, jdir.name)
    if stage == "script" and change == "text" and new is not None:           # only the sections whose words changed
        media = [m for m in media if m != "assets/voice"] + [f"assets/voice/{sid}.wav" for sid in voice_changes(old, new)]
    if stage == "scene_plan" and change == "structure" and new is not None:    # only the scenes to draw again
        media = [m for m in media if m != "assets/images"] + [f"assets/images/{sid}.png" for sid in image_changes(old, new)]
    return [m for m in media if (jdir / m).exists()]


def before_change(job: str, stage: str, by: str = "", note: str = "", files: list[str] | None = None) -> dict:
    """Open a draft if the job is released, keep the current files of the step. → {"version": id | None, "old": artifact}.

    files: everything the caller is about to overwrite (default versions.STAGE_FILES[stage]). A restore must pass the
    restored version's own file list — e.g. assets/voice — or the current copy of those files is lost.
    """
    releases.open_draft(job, by=by)
    old = _artifact(job, stage)
    vid = versions.save(job, stage, by=by, note=note or "trước khi đổi", files=files)
    return {"version": vid, "old": old}


def after_change(job: str, stage: str, change: str = "structure", by: str = "", old: dict | None = None) -> dict:
    """The step's new output is in place: later steps → "chưa làm", their stale media → versions/.
    old = the artifact before the change (from before_change): a script text edit then moves only the changed voices."""
    report = impact(job, stage, change, old, _artifact(job, stage) if old is not None else None)
    if report["media"]:
        versions.save(job, f"_stale-{stage}", by=by, note=f"{LABEL[stage]} đổi → làm lại", files=report["media"], move=True)
    for s in report["reset"]:
        checkpoint.reset(job, s["stage"], reason=f"{LABEL[stage]} đã đổi ({by or 'sửa'})")
    if any(s["stage"] == "research" for s in report["reset"]):
        from libs.common import ports  #                                # series episode: facts come from the series pool
        report["research_from_series"] = ports.creative().series_restore_episode_research(job)
    return report


from libs.contracts.pipeline import stage_artifact as _artifact  # noqa: E402,F401  (read side, ADR-0018)


def first_open(job: str) -> str | None:
    return checkpoint.resume_point(job, order(job))
