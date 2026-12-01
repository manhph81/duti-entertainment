"""Shim (ADR-0016): `python -m studio.series` runs `python -m services.creative.series`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.creative.series", run_name="__main__", alter_sys=True)
