"""Helpers the line finders share: dash records, rightward runs, reading
a polyline at x, simplifying, the nearest point on a segment.
"""

from __future__ import annotations

import math

from ...model import Point

# a dash drawn as a filled shape: (left end, right end, drawing step)
Dash = tuple[Point, Point, int]


_SAME_POINT_PT = 0.05  # consecutive vertices this close (pt) are one point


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


def simplify(pts: list[Point], tol: float) -> list[Point]:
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


def nearest_on_segment(q: Point, a: Point, b: Point) -> Point:
    """The point of segment ab nearest q."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / L2))
    return (a[0] + t * dx, a[1] + t * dy)
