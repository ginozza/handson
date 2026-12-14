"""Hexagon-border overlay — a translucent green honeycomb frame shown around
the screen edges while Handson is in control.

Hexagons are slightly rotated, partially clipped by the screen edges (as if
they continue off-screen), alternate between filled and outline-only, and a
wave of illumination travels around the border — the same shimmer effect
used by ChatGPT/Gemini loading indicators.

Runs as a detached daemon (`handson overlay`), spawned automatically by the
CLI / MCP / HTTP entry points. It watches the activity file touched by
tools.call_tool and fades the border in while calls are fresh.
"""

from __future__ import annotations

import bisect
import ctypes
import math
import os
import sys
import threading
import time
import tkinter as tk

from handson import state

MAX_ALPHA = 0.5        # low opacity, like a subtle agent indicator
SHIMMER = 0.08         # gentle alpha oscillation while active
FADE_SPEED = 2.0       # alpha units per second
ACTIVE_SECONDS = state.ACTIVE_SECONDS

HEX_R = 9.0            # hexagon circumradius in px
ROT_BASE = 18.0        # base rotation in degrees
DX = math.sqrt(3) * HEX_R      # horizontal grid spacing
DY = 1.5 * HEX_R               # vertical grid spacing
ROW_OFFSET = DX / 2

BAND_OUT = 30.0        # hexagons kept while their center is this close to an edge
WAVE_SPEED = 1400.0    # px/s — illumination wave speed along the perimeter
WAVE_WINDOW = 130.0    # half-width of the lit zone
TICK_MS = 66

_FILL_DIM = "#1a8a4d"
_FILL_LIT = "#c9ffe0"
_LINE_DIM = "#1a8a4d"
_LINE_LIT = "#a4ffc9"
_ORBIT_Ring = "#0f3d24"
_ORBIT_HEAD = "#eafff3"
_ORBIT_TRAIL = ["#8fffc0", "#54d68f", "#2fae68", "#1a8a4d"]
_BG = "#ff00ff"  # color-keyed transparent

ORBIT_RADIUS = 82.0    # orbit circle radius in px
ORBIT_LIFT = 14.0      # how far above the bottom edge the orbit center sits
ORBIT_SPEED = 75.0     # degrees per second
ORBIT_ARC = 58.0       # head arc length in degrees
ORBIT_TRAIL_N = 4      # fading trail segments behind the head

# fluid blob indicator (the default visual)
BLOB_MARGIN = 58.0     # distance of the blob path from screen edges
BLOB_RADIUS = 62.0     # base blob radius in px
BLOB_SPEED = 620.0     # px/s along the perimeter (~one lap per 9 s)
BLOB_POINTS = 80       # polygon resolution
_BLOB_GLOW = "#1c4f9e"
_BLOB_MID = "#2f6fd0"
_BLOB_CORE = "#a8d4ff"


def _virtual_screen() -> tuple[int, int, int, int]:
    u = ctypes.windll.user32
    return (
        u.GetSystemMetrics(76),   # SM_XVIRTUALSCREEN
        u.GetSystemMetrics(77),   # SM_YVIRTUALSCREEN
        u.GetSystemMetrics(78),   # SM_CXVIRTUALSCREEN
        u.GetSystemMetrics(79),   # SM_CYVIRTUALSCREEN
    )


def _clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else hi if v > hi else v


def _arc_pos(x: float, y: float, w: float, h: float) -> float:
    """Position along the perimeter, clockwise from top-left corner.

    Order: top L->R, right T->B, bottom R->L, left B->T.
    """
    dl, dt, dr, db = x, y, w - x, h - y
    m = min(dl, dt, dr, db)
    if m == dt:
        return _clamp(x, 0, w)
    if m == dr:
        return w + _clamp(y, 0, h)
    if m == db:
        return w + h + (w - _clamp(x, 0, w))
    return 2 * w + h + (h - _clamp(y, 0, h))


