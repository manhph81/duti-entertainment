"""Shim (ADR-0016): `python -m studio.karaoke_score` runs `python -m services.beat.karaoke_score`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.beat.karaoke_score", run_name="__main__", alter_sys=True)
