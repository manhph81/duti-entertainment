"""The new Expo app at /ui/ next to the old ui/ at /ui-legacy/ (PLAN U0, ADR-0010 §4, ADR-0034 §6)."""
from __future__ import annotations

from pathlib import Path

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from services.bff import api

FAR = {"X-Forwarded-For": "1.2.3.4"}


def _export(root: Path) -> Path:
    """What `npx expo export -p web` (output "static") writes: one page per route + hashed bundles."""
    pages = {
        "index.html": "home", "videos/index.html": "videos list", "videos/[id].html": "video template",
        "dashboard.html": "dashboard", "beat/[id]/sing.html": "sing template", "series/[sid].html": "series template",
        "+not-found.html": "not found", "_sitemap.html": "sitemap",
    }
    for rel, body in pages.items():
        f = root / rel
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(f"<html>{body}</html>", encoding="utf-8")
    js = root / "_expo" / "static" / "js" / "web" / "entry-0123456789abcdef.js"
    js.parent.mkdir(parents=True)
    js.write_text("console.log(1)", encoding="utf-8")
    (js.parent / "[id]-481cadc65e9172481fb19e41fbee96c6.js").write_text("console.log(2)", encoding="utf-8")
    (js.parent / "+not-found-0123456789abcdef.js").write_text("console.log(3)", encoding="utf-8")
    (root / "metadata.json").write_text("{}", encoding="utf-8")
    return root


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "APP_DIST", _export(tmp_path / "dist"))
    monkeypatch.setenv("DUTI_UI_APP", "expo")
    app = FastAPI()
    app.include_router(api.ui_router())
    return TestClient(app, base_url="http://127.0.0.1:8080")


def test_default_is_the_old_ui_until_switched(tmp_path, monkeypatch):
    monkeypatch.setattr(api, "APP_DIST", _export(tmp_path / "dist"))
    monkeypatch.delenv("DUTI_UI_APP", raising=False)
    assert api.ui_app() == "legacy"
    monkeypatch.setenv("DUTI_UI_APP", "expo")
    assert api.ui_app() == "expo"
    monkeypatch.setattr(api, "APP_DIST", tmp_path / "no-export")        # switched but not built → still the old UI
    assert api.ui_app() == "legacy"


def test_pages_rendered_at_build_time_for_each_route(client):
    assert client.get("/ui/").text == "<html>home</html>"
    assert client.get("/ui/videos").text == "<html>videos list</html>"
    assert client.get("/ui/videos/").text == "<html>videos list</html>"
    assert client.get("/ui/dashboard").text == "<html>dashboard</html>"
    # dynamic routes: one template page for every id (the id is read in the client)
    assert client.get("/ui/videos/0003").text == "<html>video template</html>"
    assert client.get("/ui/series/S01").text == "<html>series template</html>"
    assert client.get("/ui/beat/b-12/sing").text == "<html>sing template</html>"
    r = client.get("/ui/nope/deeper")
    assert r.status_code == 404 and r.text == "<html>not found</html>"
    assert client.get("/ui/_sitemap").status_code == 404                 # Expo's dev sitemap is not a route
    page = client.get("/ui/videos")
    assert page.headers["cache-control"] == "no-cache" and page.headers["content-type"].startswith("text/html")


def test_bundles_are_cached_a_year_pages_are_not(client):
    js = client.get("/ui/_expo/static/js/web/entry-0123456789abcdef.js")
    assert js.status_code == 200 and js.headers["cache-control"] == "public, max-age=31536000, immutable"
    assert js.headers["content-type"].startswith("text/javascript")
    assert client.get("/ui/metadata.json").headers["cache-control"] == "no-cache"


def test_bundles_of_dynamic_routes_load(client):
    # Expo names the bundle of app/videos/[id].tsx "[id]-<hash>.js": the job page stayed blank while this was a 400
    for url in ("/ui/_expo/static/js/web/[id]-481cadc65e9172481fb19e41fbee96c6.js",
                "/ui/_expo/static/js/web/%5Bid%5D-481cadc65e9172481fb19e41fbee96c6.js",
                "/ui/_expo/static/js/web/+not-found-0123456789abcdef.js"):
        r = client.get(url)
        assert r.status_code == 200 and r.headers["cache-control"] == "public, max-age=31536000, immutable", url
    assert client.get("/ui/_expo/static/js/web/[nope]-0123456789abcdef.js").status_code == 404
    assert client.get("/ui/_expo/static/js/web/[id]/../../../../../.env.js").status_code in (400, 404)
    assert client.get("/ui/_expo/[id].js").status_code == 400                           # only under static/(js|css)/web


def test_app_is_local_only_and_paths_stay_inside_the_export(client):
    far = client.get("/ui/videos", headers=FAR, follow_redirects=False)
    assert far.status_code == 303 and far.headers["location"] == "/remote/login"
    far_js = client.get("/ui/_expo/static/js/web/entry-0123456789abcdef.js", headers=FAR, follow_redirects=False)
    assert far_js.status_code == 303
    assert client.get("/ui/../../services/bff/api.py").status_code in (400, 404)
    assert client.get("/ui/%2e%2e/%2e%2e/.env").status_code in (400, 404)
    assert client.get("/ui/videos/[id].html").status_code in (400, 404)  # template names are not URLs
    assert client.get("/ui/videos/<script>").status_code == 400


def test_old_ui_stays_at_ui_legacy(client):
    r = client.get("/ui-legacy/")
    assert r.status_code == 200 and 'src="js/app.js"' in r.text           # relative paths: works under any prefix
    assert client.get("/ui-legacy/js/app.js").headers["content-type"].startswith("text/javascript")
    assert client.get("/ui-legacy", follow_redirects=False).headers["location"] == "/ui-legacy/"
    g = client.get("/ui-legacy/duti_pain.html")
    assert g.status_code == 200 and "sandbox allow-scripts" in g.headers["content-security-policy"]
    far = client.get("/ui-legacy/", headers=FAR, follow_redirects=False)
    assert far.status_code == 303 and "app.js" not in far.text


def test_game_page_stays_at_ui_sandboxed(client):
    # the app's Duti Paint screen embeds /ui/duti_pain.html (as the old UI did): apps/game/'s page at the same URL, still sandboxed
    g = client.get("/ui/duti_pain.html")
    assert g.status_code == 200 and "sandbox allow-scripts" in g.headers["content-security-policy"] and "cdn.tailwindcss.com" in g.text
    assert client.get("/ui/games/duti_pain/voice/manifest.js").status_code in (200, 404)   # made by game_voice.sh
    assert client.get("/ui/dashboard.html").text == "<html>dashboard</html>"                # a page of the export wins
    assert client.get("/ui/index.html").text == "<html>home</html>"
    assert client.get("/ui/games/../../.env").status_code in (400, 404)
    assert not api.game_page("js/app.js") and not api.game_page("index.html")


def test_route_patterns():
    assert api._route_pattern("index.html")[0].match("")
    assert api._route_pattern("videos/[id].html")[0].match("videos/0003")
    assert not api._route_pattern("videos/[id].html")[0].match("videos/0003/x")
    assert api._route_pattern("docs/[...rest].html")[0].match("docs/a/b")
    assert api._route_pattern("(tabs)/queue.html")[0].match("queue")
