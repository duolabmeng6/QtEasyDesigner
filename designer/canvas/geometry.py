"""Integer form coordinates, independent of DPI and viewport scale."""

from itertools import pairwise

from PySide6.QtCore import QPoint, QRect


def handles(rect):
    x, y, w, h = rect.getRect()
    return {
        "nw": QPoint(x, y),
        "n": QPoint(x + w // 2, y),
        "ne": QPoint(x + w, y),
        "e": QPoint(x + w, y + h // 2),
        "se": QPoint(x + w, y + h),
        "s": QPoint(x + w // 2, y + h),
        "sw": QPoint(x, y + h),
        "w": QPoint(x, y + h // 2),
    }


def resized(r, handle, delta):
    x, y, w, h = r.getRect()
    right, bottom = x + w, y + h
    if "w" in handle:
        x = min(right - 4, x + delta.x())
    if "n" in handle:
        y = min(bottom - 4, y + delta.y())
    if "e" in handle:
        right = max(x + 4, right + delta.x())
    if "s" in handle:
        bottom = max(y + 4, bottom + delta.y())
    return QRect(x, y, min(8192, right - x), min(8192, bottom - y))


def snapping(rect, bounds, siblings, threshold, grid=0, handle=""):
    """Snap edges, centers, sizes and neighboring gaps in form coordinates.

    Sort once on each axis. Comparing every pair of controls is prohibitively
    expensive during a drag. Coordinates on the right/bottom are exclusive.
    """
    correction, guides = [], []
    for axis in (0, 1):
        start, size = rect.getRect()[axis::2]
        side, opposite = ("w", "e") if axis == 0 else ("n", "s")
        if handle and side not in handle and opposite not in handle:
            correction.append(0)
            continue
        edge = start + size if opposite in handle else start
        points = [edge] if handle else [start, start + size // 2, start + size]
        targets = []
        spans = set()
        for r in [bounds, *siblings]:
            base, length = r.getRect()[axis::2]
            targets.extend((base, base + length // 2, base + length))
            if r is not bounds:
                spans.add((base, base + length))
        # Keep edge/center alignment ahead of spacing on an equal-distance tie.
        candidates = [(value - p, value, "") for value in targets for p in points]
        if handle:
            fixed = start if opposite in handle else start + size
            for a, b in spans:
                target = fixed + (b - a if opposite in handle else a - b)
                candidates.append((target - edge, target, f"等{'高' if axis else '宽'} {b - a}"))
        else:
            ordered = sorted(spans)
            for (a, b), (c, d) in pairwise(ordered):
                gap = c - b
                if gap > 0:
                    label = f"{gap} px"
                    candidates.extend(
                        ((d + gap - start, d + gap, label), (a - gap - start - size, a - gap, label))
                    )
                    if gap >= size:
                        middle = b + (gap - size) // 2
                        candidates.append((middle - start, middle, f"{middle - b} px"))
        delta, target, label = min(candidates, key=lambda item: abs(item[0]))
        if abs(delta) <= threshold:
            guides.append((axis, target, label))
        elif grid:
            origin = bounds.getRect()[axis]
            delta = round((edge - origin) / grid) * grid + origin - edge
        else:
            delta = 0
        correction.append(delta)
    return QPoint(*correction), guides
