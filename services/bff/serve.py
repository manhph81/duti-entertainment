"""Start the gateway on two local ports (scripts/dev.sh):

  uv run python -m services.bff.serve [--port 8080] [--public-port 8081 | --public-port 0]

  :port         web UI + /api + LINE webhook — open http://127.0.0.1:<port>/ui/ on this machine
  :public-port  only LINE webhook, /media, /healthz, TikTok redirect (services/edge/app.py PublicPortOnly) — the one port to
                forward as *Public* in VS Code → Ports. A dev tunnel rewrites Host to localhost, so the UI's local-only
                check cannot tell it from a browser on this machine: the UI must never be on the forwarded port.

One process, one app, one runner: uvicorn serves both sockets (lifespan runs once).
"""

from __future__ import annotations

import argparse
import os
import re
import socket

import uvicorn

from libs.common import ports
from libs.platform import container


HOST = "127.0.0.1"          # the public port (LINE, VS Code forwards it from localhost): never on the LAN
# the UI port: public_url.listen() — 127.0.0.1 by default; 0.0.0.0 (STUDIO_LISTEN / line.listen) opens it to the LAN


def _bind6(port: int) -> socket.socket | None:
    """Also [::1]:port — a forwarder that resolves "localhost" to IPv6 (newer Node / VS Code) still reaches us. Loopback
    only, like HOST. None when this machine has no IPv6 loopback (then 127.0.0.1 is enough)."""
    if not socket.has_ipv6:
        return None
    s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    try:
        s.setsockopt(socket.IPPROTO_IPV6, socket.IPV6_V6ONLY, 1)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        s.bind(("::1", port))
    except OSError:
        s.close()
        return None
    s.set_inheritable(True)
    return s


def _bind(port: int, host: str = HOST) -> socket.socket:
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        s.bind((host, port))
    except OSError as exc:
        s.close()
        raise SystemExit(f"Không mở được cổng {port} ({exc}) — cổng đang bị chiếm? Đổi line.port / line.public_port trong config/studio.yaml")
    s.set_inheritable(True)
    return s


def _public_listen() -> str:
    raw = (os.environ.get("DUTI_PUBLIC_LISTEN") or "").strip()
    return raw if re.fullmatch(r"(?:25[0-5]|2[0-4]\d|1?\d?\d)(?:\.(?:25[0-5]|2[0-4]\d|1?\d?\d)){3}", raw) else HOST


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description="AI Film Studio gateway (UI port + public port)")
    ap.add_argument("--port", type=int, default=ports.edge().public_url_ui_port())
    ap.add_argument("--public-port", type=int, default=ports.edge().public_url_port(), help="0 = no public port")
    ap.add_argument("--hint", action="store_true", help="chỉ in địa chỉ mạng LAN của UI (run.sh), không chạy gateway")
    a = ap.parse_args(argv)
    if a.hint:
        from libs.platform.platform import lan_hint
        print("\n".join(lan_hint(a.port, ports.edge().public_url_listen())))
        return
    if a.public_port and a.public_port == a.port:
        raise SystemExit("line.public_port phải khác line.port (cổng UI không được đưa ra internet)")
    ui_host, pub_host = ports.edge().public_url_listen(), _public_listen()
    socks = []
    for p in [a.port] + ([a.public_port] if a.public_port else []):
        host = ui_host if p == a.port else pub_host
        socks.append(_bind(p, host))
        if host == HOST:
            v6 = _bind6(p)
            if v6:
                socks.append(v6)
    lan = container.lan_port()                     # docker compose (ADR-0045): the LAN port, never "this machine"
    if lan:
        if lan in (a.port, a.public_port):
            raise SystemExit(f"{container.LAN_PORT_ENV}={lan} phải khác cổng UI và cổng public")
        socks.append(_bind(lan, "0.0.0.0"))
        from services.bff import remote
        print(f"ℹ cổng LAN {lan}: mọi trình duyệt vào cổng này phải đăng nhập từ xa (ADR-0045)"
              + ("" if remote.enabled() else " — chưa đặt STUDIO_REMOTE_PASSWORD ≥ 12 ký tự: họ chỉ thấy trang báo đang tắt"),
              flush=True)
    if ui_host != HOST:
        from services.bff import remote
        print(f"⚠ cổng UI {a.port} mở cho mạng LAN ({ui_host}) — máy khác vào bằng IP phải đăng nhập từ xa"
              + ("" if remote.enabled() or remote.test_mode() else " (chưa đặt STUDIO_REMOTE_PASSWORD ≥ 12 ký tự: họ chỉ thấy trang báo đang tắt)"),
              flush=True)
    server = uvicorn.Server(uvicorn.Config("services.edge.app:app", host=HOST, port=a.port))
    server.run(sockets=socks)
    if not server.started:                         # lifespan failed ("Application startup failed"): leave NOW — a
        exit_now(STARTUP_FAILED)                   # worker thread still in a step would keep a portless process alive


STARTUP_FAILED = 3                                 # uvicorn's own code for it


def exit_now(code: int) -> None:
    """Docker's restart policy (and ./run.sh) only see a process that ends: no waiting on leftover threads."""
    import sys
    sys.stdout.flush()
    sys.stderr.flush()
    os._exit(code)


if __name__ == "__main__":
    main()
