"""Shim (ADR-0016): `python -m gateway.publish_tick` runs `python -m services.orchestrator.publish_tick`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.orchestrator.publish_tick", run_name="__main__", alter_sys=True)
