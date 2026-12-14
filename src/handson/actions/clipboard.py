"""Clipboard actions."""

from __future__ import annotations

import pyperclip


def clipboard_get() -> dict:
    return {"text": pyperclip.paste()}


def clipboard_set(text: str) -> dict:
    pyperclip.copy(text)
    return {"copied": len(text), "preview": text[:200]}
