"""Web UI: /ui is served locally only; JS modules parse and their pure parts behave (node, if installed)."""
import shutil
import subprocess

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from services.bff import api
from libs.platform import PROJECT_ROOT

NODE = shutil.which("node")


@pytest.fixture
def client():
    app = FastAPI()
    app.include_router(api.ui_router())
    return TestClient(app, base_url="http://127.0.0.1:8080")


def test_ui_served_locally_only(client):
    r = client.get("/ui/")
    assert r.status_code == 200 and '<script type="module" src="js/app.js" onerror="window.__bootFail()">' in r.text
    assert r.headers["cache-control"] == "no-cache" and "window.__bootFail = function" in r.text      # a module 504 → reload (≤ 2×)
    assert client.get("/ui", follow_redirects=False).status_code in (302, 307)
    root = client.get("/", follow_redirects=False)                                             # http://127.0.0.1:8080/ → UI
    assert root.status_code in (302, 307) and root.headers["location"] == "/ui/"
    via = client.get("/", headers={"X-Forwarded-For": "1.2.3.4"}, follow_redirects=False)          # via a tunnel
    assert via.status_code == 303 and via.headers["location"] == "/remote/login"                    # → login (services/bff/remote.py)
    assert client.get("/favicon.ico").status_code == 204
    assert client.get("/ui/js/app.js").headers["content-type"].startswith("text/javascript")
    far = client.get("/ui/", headers={"X-Forwarded-For": "1.2.3.4"}, follow_redirects=False)       # not the UI through a tunnel
    assert far.status_code == 303 and "app.js" not in far.text
    assert client.get("/ui/../gateway/api.py").status_code in (400, 404)
    assert client.get("/ui/js/%2e%2e/%2e%2e/.env").status_code in (400, 404)


def test_game_pages_are_sandboxed(client):
    """ui/duti_pain.html loads Tailwind / fonts from CDNs: served with CSP sandbox (opaque origin, even opened directly),
    so those scripts never get the token cookie or /api. The UI itself is not sandboxed."""
    g = client.get("/ui/duti_pain.html")
    assert g.status_code == 200 and "sandbox allow-scripts" in g.headers["content-security-policy"]
    assert "allow-same-origin" not in g.headers["content-security-policy"]
    assert "content-security-policy" not in client.get("/ui/").headers
    assert "content-security-policy" not in client.get("/ui/index.html").headers


@pytest.mark.skipif(not NODE, reason="needs node")
def test_ui_modules_parse_and_unit(tmp_path):
    # a copy beside a package.json of type "module": .js parses as ES modules on every Node (the flag
    # --experimental-default-type is gone from Node 26, ADR-0068)
    shutil.copytree(PROJECT_ROOT / "ui" / "js", tmp_path / "js")
    (tmp_path / "package.json").write_text('{"type": "module"}', encoding="utf-8")
    files = sorted((tmp_path / "js").rglob("*.js"))
    assert files
    for f in files:
        r = subprocess.run([NODE, "--check", str(f)], capture_output=True, text=True)
        assert r.returncode == 0, f"{f.name}: {r.stderr[-400:]}"
    r = subprocess.run([NODE, str(PROJECT_ROOT / "tests" / "ui" / "unit.mjs"), str(PROJECT_ROOT)], capture_output=True, text=True)
    assert r.returncode == 0 and "UI unit OK" in r.stdout, r.stderr[-600:]


@pytest.mark.skipif(not NODE, reason="needs node")
def test_vercel_proxy():
    """deploy/vercel-ui/api/proxy.js: /api + /remote only, to STUDIO_BACKEND_URL, manual redirects, cookies passed back."""
    r = subprocess.run([NODE, str(PROJECT_ROOT / "tests" / "ui" / "proxy.mjs"), str(PROJECT_ROOT)], capture_output=True, text=True)
    assert r.returncode == 0 and "proxy OK" in r.stdout, r.stderr[-600:]


def test_ui_gzip_cache_and_open_game_assets(tmp_path, monkeypatch):
    """Through a tunnel the UI was slow: text is gzipped, versioned files cached a year, media untouched; a sandboxed game
    (no cookie) loads its files without the remote login — the UI itself still needs it."""
    import gzip
    app = FastAPI()
    app.add_middleware(api.GzipText)
    app.include_router(api.ui_router())
    local = TestClient(app, base_url="http://127.0.0.1:8080")
    v = local.get("/ui/vendor/tailwindcss-play-3.4.16.js", headers={"Accept-Encoding": "gzip"})
    raw = (PROJECT_ROOT / "ui" / "vendor" / "tailwindcss-play-3.4.16.js").read_bytes()
    assert v.status_code == 200 and v.headers["content-encoding"] == "gzip" and v.content == raw          # httpx un-gzips
    assert int(v.headers["content-length"]) < len(raw) // 2 and "immutable" in v.headers["cache-control"]
    assert v.headers.get("etag", "W/").startswith("W/") and "accept-encoding" in v.headers["vary"].lower()
    plain = local.get("/ui/js/app.js", headers={"Accept-Encoding": "identity"})
    assert "content-encoding" not in plain.headers and plain.headers["cache-control"] == "no-cache"
    voice = PROJECT_ROOT / "apps" / "game" / "games" / "duti_pain" / "voice"   # ADR-0007: the game left ui/
    mp3 = next(voice.glob("*.mp3"), None) if voice.is_dir() else None
    if mp3:
        a = local.get(f"/ui/games/duti_pain/voice/{mp3.name}", headers={"Accept-Encoding": "gzip", "Range": "bytes=0-99"})
        assert a.status_code == 206 and "content-encoding" not in a.headers and len(a.content) == 100       # media: as is
        assert "immutable" in a.headers["cache-control"]
    assert api.ui_cache("vendor/lucide-0.469.0.min.js").endswith("immutable") and api.ui_cache("js/api.js") == "no-cache"
    assert api.ui_cache("games/duti_pain/voice/manifest.js") == "no-cache"
    lan = TestClient(app, base_url="http://192.168.2.137:8080")                        # a phone, no login cookie
    assert lan.get("/ui/duti_pain.html").status_code == 200 and lan.get("/ui/vendor/lucide-0.469.0.min.js").status_code == 200
    assert lan.get("/ui/", follow_redirects=False).status_code == 303 and lan.get("/ui/js/app.js", follow_redirects=False).status_code == 303
    assert lan.get("/ui/index.html", follow_redirects=False).status_code == 303                          # the UI: login
