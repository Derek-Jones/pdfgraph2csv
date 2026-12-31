"""Small geometry helpers shared by all analysis steps: bounding boxes,
flattening of Bezier subpaths, recognising axis-aligned segments and
rectangles, areas, distances and frame rotations (PDF matrices: see
pdfminer.utils.mult_matrix and apply_matrix_pt).
"""

from __future__ import annotations

import itertools
import math
import statistics
from collections.abc import Iterable, Iterator, Sequence
from typing import Callable, TypeVar, cast, overload

from .model import (
    QUARTERS,
    Box,
    GraphGeometry,
    Line,
    LineWay,
    Path,
    Point,
    Poly,
    Pt,
    Seg,
    Segs,
    Subpath,
    Symbol,
    Text,
    Turn,
    up_of,
)

_SEG_L = ord("l")  # the kind byte of a straight segment (model.Segs)


# A subpath is {"start": (x, y), "segs": [("l", p) | ("c", p1, p2, p3)],
# "closed": bool}.  Most tests on shapes need one of two point lists: the
# corners (where each segment ends) or every point including the Bezier
# control points, whose bounding box always contains the curve.

def vertices(sp: Subpath) -> list[Point]:
    """The start of a subpath and the end of each segment: the corners of a
    polygon (of a curved outline, the points where its curves meet)."""
    return [sp.start] + sp.segs.ends()


def control_points(sp: Subpath) -> list[Point]:
    """Every point that defines a subpath, Bezier control points included:
    their bounding box contains the whole outline."""
    return [sp.start] + sp.segs.points()


def subpath_bbox(sp: Subpath) -> Box:
    """(x0, y0, x1, y1) enclosing a subpath (from its control points),
    worked out once per subpath (subpaths are never changed: ThomasBockPhD-
    073 asked 2.8 million times for the boxes of 613 000 subpaths)."""
    try:
        return sp._box
    except AttributeError:
        b = sp._box = sp.segs.box_from(sp.start)
        return b


def single_line(sp: Subpath) -> tuple[Point, Point] | None:
    """(start, end) of a subpath that is one straight segment, else None."""
    end = sp.segs.single_line_end()
    return None if end is None else (sp.start, end)


def line_strokes(paths: Iterable[Path], open_only: bool = False) -> Iterator[tuple[Path, tuple[Point, Point]]]:
    """Each path with (start, end) of each of its subpaths that is one straight segment, in the
    stroked paths with no fill (with `open_only`, not the closed ones).
    (The loop the error bars, stems, break marks, stroke markers, bar
    marks and arrow shafts each had, 2026-12-20.)"""
    for p in paths:
        if not p.stroke or p.fill:
            continue
        for sp in p.subpaths:
            if open_only and sp.closed:
                continue
            seg = single_line(sp)
            if seg is not None:
                yield p, seg


def level_line(p: Path, tol: Pt) -> tuple[float, float, float] | None:
    """A stroked, unfilled path that is one horizontal segment (its ends'
    heights within `tol`): (x0, x1, y), else None."""
    if not p.stroke or p.fill or len(p.subpaths) != 1:
        return None
    ends = single_line(p.subpaths[0])
    if ends is None:
        return None
    (ax, ay), (bx, by) = ends
    if abs(ay - by) > tol:
        return None
    return min(ax, bx), max(ax, bx), (ay + by) / 2


def is_polygon(sp: Subpath) -> bool:
    """A subpath of straight segments only (and at least one)."""
    return sp.segs.straight()


_BOX_TOL_PT = 0.5  # a rectangle's corners on its box within 0.5 pt


def box_of(sp: Subpath, tol: Pt = _BOX_TOL_PT) -> Box | None:
    """An axis-aligned box drawn as a 4- or 5-point polygon whose corners
    lie within `tol` of its bounding box's corners -> (x0, y0, x1, y1), else
    None.  Looser than rect_of: boxes round notes and table rules come from
    many programs, some writing coordinates with few decimals."""
    if not is_polygon(sp):
        return None
    v = vertices(sp)
    if not 4 <= len(v) <= 5:
        return None
    x0, y0, x1, y1 = bbox_of(v)
    if any(min(abs(q[0] - x0), abs(q[0] - x1)) > tol or min(abs(q[1] - y0), abs(q[1] - y1)) > tol
           for q in v):
        return None
    return x0, y0, x1, y1


