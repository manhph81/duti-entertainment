"""Shim (ADR-0016): `python -m studio.public_url` runs `python -m services.edge.public_url`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.edge.public_url", run_name="__main__", alter_sys=True)
