"""Shim (ADR-0016): `python -m studio.puppet_kit` runs `python -m services.media.puppet_kit`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.media.puppet_kit", run_name="__main__", alter_sys=True)
