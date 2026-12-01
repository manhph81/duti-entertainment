"""Web UI API (services/bff/api.py): local-only guard + read endpoints."""
import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from services.bff import api
from services.notify import line_api
from services.orchestrator.runner import Runner
from services.orchestrator.store import Store
from services.orchestrator import checkpoint
from services.orchestrator import job as jobcli

TOKEN = "t0ken"


@pytest.fixture
def env(tmp_path: Path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_MUSIC_DIR", str(tmp_path / "music"))
    monkeypatch.setattr(api, "_ollama", lambda: {"up": False, "loaded": []})
    monkeypatch.setattr(api, "_gpu", lambda: None)
    store = Store(tmp_path / "studio.db")
    runner = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: None, script=lambda a, l: 0)
    runner.creative_mode = "local"
    app = FastAPI()
    app.include_router(api.router(store, runner, line_configured=lambda: True, token=TOKEN))
    # job 0001: made with stage.sh (no store row), intake done, proposal waiting for approval
    jobcli.main(["new", "Thức trắng 1 đêm", "--audience", "Gen Z", "--id", "0001"])
    checkpoint.write("0001", "intake", "completed", artifacts={"brief": "brief.json"})
    (tmp_path / "0001" / "qa").mkdir()
    (tmp_path / "0001" / "qa" / "hook.jpg").write_bytes(b"jpg")
    # job 0002: from LINE, runner running
    jobcli.main(["new", "Mẹo ngủ ngon", "--audience", "Gen Z", "--id", "0002"])
    store.add("0002", "U1")
    store.log("0002", "started")                                     # Runner.run logs this before "running": uses today's slot
    store.update("0002", state="running", stage="research")
    client = TestClient(app, base_url="http://127.0.0.1:8080")
    return SimpleNamespace(client=client, store=store, root=tmp_path, runner=runner)


def authed(env):
    assert env.client.get("/api/session").json() == {"ok": True}      # sets the studio_token cookie
    return env.client


def test_guard_blocks_tunnel_and_missing_token(env):
    c = env.client
    assert c.get("/api/jobs").status_code == 401                                         # no token
    assert c.get("/api/jobs", headers={"X-Studio-Token": TOKEN}).status_code == 200
    assert c.get("/api/jobs", headers={"X-Studio-Token": TOKEN, "X-Forwarded-For": "1.2.3.4"}).status_code == 403   # via ngrok
    assert c.get("/api/jobs", headers={"X-Studio-Token": TOKEN, "Host": "abc.ngrok-free.app"}).status_code == 403
    assert c.get("/api/session", headers={"X-Forwarded-For": "1.2.3.4"}).status_code == 403  # can't fetch the token remotely
    assert "studio_token" not in c.cookies


def test_jobs_list_counts_and_views(env):
    c = authed(env)
    r = c.get("/api/jobs").json()
    assert r["counts"]["all"] == 2 and r["counts"]["running"] == 1 and r["counts"]["draft"] == 1
    j1 = next(i for i in r["items"] if i["id"] == "0001")
    assert j1["view"] == "draft" and j1["via"] == "local" and j1["done"] == 1 and j1["stage"] == "research"
    assert j1["thumbnail"] == "qa/hook.jpg" and j1["topic"] == "Thức trắng 1 đêm"
    assert [i["id"] for i in c.get("/api/jobs?view=running").json()["items"]] == ["0002"]
    assert [i["id"] for i in c.get("/api/jobs", params={"q": "ngủ ngon"}).json()["items"]] == ["0002"]
    assert c.get("/api/jobs?view=bogus").status_code == 400
    p = c.get("/api/jobs?size=1&page=2").json()
    assert p["pages"] == 2 and p["page"] == 2 and len(p["items"]) == 1


def test_review_state_from_checkpoint(env):
    c = authed(env)
    (env.root / "0001" / "research_brief.json").write_text("{}", encoding="utf-8")
    checkpoint.write("0001", "research", "completed")
    checkpoint.write("0001", "proposal", "awaiting_human", gated=True)
    j1 = next(i for i in c.get("/api/jobs").json()["items"] if i["id"] == "0001")
    assert j1["view"] == "review" and j1["stage"] == "proposal" and j1["who"] == "bạn duyệt"


def test_job_detail_and_files(env):
    c = authed(env)
    d = c.get("/api/jobs/0001").json()
    assert d["brief"]["topic"] == "Thức trắng 1 đêm" and len(d["stages"]) == 9
    assert d["stages"][0] == d["stages"][0] | {"stage": "intake", "status": "completed"}
    assert c.get("/api/jobs/0009").status_code == 404 and c.get("/api/jobs/abc").status_code == 404
    assert c.get("/api/jobs/0001/file/qa/hook.jpg").content == b"jpg"
    # a picture / contact sheet redone under the same name: new ?v= (newest media mtime) + the browser revalidates
    import os
    r = c.get("/api/jobs/0001/file/qa/hook.jpg?v=1")
    assert r.content == b"jpg" and r.headers["cache-control"] == "no-cache"
    v1 = c.get("/api/jobs/0001").json()["files_v"]
    assert c.get("/api/jobs/0001").json()["tasks"] == []                          # no background task of the job running
    from libs.platform.platform import data_dir
    hook = data_dir() / "0001" / "qa" / "hook.jpg"
    os.utime(hook, (v1 + 100, v1 + 100))
    assert c.get("/api/jobs/0001").json()["files_v"] == v1 + 100
    assert next(j for j in c.get("/api/jobs").json()["items"] if j["id"] == "0001")["files_v"] == v1 + 100
    assert set(d["asset_status"]) >= {"voice", "images", "music", "todo"}   # bước Giọng · ảnh · nhạc: hiện tại
    assert c.get("/api/jobs/0001/file/qa/none.jpg").status_code == 404
    (env.root / "secret.txt").write_text("x", encoding="utf-8")
    assert c.get("/api/jobs/0001/file/..%2Fsecret.txt").status_code in (400, 404)       # no escaping the job folder
    assert c.get("/api/jobs/0001/file/../secret.txt").status_code in (400, 404)


def test_status_events_music(env):
    c = authed(env)
    s = c.get("/api/status").json()
    assert s["creative_mode"] == "local" and s["line_configured"] and s["runner"] == s["runner"] | {"busy": True, "job": "0002"}
    assert s["quota"] == s["quota"] | {"today": 1, "started": 1, "waiting": 0}     # same count as LINE "quota"
    ev = c.get("/api/events?job=0002").json()
    assert ev[0]["kind"] == "state:running"
    (env.root / "music").mkdir()
    (env.root / "music" / "lofi.mp3").write_bytes(b"mp3")
    (env.root / "music" / "lofi.txt").write_text("Nguồn: AI", encoding="utf-8")
    m = c.get("/api/music").json()
    assert m[0]["name"] == "lofi.mp3" and m[0]["note"] == "Nguồn: AI"
    assert c.get("/api/music/file/lofi.mp3").content == b"mp3"
    assert isinstance(c.get("/api/characters").json(), list)


def test_service_status_is_guarded_and_reports_supervisor_state(env):
    services = {"catalog": {"state": "up", "pid": 123, "port": 8101, "restarts": 0}}
    app = FastAPI()
    app.include_router(api.router(env.store, env.runner, token=TOKEN, service_status=lambda: services))
    client = TestClient(app, base_url="http://127.0.0.1:8080")

    assert client.get("/api/services").status_code == 401
    assert client.get("/api/session").json() == {"ok": True}
    assert client.get("/api/services").json() == {"services": services}


# ---------------------------------------------------------------- step 5: write endpoints
def test_create_job_with_character_and_ai_music(env, tmp_path, monkeypatch):
    c = authed(env)
    preset = tmp_path / "lib" / "library" / "characters" / "an"
    preset.mkdir(parents=True)
    (preset / "character.json").write_text(json.dumps({"name": "An", "description": "An, a woman"}), encoding="utf-8")
    monkeypatch.setattr(api, "PROJECT_ROOT", tmp_path / "lib")
    r = c.post("/api/jobs", json={"topic": "Ngủ trưa bao lâu là đủ?", "duration": 45, "character": "an", "music": "ai"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["job"] == "0003" and "#0003" in d["reply"] and any("nhân vật an" in n for n in d["notes"])
    assert json.loads((env.root / "0003" / "brief.json").read_text(encoding="utf-8"))["duration_s"] == 45
    assert json.loads((env.root / "0003" / "character.json").read_text(encoding="utf-8"))["name"] == "An"
    assert env.store.get("0003")["state"] == "queued"
    assert c.post("/api/jobs", json={"topic": "x"}).status_code == 422                       # too short
    assert c.post("/api/jobs", json={"topic": "Chủ đề hợp lệ", "duration": 999}).status_code == 422
    assert c.post("/api/jobs", json={"topic": "Chủ đề hợp lệ", "character": "../x"}).status_code == 422
    # Tạo video → tự duyệt + giọng riêng của job
    r = c.post("/api/jobs", json={"topic": "Ngủ bù có cứu được não?", "auto_approve": True, "voice": "Mai  Anh"}).json()
    jid = r["job"]
    assert any("tự duyệt" in n for n in r["notes"]) and any("giọng Mai Anh" in n for n in r["notes"])
    assert json.loads((env.root / jid / "auto_approve.json").read_text(encoding="utf-8"))["on"] is True
    assert json.loads((env.root / jid / "voice.json").read_text(encoding="utf-8"))["voice"] == "Mai Anh"
    assert c.get(f"/api/jobs/{jid}").json()["card"]["auto_approve"] is True
    assert c.post("/api/jobs", json={"topic": "Chủ đề hợp lệ", "voice": "<x>"}).status_code == 400
    # bật / tắt trên trang chi tiết
    off = c.put(f"/api/jobs/{jid}/auto", json={"on": False}).json()
    assert off["auto_approve"] is False and "tắt" in off["reply"] and c.get(f"/api/jobs/{jid}").json()["card"]["auto_approve"] is False
    assert c.put("/api/jobs/9999/auto", json={"on": True}).status_code == 404


def test_create_job_with_a_library_track(env):
    c = authed(env)
    (env.root / "music").mkdir()
    (env.root / "music" / "lofi.mp3").write_bytes(b"ID3")
    r = c.post("/api/jobs", json={"topic": "Ngủ trưa bao lâu là đủ?", "music_track": "lofi.mp3"}).json()
    choice = json.loads((env.root / r["job"] / "assets" / "music" / "choice.json").read_text(encoding="utf-8"))
    assert choice["source"] == "file" and choice["auto_cut"] and any("tự cắt" in n for n in r["notes"])
    assert c.post("/api/jobs", json={"topic": "Chủ đề hợp lệ", "music_track": "nope.mp3"}).status_code == 404
    assert c.post("/api/jobs", json={"topic": "Chủ đề hợp lệ", "music_track": "../x.mp3"}).status_code == 400
    assert c.post("/api/jobs", json={"topic": "Chủ đề hợp lệ", "music": "ai", "music_track": "lofi.mp3"}).status_code == 400


def test_actions_runner_job_and_local_job(env):
    c = authed(env)
    r = c.post("/api/jobs/0002/action", json={"action": "approve"}).json()
    assert "đang chạy bước research" in r["reply"]                                           # Runner.handle text, as on LINE
    r = c.post("/api/jobs/0002/action", json={"action": "cancel"}).json()
    assert env.store.get("0002")["state"] == "cancelled" and r["card"]["view"] == "cancelled"
    assert c.post("/api/jobs/0002/action", json={"action": "reopen"}, headers={"X-Studio-Client": "mcp"}).status_code == 403   # ADR-0067: a person only
    r = c.post("/api/jobs/0002/action", json={"action": "reopen"}).json()
    assert env.store.get("0002")["state"] == "queued" and "Đã mở lại" in r["reply"]
    assert c.post("/api/jobs/0001/action", json={"action": "reopen"}).status_code == 409                  # no runner row
    # local job 0001 (stage.sh): proposal waiting → pick an angle without the runner
    prop = {"concept_options": [{"id": f"a{i}", "title": "t", "hook": "h", "fact_ids": ["f01"]} for i in (1, 2, 3)],
            "selected_concept": "a1", "approval": {"status": "pending"},
            "production_plan": {k: "x" for k in ("voice", "visuals", "music", "subtitles", "compose")},
            "cost_estimate": {"line_items": [{"item": "tts", "tool": "vieneu", "usd": 0}], "total_usd": 0}}
    (env.root / "0001" / "proposal.json").write_text(json.dumps(prop), encoding="utf-8")
    (env.root / "0001" / "research_brief.json").write_text("{}", encoding="utf-8")
    checkpoint.write("0001", "research", "completed")
    checkpoint.write("0001", "proposal", "awaiting_human", gated=True)
    r = c.post("/api/jobs/0001/action", json={"action": "pick", "angle": "a2"})
    assert r.status_code == 200, r.text
    assert checkpoint.read("0001", "proposal")["status"] == "completed"
    saved = json.loads((env.root / "0001" / "proposal.json").read_text(encoding="utf-8"))
    assert saved["selected_concept"] == "a2" and saved["approval"]["by"] == "chủ studio (UI)"
    assert checkpoint.read("0001", "proposal")["feedback"] == "chọn góc a2 qua UI"           # not "qua CLI"
    assert c.post("/api/jobs/0001/action", json={"action": "approve"}).status_code == 409    # nothing waiting any more
    assert c.post("/api/jobs/0001/action", json={"action": "feedback", "text": "hay hơn"}).status_code == 409   # local: no runner
    assert c.post("/api/jobs/0001/action", json={"action": "rm -rf"}).status_code == 422
    r = c.post("/api/jobs/0001/action", json={"action": "resume"}).json()                    # hand the local job to the runner
    assert env.store.get("0001")["state"] == "queued" and "chạy tiếp" in r["reply"]


def test_delete_moves_to_trash_and_ids_are_not_reused(env):
    c = authed(env)
    assert c.delete("/api/jobs/0002").status_code == 409                                     # running
    r = c.delete("/api/jobs/0001")
    assert r.status_code == 200 and r.json()["trashed"].startswith("_trash/0001-")
    assert not (env.root / "0001").exists() and (env.root / r.json()["trashed"] / "brief.json").is_file()
    assert [i["id"] for i in c.get("/api/jobs").json()["items"]] == ["0002"]
    env.store.update("0002", state="failed")
    assert c.delete("/api/jobs/0002").status_code == 200 and env.store.get("0002") is None
    assert jobcli.next_job_id() == "0003"                                                    # 0001/0002 sit in _trash: never reused
    assert c.delete("/api/jobs/0009").status_code == 404


def test_config_has_no_secrets(env, monkeypatch):
    monkeypatch.setenv("LINE_CHANNEL_SECRET", "s3cr3t-value")
    c = authed(env)
    d = c.get("/api/config").json()
    assert d["config"]["video"]["width"] == 1080 and d["paths"]["data"] == str(env.root)
    assert "s3cr3t-value" not in json.dumps(d)


def test_task_endpoints(env, tmp_path, monkeypatch):
    import sys
    import time as _t
    from services.orchestrator import tasks as T
    monkeypatch.setattr(T, "KINDS", dict(T.KINDS))

    @T.kind("echo", "In thử")
    def _echo(p):
        return T.Spec([sys.executable, "-c", "print('xin chào')"], "echo")

    tm = T.TaskManager(tmp_path / "t.db", tmp_path / "_tasks")
    app = FastAPI()
    runner = Runner(env.store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: None, script=lambda a, l: 0)
    app.include_router(api.router(env.store, runner, token=TOKEN, tasks=tm))
    c = TestClient(app, base_url="http://127.0.0.1:8080")
    c.get("/api/session")
    assert c.post("/api/tasks", json={"kind": "rm -rf"}).status_code == 422            # not even a valid kind name
    assert c.post("/api/tasks", json={"kind": "nope"}).status_code == 409
    t = c.post("/api/tasks", json={"kind": "echo"}).json()
    for _ in range(100):
        tm.tick()
        d = c.get(f"/api/tasks/{t['id']}").json()
        if d["task"]["state"] == "done":
            break
        _t.sleep(0.05)
    assert d["task"]["state"] == "done" and "xin chào" in d["log"] and d["next"] > 0
    assert c.get(f"/api/tasks/{t['id']}?since={d['next']}").json()["log"] == ""
    lst = c.get("/api/tasks").json()
    assert lst["items"][0]["id"] == t["id"] and lst["kinds"]["check"].startswith("Chạy test")
    assert c.post(f"/api/tasks/{t['id']}/cancel").json()["state"] == "done"            # finished: cancel is a no-op
    assert c.get("/api/status").json()["tasks"] == {"running": [], "queued": 0}
    assert c.get("/api/tasks/999").status_code == 404


def test_set_and_clear_job_character(env, tmp_path, monkeypatch):
    c = authed(env)
    preset = tmp_path / "lib" / "library" / "characters" / "an"
    preset.mkdir(parents=True)
    (preset / "character.json").write_text(json.dumps({"name": "An", "description": "An, a woman"}), encoding="utf-8")
    monkeypatch.setattr(api, "PROJECT_ROOT", tmp_path / "lib")
    r = c.put("/api/jobs/0001/character", json={"preset": "an"})
    assert r.status_code == 200 and r.json()["character"]["name"] == "An" and (env.root / "0001" / "character.json").is_file()
    assert c.put("/api/jobs/0001/character", json={"preset": "nope"}).status_code == 409
    assert c.put("/api/jobs/0001/character", json={"preset": "../x"}).status_code == 422
    assert c.put("/api/jobs/0002/character", json={"preset": "an"}).status_code == 409        # running
    assert c.put("/api/jobs/0001/character", json={"preset": None}).json() == {"character": None}
    assert not (env.root / "0001" / "character.json").exists()


@pytest.mark.skipif(not __import__("shutil").which("ffmpeg"), reason="needs ffmpeg")
def test_music_library_upload_note_suggest_delete(env, tmp_path):
    import subprocess
    c = authed(env)
    wav = tmp_path / "src.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=90",
                    "-af", "volume='if(lt(t,15),0.01,0.8)':eval=frame", str(wav)], check=True)
    r = c.put("/api/music/upload", params={"name": "../../Lofi đêm.wav", "note": "Nguồn: tự làm"}, content=wav.read_bytes())
    assert r.status_code == 200, r.text
    name = r.json()["name"]
    assert "/" not in name and name.endswith(".wav")                                       # path stripped, safe name
    lst = c.get("/api/music").json()
    assert lst[0]["name"] == name and lst[0]["note"] == "Nguồn: tự làm" and 89 < lst[0]["duration_s"] < 91
    bad = c.put("/api/music/upload", params={"name": "x.mp3"}, content=b"not audio")
    assert bad.status_code == 400
    assert c.put("/api/music/upload", params={"name": "x.exe"}, content=b"zz").status_code == 400
    assert c.put(f"/api/music/{name}/note", json={"note": "CC-BY"}).json()["note"] == "CC-BY"
    (env.root / "0001" / "script.json").write_text(json.dumps({"duration_s": 57.0}), encoding="utf-8")
    sg = c.get("/api/music/suggest", params={"job": "0001", "name": name}).json()
    assert sg["from_s"] >= 15 and sg["length_s"] > 50 and "→" in sg["label"]
    assert c.get("/api/music/suggest", params={"job": "0001", "name": "../x.wav"}).status_code == 400
    d = c.delete(f"/api/music/{name}").json()
    assert d["trashed"].startswith(".trash/") and not c.get("/api/music").json()
    assert (env.root / "music" / d["trashed"]).is_file()


