"""tools/migrate.py — data of AI-film-studio → this studio (PLAN G7.1, ADR-0042 phương án A)."""
from __future__ import annotations

import hashlib
import json
import sqlite3
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import migrate  # noqa: E402
from services.orchestrator.repo import Store  # noqa: E402


def _tree(d: Path) -> dict[str, str]:
    return {p.relative_to(d).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(d.rglob("*")) if p.is_file()}


def _db(path: Path, jobs: list[tuple[str, str]], events: list[tuple[str | None, str, str]], tasks: list[tuple[str | None, str]]):
    """The source's studio.db (no events.msg column: it came after the baseline — ADR-0020)."""
    c = sqlite3.connect(path)
    c.executescript("""
      CREATE TABLE jobs (job_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, state TEXT NOT NULL, stage TEXT, reason TEXT,
        feedback TEXT, resume_at REAL, attempts INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL, updated REAL NOT NULL);
      CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, job_id TEXT, kind TEXT NOT NULL, detail TEXT);
      CREATE TABLE tasks (id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, title TEXT NOT NULL, params TEXT NOT NULL,
        argv TEXT NOT NULL, job_id TEXT, gpu INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL, rc INTEGER, note TEXT,
        created REAL NOT NULL, started REAL, ended REAL, resource TEXT, pid INTEGER);""")
    c.executemany("INSERT INTO jobs(job_id,user_id,state,created,updated) VALUES(?,?,?,1,1)", [(j, "U1", s) for j, s in jobs])
    c.executemany("INSERT INTO events(ts,job_id,kind,detail) VALUES(1,?,?,?)", events)
    c.executemany("INSERT INTO tasks(kind,title,params,argv,job_id,state,created) VALUES('render','t','{}',?,?,'done',1)",
                  [(argv, j) for j, argv in tasks])
    c.commit()
    c.close()


@pytest.fixture
def world(tmp_path: Path):
    src, dst = tmp_path / "AI-film-studio", tmp_path / "duti"
    sp, dp = src / "projects", dst / "projects"
    for jid, topic in (("0001", "Thức trắng"), ("0002", "Mẹo ngủ"), ("0003", "đang chạy"), ("0009", "Tập 2")):
        (sp / jid / "assets").mkdir(parents=True)
        (sp / jid / "brief.json").write_text(json.dumps(
            {"job_id": jid, "topic": topic, "out": f"projects/{jid}/final.mp4", "ratio": 0.0001, "stamp": "20260001"}),
            encoding="utf-8")
        (sp / jid / "assets" / "a.bin").write_bytes(b"\x00" + jid.encode())
    _db(sp / "studio.db", [("0001", "done"), ("0002", "failed"), ("0003", "running"), ("0009", "done")],
        [("0001", "state:done", "job 0001 xong"), ("0009", "push", "0009"), (None, "publish_tick_error", "x")],
        [("0001", '["./scripts/render.sh", "0001"]'), (None, '["./scripts/tts_test.sh"]')])
    (sp / "_tasks").mkdir()
    (sp / "_tasks" / "1.log").write_text("$ ./scripts/render.sh 0001\nok\n", encoding="utf-8")
    (sp / "_series" / "S01").mkdir(parents=True)
    (sp / "_series" / "S01" / "series.json").write_text(json.dumps({"episodes": [{"job": "0001"}, {"job": "0009"}]}), encoding="utf-8")
    (sp / "_beat" / "song1").mkdir(parents=True)
    (sp / "_beat" / "song1" / "beat.mp3").write_bytes(b"mp3")
    (sp / "_trash" / "0004-20261201").mkdir(parents=True)
    (sp / "public_url.json").write_text('{"url": "https://old"}', encoding="utf-8")
    (src / "library" / "puppets" / "truffle").mkdir(parents=True)
    (src / "library" / "puppets" / "truffle" / "puppet.json").write_text('{"voice": "Đoan Trang"}', encoding="utf-8")
    (src / "library" / "characters" / "an").mkdir(parents=True)
    (src / "library" / "characters" / "an" / "ref.png").write_bytes(b"png")
    (src / "library" / "sfx.txt").write_text("same", encoding="utf-8")

    (dp / "0001").mkdir(parents=True)                                          # this studio's own job 0001
    (dp / "0001" / "brief.json").write_text('{"job_id": "0001", "topic": "Rùa"}', encoding="utf-8")
    store = Store(dp / "studio.db")
    store.add("0001", "U9")
    (dp / "public_url.json").write_text('{"url": "https://new"}', encoding="utf-8")
    (dst / "library" / "puppets" / "truffle").mkdir(parents=True)
    (dst / "library" / "puppets" / "truffle" / "puppet.json").write_text('{"voice": "Trúc Ly"}', encoding="utf-8")
    (dst / "library" / "sfx.txt").write_text("same", encoding="utf-8")
    return src, dp, dst / "library"


