"""The vertices of data lines: stroked polylines (also as dashes chained),
lines drawn as filled outlines or as dashes, joined across gaps, put on
a common grid; arrowheads and smoothing.
"""

import bisect
import math

from ..geometry import (
    axis_aligned, bbox_of, flatten_subpath, inside_rect, line_intersection, median, polygon_area,
    vertices)
from ..spatial import PointGrid
from .common import _LINE_TOL_FRAC
from .bars import _inner_frames


_SAME_POINT_PT = 0.05  # consecutive vertices this close (pt) are one point
_SERIES_MIN = 3        # a line series has 3 points or more


def find_line_series(graph, paths):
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
    of its own, as the density curves of 2204.07073-010, or a legend)."""
    rect = graph["rect"]
    tol = max(1.0, _LINE_TOL_FRAC * max(rect[2] - rect[0], rect[3] - rect[1]))
    frames = _inner_frames(rect, paths)

    def inside(q):
        return inside_rect(rect, q[0], q[1], tol) and not any(
            inside_rect(f, q[0], q[1]) for f in frames)

    stroked = _regrid(_stroked_lines(paths, inside, rect, tol))
    drawn = {id(s) for s in stroked}
    series = stroked + _dashed_lines(graph, paths, inside) + _outlined_lines(graph, paths, inside)
    out = []
    for s in series:
        # every vertex of a stroked line is a data point, a repeated one
        # too (points with the same x and y are all reported); the corners
        # of lines traced from dashes or outlines repeat by the tracing,
        # and are taken once
        if id(s) in drawn:
            pts = list(s["pts"])
        else:
            pts = []
            for q in s["pts"]:
                if not pts or math.hypot(q[0] - pts[-1][0], q[1] - pts[-1][1]) > _SAME_POINT_PT:
                    pts.append(q)
        if len(pts) >= _SERIES_MIN:
            out.append(dict(s, points=pts))
    return _drop_arrowheads(out, rect)


_ON_LINE_PT = 0.5       # a point on a line: within 0.5 pt
_HEAD_MAX_FRAC = 0.05   # an arrowhead's sides are under 5% of the plot's diagonal
_HEAD_SIDES_FRAC = 0.1  # and equal within 10%


def _drop_arrowheads(series, rect):
    """Arrowheads are no data lines: a line of two strokes of one length
    (within 10%), each under 5% of the plot's diagonal, whose tip lies on
    another line (within 0.5 pt of one of its segments).  song2025rigorous-
    002's phase plot draws its yearly path with an arrowhead on every step:
    21 corners and 60 arrowhead corners."""
    diag = math.hypot(rect[2] - rect[0], rect[3] - rect[1])

    def on_line(q, pts):
        for a, b in zip(pts, pts[1:]):
            dx, dy = b[0] - a[0], b[1] - a[1]
            L2 = dx * dx + dy * dy
            t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / L2))
            if math.hypot(a[0] + t * dx - q[0], a[1] + t * dy - q[1]) <= _ON_LINE_PT:
                return True
        return False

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


_STRAIGHT_PT = 0.02  # a vertex this far (pt) from the chord makes a bend


def _straight_segs(sp):
    """Are all the subpath's segments straight?  A curve whose control
    points lie on its chord (within 0.02 pt) is a straight segment written
    as a curve (ArianeWuerbach-Phd-219: about 400 of each trace plot's 5 254
    segments)."""
    q = sp["start"]
    for s in sp["segs"]:
        if s[0] == "c":
            a, b = q, s[-1]
            dx, dy = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dy)
            for c in s[1:3]:
                d = abs(dx * (c[1] - a[1]) - dy * (c[0] - a[0])) / L if L else math.dist(c, a)
                if d > _STRAIGHT_PT:
                    return False
        elif s[0] != "l":
            return False
        q = s[-1]
    return True


def _clipped_to(p, rect, tol):
    """Was the path drawn clipped to the plot box (within tol)?"""
    c = p.get("clip")
    return bool(c) and all(abs(a - b) <= tol for a, b in zip(c, rect))


_DASH_GAP_MIN_PT = 0.05    # dash gaps are 0.05 pt or more
_DASHES_MIN = 6            # a dashed line has 6 dashes or more
_DASH_GAPS_MIN = 5         # (5 gaps or more)
_DASH_GAP_MAX_FRAC = 0.03  # its gaps under 3% of the plot
_DASH_GAP_LO = 0.5         # and within 0.5 to 1.3 times the median gap
_DASH_GAP_HI = 1.3         # (the longest gap, in median gaps)
_DASH_JOIN_PT = 0.1        # dashes join across a gap within 0.1 pt of a vertex


def _chain_stroked_dashes(pieces, rect):
    """Dashed lines whose dashes are stroked one by one (Sovinsky-paper-017:
    PDF-XChange prints Stata's dashed line as one two-point stroke per dash,
    a dash bent at a corner as two strokes that touch).  The pieces of one
    colour and width, in drawing order, are one dashed line when five or
    more breaks between them are gaps of one length (0.5 to 1.3 times their
    median, which is at most 3% of the plot's larger side: a gap across a
    corner is shorter) and every other break touches (within 0.05 pt).  A corner inside a gap is where the two dashes
    either side, extended, meet (when they turn by more than 2 degrees and
    the meeting point lies in the gap).  The chain is one piece, style
    ("dashed",); the dash ends stay vertices, to be dropped by _regrid."""
    if rect is None:
        return pieces
    big = max(rect[2] - rect[0], rect[3] - rect[1])
    groups = {}
    for pc in pieces:
        groups.setdefault((pc["rgb"], pc["style"]), []).append(pc)
    out = []
    for key, ps in groups.items():
        breaks = [math.dist(a["pts"][-1], b["pts"][0]) for a, b in zip(ps, ps[1:])]
        gaps = [d for d in breaks if d >= _DASH_GAP_MIN_PT]
        med = median(gaps) if gaps else None
        if len(ps) < _DASHES_MIN or len(gaps) < _DASH_GAPS_MIN or med > _DASH_GAP_MAX_FRAC * big or \
                any(not _DASH_GAP_LO * med <= d <= _DASH_GAP_HI * med for d in gaps):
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


_RIGHTWARD_PT = 0.1  # points running rightward, back by 0.1 pt at most


def _rightward(xs):
    """Do the x positions run left to right (a corner put in a dash gap
    may lie a hair, 0.1 pt, before the dash end it follows)?"""
    return all(b > a - _RIGHTWARD_PT for a, b in zip(xs, xs[1:])) and xs[-1] > xs[0]


_GRID_MIN = 5  # a gridded series has 5 points or more


def _grid_of(pts, tol=0.35):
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


def _at(pts, x):
    """The polyline's y at x (the end value just past either end)."""
    if x <= pts[0][0]:
        return pts[0][1]
    for u, v in zip(pts, pts[1:]):
        if u[0] <= x <= v[0]:
            return u[1] if v[0] == u[0] else u[1] + (x - u[0]) / (v[0] - u[0]) * (v[1] - u[1])
    return pts[-1][1]


