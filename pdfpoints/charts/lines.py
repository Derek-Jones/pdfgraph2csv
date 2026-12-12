"""The vertices of data lines: stroked polylines (also as dashes chained),
lines drawn as filled outlines or as dashes, joined across gaps, put on
a common grid; arrowheads and smoothing.
"""

from __future__ import annotations

import bisect
import math
from collections.abc import Sequence
from typing import Callable

from ..geometry import (
    axis_aligned,
    bbox_of,
    flatten_subpath,
    inside_rect,
    line_intersection,
    median,
    polygon_area,
    polyline_distance,
    vertices,
)
from ..model import RGB, Box, GraphOut, LinePiece, LineSeries, Path, Point, Subpath
from ..spatial import PointGrid
from .bars import inner_frames
from .common import _LINE_TOL_FRAC

# a dash drawn as a filled shape: (left end, right end, drawing step)
Dash = tuple[Point, Point, int]


_SAME_POINT_PT = 0.05  # consecutive vertices this close (pt) are one point
_SERIES_MIN = 3        # a line series has 3 points or more
_STAIR_MIN_STEPS = 8    # a staircase line has 8 axis-parallel steps or more


def find_line_series(graph: GraphOut, paths: list[Path], insets: Sequence[Box] = ()) -> list[LineSeries]:
    """Data lines of a line chart without markers, so that such a chart
    still gives its data.  Returns a list of series, each {"points": [(x,
    y), ...], "rgb", "style", "idx"}:
      * stroked polylines: their corners (pieces that continue each other
        are joined first);
      * dashed lines drawn as many small filled dashes (some programs
        expand the dash pattern into shapes): the dashes are chained and
        each corner is recovered where the dash direction changes;
      * lines converted to outlines (one long thin filled shape): their
        centre line traced and simplified (_outlined_lines).
    Axis-parallel straight lines (grid, axes, frames) are not data lines,
    nor are lines inside a framed box within the plot (an inset with axes
    of its own, as the density curves of 2204.07073-010, or a legend), nor
    inside the plot boxes `insets` of graphs found within this one
    (1209.1411v2-012's inset, its axes drawn as lines with no frame: its
    curves went to the panel around it as well)."""
    rect = graph["rect"]
    tol = max(1.0, _LINE_TOL_FRAC * max(rect[2] - rect[0], rect[3] - rect[1]))
    frames = inner_frames(rect, paths) + list(insets)

    def inside(q: Point) -> bool:
        return inside_rect(rect, q[0], q[1], tol) and not any(
            inside_rect(f, q[0], q[1]) for f in frames)

    stroked = _regrid(_stroked_lines(paths, inside, rect, tol))
    drawn = {id(s) for s in stroked}
    series = stroked + _dashed_lines(graph, paths, inside) + _outlined_lines(graph, paths, inside)
    out: list[LineSeries] = []
    for s in series:
        # every vertex of a stroked line is a data point, a repeated one
        # too (points with the same x and y are all reported); the corners
        # of lines traced from dashes or outlines repeat by the tracing,
        # and are taken once
        if id(s) in drawn:
            pts = list(s["pts"])
            if all(axis_aligned(a, b) or math.hypot(b[0] - a[0], b[1] - a[1]) <= _SAME_POINT_PT
                   for a, b in zip(pts, pts[1:])) and _staircase(pts):
                pts = step_points(pts)
        else:
            pts = []
            for q in s["pts"]:
                if not pts or math.hypot(q[0] - pts[-1][0], q[1] - pts[-1][1]) > _SAME_POINT_PT:
                    pts.append(q)
        if len(pts) >= _SERIES_MIN and not _on_frame(pts, rect, tol):
            out.append({**s, "points": pts})
    return _drop_arrowheads(out, rect)


def _on_frame(pts: list[Point], rect: Box, tol: float) -> bool:
    """A polyline of axis-parallel strokes along the plot box's edges is the
    box's frame, no data (1209.1411v2-012: Origin draws each panel's axes
    as one open polyline round the plot, read as a black series with a
    point at every corner)."""
    x0, y0, x1, y1 = rect
    corners = sum(1 for cx, cy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1))
                  if any(abs(x - cx) <= tol and abs(y - cy) <= tol for x, y in pts))
    # (three corners or more: a step line along the bottom and the top -
    # 2602.03839v2-029's 0/1 series - touches two)
    return corners >= _FRAME_CORNERS and \
        all(min(abs(x - x0), abs(x - x1), abs(y - y0), abs(y - y1)) <= tol for x, y in pts) and \
        all(axis_aligned(a, b) or math.hypot(b[0] - a[0], b[1] - a[1]) <= _SAME_POINT_PT for a, b in zip(pts, pts[1:]))


_FRAME_CORNERS = 3      # a frame polyline passes three of the plot's corners or more


_ON_LINE_PT = 0.5       # a point on a line: within 0.5 pt
_HEAD_MAX_FRAC = 0.05   # an arrowhead's sides are under 5% of the plot's diagonal
_HEAD_SIDES_FRAC = 0.1  # and equal within 10%


def _drop_arrowheads(series: list[LineSeries], rect: Box) -> list[LineSeries]:
    """Arrowheads are no data lines: a line of two strokes of one length
    (within 10%), each under 5% of the plot's diagonal, whose tip lies on
    another line (within 0.5 pt of one of its segments).  song2025rigorous-
    002's phase plot draws its yearly path with an arrowhead on every step:
    21 corners and 60 arrowhead corners."""
    diag = math.hypot(rect[2] - rect[0], rect[3] - rect[1])

    def on_line(q: Point, pts: list[Point]) -> bool:
        return polyline_distance(q, pts) <= _ON_LINE_PT

    heads = set()
    for i, s in enumerate(series):
        pts = s["points"]
        if len(pts) != 3:
            continue
        l1 = math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
        l2 = math.hypot(pts[2][0] - pts[1][0], pts[2][1] - pts[1][1])
        if not (0 < l1 < _HEAD_MAX_FRAC * diag and 0 < l2 < _HEAD_MAX_FRAC * diag and abs(l1 - l2) <= _HEAD_SIDES_FRAC * max(l1, l2)):
            continue
        if any(on_line(pts[1], o["points"]) for j, o in enumerate(series) if j != i and len(o["points"]) > 3):
            heads.add(i)
    return [s for i, s in enumerate(series) if i not in heads]