def _hex_points(cx: float, cy: float, r: float, angle_deg: float) -> list[float]:
    pts: list[float] = []
    for k in range(6):
        a = math.radians(angle_deg + 60 * k)
        pts.extend((cx + r * math.cos(a), cy + r * math.sin(a)))
    return pts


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
        self.perimeter = 2 * (vw + vh)

        self.canvas = tk.Canvas(self.root, bg=_BG, highlightthickness=0)
        self.canvas.pack(fill="both", expand=True)

        self.fade = 0.0
        self._wave_t = 0.0
        self._last = time.monotonic()
        self._t0 = self._last
        self._was_active = False
        self._status_text = ""

        # hexagon honeycomb — kept in code, hidden by default
        # (HANDSON_HEXAGONS=1 to re-enable)
        self._hexes: list[dict] = []
        self._lit: set[int] = set()
        if os.environ.get("HANDSON_HEXAGONS", "0") == "1":
            self._build_hexes()
            self._ss = [e["s"] for e in self._hexes]
        else:
            self._ss = []

        # orbiting arc — kept in code, hidden by default
        # (HANDSON_ORBIT=1 to re-enable)
        self._orbit_angle = 0.0
        self._orbit_items: list[int] = []
        self._orbit_on = os.environ.get("HANDSON_ORBIT", "0") == "1"
        if self._orbit_on:
            self._build_orbit()

        # fluid blue blob — the default indicator
        self._blob_s = 0.0
        self._blob_t = 0.0
        self._build_blob()

        # status label near the bottom edge, above the hexagon band
        self._status_item = self.canvas.create_text(
            self.w // 2, self.h - 46,
            text="", fill="#3dff8f", font=("Segoe UI", 10),
        )
        self.root.after(TICK_MS, self._tick)

    def _build_hexes(self) -> None:
        w, h = self.w, self.h
        c = self.canvas
        row = 0
        y = -HEX_R
        while y <= h + HEX_R:
            offset = ROW_OFFSET if row % 2 else 0.0
            x = -HEX_R + offset
            col = 0
            while x <= w + HEX_R:
                d = min(x, y, w - x, h - y)
                inside = -HEX_R - 2 <= x <= w + HEX_R + 2 and -HEX_R - 2 <= y <= h + HEX_R + 2
                if inside and d < BAND_OUT:
                    # deterministic small rotation jitter per cell
                    jitter = ((col * 31 + row * 17) % 7 - 3) * 1.6
                    angle = ROT_BASE + jitter
                    filled = (col + row) % 2 == 0
                    pts = _hex_points(x, y, HEX_R, angle)
                    if filled:
                        item = c.create_polygon(
                            *pts, fill=_FILL_DIM, outline=""
                        )
                    else:
                        item = c.create_polygon(
                            *pts, fill=_BG, outline=_LINE_DIM, width=1
                        )
                    self._hexes.append({
                        "item": item,
                        "s": _arc_pos(_clamp(x, 0, w), _clamp(y, 0, h), w, h),
                        "filled": filled,
                        "lit": False,
                    })
                x += DX
                col += 1
            y += DY
            row += 1

        self._hexes.sort(key=lambda e: e["s"])
        self._ss = [e["s"] for e in self._hexes]

    def _build_orbit(self) -> None:
        """Circular orbit indicator centered at bottom-center of the screen.

        A faint full ring plus a bright head arc with a fading trail —
        like a comet doing laps while Handson is in control.
        """
        w, h = self.w, self.h
        cx, cy = w / 2, h - ORBIT_LIFT
        r = ORBIT_RADIUS
        x0, y0, x1, y1 = cx - r, cy - r, cx + r, cy + r
        c = self.canvas

        self._orbit_ring = c.create_oval(
            x0, y0, x1, y1, outline=_ORBIT_Ring, width=2
        )
        # head + trail segments, drawn back-to-front so the head is on top
        self._orbit_trail = [
            c.create_arc(
                x0, y0, x1, y1,
                start=0, extent=0,
                style="arc", outline=color, width=width,
            )
            for color, width in zip(
                _ORBIT_TRAIL, [3, 2, 2, 1]
            )
        ]
        self._orbit_head = c.create_arc(
            x0, y0, x1, y1, start=0, extent=0,
            style="arc", outline=_ORBIT_HEAD, width=4,
        )

    def _update_orbit(self, dt: float) -> None:
        if not self._orbit_on:
            return
        self._orbit_angle = (self._orbit_angle + ORBIT_SPEED * dt) % 360.0
        head = self._orbit_angle
        # Tk angles grow clockwise on screen (y-down); trail sits behind head
        for i, item in enumerate(self._orbit_trail):
            lag = (i + 1) * (ORBIT_ARC * 0.55)
            self.canvas.itemconfig(
                item,
                start=(head - lag - ORBIT_ARC * 0.5) % 360,
                extent=ORBIT_ARC * 0.5,
            )
        self.canvas.itemconfig(
            self._orbit_head, start=head % 360, extent=ORBIT_ARC
        )

    # ---- fluid blob ----

    def _perimeter_point(self, s: float) -> tuple[float, float]:
        """Point at distance s along the inset perimeter path, clockwise
        from top-left (same ordering as _arc_pos)."""
        w, h = self.w, self.h
        m = BLOB_MARGIN
        P = self.perimeter
        s %= P
        if s < w:
            return m + s, m
        s -= w
        if s < h:
            return w - m, m + s
        s -= h
        if s < w:
            return w - m - s, h - m
        s -= w
        return m, h - m - s

    def _blob_coords(self, cx: float, cy: float, radius: float,
                     phase: float) -> list[float]:
        """Deformed ellipse: radial modulation with traveling sine waves
        makes the shape wobble like liquid water."""
        pts: list[float] = []
        for k in range(BLOB_POINTS):
            th = 2 * math.pi * k / BLOB_POINTS
            wob = (
                0.17 * math.sin(3 * th + phase * 1.9)
                + 0.11 * math.sin(5 * th - phase * 2.6)
                + 0.07 * math.sin(8 * th + phase * 3.4)
            )
            r = radius * (1 + wob)
            pts.extend((cx + r * math.cos(th), cy + r * 0.8 * math.sin(th)))
        return pts

    def _build_blob(self) -> None:
        c = self.canvas
        # glow -> mid -> core, so the bright core sits on top
        self._blob_glow = c.create_polygon(0, 0, 0, 0, fill=_BLOB_GLOW, outline="")
        self._blob_mid = c.create_polygon(0, 0, 0, 0, fill=_BLOB_MID, outline="")
        self._blob_core = c.create_polygon(0, 0, 0, 0, fill=_BLOB_CORE, outline="")

    def _update_blob(self, dt: float) -> None:
        self._blob_s += BLOB_SPEED * dt
        self._blob_t += dt
        cx, cy = self._perimeter_point(self._blob_s)
        phase = self._blob_t
        c = self.canvas
        c.coords(self._blob_glow, *self._blob_coords(cx, cy, BLOB_RADIUS * 1.55, phase))
        c.coords(self._blob_mid, *self._blob_coords(cx, cy, BLOB_RADIUS * 1.18, phase * 1.3 + 1.1))
        c.coords(self._blob_core, *self._blob_coords(cx, cy, BLOB_RADIUS * 0.82, phase * 0.8 + 2.2))

    def _wave_lit_ids(self) -> set[int]:
        """Item ids inside the illumination window around the wave head."""
        head = self._wave_t % self.perimeter
        P = self.perimeter
        q0 = (head - WAVE_WINDOW) % P
        q1 = (head + WAVE_WINDOW) % P
        spans = [(q0, q1)] if q0 <= q1 else [(q0, P), (0.0, q1)]
        ids = set()
        for r0, r1 in spans:
            i0 = bisect.bisect_left(self._ss, r0)
            i1 = bisect.bisect_right(self._ss, r1)
            for e in self._hexes[i0:i1]:
                ids.add(e["item"])
        return ids

    def _apply_wave(self, lit_ids: set[int]) -> None:
        c = self.canvas
        # turn off previously lit hexagons that are no longer lit
        for item in self._lit - lit_ids:
            e = self._by_item[item]
            if e["filled"]:
                c.itemconfig(item, fill=_FILL_DIM)
            else:
                c.itemconfig(item, outline=_LINE_DIM)
            e["lit"] = False
        # turn on newly lit hexagons
        for item in lit_ids - self._lit:
            e = self._by_item[item]
            if e["filled"]:
                c.itemconfig(item, fill=_FILL_LIT)
            else:
                c.itemconfig(item, outline=_LINE_LIT)
            e["lit"] = True
        self._lit = lit_ids

    @property
    def _by_item(self) -> dict[int, dict]:
        if not hasattr(self, "_by_item_cache"):
            self._by_item_cache = {e["item"]: e for e in self._hexes}
        return self._by_item_cache

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.25, now - self._last)
        self._last = now

        age = state.activity_age()
        active = age is not None and age < ACTIVE_SECONDS
        target = 1.0 if active else 0.0

        if active and not self._was_active:
            _chime()
        self._was_active = active
        self._update_status()
        step = FADE_SPEED * dt
        if self.fade < target:
            self.fade = min(target, self.fade + step)
        else:
            self.fade = max(target, self.fade - step)

        if self.fade <= 0.002:
            if float(self.root.attributes("-alpha")) != 0.0:
                self.root.attributes("-alpha", 0.0)
                # reset lit state so the wave restarts cleanly next time
                if self._lit:
                    self._apply_wave(set())
        else:
            self._wave_t += WAVE_SPEED * dt
            shimmer = 1.0 + SHIMMER * math.sin((now - self._t0) * 2.4)
            self.root.attributes("-alpha", self.fade * MAX_ALPHA * shimmer)
            if self._hexes:
                self._apply_wave(self._wave_lit_ids())
            self._update_orbit(dt)
            self._update_blob(dt)

        self.root.after(TICK_MS, self._tick)

    def _update_status(self) -> None:
        text = state.read_status()
        if text != self._status_text:
            self._status_text = text
            label = f"handson: {text}" if text else ""
            self.canvas.itemconfig(self._status_item, text=label)

    def run(self) -> None:
        self.root.mainloop()


def _chime() -> None:
    """Soft two-tone blip when Handson takes control (Windows only)."""
    if sys.platform != "win32":
        return
    try:
        import winsound

        winsound.Beep(880, 45)
        winsound.Beep(1320, 45)
    except Exception:
        pass


def _heartbeat() -> None:
    while True:
        try:
            state.touch_overlay_alive()
        except OSError:
            pass
        time.sleep(0.5)


def main() -> None:
    if sys.platform != "win32":
        print("handson overlay is currently Windows-only", file=sys.stderr)
        return
    if not state._acquire_overlay_lock():
        return
    threading.Thread(target=_heartbeat, daemon=True).start()
    HexOverlay().run()
