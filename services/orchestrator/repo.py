"""The stores of the orchestrator (ADR-0004, ADR-0021): projects/studio.db — the only module of the service that
opens it. G4 / G5 swap these classes for Postgres-backed ones behind the same methods (hosted).

  Store (= JobRepo + EventRepo)   jobs, events — moved word for word from services/orchestrator/store.py:
  SQLite job queue for the LINE runner (projects/studio.db, gitignored with projects/).

  The pipeline's source of truth stays in checkpoints; this table only tracks the
  runner's view: who asked, whether it is queued/running/waiting/paused, resume time.
  TaskRepo                        the tasks table of services/orchestrator/tasks.py TaskManager (its SQL, moved)
"""

from __future__ import annotations

import json
import sqlite3
import time
import uuid
from contextlib import closing
from pathlib import Path

from libs.contracts import events as typed_events
from libs.platform.platform import data_dir

STATES = ("queued", "running", "waiting_user", "waiting_agent", "paused", "done", "failed", "cancelled")

SCHEMA = """
CREATE TABLE IF NOT EXISTS jobs (
  job_id TEXT PRIMARY KEY, user_id TEXT NOT NULL, state TEXT NOT NULL,
  stage TEXT, reason TEXT, feedback TEXT, resume_at REAL,
  attempts INTEGER NOT NULL DEFAULT 0, created REAL NOT NULL, updated REAL NOT NULL);
CREATE TABLE IF NOT EXISTS events (
  id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, job_id TEXT, kind TEXT NOT NULL, detail TEXT);
"""


class Store:
    def __init__(self, path: Path | None = None):
        self.path = Path(path or db_path())
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with closing(self._conn()) as c:
            c.executescript(SCHEMA)
            # ADR-0020: the typed message of each event (outbox for G4), added to databases made before G3.4
            if "msg" not in {r["name"] for r in c.execute("PRAGMA table_info(events)")}:
                c.execute("ALTER TABLE events ADD COLUMN msg TEXT")
                c.commit()

    def _conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.path, timeout=10)
        c.row_factory = sqlite3.Row
        return c

    def add(self, job_id: str, user_id: str) -> None:
        now = time.time()
        with closing(self._conn()) as c, c:
            c.execute("INSERT INTO jobs(job_id,user_id,state,created,updated) VALUES(?,?,?,?,?)",
                      (job_id, user_id, "queued", now, now))
        self.log(job_id, "created")

    def get(self, job_id: str) -> dict | None:
        with closing(self._conn()) as c:
            r = c.execute("SELECT * FROM jobs WHERE job_id=?", (job_id,)).fetchone()
        return dict(r) if r else None

    def update(self, job_id: str, **fields) -> bool:
        """Update a job row. Returns False when nothing changed.

        `cancelled` is terminal: a state change away from it is refused, so a stage that was
        still running when the user cancelled cannot revive the job when it finishes. Only `reopen` leaves it.
        """
        if "state" in fields and fields["state"] not in STATES:
            raise ValueError(f"bad state {fields['state']!r}")
        fields["updated"] = time.time()
        cols = ", ".join(f"{k}=?" for k in fields)
        sql = f"UPDATE jobs SET {cols} WHERE job_id=?"
        if "state" in fields and fields["state"] != "cancelled":
            sql += " AND state != 'cancelled'"
        with closing(self._conn()) as c, c:
            changed = c.execute(sql, (*fields.values(), job_id)).rowcount > 0
        if "state" in fields and changed:
            self.log(job_id, f"state:{fields['state']}", fields.get("reason") or fields.get("stage") or "")
        return changed

    def reopen(self, job_id: str) -> bool:
        """A person reopens a cancelled job (ADR-0067): back in the queue. False = it was not cancelled (any more)."""
        with closing(self._conn()) as c, c:
            changed = c.execute("UPDATE jobs SET state='queued', reason='manual_resume', resume_at=NULL, feedback=NULL, updated=? "
                                "WHERE job_id=? AND state='cancelled'", (time.time(), job_id)).rowcount > 0
        if changed:
            self.log(job_id, "state:queued", "manual_resume")
        return changed

    def next_runnable(self, now: float | None = None) -> dict | None:
        """Oldest queued job, or a paused job whose resume time has come."""
        jobs = self.runnable(now)
        return jobs[0] if jobs else None

    def runnable(self, now: float | None = None) -> list[dict]:
        """Every job next_runnable could return, oldest first (the runner skips the ones busy elsewhere)."""
        now = now or time.time()
        with closing(self._conn()) as c:
            rows = c.execute("SELECT * FROM jobs WHERE state='queued' OR (state='paused' AND resume_at IS NOT NULL AND resume_at<=?) "
                             "ORDER BY created", (now,)).fetchall()
        return [dict(r) for r in rows]

    def in_state(self, state: str) -> list[dict]:
        with closing(self._conn()) as c:
            rows = c.execute("SELECT * FROM jobs WHERE state=? ORDER BY created", (state,)).fetchall()
        return [dict(r) for r in rows]

    def active(self) -> list[dict]:
        with closing(self._conn()) as c:
            rows = c.execute("SELECT * FROM jobs WHERE state NOT IN ('done','failed','cancelled') ORDER BY created").fetchall()
        return [dict(r) for r in rows]

    def log(self, job_id: str | None, kind: str, detail: str = "") -> None:
        ts, detail = time.time(), detail[:2000]
        try:
            msg = json.dumps(typed_events.from_log(kind, job_id, detail, ts, uuid.uuid4().hex), ensure_ascii=False)
        except KeyError:              # a kind with no type yet: the row is still written (tests/contracts catch it)
            msg = None
        with closing(self._conn()) as c, c:
            c.execute("INSERT INTO events(ts,job_id,kind,detail,msg) VALUES(?,?,?,?,?)", (ts, job_id, kind, detail, msg))

    def all(self) -> list[dict]:
        with closing(self._conn()) as c:
            return [dict(r) for r in c.execute("SELECT * FROM jobs ORDER BY created").fetchall()]

    def delete(self, job_id: str) -> None:
        """Forget a job (web UI delete → folder moved to _trash/). Its events stay for the history."""
        with closing(self._conn()) as c, c:
            c.execute("DELETE FROM jobs WHERE job_id=?", (job_id,))
        self.log(job_id, "deleted")

    def events(self, limit: int = 100, job_id: str | None = None) -> list[dict]:
        return [{k: r[k] for k in ("id", "ts", "job_id", "kind", "detail")} for r in self._rows(limit, job_id)]   # /api/events: as before

    def messages(self, limit: int = 100, job_id: str | None = None) -> list[dict]:
        """The same events as typed messages (ADR-0020, libs/contracts/events.py), newest first."""
        return [typed_events.from_row(dict(r)) for r in self._rows(limit, job_id)]

    def _rows(self, limit: int, job_id: str | None) -> list[sqlite3.Row]:
        with closing(self._conn()) as c:
            q, args = "SELECT * FROM events", ()
            if job_id:
                q, args = q + " WHERE job_id=?", (job_id,)
            return c.execute(q + " ORDER BY id DESC LIMIT ?", (*args, int(limit))).fetchall()

    def count_today(self, kind_prefix: str, since: float) -> int:
        with closing(self._conn()) as c:
            return c.execute("SELECT COUNT(*) FROM events WHERE kind LIKE ? AND ts>=?", (kind_prefix + "%", since)).fetchone()[0]

    def has_event(self, job_id: str, kind: str) -> bool:
        with closing(self._conn()) as c:
            return c.execute("SELECT 1 FROM events WHERE job_id=? AND kind=? LIMIT 1", (job_id, kind)).fetchone() is not None