def exact_sum(values: Iterable[float]) -> float:
    """The sum of decimal numbers, rounded once at the end (math.fsum): the
    same on every Python.  The built-in sum() rounds at each step before
    Python 3.12 and not since; the last digit of a mean could tip a close
    comparison (0609184v2-002: twelve markers fewer on 3.11, the same
    libraries).  tests/check_layers.py allows sum() for whole numbers only."""
    vs = list(values)
    try:
        return math.fsum(vs)
    except (OverflowError, ValueError):       # (infinite numbers in a broken file)
        return float(sum(vs))                 # whole numbers


@overload
def median(values: Iterable[float]) -> float: ...
@overload
def median(values: Iterable[float], default: float) -> float: ...
@overload
def median(values: Iterable[float], default: None) -> float | None: ...


def median(values: Iterable[float], default: float | None = None) -> float | None:
    """The middle value (the upper one of an even count:
    statistics.median_high), or `default` for none (typed float when no
    default is given: callers pass at least one value).  Medians, not means, are
    used throughout for sizes and gaps: one stray glyph or a missing tick
    must not move the typical value."""
    vs = list(values)
    return statistics.median_high(vs) if vs else default


def tolerance(pt: float, frac: float, span: float) -> float:
    """A tolerance of `pt` points or `frac` of `span`, whichever is larger
    (the form of most of the package's tolerances: max(_X_PT, _X_FRAC *
    span))."""
    return max(pt, frac * span)


def width(b: Box) -> float:
    """The width of box b (x0, y0, x1, y1)."""
    return b[2] - b[0]


def height(b: Box) -> float:
    """The height of box b (x0, y0, x1, y1)."""
    return b[3] - b[1]


def mid_x(b: Box) -> float:
    """The middle of box b across x."""
    return (b[0] + b[2]) / 2


def mid_y(b: Box) -> float:
    """The middle of box b up y."""
    return (b[1] + b[3]) / 2


def mid_point(b: Box) -> Point:
    """The middle of a box."""
    return (b[0] + b[2]) / 2, (b[1] + b[3]) / 2


def longer_side(b: Box) -> float:
    """The larger of a box's width and height."""
    return max(b[2] - b[0], b[3] - b[1])


def shorter_side(b: Box) -> float:
    """The smaller of a box's width and height."""
    return min(b[2] - b[0], b[3] - b[1])


def steps_between(places: Sequence[float]) -> list[float]:
    """The steps from each of some places to the next."""
    return [b - a for a, b in zip(places, places[1:])]


def rectilinear(corners: Sequence[Point]) -> bool:
    """Is every side of a closed outline level or upright?"""
    return all(abs(a[0] - b[0]) < _SQUARE_PT or abs(a[1] - b[1]) < _SQUARE_PT for a, b in zip(corners, [*corners[1:], *corners[:1]]))


_SQUARE_PT = 1e-3        # a level or upright side: its ends within 0.001 pt


def as_box(b: Sequence[float]) -> Box:
    """The first four of b's numbers as a Box."""
    return (b[0], b[1], b[2], b[3])


def swap_xy(b: Box, swap: bool = True) -> Box:
    """A box with x and y swapped (left as it is without `swap`)."""
    return (b[1], b[0], b[3], b[2]) if swap else b


def distinct_places(vals: Iterable[float], near: Pt) -> list[float]:
    """The places among vals in increasing order, those within `near` of
    one kept taken for it."""
    out: list[float] = []
    for v in sorted(vals):
        if not out or v - out[-1] > near:
            out.append(v)
    return out


def inside_rect(rect: Box, x: float, y: float, slack: Pt = 0.0) -> bool:
    """Whether (x, y) lies in rect, widened by `slack` on every side."""
    return rect[0] - slack <= x <= rect[2] + slack and rect[1] - slack <= y <= rect[3] + slack


def baseline(t: Text) -> tuple[Point, float]:
    """The direction a text runs in, of length 1, and how long it is ((0,
    0) and 0 for a text of no length)."""
    dx, dy = t.p1[0] - t.p0[0], t.p1[1] - t.p0[1]
    n = math.hypot(dx, dy)
    return ((dx / n, dy / n), n) if n > _NO_LENGTH_PT else ((0.0, 0.0), 0.0)


