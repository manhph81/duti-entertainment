"""FastAPI gateway: LINE webhook + signed media + background runner thread.

  uv run python -m services.bff.serve        (scripts/dev.sh) — UI port 8080 + public port 8081 (services/bff/serve.py)

Public address: VS Code → Ports forwards line.public_port as Public; the URL is typed in the web UI (services/edge/public_url.py).
Env (.env): LINE_CHANNEL_SECRET, LINE_CHANNEL_ACCESS_TOKEN, LINE_OWNER_USER_ID (alias LINE_USER_ID).
Only the owner's userId is served; everyone else is ignored. No owner configured → nobody is served.
"""

from __future__ import annotations

import asyncio
import json
import os
import secrets
import traceback
from collections import OrderedDict
from contextlib import asynccontextmanager

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import FileResponse, JSONResponse

from services.bff import api
from services.notify import line_api
from services.edge import media
from libs.contracts.commands import Command, parse_postback, parse_text
from services.orchestrator.runner import Runner, recover_interrupted, say
from services.orchestrator.store import Store
from services.orchestrator.tasks import TaskManager
from libs.platform import capabilities, daily_limit_warning
from services.orchestrator import orphans
from services.edge import public_url
from services.edge.supervisor import Supervisor     # service processes (ADR-0024, G5)
from services.edge.port import EdgeAdapter
from libs.common import rpc
from libs.contracts.notify import PortLine
from libs.contracts.ports.edge import EdgePort
from libs.contracts.ports.orchestrator import OrchestratorPort
from libs.platform.env import get_secret
from libs.common import ports                       # orchestrator engine: Temporal (ADR-0022, ADR-0030)

LINE_CS = get_secret("LINE_CHANNEL_SECRET") or ""
OWNER = get_secret("LINE_OWNER_USER_ID") or get_secret("LINE_USER_ID") or ""
BASE_URL = f"http://localhost:{public_url.ui_port()}"     # until a public address is set (runner reads public_url.get())
# No channel secret → a random per-process key: signed URLs then only work until restart, but nobody can
# forge them through the tunnel (a fixed fallback string would be public in the repo).
MEDIA_SECRET = LINE_CS or secrets.token_hex(32)

store = Store()
# notify as its own process (ADR-0025): the LINE token is read there only; else the client of the source, in-process
line = PortLine() if "notify" in rpc.children() else line_api.LineClient(get_secret("LINE_CHANNEL_ACCESS_TOKEN"))
runner = Runner(store, line, BASE_URL, MEDIA_SECRET)
runner.app_push = lambda title, body, data: ports.notify().app_push(title, body, data)   # paired phones (PLAN U4)
tasks = TaskManager()                                       # web UI background tasks (services/orchestrator/tasks.py)
_service_supervisor: Supervisor | None = None


def _publish_ticks() -> None:
    """Scheduled posts once (PB7, services/orchestrator/publish_tick.py): TikTok at its time, YouTube / Facebook state
    after it — every 30 s: the "publish" StudioTickWorkflow (Temporal, G4.3a)."""
    from services.orchestrator import publish_tick, series_publish

    def notify(job: str, text: str) -> None:
        say(job, text)
        try:
            runner._push({"job_id": job, "user_id": ""}, line_api.text(text))
        except Exception:                                   # LINE down must not stop the scheduler
            traceback.print_exc()

    busy = lambda: {j["job_id"] for j in store.in_state("running") + store.in_state("queued")}   # noqa: E731
    # each on its own: an error in one (e.g. a thumbnail retry) must not stop the other (series scheduling)
    job_ids = lambda: [r["job_id"] for r in store.all()]       # noqa: E731
    auto = lambda t, **kw: publish_tick.auto_tick(t, jobs=job_ids, **kw)   # noqa: E731 — tự đăng lúc tạo (ADR-0036)
    for name, step in (("publish", publish_tick.tick), ("series", series_publish.tick), ("auto", auto)):   # PB7 · PB8 · ADR-0036
        try:
            step(tasks, notify=notify, busy_jobs=busy)
        except Exception:
            traceback.print_exc()
            store.log(None, f"{name}_tick_error", traceback.format_exc()[-1500:])