def test_voices_list_samples_and_set_voice(env, tmp_path, monkeypatch):
    c = authed(env)
    cfg = tmp_path / "studio.yaml"
    cfg.write_text('line:\n  voice: "keep"\ntts:\n  provider: vieneu   # chốt P0\n  fallback: zerotts\n  voice: "Trúc Ly"\n'
                   '  sample_rate: 48000\nmusic:\n  voice: x\n', encoding="utf-8")
    monkeypatch.setattr(api, "CONFIG_FILE", cfg)
    v = c.get("/api/voices").json()
    assert v["lists"] == {"vieneu": None, "zerotts": None} and v["samples"] == []
    d = tmp_path / "_tts_ab"
    d.mkdir()
    (d / "voices-vieneu.json").write_text(json.dumps({"provider": "vieneu", "voices": [{"id": "Trúc Ly", "label": "Nữ miền Nam"}]}), encoding="utf-8")
    (d / "vieneu-Trúc_Ly.wav").write_bytes(b"RIFF")
    (d / "result.json").write_text(json.dumps([{"provider": "vieneu", "voice": "Trúc Ly", "file": "/elsewhere/vieneu-Trúc_Ly.wav", "rtf": 0.4},
                                               {"provider": "zerotts", "voice": "maichi", "file": "/x/zerotts-maichi.wav"}]), encoding="utf-8")
    v = c.get("/api/voices").json()
    assert v["lists"]["vieneu"]["voices"][0]["id"] == "Trúc Ly"
    assert [s["name"] for s in v["samples"]] == ["vieneu-Trúc_Ly.wav"]                   # missing wav is skipped
    assert c.get("/api/voices/sample/vieneu-Trúc_Ly.wav").content == b"RIFF"
    assert c.get("/api/voices/sample/..%2Fresult.json").status_code in (400, 404)
    assert c.get("/api/voices/sample/result.json").status_code == 400
    r = c.put("/api/config/tts", json={"voice": "Hải Đăng"})
    assert r.status_code == 200, r.text
    text = cfg.read_text(encoding="utf-8")
    assert '  voice: "Hải Đăng"\n' in text and "provider: vieneu   # chốt P0" in text            # comment kept
    assert 'voice: "keep"' in text and "  voice: x\n" in text                                 # other sections untouched
    assert r.json()["tts"]["voice"] == "Hải Đăng"
    c.put("/api/config/tts", json={"voice": "maichi", "provider": "zerotts"})
    assert 'provider: "zerotts"   # chốt P0' in cfg.read_text(encoding="utf-8")
    assert c.put("/api/config/tts", json={"voice": "a\nb: c"}).status_code in (400, 422)
    assert c.put("/api/config/tts", json={"voice": "An", "provider": "x"}).status_code == 422
    cfg.write_text("tts:\n  provider: vieneu\n", encoding="utf-8")
    assert c.put("/api/config/tts", json={"voice": "An"}).status_code == 409


def test_kho_giong_sets_the_english_voice_apart(env, tmp_path, monkeypatch):
    """ADR-0049: Kokoro in Kho giọng — "Dùng giọng này" of an English voice writes tts.en.voice only; a Vietnamese pick
    never rewrites the nested tts.en.provider / tts.en.voice (the regex used to match them too)."""
    import yaml
    c = authed(env)
    cfg = tmp_path / "studio.yaml"
    cfg.write_text('tts:\n  provider: vieneu   # chốt P0\n  voice: "Trúc Ly"\n  syllables_per_s: 4.75\n  # tiếng Anh\n'
                   '  en:\n    provider: kokoro\n    voice: af_heart\n    words_per_s: 2.5\nmusic:\n  voice: x\n', encoding="utf-8")
    monkeypatch.setattr(api, "CONFIG_FILE", cfg)
    assert c.put("/api/config/tts", json={"voice": "Hải Đăng", "provider": "zerotts"}).status_code == 200
    tts = yaml.safe_load(cfg.read_text(encoding="utf-8"))["tts"]
    assert tts["voice"] == "Hải Đăng" and tts["provider"] == "zerotts"
    assert tts["en"] == {"provider": "kokoro", "voice": "af_heart", "words_per_s": 2.5}
    r = c.put("/api/config/tts", json={"voice": "bm_george", "provider": "kokoro"})
    assert r.status_code == 200, r.text
    text = cfg.read_text(encoding="utf-8")
    tts = yaml.safe_load(text)["tts"]
    assert tts["en"]["voice"] == "bm_george" and tts["en"]["provider"] == "kokoro" and tts["voice"] == "Hải Đăng"
    assert "provider: \"zerotts\"   # chốt P0" in text and "  # tiếng Anh\n" in text and "  voice: x\n" in text
    assert r.json()["tts"]["en"]["voice"] == "bm_george"
    assert c.put("/api/config/tts", json={"voice": "Trúc Ly", "provider": "kokoro"}).status_code == 400
    cfg.write_text('tts:\n  provider: vieneu\n  voice: "Trúc Ly"\n', encoding="utf-8")   # no tts.en: write nothing
    assert c.put("/api/config/tts", json={"voice": "af_bella", "provider": "kokoro"}).status_code == 409


def test_the_voice_picker_of_an_english_job_lists_kokoro(env):
    """ADR-0049: "Giọng đọc của job này" (step Giọng · ảnh · nhạc) of an English job offers the Kokoro voices — a
    Vietnamese voice would never read it; a Vietnamese job keeps the machine's cached list."""
    from libs.platform.platform import data_dir
    for jid, lang in (("0098", "en"), ("0099", "vi")):
        (data_dir() / jid).mkdir(parents=True, exist_ok=True)
        (data_dir() / jid / "brief.json").write_text(json.dumps({"topic": "x", "language": lang, "mode": "story"}), encoding="utf-8")
    en = api.voice_options("0098")
    assert [v["id"] for v in en][:6] == ["af_heart", "af_bella", "am_michael", "am_adam", "bf_emma", "bm_george"]
    assert "am_puck" in [v["id"] for v in en]                    # ADR-0062: one voice per cartoon character
    assert en[2]["label"] == "am_michael — nam, Mỹ"
    assert api.voice_options("0099") == api.voice_options() and not any(v["id"] == "af_heart" for v in api.voice_options("0099"))


def test_character_create_edit_pictures(env, tmp_path, monkeypatch):
    c = authed(env)
    monkeypatch.setattr(api, "PROJECT_ROOT", tmp_path / "lib")
    png = b"\x89PNG\r\n\x1a\n" + b"0" * 32
    body = {"id": "mai", "name": "Mai", "description": "Mai, a 22-year-old Vietnamese woman with short hair", "seed": 9}
    r = c.post("/api/characters", json=body)
    assert r.status_code == 200, r.text
    d = tmp_path / "lib" / "library" / "characters" / "mai"
    assert r.json()["seed"] == 9 and "Mai, a 22" in (d / "prompt.txt").read_text(encoding="utf-8")
    assert c.post("/api/characters", json=body).status_code == 409
    assert c.post("/api/characters", json={**body, "id": "x2", "description": "Someone, a woman with hair"}).status_code == 400
    assert c.post("/api/characters", json={**body, "id": "../x"}).status_code == 422
    # pictures: magic bytes decide, names made safe, dataset separate
    up = c.put("/api/characters/mai/upload", params={"name": "Ảnh đẹp 1.jpg"}, content=png).json()
    assert up["name"] == "Anh-dep-1.png" and (d / "Anh-dep-1.png").is_file()
    assert c.put("/api/characters/mai/upload", params={"name": "../../x.jpg"}, content=png).json()["name"] == "x.png"
    assert c.put("/api/characters/mai/upload", params={"name": "a.png"}, content=b"<svg/>").status_code == 400
    assert c.put("/api/characters/mai/upload", params={"name": "a.png", "to": "x"}, content=png).status_code == 400
    ds = c.put("/api/characters/mai/upload", params={"name": "me.png", "to": "dataset"}, content=png).json()
    assert (d / "dataset" / ds["name"]).is_file()
    # edit: ref must be a picture in the folder; description rule kept
    assert c.put("/api/characters/mai", json={"ref": "nope.png"}).status_code == 400
    r = c.put("/api/characters/mai", json={"ref": "Anh-dep-1.png", "prompt": "Mai cười", "strength": 0.3})
    ch = r.json()
    assert ch["ref"] == "Anh-dep-1.png" and ch["prompt"] == "Mai cười" and ch["strength"] == 0.3 and ch["dataset"] == 1
    assert c.put("/api/characters/mai", json={"name": "Lan"}).status_code == 400
    assert c.put("/api/characters/mai", json={"voice": " Mai  Anh "}).json()["voice"] == "Mai Anh"           # default voice of its jobs
    assert c.put("/api/characters/mai", json={"voice": "<x>"}).status_code == 400
    assert c.put("/api/characters/mai", json={"voice": ""}).json()["voice"] is None
    # delete: ref refused, dataset picture + caption → .trash
    assert c.delete("/api/characters/mai/file/Anh-dep-1.png").status_code == 409
    (d / "dataset" / "me.txt").write_text("photo of maivn woman")
    t = c.delete("/api/characters/mai/file/dataset/me.png").json()["trashed"]
    assert (d / t).is_file() and (d / t).with_suffix(".txt").is_file() and not (d / "dataset" / "me.png").exists()
    assert c.delete("/api/characters/mai/file/character.json").status_code == 400
    assert c.delete("/api/characters/mai/file/lora/x/y.png").status_code == 400
    assert c.get("/api/characters").json()[0]["train"]["prepared"] is False


def test_free_vram_unloads_ollama_models(env, tmp_path, monkeypatch):
    c = authed(env)
    unloaded = []
    monkeypatch.setattr(api, "_ollama", lambda: {"up": True, "loaded": ["qwen3:4b", "gemma3:4b"]})
    monkeypatch.setattr(api, "_ollama_unload", unloaded.append)
    monkeypatch.setattr(api.time, "sleep", lambda s: None)
    # job 0002 is running research and the runner is in local mode (fixture) → would reload at once
    r = c.post("/api/ollama/unload")
    assert r.status_code == 409 and "0002" in r.json()["detail"] and not unloaded
    env.store.update("0002", stage="assets")
    r = c.post("/api/ollama/unload").json()
    assert r["freed"] == ["qwen3:4b", "gemma3:4b"] == unloaded
    monkeypatch.setattr(api, "_ollama", lambda: {"up": False, "loaded": []})
    assert c.post("/api/ollama/unload").json()["note"].startswith("Ollama không chạy")


def test_job_detail_says_who_made_each_stage(env):
    from services.creative import engine
    c = authed(env)
    engine.record("0001", "intake", "local", "qwen3:4b")
    engine.record("0001", "research", "claude")
    with pytest.raises(ValueError):
        engine.record("0001", "script", "gpt")
    st = {s["stage"]: s["engine"] for s in c.get("/api/jobs/0001").json()["stages"]}
    assert st["intake"]["engine"] == "local" and st["intake"]["model"] == "qwen3:4b"
    assert st["research"]["engine"] == "claude" and st["script"] is None and st["assets"] is None


def test_the_model_picker_shows_status_and_tags_like_local_ai(env, monkeypatch):
    """ADR-0058: each API model carries what it is for (tags, local-ai-agent's rule) and its quota state — local-ai's
    (⛔ day · ⏳ minute · 💳 credit) or the studio's own day-quota record (model_quota) with when it comes back."""
    from services.creative import local_agent, model_quota
    c = authed(env)
    acc = {"provider": "openrouter", "provider_name": "OpenRouter", "account_id": "o1", "account_name": "Free"}
    models = [{**acc, "id": "api:o1:google/gemma-4-31b-it:free", "model": "google/gemma-4-31b-it:free", "coding_fit": "ok",
               "free": True, "capabilities": ["chat"], "input_modalities": ["text", "image"], "output_modalities": ["text"],
               "quota_state": "minute", "quota_text": "429 lúc 10:01"},
              {**acc, "id": "api:o1:qwen/qwen3-coder:free", "model": "qwen/qwen3-coder:free", "coding_fit": "recommended",
               "free": True, "quota_state": "unknown"},
              {**acc, "id": "api:o1:nvidia/nemotron-nano-vl", "model": "nvidia/nemotron-nano-vl", "coding_fit": "ok",
               "quota_state": "ok", "quota_text": "✓ gọi được"},
              {**acc, "id": "api:o1:deepseek/deepseek-r1", "model": "deepseek/deepseek-r1", "coding_fit": "recommended",
               "quota_state": "unknown"}]
    monkeypatch.setattr(local_agent, "agent_get", lambda path, timeout=5.0: models if "providers" in path else [])
    model_quota.mark("api:o1:deepseek/deepseek-r1", "429 hết quota ngày, reset lúc 07:00")
    api._CATALOG.update(at=0, data=None)
    got = {m["id"].split(":", 2)[2]: m for m in
           next(s for s in c.get("/api/engines").json()["local"]["sources"] if s["id"] == "o1")["models"]}
    gemma, coder, vl, r1 = (got[k] for k in ("google/gemma-4-31b-it:free", "qwen/qwen3-coder:free",
                                              "nvidia/nemotron-nano-vl", "deepseek/deepseek-r1"))
    assert gemma["tags"] == ["Multimodal"] and coder["tags"] == ["Chuyên code"] and r1["tags"] == ["Đa năng / Reasoning"]
    assert vl["tags"] == ["Visual Docs", "Multimodal"] and "free" in gemma["flags"]
    assert gemma["quota"] == {"state": "minute", "text": "429 lúc 10:01"} and not gemma["blocked"] and "⏳" in gemma["note"]
    assert "quota" not in coder and "quota" not in vl and not coder["blocked"]          # unknown / ok: nothing to say
    assert r1["blocked"] and r1["quota"]["state"] == "day" and "07:00" in r1["quota"]["text"] and "(tới 07:00" in r1["note"]
    assert list(got)[-1] == "deepseek/deepseek-r1"                                     # blocked ones last
    assert api.model_use_tags("whisper-large", None, None, None) == ["Đa năng / Reasoning"]


