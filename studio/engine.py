"""Shim (ADR-0016): `python -m studio.engine` runs `python -m services.creative.engine`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.creative.engine", run_name="__main__", alter_sys=True)
