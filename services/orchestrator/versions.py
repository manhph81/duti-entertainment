"""Versions of ONE step's output (docs/STEP-EDIT-PLAN.md §3.4): before a step is redone / edited, its files are copied
to projects/<job>/versions/<stage>/<id>/ (+ meta.json: when, by whom, why). Media made stale by an earlier change
(voice, images, final.mp4) are MOVED there, so the tools make them again. Nothing here is ever deleted.
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
from pathlib import Path

from libs.platform import artifacts               # folders are snapshotted: local_path (ADR-0021)

# files that belong to each step (relative to the job folder); folders are copied whole
STAGE_FILES = {
    "intake": ["brief.json"],
    "research": ["research_brief.json"],
    "proposal": ["proposal.json"],
    "script": ["script.json", "qa/script_review.json"],
    "scene_plan": ["scene_plan.json"],
    "assets": ["asset_manifest.json", "assets/contact_sheet.jpg"],
    "edit": ["edit_decisions.json"],
    "compose": ["render_report.json", "final.mp4"],
    "package": ["captions.md"],
    # story-dub (ADR-0059)
    "source": ["source.json"],
    "lines": ["script.json", "lines.json"],
    "align": ["assets/voice/words.json"],
}
from libs.contracts.versions import DIR, list_versions  # noqa: E402,F401  (read side in libs, ADR-0018)


def _copy(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    if src.is_dir():
        shutil.copytree(src, dst, dirs_exist_ok=True)
    else:
        shutil.copy2(src, dst)


def _new_id(base: Path) -> str:
    vid = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%dT%H%M%S%f")
    while (base / vid).exists():                                       # same microsecond twice (tests)
        vid += "x"
    return vid


def save(job: str, stage: str, *, by: str = "", note: str = "", files: list[str] | None = None, move: bool = False) -> str | None:
    """Copy (or move) the step's files into a new version. None when there was nothing to keep."""
    jdir = artifacts.store().local_path(job)
    rels = [r for r in (files if files is not None else STAGE_FILES.get(stage, [])) if (jdir / r).exists()]
    if not rels:
        return None
    base = jdir / DIR / stage
    vid = _new_id(base)
    for rel in rels:
        if move:
            (base / vid / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(jdir / rel), str(base / vid / rel))
        else:
            _copy(jdir / rel, base / vid / rel)
    meta = {"id": vid, "stage": stage, "at": dt.datetime.now().isoformat(timespec="seconds"), "by": by, "note": note,
            "files": rels, "moved": move}
    (base / vid / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2), encoding="utf-8")
    return vid




def path_of(job: str, stage: str, vid: str) -> Path:
    if not vid or "/" in vid or vid.startswith("."):
        raise ValueError("Phiên bản không hợp lệ")
    p = artifacts.store().local_path(job, f"{DIR}/{stage}/{vid}")
    if not (p / "meta.json").is_file():
        raise ValueError(f"Không có phiên bản {vid} của bước {stage}")
    return p


def files_of(job: str, stage: str, vid: str) -> list[str]:
    return json.loads((path_of(job, stage, vid) / "meta.json").read_text(encoding="utf-8"))["files"]


def restore(job: str, stage: str, vid: str) -> list[str]:
    """Copy a version's files back over the current ones.

    The caller saves the current state first — with files=files_of(...) so folders like assets/voice are kept too.
    A folder is copied next to its target and swapped in, so a failed copy never leaves it half-deleted.
    """
    src = path_of(job, stage, vid)
    jdir = artifacts.store().local_path(job)
    rels = files_of(job, stage, vid)
    for rel in rels:
        dst = jdir / rel
        if (src / rel).is_dir():
            tmp, old = dst.with_name(f".{dst.name}.restoring"), dst.with_name(f".{dst.name}.replaced")
            shutil.rmtree(tmp, ignore_errors=True)
            shutil.rmtree(old, ignore_errors=True)
            _copy(src / rel, tmp)
            if dst.exists():
                os.replace(dst, old)
            os.replace(tmp, dst)
            shutil.rmtree(old, ignore_errors=True)
        else:
            if dst.is_dir():                                               # a file replaces a folder of the same name
                shutil.rmtree(dst)
            _copy(src / rel, dst)
    return rels
