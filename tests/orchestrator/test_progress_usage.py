"""Live assets progress (services/media/asset_status.progress), model usage per job (services/creative/usage.py), job timing, status
warnings (code changed after start, LINE tunnel down)."""

import json
import time

from services.media import asset_status
from services.creative import usage

LOG = """===== 2026-11-23 11:52:04 assets.sh 0042 =====
\x1b[1;34m▶ 1/4 Giọng đọc (VieNeu) — vài phút\x1b[0m
▶ TTS vieneu · voice=Trúc Ly (mặc định (config)) · 3 sections
  ✔ s1       4.80s (ước tính 4.63s)
  ✔ s2       4.72s (ước tính 4.63s)
  ↷ s3       6.48s (ước tính 6.32s) · giữ file cũ
✅ Giọng đọc: 16s tổng
  \x1b[32m✔\x1b[0m tts xong sau 25s
▶ 2/4 Ảnh AI (mflux + Z-Image-Turbo) — lần đầu tải model ~vài GB
▶ Ảnh AI: 5 cảnh · filipstrand/Z-Image-Turbo-mflux-4bit · 576×1024 · 9 steps
  ↷ s01 đã có, bỏ qua
  [2/5] s02 👤 An (seed 4)
 45%|████▌     | 4/9 [00:20<00:25,  5.0s/it]
  ✔ s02 xong sau 125.0s
  [3/5] s03 👤 An (seed 4)
  ✔ s03 xong sau 50.0s
  [4/5] s04 👤 An (seed 4)
  ✔ s04 xong sau 52.0s
  [5/5] s05 👤 An (seed 4)
"""


def _log(tmp_path, monkeypatch, text):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    f = tmp_path / "0042" / "assets" / "run.log"
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text("===== 2026-11-22 10:00:00 assets.sh 0042 =====\n  ✔ tts xong sau 1s\n✅ Đủ asset — chờ duyệt\n" + text, encoding="utf-8")
    return f


def test_progress_while_drawing(tmp_path, monkeypatch):
    _log(tmp_path, monkeypatch, LOG)
    p = asset_status.progress("0042")
    assert p["running"] and p["step"] == "images" and p["started"] == "2026-11-23 11:52:04"   # the LAST run only
    assert p["steps"] == {"tts": "done", "images": "running", "stock": "pending", "music": "pending"}
    assert p["voice"] == {"done": 3, "total": 3}
    im = p["images"]
    assert (im["done"], im["total"], im["kept"], im["todo"], im["current"]) == (3, 5, 1, 4, "s05")
    assert im["avg_s"] == 51.0 and im["left_s"] == 51                      # first picture (model load) not averaged


def test_progress_after_the_run(tmp_path, monkeypatch):
    f = _log(tmp_path, monkeypatch, LOG + "  ✔ s05 xong sau 50.0s\n✅ Ảnh AI xong\n  ✔ images xong sau 300s\n"
                                          "▶ 4/4 Nhạc nền\n  ✔ Dùng nhạc đã cắt có sẵn\n✅ Đủ asset — chờ duyệt contact sheet\n")
    p = asset_status.progress("0042")
    assert not p["running"] and p["ended"] == "ok" and p["step"] is None
    assert p["steps"] == {"tts": "done", "images": "done", "stock": "skipped", "music": "done"}
    f.write_text(LOG, encoding="utf-8")                                     # no end line and no new line for 20 min
    old = time.time() - 1200
    import os
    os.utime(f, (old, old))
    p = asset_status.progress("0042")
    assert not p["running"] and p["ended"] == "stopped" and p["images"]["left_s"] is None


