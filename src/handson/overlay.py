"""Draggable cloud icon overlay for Handson.

Displays the Handson cloud GIF (blue cloud with white border and hand) on the
middle-right edge of the screen, touching the border. No full-screen filters
or extra shapes are drawn — only the transparent-background cloud icon itself,
which the user can drag anywhere on screen.

Runs as a detached daemon (`handson overlay`), spawned automatically by the
CLI / MCP / HTTP entry points. It watches the activity file touched by
tools.call_tool and animates at full opacity while Handson is active.
"""

from __future__ import annotations

import ctypes
import math
import sys
import threading
import time
import tkinter as tk
from collections import deque
from pathlib import Path

from PIL import Image, ImageDraw, ImageTk

from handson import state

CLOUD_SIZE = 76           # rendered cloud window size (px)
ACTIVE_ALPHA = 1.0        # opacity while Handson is actively executing tools
IDLE_ALPHA = 0.72         # subtle opacity when idle so it remains visible & draggable
FADE_SPEED = 3.0          # alpha units per second
ACTIVE_SECONDS = state.ACTIVE_SECONDS
DEFAULT_FRAME_MS = 70

TRASH_SIZE = 68           # trash drop-zone window size (px)
TRASH_BOTTOM_MARGIN = 54  # distance above bottom edge of primary screen
MAGNET_RADIUS = 115.0     # distance (px) where magnetic pull + highlight activate
SNAP_RADIUS = 62.0        # distance (px) where cloud snaps directly onto trash center

_TRANSPARENT_RGB = (1, 2, 3)
_TRANSPARENT_HEX = "#010203"


def _primary_screen() -> tuple[int, int]:
    u = ctypes.windll.user32
    return u.GetSystemMetrics(0), u.GetSystemMetrics(1)


def _virtual_screen() -> tuple[int, int, int, int]:
    u = ctypes.windll.user32
    return (
        u.GetSystemMetrics(76),   # SM_XVIRTUALSCREEN
        u.GetSystemMetrics(77),   # SM_YVIRTUALSCREEN
        u.GetSystemMetrics(78),   # SM_CXVIRTUALSCREEN
        u.GetSystemMetrics(79),   # SM_CYVIRTUALSCREEN
    )


def _render_trash_icon(size: int, active: bool) -> ImageTk.PhotoImage:
    """Render a crisp, 4x-supersampled trash-can badge for the drop zone."""
    ss = 4
    S = size * ss
    fill_bg = (217, 48, 37, 255) if active else (24, 26, 36, 255)
    ring_col = (255, 255, 255, 255) if active else (220, 224, 235, 255)
    icon_col = (255, 255, 255, 255)

    img = Image.new("RGBA", (S, S), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)

    pad = (3 if active else 6) * ss
    ring_w = (3 if active else 2) * ss
    d.ellipse([pad, pad, S - pad, S - pad], fill=fill_bg, outline=ring_col, width=ring_w)

    # Crisp vector trash-can geometry inside the badge
    cx = cy = S // 2
    lw = int(2.2 * ss)

    # Lid handle
    d.rounded_rectangle(
        [cx - 4 * ss, cy - 13 * ss, cx + 4 * ss, cy - 9 * ss],
        radius=2 * ss,
        outline=icon_col,
        width=lw,
    )
    # Lid bar
    d.line([cx - 11 * ss, cy - 9 * ss, cx + 11 * ss, cy - 9 * ss], fill=icon_col, width=lw)
    # Bin body (rounded trapezoid)
    d.polygon(
        [
            (cx - 9 * ss, cy - 6 * ss),
            (cx + 9 * ss, cy - 6 * ss),
            (cx + 7 * ss, cy + 12 * ss),
            (cx - 7 * ss, cy + 12 * ss),
        ],
        outline=icon_col,
        width=lw,
    )
    # Inner ribs
    d.line([cx - 3 * ss, cy - 2 * ss, cx - 2 * ss, cy + 8 * ss], fill=icon_col, width=int(1.8 * ss))
    d.line([cx + 3 * ss, cy - 2 * ss, cx + 2 * ss, cy + 8 * ss], fill=icon_col, width=int(1.8 * ss))

    down = img.resize((size, size), Image.Resampling.LANCZOS)
    # Composite onto transparent key for outer edge without dark fringe
    out = Image.new("RGB", (size, size), _TRANSPARENT_RGB)
    r, g, b, a = down.split()
    mask = a.point(lambda v: 255 if v >= 128 else 0)
    out.paste(Image.merge("RGB", (r, g, b)), (0, 0), mask)
    return ImageTk.PhotoImage(out)