@asynccontextmanager
async def lifespan(_app: FastAPI):
    global _service_supervisor
    from libs.platform import trace
    trace.setup("gateway")                                  # spans + JSON log of this process (ADR-0031)
    children, hosted = rpc.children(), rpc.hosted()         # first: the runner / API call these ports (G5, ADR-0024)
    os.environ[rpc.SELF_ENV] = ",".join(rpc.config().get("gateway") or ["edge"])   # this process IS edge + orchestrator:
    services = _service_supervisor = Supervisor(
        children, log=say, on_death=lambda name: ports.orchestrator().gpu_release_caller(name))
    if "edge" in hosted:                                    # their ports for the children, on 127.0.0.1 only
        await asyncio.to_thread(services.host, "edge", EdgeAdapter(), EdgePort,
                                lambda: {"public_url": public_url._file()})
    if "orchestrator" in hosted:                            # ADR-0028: one gpu-lock, every state write by orchestrator
        await asyncio.to_thread(services.host, "orchestrator", ports.orchestrator(), OrchestratorPort,
                                lambda: {"jobs": "projects/<job>/ (checkpoints, versions, releases)",
                                         "store": "services/orchestrator/repo.py"})
    await asyncio.to_thread(services.start)
    for w in capabilities.startup_warnings(runner.cfg) + await asyncio.to_thread(capabilities.local_ai_warnings):
        say(None, f"⚠ {w}")
    left = orphans.scan() if capabilities.enabled("ops.machine") else []   # processes of the previous gateway still running?
    busy = {o["job"] for o in left if o["job"]}
    tasks.recover()                                         # UI tasks a previous gateway left → interrupted (first:
    #                                                         the engine starts the workflow of what is still queued)
    engine = ports.orchestrator().engine_start(runner, _publish_ticks,      # Temporal, the only one (ADR-0030)
                                               lambda: recover_interrupted(store, busy=busy))   # G4.5: as a workflow
    resumed = engine.resumed                                # crash / Ctrl+C / sleep: what StudioStartWorkflow put back
    for o in left:
        say(o["job"], f"⚠ tiến trình mồ côi còn chạy: {o['what']} (pid {o['pid']}) — job chờ, tự chạy tiếp khi tiến trình xong (hoặc dừng ở UI → Trạng thái, rồi bấm Chạy tiếp)")
    for jid in resumed:
        say(jid, "↻ khởi động lại → chạy tiếp từ checkpoint")
    runner.notify_lifecycle("start", OWNER, resumed)
    say(None, f"gateway sẵn sàng · chế độ sáng tạo: {runner.creative_mode} · cổng duyệt LINE: {', '.join(sorted(runner.gates))}")
    from services.bff import remote
    for w in remote.startup_warnings():                     # hosting: login off / no durable session key (G8.4)
        say(None, f"⚠ {w}")
    if remote.test_mode() and remote.trust_machine():
        say(None, "⚠ STUDIO_REMOTE_TEST=true: UI qua tunnel cổng 8080 KHÔNG cần đăng nhập — ai mở được link là điều khiển được studio. "
                  "Chỉ để thử, giữ tunnel 8080 Private; tắt: xoá dòng đó trong .env rồi chạy lại ./run.sh")
    if daily_limit_warning():
        say(None, "⚠ " + daily_limit_warning())
    for j in store.active():
        say(j["job_id"], f"đang theo dõi: {j['state']} {j.get('stage') or ''}")
    say(None, "orchestrator: Temporal — runner + agent lane là worker, UI http://127.0.0.1:8233")
    yield
    engine.stop()
    tasks.stop()                                            # web UI tasks die with the gateway (no orphans on the GPU)
    try:                                                    # Ctrl+C / TERM: tell LINE what is left in progress
        runner.notify_lifecycle("stop", OWNER)
    except Exception:
        traceback.print_exc()
    services.stop()                                         # last: what stopped above may still have called them
    _service_supervisor = None
    os.environ.pop(rpc.SELF_ENV, None)


runner.owner = OWNER                                    # jobs made on the web UI / by a series ("ui") push to the owner
runner.tasks = tasks                                    # LINE "series …" starts its planning as a background task
app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)   # no API docs, even locally


