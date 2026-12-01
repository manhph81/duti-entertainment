"""Shim (ADR-0016): `python -m studio.result` runs `python -m libs.platform.result`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("libs.platform.result", run_name="__main__", alter_sys=True)
