"""Shim (ADR-0016): `python -m studio.tools.anim_job` runs `python -m services.media.anim_job`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.media.anim_job", run_name="__main__", alter_sys=True)
