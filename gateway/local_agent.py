"""Shim (ADR-0016): `python -m gateway.local_agent` runs `python -m services.creative.local_agent`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.creative.local_agent", run_name="__main__", alter_sys=True)
