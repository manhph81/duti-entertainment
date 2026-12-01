"""Shim (ADR-0016): `python -m studio.schemas` runs `python -m libs.contracts.schemas`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("libs.contracts.schemas", run_name="__main__", alter_sys=True)
