"""Shim (ADR-0016): `python -m studio.tools.character_lora` runs `python -m services.media.character_lora`. Only for typed commands, never import it. Removed after PLAN G7."""

import runpy

if __name__ == "__main__":
    runpy.run_module("services.media.character_lora", run_name="__main__", alter_sys=True)
