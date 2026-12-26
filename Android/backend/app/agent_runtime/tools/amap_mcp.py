from __future__ import annotations

from typing import Any

from ..amap_mcp import AmapMcpClient
from ._common import ToolResult


class AmapMcpTool:
    """高德官方 MCP Server 工具（内部/联调工具）。

    通过 Streamable HTTP 连接 https://mcp.amap.com/mcp?key=...，
    可调用 15 个官方工具（关键词/周边/详情搜索、地理编码、路线、天气等）。
    """

    name = "amap_mcp_tool"

    def __init__(self) -> None:
        self.client = AmapMcpClient()

    def run(
        self,
        tool_name: str = "",
        arguments: dict[str, Any] | None = None,
    ) -> ToolResult:
        if not tool_name:
            return ToolResult(self.name, False, "缺少 tool_name 参数")
        payload = self.client.call_tool(tool_name, arguments or {})
        if not payload.get("ok"):
            return ToolResult(
                self.name,
                False,
                f"高德 MCP 调用失败：{payload.get('error') or payload.get('text') or '未知错误'}",
                data=payload,
            )
        return ToolResult(
            self.name,
            True,
            str(payload.get("text") or "高德 MCP 已返回结果"),
            data=payload,
            sources=[{"source": "amap_mcp", "type": "mcp", "tool": tool_name}],
        )