def db_path() -> Path:
    """projects/studio.db (data_dir() read at each call: tests point STUDIO_DATA_DIR at a temp folder)."""
    return data_dir() / "studio.db"


# ---------------------------------------------------------------- tasks (services/orchestrator/tasks.py)
TASKS_SCHEMA = """
CREATE TABLE IF NOT EXISTS tasks (
  id INTEGER PRIMARY KEY AUTOINCREMENT, kind TEXT NOT NULL, title TEXT NOT NULL, params TEXT NOT NULL,
  argv TEXT NOT NULL, job_id TEXT, gpu INTEGER NOT NULL DEFAULT 0, state TEXT NOT NULL, rc INTEGER,
  note TEXT, created REAL NOT NULL, started REAL, ended REAL);
"""


class TaskRepo:
    """The `tasks` table: rows as stored (params / argv JSON text); TaskManager turns them into tasks."""

    def __init__(self, db: Path | None = None):
        self.db = Path(db or db_path())
        self.db.parent.mkdir(parents=True, exist_ok=True)
        with closing(self.conn()) as c, c:
            c.executescript(TASKS_SCHEMA)
            cols = {r["name"] for r in c.execute("PRAGMA table_info(tasks)")}
            for col, typ in (("resource", "TEXT"), ("pid", "INTEGER")):      # added after the first release of the table
                if col not in cols:
                    c.execute(f"ALTER TABLE tasks ADD COLUMN {col} {typ}")

    def conn(self) -> sqlite3.Connection:
        c = sqlite3.connect(self.db, timeout=10)
        c.row_factory = sqlite3.Row
        return c

    def update(self, tid: int, **f) -> None:
        cols = ", ".join(f"{k}=?" for k in f)
        with closing(self.conn()) as c, c:
            c.execute(f"UPDATE tasks SET {cols} WHERE id=?", (*f.values(), tid))

    def row(self, tid: int) -> dict | None:
        with closing(self.conn()) as c:
            r = c.execute("SELECT * FROM tasks WHERE id=?", (tid,)).fetchone()
        return dict(r) if r else None

    def rows(self, limit: int = 50, job_id: str | None = None) -> list[dict]:
        q, args = "SELECT * FROM tasks", ()
        if job_id:
            q, args = q + " WHERE job_id=?", (job_id,)
        with closing(self.conn()) as c:
            return [dict(r) for r in c.execute(q + " ORDER BY id DESC LIMIT ?", (*args, int(limit))).fetchall()]

    def active_rows(self) -> list[dict]:
        with closing(self.conn()) as c:
            return [dict(r) for r in c.execute("SELECT * FROM tasks WHERE state IN ('queued','running') ORDER BY id").fetchall()]

    def insert(self, kind: str, title: str, params: str, argv: str, job_id: str | None, gpu: int, state: str,
               created: float, resource: str | None) -> int:
        with closing(self.conn()) as c, c:
            cur = c.execute("INSERT INTO tasks(kind,title,params,argv,job_id,gpu,state,created,resource) "
                            "VALUES(?,?,?,?,?,?,?,?,?)", (kind, title, params, argv, job_id, gpu, state, created, resource))
            return cur.lastrowid

    def running_with_pid(self) -> list[dict]:
        with closing(self.conn()) as c:
            return [dict(r) for r in c.execute("SELECT id, pid, argv FROM tasks WHERE state='running' AND pid IS NOT NULL")]

    def interrupt_all(self, ended: float) -> int:
        """Tasks left queued / running by a previous life of the gateway → interrupted."""
        with closing(self.conn()) as c, c:
            return c.execute("UPDATE tasks SET state='interrupted', ended=?, note='gateway khởi động lại' "
                             "WHERE state IN ('queued','running')", (ended,)).rowcount
