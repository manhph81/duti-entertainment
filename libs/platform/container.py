"""Running inside a container (ADR-0037): which client addresses count as "this machine".

`docker compose up` publishes the gateway's ports on the host's 127.0.0.1 only. A browser on the host then reaches the
container through Docker's port forwarding, so the gateway sees the address of the network's gateway (Linux / WSL2
Docker Engine: the bridge gateway, e.g. 172.18.0.1) — or 192.168.65.1 on Docker Desktop — never 127.0.0.1.

DUTI_LOCAL_CLIENTS (set only by compose.yaml for the gateway) lists the extra addresses to trust, separated by commas or
spaces; the word `gateway` means the default route's gateway of this container (read from /proc/net/route). Unset =
nothing extra (the native profile, ./run.sh). Other containers of the stack connect from their own address, never the
gateway's, so they stay outside.
"""
from __future__ import annotations

import functools
import ipaddress
import os
import re
from pathlib import Path

ENV = "DUTI_LOCAL_CLIENTS"
ROUTE_FILE = Path("/proc/net/route")


def default_gateway(route_file: Path = ROUTE_FILE) -> str | None:
    """IPv4 gateway of the default route (Linux /proc/net/route, little-endian hex); None when there is none."""
    try:
        lines = route_file.read_text(encoding="ascii").splitlines()[1:]
    except OSError:
        return None
    for line in lines:
        cols = line.split()
        if len(cols) >= 3 and cols[1] == "00000000" and re.fullmatch(r"[0-9A-Fa-f]{8}", cols[2]):
            raw = int(cols[2], 16)
            if raw:
                return str(ipaddress.IPv4Address(raw.to_bytes(4, "little")))
    return None


def parse_clients(raw: str, route_file: Path = ROUTE_FILE) -> frozenset[str]:
    out: set[str] = set()
    for tok in re.split(r"[,\s]+", raw.strip()):
        if not tok:
            continue
        if tok.lower() == "gateway":
            gw = default_gateway(route_file)
            if gw:
                out.add(gw)
            continue
        try:
            ip = ipaddress.ip_address(tok)
        except ValueError:
            continue                                   # a typo never widens the list
        if not ip.is_unspecified:
            out.add(str(ip))
    return frozenset(out)


@functools.lru_cache(maxsize=4)
def _cached(raw: str) -> frozenset[str]:
    return parse_clients(raw)


def local_clients() -> frozenset[str]:
    """Extra client addresses that count as this machine (empty unless DUTI_LOCAL_CLIENTS is set)."""
    raw = (os.environ.get(ENV) or "").strip()
    return _cached(raw) if raw else frozenset()


# ---------------------------------------------------------------- `uv run …` where uv is not installed
# The image runs the app with its own Python (Dockerfile `runtime`: no uv). A tool line written for the native studio
# (`uv run python -m services.media.anim_job compose 0008`) then runs as `<this python> -m …` — same code, same deps
# (`--with` extras are native-only models, kept behind their capability).
UV_OPTS_WITH_VALUE = {"--with", "--python", "--project", "--group", "--extra", "--directory", "--env-file", "-p"}


def without_uv(args: list[str], python: str, has_uv: bool) -> list[str]:
    """args unchanged when uv exists or args is not `uv run …`; else the command without uv, `python` = this one."""
    if has_uv or args[:2] != ["uv", "run"]:
        return list(args)
    rest = list(args[2:])
    while rest and rest[0].startswith("-"):
        opt = rest.pop(0)
        if opt in UV_OPTS_WITH_VALUE and rest and "=" not in opt:
            rest.pop(0)
    if rest and rest[0] in ("python", "python3"):
        rest[0] = python
    return rest


IN_CONTAINER_ENV = "DUTI_CONTAINER"          # set by the Dockerfile (every image stage), never by .env


def in_container() -> bool:
    """This process runs in the studio's Docker image (ADR-0044): machine tasks report on the container, not the host."""
    return os.environ.get(IN_CONTAINER_ENV) == "1"


LAN_PORT_ENV = "DUTI_LAN_LISTEN_PORT"         # set by compose.yaml for the gateway only (ADR-0045)


def lan_port() -> int:
    """The gateway's LAN port inside the container (ADR-0045): every request on it is another machine — it never gets
    the trust of DUTI_LOCAL_CLIENTS, whatever address Docker's NAT shows. 0 = no LAN port (native, hosted)."""
    raw = (os.environ.get(LAN_PORT_ENV) or "").strip()
    return int(raw) if raw.isdigit() and 0 < int(raw) < 65536 else 0


def on_lan_port(scope: dict) -> bool:
    """The request came in on the LAN port (scope["server"] = the socket that accepted it)."""
    p = lan_port()
    server = scope.get("server") or ()
    return bool(p) and len(server) >= 2 and server[1] == p
