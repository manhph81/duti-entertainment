"""Serve the studio's MCP tools over stdio (ADR-0051).

  uv run --group agent python -m services.bff.mcp            # read tools
  DUTI_MCP_WRITE=1 uv run --group agent python -m services.bff.mcp   # + create / feedback / pause / resume / cancel / stage_run

The agent client (Claude Code via .mcp.json, Codex, …) starts this process; it needs the studio running (./run.sh or
docker compose up) and talks to it on 127.0.0.1 only (DUTI_MCP_API). stdout is the MCP channel: messages go to stderr.
A server, like services/bff/serve.py: not under libs.platform.result.run, which redirects stdout (the protocol).
"""

from __future__ import annotations

import functools
import sys
from typing import Any, Callable

from services.bff.mcp.tools import StudioError, Studio, Tools, api_base, tools_for, write_enabled

INSTRUCTIONS = (
    "Studio video Duti (ADR-0051). Đọc trạng thái job / stage tiếp theo / trace / QA qua các tool này thay vì đọc thẳng "
    "projects/. Không tool nào duyệt, chọn góc, sửa bước, đăng bài hay bật tự duyệt / tự đăng: đó là việc của người trên "
    "app / LINE (AGENTS.md quy tắc 7). Render, tạo ảnh, train, cài model là lệnh chạy lâu: đưa lệnh cho người dùng chạy "
    "(quy tắc 3). Trước khi làm một stage, đọc skill director mà job_next trả về."
)


def _as_tool_error(fn: Callable[..., Any]) -> Callable[..., Any]:
    """StudioError → ToolError: the agent sees the message (an unexpected error would be masked by the SDK)."""
    from mcp.server.mcpserver.exceptions import ToolError

    @functools.wraps(fn)
    def run(*args, **kwargs):
        try:
            return fn(*args, **kwargs)
        except StudioError as exc:
            raise ToolError(str(exc)) from exc
    return run


def build(tools: Tools):
    """The MCPServer with the tools of `tools.write`'s groups (read always, write only when turned on)."""
    from mcp.server.mcpserver import MCPServer
    from mcp_types import ToolAnnotations

    server = MCPServer(name="duti-studio", title="Duti Studio", instructions=INSTRUCTIONS, log_level="WARNING")
    for t in tools_for(tools.write):
        read = t.group == "read"
        server.add_tool(_as_tool_error(getattr(tools, t.name)), name=t.name, description=t.description,
                        annotations=ToolAnnotations(readOnlyHint=read, destructiveHint=False if read else t.name == "job_cancel",
                                                    openWorldHint=False))
    return server


def main() -> int:
    from libs.platform import capabilities
    if not capabilities.enabled("agent.mcp"):                       # layer 5 (ADR-0011): refuse to start, say why
        print(f"[feature_disabled] {capabilities.reason('agent.mcp')}", file=sys.stderr)
        return 2
    try:
        base = api_base()
    except StudioError as exc:
        print(str(exc), file=sys.stderr)
        return 2
    write = write_enabled()
    print(f"duti-studio MCP → {base} · nhóm ghi {'BẬT' if write else 'tắt'} (DUTI_MCP_WRITE=1 để bật)", file=sys.stderr)
    build(Tools(Studio(base), write=write)).run("stdio")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
