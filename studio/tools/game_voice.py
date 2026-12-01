"""Shim (ADR-0016): `python -m studio.tools.game_voice` runs `python -m services.media.game_voice`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.media.game_voice", run_name="__main__", alter_sys=True)
