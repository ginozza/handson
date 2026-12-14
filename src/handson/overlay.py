"""Hexagon-border overlay — a translucent green honeycomb frame shown around
the screen edges while Handson is in control, fading in/out like an
agent-mode indicator.

Runs as a detached daemon (`handson overlay`), spawned automatically by the
CLI / MCP / HTTP entry points. It watches the activity file touched by
tools.call_tool and fades the border in while calls are fresh.
"""

from __future__ import annotations

import ctypes
import math
import threading
import time
import tkinter as tk

from handson import state

MAX_ALPHA = 0.34       # low opacity, like a subtle agent indicator
SHIMMER = 0.10         # gentle alpha oscillation while active
FADE_SPEED = 2.0       # alpha units per second
ACTIVE_SECONDS = state.ACTIVE_SECONDS
HEX_RADIUS = 8.0       # hexagon circumradius in px
BAND_IN = 9.0          # inner edge of the hexagon band (px from screen edge)
BAND_OUT = 31.0        # outer edge of the hexagon band
TICK_MS = 66

_C = {
    "bright": "#3dff8f",
    "dim": "#1a8a4d",
}
_BG = "#ff00ff"  # color-keyed transparent

# honeycomb grid metrics for pointy-top hexagons
DX = math.sqrt(3) * HEX_RADIUS      # ~13.86 horizontal spacing
DY = 1.5 * HEX_RADIUS               # 12.0 vertical spacing
ROW_OFFSET = DX / 2


def _virtual_screen() -> tuple[int, int, int, int]:
    u = ctypes.windll.user32
    return (
        u.GetSystemMetrics(76),   # SM_XVIRTUALSCREEN
        u.GetSystemMetrics(77),   # SM_YVIRTUALSCREEN
        u.GetSystemMetrics(78),   # SM_CXVIRTUALSCREEN
        u.GetSystemMetrics(79),   # SM_CYVIRTUALSCREEN
    )


def _hex_points(cx: float, cy: float, r: float) -> list[float]:
    """Pointy-top hexagon vertices (flat list for canvas.create_polygon)."""
    pts: list[float] = []
    for k in range(6):
        a = math.radians(90 + 60 * k)
        pts.extend((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


def _nearest_edge_dist(x: float, y: float, w: float, h: float) -> float:
    return min(x, y, w - x, h - y)


class HexOverlay:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", _BG)
        self.root.attributes("-alpha", 0.0)

        vx, vy, vw, vh = _virtual_screen()
        self.root.geometry(f"{vw}x{vh}+{vx}+{vy}")
        self.w, self.h = vw, vh

        self.canvas = tk.Canvas(self.root, bg=_BG, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self.fade = 0.0
        self._t0 = time.monotonic()
        self._last = self._t0
        self._build_hexes()
        self.root.after(TICK_MS, self._tick)

    def _build_hexes(self) -> None:
        w, h = self.w, self.h
        c = self.canvas
        row = 0
        y = BAND_IN + HEX_RADIUS * 0.4
        while y <= h - BAND_IN - HEX_RADIUS * 0.4:
            offset = ROW_OFFSET if row % 2 else 0.0
            x = BAND_IN + HEX_RADIUS * 0.4 + offset
            while x <= w - BAND_IN - HEX_RADIUS * 0.4:
                d = _nearest_edge_dist(x, y, w, h)
                # staggered second ring a bit deeper for a honeycomb feel
                if BAND_IN <= d <= BAND_OUT:
                    ring = 0 if d < (BAND_IN + BAND_OUT) / 2 else 1
                    color = _C["bright"] if ring == 0 else _C["dim"]
                    c.create_polygon(
                        *_hex_points(x, y, HEX_RADIUS - ring * 1.5),
                        fill=color,
                        outline="",
                    )
                x += DX
            y += DY
            row += 1

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.25, now - self._last)
        self._last = now

        age = state.activity_age()
        target = 1.0 if age is not None and age < ACTIVE_SECONDS else 0.0
        step = FADE_SPEED * dt
        if self.fade < target:
            self.fade = min(target, self.fade + step)
        else:
            self.fade = max(target, self.fade - step)

        if self.fade <= 0.002:
            if float(self.root.attributes("-alpha")) != 0.0:
                self.root.attributes("-alpha", 0.0)
        else:
            shimmer = 1.0 + SHIMMER * math.sin((now - self._t0) * 2.4)
            self.root.attributes("-alpha", self.fade * MAX_ALPHA * shimmer)

        self.root.after(TICK_MS, self._tick)

    def run(self) -> None:
        self.root.mainloop()


def _heartbeat() -> None:
    while True:
        try:
            state.touch_overlay_alive()
        except OSError:
            pass
        time.sleep(0.5)


def main() -> None:
    if not state._acquire_overlay_lock():
        return
    threading.Thread(target=_heartbeat, daemon=True).start()
    HexOverlay().run()
