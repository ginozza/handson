"""Shell command execution."""

from __future__ import annotations

import os
import subprocess
import time

MAX_OUTPUT = 100_000


def launch_app(command: str, args: list[str] | None = None, wait_seconds: float = 1.0) -> dict:
    """Launch a program without waiting for it (e.g. 'notepad.exe', 'calc',
    a URL, or a .py file). Returns immediately after `wait_seconds`."""
    argv = [command] + (args or [])
    proc = subprocess.Popen(
        argv,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        stdin=subprocess.DEVNULL,
        close_fds=True,
    )
    time.sleep(max(0.0, wait_seconds))
    return {"launched": command, "pid": proc.pid, "args": args or []}


def run_command(
    command: str,
    shell: str = "cmd",
    timeout: int = 30,
    cwd: str | None = None,
) -> dict:
    """Run a shell command and capture its output.

    shell: "cmd" -> cmd.exe /c, "powershell" -> powershell -NoProfile -Command.
    """
    if shell == "powershell":
        argv = ["powershell", "-NoProfile", "-NonInteractive", "-Command", command]
        kwargs = {}
    elif shell == "cmd":
        argv = ["cmd", "/c", command]
        kwargs = {}
    else:
        raise ValueError("shell must be 'cmd' or 'powershell'")

    env = dict(os.environ)
    try:
        proc = subprocess.run(
            argv,
            capture_output=True,
            text=True,
            timeout=timeout,
            cwd=cwd,
            env=env,
            **kwargs,
        )
        return {
            "returncode": proc.returncode,
            "stdout": proc.stdout[:MAX_OUTPUT],
            "stderr": proc.stderr[:MAX_OUTPUT],
            "timed_out": False,
        }
    except subprocess.TimeoutExpired as e:
        return {
            "returncode": None,
            "stdout": (e.stdout or "")[:MAX_OUTPUT] if isinstance(e.stdout, str) else "",
            "stderr": (e.stderr or "")[:MAX_OUTPUT] if isinstance(e.stderr, str) else "",
            "timed_out": True,
        }
