"""Tool registry: every capability Handson exposes, with JSON schemas.

The same registry drives the MCP server, the CLI and the HTTP API, so all
three surfaces stay in sync automatically.
"""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any, Callable

from handson import config, state
from handson.actions import clipboard, diff, keyboard, mouse, ocr, screen, shell, system, uia, waitfor, windows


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
    "screen_text": ToolSpec(
        name="screen_text",
        description=(
            "OCR the screen (or a region) and return all visible text with "
            "positions. Cheaper than sending a screenshot to a vision model."
        ),
        parameters=_obj(
            {
                "region": REGION,
                "min_score": _n("Minimum OCR confidence 0-1", default=0.5),
            }
        ),
        fn=ocr.screen_text,
    ),
    "find_on_screen": ToolSpec(
        name="find_on_screen",
        description=(
            "Find text visible on screen via OCR. Returns match(es) with "
            "center coordinates ready for mouse_click."
        ),
        parameters=_obj(
            {
                "query": _s("Text to find (case-insensitive substring)"),
                "region": REGION,
                "min_score": _n("Minimum OCR confidence 0-1", default=0.4),
                "all_matches": _b("Return all matches instead of best one"),
            },
            ["query"],
        ),
        fn=ocr.find_on_screen,
    ),
    "screen_diff": ToolSpec(
        name="screen_diff",
        description=(
            "Compare two screenshots and return the changed-pixel ratio and "
            "bounding box. With no paths, diffs the last two screenshots."
        ),
        parameters=_obj(
            {
                "path_a": _s("First screenshot path"),
                "path_b": _s("Second screenshot path"),
                "threshold": _i("Per-channel diff threshold 0-255", default=24),
                "save_diff": _s("Optional path to save a diff PNG"),
            }
        ),
        fn=diff.screen_diff,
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
        description="Click at the current position or at (x, y), optionally holding modifier keys (e.g. ['ctrl'] or ['shift']).",
        parameters=_obj(
            {
                "button": _s("left | right | middle", default="left"),
                "clicks": _i("Number of clicks", default=1),
                "x": _i("Optional X coordinate to click at"),
                "y": _i("Optional Y coordinate to click at"),
                "interval": _n("Seconds between clicks", default=0.1),
                "modifiers": {"type": "array", "items": {"type": "string"}, "description": "Optional modifier keys to hold, e.g. ['ctrl'], ['shift'], ['alt']"},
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
                "modifiers": {"type": "array", "items": {"type": "string"}, "description": "Optional modifier keys to hold"},
            }
        ),
        fn=mouse.mouse_double_click,
    ),
    "mouse_triple_click": ToolSpec(
        name="mouse_triple_click",
        description="Triple-click at the current position or at (x, y) to select a full line or paragraph.",
        parameters=_obj(
            {
                "x": _i("Optional X coordinate"),
                "y": _i("Optional Y coordinate"),
                "button": _s("left | right | middle", default="left"),
            }
        ),
        fn=mouse.mouse_triple_click,
    ),
    "mouse_right_click": ToolSpec(
        name="mouse_right_click",
        description="Right-click at the current position or at (x, y).",
        parameters=_obj({"x": _i("Optional X coordinate"), "y": _i("Optional Y coordinate")}),
        fn=mouse.mouse_right_click,
    ),
    "mouse_down": ToolSpec(
        name="mouse_down",
        description="Press and hold a mouse button at the current position or at (x, y).",
        parameters=_obj(
            {
                "button": _s("left | right | middle", default="left"),
                "x": _i("Optional X coordinate"),
                "y": _i("Optional Y coordinate"),
            }
        ),
        fn=mouse.mouse_down,
    ),
    "mouse_up": ToolSpec(
        name="mouse_up",
        description="Release a held mouse button at the current position or at (x, y).",
        parameters=_obj(
            {
                "button": _s("left | right | middle", default="left"),
                "x": _i("Optional X coordinate"),
                "y": _i("Optional Y coordinate"),
            }
        ),
        fn=mouse.mouse_up,
    ),
    "mouse_drag": ToolSpec(
        name="mouse_drag",
        description="Press-drag-release from (start_x, start_y) to (end_x, end_y), with optional modifier keys.",
        parameters=_obj(
            {
                "start_x": _i("Start X"),
                "start_y": _i("Start Y"),
                "end_x": _i("End X"),
                "end_y": _i("End Y"),
                "duration": _n("Drag duration in seconds", default=0.5),
                "button": _s("left | right | middle", default="left"),
                "modifiers": {"type": "array", "items": {"type": "string"}, "description": "Optional modifier keys to hold during drag"},
            },
            ["start_x", "start_y", "end_x", "end_y"],
        ),
        fn=mouse.mouse_drag,
    ),
    "select_box": ToolSpec(
        name="select_box",
        description=(
            "Draw a marquee selection box from (start_x, start_y) to (end_x, end_y). "
            "Works on the Windows desktop, File Explorer, spreadsheets, canvas/design apps, and browsers. "
            "Pass modifiers=['ctrl'] or ['shift'] to add to or extend a selection."
        ),
        parameters=_obj(
            {
                "start_x": _i("Start corner X"),
                "start_y": _i("Start corner Y"),
                "end_x": _i("Opposite corner X"),
                "end_y": _i("Opposite corner Y"),
                "button": _s("left | right | middle", default="left"),
                "duration": _n("Drag duration in seconds", default=0.35),
                "modifiers": {"type": "array", "items": {"type": "string"}, "description": "Optional modifier keys to hold, e.g. ['ctrl'] or ['shift']"},
            },
            ["start_x", "start_y", "end_x", "end_y"],
        ),
        fn=mouse.select_box,
    ),
    "scroll": ToolSpec(
        name="scroll",
        description="Scroll vertically (positive=up, negative=down) or horizontally (positive=right, negative=left).",
        parameters=_obj(
            {
                "amount": _i("Scroll amount", default=3),
                "x": _i("Optional X coordinate to scroll over"),
                "y": _i("Optional Y coordinate to scroll over"),
                "direction": _s("vertical | horizontal", default="vertical"),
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
    "key_down": ToolSpec(
        name="key_down",
        description="Press and hold a key until key_up is called (e.g. 'shift', 'ctrl', 'alt', 'space').",
        parameters=_obj({"key": _s("Key name")}, ["key"]),
        fn=keyboard.key_down,
    ),
    "key_up": ToolSpec(
        name="key_up",
        description="Release a key previously held with key_down.",
        parameters=_obj({"key": _s("Key name")}, ["key"]),
        fn=keyboard.key_up,
    ),
    "press_and_hold": ToolSpec(
        name="press_and_hold",
        description="Hold a key down for duration seconds (0.05-10.0), then release.",
        parameters=_obj(
            {"key": _s("Key name"), "duration": _n("Seconds to hold", default=0.5)},
            ["key"],
        ),
        fn=keyboard.press_and_hold,
    ),
    "hotkey": ToolSpec(
        name="hotkey",
        description="Press a key combination, e.g. [\"ctrl\", \"c\"] or [\"alt\", \"f4\"].",
        parameters=_obj({"keys": {"type": "array", "items": {"type": "string"}, "description": "Keys in order, e.g. [\"ctrl\", \"shift\", \"s\"]"}}, ["keys"]),
        fn=keyboard.hotkey,
    ),
    "focus_step": ToolSpec(
        name="focus_step",
        description="Move focus between UI controls with Tab (next) or Shift+Tab (prev).",
        parameters=_obj(
            {
                "direction": _s("next | prev", default="next"),
                "count": _i("Number of Tab presses", default=1),
                "interval": _n("Seconds between presses", default=0.15),
            }
        ),
        fn=keyboard.focus_step,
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
    "minimize_window": ToolSpec(
        name="minimize_window",
        description="Minimize a window by (partial) title match.",
        parameters=_obj({"title": _s("Window title or substring")}, ["title"]),
        fn=windows.minimize_window,
    ),
    "maximize_window": ToolSpec(
        name="maximize_window",
        description="Maximize a window by (partial) title match.",
        parameters=_obj({"title": _s("Window title or substring")}, ["title"]),
        fn=windows.maximize_window,
    ),
    "restore_window": ToolSpec(
        name="restore_window",
        description="Restore a minimized or maximized window by (partial) title match.",
        parameters=_obj({"title": _s("Window title or substring")}, ["title"]),
        fn=windows.restore_window,
    ),
    "snap_window": ToolSpec(
        name="snap_window",
        description=(
            "Snap a window to a work-area region: left, right, top, bottom, "
            "top-left, top-right, bottom-left, bottom-right, or full."
        ),
        parameters=_obj(
            {
                "title": _s("Window title or substring"),
                "position": _s("left | right | top | bottom | top-left | top-right | bottom-left | bottom-right | full"),
            },
            ["title", "position"],
        ),
        fn=windows.snap_window,
    ),
    # ---- in-app UI Automation ----
    "ui_tree": ToolSpec(
        name="ui_tree",
        description=(
            "Inspect visible UI controls (buttons, inputs, checkboxes, tabs, menus, list items) "
            "inside the active or named application window via Windows UI Automation."
        ),
        parameters=_obj(
            {
                "window_title": _s("Optional window title substring (defaults to active foreground window)"),
                "max_depth": _i("Tree depth to traverse (1-12)", default=4),
                "control_type": _s("Optional filter e.g. Button, Edit, CheckBox, TabItem, MenuItem, ListItem"),
                "limit": _i("Max elements to return (1-300)", default=80),
            }
        ),
        fn=uia.ui_tree,
    ),
    "ui_find": ToolSpec(
        name="ui_find",
        description=(
            "Find UI controls inside an application by name or automation_id. "
            "Returns matching elements with center (x, y) coordinates and state."
        ),
        parameters=_obj(
            {
                "query": _s("Substring to match against control name or automation_id"),
                "window_title": _s("Optional window title substring (defaults to active window)"),
                "control_type": _s("Optional ControlType filter (e.g. Button, Edit, MenuItem)"),
                "max_depth": _i("Tree depth to search (1-12)", default=6),
                "limit": _i("Max matches to return", default=20),
            },
            ["query"],
        ),
        fn=uia.ui_find,
    ),
    "ui_click": ToolSpec(
        name="ui_click",
        description="Find a UI control inside an application by name/automation_id and click its center.",
        parameters=_obj(
            {
                "query": _s("Control name or automation_id substring"),
                "window_title": _s("Optional window title substring (defaults to active window)"),
                "control_type": _s("Optional ControlType filter"),
                "button": _s("left | right | middle", default="left"),
                "clicks": _i("Number of clicks", default=1),
                "index": _i("Match index if multiple controls match (0-based)", default=0),
                "max_depth": _i("Tree depth to search (1-12)", default=6),
            },
            ["query"],
        ),
        fn=uia.ui_click,
    ),
    "ui_set_value": ToolSpec(
        name="ui_set_value",
        description="Focus a UI input field inside an application by name/automation_id and enter text.",
        parameters=_obj(
            {
                "query": _s("Input field name or automation_id substring"),
                "text": _s("Text to enter"),
                "window_title": _s("Optional window title substring (defaults to active window)"),
                "control_type": _s("Optional ControlType filter (e.g. Edit)"),
                "clear_first": _b("Select all and clear existing text before typing (default true)"),
                "index": _i("Match index if multiple controls match (0-based)", default=0),
                "max_depth": _i("Tree depth to search (1-12)", default=6),
            },
            ["query", "text"],
        ),
        fn=uia.ui_set_value,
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
    "paste_text": ToolSpec(
        name="paste_text",
        description=(
            "Insert arbitrary Unicode text (accents, emoji, CJK) via "
            "clipboard + Ctrl+V. Use when type_text can't produce the chars."
        ),
        parameters=_obj(
            {
                "text": _s("Text to paste"),
                "restore_clipboard": _b("Restore previous clipboard afterwards"),
            },
            ["text"],
        ),
        fn=clipboard.paste_text,
    ),
    "wait_for": ToolSpec(
        name="wait_for",
        description=(
            "Block until a UI condition is met: window title appears/disappears, "
            "text visible on screen (OCR), or file exists. ALL given conditions "
            "must hold. Returns met=true/false on timeout."
        ),
        parameters=_obj(
            {
                "window": _s("Wait until a window title contains this"),
                "window_absent": _s("Wait until no window title contains this"),
                "text": _s("Wait until this text is visible on screen (OCR)"),
                "file_exists": _s("Wait until this path exists"),
                "timeout": _n("Max seconds to wait", default=30.0),
                "interval": _n("Poll interval seconds (min 0.5)", default=1.0),
            }
        ),
        fn=waitfor.wait_for,
    ),
    "control_status": ToolSpec(
        name="control_status",
        description="Report whether Handson currently has control of the desktop (overlay state, current action).",
        parameters=_obj({}),
        fn=system.control_status,
    ),
    "run_batch": ToolSpec(
        name="run_batch",
        description=(
            "Run a list of tool calls sequentially in one request. Each entry: "
            "{\"tool\": name, \"arguments\": {...}}. Max 50 calls. Errors are "
            "collected per call, execution continues."
        ),
        parameters=_obj(
            {
                "calls": {
                    "type": "array",
                    "items": {
                        "type": "object",
                        "properties": {
                            "tool": {"type": "string"},
                            "arguments": {"type": "object"},
                        },
                        "required": ["tool"],
                    },
                    "description": "Ordered tool calls",
                }
            },
            ["calls"],
        ),
        fn=lambda calls: _run_batch(calls),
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


def _run_batch(calls: list) -> dict:
    results = []
    errors = 0
    for i, call in enumerate((calls or [])[:50]):
        t = call.get("tool") if isinstance(call, dict) else None
        a = call.get("arguments") if isinstance(call, dict) else None
        try:
            r = call_tool(str(t), a if isinstance(a, dict) else {})
            results.append({"i": i, "tool": t, "ok": True, "result": r})
        except Exception as exc:
            errors += 1
            results.append({"i": i, "tool": t, "ok": False, "error": str(exc)})
    return {"count": len(results), "errors": errors, "results": results}


def call_tool(name: str, arguments: dict[str, Any] | None = None) -> Any:
    """Validate permissions, execute a tool and audit the call.

    Every call marks activity so the hexagon-border overlay knows the agent is
    in control; a heartbeat keeps it alive during long-running calls.
    """
    spec = get_tool(name)
    arguments = dict(arguments or {})

    config.check_tool_permission(name)

    if config.needs_confirmation(name, arguments):
        config.audit_log(name, arguments, None, "confirmation_required", 0.0)
        return {
            "error": "confirmation_required",
            "tool": name,
            "message": (
                "This action is considered dangerous. Re-run the same call "
                "with \"confirm\": true in the arguments to proceed."
            ),
        }
    arguments.pop("confirm", None)

    state.write_status(name)
    state.touch_activity()

    stop = threading.Event()

    def beat() -> None:
        while not stop.wait(0.4):
            state.touch_activity()

    t = threading.Thread(target=beat, daemon=True)
    t.start()
    started = time.monotonic()
    try:
        result = spec.call(arguments)
    except Exception as exc:
        config.audit_log(name, arguments, None, str(exc), time.monotonic() - started)
        raise
    else:
        config.audit_log(name, arguments, result, None, time.monotonic() - started)
        if name == "screenshot" and isinstance(result, dict) and result.get("path"):
            state.record_screenshot(result["path"])
        return result
    finally:
        stop.set()
        t.join(timeout=1)
        state.touch_activity()
        state.clear_status()
