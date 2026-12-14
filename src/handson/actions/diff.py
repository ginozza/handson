"""Screenshot comparison."""

from __future__ import annotations

from pathlib import Path

from PIL import Image, ImageChops

from handson import state


def _load(path: str) -> Image.Image:
    return Image.open(path).convert("RGB")


def compare_images(path_a: str, path_b: str, threshold: int = 24,
                   save_diff: str | None = None) -> dict:
    """Compare two screenshots. Returns change ratio and bounding box."""
    a, b = _load(path_a), _load(path_b)
    if a.size != b.size:
        b = b.resize(a.size)
    diff = ImageChops.difference(a, b)
    gray = diff.convert("L")
    mask = gray.point(lambda v: 255 if v > threshold else 0)
    bbox = mask.getbbox()
    hist = mask.histogram()
    changed = hist[255] if len(hist) > 255 else sum(hist[128:])
    total = mask.width * mask.height
    ratio = round(changed / total, 5) if total else 0.0

    out = {"changed_ratio": ratio, "bbox": bbox, "size": list(a.size),
           "identical": bbox is None}
    if save_diff:
        out["diff_path"] = str(_save_diff(diff, save_diff))
    return out


def _save_diff(diff: Image.Image, path: str) -> Path:
    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    diff.save(p, format="PNG")
    return p


def screen_diff(path_a: str | None = None, path_b: str | None = None,
                threshold: int = 24, save_diff: str | None = None) -> dict:
    """Diff two screenshots. With no paths, diffs the last two auto-saved
    screenshots taken via the screenshot tool."""
    if path_a is None or path_b is None:
        shots = state.last_screenshots()
        if len(shots) < 2:
            return {"error": "need at least two screenshots; pass path_a/path_b or take two screenshots first"}
        path_a, path_b = shots[0], shots[1]
    return compare_images(path_a, path_b, threshold=threshold, save_diff=save_diff)
