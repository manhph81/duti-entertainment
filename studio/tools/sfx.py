"""Shim (ADR-0016): `python -m studio.tools.sfx` runs `python -m services.media.sfx`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.media.sfx", run_name="__main__", alter_sys=True)
