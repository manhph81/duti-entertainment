"""Shim (ADR-0016): `python -m studio.outline_file` runs `python -m services.creative.outline_file`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.creative.outline_file", run_name="__main__", alter_sys=True)