def _clamp(v: int, lo: int, hi: int) -> int:
    return lo if v < lo else hi if v > hi else v


def _magnet_position(
    raw_cx: float,
    raw_cy: float,
    target_cx: float,
    target_cy: float,
    magnet_radius: float = MAGNET_RADIUS,
    snap_radius: float = SNAP_RADIUS,
) -> tuple[float, float, bool]:
    """Apply magnetic pull toward (target_cx, target_cy) when close.

    Returns (cx, cy, is_in_trash).
    """
    dx = target_cx - raw_cx
    dy = target_cy - raw_cy
    dist = math.hypot(dx, dy)
    if dist <= snap_radius:
        return target_cx, target_cy, True
    if dist < magnet_radius:
        # Smooth ease-in pull as cursor gets closer
        t = (magnet_radius - dist) / (magnet_radius - snap_radius)
        pull = t * t * 0.75
        return raw_cx + dx * pull, raw_cy + dy * pull, True
    return raw_cx, raw_cy, False


def _find_gif_path() -> Path | None:
    candidates = [
        Path(__file__).resolve().parent / "assets" / "handson-halo.gif",
    ]
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        candidates.append(Path(meipass) / "handson" / "assets" / "handson-halo.gif")
    candidates.append(Path.home() / "Downloads" / "handson-halo.gif")
    for p in candidates:
        if p.is_file():
            return p
    return None


def _strip_outer_bg(img: Image.Image, tol: int = 95) -> Image.Image:
    """Flood-fill dark background from the image edges and replace with _TRANSPARENT_RGB."""
    rgb = img.convert("RGB")
    w, h = rgb.size
    px = rgb.load()
    bg = px[0, 0]

    def _is_bg(c: tuple[int, int, int]) -> bool:
        return (
            abs(c[0] - bg[0]) <= tol
            and abs(c[1] - bg[1]) <= tol
            and abs(c[2] - bg[2]) <= tol
        )

    visited = bytearray(w * h)
    q: deque[tuple[int, int]] = deque()

    for x in range(w):
        q.append((x, 0))
        q.append((x, h - 1))
    for y in range(1, h - 1):
        q.append((0, y))
        q.append((w - 1, y))

    while q:
        x, y = q.popleft()
        idx = y * w + x
        if visited[idx]:
            continue
        visited[idx] = 1
        if not _is_bg(px[x, y]):
            continue
        px[x, y] = _TRANSPARENT_RGB
        if x > 0:
            q.append((x - 1, y))
        if x + 1 < w:
            q.append((x + 1, y))
        if y > 0:
            q.append((x, y - 1))
        if y + 1 < h:
            q.append((x, y + 1))

    return rgb


def _content_bbox(img: Image.Image, tol: int = 25) -> tuple[int, int, int, int]:
    """Find bounding box of non-background pixels so the cloud touches the screen edge."""
    rgb = img.convert("RGB")
    w, h = rgb.size
    px = rgb.load()
    bg = px[0, 0]
    x0, y0, x1, y1 = w, h, 0, 0
    for y in range(h):
        for x in range(w):
            c = px[x, y]
            if (
                abs(c[0] - bg[0]) > tol
                or abs(c[1] - bg[1]) > tol
                or abs(c[2] - bg[2]) > tol
            ):
                if x < x0:
                    x0 = x
                if y < y0:
                    y0 = y
                if x > x1:
                    x1 = x
                if y > y1:
                    y1 = y
    if x1 <= x0 or y1 <= y0:
        return (0, 0, w, h)
    pad = 2
    return (max(0, x0 - pad), max(0, y0 - pad), min(w, x1 + 1 + pad), min(h, y1 + 1 + pad))


