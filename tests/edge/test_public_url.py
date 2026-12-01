"""Public address from VS Code → Ports (services/edge/public_url.py): typed on the UI, the public port serves only the LINE
webhook / media, the LINE webhook is pointed at it through the Messaging API."""

import json

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from services.bff import api
from services.notify import line_api
from services.orchestrator.runner import Runner
from services.orchestrator.store import Store
from services.edge import public_url

TOKEN = "t" * 24
TUNNEL = "https://abc12x-8081.asse.devtunnels.ms"


def test_normalize_save_and_fallback(monkeypatch):
    for raw in ("abc12x-8081.asse.devtunnels.ms", f"{TUNNEL}/", f"{TUNNEL}/line/webhook", f"  {TUNNEL}  "):
        assert public_url.normalize(raw) == TUNNEL
    for bad in ("http://abc.devtunnels.ms", "https://a b.ms", f"{TUNNEL}/x", "https://u:p@abc.ms", "javascript:alert(1)", ""):
        with pytest.raises(ValueError):
            public_url.normalize(bad)
    assert public_url.get() == "" and public_url.source() is None and public_url.webhook_url() == ""
    monkeypatch.setattr(public_url, "get_secret", lambda k: "old.ngrok-free.app" if k == "NGROK_DOMAIN" else None)
    assert public_url.get() == "https://old.ngrok-free.app" and public_url.source() == "NGROK_DOMAIN"   # an old .env still works
    assert public_url.save(f"{TUNNEL}/line/webhook") == TUNNEL
    assert public_url.get() == TUNNEL and public_url.source() == "ui" and public_url.webhook_url() == f"{TUNNEL}/line/webhook"
    assert public_url.save("") == "https://old.ngrok-free.app"                 # cleared → back to .env


def _app(monkeypatch, tmp_path, public: bool, line=None):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    # the client below talks to ("127.0.0.1", 8080): make 8080 the public port, or not
    monkeypatch.setattr(public_url, "_ports", lambda: (9000, 8080) if public else (8080, 8081))
    store = Store(tmp_path / "studio.db")
    runner = Runner(store, line or line_api.LineClient(None), "https://x", "k", claude=lambda p, t: None, script=lambda a, l: 0)
    app = FastAPI()
    app.add_middleware(api.PublicPortOnly)
    app.include_router(api.router(store, runner, line_configured=lambda: True, token=TOKEN))
    app.include_router(api.ui_router())
    app.get("/healthz")(lambda: {"ok": True})
    app.post("/line/webhook")(lambda: {"ok": True})
    app.get("/media/{job}/{path:path}")(lambda job, path: {"job": job})
    return TestClient(app, base_url="http://127.0.0.1:8080")


def test_public_port_serves_only_webhook_and_media(monkeypatch, tmp_path):
    c = _app(monkeypatch, tmp_path, public=True)
    h = {"X-Studio-Token": TOKEN}
    assert c.get("/healthz").status_code == 200 and c.post("/line/webhook").status_code == 200
    assert c.get("/media/0001/final.mp4").status_code == 200
    # a dev tunnel: Host rewritten to localhost, connection from 127.0.0.1 — still nothing of the UI / API
    for path in ("/api/session", "/api/status", "/ui/", "/api/public-url", "/remote/login", "/"):
        assert c.get(path, headers={**h, "Host": "localhost:8080"}).status_code == 404, path
    assert c.put("/api/public-url", json={"url": TUNNEL}, headers=h).status_code == 404
    assert c.get("/line/webhook").status_code == 404 and c.post("/media/0001/x").status_code == 404
    req = type("R", (), {"scope": {"server": ("127.0.0.1", 8080)}, "headers": {"host": "localhost"}, "client": None})()
    assert not api.is_local(req)                                               # and is_local() says no on that port


class FakeLine(line_api.LineClient):
    def __init__(self):
        super().__init__("tok", dry_run=False)
        self.calls = []

    def set_webhook(self, url):
        self.calls.append(url)
        return {"ok": True, "set": True, "test": {"success": True, "status": 200}, "error": None}


