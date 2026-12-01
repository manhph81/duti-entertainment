"""Docker healthcheck of one app container (ADR-0037): GET <url> with the service token, exit 0 when it answers 200.

    python tools/compose_health.py http://127.0.0.1:8101/healthz

The RPC services' /healthz needs the token (libs/common/rpc.py); the gateway's /healthz ignores it. Standard library
only + the token reader, so a check costs little every 10 s. Never prints the token.
"""
from __future__ import annotations

import os
import sys
import urllib.request
from pathlib import Path

HEADER = "X-Duti-Service-Token"           # = libs.common.rpc.HEADER (tests/harness/test_compose.py keeps them equal)


def token() -> str:
    val = os.environ.get("DUTI_SERVICE_TOKEN", "")
    path = os.environ.get("DUTI_SERVICE_TOKEN_FILE", "").strip()
    if not val and path:
        try:
            val = Path(path).read_text(encoding="utf-8").strip()
        except OSError:
            val = ""
    return val


def check(url: str, timeout_s: float = 3.0) -> bool:
    if not url.startswith("http://127.0.0.1:"):
        return False                                       # only this container
    req = urllib.request.Request(url, headers={HEADER: token()})
    try:
        with urllib.request.urlopen(req, timeout=timeout_s) as r:
            return r.status == 200
    except OSError:
        return False


if __name__ == "__main__":
    sys.exit(0 if len(sys.argv) == 2 and check(sys.argv[1]) else 1)
