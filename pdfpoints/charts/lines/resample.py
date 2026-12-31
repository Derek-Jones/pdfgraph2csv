"""Corners put where the chart has them: on a common x grid (regrid)
or at the middle of each category slot (at_slots).
"""

from __future__ import annotations

import math

from ...geometry import polyline_distance
from ...model import AnyLine, GraphOut, Point, Pt, StrokePiece
from .shared import rightward, y_along

_GRID_MIN = 5  # a gridded series has 5 points or more


def _grid_of(pts: list[Point], tol: Pt = 0.35) -> Point | None:
    """The evenly spaced x positions (first x, step) on which a polyline
    running left to right has a vertex at every one: the finest such grid
    from its first to its last vertex, of four steps or more and steps of
    1 pt or more.  None if there is none."""
    xs = [q[0] for q in pts]
    if len(xs) < _GRID_MIN or not rightward(xs):
        return None
    a, b = xs[0], xs[-1]
    for m in range(len(xs) - 1, 3, -1):
        d = (b - a) / m
        if d < 1.0:
            continue
        j = 0
        for k in range(m + 1):
            x = a + k * d
            while j < len(xs) and xs[j] < x - tol:
                j += 1
            if j == len(xs) or abs(xs[j] - x) > tol:
                break
        else:
            return a, d
    return None


_SLOT_REACH = 0.35   # a traced line read at the slots within 0.35 of one past its ends (Ernkvist_PhD-090)


def slot_places(graph: GraphOut, x_lo: float, x_hi: float) -> list[float] | None:
    """The page x of the middle of each slot of an x scale whose ticks part
    categories (labels between them: scales.category_slot_number) from
    x_lo to x_hi, reaching 0.35 of a slot past either; None on any other
    x axis."""
    m = graph["x"]["map"]
    step, at = m.get("between", (0.0, 0.0))
    if not step or m["kind"] != "linear" or not m["a"]:
        return None
    a, b = m["a"], m["b"]
    width = abs(step / a)                    # one slot, in points

    def k_of(x: float) -> float:
        return float((a * x + b - at) / step)    # (the slot number at page x)
    k0 = math.ceil(min(k_of(x_lo - _SLOT_REACH * width), k_of(x_lo + _SLOT_REACH * width)))
    k1 = math.floor(max(k_of(x_hi + _SLOT_REACH * width), k_of(x_hi - _SLOT_REACH * width)))
    return sorted((at + k * step - b) / a for k in range(k0, k1 + 1))


def at_slots(graph: GraphOut, s: AnyLine) -> AnyLine:
    """A line traced from dashes or outlines, on an x scale whose ticks part
    categories, labels between them: read at the middle of each slot it
    spans (slot_places), as such a chart has its corners there only
    (Ernkvist_PhD-090's Excel lines, outlined, round-capped and dashed,
    one point a year: their traced corners fell between the years, and
    the years labelled every other one).  Other lines as they are."""
    # (a traced centre line may step back a little where it turns: read in
    # order of x)
    pts = sorted(s["pts"])
    if len(pts) < 2 or pts[-1][0] <= pts[0][0]:
        return s
    xs = slot_places(graph, pts[0][0], pts[-1][0])
    if xs is None:
        return s
    # (none in a dashed line's holes: values missing)
    xs = [x for x in xs if not any(u < x < v for u, v in s.get("holes", ()))]
    if len(xs) < 2:
        return s
    return {**s, "pts": [(x, y_along(pts, x)) for x in xs]}


_REGRID_PIECES = 0.8  # pieces of a series stroked one by one: 80% of its segments


def regrid(series: list[StrokePiece], tol: Pt = 0.35, near: Pt = 0.4) -> list[StrokePiece]:
    """Lines printed with extra vertices (Sovinsky-paper-017: PDF-XChange
    splits Stata's lines into pieces of at most about 12 pt, adds a vertex
    just before most corners and rounds every vertex to about 0.2 pt; its
    dashed line has a vertex at every dash end).  When one of the graph's
    stroked lines has a vertex at every point of an evenly spaced x grid
    (_grid_of) - a time series' quarters - each stroked line running left
    to right is read at the grid's points within its x range, provided
    that it starts and ends on a grid point and every one of its vertices
    lies within `near` of the line so read (no corner is lost).  A line
    whose vertices are all on the grid is unchanged."""
    def read(s: StrokePiece, a: float, d: float) -> list[Point] | None:
        pts = s["pts"]
        xs = [q[0] for q in pts]
        k0, k1 = math.ceil((xs[0] - a - tol) / d), math.floor((xs[-1] - a + tol) / d)
        if not (rightward(xs) and k1 - k0 >= 3 and
                abs(a + k0 * d - xs[0]) <= tol and abs(a + k1 * d - xs[-1]) <= tol):
            return None
        samp = [(a + k * d, y_along(pts, a + k * d)) for k in range(k0, k1 + 1)]
        samp[0], samp[-1] = pts[0], pts[-1]
        # (only the pieces a vertex may be `near` along x; the end ones moved by up to tol)
        slack = near + tol

        def kept(q: Point) -> bool:
            k = max(0, math.floor((q[0] - slack - a) / d) - k0)
            return polyline_distance(q, samp[k:max(0, math.floor((q[0] + slack - a) / d) - k0) + 2]) <= near
        return samp if len(samp) < len(pts) and all(map(kept, pts)) else None

    # only lines printed piece by piece (a path for each segment or dash,
    # nearly: a polyline drawn as one path has no printer's vertices, and
    # a dense curve has a vertex near every point of many grids)
    def printed(s: StrokePiece) -> bool:
        return s.get("pieces", 1) >= _REGRID_PIECES * (len(s["pts"]) - 1)
    # the grid that reads the most lines (a coarser one on a tie: a dense
    # dashed chain may have a vertex at every point of a fine grid too)
    best = None
    for g in {g for s in series if printed(s) and (g := _grid_of(s["pts"], tol))}:
        reads = [read(s, *g) if printed(s) else None for s in series]
        n = sum(r is not None for r in reads)
        if n and (best is None or (n, g[1]) > (best[0], best[1])):
            best = (n, g[1], reads)
    if best is None:
        return series
    return [{**s, "pts": r} if r is not None else s for s, r in zip(series, best[2])]
