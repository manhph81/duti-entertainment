"""Bản phát hành / bản nháp of a job (docs/STEP-EDIT-PLAN.md §7.1).

A finished job is RELEASE v1 (video, caption, every artifact). Redoing / editing any step of it opens DRAFT v2 in the
job folder (the tools always work there); v1 was copied whole to projects/<job>/releases/v1/ first, so its video
stays playable and "Huỷ nháp" puts it back exactly. When every step of the draft is done, "Duyệt & phát hành" copies
it to releases/v2/ and v2 becomes the current release. A job that never finished has no release (and no draft).

projects/<job>/release.json = {"current": 1, "releases": [{"v", "at", "by", "note"}], "draft": {"v", "from", "at", "by"} | null}
"""

from __future__ import annotations

import datetime as dt
import json
import os
import shutil
from pathlib import Path

from services.orchestrator import checkpoint
from libs.platform.env import save_json
from libs.platform import artifacts               # folders are snapshotted: local_path (ADR-0021)

# Read side lives in libs (ADR-0018); snapshots / drafts / publishing stay here.
from libs.contracts.releases import DIR, FILE, ReleaseError, all_done, info, left, stage_names  # noqa: E402,F401
# what a release holds (relative to the job folder); folders whole, globs expanded
SNAPSHOT = ["brief.json", "research_brief.json", "proposal.json", "script.json", "scene_plan.json", "asset_manifest.json",
            "edit_decisions.json", "render_report.json", "captions.md", "final.mp4", "character.json", "engine_plan.json",
            "engines.json", "checkpoint_*.json", "line/*.txt", "assets", "qa",
            # voice.json: the chosen voice belongs to the release (discarding a draft brings the old voice back);
            # preview files: a draft's preview must not survive a discard. auto_approve.json is a run setting → not here.
            "voice.json", "preview.mp4", "render_report_preview.json"]


def _now() -> str:
    return dt.datetime.now().isoformat(timespec="seconds")


def _save(job: str, data: dict) -> None:
    f = artifacts.store().local_path(job, FILE)
    tmp = f.with_name(f".{FILE}.tmp")                            # atomic: a crash never leaves half a release.json
    save_json(tmp, {k: v for k, v in data.items() if k != "corrupt"})
    os.replace(tmp, f)


def _members(jdir: Path) -> list[Path]:
    out = []
    for pat in SNAPSHOT:
        out += sorted(jdir.glob(pat)) if "*" in pat else ([jdir / pat] if (jdir / pat).exists() else [])
    return out


def snapshot(job: str, v: int) -> Path:
    jdir = artifacts.store().local_path(job)
    dst = jdir / DIR / f"v{v}"
    if dst.exists():
        data = info(job)
        if data["corrupt"] or v in {r["v"] for r in data["releases"]}:
            raise ReleaseError(f"Bản phát hành v{v} đã có — không ghi đè ({dst})")
        shutil.rmtree(dst)                                       # left by a publish that crashed before release.json
    for src in _members(jdir):
        rel = src.relative_to(jdir)
        (dst / rel).parent.mkdir(parents=True, exist_ok=True)
        if src.is_dir():
            shutil.copytree(src, dst / rel)
        else:
            shutil.copy2(src, dst / rel)
    return dst


def _backfill(job: str, v: int) -> None:
    """A release made before a file joined SNAPSHOT (voice.json…) lacks it. Right before the first change the job
    folder IS that release, so its current copy is the right one to add."""
    jdir = artifacts.store().local_path(job)
    rdir = jdir / DIR / f"v{v}"
    if not rdir.is_dir():
        return
    for src in _members(jdir):
        rel = src.relative_to(jdir)
        if not (rdir / rel).exists():
            (rdir / rel).parent.mkdir(parents=True, exist_ok=True)
            if src.is_dir():
                shutil.copytree(src, rdir / rel)
            else:
                shutil.copy2(src, rdir / rel)


def ensure_release(job: str) -> dict:
    """A job finished before releases existed (or just now) becomes v1."""
    data = info(job)
    if data["corrupt"]:
        raise ReleaseError(f"{FILE} của job {job} hỏng — sửa tay (các bản trong {DIR}/ vẫn còn) rồi thử lại")
    if data["current"] is None and all_done(job):
        snapshot(job, 1)
        data = {"current": 1, "releases": [{"v": 1, "at": _now(), "by": "", "note": "bản xong đầu tiên"}], "draft": None}
        _save(job, data)
    return data


def open_draft(job: str, by: str = "") -> dict:
    """Before the first change to a released job: keep the release, start draft v<n+1>. No-op without a release."""
    data = ensure_release(job)
    if data["current"] is None or data["draft"]:
        return data
    _backfill(job, data["current"])
    data["draft"] = {"v": max(r["v"] for r in data["releases"]) + 1, "from": data["current"], "at": _now(), "by": by}
    _save(job, data)
    return data


def publish(job: str, by: str = "", note: str = "") -> dict:
    data = info(job)
    if not data["draft"]:
        raise ReleaseError("Không có bản nháp để phát hành")
    rest = left(job)
    if rest:
        raise ReleaseError(f"Bản nháp chưa xong: còn {', '.join(rest)}")
    v = data["draft"]["v"]
    snapshot(job, v)
    data["releases"].append({"v": v, "at": _now(), "by": by, "note": note or f"từ bản nháp (gốc v{data['draft']['from']})"})
    data["current"], data["draft"] = v, None
    _save(job, data)
    return data


def discard(job: str) -> dict:
    """Throw the draft away: the job folder becomes the current release again (the draft's files go to versions/)."""
    from services.orchestrator import versions
    data = info(job)
    if not data["draft"]:
        raise ReleaseError("Không có bản nháp để huỷ")
    jdir = artifacts.store().local_path(job)
    src = jdir / DIR / f"v{data['current']}"
    if not src.is_dir():
        raise ReleaseError(f"Không thấy bản phát hành v{data['current']} ({src})")
    keep = [str(p.relative_to(jdir)) for p in _members(jdir)]
    versions.save(job, "_draft", by="huỷ nháp", note=f"bản nháp v{data['draft']['v']} bị huỷ", files=keep, move=True)
    for item in sorted(src.rglob("*")):
        if item.is_file():
            rel = item.relative_to(src)
            (jdir / rel).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(item, jdir / rel)
    data["draft"] = None
    _save(job, data)
    return data
