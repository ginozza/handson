<div align="center">

<img src="src/handson/assets/handson-cloud.svg" alt="Handson Cloud Icon" width="112" />

# Handson

**Give any AI agent hands on your computer.**

A local bridge that lets *any* agent — Claude Code, Codex, Devin, Cursor,
Windsurf, or a tiny script with nothing but `curl` — see the screen, move the
mouse, type on the keyboard, manage windows and run commands on **Windows**.

[![Python](https://img.shields.io/badge/python-3.11%2B-blue)](pyproject.toml)
[![Platform](https://img.shields.io/badge/platform-Windows%2010%2F11-0078D6?logo=windows&logoColor=white)](#)
[![MCP](https://img.shields.io/badge/MCP-compatible-purple)](#mcp-server-for-capable-agents)
[![License](https://img.shields.io/badge/license-MIT-green)](LICENSE)

![Handson demo](demo.gif)

<sub>A real recording: an agent opens Notepad, centers it on the desktop and types a message — using only Handson tool calls.</sub>

</div>

---

## Why Handson?

Most coding agents can read and write files, but they can't *see* or *touch*
your desktop. GUI-only tasks — clicking through an installer, testing a native
app, automating a legacy tool, filling a web form — are out of reach.

Handson closes that gap with three interchangeable surfaces:

| Surface | Who it's for |
|---|---|
| **MCP server** (stdio) | Agents with MCP support: Claude Code, Codex, Devin, Cursor, Windsurf… |
| **CLI** (`handson call …`) | Agents that can only run shell commands |
| **HTTP API** (`handson http`) | Lightweight agents that can only make HTTP requests — even `curl` |

All three are powered by the same tool registry, so behavior is identical
everywhere.

## Control indicator

Whenever an agent is driving the machine through Handson, a **cloud
icon with a hand** appears on the right side of the screen — similar to
Skype's cloud design but with a hand symbol representing Handson. The
cloud pulses with a brighter blue when active and fades when idle. It's
draggable so you can reposition it. The overlay is always-on-top, shows
the current action (`handson: <tool>`) and plays a soft chime when taking
control.

Four alternative indicators are kept in the code but hidden by default —
re-enable with `HANDSON_GRADIENT=1` (full-screen blue-purple gradient),
`HANDSON_BLOB=1` (traveling blue oval), `HANDSON_HEXAGONS=1` (green
honeycomb border with illumination wave), or `HANDSON_ORBIT=1` (orbiting
arc at bottom-center).

The overlay runs as a detached background process (`handson overlay`) that is
auto-started by `handson call`, `handson serve` and `handson http`. Disable it
with `HANDSON_OVERLAY=0`.

## Install

Requires [uv](https://docs.astral.sh/uv/) (or plain `pip`) and Windows 10/11.

```bash
git clone https://github.com/ginozza/handson.git
cd handson
uv sync
```

That creates a ready-to-use `handson` command inside the project venv:

```bash
uv run handson --version
uv run handson tools
```

To get a global `handson` command:

```bash
uv tool install .
```

## Quick start

### 1. MCP server — for agents with MCP support

Add Handson to your agent's MCP configuration:

**Claude Code**

```bash
claude mcp add handson -- uv run --directory /path/to/handson handson serve
```

**Cursor / Windsurf / Devin** — `mcp.json`:

```json
{
  "mcpServers": {
    "handson": {
      "command": "uv",
      "args": ["run", "--directory", "C:/path/to/handson", "handson", "serve"]
    }
  }
}
```

**Codex** — `~/.codex/config.toml`:

```toml
[mcp_servers.handson]
command = "uv"
args = ["run", "--directory", "C:/path/to/handson", "handson", "serve"]
```

The agent then gets 32 tools (`screenshot`, `screen_text`, `mouse_click`,
`type_text`, `run_command`, `wait_for`, …). Screenshots are returned
**inline as images**, so vision-capable agents can see the desktop
directly — and lightweight agents can use `screen_text` (OCR) instead.

### 2. CLI — for agents that can run shell commands

```bash
uv run handson call system_info
uv run handson call screenshot
# -> {"ok": true, "result": {"path": "C:\\...\\shot-1719....png", ...}}

uv run handson call launch_app command=notepad.exe wait_seconds=2
uv run handson call focus_window title=Notepad
uv run handson call type_text text="Hello from an agent!"
uv run handson call press_key key=enter
```

Arguments accept either a JSON object or `key=value` pairs
(JSON values are parsed: `clicks=2`, `region=[0,0,800,600]`).

### 3. HTTP API — for agents that can only do HTTP

```bash
uv run handson http            # listens on http://127.0.0.1:8770
```

```bash
curl http://127.0.0.1:8770/health
curl "http://127.0.0.1:8770/call?tool=screen_size"
curl -X POST http://127.0.0.1:8770/call \
  -H "Content-Type: application/json" \
  -d '{"tool": "clipboard_get"}'
curl http://127.0.0.1:8770/tools    # full JSON schemas
```

Bind to another interface with `--host` if the agent runs on a different
machine (see [Security](#security)).

## Tools

<details>
<summary><b>Screen</b></summary>

| Tool | Description |
|---|---|
| `screenshot` | Capture screen or `region=[x,y,w,h]` → PNG file (+ inline image over MCP) |
| `screen_size` | Virtual screen size across all monitors |
| `screen_text` | OCR the screen/region → all visible text with positions (offline, no vision model needed) |
| `find_on_screen` | Locate text via OCR → click-ready `{x, y}` coordinates |
| `screen_diff` | Compare two screenshots → change ratio + bounding box |

</details>

<details>
<summary><b>Mouse</b></summary>

| Tool | Description |
|---|---|
| `mouse_position` | Current cursor `{x, y}` |
| `mouse_move` | Move to `(x, y)` with duration |
| `mouse_click` | Click (button, clicks, optional x/y) |
| `mouse_double_click` / `mouse_right_click` | Convenience clicks |
| `mouse_drag` | Drag from → to |
| `scroll` | Wheel scroll (positive = up) |

</details>

<details>
<summary><b>Keyboard</b></summary>

| Tool | Description |
|---|---|
| `type_text` | Type a string at current focus |
| `paste_text` | Insert any Unicode text (accents, emoji, CJK) via clipboard + Ctrl+V |
| `press_key` | Single key: `enter`, `tab`, `f5`, `up`… |
| `hotkey` | Combination: `["ctrl","c"]`, `["alt","f4"]`… |
| `focus_step` | Tab / Shift+Tab navigation between UI controls |

</details>

<details>
<summary><b>Windows</b></summary>

| Tool | Description |
|---|---|
| `list_windows` | All visible windows with bounds |
| `active_window` | Focused window info |
| `focus_window` | Bring window to front by title (partial match) |
| `window_bounds` | Title + bounds of a window |
| `set_window_bounds` | Move and resize a window |
| `close_window` | Close a window by title |

</details>

<details>
<summary><b>Shell, apps & misc</b></summary>

| Tool | Description |
|---|---|
| `run_command` | `cmd /c` or `powershell -NoProfile -Command`, timeout, cwd |
| `launch_app` | Start a program in the background |
| `clipboard_get` / `clipboard_set` | Read/write clipboard text |
| `wait_for` | Block until a window appears/disappears, text shows (OCR), or a file exists |
| `control_status` | Is Handson in control right now? Overlay state + current action |
| `run_batch` | Run up to 50 tool calls in one request |
| `system_info` | OS, Python, screen, cursor |
| `wait` | Sleep (≤ 300 s) between UI steps |

</details>

## Recommended agent workflow

1. `system_info` / `screen_size` — know the canvas.
2. `screenshot` — look before you act.
3. `launch_app` / `focus_window` / `list_windows` — get to the right app.
4. `mouse_*`, `type_text`, `press_key`, `hotkey` — interact.
5. `screenshot` again — verify. Repeat.

Small `wait` calls (0.3–1 s) after window switches make GUI automation far
more reliable. For non-vision agents prefer `screen_text` / `find_on_screen`
(OCR) over screenshots — it is much cheaper in tokens.

## Batch calls

```bash
# CLI: JSON array, @file.json, or stdin
echo '[{"tool":"screen_size","arguments":{}},{"tool":"mouse_position","arguments":{}}]' | handson batch -

# Or the run_batch tool over MCP/HTTP — up to 50 calls per request,
# errors are collected per call and execution continues.
```

## Agent onboarding

```bash
handson install-agent claude     # ~/.claude.json
handson install-agent cursor     # ~/.cursor/mcp.json
handson install-agent windsurf   # ~/.codeium/windsurf/mcp_config.json
handson install-agent codex      # ~/.codex/config.toml
handson install-agent list
```

## Configuration

Environment variables:

| Env var | Default | Purpose |
|---|---|---|
| `HANDSON_SHOTS_DIR` | `%TEMP%\handson\shots` | Where `screenshot` saves PNGs |
| `HANDSON_STATE_DIR` | `~\.handson` | Activity/overlay/audit state files |
| `HANDSON_OVERLAY` | on | Set to `0` to disable all indicators |
| `HANDSON_CLOUD` | on | Set to `0` to disable the cloud icon |
| `HANDSON_GRADIENT` | off | Set to `1` for the full-screen gradient |
| `HANDSON_BLOB` | off | Set to `1` for the traveling blue oval |
| `HANDSON_HEXAGONS` | off | Set to `1` for the green honeycomb border |
| `HANDSON_ORBIT` | off | Set to `1` for the orbiting arc indicator |
| `HANDSON_HTTP_TOKEN` | — | Bearer token required by the HTTP API |

Config file `~/.handson/config.json` (all keys optional):

```json
{
  "allowed_tools": ["screenshot", "mouse_click", "type_text"],
  "denied_tools": ["run_command"],
  "dangerous_tools": ["close_window"],
  "http_token": "change-me",
  "audit_log": true
}
```

- `allowed_tools` — if set, **only** these tools may run (allowlist).
- `denied_tools` — tools that always raise `PermissionError`.
- `dangerous_tools` — tools that require `"confirm": true` in the arguments
  before executing. `run_command` additionally auto-requires confirmation
  for destructive patterns (`rm -rf`, `format`, `shutdown`, …).
- `audit_log` — every call is appended to `~/.handson/audit.jsonl`
  (timestamp, tool, args summary, duration). Set `false` to disable.

## Security

Handson is a **skeleton key**: `run_command`, `type_text` and the mouse tools
give whoever can reach the API full control of the machine. Mitigations:

- The HTTP API binds to **127.0.0.1** by default. Set `http_token` (env or
  config) to require `Authorization: Bearer <token>` on `/call` and `/tools`.
- `allowed_tools` / `denied_tools` restrict what any agent can invoke.
- `dangerous_tools` + destructive-command detection force an explicit
  `"confirm": true` re-call for risky actions.
- Every call is written to `audit.jsonl` — review what agents did.
- `run_command` is intentionally unrestricted (that is the point); run
  Handson only on machines you control.

## Standalone binary

```bash
uv run --with pyinstaller pyinstaller handson.spec
# produces dist/handson.exe — no Python needed for agents that just exec it
```

## Development

```bash
uv sync          # install deps
uv run pytest    # run tests (input actions are mocked; safe to run)
uv run python demo.py   # record demo.gif (minimizes other windows, restores them)
```

Project layout:

```
src/handson/
  actions/    screen, mouse, keyboard, windows, shell, clipboard, system,
              ocr, diff, waitfor
  tools.py    single tool registry (drives MCP + CLI + HTTP) + enforcement
  server.py   MCP server over stdio
  httpd.py    HTTP JSON API (stdlib http.server, optional bearer token)
  cli.py      handson CLI (call, batch, install-agent, serve, http, overlay)
  agents.py   MCP config installer for claude/cursor/windsurf/codex
  config.py   ~/.handson/config.json: allow/deny, dangerous, token, audit
  overlay.py  hexagon-border control indicator (tkinter daemon + status + chime)
  state.py    activity heartbeat, status, screenshots, overlay management
tests/        pytest suite
demo.py       GIF-recording demo
handson.spec  PyInstaller spec for a standalone exe
```

## License

MIT — see [LICENSE](LICENSE).
