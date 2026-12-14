"""Mouse actions built on pyautogui."""

from __future__ import annotations

import pyautogui

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.05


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
) -> dict:
    if x is not None and y is not None:
        pyautogui.moveTo(x, y, duration=0.1)
    pyautogui.click(button=button, clicks=clicks, interval=interval)
    return {"clicked": button, "clicks": clicks, "at": list(pyautogui.position())}


def mouse_double_click(x: int | None = None, y: int | None = None, button: str = "left") -> dict:
    return mouse_click(button=button, clicks=2, x=x, y=y, interval=0.15)


def mouse_right_click(x: int | None = None, y: int | None = None) -> dict:
    return mouse_click(button="right", x=x, y=y)


def mouse_drag(
    start_x: int,
    start_y: int,
    end_x: int,
    end_y: int,
    duration: float = 0.5,
    button: str = "left",
) -> dict:
    pyautogui.moveTo(start_x, start_y, duration=0.1)
    pyautogui.dragTo(end_x, end_y, duration=max(0.1, duration), button=button)
    return {"from": [start_x, start_y], "to": [end_x, end_y]}


def scroll(amount: int, x: int | None = None, y: int | None = None) -> dict:
    """Positive amount scrolls up, negative scrolls down."""
    if x is not None and y is not None:
        pyautogui.moveTo(x, y, duration=0.1)
    pyautogui.scroll(amount)
    return {"scrolled": amount, "position": list(pyautogui.position())}
