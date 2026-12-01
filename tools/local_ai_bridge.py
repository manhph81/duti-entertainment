"""Bridge for the compose stack to the AI local of this machine (ADR-0041), WSL / Linux Docker only.

local-ai-agent (:8888) and Ollama (:11434) listen on 127.0.0.1 of the machine, which no container reaches. This process
runs in the host's network (compose.localai.yaml, service local-ai-bridge, network_mode: host) and listens on the IP
of the Docker bridge only (docker0 = what `host.docker.internal: host-gateway` points to) — never 0.0.0.0, so nothing
opens to the LAN — and forwards each connection to the same port on 127.0.0.1.

  python tools/local_ai_bridge.py [--iface docker0] [--bind 172.17.0.1] [--ports 8888,11434]
"""

from __future__ import annotations

import argparse
import asyncio
import fcntl
import ipaddress
import os
import socket
import struct
import sys

SIOCGIFADDR = 0x8915


def iface_ip(name: str) -> str:
    """IPv4 address of a network interface (Linux)."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        packed = fcntl.ioctl(s.fileno(), SIOCGIFADDR, struct.pack("256s", name[:15].encode()))
    return socket.inet_ntoa(packed[20:24])


def check_bind(ip: str) -> str:
    """Only a private, specific address: never all interfaces, never a public IP."""
    addr = ipaddress.ip_address(ip)
    if addr.is_unspecified or not addr.is_private or addr.is_loopback:
        raise ValueError(f"không nghe ở {ip}: chỉ IP riêng của cầu Docker (vd 172.17.0.1)")
    return ip


def parse_ports(text: str) -> list[int]:
    ports = [int(p) for p in text.replace(" ", "").split(",") if p]
    if not ports or any(not 0 < p < 65536 for p in ports):
        raise ValueError(f"cổng không hợp lệ: {text!r}")
    return ports


async def _pipe(reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
    try:
        while data := await reader.read(65536):
            writer.write(data)
            await writer.drain()
    except (ConnectionError, OSError):
        pass
    finally:
        writer.close()


def _handler(port: int):
    async def handle(c_reader: asyncio.StreamReader, c_writer: asyncio.StreamWriter) -> None:
        try:
            u_reader, u_writer = await asyncio.open_connection("127.0.0.1", port)
        except OSError:
            c_writer.close()                       # local-ai / Ollama not running: the caller sees a closed connection
            return
        await asyncio.gather(_pipe(c_reader, u_writer), _pipe(u_reader, c_writer))
    return handle


async def serve(bind: str, ports: list[int]) -> None:
    servers = [await asyncio.start_server(_handler(p), bind, p) for p in ports]
    print(f"local-ai-bridge: {bind}:{{{','.join(map(str, ports))}}} → 127.0.0.1 (ADR-0041)", flush=True)
    await asyncio.gather(*(s.serve_forever() for s in servers))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--iface", default=os.environ.get("DUTI_BRIDGE_IFACE") or "docker0")
    ap.add_argument("--bind", default=os.environ.get("DUTI_BRIDGE_IP") or "")
    ap.add_argument("--ports", default=os.environ.get("DUTI_BRIDGE_PORTS") or "8888,11434")
    a = ap.parse_args(argv)
    try:
        bind = check_bind(a.bind or iface_ip(a.iface))
        ports = parse_ports(a.ports)
    except (OSError, ValueError) as exc:
        print(f"✘ local-ai-bridge: {exc}", file=sys.stderr)
        return 2
    asyncio.run(serve(bind, ports))
    return 0


if __name__ == "__main__":
    sys.exit(main())
