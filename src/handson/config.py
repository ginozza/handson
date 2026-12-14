"""Configuration loaded from ~/.handson/config.json (or HANDSON_STATE_DIR).

Supported keys:
  allowed_tools   list[str]  - if set, ONLY these tools may run (allowlist)
  denied_tools    list[str]  - tools that always raise PermissionError
  dangerous_tools list[str]  - tools requiring "confirm": true in arguments
  http_token      str        - bearer token required by the HTTP API
  audit_log       bool       - write audit.jsonl (default true)
"""

from __future__ import annotations

import json
import os
import time
from pathlib import Path
from typing import Any

from handson import state

DEFAULT_DANGEROUS = ["close_window"]

_cache: dict[str, Any] = {"mtime": 0.0, "data": {}}


def config_path() -> Path:
    return state.state_dir() / "config.json"


def load() -> dict[str, Any]:
    """Load config, re-reading when the file changes."""
    p = config_path()
    try:
        mtime = p.stat().st_mtime
    except OSError:
        mtime = 0.0
    if mtime != _cache["mtime"]:
        data: dict[str, Any] = {}
        if mtime:
            try:
                data = json.loads(p.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                data = {}
        _cache["mtime"] = mtime
        _cache["data"] = data if isinstance(data, dict) else {}
    return _cache["data"]


def save(data: dict[str, Any]) -> None:
    p = config_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(json.dumps(data, indent=2), encoding="utf-8")
    _cache["mtime"] = 0.0  # force reload


def allowed_tools() -> list[str] | None:
    v = load().get("allowed_tools")
    return list(v) if isinstance(v, list) else None


def denied_tools() -> set[str]:
    v = load().get("denied_tools")
    return set(v) if isinstance(v, list) else set()


def dangerous_tools() -> set[str]:
    v = load().get("dangerous_tools")
    if isinstance(v, list):
        return set(v)
    return set(DEFAULT_DANGEROUS)


def http_token() -> str | None:
    env = os.environ.get("HANDSON_HTTP_TOKEN")
    if env:
        return env
    v = load().get("http_token")
    return v if isinstance(v, str) and v else None


def audit_enabled() -> bool:
    return bool(load().get("audit_log", True))


def check_tool_permission(name: str) -> None:
    """Raise PermissionError if the tool is denied or not allowlisted."""
    allowed = allowed_tools()
    if allowed is not None and name not in allowed:
        raise PermissionError(
            f"Tool '{name}' is not in allowed_tools. Allowed: {', '.join(allowed)}"
        )
    if name in denied_tools():
        raise PermissionError(f"Tool '{name}' is denied by config (denied_tools)")


_DESTRUCTIVE_PATTERNS = (
    "rm -rf", "rm -fr", "del /s", "del /q", "format ", "mkfs", "shutdown",
    "restart-computer", "stop-computer", "remove-item -recurse", "rd /s",
    "cipher /w", "diskpart",
)


def is_destructive_command(command: str) -> bool:
    low = command.lower()
    return any(p in low for p in _DESTRUCTIVE_PATTERNS)


def needs_confirmation(name: str, arguments: dict[str, Any]) -> bool:
    """True when the call must include {"confirm": true}."""
    if arguments.get("confirm") is True:
        return False
    if name in dangerous_tools():
        return True
    if name == "run_command":
        cmd = str(arguments.get("command", ""))
        return is_destructive_command(cmd)
    return False


def audit_path() -> Path:
    return state.state_dir() / "audit.jsonl"


def audit_log(name: str, arguments: dict[str, Any], result: Any, error: str | None,
              duration: float) -> None:
    if not audit_enabled():
        return
    try:
        args_repr = repr(arguments)[:500]
        if error:
            res_repr = {"error": error[:300]}
        else:
            res_repr = {"type": type(result).__name__}
            if isinstance(result, dict):
                res_repr["keys"] = list(result)[:20]
            elif isinstance(result, list):
                res_repr["len"] = len(result)
        entry = {
            "ts": time.time(),
            "iso": time.strftime("%Y-%m-%dT%H:%M:%S"),
            "tool": name,
            "args": args_repr,
            "result": res_repr,
            "duration_s": round(duration, 3),
        }
        with open(audit_path(), "a", encoding="utf-8") as f:
            f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    except OSError:
        pass
