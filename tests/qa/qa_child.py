"""The qa service process for tests/qa/test_qa_process.py: services.qa.serve, with what tests/conftest.py patches in its
own process applied here too — the channel folder / config, and link checks that never ask a real site (200).

  python tests/qa/qa_child.py --port <p> --channels <dir> --config <studio.yaml>
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    import argparse

    from libs.contracts import channels
    from services.qa import link_check, serve

    ap = argparse.ArgumentParser()
    ap.add_argument("--port", required=True)
    ap.add_argument("--channels", required=True)
    ap.add_argument("--config", required=True)
    a = ap.parse_args()
    channels.DIR, channels.CONFIG = Path(a.channels), Path(a.config)
    link_check._fetch = lambda url, method, timeout: 200
    link_check._online = lambda: True
    serve.main(["--port", a.port])