_REGRID_PIECES = 0.8  # pieces of a series stroked one by one: 80% of its segments


def _regrid(series, tol=0.35, near=0.4):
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
    def read(s, a, d):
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
    def printed(s):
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
    return [dict(s, pts=r) if r is not None else s for s, r in zip(series, best[2])]


_JOIN_PT = 0.01  # series pieces meet within 0.01 pt


def _stroked_lines(paths, inside, rect=None, tol=1.0):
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
    pieces = []
    for p in paths:
        if not p["stroke"] or p["fill"]:
            continue
        clipped = rect is not None and _clipped_to(p, rect, tol)
        for sp in p["subpaths"]:
            if sp["closed"] or not sp["segs"] or not _straight_segs(sp):
                continue
            pts = vertices(sp)
            n_in = sum(1 for q in pts if inside(q))
            if n_in < len(pts) and not clipped:
                continue
            # (axis-parallel pieces - grid lines, ticks, axes, steps of a
            # frame - are no lines alone, but may be the level stretches of
            # a line printed piece by piece: Sovinsky-paper-017's flat runs
            # and level dashes)
            flat = all(axis_aligned(a, b) for a, b in zip(pts, pts[1:]))
            pieces.append({"pts": pts, "rgb": p["stroke_rgb"], "style": ("solid", round(p.get("lw", 0), 2)),
                           "idx": p["idx"], "clip": p.get("clip") if clipped else None,
                           "seen": n_in >= 2, "flat": flat, "pieces": 1})

    pieces = _chain_stroked_dashes(pieces, rect)

    def out_of_clip(pc, q):
        c = pc["clip"]
        return c is not None and not inside_rect(c, q[0], q[1], _JOIN_PT)

    def cut_pair(a, b):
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
    series = []
    heads, tails, members = {}, {}, {}      # (rgb, style) -> PointGrid of series numbers / list

    def file_ends(k, n):
        s = series[n]
        heads[k].add(n, *s["pts"][0])
        tails[k].add(n, *s["pts"][-1])

    def unfile_ends(k, n):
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
            members[k].append(len(series) - 1)
            file_ends(k, len(series) - 1)
    series = [s for s in series if not s["flat"]]
    shown = {(s["rgb"], s["style"]) for s in series if s["seen"]}
    return [s for s in series if s["seen"] or (s["rgb"], s["style"]) in shown]


def _simplify(pts, tol):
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


def _smooth(pts, reach):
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


