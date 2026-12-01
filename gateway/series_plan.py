"""Shim (ADR-0016): `python -m gateway.series_plan` runs `python -m services.creative.series_plan`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.creative.series_plan", run_name="__main__", alter_sys=True)
