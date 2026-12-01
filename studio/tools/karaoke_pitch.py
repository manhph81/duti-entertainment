"""Shim (ADR-0016): `python -m studio.tools.karaoke_pitch` runs `python -m services.beat.karaoke_pitch`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.beat.karaoke_pitch", run_name="__main__", alter_sys=True)
