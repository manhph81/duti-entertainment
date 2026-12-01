"""Shim (ADR-0016): `python -m gateway.tasks` runs `python -m services.orchestrator.tasks`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.orchestrator.tasks", run_name="__main__", alter_sys=True)
