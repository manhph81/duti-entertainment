"""Shim (ADR-0016): `python -m studio.model_fit` runs `python -m services.creative.model_fit`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.creative.model_fit", run_name="__main__", alter_sys=True)