def test_engines_catalog_config_and_job_plan(env, tmp_path, monkeypatch):
    from services.creative import local_agent
    c = authed(env)
    models = [{"id": "api:a1:gemini-x", "model": "gemini-x", "provider": "gemini", "provider_name": "Google Gemini", "account_id": "a1",
               "account_name": "Acc", "coding_fit": "recommended", "quota_state": "unknown", "workflow_ok": True, "free": False},
              {"id": "api:a1:tts", "model": "tts", "provider": "gemini", "provider_name": "Google Gemini", "account_id": "a1",
               "account_name": "Acc", "coding_fit": "no", "quota_state": "unknown"},
              {"id": "api:a2:paid", "model": "paid", "provider": "openrouter", "provider_name": "OpenRouter", "account_id": "a2",
               "account_name": "B", "coding_fit": "ok", "quota_state": "credit"},
              {"id": "api:a1:busy", "model": "busy", "provider": "gemini", "provider_name": "Google Gemini", "account_id": "a1",
               "account_name": "Acc", "coding_fit": "ok", "quota_state": "day"}]
    monkeypatch.setattr(local_agent, "agent_get", lambda path, timeout=5.0: models if "providers" in path else ["qwen3:4b", "nomic-embed-text:latest"])
    api._CATALOG.update(at=0, data=None)
    e = c.get("/api/engines").json()
    src = {s["id"]: s for s in e["local"]["sources"]}
    assert [m["id"] for m in src["ollama"]["models"]] == ["qwen3:4b"]                       # embedding model hidden
    ids = {m["id"]: m for m in src["a1"]["models"]}
    assert set(ids) == {"api:a1:gemini-x", "api:a1:busy"} and ids["api:a1:busy"]["blocked"] and src["a1"]["hidden"] == 1   # tts hidden
    assert ids["api:a1:gemini-x"]["tier"] == "medium" and e["stage_need"]["script"] == "strong"
    # source: `"a2" not in src` (no credit → not listed); ADR-0058: listed, greyed (blocked) with 💳 like local-ai-agent
    assert [(m["id"], m["blocked"], m["quota"]["state"]) for m in src["a2"]["models"]] == [("api:a2:paid", True, "credit")]
    assert src["a1"]["external"] and e["default"]["engine"] == "local"
    assert e["stages"]["script"]["engine"] == "local"
    cfg = tmp_path / "studio.yaml"
    cfg.write_text("video:\n  fps: 30\n\nline:\n  gates: [proposal]\n", encoding="utf-8")
    monkeypatch.setattr(api, "CONFIG_FILE", cfg)
    r = c.put("/api/config/creative", json={"engine": "claude", "claude_model": "sonnet", "model": "qwen3:4b",
                                            "stages": {"research": {"engine": "local", "model": "api:a1:gemini-x"}}})
    assert r.status_code == 200, r.text
    assert r.json()["stages"]["research"]["model"] == "api:a1:gemini-x" and r.json()["stages"]["script"]["model"] == "sonnet"
    text = cfg.read_text(encoding="utf-8")
    assert text.index("creative:") < text.index("line:") and "fps: 30" in text and "gates: [proposal]" in text
    assert c.put("/api/config/creative", json={"engine": "", "stages": {}}).status_code == 200      # rewrites the block in place
    # keys of creative: it does not write (Claude API, ADR-0013) are kept with their comments — a save wiped them (2026-12-10)
    cfg.write_text("creative:\n  # đầu khối\n  engine: \"\"\n  model: \"\"\n  stages: {}\n  fallback_models: []\n"
                   "  # Claude API\n  claude_api_models:   # bí danh\n    opus: {id: claude-opus-5-5, input_usd_per_mtok: 4.0}\n"
                   "  claude_api:\n    default_model: opus\n\nline:\n  gates: [proposal]\n", encoding="utf-8")
    assert c.put("/api/config/creative", json={"engine": "local", "model": "qwen3:8b"}).status_code == 200
    text = cfg.read_text(encoding="utf-8")
    assert "  # Claude API\n  claude_api_models:   # bí danh\n    opus: {id: claude-opus-5-5, input_usd_per_mtok: 4.0}\n" in text
    assert "  claude_api:\n    default_model: opus\n" in text and "model: \"qwen3:8b\"" in text and text.count("creative:") == 1
    assert "# đầu khối" not in text and "gates: [proposal]" in text
    assert c.put("/api/config/creative", json={"engine": ""}).status_code == 200 and "claude_api_models:" in cfg.read_text(encoding="utf-8")
    # a config/ that cannot be written (the image's read-only copy in Docker, 2026-12-10): a clear 409, never a 500
    real_write = Path.write_text
    def read_only(self, *a, **k):
        if self.name.endswith(".yaml.tmp"):
            raise OSError(30, "Read-only file system")
        return real_write(self, *a, **k)
    monkeypatch.setattr(Path, "write_text", read_only)
    r = c.put("/api/config/creative", json={"engine": "local"})
    assert r.status_code == 409 and "Read-only file system" in r.json()["detail"] and "./config" in r.json()["detail"]
    monkeypatch.setattr(Path, "write_text", real_write)
    assert cfg.read_text(encoding="utf-8").count("creative:") == 1
    # model dự phòng: written, then kept by a save that does not send it (the Trạng thái page)
    r = c.put("/api/config/creative", json={"engine": "local", "fallback_models": ["api:a1:gemini-x"]})
    assert r.status_code == 200 and r.json()["creative"]["fallback_models"] == ["api:a1:gemini-x"]
    assert c.put("/api/config/creative", json={"engine": "local"}).json()["creative"]["fallback_models"] == ["api:a1:gemini-x"]
    assert c.put("/api/config/creative", json={"fallback_models": ["-x"]}).status_code == 400
    assert "fallback_models" not in c.put("/api/config/creative", json={"engine": "", "fallback_models": []}).json()["creative"]
    assert c.put("/api/config/creative", json={"engine": "gpt"}).status_code == 400
    assert c.put("/api/config/creative", json={"stages": {"assets": {"engine": "local"}}}).status_code == 400
    r = c.put("/api/jobs/0001/engine", json={"engine": "local", "model": "api:a1:gemini-x"}).json()
    assert r["engine_plan"]["model"] == "api:a1:gemini-x" and r["stages"]["proposal"]["source"] == "job"
    d = c.get("/api/jobs/0001").json()
    planned = {s["stage"]: s["planned"] for s in d["stages"]}
    assert planned["script"]["model"] == "api:a1:gemini-x" and planned["assets"] is None and d["engine_plan"]["engine"] == "local"
    assert c.put("/api/jobs/0001/engine", json={"model": "a b"}).status_code == 400
    r = c.put("/api/jobs/0001/engine", json={"engine": "local", "model": "api:a1:gemini-x", "fallback_models": ["api:a1:busy"]}).json()
    assert r["engine_plan"]["fallback_models"] == ["api:a1:busy"]                     # model dự phòng of one job (hết quota → đổi)
    j = c.post("/api/jobs", json={"topic": "Ngủ trưa bao lâu là đủ?", "engine": "claude", "claude_model": "haiku"}).json()
    assert json.loads((env.root / j["job"] / "engine_plan.json").read_text())["claude_model"] == "haiku"
    assert c.post("/api/jobs", json={"topic": "Chủ đề hợp lệ", "engine": "x"}).status_code == 400


def test_lab_try_endpoint(env, monkeypatch):
    from services.creative import lab
    c = authed(env)
    assert c.post("/api/lab/try", json={"job": "0001", "stage": "assets", "model": ""}).status_code == 409
    monkeypatch.setattr(lab, "try_stage", lambda job, stage, model, timeout_s=None: {"ok": True, "job": job, "stage": stage, "model": model})
    r = c.post("/api/lab/try", json={"job": "0001", "stage": "research", "model": " qwen3:8b "}).json()
    assert r == {"ok": True, "job": "0001", "stage": "research", "model": "qwen3:8b"}
    assert c.post("/api/lab/try", json={"job": "../x", "stage": "research"}).status_code == 422


def test_step_and_release_endpoints(env):
    c = authed(env)
    assert c.post("/api/jobs/0001/draft").status_code == 409                       # never finished: no release to draft from
    assert c.post("/api/jobs/0001/publish").status_code == 409
    assert c.post("/api/jobs/0001/discard").status_code == 409
    imp = c.get("/api/jobs/0001/steps/intake/impact").json()
    assert imp["stage"] == "intake" and imp["draft"] is False and imp["reset"] == []
    assert c.get("/api/jobs/0001/steps/nope/impact").status_code == 404
    r = c.put("/api/jobs/0001/steps/intake", json={"data": {"topic": 1}, "dry_run": True})
    assert r.status_code == 400 and "schema" in r.json()["detail"].lower()
    assert c.put("/api/jobs/0001/steps/assets", json={"data": {}}).status_code == 400  # not editable by hand
    assert c.get("/api/jobs/0001/steps/intake/versions").json() == []
    assert c.post("/api/jobs/0001/steps/intake/versions/../restore").status_code in (400, 404)
    brief = json.loads((env.root / "0001" / "brief.json").read_text(encoding="utf-8"))
    brief["audience"] = "Sinh viên năm nhất"
    r = c.put("/api/jobs/0001/steps/intake", json={"data": brief})
    assert r.status_code == 200, r.text
    assert c.get("/api/jobs/0001/steps/intake/versions").json()[0]["note"] == "sửa tay trên UI"
    d = c.get("/api/jobs/0001").json()
    assert d["release"]["current"] is None and d["card"]["release"] is None
    assert next(s for s in d["stages"] if s["stage"] == "intake")["versions"] == 1
    assert c.put("/api/jobs/0002/steps/intake", json={"data": brief}).status_code == 409          # runner is running 0002
    r = c.post("/api/jobs/0002/action", json={"action": "music_switch", "track": "x.mp3"})   # running, but not making music
    assert r.status_code == 200 and "không đang tạo nhạc" in r.json()["reply"] and c.get("/api/jobs/0002").json()["music_ai"] is None


def test_series_api_chat_engine_plans_through_agent(env, monkeypatch):
    """Engine Agent chat (no model): the series is made, no planning task; the page gives a prompt for the agent chat,
    the agent's answer (CLI --answer or pasted on the UI) goes through the same QA as a model's."""
    import json as _json
    from services.creative import series
    from tests.creative.test_series import good_plan
    c = authed(env)
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "chat")
    r = c.post("/api/series", json={"theme": "Ngủ đủ giấc cho Gen Z", "episodes": 3, "auto_approve": False})
    assert r.status_code == 200, r.text
    assert r.json()["chat"] is True and r.json()["task"] is None
    sid = r.json()["series"]["id"]
    d = c.get(f"/api/series/{sid}").json()
    assert f"--print-prompt" in d["plan_chat"]["agent_prompt"] and f"--answer projects/_series/{sid}/plan_answer.md" in d["plan_chat"]["agent_prompt"]
    p = c.get(f"/api/series/{sid}/plan/prompt").json()["prompt"]
    assert f"# SERIES {sid}" in p and "được tra web" in p and "không lên web" not in p
    bad = c.post(f"/api/series/{sid}/plan/answer", json={"text": "tôi chưa nghĩ ra kế hoạch nào cả"}).json()
    assert not bad["ok"] and bad["state"] == "plan_failed" and bad["issues"]
    assert "LỖI CẦN SỬA" in c.get(f"/api/series/{sid}/plan/prompt").json()["prompt"]          # next round: fix those
    answer = "<<<FILE series_plan.json>>>\n" + _json.dumps(good_plan(), ensure_ascii=False) + "\n<<<END>>>"
    ok = c.post(f"/api/series/{sid}/plan/answer", json={"text": answer}).json()
    assert ok["ok"] and ok["state"] == "review" and len(series.load(sid)["episodes"]) == 3
    r = c.post(f"/api/series/{sid}/action", json={"action": "replan", "feedback": "vui hơn"}).json()
    assert r["task"] is None and "Agent chat" in r["reply"] and series.load(sid)["feedback"] == "vui hơn"
    assert c.post(f"/api/series/{sid}/action", json={"action": "fix_advice"}).status_code == 409
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "local")
    assert c.get(f"/api/series/{sid}").json()["plan_chat"] is None                    # a model plans: no chat box


def test_series_api_set_mode(env, monkeypatch):
    """Đổi loại series (S5): facts → story clears the plan (kept in versions/), stays draft when no task runner."""
    from services.creative import series
    from tests.creative.test_series import good_plan
    c = authed(env)
    sid = c.post("/api/series", json={"theme": "Chàng khờ và tiểu thư", "episodes": 3, "start": False}).json()["series"]["id"]
    series.apply(sid, good_plan())
    assert c.post(f"/api/series/{sid}/action", json={"action": "set_mode"}).status_code == 400            # no mode
    assert c.post(f"/api/series/{sid}/action", json={"action": "set_mode", "mode": "poem"}).status_code == 422
    assert c.post(f"/api/series/{sid}/action", json={"action": "set_mode", "mode": "facts"}).status_code == 409   # same kind
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "local")
    r = c.post(f"/api/series/{sid}/action", json={"action": "set_mode", "mode": "story"})
    assert r.status_code == 200, r.text
    d = r.json()
    assert d["series"]["settings"]["mode"] == "story" and d["series"]["state"] == "draft" and d["task"] is None
    assert "truyện nhiều tập" in d["reply"] and "Lập kế hoạch" in d["reply"]
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "chat")                                  # chat: switched, the agent plans
    d = c.post(f"/api/series/{sid}/action", json={"action": "set_mode", "mode": "facts"}).json()
    assert d["series"]["settings"]["mode"] == "facts" and d["task"] is None and "Agent chat" in d["reply"]


def test_series_api_set_engine(env, monkeypatch):
    """Provider down (503): change the series' engine / model from the UI."""
    from services.creative import series
    c = authed(env)
    sid = c.post("/api/series", json={"theme": "Chàng khờ và tiểu thư", "mode": "story", "episodes": 3, "engine": "local",
                                      "model": "api:a:gemini", "start": False}).json()["series"]["id"]
    r = c.post(f"/api/series/{sid}/action", json={"action": "set_engine", "engine": "local", "model": "api:b:deepseek-v3"})
    assert r.status_code == 200, r.text
    assert series.load(sid)["settings"]["model"] == "api:b:deepseek-v3" and "deepseek-v3" in r.json()["reply"] and r.json()["task"] is None
    assert c.post(f"/api/series/{sid}/action", json={"action": "set_engine", "engine": "local", "model": "-x"}).status_code == 400
    r = c.post(f"/api/series/{sid}/action", json={"action": "set_engine", "engine": "local", "model": "api:b:deepseek-v3",
                                                  "fallback_models": ["api:a:gemini-2.5-flash", "api:c:gpt"]})
    assert series.load(sid)["settings"]["fallback_models"] == ["api:a:gemini-2.5-flash", "api:c:gpt"] and "dự phòng: gemini-2.5-flash, gpt" in r.json()["reply"]
    assert c.post(f"/api/series/{sid}/action", json={"action": "set_engine", "engine": "local", "model": "api:b:x",
                                                     "fallback_models": ["bad model"]}).status_code == 400
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "chat")
    r = c.post(f"/api/series/{sid}/action", json={"action": "set_engine", "engine": "chat", "replan": True}).json()
    assert r["task"] is None and "Agent chat" in r["reply"] and series.load(sid)["settings"]["engine"] == "chat"   # the agent plans
    assert c.post(f"/api/series/{sid}/action", json={"action": "set_engine", "engine": "local", "model": "api:b:x",
                                                     "replan": True}).status_code == 503                   # no task runner here


def test_series_api_fix_advice(env):
    from services.creative import series
    from tests.creative.test_series import good_story_plan
    c = authed(env)
    sid = c.post("/api/series", json={"theme": "Chàng khờ", "mode": "story", "episodes": 3, "engine": "local", "model": "api:a:g",
                                      "start": False}).json()["series"]["id"]
    p = good_story_plan()
    p["episodes"][1]["open_loop"] = "Điện thoại rung lên."
    series.apply(sid, p)
    got = c.get(f"/api/series/{sid}").json()
    d, rev = got["series"], got["advice_rev"]
    assert d["plan_advice"][0]["fix"].startswith("Giữ nguyên cliffhanger tập 2")
    stale = c.post(f"/api/series/{sid}/action", json={"action": "fix_advice", "advice": ["a1"], "advice_rev": "0" * 10})
    assert stale.status_code == 409 and "đã đổi" in stale.json()["detail"]                                # advice changed since seen
    assert c.post(f"/api/series/{sid}/action", json={"action": "fix_advice", "advice": ["a1"], "advice_rev": rev}).status_code == 503
    assert c.post(f"/api/series/{sid}/action", json={"action": "fix_advice", "advice": ["a1"]}).status_code == 503   # no task runner here, no rev: still accepted
    data = series.load(sid)
    data["episodes"][0]["job"] = "0001"
    series.save(data)
    assert c.post(f"/api/series/{sid}/action", json={"action": "fix_advice"}).status_code == 409                  # an episode is made


