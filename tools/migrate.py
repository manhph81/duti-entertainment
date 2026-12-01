"""Migrate the data of AI-film-studio (the source) into this studio (PLAN G7.1, ADR-0042 phương án A).

  uv run python tools/migrate.py <source repo>             dry-run: print the plan, write nothing
  uv run python tools/migrate.py <source repo> --apply     copy (the person runs it: GBs — AGENTS rule 3)
      [--target-projects projects] [--target-library library] [--json]

Rules (ADR-0042):
- The source is only read; files are copied (never hard-linked: this studio rewrites JSON in place).
- Jobs: a source job keeps its number unless this studio already has that number (its own jobs win); then it gets the
  next free number. projects/_migrate/map.json keeps old → new for every job copied, so a second --apply copies
  nothing again. A job whose runner row is not finished (queued, running…) is not copied.
- studio.db: the rows of a copied job (jobs, its events, its tasks) are added, job numbers / task numbers rewritten;
  the target DB is backed up first (projects/_migrate/studio-<time>.db).
- library/, _beat/, _series/, _anim/, _publish/: a file only the source has is copied; the same file is skipped; a
  file both have with different bytes keeps this studio's version and is reported.
- Never copied: _trash, _smoke, _tts_ab, _wsl_check, _cache, _logs, _traces, gateway.log, public_url.json, .env.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import re
import shutil
import sqlite3
import sys
import time
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

JOB_RE = re.compile(r"\d{4}")
FINISHED = ("done", "failed", "cancelled")
MERGED = ("_beat", "_series", "_anim", "_publish")           # file-level merge, job numbers rewritten in text
TEXT_SUFFIXES = {".json", ".jsonl", ".md", ".txt", ".yaml", ".yml", ".srt", ".vtt", ".ass", ".log", ".html", ".csv"}
NEVER = {"_trash", "_smoke", "_tts_ab", "_wsl_check", "_cache", "_logs", "_traces", "_migrate", "_tasks",
         "gateway.log", "public_url.json", "studio.db", ".env", ".gitkeep"}


@dataclass
class Plan:
    jobs: dict[str, str] = field(default_factory=dict)          # source id → target id (to copy now)
    renumbered: dict[str, str] = field(default_factory=dict)    # the ones whose number changes
    done_before: list[str] = field(default_factory=list)        # in map.json already
    unfinished: list[str] = field(default_factory=list)         # runner row not finished: not copied
    files_new: list[tuple[Path, Path]] = field(default_factory=list)    # (source file, target file)
    files_same: int = 0
    conflicts: list[str] = field(default_factory=list)          # target-relative paths kept as they are here
    bytes_needed: int = 0
    skipped_top: list[str] = field(default_factory=list)        # top-level source entries never copied


def _load(path: Path, default):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return default


def _size(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(p.stat().st_size for p in path.rglob("*") if p.is_file() and not p.is_symlink())


def rewrite(text: str, mapping: dict[str, str]) -> tuple[str, int]:
    """Every job number of `mapping` written as a whole token ("0008", /0008/, 0008.log) → its new number. Not inside a
    longer word or number (20260008, 0.0008, a0008)."""
    moved = {k: v for k, v in mapping.items() if k != v}
    if not moved:
        return text, 0
    pat = re.compile(r"(?<![\w.])(" + "|".join(map(re.escape, sorted(moved))) + r")(?!\w)")
    return pat.subn(lambda m: moved[m.group(1)], text)


def _rewritten_bytes(path: Path, mapping: dict[str, str]) -> bytes:
    data = path.read_bytes()
    if path.suffix.lower() not in TEXT_SUFFIXES:
        return data
    try:
        text = data.decode("utf-8")
    except UnicodeDecodeError:
        return data
    return rewrite(text, mapping)[0].encode("utf-8")


def _rows(db: Path, sql: str, args=()) -> list[sqlite3.Row]:
    if not db.is_file():
        return []
    c = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    c.row_factory = sqlite3.Row
    try:
        return c.execute(sql, args).fetchall()
    finally:
        c.close()


def _taken(projects: Path) -> set[int]:
    nums = {int(p.name) for p in projects.iterdir() if p.is_dir() and JOB_RE.fullmatch(p.name)} if projects.is_dir() else set()
    trash = projects / "_trash"
    if trash.is_dir():
        nums |= {int(p.name[:4]) for p in trash.iterdir() if re.match(r"\d{4}-", p.name)}
    nums |= {int(r["job_id"]) for r in _rows(projects / "studio.db", "SELECT job_id FROM jobs") if JOB_RE.fullmatch(r["job_id"])}
    return nums


def plan(source: Path, projects: Path, library: Path) -> Plan:
    sp, p = source / "projects", Plan()
    old_map: dict[str, str] = _load(projects / "_migrate" / "map.json", {}).get("jobs", {})
    states = {r["job_id"]: r["state"] for r in _rows(sp / "studio.db", "SELECT job_id, state FROM jobs")}
    src_ids = sorted(d.name for d in sp.iterdir() if d.is_dir() and JOB_RE.fullmatch(d.name))
    taken = _taken(projects) | {int(v) for v in old_map.values()}
    keep, move = [], []
    for sid in src_ids:
        if sid in old_map:
            p.done_before.append(sid)
        elif states.get(sid, "done") not in FINISHED:          # no row = a job made by commands (stage.sh): finished
            p.unfinished.append(sid)
        elif int(sid) in taken:
            move.append(sid)
        else:
            keep.append(sid)
    taken |= {int(s) for s in keep}
    nxt = max(taken | {0}) + 1
    for sid in keep:
        p.jobs[sid] = sid
    for sid in move:                                           # in source order: 0001 → first free number, …
        p.jobs[sid] = p.renumbered[sid] = f"{nxt:04d}"
        nxt += 1
    mapping = {**old_map, **p.jobs}
    p.bytes_needed = sum(_size(sp / sid) for sid in p.jobs)

    def merge(src_dir: Path, dst_dir: Path, label: str) -> None:
        if not src_dir.is_dir():
            return
        for f in sorted(src_dir.rglob("*")):
            if not f.is_file() or f.is_symlink():
                continue
            rel = f.relative_to(src_dir)
            dst = dst_dir / Path(*(rewrite(part, mapping)[0] for part in rel.parts))
            if not dst.exists():
                p.files_new.append((f, dst))
                p.bytes_needed += f.stat().st_size
            elif dst.stat().st_size == f.stat().st_size and dst.read_bytes() == f.read_bytes() \
                    or dst.read_bytes() == _rewritten_bytes(f, mapping):
                p.files_same += 1
            else:
                p.conflicts.append(f"{label}/{dst.relative_to(dst_dir).as_posix()}")

    merge(source / "library", library, "library")
    for name in MERGED:
        merge(sp / name, projects / name, f"projects/{name}")
    p.skipped_top = sorted(e.name for e in sp.iterdir()
                           if e.name in NEVER and e.name not in ("studio.db", "_tasks", ".gitkeep"))
    return p


def _copy_job(src: Path, dst: Path, mapping: dict[str, str]) -> int:
    """Copy one job folder (through a hidden temp folder, renamed at the end: a stopped run leaves no half job)."""
    tmp = dst.parent / f".migrate-{dst.name}"
    shutil.rmtree(tmp, ignore_errors=True)
    shutil.copytree(src, tmp, symlinks=True, copy_function=shutil.copy2)
    n = 0
    if src.name != dst.name:
        for f in tmp.rglob("*"):
            if f.is_file() and not f.is_symlink() and f.suffix.lower() in TEXT_SUFFIXES:
                try:
                    text, k = rewrite(f.read_text(encoding="utf-8"), mapping)
                except UnicodeDecodeError:
                    continue
                if k:
                    f.write_text(text, encoding="utf-8")
                    n += k
    tmp.rename(dst)
    return n


def _columns(c: sqlite3.Connection, table: str) -> list[str]:
    return [r[1] for r in c.execute(f"PRAGMA table_info({table})")]


def _copy_rows(source_db: Path, target_db: Path, sid: str, tid: str, mapping: dict[str, str],
               src_tasks: Path, dst_tasks: Path) -> dict[str, int]:
    """jobs + events + tasks of one job → the target DB (one transaction); task logs renamed to the new task ids."""
    if not source_db.is_file():
        return {}
    s = sqlite3.connect(f"file:{source_db}?mode=ro", uri=True)
    s.row_factory = sqlite3.Row
    t = sqlite3.connect(target_db, timeout=30)
    tasks: dict[str, int] = {}
    try:
        with t:
            if t.execute("SELECT 1 FROM jobs WHERE job_id=?", (tid,)).fetchone():
                return {}
            for table, sql in (("jobs", "SELECT * FROM jobs WHERE job_id=?"),
                               ("events", "SELECT * FROM events WHERE job_id=? ORDER BY id"),
                               ("tasks", "SELECT * FROM tasks WHERE job_id=? ORDER BY id")):
                cols = [c for c in _columns(t, table) if c != "id"]
                for row in s.execute(sql, (sid,)):
                    vals = []
                    for c in cols:
                        v = row[c] if c in row.keys() else None
                        if c == "job_id":
                            v = tid
                        elif isinstance(v, str):
                            v = rewrite(v, mapping)[0]
                        vals.append(v)
                    cur = t.execute(f"INSERT INTO {table}({','.join(cols)}) VALUES({','.join('?' * len(cols))})", vals)
                    if table == "tasks":
                        tasks[str(row["id"])] = cur.lastrowid
    finally:
        s.close()
        t.close()
    for old, new in tasks.items():
        log = src_tasks / f"{old}.log"
        if log.is_file():
            dst_tasks.mkdir(parents=True, exist_ok=True)
            (dst_tasks / f"{new}.log").write_bytes(_rewritten_bytes(log, mapping))
    return tasks


def apply(source: Path, projects: Path, library: Path, p: Plan, log=print) -> dict:
    sp = source / "projects"
    mig = projects / "_migrate"
    mig.mkdir(parents=True, exist_ok=True)
    free = shutil.disk_usage(projects).free
    if p.bytes_needed > free:
        raise SystemExit(f"✘ cần {p.bytes_needed / 1e9:.1f} GB, chỉ còn trống {free / 1e9:.1f} GB")
    stamp = time.strftime("%Y%m%d-%H%M%S")
    db = projects / "studio.db"
    if db.is_file() and p.jobs:
        sys.path.insert(0, str(ROOT / "tools"))
        from backup import _hot_backup_sqlite                    # same hot copy as tools/backup.py
        _hot_backup_sqlite(db, mig / f"studio-{stamp}.db")
    sys.path.insert(0, str(ROOT))                            # the runner's own schema (CREATE IF NOT EXISTS + columns
    from services.orchestrator.repo import Store, TaskRepo   # added later, e.g. events.msg): a fresh target works too
    Store(db)
    TaskRepo(db)
    map_file = mig / "map.json"
    saved = _load(map_file, {"jobs": {}, "tasks": {}})
    mapping = {**saved["jobs"], **p.jobs}
    out = {"jobs": {}, "rewritten": 0, "tasks": 0, "files": 0}
    for sid, tid in p.jobs.items():
        log(f"  ▶ {sid} → {tid}" if sid != tid else f"  ▶ {sid}")
        out["rewritten"] += _copy_job(sp / sid, projects / tid, mapping)
        tasks = _copy_rows(sp / "studio.db", db, sid, tid, mapping, sp / "_tasks", projects / "_tasks")
        saved["jobs"][sid] = tid
        saved["tasks"].update({k: v for k, v in tasks.items()})
        map_file.write_text(json.dumps(saved, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")   # after each job
        out["jobs"][sid] = tid
        out["tasks"] += len(tasks)
    for src, dst in p.files_new:
        if dst.exists():
            continue
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_bytes(_rewritten_bytes(src, mapping))
        shutil.copystat(src, dst)
        out["files"] += 1
    report = {"time": stamp, "source": str(source), **summary(p), "applied": out}
    (mig / f"report-{stamp}.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return report


def summary(p: Plan) -> dict:
    return {"copy_jobs": p.jobs, "renumbered": p.renumbered, "already_migrated": p.done_before,
            "not_finished": p.unfinished, "files_new": len(p.files_new), "files_same": p.files_same,
            "conflicts_kept_here": p.conflicts, "gb_needed": round(p.bytes_needed / 1e9, 2), "never_copied": p.skipped_top}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("source", type=Path, help="AI-film-studio checkout (has projects/ and library/)")
    ap.add_argument("--apply", action="store_true", help="copy (default: dry-run, write nothing)")
    ap.add_argument("--target-projects", type=Path, default=ROOT / "projects")
    ap.add_argument("--target-library", type=Path, default=ROOT / "library")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    source = a.source.expanduser().resolve()
    if not (source / "projects").is_dir():
        print(f"✘ {source}/projects không có", file=sys.stderr)
        return 2
    if source == ROOT or a.target_projects.resolve() == (source / "projects"):
        print("✘ nguồn và đích là một", file=sys.stderr)
        return 2
    a.target_projects.mkdir(parents=True, exist_ok=True)
    p = plan(source, a.target_projects, a.target_library)
    s = summary(p)
    if a.apply:
        s = apply(source, a.target_projects, a.target_library, p)
    if a.json:
        print(json.dumps(s, ensure_ascii=False))
        return 0
    print(("ĐÃ CHÉP" if a.apply else "DRY-RUN (chưa ghi gì — thêm --apply để chép)") + f" · nguồn {source}")
    print(f"  job chép: {len(p.jobs)} ({', '.join(p.jobs) or '—'})")
    for sid, tid in p.renumbered.items():
        print(f"    đổi số {sid} → {tid} (đích đã có {sid})")
    if p.done_before:
        print(f"  đã chép lần trước: {', '.join(p.done_before)}")
    if p.unfinished:
        print(f"  ⚠ chưa xong ở nguồn, không chép: {', '.join(p.unfinished)}")
    print(f"  file thư viện / _beat / _series / _anim / _publish: {len(p.files_new)} mới · {p.files_same} giống")
    for c in p.conflicts[:30]:
        print(f"    ≠ giữ bản đích: {c}")
    if len(p.conflicts) > 30:
        print(f"    … +{len(p.conflicts) - 30}")
    print(f"  dung lượng cần: {p.bytes_needed / 1e9:.2f} GB · trống: {shutil.disk_usage(a.target_projects).free / 1e9:.0f} GB")
    print(f"  không chép: {', '.join(p.skipped_top) or '—'} · .env")
    return 0


if __name__ == "__main__":
    sys.exit(main())
