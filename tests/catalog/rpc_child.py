"""The catalog service process for tests/catalog/test_rpc_process.py: services.catalog.serve, but with the channel
folder / config the test points at (tests patch libs.contracts.channels in their own process; a child must be told).

  python tests/catalog/rpc_child.py --port <p> --channels <dir> --config <studio.yaml>
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

if __name__ == "__main__":
    import argparse

    from libs.contracts import channels
    from services.catalog import serve

    ap = argparse.ArgumentParser()
    ap.add_argument("--port", required=True)
    ap.add_argument("--channels", required=True)
    ap.add_argument("--config", required=True)
    a = ap.parse_args()
    channels.DIR, channels.CONFIG = Path(a.channels), Path(a.config)
    serve.main(["--port", a.port])
