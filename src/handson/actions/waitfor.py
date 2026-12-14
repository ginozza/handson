"""wait_for — block until a UI condition is met."""

from __future__ import annotations

import os
import time
from pathlib import Path

from handson.actions import ocr, windows


def wait_for(
    window: str | None = None,
    window_absent: str | None = None,
    text: str | None = None,
    file_exists: str | None = None,
    timeout: float = 30.0,
    interval: float = 1.0,
) -> dict:
    """Poll until a condition holds or timeout expires.

    Conditions (any combination, ALL must hold):
      window        - a window whose title contains this substring exists
      window_absent - no window title contains this substring
      text          - this text is visible on screen (OCR)
      file_exists   - this path exists
    """
    if not any([window, window_absent, text, file_exists]):
        raise ValueError("wait_for needs at least one condition")
    interval = max(0.5, float(interval))
    timeout = max(1.0, float(timeout))
    deadline = time.monotonic() + timeout
    checks = 0

    while True:
        checks += 1
        ok = True
        detail: dict = {}

        if window is not None:
            titles = [w["title"] for w in windows.list_windows()]
            hit = next((t for t in titles if window.lower() in t.lower()), None)
            detail["window"] = hit
            ok = ok and hit is not None

        if window_absent is not None:
            titles = detail.get("_titles") or [w["title"] for w in windows.list_windows()]
            detail["_titles"] = titles
            gone = not any(window_absent.lower() in t.lower() for t in titles)
            detail["window_absent"] = gone
            ok = ok and gone

        if file_exists is not None:
            exists = Path(os.path.expandvars(file_exists)).exists()
            detail["file_exists"] = exists
            ok = ok and exists

        if text is not None:
            # OCR is expensive (~seconds on full screen); only run when other
            # conditions already pass to save time.
            if ok or not any([window, window_absent, file_exists]):
                found = ocr.find_on_screen(text, min_score=0.35)
                detail["text"] = found["found"]
                ok = ok and found["found"]
            else:
                detail["text"] = None
                ok = False

        if ok:
            detail.pop("_titles", None)
            return {"met": True, "checks": checks, "elapsed_s": round(timeout - (deadline - time.monotonic()), 2), **detail}

        if time.monotonic() >= deadline:
            detail.pop("_titles", None)
            return {"met": False, "checks": checks, "elapsed_s": timeout, **detail}
        time.sleep(interval)
