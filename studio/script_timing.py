"""Shim (ADR-0016): `python -m studio.script_timing` runs `python -m services.qa.script_timing`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.qa.script_timing", run_name="__main__", alter_sys=True)
