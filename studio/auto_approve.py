"""Shim (ADR-0016): `python -m studio.auto_approve` runs `python -m services.orchestrator.auto_approve`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.orchestrator.auto_approve", run_name="__main__", alter_sys=True)
