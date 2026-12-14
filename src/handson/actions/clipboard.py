"""Clipboard actions."""

from __future__ import annotations

import time

import pyautogui
import pyperclip


def clipboard_get() -> dict:
    return {"text": pyperclip.paste()}


def clipboard_set(text: str) -> dict:
    pyperclip.copy(text)
    return {"copied": len(text), "preview": text[:200]}


def paste_text(text: str, restore_clipboard: bool = False) -> dict:
    """Type arbitrary Unicode text via clipboard + Ctrl+V.

    Reliable for accents, emoji and CJK that type_text can't produce.
    """
    old = pyperclip.paste() if restore_clipboard else None
    pyperclip.copy(text)
    time.sleep(0.05)
    pyautogui.hotkey("ctrl", "v")
    if restore_clipboard and old is not None:
        time.sleep(0.1)
        pyperclip.copy(old)
    return {"pasted": len(text), "preview": text[:200], "restored": bool(restore_clipboard)}
