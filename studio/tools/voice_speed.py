"""Shim (ADR-0016): `python -m studio.tools.voice_speed` runs `python -m services.media.voice_speed`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.media.voice_speed", run_name="__main__", alter_sys=True)
