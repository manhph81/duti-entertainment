"""Edge is the gateway process itself (ADR-0025, PLAN G5.2): it serves EdgePort for its children on an internal socket
(127.0.0.1, token), the same answers as in-process; inside the gateway edge stays in-process (middleware: every
request); the socket goes away with the gateway."""
from __future__ import annotations

import importlib
import os
import socket
import sys

import pytest

from libs.common import ports, rpc
from libs.contracts.ports.edge import EdgePort
from services.edge.port import EdgeAdapter
from services.edge.supervisor import healthy

pytestmark = pytest.mark.skipif(sys.platform == "win32", reason="POSIX processes (macOS / WSL2)")


def _lan_ip() -> str | None:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as u:      # this machine's LAN address (nothing is sent)
        try:
            u.connect(("10.255.255.255", 1))
            ip = u.getsockname()[0]
        except OSError:
            return None
    return None if ip.startswith("127.") or ip == "0.0.0.0" else ip


def test_the_gateway_serves_edge_on_an_internal_socket_and_notify_as_a_child(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    monkeypatch.setenv("STUDIO_DATA_DIR", str(tmp_path))
    monkeypatch.setattr("libs.platform.env.read_dotenv", lambda *a, **k: {})
    monkeypatch.setenv(rpc.REMOTE_ENV, "notify,edge")
    import services.edge.app as appmod
    appmod = importlib.reload(appmod)
    appmod.runner.script = lambda a, l: 1
    ports.edge().public_url_save("https://golden.example.test")
    try:
        with TestClient(appmod.app):
            url = os.environ[rpc.url_env("edge")]
            port = int(url.rsplit(":", 1)[1])
            assert url.startswith("http://127.0.0.1:") and healthy(port)
            assert port not in (ports.edge().public_url_ui_port(), ports.edge().public_url_port())
            assert os.environ[rpc.SELF_ENV] == "edge,orchestrator"                # the gateway IS both (ADR-0028)
            assert isinstance(ports.edge(), EdgeAdapter)                       # in the gateway: in-process
            remote = rpc.remote_adapter("edge", EdgePort)                       # what a child gets
            local = EdgeAdapter()
            for name, args in [("public_url_get", ()), ("public_url_source", ()), ("public_url_port", ()),
                               ("public_url_ui_port", ()), ("public_url_listen", ()), ("public_url_webhook_url", ()),
                               ("public_url_webhook_url", ("https://a.test",)), ("public_url_allowed", ("POST", "/line/webhook")),
                               ("public_url_allowed", ("GET", "/api/jobs"))]:
                assert getattr(remote, name)(*args) == getattr(local, name)(*args), name
            assert remote.public_url_get() == "https://golden.example.test"
            assert appmod.line.push("Uowner", [{"type": "text", "text": "x"}]) is True     # notify: the child
            assert [m["endpoint"] for m in appmod.line.sent][-1] == "push"
            ip = _lan_ip()
            if ip:
                with socket.socket() as s:
                    s.settimeout(1)
                    assert s.connect_ex((ip, port)) != 0, f"edge RPC answers on {ip}"
            assert healthy(port) and not __import__("httpx").get(f"{url}/healthz").status_code == 200   # token needed
        assert rpc.url_env("edge") not in os.environ and rpc.SELF_ENV not in os.environ and not healthy(port)
    finally:
        monkeypatch.setenv(rpc.REMOTE_ENV, "")
        importlib.reload(appmod)
