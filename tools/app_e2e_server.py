"""The gateway for the app's web E2E (Playwright, SPEC P-8, PLAN U5): the REAL bff / edge app, on a throw-away data dir.

    uv run python tools/app_e2e_server.py [--port 8099] [--keep]

What the browser tests talk to (apps/app/playwright.config.ts starts it, waits for /healthz):
  - the Expo web export of apps/app/dist at /ui/ (DUTI_UI_APP=expo) — `make app-web` first, refused otherwise;
  - every /api/* of this repo, unchanged: a test catches an app ↔ API mismatch, which a mocked API would not;
  - data in a temp folder: job 0001 of tests/golden/0001 (done), its own studio.db, music folder, learnings, tokens
    file. This machine's .env is never read (DUTI_DOTENV=0), no LINE token, no Temporal: the orchestrator engine is a
    stub (like tests/conftest.py FakeEngine), so a job the test makes waits in the queue and nothing runs or posts;
  - Ollama / local-ai-agent pointed at a closed port: the status page answers at once with "not reachable".

Read from the repo as they are (never written by the E2E specs): config/, library/, pipelines/, schemas/, skills/.
--keep: leave the temp folder (its path is printed) to look at after a failed run.
"""
from __future__ import annotations

import argparse
import atexit
import os
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DIST = ROOT / "apps" / "app" / "dist"
JOB0001 = ROOT / "tests" / "golden" / "0001"
CLOSED = "http://127.0.0.1:9"                    # discard port: refused at once


def environment(tmp: Path) -> dict[str, str]:
    data = tmp / "projects"
    return {
        "STUDIO_DATA_DIR": str(data), "STUDIO_MUSIC_DIR": str(tmp / "music"), "STUDIO_LEARNINGS": str(tmp / "learnings.md"),
        "DUTI_TOKENS_FILE": str(tmp / "tokens.env"), "DUTI_UI_APP": "expo", "DUTI_DOTENV": "0", "DUTI_TRACE": "0",
        "DUTI_SERVICES_REMOTE": "", "DUTI_TEMPORAL_PORT": "1", "DUTI_PROFILE": "local",
        "STUDIO_UI_TOKEN": "e2e-ui-token", "STUDIO_ALIGN": "0",
        "STUDIO_OLLAMA_URL": CLOSED, "STUDIO_LOCAL_AGENT_URL": CLOSED,
        "LINE_CHANNEL_SECRET": "", "LINE_CHANNEL_ACCESS_TOKEN": "", "LINE_OWNER_USER_ID": "",
    }


def seed(data: Path) -> None:
    """Job 0001 as released (done), the same copy the gateway tests use (tests/orchestrator/test_gateway.py)."""
    data.mkdir(parents=True, exist_ok=True)
    if not (JOB0001 / "render_report.json").is_file():
        raise SystemExit(f"Thiếu {JOB0001} — chạy make port-fixtures trước")
    shutil.copytree(JOB0001, data / "0001", ignore=shutil.ignore_patterns("build", "history"))


class StubEngine:
    """The orchestrator engine of the E2E: starts nothing (tests/conftest.py FakeEngine)."""

    def __init__(self, recover=None):
        self.resumed: list[str] = []

    def stop(self) -> None:
        pass


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--port", type=int, default=8099)
    ap.add_argument("--keep", action="store_true")
    a = ap.parse_args(argv)
    if not (DIST / "index.html").is_file():
        raise SystemExit(f"Không thấy {DIST}/index.html — dựng app trước: make app-web")

    tmp = Path(tempfile.mkdtemp(prefix="duti-e2e-"))
    if a.keep:
        print(f"E2E data: {tmp}", flush=True)
    else:
        atexit.register(shutil.rmtree, tmp, True)
    os.environ.update(environment(tmp))
    for key in [k for k in os.environ if k.startswith("DUTI_SVC_") or k in ("DUTI_SERVICE_TOKEN", "DUTI_SERVICE_SELF",
                                                                             "TEMPORAL_ADDRESS", "DUTI_CONTAINER")]:
        del os.environ[key]
    seed(Path(os.environ["STUDIO_DATA_DIR"]))

    sys.path.insert(0, str(ROOT))
    from services.orchestrator.port import OrchestratorAdapter
    OrchestratorAdapter.engine_start = lambda self, runner, publish=None, recover=None: StubEngine(recover)

    import uvicorn

    from services.edge import app as gateway                 # reads the env above at import (store, token, LINE)
    gateway.store.add("0001", "Ue2e")
    gateway.store.update("0001", state="done")
    uvicorn.run(gateway.app, host="127.0.0.1", port=a.port, log_level="warning")


if __name__ == "__main__":
    main()
