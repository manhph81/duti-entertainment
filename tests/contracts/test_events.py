"""Contract of the studio events (ADR-0020), both sides.

Producer: services/orchestrator/store.py Store.log() — every kind the code writes, in the detail format the code
writes it, gives a message valid against libs/contracts/messages/<type>.v1.schema.json.
Consumers: services/bff/api.py job_timing (JobStateChanged / ApprovalRequested) and _failure (JobFailed) read the
schema's examples and old rows (no `msg`, a database from before G3.4) the same way.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import closing

import pytest

from libs.contracts import events, messages
from services.bff import api
from services.orchestrator.store import Store

# (kind, detail) as the code writes them — services/orchestrator/{store,runner}.py, services/bff/routes, services/edge/app.py
WRITTEN = [
    ("created", ""), ("deleted", ""), ("started", ""),
    ("state:queued", ""), ("state:running", "redo"), ("state:waiting_user", "script"), ("state:waiting_agent", "research"),
    ("state:paused", "model_quota"), ("state:done", ""), ("state:failed", "qa_failed"), ("state:cancelled", ""),
    ("failed", "script|qa_failed|QA chưa đạt sau khi sửa: [BLOCK] Hook dài 7.0s; Điểm 70/100, cần ≥ 85"),
    ("failed", "scene_plan|model_quota|hết quota model x — tự chạy tiếp lúc 08:00: a|b"),
    ("stopped", "assets|cancelled|"),
    ("push", json.dumps(["text", "template"])), ("push", "lifecycle:startup"),
    ("release", "phát hành v3"),
    ("public_url", "https://example.devtunnels.ms"), ("public_url", "(xoá)"),
    ("runner_error", "Traceback …"), ("agent_lane_error", "Traceback …"), ("publish_tick_error", "Traceback …"),
    ("ignored_user", "U1234567890a"), ("duplicate_event", "01HXYZ"),
    ("agent", "feedback"), ("agent", "task stage_run"),                   # bff, MCP server (ADR-0051)
]


@pytest.fixture
def store(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    return Store(tmp_path / "studio.db")


# ---------------------------------------------------------------- producer
@pytest.mark.parametrize(("kind", "detail"), WRITTEN)
def test_every_event_the_code_writes_is_a_valid_message(store, kind, detail):
    store.log("0001" if not kind.endswith(("_error", "_user", "_event", "public_url")) else None, kind, detail)
    msg = store.messages(1)[0]
    messages.validate(msg)
    assert msg["source"] in ("orchestrator", "bff", "edge") and len(msg["id"]) == 32
    assert store.events(1)[0] == {k: store.events(1)[0][k] for k in ("id", "ts", "job_id", "kind", "detail")}   # no msg


def test_store_writes_the_message_next_to_the_row(store):
    store.log("0001", "failed", "script|qa_failed|a|b")
    with closing(sqlite3.connect(store.path)) as c:
        kind, detail, raw = c.execute("SELECT kind, detail, msg FROM events ORDER BY id DESC LIMIT 1").fetchone()
    assert (kind, detail) == ("failed", "script|qa_failed|a|b")
    assert json.loads(raw)["data"] == {"stage": "script", "reason": "qa_failed", "detail": "a|b"}


def test_an_old_database_gets_the_column_and_its_rows_read_the_same(tmp_path):
    db = tmp_path / "old.db"
    with closing(sqlite3.connect(db)) as c, c:
        c.executescript("CREATE TABLE events (id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL NOT NULL, job_id TEXT, "
                        "kind TEXT NOT NULL, detail TEXT);"
                        "INSERT INTO events(ts, job_id, kind, detail) VALUES (1000, '0001', 'state:waiting_user', 'script');")
    st = Store(db)
    msg = st.messages(1)[0]
    messages.validate(msg)
    assert (msg["type"], msg["id"], msg["data"]) == ("ApprovalRequested", "row-1", {"state": "waiting_user", "note": "script"})


def test_a_kind_without_a_type_still_writes_its_row(store):
    store.log("0001", "something_new", "x")
    assert store.events(1)[0]["kind"] == "something_new"
    with pytest.raises(KeyError):
        store.messages(1)


# ---------------------------------------------------------------- consumers (bff)
class FakeStore:
    """Only what the consumers read: the messages, newest first."""

    def __init__(self, msgs):
        self.msgs = list(msgs)

    def messages(self, limit=100, job_id=None):
        return [m for m in reversed(self.msgs) if job_id in (None, m["job_id"])][:limit]


def _at(t: float) -> str:
    return events.from_log("created", None, "", t, "x")["at"]


def test_job_timing_reads_state_changes_and_approvals():
    def ev(t, name, state):
        m = {**messages.example(name, 1), "at": _at(1000 + t), "job_id": "0042"}
        return {**m, "data": {**m["data"], "state": state}}
    msgs = [ev(1, "JobStateChanged", "running"), ev(60, "ApprovalRequested", "waiting_user"),
            ev(240, "JobStateChanged", "queued"), ev(241, "JobStateChanged", "running"), ev(900, "JobStateChanged", "done")]
    for m in msgs:
        messages.validate(m)
    t = api.job_timing(FakeStore(msgs), "0042", 1000, {"state": "done"})
    assert t == {"total_s": 900, "wait_s": 180, "work_s": 720, "done": True}


def test_failure_banner_reads_job_failed(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0001").mkdir()
    msg = messages.example("JobFailed", 1)
    f = api._failure("0001", {"state": "failed", "stage": msg["data"]["stage"], "reason": msg["data"]["reason"]}, FakeStore([msg]))
    assert f["stage"] == "script" and f["lines"] == ["[BLOCK] Hook dài 7.0s (nên ≤ 5s)", "Điểm 70/100, cần ≥ 85"]


# ---------------------------------------------------------------- the catalog
def test_every_type_has_a_schema_and_a_valid_example():
    assert sorted(events.TYPES) == sorted(n for n, _ in messages.available() if n not in messages.COMMANDS)
    for name, version in messages.available():
        if name not in messages.COMMANDS:
            messages.validate(messages.example(name, version))


def test_a_message_of_another_shape_is_refused():
    bad = {**messages.example("JobFailed", 1), "data": {"stage": "script"}}
    with pytest.raises(messages.MessageInvalid):
        messages.validate(bad)
