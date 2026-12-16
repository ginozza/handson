"""Keyboard actions built on pyautogui."""

from __future__ import annotations

import time

import pyautogui

pyautogui.FAILSAFE = True
pyautogui.PAUSE = 0.03


def type_text(text: str, interval: float = 0.02) -> dict:
    pyautogui.write(text, interval=max(0.0, interval))
    return {"typed": len(text), "chars": text[:200]}


def press_key(key: str, presses: int = 1, interval: float = 0.1) -> dict:
    """Press a single key. Key names: enter, tab, esc, backspace, delete,
    up/down/left/right, f1-f24, home, end, pageup, pagedown, space, etc."""
    pyautogui.press(key, presses=presses, interval=interval)
    return {"key": key, "presses": presses}


def key_down(key: str) -> dict:
    """Press and hold a key until key_up is called."""
    pyautogui.keyDown(key)
    return {"down": key}


def key_up(key: str) -> dict:
    """Release a held key."""
    pyautogui.keyUp(key)
    return {"up": key}


def press_and_hold(key: str, duration: float = 0.5) -> dict:
    """Hold a key down for duration seconds (0.05-10.0), then release."""
    secs = max(0.05, min(float(duration), 10.0))
    pyautogui.keyDown(key)
    try:
        time.sleep(secs)
    finally:
        pyautogui.keyUp(key)
    return {"key": key, "held_seconds": secs}


def hotkey(keys: list[str]) -> dict:
    """Press a key combination, e.g. keys=["ctrl", "c"]."""
    pyautogui.hotkey(*keys)
    return {"hotkey": list(keys)}


def focus_step(direction: str = "next", count: int = 1, interval: float = 0.15) -> dict:
    """Move focus between UI controls with Tab / Shift+Tab."""
    if direction not in ("next", "prev"):
        raise ValueError("direction must be 'next' or 'prev'")
    count = max(1, min(int(count), 100))
    combo = ["shift", "tab"] if direction == "prev" else ["tab"]
    for _ in range(count):
        pyautogui.hotkey(*combo)
        time.sleep(max(0.0, interval))
    return {"direction": direction, "steps": count}