_MOSTLY_STRAIGHT_MIN = 20    # a line of 20 segments or more
_MOSTLY_STRAIGHT_RATIO = 20  # may have one true curve in 20
_STRAIGHT_PT = 0.02  # a vertex this far (pt) from the chord makes a bend


def _straight_segs(sp: Subpath) -> bool:
    """Are all the subpath's segments straight?  A curve whose control
    points lie on its chord (within 0.02 pt) is a straight segment written
    as a curve (ArianeWuerbach-Phd-219: about 400 of each trace plot's 5 254
    segments).  A long polyline with a few true curves among its straight
    segments passes too, its curves' ends taken as vertices: one curve in
    20 or fewer, in a line of 20 segments or more (2308.00088v1-005's
    spectrum, 3 curves among 468 segments, was lost from 600 to 1300 nm)."""
    q = sp.start
    bent = 0
    for s in sp.segs:
        if s[0] == "c":
            a, b = q, s[-1]
            dx, dy = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dy)
            for c in s[1:3]:
                d = abs(dx * (c[1] - a[1]) - dy * (c[0] - a[0])) / L if L else math.dist(c, a)
                if d > _STRAIGHT_PT:
                    bent += 1
                    break
        q = s[-1]
    n = len(sp.segs)
    return bent == 0 or (n >= _MOSTLY_STRAIGHT_MIN and bent * _MOSTLY_STRAIGHT_RATIO <= n)


_SMOOTH_MIN = 5          # a smooth line: five curves or more


def _smooth_through_points(sp: Subpath) -> bool:
    """A line drawn smooth through its points (pgfplots' "smooth": a chain
    of cubic curves joined at the data points - BanditAlgorithms_book-102's
    two regret curves of 19 and 29 pieces): five curves or more, every
    segment a curve, the joints running strictly one way along x (a
    function's plot: circles and arcs turn back).  Its joints are its
    points."""
    if len(sp.segs) < _SMOOTH_MIN or any(seg[0] != "c" for seg in sp.segs):
        return False
    xs = [sp.start[0]] + [seg[-1][0] for seg in sp.segs]
    steps = [b - a for a, b in zip(xs, xs[1:])]
    return all(d > 0 for d in steps) or all(d < 0 for d in steps)


def _clipped_to(p: Path, rect: Box, tol: float) -> bool:
    """Was the path drawn clipped to the plot box (within tol)?"""
    c = p.clip
    return bool(c and all(abs(a - b) <= tol for a, b in zip(c, rect)))


_DASH_GAP_MIN_PT = 0.05    # dash gaps are 0.05 pt or more
_DASHES_MIN = 6            # a dashed line has 6 dashes or more
_DASH_GAPS_MIN = 5         # (5 gaps or more)
_DASH_GAP_MAX_FRAC = 0.03  # its gaps under 3% of the plot
_DASH_GAP_LO = 0.5         # and within 0.5 to 1.3 times the median gap
_DASH_GAP_HI = 1.3         # (the longest gap, in median gaps)
_DASH_JOIN_PT = 0.1        # dashes join across a gap within 0.1 pt of a vertex
_DASH_ALONG_DEG = 45       # a dash runs on into its gap: turning by 45 degrees at most
_DASH_ACROSS_FRAC = 0.25   # (no more than a quarter of the dashes turn more)
_DASH_MEASURE_PT = 0.2     # (dashes shorter than 0.2 pt have no direction to judge)


def _chain_stroked_dashes(pieces: list[LinePiece], rect: Box | None) -> list[LinePiece]:
    """Dashed lines whose dashes are stroked one by one (Sovinsky-paper-017:
    PDF-XChange prints Stata's dashed line as one two-point stroke per dash,
    a dash bent at a corner as two strokes that touch).  The pieces of one
    colour and width, in drawing order, are one dashed line when five or
    more breaks between them are gaps of one length (0.5 to 1.3 times their
    median, which is at most 3% of the plot's larger side: a gap across a
    corner is shorter) and every other break touches (within 0.05 pt).  A corner inside a gap is where the two dashes
    either side, extended, meet (when they turn by more than 2 degrees and
    the meeting point lies in the gap).  The chain is one piece, style
    ("dashed",); the dash ends stay vertices, to be dropped by _regrid.
    The dashes run along the line: no more than a quarter of them (those
    0.2 pt long or more) turn by more than 45 degrees into the gap after
    them - not stems drawn one by one, each across the line their gaps
    make (S1383762124002030 page 7: autocorrelation stems, once pieces of
    different stroke widths stopped sharing one group)."""
    if rect is None:
        return pieces
    big = max(rect[2] - rect[0], rect[3] - rect[1])
    groups = {}
    for pc in pieces:
        groups.setdefault((pc["rgb"], pc["style"]), []).append(pc)
    out = []
    for ps in groups.values():
        breaks = [math.dist(a["pts"][-1], b["pts"][0]) for a, b in zip(ps, ps[1:])]
        gaps = [d for d in breaks if d >= _DASH_GAP_MIN_PT]
        med = median(gaps) if gaps else 0.0   # (no gaps: too few, the test stops there)
        if len(ps) < _DASHES_MIN or len(gaps) < _DASH_GAPS_MIN or med > _DASH_GAP_MAX_FRAC * big or \
                any(not _DASH_GAP_LO * med <= d <= _DASH_GAP_HI * med for d in gaps) or \
                _dashes_across(ps):
            out += ps
            continue
        pts = list(ps[0]["pts"])
        for pc in ps[1:]:
            q = pc["pts"]
            if math.dist(pts[-1], q[0]) >= _DASH_GAP_MIN_PT and len(pts) >= 2:
                a1, a2 = pts[-2], pts[-1]
                d1 = (a2[0] - a1[0], a2[1] - a1[1])
                d2 = (q[1][0] - q[0][0], q[1][1] - q[0][1])
                ang = abs(math.atan2(d1[0] * d2[1] - d1[1] * d2[0], d1[0] * d2[0] + d1[1] * d2[1]))
                if ang > math.radians(2):
                    v = line_intersection(a2, d1, q[0], d2)
                    if v and min(a2[0], q[0][0]) - _DASH_JOIN_PT <= v[0] <= max(a2[0], q[0][0]) + _DASH_JOIN_PT and \
                            math.dist(v, a2) + math.dist(v, q[0]) <= 2 * math.dist(a2, q[0]):
                        pts.append(v)    # (a peak lies above both dash ends)
                pts += q
            else:
                pts += q[1:]
        out.append(dict(ps[0], pts=pts, style=("dashed",), idx=ps[0]["idx"],
                        pieces=len(pts) - 1,        # (every dash and gap a segment of its own)
                        flat=all(axis_aligned(a, b) for a, b in zip(pts, pts[1:]))))
    return out


