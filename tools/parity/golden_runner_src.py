"""G0.3 golden scenario: one call per HTTP endpoint (P-2) + every LINE command (P-4 replies), run INSIDE a sandbox.

Written with the SOURCE module names (studio / gateway). tools/parity/golden_api.py runs it as is in a sandbox of
AI-film-studio at the baseline, and rewritten by the ADR-0016 table (tools/port/layout.py) in a sandbox of this repo,
so both sides run the same steps. Never run it outside a sandbox: it imports the real app.

Usage (golden_api.py does this): python golden_runner_src.py <sandbox> <data dir> <job 0001 dir> <out.json>
Guards: no network (only loopback), no child process (subprocess.Popen records argv), no os.kill, no browser.
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import json
import os
import shutil
import sys
from pathlib import Path

SANDBOX, DATA, JOB0001, OUT = (Path(a) for a in sys.argv[1:5])
sys.path.insert(0, str(SANDBOX))

from golden_guard import KILLED, SPAWNED  # noqa: E402  (guards before the app is imported: tools/parity/golden_guard.py)

# ---- world -----------------------------------------------------------------------------------------------------------
DATA.mkdir(parents=True, exist_ok=True)
shutil.copytree(JOB0001, DATA / "0001", ignore=shutil.ignore_patterns("*.mp4", "*.wav"))
music = DATA / "music"
music.mkdir()
(music / "lofi.mp3").write_bytes(b"ID3golden")
(music / "lofi.txt").write_text("Nguồn: AI", encoding="utf-8")
sheets = DATA / "PROMPT"                                  # anim.prompt_dir (hoạt hình rối, Δ1.6b): one design sheet
sheets.mkdir()
(sheets / "goc-golden.jpg").write_bytes(b"\xff\xd8\xffgolden")
(sheets / "notes.txt").write_text("không phải bảng", encoding="utf-8")
os.environ["STUDIO_PROMPT_DIR"] = str(sheets)

import gateway.app as A  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402
from gateway import api  # noqa: E402
from studio import link_check  # noqa: E402
from studio.tools import job as jobcli  # noqa: E402

api._ollama = lambda: {"up": False, "loaded": []}
api._gpu = lambda: None
link_check._fetch = lambda url, method, timeout: 200
link_check._online = lambda: True
os.environ["DUTI_GOLDEN_LINKS_OK"] = "1"    # this repo: the same in a qa service process (golden_service.py)

jobcli.main(["new", "Mẹo ngủ ngon", "--audience", "Gen Z", "--id", "0002"])
A.store.add("0002", "Uowner")
A.store.log("0002", "started")
A.store.update("0002", state="running", stage="research")

import golden_guard  # noqa: E402
golden_guard.start_services()        # this repo, DUTI_SERVICES_REMOTE=…: those ports as real processes (ADR-0024)

ui = TestClient(A.app, base_url="http://127.0.0.1:8080")
pub = TestClient(A.app, base_url="http://127.0.0.1:8081")
RECORDS: list[dict] = []
CTX: dict[str, str] = {}


def body_of(r) -> object:
    ctype = r.headers.get("content-type", "").split(";")[0]
    if ctype == "application/json":
        try:
            return r.json()
        except ValueError:
            pass
    if ctype.startswith("text/") and len(r.content) <= 4000:
        return r.text
    if ctype == "application/zip":                     # a zip stores file times: compare names + content CRCs only
        import io
        import zipfile
        with zipfile.ZipFile(io.BytesIO(r.content)) as z:
            return {"zip": [[i.filename, i.file_size, i.CRC] for i in z.infolist()]}
    return {"sha256": hashlib.sha256(r.content).hexdigest(), "len": len(r.content)}


def call(tpl: str, path: str, client=ui, tag: str | None = None, **kw) -> object:
    method, template = tpl.split(" ", 1)
    r = client.request(method, path, follow_redirects=False, **kw)
    body = body_of(r)
    RECORDS.append({"ep": tpl, "req": f"{method} {path}" + (f" [{tag}]" if tag else ""), "port": 8081 if client is pub else 8080,
                    "status": r.status_code, "type": r.headers.get("content-type", "").split(";")[0],
                    "location": r.headers.get("location"), "body": body})
    return body


def pick(obj, *keys, default="x"):
    for k in keys:
        if isinstance(obj, dict) and obj.get(k) not in (None, ""):
            return str(obj[k])
    return default


# ---- HTTP: every endpoint (inventory EP-001…106) ---------------------------------------------------------------------
call("GET /api/jobs", "/api/jobs")                                                     # 401: no token yet
call("GET /api/session", "/api/session")
call("GET /api/status", "/api/status")
call("GET /api/jobs", "/api/jobs")
call("GET /api/jobs", "/api/jobs?view=bogus")
call("GET /api/jobs/{job_id}", "/api/jobs/0001")
call("GET /api/jobs/{job_id}", "/api/jobs/0009")
call("GET /api/jobs/{job_id}/file/{path:path}", "/api/jobs/0001/file/brief.json")
call("GET /api/jobs/{job_id}/file/{path:path}", "/api/jobs/0001/file/..%2Fx")
new = call("POST /api/jobs", "/api/jobs", json={"topic": "Golden: vì sao mèo kêu", "audience": "Gen Z", "duration": 45})
CTX["job"] = pick(new, "id", "job", default="0003")
call("POST /api/jobs", "/api/jobs", json={"topic": "x"})                                # 422
call("PUT /api/jobs/{job_id}/auto", "/api/jobs/0002/auto", json={"on": True})
call("POST /api/jobs/{job_id}/action", "/api/jobs/0002/action", json={"action": "pause"})
call("POST /api/jobs/{job_id}/action", "/api/jobs/0002/action", json={"action": "resume"})
call("POST /api/jobs/{job_id}/action", "/api/jobs/0001/action", json={"action": "approve"})
call("PUT /api/jobs/{job_id}/character", "/api/jobs/0002/character", json={"preset": None})
call("GET /api/characters", "/api/characters")
call("GET /api/channels", "/api/channels")
call("POST /api/channels", "/api/channels", json={"id": "golden", "name": "Golden"})
chans = call("GET /api/channels", "/api/channels")
profile = next((c for c in (chans.get("items") or chans.get("channels") or []) if isinstance(c, dict)
                and c.get("id") == "golden"), {"id": "golden", "name": "Golden"}) if isinstance(chans, dict) else {}
call("PUT /api/channels/{cid}", "/api/channels/golden", json={"profile": profile})
call("PUT /api/channels/{cid}/default", "/api/channels/golden/default")
call("GET /api/channels/{cid}/learnings", "/api/channels/golden/learnings")
call("GET /api/channels/{cid}/preview", "/api/channels/golden/preview")
call("PUT /api/jobs/{job_id}/channel", "/api/jobs/0002/channel", json={"channel": "golden"})
call("POST /api/characters", "/api/characters",
     json={"id": "golden-char", "name": "Golden", "description": "Golden, một nhân vật mẫu cho bộ golden G0.3."})
call("PUT /api/characters/{cid}", "/api/characters/golden-char", json={"seed": 7})
call("PUT /api/characters/{cid}/upload", "/api/characters/golden-char/upload?name=ref.png", content=b"\x89PNGgolden")
call("GET /api/characters/{cid}/file/{path:path}", "/api/characters/golden-char/file/ref.png")
call("DELETE /api/characters/{cid}/file/{path:path}", "/api/characters/golden-char/file/ref.png")
call("GET /api/music", "/api/music")
call("PUT /api/music/upload", "/api/music/upload?name=golden.mp3&note=G0.3", content=b"ID3golden2")
call("PUT /api/music/{name}/note", "/api/music/golden.mp3/note", json={"note": "Nguồn: golden"})
call("GET /api/music/file/{name}", "/api/music/file/lofi.mp3")
call("GET /api/music/suggest", "/api/music/suggest?job=0001&name=lofi.mp3")
call("DELETE /api/music/{name}", "/api/music/golden.mp3")
call("PUT /api/outline/extract", "/api/outline/extract?name=outline.txt",
     content="Nhân vật: Mèo Mun, tò mò.\nPhác thảo: tập 1 đi lạc.".encode())
beat = call("PUT /api/beat/upload", "/api/beat/upload?name=song.mp3", content=b"ID3beat")
CTX["bid"] = pick(beat, "id", "bid")
call("POST /api/beat/youtube", "/api/beat/youtube", json={"link": "https://www.youtube.com/watch?v=dQw4w9WgXcQ"})
call("GET /api/beat", "/api/beat")
bid = CTX["bid"]
call("GET /api/beat/{bid}/file/{which}", f"/api/beat/{bid}/file/original")
call("POST /api/beat/{bid}/library", f"/api/beat/{bid}/library", json={"note": "golden"})
call("POST /api/beat/{bid}/version", f"/api/beat/{bid}/version", json={"model": "mdx"})       # EP-107 (Δ1.6a): no version yet → 400
call("PUT /api/beat/{bid}/karaoke", f"/api/beat/{bid}/karaoke", json={"pitch": False})
call("PUT /api/beat/{bid}/lyrics", f"/api/beat/{bid}/lyrics", json={"lrc": "[00:01.00]Dòng một\n[00:03.50]Dòng hai"})
call("GET /api/beat/{bid}/lyrics", f"/api/beat/{bid}/lyrics")
call("GET /api/beat/{bid}/lyrics.lrc", f"/api/beat/{bid}/lyrics.lrc")
call("PUT /api/beat/{bid}/takes", f"/api/beat/{bid}/takes?name=take.webm&start=0&singer=An", content=b"webmgolden")
call("GET /api/beat/{bid}/takes", f"/api/beat/{bid}/takes")
call("PUT /api/beat/{bid}/takes/{n}/singer", f"/api/beat/{bid}/takes/1/singer", json={"singer": "Bình"})
call("GET /api/beat/{bid}/takes/{n}/{which}", f"/api/beat/{bid}/takes/1/audio")
call("DELETE /api/beat/{bid}/takes/{n}", f"/api/beat/{bid}/takes/1")
call("GET /api/beat-history", "/api/beat-history")
call("POST /api/ollama/unload", "/api/ollama/unload")
call("GET /api/engines", "/api/engines")
call("PUT /api/config/creative", "/api/config/creative", json={"engine": "local"})
call("PUT /api/jobs/{job_id}/engine", "/api/jobs/0002/engine", json={"engine": "local"})
call("GET /api/jobs/{job_id}/steps/{stage}/impact", "/api/jobs/0001/steps/script/impact")
script = call("GET /api/jobs/{job_id}/file/{path:path}", "/api/jobs/0001/file/script.json")
call("PUT /api/jobs/{job_id}/steps/{stage}", "/api/jobs/0001/steps/script", json={"data": script, "dry_run": True})
versions = call("GET /api/jobs/{job_id}/steps/{stage}/versions", "/api/jobs/0001/steps/script/versions")
vid = pick(versions[0], "id", "vid") if isinstance(versions, list) and versions else "x"
call("POST /api/jobs/{job_id}/steps/{stage}/versions/{vid}/restore", f"/api/jobs/0001/steps/script/versions/{vid}/restore")
call("POST /api/jobs/{job_id}/draft", "/api/jobs/0001/draft")
call("POST /api/jobs/{job_id}/discard", "/api/jobs/0001/discard")
call("POST /api/jobs/{job_id}/publish", "/api/jobs/0001/publish")
call("POST /api/lab/try", "/api/lab/try", json={"job": "0001", "stage": "script"})
call("GET /api/voices", "/api/voices")
call("GET /api/voices/sample/{name}", "/api/voices/sample/golden")
call("PUT /api/config/tts", "/api/config/tts", json={"voice": "golden"})
series = call("POST /api/series", "/api/series", json={"theme": "Golden: 3 bí ẩn biển sâu", "episodes": 3, "start": False})
CTX["sid"] = sid = pick(series.get("series") if isinstance(series, dict) else None, "id", "sid")
call("GET /api/series", "/api/series")
call("GET /api/series/{sid}", f"/api/series/{sid}")
call("GET /api/series/{sid}/plan/prompt", f"/api/series/{sid}/plan/prompt")
call("POST /api/series/{sid}/plan/answer", f"/api/series/{sid}/plan/answer", json={"text": "không phải kế hoạch — golden G0.3"})
call("PUT /api/series/{sid}/plan", f"/api/series/{sid}/plan",
     json={"episodes": [{"title": "Tập 1", "question": "Vì sao?", "angle": "Bí ẩn đầu tiên"}]})
call("GET /api/series/{sid}/publish", f"/api/series/{sid}/publish")
call("PUT /api/series/{sid}/publish", f"/api/series/{sid}/publish", json={"auto": False})
call("POST /api/series/{sid}/publish/{action}", f"/api/series/{sid}/publish/pause", json={})
call("GET /api/series/{sid}/captions", f"/api/series/{sid}/captions")
call("POST /api/series/{sid}/action", f"/api/series/{sid}/action", json={"action": "cancel"})
# ---- hoạt hình rối 2D (EP-108…117, Δ1.6b): the real puppet library of the baseline, a PROMPT folder with one sheet
call("GET /api/anim", "/api/anim")
call("GET /api/anim/sheet/{name}", "/api/anim/sheet/goc-golden.jpg")
call("GET /api/anim/sheet/{name}", "/api/anim/sheet/..%2Fsecret.jpg")
call("GET /api/anim/sheet/{name}/prompt", "/api/anim/sheet/goc-golden.jpg/prompt?note=m%E1%BA%AFt%20%20to")
call("POST /api/anim/sheet/{name}/answer", "/api/anim/sheet/goc-golden.jpg/answer", json={"text": "không có khối FILE nào ở đây cả"})
call("GET /api/anim/puppet/{pid}/image/{which}", "/api/anim/puppet/niblet/image/avatar")
call("GET /api/anim/puppet/{pid}/image/{which}", "/api/anim/puppet/niblet/image/art")
call("PUT /api/anim/puppet/{pid}", "/api/anim/puppet/nope", json={"voice": "Mai Anh"})
call("PUT /api/anim/puppet/{pid}", "/api/anim/puppet/niblet", json={"voice": "x; rm -rf /"})
call("PUT /api/anim/puppet/{pid}", "/api/anim/puppet/niblet", json={"voice": "Trúc Ly"})   # its own voice: written again
call("GET /api/anim/background/{bg}", "/api/anim/background/park")
call("GET /api/anim/background/{bg}", "/api/anim/background/moon")
call("POST /api/jobs", "/api/jobs", json={"topic": "Golden: vì sao hamster phồng má", "pipeline": "animation", "cast": ["niblet"]})
# audience given, like every job of this scenario: without one this repo takes the channel's (owner 2026-12-01)
cartoon = call("POST /api/jobs", "/api/jobs", json={"topic": "Golden: vì sao hamster phồng má", "audience": "Gen Z thích động vật",
                                                   "pipeline": "animation", "cast": ["niblet", "biscuit"], "aspect": "9:16"})
CTX["anim"] = aj = pick(cartoon, "job", "id", default="0004")
call("GET /api/anim", "/api/anim")
call("GET /api/anim/jobs/{job_id}", f"/api/anim/jobs/{aj}")
call("GET /api/anim/jobs/{job_id}", "/api/anim/jobs/0001")                                # a narrated short: 400
call("PUT /api/anim/jobs/{job_id}/lines", f"/api/anim/jobs/{aj}/lines", json={"lines": [{"id": "l01", "emotion": "happy"}]})   # queued: 409
call("POST /api/jobs/{job_id}/action", f"/api/jobs/{aj}/action", json={"action": "pause"})   # paused: its tasks / edits may run
call("PUT /api/anim/jobs/{job_id}/lines", f"/api/anim/jobs/{aj}/lines", json={"lines": [{"id": "l01", "emotion": "happy"}]})
call("GET /api/anim/jobs/{job_id}/page/{path:path}", f"/api/anim/jobs/{aj}/page/index.html")
call("GET /api/anim/jobs/{job_id}/page/{path:path}", f"/api/anim/jobs/{aj}/page/..%2F..%2Fbrief.json")
call("GET /api/public-url", "/api/public-url")
call("PUT /api/public-url", "/api/public-url", json={"url": "https://golden.example.test", "line": False})
call("GET /api/orphans", "/api/orphans")
call("POST /api/orphans/{pid}/stop", "/api/orphans/999999/stop")
task = call("POST /api/tasks", "/api/tasks", json={"kind": "doctor"})
tid = pick(task, "id", default="1")
call("POST /api/tasks", "/api/tasks", json={"kind": "no_such_kind"})
call("GET /api/tasks", "/api/tasks")
call("GET /api/tasks/{tid}", f"/api/tasks/{tid}")
call("POST /api/tasks/{tid}/cancel", f"/api/tasks/{tid}/cancel")
# every task kind (inventory TK-001…025): the answer holds the argv it would run (whitelist, params checked)
CHAR = {"character": "golden-char"}
TASK_PARAMS = {
    "check": {}, "doctor": {}, "wsl_check": {}, "assets": {"job": "0001"}, "render": {"job": CTX["job"]},
    "publish": {"job": "0001", "to": ["youtube"]}, "publish_due": {"job": "0001", "post": "p00000001"},
    "series_publish": {"sid": sid, "n": 1}, "stage_run": {"job": CTX["job"], "stage": "research"},
    "series_plan": {"series": sid}, "music_use": {"job": CTX["job"], "name": "lofi.mp3"}, "tts_voices": {},
    "tts_try": {"voice": "golden", "text": "Xin chào golden"}, "game_voice": {"voice": "golden"}, "beat_install": {},
    "beat_fetch": {"id": bid}, "beat_lyrics": {"id": bid}, "beat_score": {"id": bid, "take": "1"},
    "beat_split": {"id": bid}, "char_preview": CHAR, "char_dataset": CHAR, "char_prepare": CHAR, "char_check": CHAR,
    "char_train": CHAR, "char_export": CHAR,
    # TK-026…028 (Δ1.6b): a sheet by its name only; voices / render of the cartoon job
    "anim_character": {"sheet": "goc-golden.jpg", "engine": "chat", "note": "khăn  đỏ"},
    "anim_voices": {"job": CTX["anim"], "force": "1"}, "anim_render": {"job": CTX["anim"], "music": "lofi.mp3"},
}
call("POST /api/tasks", "/api/tasks", tag="anim_render", json={"kind": "anim_render", "params": {"job": CTX["anim"], "music": "../x.mp3"}})
for kind_name, params in TASK_PARAMS.items():
    call("POST /api/tasks", "/api/tasks", tag=kind_name, json={"kind": kind_name, "params": params})
call("GET /api/tasks", "/api/tasks?limit=50")
call("DELETE /api/beat/{bid}", f"/api/beat/{bid}")
call("GET /api/publish/accounts", "/api/publish/accounts")
call("GET /api/publish/guide", "/api/publish/guide")
call("GET /api/publish/guide/site.zip", "/api/publish/guide/site.zip")
call("GET /api/publish/guide/file/{name}", "/api/publish/guide/file/index.html")
call("POST /api/publish/connect/{platform}", "/api/publish/connect/youtube")
call("POST /api/publish/disconnect/{platform}", "/api/publish/disconnect/youtube")
call("GET /api/publish/youtube/playlists", "/api/publish/youtube/playlists")
call("PUT /api/jobs/{job_id}/music-licence", "/api/jobs/0001/music-licence", json={"kind": "ai", "tool": "ACE-Step"})
call("POST /api/jobs/{job_id}/post/check", "/api/jobs/0001/post/check", json={"to": ["youtube"]})
call("POST /api/jobs/{job_id}/post/{post_id}/cancel", "/api/jobs/0001/post/p1/cancel")
call("POST /api/jobs/{job_id}/post/{post_id}/reschedule", "/api/jobs/0001/post/p1/reschedule",
     json={"at": "2030-01-01T09:00"})
call("POST /api/jobs/{job_id}/post/refresh", "/api/jobs/0001/post/refresh")
call("GET /api/config", "/api/config")
call("GET /api/publish/oauth/facebook/callback", "/api/publish/oauth/facebook/callback?state=bad&code=x")
call("GET /publish/oauth/tiktok/callback", "/publish/oauth/tiktok/callback?state=bad&code=x")
call("GET /", "/")
call("GET /remote/login", "/remote/login")
call("POST /remote/login", "/remote/login", data={"password": "wrong-password-123"})
call("POST /remote/logout", "/remote/logout")
call("GET /favicon.ico", "/favicon.ico")
call("GET /ui", "/ui")
call("GET /ui/{path:path}", "/ui/")
call("GET /ui/{path:path}", "/ui/js/routes.js")
call("GET /media/{job}/{path:path}", "/media/0001/final.mp4?exp=1&sig=bad")
call("DELETE /api/jobs/{job_id}", f"/api/jobs/{CTX['job']}")
call("GET /api/events", "/api/events?limit=500")
# the public port: only webhook, media, healthz, OAuth redirect (PublicPortOnly)
call("GET /healthz", "/healthz", client=pub)
call("GET /ui/{path:path}", "/ui/", client=pub)
call("GET /api/status", "/api/status", client=pub)
call("POST /line/webhook", "/line/webhook", client=pub, content=b"{}", headers={"x-line-signature": "bad"})

# ---- LINE: every command through the signed webhook (inventory LN-001…016) -------------------------------------------
SIGNING = os.environ["LINE_CHANNEL_SECRET"].encode()          # the sandbox's dummy channel secret (golden_api.py)
LINE_STEPS = [
    ("LN-013", {"type": "message", "message": {"type": "text", "text": "help"}}),
    ("LN-014", {"type": "message", "message": {"type": "text", "text": "xin chào golden"}}),
    ("LN-012", {"type": "message", "message": {"type": "text", "text": "quota"}}),
    ("LN-003", {"type": "message", "message": {"type": "text", "text": "status"}}),
    ("LN-003", {"type": "message", "message": {"type": "text", "text": "status #0002"}}),
    ("LN-001", {"type": "message", "message": {"type": "text", "text": "video Vì sao trời xanh | học sinh | 45"}}),
    ("LN-002", {"type": "message", "message": {"type": "text", "text": "series"}}),
    ("LN-002", {"type": "message", "message": {"type": "text", "text": "series Bí ẩn sa mạc | 3 | Gen Z | 60"}}),
    ("LN-005", {"type": "message", "message": {"type": "text", "text": "pause #0002"}}),
    ("LN-004", {"type": "message", "message": {"type": "text", "text": "resume #0002"}}),
    ("LN-007", {"type": "message", "message": {"type": "text", "text": "duyệt #0002"}}),
    ("LN-008", {"type": "message", "message": {"type": "text", "text": "sửa #0002 hook mạnh hơn"}}),
    ("LN-009", {"type": "message", "message": {"type": "text", "text": "nhạc #0001"}}),
    ("LN-010", {"type": "message", "message": {"type": "text", "text": "giữ nhạc cũ #0001"}}),
    ("LN-011", {"type": "message", "message": {"type": "text", "text": "cách sửa #0002"}}),
    ("LN-006", {"type": "message", "message": {"type": "text", "text": "hủy #0002"}}),
    ("LN-015", {"type": "postback", "postback": {"data": "action=pick&job=0002&angle=a1"}}),
    ("LN-016", {"type": "message", "message": {"type": "audio", "id": "m1", "fileSize": 10 ** 9}}),
]
LINE_RECORDS = []
for n, (lid, ev) in enumerate(LINE_STEPS, 1):
    ev = {**ev, "source": {"userId": "Uowner"}, "replyToken": f"rt{n}", "webhookEventId": f"golden{n:02d}"}
    raw = json.dumps({"events": [ev]}, ensure_ascii=False).encode()
    sig = base64.b64encode(hmac.new(SIGNING, raw, hashlib.sha256).digest()).decode()
    before = len(A.line.sent)
    r = pub.post("/line/webhook", content=raw, headers={"x-line-signature": sig})
    LINE_RECORDS.append({"ln": lid, "event": ev, "status": r.status_code, "sent": A.line.sent[before:]})

OUT.write_text(json.dumps({"http": RECORDS, "line": LINE_RECORDS, "spawned": SPAWNED, "killed": KILLED},
                          ensure_ascii=False, indent=1, default=str), encoding="utf-8")
