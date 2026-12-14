"""Install Handson's MCP server into supported AI agents' configs."""

from __future__ import annotations

import json
import shutil
import sys
import tomllib
from pathlib import Path

AGENTS = {
    "claude": {
        "label": "Claude Code",
        "path": lambda: Path.home() / ".claude.json",
        "format": "json_mcp",
    },
    "cursor": {
        "label": "Cursor",
        "path": lambda: Path.home() / ".cursor" / "mcp.json",
        "format": "json_mcp",
    },
    "windsurf": {
        "label": "Windsurf",
        "path": lambda: Path.home() / ".codeium" / "windsurf" / "mcp_config.json",
        "format": "json_mcp",
    },
    "codex": {
        "label": "Codex",
        "path": lambda: Path.home() / ".codex" / "config.toml",
        "format": "toml",
    },
}


def default_command() -> tuple[str, list[str]]:
    """Best command to launch `handson serve` from an agent config."""
    exe = shutil.which("handson")
    if exe:
        return exe, ["serve"]
    return sys.executable, ["-m", "handson", "serve"]


def _server_entry(command: str | None, args: list[str] | None) -> tuple[str, list[str]]:
    if command:
        return command, args or ["serve"]
    return default_command()


def install(agent: str, command: str | None = None, args: list[str] | None = None) -> dict:
    """Write the MCP config for `agent`. Returns a status dict."""
    if agent not in AGENTS:
        raise ValueError(f"Unknown agent '{agent}'. Supported: {', '.join(AGENTS)}")
    spec = AGENTS[agent]
    cmd, cmd_args = _server_entry(command, args)
    path = spec["path"]()

    if spec["format"] == "json_mcp":
        data = {}
        if path.exists():
            try:
                data = json.loads(path.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                data = {}
        servers = data.setdefault("mcpServers", {})
        servers["handson"] = {"command": cmd, "args": cmd_args}
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(data, indent=2), encoding="utf-8")
    else:  # toml (codex)
        path.parent.mkdir(parents=True, exist_ok=True)
        existing = path.read_text(encoding="utf-8") if path.exists() else ""
        # remove a previous handson block if present
        lines = existing.splitlines()
        out, skip = [], False
        for line in lines:
            if line.strip().startswith("["):
                skip = 'mcp_servers.handson' in line
            if not skip:
                out.append(line)
        block = (
            "\n[mcp_servers.handson]\n"
            f'command = "{cmd}"\n'
            f"args = {json.dumps(cmd_args)}\n"
        )
        path.write_text("\n".join(out).rstrip() + "\n" + block, encoding="utf-8")

    return {
        "agent": agent,
        "label": spec["label"],
        "config_path": str(path),
        "command": cmd,
        "args": cmd_args,
    }


def list_agents() -> list[str]:
    return sorted(AGENTS)