def _dashes_across(ps: list[LinePiece]) -> bool:
    """Do more than a quarter of the pieces (those long enough to have a
    direction) turn by more than _DASH_ALONG_DEG into the gap after them?"""
    judged = across = 0
    for a, b in zip(ps, ps[1:]):
        p1, p2 = a["pts"][-2], a["pts"][-1]
        q = b["pts"][0]
        d1 = (p2[0] - p1[0], p2[1] - p1[1])
        d2 = (q[0] - p2[0], q[1] - p2[1])
        if math.hypot(*d1) < _DASH_MEASURE_PT or math.hypot(*d2) < _DASH_GAP_MIN_PT:
            continue
        judged += 1
        ang = abs(math.atan2(d1[0] * d2[1] - d1[1] * d2[0], d1[0] * d2[0] + d1[1] * d2[1]))
        if ang > math.radians(_DASH_ALONG_DEG):
            across += 1
    return judged > 0 and across > _DASH_ACROSS_FRAC * judged


_RIGHTWARD_PT = 0.1  # points running rightward, back by 0.1 pt at most


def _rightward(xs: list[float]) -> bool:
    """Do the x positions run left to right (a corner put in a dash gap
    may lie a hair, 0.1 pt, before the dash end it follows)?"""
    return all(b > a - _RIGHTWARD_PT for a, b in zip(xs, xs[1:])) and xs[-1] > xs[0]


_GRID_MIN = 5  # a gridded series has 5 points or more


def _grid_of(pts: list[Point], tol: float = 0.35) -> Point | None:
    """The evenly spaced x positions (first x, step) on which a polyline
    running left to right has a vertex at every one: the finest such grid
    from its first to its last vertex, of four steps or more and steps of
    1 pt or more.  None if there is none."""
    xs = [q[0] for q in pts]
    if len(xs) < _GRID_MIN or not _rightward(xs):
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


def _at(pts: list[Point], x: float) -> float:
    """The polyline's y at x (the end value just past either end)."""
    if x <= pts[0][0]:
        return pts[0][1]
    for u, v in zip(pts, pts[1:]):
        if u[0] <= x <= v[0]:
            return u[1] if v[0] == u[0] else u[1] + (x - u[0]) / (v[0] - u[0]) * (v[1] - u[1])
    return pts[-1][1]


_REGRID_PIECES = 0.8  # pieces of a series stroked one by one: 80% of its segments


def _regrid(series: list[LinePiece], tol: float = 0.35, near: float = 0.4) -> list[LinePiece]:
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
    def read(s: LinePiece, a: float, d: float) -> list[Point] | None:
        pts = s["pts"]
        xs = [q[0] for q in pts]
        k0, k1 = math.ceil((xs[0] - a - tol) / d), math.floor((xs[-1] - a + tol) / d)
        if not (_rightward(xs) and k1 - k0 >= 3 and
                abs(a + k0 * d - xs[0]) <= tol and abs(a + k1 * d - xs[-1]) <= tol):
            return None
        samp = [(a + k * d, _at(pts, a + k * d)) for k in range(k0, k1 + 1)]
        samp[0], samp[-1] = pts[0], pts[-1]
        if len(samp) < len(pts) and all(
                min(math.dist(q, _seg_near(q, u, v)) for u, v in zip(samp, samp[1:])) <= near for q in pts):
            return samp
        return None

    # only lines printed piece by piece (a path for each segment or dash,
    # nearly: a polyline drawn as one path has no printer's vertices, and
    # a dense curve has a vertex near every point of many grids)
    def printed(s: LinePiece) -> bool:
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



_JOIN_PT = 0.01  # series pieces meet within 0.01 pt


def _staircase(pts: list[Point]) -> bool:
    """A polyline of axis-parallel steps that is a data line: eight steps
    or more, never turning back along x (a step plot or survival curve,
    J41-010's Kaplan-Meier curves drawn with level and upright pieces
    only), unlike a frame, grid line or tick."""
    if len(pts) - 1 < _STAIR_MIN_STEPS:
        return False
    dx = [b[0] - a[0] for a, b in zip(pts, pts[1:]) if abs(b[0] - a[0]) > _SAME_POINT_PT]
    return bool(dx) and (all(d > 0 for d in dx) or all(d < 0 for d in dx)) and \
        any(abs(b[1] - a[1]) > _SAME_POINT_PT for a, b in zip(pts, pts[1:]))


