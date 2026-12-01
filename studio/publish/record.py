"""Shim (ADR-0016): `python -m studio.publish.record` runs `python -m services.publish.record`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.publish.record", run_name="__main__", alter_sys=True)
