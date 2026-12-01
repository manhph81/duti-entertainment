"""Catalog as its own process (ADR-0024 §7, PLAN G5.1), with real child processes:
contract both ways (the same calls in-process and over RPC give the same answers), 127.0.0.1 only, and the gateway's
supervisor (restart a dead service, nothing left after stop, a service exits when its parent dies)."""
from __future__ import annotations

import json
import os
import signal
import socket
import subprocess
import sys
import time
from pathlib import Path

import pytest

from libs.common import rpc
from libs.contracts import channels as chan_contract
from libs.contracts.ports.catalog import CatalogPort
from services.catalog import channel
from services.catalog.port import CatalogAdapter
from services.edge.supervisor import Supervisor, healthy

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX processes (macOS / WSL2)")
CHILD = Path(__file__).with_name("rpc_child.py")


def _alive(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:                                                    # a dead child of THIS process is a zombie until reaped
        done, _ = os.waitpid(pid, os.WNOHANG)
        return done == 0
    except ChildProcessError:
        return True


def _wait(cond, timeout_s: float = 15.0) -> bool:
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.1)
    return False


def _profile(**over) -> dict:
    p = json.loads(json.dumps(channel.TEMPLATE))
    p.pop("draft")
    p.update(over)
    return p


@pytest.fixture
def world(tmp_path: Path, monkeypatch):
    """A data dir with two channels + jobs + a learnings file, the same for this process and the child."""
    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path / "data"))
    for cid, prof in {"main": _profile(name="Ngủ Ngon"), "tech": _profile(name="Công Nghệ", hashtags=["#congnghe"]),
                      "nhap": {**_profile(name="Nháp"), "draft": True}}.items():
        f = channel.path(cid)
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(json.dumps(prof, ensure_ascii=False), encoding="utf-8")
    (chan_contract.DIR / "tech" / "learnings.md").write_text("## 2026-11-30 — 0004\n- hook ngắn giữ 70%\n", encoding="utf-8")
    Path(os.environ["STUDIO_LEARNINGS"]).write_text("## 2026-11-01 — 0002\n- 3 giây đầu có chữ\n", encoding="utf-8")
    for jid, brief in {"0003": {}, "0004": {"channel": "tech"}}.items():
        j = tmp_path / "data" / jid
        j.mkdir(parents=True)
        (j / "brief.json").write_text(json.dumps({"topic": "Giấc ngủ", "audience": "Gen Z", "duration_s": 60,
                                                  "platforms": ["tiktok"], "goal": "follow", **brief}, ensure_ascii=False))
    return tmp_path


@pytest.fixture
def child(world):
    sup = Supervisor(["catalog"], log=lambda job, msg: None,
                     command=lambda name, port: [sys.executable, str(CHILD), "--port", str(port),
                                                 "--channels", str(chan_contract.DIR), "--config", str(chan_contract.CONFIG)])
    assert sup.start() == []
    yield sup, rpc.remote_adapter("catalog", CatalogPort)
    sup.stop()


CALLS = [
    ("channel_prompt_block", ("0003", "script"), {}),
    ("channel_prompt_block", ("0004", "package"), {}),
    ("channel_prompt_block", ("0003", "edit"), {}),
    ("channel_caption_issues", ("0004", {"tiktok": {"#x", "#y"}}), {}),
    ("learnings_prompt_block", ("script",), {"job": "0004"}),
    ("learnings_prompt_block", ("script",), {}),
    ("channel_block_for", (_profile(name="Xem"), "script"), {}),
    ("learnings_entries", (), {"cid": "tech"}),
    ("learnings_entries", (), {}),
    ("learnings_entries", ("## a\n- 1\n## b\n",), {}),
    ("learnings_path", ("tech",), {}),
    ("learnings_path", (), {}),
]


def _outcome(adapter, name, a, kw):
    try:
        return "ok", getattr(adapter, name)(*a, **kw)
    except Exception as exc:                                 # the same class + text on both sides
        return type(exc).__name__, str(exc)


def test_catalog_contract_in_process_and_over_rpc_are_the_same(child):
    sup, remote = child
    local = CatalogAdapter()
    for name, a, kw in CALLS:
        want = _outcome(local, name, a, kw)
        assert want[0] == "ok", (name, want)
        assert _outcome(remote, name, a, kw) == want, name
    assert isinstance(remote.learnings_path(), Path)
    # the one write: refused the same way, then done by the service (this process reads the file it wrote)
    assert _outcome(remote, "channel_set_default", ("nhap",), {}) == _outcome(local, "channel_set_default", ("nhap",), {})
    assert _outcome(remote, "channel_set_default", ("tech",), {}) == ("ok", None)
    assert "default: tech" in chan_contract.CONFIG.read_text(encoding="utf-8")


