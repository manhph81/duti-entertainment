"""Guards of a golden run (G0.3), imported first by the runners inside a sandbox: nothing leaves the machine and no
child process / kill really happens. SPAWNED and KILLED record what the app tried."""
from __future__ import annotations

import os
import socket
import subprocess
import webbrowser
from pathlib import Path

REAL_POPEN = subprocess.Popen                       # for the golden's own infrastructure only (a Temporal dev server)
REAL_KILL = os.kill
LOCAL = {"127.0.0.1", "::1", "localhost", "testserver"}
# A port of THIS machine the golden opened itself (its Temporal dev servers) — every other local port is refused:
# local-ai-agent (:8888) / Ollama (:11434) running on the machine must not leak their state into the golden.
ALLOWED_PORTS: set[int] = set()
SPAWNED: list[list[str]] = []
KILLED: list[list[int]] = []
_connect = socket.socket.connect
_getaddrinfo = socket.getaddrinfo


def _guard_connect(self, addr):
    if isinstance(addr, tuple) and addr[0] not in LOCAL:
        raise OSError("network disabled (golden)")
    if isinstance(addr, tuple) and len(addr) > 1 and addr[1] not in ALLOWED_PORTS:
        raise ConnectionRefusedError(111, "nothing of this machine is reachable (golden)")
    return _connect(self, addr)


def _guard_getaddrinfo(host, *a, **k):
    if host not in LOCAL and host is not None:
        raise socket.gaierror("network disabled (golden)")
    return _getaddrinfo(host, *a, **k)


SHARED_ENV = "DUTI_GOLDEN_SPAWN_FILE"   # G5: the golden and its service processes record into one file, in call order


def _record(argv: list[str]) -> int:
    """Index of this command among everything the run tried (its fake pid = 40000 + index)."""
    shared = os.environ.get(SHARED_ENV)
    if not shared:
        SPAWNED.append(argv)
        return len(SPAWNED) - 1
    import json
    with open(shared, "a", encoding="utf-8") as f:
        f.write(json.dumps(argv, ensure_ascii=False) + "\n")
    sync()
    return len(SPAWNED) - 1


def sync() -> None:
    """SPAWNED += what the service processes recorded since (their calls are synchronous: the order is the call order)."""
    shared = os.environ.get(SHARED_ENV)
    if shared:
        import json
        lines = Path(shared).read_text(encoding="utf-8").splitlines()
        SPAWNED.extend(json.loads(x) for x in lines[len(SPAWNED):])


class FakePopen:
    """Records what would run; behaves like a process that ended at once with rc 0 and no output."""

    def __init__(self, args, *a, **k):
        self.args = args
        self.returncode = 0
        self.stdin = self.stdout = self.stderr = None
        self._text = bool(k.get("text") or k.get("universal_newlines") or k.get("encoding"))
        self.pid = 40000 + _record([str(x) for x in args] if isinstance(args, (list, tuple)) else [str(args)])

    def communicate(self, input=None, timeout=None):
        out = ""
        if Path(str(self.args[0] if isinstance(self.args, (list, tuple)) else self.args)).name == "ffprobe":
            # any media file reads as a 62 s stereo track: the upload / cut / suggest paths go on, deterministically
            out = ('{"format": {"duration": "62.000000"}, "streams": [{"codec_type": "audio", "sample_rate": "44100"}]}'
                   if "json" in self.args else "62.000000\n")
        return (out, "") if self._text else (out.encode(), b"")

    def poll(self):
        return 0

    def wait(self, timeout=None):
        return 0

    def kill(self):
        pass

    terminate = kill

    def send_signal(self, sig):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


def _no_kill(pid, sig):
    KILLED.append([int(pid), int(sig)])
    raise ProcessLookupError(pid)


socket.socket.connect = _guard_connect
socket.getaddrinfo = _guard_getaddrinfo
subprocess.Popen = FakePopen
os.kill = _no_kill
os.killpg = _no_kill
webbrowser.open = lambda *a, **k: False


