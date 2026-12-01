"""Shim (ADR-0016): `python -m studio.tools.compose` runs `python -m services.media.compose`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.media.compose", run_name="__main__", alter_sys=True)
