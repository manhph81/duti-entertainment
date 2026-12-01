"""Studio work left running outside the gateway (services/orchestrator/orphans.py): found, shown, stopped — never run twice."""
import subprocess
import sys
import time

import pytest

from services.orchestrator import orphans

GATEWAY = 900
ROWS = [
    {"pid": 487, "ppid": 486, "pgid": 486, "etime": "05:00", "command": "/init"},
    {"pid": 1695, "ppid": 487, "pgid": 1671, "etime": "03:12", "command": "bash ./scripts/assets.sh 0016 --music ai"},
    {"pid": 2654, "ppid": 1695, "pgid": 1671, "etime": "02:56", "command": "uv run python -m services.media.music 0016"},
    {"pid": 2693, "ppid": 2654, "pgid": 1671, "etime": "02:55", "command": "/u/.local/bin/uv run python cli.py -c /p/projects/0016/assets/music/acestep.toml"},
    {"pid": 2697, "ppid": 2693, "pgid": 1671, "etime": "02:55", "command": "/x/models/ACE-Step-1.5/.venv/bin/python3 cli.py -c /p/0016/acestep.toml"},
    {"pid": GATEWAY, "ppid": 800, "pgid": 900, "etime": "01:00", "command": "python -m uvicorn services.edge.app:app"},
    {"pid": 901, "ppid": GATEWAY, "pgid": 900, "etime": "00:30", "command": "bash ./scripts/render.sh 0017"},
    {"pid": 940, "ppid": 1, "pgid": 940, "etime": "09:00", "command": "-bash"},
    {"pid": 950, "ppid": 940, "pgid": 950, "etime": "00:10", "command": "bash ./scripts/assets.sh 0018"},
    {"pid": 960, "ppid": 940, "pgid": 960, "etime": "00:01", "command": "/bin/bash -c echo ./scripts/assets.sh 0019"},
]


def test_scan_finds_trees_outside_the_gateway():
    found = {o["pid"]: o for o in orphans.scan(owner_pid=GATEWAY, rows=ROWS)}
    assert set(found) == {1695, 950}                                    # render of 0017 is the gateway's own child
    o = found[1695]
    assert (o["kind"], o["job"], o["gpu"]) == ("orphan", "0016", True) and o["pids"] == [1695, 2654, 2693, 2697]
    assert "ACE-Step (nhạc AI)" in o["children"]
    assert found[950]["kind"] == "external" and found[950]["job"] == "0018"   # started by hand in a terminal
    # a shell whose -c text only MENTIONS a script is not that script (it found the agent's own shell before)
    assert 960 not in found


def test_stop_only_a_scanned_tree_and_whole_tree(monkeypatch):
    marker = "orphan-test-0042"
    p = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)", marker], start_new_session=True)
    monkeypatch.setattr(orphans, "_what", lambda cmd: ("Nhạc AI (thử)", True) if marker in cmd else None)
    try:
        items = orphans.scan(owner_pid=-1)
        assert [o["pid"] for o in items] == [p.pid] and items[0]["job"] == "0042"
        with pytest.raises(ValueError):
            orphans.stop(1, owner_pid=-1)                                # never an arbitrary pid
        out = orphans.stop(p.pid, grace_s=5, owner_pid=-1)
        assert out["stopped"] and p.wait(5) is not None
        assert orphans.scan(owner_pid=-1) == []
    finally:
        if p.poll() is None:
            p.kill()


def test_restart_does_not_run_a_job_twice(tmp_path, monkeypatch):
    from services.orchestrator.runner import recover_interrupted
    from services.orchestrator.store import Store
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    store = Store(tmp_path / "studio.db")
    for jid in ("0016", "0017"):
        store.add(jid, "U1")
        store.update(jid, state="running", stage="assets")
    assert recover_interrupted(store, busy={"0016"}) == ["0017"]
    assert (store.get("0016")["state"], store.get("0016")["reason"]) == ("paused", "orphan_process")
    assert store.get("0017")["state"] == "queued"


def test_runner_and_ui_tasks_wait_while_an_orphan_holds_the_gpu(tmp_path, monkeypatch):
    from services.notify import line_api
    from services.notify.commands import parse_text
    from services.orchestrator.runner import ClaudeResult, Runner
    from services.orchestrator.store import Store
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    store = Store(tmp_path / "studio.db")
    calls = []
    r = Runner(store, line_api.LineClient(None), "https://x", "k", claude=lambda p, t: calls.append(p) or ClaudeResult(False, "x"),
               script=lambda a, l: 0)
    r.creative_mode = "claude"
    r.handle(parse_text("video Chủ đề"), "U1")
    monkeypatch.setattr(orphans, "cached", lambda ttl_s=5.0: [{"job": "0001", "gpu": True}])
    assert not r.tick() and calls == []                                 # its job: never started beside the orphan
    monkeypatch.setattr(orphans, "cached", lambda ttl_s=5.0: [])
    assert r.tick() and calls
    monkeypatch.setattr(orphans, "cached", lambda ttl_s=5.0: [{"job": None, "gpu": True}])
    assert orphans.gpu_busy()

