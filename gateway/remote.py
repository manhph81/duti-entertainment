"""Shim (ADR-0016): `python -m gateway.remote` runs `python -m services.bff.remote`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.bff.remote", run_name="__main__", alter_sys=True)