def _load_gif_frames(gif_path: Path, size: int) -> tuple[list[ImageTk.PhotoImage], int]:
    im = Image.open(gif_path)
    n_frames = getattr(im, "n_frames", 1)
    duration = int(im.info.get("duration", DEFAULT_FRAME_MS) or DEFAULT_FRAME_MS)
    duration = max(30, min(duration, 250))

    im.seek(0)
    bbox = _content_bbox(im)
    crop_w = bbox[2] - bbox[0]
    crop_h = bbox[3] - bbox[1]
    scale = min(size / max(1, crop_w), size / max(1, crop_h))
    target_w = max(1, int(round(crop_w * scale)))
    target_h = max(1, int(round(crop_h * scale)))

    frames: list[ImageTk.PhotoImage] = []
    for i in range(n_frames):
        im.seek(i)
        cropped = im.convert("RGB").crop(bbox)
        resized = cropped.resize((target_w, target_h), Image.Resampling.LANCZOS)
        cleaned = _strip_outer_bg(resized)
        canvas_img = Image.new("RGB", (size, size), _TRANSPARENT_RGB)
        ox = size - target_w  # align flush to the right edge
        oy = (size - target_h) // 2
        canvas_img.paste(cleaned, (ox, oy))
        frames.append(ImageTk.PhotoImage(canvas_img))
    return frames, duration


