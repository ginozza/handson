"""Screenshot and screen-geometry actions."""

from __future__ import annotations

import os
import tempfile
import time
from pathlib import Path

import pyautogui
from PIL import ImageGrab

pyautogui.FAILSAFE = True


def _shots_dir() -> Path:
    default = Path(tempfile.gettempdir()) / "handson" / "shots"
    d = Path(os.environ.get("HANDSON_SHOTS_DIR", default))
    d.mkdir(parents=True, exist_ok=True)
    return d


def _region_to_bbox(region: list[int] | None, size: tuple[int, int]) -> tuple[int, int, int, int] | None:
    """Region is [x, y, width, height] in virtual-screen pixels."""
    if region is None:
        return None
    if len(region) != 4:
        raise ValueError("region must be [x, y, width, height]")
    x, y, w, h = region
    if w <= 0 or h <= 0:
        raise ValueError("region width and height must be positive")
    left, top = min(size[0], x), min(size[1], y)
    # all_screens=True may report negative origins on multi-monitor setups;
    # PIL accepts a plain l,t,r,b bbox.
    return (x, y, x + w, y + h)


def screen_size() -> dict:
    img = ImageGrab.grab(all_screens=True)
    w, h = img.size
    return {"width": w, "height": h}


def screenshot(region: list[int] | None = None, path: str | None = None) -> dict:
    """Capture the screen (or a region) to a PNG file."""
    size = screen_size()["width"], screen_size()["height"]
    bbox = _region_to_bbox(region, size)
    img = ImageGrab.grab(bbox=bbox, all_screens=True)

    if path is None:
        fname = f"shot-{int(time.time() * 1000)}.png"
        path = str(_shots_dir() / fname)
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(out, format="PNG")

    return {
        "path": str(out),
        "width": img.width,
        "height": img.height,
        "region": region,
    }


def screenshot_bytes(region: list[int] | None = None) -> tuple[bytes, int, int]:
    """Return (png_bytes, width, height) — used by the MCP server for inline images."""
    import io

    size = screen_size()["width"], screen_size()["height"]
    img = ImageGrab.grab(bbox=_region_to_bbox(region, size), all_screens=True)
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue(), img.width, img.height