def test_ui_sets_address_and_line_webhook(monkeypatch, tmp_path):
    fake = FakeLine()
    c = _app(monkeypatch, tmp_path, public=False, line=fake)
    h = {"X-Studio-Token": TOKEN}
    monkeypatch.setattr(api, "tunnel", lambda fresh=False: {"url": public_url.get() or None, "up": False})
    assert c.get("/api/public-url", headers=h).json()["url"] is None
    assert c.put("/api/public-url", json={"url": "http://evil.example"}, headers=h).status_code == 400
    r = c.put("/api/public-url", json={"url": f"{TUNNEL}/line/webhook"}, headers=h).json()
    assert r["url"] == TUNNEL and r["line"]["ok"] and fake.calls == [f"{TUNNEL}/line/webhook"]
    r = c.put("/api/public-url", json={"url": TUNNEL, "line": False}, headers=h).json()
    assert r["line"] is None and len(fake.calls) == 1                         # only save, LINE left as is
    assert public_url.get() == TUNNEL
    # media links sent on LINE follow the new address at once (no restart)
    runner = Runner(Store(tmp_path / "s2.db"), line_api.LineClient(None), "https://x", "k", claude=lambda p, t: None, script=lambda a, l: 0)
    assert runner._url("0001", "final.mp4").startswith(f"{TUNNEL}/media/0001/final.mp4?")


def test_line_client_set_webhook(monkeypatch):
    sent = []

    class Resp:
        def __init__(self, status, body):
            self.status, self.body = status, body
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return json.dumps(self.body).encode()

    def fake(req, timeout):
        sent.append((req.get_method(), req.full_url, json.loads(req.data)))
        if req.full_url.endswith("/webhook/test"):
            return Resp(200, {"success": False, "statusCode": 404, "reason": "ERROR_STATUS_CODE", "detail": "Not Found"})
        return Resp(200, {})
    monkeypatch.setattr(line_api.urllib.request, "urlopen", fake)
    r = line_api.LineClient("tok").set_webhook(f"{TUNNEL}/line/webhook")
    assert sent[0] == ("PUT", "https://api.line.me/v2/bot/channel/webhook/endpoint", {"endpoint": f"{TUNNEL}/line/webhook"})
    assert sent[1][0] == "POST" and sent[1][1].endswith("/webhook/test")
    assert r["set"] and not r["ok"] and "ERROR_STATUS_CODE" in r["error"]       # set, but LINE could not reach it
    assert not line_api.LineClient(None).set_webhook(TUNNEL)["set"]             # no token: nothing sent


def test_serve_refuses_ui_port_as_public_port():
    from services.bff import serve
    with pytest.raises(SystemExit, match="phải khác"):
        serve.main(["--port", "8080", "--public-port", "8080"])


def test_serve_exits_at_once_when_the_gateway_fails_to_start(monkeypatch):
    """2026-12-08 (Docker): "Application startup failed" while a step thread still rendered kept a process with no
    port alive — Docker never restarted it, :8080 stayed dead. A failed start ends the process at once (code 3)."""
    from services.bff import serve

    class Server:
        def __init__(self, cfg): self.started = False
        def run(self, sockets): pass
    exits = []
    monkeypatch.delenv("DUTI_LAN_LISTEN_PORT", raising=False)
    monkeypatch.setattr(serve.uvicorn, "Server", Server)
    monkeypatch.setattr(serve, "_bind", lambda port, host=serve.HOST: None)
    monkeypatch.setattr(serve, "_bind6", lambda port: None)
    monkeypatch.setattr(serve, "exit_now", exits.append)
    serve.main(["--port", "18080", "--public-port", "0"])
    assert exits == [serve.STARTUP_FAILED] == [3]
    Server.__init__ = lambda self, cfg: setattr(self, "started", True)
    serve.main(["--port", "18080", "--public-port", "0"])
    assert exits == [3]                                          # a normal stop: no forced exit


