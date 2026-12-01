"""Backup, verify, and restore studio state (`projects/` + SQLite DBs + `library/` + `config/`, PLAN G6.4).

Hot-backups `studio.db` via `sqlite3.Connection.backup()` so an active gateway never produces a torn SQLite file.
Never archives `.env` or secret files (AGENTS.md rule 8). Every archive carries a `manifest.json` with SHA-256 digests.

Usage:
  uv run python tools/backup.py create [--out PATH] [--dry-run] [--include-logs]
  uv run python tools/backup.py verify ARCHIVE
  uv run python tools/backup.py restore ARCHIVE [--target ROOT] [--dry-run] [--force]
"""
from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import io
import json
import os
import sqlite3
import sys
import tarfile
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from libs.platform.platform import data_dir  # noqa: E402

SKIP_NAMES = {".env", ".env.local"}
SKIP_DIR_NAMES = {"__pycache__", ".git", ".venv", ".temporal", ".compose", "_tasks"}
EPHEMERAL_DATA_DIRS = {"_traces", "_logs", "_trash"}


def _sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def _is_secret_name(name: str) -> bool:
    return name in SKIP_NAMES or (name.startswith(".env.") and name != ".env.example")


def _hot_backup_sqlite(src: Path, dst: Path) -> None:
    dst.parent.mkdir(parents=True, exist_ok=True)
    with sqlite3.connect(f"file:{src}?mode=ro", uri=True, timeout=10) as src_conn, sqlite3.connect(dst) as dst_conn:
        src_conn.backup(dst_conn)


def collect_items(root: Path = ROOT, projects_dir: Path | None = None, *, include_logs: bool = False) -> list[tuple[str, Path]]:
    """Return [(archive_relpath, source_path)] covering projects/, library/, config/ (excluding secrets & SQLite WALs)."""
    pdata = Path(projects_dir) if projects_dir is not None else data_dir()
    items: list[tuple[str, Path]] = []

    def walk(base: Path, prefix: str, skip_dirs: set[str]) -> None:
        if not base.is_dir():
            return
        for p in sorted(base.rglob("*")):
            if not p.is_file():
                continue
            rel = p.relative_to(base)
            if any(part in skip_dirs for part in rel.parts[:-1]):
                continue
            if _is_secret_name(p.name) or p.name.endswith((".db-wal", ".db-shm", ".db-journal", ".lock")):
                continue
            if prefix == "projects" and rel.as_posix() == "studio.db":
                continue                              # backed up separately with sqlite3.Connection.backup()
            items.append((f"{prefix}/{rel.as_posix()}", p))

    skip_p = set(SKIP_DIR_NAMES) | (set() if include_logs else EPHEMERAL_DATA_DIRS)
    walk(pdata, "projects", skip_p)
    walk(root / "library", "library", SKIP_DIR_NAMES)
    walk(root / "config", "config", SKIP_DIR_NAMES)
    return items


def create_backup(
    out_path: Path | None = None,
    *,
    root: Path = ROOT,
    projects_dir: Path | None = None,
    dry_run: bool = False,
    include_logs: bool = False,
) -> dict:
    pdata = Path(projects_dir) if projects_dir is not None else data_dir()
    stamp = dt.datetime.now(dt.timezone.utc).strftime("%Y%m%d-%H%M%SZ")
    out_path = Path(out_path) if out_path else (root / "backups" / f"duti-backup-{stamp}.tar.gz")

    items = collect_items(root, pdata, include_logs=include_logs)
    db_file = pdata / "studio.db"
    has_db = db_file.is_file()

    if dry_run:
        files = [{"path": rel, "bytes": src.stat().st_size} for rel, src in items]
        if has_db:
            files.insert(0, {"path": "projects/studio.db", "bytes": db_file.stat().st_size, "method": "sqlite-backup"})
        return {"dry_run": True, "archive": str(out_path), "count": len(files), "files": files}

    out_path.parent.mkdir(parents=True, exist_ok=True)
    tmp_archive = out_path.with_name(f".{out_path.name}.tmp")
    manifest_files: list[dict] = []

    with tempfile.TemporaryDirectory() as tmpdir:
        db_snap: Path | None = None
        if has_db:
            db_snap = Path(tmpdir) / "studio.db"
            _hot_backup_sqlite(db_file, db_snap)

        with tarfile.open(tmp_archive, "w:gz") as tar:
            if db_snap is not None:
                tar.add(db_snap, arcname="projects/studio.db")
                manifest_files.append({
                    "path": "projects/studio.db",
                    "bytes": db_snap.stat().st_size,
                    "sha256": _sha256_file(db_snap),
                })
            for rel, src in items:
                tar.add(src, arcname=rel)
                manifest_files.append({
                    "path": rel,
                    "bytes": src.stat().st_size,
                    "sha256": _sha256_file(src),
                })

            manifest = {
                "version": 1,
                "created_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
                "count": len(manifest_files),
                "files": manifest_files,
            }
            raw_manifest = (json.dumps(manifest, ensure_ascii=False, indent=2) + "\n").encode("utf-8")
            ti = tarfile.TarInfo("manifest.json")
            ti.size = len(raw_manifest)
            tar.addfile(ti, io.BytesIO(raw_manifest))

    os.replace(tmp_archive, out_path)
    return {"dry_run": False, "archive": str(out_path), "count": len(manifest_files), "bytes": out_path.stat().st_size}


