"""Shim (ADR-0016): `python -m studio.tools.qa_animation` runs `python -m services.qa.qa_animation`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.qa.qa_animation", run_name="__main__", alter_sys=True)
