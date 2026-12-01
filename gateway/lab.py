"""Shim (ADR-0016): `python -m gateway.lab` runs `python -m services.creative.lab`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.creative.lab", run_name="__main__", alter_sys=True)
