"""OCR actions — read text and locate UI elements on screen.

Backend: rapidocr-onnxruntime (offline, no external binaries).
The model loads lazily on first use.
"""

from __future__ import annotations

import io
from typing import Any

import numpy as np
from PIL import ImageGrab

_engine = None


def _ocr():
    global _engine
    if _engine is None:
        from rapidocr_onnxruntime import RapidOCR

        _engine = RapidOCR()
    return _engine


def _grab_array(region: list[int] | None) -> tuple[np.ndarray, int, int]:
    bbox = None
    if region is not None:
        x, y, w, h = region
        bbox = (x, y, x + w, y + h)
    img = ImageGrab.grab(bbox=bbox, all_screens=True)
    return np.array(img), img.width, img.height


def _normalize(results) -> list[dict[str, Any]]:
    items = []
    for box, text, score in results or []:
        xs = [p[0] for p in box]
        ys = [p[1] for p in box]
        left, top = min(xs), min(ys)
        right, bottom = max(xs), max(ys)
        items.append({
            "text": text,
            "score": round(float(score), 3),
            "bbox": {
                "left": round(left, 1), "top": round(top, 1),
                "right": round(right, 1), "bottom": round(bottom, 1),
                "width": round(right - left, 1), "height": round(bottom - top, 1),
            },
            "center": {"x": round((left + right) / 2, 1), "y": round((top + bottom) / 2, 1)},
        })
    # reading order: top-to-bottom, then left-to-right
    items.sort(key=lambda i: (i["bbox"]["top"] // 12, i["bbox"]["left"]))
    return items


def _region_offset(region: list[int] | None) -> tuple[int, int]:
    if region:
        return region[0], region[1]
    return 0, 0


def screen_text(region: list[int] | None = None, min_score: float = 0.5) -> dict:
    """OCR the screen (or a region). Returns full text + positioned items."""
    arr, w, h = _grab_array(region)
    result = _ocr()(arr)
    raw = result[0] if isinstance(result, tuple) else result
    ox, oy = _region_offset(region)
    items = []
    for it in _normalize(raw):
        if it["score"] < min_score:
            continue
        it["bbox"]["left"] += ox
        it["bbox"]["right"] += ox
        it["bbox"]["top"] += oy
        it["bbox"]["bottom"] += oy
        it["center"]["x"] += ox
        it["center"]["y"] += oy
        items.append(it)
    return {
        "text": "\n".join(i["text"] for i in items),
        "items": items,
        "count": len(items),
        "region": region,
        "width": w,
        "height": h,
    }


def find_on_screen(query: str, region: list[int] | None = None,
                   min_score: float = 0.4, all_matches: bool = False) -> dict:
    """Locate text on screen. Returns matches with click-ready center coords."""
    q = query.lower()
    res = screen_text(region=region, min_score=min_score)
    matches = [i for i in res["items"] if q in i["text"].lower()]
    if not all_matches and matches:
        # prefer the highest-confidence match
        matches = [max(matches, key=lambda m: m["score"])]
    return {
        "query": query,
        "found": len(matches) > 0,
        "matches": [
            {
                "text": m["text"],
                "score": m["score"],
                "center": m["center"],
                "bbox": m["bbox"],
            }
            for m in matches
        ],
    }
