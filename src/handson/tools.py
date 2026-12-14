"""Tool registry: every capability Handson exposes, with JSON schemas.

The same registry drives the MCP server, the CLI and the HTTP API, so all
three surfaces stay in sync automatically.
"""

from __future__ import annotations

import threading
from dataclasses import dataclass
from typing import Any, Callable

from handson import state
from handson.actions import clipboard, keyboard, mouse, screen, shell, system, windows


@dataclass
class ToolSpec:
    name: str
    description: str
    parameters: dict[str, Any]  # JSON Schema object
    fn: Callable[..., dict | list]
    returns_image: bool = False  # screenshot: also emit inline image content

    def call(self, arguments: dict[str, Any] | None = None) -> Any:
        return self.fn(**(arguments or {}))


def _obj(properties: dict[str, Any], required: list[str] | None = None) -> dict:
    schema: dict[str, Any] = {"type": "object", "properties": properties}
    if required:
        schema["required"] = required
    return schema


def _s(desc: str, **extra) -> dict:
    return {"type": "string", "description": desc, **extra}


def _i(desc: str, **extra) -> dict:
    return {"type": "integer", "description": desc, **extra}


def _n(desc: str, **extra) -> dict:
    return {"type": "number", "description": desc, **extra}


def _b(desc: str) -> dict:
    return {"type": "boolean", "description": desc}


REGION = {
    "type": "array",
    "items": {"type": "integer"},
    "minItems": 4,
    "maxItems": 4,
    "description": "[x, y, width, height] in screen pixels",
}