def along_across(a: Point, b: Point, way: Point) -> Point:
    """How far b is from a along the direction `way` (of length 1), and to
    its left."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    return dx * way[0] + dy * way[1], dy * way[0] - dx * way[1]


def straight_curve(a: Point, seg: Seg, tol: Pt) -> bool:
    """Is a curve from `a` a straight line drawn as one, its control
    points on its chord within `tol`?  (A line is.)"""
    if seg[0] == "l":
        return True
    b = seg[3]
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = math.hypot(dx, dy)
    return all((abs(dx * (c[1] - a[1]) - dy * (c[0] - a[0])) / n if n else math.dist(c, a)) <= tol for c in seg[1:3])


_NO_LENGTH_PT = 1e-9     # a text of no length


def marks_in(rect: Box, marks: Iterable[Symbol]) -> list[Symbol]:
    """The marks whose middle is in a box, its edges included."""
    x0, y0, x1, y1 = rect
    return [s for s in marks if x0 <= s.cx <= x1 and y0 <= s.cy <= y1]


def quarter_of(t: Text, within: float) -> Turn | None:
    """The quarter turn (0, 90, -90 or 180) a text reads at, within
    `within` degrees of it; None for a slanted one."""
    ux, uy = up_of(t)
    if not (ux or uy):
        return None
    a = math.degrees(math.atan2(-ux, uy))
    r = min(QUARTERS, key=lambda r: abs((a - r + 180) % 360 - 180))
    return r if abs((a - r + 180) % 360 - 180) <= within else None


def in_a_plot(graphs: Iterable[GraphGeometry], x: float, y: float) -> bool:
    """Whether (x, y) lies in the plot of one of the graphs."""
    for g in graphs:                      # (a loop, not any(): asked for every mark of a page)
        r = g["rect"]
        if r[0] <= x <= r[2] and r[1] <= y <= r[3]:
            return True
    return False


ENCLOSE_SLACK_PT = 0.5  # a box inside another with 0.5 pt to spare


def encloses(outer: Box, inner: Box, slack: Pt = ENCLOSE_SLACK_PT) -> bool:
    """Whether box `outer` (widened by `slack`) contains box `inner`."""
    return (outer[0] - slack <= inner[0] and inner[2] <= outer[2] + slack and
            outer[1] - slack <= inner[1] and inner[3] <= outer[3] + slack)


def polygon_area(poly: Sequence[Point]) -> float:
    """Signed area of a polygon given by its vertices (shoelace formula;
    positive when anticlockwise)."""
    if isinstance(poly, Poly):            # (its coordinates read directly, in the same order)
        c = poly.coords
        xs, ys = c[0::2], c[1::2]
        m = len(xs)
        return 0.5 * exact_sum(xs[i] * ys[(i + 1) % m] - xs[(i + 1) % m] * ys[i] for i in range(m))
    n = len(poly)
    return 0.5 * exact_sum(poly[i][0] * poly[(i + 1) % n][1] - poly[(i + 1) % n][0] * poly[i][1]
                     for i in range(n))


def rect_area(rect: Box) -> float:
    return (rect[2] - rect[0]) * (rect[3] - rect[1])


def box_area(b: Box) -> float:
    """A box's area, 0 if it is empty or inside out (rect_area may be
    negative)."""
    return max(0.0, b[2] - b[0]) * max(0.0, b[3] - b[1])


def covered_share(cover: Box, b: Box) -> float:
    """How much of box b box `cover` covers (0 to 1; 0 for an empty b)."""
    a = box_area(b)
    return overlap_area(cover, b) / a if a > 0 else 0.0


def same_box(a: Box, b: Box, tol: Pt) -> bool:
    """Whether two boxes have every side within tol of each other's."""
    return abs(a[0] - b[0]) <= tol and abs(a[1] - b[1]) <= tol and abs(a[2] - b[2]) <= tol and abs(a[3] - b[3]) <= tol


def overlap_area(a: Box, b: Box) -> float:
    """Area common to two rectangles (0 if they do not overlap)."""
    return max(0.0, min(a[2], b[2]) - max(a[0], b[0])) * max(0.0, min(a[3], b[3]) - max(a[1], b[1]))


def overlap_share(a: Box, b: Box) -> float:
    """The area two rectangles share as a share of the smaller one's (0 if
    they do not overlap)."""
    return overlap_area(a, b) / max(min(rect_area(a), rect_area(b)), 1e-12)


