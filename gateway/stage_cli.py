"""Shim (ADR-0016): `python -m gateway.stage_cli` runs `python -m services.creative.stage_cli`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.creative.stage_cli", run_name="__main__", alter_sys=True)
