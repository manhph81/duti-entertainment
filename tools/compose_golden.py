"""Smoke and golden verification for the Docker Compose stack (`docker compose up`, PLAN G6.3, ADR-0037).

Usage:
  1. On host (checks published 127.0.0.1 ports and runs the in-container check):
     uv run python tools/compose_golden.py
  2. Inside the `gateway` container (`docker compose exec gateway python tools/compose_golden.py --in-container`):
     verifies Temporal connectivity, all 7 RPC services /healthz, and public port allow-list.
"""
from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import httpx  # noqa: E402

from libs.common import rpc  # noqa: E402
from services.edge.supervisor import healthy_url  # noqa: E402
from services.orchestrator.temporal_worker import server_up, temporal_address  # noqa: E402


def check_in_container() -> int:
    errors: list[str] = []
    if not server_up(wait_s=10.0):
        errors.append(f"Temporal unreachable at {temporal_address()}")
    else:
        print(f"✔ Temporal reachable at {temporal_address()}")

    for svc in sorted(rpc.children()):
        url = rpc.address(svc)
        if not url:
            errors.append(f"{svc}: missing {rpc.url_env(svc)}")
            continue
        if healthy_url(url, timeout_s=5.0):
            print(f"✔ {svc} /healthz ok ({url})")
        else:
            errors.append(f"{svc}: /healthz failed at {url}")

    # Real read-only RPC round-trips across containers (proves DUTI_SERVICE_TOKEN + JSON/Path/dataclass codec)
    from libs.common import ports
    try:
        entries = ports.catalog().learnings_entries()
        score = ports.qa().hook_score("3 lý do bạn ngủ kém mỗi đêm")
        assert isinstance(entries, list) and isinstance(score, dict)
        print(f"✔ RPC roundtrip ok (catalog learnings={len(entries)}, qa hook_score={score.get('score')})")
    except Exception as exc:
        errors.append(f"RPC roundtrip failed: {exc}")

    # Verify edge public port allow-list locally inside container
    pub_port = os.environ.get("DUTI_PUBLIC_PORT", "8081")
    for path, expect in (("/healthz", 200), ("/api/jobs", 404), ("/ui/", 404)):
        try:
            r = httpx.get(f"http://127.0.0.1:{pub_port}{path}", timeout=5.0)
            if r.status_code != expect:
                errors.append(f"public :{pub_port} {path} returned {r.status_code}, expected {expect}")
            else:
                print(f"✔ public :{pub_port} {path} → {r.status_code}")
        except httpx.HTTPError as exc:
            errors.append(f"public :{pub_port} {path} error: {exc}")

    for e in errors:
        print(f"✘ {e}")
    return 1 if errors else 0


def check_from_host() -> int:
    ui_port = os.environ.get("DUTI_UI_PORT", "8080")
    pub_port = os.environ.get("DUTI_PUBLIC_PORT", "8081")
    errors: list[str] = []

    # Wait briefly for gateway lifespan (Temporal + 7 RPC services) right after `docker compose up -d`
    deadline = time.monotonic() + 30.0
    while time.monotonic() < deadline:
        try:
            if httpx.get(f"http://127.0.0.1:{pub_port}/healthz", timeout=2.0).status_code == 200:
                break
        except httpx.HTTPError:
            pass
        time.sleep(0.5)

    for label, url, expected in (
        ("public /healthz", f"http://127.0.0.1:{pub_port}/healthz", {200}),
        ("public /api/jobs (blocked)", f"http://127.0.0.1:{pub_port}/api/jobs", {404}),
        ("public /ui/ (blocked)", f"http://127.0.0.1:{pub_port}/ui/", {404}),
        # 200, not a redirect to /remote/login: the host's browser counts as this machine (ADR-0037, DUTI_LOCAL_CLIENTS)
        ("ui /ui/", f"http://localhost:{ui_port}/ui/", {200}),
        ("ui /api/capabilities", f"http://localhost:{ui_port}/api/capabilities", {200}),
    ):
        try:
            r = httpx.get(url, follow_redirects=False, timeout=5.0)
            if r.status_code not in expected:
                errors.append(f"{label}: HTTP {r.status_code} (expected {sorted(expected)})")
            else:
                print(f"✔ {label} → {r.status_code}")
        except httpx.HTTPError as exc:
            errors.append(f"{label}: {exc}")

    res = subprocess.run(
        ["docker", "compose", "exec", "-T", "gateway", "python", "tools/compose_golden.py", "--in-container"],
        cwd=ROOT,
    )
    if res.returncode != 0:
        errors.append("in-container check failed")

    # Run golden replay inside `test` image or host against compose Temporal
    for e in errors:
        print(f"✘ {e}")
    return 1 if errors else 0


if __name__ == "__main__":
    if "--in-container" in sys.argv[1:]:
        raise SystemExit(check_in_container())
    raise SystemExit(check_from_host())
