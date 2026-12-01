"""PLAN G4.1: the Temporal dev server helper — the parts that need no network and no server."""
from __future__ import annotations

import hashlib
import io
import tarfile

import pytest

from libs.platform.platform import release_target
from services.orchestrator import temporal_dev as td


@pytest.mark.parametrize(("system", "machine", "want"), [
    ("Darwin", "arm64", ("darwin", "arm64")), ("Darwin", "x86_64", ("darwin", "amd64")),
    ("Linux", "x86_64", ("linux", "amd64")), ("Linux", "aarch64", ("linux", "arm64"))])
def test_release_target(system, machine, want):
    assert release_target(system, machine) == want
    assert want in td.SHA256 and len(td.SHA256[want]) == 64


def test_release_target_refuses_windows():
    with pytest.raises(RuntimeError, match="WSL2"):
        release_target("Windows", "AMD64")


@pytest.mark.parametrize(("text", "secs"), [("0:12.34", 12.34), ("01:02", 62), ("02:03:04", 7384), ("1-00:00:10", 86410)])
def test_ps_cpu_time(text, secs):
    assert td.cpu_seconds(text) == pytest.approx(secs)


def _tar(tmp_path, members: dict[str, bytes]):
    f = tmp_path / "t.tar.gz"
    with tarfile.open(f, "w:gz") as tar:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            info.size = len(data)
            tar.addfile(info, io.BytesIO(data))
    return f


def test_extract_takes_only_the_binary(tmp_path):
    f = _tar(tmp_path, {"LICENSE": b"x", "../evil": b"no", "temporal": b"#!bin"})
    dest = tmp_path / "out" / "bin" / "temporal"
    td.extract_binary(f, dest)
    assert dest.read_bytes() == b"#!bin" and dest.stat().st_mode & 0o111
    assert not (tmp_path / "evil").exists()
    assert td.sha256(f) == hashlib.sha256(f.read_bytes()).hexdigest()


def test_extract_refuses_an_archive_without_it(tmp_path):
    with pytest.raises(RuntimeError):
        td.extract_binary(_tar(tmp_path, {"README": b"x"}), tmp_path / "temporal")


def test_start_refuses_a_port_someone_else_holds(tmp_path, monkeypatch):
    import socket
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        s.listen()
        monkeypatch.setenv("DUTI_TEMPORAL_PORT", str(s.getsockname()[1]))
        monkeypatch.setenv("DUTI_TEMPORAL_UI_PORT", "1")
        monkeypatch.setattr(td, "PID", tmp_path / "server.pid")
        monkeypatch.setattr(td, "BIN", tmp_path / "temporal")
        td.BIN.write_text("")
        with pytest.raises(RuntimeError, match="Docker"):
            td.start()


def test_ports_from_env(monkeypatch):
    monkeypatch.setenv("DUTI_TEMPORAL_PORT", "17233")
    monkeypatch.delenv("DUTI_TEMPORAL_UI_PORT", raising=False)
    assert td.ports() == (17233, 8233)


def test_temporal_client_uses_api_key_with_tls(monkeypatch):
    import asyncio

    from services.orchestrator import temporal_worker

    connected = {}

    async def fake_connect(address, *, namespace, api_key, tls):
        connected.update(address=address, namespace=namespace, api_key=api_key, tls=tls)
        return object()

    monkeypatch.setattr(temporal_worker.Client, "connect", staticmethod(fake_connect))
    monkeypatch.setenv("TEMPORAL_API_KEY", "test-api-key")

    client = asyncio.run(temporal_worker.connect_temporal("temporal.example:7233", "duti-prod"))

    assert client is not None
    assert connected == {
        "address": "temporal.example:7233",
        "namespace": "duti-prod",
        "api_key": "test-api-key",
        "tls": True,
    }


def test_without_temporal_the_gateway_stops_and_says_how_to_install(tmp_path, monkeypatch, capsys):
    """ADR-0030: no threads mode any more. Missing Temporal → actionable hosted config / local install guidance;
    DUTI_ORCHESTRATOR left in .env is said to be ignored."""
    import socket

    import pytest

    from services.orchestrator.port import OrchestratorAdapter
    REAL_ENGINE_START = OrchestratorAdapter._real_engine_start     # tests/conftest.py: before the FakeEngine
    with socket.socket() as s:                                            # a port nothing listens on
        s.bind(("127.0.0.1", 0))
        free = s.getsockname()[1]
    monkeypatch.setenv("DUTI_TEMPORAL_PORT", str(free))
    monkeypatch.setattr(td, "BIN", tmp_path / "no-temporal")
    with pytest.raises(SystemExit, match="TEMPORAL_ADDRESS") as exc:
        REAL_ENGINE_START(OrchestratorAdapter(), object())
    assert "temporal.sh install" in str(exc.value)
    assert capsys.readouterr().out == ""
    monkeypatch.setenv("DUTI_ORCHESTRATOR", "threads")
    with pytest.raises(SystemExit, match="không còn chạy bằng thread"):
        REAL_ENGINE_START(OrchestratorAdapter(), object())
    assert "DUTI_ORCHESTRATOR trong .env không còn tác dụng" in capsys.readouterr().out
