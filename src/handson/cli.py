"""handson CLI — the universal entry point for any agent.

  handson tools                     list available tools
  handson call <tool> [json|k=v..]  invoke a tool, print JSON result
  handson serve                     run the MCP server on stdio
  handson http [--host H --port P]  run the HTTP JSON API
  handson overlay                   run the hexagon-border overlay (auto-started)
  handson batch [json|@file|-]      run a batch of tool calls
  handson install-agent <name>      write MCP config (claude|cursor|windsurf|codex)
"""

from __future__ import annotations

import argparse
import json
import sys

from handson import __version__
from handson import httpd, server, tools


def _parse_call_args(rest: list[str]) -> dict:
    """Accept either a single JSON object or key=value pairs."""
    if not rest:
        return {}
    if len(rest) == 1:
        try:
            parsed = json.loads(rest[0])
            if isinstance(parsed, dict):
                return parsed
        except json.JSONDecodeError:
            pass
    args: dict = {}
    for item in rest:
        if "=" not in item:
            raise SystemExit(f"Invalid argument '{item}'. Use a JSON object or key=value pairs.")
        k, v = item.split("=", 1)
        try:
            args[k] = json.loads(v)
        except json.JSONDecodeError:
            args[k] = v
    return args


def cmd_tools(_: argparse.Namespace) -> int:
    for name, spec in tools.TOOLS.items():
        params = ", ".join(spec.parameters.get("properties", {})) or "-"
        print(f"{name:20} {params:40} {spec.description.splitlines()[0]}")
    return 0


def cmd_call(ns: argparse.Namespace) -> int:
    from handson import state

    state.ensure_overlay()
    try:
        arguments = _parse_call_args(ns.args)
        result = tools.call_tool(ns.tool, arguments)
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1
    print(json.dumps({"ok": True, "tool": ns.tool, "result": result}, ensure_ascii=False))
    return 0


def cmd_serve(_: argparse.Namespace) -> int:
    from handson import state

    state.ensure_overlay()
    server.main()
    return 0


def cmd_http(ns: argparse.Namespace) -> int:
    from handson import state

    state.ensure_overlay()
    httpd.serve(host=ns.host, port=ns.port)
    return 0


def cmd_overlay(_: argparse.Namespace) -> int:
    from handson import overlay

    overlay.main()
    return 0


def cmd_batch(ns: argparse.Namespace) -> int:
    """Run a JSON array of {tool, arguments} calls.

    Input: positional JSON string, @path/to/file.json, or stdin.
    """
    raw = ns.calls
    if raw is None or raw == "-":
        raw = sys.stdin.read()
    elif raw.startswith("@"):
        raw = open(raw[1:], encoding="utf-8").read()
    calls = json.loads(raw)
    if not isinstance(calls, list):
        raise SystemExit("batch input must be a JSON array of {tool, arguments}")
    result = tools.call_tool("run_batch", {"calls": calls})
    print(json.dumps({"ok": True, "result": result}, ensure_ascii=False))
    return 0 if result.get("errors", 0) == 0 else 1


def cmd_install_agent(ns: argparse.Namespace) -> int:
    from handson import agents

    if ns.agent == "list":
        print("\n".join(agents.list_agents()))
        return 0
    try:
        res = agents.install(ns.agent, command=ns.command, args=ns.args)
    except ValueError as exc:
        print(json.dumps({"ok": False, "error": str(exc)}))
        return 1
    print(json.dumps({"ok": True, **res}, ensure_ascii=False))
    return 0


def build_parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="handson",
        description="Give any AI agent hands on your computer (Windows).",
    )
    p.add_argument("--version", action="version", version=f"handson {__version__}")
    sub = p.add_subparsers(dest="command", required=True)

    sub.add_parser("tools", help="List available tools").set_defaults(func=cmd_tools)

    call = sub.add_parser("call", help="Invoke a tool")
    call.add_argument("tool", help="Tool name (see: handson tools)")
    call.add_argument(
        "args",
        nargs="*",
        help='Arguments as a JSON object or key=value pairs, e.g. \'{"x":1,"y":2}\' or x=1 y=2',
    )
    call.set_defaults(func=cmd_call)

    sub.add_parser("serve", help="Run the MCP server (stdio)").set_defaults(func=cmd_serve)

    http = sub.add_parser("http", help="Run the HTTP JSON API")
    http.add_argument("--host", default="127.0.0.1")
    http.add_argument("--port", type=int, default=8770)
    http.set_defaults(func=cmd_http)

    sub.add_parser("overlay", help="Run the hexagon-border overlay (auto-started; for debugging)").set_defaults(func=cmd_overlay)

    batch = sub.add_parser("batch", help="Run a JSON array of tool calls")
    batch.add_argument("calls", nargs="?", default=None,
                       help="JSON array, @file.json, or '-' for stdin")
    batch.set_defaults(func=cmd_batch)

    inst = sub.add_parser("install-agent", help="Write MCP config for an agent (claude|cursor|windsurf|codex|list)")
    inst.add_argument("agent")
    inst.add_argument("--command", default=None, help="Override the handson command")
    inst.add_argument("--args", nargs="*", default=None, help="Override args (default: serve)")
    inst.set_defaults(func=cmd_install_agent)

    return p


def main() -> None:
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(encoding="utf-8", errors="replace")
        except (AttributeError, ValueError):
            pass
    ns = build_parser().parse_args()
    sys.exit(ns.func(ns))


if __name__ == "__main__":
    main()
