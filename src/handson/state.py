"""Shared state: activity heartbeat and overlay process management.

All surfaces (CLI, MCP, HTTP) funnel through tools.call_tool, which touches
the activity file. The overlay daemon watches it and shows the hexagon border
while activity is fresh.
"""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

ACTIVE_SECONDS = 2.0          # activity younger than this => agent is in control
OVERLAY_ALIVE_SECONDS = 3.0   # overlay heartbeat freshness


def state_dir() -> Path:
    override = os.environ.get("HANDSON_STATE_DIR")
    d = Path(override) if override else Path.home() / ".handson"
    d.mkdir(parents=True, exist_ok=True)
    return d


def activity_path() -> Path:
    return state_dir() / "activity"


def touch_activity() -> None:
    p = activity_path()
    p.parent.mkdir(parents=True, exist_ok=True)
    p.touch()


def activity_age() -> float | None:
    try:
        return time.time() - activity_path().stat().st_mtime
    except OSError:
        return None


def _overlay_alive_path() -> Path:
    return state_dir() / "overlay.alive"


def touch_overlay_alive() -> None:
    _overlay_alive_path().touch()


def status_path() -> Path:
    return state_dir() / "status"


def write_status(text: str) -> None:
    """What the agent is currently doing — shown by the overlay."""
    try:
        status_path().write_text(text[:120], encoding="utf-8")
    except OSError:
        pass


def read_status() -> str:
    try:
        return status_path().read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def clear_status() -> None:
    try:
        status_path().unlink()
    except OSError:
        pass


def last_shots_path() -> Path:
    return state_dir() / "last_shots.json"


def record_screenshot(path: str) -> None:
    """Track the two most recent screenshots for screen_diff."""
    import json

    try:
        p = last_shots_path()
        shots = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
        shots = [s for s in shots if Path(s).exists()]
        shots.append(path)
        shots = shots[-2:]
        p.write_text(json.dumps(shots), encoding="utf-8")
    except (OSError, json.JSONDecodeError):
        pass


def last_screenshots() -> list[str]:
    import json

    try:
        p = last_shots_path()
        shots = json.loads(p.read_text(encoding="utf-8")) if p.exists() else []
        return [s for s in shots if Path(s).exists()][-2:]
    except (OSError, json.JSONDecodeError):
        return []


def overlay_is_running() -> bool:
    try:
        return time.time() - _overlay_alive_path().stat().st_mtime < OVERLAY_ALIVE_SECONDS
    except OSError:
        return False


def _pid_alive(pid: int) -> bool:
    if pid <= 0:
        return False
    try:
        import ctypes

        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = ctypes.windll.kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return False
        ctypes.windll.kernel32.CloseHandle(handle)
        return True
    except Exception:
        return False


def _acquire_overlay_lock() -> bool:
    """O_EXCL lockfile containing our pid. Returns False if another live
    overlay already holds it."""
    lock = state_dir() / "overlay.lock"
    for _ in range(2):
        try:
            fd = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
            with os.fdopen(fd, "w") as f:
                f.write(str(os.getpid()))
            return True
        except FileExistsError:
            try:
                pid = int(lock.read_text().strip() or "0")
            except (OSError, ValueError):
                pid = 0
            if _pid_alive(pid):
                return False
            try:
                lock.unlink()
            except OSError:
                return False
    return False


def ensure_overlay() -> bool:
    """Spawn the hexagon-border overlay daemon if it isn't running.

    Disabled with HANDSON_OVERLAY=0. Safe to call repeatedly."""
    if os.environ.get("HANDSON_OVERLAY", "").lower() in {"0", "false", "off"}:
        return False
    if overlay_is_running():
        return True
    cmd = [sys.executable, "-m", "handson", "overlay"]
    flags = 0
    if sys.platform == "win32":
        flags = (
            subprocess.CREATE_NEW_PROCESS_GROUP
            | subprocess.DETACHED_PROCESS
            | subprocess.CREATE_NO_WINDOW
        )
    try:
        subprocess.Popen(
            cmd,
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            close_fds=True,
            creationflags=flags,
        )
        return True
    except OSError:
        return False