TOOLS: dict[str, ToolSpec] = {
    # ---- screen ----
    "screenshot": ToolSpec(
        name="screenshot",
        description=(
            "Capture the screen (or a region) and save it as a PNG. "
            "Returns the file path and dimensions. Use this to see the "
            "current state of the desktop before/after actions."
        ),
        parameters=_obj(
            {
                "region": REGION,
                "path": _s("Optional output file path (.png)"),
            }
        ),
        fn=screen.screenshot,
        returns_image=True,
    ),
    "screen_size": ToolSpec(
        name="screen_size",
        description="Return the virtual screen size in pixels (all monitors).",
        parameters=_obj({}),
        fn=screen.screen_size,
    ),
    # ---- mouse ----
    "mouse_position": ToolSpec(
        name="mouse_position",
        description="Return the current cursor position {x, y}.",
        parameters=_obj({}),
        fn=mouse.mouse_position,
    ),
    "mouse_move": ToolSpec(
        name="mouse_move",
        description="Move the cursor to (x, y).",
        parameters=_obj(
            {"x": _i("X coordinate"), "y": _i("Y coordinate"), "duration": _n("Move duration in seconds", default=0.2)},
            ["x", "y"],
        ),
        fn=mouse.mouse_move,
    ),
    "mouse_click": ToolSpec(
        name="mouse_click",
        description="Click at the current position or at (x, y).",
        parameters=_obj(
            {
                "button": _s("left | right | middle", default="left"),
                "clicks": _i("Number of clicks", default=1),
                "x": _i("Optional X coordinate to click at"),
                "y": _i("Optional Y coordinate to click at"),
                "interval": _n("Seconds between clicks", default=0.1),
            }
        ),
        fn=mouse.mouse_click,
    ),
    "mouse_double_click": ToolSpec(
        name="mouse_double_click",
        description="Double-click at the current position or at (x, y).",
        parameters=_obj(
            {
                "x": _i("Optional X coordinate"),
                "y": _i("Optional Y coordinate"),
                "button": _s("left | right | middle", default="left"),
            }
        ),
        fn=mouse.mouse_double_click,
    ),
    "mouse_right_click": ToolSpec(
        name="mouse_right_click",
        description="Right-click at the current position or at (x, y).",
        parameters=_obj({"x": _i("Optional X coordinate"), "y": _i("Optional Y coordinate")}),
        fn=mouse.mouse_right_click,
    ),
    "mouse_drag": ToolSpec(
        name="mouse_drag",
        description="Press-drag-release from (start_x, start_y) to (end_x, end_y).",
        parameters=_obj(
            {
                "start_x": _i("Start X"),
                "start_y": _i("Start Y"),
                "end_x": _i("End X"),
                "end_y": _i("End Y"),
                "duration": _n("Drag duration in seconds", default=0.5),
                "button": _s("left | right | middle", default="left"),
            },
            ["start_x", "start_y", "end_x", "end_y"],
        ),
        fn=mouse.mouse_drag,
    ),
    "scroll": ToolSpec(
        name="scroll",
        description="Scroll the wheel. Positive = up, negative = down.",
        parameters=_obj(
            {
                "amount": _i("Scroll amount (positive up, negative down)", default=3),
                "x": _i("Optional X coordinate to scroll over"),
                "y": _i("Optional Y coordinate to scroll over"),
            }
        ),
        fn=mouse.scroll,
    ),
    # ---- keyboard ----
    "type_text": ToolSpec(
        name="type_text",
        description="Type a string of text at the current focus (like a keyboard).",
        parameters=_obj(
            {"text": _s("Text to type"), "interval": _n("Seconds between keystrokes", default=0.02)},
            ["text"],
        ),
        fn=keyboard.type_text,
    ),
    "press_key": ToolSpec(
        name="press_key",
        description=(
            "Press a single key. Key names: enter, tab, esc, backspace, delete, "
            "up, down, left, right, home, end, pageup, pagedown, space, f1-f24."
        ),
        parameters=_obj(
            {
                "key": _s("Key name"),
                "presses": _i("Times to press", default=1),
                "interval": _n("Seconds between presses", default=0.1),
            },
            ["key"],
        ),
        fn=keyboard.press_key,
    ),
    "hotkey": ToolSpec(
        name="hotkey",
        description="Press a key combination, e.g. [\"ctrl\", \"c\"] or [\"alt\", \"f4\"].",
        parameters=_obj({"keys": {"type": "array", "items": {"type": "string"}, "description": "Keys in order, e.g. [\"ctrl\", \"shift\", \"s\"]"}}, ["keys"]),
        fn=keyboard.hotkey,
    ),
    # ---- windows ----
    "list_windows": ToolSpec(
        name="list_windows",
        description="List all visible windows with title and bounds.",
        parameters=_obj({}),
        fn=windows.list_windows,
    ),
    "active_window": ToolSpec(
        name="active_window",
        description="Return info about the currently focused window.",
        parameters=_obj({}),
        fn=windows.active_window,
    ),
    "focus_window": ToolSpec(
        name="focus_window",
        description="Bring a window to the foreground by (partial) title match.",
        parameters=_obj({"title": _s("Window title or substring")}, ["title"]),
        fn=windows.focus_window,
    ),
    "window_bounds": ToolSpec(
        name="window_bounds",
        description="Get title and bounds of a window by (partial) title match.",
        parameters=_obj({"title": _s("Window title or substring")}, ["title"]),
        fn=windows.window_bounds,
    ),
    "set_window_bounds": ToolSpec(
        name="set_window_bounds",
        description="Move and resize a window by (partial) title match.",
        parameters=_obj(
            {
                "title": _s("Window title or substring"),
                "left": _i("Left edge X coordinate"),
                "top": _i("Top edge Y coordinate"),
                "width": _i("Window width"),
                "height": _i("Window height"),
            },
            ["title", "left", "top", "width", "height"],
        ),
        fn=windows.set_window_bounds,
    ),
    "close_window": ToolSpec(
        name="close_window",
        description="Close a window by (partial) title match.",
        parameters=_obj({"title": _s("Window title or substring")}, ["title"]),
        fn=windows.close_window,
    ),
    # ---- shell / apps / clipboard / system ----
    "run_command": ToolSpec(
        name="run_command",
        description=(
            "Run a shell command and return stdout, stderr and exit code. "
            "shell='cmd' uses cmd.exe /c; shell='powershell' uses "
            "powershell -NoProfile -Command. Output is truncated at 100KB."
        ),
        parameters=_obj(
            {
                "command": _s("Command line to execute"),
                "shell": _s("cmd | powershell", default="cmd"),
                "timeout": _i("Timeout in seconds", default=30),
                "cwd": _s("Working directory"),
            },
            ["command"],
        ),
        fn=shell.run_command,
    ),
    "launch_app": ToolSpec(
        name="launch_app",
        description=(
            "Launch a program in the background without waiting for it "
            "(e.g. 'notepad.exe', 'calc', a URL, 'code .')."
        ),
        parameters=_obj(
            {
                "command": _s("Executable or command to launch"),
                "args": {"type": "array", "items": {"type": "string"}, "description": "Arguments"},
                "wait_seconds": _n("Seconds to wait before returning", default=1.0),
            },
            ["command"],
        ),
        fn=shell.launch_app,
    ),
    "clipboard_get": ToolSpec(
        name="clipboard_get",
        description="Return the current clipboard text.",
        parameters=_obj({}),
        fn=clipboard.clipboard_get,
    ),
    "clipboard_set": ToolSpec(
        name="clipboard_set",
        description="Set the clipboard text.",
        parameters=_obj({"text": _s("Text to copy")}, ["text"]),
        fn=clipboard.clipboard_set,
    ),
    "system_info": ToolSpec(
        name="system_info",
        description="OS, Python, screen and cursor info.",
        parameters=_obj({}),
        fn=system.system_info,
    ),
    "wait": ToolSpec(
        name="wait",
        description="Sleep for a number of seconds (max 300). Useful between UI actions.",
        parameters=_obj({"seconds": _n("Seconds to wait", default=1.0)}, ["seconds"]),
        fn=system.wait,
    ),
}


def get_tool(name: str) -> ToolSpec:
    try:
        return TOOLS[name]
    except KeyError:
        raise ValueError(f"Unknown tool '{name}'. Available: {', '.join(sorted(TOOLS))}")


def call_tool(name: str, arguments: dict[str, Any] | None = None) -> Any:
    """Validate and execute a tool. Returns the JSON-serializable result.

    Every call marks activity so the hexagon-border overlay knows the agent is
    in control; a heartbeat keeps it alive during long-running calls.
    """
    spec = get_tool(name)
    state.touch_activity()

    stop = threading.Event()

    def beat() -> None:
        while not stop.wait(0.4):
            state.touch_activity()

    t = threading.Thread(target=beat, daemon=True)
    t.start()
    try:
        return spec.call(arguments)
    finally:
        stop.set()
        t.join(timeout=1)
        state.touch_activity()
