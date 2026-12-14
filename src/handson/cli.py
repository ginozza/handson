"""handson CLI — the universal entry point for any agent.

  handson tools                     list available tools
  handson call <tool> [json|k=v..]  invoke a tool, print JSON result
  handson serve                     run the MCP server on stdio
  handson http [--host H --port P]  run the HTTP JSON API
  handson overlay                   run the hexagon-border overlay (auto-started)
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

    return p


def main() -> None:
    ns = build_parser().parse_args()
    sys.exit(ns.func(ns))


if __name__ == "__main__":
    main()
