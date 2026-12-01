"""The studio's public HTTPS address (LINE webhook, signed /media links, TikTok redirect).

Comes from VS Code → Ports (a public dev tunnel on `line.public_port`), so it changes whenever the tunnel is
re-created: it is set at runtime from the web UI (Trạng thái → Địa chỉ public) and kept in
<data_dir>/public_url.json — no restart. Fallback: PUBLIC_URL, then the old NGROK_DOMAIN, in .env.

Only the public port is meant to be forwarded: it serves PUBLIC_ROUTES and nothing else (services/edge/app.py), so the
UI / API stay unreachable from the internet even though a dev tunnel rewrites Host to localhost.
"""

from __future__ import annotations

import functools
import json
import os
import re
import tempfile
import time
from pathlib import Path

import yaml

from libs.platform.env import get_secret
from libs.platform.platform import PROJECT_ROOT, data_dir

# https://<host>[:port] — no path, query or credentials (the routes are appended to it).
URL_RE = re.compile(r"^https://[A-Za-z0-9](?:[A-Za-z0-9.\-]{0,251}[A-Za-z0-9])?(?::\d{1,5})?\Z")
from libs.contracts.routes import TIKTOK_PATH, WEBHOOK_PATH  # noqa: E402,F401  (ADR-0018)
DEFAULT_PORT, DEFAULT_PUBLIC_PORT = 8080, 8081


@functools.lru_cache(maxsize=1)
def _ports() -> tuple[int, int]:
    try:
        cfg = (yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}).get("line") or {}
        return int(cfg.get("port") or DEFAULT_PORT), int(cfg.get("public_port", DEFAULT_PUBLIC_PORT) or 0)
    except (OSError, ValueError, TypeError, yaml.YAMLError):
        return DEFAULT_PORT, DEFAULT_PUBLIC_PORT


def ui_port() -> int:
    return _ports()[0]


LOOPBACK = "127.0.0.1"
_IPV4 = re.compile(r"^(25[0-5]|2[0-4]\d|1?\d?\d)(\.(25[0-5]|2[0-4]\d|1?\d?\d)){3}\Z")


def listen() -> str:
    """Where the UI port (8080) listens: STUDIO_LISTEN (.env) > line.listen (config) > 127.0.0.1 (this machine only).
    "0.0.0.0" = every network card (other devices of the LAN open http://<ip>:8080/ui — they get the remote login,
    services/bff/remote.py). The public port (LINE) always stays on 127.0.0.1. A bad value → 127.0.0.1."""
    import os
    raw = (os.environ.get("STUDIO_LISTEN") or get_secret("STUDIO_LISTEN") or "").strip()
    if not raw:
        try:
            cfg = (yaml.safe_load((PROJECT_ROOT / "config" / "studio.yaml").read_text(encoding="utf-8")) or {}).get("line") or {}
            raw = str(cfg.get("listen") or "").strip()
        except (OSError, yaml.YAMLError):
            raw = ""
    return raw if _IPV4.match(raw) else LOOPBACK


def port() -> int:
    """line.public_port — the only port to forward (0 = none)."""
    return _ports()[1]


def on_public_port(scope: dict) -> bool:
    """The request came in on the public port (scope["server"] = the socket that accepted it)."""
    server = scope.get("server") or ()             # (host, port) — also for the [::1] socket (services/bff/serve.py)
    return bool(port()) and len(server) >= 2 and server[1] == port()


def allowed(method: str, path: str) -> bool:
    """What the public port serves: LINE webhook, signed media, health, TikTok login redirect — nothing else."""
    if method == "POST":
        return path == WEBHOOK_PATH
    if method in ("GET", "HEAD"):
        return path in ("/healthz", TIKTOK_PATH) or path.startswith("/media/")
    return False


def _file() -> Path:
    return data_dir() / "public_url.json"


def normalize(value: str) -> str:
    """'abc-8081.asse.devtunnels.ms/' or 'https://…/line/webhook' → 'https://abc-8081.asse.devtunnels.ms'.
    Raises ValueError when it is not a plain https host."""
    v = (value or "").strip()
    if v.endswith(WEBHOOK_PATH):
        v = v[: -len(WEBHOOK_PATH)]
    v = v.rstrip("/")
    if v and "://" not in v:
        v = "https://" + v
    if not URL_RE.match(v):
        raise ValueError("địa chỉ public phải dạng https://<tên-miền> (vd https://abc-8081.asse.devtunnels.ms)")
    return v


def saved() -> dict:
    try:
        d = json.loads(_file().read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and URL_RE.match(str(d.get("url") or "")) else {}
    except (OSError, ValueError):
        return {}


def get() -> str:
    """Current public base URL, '' when none is known."""
    if url := saved().get("url"):
        return url
    for key in ("PUBLIC_URL", "NGROK_DOMAIN"):
        raw = (get_secret(key) or "").strip()
        if raw:
            try:
                return normalize(raw)
            except ValueError:
                continue
    return ""


def source() -> str | None:
    if saved().get("url"):
        return "ui"
    return next((k for k in ("PUBLIC_URL", "NGROK_DOMAIN") if (get_secret(k) or "").strip()), None) if get() else None


def save(value: str) -> str:
    """Store (atomically) the address typed in the UI; '' clears it (back to .env). → the normalized URL."""
    f = _file()
    if not (value or "").strip():
        f.unlink(missing_ok=True)
        return get()
    url = normalize(value)
    f.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=f.parent, prefix=".public_url.")
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump({"url": url, "at": time.strftime("%Y-%m-%dT%H:%M:%S")}, fh)
    os.replace(tmp, f)
    return url


def webhook_url(base: str | None = None) -> str:
    base = get() if base is None else base
    return f"{base}{WEBHOOK_PATH}" if base else ""