def test_rpc_listens_on_loopback_only(child):
    sup, _ = child
    port = sup.status()["catalog"]["port"]
    assert healthy(port)
    others = set()
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:     # this machine's LAN address (UDP: nothing is sent)
        try:
            u.connect(("10.255.255.255", 1))
            others.add(u.getsockname()[0])
        except OSError:
            pass
    others = {ip for ip in others if not ip.startswith("127.") and ip != "0.0.0.0"}
    if not others:
        pytest.skip("this machine has no non-loopback IPv4 address")
    for ip in others:
        with socket.socket() as s:
            s.settimeout(1)
            assert s.connect_ex((ip, port)) != 0, f"catalog answers on {ip}:{port}"


def test_supervisor_restarts_a_dead_service_and_leaves_nothing_after_stop(world):
    """The real `python -m services.catalog.serve`, as the gateway starts it."""
    sup = Supervisor(["catalog"], log=lambda job, msg: None, poll_s=0.2, max_restarts=1)
    assert sup.start() == []
    try:
        st = sup.status()["catalog"]
        assert st["state"] == "up" and os.environ[rpc.url_env("catalog")] == f"http://127.0.0.1:{st['port']}"
        assert isinstance(rpc.remote_adapter("catalog", CatalogPort).learnings_path(), Path)
        first = st["pid"]
        os.kill(first, signal.SIGKILL)
        assert _wait(lambda: sup.status()["catalog"]["pid"] != first and sup.status()["catalog"]["state"] == "up")
        st2 = sup.status()["catalog"]
        assert st2["port"] == st["port"] and st2["restarts"] == 1 and healthy(st2["port"])
        os.kill(st2["pid"], signal.SIGKILL)                                     # over the limit: stays failed
        assert _wait(lambda: sup.status()["catalog"]["state"] == "failed")
        with pytest.raises(rpc.ServiceUnavailable):
            rpc.remote_adapter("catalog", CatalogPort).learnings_path()         # never in-process instead
    finally:
        sup.stop()
    pids = [first, st2["pid"]]
    assert not any(_alive(p) for p in pids) and rpc.url_env("catalog") not in os.environ
    assert rpc.TOKEN_ENV not in os.environ


def test_a_service_exits_when_the_gateway_is_killed(world, tmp_path: Path):
    out = tmp_path / "pid.txt"
    code = ("import sys, time; sys.path.insert(0, %r)\n"
            "from services.edge.supervisor import Supervisor\n"
            "s = Supervisor(['catalog'], log=lambda j, m: None); assert s.start() == []\n"
            "open(%r, 'w').write(str(s.status()['catalog']['pid'])); time.sleep(120)\n") % (str(Path(__file__).parents[2]), str(out))
    gw = subprocess.Popen([sys.executable, "-c", code], cwd=Path(__file__).parents[2])
    try:
        assert _wait(lambda: out.is_file() and out.read_text().strip() != "", 40)
        pid = int(out.read_text())
        assert _alive(pid)
        gw.kill()                                                               # kill -9: no stop(), no cleanup
        gw.wait(5)
        assert _wait(lambda: not _alive(pid), 10), "catalog outlived the gateway"
    finally:
        if gw.poll() is None:
            gw.kill()


def test_the_gateway_runs_catalog_as_its_own_process_while_it_is_up(world, tmp_path: Path, monkeypatch):
    """services/edge/app.py lifespan (ADR-0024 §4): catalog listed as remote → a child before the runner starts, the
    port is a RemoteAdapter meanwhile, and nothing is left once the gateway stops."""
    import importlib

    from fastapi.testclient import TestClient

    from libs.common import ports
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})
    monkeypatch.setenv(rpc.REMOTE_ENV, "catalog")
    import services.edge.app as appmod
    appmod = importlib.reload(appmod)
    appmod.runner.script = lambda a, l: 1
    with TestClient(appmod.app):
        assert isinstance(ports.catalog(), rpc.RemoteAdapter)
        port = int(os.environ[rpc.url_env("catalog")].rsplit(":", 1)[1])
        assert healthy(port)
        # the real serve module: the shared learnings file reaches it through env (STUDIO_LEARNINGS), conftest's
        # in-process patch of the channel folder does not (that is why tests keep ports in-process)
        assert ports.catalog().learnings_entries() == CatalogAdapter().learnings_entries() != []
    assert rpc.url_env("catalog") not in os.environ and not healthy(port)
    assert not isinstance(ports.catalog(), rpc.RemoteAdapter)
