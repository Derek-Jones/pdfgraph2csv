"""Helpers the line finders share: dash records, rightward runs, reading
a polyline at x, simplifying, the nearest point on a segment.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from ...geometry import path_bbox
from ...model import RGB, Box, Path, Point, Pt

# a dash drawn as a filled shape: (left end, right end, drawing step)
Dash = tuple[Point, Point, int]


SAME_POINT_PT = 0.05  # consecutive vertices this close (pt) are one point


_RIGHTWARD_PT = 0.1  # points running rightward, back by 0.1 pt at most


def rightward(xs: list[float]) -> bool:
    """Do the x positions run left to right (a corner put in a dash gap
    may lie a hair, 0.1 pt, before the dash end it follows)?"""
    return all(b > a - _RIGHTWARD_PT for a, b in zip(xs, xs[1:])) and xs[-1] > xs[0]


def y_along(pts: list[Point], x: float) -> float:
    """The polyline's y at x (the end value just past either end)."""
    if x <= pts[0][0]:
        return pts[0][1]
    for u, v in zip(pts, pts[1:]):
        if u[0] <= x <= v[0]:
            return u[1] if v[0] == u[0] else u[1] + (x - u[0]) / (v[0] - u[0]) * (v[1] - u[1])
    return pts[-1][1]


def simplify(pts: list[Point], tol: Pt) -> list[Point]:
    """Douglas-Peucker: the corners of polyline `pts` to within `tol`."""
    keep = [False] * len(pts)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        i, j = stack.pop()
        a, b = pts[i], pts[j]
        dx, dy = b[0] - a[0], b[1] - a[1]
        L = math.hypot(dx, dy)
        far, k = -1.0, None
        for m in range(i + 1, j):
            q = pts[m]
            d = abs(dx * (q[1] - a[1]) - dy * (q[0] - a[0])) / L if L else math.dist(q, a)
            if d > far:
                far, k = d, m
        if k is not None and far > tol:
            keep[k] = True
            stack += [(i, k), (k, j)]
    return [q for q, kp in zip(pts, keep) if kp]


_BAND_CORNERS_MIN = 10   # a band sampled at five places or more (2612.14811v1-010: 160)
_BAND_ENDS_PT = 0.1      # its trend line from end to end of it, within 0.1 pt (0.0)


def trend_bands(paths: Sequence[Path]) -> dict[RGB, list[Box]]:
    """The boxes of the filled outlines that may be a trend's interval, by
    colour (level_trend)."""
    out: dict[RGB, list[Box]] = {}
    for p in paths:
        if p.fill and p.fill_rgb is not None and len(p.subpaths) == 1 and len(p.subpaths[0].segs) >= _BAND_CORNERS_MIN:
            out.setdefault(p.fill_rgb, []).append(path_bbox(p))
    return out


def level_trend(pts: Sequence[Point], rgb: RGB | None, bands: dict[RGB, list[Box]]) -> bool:
    """Does a level stroke run along the middle of a filled band of its
    colour (`bands`: trend_bands), from end to end: a fitted trend with no slope and its interval, no
    grid line (2612.14811v1-010's panel j)?"""
    if rgb is None or rgb not in bands or len(pts) < 2 or max(q[1] for q in pts) - min(q[1] for q in pts) > SAME_POINT_PT:
        return False
    x0, x1, y = min(q[0] for q in pts), max(q[0] for q in pts), pts[0][1]
    return any(abs(b[0] - x0) <= _BAND_ENDS_PT and abs(b[2] - x1) <= _BAND_ENDS_PT and b[1] < y < b[3] for b in bands[rgb])
