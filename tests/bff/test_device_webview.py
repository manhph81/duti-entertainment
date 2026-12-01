"""ADR-0045: a paired phone's WebView trades a 60 s single-use ticket for the studio_device cookie, then opens the game
page / an episode's page with it; unpairing ends the session at once."""
import os
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from services.bff import api, remote, repo
from services.notify import line_api
from services.orchestrator.runner import Runner
from services.orchestrator.store import Store

TOKEN = "t0ken"
REMOTE = {"X-Forwarded-For": "1.2.3.4"}             # the phone, through a tunnel: never "this machine"
GAME = "/ui/duti_pain.html"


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
    app.include_router(api.ui_router())
    owner = TestClient(app, base_url="http://127.0.0.1:8080", headers={"X-Studio-Token": TOKEN})
    phone = TestClient(app, base_url="http://127.0.0.1:8080", headers=REMOTE, follow_redirects=False)
    p = owner.post("/api/devices/pair", json={}).json()
    got = phone.post("/api/devices/claim", json={"code": p["code"], "name": "A", "platform": "android"}).json()
    return SimpleNamespace(owner=owner, phone=phone, tok=got["token"], dev=got["device"]["id"])


def bearer(env):
    return {"Authorization": f"Bearer {env.tok}", **REMOTE}


def ticket(env, nxt=GAME):
    r = env.phone.post("/api/device/web-session", json={"next": nxt}, headers=bearer(env))
    assert r.status_code == 200, r.text
    return r.json()["url"]


def test_ticket_gives_a_cookie_session_once(env):
    url = ticket(env, "/api/anim/jobs/0007/page/index.html?preview=1")
    assert url.startswith("/remote/device?t=")
    r = env.phone.get(url)
    assert r.status_code == 303 and r.headers["location"] == "/api/anim/jobs/0007/page/index.html?preview=1"
    cookie = r.cookies.get(remote.DEVICE_COOKIE)
    assert cookie and "httponly" in r.headers["set-cookie"].lower() and "samesite=strict" in r.headers["set-cookie"].lower()
    # the WebView now reads /api and /ui/ with the cookie only (no Bearer, no studio token)
    env.phone.cookies.set(remote.DEVICE_COOKIE, cookie)
    assert env.phone.get("/api/jobs").status_code == 200
    assert env.phone.get("/ui").status_code in (200, 307)                 # ui_router: local_only lets it through
    # a change through the cookie must come from the studio's own pages
    assert env.phone.post("/api/devices/pair", json={}, headers={"Origin": "https://evil.example"}).status_code == 403
    # the ticket was single-use
    env.phone.cookies.clear()
    assert env.phone.get(url).status_code == 403


def test_ticket_rules(env, monkeypatch):
    # only with the Bearer token, and only for the game / an episode page
    assert env.phone.post("/api/device/web-session", json={"next": GAME}).status_code == 403
    assert env.owner.post("/api/device/web-session", json={"next": GAME}).status_code == 400          # not a phone
    for bad in ("https://evil.example/", "//evil.example", "/ui/../api/jobs", "/api/jobs", "/api/anim/jobs/0007/page/x.js"):
        assert env.phone.post("/api/device/web-session", json={"next": bad}, headers=bearer(env)).status_code == 400, bad
    url = ticket(env)
    real = repo.time.time
    monkeypatch.setattr(repo.time, "time", lambda: real() + repo.TICKET_TTL_S + 1)
    assert env.phone.get(url).status_code == 403                                                        # expired


def test_unpair_ends_the_webview_session(env):
    r = env.phone.get(ticket(env))
    env.phone.cookies.set(remote.DEVICE_COOKIE, r.cookies.get(remote.DEVICE_COOKIE))
    assert env.phone.get("/api/jobs").status_code == 200
    assert env.owner.delete(f"/api/devices/{env.dev}").status_code == 200
    assert env.phone.get("/api/jobs").status_code == 403
    # a forged / tampered cookie is nothing
    env.phone.cookies.set(remote.DEVICE_COOKIE, "d.abc.9999999999.00.ff")
    assert env.phone.get("/api/jobs").status_code == 403


def test_wrong_tickets_are_throttled(env):
    for _ in range(10):
        assert env.phone.get("/remote/device?t=nope").status_code == 403
    assert env.phone.get(ticket(env)).status_code == 429
