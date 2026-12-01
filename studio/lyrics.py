"""Shim (ADR-0016): `python -m studio.lyrics` runs `python -m services.beat.lyrics`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.beat.lyrics", run_name="__main__", alter_sys=True)
