"""JSON API for the local web UI (docs/UI-PLAN.md), mounted by services/edge/app.py under /api.

Read: status, jobs (list / detail / files), characters, music, events. Write (step 5): create a job, act on a job
(approve / pick / feedback / music / resume / cancel — the same Runner.handle() the LINE webhook uses), delete
(folder → projects/_trash/, never a hard delete).

Security: the LINE webhook reaches this machine through a public VS Code dev tunnel. That tunnel forwards only the
public port (services/bff/serve.py), which serves no /api or /ui at all (services/edge/app.py PublicPortOnly). Every /api route also
  1. refuses requests that came in on the public port, through a proxy (X-Forwarded-*, tunnel headers) or with a
     non-local Host (also blocks DNS-rebinding), and
  2. needs the per-process token — cookie `studio_token` (SameSite=Strict, set by GET /api/session, which is
     itself local-only) or header `X-Studio-Token`. The cookie lets <img>/<video> load job files.
"""

from __future__ import annotations

import contextlib
import io
import datetime as dt
import json
import os
import re
import secrets
import shutil
import subprocess
import threading
import time
import urllib.request
from pathlib import Path
from xml.etree.ElementTree import ParseError as ElementTreeError
from typing import Callable

from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import FileResponse, PlainTextResponse, RedirectResponse
from pydantic import BaseModel, Field

from libs.common import ports
from libs.contracts.commands import Command
from libs.contracts.runtime import JobStore as Store
from libs.contracts.runtime import TaskQueue as TaskManager
from libs.contracts.tasks import CHAR_ID_RE, IMAGE_EXT, TTS_PROVIDERS, TaskError, VOICE_RE, tts_dir
from libs.platform import PROJECT_ROOT, capabilities, container
from libs.contracts import engines, events
from libs.contracts import routes
from libs.contracts import series as series_c          # job_outline: sườn of a single video (ADR-0048)
from libs.platform.env import http_url
from libs.platform.platform import data_dir
from libs.contracts import pipeline as jobcli          # job rows / summary: read side (ADR-0018)

COOKIE = "studio_token"
LOCAL_HOSTS = {"127.0.0.1", "localhost", "[::1]"}
PROXY_HEADERS = ("x-forwarded-for", "x-forwarded-host", "x-forwarded-proto", "x-real-ip", "forwarded", "ngrok-trace-id")
JOB_RE = re.compile(r"^\d{4}\Z")          # \Z: "$" also matched "0001\n"
PATH_RE = re.compile(r"^[A-Za-z0-9_.\- /]+\Z")
MEDIA_TYPES = {".m4a": "audio/mp4"}

# UI tabs (docs/UI-PLAN.md §3). Store states win; jobs made with stage.sh/chat only have checkpoints.
VIEW_OF_STATE = {"running": "running", "queued": "pending", "waiting_agent": "pending", "waiting_user": "review",
                 "paused": "paused", "done": "done", "failed": "failed", "cancelled": "cancelled"}
TABS = ("running", "pending", "review", "paused", "done", "failed", "draft", "cancelled")


# ---------------------------------------------------------------- guard
def is_local(request: Request) -> bool:
    # hosting (capability auth.trust_machine off, ADR-0011 / PLAN G8.4): nobody is "this machine" — a health check or a
    # process inside the task on 127.0.0.1 gets no free pass; every browser logs in (password + TOTP)
    if not capabilities.enabled("auth.trust_machine"):
        return False
    if ports.edge().public_url_on_public_port(request.scope) or any(h in request.headers for h in PROXY_HEADERS):
        return False
    if container.on_lan_port(request.scope):            # docker compose LAN port (ADR-0045): always another machine
        return False
    raw = (request.headers.get("host") or "").lower()
    host = raw.split("]")[0] + "]" if raw.startswith("[") else raw.split(":")[0]      # "127.0.0.1:8080" → "127.0.0.1"
    client = request.client.host if request.client else ""
    # A tunnel connects from 127.0.0.1 too (a dev tunnel even rewrites Host to localhost): the public-port check above is
    # what keeps it out; the header / Host checks are a second line.
    # docker compose (ADR-0037): the host's browser arrives from the network gateway — trusted only when
    # DUTI_LOCAL_CLIENTS says so, and only because compose publishes the port on the host's 127.0.0.1.
    return host in LOCAL_HOSTS and (client in {"127.0.0.1", "::1", "testclient"} or client in container.local_clients())


def allowed(request: Request) -> bool:
    """This machine, or a browser logged in with the remote password (services/bff/remote.py) — never on the public port."""
    from services.bff import remote
    return is_local(request) or (not ports.edge().public_url_on_public_port(request.scope)
                                 and (remote.ok(request) or remote.device_session(request) is not None))


