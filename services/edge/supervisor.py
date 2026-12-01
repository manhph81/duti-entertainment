"""The gateway starts and watches the service processes (ADR-0024 §4): one command for the user stays ./run.sh.

  sup = Supervisor(rpc.remote_services(), log=say)
  sup.start()        # each: python -m services.<name>.serve --port <p> → GET /healthz (≤ 30 s) → env DUTI_SVC_<NAME>_URL
  sup.status()       # {name: {state, pid, port, restarts}} — up | starting | failed
  sup.stop()         # TERM, then KILL after 5 s: no child outlives the gateway (a child also exits if its parent dies)
  sup.host("edge", EdgeAdapter(), EdgePort)   # ADR-0025: a port the gateway serves itself, on an internal socket

A child that dies is started again on the same port (callers keep their URL), at most 3 times in 5 minutes; after that
it stays failed, the log says so, and its callers get ServiceUnavailable (never an in-process fallback: the URL stays
set). The token (env DUTI_SERVICE_TOKEN) is random per gateway start; the gateway's own children inherit it with the URLs.
"""

from __future__ import annotations

import os
import secrets
import socket
import subprocess
import sys
import threading
import time
from collections import deque
from dataclasses import dataclass, field
from typing import Callable, Iterable

from libs.common import rpc
from libs.platform import PROJECT_ROOT


def free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind((rpc.HOST, 0))
        return s.getsockname()[1]


@dataclass
class _Child:
    name: str
    port: int
    proc: subprocess.Popen | None = None
    state: str = "starting"
    restarts: deque = field(default_factory=deque)          # monotonic times of the restarts (window)


