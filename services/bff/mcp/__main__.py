"""`python -m services.bff.mcp` → the stdio MCP server of services/bff/mcp/serve.py (ADR-0051)."""

from services.bff.mcp.serve import main

raise SystemExit(main())
