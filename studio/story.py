"""Shim (ADR-0016): `python -m studio.story` runs `python -m services.creative.story`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.creative.story", run_name="__main__", alter_sys=True)
