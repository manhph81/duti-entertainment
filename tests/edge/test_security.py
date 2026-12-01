"""Security controls verification (PLAN G6.2): edge 4-group allow-list, LINE webhook, signed /media, and RPC token."""
from __future__ import annotations

import hashlib
import hmac
import json

import pytest
from fastapi.testclient import TestClient

from libs.common import media_urls, rpc
from libs.contracts.ports.catalog import CatalogPort
from services.catalog.port import CatalogAdapter
from services.edge import media, public_url


def test_public_port_allows_only_the_four_documented_route_groups(monkeypatch, tmp_path):
    """Edge allow-list (AGENTS.md / README §8 / PLAN G6.2): only LINE webhook, /media/*, /healthz, TikTok callback."""
    from fastapi import FastAPI
    from services.bff import api
    from services.notify import line_api
    from services.orchestrator.runner import Runner
    from services.orchestrator.store import Store

    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(public_url, "_ports", lambda: (8080, 8081))
    store = Store(tmp_path / "studio.db")
    runner = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: None, script=lambda a, l: 0)
    app = FastAPI()
    app.add_middleware(api.PublicPortOnly)
    app.include_router(api.router(store, runner, line_configured=lambda: True, token="t" * 24))
    app.include_router(api.ui_router())
    app.include_router(api.publish_oauth_router())
    app.get("/healthz")(lambda: {"ok": True})
    app.post("/line/webhook")(lambda: {"ok": True})
    app.get("/media/{job}/{path:path}")(lambda job, path: {"job": job, "path": path})

    # Simulate socket accepted on public port 8081
    scope_pub = lambda app_inst: TestClient(app_inst, base_url="http://127.0.0.1:8081")
    c = scope_pub(app)

    # Mock public_url.on_public_port for TestClient (whose scope['server'] uses base_url port 8081)
    assert public_url.on_public_port({"server": ("127.0.0.1", 8081)})

    # 1. Healthz (GET/HEAD allowed by PublicPortOnly; route registered as GET)
    assert c.get("/healthz").status_code == 200
    assert public_url.allowed("HEAD", "/healthz")
    assert c.post("/healthz").status_code == 404

    # 2. LINE webhook (POST only)
    assert c.post("/line/webhook").status_code == 200
    assert c.get("/line/webhook").status_code == 404

    # 3. Signed /media/* (GET/HEAD allowed by PublicPortOnly; route registered as GET)
    assert c.get("/media/0001/final.mp4").status_code == 200
    assert public_url.allowed("HEAD", "/media/0001/final.mp4")
    assert c.post("/media/0001/final.mp4").status_code == 404
    assert c.delete("/media/0001/final.mp4").status_code == 404

    # 4. TikTok OAuth redirect (GET/HEAD only)
    assert c.get("/publish/oauth/tiktok/callback").status_code in (200, 400)
    assert c.post("/publish/oauth/tiktok/callback").status_code == 404

    # Everything else on public port must be 404 (including UI, API, remote login, Facebook local OAuth)
    h = {"X-Studio-Token": "t" * 24, "Host": "localhost:8080"}
    for method, path in [
        ("GET", "/"),
        ("GET", "/ui/"),
        ("GET", "/ui-legacy/"),                         # old UI next to the Expo app (PLAN U0)
        ("GET", "/remote/login"),
        ("POST", "/remote/login"),
        ("GET", "/api/session"),
        ("GET", "/api/status"),
        ("GET", "/api/jobs"),
        ("POST", "/api/jobs"),
        ("GET", "/api/config"),
        ("GET", "/api/publish/oauth/facebook/callback"),
    ]:
        assert c.request(method, path, headers=h).status_code == 404, f"{method} {path}"


