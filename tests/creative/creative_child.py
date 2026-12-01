"""The creative service process for tests/creative/test_creative_process.py: services.creative.serve with the test's
channel folder / config, and a model that never leaves the machine — fake_complete_one answers with what it was asked
(model, job, stage of the call context); the model "overloaded" fails with a 503 another model may not have.

  python tests/creative/creative_child.py --port <p> --channels <dir> --config <studio.yaml>
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))


def fake_complete_one(prompt: str, timeout_s: int, model: str, ctx: dict) -> dict:
    if model == "overloaded":
        return {"ok": False, "error_kind": "overloaded", "error": "503 model overloaded", "model": model}
    return {"ok": True, "model": model,
            "text": f"{model} · {ctx.get('job')}/{ctx.get('stage')} · {len(prompt)} · {timeout_s}"}


if __name__ == "__main__":
    import argparse

    from libs.contracts import channels
    from services.creative import local_agent, serve

    ap = argparse.ArgumentParser()
    for a in ("--port", "--channels", "--config"):
        ap.add_argument(a, required=True)
    a = ap.parse_args()
    channels.DIR, channels.CONFIG = Path(a.channels), Path(a.config)
    local_agent._complete_one = fake_complete_one
    serve.main(["--port", a.port])
