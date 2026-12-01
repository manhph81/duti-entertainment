"""Shim (ADR-0016): `python -m studio.tools.align_worker` runs `python -m services.media.align_worker`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.media.align_worker", run_name="__main__", alter_sys=True)
