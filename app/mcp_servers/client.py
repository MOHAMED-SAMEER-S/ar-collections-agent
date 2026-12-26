"""Thin sync wrapper the agents use to call MCP tools.

MCP_TRANSPORT=inprocess -> connect to the server objects directly (no network)
MCP_TRANSPORT=http      -> connect to the separately running servers over streamable HTTP
"""
from __future__ import annotations

import asyncio
import json
import threading
from typing import Any

from mcp import Client

from app.config import get_settings


def _target(server: str):
    """Resolve a logical server name. "erp" is whichever accounting backend ERP_BACKEND selects."""
    s = get_settings()
    if server == "erp":
        server = s.erp_backend
    if s.mcp_transport == "http":
        erp = s.erp_mcp_url
        return {"odoo": erp, "zoho": erp, "whatsapp": s.whatsapp_mcp_url, "email": s.email_mcp_url}[server]
    if server == "odoo":
        from app.mcp_servers.odoo_server import server as srv
    elif server == "zoho":
        from app.mcp_servers.zoho_server import server as srv
    elif server == "whatsapp":
        from app.mcp_servers.whatsapp_server import server as srv
    elif server == "email":
        from app.mcp_servers.email_server import server as srv
    else:
        raise ValueError(f"unknown MCP server {server!r}")
    return srv


async def acall_tool(server: str, tool: str, args: dict | None = None) -> dict[str, Any]:
    async with Client(_target(server)) as client:
        result = await client.call_tool(tool, args or {})
    if result.is_error:
        text = " ".join(getattr(c, "text", "") for c in result.content)
        raise RuntimeError(f"MCP {server}.{tool} failed: {text}")
    if result.structured_content:
        sc = result.structured_content
        return sc.get("result", sc) if isinstance(sc, dict) and set(sc) == {"result"} else sc
    text = "".join(getattr(c, "text", "") for c in result.content)
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        return {"text": text}


def call_tool(server: str, tool: str, args: dict | None = None) -> dict[str, Any]:
    """Call from sync code, even when an event loop is already running in this thread."""
    try:
        asyncio.get_running_loop()
    except RuntimeError:
        return asyncio.run(acall_tool(server, tool, args))
    box: dict = {}

    def runner():
        try:
            box["v"] = asyncio.run(acall_tool(server, tool, args))
        except Exception as exc:  # pragma: no cover
            box["e"] = exc

    t = threading.Thread(target=runner)
    t.start()
    t.join()
    if "e" in box:
        raise box["e"]
    return box["v"]


async def alist_tools(server: str) -> list[str]:
    async with Client(_target(server)) as client:
        return [t.name for t in (await client.list_tools()).tools]