def step_points(pts: list[Point]) -> list[Point]:
    """The data points of a staircase (_staircase): one per level, not
    both corners of every step.
      * A histogram drawn as its outline (matplotlib's histtype="step"),
        rising from a baseline, back on it at its end, and never below it:
        each bin's middle and height, as a filled histogram's bars give
        (empty bins too: levels along the baseline).
      * A line that starts with an upright piece is drawn "pre" (each value
        held up to its x): its first corner (the first value, before the
        upright start) and the right end of each level.
      * Otherwise "post" (each value held from its x: survival curves,
        cumulative distributions, matplotlib's where="post"): the left end
        of each level, and the line's last corner (the last value, after
        an upright end, or where the curve stops).
    Corners closer than _SAME_POINT_PT are one corner."""
    q: list[Point] = []
    for p in pts:
        if not q or abs(p[0] - q[-1][0]) > _SAME_POINT_PT or abs(p[1] - q[-1][1]) > _SAME_POINT_PT:
            q.append(p)
    # runs of pieces along one direction are one piece
    c: list[Point] = q[:2]
    for p in q[2:]:
        a, b = c[-2], c[-1]
        if (abs(a[0] - b[0]) <= _SAME_POINT_PT and abs(b[0] - p[0]) <= _SAME_POINT_PT) or \
                (abs(a[1] - b[1]) <= _SAME_POINT_PT and abs(b[1] - p[1]) <= _SAME_POINT_PT):
            c[-1] = p
        else:
            c.append(p)
    if len(c) < 2:
        return pts

    def level(a: Point, b: Point) -> bool:
        return abs(a[1] - b[1]) <= _SAME_POINT_PT and abs(a[0] - b[0]) > _SAME_POINT_PT

    levels = [(a, b) for a, b in zip(c, c[1:]) if level(a, b)]
    if not levels:
        return pts
    up_first, up_last = not level(c[0], c[1]), not level(c[-2], c[-1])
    base = c[0][1]
    if up_first and abs(c[-1][1] - base) <= _SAME_POINT_PT and \
            all(a[1] >= base - _SAME_POINT_PT for a, _ in levels):
        return [((a[0] + b[0]) / 2, a[1]) for a, b in levels]          # an outlined histogram
    if up_first and not up_last:
        return [c[0]] + [b for _, b in levels]                         # "pre" (and its first value)
    out = [a for a, _ in levels]                                       # "post"
    if out[-1] != c[-1]:
        out.append(c[-1])
    return out


_ENDS_OUT_IN = 0.8       # a line out of the plot at its ends only: 80% of its vertices in
_ENDS_OUT_MIN = 3        # (three at least)


def _ends_out(pts: list[Point], inside: Callable[[Point], bool]) -> bool:
    """Only the first and last vertices of a polyline (runs from either
    end) lie outside the plot, and 80% of them, three or more, inside."""
    flags = [inside(q) for q in pts]
    n_in = sum(flags)
    if n_in < max(_ENDS_OUT_MIN, _ENDS_OUT_IN * len(pts)):
        return False
    i = 0
    while not flags[i]:
        i += 1
    j = len(flags) - 1
    while not flags[j]:
        j -= 1
    return all(flags[i:j + 1])


def _stroked_lines(paths: list[Path], inside: Callable[[Point], bool], rect: Box | None = None, tol: float = 1.0) -> list[LinePiece]:
    """Open stroked polylines inside the plot, not all axis-parallel,
    joined where they continue each other (same colour and width).

    A polyline drawn clipped to the plot box may run outside it: R draws
    every vertex of lines() and lets the clip hide those beyond the axis
    limits (ESEUR-intro page 7: the lower regions' sales fall below the y
    range set by the world total; page 10: Wang's counts start in 1985,
    left of xlim, and E-Commerce rises far above ylim).  Such a line is
    kept when two or more of its vertices are inside, and all its
    vertices are reported, as markers clipped out of view are.  A clipped
    piece wholly out of view is kept when a line of its colour and width
    is in view: R breaks a line at each missing value, and the lower
    regions' first ten months (1976, before two missing months) lie below
    the plot.  Where a line leaves the device altogether R cuts it there
    and starts a new polyline where it comes back: the two cut ends,
    outside the clip box at one x or one y (within 0.01 pt), are no data;
    the pieces are joined without them (E-Commerce's last piece runs from
    the cut to its 2003 count, both above the plot)."""
    pieces: list[LinePiece] = []
    for p in paths:
        if not p.stroke or p.fill:
            continue
        clipped = rect is not None and _clipped_to(p, rect, tol)
        for sp in p.subpaths:
            if sp.closed or not sp.segs or not (_straight_segs(sp) or _smooth_through_points(sp)):
                continue
            pts = vertices(sp)
            n_in = sum(1 for q in pts if inside(q))
            if n_in < len(pts) and not clipped and not _ends_out(pts, inside):
                # (a line may run out of the plot at its ends, unclipped:
                # s41586-025-09215-4-005's panel b, its layer-0 points 3.3
                # pt left of the y axis drawn outward, and panel c's, below
                # its y range)
                continue
            # (axis-parallel pieces - grid lines, ticks, axes, steps of a
            # frame - are no lines alone, but may be the level stretches of
            # a line printed piece by piece: Sovinsky-paper-017's flat runs
            # and level dashes)
            flat = all(axis_aligned(a, b) for a, b in zip(pts, pts[1:])) and not _staircase(pts)
            # (a stroke with a dash pattern is a dashed line, apart from the
            # solid ones of its colour: 640000.640010-007's dotted "Actual
            # Output" curves, dash 0.646 0.646, beside the solid "Model
            # Output" ones)
            dash = list(p.dash or ())          # (floats: Interpreter._dash)
            piece: LinePiece = {"pts": pts, "rgb": p.stroke_rgb, "style": ("dashed",), "idx": p.idx,
                                "clip": p.clip if clipped else None, "seen": n_in >= 2, "flat": flat,
                                "pieces": 1}
            if dash and any(d > 0 for d in dash):
                piece["dash_lens"] = dash[0::2]
            else:
                # (solid pieces of different stroke widths are different
                # series: the width is the first item of the path's style)
                st = p.style
                lw = st[0] if st and st[0] is not None else 0
                piece["style"] = ("solid", round(lw, 2))
            pieces.append(piece)

    pieces = _chain_stroked_dashes(pieces, rect)

    def out_of_clip(pc: LinePiece, q: Point) -> bool:
        c = pc["clip"]
        return c is not None and not inside_rect(c, q[0], q[1], _JOIN_PT)

    def cut_pair(a: LinePiece, b: LinePiece) -> bool:
        return out_of_clip(a, a["pts"][-1]) and out_of_clip(b, b["pts"][0]) and (
            abs(a["pts"][-1][0] - b["pts"][0][0]) <= _JOIN_PT or abs(a["pts"][-1][1] - b["pts"][0][1]) <= _JOIN_PT)

    # programs split long lines into pieces (R: one per few hundred points);
    # an axis-parallel piece joins only pieces drawn next to it (within two
    # drawing steps), so a grid line or frame is no part of a line.  A piece
    # joins the first series (in the order they were begun) of its colour
    # and width that it continues; the series' ends are filed by colour and
    # width in cells of 0.05 pt, so only those that may meet it are tried
    # (every piece against every series took minutes on ESEUR-slowpages'
    # thousands of separate strokes)
    series: list[LinePiece] = []
    heads, tails, members = {}, {}, {}      # (rgb, style) -> PointGrid of series numbers / list

    def file_ends(k: tuple[RGB | None, tuple], n: int) -> None:
        s = series[n]
        heads[k].add(n, *s["pts"][0])
        tails[k].add(n, *s["pts"][-1])

    def unfile_ends(k: tuple[RGB | None, tuple], n: int) -> None:
        s = series[n]
        for grid, q in ((heads[k], s["pts"][0]), (tails[k], s["pts"][-1])):
            cell = grid.cells.get(grid.key(*q))
            if cell is not None and n in cell:
                cell.remove(n)

    for pc in sorted(pieces, key=lambda pc: pc["idx"]):
        k = (pc["rgb"], pc["style"])
        if k not in heads:
            heads[k], tails[k], members[k] = PointGrid(_SAME_POINT_PT), PointGrid(_SAME_POINT_PT), []
        a0, a1 = pc["pts"][0], pc["pts"][-1]
        cands = {n for n in tails[k].near(*a0)} | {n for n in heads[k].near(*a1)}
        if out_of_clip(pc, a0):
            cands.update(members[k])             # (a cut pair may be anywhere)
        for n in sorted(cands):
            s = series[n]
            if not (not (pc["flat"] or s["flat"]) or abs(pc["idx"] - s["last"]) <= 2):
                continue
            if math.hypot(s["pts"][-1][0] - a0[0], s["pts"][-1][1] - a0[1]) < _SAME_POINT_PT:
                unfile_ends(k, n)
                s["pts"] += pc["pts"][1:]
            elif math.hypot(a1[0] - s["pts"][0][0], a1[1] - s["pts"][0][1]) < _SAME_POINT_PT:
                unfile_ends(k, n)
                s["pts"] = pc["pts"][:-1] + s["pts"]
            elif cut_pair(s, pc):
                unfile_ends(k, n)
                s["pts"] = s["pts"][:-1] + pc["pts"][1:]
            else:
                continue
            file_ends(k, n)
            s["seen"] = s["seen"] or pc["seen"]
            s["flat"] = s["flat"] and pc["flat"]
            s["pieces"] += pc["pieces"]
            s["last"] = pc["idx"]
            break
        else:
            series.append({"pts": list(pc["pts"]), "rgb": pc["rgb"], "style": pc["style"],
                           "idx": pc["idx"], "clip": pc["clip"], "seen": pc["seen"],
                           "flat": pc["flat"], "last": pc["idx"], "pieces": pc["pieces"]})
            if pc.get("dash_lens"):
                series[-1]["dash_lens"] = pc["dash_lens"]
            members[k].append(len(series) - 1)
            file_ends(k, len(series) - 1)
    series = [s for s in series if not s["flat"]]
    shown = {(s["rgb"], s["style"]) for s in series if s["seen"]}
    return [s for s in series if s["seen"] or (s["rgb"], s["style"]) in shown]