def test_line_webhook_state_and_console_link(monkeypatch):
    """LINE's side: which URL it calls + the Use webhook switch (only the console turns it on → link to the OA's page)."""
    from services.bff.api import _cache, line_console, line_webhook

    class Resp:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return json.dumps({"endpoint": f"{TUNNEL}/line/webhook", "active": False}).encode()
    seen = []
    monkeypatch.setattr(line_api.urllib.request, "urlopen", lambda req, timeout: seen.append((req.get_method(), req.full_url)) or Resp())
    assert line_api.LineClient("tok").webhook_info() == {"endpoint": f"{TUNNEL}/line/webhook", "active": False}
    assert seen == [("GET", "https://api.line.me/v2/bot/channel/webhook/endpoint")]
    assert line_api.LineClient(None).webhook_info() is None                    # no token: LINE not asked
    assert line_console({"channel_id": "2008803639"}) == "https://developers.line.biz/console/channel/2008803639/messaging-api"
    assert line_console({}) == line_console({"channel_id": "../x"}) == "https://developers.line.biz/console/"
    runner = type("R", (), {"line": line_api.LineClient("tok"), "lcfg": {"channel_id": "123"}})()
    _cache.pop("line_webhook", None)
    w = line_webhook(runner, fresh=True)
    assert not w["matches"] and not w["active"] and w["console"].endswith("/channel/123/messaging-api")   # no address saved yet
    public_url.save(TUNNEL)
    assert line_webhook(runner, fresh=True)["matches"]


def test_public_port_is_known_on_ipv6_loopback_too(monkeypatch):
    """services/bff/serve.py also listens on [::1] (a forwarder resolving localhost to IPv6): the socket's (host, port, flow,
    scope) tuple must still be recognised as the public port."""
    import socket
    from services.bff import serve
    monkeypatch.setattr(public_url, "port", lambda: 8081)
    assert public_url.on_public_port({"server": ("::1", 8081, 0, 0)}) and not public_url.on_public_port({"server": ("::1", 8080, 0, 0)})
    s = serve._bind6(0)                                          # None: no IPv6 loopback here — 127.0.0.1 alone is fine
    if s is not None:
        assert socket.has_ipv6 and s.getsockname()[0] == "::1"   # loopback only, never the LAN
        s.close()


def test_status_never_waits_for_a_stale_network_answer(monkeypatch):
    """The tunnel probe / LINE webhook info need the network (4–10 s): once known, an expired answer is returned at
    once and refreshed on a thread — the status poll of the UI does not hang."""
    import threading
    import time
    calls, gate = [], threading.Event()

    def slow():
        calls.append(1)
        if len(calls) > 1:
            gate.wait(5)
        return len(calls)
    api._cache.pop("t-bg", None)
    assert api._cached_bg("t-bg", 0.05, slow) == 1                             # first: waits for the answer
    time.sleep(0.06)
    t0 = time.monotonic()
    assert api._cached_bg("t-bg", 0.05, slow) == 1 and time.monotonic() - t0 < 0.5   # stale, at once
    assert api._cached_bg("t-bg", 0.05, slow) == 1 and len(calls) == 2         # one refresh at a time
    gate.set()
    for _ in range(50):
        if api._cache["t-bg"][1] == 2:
            break
        time.sleep(0.02)
    assert api._cache["t-bg"][1] == 2


def test_listen_on_the_lan_and_hint(monkeypatch):
    """STUDIO_LISTEN / line.listen: where the UI port listens (0.0.0.0 = LAN); a bad value stays on this machine."""
    from libs.platform import platform
    monkeypatch.delenv("STUDIO_LISTEN", raising=False)
    assert public_url.listen() == "127.0.0.1"
    for raw, want in (("0.0.0.0", "0.0.0.0"), ("192.168.2.137", "192.168.2.137"), ("0.0.0.0; rm -rf /", "127.0.0.1"),
                      ("999.1.1.1", "127.0.0.1"), ("localhost", "127.0.0.1")):
        monkeypatch.setenv("STUDIO_LISTEN", raw)
        assert public_url.listen() == want, raw
    assert platform.lan_hint(8080, "127.0.0.1") == []
    monkeypatch.setattr(platform, "lan_ips", lambda: ["192.168.2.137"])
    monkeypatch.setattr(platform, "detect", lambda *a, **k: "wsl")
    monkeypatch.setattr(platform, "own_ip", lambda: "172.30.81.25")
    monkeypatch.setattr(platform, "wsl_mirrored", lambda: False)
    nat = "\n".join(platform.lan_hint(8080, "0.0.0.0"))
    assert "http://192.168.2.137:8080/ui" in nat and "networkingMode=mirrored" in nat and "connectaddress=172.30.81.25" in nat
    monkeypatch.setattr(platform, "wsl_mirrored", lambda: True)
    assert "portproxy" not in "\n".join(platform.lan_hint(8080, "0.0.0.0"))                  # mirrored: just the URL
