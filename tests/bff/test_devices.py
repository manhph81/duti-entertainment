"""Phones paired by QR / code (PLAN U4): services/bff/routes/devices.py, the Bearer device token in api.make_guard, and
the Expo push of services/notify (fake Expo service — no network)."""
import json
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from libs.common import ports
from services.bff import api, remote, repo
from services.notify import expo_push
from services.notify import repo as notify_repo
from services.notify.port import NotifyAdapter
from services.notify import line_api
from services.orchestrator.runner import Runner
from services.orchestrator.store import Store

TOKEN = "t0ken"
PUSH = "ExponentPushToken[abcdefghijklmnopqrstuv]"
REMOTE = {"X-Forwarded-For": "1.2.3.4"}             # the phone, through a tunnel: never "this machine"


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_REMOTE_PASSWORD", "-".join(["pair", "test", "only"]))   # ADR-0010: pairing needs remote login
    monkeypatch.delenv("STUDIO_REMOTE_TOTP", raising=False)
    monkeypatch.setattr(remote, "get_secret", lambda k: os.environ.get(k) or None)   # conftest hides .env from remote
    store = Store(tmp_path / "studio.db")
    runner = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: None, script=lambda a, l: 0)
    app = FastAPI()
    app.include_router(api.router(store, runner, line_configured=lambda: True, token=TOKEN))
    posted: list[list[dict]] = []

    def fake_expo(messages, access_token):
        posted.append(messages)
        return {"data": [{"status": "error", "details": {"error": "DeviceNotRegistered"}} if "dead" in m["to"]
                         else {"status": "ok", "id": "x"} for m in messages]}

    adapter = NotifyAdapter(line_api.LineClient(None), expo_post=fake_expo)
    monkeypatch.setattr(ports, "notify", lambda: adapter)
    owner = TestClient(app, base_url="http://127.0.0.1:8080", headers={"X-Studio-Token": TOKEN})
    phone = TestClient(app, base_url="http://127.0.0.1:8080", headers=REMOTE)
    return SimpleNamespace(owner=owner, phone=phone, root=tmp_path, posted=posted, adapter=adapter)


def pair(env, name="iPhone của N", platform="ios"):
    p = env.owner.post("/api/devices/pair", json={"gateway": "https://studio.example.test"}).json()
    r = env.phone.post("/api/devices/claim", json={"code": p["code"], "name": name, "platform": platform})
    assert r.status_code == 200, r.text
    return p, r.json()


def bearer(tok):
    return {"Authorization": f"Bearer {tok}", **REMOTE}


def test_pair_claim_and_bearer_token(env):
    p, got = pair(env)
    assert len(p["code"]) == repo.CODE_LEN and set(p["code"]) <= set(repo.CODE_ALPHABET)
    assert p["link"] == f"duti://pair?u=https%3A%2F%2Fstudio.example.test&c={p['code']}"
    assert p["gateway"] == "https://studio.example.test" and "qr_svg" in p
    tok = got["token"]
    assert got["device"]["name"] == "iPhone của N" and got["device"]["platform"] == "ios"
    # the phone is not this machine and has no cookie: refused without the token, let in with it (also a POST: no CSRF check)
    assert env.phone.get("/api/jobs").status_code == 403
    assert env.phone.get("/api/jobs", headers=bearer(tok)).status_code == 200
    assert env.phone.get("/api/jobs", headers=bearer("nope")).status_code == 401
    # the code is single-use
    again = env.phone.post("/api/devices/claim", json={"code": p["code"], "name": "x"})
    assert again.status_code == 400
    # only hashes on disk, never the token or the code
    disk = (env.root / "_devices" / "devices.json").read_text(encoding="utf-8")
    assert tok not in disk and p["code"] not in disk
    # the list never shows a token
    listed = env.owner.get("/api/devices").json()["devices"]
    assert [d["name"] for d in listed] == ["iPhone của N"] and "token_hash" not in listed[0]


def test_code_is_case_and_dash_tolerant_and_expires(env, monkeypatch):
    p = env.owner.post("/api/devices/pair", json={}).json()
    assert p["gateway"] == "http://127.0.0.1:8080"                   # default: the address the owner opened
    typed = p["code"][:4].lower() + "-" + p["code"][4:].lower()
    assert env.phone.post("/api/devices/claim", json={"code": typed}).status_code == 200
    p2 = env.owner.post("/api/devices/pair", json={}).json()
    real = repo.time.time
    monkeypatch.setattr(repo.time, "time", lambda: real() + repo.PAIR_TTL_S + 1)
    assert env.phone.post("/api/devices/claim", json={"code": p2["code"]}).status_code == 400