class Supervisor:
    def __init__(self, names: Iterable[str], *, log: Callable[[str | None, str], None] | None = None,
                 ready_s: float = 30.0, max_restarts: int = 3, window_s: float = 300.0, poll_s: float = 1.0,
                 python: str | None = None, command: Callable[[str, int], list[str]] | None = None,
                 popen: Callable[..., subprocess.Popen] | None = None,
                 on_death: Callable[[str], None] | None = None):
        self.names = sorted(set(names))
        self.say = log or (lambda job, msg: print(msg, flush=True))
        self.ready_s, self.max_restarts, self.window_s, self.poll_s = ready_s, max_restarts, window_s, poll_s
        self.python = python or sys.executable
        # what runs one service (tests / the golden harness give their own; default: the service's serve module)
        self.command = command or (lambda name, port: [self.python, "-m", f"services.{name}.serve", "--port", str(port)])
        self.popen = popen
        self.on_death = on_death            # name of a child that died: the gateway frees its GPU claim (ADR-0028)
        self.children: dict[str, _Child] = {}
        self._stop = threading.Event()
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._env_set: list[str] = []
        self._hosted: list[tuple[str, object, threading.Thread]] = []      # (name, uvicorn.Server, its thread)

    # ---- lifecycle ----
    def _token(self) -> None:
        if not rpc.service_token():
            self._setenv(rpc.TOKEN_ENV, secrets.token_urlsafe(32))

    def host(self, name: str, adapter: object, proto: type, store=None, port: int | None = None) -> int:
        """Serve a port of THIS process (edge, ADR-0025) on 127.0.0.1:<free port> — never the UI or the public port —
        for the children: env DUTI_SVC_<NAME>_URL. Returns the port."""
        import uvicorn
        self._token()
        port = port or rpc.hosted_port(name) or free_port()
        app = rpc.make_app(name, adapter, proto, store)
        server = uvicorn.Server(uvicorn.Config(app, host=rpc.bind_host(), port=port, log_level="warning", access_log=False))
        server.install_signal_handlers = lambda: None                    # the gateway's own handlers stay
        t = threading.Thread(target=server.run, name=f"rpc-{name}", daemon=True)
        t.start()
        end = time.monotonic() + self.ready_s
        while not healthy(port):
            if time.monotonic() > end or not t.is_alive():
                server.should_exit = True
                raise RuntimeError(f"{name}: RPC nội bộ không trả lời /healthz trên 127.0.0.1:{port} sau {self.ready_s:.0f}s")
            time.sleep(0.05)
        if not os.environ.get(rpc.url_env(name)):
            self._setenv(rpc.url_env(name), f"http://{rpc.HOST}:{port}")
        self._hosted.append((name, server, t))
        return port

    def start(self) -> list[str]:
        """Start every service and wait for it; returns the names that did not become healthy."""
        if not self.names:
            return []
        self._token()
        external = {n: rpc.address(n) for n in self.names if rpc.address(n)}
        local = [n for n in self.names if n not in external]
        failed = []
        for name in local:                          # every URL first: a service may call one started after it
            c = self.children[name] = _Child(name, free_port())
            self._setenv(rpc.url_env(name), f"http://{rpc.HOST}:{c.port}")        # set even if it fails: callers get
        for name in local:                                                         # ServiceUnavailable, not in-process
            if not self._spawn(self.children[name]):
                failed.append(name)
        if external:
            pending = dict(external)
            end = time.monotonic() + self.ready_s
            while pending and time.monotonic() < end and not self._stop.is_set():
                for name in list(pending):
                    if healthy_url(pending[name]):
                        pending.pop(name)
                if pending:
                    time.sleep(0.2)
            failed.extend(sorted(pending))
        if local:
            self._thread = threading.Thread(target=self._watch, name="services-supervisor", daemon=True)
            self._thread.start()
        up_local = [n for n in local if n not in failed]
        if up_local:
            self.say(None, f"service riêng (ADR-0024): {', '.join(up_local)} — " +
                     ", ".join(f"{n} :{self.children[n].port}" for n in up_local))
        up_ext = [n for n in external if n not in failed]
        if up_ext:
            self.say(None, f"service ngoài (compose/hosted): {', '.join(up_ext)}")
        for n in failed:
            self.say(None, f"⚠ service {n} không khởi động được (không có /healthz sau {self.ready_s:.0f}s) — "
                           f"bỏ {n} khỏi config/services.yaml `remote` để chạy trong gateway")
        return failed

    def stop(self) -> None:
        self._stop.set()
        for _name, server, t in self._hosted:
            server.should_exit = True
        for _name, server, t in self._hosted:
            t.join(timeout=5)
        self._hosted.clear()
        if self._thread is not None:
            self._thread.join(timeout=self.poll_s + 5)
        with self._lock:
            procs = [c.proc for c in self.children.values() if c.proc is not None]
        for p in procs:
            if p.poll() is None:
                p.terminate()
        deadline = time.monotonic() + 5
        for p in procs:
            try:
                p.wait(timeout=max(0.1, deadline - time.monotonic()))
            except subprocess.TimeoutExpired:
                p.kill()
                p.wait(timeout=5)
        for key in self._env_set:
            os.environ.pop(key, None)
        self._env_set.clear()

    def status(self) -> dict:
        with self._lock:
            return {n: {"state": c.state, "pid": c.proc.pid if c.proc else None, "port": c.port,
                        "restarts": len(c.restarts)} for n, c in self.children.items()}

    # ---- inside ----
    def _setenv(self, key: str, value: str) -> None:
        os.environ[key] = value
        self._env_set.append(key)

    def _spawn(self, c: _Child) -> bool:
        proc = (self.popen or subprocess.Popen)(self.command(c.name, c.port), cwd=PROJECT_ROOT, env=dict(os.environ))
        with self._lock:
            c.proc, c.state = proc, "starting"
        ok = self._wait_healthy(c, proc)
        with self._lock:
            c.state = "up" if ok else "failed"
        if not ok and proc.poll() is None:
            proc.kill()
            proc.wait(timeout=5)
        return ok

    def _wait_healthy(self, c: _Child, proc: subprocess.Popen) -> bool:
        deadline = time.monotonic() + self.ready_s
        while time.monotonic() < deadline and not self._stop.is_set():
            if proc.poll() is not None:
                return False
            if healthy(c.port):
                return True
            time.sleep(0.1)
        return False

    def _watch(self) -> None:
        while not self._stop.wait(self.poll_s):
            for c in list(self.children.values()):
                if self._stop.is_set():
                    return
                if c.state != "up" or c.proc is None or c.proc.poll() is None:
                    continue
                if self.on_death is not None:
                    try:
                        self.on_death(c.name)
                    except Exception as exc:                    # noqa: BLE001 — the watch goes on
                        self.say(None, f"⚠ service {c.name}: dọn sau khi chết lỗi: {exc}")
                now = time.monotonic()
                while c.restarts and now - c.restarts[0] > self.window_s:
                    c.restarts.popleft()
                if len(c.restarts) >= self.max_restarts:
                    with self._lock:
                        c.state = "failed"
                    self.say(None, f"⚠ service {c.name} chết {self.max_restarts + 1} lần trong "
                                   f"{self.window_s / 60:.0f} phút (mã {c.proc.returncode}) — không bật lại nữa; "
                                   f"xem log rồi chạy lại ./run.sh")
                    continue
                c.restarts.append(now)
                self.say(None, f"↻ service {c.name} chết (mã {c.proc.returncode}) — bật lại "
                               f"({len(c.restarts)}/{self.max_restarts})")
                if not self._spawn(c):
                    self.say(None, f"⚠ service {c.name} không bật lại được")


def healthy_url(url: str, timeout_s: float = 1.0) -> bool:
    import httpx
    try:
        r = httpx.get(f"{url.rstrip('/')}/healthz", headers={rpc.HEADER: rpc.service_token()}, timeout=timeout_s)
        return r.status_code == 200 and r.json().get("ok") is True
    except (httpx.HTTPError, ValueError):
        return False


def healthy(port: int, timeout_s: float = 1.0) -> bool:
    return healthy_url(f"http://{rpc.HOST}:{port}", timeout_s)