def test_webhook_rejects_bad_signature_non_owner_and_replays(tmp_path, monkeypatch):
    import base64
    from services.edge import app as appmod
    from services.notify import line_api
    from services.orchestrator.runner import Runner
    from services.orchestrator.store import Store

    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr(public_url, "_ports", lambda: (8080, 8081))
    store = Store(tmp_path / "studio.db")
    line = line_api.LineClient(None)
    runner = Runner(store, line, "https://x", "k", claude=lambda p, t: None, script=lambda a, l: 0)
    monkeypatch.setattr(appmod, "LINE_CS", "chan-secret-32chars-xxxxxxxxxxxx")
    monkeypatch.setattr(appmod, "OWNER", "Uowner1234567890")
    monkeypatch.setattr(appmod, "store", store)
    monkeypatch.setattr(appmod, "line", line)
    monkeypatch.setattr(appmod, "runner", runner)
    monkeypatch.setattr(appmod, "_SEEN", type(appmod._SEEN)())

    c = TestClient(appmod.app, base_url="http://127.0.0.1:8081")
    payload = json.dumps({
        "events": [{
            "type": "message",
            "webhookEventId": "ev-dedup-1",
            "source": {"userId": "Uowner1234567890"},
            "message": {"type": "text", "text": "status"},
        }]
    }).encode("utf-8")

    # Bad / missing signature -> 401
    assert c.post("/line/webhook", content=payload).status_code == 401
    assert c.post("/line/webhook", content=payload, headers={"X-Line-Signature": "forged"}).status_code == 401

    def sign(raw: bytes) -> str:
        mac = hmac.new(b"chan-secret-32chars-xxxxxxxxxxxx", raw, hashlib.sha256).digest()
        return base64.b64encode(mac).decode("ascii")

    # Non-owner userId -> 200 ok but ignored (logged as ignored_user)
    stranger = json.dumps({
        "events": [{"type": "message", "webhookEventId": "ev-stranger", "source": {"userId": "Uattacker"},
                    "message": {"type": "text", "text": "status"}}]
    }).encode("utf-8")
    assert c.post("/line/webhook", content=stranger, headers={"X-Line-Signature": sign(stranger)}).status_code == 200
    assert any(e["kind"] == "ignored_user" for e in appmod.store.events(limit=10))

    # Valid owner event -> processed once; redelivery with same webhookEventId -> duplicate_event
    assert c.post("/line/webhook", content=payload, headers={"X-Line-Signature": sign(payload)}).status_code == 200
    assert c.post("/line/webhook", content=payload, headers={"X-Line-Signature": sign(payload)}).status_code == 200
    assert any(e["kind"] == "duplicate_event" for e in appmod.store.events(limit=10))


def test_signed_media_blocks_expiry_tamper_and_traversal(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job_dir = tmp_path / "0001"
    job_dir.mkdir()
    (job_dir / "final.mp4").write_bytes(b"mp4data")
    (tmp_path / "outside.txt").write_text("secret", encoding="utf-8")

    secret = "media-secret"
    url = media_urls.sign("https://x.test", secret, "0001", "final.mp4", ttl_s=3600, now=1000.0)
    qs = dict(part.split("=", 1) for part in url.split("?", 1)[1].split("&"))
    assert media.resolve(secret, "0001", "final.mp4", qs["exp"], qs["sig"], now=1100.0) == (job_dir / "final.mp4").resolve()
    # Expired
    assert media.resolve(secret, "0001", "final.mp4", qs["exp"], qs["sig"], now=float(qs["exp"]) + 10) is None
    # Tampered signature / wrong secret
    assert media.resolve(secret, "0001", "final.mp4", qs["exp"], "bad") is None
    assert media.resolve("other", "0001", "final.mp4", qs["exp"], qs["sig"], now=1100.0) is None
    # Path traversal & invalid job id
    assert media.resolve(secret, "0001", "../outside.txt", qs["exp"], qs["sig"], now=1100.0) is None
    assert media.resolve(secret, "../", "outside.txt", qs["exp"], qs["sig"], now=1100.0) is None


def test_rpc_enforces_service_token_and_rejects_empty_token(tmp_path, monkeypatch):
    with pytest.raises(SystemExit):
        rpc.make_app("catalog", CatalogAdapter(), CatalogPort, token="")

    app = rpc.make_app("catalog", CatalogAdapter(), CatalogPort, token="svc-secret-xyz")
    c = TestClient(app)
    assert c.get("/healthz").status_code == 401
    assert c.get("/healthz", headers={rpc.HEADER: "wrong"}).status_code == 401
    assert c.get("/healthz", headers={rpc.HEADER: "svc-secret-xyz"}).status_code == 200
    assert c.post("/rpc/learnings_path", json={"args": {}}).status_code == 401
    assert c.post("/rpc/learnings_path", json={"args": {}}, headers={rpc.HEADER: "wrong"}).status_code == 401
    assert c.post("/rpc/no_such_method", json={"args": {}}, headers={rpc.HEADER: "svc-secret-xyz"}).status_code == 404

    # Token loaded via DUTI_SERVICE_TOKEN_FILE (compose secret, AGENTS.md rule 12)
    tok_file = tmp_path / "service_token"
    tok_file.write_text("file-token-123\n", encoding="utf-8")
    monkeypatch.delenv(rpc.TOKEN_ENV, raising=False)
    monkeypatch.setenv(f"{rpc.TOKEN_ENV}_FILE", str(tok_file))
    assert rpc.service_token() == "file-token-123"
    app_from_file = rpc.make_app("catalog", CatalogAdapter(), CatalogPort)
    assert TestClient(app_from_file).get("/healthz", headers={rpc.HEADER: "file-token-123"}).status_code == 200
    assert TestClient(app_from_file).get("/healthz", headers={rpc.HEADER: "wrong"}).status_code == 401
