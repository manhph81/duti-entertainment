"""Shim (ADR-0016): `python -m studio.channel` runs `python -m services.catalog.channel`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.catalog.channel", run_name="__main__", alter_sys=True)