def test_series_api_outline(env):
    from services.creative import series
    c = authed(env)
    r = c.post("/api/series", json={"theme": "Chàng khờ", "mode": "story", "episodes": 3, "outline": "- Tùng: bán bánh mì",
                                    "engine": "local", "model": "api:a:g", "start": False})
    sid = r.json()["series"]["id"]
    assert series.load(sid)["outline"] == "- Tùng: bán bánh mì"
    assert c.post("/api/series", json={"theme": "x y z", "outline": "a" * 12500, "start": False}).status_code == 400
    r = c.post(f"/api/series/{sid}/action", json={"action": "set_outline", "outline": "- Vy: tiểu thư"})
    assert r.status_code == 200 and series.load(sid)["outline"] == "- Vy: tiểu thư" and "lần lập kế hoạch tới" in r.json()["reply"]
    assert c.post(f"/api/series/{sid}/action", json={"action": "set_outline", "outline": "x", "replan": True}).status_code == 503   # no task runner here
    assert series.load(sid)["outline"] == "x"                                          # saved anyway


def test_outline_extract_endpoint(env):
    from tests.creative.test_series import _docx
    c = authed(env)
    r = c.put("/api/outline/extract?name=phac-thao.txt", content="Tùng: bán bánh mì".encode("utf-8"))
    assert r.status_code == 200 and r.json()["text"] == "Tùng: bán bánh mì" and r.json()["max"] == 12000
    r = c.put("/api/outline/extract?name=a.docx", content=_docx("<w:p><w:r><w:t>Vy: tiểu thư</w:t></w:r></w:p>"))
    assert r.json()["text"] == "Vy: tiểu thư" and r.json()["chars"] == 12
    assert c.put("/api/outline/extract?name=a.pdf", content=b"%PDF").status_code == 400
    assert c.put("/api/outline/extract?name=a.docx", content=b"PK broken").status_code == 400


def test_series_api_story_mode(env):
    """S5: a story series — mode on create, the story bible in GET, beats kept by the plan editor."""
    from services.creative import series
    from tests.creative.test_series import good_story_plan
    c = authed(env)
    r = c.post("/api/series", json={"theme": "Chàng khờ và tiểu thư nhà họ Phạm", "mode": "story", "episodes": 3, "start": False})
    assert r.status_code == 200 and r.json()["series"]["settings"]["mode"] == "story"
    assert c.post("/api/series", json={"theme": "Chủ đề", "mode": "poem", "start": False}).status_code == 422
    sid = r.json()["series"]["id"]
    series.apply(sid, good_story_plan())
    d = c.get(f"/api/series/{sid}").json()
    assert d["story"]["characters"][0]["name"] == "Tùng" and d["research"] is None
    eps = d["series"]["episodes"]
    eps[0]["beats"] = ["Tùng ngã", "Vy đỡ dậy", "Bà Phạm nhìn thấy"]
    keep = ("title", "question", "angle", "fact_ids", "beats", "recap", "open_loop")
    out = c.put(f"/api/series/{sid}/plan", json={"episodes": [{k: e[k] for k in keep} for e in eps]}).json()
    assert out["series"]["episodes"][0]["beats"] == ["Tùng ngã", "Vy đỡ dậy", "Bà Phạm nhìn thấy"] and not out["series"]["plan_issues"]


def test_series_api_create_plan_edit_approve(env):
    from services.creative import series
    from tests.creative.test_series import good_plan
    c = authed(env)
    r = c.post("/api/series", json={"theme": "Giấc ngủ và bộ não", "episodes": 3, "duration": 45, "voice": "Mai Anh", "start": False,
                                    "max_tokens": 300000})
    assert r.json()["series"]["settings"]["max_tokens"] == 300000
    assert r.status_code == 200, r.text
    sid = r.json()["series"]["id"]
    assert r.json()["task"] is None and r.json()["series"]["state"] == "draft"
    lst = c.get("/api/series").json()
    assert lst["items"][0]["id"] == sid and lst["estimate"]["work_s"] > 0 and "limit" in lst["estimate"]
    assert c.post("/api/series", json={"theme": "x"}).status_code == 422
    (env.root / "music").mkdir(exist_ok=True)
    (env.root / "music" / "lofi.mp3").write_bytes(b"mp3")
    both = c.post("/api/series", json={"theme": "Giấc ngủ và bộ não", "music": "library", "music_track": "lofi.mp3", "start": False})
    assert both.status_code == 400 and "Chọn một" in both.json()["detail"]          # a track AND "tự chọn": not silently one of them
    assert c.post("/api/series", json={"theme": "Chủ đề", "episodes": 11}).status_code == 422
    assert c.post("/api/series", json={"theme": "Chủ đề", "voice": "<x>", "start": False}).status_code == 400
    assert c.post("/api/series", json={"theme": "Chủ đề", "character": "khong-co", "start": False}).status_code == 400
    assert c.post("/api/series", json={"theme": "Chủ đề"}).status_code == 503        # this test app has no task runner
    series.apply(sid, good_plan())                                                     # as services.creative.series_plan would
    d = c.get(f"/api/series/{sid}").json()
    assert d["series"]["state"] == "review" and len(d["research"]["facts"]) == 9 and d["tasks"] == []
    eps = d["series"]["episodes"]
    bad = c.put(f"/api/series/{sid}/plan", json={"episodes": [eps[1], eps[0], eps[2]]}).json()
    assert bad["series"]["plan_issues"]
    assert c.post(f"/api/series/{sid}/action", json={"action": "approve_plan"}).status_code == 409   # QA not passed
    ok = c.put(f"/api/series/{sid}/plan", json={"title": "Tên mới", "episodes": eps}).json()
    assert not ok["series"]["plan_issues"] and ok["series"]["title"] == "Tên mới"
    ap = c.post(f"/api/series/{sid}/action", json={"action": "approve_plan"}).json()
    assert ap["series"]["state"] == "approved" and ap["series"]["approved_by"] == "chủ studio (UI)"
    pa = c.post(f"/api/series/{sid}/action", json={"action": "pause"}).json()                # S2: approved → pause / resume
    assert pa["series"]["state"] == "paused" and "Đã tạm dừng" in pa["reply"]
    assert c.post(f"/api/series/{sid}/action", json={"action": "resume"}).json()["series"]["state"] == "running"
    assert c.post(f"/api/series/{sid}/action", json={"action": "skip"}).status_code == 409            # nothing running yet
    assert c.get(f"/api/series/{sid}").json()["jobs"] == {}
    b = c.post(f"/api/series/{sid}/action", json={"action": "set_budget", "max_tokens": 400000}).json()     # S4
    assert b["series"]["settings"]["max_tokens"] == 400000 and "400,000" in b["reply"]
    assert c.post(f"/api/series/{sid}/action", json={"action": "set_budget", "max_tokens": 10}).status_code == 422
    det0 = c.get(f"/api/series/{sid}").json()
    assert det0["budget"] == {"max_tokens": 400000, "used": 0, "left": 400000} and det0["link_warnings"] == []
    rt = c.post(f"/api/series/{sid}/action", json={"action": "set_retry", "auto_retry": 3, "on_fail": "skip"}).json()
    assert (rt["series"]["settings"]["auto_retry"], rt["series"]["settings"]["on_fail"]) == (3, "skip") and "3 lần" in rt["reply"]
    assert c.post(f"/api/series/{sid}/action", json={"action": "set_retry", "auto_retry": 9}).status_code == 422
    c.post(f"/api/series/{sid}/action", json={"action": "set_budget"})
    det = c.get(f"/api/series/{sid}").json()
    assert det["budget"]["max_tokens"] is None and det["totals"]["done"] == 0 and det["totals"]["episodes"] == 3 and det["totals"]["left_s"] == 3 * det["estimate"]["work_s"]
    assert c.get(f"/api/series/{sid}/captions").json() == {"text": "", "episodes": 0}
    assert c.get("/api/jobs?series=../x").status_code == 400 and c.get(f"/api/jobs?series={sid}").json()["items"] == []
    assert c.post(f"/api/series/{sid}/action", json={"action": "cancel"}).json()["series"]["state"] == "cancelled"
    assert c.put(f"/api/series/{sid}/plan", json={"episodes": eps}).status_code == 409             # cancelled: no edit
    assert c.get("/api/series/S99").status_code == 404 and c.get("/api/series/..%2Fx").status_code == 404


def test_delete_refused_while_queued_or_running(env):
    """Review r2 🟡R2: delete only checked "running" — a queued job (or one with a UI task) was moved under the runner."""
    c = authed(env)
    jobcli.main(["new", "Xếp hàng", "--audience", "Gen Z", "--id", "0003"])
    env.store.add("0003", "U1")                                          # queued
    r = c.delete("/api/jobs/0003")
    assert r.status_code == 409 and (env.root / "0003").is_dir()
    env.store.update("0003", state="paused", reason="adopted")
    assert c.delete("/api/jobs/0003").status_code == 200 and not (env.root / "0003").exists()
    assert env.store.get("0003") is None


def test_state_changes_only_from_the_ui_origin(env):
    """Review r2 🟡R4: another page on 127.0.0.1:<other port> is the same *site* — SameSite cookies do not stop it."""
    c = authed(env)
    evil = {"Origin": "http://127.0.0.1:5173"}
    assert c.post("/api/jobs/0001/discard", headers=evil).status_code == 403
    assert c.post("/api/jobs/0001/discard", headers={"Sec-Fetch-Site": "same-site"}).status_code == 403
    assert c.delete("/api/jobs/0001", headers=evil).status_code == 403 and (env.root / "0001").is_dir()
    ok = c.post("/api/jobs/0001/discard", headers={"Origin": "http://127.0.0.1:8080", "Sec-Fetch-Site": "same-origin"})
    assert ok.status_code != 403                                         # the UI itself (409: no draft here)
    assert c.get("/api/jobs", headers=evil).status_code == 200           # reading stays possible (needs the token)


def test_minor_hardening(env, monkeypatch):
    """Review r2: newline in ids, non-ASCII token, bad Content-Length, file headers, _trash name taken."""
    c = authed(env)
    assert c.get("/api/jobs/0001%0A").status_code == 404
    c2 = TestClient(c.app, base_url="http://127.0.0.1:8080")
    assert c2.get("/api/jobs", headers={"X-Studio-Token": "tökén".encode("utf-8")}).status_code == 401    # was a 500
    r = c.put("/api/music/upload?name=a.mp3", content=b"x", headers={"Content-Length": "abc"})
    assert r.status_code in (400, 422)
    f = c.get("/api/jobs/0001/file/qa/hook.jpg")
    assert f.headers["x-content-type-options"] == "nosniff" and "sandbox" in f.headers["content-security-policy"]
    taken = api._free(env.root / "_trash" / "x")
    (env.root / "_trash").mkdir(exist_ok=True)
    taken.mkdir()
    assert api._free(env.root / "_trash" / "x").name == "x-2"


def test_ui_settings_written_by_the_ui_are_not_new_code(tmp_path, monkeypatch):
    import time
    monkeypatch.setattr(api, "PROJECT_ROOT", tmp_path)
    monkeypatch.setattr(api, "STARTED_AT", time.time() - 100)
    monkeypatch.setattr(api, "CODE_GLOBS", ("config/studio.yaml",))
    monkeypatch.setattr(api, "_OWN", {})
    cfg = tmp_path / "config" / "studio.yaml"
    cfg.parent.mkdir()
    cfg.write_text("tts: {}\n", encoding="utf-8")
    api._cache.pop("code", None)
    assert api.code_changed()["file"] == "config/studio.yaml"      # edited by hand → restart needed
    api._own_write(cfg)                                             # written by the UI (runner.cfg has it already)
    assert api.code_changed() is None


def test_ui_version_follows_the_newest_ui_file(tmp_path, monkeypatch):
    """A tab keeps the screens it loaded: the topbar asks to reload when ui_version grows (S06: button not shown)."""
    import os
    monkeypatch.setattr(api, "PROJECT_ROOT", tmp_path)
    (tmp_path / "ui" / "js" / "views").mkdir(parents=True)
    f = tmp_path / "ui" / "js" / "views" / "SeriesView.js"
    f.write_text("//", encoding="utf-8")
    os.utime(f, (1_000_000, 1_000_000))
    api._cache.pop("ui", None)
    assert api.ui_version() == 1_000_000
    os.utime(f, (2_000_000, 2_000_000))
    api._cache.pop("ui", None)
    assert api.ui_version() == 2_000_000


def test_ui_loads_no_third_party_script(env):
    from libs.platform import PROJECT_ROOT
    html = (PROJECT_ROOT / "ui" / "index.html").read_text(encoding="utf-8")
    assert "<script src=\"http" not in html and "<script src=\"//" not in html
    for name in ("tailwindcss-play-3.4.16.js", "lucide-0.469.0.min.js"):
        assert (PROJECT_ROOT / "ui" / "vendor" / name).stat().st_size > 100_000


def test_series_music_is_shown_and_can_be_changed(env):
    """The series page said nothing when music came from the config, and music could not be changed after create."""
    c = authed(env)
    (env.root / "music").mkdir(exist_ok=True)
    (env.root / "music" / "chill.mp3").write_bytes(b"ID3 fake")
    sid = c.post("/api/series", json={"theme": "Giấc ngủ và bộ não", "episodes": 3, "start": False}).json()["series"]["id"]
    assert c.get(f"/api/series/{sid}").json()["music_label"].startswith("Theo config: ")      # never blank
    act = lambda body: c.post(f"/api/series/{sid}/action", json={"action": "set_music", **body})  # noqa: E731
    r = act({"music": "library"})
    assert r.status_code == 200 and r.json()["series"]["settings"]["music"] == "library"
    assert "tự chọn bài" in c.get(f"/api/series/{sid}").json()["music_label"]
    assert act({"music_track": "chill.mp3"}).json()["series"]["settings"]["music"] == "chill.mp3"
    assert act({"music_track": "khong-co.mp3"}).status_code in (400, 404)
    assert act({"music_track": "chill.mp3", "music": "ai"}).status_code == 400
    assert act({"music": ""}).json()["series"]["settings"]["music"] is None                   # back to the config
    assert c.post("/api/series", json={"theme": "Series thư viện", "music": "library", "start": False}).json()["series"]["settings"]["music"] == "library"


def test_episode_job_shows_the_series_state(env):
    """The job page of an episode only had "Huỷ job": card.series.state drives its "Tạm dừng / Chạy tiếp series"."""
    from services.creative import series
    from tests.creative.test_series import good_plan
    c = authed(env)
    sid = c.post("/api/series", json={"theme": "Giấc ngủ và bộ não", "episodes": 3, "start": False}).json()["series"]["id"]
    data = series.apply(sid, good_plan(), approve=True)
    series.set_state(sid, "running")
    data = series.load(sid)
    data["episodes"][0]["job"] = "0001"
    series.save(data)
    series.write_episode("0001", data, data["episodes"][0])
    assert api.series_link("0001")["state"] == "running"
    c.post(f"/api/series/{sid}/action", json={"action": "pause"})
    assert api.series_link("0001")["state"] == "paused"


def test_orphans_listed_in_status_and_stoppable(env, monkeypatch):
    """ACE-Step left running by a stopped gateway: shown (status pill + System card) and stopped from the UI."""
    from services.orchestrator import orphans
    c = authed(env)
    item = {"pid": 4242, "pgid": 4242, "kind": "orphan", "what": "ACE-Step (nhạc AI)", "job": "0002", "etime": "03:00",
            "gpu": True, "command": "python cli.py", "pids": [4242], "children": []}
    monkeypatch.setattr(orphans, "scan", lambda owner_pid=None, rows=None: [item])
    monkeypatch.setattr(orphans, "cached", lambda ttl_s=5.0: [item])       # conftest: no orphans unless a test says so
    assert c.get("/api/status").json()["orphans"][0]["job"] == "0002"
    assert c.get("/api/orphans").json()["items"][0]["pid"] == 4242
    env.store.update("0002", state="paused", reason="orphan_process")
    monkeypatch.setattr(orphans, "stop", lambda pid, grace_s=8.0, owner_pid=None: {**item, "stopped": True, "forced": []})
    r = c.post("/api/orphans/4242/stop").json()
    assert "Đã dừng ACE-Step" in r["reply"] and "Chạy tiếp" in r["reply"]
    assert env.store.get("0002")["reason"] == "orphan_stopped"             # stopped on purpose: no automatic restart
    assert c.get("/api/jobs/0002").json()["failure"]["label"].startswith("bạn đã dừng tiến trình cũ")   # words, not the code

    def refuse(pid, grace_s=8.0, owner_pid=None):
        raise ValueError("không có")
    monkeypatch.setattr(orphans, "stop", refuse)
    assert c.post("/api/orphans/1/stop").status_code == 404
    orphans.forget()