def test_pair_rejects_bad_gateway_and_phones(env):
    assert env.owner.post("/api/devices/pair", json={"gateway": "javascript:alert(1)"}).status_code == 400
    assert env.phone.post("/api/devices/pair", json={}).status_code == 403            # needs the guard
    _, got = pair(env)
    assert env.phone.post("/api/devices/pair", json={}, headers=bearer(got["token"])).status_code == 403


def test_wrong_codes_are_throttled(env):
    for _ in range(10):
        assert env.phone.post("/api/devices/claim", json={"code": "AAAAAAAA"}).status_code == 400
    p = env.owner.post("/api/devices/pair", json={}).json()
    assert env.phone.post("/api/devices/claim", json={"code": p["code"]}).status_code == 429


def test_revoke_stops_the_token_and_the_push(env):
    _, got = pair(env)
    tok, dev = got["token"], got["device"]["id"]
    assert env.phone.put("/api/device/push", json={"token": PUSH}, headers=bearer(tok)).status_code == 200
    assert json.loads((env.root / "_notify" / "app_push.json").read_text())[dev]["token"] == PUSH
    assert env.owner.get("/api/devices").json()["devices"][0]["push"] is True
    assert env.owner.delete(f"/api/devices/{dev}").status_code == 200
    assert env.phone.get("/api/jobs", headers=bearer(tok)).status_code == 401
    assert notify_repo.read() == {}
    assert env.owner.delete(f"/api/devices/{dev}").status_code == 404


def test_phone_unpairs_itself_and_bad_push_token(env):
    _, got = pair(env)
    tok = got["token"]
    assert env.phone.put("/api/device/push", json={"token": "not-an-expo-token"}, headers=bearer(tok)).status_code == 400
    assert env.owner.put("/api/device/push", json={"token": PUSH}).status_code == 400   # owner is not a phone
    assert env.phone.delete("/api/device", headers=bearer(tok)).status_code == 200
    assert env.phone.get("/api/jobs", headers=bearer(tok)).status_code == 401
    assert env.owner.get("/api/devices").json()["devices"] == []


def test_push_to_phones_drops_dead_tokens(env):
    _, a = pair(env, "A")
    _, b = pair(env, "B", "android")
    env.phone.put("/api/device/push", json={"token": PUSH}, headers=bearer(a["token"]))
    env.phone.put("/api/device/push", json={"token": "ExponentPushToken[deaddeaddeaddead]"}, headers=bearer(b["token"]))
    assert env.owner.post("/api/devices/test-push").json() == {"sent": 1}
    assert sorted(m["to"] for m in env.posted[0]) == sorted([PUSH, "ExponentPushToken[deaddeaddeaddead]"])
    assert env.posted[0][0]["data"] == {"url": "/system"} and env.posted[0][0]["title"] == "Duti Studio"
    assert [v["token"] for v in notify_repo.read().values()] == [PUSH]                  # DeviceNotRegistered dropped


def test_expo_send_counts_errors_without_raising():
    def boom(messages, access_token):
        raise OSError("down")
    assert expo_push.send([PUSH], "t", "b", {}, post=boom) == (0, set())
    assert expo_push.valid_token(PUSH) and expo_push.valid_token("ExpoPushToken[abcdefghijkl]")
    assert not expo_push.valid_token("ExponentPushToken[]") and not expo_push.valid_token("x" * 30)


def test_runner_push_goes_to_phones_too(tmp_path, monkeypatch):
    """Every LINE push of a job also reaches the paired phones (first line, opens the job) — even with no LINE owner."""
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    store = Store(tmp_path / "studio.db")
    runner = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: None, script=lambda a, l: 0)
    got = []
    runner.app_push = lambda title, body, data: got.append((title, body, data)) or 1
    store.add("0007", "ui")
    runner._push({"job_id": "0007", "user_id": "ui"}, line_api.text("✅ Video xong\nxem ở link"))
    assert got == [("Job #0007", "✅ Video xong", {"url": "/videos/0007", "job_id": "0007"})]
    runner.app_push = lambda *a: 1 / 0                                   # notify broken: LINE path goes on
    runner._push({"job_id": "0007", "user_id": "ui"}, line_api.text("x"))


def test_pairing_needs_remote_login(env, monkeypatch):
    """ADR-0010: no pairing code until STUDIO_REMOTE_PASSWORD is set."""
    monkeypatch.delenv("STUDIO_REMOTE_PASSWORD")
    r = env.owner.post("/api/devices/pair", json={})
    assert r.status_code == 409 and "STUDIO_REMOTE_PASSWORD" in r.json()["detail"]
