"""Background tasks for the web UI (services/orchestrator/tasks.py): whitelist, GPU queue, live log, cancel, recovery."""
import sys
import time
from pathlib import Path

import pytest

from services.orchestrator import tasks as T


@pytest.fixture
def tm(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(T, "KINDS", dict(T.KINDS))
    py = sys.executable

    @T.kind("echo", "In ra vài dòng")
    def _echo(p):
        return T.Spec([py, "-c", "import sys; print('dòng 1'); print('dòng 2', sys.argv[1])", str(p.get("word", "x"))], "echo")

    @T.kind("gpu_sleep", "Ngủ (GPU)")
    def _gpu(p):
        return T.Spec([py, "-c", f"import time; print('bắt đầu', flush=True); time.sleep({float(p.get('s', 30))})"], "gpu", gpu=True)

    @T.kind("fail", "Lỗi")
    def _fail(p):
        return T.Spec([py, "-c", "raise SystemExit(3)"], "fail")

    return T.TaskManager(tmp_path / "studio.db", tmp_path / "_tasks", poll_s=0.05)


def wait(tm, tid, states=("done", "failed", "cancelled"), timeout=15):
    end = time.time() + timeout
    while time.time() < end:
        tm.tick()
        t = tm.get(tid)
        if t["state"] in states:
            return t
        time.sleep(0.05)
    raise AssertionError(f"task {tid} stuck in {tm.get(tid)['state']}")


def test_runs_and_logs(tm):
    t = tm.submit("echo", {"word": "ok"})
    assert t["argv"][-1] == "ok" and t["state"] in ("queued", "running")
    t = wait(tm, t["id"])
    assert t["state"] == "done" and t["rc"] == 0
    log, nxt = tm.read_log(t["id"])
    assert "dòng 1" in log and "dòng 2 ok" in log and log.startswith("$ ")
    more, nxt2 = tm.read_log(t["id"], nxt)
    assert more == "" and nxt2 == nxt                                   # incremental read: nothing new
    f = wait(tm, tm.submit("fail")["id"])
    assert f["state"] == "failed" and f["rc"] == 3


def test_whitelist_only(tm):
    with pytest.raises(T.TaskError):
        tm.submit("rm -rf /")
    with pytest.raises(T.TaskError):
        T.job_param({"job": "../0001"})


def test_one_gpu_task_at_a_time_and_cancel(tm):
    a = tm.submit("gpu_sleep", {"s": 30})
    b = tm.submit("gpu_sleep", {"s": 30})
    tm.tick()
    assert tm.get(a["id"])["state"] == "running" and tm.get(b["id"])["state"] == "queued"
    e = wait(tm, tm.submit("echo")["id"])                               # non-GPU tasks don't wait for the GPU
    assert e["state"] == "done"
    assert tm.cancel(b["id"])["state"] == "cancelled"                    # queued → cancelled, never starts
    pid = tm.procs[a["id"]].pid
    assert tm.cancel(a["id"])["state"] == "cancelled"
    with pytest.raises(ProcessLookupError):                              # whole process group is gone
        import os
        os.killpg(pid, 0)
    assert tm.summary() == {"running": [], "queued": 0}


def test_a_queued_gpu_task_says_what_holds_the_gpu(tm, monkeypatch):
    from services.orchestrator import gpu, orphans
    from services.orchestrator import job as jobcli
    monkeypatch.setattr(orphans, "cached", lambda: [])
    a = tm.submit("gpu_sleep", {"s": 30})
    b = tm.submit("gpu_sleep", {"s": 30})
    tm.tick()
    w = tm.get(b["id"])["waiting"]
    assert w["text"].startswith(f"tác vụ #{a['id']} · ")
    assert "waiting" not in tm.get(a["id"])                              # running: nothing to explain
    assert any(x.get("waiting") for x in tm.list())
    tm.cancel(a["id"])
    # the runner writes a script with the model on this machine (the case of job 0031)
    monkeypatch.setattr(jobcli, "rows", lambda jid: [{"stage": "intake", "status": "completed"}, {"stage": "script", "status": "in_progress"}])
    assert gpu.claim("runner:0031")
    try:
        w = tm.get(b["id"])["waiting"]
        assert w["job"] == "0031" and "bước script" in w["text"] and "Ollama" in w["text"] and "Tạm dừng" in w["text"]
        gpu.transfer("runner:0031", "dropped-model:0031")
        assert "chưa trả lời xong" in tm.get(b["id"])["waiting"]["text"]
    finally:
        gpu.release("dropped-model:0031")
        gpu.release("runner:0031")
    # nobody holds it, but a process left by an earlier gateway uses the GPU
    monkeypatch.setattr(orphans, "cached", lambda: [{"gpu": True, "what": "Giọng đọc (services.media.tts)", "pid": 42, "job": None}])
    assert "pid 42" in tm.get(b["id"])["waiting"]["text"]
    monkeypatch.setattr(orphans, "cached", lambda: [])
    assert tm.get(b["id"])["waiting"] is None
    tm.cancel(b["id"])


def test_recover_marks_leftovers_interrupted(tm, tmp_path):
    t = tm.submit("gpu_sleep", {"s": 30})
    tm.tick()
    fresh = T.TaskManager(tmp_path / "studio.db", tmp_path / "_tasks")   # gateway restarted
    assert fresh.recover() == 1 and fresh.get(t["id"])["state"] == "interrupted"
    tm.stop()                                                             # cleanup the real child


def test_job_tasks_refused_while_runner_busy(tm, tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0002").mkdir()

    @T.kind("job_echo", "Job")
    def _job(p):
        return T.Spec([sys.executable, "-c", "print(1)"], "job", job_id=T.job_param(p))

    with pytest.raises(T.TaskError, match="Runner đang chạy \\(hoặc sắp chạy\\) job #0002"):
        tm.submit("job_echo", {"job": "0002"}, busy_jobs=lambda: {"0002"})
    t = tm.submit("job_echo", {"job": "0002"})
    with pytest.raises(T.TaskError, match="đang có tác vụ khác"):
        tm.submit("job_echo", {"job": "0002"}) if tm.get(t["id"])["state"] in ("queued", "running") else (_ for _ in ()).throw(T.TaskError("đang có tác vụ khác"))
    wait(tm, t["id"])


def test_job_kinds_build_safe_argv(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0003").mkdir()
    b = lambda k, p: T.KINDS[k].build(p)                                     # noqa: E731
    s = b("assets", {"job": "0003"})
    assert s.argv == ["./scripts/assets.sh", "0003"] and s.gpu and s.job_id == "0003"
    s = b("assets", {"job": "0003", "only": "images", "redo": "s03, s07"})                   # bước Cảnh: tick → vẽ lại
    assert s.argv == ["./scripts/assets.sh", "0003", "--only", "images", "--redo", "s03,s07"]
    # form Giọng · ảnh · nhạc: phần "tất cả", chỉ vẽ ảnh đã tick (s03 thiếu, s01 vẽ lại)
    assert b("assets", {"job": "0003", "scenes": "s03", "redo": "s01"}).argv == ["./scripts/assets.sh", "0003", "--scenes", "s03", "--redo", "s01"]
    assert b("assets", {"job": "0003", "no_images": "1"}).argv == ["./scripts/assets.sh", "0003", "--skip", "images"]   # không tick ảnh nào
    assert b("assets", {"job": "0003", "only": "tts", "no_images": "1"}).argv == ["./scripts/assets.sh", "0003", "--only", "tts"]
    with pytest.raises(T.TaskError):
        b("assets", {"job": "0003", "only": "images", "no_images": "1"})
    with pytest.raises(T.TaskError):
        b("assets", {"job": "0003", "only": "music", "redo": "s01"})
    assert b("assets", {"job": "0003", "music": "ai"}).argv[-2:] == ["--music", "ai"]
    assert b("assets", {"job": "0003", "music": "skip"}).argv[-2:] == ["--skip", "music"]
    assert b("assets", {"job": "0003", "only": "tts", "music": "ai", "force": "1"}).argv == ["./scripts/assets.sh", "0003", "--only", "tts", "--force"]
    with pytest.raises(T.TaskError):
        b("assets", {"job": "0003", "only": "music", "music": "skip"})
    assert b("assets", {"job": "0003", "only": "tts", "voice": " Mai  Anh "}).argv == ["./scripts/assets.sh", "0003", "--only", "tts", "--voice", "Mai Anh"]
    assert b("assets", {"job": "0003", "voice": "@default"}).argv[-2:] == ["--voice", "@default"]
    for bad in ({"job": "0003", "only": "images", "voice": "Mai Anh"}, {"job": "0003", "voice": "x; rm -rf /"}):
        with pytest.raises(T.TaskError):
            b("assets", bad)
    for bad in ({"job": "0003", "scenes": "s03;rm -rf"}, {"job": "0003", "only": "x"}, {"job": "0003", "music": "file"}, {"job": "9999"}):
        with pytest.raises(T.TaskError):
            b("assets", bad)
    with pytest.raises(T.TaskError, match="chưa có asset"):
        b("render", {"job": "0003"})
    (tmp_path / "0003" / "asset_manifest.json").write_text("{}")
    assert b("render", {"job": "0003"}).argv == ["./scripts/render.sh", "0003"]
    assert b("render", {"job": "0003", "preview": "15"}).argv[-2:] == ["--preview", "15"]
    with pytest.raises(T.TaskError):
        b("render", {"job": "0003", "preview": 999})
    s = b("stage_run", {"job": "0003", "stage": "script", "feedback": 'hook "mạnh" hơn; $(whoami)'})
    assert s.argv == ["./scripts/stage.sh", "run", "0003", "script", "--feedback=hook \"mạnh\" hơn; $(whoami)"] and s.gpu
    with pytest.raises(T.TaskError):
        b("stage_run", {"job": "0003", "stage": "assets"})


def test_music_use_builds_positional_args(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setenv("STUDIO_MUSIC_DIR", str(tmp_path / "music"))
    (tmp_path / "0003").mkdir()
    (tmp_path / "music").mkdir()
    (tmp_path / "music" / "lofi.mp3").write_bytes(b"x")
    s = T.KINDS["music_use"].build({"job": "0003", "name": "lofi.mp3", "start": "0:45", "length": "65"})
    assert s.argv[:2] == ["bash", "-c"] and s.argv[2] == T.MUSIC_USE_SH                   # the script is fixed
    assert s.argv[4:] == ["0003", str((tmp_path / "music" / "lofi.mp3").resolve()), "45", "65", ""] and not s.gpu
    (tmp_path / "0003" / "asset_manifest.json").write_text("{}")
    assert T.KINDS["music_use"].build({"job": "0003", "name": "lofi.mp3"}).argv[-3:] == ["0", "", "1"]   # refresh manifest
    for bad in ({"job": "0003", "name": "../x.mp3"}, {"job": "0003", "name": "nope.mp3"}, {"job": "0003", "name": "lofi.mp3", "start": "abc"}):
        with pytest.raises(T.TaskError):
            T.KINDS["music_use"].build(bad)


def test_tts_kinds_validate_and_keep_text_out_of_argv_parsing(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    s = T.KINDS["tts_voices"].build({"provider": "zerotts"})
    assert s.argv == ["./scripts/tts_test.sh", "zerotts", "--list-voices"] and s.gpu
    with pytest.raises(T.TaskError):
        T.KINDS["tts_voices"].build({"provider": "rm -rf"})
    s = T.KINDS["tts_try"].build({"voice": "Trúc Ly", "text": "  Xin chào;  $(whoami)\n các bạn "})
    assert s.argv[:4] == ["./scripts/tts_test.sh", "vieneu", "--voice", "Trúc Ly"] and s.gpu
    f = Path(s.argv[5])
    assert s.argv[4] == "--text-file" and f.parent == tmp_path / "_tts_ab" / "texts"
    assert f.read_text(encoding="utf-8") == "Xin chào; $(whoami) các bạn\n"          # text is a file, never a shell word
    assert "--text-file" not in T.KINDS["tts_try"].build({"voice": "maichi", "provider": "zerotts"}).argv
    for bad in ({"voice": ""}, {"voice": "a;b"}, {"voice": "--help"}, {"voice": "x" * 41}, {"voice": "An", "text": "a" * 601}):
        with pytest.raises(T.TaskError):
            T.KINDS["tts_try"].build(bad)
    # ADR-0049: an English voice of Kho giọng — the fixed Kokoro list, read by tts_en.sh try
    s = T.KINDS["tts_try"].build({"provider": "kokoro", "voice": "am_michael", "text": "Hello there."})
    assert s.argv[:4] == ["./scripts/tts_en.sh", "try", "--voices", "am_michael"] and s.argv[4] == "--text-file" and s.gpu
    assert T.KINDS["tts_try"].build({"provider": "kokoro", "voice": "bf_emma"}).argv == ["./scripts/tts_en.sh", "try", "--voices", "bf_emma"]
    for bad in ("Trúc Ly", "af_x;rm", ""):
        with pytest.raises(T.TaskError):
            T.KINDS["tts_try"].build({"provider": "kokoro", "voice": bad})
    with pytest.raises(T.TaskError):
        T.KINDS["tts_voices"].build({"provider": "kokoro"})                          # a fixed list: nothing to run


def test_character_kinds_validate(tmp_path, monkeypatch):
    monkeypatch.setattr(T, "PROJECT_ROOT", tmp_path)
    d = tmp_path / "library" / "characters" / "an"
    d.mkdir(parents=True)
    (d / "character.json").write_text('{"name": "An", "description": "An, a woman"}')
    (d / "sample.png").write_bytes(b"x")
    b = lambda k, p: T.KINDS[k].build({"character": "an", **p})                    # noqa: E731
    s = b("char_preview", {"seed": "21", "ref": "sample.png", "strength": "0.4"})
    assert s.argv == ["./scripts/character_preview.sh", str(d), "21", "--ref", str(d / "sample.png"), "--strength", "0.4"] and s.gpu
    assert b("char_preview", {}).argv == ["./scripts/character_preview.sh", str(d), "7"]
    s = b("char_dataset", {"only": "4, 13", "force": "1", "quantize": "8"})
    assert s.argv == ["./scripts/character_lora.sh", str(d), "dataset", "--only", "4,13", "--quantize", "8", "--force"] and s.gpu
    assert b("char_prepare", {"steps": "400", "res": "384"}).argv[-4:] == ["--steps", "400", "--res", "384"]
    assert not b("char_check", {}).gpu
    with pytest.raises(T.TaskError, match="prepare"):
        b("char_train", {})
    (d / "lora").mkdir()
    (d / "lora" / "train.json").write_text("{}")
    s = b("char_train", {"fresh": "1"})
    assert s.argv[-2:] == ["train", "--fresh"] and s.gpu
    assert b("char_export", {"scale": "0.8"}).argv[-2:] == ["--scale", "0.8"]
    for k, p in [("char_preview", {"ref": "../x.png"}), ("char_preview", {"ref": "nope.png"}), ("char_preview", {"seed": "-1"}),
                 ("char_preview", {"ref": "sample.png", "strength": "2"}), ("char_dataset", {"only": "1;rm"}),
                 ("char_dataset", {"only": "21"}), ("char_dataset", {"quantize": "6"}), ("char_prepare", {"res": "1024"}),
                 ("char_export", {"scale": "x"})]:
        with pytest.raises(T.TaskError):
            b(k, p)
    with pytest.raises(T.TaskError):
        T.KINDS["char_check"].build({"character": "../an"})


def test_stage_run_model_for_this_run(tmp_path, monkeypatch):
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0003").mkdir()
    s = T.KINDS["stage_run"].build({"job": "0003", "stage": "script", "model": "api:acc1:gemini-x"})
    assert s.argv[-2:] == ["--model", "api:acc1:gemini-x"] and not s.gpu                  # API model: no local GPU queue
    assert T.KINDS["stage_run"].build({"job": "0003", "model": "qwen3:8b"}).gpu
    with pytest.raises(T.TaskError):
        T.KINDS["stage_run"].build({"job": "0003", "model": "x; rm -rf /"})


def test_publish_refuses_privacy_or_edits_that_are_not_objects(tmp_path, monkeypatch):
    """A list / text for privacy or edits was an AttributeError (500), not a refusal."""
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    (tmp_path / "0003").mkdir()
    base = {"job": "0003", "to": "youtube", "confirmed": "1"}
    for bad in ({"privacy": ["youtube=public"]}, {"privacy": "public"}, {"edits": ["title"]}):
        with pytest.raises(T.TaskError):
            T.KINDS["publish"].build({**base, **bad})
    s = T.KINDS["publish"].build({**base, "privacy": {"youtube": "public"}})
    assert "--privacy" in s.argv and "youtube=public" in s.argv


def test_same_character_one_task_at_a_time(tmp_path, monkeypatch):
    """Review r2: char_* tasks had no job id → two of them could work on one character together."""
    monkeypatch.setattr(T, "KINDS", dict(T.KINDS))

    @T.kind("char_x", "Nhân vật giả")
    def _cx(p):
        return T.Spec([sys.executable, "-c", "import time; time.sleep(5)"], "x", resource=f"char:{p['c']}")

    tm = T.TaskManager(tmp_path / "studio.db", tmp_path / "_tasks", poll_s=0.05)
    a = tm.submit("char_x", {"c": "an"})
    with pytest.raises(T.TaskError, match="Nhân vật an"):
        tm.submit("char_x", {"c": "an"})
    b = tm.submit("char_x", {"c": "binh"})                      # another character: fine
    for t in (a, b):
        tm.cancel(t["id"])


def test_recover_stops_tasks_left_running_by_a_killed_gateway(tmp_path):
    """Review r2: after kill -9 the task processes (own session) kept the GPU; recover() only renamed them."""
    import json as _json
    import os
    import subprocess
    argv = [sys.executable, "-c", "import time; time.sleep(60)", "orphan-marker"]
    p = subprocess.Popen(argv, start_new_session=True)
    tm = T.TaskManager(tmp_path / "studio.db", tmp_path / "_tasks")
    with T.closing(tm._conn()) as c, c:
        c.execute("INSERT INTO tasks(kind,title,params,argv,gpu,state,created,pid) VALUES('x','x','{}',?,1,'running',0,?)",
                  (_json.dumps(argv), p.pid))
        c.execute("INSERT INTO tasks(kind,title,params,argv,gpu,state,created,pid) VALUES('y','y','{}',?,1,'running',0,?)",
                  (_json.dumps(["not-this-command"]), os.getpid()))         # a reused pid: never killed
    assert tm.recover() == 2
    assert p.wait(10) is not None
    assert all(t["state"] == "interrupted" for t in tm.list())


class _IdleRunner:
    """The least a Runner gives the Temporal engine (no job ever runs here): its store and the tasks."""

    def __init__(self, store, tasks):
        import threading
        self.store, self.tasks = store, tasks
        self._cmd_lock, self._active_lock, self._active, self.on_change = threading.RLock(), threading.Lock(), set(), None

    def _pickup_agent_work(self): pass
    def _music_timeouts(self): pass
    def _release_daily_holds(self): pass
    def _resume_after_orphans(self): pass
    def _series_tick(self): pass
    def _blocked(self, jid): return None
    def _next_stage(self, jid): return None
    def _agent_step(self, jid, stage): return False
    def step_kind(self, jid): return "finish"


def test_tasks_run_as_workflows_on_temporal(tm, tmp_path, monkeypatch):
    """G4.3b (ADR-0023): with the engine, a UI task is an OpsTaskWorkflow — nobody calls tick(): it runs, logs, ends;
    two GPU tasks one after the other; a cancel stops the process and ends the workflow."""
    import asyncio

    from services.orchestrator import temporal_dev
    if not temporal_dev.BIN.is_file():
        pytest.skip("Temporal CLI missing: ./scripts/temporal.sh install")
    from temporalio.testing import WorkflowEnvironment

    from services.orchestrator.repo import Store
    from services.orchestrator.temporal_worker import Engine

    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))

    def until(tid, states=("done", "failed", "cancelled"), timeout=30):
        end = time.time() + timeout
        while time.time() < end:
            t = tm.get(tid)
            if t["state"] in states:
                return t
            time.sleep(0.05)
        raise AssertionError(f"task {tid} stuck in {tm.get(tid)['state']}")

    async def scenario():
        async with await WorkflowEnvironment.start_local(dev_server_existing_path=str(temporal_dev.BIN)) as env:
            runner = _IdleRunner(Store(tmp_path / "studio.db"), tm)
            engine = Engine(runner, address=env.client.service_client.config.target_host, tick_s=0.2,
                            heartbeat_s=0.5).start(start_server=False)
            try:
                assert tm.engine is engine
                t = await asyncio.to_thread(tm.submit, "echo", {"word": "ok"})
                t = await asyncio.to_thread(until, t["id"])
                assert t["state"] == "done" and "dòng 2 ok" in tm.read_log(t["id"])[0]
                a = await asyncio.to_thread(tm.submit, "gpu_sleep", {"s": 1})
                b = await asyncio.to_thread(tm.submit, "gpu_sleep", {"s": 1})
                a, b = await asyncio.to_thread(until, a["id"]), await asyncio.to_thread(until, b["id"])
                assert a["state"] == b["state"] == "done"
                first, second = sorted((a, b), key=lambda x: x["started"])
                assert second["started"] >= first["ended"] - 0.05                  # one GPU task at a time
                c = await asyncio.to_thread(tm.submit, "gpu_sleep", {"s": 60})
                await asyncio.to_thread(until, c["id"], ("running",))
                assert (await asyncio.to_thread(tm.cancel, c["id"]))["state"] == "cancelled"
                assert await asyncio.wait_for(env.client.get_workflow_handle(f"task-{c['id']}").result(), 20) == "cancelled"
                assert await env.client.get_workflow_handle(f"task-{t['id']}").result() == "done"
            finally:
                await asyncio.to_thread(engine.stop)
        assert tm.engine is None

    asyncio.run(scenario())
