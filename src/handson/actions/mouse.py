"""Mouse actions built on pyautogui."""

from __future__ import annotations

from contextlib import contextmanager
from typing import Iterator

import pyautogui

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.05


@contextmanager
def _with_modifiers(modifiers: list[str] | None) -> Iterator[None]:
    """Hold modifier keys for the duration of a mouse action."""
    held: list[str] = []
    try:
        for key in modifiers or []:
            k = str(key).strip().lower()
            if k:
                pyautogui.keyDown(k)
                held.append(k)
        yield
    finally:
        for k in reversed(held):
            try:
                pyautogui.keyUp(k)
            except Exception:
                pass


def mouse_position() -> dict:
    x, y = pyautogui.position()
    return {"x": x, "y": y}


def mouse_move(x: int, y: int, duration: float = 0.2) -> dict:
    pyautogui.moveTo(x, y, duration=max(0.0, duration))
    return {"x": x, "y": y}


def mouse_click(
    button: str = "left",
    clicks: int = 1,
    x: int | None = None,
    y: int | None = None,
    interval: float = 0.1,
    modifiers: list[str] | None = None,
) -> dict:
    if x is not None and y is not None:
        pyautogui.moveTo(x, y, duration=0.1)
    with _with_modifiers(modifiers):
        pyautogui.click(button=button, clicks=clicks, interval=interval)
    return {
        "clicked": button,
        "clicks": clicks,
        "at": list(pyautogui.position()),
        **({"modifiers": list(modifiers)} if modifiers else {}),
    }


def mouse_double_click(
    x: int | None = None,
    y: int | None = None,
    button: str = "left",
    modifiers: list[str] | None = None,
) -> dict:
    return mouse_click(button=button, clicks=2, x=x, y=y, interval=0.15, modifiers=modifiers)


def mouse_triple_click(
    x: int | None = None,
    y: int | None = None,
    button: str = "left",
) -> dict:
    """Triple-click to select an entire line or paragraph inside an app."""
    return mouse_click(button=button, clicks=3, x=x, y=y, interval=0.1)


def mouse_right_click(x: int | None = None, y: int | None = None) -> dict:
    return mouse_click(button="right", x=x, y=y)


def mouse_down(
    button: str = "left",
    x: int | None = None,
    y: int | None = None,
) -> dict:
    """Press and hold a mouse button at the current or given position."""
    if x is not None and y is not None:
        pyautogui.moveTo(x, y, duration=0.1)
    pyautogui.mouseDown(button=button)
    return {"down": button, "at": list(pyautogui.position())}


def mouse_up(
    button: str = "left",
    x: int | None = None,
    y: int | None = None,
) -> dict:
    """Release a held mouse button at the current or given position."""
    if x is not None and y is not None:
        pyautogui.moveTo(x, y, duration=0.1)
    pyautogui.mouseUp(button=button)
    return {"up": button, "at": list(pyautogui.position())}


def mouse_drag(
    start_x: int,
    start_y: int,
    end_x: int,
    end_y: int,
    duration: float = 0.5,
    button: str = "left",
    modifiers: list[str] | None = None,
) -> dict:
    pyautogui.moveTo(start_x, start_y, duration=0.1)
    with _with_modifiers(modifiers):
        pyautogui.dragTo(end_x, end_y, duration=max(0.1, duration), button=button)
    return {
        "from": [start_x, start_y],
        "to": [end_x, end_y],
        **({"modifiers": list(modifiers)} if modifiers else {}),
    }


def select_box(
    start_x: int,
    start_y: int,
    end_x: int,
    end_y: int,
    button: str = "left",
    duration: float = 0.35,
    modifiers: list[str] | None = None,
) -> dict:
    """Draw a marquee selection box from (start_x, start_y) to (end_x, end_y).

    Works on the Windows desktop, File Explorer, spreadsheets, canvas/design
    apps, browsers, and any app supporting click-drag box selection.
    """
    pyautogui.moveTo(start_x, start_y, duration=0.1)
    with _with_modifiers(modifiers):
        pyautogui.mouseDown(button=button)
        try:
            pyautogui.moveTo(end_x, end_y, duration=max(0.1, duration))
        finally:
            pyautogui.mouseUp(button=button)
    return {
        "selected_box": {
            "left": min(start_x, end_x),
            "top": min(start_y, end_y),
            "right": max(start_x, end_x),
            "bottom": max(start_y, end_y),
            "width": abs(end_x - start_x),
            "height": abs(end_y - start_y),
        },
        **({"modifiers": list(modifiers)} if modifiers else {}),
    }


def scroll(
    amount: int,
    x: int | None = None,
    y: int | None = None,
    direction: str = "vertical",
) -> dict:
    """Scroll vertically (positive up, negative down) or horizontally (positive right, negative left)."""
    if direction not in ("vertical", "horizontal"):
        raise ValueError("direction must be 'vertical' or 'horizontal'")
    if x is not None and y is not None:
        pyautogui.moveTo(x, y, duration=0.1)
    if direction == "horizontal":
        pyautogui.hscroll(amount)
    else:
        pyautogui.scroll(amount)
    return {"scrolled": amount, "direction": direction, "position": list(pyautogui.position())}