def test_image_seconds_measured_on_this_machine(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    assert asset_status.image_seconds() == 300                              # nothing measured yet: the 5-minute guess
    d = tmp_path / "0007" / "assets" / "images"
    d.mkdir(parents=True)
    (d / "timing-1.json").write_text(json.dumps({"images": [{"elapsed_s": 50}, {"elapsed_s": 60}]}), encoding="utf-8")
    assert asset_status.image_seconds() == 55.0


def test_usage_record_and_summary(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0042").mkdir()
    usage.record("0042", "script", "local", "api:a:gemini", {"input_tokens": 1000, "output_tokens": 500, "total_tokens": 1500}, 4.2)
    usage.record("0042", "script", "local", "api:a:gemini", None, 2.0, ok=False)
    usage.record("0042", "package", "claude", "sonnet", {"input_tokens": 10, "cache_read_input_tokens": 90, "output_tokens": 20}, 9, cost_usd=0.0312)
    usage.record("0042", "lab:script", "local", "x", {"total_tokens": 999})       # model lab: not part of the video
    usage.record(None, "script", "local", "x", {"total_tokens": 5})               # no job (chat): ignored
    s = usage.summary("0042")
    assert (s["calls"], s["tokens"], s["input_tokens"], s["output_tokens"], s["no_count"]) == (3, 1620, 1100, 520, 1)
    assert s["cost_usd"] == 0.0312 and s["seconds"] == 15 and s["by_stage"]["script"] == {"calls": 2, "tokens": 1500}
    assert s["models"] == ["api:a:gemini", "sonnet"] and usage.summary("0099") is None
    old = usage.from_agent_log([{"at": "2026-11-23T11:48", "stage": "intake", "model": "m", "ok": True, "elapsed_s": 4,
                                 "usage": {"input_tokens": 1, "output_tokens": 2, "total_tokens": 3}}, {"stage": "lab:intake"}])
    assert usage.summary("0099", old)["tokens"] == 3 and len(old) == 1


def test_model_calls_are_recorded(tmp_path, monkeypatch):
    from services.creative import local_agent
    from services.orchestrator import runner
    from services.creative import engine
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0042").mkdir()
    monkeypatch.setattr(local_agent, "_complete_http", lambda p, t, m, j, s: {"ok": True, "text": "ok", "model": m, "elapsed_s": 3.1,
                                                                              "usage": {"input_tokens": 7, "output_tokens": 3, "total_tokens": 10}})
    with engine.using("local", "api:a:gemini", "0042", "script"):
        assert local_agent.complete("x", 10)["ok"]

    class P:
        returncode, stderr = 0, ""
        stdout = json.dumps({"result": "done", "is_error": False, "usage": {"input_tokens": 5, "output_tokens": 5},
                             "total_cost_usd": 0.01, "duration_ms": 2000})
    monkeypatch.setattr(runner.shutil, "which", lambda n: "/bin/claude")
    monkeypatch.setattr(runner.subprocess, "run", lambda *a, **k: P())
    with engine.using("claude", "sonnet", "0042", "package"):
        assert runner.run_claude("x", 10).ok
    rs = usage.rows("0042")
    assert [(r["stage"], r["engine"], r["total_tokens"]) for r in rs] == [("script", "local", 10), ("package", "claude", 10)]
    assert rs[1]["cost_usd"] == 0.01 and rs[1]["elapsed_s"] == 2.0 and rs[1]["model"] == "sonnet"


def test_job_timing_from_state_events(tmp_path, monkeypatch):
    from services.bff import api
    from services.orchestrator.store import Store
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    st = Store(tmp_path / "s.db")
    st.add("0042", "U1")
    with st._conn() as c:                                                     # fixed times: made 0, waits 60→240, done 900
        c.execute("DELETE FROM events")
        for ts, kind in ((0, "created"), (1, "state:running"), (60, "state:waiting_user"), (240, "state:queued"),
                         (241, "state:running"), (900, "state:done")):
            c.execute("INSERT INTO events(ts, job_id, kind, detail) VALUES(?,?,?,?)", (1000 + ts, "0042", kind, ""))
    row = {**st.get("0042"), "state": "done"}
    assert api.job_timing(st, "0042", 1000, row) == {"total_s": 900, "wait_s": 180, "work_s": 720, "done": True}
    assert api.job_timing(st, "0042", 1000, None) is None


def test_status_warns_old_code_and_line_tunnel(monkeypatch):
    from services.bff import api
    api._cache.clear()
    monkeypatch.setattr(api, "STARTED_AT", 0.0)
    ch = api.code_changed()
    assert ch and ch["file"] and ch["at"] > 0                                 # something changed after "start"
    api._cache.clear()
    monkeypatch.setattr(api, "STARTED_AT", time.time() + 3600)
    assert api.code_changed() is None

    def down(*a, **k):
        raise OSError("refused")
    api._cache.clear()
    monkeypatch.setattr(api.urllib.request, "urlopen", down)
    t = api.tunnel()
    assert t["up"] is False and t["url"] is None and t["webhook"] is None      # no public address typed yet
    from services.edge import public_url
    public_url.save("abc-8081.asse.devtunnels.ms")
    assert api.tunnel(fresh=True)["up"] is False                              # address set, tunnel not answering

    class Ok:
        def __enter__(self): return self
        def __exit__(self, *a): return False
        def read(self): return b'{"ok": true}'
    monkeypatch.setattr(api.urllib.request, "urlopen", lambda req, timeout: Ok())
    t = api.tunnel(fresh=True)
    assert t["up"] and t["webhook"] == "https://abc-8081.asse.devtunnels.ms/line/webhook" and t["source"] == "ui"