app.add_middleware(api.GzipText)                 # UI / API text through a tunnel: ~4× smaller
app.add_middleware(api.PublicPortOnly)   # the VS Code Ports (public) port: LINE webhook + media only
app.include_router(api.router(store, runner, line_configured=lambda: bool(LINE_CS and OWNER),
                              token=get_secret("STUDIO_UI_TOKEN"), owner=OWNER, tasks=tasks,
                              service_status=lambda: _service_supervisor.status() if _service_supervisor else {}))
app.include_router(api.ui_router())                                    # web UI at http://127.0.0.1:<port>/ui/
app.include_router(api.publish_oauth_router())                         # Facebook / TikTok login redirects (state-checked)


@app.get("/healthz")
def healthz() -> dict:
    return {"ok": True, "line_configured": bool(LINE_CS and OWNER), "active_jobs": len(store.active())}


@app.post("/line/webhook")
async def webhook(request: Request) -> JSONResponse:
    body = await request.body()
    if not line_api.verify_signature(LINE_CS, body, request.headers.get("x-line-signature", "")):
        raise HTTPException(status_code=401, detail="bad signature")
    for ev in json.loads(body or b"{}").get("events", []):
        user = ev.get("source", {}).get("userId", "")
        if not OWNER or user != OWNER:                     # fail closed: unset owner = serve nobody
            store.log(None, "ignored_user", user[:12])
            continue
        if _already_seen(ev.get("webhookEventId")):        # LINE redelivery: never create a job / approve twice
            store.log(None, "duplicate_event", str(ev.get("webhookEventId"))[:40])
            continue
        if ev.get("type") == "message" and ev.get("message", {}).get("type") == "text":
            cmd = parse_text(ev["message"]["text"])
        elif ev.get("type") == "postback":
            cmd = parse_postback(ev.get("postback", {}).get("data", ""))
        elif ev.get("type") == "message" and ev.get("message", {}).get("type") in ("audio", "file"):
            reply = await asyncio.to_thread(_receive_music, ev["message"])     # download + ffprobe off the event loop
            say(None, f"← LINE: {ev['message']['type']} → {reply.splitlines()[0][:100]}")
            if ev.get("replyToken"):
                line.reply(ev["replyToken"], runner.reply_messages(Command("upload"), reply))
            continue
        else:
            continue
        reply = await asyncio.to_thread(runner.handle, cmd, user)   # may run ffmpeg (music list) — keep the loop free
        say(None, f"← LINE: {cmd.name}{' #' + cmd.job if cmd.job else ''} → {reply.splitlines()[0][:100]}")
        if ev.get("replyToken"):
            line.reply(ev["replyToken"], runner.reply_messages(cmd, reply))   # text + "next step" chips
    return JSONResponse({"ok": True})                       # LINE "Verify" expects 200


_SEEN: OrderedDict[str, None] = OrderedDict()               # last webhookEventIds (redeliveries reuse the id)
_SEEN_MAX = 1000


def _already_seen(event_id: str | None) -> bool:
    if not event_id:
        return False
    if event_id in _SEEN:
        return True
    _SEEN[event_id] = None
    while len(_SEEN) > _SEEN_MAX:
        _SEEN.popitem(last=False)
    return False


def _receive_music(msg: dict) -> str:
    """Music sent on LINE (audio = voice/audio clip · file = mp3/m4a/… picked from Files)."""
    max_bytes = runner.MAX_MUSIC_MB * 1024 * 1024
    if int(msg.get("fileSize") or 0) > max_bytes:
        return f"⚠️ File lớn hơn {runner.MAX_MUSIC_MB} MB — gửi bản nhỏ hơn."
    data = line.content(str(msg.get("id", "")), max_bytes)
    return runner.receive_music(msg["type"], msg.get("fileName"), data)


@app.get("/media/{job}/{path:path}")
def get_media(job: str, path: str, exp: str = "", sig: str = ""):
    f = media.resolve(MEDIA_SECRET, job, path, exp, sig)
    if not f:
        raise HTTPException(status_code=404)
    # Python guesses audio/mp4a-latm for .m4a; LINE audio messages expect audio/mp4 (m4a)
    return FileResponse(f, media_type="audio/mp4" if f.suffix.lower() == ".m4a" else None)
