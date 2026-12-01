"""Temporal dev server of profile `local` (ADR-0001, PLAN G4.1): one native binary, no Docker (AGENTS.md rule 4.7).

  ./scripts/temporal.sh install      download the pinned Temporal CLI into .temporal/bin/ (sha256 checked)
  ./scripts/temporal.sh start        `temporal server start-dev` on 127.0.0.1 (gRPC :7233, UI :8233), db .temporal/dev.db
  ./scripts/temporal.sh status       running? pid, RSS, CPU
  ./scripts/temporal.sh measure 60   RSS / CPU of the server every 5 s for 60 s (JSON)
  ./scripts/temporal.sh stop

Ports from .env: DUTI_TEMPORAL_PORT / DUTI_TEMPORAL_UI_PORT (same names as compose.yaml). Only localhost: the
public port of the studio never forwards to it. The spike that decides ADR-0001 vs plan B: tools/spike/temporal_spike.py.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import socket
import subprocess
import sys
import tarfile
import tempfile
import time
import urllib.request
from pathlib import Path

from libs.platform import PROJECT_ROOT
from libs.platform.platform import release_target

VERSION = "1.10.1"                                    # github.com/temporalio/cli releases, 2026-11-13
SHA256 = {                                            # checksums.txt of that release
    ("darwin", "arm64"): "94f7f982b26438e8abbde6000ba471b694be6a2413b31f6162f87a9f9c48c738",
    ("darwin", "amd64"): "8ec6c513ad2177de4eb15d2cb17a4fe5070e6078afd7f80bdfcc37fae459d3c4",
    ("linux", "amd64"): "4c1500e2ce2d4de136e5fe8852d9b7f82eb62f19b6b383b3e0c040519a9d20b1",
    ("linux", "arm64"): "2f748e9411b37c9cabb57f1f08e37765388c12b5534432c7aea28b593df9145d",
}
URL = "https://github.com/temporalio/cli/releases/download/v{v}/temporal_cli_{v}_{os}_{arch}.tar.gz"

HOME = PROJECT_ROOT / ".temporal"                    # gitignored
BIN = HOME / "bin" / "temporal"
DB = HOME / "dev.db"
LOG = HOME / "server.log"
PID = HOME / "server.pid"


def ports() -> tuple[int, int]:
    return int(os.environ.get("DUTI_TEMPORAL_PORT") or 7233), int(os.environ.get("DUTI_TEMPORAL_UI_PORT") or 8233)


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def extract_binary(archive: Path, dest: Path) -> None:
    """Only the `temporal` file of the archive, never a path that leaves dest's folder."""
    with tarfile.open(archive, "r:gz") as tar:
        member = next((m for m in tar.getmembers() if m.isfile() and Path(m.name).name == "temporal"), None)
        if member is None:
            raise RuntimeError("the archive has no `temporal` binary")
        src = tar.extractfile(member)
        dest.parent.mkdir(parents=True, exist_ok=True)
        tmp = dest.with_name(".temporal.tmp")
        with open(tmp, "wb") as out:
            out.write(src.read())
        tmp.chmod(0o755)
        os.replace(tmp, dest)


def install(force: bool = False) -> Path:
    target = release_target()
    if BIN.is_file() and not force and installed_version() == VERSION:
        return BIN
    url = URL.format(v=VERSION, os=target[0], arch=target[1])
    with tempfile.TemporaryDirectory() as d:
        archive = Path(d) / "temporal.tar.gz"
        print(f"↓ {url}", file=sys.stderr)
        with urllib.request.urlopen(url, timeout=120) as resp, open(archive, "wb") as out:   # noqa: S310 (pinned https URL)
            while chunk := resp.read(1 << 20):
                out.write(chunk)
        got = sha256(archive)
        if got != SHA256[target]:
            raise RuntimeError(f"sha256 mismatch for {url}: {got}")
        extract_binary(archive, BIN)
    return BIN


def installed_version() -> str | None:
    if not BIN.is_file():
        return None
    out = subprocess.run([str(BIN), "--version"], capture_output=True, text=True, timeout=30).stdout
    return next((w.lstrip("v") for w in out.split() if w[:1].isdigit() or w[:2] == "v1"), None)


def _pid() -> int | None:
    try:
        pid = int(PID.read_text().strip())
        os.kill(pid, 0)
        return pid
    except (OSError, ValueError):
        return None


def _port_open(port: int) -> bool:
    with socket.socket() as s:
        s.settimeout(0.5)
        return s.connect_ex(("127.0.0.1", port)) == 0


