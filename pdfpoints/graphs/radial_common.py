"""What the charts without x and y axes share: a found chart (Chart), a ring of
a polar or radar chart (Ring), and a subpath's distinct corners.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TypedDict

from ..model import (
    Box,
    LinearMap,
    Point,
    Pt,
    ScaleAxis,
    Symbol,
)
from ..scales import map_number

_MERGE_PT = 0.01         # corners within 0.01 pt are one


def distinct_corners(sp_pts: Sequence[Point]) -> list[Point]:
    """A subpath's corners less repeats (and less the closing corner)."""
    q: list[Point] = []
    for v in sp_pts:
        if not q or math.dist(v, q[-1]) >= _MERGE_PT:
            q.append(v)
    if len(q) > 2 and math.dist(q[0], q[-1]) < _MERGE_PT:
        q.pop()
    return q


class Ring:
    """A grid ring: a circle, or a regular polygon (a radar chart's grid),
    round (cx, cy) at radius r; `n` its corners (0 for a circle) and
    `angles` their directions (degrees)."""

    def __init__(self, idx: int, cx: float, cy: float, r: float, n: int, angles: list[float]) -> None:
        self.idx, self.cx, self.cy, self.r, self.n, self.angles = idx, cx, cy, r, n, angles


_ANGLE_ZERO = 1e-5       # an angle within 1e-5 degrees of 0 (or 360) is 0
_ANGLE_ZERO_PT = 0.002   # (or within 0.002 pt of its direction)


class TernarySide(TypedDict):
    """A side of a ternary plot (graphs.ternary): its number round the
    triangle, the corner its values rise towards, its values at its two
    ends (low v0, high top), the scale and labels along it from its start
    `a` to its end `b`, and its length."""
    side: int
    corner: int
    v0: float
    top: float
    map: LinearMap
    ticks: list[tuple[float, float]]
    a: Point
    b: Point
    length: float


class Chart:
    """A polar, radar or ternary chart found on a page: its kind, region
    (`box`) and the scales that turn a page position into its values."""

    def __init__(self, kind: str, box: Box) -> None:
        self.kind = kind
        self.box = box
        self.cx = self.cy = self.big = 0.0
        self.rmap: LinearMap | None = None
        self.radial_ticks: list[tuple[float, float]] = []   # (radius, value) of its labels
        self.turn: tuple[float, float] = (1.0, 0.0)
        self.angle_ticks: list[float] = []
        self.spokes: list[tuple[float, str]] = []           # radar: (direction, category)
        self.grid: set[int] = set()                         # drawing steps of its grid
        self.corners: list[Point] = []                      # ternary: A, B, C
        self.sides: list[TernarySide] = []                  # ternary: per side (bottom, right, left)
        self.symbols: list[Symbol] = []
        self.parallel: list[tuple[float, str, ScaleAxis]] = []  # parallel: (x of each axis, its name, the axis)
        self.label_box: Box = box                           # its box and labels (its graph's box)
        self.labels: set[int] = set()                       # ids of its scales' labels (no titles)

    # polar and radar
    def inside(self, x: float, y: float, slack: Pt = 0.0) -> bool:
        if self.kind == "parallel":
            x0, y0, x1, y1 = self.box
            mx, my = slack * (x1 - x0) + _ON_AXIS_PT, slack * (y1 - y0) + _ON_AXIS_PT
            return x0 - mx <= x <= x1 + mx and y0 - my <= y <= y1 + my
        if self.kind == "ternary":
            w = self.weights(x, y)
            return min(w) >= -slack
        return math.hypot(x - self.cx, y - self.cy) <= self.big * (1 + slack)

    def radius_value(self, x: float, y: float) -> float:
        assert self.rmap is not None
        return map_number(self.rmap, math.hypot(x - self.cx, y - self.cy))

    def angle_value(self, x: float, y: float) -> float:
        phi = math.degrees(math.atan2(y - self.cy, x - self.cx))
        v = (self.turn[0] * phi + self.turn[1]) % 360
        # (within 1e-5 degrees of 0, or 0.002 pt of its direction at this
        # radius: rsvg rounds coordinates, its 0 degree points read 359.9998
        # at 125 pt - the user's matplotlib-svg-rsvg-kinds page 6)
        r = math.hypot(x - self.cx, y - self.cy)
        zero = max(_ANGLE_ZERO, math.degrees(_ANGLE_ZERO_PT / r)) if r > 0 else _ANGLE_ZERO
        return 0.0 if abs(v - 360) < zero or abs(v) < zero else v

    def axis_at(self, x: float) -> int | None:
        """The parallel axis a point at x stands on (within 1 pt)."""
        for k, (ax, _name, _a) in enumerate(self.parallel):
            if abs(x - ax) <= _ON_AXIS_PT:
                return k
        return None

    def spoke_of(self, x: float, y: float) -> tuple[int, str]:
        """(rank clockwise from the top, category) of the spoke nearest the
        direction of (x, y)."""
        phi = math.degrees(math.atan2(y - self.cy, x - self.cx)) % 360
        k = min(range(len(self.spokes)), key=lambda i: abs((self.spokes[i][0] - phi + 180) % 360 - 180))
        return k, self.spokes[k][1]

    # ternary
    def weights(self, x: float, y: float) -> tuple[float, float, float]:
        (ax, ay), (bx, by), (cx, cy) = self.corners
        det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        wa = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / det
        wb = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / det
        return wa, wb, 1.0 - wa - wb

    def components(self, x: float, y: float) -> list[float]:
        """The value of each side's component (bottom, right, left) at
        (x, y): v0 + (S - v0) * weight of the corner its labels rise to."""
        w = self.weights(x, y)
        return [sd["v0"] + (sd["top"] - sd["v0"]) * w[sd["corner"]] for sd in self.sides]


_ON_AXIS_PT = 1.0        # a point on a parallel axis: within 1 pt of its line
