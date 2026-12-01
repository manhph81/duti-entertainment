"""Shim (ADR-0016): `python -m studio.checkpoint` runs `python -m services.orchestrator.checkpoint`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.orchestrator.checkpoint", run_name="__main__", alter_sys=True)