def start(wait_s: float = 60) -> int:
    pid = _pid()
    if pid:
        return pid
    if not BIN.is_file():
        raise RuntimeError("Temporal CLI chưa có — chạy: ./scripts/temporal.sh install")
    grpc, ui = ports()
    busy = [p for p in (grpc, ui) if _port_open(p)]
    if busy:                                          # e.g. the Temporal of `make compose-up` (Docker) holds 7233 / 8233
        raise RuntimeError(f"cổng {', '.join(map(str, busy))} đang có tiến trình khác dùng (vd Temporal trong Docker: "
                           "`docker compose stop temporal` hoặc `make compose-down`) — hoặc đặt DUTI_TEMPORAL_PORT / "
                           "DUTI_TEMPORAL_UI_PORT khác trong .env")
    HOME.mkdir(parents=True, exist_ok=True)
    log = open(LOG, "ab")
    p = subprocess.Popen([str(BIN), "server", "start-dev", "--ip", "127.0.0.1", "--port", str(grpc), "--ui-port", str(ui),
                          "--db-filename", str(DB), "--log-level", "warn"],
                         stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
    log.close()
    PID.write_text(str(p.pid))
    end = time.monotonic() + wait_s
    while time.monotonic() < end:
        if p.poll() is not None:
            raise RuntimeError(f"temporal server exited ({p.returncode}) — xem {LOG}")
        if _port_open(grpc):
            return p.pid
        time.sleep(0.5)
    raise RuntimeError(f"temporal server not listening on :{grpc} after {wait_s:.0f}s — xem {LOG}")


def stop() -> bool:
    pid = _pid()
    if not pid:
        return False
    os.killpg(pid, signal.SIGTERM)
    for _ in range(40):
        if not _pid():
            break
        time.sleep(0.25)
    PID.unlink(missing_ok=True)
    return True


def cpu_seconds(text: str) -> float:
    """`ps -o time=`: "1-02:03:04" (Linux), "02:03:04", "0:12.34" (macOS) → seconds."""
    text = text.strip()
    days, _, rest = text.rpartition("-") if "-" in text else ("", "", text)
    parts = [float(x) for x in rest.split(":")]
    secs = 0.0
    for p in parts:
        secs = secs * 60 + p
    return secs + (int(days) * 86400 if days else 0)


def sample(pid: int) -> tuple[float, float]:
    """(RSS MB, CPU seconds so far) of a process — POSIX `ps`, same flags on macOS and Linux."""
    out = subprocess.run(["ps", "-o", "rss=", "-o", "time=", "-p", str(pid)], capture_output=True, text=True, timeout=10).stdout
    rss, cpu = out.split()[:2]
    return int(rss) / 1024, cpu_seconds(cpu)


def measure(pid: int, seconds: float = 60, every: float = 5) -> dict:
    """RSS (MB) and CPU % (of one core) of `pid` over `seconds`, sampled every `every` seconds."""
    rss, cpu = [], []
    t0, (_, c0) = time.monotonic(), sample(pid)
    last_t, last_c = t0, c0
    while time.monotonic() - t0 < seconds:
        time.sleep(every)
        now = time.monotonic()
        r, c = sample(pid)
        rss.append(r)
        cpu.append(100 * (c - last_c) / max(1e-6, now - last_t))
        last_t, last_c = now, c
    return {"seconds": round(time.monotonic() - t0, 1), "samples": len(rss),
            "rss_mb_avg": round(sum(rss) / len(rss), 1), "rss_mb_max": round(max(rss), 1),
            "cpu_pct_avg": round(sum(cpu) / len(cpu), 2), "cpu_pct_max": round(max(cpu), 2)}


def status() -> dict:
    pid = _pid()
    out = {"version": installed_version(), "pinned": VERSION, "running": bool(pid), "pid": pid,
           "ports": dict(zip(("grpc", "ui"), ports())), "db": str(DB)}
    if pid:
        out["rss_mb"], _ = sample(pid)
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m services.orchestrator.temporal_dev", description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("install").add_argument("--force", action="store_true")
    sub.add_parser("start")
    sub.add_parser("stop")
    sub.add_parser("status")
    m = sub.add_parser("measure")
    m.add_argument("seconds", nargs="?", type=float, default=60)
    a = ap.parse_args(argv)
    try:
        if a.cmd == "install":
            print(f"✅ Temporal CLI {VERSION} → {install(a.force)}")
        elif a.cmd == "start":
            grpc, ui = ports()
            print(f"✅ temporal server pid {start()} · gRPC 127.0.0.1:{grpc} · UI http://127.0.0.1:{ui}")
        elif a.cmd == "stop":
            print("✅ đã dừng" if stop() else "(không chạy)")
        elif a.cmd == "status":
            print(json.dumps(status(), ensure_ascii=False))
        else:
            pid = _pid()
            if not pid:
                raise RuntimeError("server chưa chạy — ./scripts/temporal.sh start")
            print(json.dumps(measure(pid, a.seconds), ensure_ascii=False))
    except (RuntimeError, OSError) as exc:
        print(f"✘ {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    from libs.platform import result      # one JSON line with --json / STUDIO_RESULT, like every studio tool
    raise SystemExit(result.run("temporal", main))
