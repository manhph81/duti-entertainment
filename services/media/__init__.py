"""Asset tools. Each module is runnable: `python -m services.media.<name> <job_id>`.

Heavy model libraries are not project dependencies; scripts/assets.sh runs each tool
with `uv run --with <lib>` so their dependencies stay isolated.
"""
