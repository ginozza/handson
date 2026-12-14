"""Handson demo — records demo.gif of an agent driving the desktop.

Minimizes every other window first (restored afterwards), opens Notepad
centered at a moderate size so the wallpaper stays visible, types a short
demo message and captures frames — no personal information on screen.

Run:  uv run python demo.py
"""

from __future__ import annotations

import ctypes
import io
import time
from pathlib import Path

import win32con
import win32gui
from PIL import Image

from handson import tools
from handson.actions.screen import screenshot_bytes

OUT_GIF = Path(__file__).parent / "demo.gif"
OUT_PNG = Path(__file__).parent / "demo-final.png"
FRAME_W, FRAME_H = 1280, 720

# Windows we must never minimize: wallpaper/desktop shell surfaces.
SKIP_CLASSES = {
    "Progman", "WorkerW", "Shell_TrayWnd", "Shell_SecondaryTrayWnd",
    "Windows.UI.Core.CoreWindow", "MultitaskingViewFrame",
    "ForegroundStaging", "XamlExplorerHostIslandWindow",
}


def _top_windows() -> list[int]:
    out = []

    def cb(hwnd, _):
        if not win32gui.IsWindowVisible(hwnd):
            return True
        cls = win32gui.GetClassName(hwnd)
        title = win32gui.GetWindowText(hwnd)
        if cls in SKIP_CLASSES or not title:
            return True
        # only normal overlapped windows (skip tool windows, etc.)
        style = win32gui.GetWindowLong(hwnd, win32con.GWL_STYLE)
        if not (style & win32con.WS_OVERLAPPEDWINDOW):
            return True
        out.append(hwnd)
        return True

    win32gui.EnumWindows(cb, None)
    return out


def minimize_all_except(keep_pid: int | None = None) -> list[int]:
    minimized = []
    for hwnd in _top_windows():
        if keep_pid is not None:
            try:
                _, pid = win32gui.GetWindowThreadProcessId(hwnd)
                if pid == keep_pid:
                    continue
            except Exception:
                pass
        try:
            win32gui.ShowWindow(hwnd, win32con.SW_MINIMIZE)
            minimized.append(hwnd)
        except Exception:
            pass
    return minimized


def restore_windows(hwnds: list[int]) -> None:
    for hwnd in hwnds:
        try:
            win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
        except Exception:
            pass


def grab_frame() -> Image.Image:
    png, _, _ = screenshot_bytes()
    img = Image.open(io.BytesIO(png)).convert("RGB")
    img.thumbnail((FRAME_W, FRAME_H), Image.LANCZOS)
    canvas = Image.new("RGB", (FRAME_W, FRAME_H), (20, 20, 24))
    canvas.paste(img, ((FRAME_W - img.width) // 2, (FRAME_H - img.height) // 2))
    return canvas


def call(name: str, args: dict | None = None) -> None:
    print(f"> handson {name} {args or ''}")
    tools.call_tool(name, args)


def main() -> None:
    # Center the app: 800x560 on a 1920x1080 screen.
    sw, sh = 1920, 1080
    win_w, win_h = 800, 560
    left, top = (sw - win_w) // 2, (sh - win_h) // 2 - 20

    minimized = minimize_all_except()
    time.sleep(1.0)

    frames: list[Image.Image] = []
    durations: list[int] = []

    def snap(ms: int = 1400) -> None:
        frames.append(grab_frame())
        durations.append(ms)
        time.sleep(0.4)

    try:
        snap(1600)  # clean desktop + wallpaper
        call("launch_app", {"command": "notepad.exe", "wait_seconds": 2.5})
        snap()
        call("focus_window", {"title": "Notepad"})
        call("set_window_bounds", {
            "title": "Notepad", "left": left, "top": top,
            "width": win_w, "height": win_h,
        })
        call("wait", {"seconds": 0.6})
        snap()
        call("type_text", {"text": "Handson demo", "interval": 0.08})
        call("press_key", {"key": "enter"})
        call("type_text", {"text": "This window was driven by an AI agent.", "interval": 0.04})
        call("press_key", {"key": "enter", "presses": 2})
        call("type_text", {"text": "screenshot + mouse + keyboard + shell, for any agent.", "interval": 0.025})
        snap(2600)  # typed message + hex border visible

        call("focus_window", {"title": "Notepad"})
        call("hotkey", {"keys": ["alt", "f4"]})
        time.sleep(0.8)
        call("type_text", {"text": "n"})
        snap(1800)  # back to clean desktop
    finally:
        restore_windows(minimized)

    frames[0].save(
        OUT_GIF, save_all=True, append_images=frames[1:],
        duration=durations, loop=0, optimize=True,
    )
    frames[-2].save(OUT_PNG)
    print(f"\nSaved {OUT_GIF} ({OUT_GIF.stat().st_size / 1e6:.1f} MB) and {OUT_PNG}")


if __name__ == "__main__":
    main()
