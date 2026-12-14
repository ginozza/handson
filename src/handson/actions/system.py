"""System info and misc actions."""

from __future__ import annotations

import platform
import sys
import time

import pyautogui

from handson import __version__


def system_info() -> dict:
    size = pyautogui.size()
    return {
        "os": platform.platform(),
        "python": sys.version.split()[0],
        "machine": platform.machine(),
        "screen_width": size.width,
        "screen_height": size.height,
        "mouse_position": list(pyautogui.position()),
        "handson": __version__,
    }


def wait(seconds: float) -> dict:
    """Sleep for `seconds` — useful between UI actions."""
    seconds = max(0.0, min(float(seconds), 300.0))
    time.sleep(seconds)
    return {"waited": seconds}
