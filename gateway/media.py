"""Shim (ADR-0016): `python -m gateway.media` runs `python -m services.edge.media`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.edge.media", run_name="__main__", alter_sys=True)
