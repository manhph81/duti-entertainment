"""Shim (ADR-0016): `python -m studio.tools.smoke` runs `python -m services.media.smoke`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.media.smoke", run_name="__main__", alter_sys=True)
