"""Hosting + the studio machine as media worker (ADR-0014, PLAN G8.7): presence from Temporal's pollers of media-local,
capability media.local_worker, `worker_offline` (one message, quiet re-checks, the job goes on by itself), the pill API.
Scenarios: no worker · worker drops mid-way · 2 workers. The hand-off of the step itself waits for R2 (G8.5)."""
from __future__ import annotations

import json
import os
import time
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from libs.platform import capabilities, presence
from services.bff import api, remote
from services.notify import line_api
from services.orchestrator import job as jobcli, media_worker, temporal_worker
from services.orchestrator.runner import Runner
from services.orchestrator.store import Store
from services.orchestrator.workflows import QUEUE

Q = QUEUE["media_local"]


@pytest.fixture
def hosted(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("DUTI_PROFILE", "hosted")
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    store = Store(tmp_path / "studio.db")
    sent: list = []

    class FakeLine(line_api.LineClient):
        def __init__(self):
            super().__init__(None)

        def push(self, to, messages):
            sent.append(json.dumps(messages, ensure_ascii=False))
            return True

    scripts: list = []
    runner = Runner(store, FakeLine(), "https://x", "k", claude=lambda p, t: None,
                    script=lambda a, l: scripts.append(a) or 0)
    jobcli.main(["new", "Ngủ ngon mỗi tối", "--audience", "Gen Z", "--id", "0001"])
    store.add("0001", "Uowner")
    store.update("0001", state="running", stage="assets")
    return store, runner, sent, scripts


def test_queue_name_is_shared_and_presence_reads_temporal_pollers():
    assert presence.MEDIA_QUEUE == Q == "media-local"
    now = 1_000_000.0
    presence.write(Q, [{"identity": "mac-media-1", "last_seen": now - 10}, {"identity": "wsl-media-2", "last_seen": now - 300}], now=now)
    assert [w["identity"] for w in presence.online(Q, now)] == ["mac-media-1"]       # 2 workers: only the live one counts
    assert presence.online(Q, now + presence.STALE_S + 1) == []                       # the snapshot itself too old
    st = presence.status(Q, now)
    assert st["online"] and st["queue"] == Q


async def _fake_describe(req):
    assert req.task_queue.name == Q and req.task_queue_type == 2                      # activity queue
    from google.protobuf.timestamp_pb2 import Timestamp
    ts = Timestamp()
    ts.FromSeconds(1234)
    return SimpleNamespace(pollers=[SimpleNamespace(identity="mac-media-1", last_access_time=ts)])


def test_media_workers_come_from_describe_task_queue():
    import asyncio
    client = SimpleNamespace(workflow_service=SimpleNamespace(describe_task_queue=_fake_describe))
    assert asyncio.run(temporal_worker.media_workers(client, "ns")) == [{"identity": "mac-media-1", "last_seen": 1234}]


def test_no_worker_pauses_worker_offline_once_then_rechecks_quietly(hosted):
    store, runner, sent, scripts = hosted
    assert not capabilities.enabled("media.gpu_models") and not capabilities.enabled("media.local_worker")
    assert runner._assets(store.get("0001")) is False
    row = store.get("0001")
    assert row["state"] == "paused" and row["reason"] == "worker_offline" and row["resume_at"] > time.time()
    assert scripts == [] and len(sent) == 1 and "media_worker --connect" in sent[0]
    assert runner._assets(store.get("0001")) is False                                 # re-check: still nobody, no 2nd message
    assert len(sent) == 1 and store.get("0001")["reason"] == "worker_offline"


def test_worker_online_then_dropping_mid_way(hosted):
    store, runner, sent, scripts = hosted
    presence.write(Q, [{"identity": "mac-media-1", "last_seen": time.time()}])
    assert capabilities.enabled("media.local_worker")
    assert runner._assets(store.get("0001")) is False                                 # online: the hand-off needs R2 (G8.5)
    row = store.get("0001")
    assert row["state"] == "failed" and any("G8.5" in json.dumps(m, ensure_ascii=False) for m in store.messages(20, "0001"))
    assert scripts == []                                                               # never runs the models on hosting
    presence.write(Q, [{"identity": "mac-media-1", "last_seen": time.time() - presence.ONLINE_S - 5}])   # the machine went away
    store.update("0001", state="running", reason=None)
    assert not capabilities.enabled("media.local_worker")
    assert runner._assets(store.get("0001")) is False and store.get("0001")["reason"] == "worker_offline"


def test_on_the_studio_machine_assets_run_here_and_no_worker_is_needed(tmp_path, monkeypatch):
    monkeypatch.setenv("DUTI_PROFILE", "local")
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    assert capabilities.enabled("media.gpu_models") and not capabilities.enabled("media.local_worker")
    assert media_worker.media_ping()["capabilities"]["media.gpu_models"] is True


def test_workers_pill_api(hosted, monkeypatch):
    store, runner, _sent, _scripts = hosted
    monkeypatch.setattr(remote, "get_secret", lambda k: os.environ.get(k) or None)
    monkeypatch.setenv("STUDIO_REMOTE_PASSWORD", "mat-khau-chu-studio-dai")
    monkeypatch.setenv("STUDIO_REMOTE_TOTP", remote.new_totp_secret())
    app = FastAPI()
    app.include_router(api.router(store, runner, line_configured=lambda: True, token="tok"))
    c = TestClient(app, base_url="http://127.0.0.1:8080")
    c.cookies.set(remote.COOKIE, remote.make_cookie())
    assert c.get("/api/session").status_code == 200
    got = c.get("/api/workers").json()
    assert got == {"queue": Q, "online": False, "workers": [], "updated_at": None, "needed": True}
    presence.write(Q, [{"identity": "mac-media-1", "last_seen": time.time()}])
    got = c.get("/api/workers").json()
    assert got["online"] and got["workers"][0]["identity"] == "mac-media-1"
    assert c.get("/api/capabilities").json()["capabilities"]["media.local_worker"]["enabled"] is True
