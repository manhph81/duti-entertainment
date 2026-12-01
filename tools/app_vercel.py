"""The Expo web export (apps/app/dist, `make app-web`) as a Vercel deploy folder (ADR-0010 §4, ADR-0012, PLAN U5).

Same URLs as the gateway (services/bff/api.py app_page / game_page): the app at /ui/…, a page rendered at build time
per route (a dynamic one like videos/[id].html serves every /ui/videos/<id>), the game Duti Paint of apps/game/ at
/ui/duti_pain.html (CSP sandbox), /api/* and /remote/* through deploy/vercel-ui/api/proxy.js to the gateway on the
studio machine (dev tunnel of port 8080). Writes:

    <out>/public/ui/…      the export (+ the game), dynamic segments renamed [id] → _id_ (no brackets in Vercel paths)
    <out>/public/404.html  the export's +not-found page
    <out>/api/proxy.js     the proxy of the old UI's deploy
    <out>/vercel.json      one rewrite per page, the headers of the gateway

    python tools/app_vercel.py [--dist apps/app/dist] [--out dist/studio-app]

Used by scripts/app_deploy.sh. Never deploys (the person runs the Vercel CLI — AGENTS.md rule 3).
"""
from __future__ import annotations

import argparse
import json
import re
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "apps" / "app" / "dist"
GAME = ROOT / "apps" / "game"
PROXY = ROOT / "deploy" / "vercel-ui" / "api" / "proxy.js"
OUT = ROOT / "dist" / "studio-app"
BASE = "/ui"

SANDBOX = "sandbox allow-scripts allow-pointer-lock allow-modals"   # = services/bff/api.py SANDBOX_PAGE
DYNAMIC = re.compile(r"\[(\.\.\.)?([\w-]+)\]")


def safe_name(part: str) -> str:
    """`[id]` → `_id_`, `[...rest]` → `___rest_`: a file name Vercel serves as it is."""
    return DYNAMIC.sub(lambda m: ("___" if m.group(1) else "_") + m.group(2) + "_", part)


def route_of(rel: str) -> tuple[str, str] | None:
    """`videos/[id].html` → (`/ui/videos/:id`, `/ui/videos/_id_.html`); None for files that are not routes."""
    if not rel.endswith(".html") or rel.startswith(("_", "+")):
        return None
    stem = rel[: -len(".html")]
    src = []
    for p in stem.split("/"):
        if p == "index":
            continue
        if re.fullmatch(r"\([\w-]+\)", p):                       # route group: not in the URL
            continue
        m = DYNAMIC.fullmatch(p)
        src.append(f":{m.group(2)}*" if m and m.group(1) else f":{m.group(2)}" if m else p)
    dest = "/".join(safe_name(p) for p in rel.split("/"))
    return "/".join([BASE, *src]) if src else BASE + "/", f"{BASE}/{dest}"


def rank(source: str) -> tuple[int, int]:
    """Static routes before dynamic ones, longer before shorter (as app_page picks)."""
    parts = source.split("/")
    return sum(p.startswith(":") for p in parts), -len(parts)


def config(pages: list[str]) -> dict:
    routes = sorted({r for r in (route_of(p) for p in pages) if r}, key=lambda r: rank(r[0]))
    rewrites = [{"source": s, "destination": d} for s, d in routes]
    rewrites.insert(0, {"source": BASE, "destination": f"{BASE}/index.html"})
    rewrites += [
        {"source": "/api/:path((?!proxy$).*)", "destination": "/api/proxy?__p=/api/:path"},
        {"source": "/remote/:path*", "destination": "/api/proxy?__p=/remote/:path*"},
    ]
    header = lambda src, *kv: {"source": src, "headers": [{"key": k, "value": v} for k, v in kv]}   # noqa: E731
    return {
        "$schema": "https://openapi.vercel.sh/vercel.json",
        "framework": None,
        "buildCommand": "test -f public/ui/index.html",            # built here by tools/app_vercel.py, nothing to build
        "outputDirectory": "public",
        "cleanUrls": False,
        "redirects": [{"source": "/", "destination": f"{BASE}/", "permanent": False}],
        "rewrites": rewrites,
        "headers": [
            header("/(.*)", ("X-Content-Type-Options", "nosniff"), ("Referrer-Policy", "no-referrer"), ("X-Frame-Options", "SAMEORIGIN")),
            header(f"{BASE}/(.*)", ("Cache-Control", "public, max-age=0, must-revalidate")),
            header(f"{BASE}/_expo/static/(.*)", ("Cache-Control", "public, max-age=31536000, immutable")),
            header(f"{BASE}/duti_pain.html", ("Content-Security-Policy", SANDBOX)),
            header(f"{BASE}/games/:game/voice/:file([0-9a-f]{{16}}\\.mp3)", ("Cache-Control", "public, max-age=31536000, immutable")),
        ],
    }


def build(dist: Path = DIST, out: Path = OUT, game: Path = GAME, proxy: Path = PROXY) -> dict:
    if not (dist / "index.html").is_file():
        raise SystemExit(f"Không thấy {dist}/index.html — dựng app trước: make app-web")
    if out.exists():
        for p in out.iterdir():                                   # keep the Vercel project link (.vercel/)
            if p.name != ".vercel":
                shutil.rmtree(p) if p.is_dir() else p.unlink()
    ui = out / "public" / BASE.strip("/")
    pages = []
    for f in sorted(p for p in dist.rglob("*") if p.is_file()):
        rel = f.relative_to(dist).as_posix()
        # pages only: a bundle is fetched by its own name ("[id]-<hash>.js"), brackets and all
        dest = ui / ("/".join(safe_name(p) for p in rel.split("/")) if rel.endswith(".html") else rel)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(f, dest)
        if rel.endswith(".html"):
            pages.append(rel)
    if game.is_dir():                                             # the export wins on a name clash (as game_page)
        for f in sorted(p for p in game.rglob("*") if p.is_file() and p.name != ".gitignore"):
            dest = ui / f.relative_to(game)
            if not dest.exists():
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, dest)
    if (dist / "+not-found.html").is_file():
        shutil.copy2(dist / "+not-found.html", out / "public" / "404.html")
    (out / "api").mkdir(parents=True, exist_ok=True)
    shutil.copy2(proxy, out / "api" / "proxy.js")
    cfg = config(pages)
    (out / "vercel.json").write_text(json.dumps(cfg, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return cfg


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--dist", type=Path, default=DIST)
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    cfg = build(a.dist, a.out)
    pages = sum(1 for r in cfg["rewrites"] if r["destination"].endswith(".html"))
    print(f"✅ {a.out}: {pages} trang · game · api/proxy.js · vercel.json")


if __name__ == "__main__":
    main()