def verify_backup(archive: Path) -> dict:
    with tarfile.open(archive, "r:gz") as tar:
        try:
            mf = tar.extractfile("manifest.json")
        except KeyError as exc:
            raise ValueError("Archive missing manifest.json") from exc
        if mf is None:
            raise ValueError("manifest.json is not a regular file")
        manifest = json.loads(mf.read().decode("utf-8"))
        expected = {row["path"]: row["sha256"] for row in manifest.get("files", [])}
        seen: set[str] = set()
        for member in tar.getmembers():
            if member.name == "manifest.json" or not member.isfile():
                continue
            if member.name not in expected:
                raise ValueError(f"Unexpected file in archive: {member.name}")
            f = tar.extractfile(member)
            assert f is not None
            got = hashlib.sha256(f.read()).hexdigest()
            if got != expected[member.name]:
                raise ValueError(f"Checksum mismatch for {member.name}")
            seen.add(member.name)
        missing = sorted(set(expected) - seen)
        if missing:
            raise ValueError(f"Missing files in archive: {missing[:5]}")
        return {"ok": True, "count": len(seen), "created_utc": manifest.get("created_utc")}


def restore_backup(
    archive: Path,
    *,
    target_root: Path = ROOT,
    projects_dir: Path | None = None,
    dry_run: bool = False,
    force: bool = False,
) -> dict:
    info = verify_backup(archive)
    target_root = Path(target_root).resolve()
    pdata = (Path(projects_dir) if projects_dir is not None else target_root / "projects").resolve()

    restored: list[str] = []
    with tarfile.open(archive, "r:gz") as tar:
        for member in tar.getmembers():
            if member.name == "manifest.json" or not member.isfile():
                continue
            rel = Path(member.name)
            if rel.is_absolute() or ".." in rel.parts:
                raise ValueError(f"Unsafe archive path: {member.name}")
            if _is_secret_name(rel.name):
                continue
            if rel.parts[0] == "projects":
                dest = (pdata / Path(*rel.parts[1:])).resolve()
                base = pdata
            elif rel.parts[0] in ("library", "config"):
                dest = (target_root / rel).resolve()
                base = target_root
            else:
                raise ValueError(f"Unsupported top-level archive path: {member.name}")
            if base not in dest.parents:
                raise ValueError(f"Path escapes target: {member.name}")
            if dest.exists() and not force and not dry_run:
                raise FileExistsError(f"Target already exists (pass --force to overwrite): {dest}")
            restored.append(member.name)
            if not dry_run:
                dest.parent.mkdir(parents=True, exist_ok=True)
                src_fh = tar.extractfile(member)
                assert src_fh is not None
                tmp = dest.with_name(f".{dest.name}.restore")
                tmp.write_bytes(src_fh.read())
                os.replace(tmp, dest)
    return {"ok": True, "dry_run": dry_run, "restored": len(restored), "verified_count": info["count"]}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Duti Entertainment backup & restore (PLAN G6.4)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_create = sub.add_parser("create", help="Create a verified tar.gz backup")
    p_create.add_argument("--out", type=Path, default=None)
    p_create.add_argument("--dry-run", action="store_true")
    p_create.add_argument("--include-logs", action="store_true")

    p_verify = sub.add_parser("verify", help="Verify SHA-256 manifest of an archive")
    p_verify.add_argument("archive", type=Path)

    p_restore = sub.add_parser("restore", help="Verify and restore an archive")
    p_restore.add_argument("archive", type=Path)
    p_restore.add_argument("--target", type=Path, default=ROOT)
    p_restore.add_argument("--dry-run", action="store_true")
    p_restore.add_argument("--force", action="store_true")

    a = ap.parse_args(argv)
    if a.cmd == "create":
        res = create_backup(a.out, dry_run=a.dry_run, include_logs=a.include_logs)
    elif a.cmd == "verify":
        res = verify_backup(a.archive)
    else:
        res = restore_backup(a.archive, target_root=a.target, dry_run=a.dry_run, force=a.force)
    print(json.dumps(res, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
