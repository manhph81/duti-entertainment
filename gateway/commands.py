"""Shim (ADR-0016): `python -m gateway.commands` runs `python -m services.notify.commands`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.notify.commands", run_name="__main__", alter_sys=True)
