"""Shim (ADR-0016): `python -m studio.releases` runs `python -m services.orchestrator.releases`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.orchestrator.releases", run_name="__main__", alter_sys=True)