class CloudOverlay:
    def __init__(self) -> None:
        self.root = tk.Tk()
        self.root.overrideredirect(True)
        self.root.attributes("-topmost", True)
        self.root.attributes("-transparentcolor", _TRANSPARENT_HEX)
        self.root.configure(bg=_TRANSPARENT_HEX)
        self.root.attributes("-alpha", IDLE_ALPHA)

        sw, sh = _primary_screen()
        self.win_size = CLOUD_SIZE
        self._win_x = sw - self.win_size
        self._win_y = (sh - self.win_size) // 2
        self.root.geometry(f"{self.win_size}x{self.win_size}+{self._win_x}+{self._win_y}")

        self.frames: list[ImageTk.PhotoImage] = []
        self.frame_ms = DEFAULT_FRAME_MS
        gif_path = _find_gif_path()
        if gif_path is not None:
            self.frames, self.frame_ms = _load_gif_frames(gif_path, self.win_size)

        self.label = tk.Label(
            self.root,
            bg=_TRANSPARENT_HEX,
            bd=0,
            highlightthickness=0,
            cursor="fleur",
        )
        self.label.pack(fill="both", expand=True)
        if self.frames:
            self.label.configure(image=self.frames[0])

        # Draggable by the user
        self._dragging = False
        self._drag_offset = (0, 0)
        self.label.bind("<ButtonPress-1>", self._on_press)
        self.label.bind("<B1-Motion>", self._on_drag)
        self.label.bind("<ButtonRelease-1>", self._on_release)

        self._frame_idx = 0
        self._alpha = IDLE_ALPHA
        self._last = time.monotonic()
        self._was_active = False

        # Trash drop-zone (shown only while dragging)
        self._trash_win: tk.Toplevel | None = None
        self._trash_label: tk.Label | None = None
        self._trash_img_idle = _render_trash_icon(TRASH_SIZE, active=False)
        self._trash_img_active = _render_trash_icon(TRASH_SIZE, active=True)
        self._trash_center = (sw // 2, sh - TRASH_BOTTOM_MARGIN - TRASH_SIZE // 2)
        self._in_trash = False

        self.root.after(self.frame_ms, self._tick)

    def _show_trash(self) -> None:
        if self._trash_win is not None:
            return
        sw, sh = _primary_screen()
        tx = (sw - TRASH_SIZE) // 2
        ty = sh - TRASH_BOTTOM_MARGIN - TRASH_SIZE
        self._trash_center = (tx + TRASH_SIZE // 2, ty + TRASH_SIZE // 2)

        win = tk.Toplevel(self.root)
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.attributes("-transparentcolor", _TRANSPARENT_HEX)
        win.configure(bg=_TRANSPARENT_HEX)
        win.attributes("-alpha", 0.94)
        win.geometry(f"{TRASH_SIZE}x{TRASH_SIZE}+{tx}+{ty}")

        lbl = tk.Label(
            win,
            image=self._trash_img_idle,
            bg=_TRANSPARENT_HEX,
            bd=0,
            highlightthickness=0,
        )
        lbl.pack(fill="both", expand=True)

        self._trash_win = win
        self._trash_label = lbl
        self._in_trash = False
        # Keep the dragged cloud above the trash zone
        self.root.lift()

    def _style_trash(self, active: bool) -> None:
        if self._trash_label is None:
            return
        self._trash_label.configure(
            image=self._trash_img_active if active else self._trash_img_idle
        )

    def _hide_trash(self) -> None:
        if self._trash_win is not None:
            try:
                self._trash_win.destroy()
            except Exception:
                pass
        self._trash_win = None
        self._trash_label = None
        self._in_trash = False

    def _close_overlay(self) -> None:
        self._hide_trash()
        for p in (state.state_dir() / "overlay.lock", state.state_dir() / "overlay.alive"):
            try:
                p.unlink()
            except OSError:
                pass
        self.root.destroy()

    def _on_press(self, event: tk.Event) -> None:
        self._dragging = True
        self._drag_offset = (event.x_root - self._win_x, event.y_root - self._win_y)
        self._show_trash()

    def _on_drag(self, event: tk.Event) -> None:
        if not self._dragging:
            return
        vx, vy, vw, vh = _virtual_screen()
        raw_x = event.x_root - self._drag_offset[0]
        raw_y = event.y_root - self._drag_offset[1]
        raw_cx = raw_x + self.win_size / 2.0
        raw_cy = raw_y + self.win_size / 2.0

        tcx, tcy = self._trash_center
        mag_cx, mag_cy, in_trash = _magnet_position(raw_cx, raw_cy, tcx, tcy)

        if in_trash != self._in_trash:
            self._in_trash = in_trash
            self._style_trash(in_trash)

        new_x = _clamp(int(round(mag_cx - self.win_size / 2.0)), vx, vx + vw - self.win_size)
        new_y = _clamp(int(round(mag_cy - self.win_size / 2.0)), vy, vy + vh - self.win_size)
        self._win_x, self._win_y = new_x, new_y
        self.root.geometry(f"+{new_x}+{new_y}")

    def _on_release(self, _event: tk.Event) -> None:
        self._dragging = False
        if self._in_trash:
            self._close_overlay()
        else:
            self._hide_trash()

    def _tick(self) -> None:
        now = time.monotonic()
        dt = min(0.25, now - self._last)
        self._last = now

        age = state.activity_age()
        active = age is not None and age < ACTIVE_SECONDS

        if active and not self._was_active:
            _chime()
        self._was_active = active

        target_alpha = ACTIVE_ALPHA if active else IDLE_ALPHA
        step = FADE_SPEED * dt
        if self._alpha < target_alpha:
            self._alpha = min(target_alpha, self._alpha + step)
        elif self._alpha > target_alpha:
            self._alpha = max(target_alpha, self._alpha - step)
        self.root.attributes("-alpha", self._alpha)

        if self.frames:
            self._frame_idx = (self._frame_idx + 1) % len(self.frames)
            self.label.configure(image=self.frames[self._frame_idx])

        delay = self.frame_ms if active else int(self.frame_ms * 1.4)
        self.root.after(delay, self._tick)

    def run(self) -> None:
        self.root.mainloop()


# Backwards-compatible alias if imported externally
HexOverlay = CloudOverlay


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
    CloudOverlay().run()