def test_failure_shows_the_real_error_and_what_to_do(tmp_path, monkeypatch):
    """Job 0017: the banner said only “qa_failed”. Now: the failed checks + why (voice vs script) + what to do."""
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    j = tmp_path / "0017"
    (j / "assets" / "voice").mkdir(parents=True)
    (j / "render_report.json").write_text(json.dumps({"passed": False, "duration_s": 78.8, "checks": [
        {"name": "Thời lượng 54–66s", "pass": False, "value": "78.80s"}, {"name": "Khung hình 30 fps", "pass": True, "value": "30"}]}), encoding="utf-8")
    (j / "assets" / "voice" / "timings.json").write_text(json.dumps({"voice": "Ngọc Trân", "sections": [{"duration_s": 40}, {"duration_s": 37.8}]}), encoding="utf-8")
    (j / "script.json").write_text(json.dumps({"duration_s": 61.2}), encoding="utf-8")
    (j / "brief.json").write_text(json.dumps({"duration_s": 60}), encoding="utf-8")
    store = Store(tmp_path / "studio.db")
    store.add("0017", "ui")
    assert api._failure("0017", store.get("0017"), store) is None                        # not failed
    store.update("0017", state="failed", stage="compose", reason="qa_failed")
    f = api._failure("0017", store.get("0017"), store)
    assert f["label"] == "QA chưa đạt" and f["lines"] == ["Thời lượng 54–66s: 78.80s"]
    assert f["hints"][0].startswith("Độ dài 79s: ✓ TikTok") and "đăng được ở cả 3 nền tảng" in f["hints"][0]
    assert "Giọng đọc thật 77.8s, kịch bản ước 61s (dài hơn 27%)" in f["hints"][1] and "Ngọc Trân" in f["hints"][1] and "đổi nhạc cũng không đổi độ dài" in f["hints"][1]
    assert [x["id"] for x in f["fixes"]] == ["accept", "voice_faster", "rewrite"] and f["fixes"][0]["recommended"]
    # the runner's own message (Runner._fail → store event) for other steps
    from services.orchestrator.runner import Runner
    r = Runner(store, line_api.LineClient(None), "https://x", "k", script=lambda a, l: 0)
    r._fail({"job_id": "0017", "user_id": "ui"}, "script", "qa_failed", "QA chưa đạt sau khi sửa: [BLOCK] Hook dài 7.0s (nên ≤ 5s); Điểm 70/100, cần ≥ 85")
    f = api._failure("0017", store.get("0017"), store)
    assert f["stage"] == "script" and f["lines"] == ["[BLOCK] Hook dài 7.0s (nên ≤ 5s)", "Điểm 70/100, cần ≥ 85"] and f["hints"] == []
    store.update("0017", state="paused", stage="scene_plan", reason="model_quota")
    store.log("0017", "failed", "scene_plan|model_quota|hết quota model gemini-3.5-flash — tự chạy tiếp lúc 08:00")
    f = api._failure("0017", store.get("0017"), store)
    assert "hết quota model gemini-3.5-flash" in f["lines"][0] and "Lưu & chạy tiếp" in f["hints"][0]


def test_publish_endpoints_are_guarded_and_show_no_secret(env, monkeypatch):
    """Đăng bài (docs/PUBLISH-PLAN.md §6): same guard as every /api route; accounts = names and states only."""
    from services.publish import tokens
    envf = env.root / ".env"
    envf.write_text("YOUTUBE_CLIENT_ID=cid\nYOUTUBE_CLIENT_SECRET=GOCSPX-zzz999\nYOUTUBE_REFRESH_TOKEN=1//rt-zzz999\n")
    monkeypatch.setattr(tokens, "env_file", lambda: envf)
    c = env.client
    for method, path in (("GET", "/api/publish/accounts"), ("POST", "/api/publish/connect/youtube"),
                         ("POST", "/api/publish/disconnect/youtube"), ("POST", "/api/jobs/0001/post/check"),
                         ("POST", "/api/jobs/0001/post/refresh"), ("GET", "/api/publish/youtube/playlists")):
        assert c.request(method, path, json={}).status_code == 401, path
        assert c.request(method, path, json={}, headers={"X-Studio-Token": TOKEN, "X-Forwarded-For": "1.2.3.4"}).status_code == 403
    c = authed(env)
    got = c.get("/api/publish/accounts").json()
    assert got["platforms"]["youtube"]["connected"] and got["platforms"]["facebook"]["missing"]
    assert "zzz999" not in json.dumps(got)
    from services.publish import youtube
    monkeypatch.setattr(youtube, "playlists", lambda c_: [{"id": "PLexisting01", "title": "Giấc ngủ", "count": 4, "privacy": "public"}])
    assert c.get("/api/publish/youtube/playlists").json() == {"items": [{"id": "PLexisting01", "title": "Giấc ngủ", "count": 4,
                                                                          "privacy": "public"}], "connected": True,
                                                         "account": None, "channel": None}
    r = c.post("/api/jobs/0001/post/check", json={"to": ["youtube"]}).json()          # job 0001 is not finished
    assert not r["ok"] and any("chưa có bản phát hành" in b for b in r["blocks"])


def test_publish_guide_shows_the_doc_and_states_only(env, monkeypatch):
    """Hướng dẫn tạo app đăng bài on the UI: docs/PUBLISH-SETUP.md + what the machine lacks, never a value of .env."""
    import io
    import zipfile
    from services.publish import tokens
    envf = env.root / ".env"
    envf.write_text("YOUTUBE_CLIENT_ID=cid-guide\nYOUTUBE_CLIENT_SECRET=GOCSPX-guide999\n")
    monkeypatch.setattr(tokens, "env_file", lambda: envf)
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda path=None: tokens.read_dotenv(envf))
    c = env.client
    assert c.get("/api/publish/guide").status_code == 401
    assert c.get("/api/publish/guide/site.zip").status_code == 401
    c = authed(env)
    g = c.get("/api/publish/guide").json()
    assert g["markdown"].startswith("# Hướng dẫn tạo app") and g["status"]["youtube"]["app"] and g["public_url"] is None
    assert g["redirects"]["facebook"].startswith("http://localhost:") and g["redirects"]["tiktok"] == "https://<địa chỉ public>/publish/oauth/tiktok/callback"
    text = json.dumps(g)
    for leak in ("GOCSPX-guide999", "cid-guide"):
        assert leak not in text
    from services.edge import public_url                                 # address typed on Trạng thái → the real Redirect URI
    public_url.save("https://ab12-8081.asse.devtunnels.ms")
    g = c.get("/api/publish/guide").json()
    assert g["public_url"] == "https://ab12-8081.asse.devtunnels.ms"
    assert g["redirects"]["tiktok"] == "https://ab12-8081.asse.devtunnels.ms/publish/oauth/tiktok/callback"
    z = zipfile.ZipFile(io.BytesIO(c.get("/api/publish/guide/site.zip").content))
    assert {"index.html", "privacy.html", "terms.html", "data-deletion.html"} <= set(z.namelist())
    assert all("/" not in n for n in z.namelist())                                         # at the root, ready to upload
    icon = c.get("/api/publish/guide/file/app-icon-1024.png")
    assert icon.status_code == 200 and icon.content[:4] == b"\x89PNG"
    assert c.get("/api/publish/guide/file/..%2F.env").status_code in (400, 404)
    assert c.get("/api/publish/guide/file/nope.txt").status_code == 404


def test_series_publish_needs_a_person_and_the_token(env):
    """Series tự đăng (PB8): guarded like every /api route; switching on needs the consent box (confirmed)."""
    from services.creative import series
    s = series.create("Giấc ngủ", series.check_settings({"episodes": 3}))
    sid = s["id"]
    c = env.client
    assert c.get(f"/api/series/{sid}/publish").status_code == 401
    assert c.put(f"/api/series/{sid}/publish", json={"auto": True, "confirmed": True}).status_code == 401
    c = authed(env)
    v = c.get(f"/api/series/{sid}/publish").json()
    assert v["on"] is False and v["settings"]["interval_h"] == 3 and "accounts" in v
    r = c.put(f"/api/series/{sid}/publish", json={"auto": True, "platforms": ["youtube"]})
    assert r.status_code == 400 and "checklist" in r.json()["detail"]
    on = c.put(f"/api/series/{sid}/publish", json={"auto": True, "platforms": ["youtube"], "interval_h": 2, "confirmed": True}).json()
    assert on["on"] and on["settings"]["platforms"] == ["youtube"] and on["settings"]["interval_h"] == 2
    assert series.load(sid)["settings"]["publish"]["enabled_by"] == "human"
    assert c.put(f"/api/series/{sid}/publish", json={"auto": True, "platforms": [], "confirmed": True}).status_code == 400
    assert c.post(f"/api/series/{sid}/publish/pause", json={}).json()["paused"]
    assert c.post(f"/api/series/{sid}/publish/resume", json={}).json()["paused"] is None
    assert c.post(f"/api/series/{sid}/publish/explode", json={}).status_code == 404
    assert c.put(f"/api/series/{sid}/publish", json={"auto": False}).json()["on"] is False
    assert c.get("/api/series/S99/publish").status_code == 404


def test_agent_chat_prompts_for_episodes(env, monkeypatch):
    """Engine Agent chat, plan approved: the series page gives one prompt for every episode, says which job holds the
    runner (“chờ chạy”), and a job handed to the agent shows its own prompt (services/orchestrator/agent_work.py)."""
    import io
    from contextlib import redirect_stdout
    from services.orchestrator import agent_work
    from services.creative import series
    from tests.creative.test_series import good_plan
    c = authed(env)
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "chat")
    sid = c.post("/api/series", json={"theme": "Ngủ đủ giấc cho Gen Z", "episodes": 3}).json()["series"]["id"]
    series.apply(sid, good_plan(), approve=True)
    env.store.add("0042", "u")
    env.store.update("0042", state="running", stage="script")
    d = c.get(f"/api/series/{sid}").json()
    assert f"uv run python -m services.orchestrator.agent_work {sid}" in d["agent_chat"]["prompt"] and d["agent_chat"]["waiting"] == []
    assert d["runner_busy"] is None and d["plan_chat"]       # Agent chat: episodes come from the agent lane, never behind
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "local")       # a model series: “chờ chạy” says which job holds the runner
    running = {j["job_id"]: j.get("stage") for j in env.store.in_state("running")}
    busy = c.get(f"/api/series/{sid}").json()["runner_busy"]
    assert busy["job"] in running and busy["stage"] == running[busy["job"]]
    monkeypatch.setenv("STUDIO_CREATIVE_MODE", "chat")
    data = series.load(sid)
    data["episodes"][0].update(job="0043", status="running")
    series.save(data)
    env.store.add("0043", "u")
    env.store.update("0043", state="waiting_agent", stage="intake")
    d = c.get(f"/api/series/{sid}").json()
    assert d["agent_chat"]["waiting"] == [{"job": "0043", "stage": "intake"}] and d["runner_busy"] is None
    out = io.StringIO()
    with redirect_stdout(out):
        assert agent_work.main([sid]) == 0
    assert "Job 0043 chờ agent làm bước intake" in out.getvalue() and "./scripts/job.sh next 0043" in out.getvalue()
    env.store.update("0043", state="waiting_user", stage="proposal")
    out = io.StringIO()
    with redirect_stdout(out):
        assert agent_work.main([sid]) == 3
    assert "chờ bạn duyệt" in out.getvalue()
    assert agent_work.main(["S99"]) == 1 and agent_work.main(["abc"]) == 1
    env.store.update("0043", state="waiting_agent", stage="script")
    j = agent_work.job_prompt("0043", "script")
    assert "./scripts/job.sh next 0043" in j and "KHÔNG chạy assets.sh" in j


def test_channels_create_edit_preview_and_use(env):
    c = authed(env)
    assert c.get("/api/channels").json()["channels"] == []
    r = c.post("/api/channels", json={"id": "main", "name": "Ngủ Ngon"})
    assert r.status_code == 200 and r.json()["name"] == "Ngủ Ngon" and r.json()["hashtags"] == [] and r.json()["draft"] is True
    assert c.post("/api/jobs", json={"topic": "Ngủ trưa bao lâu là đủ?", "channel": "main"}).status_code == 400   # still a draft
    assert c.post("/api/channels", json={"id": "main", "name": "x"}).status_code == 409
    assert c.post("/api/channels", json={"id": "../x", "name": "x"}).status_code == 422
    prof = r.json()
    prof.pop("id")
    prof["voice"]["words_never"] = ["cực kỳ", "  ", "chấn động"]
    prof["hashtags"] = ["NgungOn", "#ngungon2"]
    saved = c.put("/api/channels/main", json={"profile": prof}).json()
    assert "draft" not in saved                                                     # saved from the form = applied
    assert saved["voice"]["words_never"] == ["cực kỳ", "chấn động"] and saved["hashtags"] == ["#ngungon", "#ngungon2"]
    bad = c.put("/api/channels/main", json={"profile": {**prof, "hashtags": ["#có dấu"]}})
    assert bad.status_code == 400 and "hashtags" in bad.json()["detail"]
    assert c.put("/api/channels/nope", json={"profile": prof}).status_code == 404
    pv = c.get("/api/channels/main/preview").json()
    assert "KHÔNG BAO GIỜ dùng: cực kỳ, chấn động" in pv["script"] and "#ngungon" in pv["package"]
    lst = c.get("/api/channels").json()
    assert lst["default"] == "main" and [x["id"] for x in lst["channels"]] == ["main"]

    assert c.post("/api/jobs", json={"topic": "Ngủ trưa bao lâu là đủ?", "channel": "nope"}).status_code == 400
    j = c.post("/api/jobs", json={"topic": "Ngủ trưa bao lâu là đủ?", "channel": "main"}).json()
    assert json.loads((env.root / j["job"] / "brief.json").read_text())["channel"] == "main"
    s = c.post("/api/series", json={"theme": "Ngủ đủ giấc cho Gen Z", "episodes": 3, "channel": "main", "start": False}).json()
    assert s["series"]["settings"]["channel"] == "main"


def test_new_job_audience_typed_else_channel_else_config(env):
    """Owner 2026-12-01: the audience is decided when the job is made — typed → kept; none typed → the channel's
    profile (UI: the channel picked; LINE: the default channel); no usable channel → jobs.default_audience. The intake
    block of the channel no longer asks the model to rewrite it (job 0004 got "con 2–5 tuổi" for a newborn topic)."""
    import re
    from libs.contracts import channels
    from libs.contracts.commands import parse_text
    from services.catalog import channel
    c = authed(env)
    runner = Runner(env.store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: None, script=lambda a, l: 0)
    brief = lambda j: json.loads((env.root / j / "brief.json").read_text(encoding="utf-8"))   # noqa: E731
    j0 = c.post("/api/jobs", json={"topic": "Ngủ trưa bao lâu là đủ?"}).json()["job"]
    assert brief(j0)["audience"] == runner.cfg.get("jobs", {}).get("default_audience", "Gen Z Việt Nam 18–25")
    prof = c.post("/api/channels", json={"id": "main", "name": "Mẹ và bé"}).json()
    prof.pop("id")
    prof["audience"] = "Mẹ bỉm sữa lần đầu, con dưới 1 tuổi, hay lo con khóc đêm"
    c.put("/api/channels/main", json={"profile": prof})
    assert channels.audience_of("main") == prof["audience"] and channels.audience_of("nope") is None
    j1 = c.post("/api/jobs", json={"topic": "Tắm cho trẻ sơ sinh", "channel": "main"}).json()["job"]
    assert brief(j1)["audience"] == prof["audience"] and brief(j1)["topic"] == "Tắm cho trẻ sơ sinh"
    j2 = c.post("/api/jobs", json={"topic": "Tắm cho trẻ sơ sinh", "channel": "main", "audience": "Bố trẻ lần đầu"}).json()["job"]
    assert brief(j2)["audience"] == "Bố trẻ lần đầu"
    reply = runner.handle(parse_text("video Cho bé ăn dặm"), "Uowner")      # LINE: the default channel (main)
    jid = re.search(r"#(\d{4})", reply).group(1)
    assert brief(jid)["audience"] == prof["audience"] and prof["audience"] in reply
    assert "brief.audience giữ nguyên" in channel.prompt_block(jid, "intake") and "brief.audience và" not in channel.prompt_block(jid, "intake")


