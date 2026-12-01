"""Notify as its own process (ADR-0025, PLAN G5.2): the LINE client behind RPC — the same answers in-process and from
the child (dry run: no token), the token is read in notify only, and notify not answering acts like LINE unreachable
(push False, nothing raised into a job's step)."""
from __future__ import annotations

import os
import signal
import sys
import time

import pytest

from libs.common import ports, rpc
from libs.contracts.notify import PortLine
from libs.contracts.ports.notify import NotifyPort
from services.edge.supervisor import Supervisor
from services.notify.port import NotifyAdapter

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX processes (macOS / WSL2)")
MSG = [{"type": "text", "text": "xin chào"}] * 7                          # LINE takes 5 per call: the client cuts


def _wait(cond, timeout_s: float = 15.0) -> bool:
    end = time.monotonic() + timeout_s
    while time.monotonic() < end:
        if cond():
            return True
        time.sleep(0.1)
    return False


@pytest.fixture
def child(monkeypatch):
    monkeypatch.delenv("LINE_CHANNEL_ACCESS_TOKEN", raising=False)
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})
    sup = Supervisor(["notify"], log=lambda job, msg: None, poll_s=0.2)
    assert sup.start() == []
    yield sup
    sup.stop()


def _calls(p):
    return [p.push("Uowner", MSG), p.reply("rt1", MSG[:2]), p.content("123", 10), p.content("abc", 10),
            p.webhook_info(), p.set_webhook("https://x.test/line/webhook"), p.sent()]


def test_notify_contract_in_process_and_over_rpc_are_the_same(child, monkeypatch):
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})
    local = NotifyAdapter()
    remote = rpc.remote_adapter("notify", NotifyPort)
    want = _calls(local)
    assert want[0] is True and want[2] is None and want[4] is None and want[5]["ok"] is False
    assert len(want[-1]) == 2 and len(want[-1][0]["messages"]) == 5
    assert _calls(remote) == want


def test_the_gateway_line_goes_through_the_port(child, monkeypatch):
    monkeypatch.setenv(rpc.REMOTE_ENV, "notify")
    monkeypatch.setattr(ports, "_made", {})
    line = PortLine()
    assert line.push("Uowner", MSG[:1]) is True and line.reply("rt", MSG[:1]) is True
    assert [m["endpoint"] for m in line.sent] == ["push", "reply"]                  # read from the child
    assert line.content("1", 5) is None and line.webhook_info() is None


def test_notify_down_is_like_line_unreachable_never_an_exception(child, monkeypatch, capsys):
    monkeypatch.setenv(rpc.REMOTE_ENV, "notify")
    monkeypatch.setattr(ports, "_made", {})
    line = PortLine()
    st = child.status()["notify"]
    child.max_restarts = 0                                                          # stays down: we look at it down
    os.kill(st["pid"], signal.SIGKILL)
    assert _wait(lambda: child.status()["notify"]["state"] == "failed")
    assert line.push("Uowner", MSG[:1]) is False and line.reply("rt", MSG[:1]) is False   # no exception
    assert line.content("1", 5) is None and "error" in line.webhook_info()
    assert line.set_webhook("https://x.test")["ok"] is False and line.sent == []
    assert "LINE push lỗi: Service notify không trả lời" in capsys.readouterr().out


def test_the_token_is_read_in_notify_only(monkeypatch):
    """Gateway with notify remote: no LineClient with the token in this process (services/edge/app.py)."""
    import importlib
    seen = []
    monkeypatch.setenv(rpc.REMOTE_ENV, "notify")
    import libs.platform.env as env
    real = env.get_secret
    monkeypatch.setattr(env, "get_secret", lambda k: seen.append(k) or real(k))
    import services.edge.app as appmod
    appmod = importlib.reload(appmod)
    try:
        assert isinstance(appmod.line, PortLine) and isinstance(appmod.runner.line, PortLine)
        assert "LINE_CHANNEL_ACCESS_TOKEN" not in seen
    finally:
        monkeypatch.setenv(rpc.REMOTE_ENV, "")
        importlib.reload(appmod)
