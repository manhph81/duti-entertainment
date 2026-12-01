"""Shim (ADR-0016): `python -m studio.tools.video_qa` runs `python -m services.qa.video_qa`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.qa.video_qa", run_name="__main__", alter_sys=True)