def test_channel_is_the_root_of_videos_and_series(env, monkeypatch):
    """docs/CHANNEL-PLAN.md P1: the only ready channel is the default, its defaults pre-fill the forms, the lists filter
    by channel, a job / series changes channel (after the Brief: only when confirmed, later steps redone)."""
    from services.catalog import channel
    from services.orchestrator import checkpoint
    cfg = env.root / "studio.yaml"
    cfg.write_text("tts:\n  voice: x\nchannel:\n  # kênh mặc định\n  default: main   # đổi ở trang Kênh\nalign:\n  enabled: true\n",
                   encoding="utf-8")
    from libs.contracts import channels as channel_store     # CONFIG lives there since ADR-0018
    monkeypatch.setattr(channel_store, "CONFIG", cfg)
    c = authed(env)
    prof = c.post("/api/channels", json={"id": "tre-em", "name": "Trẻ em"}).json()
    prof.pop("id")
    assert c.get("/api/channels").json()["default"] == "main"                      # a draft is nobody's default
    assert c.put("/api/channels/tre-em/default").status_code == 400                # a draft cannot be the default
    prof["defaults"] = {"audience": "Bố mẹ có con 3–6 tuổi", "duration_s": 45, "music": "ai", "auto_approve": True}
    saved = c.put("/api/channels/tre-em", json={"profile": prof}).json()
    assert saved["defaults"]["duration_s"] == 45
    lst = c.get("/api/channels").json()
    assert lst["default"] == "tre-em" and lst["configured_default"] == "main"      # the one ready channel
    assert c.put("/api/channels/tre-em/default").json() == {"default": "tre-em"}
    assert "default: tre-em   # đổi ở trang Kênh" in cfg.read_text(encoding="utf-8") and "# kênh mặc định" in cfg.read_text(encoding="utf-8")
    assert c.put("/api/channels/nope/default").status_code == 400

    j = c.post("/api/jobs", json={"topic": "Bé ngủ trưa bao lâu?", "channel": "tre-em"}).json()["job"]
    assert c.get("/api/jobs", params={"channel": "tre-em"}).json()["total"] == 1
    assert c.get("/api/jobs", params={"channel": "tre-em"}).json()["items"][0]["channel"] == "tre-em"
    assert c.get("/api/jobs", params={"channel": "../x"}).status_code == 400
    # before the Brief is done: just the brief; after it: only with redo, the later steps become "chưa làm"
    assert c.put(f"/api/jobs/{j}/channel", json={"channel": None}).json()["redo"] is False
    assert "channel" not in json.loads((env.root / j / "brief.json").read_text())
    assert c.put(f"/api/jobs/{j}/channel", json={"channel": "nope"}).status_code == 400
    env.store.update(j, state="paused")
    checkpoint.write(j, "intake", "completed", artifacts={"brief": "brief.json"})
    r = c.put(f"/api/jobs/{j}/channel", json={"channel": "tre-em"})
    assert r.status_code == 409 and "Xác nhận" in r.json()["detail"]
    r = c.put(f"/api/jobs/{j}/channel", json={"channel": "tre-em", "redo": True}).json()
    assert r["redo"] is True and json.loads((env.root / j / "brief.json").read_text())["channel"] == "tre-em"
    assert checkpoint.read(j, "intake")["status"] == "completed" and env.store.get(j)["reason"] == "draft_edit"   # waits for "Chạy tiếp"
    assert c.put("/api/jobs/0002/channel", json={"channel": "tre-em"}).status_code == 409   # the runner is on it

    s = c.post("/api/series", json={"theme": "Thói quen tốt cho bé", "episodes": 3, "start": False}).json()["series"]
    assert c.get("/api/series", params={"channel": "tre-em"}).json()["items"] == []
    r = c.post(f"/api/series/{s['id']}/action", json={"action": "set_channel", "channel": "tre-em"}).json()
    assert r["series"]["settings"]["channel"] == "tre-em" and "chưa có kênh riêng" in r["reply"]
    assert [x["id"] for x in c.get("/api/series", params={"channel": "tre-em"}).json()["items"]] == [s["id"]]
    assert c.get(f"/api/series/{s['id']}").json()["channel"] == {"id": "tre-em", "name": "Trẻ em", "own": True}


def test_channel_learnings_endpoint(env):
    from services.catalog import learnings
    c = authed(env)
    prof = c.post("/api/channels", json={"id": "tre-em", "name": "Trẻ em"}).json()
    prof.pop("id")
    c.put("/api/channels/tre-em", json={"profile": prof})
    assert c.get("/api/channels/tre-em/learnings").json()["entries"] == []
    learnings.add("0001", "Bé ngủ", ["Hook giữ 80%"], cid="tre-em")
    d = c.get("/api/channels/tre-em/learnings").json()
    assert d["file"] == "library/channels/tre-em/learnings.md" and "Hook giữ 80%" in d["entries"][0]
    assert c.get("/api/channels/nope/learnings").status_code == 404
    assert c.get("/api/channels/..%2Fx/learnings").status_code in (400, 404)


def test_remote_login_through_a_dev_tunnel(env, monkeypatch):
    """UI from another device (VS Code dev tunnel on 8080): refused until STUDIO_REMOTE_PASSWORD is set and the browser
    logged in; wrong passwords are limited; the public port never shows it (services/bff/remote.py)."""
    from services.bff import remote
    remote._reset_for_tests()
    app = env.client.app
    app.include_router(api.ui_router())
    tunnel = {"X-Forwarded-For": "171.225.184.151", "X-Forwarded-Proto": "https", "X-Forwarded-Host": "abc-8080.asse.devtunnels.ms"}
    c = TestClient(app, base_url="http://127.0.0.1:8080", headers=tunnel)
    monkeypatch.setattr(remote, "get_secret", lambda k: None)
    r = c.get("/ui/", follow_redirects=False)
    assert r.status_code == 303 and r.headers["location"] == "/remote/login"
    assert "đang <b>tắt</b>" in c.get("/remote/login").text and c.post("/remote/login", data={"password": "x" * 20}).status_code == 403
    assert c.get("/api/jobs").status_code == 403 and c.get("/api/session").status_code == 403
    monkeypatch.setattr(remote, "get_secret", lambda k: "short" if k == "STUDIO_REMOTE_PASSWORD" else None)
    assert not remote.enabled()                                                       # < 12 characters: still off
    short = c.get("/remote/login").text
    assert "quá ngắn" in short and "ít nhất 12 ký tự" in short and "5 ký tự" not in short    # says why, not the length
    pw = "đúng-mật-khẩu-dài"
    monkeypatch.setattr(remote, "get_secret", lambda k: pw if k == "STUDIO_REMOTE_PASSWORD" else None)
    page = c.get("/remote/login")
    assert "<form method='post'" in page.text and "<script" not in page.text and "default-src 'none'" in page.headers["content-security-policy"]
    assert c.post("/remote/login", data={"password": "sai"}, follow_redirects=False).status_code == 401
    assert c.post("/remote/login", data={"password": "x"}, headers={"Sec-Fetch-Site": "cross-site"}).status_code == 403
    ok = c.post("/remote/login", data={"password": pw}, follow_redirects=False)
    assert ok.status_code == 303 and ok.headers["location"] == "/ui/" and "studio_remote=" in ok.headers["set-cookie"]
    assert "HttpOnly" in ok.headers["set-cookie"] and "SameSite=strict" in ok.headers["set-cookie"]
    assert c.get("/ui/").status_code == 200
    assert c.get("/api/session").json() == {"ok": True} and c.get("/api/jobs").status_code == 200
    origin = {"Origin": "https://abc-8080.asse.devtunnels.ms", "Sec-Fetch-Site": "same-origin"}
    assert c.post("/api/jobs", json={"topic": "a"}, headers=origin).status_code != 403          # the UI's own (forwarded) origin
    assert c.post("/api/jobs", json={"topic": "a"}, headers={"Origin": "https://evil.example", "Sec-Fetch-Site": "same-origin"}).status_code == 403
    vercel = {"Origin": "https://studio-ui.vercel.app", "Sec-Fetch-Site": "same-origin"}
    assert c.post("/api/jobs", json={"topic": "a"}, headers=vercel).status_code == 403          # the Vercel copy: not yet allowed
    monkeypatch.setenv("STUDIO_UI_ORIGINS", "https://studio-ui.vercel.app/, http://plain.example, javascript:x")
    assert api.ui_origins() == {"https://studio-ui.vercel.app"}                               # https origins only
    assert c.post("/api/jobs", json={"topic": "a"}, headers=vercel).status_code != 403
    monkeypatch.setattr(remote, "get_secret", lambda k: pw + "-mới" if k == "STUDIO_REMOTE_PASSWORD" else None)
    assert c.get("/ui/", follow_redirects=False).status_code == 303                   # password changed: logged out
    remote._reset_for_tests()
    for _ in range(remote.IP_FAILS):
        c.post("/remote/login", data={"password": "sai"})
    assert c.post("/remote/login", data={"password": pw + "-mới"}).status_code == 429  # too many wrong tries: wait
    remote._reset_for_tests()
    assert remote.valid(remote.make_cookie(now=0), now=10) and not remote.valid(remote.make_cookie(now=0), now=remote.SESSION_S + 1)
    assert not remote.valid("1.2.3.bad") and not remote.valid(None)


def test_remote_test_mode_needs_no_login(env, monkeypatch):
    """STUDIO_REMOTE_TEST=true: the UI-port tunnel opens without login (testing) — status says so (red topbar pill);
    without it the same request goes to the login page. The public port never serves the UI either way."""
    from services.bff import remote
    app = env.client.app
    app.include_router(api.ui_router())
    c = TestClient(app, base_url="http://127.0.0.1:8080", headers={"X-Forwarded-For": "171.225.184.151", "X-Forwarded-Proto": "https"})
    monkeypatch.setattr(remote, "get_secret", lambda k: None)
    assert c.get("/ui/", follow_redirects=False).status_code == 303 and not remote.test_mode()
    for v in ("true", "1", "TRUE", "yes"):
        monkeypatch.setattr(remote, "get_secret", lambda k, v=v: v if k == "STUDIO_REMOTE_TEST" else None)
        assert remote.test_mode(), v
    assert c.get("/ui/").status_code == 200 and c.get("/remote/login", follow_redirects=False).headers["location"] == "/ui/"
    assert c.get("/api/session").json() == {"ok": True} and c.get("/api/status").json()["remote_test"] is True
    monkeypatch.setattr(remote, "get_secret", lambda k: "false" if k == "STUDIO_REMOTE_TEST" else None)
    assert not remote.test_mode() and c.get("/ui/", follow_redirects=False).status_code == 303


def test_ui_by_ip_on_the_lan_needs_the_remote_login(env, monkeypatch):
    """http://192.168.2.137:8080/ui from a phone on the LAN (STUDIO_LISTEN=0.0.0.0): not "this machine" → remote login,
    the login page says HTTP is not encrypted; after login the UI and its own-origin POSTs work."""
    from services.bff import remote
    remote._reset_for_tests()
    app = env.client.app
    app.include_router(api.ui_router())
    c = TestClient(app, base_url="http://192.168.2.137:8080")
    pw = "mật-khẩu-đủ-dài"
    monkeypatch.setattr(remote, "get_secret", lambda k: pw if k == "STUDIO_REMOTE_PASSWORD" else None)
    assert c.get("/ui/", follow_redirects=False).headers["location"] == "/remote/login"
    assert "không mã hoá" in c.get("/remote/login").text
    monkeypatch.setattr(remote, "get_secret", lambda k: {"STUDIO_REMOTE_PASSWORD": pw, "STUDIO_REMOTE_TEST": "true"}.get(k))
    assert c.get("/ui/", follow_redirects=False).status_code == 303          # test mode never opens the UI to the LAN
    monkeypatch.setattr(remote, "get_secret", lambda k: pw if k == "STUDIO_REMOTE_PASSWORD" else None)
    ok = c.post("/remote/login", data={"password": pw}, follow_redirects=False)
    assert ok.status_code == 303 and "Secure" not in ok.headers["set-cookie"]              # plain http: no Secure flag
    assert c.get("/ui/").status_code == 200 and c.get("/api/session").json() == {"ok": True}
    lan = {"Origin": "http://192.168.2.137:8080", "Sec-Fetch-Site": "same-origin"}
    assert c.post("/api/jobs", json={"topic": "a"}, headers=lan).status_code != 403


def test_beat_tab_upload_link_files_library_delete(env, tmp_path):
    """Tách beat (docs/BEAT-PLAN.md): add by file / YouTube link, serve only the known files, copy to the library,
    delete → _trash; a song a task works on can be neither copied nor deleted."""
    import subprocess
    c = authed(env)
    wav = tmp_path / "s.wav"
    subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=3", "-ac", "2", str(wav)], check=True)
    st = c.get("/api/beat").json()
    assert st["items"] == [] and st["status"]["max_minutes"] == 15 and "installed" in st["status"]
    it = c.put("/api/beat/upload", params={"name": "../../Ngã 3.wav"}, content=wav.read_bytes()).json()
    assert it["title"] == "Ngã 3" and it["has_source"] and not it["has_beat"] and not it["busy"]
    assert c.put("/api/beat/upload", params={"name": "x.mp3"}, content=b"not audio").status_code == 400
    assert c.put("/api/beat/upload", params={"name": "x.exe"}, content=b"zz").status_code == 400
    yt = c.post("/api/beat/youtube", json={"link": "https://youtu.be/dQw4w9WgXcQ?si=1"}).json()
    assert yt["source"]["url"] == "https://www.youtube.com/watch?v=dQw4w9WgXcQ" and not yt["has_source"]
    assert c.post("/api/beat/youtube", json={"link": "https://evil.com/watch?v=dQw4w9WgXcQ"}).status_code == 400
    assert [x["id"] for x in c.get("/api/beat").json()["items"]] == [yt["id"], it["id"]]          # newest first
    bid = it["id"]
    src = c.get(f"/api/beat/{bid}/file/source")
    assert src.status_code == 200 and src.headers["x-content-type-options"] == "nosniff"
    for bad in (f"/api/beat/{bid}/file/beat.json", f"/api/beat/{bid}/file/beat", "/api/beat/..%2F..%2Fstudio.db/file/source",
                f"/api/beat/{yt['id']}/file/source"):
        assert c.get(bad).status_code == 404, bad
    assert c.post(f"/api/beat/{bid}/library", json={"note": ""}).status_code == 400              # no beat yet
    beat_dir = env.root / "_beat" / bid
    (beat_dir / "beat.mp3").write_bytes(wav.read_bytes())
    dl = c.get(f"/api/beat/{bid}/file/beat?dl=1")
    assert dl.status_code == 200 and 'filename="nga-3-beat.mp3"' in dl.headers["content-disposition"]
    assert c.post(f"/api/beat/{bid}/library", json={"note": "riêng"}).json()["name"] == "nga-3-beat.mp3"
    assert (env.root / "music" / "nga-3-beat.mp3").is_file()
    assert c.delete(f"/api/beat/{bid}").json()["trashed"].startswith("_trash/beat-")
    assert c.get(f"/api/beat/{bid}/file/source").status_code == 404
    # a task on the song: copy / delete refused
    busy = type("TM", (), {"active": lambda self: [{"resource": f"beat:{yt['id']}", "job_id": None, "kind": "beat_fetch", "params": {}}]})()
    app = FastAPI()
    runner = Runner(env.store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: None, script=lambda a, l: 0)
    app.include_router(api.router(env.store, runner, token=TOKEN, tasks=busy))
    c2 = TestClient(app, base_url="http://127.0.0.1:8080")
    c2.get("/api/session")
    assert [x["busy"] for x in c2.get("/api/beat").json()["items"]] == [True]
    assert c2.delete(f"/api/beat/{yt['id']}").status_code == 409
    assert TestClient(app, base_url="http://127.0.0.1:8080").get("/api/beat").status_code == 401   # no token


