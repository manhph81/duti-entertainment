"""Shim (ADR-0016): `python -m studio.link_check` runs `python -m services.qa.link_check`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.qa.link_check", run_name="__main__", alter_sys=True)
