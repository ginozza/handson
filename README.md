<div align="center">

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

Whenever an agent is driving the machine through Handson, a translucent
green honeycomb fades in along the edges of the screen and fades back out
a couple of seconds after the last action. The hexagons are slightly
rotated, partially clipped by the screen edges as if they continued
off-screen, alternate between filled and outline-only, and a wave of
illumination travels around the border — the same shimmer used by
ChatGPT/Gemini loading indicators. It is always-on-top, click-through and
never steals focus.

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

The agent then gets 23 tools (`screenshot`, `mouse_click`, `type_text`,
`run_command`, …). Screenshots are returned **inline as images**, so
vision-capable agents can see the desktop directly.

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
| `press_key` | Single key: `enter`, `tab`, `f5`, `up`… |
| `hotkey` | Combination: `["ctrl","c"]`, `["alt","f4"]`… |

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
more reliable.

## Configuration

| Env var | Default | Purpose |
|---|---|---|
| `HANDSON_SHOTS_DIR` | `%TEMP%\handson\shots` | Where `screenshot` saves PNGs |
| `HANDSON_STATE_DIR` | `~\.handson` | Activity/overlay state files |
| `HANDSON_OVERLAY` | on | Set to `0` to disable the hexagon border |

## Security

Handson is a **skeleton key**: `run_command`, `type_text` and the mouse tools
give whoever can reach the API full control of the machine. Mitigations built
in:

- The HTTP API binds to **127.0.0.1** by default — only local processes can
  call it. Use `--host 0.0.0.0` only on trusted networks, and prefer an SSH
  tunnel or VPN for remote agents.
- There is no authentication layer yet — treat localhost access as root.
- `run_command` is intentionally unrestricted (that is the point); run
  Handson only on machines you control.

## Development

```bash
uv sync          # install deps
uv run pytest    # run tests (input actions are mocked; safe to run)
uv run python demo.py   # record demo.gif (minimizes other windows, restores them)
```

Project layout:

```
src/handson/
  actions/    screen, mouse, keyboard, windows, shell, clipboard, system
  tools.py    single tool registry (drives MCP + CLI + HTTP)
  server.py   MCP server over stdio
  httpd.py    HTTP JSON API (stdlib http.server)
  cli.py      handson CLI
  overlay.py  hexagon-border control indicator (tkinter daemon)
  state.py    activity heartbeat + overlay process management
tests/        pytest suite
demo.py       GIF-recording demo
```

## License

MIT — see [LICENSE](LICENSE).
