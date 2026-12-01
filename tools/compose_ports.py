"""Check that every host port of the compose stack is really published (ADR-0015 §2).

Docker can start a container without its host port and say nothing — e.g. WSL2 with `networkingMode=mirrored` when
the port falls in a range Windows reserves (`docker compose port` then prints ":0"). Exit 1 with a fix hint.
"""
from __future__ import annotations

import subprocess
import sys

PORTS = {"temporal": [7233, 8233], "postgres": [5432], "s3": [8333]}
APP_PORTS = {"gateway": [8080, 8081]}
ENV = {("temporal", 7233): "DUTI_TEMPORAL_PORT", ("temporal", 8233): "DUTI_TEMPORAL_UI_PORT",
       ("postgres", 5432): "DUTI_POSTGRES_PORT", ("s3", 8333): "DUTI_S3_PORT",
       ("gateway", 8080): "DUTI_UI_PORT", ("gateway", 8081): "DUTI_PUBLIC_PORT"}


def published(service: str, port: int, run=subprocess.run) -> str | None:
    res = run(["docker", "compose", "port", service, str(port)], capture_output=True, text=True)
    out = res.stdout.strip()
    if res.returncode != 0 or not out or out.endswith(":0"):
        return None
    return out


def main(run=subprocess.run, include_app: bool = False) -> int:
    bad = 0
    checks = dict(PORTS)
    if include_app:
        checks.update(APP_PORTS)
    for service, ports in checks.items():
        for port in ports:
            addr = published(service, port, run)
            if addr:
                print(f"✔ {service}:{port} → {addr}")
            else:
                bad += 1
                print(f"✘ {service}:{port} chưa mở được trên máy — cổng bị chiếm hoặc nằm trong dải Windows giữ "
                      f"(WSL mirrored). Đặt {ENV[(service, port)]}=<cổng khác> trong .env rồi `make compose-up` lại.")
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main(include_app="--app" in sys.argv[1:]))