def test_karaoke_video_files_and_takes(env, tmp_path):
    """Karaoke (docs/KARAOKE-PLAN.md): video / karaoke files with seeking, recordings in, list, play, delete."""
    import subprocess
    c = authed(env)

    def sine(p, d=4):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f=440:d={d}", "-ac", "2", str(p)], check=True)
        return p
    it = c.put("/api/beat/upload", params={"name": "Bài.wav"}, content=sine(tmp_path / "s.wav").read_bytes()).json()
    bid, d = it["id"], env.root / "_beat" / it["id"]
    assert c.put(f"/api/beat/{bid}/takes", params={"name": "take.webm"}, content=b"x").status_code == 400   # no beat yet
    sine(d / "removed.mp3")
    (d / "karaoke.mp4").write_bytes(b"\0" * 5000)
    k = c.get(f"/api/beat/{bid}/file/karaoke", headers={"Range": "bytes=0-99"})
    assert k.status_code == 206 and len(k.content) == 100                      # the video player can seek
    assert c.get(f"/api/beat/{bid}/file/video").status_code == 404
    rec = sine(tmp_path / "rec.ogg").read_bytes()
    t = c.put(f"/api/beat/{bid}/takes", params={"name": "../take.ogg", "start": "12.5"}, content=rec).json()
    assert t["n"] == 1 and t["start_s"] == 12.5 and t["file"] == "1.ogg"
    assert c.put(f"/api/beat/{bid}/takes", params={"name": "x.exe"}, content=rec).status_code == 400
    lst = c.get(f"/api/beat/{bid}/takes").json()
    assert lst["item"]["takes"] == 1 and lst["takes"][0]["n"] == 1 and not lst["takes"][0]["scoring"]
    assert c.get(f"/api/beat/{bid}/takes/1/take").status_code == 200
    assert c.get(f"/api/beat/{bid}/takes/1/mix").status_code == 404           # not scored yet
    assert c.get(f"/api/beat/{bid}/takes/1/beat.json").status_code == 404
    assert c.get(f"/api/beat/{bid}/takes/7/take").status_code == 404
    # a take being scored: neither it nor its song can be deleted
    busy = type("TM", (), {"active": lambda self: [{"resource": f"beat:{bid}#take1", "job_id": None, "kind": "beat_score", "params": {}}]})()
    app = FastAPI()
    runner = Runner(env.store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: None, script=lambda a, l: 0)
    app.include_router(api.router(env.store, runner, token=TOKEN, tasks=busy))
    c2 = TestClient(app, base_url="http://127.0.0.1:8080")
    c2.get("/api/session")
    assert c2.get(f"/api/beat/{bid}/takes").json()["takes"][0]["scoring"]
    assert not c2.get("/api/beat").json()["items"][0]["busy"]                  # scoring does not lock the song
    assert c2.delete(f"/api/beat/{bid}/takes/1").status_code == 409 and c2.delete(f"/api/beat/{bid}").status_code == 409
    assert c.put(f"/api/beat/{bid}/karaoke", json={"pitch": False}).json()["karaoke"] == {"pitch": False}
    assert c.put("/api/beat/nope/karaoke", json={"pitch": True}).status_code == 404
    assert c.delete(f"/api/beat/{bid}/takes/1").json()["trashed"].startswith("_trash/beat-")
    assert c.get(f"/api/beat/{bid}/takes").json()["takes"] == []


def test_karaoke_lyrics_endpoints(env, tmp_path):
    c = authed(env)
    it = c.post("/api/beat/youtube", json={"link": "https://youtu.be/dQw4w9WgXcQ"}).json()
    bid = it["id"]
    assert c.get(f"/api/beat/{bid}/lyrics").json() == {"lyrics": None, "text": "", "text_from": "", "lrc": "", "making": False}
    assert c.get(f"/api/beat/{bid}/lyrics.lrc").status_code == 404
    assert c.put(f"/api/beat/{bid}/lyrics", json={"lrc": "no times"}).status_code == 400
    r = c.put(f"/api/beat/{bid}/lyrics", json={"lrc": "[00:01.00]Mưa lại rơi\n[00:03.00]Rơi vào nơi"}).json()
    assert r["lyrics"]["source"] == "manual" and len(r["lyrics"]["lines"]) == 2
    assert c.put(f"/api/beat/{bid}/lyrics", json={"offset_s": -0.5}).json()["lyrics"]["offset_s"] == -0.5
    assert c.put(f"/api/beat/{bid}/lyrics", json={"text": "Lời thường\nkhông giờ"}).json()["text"].startswith("Lời thường")
    got = c.get(f"/api/beat/{bid}/lyrics").json()
    assert got["lrc"].startswith("[00:01.00]Mưa lại rơi") and got["text"].startswith("Lời thường") and got["text_from"] == "pasted"
    lrc = c.get(f"/api/beat/{bid}/lyrics.lrc")
    assert lrc.status_code == 200 and 'filename="youtube-dqw4w9wgxcq.lrc"' in lrc.headers["content-disposition"]
    assert lrc.text.startswith("[ti:YouTube dQw4w9WgXcQ]") and c.get("/api/beat/nope/lyrics").status_code == 404


def test_karaoke_singer_and_history(env, tmp_path):
    import subprocess
    c = authed(env)

    def sine(p):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=440:d=3", "-ac", "2", str(p)], check=True)
        return p
    it = c.put("/api/beat/upload", params={"name": "Bài.wav"}, content=sine(tmp_path / "s.wav").read_bytes()).json()
    sine(env.root / "_beat" / it["id"] / "removed.mp3")
    rec = sine(tmp_path / "r.ogg").read_bytes()
    t = c.put(f"/api/beat/{it['id']}/takes", params={"name": "t.ogg", "singer": "Mạnh"}, content=rec).json()
    assert t["singer"] == "Mạnh"
    assert c.put(f"/api/beat/{it['id']}/takes/{t['n']}/singer", json={"singer": "Lan"}).json()["singer"] == "Lan"
    assert c.put(f"/api/beat/{it['id']}/takes/99/singer", json={"singer": "x"}).status_code == 404
    h = c.get("/api/beat-history").json()
    assert h["rows"][0]["singer"] == "Lan" and h["rows"][0]["title"] == "Bài" and h["singers"][0]["takes"] == 1
    today = h["rows"][0]["created_at"][:10]
    assert len(c.get("/api/beat-history", params={"day_from": today, "day_to": today}).json()["rows"]) == 1
    assert c.get("/api/beat-history", params={"day_from": "2000-01-01", "day_to": "2000-01-02"}).json()["rows"] == []
    assert c.get("/api/beat-history", params={"singer": "Mạnh"}).json()["rows"] == []
    assert c.get("/api/beat-history", params={"day_from": "hôm qua"}).status_code == 400


def test_beat_versions_files_and_choose(env, tmp_path):
    import subprocess
    from services.beat import beat as B
    c = authed(env)

    def sine(p, f=440):
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=f={f}:d=3", "-ac", "2", str(p)], check=True)
        return p
    it = c.put("/api/beat/upload", params={"name": "Bài.wav"}, content=sine(tmp_path / "s.wav").read_bytes()).json()
    bid, d = it["id"], env.root / "_beat" / it["id"]
    assert [s["key"] for s in c.get("/api/beat").json()["status"]["separators"]] == ["demucs", "demucs_ft", "mdx", "roformer"]
    for key, f in (("demucs", 220), ("roformer", 330)):
        vd = d / "versions" / key
        vd.mkdir(parents=True)
        sine(vd / "beat.flac", f)
        sine(vd / "beat.mp3", f)
        sine(vd / "removed.mp3", 880)
    data = B.read(bid)
    data["versions"] = {k: {"model": B.SEPARATORS[k]["model"], "key": k, "label": B.SEPARATORS[k]["label"], "at": "2026-12-02T10:00:00",
                            "seconds": 1, "crowd": False, "denoise": False} for k in ("demucs", "roformer")}
    B._write(d, data)
    assert c.get(f"/api/beat/{bid}/file/beat", params={"version": "roformer"}).status_code == 200
    for bad in ({"version": "mdx"}, {"version": "../x"}):
        assert c.get(f"/api/beat/{bid}/file/beat", params=bad).status_code == 404
    assert c.get(f"/api/beat/{bid}/file/source", params={"version": "roformer"}).status_code == 404
    r = c.post(f"/api/beat/{bid}/version", json={"model": "roformer"}).json()
    assert r["active_version"] == "roformer" and r["has_beat"] and (d / "beat.wav").is_file()
    assert c.post(f"/api/beat/{bid}/version", json={"model": "mdx"}).status_code == 400


def test_anim_tab_overview_sheets_puppets_and_new_cartoon_job(env, tmp_path, monkeypatch, puppet_lib):
    """Làm hoạt hình 2D (A6): characters + design sheets (by name only), backgrounds, a cartoon job from the form."""
    from services.media import puppet as P
    monkeypatch.setattr(P, "screenshot", lambda html, png, w, h: Path(png).write_bytes(b"png"))
    sheets = tmp_path / "PROMPT"
    sheets.mkdir()
    (sheets / "goc5.jpg").write_bytes(b"jpg")
    (sheets / "goc99.jpg").write_bytes(b"jpg")
    (sheets / "notes.txt").write_text("x")
    monkeypatch.setenv("STUDIO_PROMPT_DIR", str(sheets))
    c = authed(env)
    ov = c.get("/api/anim").json()
    names = {p["id"]: p for p in ov["puppets"]}
    assert names["frost"]["status"] == "draft" and names["niblet"]["status"] == "approved" and names["niblet"]["voice"]
    assert [s["name"] for s in ov["sheets"]] == ["goc5.jpg", "goc99.jpg"] and ov["sheets"][0]["puppet"] == "biscuit"
    assert set(ov["backgrounds"]) >= {"room", "burrow", "library", "park", "snowfield"} and ov["jobs"] == []
    assert c.get("/api/anim/sheet/goc5.jpg").status_code == 200
    for bad in ("/api/anim/sheet/..%2Fsecret.jpg", "/api/anim/sheet/notes.txt", "/api/anim/sheet/none.jpg",
                "/api/anim/puppet/niblet/image/art", "/api/anim/puppet/..%2Fx/image/preview", "/api/anim/background/moon"):
        assert c.get(bad).status_code == 404, bad
    assert c.get("/api/anim/puppet/niblet/image/preview").headers["content-type"] == "image/png"
    assert c.get("/api/anim/background/park").headers["content-type"].startswith("image/svg+xml")
    pr = c.get("/api/anim/sheet/goc99.jpg/prompt", params={"note": "mắt  to hơn"}).json()["prompt"]
    assert str(sheets / "goc99.jpg") in pr and "mắt to hơn" in pr and "<<<FILE puppet.json>>>" in pr
    assert c.post("/api/anim/sheet/goc99.jpg/answer", json={"text": "không có khối FILE nào ở đây cả"}).status_code == 400
    assert c.put("/api/anim/puppet/frost", json={"voice": "x; rm -rf /"}).status_code == 400
    assert c.put("/api/anim/puppet/frost", json={"approve": True}).status_code == 400          # no voice yet
    assert c.put("/api/anim/puppet/frost", json={"voice": "Hải Đăng"}).json()["voice"] == "Hải Đăng"
    assert c.put("/api/anim/puppet/frost", json={"approve": True}).json()["status"] == "approved"
    assert c.post("/api/jobs", json={"topic": "Vì sao chó vẫy đuôi", "pipeline": "animation", "cast": ["niblet"]}).status_code == 400
    r = c.post("/api/jobs", json={"topic": "Vì sao chó vẫy đuôi", "pipeline": "animation", "cast": ["biscuit", "frost"], "aspect": "16:9"})
    jid = r.json()["job"]
    brief = json.loads((tmp_path / jid / "brief.json").read_text(encoding="utf-8"))
    assert (brief["pipeline"], brief["cast"], brief["aspect"]) == ("animation", ["biscuit", "frost"], "16:9")
    assert [j["id"] for j in c.get("/api/anim").json()["jobs"]] == [jid]
    assert c.get("/api/anim/jobs/0001").status_code == 400                                   # a narrated short
    assert "mode" not in brief                                                # no kind sent: as before (Giải mã)
    # ADR-0053 K4 (2026-12-09): the kind of a cartoon for children, picked on the app
    from libs.contracts import series
    cast = ["biscuit", "frost"]
    r = c.post("/api/jobs", json={"topic": "Bé học chữ A", "pipeline": "animation", "cast": cast, "mode": "lesson", "lesson_kind": "letters"})
    assert r.status_code == 200, r.text
    b = json.loads((tmp_path / r.json()["job"] / "brief.json").read_text(encoding="utf-8"))
    assert (b["mode"], b["lesson_kind"], b["audience"]) == ("lesson", "letters", "trẻ 3–8 tuổi và bố mẹ")
    assert any("Dạy học" in n and "chữ cái" in n for n in r.json()["notes"])
    r = c.post("/api/jobs", json={"topic": "Thỏ con chia bánh", "pipeline": "animation", "cast": cast, "mode": "story"})
    assert r.status_code == 200, r.text
    sj = r.json()["job"]
    assert json.loads((tmp_path / sj / "brief.json").read_text(encoding="utf-8"))["mode"] == "story"
    assert not series.is_story_job(sj)                                        # not the 📖 short story of shorts-viral
    r = c.post("/api/jobs", json={"topic": "Mèo hỏi vì sao trời mưa", "pipeline": "animation", "cast": cast, "mode": "facts"})
    assert json.loads((tmp_path / r.json()["job"] / "brief.json").read_text(encoding="utf-8"))["mode"] == "facts"
    for bad in ({"mode": "lesson"}, {"mode": "values", "lesson_kind": "letters"}, {"mode": "lesson", "lesson_kind": "poems"}):
        r = c.post("/api/jobs", json={"topic": "Qua đường an toàn", "pipeline": "animation", "cast": cast, **bad})
        assert r.status_code in (400, 422), bad


def test_anim_prompt_dir_chosen_in_the_app(env, tmp_path, monkeypatch):
    """ADR-0035: pick the PROMPT folder in the app — folder names only, saved per machine, .env wins, ops.machine only."""
    from libs.platform import capabilities, local_config
    sheets = tmp_path / "ve" / "PROMPT"
    (sheets / "cu").mkdir(parents=True)
    (sheets / ".an").mkdir()
    (sheets / "goc5.jpg").write_bytes(b"jpg")
    (sheets / "notes.txt").write_text("bí mật")
    c = authed(env)
    assert c.get("/api/anim/prompt-dir").json() == {"path": None, "source": "none", "editable": True}
    roots = c.get("/api/fs/dirs").json()
    assert roots["path"] is None and roots["dirs"][0]["path"]
    listing = c.get("/api/fs/dirs", params={"path": str(sheets)}).json()
    assert listing["dirs"] == [{"name": "cu", "path": str(sheets.resolve() / "cu")}] and listing["images"] == 1
    assert "notes.txt" not in json.dumps(listing) and "goc5" not in json.dumps(listing)
    assert listing["parent"] == str(sheets.resolve().parent)
    for bad in ("ve/PROMPT", str(sheets / "goc5.jpg"), str(tmp_path / "none")):
        assert c.get("/api/fs/dirs", params={"path": bad}).status_code == 400, bad
        assert c.put("/api/anim/prompt-dir", json={"path": bad}).status_code == 400, bad
    r = c.put("/api/anim/prompt-dir", json={"path": str(sheets / "cu" / "..")}).json()
    assert r == {"path": str(sheets.resolve()), "source": "local", "editable": True}
    assert local_config.get("anim", "prompt_dir") == str(sheets.resolve())
    assert [s["name"] for s in c.get("/api/anim").json()["sheets"]] == ["goc5.jpg"]          # read again, no restart
    monkeypatch.setenv("STUDIO_PROMPT_DIR", str(sheets / "cu"))
    assert c.get("/api/anim/prompt-dir").json() == {"path": str(sheets / "cu"), "source": "env", "editable": False}
    assert c.put("/api/anim/prompt-dir", json={"path": str(sheets)}).status_code == 409
    monkeypatch.delenv("STUDIO_PROMPT_DIR")
    assert c.delete("/api/anim/prompt-dir").json()["source"] == "none" and local_config.get("anim", "prompt_dir") is None
    real = capabilities.enabled
    monkeypatch.setattr(capabilities, "enabled", lambda cap, *a, **kw: False if cap == "ops.machine" else real(cap, *a, **kw))
    assert c.get("/api/anim/prompt-dir").json()["editable"] is False
    for call in (lambda: c.get("/api/fs/dirs"), lambda: c.put("/api/anim/prompt-dir", json={"path": str(sheets)}),
                 lambda: c.delete("/api/anim/prompt-dir")):
        res = call()
        assert res.status_code == 409 and "[feature_disabled]" in res.json()["detail"]
    assert TestClient(c.app, base_url="http://127.0.0.1:8080").get("/api/fs/dirs").status_code == 401   # guard


def test_publish_auto_chosen_when_the_job_is_made(env, tmp_path):
    """ADR-0036: Tự đăng ticked in the form → publish_auto.json by a person in the app; Duyệt & đăng only once the job is done."""
    from libs.contracts import publish_auto
    c = authed(env)
    before = sorted(p.name for p in tmp_path.iterdir())
    for bad in ({"platforms": ["myspace"]}, {"platforms": []}, {"platforms": ["youtube"], "privacy": {"youtube": "everyone"}},
                {"platforms": ["youtube"], "at": "mai nhé"}):
        assert c.post("/api/jobs", json={"topic": "Vì sao mèo kêu", "publish_auto": bad}).status_code in (400, 422), bad
    assert sorted(p.name for p in tmp_path.iterdir()) == before                         # no job made by a refused form
    r = c.post("/api/jobs", json={"topic": "Vì sao mèo kêu", "publish_auto": {"platforms": ["tiktok", "youtube"],
                                                                                "privacy": {"youtube": "public"}}}).json()
    jid = r["job"]
    assert any("tự đăng" in n for n in r["notes"])
    data = publish_auto.load(jid)
    assert (data["enabled_by"], data["source"], data["platforms"], data["state"]) == ("human", "app", ["youtube", "tiktok"], "waiting")
    v = c.get(f"/api/jobs/{jid}/publish-auto").json()
    assert v["enabled"] and v["done"] is False and v["final_by_human"] is False
    res = c.post(f"/api/jobs/{jid}/publish-auto/approve")
    assert res.status_code == 409 and "chưa xong" in res.json()["detail"]
    assert c.put(f"/api/jobs/{jid}/publish-auto", json={"platforms": ["facebook"]}).json()["platforms"] == ["facebook"]
    assert c.delete(f"/api/jobs/{jid}/publish-auto").json()["state"] == "off"
    assert c.get("/api/jobs/9999/publish-auto").status_code == 404
    plain = c.post("/api/jobs", json={"topic": "Vì sao chó sủa"}).json()["job"]
    assert c.get(f"/api/jobs/{plain}/publish-auto").json() == {"job": plain, "enabled": False, "state": None}


