"""Which folder of a job is the one that gets posted (ADR-0018): the job folder, or releases/v<n>/ while a draft is open.

Moved word for word from services/publish/draft.py (AI-film-studio studio/publish/draft.py), which re-exports these
names; media reads it to keep a track's licence on the posted release.
"""

from __future__ import annotations

from pathlib import Path

from libs.contracts import releases
from libs.platform import artifacts


class DraftError(ValueError):
    """The job cannot give a post (no release, no caption…). Shown as-is."""


def source(job: str) -> tuple[int | None, Path]:
    jdir = artifacts.store().local_path(job)          # files are uploaded from it
    if not jdir.is_dir():
        raise DraftError(f"Không có job {job}")
    info = releases.info(job)
    if info["corrupt"]:
        raise DraftError(f"{releases.FILE} của job {job} hỏng — sửa tay trước khi đăng")
    cur = info["current"]
    if cur is not None and info["draft"]:
        return cur, jdir / releases.DIR / f"v{cur}"      # a draft is being edited in the job folder: post the release
    return cur, jdir
