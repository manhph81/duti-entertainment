"""Shim (ADR-0016): `python -m studio.orphans` runs `python -m services.orchestrator.orphans`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.orchestrator.orphans", run_name="__main__", alter_sys=True)
