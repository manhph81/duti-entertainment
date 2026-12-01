"""Shim (ADR-0016): `python -m studio.versions` runs `python -m services.orchestrator.versions`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.orchestrator.versions", run_name="__main__", alter_sys=True)