def nearest_on_segment(q: Point, a: Point, b: Point) -> Point:
    """The point of segment ab nearest q."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / L2))
    return (a[0] + t * dx, a[1] + t * dy)


def even_step(places: Sequence[float], frac: float) -> float | None:
    """The step of evenly spaced places in increasing order (each gap within
    `frac` of the median gap), or None."""
    gaps = [b - a for a, b in zip(places, places[1:])]
    step = median(gaps)
    return None if step <= 0 or any(abs(g - step) > frac * step for g in gaps) else step


def polyline_distance(q: Point, pts: Sequence[Point]) -> float:
    """The distance from q to the polyline through pts (inf for fewer than
    two points)."""
    return min((math.dist(q, nearest_on_segment(q, a, b)) for a, b in zip(pts, pts[1:])), default=math.inf)


def least_squares(xs: Sequence[float], ys: Sequence[float]) -> tuple[float, float] | None:
    """The least-squares line y = slope * x + intercept through the points,
    as (slope, intercept); None when the xs do not vary."""
    return LineFits(xs).line(ys)


class LineFits:
    """Least-squares lines through points at the same xs, one after another
    (a scale's parameter searched for: 100 fits to one axis's ticks)."""

    __slots__ = ("mean", "off", "square")

    def __init__(self, xs: Sequence[float]) -> None:
        self.mean = exact_sum(xs) / len(xs)
        self.off = [x - self.mean for x in xs]
        self.square = exact_sum(d ** 2 for d in self.off)

    def line(self, ys: Sequence[float]) -> tuple[float, float] | None:
        """(slope, intercept) of the line through ys; None when the xs do not vary."""
        if len(ys) != len(self.off):
            raise ValueError(f"{len(ys)} values at {len(self.off)} places")
        if self.square <= 0:
            return None
        my = exact_sum(ys) / len(self.off)
        a = exact_sum(d * (y - my) for d, y in zip(self.off, ys)) / self.square
        return a, my - a * self.mean


def mean_point(pts: Sequence[Point]) -> Point:
    """The middle of some points: the mean of each coordinate."""
    return exact_sum(p[0] for p in pts) / len(pts), exact_sum(p[1] for p in pts) / len(pts)


def principal_axis(pts: Sequence[Point]) -> tuple[float, float, float]:
    """The direction of a cloud of points' longest spread (radians, -pi/2
    to pi/2: the angle of their total least-squares line) and their middle:
    (angle, mean x, mean y)."""
    mx, my = mean_point(pts)
    sxx = exact_sum((p[0] - mx) ** 2 for p in pts)
    syy = exact_sum((p[1] - my) ** 2 for p in pts)
    sxy = exact_sum((p[0] - mx) * (p[1] - my) for p in pts)
    return 0.5 * math.atan2(2 * sxy, sxx - syy), mx, my


def strip_ends(pts: Sequence[Point]) -> tuple[Point, Point, float] | None:
    """The two ends of a thin shape along its longest spread (principal
    axis, through its middle) and its thickness across it: a dash bent
    where its line turns (Ernkvist_PhD-109's six-cornered dashes, square
    capped: their farthest corners lie across a diagonal, so capsule()
    does not do).  None for fewer than three points."""
    if len(pts) < 3:
        return None
    ang, mx, my = principal_axis(pts)
    ux, uy = math.cos(ang), math.sin(ang)
    along = [(p[0] - mx) * ux + (p[1] - my) * uy for p in pts]
    across = [-(p[0] - mx) * uy + (p[1] - my) * ux for p in pts]
    t0, t1 = min(along), max(along)
    return (mx + t0 * ux, my + t0 * uy), (mx + t1 * ux, my + t1 * uy), max(across) - min(across)


def transform_box(m: Sequence[float], box: Box = (0.0, 0.0, 1.0, 1.0)) -> Box:
    """The upright box round a box mapped by matrix m (a, b, c, d, e, f) -
    by default the unit square, where a picture is drawn."""
    a, b, c, d, e, f = m
    cs = [(a * u + c * v + e, b * u + d * v + f) for u in (box[0], box[2]) for v in (box[1], box[3])]
    return (min(p[0] for p in cs), min(p[1] for p in cs), max(p[0] for p in cs), max(p[1] for p in cs))


def fmt_rect(rect: Box) -> tuple[float, ...]:
    """A rectangle for debug output (2 decimals)."""
    return tuple(round(v, 2) for v in rect)


_RECT_CLOSE_PT = 0.01  # a rectangle's outline closed, and its sides axis-aligned, within 0.01 pt


def on_box_outline(pts: list[Point], tol: Pt = _RECT_CLOSE_PT) -> bool:
    """Whether every point lies on the outline of the points' bounding box:
    needed for a polygon to be an upright rectangle once the points partway
    along its sides are left out (outline_corners), and quick to test - a
    curve drawn as a polyline of thousands of points fails at once
    (ESEUR-161)."""
    x0, y0, x1, y1 = bbox_of(pts)
    return all(abs(q[0] - x0) <= tol or abs(q[0] - x1) <= tol or abs(q[1] - y0) <= tol or
               abs(q[1] - y1) <= tol for q in pts)


def outline_corners(pts: list[Point], tol: Pt = _RECT_CLOSE_PT, least: int = 2) -> list[Point]:
    """The corners of a closed polygon's outline: points repeated (within
    tol) and points partway along a straight upright or level side left
    out - an outline may start in the middle of a side (madsk-mysql-on-
    itanium-020's bar segments start halfway along the bottom).  No more
    are left out once `least` remain."""
    out: list[Point] = []
    for q in pts:
        if not out or abs(q[0] - out[-1][0]) > tol or abs(q[1] - out[-1][1]) > tol:
            out.append(q)
    if len(out) > 1 and abs(out[0][0] - out[-1][0]) <= tol and abs(out[0][1] - out[-1][1]) <= tol:
        out.pop()
    changed = True
    while changed and len(out) > least:
        changed = False
        for k in range(len(out)):
            a, b, c = out[k - 1], out[k], out[(k + 1) % len(out)]
            if (abs(a[0] - b[0]) <= tol and abs(b[0] - c[0]) <= tol) or \
                    (abs(a[1] - b[1]) <= tol and abs(b[1] - c[1]) <= tol):
                del out[k]
                changed = True
                break
    return out


_SHORT_OUTLINE = 12     # a rectangle written with up to 12 points has them all looked at (lattice's boxes: 11)


def traced_box(sp: Subpath, tol: Pt = _RECT_CLOSE_PT) -> Box | None:
    """The upright rectangle (x0, y0, x1, y1) that a subpath traces, its
    sides upright or level within `tol`, or None: however the program
    wrote it - closed or ending where it began, corners given twice, begun
    partway along a side (lattice's boxes, ten segments; madsk-mysql-on-
    itanium-020's bars) - and with no height or no width too."""
    # (the cheap tests first: asked of every subpath of a page several times)
    if len(sp.segs) < 3 or not sp.segs.straight():
        return None
    pts = vertices(sp)
    if len(pts) == 5 and max(abs(pts[4][0] - pts[0][0]), abs(pts[4][1] - pts[0][1])) <= tol:
        pts = pts[:4]
    elif len(pts) != 4:
        if len(pts) > _SHORT_OUTLINE and not on_box_outline(pts, tol):
            return None
        pts = outline_corners(pts, tol, least=4)
    if len(pts) != 4 or any(abs(p[0] - q[0]) > tol and abs(p[1] - q[1]) > tol for p, q in zip(pts, pts[1:] + pts[:1])):
        return None
    return bbox_of(pts)


def rect_outline(b: Box) -> Subpath:
    """A closed rectangle of box b."""
    x0, y0, x1, y1 = b
    segs: list[Seg] = [("l", (x1, y0)), ("l", (x1, y1)), ("l", (x0, y1)), ("l", (x0, y0))]
    return Subpath((x0, y0), Segs(segs), True)


def rect_of(sp: Subpath, places: int = 2) -> Box | None:
    """traced_box, its sides to 0.01 pt (or `places` decimals), of some
    height and width: used where a box must be exact, such as plot frames
    and covers."""
    b = traced_box(sp, 10.0 ** -places)
    if b is None:
        return None
    x0, y0, x1, y1 = (round(v, places) for v in b)
    return (x0, y0, x1, y1) if x0 < x1 and y0 < y1 else None


def straight_segments(subpaths: Sequence[Subpath]) -> Iterator[tuple[Point, Point]]:
    """The straight segments (p, q) of subpaths (a path's, or some made for
    the purpose), including the closing segment of closed subpaths."""
    for sp in subpaths:
        start = cur = sp.start
        # (read from the segments' kinds and coordinates, making no segment
        # tuples: 13 million calls over the slowest test files)
        segs = sp.segs
        c = segs.coords
        j = 0
        for t in segs.kinds:
            if t == _SEG_L:
                q = (c[j], c[j + 1])
                yield cur, q
                cur = q
                j += 2
            else:
                cur = (c[j + 4], c[j + 5])
                j += 6
        if sp.closed and cur != start:
            yield cur, start


_ALIGNED_FRAC = 0.02  # an axis-aligned segment: off by 2% of its length
_ALIGNED_PT = 0.01    # plus 0.01 pt


def axis_aligned(p: Point, q: Point) -> tuple[LineWay, float, float, float] | None:
    """Return ('h', lo, hi, y) / ('v', lo, hi, x) or None."""
    dx, dy = q[0] - p[0], q[1] - p[1]
    L = math.hypot(dx, dy)
    if L <= 1e-9:
        return None
    tol = _ALIGNED_FRAC * L + _ALIGNED_PT
    if abs(dy) <= tol and abs(dx) > tol:
        return ("h", min(p[0], q[0]), max(p[0], q[0]), (p[1] + q[1]) / 2)
    if abs(dx) <= tol and abs(dy) > tol:
        return ("v", min(p[1], q[1]), max(p[1], q[1]), (p[0] + q[0]) / 2)
    return None


_COLLINEAR_PT = 0.05  # pieces of one line: position and gap within 0.05 pt


def merge_collinear(segs: Sequence[tuple[float, float, float]]) -> list[Line]:
    """segs: list of (lo, hi, pos). Merge pieces of the same line.

    Pieces are taken in runs of positions each within _COLLINEAR_PT of the
    run's first, then along the line; a piece joins the line before it when
    it starts by its end.  (Sorting by position rounded to 0.1 pt broke the
    order along the line where a rounding boundary fell between three
    graphs' axis lines 0.017 pt apart: the first graph's line, 465.058,
    came after the third's, 465.041, and vanished into it - 2310.07991-003.)"""
    out: list[Line] = []
    run: list[tuple[float, float, float]] = []

    def merge(run: list[tuple[float, float, float]]) -> None:
        n0 = len(out)
        for lo, hi, pos in sorted(run, key=lambda s: s[0]):
            if len(out) > n0 and lo <= out[-1][1] + _COLLINEAR_PT:
                o = out[-1]
                out[-1] = Line(o[0], max(o[1], hi), o[2])
            else:
                out.append(Line(lo, hi, pos))

    for sg in sorted(segs, key=lambda s: s[2]):
        if run and sg[2] - run[0][2] > _COLLINEAR_PT:
            merge(run)
            run = []
        run.append(sg)
    if run:
        merge(run)
    return out


def bbox_of(pts: Sequence[Point]) -> Box:
    """(x0, y0, x1, y1) of a list of points."""
    if isinstance(pts, Poly):
        return pts.box()
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    return min(xs), min(ys), max(xs), max(ys)


def union_box(boxes: Iterable[Box]) -> Box:
    """The box (x0, y0, x1, y1) holding all the boxes given."""
    boxes = list(boxes)
    return (min(b[0] for b in boxes), min(b[1] for b in boxes),
            max(b[2] for b in boxes), max(b[3] for b in boxes))


def path_bbox(p: Path) -> Box:
    """The box of all a path's subpaths."""
    sps = p.subpaths
    if len(sps) == 1:                     # (most paths: no union to take)
        return subpath_bbox(sps[0])
    return union_box([subpath_bbox(sp) for sp in sps])


def circumcircle(a: Point, b: Point, c: Point) -> tuple[float, float, float] | None:
    """Centre and radius of the circle through three points (None if they
    are collinear)."""
    ax, ay = a
    bx, by = b
    cx, cy = c
    d = 2 * (ax * (by - cy) + bx * (cy - ay) + cx * (ay - by))
    if abs(d) < 1e-12:
        return None
    a2, b2, c2 = ax * ax + ay * ay, bx * bx + by * by, cx * cx + cy * cy
    ux = (a2 * (by - cy) + b2 * (cy - ay) + c2 * (ay - by)) / d
    uy = (a2 * (cx - bx) + b2 * (ax - cx) + c2 * (bx - ax)) / d
    return ux, uy, math.hypot(ax - ux, ay - uy)


def _bezier_weights(t: float) -> tuple[float, float, float, float]:
    """What the four points of a cubic Bezier curve count for at parameter t."""
    mt = 1 - t
    return mt ** 3, 3 * mt * mt * t, 3 * mt * t * t, t ** 3


def bezier_point(p0: Point, p1: Point, p2: Point, p3: Point, t: float) -> Point:
    """Point at parameter t of a cubic Bezier curve."""
    a, b, c, d = _bezier_weights(t)
    return (a * p0[0] + b * p1[0] + c * p2[0] + d * p3[0], a * p0[1] + b * p1[1] + c * p2[1] + d * p3[1])


def point_in_polys(polys: Sequence[Sequence[Point]], x: float, y: float) -> bool:
    """Even-odd rule: is (x, y) inside the polygons?  (Any sequences of
    points: flatten_subpath's tuples too - a list[list] annotation failed
    typeguard on ArianeWuerbach-Phd page 170 and on the user's
    Complexity_time pages 13, 15, 16 and 19, via fragments.colour_at.)"""
    n = 0
    for poly in polys:
        pts: Iterable[Point]
        if isinstance(poly, Poly):        # (read from its array: no method call per point)
            c = poly.coords
            if not c:
                continue
            x0, y0 = c[-2], c[-1]
            it = iter(c)
            pts = zip(it, it)
        else:
            if not poly:
                continue
            x0, y0 = poly[-1]
            pts = poly
        # (each edge from the vertex before: no rotated copy of the polygon
        # per call - 444 000 calls on cumulative-evol-hollywood-film-
        # crews-007)
        for x1, y1 in pts:
            if (y0 > y) != (y1 > y) and x < x0 + (y - y0) * (x1 - x0) / (y1 - y0):
                n += 1
            x0, y0 = x1, y1
    return n % 2 == 1


# Results of pure functions of one subpath that several steps ask for
# (flattening, classification as a marker, thin-stroke test) are kept on
# the subpath itself, under "_" + the kind of result: pages can hold
# hundreds of thousands of subpaths, and each was worked out two or three
# times.  A changed copy of a subpath must leave them out (see
# shapes.as_closed).
_MISSING = object()


_T = TypeVar("_T")
# (one key string per kind of memo, shared by every subpath: a key made
# for each one took 14 MB for 460-201's 300 000 memos)
_MEMO_KEYS: dict[str, str] = {}


def memoized(kind: str, sp: Subpath, compute: Callable[[Subpath], _T]) -> _T:
    """compute(sp), worked out once per subpath and kept in its memo slot
    "_" + kind ("cls", "flat" or "thin": model.Subpath)."""
    key = _MEMO_KEYS.get(kind)
    if key is None:
        key = _MEMO_KEYS[kind] = "_" + kind
    value = getattr(sp, key, _MISSING)
    if value is _MISSING:
        made = compute(sp)
        setattr(sp, key, made)
        return made
    return cast(_T, value)                # (the memo slot's value: what compute gave)


_FLATTEN_STEPS = 6  # Bezier curves flattened in 6 steps by default
_STEP_WEIGHTS = {_FLATTEN_STEPS: [_bezier_weights(k / float(_FLATTEN_STEPS)) for k in range(1, _FLATTEN_STEPS + 1)]}


def flatten_subpath(sp: Subpath, steps: int = _FLATTEN_STEPS) -> Poly:
    """Subpath -> polygon (its points), Beziers flattened; the work is done
    once per subpath.  The polygon is shared, kept on the subpath, and so
    immutable: a copy for every caller doubled the memory of 460-201's
    150 000 outlined circles (+690 MB while reading outlined text)."""
    if steps == _FLATTEN_STEPS:
        flat: Poly = memoized("flat", sp, _flatten6)
        return flat
    return Poly(_flatten(sp, steps))


def _flatten6(sp: Subpath) -> Poly:
    return Poly(_flatten(sp, _FLATTEN_STEPS))


def _flatten(sp: Subpath, steps: int) -> list[Point]:
    weights = _STEP_WEIGHTS.get(steps) or [_bezier_weights(k / float(steps)) for k in range(1, steps + 1)]
    pts = [sp.start]
    cur = sp.start
    for seg in sp.segs:
        if seg[0] == "l":
            pts.append(seg[1])
            cur = seg[1]
        else:
            (x0, y0), (x1, y1), (x2, y2), (x3, y3) = cur, seg[1], seg[2], seg[3]
            pts += [(a * x0 + b * x1 + c * x2 + d * x3, a * y0 + b * y1 + c * y2 + d * y3) for a, b, c, d in weights]
            cur = seg[3]
    return pts


def _farthest_pair(pts: Sequence[Point]) -> tuple[float, Point, Point]:
    """The two points farthest apart (of pairs as far, the last in order of
    their places) and their distance."""
    best = (-1.0, pts[0], pts[0])
    for i, u in enumerate(pts[:-1]):
        rest = pts[i + 1:]
        far = list(map(math.dist, itertools.repeat(u), rest))
        d = max(far)
        if d >= best[0]:
            best = max(best, (d, u, max(v for v, e in zip(rest, far) if e == d)))
    return best


_CAPSULE_MAX_PTS = 64    # a round-capped dash: 64 points or fewer, flattened (Ernkvist_PhD-090: 27 - 31)
_CAPSULE_CLOSE_PT = 0.01  # its outline closed within 0.01 pt (Ernkvist_PhD-090)


def capsule(sp: Subpath) -> tuple[Point, Point, float] | None:
    """A dash with round caps drawn as a filled outline (Ernkvist_PhD-090's
    Excel dashed line, 39 such dashes): its centre line's ends - the two
    points farthest apart, each moved in by half its thickness - and its
    thickness (twice the farthest any point lies off the line between
    them); None if the contour is not closed or has too many points."""
    flat = flatten_subpath(sp)
    if len(flat) < 4 or len(flat) > _CAPSULE_MAX_PTS:
        return None
    # (closed by a line back to its start, or by closepath alone -
    # Ernkvist_PhD-109's bent dashes)
    pts: Sequence[Point]
    if math.dist(flat[0], flat[-1]) <= _CAPSULE_CLOSE_PT:
        pts = flat[:-1]
    elif sp.closed:
        pts = flat
    else:
        return None
    d, u, v = _farthest_pair(pts)
    if d <= 0:
        return None
    ex, ey = (v[0] - u[0]) / d, (v[1] - u[1]) / d
    r = max(abs((q[0] - u[0]) * ey - (q[1] - u[1]) * ex) for q in pts)
    if r <= 0 or 2 * r >= d:
        return None
    return (u[0] + ex * r, u[1] + ey * r), (v[0] - ex * r, v[1] - ey * r), 2 * r


def to_frame(pt: Point, rot: Turn) -> Point:
    """Page point -> the graph's own frame, for a graph turned by `rot`
    degrees (the reading direction of its labels): -90 = turned clockwise,
    90 = counter-clockwise, 180 = upside down."""
    x, y = pt
    if rot == -90:
        return (-y, x)
    if rot == 90:
        return (y, -x)
    if rot == 180:
        return (-x, -y)
    return (x, y)


def frame_rect(rect: Box, rot: Turn) -> Box:
    """A rectangle seen from a frame turned by `rot` degrees."""
    x0, y0, x1, y1 = rect
    a, b = to_frame((x0, y0), rot), to_frame((x1, y1), rot)
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1]))


