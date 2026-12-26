from __future__ import annotations

import asyncio
import logging
import os
from pathlib import Path
from typing import Any

from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

logger = logging.getLogger("sightsage.agent.mcp")


def _read_local_property(key: str) -> str:
    path = Path(__file__).resolve().parents[4] / "local.properties"
    try:
        for line in path.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith(key + "="):
                return line.split("=", 1)[1].strip()
    except OSError:
        pass
    return ""


class AmapMcpClient:
    """高德官方 MCP Server（Streamable HTTP）客户端。

    使用官方地址 https://mcp.amap.com/mcp?key=<key>，提供工具发现与调用。
    同步封装，供 Tool-Use Agent 的线程池工具执行器调用。
    """

    def __init__(self) -> None:
        key = (
            os.getenv("AMAP_MCP_KEY")
            or _read_local_property("AMAP_MCP_KEY")
            or os.getenv("AMAP_WEB_KEY")
            or _read_local_property("AMAP_WEB_KEY")
        ).strip()
        self.url = (
            os.getenv("AMAP_MCP_URL")
            or (f"https://mcp.amap.com/mcp?key={key}" if key else "")
        ).strip()
        self.enabled = bool(self.url)
        self.last_error = ""
        self._tools: list[str] = []

    async def _list_tools_async(self) -> list[str]:
        async with streamable_http_client(self.url) as streams:
            read, write = streams[0], streams[1]
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.list_tools()
                return [tool.name for tool in result.tools]

    def list_tools(self, timeout: float = 10.0) -> list[str]:
        if not self.enabled:
            return []
        try:
            tools = asyncio.run(asyncio.wait_for(self._list_tools_async(), timeout))
            self._tools = tools
            self.last_error = ""
            return tools
        except Exception as exc:  # noqa: BLE001
            self.last_error = f"{type(exc).__name__}: {exc}"
            logger.warning("amap mcp list_tools failed: %s", self.last_error)
            return []

    async def _call_tool_async(
        self, name: str, arguments: dict[str, Any]
    ) -> dict[str, Any]:
        async with streamable_http_client(self.url) as streams:
            read, write = streams[0], streams[1]
            async with ClientSession(read, write) as session:
                await session.initialize()
                result = await session.call_tool(name, arguments)
                texts: list[str] = []
                for item in getattr(result, "content", []) or []:
                    text = getattr(item, "text", None)
                    if text:
                        texts.append(str(text))
                return {
                    "ok": not bool(getattr(result, "isError", False)),
                    "text": "\n".join(texts).strip(),
                }

    def call_tool(
        self,
        name: str,
        arguments: dict[str, Any] | None = None,
        timeout: float = 12.0,
    ) -> dict[str, Any]:
        if not self.enabled:
            return {"ok": False, "error": "AMAP_MCP_KEY 未配置"}
        try:
            result = asyncio.run(
                asyncio.wait_for(self._call_tool_async(name, arguments or {}), timeout)
            )
            self.last_error = "" if result.get("ok") else str(result.get("text") or "MCP 返回错误")
            logger.info("amap mcp call tool=%s ok=%s", name, result.get("ok"))
            return result
        except Exception as exc:  # noqa: BLE001
            self.last_error = f"{type(exc).__name__}: {exc}"
            logger.warning("amap mcp call tool=%s failed: %s", name, self.last_error)
            return {"ok": False, "error": self.last_error}

    def status_payload(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "active": self.enabled and not self.last_error,
            "mode": "streamable_http",
            "tools": len(self._tools),
            "last_error": self.last_error,
        }
