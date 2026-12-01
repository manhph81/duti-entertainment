"""Hot backup, verification, secret exclusion, and restore (PLAN G6.4)."""
from __future__ import annotations

import json
import sqlite3
import sys
import tarfile
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import backup  # noqa: E402


def _seed_workspace(base: Path) -> tuple[Path, Path]:
    root = base / "repo"
    projects = root / "projects"
    (projects / "0001").mkdir(parents=True)
    (projects / "0001" / "brief.json").write_text('{"topic": "Test"}\n', encoding="utf-8")
    (projects / "_publish").mkdir()
    (projects / "_publish" / "accounts.json").write_text('{"youtube": true}\n', encoding="utf-8")
    (projects / "_series" / "S01").mkdir(parents=True)
    (projects / "_series" / "S01" / "series.json").write_text('{"id": "S01"}\n', encoding="utf-8")
    (projects / "_beat" / "b1").mkdir(parents=True)
    (projects / "_beat" / "b1" / "beat.json").write_text('{"id": "b1"}\n', encoding="utf-8")
    (projects / "_traces").mkdir()
    (projects / "_traces" / "2026-12-04.jsonl").write_text("{}\n", encoding="utf-8")
    (root / "library" / "channels" / "main").mkdir(parents=True)
    (root / "library" / "channels" / "main" / "channel.json").write_text('{"id": "main"}\n', encoding="utf-8")
    (root / "config").mkdir()
    (root / "config" / "studio.yaml").write_text("video:\n  fps: 30\n", encoding="utf-8")
    (root / ".env").write_text("LINE_CHANNEL_SECRET=super-secret-value\n", encoding="utf-8")
    (root / ".env.prod").write_text("TOKEN=secret\n", encoding="utf-8")

    # Active SQLite database with WAL mode to verify hot backup
    db = projects / "studio.db"
    conn = sqlite3.connect(db)
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("CREATE TABLE jobs (job_id TEXT PRIMARY KEY, state TEXT)")
    conn.execute("INSERT INTO jobs VALUES ('0001', 'done')")
    conn.commit()
    return root, conn


def test_hot_backup_verify_and_restore_excludes_secrets(tmp_path):
    root, open_conn = _seed_workspace(tmp_path)
    try:
        out = tmp_path / "out" / "bkp.tar.gz"
        dry = backup.create_backup(out, root=root, projects_dir=root / "projects", dry_run=True)
        assert dry["dry_run"] is True and not out.exists()

        res = backup.create_backup(out, root=root, projects_dir=root / "projects")
        assert res["dry_run"] is False and out.is_file() and res["count"] >= 7
    finally:
        open_conn.close()

    # Check secrets & ephemeral traces excluded
    with tarfile.open(out, "r:gz") as tar:
        names = set(tar.getnames())
    assert "projects/studio.db" in names
    assert "projects/0001/brief.json" in names
    assert "library/channels/main/channel.json" in names
    assert "config/studio.yaml" in names
    assert ".env" not in names and ".env.prod" not in names
    assert "projects/_traces/2026-12-04.jsonl" not in names

    # Verify manifest checksums
    v = backup.verify_backup(out)
    assert v["ok"] is True and v["count"] == res["count"]

    # Restore to fresh target
    restore_target = tmp_path / "restored"
    r = backup.restore_backup(out, target_root=restore_target)
    assert r["ok"] is True and r["restored"] == res["count"]
    assert json.loads((restore_target / "projects/0001/brief.json").read_text(encoding="utf-8"))["topic"] == "Test"

    # Restored SQLite DB is valid and intact
    with sqlite3.connect(restore_target / "projects/studio.db") as rc:
        row = rc.execute("SELECT state FROM jobs WHERE job_id='0001'").fetchone()
    assert row == ("done",)

    # Second restore without --force refuses overwrite
    with pytest.raises(FileExistsError):
        backup.restore_backup(out, target_root=restore_target)
    assert backup.restore_backup(out, target_root=restore_target, force=True)["ok"] is True


def test_verify_catches_tampered_archive(tmp_path):
    root, conn = _seed_workspace(tmp_path)
    out = tmp_path / "bkp.tar.gz"
    try:
        backup.create_backup(out, root=root, projects_dir=root / "projects")
    finally:
        conn.close()

    tampered = tmp_path / "tampered.tar.gz"
    with tarfile.open(out, "r:gz") as src, tarfile.open(tampered, "w:gz") as dst:
        for m in src.getmembers():
            if m.name == "config/studio.yaml":
                data = b"video:\n  fps: 99\n"
                ti = tarfile.TarInfo(m.name)
                ti.size = len(data)
                dst.addfile(ti, __import__("io").BytesIO(data))
            else:
                dst.addfile(m, src.extractfile(m) if m.isfile() else None)

    with pytest.raises(ValueError, match="Checksum mismatch"):
        backup.verify_backup(tampered)