def test_anim_episode_editor_lines_page_and_resets(env, tmp_path, monkeypatch):
    """A7: watch an episode page, change lines → both files, next steps "chưa làm", page rebuilt when the voices are there."""
    import subprocess
    from tests.media.test_anim_job import ANIM, SCRIPT
    c = authed(env)
    jobcli.main(["new", "Vì sao hamster phồng má", "--audience", "Gen Z", "--id", "0005", "--pipeline", "animation",
                 "--cast", "niblet,biscuit"])
    d = tmp_path / "0005"
    (d / "script.json").write_text(json.dumps(SCRIPT, ensure_ascii=False), encoding="utf-8")
    (d / "animation.json").write_text(json.dumps(ANIM, ensure_ascii=False), encoding="utf-8")
    for sid in ("l01", "l02"):
        (d / "assets" / "voice").mkdir(parents=True, exist_ok=True)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "sine=f=300:d=1", "-ac", "1", str(d / "assets" / "voice" / f"{sid}.wav")], check=True)
    from services.media import anim_job
    anim_job.voices("0005", speak=lambda t, v, out: None, log=lambda m: None)               # hashes of the voices that are there
    for st, art in (("intake", {"brief": "brief.json"}), ("script", {"script": "script.json"}), ("animation_plan", {"animation": "animation.json"})):
        checkpoint.write("0005", st, "completed", artifacts=art, gated=st != "intake", human_approved=st != "intake")
    checkpoint.write("0005", "voices", "completed", artifacts={"voice": "assets/voice/timings.json"})
    ep = c.get("/api/anim/jobs/0005").json()
    assert [x["id"] for x in ep["lines"]] == ["l01", "l02"] and ep["lines"][0]["who"] == "biscuit" and not ep["page"]
    assert "stuffed" in ep["cast"][0]["expressions"] and "cheer" in ep["cast"][0]["poses"] and "hop" in ep["actions"]
    assert c.put("/api/anim/jobs/0005/lines", json={"lines": [{"id": "l02", "emotion": "smug"}]}).status_code == 400
    assert c.put("/api/anim/jobs/0005/lines", json={"lines": [{"id": "l09", "emotion": "happy"}]}).status_code == 400
    face = c.put("/api/anim/jobs/0005/lines", json={"lines": [{"id": "l02", "emotion": "laugh", "pose": "cheer", "action": "hop"}]}).json()
    assert face["changed"] == ["l02"] and face["voices"] == [] and face["page"]                # same words: page now
    a = json.loads((d / "animation.json").read_text(encoding="utf-8"))["scenes"][0]["lines"][1]
    assert (a["expression"], a["pose"], a["action"]) == ("laugh", "cheer", "hop")
    assert checkpoint.read("0005", "voices") is None                                         # later steps "chưa làm"
    assert checkpoint.read("0005", "animation_plan")["human_approved"]
    page = c.get("/api/anim/jobs/0005/page/index.html")
    assert page.status_code == 200 and "connect-src 'none'" in page.headers["content-security-policy"] and "__preview" in page.text
    assert c.get("/api/anim/jobs/0005/page/media/" + next(p.name for p in (d / "build" / "anim" / "media").glob("*.js"))).status_code == 200
    assert c.get("/api/anim/jobs/0005/page/animation.json").status_code == 404
    assert c.get("/api/anim/jobs/0005/page/..%2F..%2Fbrief.json").status_code in (400, 404)
    words = c.put("/api/anim/jobs/0005/lines", json={"lines": [{"id": "l01", "narration": "Niblet ơi, má bạn sao thế?", "who": "biscuit"}]}).json()
    assert words["changed"] == ["l01"] and words["voices"] == ["l01"] and not words["page"]   # new words: read again first
    s = json.loads((d / "script.json").read_text(encoding="utf-8"))["sections"][0]
    assert s["narration"] == s["subtitle_text"] == "Niblet ơi, má bạn sao thế?"
    swap = c.put("/api/anim/jobs/0005/lines", json={"lines": [{"id": "l02", "who": "biscuit"}]}).json()
    assert swap["changed"] == ["l02"] and json.loads((d / "animation.json").read_text(encoding="utf-8"))["scenes"][0]["lines"][1]["who"] == 1
    env.store.add("0005", "U1")
    env.store.update("0005", state="running")
    assert c.put("/api/anim/jobs/0005/lines", json={"lines": [{"id": "l02", "pose": "wave"}]}).status_code == 409


def test_create_video_type_story_kept_in_the_brief(env):
    """ADR-0043: Loại video on Tạo video — 📖 Truyện ngắn hư cấu = brief.mode story (kept through intake, BRIEF_FIXED);
    knowledge videos have no mode; a cartoon is not a story; any other mode is refused."""
    from libs.contracts import series
    from services.orchestrator import runner as runner_mod
    c = authed(env)
    r = c.post("/api/jobs", json={"topic": "Chàng shipper giao nhầm bánh cưới", "mode": "story"})
    assert r.status_code == 200, r.text
    jid = r.json()["job"]
    assert json.loads((env.root / jid / "brief.json").read_text(encoding="utf-8"))["mode"] == "story"
    assert any("truyện ngắn" in n for n in r.json()["notes"]) and series.is_story_job(jid)
    assert "mode" in runner_mod.BRIEF_FIXED
    k = c.post("/api/jobs", json={"topic": "Mẹo ngủ ngon hơn", "mode": "facts"}).json()["job"]
    assert "mode" not in json.loads((env.root / k / "brief.json").read_text(encoding="utf-8")) and not series.is_story_job(k)
    assert c.post("/api/jobs", json={"topic": "Chủ đề hợp lệ", "mode": "poem"}).status_code == 422
    # ADR-0053 K4 (2026-12-09): a cartoon may now be a story for children (test_anim_tab_overview_sheets_puppets_and_
    # new_cartoon_job); a lesson / values video is a cartoon only
    for mode in ("lesson", "values"):
        r = c.post("/api/jobs", json={"topic": "Chủ đề hợp lệ", "mode": mode, **({"lesson_kind": "letters"} if mode == "lesson" else {})})
        assert r.status_code == 400 and "Hoạt hình" in r.json()["detail"]


def test_outline_skill_is_read_only_from_a_fixed_list(env):
    """"Xem prompt mẫu" of the outline box (owner 2026-12-07): example outlines of a single story / the skill of a
    series, only the listed ones — no path from the browser; token required like every /api route."""
    root = Path(__file__).resolve().parents[2]
    assert env.client.get("/api/outline/skill/story_single").status_code in (401, 403)   # no studio_token cookie yet
    c = authed(env)
    r = c.get("/api/outline/skill/story_single")
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["path"] == "docs/prompts/outline-story-single.md" and body["name"] == "outline-story-single.md"
    assert body["text"] == (root / body["path"]).read_text(encoding="utf-8") and body["chars"] == len(body["text"])
    assert "3 giờ 17" in body["text"] and "Nora Hale" in body["text"]           # the 8-min vi + 12-min en examples
    assert c.get("/api/outline/skill/series_story").json()["path"] == "skills/directors/series_story.md"
    for bad in ("script", "..%2F..%2F.env", "story_single.md", "intake"):
        assert c.get(f"/api/outline/skill/{bad}").status_code == 404, bad


def test_a_single_story_may_run_up_to_twelve_minutes(env):
    """ADR-0050: only a single 📖 story is longer than 180 s (up to 720); the brief is born a story so it validates;
    a knowledge video / a cartoon over 180 s → 400 before a job exists; over 720 → 422."""
    import json
    from libs.contracts.schemas import validate
    c = authed(env)
    r = c.post("/api/jobs", json={"topic": "Chàng shipper giao nhầm bánh cưới", "mode": "story", "duration": 720})
    assert r.status_code == 200, r.text
    brief = json.loads((env.root / r.json()["job"] / "brief.json").read_text(encoding="utf-8"))
    assert brief["duration_s"] == 720 and brief["mode"] == "story"
    for body in ({"topic": "Mẹo ngủ ngon hơn", "duration": 181},
                 {"topic": "Chủ đề hợp lệ", "duration": 600, "pipeline": "animation", "cast": ["a", "b"]}):
        r = c.post("/api/jobs", json=body)
        assert r.status_code == 400 and "Truyện ngắn" in r.json()["detail"], r.text
    assert c.post("/api/jobs", json={"topic": "Chủ đề hợp lệ", "mode": "story", "duration": 721}).status_code == 422
    assert c.post("/api/jobs", json={"topic": "Mẹo ngủ ngon hơn", "duration": 180}).status_code == 200
    base = {"topic": "Chủ đề", "audience": "Gen Z", "platforms": ["shorts"], "goal": "x"}
    validate("brief", {**base, "duration_s": 720, "mode": "story"})
    for bad in ({**base, "duration_s": 181}, {**base, "duration_s": 181, "mode": "facts"}, {**base, "duration_s": 721, "mode": "story"}):
        with pytest.raises(Exception):
            validate("brief", bad)


def test_create_video_with_an_outline(env):
    """ADR-0048: sườn kịch bản & nhân vật on Tạo video → projects/<job>/outline.md (cleaned, ≤ 12000), shown on the job
    page; none = no file, no `outline` key (golden P-2); too long / with a cartoon → 400 before a job exists."""
    c = authed(env)
    r = c.post("/api/jobs", json={"topic": "Chàng shipper giao nhầm bánh cưới", "mode": "story",
                                  "outline": "Nhân vật:\r\n- Tùng: shipper  \n\n\n\nKết: Vy huỷ cưới."})
    assert r.status_code == 200, r.text
    jid = r.json()["job"]
    assert (env.root / jid / "outline.md").read_text(encoding="utf-8") == "Nhân vật:\n- Tùng: shipper\n\nKết: Vy huỷ cưới.\n"
    assert any("sườn kịch bản" in n for n in r.json()["notes"])
    assert c.get(f"/api/jobs/{jid}").json()["outline"] == "Nhân vật:\n- Tùng: shipper\n\nKết: Vy huỷ cưới."
    k = c.post("/api/jobs", json={"topic": "Mẹo ngủ ngon hơn", "outline": "   "}).json()["job"]
    assert not (env.root / k / "outline.md").exists() and "outline" not in c.get(f"/api/jobs/{k}").json()
    n = len(env.store.all()) if hasattr(env.store, "all") else None
    r = c.post("/api/jobs", json={"topic": "Chủ đề hợp lệ", "outline": "x" * 12001})
    assert r.status_code == 400 and "12000" in r.json()["detail"]
    assert c.post("/api/jobs", json={"topic": "Chủ đề hợp lệ", "outline": "x" * 16001}).status_code == 422
    r = c.post("/api/jobs", json={"topic": "Chủ đề hợp lệ", "outline": "Ý 1", "pipeline": "animation", "cast": ["a", "b"]})
    assert r.status_code == 400 and "Hoạt hình" in r.json()["detail"]
    if n is not None:
        assert len(env.store.all()) == n                   # refused before a job exists


def test_create_english_story_video(env):
    """ADR-0049: Ngôn ngữ on Tạo video — language en only with a 📖 story (else 400 before a job exists), a Kokoro voice
    only; brief.language en (kept through intake: runner BRIEF_FIXED); not sent = Vietnamese as before; bad value → 422."""
    c = authed(env)
    r = c.post("/api/jobs", json={"topic": "The wrong wedding cake", "mode": "story", "language": "en", "voice": "bf_emma"})
    assert r.status_code == 200, r.text
    jid = r.json()["job"]
    brief = json.loads((env.root / jid / "brief.json").read_text(encoding="utf-8"))
    assert brief["language"] == "en" and brief["mode"] == "story"
    assert any("tiếng Anh" in n for n in r.json()["notes"])
    assert json.loads((env.root / jid / "voice.json").read_text(encoding="utf-8"))["voice"] == "bf_emma"
    assert c.get(f"/api/jobs/{jid}").json()["speaking_rate"] == 2.5                      # words / s for the script editor
    k = c.post("/api/jobs", json={"topic": "Chàng shipper giao nhầm bánh cưới", "mode": "story"}).json()["job"]
    assert json.loads((env.root / k / "brief.json").read_text(encoding="utf-8"))["language"] == "vi"
    n = len(env.store.all())
    for body in ({"topic": "Sleep facts", "language": "en"},
                 {"topic": "Sleep facts", "mode": "facts", "language": "en"},
                 {"topic": "Sleep facts", "pipeline": "animation", "cast": ["a", "b"], "language": "en"},
                 {"topic": "The wrong cake", "mode": "story", "language": "en", "voice": "Trúc Ly"}):
        r = c.post("/api/jobs", json=body)
        assert r.status_code == 400, body
    assert len(env.store.all()) == n                                                          # refused before a job exists
    assert c.post("/api/jobs", json={"topic": "The wrong cake", "mode": "story", "language": "fr"}).status_code == 422


def test_create_a_cartoon_series_of_each_kind_for_children(env, puppet_lib):
    """ADR-0053 K6: POST /api/series takes mode story / lesson / values for a cartoon (lesson + lesson_kind); a plain series
    keeps facts / story only."""
    c = authed(env)
    base = {"theme": "Bé học chữ cái A đến E", "episodes": 3, "start": False, "pipeline": "animation", "cast": ["niblet", "biscuit"]}
    r = c.post("/api/series", json={**base, "mode": "lesson", "lesson_kind": "letters"})
    assert r.status_code == 200, r.text
    st = r.json()["series"]["settings"]
    assert (st["mode"], st["lesson_kind"], st["audience"]) == ("lesson", "letters", "trẻ 3–8 tuổi và bố mẹ")
    assert c.post("/api/series", json={**base, "mode": "lesson"}).status_code == 400                  # which group?
    assert c.post("/api/series", json={**base, "mode": "lesson", "lesson_kind": "poems"}).status_code == 422
    assert c.post("/api/series", json={**base, "mode": "values"}).status_code == 200
    plain = c.post("/api/series", json={"theme": "Bé đi đường an toàn", "episodes": 3, "start": False, "mode": "values"})
    assert plain.status_code == 400 and "hoạt hình" in plain.json()["detail"]
    sid = c.post("/api/series", json={"theme": "Giấc ngủ và não", "episodes": 3, "start": False}).json()["series"]["id"]
    assert c.post(f"/api/series/{sid}/action", json={"action": "set_mode", "mode": "values"}).status_code in (400, 409)


def test_the_engine_catalog_says_whether_claude_is_logged_in(monkeypatch):
    """Job 0059 (2026-12-09): the default engine Claude, its CLI not logged in in the Docker stack → paused at intake."""
    import subprocess
    calls = []

    def run(argv, **kw):
        calls.append(argv)
        return subprocess.CompletedProcess(argv, 0, stdout=out["text"], stderr="")
    out = {"text": '{\n  "loggedIn": false,\n  "authMethod": "none"\n}'}
    monkeypatch.setattr(api.shutil, "which", lambda name: "/usr/bin/claude" if name == "claude" else None)
    monkeypatch.setattr(api.subprocess, "run", run)
    assert api.claude_logged_in() is False and calls[-1] == ["/usr/bin/claude", "auth", "status"]
    out["text"] = '{"loggedIn": true}'
    assert api.claude_logged_in() is True
    out["text"] = "error: unknown command"
    assert api.claude_logged_in() is None
    monkeypatch.setattr(api.shutil, "which", lambda name: None)
    assert api.claude_logged_in() is None                                                  # no CLI here


def test_the_catalog_names_logged_in_only_when_claude_is_logged_out(env, monkeypatch):
    """GET /api/engines keeps the source's JSON (golden P-2) unless the CLI is there and logged out."""
    c = authed(env)
    monkeypatch.setattr(api.shutil, "which", lambda name: "/usr/bin/claude" if name == "claude" else None)
    for state, want in ((False, {"logged_in": False}), (True, {}), (None, {})):
        monkeypatch.setattr(api, "claude_logged_in", lambda s=state: s)
        api._CATALOG.update(at=0, data=None)
        got = c.get("/api/engines").json()["claude"]
        assert {k: v for k, v in got.items() if k == "logged_in"} == want, state
    api._CATALOG.update(at=0, data=None)
