"""Window management actions (Windows only)."""

from __future__ import annotations

import sys
import time

import pyautogui

if sys.platform == "win32":
    import pygetwindow as gw
else:  # pragma: no cover - non-Windows fallback
    gw = None


def _require_windows() -> None:
    if gw is None:
        raise RuntimeError("Window actions are only supported on Windows")


def _win_dict(w) -> dict:
    is_active = getattr(w, "isActive", False)
    active = is_active() if callable(is_active) else bool(is_active)
    return {
        "title": w.title,
        "left": w.left,
        "top": w.top,
        "width": w.width,
        "height": w.height,
        "active": active,
    }


def list_windows() -> list[dict]:
    _require_windows()
    return [_win_dict(w) for w in gw.getAllWindows() if w.title]


def _find_window(title: str):
    wins = [w for w in gw.getAllWindows() if w.title]
    exact = [w for w in wins if w.title == title]
    if exact:
        return exact[0]
    partial = [w for w in wins if title.lower() in w.title.lower()]
    if len(partial) == 1:
        return partial[0]
    if len(partial) > 1:
        raise ValueError(f"'{title}' matches {len(partial)} windows; be more specific")
    raise ValueError(f"No window matching '{title}'")


def active_window() -> dict:
    _require_windows()
    w = gw.getActiveWindow()
    if w is None:
        return {"title": None}
    return _win_dict(w)


def focus_window(title: str) -> dict:
    _require_windows()
    w = _find_window(title)
    try:
        w.restore()
    except Exception:
        pass
    try:
        w.activate()
    except Exception:
        # SetForegroundWindow is restricted on Windows; clicking inside the
        # window is a reliable way to give it focus.
        time.sleep(0.3)
        cx, cy = w.left + w.width // 2, w.top + min(40, w.height // 2)
        pyautogui.moveTo(cx, cy, duration=0.2)
        pyautogui.click()
        time.sleep(0.3)
    return _win_dict(w)


def close_window(title: str) -> dict:
    _require_windows()
    w = _find_window(title)
    w.close()
    return {"closed": w.title}


def window_bounds(title: str) -> dict:
    _require_windows()
    w = _find_window(title)
    return _win_dict(w)


def set_window_bounds(title: str, left: int, top: int, width: int, height: int) -> dict:
    """Move and resize a window."""
    _require_windows()
    if width <= 0 or height <= 0:
        raise ValueError("width and height must be positive")
    w = _find_window(title)
    w.moveTo(left, top)
    w.resizeTo(width, height)
    return _win_dict(w)


def minimize_window(title: str) -> dict:
    _require_windows()
    w = _find_window(title)
    w.minimize()
    return {"minimized": w.title}


def maximize_window(title: str) -> dict:
    _require_windows()
    w = _find_window(title)
    w.maximize()
    return _win_dict(w)


def restore_window(title: str) -> dict:
    _require_windows()
    w = _find_window(title)
    w.restore()
    return _win_dict(w)


def _work_area() -> tuple[int, int, int, int]:
    """Return primary monitor work area (left, top, right, bottom), excluding taskbar."""
    import ctypes
    from ctypes import wintypes

    rect = wintypes.RECT()
    ctypes.windll.user32.SystemParametersInfoW(0x0030, 0, ctypes.byref(rect), 0)
    return rect.left, rect.top, rect.right, rect.bottom


def snap_window(title: str, position: str) -> dict:
    """Snap a window to a screen region: left, right, top, bottom,
    top-left, top-right, bottom-left, bottom-right, or full."""
    _require_windows()
    l, t, r, b = _work_area()
    w = r - l
    h = b - t
    hw, hh = w // 2, h // 2
    regions = {
        "left": (l, t, hw, h),
        "right": (l + hw, t, w - hw, h),
        "top": (l, t, w, hh),
        "bottom": (l, t + hh, w, h - hh),
        "top-left": (l, t, hw, hh),
        "top-right": (l + hw, t, w - hw, hh),
        "bottom-left": (l, t + hh, hw, h - hh),
        "bottom-right": (l + hw, t + hh, w - hw, h - hh),
        "full": (l, t, w, h),
    }
    pos = position.strip().lower()
    if pos not in regions:
        raise ValueError(f"Unknown snap position '{position}'. Valid: {', '.join(regions)}")
    win = _find_window(title)
    try:
        win.restore()
    except Exception:
        pass
    x, y, ww, wh = regions[pos]
    win.moveTo(x, y)
    win.resizeTo(ww, wh)
    return {**_win_dict(win), "snapped": pos}
