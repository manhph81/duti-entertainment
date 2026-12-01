"""Shim (ADR-0016): `python -m gateway.agent_work` runs `python -m services.orchestrator.agent_work`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.orchestrator.agent_work", run_name="__main__", alter_sys=True)
