"""Shim (ADR-0016): `python -m studio.character` runs `python -m services.media.character`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.media.character", run_name="__main__", alter_sys=True)
