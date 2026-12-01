"""Shim (ADR-0016): `python -m studio.publish.facebook` runs `python -m services.publish.facebook`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.publish.facebook", run_name="__main__", alter_sys=True)
