"""ArtifactStore (ADR-0005, ADR-0021): the one way into projects/<job>/ — same layout, same 16 schemas.

  from libs.platform import artifacts
  st = artifacts.store()                       # FsArtifactStore at data_dir() (local); S3 later behind a capability
  st.read_json("0001", "script.json")          # FileNotFoundError when missing; default=… to get that instead
  st.write_json("0001", "script.json", data, schema="script")   # validated BEFORE it is written (AGENTS.md rule 7)
  st.local_path("0001", "final.mp4")           # a real file for ffmpeg / scripts/*.sh / FileResponse — counted escape

Bytes on disk are the ones save_json wrote before (indent 2, UTF-8, newline at the end): old jobs and the old ui/
read them unchanged. `root` (tests, checkpoint(root=…)) replaces data_dir(); data_dir() is read at each call because
tests point STUDIO_DATA_DIR at a temp folder.
"""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Any, Protocol

from libs.platform.platform import data_dir

_MISSING = object()


class ArtifactPathError(ValueError):
    """A job id or relative path that would leave projects/<job>/."""


class ArtifactStore(Protocol):
    def local_path(self, job: str, rel: str = "") -> Path: ...

    def exists(self, job: str, rel: str) -> bool: ...

    def read_json(self, job: str, rel: str, default: Any = _MISSING, schema: str | None = None) -> Any: ...

    def write_json(self, job: str, rel: str, data: Any, schema: str | None = None) -> None: ...

    def read_text(self, job: str, rel: str, default: Any = _MISSING) -> Any: ...

    def write_text(self, job: str, rel: str, text: str) -> None: ...

    def write_bytes(self, job: str, rel: str, data: bytes) -> None: ...

    def list(self, job: str, prefix: str = "") -> list[str]: ...

    def delete(self, job: str, rel: str) -> Path | None: ...


def _inside(p: str) -> bool:
    return not Path(p).is_absolute() and ".." not in Path(p).parts and "\\" not in p


def _check(job: str, rel: str) -> None:
    # job: "0001", or a folder of data_dir() that is versioned like a job ("_series/S01", services/creative/series.py)
    if not job or not _inside(job):
        raise ArtifactPathError(f"Invalid job id {job!r}")
    if not _inside(rel):
        raise ArtifactPathError(f"Invalid artifact path {rel!r}")


class FsArtifactStore:
    """projects/<job>/ on this machine (the folder data_dir() names, or `root`)."""

    def __init__(self, root: Path | None = None):
        self.root = Path(root) if root is not None else None

    def _base(self) -> Path:
        return self.root if self.root is not None else data_dir()

    def local_path(self, job: str, rel: str = "") -> Path:
        _check(job, rel)
        d = self._base() / job
        return d / rel if rel else d

    def exists(self, job: str, rel: str) -> bool:
        return self.local_path(job, rel).is_file()

    def read_json(self, job: str, rel: str, default: Any = _MISSING, schema: str | None = None) -> Any:
        f = self.local_path(job, rel)
        if default is not _MISSING and not f.is_file():
            return default
        data = json.loads(f.read_text(encoding="utf-8"))
        if schema:
            from libs.contracts import schemas
            schemas.validate(schema, data)
        return data

    def write_json(self, job: str, rel: str, data: Any, schema: str | None = None) -> None:
        if schema:                                   # rule 7: an invalid artifact never reaches the disk
            from libs.contracts import schemas
            schemas.validate(schema, data)
        f = self.local_path(job, rel)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    def read_text(self, job: str, rel: str, default: Any = _MISSING) -> Any:
        f = self.local_path(job, rel)
        if default is not _MISSING and not f.is_file():
            return default
        return f.read_text(encoding="utf-8")

    def write_text(self, job: str, rel: str, text: str) -> None:
        f = self.local_path(job, rel)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(text, encoding="utf-8")

    def write_bytes(self, job: str, rel: str, data: bytes) -> None:
        """A binary artifact (a picture fetched for a card — services/media/commons.py)."""
        f = self.local_path(job, rel)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_bytes(data)

    def list(self, job: str, prefix: str = "") -> list[str]:
        """Files under projects/<job>/<prefix>, as paths relative to the job folder, sorted."""
        base = self.local_path(job)
        start = self.local_path(job, prefix) if prefix else base
        if not start.is_dir():
            return []
        return sorted(p.relative_to(base).as_posix() for p in start.rglob("*") if p.is_file())

    def delete(self, job: str, rel: str) -> Path | None:
        """Never a hard delete: the file goes to <data>/_trash/<job>-<name>-<time> (like a job deleted from the UI)."""
        f = self.local_path(job, rel)
        if not f.exists():
            return None
        trash = self._base() / "_trash"
        trash.mkdir(parents=True, exist_ok=True)
        dst = trash / f"{job}-{rel.replace('/', '_')}-{time.strftime('%Y%m%d-%H%M%S')}"
        f.rename(dst)
        return dst


def store(root: Path | None = None) -> ArtifactStore:
    """The artifact store of this process (root: a test / checkpoint(root=…) folder instead of data_dir())."""
    return FsArtifactStore(root)
