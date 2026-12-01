"""Shim (ADR-0016): `python -m studio.tools.images` runs `python -m services.media.images`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.media.images", run_name="__main__", alter_sys=True)
