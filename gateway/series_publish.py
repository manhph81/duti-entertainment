"""Shim (ADR-0016): `python -m gateway.series_publish` runs `python -m services.orchestrator.series_publish`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.orchestrator.series_publish", run_name="__main__", alter_sys=True)