def _seg_near(q, a, b):
    """The point of segment ab nearest q."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    L2 = dx * dx + dy * dy
    t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((q[0] - a[0]) * dx + (q[1] - a[1]) * dy) / L2))
    return (a[0] + t * dx, a[1] + t * dy)


_OUTLINE_MIN_SEGS = 40      # an outlined line has 40 segments or more
_OUTLINE_CLOSE_PT = 0.01    # its outline closed within 0.01 pt
_OUTLINE_SPAN_FRAC = 0.2    # small outlines span under 20% of the plot both ways
_OUTLINE_MAX_W_PT = 3.0     # an outlined line is at most 3 pt wide
_OUTLINE_MAX_W_FRAC = 0.02  # and 2% of the plot's diagonal
_OUTLINE_MIN_LENGTHS = 15   # and at least 15 widths long
_OUTLINE_SPREAD_WIDTHS = 6  # a slice's crossings within 6 widths
_OUTLINE_REACH_WIDTHS = 12  # slice middles chained within 12 widths
_OUTLINE_FOUND_FRAC = 0.8   # 80% of the slices on the centre line


def _outlined_lines(graph, paths, inside):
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
    out = []
    for p in paths:
        if not p["fill"] or p["stroke"] or len(p["subpaths"]) != 1:
            continue
        sp = p["subpaths"][0]
        if len(sp["segs"]) < _OUTLINE_MIN_SEGS:
            continue
        pts = flatten_subpath(sp)
        if len(pts) > 2 and math.dist(pts[0], pts[-1]) < _OUTLINE_CLOSE_PT:
            pts = pts[:-1]
        if not all(inside(q) for q in pts):
            continue
        bx0, by0, bx1, by1 = bbox_of(pts)
        if bx1 - bx0 < _OUTLINE_SPAN_FRAC * (x1 - x0) and by1 - by0 < _OUTLINE_SPAN_FRAC * (y1 - y0):
            continue
        n = len(pts)
        half = sum(math.dist(pts[k], pts[(k + 1) % n]) for k in range(n)) / 2
        width = abs(polygon_area(pts)) / half if half else 0.0
        if not 0 < width <= min(_OUTLINE_MAX_W_PT, _OUTLINE_MAX_W_FRAC * diag) or half < _OUTLINE_MIN_LENGTHS * width:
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
        out.append({"pts": line, "rgb": p["fill_rgb"], "style": ("solid", round(width, 2)),
                    "idx": p["idx"]})
    return out


_DASH_ASPECT = 2.5       # a dash is 2.5 times as long as wide or more
_DASH_MAX_FRAC = 0.1     # and under 10% of the plot
_DASHED_MIN = 6          # 6 dashes or more
_DASHED_GAP_FRAC = 0.05  # a dash gap under 5% of the plot's width


def _dashed_lines(graph, paths, inside):
    """Dashed lines drawn as small filled quadrilaterals: per colour, the
    dashes chained left to right, with a corner wherever the direction of
    successive dashes changes (or, on a dense labelled x axis, the line read
    at each label)."""
    x0, y0, x1, y1 = graph["rect"]
    w, h = x1 - x0, y1 - y0
    dashes = {}             # colour -> [(left end, right end, drawing step)]
    for p in paths:
        if not p["fill"] or p["stroke"]:
            continue
        for sp in p["subpaths"]:
            if len(sp["segs"]) not in (3, 4) or any(s[0] != "l" for s in sp["segs"]):
                continue
            q = vertices(sp)[:4]
            if not all(inside(v) for v in q):
                continue
            e = [math.hypot(q[(i + 1) % 4][0] - q[i][0], q[(i + 1) % 4][1] - q[i][1]) for i in range(4)]
            longs = max(e[0], e[1]), min(e[0], e[1])
            if longs[1] <= 0 or longs[0] / longs[1] < _DASH_ASPECT or longs[0] > _DASH_MAX_FRAC * max(w, h):
                continue        # not slender, or too long for a dash
            # the dash's centre line runs between the middles of its short sides
            if e[0] >= e[1]:     # short sides are 1-2 and 3-0
                a = ((q[1][0] + q[2][0]) / 2, (q[1][1] + q[2][1]) / 2)
                b = ((q[3][0] + q[0][0]) / 2, (q[3][1] + q[0][1]) / 2)
            else:
                a = ((q[0][0] + q[1][0]) / 2, (q[0][1] + q[1][1]) / 2)
                b = ((q[2][0] + q[3][0]) / 2, (q[2][1] + q[3][1]) / 2)
            dashes.setdefault(p["fill_rgb"], []).append((min(a, b), max(a, b), p["idx"]))
    series = []
    for rgb, ds in dashes.items():
        if len(ds) < _DASHED_MIN:
            continue
        ds.sort()
        # gaps between dashes are short; the chain must run left to right
        gap = median(ds[i + 1][0][0] - ds[i][1][0] for i in range(len(ds) - 1))
        if gap is None or gap > _DASHED_GAP_FRAC * w:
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
        # on a dense labelled x axis (dates, categories) every series has its
        # corners at the label positions: read the dashed line there, as
        # gentle bends between dashes are easy to miss
        xs_lab = sorted(t for t, _ in graph["x"].get("ticks", ()))
        if graph["x"]["map"]["kind"] != "log" and len(xs_lab) >= _DASHED_MIN:
            samp = _sample_chain(ds, xs_lab)
            if len(samp) >= len(pts) - 1:
                pts = samp
        series.append({"pts": pts, "rgb": rgb, "style": ("dashed",), "idx": min(d[2] for d in ds)})
    return series


def _sample_chain(ds, xs):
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
