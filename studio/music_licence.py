"""Shim (ADR-0016): `python -m studio.music_licence` runs `python -m services.media.music_licence`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.media.music_licence", run_name="__main__", alter_sys=True)