class PublicPortOnly:
    """The public port (VS Code → Ports, Public) answers only public_url.allowed() routes; everything else is 404.

    A dev tunnel rewrites Host to localhost and connects from 127.0.0.1, so api.is_local() alone would let the internet
    into the UI if the UI were reachable there — it is not: the port the tunnel forwards never serves /ui or /api."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] == "http" and ports.edge().public_url_on_public_port(scope) and not ports.edge().public_url_allowed(scope["method"], scope["path"]):
            await PlainTextResponse("Not Found", status_code=404)(scope, receive, send)
            return
        await self.app(scope, receive, send)


class GzipText:
    """gzip for text answers (UI pages / JS / CSS / JSON, ≥ 1 KB) when the browser accepts it — through a dev tunnel the UI
    pulled ~1 MB uncompressed (tailwind 451 KB, lucide 358 KB, game 177 KB). Never for media (mp3 / mp4 / images), a
    206 range, HEAD, or an answer already encoded. The ETag becomes weak (the bytes differ from the file's)."""

    TYPES = ("text/", "application/javascript", "application/json", "image/svg+xml")

    def __init__(self, app, minimum: int = 1024):
        self.app, self.minimum = app, minimum

    async def __call__(self, scope, receive, send):
        import gzip
        from starlette.datastructures import Headers, MutableHeaders
        if scope["type"] != "http" or scope.get("method") == "HEAD" or "gzip" not in Headers(scope=scope).get("accept-encoding", ""):
            await self.app(scope, receive, send)
            return
        state: dict = {"start": None, "pass": False, "chunks": []}

        async def wrapped(msg):
            if msg["type"] == "http.response.start":
                h = Headers(raw=msg["headers"])
                if (msg["status"] != 200 or "content-encoding" in h or "content-range" in h
                        or not h.get("content-type", "").startswith(self.TYPES)):
                    state["pass"] = True
                    await send(msg)
                else:
                    state["start"] = msg
                return
            if state["pass"] or msg["type"] != "http.response.body":
                await send(msg)
                return
            state["chunks"].append(msg.get("body", b""))
            if msg.get("more_body"):
                return
            body = b"".join(state["chunks"])
            start = state["start"]
            h = MutableHeaders(raw=start["headers"])
            if len(body) >= self.minimum:
                body = gzip.compress(body, compresslevel=6)
                h["content-encoding"] = "gzip"
                h.add_vary_header("Accept-Encoding")
                if (etag := h.get("etag")) and not etag.startswith("W/"):
                    h["etag"] = "W/" + etag
            h["content-length"] = str(len(body))
            await send(start)
            await send({"type": "http.response.body", "body": body, "more_body": False})

        await self.app(scope, receive, wrapped)


SAFE_METHODS = ("GET", "HEAD", "OPTIONS")
# Files of a job / the libraries are data, never a page: an .html / .svg a model wrote into a job folder (research reads
# untrusted web pages) must not run scripts in the UI's origin, where the token cookie lives.
FILE_HEADERS = {"X-Content-Type-Options": "nosniff", "Content-Security-Policy": "sandbox; default-src 'none'; media-src 'self'; img-src 'self'"}


def same_origin(request: Request) -> bool:
    """A state-changing request must come from the UI's own origin.

    SameSite=Strict does not stop another page on 127.0.0.1 (other port = same *site*) from POSTing with the cookie
    (`fetch(..., {method: "POST", mode: "no-cors", credentials: "include"})` needs no preflight). Browsers always send
    Sec-Fetch-Site / Origin on such a request; curl and tests send neither and still need the token.
    """
    site = request.headers.get("sec-fetch-site")
    if site and site not in ("same-origin", "none"):
        return False
    origin = request.headers.get("origin")
    if origin and origin.rstrip("/").lower() not in _own_origins(request):
        return False
    return True


def _own_origins(request: Request) -> set[str]:
    """The UI's own origin as the browser sees it: Host, or — through a dev tunnel (remote login) — the forwarded host."""
    out = {f"{request.url.scheme}://{request.headers.get('host', '')}".lower()}
    fwd = (request.headers.get("x-forwarded-host") or "").split(",")[0].strip().lower()
    if fwd:
        out.add(f"https://{fwd}")
    return out | ui_origins()


def ui_origins() -> set[str]:
    """STUDIO_UI_ORIGINS in .env: where else the UI is served (the Vercel copy, deploy/vercel-ui) — https origins only,
    e.g. "https://ai-film-studio.vercel.app". Its proxy forwards /api here; its requests carry that Origin."""
    from libs.platform.env import get_secret
    out = set()
    for o in (get_secret("STUDIO_UI_ORIGINS") or "").split(","):
        o = o.strip().rstrip("/").lower()
        if re.fullmatch(r"https://[a-z0-9.-]+(?::\d{1,5})?", o):
            out.add(o)
    return out


def _content_length(request: Request) -> int:
    """Declared body size; a non-number header is a bad request (was a 500)."""
    raw = request.headers.get("content-length") or "0"
    if not raw.isdigit():
        raise HTTPException(status_code=400, detail="Content-Length không hợp lệ")
    return int(raw)


def _free(path: Path) -> Path:
    """path, or path-2, path-3… — moving into an existing folder would nest the job inside it."""
    n, out = 2, path
    while out.exists():
        out, n = path.with_name(f"{path.name}-{n}"), n + 1
    return out


def bearer(request: Request) -> str | None:
    """The device token of `Authorization: Bearer …` (the app on a phone, PLAN U4), or None when not sent."""
    auth = request.headers.get("authorization") or ""
    return auth[7:].strip() if auth[:7].lower() == "bearer " else None


_WEB_NEXT = re.compile(r"^/ui/[A-Za-z0-9_\-./]*$|^/api/anim/jobs/[0-9]{4}/page/index\.html(\?[A-Za-z0-9=&_\-]*)?$")


def web_next_ok(path: str) -> bool:
    """Where a phone's WebView may land after its ticket (ADR-0045): a page under /ui/ (game) or an episode's page —
    relative, no '..', no '//' (never another site)."""
    return bool(_WEB_NEXT.match(path or "")) and ".." not in path and "//" not in path and "\\" not in path


def make_guard(token: str) -> Callable[[Request], None]:
    def guard(request: Request) -> None:
        request.state.device = None
        from services.bff import agent_policy
        agent_policy.check_route(request)                 # the MCP server's requests: only its routes (ADR-0051)
        dev_token = bearer(request)
        if dev_token is not None:
            # a paired phone: the token is the whole proof (a browser never adds this header by itself, so no CSRF
            # check); never through the public port, which serves only the LINE webhook + media
            from services.bff import repo
            device = None if ports.edge().public_url_on_public_port(request.scope) else repo.verify(dev_token)
            if device is None:
                raise HTTPException(status_code=401, detail="Thiết bị chưa ghép hoặc đã bị gỡ — ghép lại bằng mã QR")
            request.state.device = device
            return
        from services.bff import remote
        web_device = None if ports.edge().public_url_on_public_port(request.scope) else remote.device_session(request)
        if web_device is not None:
            # the WebView of a paired phone (ADR-0045): the studio_device cookie stands for the token; a cookie is sent
            # by the browser on its own, so changes must come from the studio's own pages
            if request.method not in SAFE_METHODS and not same_origin(request):
                raise HTTPException(status_code=403, detail="Yêu cầu từ trang khác (khác origin) — chỉ UI của studio được đổi dữ liệu")
            request.state.device = web_device
            return
        if not allowed(request):
            raise HTTPException(status_code=403, detail="UI/API chỉ dùng trên máy local, hoặc đăng nhập từ xa (/remote/login)")
        if request.method not in SAFE_METHODS and not same_origin(request):
            raise HTTPException(status_code=403, detail="Yêu cầu từ trang khác (khác origin) — chỉ UI của studio được đổi dữ liệu")
        got = request.cookies.get(COOKIE) or request.headers.get("x-studio-token") or ""
        if not secrets.compare_digest(got.encode("utf-8", "replace"), token.encode("utf-8")):
            raise HTTPException(status_code=401, detail="Thiếu token — mở lại trang UI (GET /api/session)")
    return guard


# ---------------------------------------------------------------- jobs
def _load(path: Path):
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def job_ids() -> list[str]:
    root = data_dir()
    return sorted(p.name for p in root.iterdir() if p.is_dir() and JOB_RE.match(p.name)) if root.is_dir() else []


def view_state(row: dict | None, stages: list[dict]) -> str:
    if row:
        return VIEW_OF_STATE.get(row["state"], "pending")
    statuses = [r["status"] for r in stages]
    if all(s == "completed" for s in statuses):
        return "done"
    if "failed" in statuses:
        return "failed"
    if "awaiting_human" in statuses:
        return "review"
    if "paused" in statuses:
        return "paused"
    return "draft"


def thumbnail(jdir: Path) -> str | None:
    for rel in ("qa/hook.jpg", "qa/middle.jpg", "assets/contact_sheet.jpg"):
        if (jdir / rel).is_file():
            return rel
    imgs = sorted((jdir / "assets" / "images").glob("s*.png")) if (jdir / "assets" / "images").is_dir() else []
    return f"assets/images/{imgs[0].name}" if imgs else None


MEDIA_GLOBS = ("final.mp4", "preview.mp4", "assets/contact_sheet.jpg", "assets/music/music.wav", "assets/images/*.png",
               "assets/voice/*.wav", "qa/*.jpg")


def files_version(jdir: Path, globs: tuple[str, ...] = MEDIA_GLOBS) -> int:
    """Newest mtime of the job's media → ?v= on its file links: a redrawn picture / new contact sheet / re-rendered video
    has the same path, and without it the browser keeps showing the copy it already has."""
    t = 0.0
    for pat in globs:
        for f in jdir.glob(pat):
            try:
                t = max(t, f.stat().st_mtime)
            except OSError:
                pass
    return int(t)


def _agent_calls() -> dict[str, list[dict]]:
    """local-ai-agent's call log (client ai-film) by job — tokens of jobs made before projects/<job>/usage.jsonl."""
    def read():
        f = ports.creative().local_agent_dir() / ".logs" / "complete-calls.jsonl"
        by: dict[str, list[dict]] = {}
        try:
            lines = f.read_text(encoding="utf-8").splitlines() if f.is_file() else []
        except OSError:
            lines = []
        for ln in lines:
            try:
                r = json.loads(ln)
            except ValueError:
                continue
            if r.get("client") == "ai-film" and r.get("job"):
                by.setdefault(r["job"], []).append(r)
        return by
    return _cached("agent_calls", 30, read)


def job_usage(job_id: str, created: float) -> dict | None:
    """Tokens / cost of the job's model calls (services/creative/usage.py); a job id reused after a delete: only calls after it was made."""
    since = dt.datetime.fromtimestamp(created - 60).isoformat(timespec="seconds")
    old = [r for r in _agent_calls().get(job_id, []) if str(r.get("at") or "") >= since]
    return ports.creative().usage_summary(job_id, ports.creative().usage_from_agent_log(old))


def series_channel(data: dict) -> dict:
    """The series' channel for its page: {id, name, own} — own = settings.channel, else the default channel (or none)."""
    from libs.contracts import channels
    own = (data.get("settings") or {}).get("channel") or None
    cid = own or channels.default_id()
    try:
        prof = channels.usable(channels.load(cid)) if cid else None
    except (ValueError, json.JSONDecodeError):
        prof = None
    return {"id": cid if prof or own else None, "name": (prof or {}).get("name") or own, "own": bool(own)}


def series_card(data: dict) -> dict:
    eps = data.get("episodes") or []
    return {"id": data["id"], "theme": data["theme"], "title": data.get("title"), "hashtag": data.get("hashtag"),
            "state": data["state"], "settings": data["settings"], "created": data["created"], "updated": data.get("updated"),
            "episodes": len(eps) or data["settings"]["episodes"], "done": sum(1 for e in eps if e.get("status") == "done"),
            "issues": len(data.get("plan_issues") or []), "approved_by": data.get("approved_by")}


def series_estimate(store: Store, runner) -> dict:
    """Base for "N tập × ~11 phút ≈ …": averages of the last finished jobs (machine time, tokens), else job 0003's numbers."""
    rows = {r["job_id"]: r for r in store.all()}
    work, toks = [], []
    for jid in sorted(job_ids(), reverse=True):
        row = rows.get(jid)
        if not row or row.get("state") != "done":
            continue
        t = job_timing(store, jid, row["created"], row)
        u = job_usage(jid, row["created"])
        if t and t["work_s"]:
            work.append(t["work_s"])
        if u and u.get("tokens"):
            toks.append(u["tokens"])
        if len(work) >= 10:
            break
    return {"work_s": round(sum(work) / len(work)) if work else 660, "tokens": round(sum(toks) / len(toks)) if toks else 57000,
            "jobs": len(work), "limit": runner._limit()}


WAIT_STATES = {"waiting_user", "paused", "waiting_agent"}


def job_timing(store: Store, job_id: str, created: float, row: dict | None) -> dict | None:
    """{total_s, wait_s, work_s, done}: from making the job to done (or now), minus the time it waited for a person /
    a quota / the chat agent (store events state:*). None for a job the runner never saw (CLI)."""
    if not row:
        return None
    # state changes, oldest first (typed events, ADR-0020): (time, state)
    ev = [(dt.datetime.fromisoformat(m["at"]).timestamp(), events.state_of(m)) for m in reversed(store.messages(1000, job_id))
          if events.state_of(m)]
    if not ev:
        return None
    done = row.get("state") == "done"
    end = ev[-1][0] if done else time.time()
    wait = 0.0
    for a, b in zip(ev, [*ev[1:], None]):
        if a[1] in WAIT_STATES:
            wait += (b[0] if b else end) - a[0]
    total = max(0.0, end - created)
    return {"total_s": round(total), "wait_s": round(min(wait, total)), "work_s": round(max(0.0, total - wait)), "done": done}


def series_link(job_id: str) -> dict | None:
    """Job = an episode of a series → {id, n, total, title, prev_job, next_job, state} (card chip, drawer line + the
    series' pause / resume buttons on the job page, list filter)."""
    from libs.contracts import series as series_c
    info = series_c.episode_of(job_id)
    if not info:
        return None
    nxt, state = None, None
    try:
        data = series_c.load(info["series"])
        nxt = next((e.get("job") for e in data["episodes"] if e["n"] == info["n"] + 1), None)
        state = data["state"]
    except (FileNotFoundError, ValueError):
        pass
    warns = []
    try:
        warns = [w["text"] for w in ports.creative().series_link_warnings(info["series"]) if w["job"] == job_id]
    except (FileNotFoundError, ValueError, KeyError):
        pass
    return {"id": info["series"], "n": info["n"], "total": info["total"], "title": info.get("title"),
            "prev_job": (info.get("prev") or {}).get("job"), "next_job": nxt, "warnings": warns, "state": state}


def series_totals(data: dict, jobs: dict, plan_usage: dict | None, est: dict) -> dict:
    """Whole series: machine / wall time and tokens of its episodes + the planning; minutes left (estimate)."""
    work = sum(((j.get("timing") or {}).get("work_s") or 0) for j in jobs.values())
    wall = sum(((j.get("timing") or {}).get("total_s") or 0) for j in jobs.values())
    toks = sum(((j.get("usage") or {}).get("tokens") or 0) for j in jobs.values()) + ((plan_usage or {}).get("tokens") or 0)
    cost = sum(((j.get("usage") or {}).get("cost_usd") or 0) for j in jobs.values()) + ((plan_usage or {}).get("cost_usd") or 0)
    left = 0
    for e in data.get("episodes", []):
        st = e.get("status", "planned")
        if st == "planned":
            left += est["work_s"]
        elif st in ("created", "running") and e.get("job"):
            left += max(0, est["work_s"] - (((jobs.get(e["job"]) or {}).get("timing") or {}).get("work_s") or 0))
    active = data.get("state") in ("approved", "running")
    return {"work_s": work, "total_s": wall, "tokens": toks, "cost_usd": round(cost, 4) if cost else None,
            "left_s": round(left) if active else None, "done": sum(1 for e in data.get("episodes", []) if e.get("status") == "done"),
            "episodes": len(data.get("episodes", []))}


def series_captions(sid: str) -> dict:
    """captions.md of every finished episode, in posting order (Sao chép caption cả bộ)."""
    from libs.contracts import series as series_c
    data = series_c.load(sid)
    parts, n = [], 0
    for e in data["episodes"]:
        f = data_dir() / (e.get("job") or "") / "captions.md" if e.get("job") else None
        if f and f.is_file():
            n += 1
            parts.append(f"===== Phần {e['n']}/{len(data['episodes'])} · #{e['job']} · {e['title']} =====\n{f.read_text(encoding='utf-8').strip()}")
    return {"text": "\n\n".join(parts) + ("\n" if parts else ""), "episodes": n}


def _card_progress(job_id: str) -> dict | None:
    """assets.sh running for this job → {step, voice, images} for the card ("ảnh 3/8 · còn ~5 phút")."""
    try:
        p = ports.media().asset_status_progress(job_id)
    except (OSError, ValueError):
        return None
    return {k: p[k] for k in ("step", "voice", "images", "running")} if p and p["running"] else None


def auto_approve_on(job_id: str) -> bool:
    return ports.orchestrator().auto_approve_enabled(job_id)


def job_card(job_id: str, row: dict | None, store: Store | None = None) -> dict:
    jdir = data_dir() / job_id
    stages = jobcli.rows(job_id)
    s = jobcli.summary(job_id)
    report = _load(jdir / "render_report.json") or {}
    ch = _load(jdir / "character.json") or {}
    cur = next((r for r in stages if r["status"] != "completed"), None)
    brief = jdir / "brief.json"
    created = row["created"] if row else (brief.stat().st_mtime if brief.is_file() else jdir.stat().st_mtime)
    updated = row["updated"] if row else max((p.stat().st_mtime for p in jdir.glob("checkpoint_*.json")), default=created)
    return {
        "id": job_id, "pipeline": jobcli.pipeline_name(job_id),          # ADR-0060: the app lists one kind of job
        "topic": s["topic"], "audience": s["audience"], "target_s": s["duration_s"],
        "duration_s": report.get("duration_s"), "view": view_state(row, stages),
        "state": row["state"] if row else None, "reason": row.get("reason") if row else None,
        "stage": cur["stage"] if cur else None, "stage_status": cur["status"] if cur else None,
        "done": s["done"], "total": s["total"], "who": s["who"], "has_final": s["final"],
        "qa_passed": report.get("passed"), "thumbnail": thumbnail(jdir), "character": ch.get("name"),
        "files_v": files_version(jdir, ("final.mp4", "qa/*.jpg", "assets/contact_sheet.jpg")),
        "auto_approve": (jdir / "auto_approve.json").is_file() and auto_approve_on(job_id),
        "progress": _card_progress(job_id) if cur and cur["stage"] == "assets" else None,
        "usage": job_usage(job_id, created), "timing": job_timing(store, job_id, created, row) if store else None,
        "series": series_link(job_id), "channel": _channel_of(job_id),
        "via": "line" if row else "local", "created": created, "updated": updated,
        "release": _release_tag(job_id),
    }


KOKORO_LABELS = {"af_heart": "nữ, Mỹ", "af_bella": "nữ, Mỹ", "am_michael": "nam, Mỹ", "am_adam": "nam, Mỹ",
                 "bf_emma": "nữ, Anh", "bm_george": "nam, Anh", "af_nicole": "nữ, Mỹ, thì thầm", "af_sarah": "nữ, Mỹ",
                 "af_sky": "nữ, Mỹ, trẻ", "af_nova": "nữ, Mỹ", "am_eric": "nam, Mỹ", "am_liam": "nam, Mỹ, trẻ",
                 "am_puck": "nam, Mỹ, tinh nghịch", "bf_isabella": "nữ, Anh", "bm_lewis": "nam, Anh, trầm"}


def voice_options(job_id: str | None = None) -> list[dict]:
    """Voices of the machine's TTS engine for the pickers (cached by task tts_voices; [] until listed once). An English
    job (ADR-0049): the Kokoro voices — a Vietnamese voice would never read it."""
    if job_id:
        from libs.common.script_timing import brief_language
        from libs.contracts.tasks import KOKORO_VOICES
        from libs.platform import artifacts                     # the job's files through the store (ADR-0021)
        try:
            brief = artifacts.store().read_json(job_id, "brief.json", default=None) or {}
        except (OSError, ValueError):
            brief = {}
        if brief_language(brief) == "en":
            return [{"id": v, "label": f"{v} — {KOKORO_LABELS.get(v, 'Kokoro')}"} for v in KOKORO_VOICES]
    prov = ports.media().voice_cfg_tts().get("provider", "vieneu")
    f = tts_dir() / f"voices-{prov}.json"
    data = _load(f) if f.is_file() else None
    return [{"id": v["id"], "label": v.get("label") or v["id"]} for v in ((data or {}).get("voices") or []) if v.get("id")]


REASON_LABEL = {"qa_failed": "QA chưa đạt", "tool_error": "công cụ lỗi", "model_quota": "model hết quota", "claude_quota": "Claude hết quota",
                "model_auth": "model từ chối key", "agent_outside_job": "agent sửa file ngoài job", "series_setup_failed": "chuẩn bị tập lỗi",
                "orphan_process": "tiến trình của gateway trước vẫn chạy bước này — job tự chạy tiếp khi nó xong (hoặc dừng ở Trạng thái)",
                "orphan_stopped": "bạn đã dừng tiến trình cũ — bấm Chạy tiếp để làm lại bước này",
                "budget_exceeded": "Claude API vượt trần ngân sách",
                "worker_offline": "chờ máy local (worker media) online"}


def _failure(job_id: str, row: dict | None, store: Store) -> dict | None:
    """What really went wrong (failed / paused job) → {stage, reason, label, lines, hints} — the banner showed only the
    code ("qa_failed", job 0017). lines: Runner._fail's detail (store event "failed"), or for a render whose QA failed
    the checks of render_report.json; hints: what to do (a too long video → the voice vs the script, not "Chạy tiếp")."""
    if not row or row.get("state") not in ("failed", "paused") or not row.get("reason"):
        return None
    stage, reason = row.get("stage") or "", row["reason"]
    lines: list[str] = []
    ev = next((m for m in store.messages(200, job_id) if m["type"] == "JobFailed" and m["data"]["stage"] == stage), None)
    if ev:
        detail = ev["data"]["detail"]
        lines = [x.strip() for x in re.split(r";\s+(?=\S)", detail.split(": ", 1)[1] if detail.startswith(("QA ", "QA video")) and ": " in detail else detail) if x.strip()]
    hints: list[str] = []
    jdir = data_dir() / job_id
    rep = _load(jdir / "render_report.json") if stage in ("compose", "edit") else None
    if rep and not rep.get("passed"):
        bad = [c for c in rep.get("checks", []) if not c.get("pass")]
        lines = [f"{c['name']}: {c['value']}" for c in bad] or lines
        if any(str(c.get("name", "")).startswith("Thời lượng") for c in bad):
            lp = ports.orchestrator().fixes_length_problem(job_id)
            if lp:                                          # which platforms take a video this long (platforms.max_s)
                hints.append(ports.orchestrator().fixes_platform_line(lp["video_s"], lp["platforms"], lp["brief_s"]))
            hints.append(_long_video_hint(jdir, rep))
        if any(str(c.get("name", "")).startswith(("Không có khung đen", "Không mất tiếng")) for c in bad):
            hints.append("Khung đen / mất tiếng thường do ảnh hoặc giọng đọc của cảnh ghi trong ngoặc bị lỗi: làm lại ảnh / giọng "
                         "của cảnh đó rồi render lại. Xem toàn video ở qa/sheet.jpg (9 khung).")
        if any(str(c.get("name", "")).startswith("Định dạng đăng") for c in bad):
            hints.append("Định dạng chưa đúng (cần H.264 · yuv420p · AAC · faststart): render lại bằng ./scripts/render.sh.")
    if reason == "worker_offline":                           # ADR-0014: the voice / image models are on the studio machine
        hints.append("Trên máy studio chạy: uv run python -m services.orchestrator.media_worker --connect <địa chỉ Temporal> — "
                     "máy online thì job tự chạy tiếp.")
    if reason in ("model_quota", "model_auth", "claude_quota"):
        hints.append("Đổi model (hoặc thêm model dự phòng) ở mục Engine & model của job bên dưới → Lưu & chạy tiếp.")
    # buttons: the fastest / cheapest fix recommended
    return {"stage": stage, "reason": reason, "label": REASON_LABEL.get(reason, reason), "lines": lines[:8],
            "hints": [h for h in hints if h], "fixes": ports.orchestrator().fixes_options(job_id, stage, reason)}


def _long_video_hint(jdir: Path, rep: dict) -> str:
    """Video too long / short: the real voice vs what the script was written for (one speaking rate for every voice)."""
    t = _load(jdir / "assets" / "voice" / "timings.json") or {}
    voice = sum(float(s.get("duration_s") or 0) for s in t.get("sections", []))
    est = float((_load(jdir / "script.json") or {}).get("duration_s") or 0)
    if not voice or not est:
        return "Video dài / ngắn hơn khoảng cho phép — chạy tiếp chỉ render lại; sửa độ dài kịch bản (bước Kịch bản) rồi tạo lại giọng."
    pct = round((voice / est - 1) * 100)
    side = "dài" if pct > 0 else "ngắn"
    return (f"Giọng đọc thật {voice:.1f}s, kịch bản ước {est:.0f}s ({side} hơn {abs(pct)}%) — giọng “{t.get('voice') or '?'}” đọc "
            f"{'chậm' if pct > 0 else 'nhanh'} hơn nhịp studio ước tính. Chạy tiếp chỉ render lại (video vẫn {rep.get('duration_s')}s), "
            "đổi nhạc cũng không đổi độ dài (nhạc được cắt theo video) — chọn 1 cách sửa bên dưới.")


def _music_pick(job_id: str, row: dict | None) -> dict | None:
    """Can the person pick the music of this job now (bảng job → Nhạc nền → chọn bài)? → {mode, need_s}: mode
    "switch" = AI music running, stop it (Runner._switch_music) · "choose" = before / after the music step
    (Runner._choose_music: a made video is reopened, only the music is done again, then render). None = not now."""
    if not row or row.get("state") == "cancelled" or not (data_dir() / job_id / "script.json").is_file():
        return None
    if _music_ai(job_id, row):
        mode = "switch"
    elif row.get("state") == "running":                    # the runner refuses while assets / edit / compose run
        return None
    else:
        mode = "choose"
    try:
        need = ports.catalog().music_needed_length(job_id)
    except (OSError, ValueError, KeyError, SystemExit):
        need = None
    return {"mode": mode, "need_s": need}


def _music_ai(job_id: str, row: dict | None) -> dict | None:
    """AI music being made right now (assets step running, choice ai) → {tracks} for “Dừng nhạc AI → nhạc thư viện”
    (Runner._switch_music); None otherwise. tracks = library names, newest first."""
    orphan = row and row.get("state") == "paused" and row.get("reason") in ("orphan_process", "orphan_stopped")     # gateway restarted meanwhile
    if not (row and row.get("stage") == "assets" and (row.get("state") == "running" or orphan)):
        return None
    mdir = data_dir() / job_id / "assets" / "music"
    choice = _load(mdir / "choice.json") or {}
    if choice.get("source") != "ai" or (mdir / "music.wav").is_file() or (mdir / "switch.json").is_file():
        return None
    from libs.contracts import music_library as music_lib
    return {"tracks": [p.name for p in music_lib.library()], "started": (mdir / "acestep.toml").is_file()}


def _asset_status(job_id: str) -> dict | None:
    """Voice / images / music right now + what "Tạo phần còn thiếu" would do (services/media/asset_status.py); None on error."""
    try:
        return ports.media().asset_status_status(job_id)
    except (OSError, ValueError, KeyError, TypeError) as exc:
        return {"error": str(exc)[:200]}


def _ai_min() -> float:
    return ports.creative().local_ai_image_min()


def _rate(job_id: str | None = None) -> float:
    """Syllables / s — words / s for an English job (brief.language, ADR-0049): the app's length estimate of the script."""
    from libs.common.script_timing import brief_language
    from libs.contracts.studio_config import speaking_rate
    try:
        if not job_id:
            return speaking_rate(language="vi")
        from libs.platform import artifacts                 # the job's files through the store (ADR-0021)
        try:
            brief = artifacts.store().read_json(job_id, "brief.json", default=None) or {}
        except ValueError:
            brief = {}
        from libs.contracts import kids
        return speaking_rate(language=brief_language(brief)) * kids.tempo(brief)   # for children: slower (ADR-0053)
    except (OSError, KeyError, TypeError, ValueError):
        return 4.75


def _release_full(job_id: str) -> dict:
    from libs.contracts import releases as releases_c
    r = releases_c.info(job_id)
    jdir = data_dir() / job_id
    return {**r, "all_done": releases_c.all_done(job_id), "left": releases_c.left(job_id),
            "video": f"releases/v{r['current']}/final.mp4" if r["current"] and (jdir / "releases" / f"v{r['current']}" / "final.mp4").is_file() else None}


def _release_tag(job_id: str) -> dict | None:
    """{current, draft} for the card / header — None for a job never released (services/orchestrator/releases.py)."""
    from libs.contracts import releases as releases_c
    r = releases_c.info(job_id)
    return {"current": r["current"], "draft": (r["draft"] or {}).get("v")} if r["current"] else None


def _channel_of(job_id: str) -> str | None:
    """The channel the job was MADE for (brief.channel / its series' channel — services/catalog/channel.explicit_id)."""
    from libs.contracts import channels
    try:
        return channels.explicit_id(job_id)
    except (OSError, ValueError):
        return None


def list_jobs(store: Store, view: str = "", q: str = "", page: int = 1, size: int = 50, series: str = "",
              channel: str = "") -> dict:
    rows = {r["job_id"]: r for r in store.all()}
    cards = [job_card(j, rows.get(j), store) for j in job_ids()]
    cards.sort(key=lambda c: c["created"], reverse=True)
    counts = {t: 0 for t in TABS}
    for c in cards:
        counts[c["view"]] = counts.get(c["view"], 0) + 1
    counts["all"] = len(cards)
    if view and view != "all":
        cards = [c for c in cards if c["view"] == view]
    if q:
        ql = q.lower()
        cards = [c for c in cards if ql in c["topic"].lower() or ql in c["id"] or ql in (c["audience"] or "").lower()]
    if channel:                                                    # #/videos?channel=<id> — videos made for the channel
        cards = [c for c in cards if c.get("channel") == channel]
    if series:                                                     # #/videos?series=S01 — episodes in order
        cards = sorted((c for c in cards if (c.get("series") or {}).get("id") == series), key=lambda c: c["series"]["n"])
    size = max(1, min(size, 200))
    pages = max(1, -(-len(cards) // size))
    page = max(1, min(page, pages))
    return {"items": cards[(page - 1) * size: page * size], "total": len(cards), "page": page, "pages": pages,
            "size": size, "counts": counts}


def _agent_wait(job_id: str, row: dict | None) -> dict | None:
    """Engine Agent chat: the step handed to the agent in the chat window + the prompt to paste there."""
    if not row or row.get("state") != "waiting_agent":
        return None
    return {"stage": row.get("stage"), "prompt": ports.orchestrator().agent_work_job_prompt(job_id, row.get("stage"))}


def job_detail(store: Store, job_id: str, plan: Callable[[str], dict] | None = None) -> dict:
    jdir = data_dir() / job_id
    row = store.get(job_id)
    stages = []
    made_by = ports.creative().engine_read(job_id)
    for r in jobcli.rows(job_id):
        cp = _load(jdir / f"checkpoint_{r['stage']}.json") or {}
        stages.append({"stage": r["stage"], "status": r["status"], "by": r["by"], "gate": r["gate"],
                       "approved": r["approved"], "updated": cp.get("updated_at"), "feedback": cp.get("feedback"),
                       "reason": cp.get("reason"), "skill": r["spec"].get("skill"), "engine": made_by.get(r["stage"]),
                       "planned": plan(r["stage"]) if plan and r["stage"] in engines.CREATIVE else None,
                       "versions": len(list((jdir / "versions" / r["stage"]).glob("*/meta.json")))})
    plan = _load(jdir / "scene_plan.json") or {}
    scenes = []
    for sc in plan.get("scenes", []):
        img = f"assets/images/{sc['id']}.png"
        scenes.append({**sc, "image": img if (jdir / img).is_file() else None})      # all fields: the scene editor sends them back
    summaries = {p.stem: p.read_text(encoding="utf-8").strip()
                 for p in sorted((jdir / "line").glob("*.txt"))} if (jdir / "line").is_dir() else {}
    captions = jdir / "captions.md"
    sketch = series_c.job_outline(job_id)        # sườn of the person (ADR-0048): key only when there is one (golden P-2)
    return {
        **({"outline": sketch} if sketch else {}),
        "card": job_card(job_id, row, store), "store": row, "stages": stages, "engine_plan": ports.creative().engine_job_plan(job_id),
        "agent": _agent_wait(job_id, row),
        "release": _release_full(job_id), "speaking_rate": _rate(job_id),"ai_image_min": _ai_min(),
        "asset_status": _asset_status(job_id),
        "failure": _failure(job_id, row, store),
        "music_ai": _music_ai(job_id, row),
        "music_pick": _music_pick(job_id, row),
        "voice_options": voice_options(job_id),
        "brief": _load(jdir / "brief.json"), "research": _load(jdir / "research_brief.json"),
        "proposal": _load(jdir / "proposal.json"), "script": _load(jdir / "script.json"),
        "qa_script": _load(jdir / "qa" / "script_review.json"),
        "qa_captions": _load(jdir / "qa" / "captions_review.json"),
        "scene_plan": {"style_bible": plan.get("style_bible"), "scenes": scenes} if plan else None,
        "assets": _load(jdir / "asset_manifest.json"), "render": _load(jdir / "render_report.json"),
        "captions": captions.read_text(encoding="utf-8") if captions.is_file() else None,
        "summaries": summaries, "character": _load(jdir / "character.json"),
        "files_v": files_version(jdir),
        "files": {k: v for k, v in {"final": "final.mp4", "preview": "preview.mp4", "contact_sheet": "assets/contact_sheet.jpg",
                                     "music": "assets/music/music.wav"}.items() if (jdir / v).is_file()},
        "events": store.events(50, job_id),
    }


def safe_file(root: Path, rel: str) -> Path:
    if not PATH_RE.match(rel) or ".." in rel.split("/"):
        raise HTTPException(status_code=400, detail="đường dẫn không hợp lệ")
    root = root.resolve()
    f = (root / rel).resolve()
    if root not in f.parents or not f.is_file():
        raise HTTPException(status_code=404)
    return f


# ---------------------------------------------------------------- status
def require_capability(cap: str) -> None:
    """Layer 3 (ADR-0011): raise 409 feature_disabled when a capability is off in the active profile."""
    if not capabilities.enabled(cap):
        raise HTTPException(status_code=409, detail=f"[feature_disabled] {capabilities.reason(cap)}")


def check_plan_capabilities(plan: dict) -> None:
    """Refuse saving a creative config / job engine plan that picks an engine disabled in this profile."""
    for layer in (plan, *((plan.get("stages") or {}).values())):
        eng = str((layer or {}).get("engine") or "").strip()
        if eng and not capabilities.engine_enabled(eng):
            raise HTTPException(status_code=409, detail=f"[feature_disabled] {capabilities.engine_disabled_reason(eng)}")


def _ollama() -> dict:
    if not capabilities.enabled("ai.local"):
        return {"up": False, "loaded": [], "disabled": True}
    try:
        with urllib.request.urlopen(f"{ollama_url()}/api/ps", timeout=1.5) as r:
            models = json.loads(r.read()).get("models", [])
        return {"up": True, "loaded": [m.get("name") for m in models]}
    except (OSError, ValueError):
        return {"up": False, "loaded": []}


def ollama_url() -> str:
    """Ollama of this machine; Docker (ADR-0041): STUDIO_OLLAMA_URL = http://host.docker.internal:11434."""
    return http_url(os.environ.get("STUDIO_OLLAMA_URL") or "http://localhost:11434", 11434)


def _ollama_unload(name: str) -> None:
    """= `ollama stop <name>`: a request with keep_alive 0 drops the model from (V)RAM right away."""
    capabilities.require("ai.local")
    req = urllib.request.Request(f"{ollama_url()}/api/generate", data=json.dumps({"model": name, "keep_alive": 0}).encode(),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=60) as r:
        r.read()


def free_vram(store: Store, runner, tasks: TaskManager | None) -> dict:
    """Giải phóng VRAM: unload every model Ollama holds (6 GB GPU: images / TTS / train need it)."""
    for t in (tasks.active() if tasks else []):
        if t["kind"] == "stage_run" and t["state"] == "running":
            raise HTTPException(status_code=409, detail=f"“{t['title']}” đang dùng model local — giải phóng lúc này thì nó nạp lại ngay. Đợi xong hoặc huỷ.")
    running = store.in_state("running")
    if (running and running[0].get("stage") in ("intake", "research", "proposal", "script", "scene_plan", "package")
            and runner.engine_for(running[0]["job_id"], running[0]["stage"])["engine"] == "local"):
        raise HTTPException(status_code=409, detail=f"Runner đang chạy bước {running[0].get('stage')} của #{running[0]['job_id']} bằng model local — đợi xong bước này.")
    st = _ollama()
    if not st["up"]:
        return {"freed": [], "note": "Ollama không chạy — không giữ VRAM", "gpu": _gpu()}
    freed, errors = [], []
    for name in st["loaded"]:
        try:
            _ollama_unload(name)
            freed.append(name)
        except (OSError, ValueError) as exc:
            errors.append(f"{name}: {exc}")
    if errors and not freed:
        raise HTTPException(status_code=502, detail="Không giải phóng được: " + "; ".join(errors))
    if freed:
        time.sleep(1)                                              # let the driver report the freed memory
    return {"freed": freed, "note": "; ".join(errors) if errors else ("" if freed else "Ollama không nạp model nào"), "gpu": _gpu()}


def _gpu() -> dict | None:
    if not capabilities.enabled("ops.machine"):
        return None
    exe = shutil.which("nvidia-smi")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "--query-gpu=name,memory.used,memory.total,utilization.gpu", "--format=csv,noheader,nounits"],
                             capture_output=True, text=True, timeout=3).stdout.strip().splitlines()[0]
        name, used, total, util = (x.strip() for x in out.split(","))
        return {"name": name, "mem_used_mb": int(used), "mem_total_mb": int(total), "util_pct": int(util)}
    except (OSError, ValueError, IndexError, subprocess.SubprocessError):
        return None


STARTED_AT = time.time()                     # when this gateway process loaded its code
CODE_GLOBS = ("services/*/*.py", "libs/*/*.py", "pipelines/*.yaml", "config/studio.yaml", "scripts/*.sh")
_cache: dict[str, tuple[float, object]] = {}


def _cached(key: str, ttl: float, fn):
    hit = _cache.get(key)
    if hit and time.time() - hit[0] < ttl:
        return hit[1]
    val = fn()
    _cache[key] = (time.time(), val)
    return val


_refreshing: set[str] = set()
_refresh_lock = threading.Lock()


def _cached_bg(key: str, ttl: float, fn):
    """Like _cached, for answers that need the network (tunnel probe, LINE): the first call waits for it; after that a
    stale answer is returned AT ONCE and refreshed on a thread — the status poll never hangs on LINE / the tunnel."""
    hit = _cache.get(key)
    if hit is None:
        return _cached(key, ttl, fn)
    if time.time() - hit[0] >= ttl:
        with _refresh_lock:
            start = key not in _refreshing
            _refreshing.add(key)
        if start:
            def work():
                try:
                    _cache[key] = (time.time(), fn())
                except Exception:                              # noqa: BLE001 — keep the stale answer
                    pass
                finally:
                    with _refresh_lock:
                        _refreshing.discard(key)
            threading.Thread(target=work, name=f"refresh-{key}", daemon=True).start()
    return hit[1]


_OWN: dict[str, float] = {}          # files this gateway wrote itself (UI settings → config/studio.yaml) → their mtime


def _own_write(path: Path) -> None:
    """The UI changed the config and runner.cfg already has it: not a reason to tell "chạy lại ./run.sh"."""
    try:
        _OWN[str(path.resolve())] = path.stat().st_mtime
    except OSError:
        pass
    _cache.pop("code", None)                                     # the next status shows it at once


def code_changed() -> dict | None:
    """Code / config changed after this gateway started → it still runs the old version (job 0002: "Tự duyệt" ticked
    on the new page, ignored by the old server). → {"file", "at"} of the newest change, else None."""
    def scan():
        newest, name = 0.0, None
        for pat in CODE_GLOBS:
            for f in PROJECT_ROOT.glob(pat):
                try:
                    m = f.stat().st_mtime
                except OSError:
                    continue
                if _OWN.get(str(f.resolve())) == m:              # written by this gateway (UI setting), not new code
                    continue
                if m > newest:
                    newest, name = m, f.relative_to(PROJECT_ROOT).as_posix()
        return {"file": name, "at": newest} if newest > STARTED_AT + 1 else None
    return _cached("code", 15, scan)


UI_GLOBS = ("ui/index.html", "ui/js/*.js", "ui/js/**/*.js", "ui/css/*.css")


def ui_version() -> int:
    """Newest change of the web UI's files (seconds). The page keeps the modules it loaded (router: import()), so a tab
    opened before a UI change runs the old screens until it is reloaded — the topbar compares with what it loaded."""
    def scan():
        return int(max((f.stat().st_mtime for pat in UI_GLOBS for f in PROJECT_ROOT.glob(pat) if f.is_file()), default=0))
    return _cached("ui", 15, scan)


def tunnel(fresh: bool = False) -> dict:
    """Public address (VS Code → Ports, typed on the UI) answering? LINE taps (chọn góc, duyệt → render) only reach this
    machine through it; pushes go out anyway. Probe = GET <url>/healthz through the tunnel (our JSON, not a login page)."""
    url = ports.edge().public_url_get()
    info = {"url": url or None, "webhook": ports.edge().public_url_webhook_url(url) or None, "source": ports.edge().public_url_source(),
            "port": ports.edge().public_url_port()}

    def probe():
        if not url:
            return False
        req = urllib.request.Request(f"{url}/healthz", headers={"X-Tunnel-Skip-AntiPhishing-Page": "true"})
        try:
            with urllib.request.urlopen(req, timeout=4) as r:
                return json.loads(r.read()).get("ok") is True
        except (OSError, ValueError, AttributeError):
            return False
    if fresh:
        _cache.pop(f"tunnel:{url}", None)
    return {**info, "up": _cached_bg(f"tunnel:{url}", 30, probe)}


LINE_CONSOLE = "https://developers.line.biz/console/"


def line_console(lcfg: dict) -> str:
    """LINE Developers → Messaging API tab of this OA (line.channel_id), or the console home."""
    cid = str(lcfg.get("channel_id") or "").strip()
    return f"{LINE_CONSOLE}channel/{cid}/messaging-api" if cid.isdigit() else LINE_CONSOLE


def line_webhook(runner, fresh: bool = False) -> dict | None:
    """LINE's side of the webhook: the URL it calls + the *Use webhook* switch; `matches` = it calls our public address."""
    if fresh:
        _cache.pop("line_webhook", None)
    info = _cached_bg("line_webhook", 60, runner.line.webhook_info)
    if not info:
        return None
    want = ports.edge().public_url_webhook_url()
    return {**info, "matches": bool(want) and info.get("endpoint") == want, "console": line_console(runner.lcfg)}


def _remote_test() -> bool:
    from services.bff import remote
    return remote.test_mode()


def _orphans_brief() -> list[dict]:
    if not capabilities.enabled("ops.machine"):
        return []
    keep = ("pid", "kind", "what", "job", "etime", "gpu", "children")
    return [{k: o[k] for k in keep} for o in ports.orchestrator().orphans_cached()]


def status(store: Store, runner, line_configured: bool, tasks: TaskManager | None = None) -> dict:
    cfg = runner.cfg
    running = store.in_state("running")
    return {
        "time": time.time(), "creative_mode": runner.creative_mode, "line_configured": line_configured,
        "gates": sorted(runner.gates),
        "runner": {"busy": bool(running), "job": running[0]["job_id"] if running else None,
                   "stage": running[0].get("stage") if running else None, "active": len(store.active())},
        # same numbers as LINE "quota" and the runner's daily limit: started today + queued jobs holding a slot
        "quota": {"today": runner.quota_used(), "started": runner.started_today(),
                  "waiting": runner.quota_used() - runner.started_today(),
                  "limit": runner._limit()},                        # None = no limit (STUDIO_MAX_VIDEOS_PER_DAY empty)
        "ollama": _ollama(), "gpu": _gpu(),
        "tasks": tasks.summary() if tasks else {"running": [], "queued": 0},
        "code_changed": code_changed(), "ui_version": ui_version(), "tunnel": tunnel(),
        "line_webhook": line_webhook(runner) if line_configured else None,
        "line_console": line_console(runner.lcfg),
        "orphans": _orphans_brief(),                        # studio work left running outside this gateway
        "remote_test": _remote_test(),                      # STUDIO_REMOTE_TEST: tunnel without login — warn
    }


# ---------------------------------------------------------------- libraries
def _pictures(d: Path) -> list[str]:
    """Images directly in d (no hidden files), newest first."""
    if not d.is_dir():
        return []
    pics = [p for p in d.iterdir() if p.is_file() and not p.name.startswith(".") and p.suffix.lower() in IMAGE_EXT]
    return [p.name for p in sorted(pics, key=lambda p: p.stat().st_mtime, reverse=True)]


def _train_state(d: Path, n_images: int) -> dict:
    from libs.contracts import characters
    cfg = _load(d / "lora" / "train.json") if (d / "lora" / "train.json").is_file() else None
    last = ports.media().character_lora_latest_checkpoint(d)
    previews = sorted((d / "lora").glob("training*/preview/*.png"), key=lambda p: p.stat().st_mtime)[-2:] if (d / "lora").is_dir() else []
    epochs = (cfg or {}).get("training_loop", {}).get("num_epochs")
    return {"prepared": bool(cfg), "res": (cfg or {}).get("max_resolution"),
            "steps_total": epochs * max(1, n_images) if epochs else None,
            "last_step": last[0] if last else None, "previews": [str(p.relative_to(d)) for p in previews],
            "min_images": characters.MIN_IMAGES, "good_images": characters.GOOD_IMAGES}


def channel_id(cid: str | None) -> str | None:
    """A channel id that has a profile (400 otherwise); None/'' = the default channel."""
    from libs.contracts import channels
    if not cid:
        return None
    try:
        prof = channels.load(cid)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    if not prof:
        raise HTTPException(status_code=400, detail=f"Không có hồ sơ kênh {cid} (library/channels/{cid}/channel.json)")
    if prof.get("draft"):
        raise HTTPException(status_code=400, detail=f"Kênh {cid} còn là nháp — mở trang Kênh, sửa rồi bấm Lưu trước")
    return cid


def save_channel(cid: str, prof: dict) -> None:
    """Clean (trim, drop empty optional fields) + validate against schemas/channel.schema.json, then write."""
    from libs.contracts import channels
    from libs.platform.env import save_json
    from libs.contracts.schemas import ArtifactInvalid, validate

    def clean(v):
        if isinstance(v, str):
            return " ".join(v.split()) if "\n" not in v else v.strip()
        if isinstance(v, list):
            return [x for x in (clean(i) for i in v) if x not in ("", None)]
        if isinstance(v, dict):
            out = {k: clean(x) for k, x in v.items()}
            return {k: x for k, x in out.items() if x not in ("", None, [], {}) or k in ("tts_voice",)}
        return v
    prof = clean(prof)
    if prof.get("draft") is False:
        prof.pop("draft")                                       # only a draft carries the flag
    if not prof.get("tts_voice"):
        prof["tts_voice"] = None
    elif not VOICE_RE.match(prof["tts_voice"]):
        raise HTTPException(status_code=400, detail="Tên giọng không hợp lệ")
    prof["hashtags"] = [("#" + h.lstrip("#")).lower() for h in prof.get("hashtags", [])]
    try:
        validate("channel", prof)
    except ArtifactInvalid as exc:                              # "channel is invalid:\n  - hashtags/0: …"
        raise HTTPException(status_code=400, detail=str(exc).replace("channel is invalid:", "Hồ sơ kênh chưa hợp lệ:").strip()) from exc
    save_json(channels.path(cid), prof)


def characters() -> list[dict]:
    root = PROJECT_ROOT / "library" / "characters"
    out = []
    for f in sorted(root.glob("*/character.json")) if root.is_dir() else []:
        d, ch = f.parent, _load(f) or {}
        pics = _pictures(d)
        ref = ch.get("ref") if ch.get("ref") and (d / ch["ref"]).is_file() else None
        lora = ch.get("lora") if ch.get("lora") and (d / ch["lora"]).is_file() else None
        ds = d / "dataset"
        dataset = [{"name": n, "mtime": int((ds / n).stat().st_mtime),
                    "caption": (ds / n).with_suffix(".txt").read_text(encoding="utf-8").strip() if (ds / n).with_suffix(".txt").is_file() else ""}
                   for n in sorted(_pictures(ds)) if not n.startswith("preview")]
        out.append({"id": d.name, "name": ch.get("name"), "description": ch.get("description"), "identity": ch.get("identity", ""),
                    "trigger": ch.get("trigger"), "seed": ch.get("seed"), "strength": ch.get("strength", 0),
                    "lora_scale": ch.get("lora_scale", 1.0), "ref": ref, "lora": lora, "lora_from": ch.get("lora_from"),
                    "voice": ch.get("voice"),
                    "prompt": (d / "prompt.txt").read_text(encoding="utf-8").strip() if (d / "prompt.txt").is_file() else "",
                    "samples": sorted(n for n in pics if n.startswith("sample-seed")),
                    "images": [{"name": n, "mtime": int((d / n).stat().st_mtime)} for n in pics],   # mtime: ?v= after a redo
                    "dataset": len(dataset), "dataset_files": dataset, "train": _train_state(d, len(dataset))})
    return out


# ---------------------------------------------------------------- Nhân vật (write): new / edit / pictures
NEW_CHAR_RE = r"^[a-z0-9][a-z0-9-]{1,39}$"
MAX_IMAGE_MB = 20
CHAR_LOCKS = {"json": ("char_prepare", "char_export"), "dataset": ("char_dataset", "char_prepare", "char_train", "char_export")}


def char_dir(cid: str) -> Path:
    d = PROJECT_ROOT / "library" / "characters" / cid
    if not CHAR_ID_RE.match(cid) or not (d / "character.json").is_file():
        raise HTTPException(status_code=404, detail=f"Không thấy nhân vật {cid}")
    return d


def check_character(ch: dict) -> None:
    name, desc = (ch.get("name") or "").strip(), (ch.get("description") or "").strip()
    if not name or not desc:
        raise HTTPException(status_code=400, detail="Cần tên và mô tả")
    if not desc.startswith(name + ","):
        raise HTTPException(status_code=400, detail=f'Mô tả phải bắt đầu bằng "{name}, …" (để nhận ra cảnh có nhân vật)')


def image_kind(data: bytes) -> str | None:
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return ".png"
    if data.startswith(b"\xff\xd8\xff"):
        return ".jpg"
    if data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return ".webp"
    return None


def safe_stem(name: str) -> str:
    import unicodedata
    stem = unicodedata.normalize("NFKD", Path(name).stem.replace("đ", "d").replace("Đ", "D")).encode("ascii", "ignore").decode()
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", stem).strip("-_.")[:40]
    return stem or "image"


def save_picture(folder: Path, name: str, data: bytes) -> Path:
    ext = image_kind(data)
    if not ext:
        raise HTTPException(status_code=400, detail="Chỉ nhận ảnh PNG, JPG hoặc WEBP")
    folder.mkdir(parents=True, exist_ok=True)
    stem, f, i = safe_stem(name), None, 1
    while f is None or f.exists():
        f = folder / f"{stem}{'' if i == 1 else f'-{i}'}{ext}"
        i += 1
    f.write_bytes(data)
    return f


_DURATIONS: dict[tuple[str, float], float | None] = {}


def _duration(p: Path) -> float | None:
    key = (str(p), p.stat().st_mtime)
    if key not in _DURATIONS:
        try:
            from libs.platform.env import ffprobe
            _DURATIONS[key] = round(float(ffprobe(p).get("duration") or 0), 2) or None
        except Exception:                                          # ffmpeg missing / unreadable file
            _DURATIONS[key] = None
    return _DURATIONS[key]


def music() -> list[dict]:
    from libs.contracts.music_library import library, library_dir
    out = []
    for p in library():                                            # <name>.txt next to a track = source/licence note
        note = p.with_suffix(".txt").read_text(encoding="utf-8").strip() if p.with_suffix(".txt").is_file() else ""
        out.append({"name": p.name, "size": p.stat().st_size, "mtime": p.stat().st_mtime, "note": note, "duration_s": _duration(p)})
    return out if library_dir().is_dir() else []


def music_file(name: str) -> Path:
    """A track in the library by file name (no paths, must be an audio file)."""
    from libs.contracts.music_library import AUDIO_EXT, library_dir
    if "/" in name or "\\" in name or name.startswith(".") or Path(name).suffix.lower() not in AUDIO_EXT:
        raise HTTPException(status_code=400, detail="Tên bài không hợp lệ")
    return safe_file(library_dir(), name)


# ---------------------------------------------------------------- Kho giọng (TTS voices)
CONFIG_FILE = PROJECT_ROOT / "config" / "studio.yaml"
SAMPLE_RE = re.compile(r"^[\w.-]{1,80}\.wav$")


def voices(cfg: dict) -> dict:
    """Current tts config + the voice lists cached by task tts_voices + the tries of task tts_try (result.json)."""
    d = tts_dir()
    lists = {}
    for prov in TTS_PROVIDERS:
        f = d / f"voices-{prov}.json"
        lists[prov] = _load(f) if f.is_file() else None
    samples = []
    res = _load(d / "result.json") if (d / "result.json").is_file() else []
    for r in res if isinstance(res, list) else []:
        f = d / Path(str(r.get("file", ""))).name
        if SAMPLE_RE.match(f.name) and f.is_file():
            samples.append({**{k: r.get(k) for k in ("provider", "voice", "chars", "elapsed_s", "audio_s", "rtf")},
                            "name": f.name, "mtime": f.stat().st_mtime})
    samples.sort(key=lambda x: x["mtime"], reverse=True)
    return {"tts": cfg.get("tts", {}), "lists": lists, "samples": samples}


def set_tts(path: Path, provider: str | None, voice: str, section: str | None = None) -> dict:
    """Rewrite tts.voice (+ tts.provider) in config/studio.yaml line by line: comments and order stay as they are.
    section "en": tts.en.voice instead (the English voice, ADR-0049). Only the keys of that one block are touched —
    tts.en.provider / tts.en.voice are never rewritten by a Vietnamese pick (and the other way round)."""
    import copy

    import yaml
    raw = path.read_text(encoding="utf-8")
    lines = raw.splitlines(keepends=True)
    want = {"voice": voice, **({"provider": provider} if provider else {})}
    inside, child, sub, done = False, None, None, set()
    for i, line in enumerate(lines):
        if re.match(r"^\S", line):
            inside, child, sub = line.startswith("tts:"), None, None
            continue
        if not inside or not line.strip() or line.lstrip().startswith("#"):
            continue
        indent = len(line) - len(line.lstrip(" "))
        child = indent if child is None else child
        if indent == child:                                      # a direct key of tts: `en:` opens its own block
            head = re.match(r"^\s+([\w-]+):\s*(#.*)?\r?\n?$", line)
            sub = head.group(1) if head else None
            if sub:
                continue
        elif indent < child:
            continue
        if (sub if indent > child else None) != section:
            continue
        m = re.match(r"^(\s+)(provider|voice):(\s*)(\"[^\"]*\"|'[^']*'|[^#\n]*?)(\s*#.*)?(\r?\n?)$", line)
        if m and m.group(2) in want:
            key = m.group(2)
            lines[i] = f"{m.group(1)}{key}:{m.group(3) or ' '}{json.dumps(want[key], ensure_ascii=False)}{m.group(5) or ''}{m.group(6)}"
            done.add(key)
    where = f"tts.{section}." if section else "tts."
    if done != set(want):
        raise HTTPException(status_code=409, detail=f"Không tìm thấy {where}voice / {where}provider trong config/studio.yaml — sửa tay")
    text = "".join(lines)
    tts = (yaml.safe_load(text) or {}).get("tts", {})
    expect = copy.deepcopy((yaml.safe_load(raw) or {}).get("tts", {}))
    (expect.setdefault(section, {}) if section else expect).update(want)
    if tts != expect:                                            # never write a file that would read back differently
        raise HTTPException(status_code=409, detail="Không ghi được config an toàn — sửa tay config/studio.yaml")
    tmp = path.with_suffix(".yaml.tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    _own_write(path)
    return tts


# ---------------------------------------------------------------- Engine & model (docs/ENGINE-PLAN.md, P2)
CLAUDE_CHOICES = [("", "Mặc định của Claude CLI"), ("sonnet", "Claude Sonnet"), ("opus", "Claude Opus"), ("haiku", "Claude Haiku (nhanh, rẻ)")]
_CATALOG: dict = {"at": 0.0, "data": None}
CATALOG_TTL_S = 60


def _ollama_tags() -> list[str]:
    if not capabilities.enabled("ai.local"):
        return []
    try:
        with urllib.request.urlopen(f"{ollama_url()}/api/tags", timeout=2) as r:
            return [m.get("name") for m in json.loads(r.read()).get("models", []) if m.get("name")]
    except (OSError, ValueError):
        return []


def claude_logged_in() -> bool | None:
    """Is the Claude CLI logged in (`claude auth status`, as scripts/dev.sh asks)? None = no CLI here / no answer. Job
    0059 (2026-12-09) took the default engine Claude in the Docker stack, where the CLI was not logged in, and paused at
    its first step (claude_auth): the engine pickers say it before a job is made."""
    exe = shutil.which("claude")
    if not exe:
        return None
    try:
        out = subprocess.run([exe, "auth", "status"], capture_output=True, text=True, timeout=10).stdout
    except (OSError, subprocess.SubprocessError):
        return None
    m = re.search(r'"loggedIn"\s*:\s*(true|false)', out or "")
    return None if not m else m.group(1) == "true"


QUOTA_NOTE = {"day": "⛔ hết quota hôm nay", "minute": "⏳ đang giới hạn/phút", "credit": "💳 hết credit"}
_VL = r"(?:^|[-/])vl(?:[-/]|$)"


def model_use_tags(model: str, capabilities=None, input_modalities=None, output_modalities=None) -> list[str]:
    """What a model is for — the rule of local-ai-agent's model picker (ui/index.html _modelUseTags, ADR-0058):
    capabilities / modalities first, then the model's name; nothing matched = "Đa năng / Reasoning"."""
    name = str(model or "").lower()
    caps = set(capabilities if isinstance(capabilities, list) else [])
    modalities = {*(input_modalities if isinstance(input_modalities, list) else []),
                  *(output_modalities if isinstance(output_modalities, list) else [])}
    tags = []
    if "coding" in caps or re.search(r"(?:code|coder|codex|codestral|devstral|starcoder)", name):
        tags.append("Chuyên code")
    if re.search(r"(?:knowledge|document|docs|embedding|embed|rerank|retrieval|search|research|long[-_ ]?context)", name):
        tags.append("Tài liệu / Knowledge")
    if "vision" in caps or re.search(rf"(?:vision|{_VL}|ocr)", name):
        tags.append("Visual Docs")
    if "multimodal" in caps or len(modalities) > 1 or re.search(rf"(?:multimodal|omni|vision|{_VL})", name):
        tags.append("Multimodal")
    if "reasoning" in caps or re.search(r"(?:reason(?:er|ing)?|thinking|qwq|r1|o1|o3|o4)", name):
        tags.append("Đa năng / Reasoning")
    return tags or ["Đa năng / Reasoning"]


def engines_catalog(refresh: bool = False) -> dict:
    """What can be picked: Claude models, Ollama models of this machine, API-provider models of local-ai-agent (only
    those that write text and have credit). Cached CATALOG_TTL_S."""
    prof = capabilities.profile()
    if not refresh and _CATALOG["data"] and _CATALOG.get("profile") == prof and time.time() - _CATALOG["at"] < CATALOG_TTL_S:
        return _CATALOG["data"]
    from libs.contracts import engines
    local_on = capabilities.enabled("ai.local")
    api_models = ports.creative().local_agent_get("/api/providers/models") if local_on else None
    ollama = ports.creative().local_agent_get("/api/system/models") if local_on else None
    gateway = api_models is not None
    order = {"strong": 0, "medium": 1, "small": 2}

    def entry(mid: str, label: str, coding_fit: str | None = None, provider_label: str = "") -> dict | None:
        c = ports.creative().model_fit_classify(mid, coding_fit, provider_label)
        if not c["use"]:
            return None                                            # TTS / embedding / image / music / live…: never offered
        return {"id": mid, "label": label, "tier": c["tier"], "flags": c["flags"], "avoid": c["reason"]}

    local = [e for e in (entry(m, m) for m in (ollama if isinstance(ollama, list) else _ollama_tags()) if isinstance(m, str)) if e]
    sources = [{"id": "ollama", "label": "Ollama · máy này", "provider": "ollama", "external": False, "models": local, "hidden": 0}]
    by_acc: dict[str, dict] = {}
    # models the studio itself found out of their day quota (services/creative/model_quota) → when they come back
    studio_out = (ports.creative().model_quota_active() or {}) if local_on else {}
    for m in api_models if isinstance(api_models, list) else []:
        src = by_acc.setdefault(m["account_id"], {"id": m["account_id"], "label": f"{m.get('provider_name')} · {m.get('account_name')}",
                                                   "provider": m.get("provider"), "external": True, "models": [], "hidden": 0})
        e = entry(m["id"], m["model"], m.get("coding_fit"), m.get("label", ""))
        if not e:
            src["hidden"] += 1                                     # TTS / embedding / image…: never offered
            continue
        state, text = m.get("quota_state"), m.get("quota_text") or ""
        if m["id"] in studio_out and state != "credit":
            state, text = "day", f"studio ghi hết quota ngày khi chạy — dùng lại từ {studio_out[m['id']]}"
        # ADR-0058: a model out of credit is shown (greyed, not pickable) like local-ai-agent, no longer hidden
        e["blocked"] = state in ("day", "credit")
        e["tags"] = model_use_tags(m["model"], m.get("capabilities"), m.get("input_modalities"), m.get("output_modalities"))
        if state in QUOTA_NOTE:
            e["quota"] = {"state": state, "text": text}
        until = f" (tới {studio_out[m['id']]})" if state == "day" and m["id"] in studio_out else ""
        e["note"] = (QUOTA_NOTE[state] + until if state in QUOTA_NOTE
                     else ("⚠ " + m["workflow_reason"]) if not m.get("workflow_ok", True) else "")
        if m.get("free"):
            e["flags"] = [*e["flags"], "free"] if "free" not in e["flags"] else e["flags"]
        src["models"].append(e)
    for src in [*sources, *by_acc.values()]:
        # blocked ones (out of quota / credit) last, so each group starts with what can be picked
        src["models"].sort(key=lambda x: (bool(x.get("blocked")), bool(x.get("avoid")), order.get(x["tier"], 3), x["label"]))
    engine_choices = (("claude", "Claude"), ("local", "Local-AI"), ("chat", "Agent chat"))
    engine_availability = {engine_id: capabilities.engine_enabled(engine_id) for engine_id, _ in engine_choices}
    engine_catalog = [{"id": engine_id, "label": label} for engine_id, label in engine_choices]
    if not all(engine_availability.values()):
        for item, (engine_id, _) in zip(engine_catalog, engine_choices):
            item["available"] = engine_availability[engine_id]
            if not item["available"]:
                item["disabled_reason"] = capabilities.engine_disabled_reason(engine_id)
    local_catalog = {"gateway": gateway, "agent_dir": str(ports.creative().local_agent_dir()) if local_on else "",
                     "chat_sh": ports.creative().local_available() if local_on else False,
                     "sources": (sources + sorted((s for s in by_acc.values() if s["models"]), key=lambda x: x["label"])) if local_on else []}
    if not local_on:
        local_catalog["available"] = False
    claude_on = capabilities.engine_enabled("claude") and bool(shutil.which("claude"))
    data = {"claude": {"available": claude_on, "models": [{"id": i, "label": lb} for i, lb in CLAUDE_CHOICES]},
            "local": local_catalog,
            "engines": engine_catalog,
            "stage_need": engines.STAGE_NEED}
    if claude_on and claude_logged_in() is False:       # only then (like engines[].available): the JSON stays the source's (P-2)
        data["claude"]["logged_in"] = False
    _CATALOG.update(at=time.time(), profile=prof, data=data)
    return data


def creative_block(c: dict) -> str:
    """config/studio.yaml `creative:` block (whole block rewritten; values JSON-quoted = valid YAML)."""
    stages = c.get("stages") or {}
    lines = ["creative:",
             "  # Ai làm 6 bước sáng tạo — sửa trên Web UI → Trạng thái → Engine & model (docs/ENGINE-PLAN.md).",
             "  # Trống = theo máy: run.sh chọn claude (Claude CLI đã đăng nhập) / local (Ollama) / chat.",
             f"  engine: {json.dumps(c.get('engine', ''))}            # claude | local | chat",
             f"  claude_model: {json.dumps(c.get('claude_model', ''))}      # trống = mặc định của Claude CLI | sonnet | opus | haiku",
             f"  model: {json.dumps(c.get('model', ''), ensure_ascii=False)}             # local-ai: trống = Ollama theo máy | qwen3:8b | api:<account_id>:<model_id>",
             "  stages:" + ("" if stages else " {}") + "                 # theo bước: research: {engine: local, model: \"…\"}"]
    lines += [f"    {st}: {json.dumps(layer, ensure_ascii=False)}" for st, layer in stages.items()]
    lines.append(f"  fallback_models: {json.dumps(c.get('fallback_models') or [], ensure_ascii=False)}"
                 "   # model dự phòng (local-ai), thử lần lượt khi model lỗi 503 / quá tải / hết quota")
    return "\n".join(lines) + "\n"


# the keys creative_block writes; every other key of `creative:` (claude_api_models, claude_api … — ADR-0013) is kept as
# it stands, with its comments: a save on Trạng thái → Engine & model wiped them (2026-12-10, first save in Docker)
CREATIVE_WRITTEN = ("engine", "claude_model", "model", "stages", "fallback_models")


def _kept_creative(body: list[str]) -> list[str]:
    """The lines of the old `creative:` block (without its first line) that belong to keys creative_block does not write:
    each key line with its deeper lines and the comment lines just above it."""
    out: list[str] = []
    pending: list[str] = []
    keep = False
    for ln in body:
        s = ln.strip()
        if ln.startswith("  ") and not ln.startswith("   ") and s and not s.startswith("#"):    # a key of creative:
            keep = s.split(":", 1)[0].strip() not in CREATIVE_WRITTEN
            if keep:
                out += pending
            pending = []
            if keep:
                out.append(ln)
        elif ln.startswith("  ") and not ln.startswith("   ") and s.startswith("#"):          # a comment of the next key
            pending.append(ln)
        elif keep:                                                                          # inside a kept key
            out.append(ln)
    return out


def set_creative(path: Path, c: dict) -> dict:
    import yaml
    text = path.read_text(encoding="utf-8")
    block = creative_block(c)
    lines = text.splitlines(keepends=True)
    start = next((i for i, ln in enumerate(lines) if ln.startswith("creative:")), None)
    if start is None:
        at = next((i for i, ln in enumerate(lines) if ln.startswith("line:")), len(lines))
        new = "".join(lines[:at]) + block + "\n" + "".join(lines[at:])
    else:
        end = start + 1
        while end < len(lines) and (lines[end].startswith((" ", "\t")) or not lines[end].strip()):
            end += 1
        while end > start + 1 and not lines[end - 1].strip():                    # keep the blank line before the next key
            end -= 1
        new = "".join(lines[:start]) + block + "".join(_kept_creative(lines[start + 1:end])) + "".join(lines[end:])
    loaded = (yaml.safe_load(new) or {}).get("creative") or {}
    before = (yaml.safe_load(text) or {}).get("creative") or {}
    if ports.creative().engine_check_plan(loaded) != ports.creative().engine_check_plan(c) \
            or any(loaded.get(k) != v for k, v in before.items() if k not in CREATIVE_WRITTEN):
        raise HTTPException(status_code=409, detail="Không ghi được config an toàn — sửa tay config/studio.yaml")
    tmp = path.with_suffix(".yaml.tmp")
    try:
        tmp.write_text(new, encoding="utf-8")
        tmp.replace(path)
    except OSError as exc:                                # e.g. the image's read-only config/ (compose without ./config)
        with contextlib.suppress(OSError):
            tmp.unlink(missing_ok=True)
        raise HTTPException(status_code=409, detail=f"Không ghi được {path.name} ({exc.strerror or exc}) — "
                            "Docker: gắn ./config vào container (compose.yaml), rồi make compose-up") from exc
    _own_write(path)
    return loaded


# ---------------------------------------------------------------- write (step 5)
class NewTask(BaseModel):
    kind: str = Field(pattern=r"^[a-z_]{2,40}$")
    params: dict = Field(default_factory=dict)


LINK_BUDGET_S = 20             # POST /series/{sid}/plan/answer: source links not answered by then = unknown (a warning)
REFRESH_BUDGET_S = 45          # POST /jobs/{id}/post/refresh: the whole button press, then "chưa hỏi kịp"


class PostCheck(BaseModel):
    """Đăng bài (docs/PUBLISH-PLAN.md §6): what the person picked in the dialog — checked, never posted here."""
    to: list[str] | None = Field(default=None, max_length=3)
    caption: int | None = Field(default=None, ge=1, le=5)
    privacy: dict[str, str] = Field(default_factory=dict)
    edits: dict[str, dict[str, str]] = Field(default_factory=dict)
    at: str | None = Field(default=None, max_length=40)
    again: bool = False
    confirmed: bool = False


class MusicLicence(BaseModel):
    kind: str = Field(pattern=r"^(ai|licensed)$")
    tool: str = Field(default="", max_length=80)
    author: str = Field(default="", max_length=200)
    licence: str = Field(default="", max_length=200)
    url: str = Field(default="", max_length=500)


class SeriesPublishBody(BaseModel):
    """Series tự đăng (docs/PUBLISH-PLAN.md §7): switched on by the person, after reading the checklist (confirmed)."""
    auto: bool
    platforms: list[str] = Field(default_factory=lambda: ["youtube", "facebook", "tiktok"], max_length=3)
    start: str | None = Field(default=None, max_length=40)
    interval_h: float = Field(default=3, ge=0.5, le=48)
    when: str = Field(default="all_done", pattern=r"^(all_done|rolling)$")
    playlist: bool = True
    confirmed: bool = False


class SeriesPublishAct(BaseModel):
    n: int | None = Field(default=None, ge=1, le=10)


class Reschedule(BaseModel):
    at: str = Field(min_length=10, max_length=40)


class JobCharacter(BaseModel):
    preset: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]+$")   # library/characters/<id>; null = none


class NewCharacter(BaseModel):
    id: str = Field(pattern=NEW_CHAR_RE)
    name: str = Field(min_length=1, max_length=40)
    description: str = Field(min_length=10, max_length=3000)
    identity: str = Field(default="", max_length=1000)
    prompt: str = Field(default="", max_length=4000)
    seed: int = Field(default=4, ge=0, le=2**31 - 1)


class CharacterEdit(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=40)
    description: str | None = Field(default=None, min_length=10, max_length=3000)
    identity: str | None = Field(default=None, max_length=1000)
    prompt: str | None = Field(default=None, max_length=4000)
    seed: int | None = Field(default=None, ge=0, le=2**31 - 1)
    strength: float | None = Field(default=None, ge=0, le=0.9)
    lora_scale: float | None = Field(default=None, ge=0.1, le=1.5)
    ref: str | None = Field(default=None, max_length=120)          # "" = no ref
    voice: str | None = Field(default=None, max_length=40)         # "" = no own voice (config tts.voice)


CHANNEL_RE = r"^[a-z0-9][a-z0-9_-]{0,39}$"


class NewChannel(BaseModel):                                                    # library/channels/<id> (services/catalog/channel.py)
    id: str = Field(pattern=CHANNEL_RE)
    name: str = Field(min_length=1, max_length=80)


class ChannelEdit(BaseModel):
    profile: dict                                                               # the whole channel.json (schemas/channel.schema.json)


class PublishConnect(BaseModel):                                                # POST /api/publish/connect/<platform>
    channel: str | None = Field(default=None, pattern=CHANNEL_RE)              # tài khoản riêng của kênh (CHANNEL-PLAN P3)
    page_id: str | None = Field(default=None, pattern=r"^\d{5,30}$")           # Facebook: Page của kênh đó


class JobChannel(BaseModel):                                                    # PUT /api/jobs/<id>/channel
    channel: str | None = Field(default=None, pattern=CHANNEL_RE)              # None = kênh mặc định
    redo: bool = False                                                          # Brief đã xong: đổi + làm lại từ Research


class EnginePlan(BaseModel):
    engine: str | None = Field(default=None, max_length=10)
    model: str | None = Field(default=None, max_length=300)
    claude_model: str | None = Field(default=None, max_length=10)
    fallback_models: list[str] | None = Field(default=None, max_length=3)       # model dự phòng (services/creative/engine.py)
    stages: dict[str, dict] | None = None


class ClaudeApiSettings(BaseModel):
    """Claude API on / off + budget caps in USD (ADR-0013, PLAN G8.6) — set by the studio owner in the app."""
    enabled: bool
    daily_budget_usd: float = Field(gt=0, le=10_000)
    monthly_budget_usd: float = Field(gt=0, le=10_000)


class StepEdit(BaseModel):
    data: dict | str
    dry_run: bool = False


class LabTry(BaseModel):
    job: str = Field(pattern=r"^\d{4}$")
    stage: str = Field(pattern=r"^[a-z_]{3,20}$")
    model: str = Field(default="", max_length=300)
    timeout_s: int | None = Field(default=None, ge=10, le=7200)


class TtsVoice(BaseModel):
    voice: str = Field(min_length=1, max_length=40)
    provider: str | None = Field(default=None, pattern=r"^(vieneu|zerotts|kokoro)$")   # kokoro → tts.en.voice (ADR-0049)


class MusicNote(BaseModel):
    note: str = Field(default="", max_length=2000)


class BeatLink(BaseModel):
    link: str = Field(..., min_length=1, max_length=300)


class BeatLibrary(BaseModel):
    note: str = Field(default="", max_length=1500)


class KaraokeSettings(BaseModel):
    pitch: bool = True


class BeatVersion(BaseModel):
    model: str = Field(..., max_length=20)


class TakeSinger(BaseModel):
    singer: str = Field(default="", max_length=80)


class LyricsBody(BaseModel):
    lrc: str | None = Field(default=None, max_length=60000)      # timed lines [mm:ss.xx]…
    text: str | None = Field(default=None, max_length=20000)     # plain lyrics (no times)
    offset_s: float | None = None                                # lyrics shown later (+) / earlier (−)


# Tách beat: which file of projects/_beat/<id>/ a URL may name (nothing else of the folder is served)
BEAT_FILES = {"beat": "beat.mp3", "beat_wav": "beat.wav", "removed": "removed.mp3", "video": "video.mp4", "karaoke": "karaoke.mp4",
              "karaoke_audio": "karaoke.m4a"}


class PublishAuto(BaseModel):
    """Tự đăng chọn lúc tạo video (ADR-0036): posted after "Duyệt & đăng" on the finished video."""
    platforms: list[str] = Field(min_length=1, max_length=3)
    privacy: dict[str, str] = Field(default_factory=dict)
    at: str | None = Field(default=None, max_length=40)


SHORT_MAX_S, LONG_STORY_MAX_S = 180, 720                                  # ADR-0050


class DubOptions(BaseModel):                                                    # lồng tiếng truyện (ADR-0059): brief.dub
    link: str | None = Field(default=None, max_length=300)                      # a YouTube link, or
    beat_id: str | None = Field(default=None, pattern=r"^\d{8}-\d{6}-[0-9a-f]{4}$")   # a Tách beat song with its video
    licence: str = Field(pattern=r"^(mine|licensed|private)$")                 # private = never posted
    start_s: float | None = Field(default=None, ge=0, le=36000)
    end_s: float | None = Field(default=None, gt=0, le=36000)
    fit_mode: str | None = Field(default=None, pattern=r"^(blur|crop)$")
    music_db: float | None = Field(default=None, ge=-24, le=0)
    subtitles: bool | None = None
    music: str | None = Field(default=None, pattern=r"^(video|library)$")      # ADR-0061: the video's sound | a library track
    music_track: str | None = Field(default=None, max_length=200)              # library: a file of library/music/


class DubMusic(BaseModel):
    """ADR-0061: the music under a story read over a video — the video's own sound or a library track."""
    music: str = Field(pattern=r"^(video|library)$")
    music_track: str | None = Field(default=None, max_length=200)
    music_db: float | None = Field(default=None, ge=-24, le=0)


class MusicLyricOptions(BaseModel):                                             # lồng nhạc + chạy lyric (ADR-0065)
    bg_kind: str = Field(pattern=r"^(youtube|beat|upload_video|upload_image)$")
    link: str | None = Field(default=None, max_length=300)
    beat_id: str | None = Field(default=None, pattern=r"^\d{8}-\d{6}-[0-9a-f]{4}$")
    bg_file: str | None = Field(default=None, max_length=160)
    audio_kind: str = Field(default="video", pattern=r"^(video|library|upload)$")
    music_track: str | None = Field(default=None, max_length=200)
    audio_file: str | None = Field(default=None, max_length=160)
    lyric_style: str = Field(default="typewriter_left", pattern=r"^(typewriter_left|karaoke_amber|scroll_3line|pop_center|minimal_box)$")
    lyric_pos: str = Field(default="auto", pattern=r"^(auto|top|middle|bottom)$")
    strip_accents: bool = False
    overlay_dim: float = Field(default=0.35, ge=0.0, le=0.7)
    ken_burns: bool = True
    fit_mode: str = Field(default="blur", pattern=r"^(blur|crop)$")
    music_db: float = Field(default=0.0, ge=-24.0, le=0.0)
    start_s: float | None = Field(default=None, ge=0, le=36000)
    end_s: float | None = Field(default=None, gt=0, le=36000)
    licence: str = Field(pattern=r"^(mine|licensed|private)$")


class MusicLyricLineEdit(BaseModel):
    start: float = Field(ge=0)
    end: float = Field(gt=0)
    text: str = Field(max_length=500)


class MusicLyricWordsEdit(BaseModel):
    lines: list[MusicLyricLineEdit] = Field(min_length=1, max_length=1000)


class MusicLyricStyleEdit(BaseModel):
    lyric_style: str | None = Field(default=None, pattern=r"^(typewriter_left|karaoke_amber|scroll_3line|pop_center|minimal_box)$")
    lyric_pos: str | None = Field(default=None, pattern=r"^(auto|top|middle|bottom)$")
    strip_accents: bool | None = None


class NewJob(BaseModel):
    topic: str = Field(min_length=3, max_length=200)
    audience: str | None = Field(default=None, max_length=200)
    duration: int | None = Field(default=None, ge=15, le=LONG_STORY_MAX_S)        # > 180 s: a single 📖 story only (ADR-0050)
    character: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]+$")   # library/characters/<id>
    music: str | None = Field(default=None, pattern=r"^(ai)?$")                 # "ai" = AI music, "" = ask later
    music_track: str | None = Field(default=None, max_length=200)               # a library track (cut at the asset step)
    engine: str | None = Field(default=None, max_length=10)                     # job's engine/model (services/creative/engine.py)
    model: str | None = Field(default=None, max_length=300)
    claude_model: str | None = Field(default=None, max_length=10)
    auto_approve: bool = False                                                  # tự duyệt → ra video luôn (services/orchestrator/auto_approve.py)
    voice: str | None = Field(default=None, max_length=40)                     # giọng riêng của job (services/media/voice_choice.py)
    channel: str | None = Field(default=None, pattern=CHANNEL_RE)              # hồ sơ kênh (services/catalog/channel.py); null = mặc định
    pipeline: str = Field(default="shorts-viral", pattern=r"^(shorts-viral|animation|story-dub|music-lyric)$")
    story: str | None = Field(default=None, max_length=80000)                  # story-dub: the story, read word for word (≤ 40000 cleaned)
    dub: DubOptions | None = None                                              # story-dub: the video and how it is used
    lyrics: str | None = Field(default=None, max_length=40000)                 # music-lyric: lời bài hát / .lrc / .srt (ADR-0065)
    music_lyric: MusicLyricOptions | None = None                               # music-lyric: nền video/ảnh, nhạc, mẫu lyric
    cast: list[str] | None = Field(default=None, max_length=4)                 # animation: approved puppets
    aspect: str | None = Field(default=None, pattern=r"^(9:16|16:9)$")
    # story = truyện ngắn hư cấu (ADR-0043) · a cartoon (ADR-0053 K4): facts / story / lesson / values (libs/contracts/kids.py)
    mode: str | None = Field(default=None, pattern=r"^(facts|story|lesson|values)$")
    lesson_kind: str | None = Field(default=None, pattern=r"^(letters|numbers|math|recognize)$")   # mode lesson
    outline: str | None = Field(default=None, max_length=16000)                # sườn kịch bản & nhân vật (≤ 12000 after cleaning, ADR-0048)
    language: str | None = Field(default=None, pattern=r"^(vi|en)$")          # ngôn ngữ của video (ADR-0049); None = vi; en: truyện lẻ
    publish_auto: PublishAuto | None = None                                    # tự đăng (ADR-0036); None = như cũ