def test_rewrite_touches_whole_job_numbers_only():
    text = '{"job": "0008", "p": "projects/0008/x.json", "log": "0008.log", "n": 0.0008, "t": "20260008", "h": "a0008"}'
    out, n = migrate.rewrite(text, {"0008": "0040", "0009": "0009"})
    assert n == 3 and out == text.replace('"0008"', '"0040"').replace("/0008/", "/0040/").replace('"0008.log"', '"0040.log"')


def test_dry_run_plans_and_writes_nothing(world, capsys):
    src, dp, lib = world
    before_src, before_dst = _tree(src), _tree(dp.parent)
    assert migrate.main([str(src), "--target-projects", str(dp), "--target-library", str(lib), "--json"]) == 0
    s = json.loads(capsys.readouterr().out)
    # own 0001 wins; 0002 / 0009 keep their numbers; 0001 of the source gets the next free one after them; 0003 runs
    assert s["copy_jobs"] == {"0002": "0002", "0009": "0009", "0001": "0010"} and s["renumbered"] == {"0001": "0010"}
    assert s["not_finished"] == ["0003"]
    assert s["conflicts_kept_here"] == ["library/puppets/truffle/puppet.json"]
    assert s["files_new"] == 3 and s["files_same"] == 1                  # ref.png, series.json, beat.mp3 · sfx.txt
    assert "_trash" in s["never_copied"] and "public_url.json" in s["never_copied"]
    assert _tree(src) == before_src and _tree(dp.parent) == before_dst


def test_apply_copies_renumbers_everywhere_and_a_second_run_changes_nothing(world, capsys):
    src, dp, lib = world
    before_src = _tree(src)
    args = [str(src), "--target-projects", str(dp), "--target-library", str(lib), "--apply", "--json"]
    assert migrate.main(args) == 0
    capsys.readouterr()
    assert _tree(src) == before_src                                       # the source is only read

    assert json.loads((dp / "0001" / "brief.json").read_text(encoding="utf-8"))["topic"] == "Rùa"    # own job untouched
    b = json.loads((dp / "0010" / "brief.json").read_text(encoding="utf-8"))
    assert b == {"job_id": "0010", "topic": "Thức trắng", "out": "projects/0010/final.mp4", "ratio": 0.0001, "stamp": "20260001"}
    assert (dp / "0010" / "assets" / "a.bin").read_bytes() == b"\x000001"                    # binary as it is
    assert json.loads((dp / "0002" / "brief.json").read_text(encoding="utf-8"))["job_id"] == "0002"
    assert not (dp / "0003").exists() and not (dp / "_trash").exists()
    assert json.loads((dp / "public_url.json").read_text(encoding="utf-8"))["url"] == "https://new"
    assert json.loads((dp / "_series" / "S01" / "series.json").read_text(encoding="utf-8")) == \
        {"episodes": [{"job": "0010"}, {"job": "0009"}]}
    assert (dp / "_beat" / "song1" / "beat.mp3").read_bytes() == b"mp3"
    assert (lib / "characters" / "an" / "ref.png").read_bytes() == b"png"
    assert json.loads((lib / "puppets" / "truffle" / "puppet.json").read_text(encoding="utf-8"))["voice"] == "Trúc Ly"

    c = sqlite3.connect(dp / "studio.db")
    jobs = dict(c.execute("SELECT job_id, user_id FROM jobs").fetchall())
    assert jobs == {"0001": "U9", "0002": "U1", "0009": "U1", "0010": "U1"}
    assert c.execute("SELECT kind, detail, msg FROM events WHERE job_id='0010'").fetchall() == [("state:done", "job 0010 xong", None)]
    assert c.execute("SELECT count(*) FROM events WHERE job_id IS NULL").fetchone()[0] == 0     # no global source noise
    (tid, argv), = c.execute("SELECT id, argv FROM tasks WHERE job_id='0010'").fetchall()
    assert json.loads(argv) == ["./scripts/render.sh", "0010"]
    assert (dp / "_tasks" / f"{tid}.log").read_text(encoding="utf-8") == "$ ./scripts/render.sh 0010\nok\n"
    c.close()

    m = json.loads((dp / "_migrate" / "map.json").read_text(encoding="utf-8"))
    assert m["jobs"] == {"0002": "0002", "0009": "0009", "0001": "0010"} and m["tasks"] == {"1": tid}
    assert list((dp / "_migrate").glob("studio-*.db")) and list((dp / "_migrate").glob("report-*.json"))

    before = _tree(dp.parent)
    assert migrate.main(args) == 0                                          # again: nothing more
    s = json.loads(capsys.readouterr().out)
    assert s["copy_jobs"] == {} and s["files_new"] == 0 and sorted(s["already_migrated"]) == ["0001", "0002", "0009"]
    changed = {k for k in set(before) | set(_tree(dp.parent)) if before.get(k) != _tree(dp.parent).get(k)}
    assert all(k.startswith("projects/_migrate/report-") for k in changed), changed


def test_refuses_when_source_and_target_are_the_same(tmp_path, capsys):
    (tmp_path / "projects").mkdir()
    assert migrate.main([str(tmp_path), "--target-projects", str(tmp_path / "projects")]) == 2
