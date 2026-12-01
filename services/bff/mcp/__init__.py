"""The studio's MCP server for agents (ADR-0051): `uv run --group agent python -m services.bff.mcp` (stdio only).

tools.py: the tool table + a thin client of the running gateway's /api (no SDK). serve.py: registers them on the
MCP SDK (dependency group `agent`, not in the Docker image) and serves stdio; __main__.py only calls it. What an agent may reach on the bff side:
services/bff/agent_policy.py.
"""