class RealPopen(REAL_POPEN):
    """A real child of the golden's own infrastructure whose signals really go out (os.kill is guarded above)."""

    def send_signal(self, sig):
        self.poll()
        if self.returncode is None:
            try:
                REAL_KILL(self.pid, sig)
            except ProcessLookupError:
                pass


_SERVICES: list = []


def start_services():
    """This repo only (ADR-0024, G5): DUTI_SERVICES_REMOTE=<names> runs those ports as real child processes, each one
    under these same guards and with the channel folder / config of this process (golden_service.py), and the golden
    calls them over RPC. Called again (a new scenario's env): the previous ones stop first. No-op on the source.
    edge / orchestrator in the list (ADR-0025 / 0028): served by THIS process on an internal socket, as the gateway
    does — the children call them over RPC (one gpu-lock, every state write here)."""
    import atexit
    import sys
    while _SERVICES:
        _SERVICES.pop().stop()
    names = [n.strip() for n in os.environ.get("DUTI_SERVICES_REMOTE", "").split(",") if n.strip()]
    if not names:
        return None
    import json
    import tempfile

    from libs.common import rpc
    from libs.contracts import channels
    from services.edge.supervisor import Supervisor
    here = Path(__file__).resolve().parent
    if not os.environ.get(SHARED_ENV):                          # first call: one record for this process + its services
        fd, shared = tempfile.mkstemp(prefix="golden-spawned-", suffix=".jsonl")
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.writelines(json.dumps(a, ensure_ascii=False) + "\n" for a in SPAWNED)
        os.environ[SHARED_ENV] = shared
        call = rpc.RemoteAdapter._call

        def synced(self, method, args):
            try:
                return call(self, method, args)
            finally:
                sync()
        rpc.RemoteAdapter._call = synced

    def command(name, port):
        ALLOWED_PORTS.add(port)
        return [sys.executable, str(here / "golden_service.py"), str(here), name, str(port), str(channels.DIR),
                str(channels.CONFIG)]
    gateway = [n for n in names if n in ("edge", "orchestrator")]
    if gateway:
        os.environ[rpc.SELF_ENV] = ",".join(gateway)            # here they stay in-process
    from libs.common import ports
    sup = Supervisor([n for n in names if n not in gateway], log=lambda job, msg: None, command=command,
                     popen=RealPopen, on_death=lambda name: ports.orchestrator().gpu_release_caller(name))
    for name in gateway:
        module, _, proto = ports.PROTOCOLS[name].partition(":")
        import importlib
        from services.edge.supervisor import free_port
        port = free_port()
        ALLOWED_PORTS.add(port)                                 # before host() checks /healthz (the guard refuses the rest)
        sup.host(name, ports.get(name), getattr(importlib.import_module(module), proto), port=port)
    failed = sup.start()
    if failed:
        sup.stop()
        raise RuntimeError(f"golden: service(s) {failed} did not start")
    _SERVICES.append(sup)
    if len(_SERVICES) == 1:
        atexit.register(lambda: [s.stop() for s in list(_SERVICES)])
    return sup


# This repo only: not the engine / models the studio owner saved on Trạng thái → Engine & model (config/studio.yaml
# creative: engine, model, stages, fallback_models — 2026-12-10: "local · qwen3:14b" sent the golden's
# fake LLM calls to a real model and changed every planned engine). Imported before the app, so every
# `from libs.contracts.studio_config import config` gets this one. The source has no such module: its config is the
# sandbox's own, with no owner choice.
try:
    from libs.contracts import studio_config as _studio_config
except ImportError:
    _studio_config = None
if _studio_config is not None:
    _real_config = _studio_config.config

    def _config_without_owner_engine() -> dict:
        cfg = _real_config()
        c = {**(cfg.get("creative") or {}), "engine": "", "claude_model": "", "model": "", "stages": {}, "fallback_models": []}
        return {**cfg, "creative": c}
    _studio_config.config = _config_without_owner_engine
