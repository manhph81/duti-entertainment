"""Shim (ADR-0016): `python -m studio.captions` runs `python -m services.qa.captions`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.qa.captions", run_name="__main__", alter_sys=True)
