"""tools/app_vercel.py (PLAN U5, ADR-0010 §4): the Expo export as a Vercel folder with the gateway's URLs."""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "tools"))

import app_vercel as av  # noqa: E402


def _dist(tmp: Path) -> Path:
    d = tmp / "dist"
    for rel in ("index.html", "create.html", "videos/index.html", "videos/[id].html", "beat/[id]/sing.html",
                "anim/job/[id].html", "+not-found.html", "_sitemap.html", "game.html", "_expo/static/js/web/[id]-abc123.js"):
        (d / rel).parent.mkdir(parents=True, exist_ok=True)
        (d / rel).write_text(rel, encoding="utf-8")
    return d


def test_every_page_has_its_url_dynamic_ones_without_brackets(tmp_path):
    game = tmp_path / "game"
    (game / "games" / "duti_pain" / "voice").mkdir(parents=True)
    (game / "duti_pain.html").write_text("game", encoding="utf-8")
    (game / "games" / "duti_pain" / "voice" / "manifest.js").write_text("m", encoding="utf-8")
    (game / ".gitignore").write_text("x", encoding="utf-8")
    proxy = tmp_path / "proxy.js"
    proxy.write_text("export default 1", encoding="utf-8")
    out = tmp_path / "out"
    (out / ".vercel").mkdir(parents=True)
    (out / "stale.txt").write_text("old", encoding="utf-8")

    cfg = av.build(_dist(tmp_path), out, game, proxy)
    pub = out / "public"
    assert (pub / "ui" / "videos" / "_id_.html").read_text(encoding="utf-8") == "videos/[id].html"
    assert (pub / "ui" / "beat" / "_id_" / "sing.html").is_file()
    assert (pub / "ui" / "_expo" / "static" / "js" / "web" / "[id]-abc123.js").is_file()     # a bundle keeps its name
    assert (pub / "ui" / "duti_pain.html").is_file() and (pub / "ui" / "games" / "duti_pain" / "voice" / "manifest.js").is_file()
    assert not (pub / "ui" / ".gitignore").exists() and (pub / "404.html").read_text(encoding="utf-8") == "+not-found.html"
    assert (out / "api" / "proxy.js").is_file() and (out / ".vercel").is_dir() and not (out / "stale.txt").exists()
    assert json.loads((out / "vercel.json").read_text(encoding="utf-8")) == cfg

    rw = [(r["source"], r["destination"]) for r in cfg["rewrites"]]
    assert ("/ui/", "/ui/index.html") in rw and ("/ui", "/ui/index.html") in rw
    assert ("/ui/create", "/ui/create.html") in rw and ("/ui/videos", "/ui/videos/index.html") in rw
    assert ("/ui/videos/:id", "/ui/videos/_id_.html") in rw and ("/ui/beat/:id/sing", "/ui/beat/_id_/sing.html") in rw
    assert not any("sitemap" in s or "not-found" in s for s, _ in rw)
    # static routes first, then dynamic ones; /api and /remote go to the proxy (as deploy/vercel-ui)
    order = [s for s, _ in rw]
    assert order.index("/ui/videos") < order.index("/ui/videos/:id")
    assert ("/api/:path((?!proxy$).*)", "/api/proxy?__p=/api/:path") in rw
    heads = {h["source"]: {x["key"]: x["value"] for x in h["headers"]} for h in cfg["headers"]}
    assert heads["/ui/duti_pain.html"]["Content-Security-Policy"].startswith("sandbox allow-scripts")
    assert "immutable" in heads["/ui/_expo/static/(.*)"]["Cache-Control"]


def test_the_bundle_of_a_dynamic_route_keeps_its_name():
    """The export's JS asks for `_expo/static/js/web/[id]-<hash>.js` by that name: only pages are renamed."""
    assert av.route_of("_expo/static/js/web/[id]-abc.js") is None
    assert av.route_of("+not-found.html") is None and av.route_of("_sitemap.html") is None
    assert av.route_of("(tabs)/home.html") == ("/ui/home", "/ui/(tabs)/home.html")
    assert av.route_of("docs/[...rest].html") == ("/ui/docs/:rest*", "/ui/docs/___rest_.html")
