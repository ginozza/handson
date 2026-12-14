"""MCP server (stdio) — for agents with MCP support (Claude Code, Codex,
Devin, Cursor, Windsurf, ...)."""

from __future__ import annotations

import base64
import json
import sys

from mcp import types
from mcp.server import Server
from mcp.server.stdio import stdio_server

from handson import __version__, tools

server = Server(f"handson/{__version__}")


@server.list_tools()
async def list_tools() -> list[types.Tool]:
    return [
        types.Tool(
            name=spec.name,
            description=spec.description,
            inputSchema=spec.parameters,
        )
        for spec in tools.TOOLS.values()
    ]


@server.call_tool()
async def call_tool(name: str, arguments: dict | None) -> list[types.ContentBlock]:
    try:
        result = tools.call_tool(name, arguments)
    except Exception as exc:  # surface errors to the agent as tool errors
        return [
            types.TextContent(
                type="text",
                text=json.dumps({"error": str(exc), "tool": name}),
            )
        ]

    contents: list[types.ContentBlock] = [
        types.TextContent(type="text", text=json.dumps(result, ensure_ascii=False))
    ]

    if tools.TOOLS[name].returns_image and isinstance(result, dict) and result.get("path"):
        try:
            with open(result["path"], "rb") as f:
                contents.append(
                    types.ImageContent(
                        type="image",
                        data=base64.b64encode(f.read()).decode("ascii"),
                        mimeType="image/png",
                    )
                )
        except OSError:
            pass

    return contents


async def _run() -> None:
    async with stdio_server() as (read, write):
        await server.run(read, write, server.create_initialization_options())


def main() -> None:
    import asyncio

    try:
        asyncio.run(_run())
    except KeyboardInterrupt:
        sys.exit(0)
