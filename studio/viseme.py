"""Shim (ADR-0016): `python -m studio.viseme` runs `python -m services.media.viseme`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.media.viseme", run_name="__main__", alter_sys=True)
