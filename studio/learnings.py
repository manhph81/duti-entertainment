"""Shim (ADR-0016): `python -m studio.learnings` runs `python -m services.catalog.learnings`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.catalog.learnings", run_name="__main__", alter_sys=True)