class AutoMode(BaseModel):
    on: bool


# ---------------------------------------------------------------- hoạt hình rối 2D (docs/ANIMATION-PLAN.md A6–A7)
PUPPET_RE = r"^[a-z0-9_-]{1,40}$"
SHEET_RE = re.compile(r"^[\w .()-]{1,120}\.(jpg|jpeg|png|webp)$", re.I)
# the cartoon page (build/anim/index.html): its own inline GSAP timeline runs, nothing can be fetched or posted from it
ANIM_PAGE_CSP = ("default-src 'self'; script-src 'self' 'unsafe-inline'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                 "media-src 'self'; font-src 'self'; connect-src 'none'; form-action 'none'; frame-ancestors 'self'")


class PuppetEdit(BaseModel):
    voice: str | None = Field(default=None, max_length=40)
    voice_en: str | None = Field(default=None, pattern=r"^([ab][fm]_[a-z]{2,20})?$")   # Kokoro, "" = bỏ (ADR-0062)
    approve: bool = False


class PuppetAnswer(BaseModel):
    text: str = Field(min_length=20, max_length=200_000)
    force: bool = False


class AnimLine(BaseModel):
    id: str = Field(pattern=r"^[a-z0-9_-]{1,20}$")
    who: str | None = Field(default=None, pattern=PUPPET_RE)
    narration: str | None = Field(default=None, max_length=600)
    subtitle_text: str | None = Field(default=None, max_length=600)
    emotion: str | None = Field(default=None, max_length=20)
    pose: str | None = Field(default=None, max_length=20)
    action: str | None = Field(default=None, max_length=20)


class AnimLines(BaseModel):
    lines: list[AnimLine] = Field(min_length=1, max_length=100)


class AnimCard(BaseModel):                                                       # ADR-0053 K2: đổi / bỏ ảnh trên app
    scene: int = Field(ge=0, le=50)
    index: int = Field(ge=0, le=20)
    action: str = Field(pattern=r"^(other|remove|note)$")                       # ảnh khác · bỏ thẻ · thành thẻ chữ
    query: str | None = Field(default=None, max_length=120)                     # other: the words to search Commons
    text: str | None = Field(default=None, max_length=80)                       # note: the line of big text


def anim_sheet(name: str) -> Path:
    """A design sheet of the PROMPT folder by its NAME only (never a path from the browser)."""
    from libs.contracts import animation as puppet_make        # prompt_dir: read side (ADR-0018)
    folder = puppet_make.prompt_dir()
    if not folder or not SHEET_RE.match(name) or "/" in name or "\\" in name:
        raise HTTPException(status_code=404, detail="Không thấy bảng thiết kế")
    f = folder / name
    if not f.is_file():
        raise HTTPException(status_code=404, detail="Không thấy bảng thiết kế")
    return f


def anim_overview(tasks=None, store: Store | None = None, cfg: dict | None = None) -> dict:
    """Everything the tab "Làm hoạt hình 2D" lists: characters, design sheets, backgrounds, cartoon jobs and series.
    The puppets are media's (ports.media(), ADR-0018); the series creative's."""
    from libs.contracts import animation as A
    from libs.contracts import series
    from libs.platform import artifacts
    media = ports.media()
    active = [t for t in (tasks.active() if tasks else []) if t["kind"].startswith("anim_")]
    puppets = []
    for pid in media.puppet_list():
        try:
            meta = media.puppet_load(pid)[0]
        except A.AnimError as exc:
            puppets.append({"id": pid, "name": pid, "error": str(exc)[:300]})
            continue
        d = media.puppet_dir(pid)
        mt = lambda f: int((d / f).stat().st_mtime) if (d / f).is_file() else 0    # noqa: E731
        src = Path(str(meta.get("source_sheet") or "").replace("\\", "/")).name or None
        puppets.append({"id": pid, "name": meta["name"], "status": meta.get("status") or "approved", "voice": meta.get("voice"),
                        "voice_en": meta.get("voice_en"),                 # Kokoro, hoạt hình tiếng Anh (ADR-0062)
                        "species": meta.get("species"), "tagline": meta.get("tagline"), "description": meta.get("description"),
                        "personality": meta.get("personality") or [], "traits": meta.get("traits") or [], "sheet": src,
                        "preview_v": mt("preview.png"), "compare_v": mt("compare.png"), "avatar_v": mt("avatar.png")})
    folder = A.prompt_dir()
    sheets, sheet_error = [], None
    try:
        made = {p["sheet"].lower(): p["id"] for p in puppets if p.get("sheet")}
        sheets = [{"name": f.name, "puppet": made.get(f.name.lower()),
                   "busy": any(t["params"].get("sheet") == f.name for t in active if t["kind"] == "anim_character")}
                  for f in media.puppet_sheets(folder)] if folder else []
    except A.MakeError as exc:
        sheet_error = str(exc)
    st = artifacts.store()                                        # ADR-0021
    jobs = []
    for jid in job_ids():
        if jobcli.pipeline_name(jid) != "animation":
            continue
        try:
            brief = st.read_json(jid, "brief.json", default=None) or {}
        except ValueError:                                         # _load(): unreadable = none
            brief = {}
        rows = jobcli.rows(jid)
        nxt = next((r for r in rows if r["status"] != "completed"), None)
        row = store.get(jid) if store else None
        jobs.append({"id": jid, "topic": brief.get("topic"), "cast": brief.get("cast") or [], "aspect": brief.get("aspect") or "9:16",
                     "channel": brief.get("channel"), "done": sum(r["status"] == "completed" for r in rows), "total": len(rows),
                     "next": nxt and {"stage": nxt["stage"], "status": nxt["status"], "by": nxt["by"]},
                     "state": (row or {}).get("state"), "final": st.exists(jid, "final.mp4"),
                     "episode": (series.episode_of(jid) or {}).get("n")})
    cartoons = [{"id": d["id"], "theme": d["theme"], "state": d["state"], "episodes": len(d.get("episodes") or []),
                 "made": sum(1 for e in d.get("episodes") or [] if e.get("status") == "done"),
                 "cast": (d.get("settings") or {}).get("cast") or []}
                for d in ports.creative().series_list_all() if (d.get("settings") or {}).get("pipeline") == "animation"]
    return {"puppets": puppets, "sheets": sheets, "sheet_error": sheet_error, "prompt_dir": str(folder) if folder else None,
            "backgrounds": sorted(f.stem for f in A.BACKGROUNDS.glob("*.svg")), "engine": A.default_engine(),
            "voices": voice_options(), "jobs": sorted(jobs, key=lambda j: j["id"], reverse=True), "series": cartoons,
            # the newest try of each voice (Kho giọng / task tts_try) → ▶ next to the voice picker
            "samples": {x["voice"]: {"name": x["name"], "mtime": int(x["mtime"])} for x in reversed(voices(cfg or {}).get("samples") or [])
                        if x.get("voice")},
            "tasks": [{"id": t["id"], "kind": t["kind"], "title": t["title"], "state": t["state"], "job_id": t.get("job_id"),
                       "params": t.get("params") or {}} for t in active]}


class NewSeries(BaseModel):                                                     # docs/SERIES-PLAN.md S1
    theme: str = Field(min_length=3, max_length=200)
    outline: str | None = Field(default=None, max_length=16000)                  # nhân vật & phác thảo (≤ 12000 after cleaning)
    # story = truyện nhiều tập (S5, services/creative/story.py) · lesson / values: a cartoon series for children (ADR-0053 K6)
    mode: str = Field(default="facts", pattern=r"^(facts|story|lesson|values)$")
    lesson_kind: str | None = Field(default=None, pattern=r"^(letters|numbers|math|recognize)$")   # mode lesson
    episodes: int = Field(default=5, ge=3, le=10)
    duration: int = Field(default=60, ge=15, le=180)
    audience: str | None = Field(default=None, max_length=200)
    character: str | None = Field(default=None, pattern=r"^[A-Za-z0-9_-]+$")
    channel: str | None = Field(default=None, pattern=CHANNEL_RE)              # every episode's channel profile
    voice: str | None = Field(default=None, max_length=40)
    music: str | None = Field(default=None, pattern=r"^(ai|library)?$")       # "ai" = AI music · "library" = each episode picks a track
    music_track: str | None = Field(default=None, max_length=200)               # one library track for every episode
    engine: str | None = Field(default=None, max_length=10)
    model: str | None = Field(default=None, max_length=300)
    claude_model: str | None = Field(default=None, max_length=10)
    fallback_models: list[str] | None = Field(default=None, max_length=3)       # model dự phòng (local-ai), in order
    auto_approve: bool = True
    review_plan: bool = True
    max_tokens: int | None = Field(default=None, ge=1000, le=100_000_000)       # token budget of the series (S4)
    auto_retry: int = Field(default=2, ge=0, le=3)                             # a failed episode runs again by itself
    on_fail: str = Field(default="pause", pattern=r"^(pause|skip)$")           # still failing: pause | skip and go on
    start: bool = True                                                          # start the planning task right away
    pipeline: str = Field(default="shorts-viral", pattern=r"^(shorts-viral|animation)$")   # animation = hoạt hình rối (A5)
    cast: list[str] | None = Field(default=None, max_length=4)                 # animation: approved puppet ids
    aspect: str | None = Field(default=None, pattern=r"^(9:16|16:9)$")


class SeriesEpisode(BaseModel):
    title: str = Field(min_length=1, max_length=120)
    question: str = Field(default="", max_length=300)                          # story series: optional (facts: QA needs it)
    angle: str = Field(min_length=1, max_length=500)
    fact_ids: list[str] = Field(default_factory=list, max_length=10)
    beats: list[str] = Field(default_factory=list, max_length=8)                # story series: diễn biến của tập
    lesson: dict | None = None                                                  # lesson course: {goal, items} (ADR-0053 K6)
    recap: str = Field(default="", max_length=300)
    open_loop: str = Field(default="", max_length=300)


class SeriesPlanEdit(BaseModel):
    title: str | None = Field(default=None, max_length=120)
    hashtag: str | None = Field(default=None, max_length=41)
    episodes: list[SeriesEpisode] = Field(min_length=1, max_length=10)


class PlanAnswer(BaseModel):
    text: str = Field(min_length=20, max_length=200_000)                         # <<<FILE series_plan.json>>> … <<<END>>>


class SeriesAction(BaseModel):
    action: str = Field(pattern=r"^(approve_plan|replan|cancel|pause|resume|skip|set_budget|set_retry|set_music|set_mode|set_engine|fix_advice|set_outline|set_channel)$")
    channel: str | None = Field(default=None, pattern=CHANNEL_RE)              # set_channel: None = kênh mặc định
    outline: str | None = Field(default=None, max_length=16000)                  # set_outline ("" = none)
    advice: list[str] | None = Field(default=None, max_length=30)               # fix_advice: ids (a1…); [] / None = all
    advice_rev: str | None = Field(default=None, pattern=r"^[0-9a-f]{10}$")      # fix_advice: series.advice_rev the person saw
    engine: str | None = Field(default=None, max_length=10)                     # set_engine: "" = config / máy
    model: str | None = Field(default=None, max_length=300)
    claude_model: str | None = Field(default=None, max_length=10)
    replan: bool = False                                                        # set_engine: plan again right away
    fallback_models: list[str] | None = Field(default=None, max_length=3)       # set_engine: model dự phòng ([] = none)
    mode: str | None = Field(default=None, pattern=r"^(facts|story|lesson|values)$")   # set_mode: đổi loại series (S5) + lập lại kế hoạch
    feedback: str | None = Field(default=None, max_length=2000)
    max_tokens: int | None = Field(default=None, ge=1000, le=100_000_000)       # set_budget: None = no limit
    auto_retry: int | None = Field(default=None, ge=0, le=3)                    # set_retry
    on_fail: str | None = Field(default=None, pattern=r"^(pause|skip)$")
    music: str | None = Field(default=None, pattern=r"^(ai|library)?$")        # set_music: "" = config · ai · library
    music_track: str | None = Field(default=None, max_length=200)               # set_music: one library track


class JobAction(BaseModel):
    action: str = Field(pattern=r"^(approve|pick|feedback|music|music_switch|fix|resume|reopen|pause|cancel)$")
    fix: str | None = Field(default=None, pattern=r"^[a-z_]{3,30}$")              # fix: id of a cách sửa (services/orchestrator/fixes.py)
    track: str | None = Field(default=None, max_length=200)                    # music_switch: library track ("" = best fit)
    angle: str | None = Field(default=None, pattern=r"^a\d$")
    text: str | None = Field(default=None, max_length=2000)
    pick: str | None = Field(default=None, pattern=r"^(ai|list|keep|track|\d{1,2})$")      # track = by name (`track`)
    start: str | None = Field(default=None, max_length=10)                     # music cut start, e.g. 0:45
    length: str | None = Field(default=None, max_length=10)


def approve_stage(job_id: str, angle: str | None, stage: str | None = None) -> dict:
    """ApproveStage v1 (ADR-0020): the UI approves the stage a local job waits on (stage None = the one waiting)."""
    return {"version": 1, "job_id": job_id, "stage": stage, "angle": angle, "by": "UI"}


def _local_approve(job_id: str, angle: str | None) -> str:
    # local jobs (stage.sh / chat) have no runner row
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        rc = ports.creative().stage_cli_approve_message(approve_stage(job_id, angle))
    out = buf.getvalue().strip()
    if rc != 0:
        raise HTTPException(status_code=409, detail=out or "Không duyệt được")
    return out


def act(store: Store, runner, owner: str, job_id: str, a: JobAction) -> str:
    row = store.get(job_id)
    if row is None and a.action in ("approve", "pick"):
        return _local_approve(job_id, a.angle if a.action == "pick" else None)
    if row is None and a.action == "reopen":
        raise HTTPException(status_code=409, detail=f"Job #{job_id} chưa giao cho runner — không có gì để mở lại")
    if row is None and a.action in ("feedback", "cancel", "music", "pause"):
        hint = {"feedback": f"./scripts/stage.sh run {job_id} <stage> --feedback \"…\"",
                "music": f"./scripts/assets.sh {job_id} --only music --music file|ai --force",
                "cancel": "job này không do runner chạy, không có gì để huỷ",
                "pause": "job này không do runner chạy, không có gì để dừng"}[a.action]
        raise HTTPException(status_code=409, detail=f"Job #{job_id} làm trên máy (stage.sh), chưa giao cho runner. "
                                                    f"Bấm \"Giao cho runner\" (resume) trước, hoặc: {hint}")
    args: dict = {}
    if a.action == "pick":
        if not a.angle:
            raise HTTPException(status_code=422, detail="Thiếu góc (angle: a1/a2/a3)")
        args = {"angle": a.angle}
    elif a.action == "feedback":
        if not (a.text or "").strip():
            raise HTTPException(status_code=422, detail="Thiếu nội dung góp ý")
        args = {"text": a.text.strip()}
    elif a.action == "music":
        args = {"pick": a.pick or "list", **({"from": a.start} if a.start else {}), **({"length": a.length} if a.length else {}),
                **({"track": a.track.strip()} if a.track else {})}
    elif a.action == "music_switch":                       # stop the AI music being made → library (Runner._switch_music)
        args = {"track": (a.track or "").strip(), **({"from": a.start} if a.start else {}), **({"length": a.length} if a.length else {})}
    elif a.action == "fix":                                # one of the fixes of a failed job (Runner._fix)
        if not a.fix:
            raise HTTPException(status_code=422, detail="Thiếu cách sửa (fix)")
        args = {"fix": a.fix, "confirm": "1"}                 # the web UI asked already (ConfirmDialog)
    elif a.action == "cancel":
        args = {"confirm": "1"}                              # the UI asked already (ConfirmDialog)
    return runner.handle(Command(a.action, job=job_id, args=args), row["user_id"] if row else owner)


def delete_job(store: Store, job_id: str) -> str:
    """Move the job folder to _trash/. The caller checks first that nothing works on it (router: not_busy)."""
    row = store.get(job_id)
    if row and row["state"] == "running":
        raise HTTPException(status_code=409, detail=f"Job #{job_id} đang chạy bước {row.get('stage')} — huỷ (cancel) trước rồi xoá")
    if row:
        store.update(job_id, state="cancelled")              # the runner can no longer pick it up while it is moved
    src = data_dir() / job_id
    trash = data_dir() / "_trash"
    trash.mkdir(exist_ok=True)
    dst = _free(trash / f"{job_id}-{time.strftime('%Y%m%d-%H%M%S')}")
    shutil.move(str(src), str(dst))
    if row:
        store.delete(job_id)
    return str(dst.relative_to(data_dir()))


# ---------------------------------------------------------------- router
class PublicUrlBody(BaseModel):
    url: str = Field("", max_length=300)
    line: bool = True                               # also set + test the OA's webhook (LINE Messaging API)


def router(store: Store, runner, *, line_configured: Callable[[], bool] = lambda: False, token: str | None = None,
           owner: str = "", tasks: TaskManager | None = None,
           service_status: Callable[[], dict] | None = None) -> APIRouter:
    token = token or secrets.token_urlsafe(24)
    guard = make_guard(token)
    r = APIRouter(prefix="/api")
    g = [Depends(guard)]


    # ---- edit / restore a step, bản nháp / phát hành (services/orchestrator/steps.py, services/orchestrator/releases.py) — docs/STEP-EDIT-PLAN.md E2
    def job_or_404(job_id: str) -> str:
        if not JOB_RE.match(job_id) or not (data_dir() / job_id).is_dir():
            raise HTTPException(status_code=404, detail=f"Không thấy job {job_id}")
        return job_id

    def not_busy(job_id: str) -> None:
        row = store.get(job_id)
        if row and row["state"] in ("running", "queued", "waiting_agent"):
            raise HTTPException(status_code=409, detail=f"Runner đang chạy (hoặc sắp chạy) job #{job_id} — đợi xong hoặc huỷ trước")
        if tasks and any(t["job_id"] == job_id for t in tasks.active()):
            raise HTTPException(status_code=409, detail=f"Job #{job_id} đang có tác vụ chạy — đợi xong hoặc huỷ trước")

    def runner_waits(job_id: str) -> None:
        runner.mark_edited(job_id)                               # job state only through the Runner (AGENTS rule 7)


    # ---- background tasks (services/orchestrator/tasks.py): whitelisted kinds only, never a command line from the browser
    def need_tasks() -> TaskManager:
        if tasks is None:
            raise HTTPException(status_code=503, detail="Gateway này chưa bật bộ chạy tác vụ")
        return tasks


    # the endpoints, by domain: services/bff/routes/ (PLAN G3.3)
    from services.bff import routes as bff_routes
    bff_routes.register_all(r, bff_routes.Ctx(
        store=store, runner=runner, tasks=tasks, owner=owner, token=token, line_configured=line_configured, g=g,
        job_or_404=job_or_404, not_busy=not_busy, runner_waits=runner_waits, need_tasks=need_tasks,
        service_status=service_status))
    return r


# ---------------------------------------------------------------- đăng nhập nền tảng đăng bài: nơi nhận redirect
OAUTH_PAGE = ("<!doctype html><meta charset='utf-8'><title>AI Film Studio</title><body style='font:16px system-ui;"
              "margin:40px;max-width:640px'><h2>{title}</h2><p>{text}</p><p>Đóng tab này, quay lại trang "
              "<b>Trạng thái &amp; cấu hình</b> của studio.</p></body>")


def publish_oauth_router() -> APIRouter:
    """Where Meta / TikTok send the browser back after login (docs/PUBLISH-PLAN.md §5). These two routes cannot use
    the UI token: the redirect comes from another site and the cookie lives on 127.0.0.1, not on localhost / ngrok.
    What protects them instead: a single-use state of 10 minutes made by connect.start() (services/publish/connect.py),
    and the Facebook one answers on this machine only. Nothing here returns a token."""
    r = APIRouter()

    def page(platform: str, request: Request):
        from html import escape
        from libs.contracts import publishing
        from libs.contracts.publishing import LABEL
        try:
            acc = ports.publish().connect_finish(platform, dict(request.query_params))
            body, code = OAUTH_PAGE.format(title=f"✓ Đã kết nối {LABEL[platform]}", text=escape(acc["name"])), 200
        except publishing.PublishError as exc:
            body, code = OAUTH_PAGE.format(title=f"✘ Chưa kết nối {LABEL[platform]}", text=escape(str(exc))), 400
        return Response(body, status_code=code, media_type="text/html; charset=utf-8",
                        headers={"Cache-Control": "no-store", "Referrer-Policy": "no-referrer"})

    @r.get("/api/publish/oauth/facebook/callback", include_in_schema=False)
    def facebook_callback(request: Request):
        if not is_local(request):
            raise HTTPException(status_code=404)
        return page("facebook", request)

    @r.get("/publish/oauth/tiktok/callback", include_in_schema=False)
    def tiktok_callback(request: Request):
        return page("tiktok", request)                  # through ngrok (TikTok needs HTTPS): the state is the guard

    return r


# ---------------------------------------------------------------- static UI (ui/), local-only like the API
UI_DIR = PROJECT_ROOT / "ui"
# Games (ADR-0007): apps/game/, served under /ui/ as when they were in ui/ (/ui/duti_pain.html, /ui/games/…) — for the
# old UI, the Expo app (iframe / WebView) and the Vercel deploys alike.
GAME_DIR = PROJECT_ROOT / "apps" / "game"
UI_TYPES = {".js": "text/javascript; charset=utf-8", ".css": "text/css; charset=utf-8", ".html": "text/html; charset=utf-8"}
# Any other page under ui/ or apps/game/ (games like duti_pain.html — they load scripts from CDNs) runs in a sandbox: an opaque origin,
# even when opened directly, so a third-party script there never sees the UI's token cookie nor calls /api with it.
SANDBOX_PAGE = {"Content-Security-Policy": "sandbox allow-scripts allow-pointer-lock allow-modals"}
# Files that never change under their name (version / content hash in it): the browser keeps them a year instead of
# asking again on every page load (each ask = one round trip through the tunnel).
IMMUTABLE_RE = re.compile(r"^(vendor/[\w.-]*-\d+\.\d+\.\d+[\w.-]*\.(js|css)|games/[\w-]+/voice/[0-9a-f]{16}\.mp3)\Z")
# What a sandboxed game page loads (no cookie: opaque origin) — no data in them, served without the remote login.
OPEN_UI_RE = re.compile(r"^(games/[\w./-]+|vendor/[\w.-]+|[\w-]+\.html)\Z")
# With the Expo app at /ui/ (PLAN U3): a game page of ui/ (+ its games/ files) is still served at /ui/<page>, sandboxed
# as above, so the app embeds it at the same URL as before. Files of the export win (index.html, dashboard.html…).
GAME_PAGE_RE = re.compile(r"^(games/[\w./-]+|[\w-]+\.html)\Z")


def game_file(path: str) -> bool:
    """`/ui/<path>` = a game page / game file of apps/game/ (legacy_file serves it from there, pages sandboxed)?"""
    return bool(GAME_PAGE_RE.match(path)) and path != "index.html" and ".." not in path.split("/") \
        and (GAME_DIR / path).is_file()


def game_page(path: str) -> bool:
    """`/ui/<path>` with the Expo app: a game page / game file (served by legacy_file, sandboxed)? The export wins."""
    return game_file(path) and not (APP_DIST / path).is_file()


def ui_cache(path: str) -> str:
    return "public, max-age=31536000, immutable" if IMMUTABLE_RE.match(path) else "no-cache"


# ---------------------------------------------------------------- the new app (Expo web export, PLAN U0, ADR-0010 §4)
# `npx expo export -p web` → apps/app/dist (output "static": one HTML page per route + hashed bundles under _expo/).
# `/ui/` serves it when DUTI_UI_APP=expo and the export exists; otherwise the old ui/ (default until the new app has
# its screens — U1…U3). The old ui/ is always at `/ui-legacy/` too, so both can be compared screen by screen.
APP_DIST = PROJECT_ROOT / "apps" / "app" / "dist"
APP_TYPES = {**UI_TYPES, ".json": "application/json", ".map": "application/json", ".svg": "image/svg+xml",
             ".png": "image/png", ".jpg": "image/jpeg", ".ico": "image/x-icon", ".ttf": "font/ttf", ".woff2": "font/woff2"}
APP_IMMUTABLE_RE = re.compile(r"^_expo/static/.+-[0-9a-f]{8,}\.(js|css)\Z|^assets/.+\.[0-9a-f]{16,}\.\w+\Z")
# the bundle of a dynamic route is named after it ("[id]-<hash>.js", "+not-found-<hash>.js"): brackets / plus allowed
# for those file names only — never for pages (a template name like videos/[id].html is not a URL)
APP_CHUNK_RE = re.compile(r"^_expo/static/(js|css)/web/[A-Za-z0-9_.\-\[\]+]+\.(js|css)\Z")


def app_chunk(rel: str) -> Path:
    """A route bundle of the export (APP_CHUNK_RE); 400 for any other name, 404 when it is not a file of the export."""
    if not APP_CHUNK_RE.match(rel) or ".." in rel.split("/"):
        raise HTTPException(status_code=400, detail="đường dẫn không hợp lệ")
    root = APP_DIST.resolve()
    f = (root / rel).resolve()
    if root not in f.parents or not f.is_file():
        raise HTTPException(status_code=404)
    return f


def ui_app() -> str:
    """Which UI `/ui/` serves: "expo" (DUTI_UI_APP=expo and apps/app/dist exists) or "legacy" (ui/)."""
    want = os.environ.get("DUTI_UI_APP", "legacy").strip().lower()
    return "expo" if want == "expo" and (APP_DIST / "index.html").is_file() else "legacy"


def _route_pattern(rel: str) -> tuple[re.Pattern, int, int]:
    """`videos/[id].html` → (regex of the URL path, dynamic segments, -length): static routes win over dynamic ones."""
    stem = rel[: -len(".html")]
    parts = [p for p in stem.split("/") if p != "index"]
    rx, dyn = [], 0
    for p in parts:
        if re.fullmatch(r"\[\.\.\.[\w-]+\]", p):
            rx.append(r".+")
            dyn += 2
        elif re.fullmatch(r"\[[\w-]+\]", p):
            rx.append(r"[^/]+")
            dyn += 1
        elif re.fullmatch(r"\([\w-]+\)", p):                 # route group: not in the URL
            continue
        else:
            rx.append(re.escape(p))
    return re.compile("/".join(rx) + r"\Z"), dyn, -len(parts)


def app_page(path: str, dist: Path | None = None) -> tuple[Path, int] | None:
    """The page rendered at build time for a URL path of the app (`videos/0003` → `videos/[id].html`), + status.

    Only file names found in the export are opened (the URL is matched, never joined to a path); an unknown path →
    `+not-found.html` with 404."""
    root = (dist or APP_DIST).resolve()
    pages = [p.relative_to(root).as_posix() for p in root.rglob("*.html")]
    clean = path.strip("/")
    best = None
    for rel in pages:
        if rel.startswith("_") or rel.startswith("+"):
            continue
        rx, dyn, neg = _route_pattern(rel)
        if rx.match(clean) and (best is None or (dyn, neg) < best[0]):
            best = ((dyn, neg), rel)
    if best:
        return root / best[1], 200
    nf = root / "+not-found.html"
    return (nf, 404) if nf.is_file() else None


def ui_router() -> APIRouter:
    r = APIRouter()

    from services.bff import remote

    def local_only(request: Request) -> None:
        if allowed(request):
            return
        if ports.edge().public_url_on_public_port(request.scope):
            raise HTTPException(status_code=404)
        # from another device (dev tunnel on the UI port): the login page — it says how to turn it on when it is off
        raise HTTPException(status_code=303, headers={"Location": "/remote/login"})

    @r.get("/", include_in_schema=False)
    def root(request: Request):
        # people open http://127.0.0.1:8080/ (what run.sh's port suggests) → send them to the UI.
        if allowed(request):
            return RedirectResponse("/ui/")
        if ports.edge().public_url_on_public_port(request.scope):
            raise HTTPException(status_code=404)        # the public port: nothing to see there for the internet
        return RedirectResponse("/remote/login", status_code=303)

    def _login_response(msg: str = "", code: int = 200, request: Request | None = None) -> Response:
        plain = bool(request) and request.url.scheme == "http"
        return Response(remote.login_page(msg, disabled=not remote.enabled(), plain_http=plain), status_code=code,
                        media_type="text/html; charset=utf-8", headers=remote.LOGIN_HEADERS)

    @r.get("/remote/login", include_in_schema=False)
    def remote_login_page(request: Request):
        if allowed(request):
            return RedirectResponse("/ui/", status_code=303)
        return _login_response(request=request)

    @r.post("/remote/login", include_in_schema=False)
    async def remote_login(request: Request):
        from urllib.parse import parse_qs
        if not remote.enabled():
            return _login_response(code=403)
        if request.headers.get("sec-fetch-site") not in (None, "same-origin", "none"):
            return _login_response("Yêu cầu từ trang khác — mở lại trang đăng nhập.", 403)
        ip = remote.client_ip(request)
        wait = remote.locked(ip)
        if wait:
            return _login_response(f"Sai quá nhiều lần — thử lại sau {max(1, wait // 60)} phút.", 429)
        raw = await request.body()
        form = parse_qs(raw[:4096].decode("utf-8", "replace"))
        given, code = (form.get("password") or [""])[0], (form.get("code") or [""])[0]
        if not remote.check_password(ip, given, code=code):
            print(f"remote login FAILED from {ip}", flush=True)
            return _login_response("Sai mật khẩu hoặc mã xác thực." if remote.totp_on() else "Sai mật khẩu.", 401, request)
        print(f"remote login ok from {ip}", flush=True)
        resp = RedirectResponse("/ui/", status_code=303)
        resp.set_cookie(remote.COOKIE, remote.make_cookie(), max_age=remote.SESSION_S, httponly=True, samesite="strict",
                        secure=request.url.scheme == "https", path="/")
        return resp

    @r.post("/remote/logout", include_in_schema=False)
    def remote_logout():
        resp = RedirectResponse("/remote/login", status_code=303)
        resp.delete_cookie(remote.COOKIE, path="/")
        resp.delete_cookie(COOKIE, path="/")
        return resp

    device_fails: list[float] = []

    @r.get("/remote/device", include_in_schema=False)
    def remote_device(request: Request, t: str = ""):
        """A paired phone's WebView trades its 60 s ticket for the studio_device cookie (ADR-0045), then opens the page
        the ticket was made for. Wrong tickets are throttled like pairing codes. (Never on the public port: PublicPortOnly.)"""
        from services.bff import repo
        now = time.time()
        device_fails[:] = [x for x in device_fails if now - x < 600]
        if len(device_fails) >= 10:
            return Response("Sai vé quá nhiều lần — đợi 10 phút.", status_code=429, media_type="text/plain; charset=utf-8")
        got = repo.spend_ticket(t[:100])
        if got is None or not web_next_ok(got[1]):
            device_fails.append(now)
            return Response("Vé WebView sai, đã dùng hoặc hết hạn — mở lại từ app.", status_code=403,
                            media_type="text/plain; charset=utf-8")
        device_id, nxt = got
        resp = RedirectResponse(nxt, status_code=303)
        resp.set_cookie(remote.DEVICE_COOKIE, remote.make_device_cookie(device_id), max_age=remote.SESSION_S, httponly=True,
                        samesite="strict", secure=request.url.scheme == "https", path="/")
        resp.headers["Cache-Control"] = "no-store"
        resp.headers["Referrer-Policy"] = "no-referrer"
        return resp

    @r.get("/favicon.ico", include_in_schema=False)
    def favicon():
        return Response(status_code=204)                 # the UI ships an inline SVG icon; stop the 404 noise

    @r.get("/ui", dependencies=[Depends(local_only)])
    def ui_root():
        return RedirectResponse("/ui/")

    @r.get("/ui-legacy", dependencies=[Depends(local_only)])
    def ui_legacy_root():
        return RedirectResponse("/ui-legacy/")

    @r.get("/ui-legacy/{path:path}")
    def ui_legacy_file(path: str, request: Request):
        return legacy_file(path, request)

    @r.get("/ui/{path:path}")
    def ui_file(path: str, request: Request):
        if ui_app() == "expo" and not game_page(path):
            return app_file(path, request)
        return legacy_file(path, request)

    def app_file(path: str, request: Request):
        local_only(request)                              # the whole app needs this machine / the remote login
        if path and not path.endswith("/") and "." in path.rsplit("/", 1)[-1]:
            # a file of the export (bundle, font, image); route bundles may carry [ ] / + in their names
            f = app_chunk(path) if APP_CHUNK_RE.match(path) else safe_file(APP_DIST, path)
            cache = "public, max-age=31536000, immutable" if APP_IMMUTABLE_RE.match(path) else "no-cache"
            return FileResponse(f, media_type=APP_TYPES.get(f.suffix.lower()), headers={"Cache-Control": cache})
        if path and not PATH_RE.match(path):
            raise HTTPException(status_code=400, detail="đường dẫn không hợp lệ")
        page = app_page(path)
        if not page:
            raise HTTPException(status_code=404)
        # pages: no-cache (a new export replaces them in place); their bundles are hashed (cached a year)
        return FileResponse(page[0], status_code=page[1], media_type=UI_TYPES[".html"], headers={"Cache-Control": "no-cache"})

    def legacy_file(path: str, request: Request):
        f = safe_file(GAME_DIR, path) if game_file(path) else safe_file(UI_DIR, path or "index.html")
        sandboxed = f.suffix.lower() == ".html" and f.resolve() != (UI_DIR / "index.html").resolve()
        # a game page and what it loads (sandboxed → no cookie reaches us): open; the UI itself needs this machine / login
        if not (OPEN_UI_RE.match(path) and (sandboxed or f.suffix.lower() != ".html")):
            local_only(request)
        # no-cache: the UI has no build step, so a stale cached module would mix old and new code (versioned files: 1 year)
        extra = SANDBOX_PAGE if sandboxed else {}
        return FileResponse(f, media_type=UI_TYPES.get(f.suffix.lower()), headers={"Cache-Control": ui_cache(path), **extra})

    return r
