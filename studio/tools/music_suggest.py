"""Shim (ADR-0016): `python -m studio.tools.music_suggest` runs `python -m services.catalog.music_suggest`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.catalog.music_suggest", run_name="__main__", alter_sys=True)