def _simplify(pts: list[Point], tol: float) -> list[Point]:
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


def _smooth(pts: list[Point], reach: float) -> list[Point]:
    """Polyline `pts` averaged over the points within `reach` along it of
    each (its ends kept)."""
    arc = [0.0]
    for a, b in zip(pts, pts[1:]):
        arc.append(arc[-1] + math.dist(a, b))
    out, lo, hi, sx, sy = [], 0, 0, 0.0, 0.0
    for k in range(len(pts)):
        while hi < len(pts) and arc[hi] <= arc[k] + reach:
            sx += pts[hi][0]; sy += pts[hi][1]; hi += 1
        while arc[lo] < arc[k] - reach:
            sx -= pts[lo][0]; sy -= pts[lo][1]; lo += 1
        out.append((sx / (hi - lo), sy / (hi - lo)))
    out[0], out[-1] = pts[0], pts[-1]
    return out


def _seg_near(q: Point, a: Point, b: Point) -> Point:
    """The point of segment ab nearest q."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / L2))
    return (a[0] + t * dx, a[1] + t * dy)


_OUTLINE_MIN_SEGS = 40      # an outlined line has 40 segments or more
_OUTLINE_CLOSE_PT = 0.01    # its outline closed within 0.01 pt
_OUTLINE_SPAN_FRAC = 0.2    # small outlines span under 20% of the plot both ways
_OUTLINE_MAX_W_PT = 3.0     # an outlined line is at most 3 pt wide
_OUTLINE_MIN_W_PT = 0.05    # and at least 0.05 pt
_OUTLINE_MAX_SLICES = 100000  # slices across one shape, each way, at most
_OUTLINE_MAX_W_FRAC = 0.02  # and 2% of the plot's diagonal
_OUTLINE_MIN_LENGTHS = 15   # and at least 15 widths long
_OUTLINE_SPREAD_WIDTHS = 6  # a slice's crossings within 6 widths
_OUTLINE_REACH_WIDTHS = 12  # slice middles chained within 12 widths
_OUTLINE_FOUND_FRAC = 0.8   # 80% of the slices on the centre line


def _outlined_lines(graph: GraphOut, paths: list[Path], inside: Callable[[Point], bool]) -> list[LinePiece]:
    """Lines converted to outlines (978-3-031-36060-2_2-006: each d3 curve
    of Figure 2.3 is one filled shape of 1 600 - 2 300 edges, a staircase of
    0.42 pt steps where the short square-capped strokes overlapped): a
    filled, unstroked single closed contour of 40 edges or more inside the
    plot, spanning a fifth of its width or height, not all axis-parallel,
    long and thin - its width, area over half its perimeter, at most 3 pt
    and 2% of the plot's diagonal, its half perimeter 15 widths or more.
    The centre line is the middle of each slice across the shape: up and
    down every half width, and across (for steep parts), slices 6 widths
    long or less; the middles are chained from the end farthest from the
    shape's centre, averaged along the chain over a width either way, and
    simplified to within half the width (the original vertices cannot be
    told from the steps of the outline: each loop of its contour, one
    short stroke, touches both sides)."""
    x0, y0, x1, y1 = graph["rect"]
    diag = math.hypot(x1 - x0, y1 - y0)
    out: list[LinePiece] = []
    for p in paths:
        if not p.fill or p.stroke or len(p.subpaths) != 1:
            continue
        sp = p.subpaths[0]
        if len(sp.segs) < _OUTLINE_MIN_SEGS:
            continue
        flat = flatten_subpath(sp)
        # (the outline's points, its closing point left out when it repeats the first)
        pts: Sequence[Point] = (flat[:-1] if len(flat) > 2 and math.dist(flat[0], flat[-1]) < _OUTLINE_CLOSE_PT
                                else flat)
        if not all(inside(q) for q in pts):
            continue
        bx0, by0, bx1, by1 = bbox_of(pts)
        if bx1 - bx0 < _OUTLINE_SPAN_FRAC * (x1 - x0) and by1 - by0 < _OUTLINE_SPAN_FRAC * (y1 - y0):
            continue
        n = len(pts)
        half = sum(math.dist(pts[k], pts[(k + 1) % n]) for k in range(n)) / 2
        width = abs(polygon_area(pts)) / half if half else 0.0
        # (a band of a stacked area chart where its value is about 0 has
        # an area of almost nothing: 1-s2.0-S0166497225000653-main-010's
        # widths of 1e-14 pt asked for 10^16 slices, tens of gigabytes)
        if not _OUTLINE_MIN_W_PT <= width <= min(_OUTLINE_MAX_W_PT, _OUTLINE_MAX_W_FRAC * diag) or \
                half < _OUTLINE_MIN_LENGTHS * width:
            continue
        if all(axis_aligned(pts[k], pts[(k + 1) % n]) for k in range(n)) and \
                (bx1 - bx0 < 3 * width or by1 - by0 < 3 * width):
            continue                        # an outlined axis or grid line
        # the centre line: the middle of each slice across the shape - up
        # and down every half width where it is shallow, across where it is
        # steep (slices of 6 widths or less) - chained from one end, across
        # gaps of up to 12 widths (a steep run of steps, too wide both ways)
        edges = [(pts[k], pts[(k + 1) % n]) for k in range(n)]
        step = 0.5 * width
        if max(bx1 - bx0, by1 - by0) > _OUTLINE_MAX_SLICES * step:
            continue                        # (never so many slices)
        mids = []
        for k in (0, 1):                    # 0: vertical slices at x; 1: level ones at y
            lo_b, hi_b = (bx0, bx1) if k == 0 else (by0, by1)
            vs = []
            v = lo_b + step / 2
            while v < hi_b:
                vs.append(v)
                v += step
            # each edge cuts only the slices between its ends (every slice
            # against every edge took minutes on 2602.03839v2-029's
            # outlines of thousands of edges)
            cuts = [[] for _ in vs]
            for a, b in edges:
                e0, e1 = (a[k], b[k]) if a[k] <= b[k] else (b[k], a[k])
                i = max(0, bisect.bisect_left(vs, e0))
                while i < len(vs) and vs[i] < e1:
                    v = vs[i]
                    if (a[k] - v) * (b[k] - v) < 0:
                        f = (v - a[k]) / (b[k] - a[k])
                        cuts[i].append(a[1 - k] + f * (b[1 - k] - a[1 - k]))
                    i += 1
            for v, cs in zip(vs, cuts):
                if cs and max(cs) - min(cs) <= _OUTLINE_SPREAD_WIDTHS * width:
                    c = (min(cs) + max(cs)) / 2
                    mids.append((v, c) if k == 0 else (c, v))
        if len(mids) < 3:
            continue
        cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
        cur = max(mids, key=lambda q: math.hypot(q[0] - cx, q[1] - cy))
        left = set(range(len(mids)))
        left.discard(mids.index(cur))
        centre = [cur]
        # (the nearest slice found through cells of the 12 widths a step may
        # span: every slice against every other took minutes on
        # 2602.03839v2-029's long outlined curves)
        reach = _OUTLINE_REACH_WIDTHS * width
        grid = PointGrid(reach)
        for k, q in enumerate(mids):
            grid.add(k, q[0], q[1])
        while left:
            best = None
            for k in grid.near(cur[0], cur[1]):
                if k in left:
                    d = math.dist(mids[k], cur)
                    if best is None or (d, k) < best:
                        best = (d, k)
            if best is None or best[0] > reach:
                break                       # (a stray slice off the line)
            m = best[1]
            left.discard(m)
            cur = mids[m]
            centre.append(cur)
        if len(centre) < _OUTLINE_FOUND_FRAC * len(mids) or len(centre) < 3:
            continue
        # the slices' middles wobble where the outline steps: averaged along
        # the trace over a width either way, the ends kept; then wiggles
        # within half a width are hidden in the line
        line = _simplify(_smooth(centre, width), max(_SAME_POINT_PT, 0.5 * width))
        out.append({"pts": line, "rgb": p.fill_rgb, "style": ("solid", round(width, 2)),
                    "idx": p.idx})
    return out


_DASH_ASPECT = 2.5       # a dash is 2.5 times as long as wide or more
_SHORT_DASH_ASPECT = 1.8  # (1.8 when one colour draws several dashed lines)
_DASH_MAX_FRAC = 0.1     # and under 10% of the plot
_DASHED_MIN = 6          # 6 dashes or more
_DASHED_GAP_FRAC = 0.05  # a dash gap under 5% of the plot's width
_GRID_ROW_PT = 0.05      # a dashed grid line: its dashes level and in one row within 0.05 pt,
_GRID_ROW_SPAN = 0.8     # across 80% of the plot's width or more,
_GRID_ROW_TICK_PT = 0.5  # on a y tick within 0.5 pt
_DOT_MAX_PT = 1.5        # dots: dashes 1.5 pt long or less
_DOT_SAME_DEG = 5        # all slanted one way (within 5 degrees)
_DOT_TOL_FRAC = 0.5      # their line's corners kept to within half a dot


def _dashed_lines(graph: GraphOut, paths: list[Path], inside: Callable[[Point], bool]) -> list[LinePiece]:
    """Dashed lines drawn as small filled quadrilaterals: per colour, the
    dashes chained left to right, with a corner wherever the direction of
    successive dashes changes (or, on a dense labelled x axis, the line read
    at each label)."""
    x0, y0, x1, y1 = graph["rect"]
    w, h = x1 - x0, y1 - y0
    dashes: dict[RGB | None, list[Dash]] = {}   # colour -> its dashes
    stubs: dict[RGB | None, list[Dash]] = {}    # (shorter dashes, under 2.5 : 1 - see below)
    # (the plot box may reach past the axis lines to the ends of ticks
    # drawn outwards as filled dashes: those outside the lines are ticks -
    # Google-consumer-workloads-data-movement-004's y ticks, read as a line)
    ya, xa = graph["y"], graph["x"]
    left = ya["pos"] if ya.get("has_line") and ya.get("orient") == "y" and ya["pos"] > x0 + 0.5 else None
    foot = xa["pos"] if xa.get("has_line") and xa.get("orient") == "x" and xa["pos"] > y0 + 0.5 else None
    for p in paths:
        if not p.fill or p.stroke:
            continue
        for sp in p.subpaths:
            if len(sp.segs) not in (3, 4) or sp.segs.has_curves():
                continue
            q = vertices(sp)[:4]
            if not all(inside(v) for v in q) or (left is not None and all(v[0] <= left + 0.5 for v in q)) or \
                    (foot is not None and all(v[1] <= foot + 0.5 for v in q)):
                continue
            e = [math.hypot(q[(i + 1) % 4][0] - q[i][0], q[(i + 1) % 4][1] - q[i][1]) for i in range(4)]
            longs = max(e[0], e[1]), min(e[0], e[1])
            if longs[1] <= 0 or longs[0] / longs[1] < _SHORT_DASH_ASPECT or longs[0] > _DASH_MAX_FRAC * max(w, h):
                continue        # not slender, or too long for a dash
            stubby = longs[0] / longs[1] < _DASH_ASPECT
            # the dash's centre line runs between the middles of its short sides
            if e[0] >= e[1]:     # short sides are 1-2 and 3-0
                a = ((q[1][0] + q[2][0]) / 2, (q[1][1] + q[2][1]) / 2)
                b = ((q[3][0] + q[0][0]) / 2, (q[3][1] + q[0][1]) / 2)
            else:
                a = ((q[0][0] + q[1][0]) / 2, (q[0][1] + q[1][1]) / 2)
                b = ((q[2][0] + q[3][0]) / 2, (q[2][1] + q[3][1]) / 2)
            (stubs if stubby else dashes).setdefault(p.fill_rgb, []).append((min(a, b), max(a, b), p.idx))
    # (dashed grid lines drawn as filled dashes are no data: level rows
    # across the plot on the y ticks - Google-consumer-workloads-data-
    # movement-004's, all of a figure in one path, with no drawing order
    # to part them, chained into one line zigzagging between them)
    yticks = [t for t, _ in graph["y"].get("ticks", ())]
    if yticks:
        for kind in (dashes, stubs):
            for rgb, ds in list(kind.items()):
                rows: dict[int, list[Dash]] = {}
                for d in ds:
                    if abs(d[0][1] - d[1][1]) <= _GRID_ROW_PT:
                        rows.setdefault(round(d[0][1] / _GRID_ROW_PT), []).append(d)
                grid = set()
                for row in rows.values():
                    y = row[0][0][1]
                    if len(row) >= _DASHED_MIN and \
                            max(d[1][0] for d in row) - min(d[0][0] for d in row) >= _GRID_ROW_SPAN * w and \
                            any(abs(y - t) <= _GRID_ROW_TICK_PT for t in yticks):
                        grid |= {id(d) for d in row}
                if grid:
                    kind[rgb] = [d for d in ds if id(d) not in grid]
    series: list[LinePiece] = []
    groups = []
    for rgb, ds in dashes.items():
        if not ds:
            continue
        ds.sort()
        # (several dashed lines of one colour: chained apart - ssrn-305481-
        # 031's three black series, short, long and long-and-short dashes,
        # sorted together by x made one line jumping between them)
        chains = _dash_chains(ds)
        if stubs.get(rgb) and median(math.dist(a, b) for a, b, _ in ds) <= _DOT_MAX_PT:
            # (dots: those a little stubbier are dots of the same line -
            # BassModelWithExplanatoryParameters-003's 0.75 x 0.3 pt dots,
            # 18 of 101 slender enough alone)
            ds = sorted(ds + stubs[rgb])
            chains = _dash_chains(ds)
        elif len(chains) > 1 and stubs.get(rgb):
            # (several lines of one colour: their dashes as short as 1.8 : 1
            # count too - ssrn-305481-031's line of short dashes, each
            # 1.5 x 0.75 pt, is the third)
            ds = sorted(ds + stubs[rgb])
            chains = _dash_chains(ds)
        groups += [(rgb, c) for c in chains]
    for rgb, ds in groups:
        if len(ds) < _DASHED_MIN:
            continue
        # gaps between dashes are short; the chain must run left to right
        gap = median(ds[i + 1][0][0] - ds[i][1][0] for i in range(len(ds) - 1))
        if gap > _DASHED_GAP_FRAC * w:
            continue
        pts = [ds[0][0]]
        for (a1, b1, _), (a2, b2, _) in zip(ds, ds[1:]):
            d1 = (b1[0] - a1[0], b1[1] - a1[1])
            d2 = (b2[0] - a2[0], b2[1] - a2[1])
            ang = abs(math.atan2(d1[0] * d2[1] - d1[1] * d2[0], d1[0] * d2[0] + d1[1] * d2[1]))
            if ang > math.radians(2):
                v = line_intersection(a1, d1, a2, d2)
                if v and b1[0] - _DASH_JOIN_PT <= v[0] <= a2[0] + _DASH_JOIN_PT:
                    pts.append(v)              # corner in the gap
                elif v and a1[0] <= v[0] <= b1[0]:
                    pts.append(v)              # corner inside a dash
        pts.append(ds[-1][1])
        lens = [math.dist(a, b) for a, b, _ in ds]
        dirs = [math.atan2(b[1] - a[1], b[0] - a[0]) for a, b, _ in ds]
        if median(lens) <= _DOT_MAX_PT and max(dirs) - min(dirs) <= math.radians(_DOT_SAME_DEG):
            # (dots all slanted one way, like a pen's nib, whatever the
            # curve does: the line runs through their middles -
            # BassModelWithExplanatoryParameters-003's Excel dotted curves,
            # 101 parallelograms 0.75 x 0.3 pt each)
            mids = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b, _ in ds]
            pts = _simplify([ds[0][0], *mids, ds[-1][1]], max(_SAME_POINT_PT, _DOT_TOL_FRAC * median(lens)))
        # on a dense labelled x axis (dates, categories) every series has its
        # corners at the label positions: read the dashed line there, as
        # gentle bends between dashes are easy to miss
        xs_lab = sorted(t for t, _ in graph["x"].get("ticks", ()))
        if graph["x"]["map"]["kind"] != "log" and len(xs_lab) >= _DASHED_MIN:
            samp = _sample_chain(ds, xs_lab)
            # (on a category axis a line's points can only be at the
            # categories: ssrn-305481-031's dashed lines bend a little at
            # many dash joints, and gave 40 corners for 23 years)
            if len(samp) >= len(pts) - 1 or (graph["x"]["map"]["kind"] == "nominal" and samp):
                pts = samp
        series.append({"pts": pts, "rgb": rgb, "style": ("dashed",), "idx": min(d[2] for d in ds),
                       "dash_lens": [math.dist(a, b) for a, b, _ in ds]})
    return series


_CHAIN_OVERLAP_FRAC = 0.1  # several lines: 10% of successive dashes side by side in x
_CHAIN_APART_PT = 2.0      # (more than 2 pt apart across)
_CHAIN_BACK_PT = 10.0      # a dash starting 10 pt left of the last one drawn begins another line


def _dash_chains(ds: list[Dash]) -> list[list[Dash]]:
    """The dashes of one colour (sorted by left end) as the lines they make.
    One line when they follow one another in x; when one in ten successive
    pairs or more stand side by side (overlapping in x, over 2 pt apart),
    several lines, parted by drawing order: a program draws a line's dashes
    one after another from left to right, so a dash starting well left of
    the one drawn before it (by 10 pt or more) begins another line
    (ssrn-305481-031: Excel's three series, one after another)."""
    if len(ds) < 2:
        return [ds]
    side = sum(1 for d1, d2 in zip(ds, ds[1:]) if d2[0][0] < d1[1][0] - 0.1 and
               abs(d2[0][1] - _y_at(d1, d2[0][0])) > _CHAIN_APART_PT)
    if side < _CHAIN_OVERLAP_FRAC * (len(ds) - 1):
        return [ds]
    chains = []
    for d in sorted(ds, key=lambda d: d[2]):
        if chains and d[0][0] >= chains[-1][-1][1][0] - _CHAIN_BACK_PT:
            chains[-1].append(d)
        else:
            chains.append([d])
    return [sorted(c) for c in chains]


def _y_at(d: tuple[Point, Point, float], x: float) -> float:
    """The height of dash d's centre line at x (its nearer end beyond it)."""
    (ax, ay), (bx, by), _ = d
    if bx == ax:
        return ay
    f = min(1.0, max(0.0, (x - ax) / (bx - ax)))
    return ay + f * (by - ay)


def _sample_chain(ds: list[Dash], xs: list[float]) -> list[Point]:
    """The chained dashes `ds` read (interpolated) at each x of `xs` that
    the chain reaches, within half a label spacing of its ends (a dash
    pattern may stop short of the line's last corner)."""
    chain = []
    for a, b, _ in ds:
        chain += [a, b]
    samp = []
    reach = 0.5 * min(b - a for a, b in zip(xs, xs[1:]))
    for xv in xs:
        if not (chain[0][0] - reach <= xv <= chain[-1][0] + reach):
            continue
        for (u, v) in zip(chain, chain[1:]):
            if u[0] - 1e-9 <= xv <= v[0] + 1e-9 or (xv < chain[0][0] and u is chain[0]) \
                    or (xv > chain[-1][0] and v is chain[-1]):
                f = 0.0 if v[0] == u[0] else (xv - u[0]) / (v[0] - u[0])
                samp.append((xv, u[1] + f * (v[1] - u[1])))
                break
    return samp


_SLOPE_END_PT = 1.0   # a slope line's ends on two categories' places within 1 pt
_SLOPE_MIN = 2        # a slope chart has 2 such lines or more


def slope_lines(graph: GraphOut, paths: list[Path]) -> list[LineSeries]:
    """The lines of a slope chart drawn without markers (each a straight
    stroke of two corners, under the 3 corners a line series needs): on a
    category x axis, two or more strokes each from one category's place to
    another's (within 1 pt), inside the plot - slope_lines.pdf of the
    variations tried for mpl-slope.  Each is a series of its two ends."""
    mx = graph["x"]["map"]
    if graph.get("rot") or mx["kind"] != "nominal" or len(mx["ticks"]) < 2:
        return []
    places = sorted({p for p, _ in mx["ticks"]})
    _x0, y0, _x1, y1 = graph["rect"]
    out: list[LineSeries] = []
    for p in paths:
        if not p.stroke or len(p.subpaths) != 1 or p.subpaths[0].segs.has_curves():
            continue
        pts = vertices(p.subpaths[0])
        if len(pts) != 2 or not all(y0 - 1 <= q[1] <= y1 + 1 for q in pts):
            continue
        at = [min(places, key=lambda c: abs(c - q[0])) for q in pts]
        if at[0] == at[1] or any(abs(c - q[0]) > _SLOPE_END_PT for c, q in zip(at, pts)):
            continue
        a, b = sorted(pts)
        out.append({"pts": [a, b], "points": [a, b], "rgb": p.stroke_rgb, "style": ("solid", 1.0),
                    "idx": p.idx})
    return out if len(out) >= _SLOPE_MIN else []
