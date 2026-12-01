"""Shim (ADR-0016): `python -m gateway.runner` runs `python -m services.orchestrator.runner`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.orchestrator.runner", run_name="__main__", alter_sys=True)
