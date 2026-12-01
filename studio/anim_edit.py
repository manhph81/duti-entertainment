"""Shim (ADR-0016): `python -m studio.anim_edit` runs `python -m services.media.anim_edit`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.media.anim_edit", run_name="__main__", alter_sys=True)
