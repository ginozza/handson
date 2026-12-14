"""Snake-border overlay — a translucent animated green border shown around
the screen while Handson is in control, fading in/out like an agent-mode
indicator.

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

MAX_ALPHA = 0.38       # low opacity, like a subtle agent indicator
FADE_SPEED = 2.0       # alpha units per second
ACTIVE_SECONDS = state.ACTIVE_SECONDS
EDGE_MARGIN = 12       # px distance of the snake from the screen edge
WAVE_AMP = 5.0         # snake amplitude in px
WAVE_LEN = 110.0       # wavelength in px
WAVE_SPEED = 2.6       # radians per second (crawl speed)
STEP = 8               # px between sampled points
TICK_MS = 66

_C = {
    "bright": "#3dff8f",
    "dim": "#177a44",
    "faint": "#0d4d2a",
}
_BG = "#ff00ff"  # color-keyed transparent

# (edge, color, width, amp, phase_off, inset)
# edge: "top" | "bottom" | "left" | "right"
WAVES = [
    ("top", _C["bright"], 3, WAVE_AMP, 0.0, 0),
    ("bottom", _C["bright"], 3, WAVE_AMP, math.pi, 0),
    ("left", _C["bright"], 3, WAVE_AMP, math.pi / 2, 0),
    ("right", _C["bright"], 3, WAVE_AMP, -math.pi / 2, 0),
    ("top", _C["dim"], 1, WAVE_AMP * 0.6, 1.7, 6),
    ("bottom", _C["dim"], 1, WAVE_AMP * 0.6, 1.7 + math.pi, 6),
    ("left", _C["dim"], 1, WAVE_AMP * 0.6, 1.7 + math.pi / 2, 6),
    ("right", _C["dim"], 1, WAVE_AMP * 0.6, 1.7 - math.pi / 2, 6),
]


def _virtual_screen() -> tuple[int, int, int, int]:
    u = ctypes.windll.user32
    return (
        u.GetSystemMetrics(76),   # SM_XVIRTUALSCREEN
        u.GetSystemMetrics(77),   # SM_YVIRTUALSCREEN
        u.GetSystemMetrics(78),   # SM_CXVIRTUALSCREEN
        u.GetSystemMetrics(79),   # SM_CYVIRTUALSCREEN
    )


class SnakeOverlay:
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
        self.phase = 0.0
        self._last = time.monotonic()
        self._items: list[tuple[int, str, float, float, int]] = []
        self._build_items()
        self.root.after(TICK_MS, self._tick)

    def _build_items(self) -> None:
        m = EDGE_MARGIN
        c = self.canvas
        w, h = self.w, self.h

        # faint straight hairline border
        c.create_line(m, m, w - m, m, fill=_C["faint"], width=1)
        c.create_line(w - m, m, w - m, h - m, fill=_C["faint"], width=1)
        c.create_line(w - m, h - m, m, h - m, fill=_C["faint"], width=1)
        c.create_line(m, h - m, m, m, fill=_C["faint"], width=1)

        for edge, color, width, amp, phase_off, inset in WAVES:
            item = c.create_line(0, 0, 0, 0, fill=color, width=width, smooth=False)
            self._items.append((item, edge, amp, phase_off, inset))

    def _edge_coords(self, edge: str, amp: float, phase_off: float, inset: int) -> list[float]:
        w, h = self.w, self.h
        m = EDGE_MARGIN + inset
        phase = self.phase + phase_off
        pts: list[float] = []

        if edge in ("top", "bottom"):
            y_base = m if edge == "top" else h - m
            s = 1.0 if edge == "top" else -1.0
            x = m
            while x <= w - m:
                y = y_base + s * amp * math.sin(2 * math.pi * x / WAVE_LEN + phase)
                pts.extend((x, y))
                x += STEP
        else:
            x_base = m if edge == "left" else w - m
            s = 1.0 if edge == "left" else -1.0
            y = m
            while y <= h - m:
                x = x_base + s * amp * math.sin(2 * math.pi * y / WAVE_LEN + phase)
                pts.extend((x, y))
                y += STEP
        return pts

    def _redraw(self) -> None:
        for item, edge, amp, phase_off, inset in self._items:
            self.canvas.coords(item, *self._edge_coords(edge, amp, phase_off, inset))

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

        alpha = self.fade * MAX_ALPHA
        if alpha <= 0.002:
            if float(self.root.attributes("-alpha")) != 0.0:
                self.root.attributes("-alpha", 0.0)
        else:
            self.root.attributes("-alpha", alpha)
            self.phase += WAVE_SPEED * dt
            self._redraw()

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
    SnakeOverlay().run()