def line_intersection(p1: Point, d1: Point, p2: Point, d2: Point) -> Point | None:
    """Intersection of the lines p1 + t*d1 and p2 + s*d2 (None if parallel)."""
    den = d1[0] * d2[1] - d1[1] * d2[0]
    if abs(den) < 1e-12:
        return None
    t = ((p2[0] - p1[0]) * d2[1] - (p2[1] - p1[1]) * d2[0]) / den
    return (p1[0] + t * d1[0], p1[1] + t * d1[1])


def rect_distance(rect: Box, x: float, y: float) -> float:
    """Distance from (x, y) to a rectangle (0 inside it)."""
    x0, y0, x1, y1 = rect
    dx = max(x0 - x, 0, x - x1)
    dy = max(y0 - y, 0, y - y1)
    return math.hypot(dx, dy)


def rects_gap(a: Box, b: Box) -> float:
    """Distance between two rectangles (0 when they meet)."""
    dx = max(a[0] - b[2], 0, b[0] - a[2])
    dy = max(a[1] - b[3], 0, b[1] - a[3])
    return math.hypot(dx, dy)


_UPRIGHT_DEG = 10  # text within 10 degrees of level is not rotated


def frame_texts(texts: list[Text], rot: Turn) -> list[Text]:
    """Copies of the text items expressed in a turned graph's frame."""
    if not rot:
        return texts
    out: list[Text] = []
    for t in texts:
        u = t.copy()
        u.bbox = frame_rect(t.bbox, rot)
        u.center = ((u.bbox[0] + u.bbox[2]) / 2, (u.bbox[1] + u.bbox[3]) / 2)
        u.p0, u.p1 = to_frame(t.p0, rot), to_frame(t.p1, rot)
        u.up = to_frame(up_of(t), rot)
        ang = (t.angle - rot + 180) % 360 - 180
        u.angle = ang
        u.rotated = not (abs(ang) < _UPRIGHT_DEG or abs(abs(ang) - 180) < _UPRIGHT_DEG)
        out.append(u)
    return out


def frame_symbols(symbols: list[Symbol], rot: Turn) -> list[Symbol]:
    """Symbols seen from a frame turned by `rot` (for legends of turned
    graphs)."""
    if not rot:
        return symbols
    out: list[Symbol] = []
    for s in symbols:
        u = s.copy()
        u.cx, u.cy = to_frame((s.cx, s.cy), rot)
        out.append(u)
    return out
