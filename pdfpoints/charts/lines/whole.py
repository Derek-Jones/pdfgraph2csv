"""Lines converted whole to the outlines of their strokes, each a filled
ribbon across the plot in a colour of its own (whole_lines).
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from ...colours import is_coloured
from ...geometry import (
    bbox_of,
    exact_sum,
    flatten_subpath,
    median,
    mid_point,
    steps_between,
    vertices,
)
from ...model import RGB, GraphOut, LineSeries, Path, Point, Seg
from .outlined import centre_across
from .shared import simplify

_LINES_MIN = 3            # three lines or more (cheyette2024limited-006: 15)
_WIDTH_PT = (0.1, 1.5)    # a line's width (0.55)
_WIDTHS_ALIKE = 1.15      # the widest line 1.15 times the thinnest at most (1.03; bands: 1.9)
_ACROSS_FRAC = 0.8        # each runs across 0.8 of the plot (0.92)
_CORNERS_MIN = 6          # an outline of six corners or more, of straight edges
_JOIN_MAX_PT = 2.0        # its round joins and caps 2 pt across at most (0.6)
_BENT_PT = 0.05           # longer ones straight, their handles within 0.05 pt of the chord, or followed
_FOLLOW_PT = 1.2          # in steps of 1.2 pt or more, long edges by _SHORT_WIDTHS
_STEPS_MIN = 5            # corners of the lines over five places or more, evenly spaced: every line read there (19)
_STEP_LINES = 3           # each place a corner of three lines or more
_STEP_SHARE = 0.5         # and of half as many as the fifth most shared
_SAME_RGB = 0.02          # colours this close are one line's, drawn again over a tint (0.01)
_STEP_OFF_PT = 0.25       # within 0.25 pt of it (0.1)
_SHORT_WIDTHS = 1.5       # edges under 1.5 widths long are joins and caps (0.15 of a width to 1.0)
_STRAIGHT_DEG = 3.0       # edges turning less than this meet at their ends' middle, not where they cross
_REACH_WIDTHS = 3.0       # a corner lies within three widths of its edges' ends


def _bezier(t: float, a: float, b: float, c: float, d: float) -> float:
    return (1 - t) ** 3 * a + 3 * (1 - t) ** 2 * t * b + 3 * (1 - t) * t * t * c + t ** 3 * d


def _polygon(p: Path, graph: GraphOut) -> tuple[list[Point], list[Point]] | None:
    """(The corners of a coloured fill of one outline of straight edges
    that runs across the plot, those among them that only follow a bent
    edge), or None."""
    rgb = p.fill_rgb
    if not p.fill or p.stroke or rgb is None or not is_coloured(rgb) or len(p.subpaths) != 1:
        return None
    x0, y0, x1, y1 = graph["rect"]
    pts: list[Point] = []
    bent: list[Point] = []
    at = p.subpaths[0].start
    segments: list[Seg] = [("l", at), *p.subpaths[0].segs]
    for seg in segments:
        end = seg[-1]
        if not (x0 - 1 <= end[0] <= x1 + 1 and y0 - 1 <= end[1] <= y1 + 1):
            return None                   # (before a curve that runs far off is followed)
        long = math.dist(at, end)
        if seg[0] == "c" and long > _JOIN_MAX_PT and any(
                abs((end[0] - at[0]) * (q[1] - at[1]) - (end[1] - at[1]) * (q[0] - at[0])) > _BENT_PT * long for q in seg[1:-1]):
            # (corners smoothed away by the converter: followed)
            n = max(1, int(long / _FOLLOW_PT))
            for k in range(1, n):
                t = k / n
                bent.append((_bezier(t, at[0], seg[1][0], seg[2][0], end[0]), _bezier(t, at[1], seg[1][1], seg[2][1], end[1])))
                pts.append(bent[-1])
        if not pts or math.dist(end, pts[-1]) > 1e-6:
            pts.append(end)
        at = end
    if len(pts) > 1 and math.dist(pts[0], pts[-1]) <= 1e-6:
        pts.pop()
    if len(pts) < _CORNERS_MIN:
        return None
    lo, hi = min(q[0] for q in pts), max(q[0] for q in pts)
    if hi - lo < _ACROSS_FRAC * (x1 - x0) or lo < x0 - 1 or hi > x1 + 1 or \
            any(not y0 - 1 <= q[1] <= y1 + 1 for q in bent):
        return None
    return pts, bent


def _width(pts: Sequence[Point]) -> float:
    """The width of the ribbon of that outline: its area over half its
    length round."""
    area = around = 0.0
    for a, b in zip(pts, [*pts[1:], pts[0]]):
        area += a[0] * b[1] - b[0] * a[1]
        around += math.dist(a, b)
    return abs(area) / around if around else 0.0


def _round(pts: Sequence[Point]) -> float:
    """The length round an outline."""
    return exact_sum(math.dist(a, b) for a, b in zip(pts, [*pts[1:], pts[0]]))


def _steps(lines: list[list[Point]]) -> list[float]:
    """The evenly spaced places along x where the lines' corners stand (one
    line's straight run passes over some), or []."""
    xs = sorted((q[0], k) for k, ln in enumerate(lines) for q in ln)
    runs: list[list[tuple[float, int]]] = []
    for q in xs:
        if runs and q[0] - runs[-1][0][0] <= 2 * _STEP_OFF_PT:
            runs[-1].append(q)
        else:
            runs.append([q])
    # (the places followed along bent edges are no corners: fewer lines each)
    shared = [len({k for _x, k in r}) for r in runs]
    least = max(_STEP_LINES, _STEP_SHARE * sorted(shared)[-_STEPS_MIN]) if len(shared) >= _STEPS_MIN else 0
    at = [median([x for x, _k in r]) for r, n in zip(runs, shared) if n >= least]
    if len(at) < _STEPS_MIN:
        return []
    step = median(steps_between(at))
    n = round((at[-1] - at[0]) / step)
    step = (at[-1] - at[0]) / max(n, 1)
    grid = [at[0] + i * step for i in range(n + 1)]
    return grid if all(min(abs(x - g) for g in grid) <= _STEP_OFF_PT for x in at) else []


def _at(line: list[Point], x: float) -> float | None:
    """The line's height at x, a corner's where one stands there."""
    near = min(line, key=lambda q: abs(q[0] - x))
    if abs(near[0] - x) <= _STEP_OFF_PT:
        return near[1]
    for a, b in zip(line, line[1:]):
        if a[0] <= x <= b[0] and b[0] > a[0]:
            return a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0])
    return None


def _side(pts: Sequence[Point], width: float, up: bool) -> list[Point] | None:
    """The stroke's corners from one side of its outline, left to right:
    each long edge moved half a width inwards, neighbours cut."""
    n = len(pts)
    left = min(range(n), key=lambda i: (pts[i][0], pts[i][1]))
    ring = [*pts[left:], *pts[:left]]
    if (exact_sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(ring, [*ring[1:], ring[0]])) > 0) == up:
        ring = [ring[0], *reversed(ring[1:])]         # (anticlockwise along the lower side)
    edges: list[tuple[Point, Point]] = []
    turn = -1.0 if up else 1.0
    end = max(q[0] for q in ring)
    for a, b in zip(ring, [*ring[1:], ring[0]]):
        long = math.dist(a, b)
        if long >= _SHORT_WIDTHS * width:
            if b[0] < a[0]:
                break                                 # (round the far end, on the way back)
            off = turn * width / 2 / long
            dx, dy = -(b[1] - a[1]) * off, (b[0] - a[0]) * off
            edges.append(((a[0] + dx, a[1] + dy), (b[0] + dx, b[1] + dy)))
        if b[0] >= end - 1e-6:
            break
    if not edges:
        return None
    out = [edges[0][0]]
    for (a, b), (c, d) in zip(edges, edges[1:]):
        ux, uy, vx, vy = b[0] - a[0], b[1] - a[1], d[0] - c[0], d[1] - c[1]
        cross = ux * vy - uy * vx
        mid = ((b[0] + c[0]) / 2, (b[1] + c[1]) / 2)
        if abs(cross) > math.sin(math.radians(_STRAIGHT_DEG)) * math.hypot(ux, uy) * math.hypot(vx, vy):
            t = ((c[0] - a[0]) * vy - (c[1] - a[1]) * vx) / cross
            q = (a[0] + t * ux, a[1] + t * uy)
            if math.dist(q, mid) > _REACH_WIDTHS * width:
                return None
            mid = q
        out.append(mid)
    out.append(edges[-1][1])
    return out


def whole_lines(graph: GraphOut, paths: list[Path]) -> tuple[list[LineSeries], set[int]] | None:
    """The lines of a plot each drawn as one filled outline of its stroke,
    across the plot, in a colour of its own (cheyette2024limited-006:
    fifteen curves to a panel, sharp peaks 45 pt high on steps of 4.7 pt,
    drawn over by light slivers of their flattened translucent copies).
    The corners come from the upper side and the lower, the mean of the
    two where both give as many; corners in even steps along x (one a unit
    here) are the data's places, and each line is read at them all.  Returns the lines and the steps of every
    coloured fill in the plot, or None."""
    found: dict[RGB, tuple[list[Point], list[Point], float, int]] = {}
    for p in paths:
        poly = _polygon(p, graph)
        if poly is None or p.fill_rgb is None:
            continue
        pts, bent = poly
        w = _width(pts)
        # (the longest of a colour: the strip along the foot is drawn again)
        rgb = next((c for c in found if all(abs(u - v) <= _SAME_RGB for u, v in zip(c, p.fill_rgb))), p.fill_rgb)
        if rgb in found and _round(pts) <= _round(found[rgb][0]):
            continue
        if _WIDTH_PT[0] <= w <= _WIDTH_PT[1]:
            found[rgb] = (pts, bent, w, p.idx)
    # (all of one width: confidence bands are not - 2602.03839v2-029's)
    if len(found) < _LINES_MIN or max(w for _p, _b, w, _i in found.values()) > _WIDTHS_ALIKE * min(w for _p, _b, w, _i in found.values()):
        return None
    out: list[LineSeries] = []
    corners: list[list[Point]] = []
    for rgb, (pts, bent, w, idx) in found.items():
        sides = [s for s in (_side(pts, w, up=True), _side(pts, w, up=False)) if s is not None]
        if not sides:
            return None
        line = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b in zip(*sides)] \
            if len(sides) == 2 and len(sides[0]) == len(sides[1]) else max(sides, key=len)
        corners.append([q for q in line if all(math.dist(q, b) > w for b in bent)])
        out.append({"pts": line, "points": line, "rgb": rgb, "dashed": False, "width": round(w, 2), "idx": idx, "pieces": 1})
    grid = _steps(corners)
    if grid:
        for ln in out:
            ln["pts"] = ln["points"] = [(x, y) for x in grid if (y := _at(ln["points"], x)) is not None]
    x0, y0, x1, y1 = graph["rect"]
    used = {p.idx for p in paths if p.fill and not p.stroke and p.fill_rgb is not None and
            all(x0 - 1 <= q[0] <= x1 + 1 and y0 - 1 <= q[1] <= y1 + 1 for sp in p.subpaths for q in vertices(sp))}
    return out, used


_DASHES_MIN = 20          # a line of twenty dashes or more in one path (PhysRevA.104.012214-007: 77 to 153)
_DASH_WIDTHS = 12.0       # a dash up to twelve widths long is one place (4 and 1)
_LAP_WIDTHS = 2.0         # the pieces follow each other along x, lapping by two widths at most


def _dashes(p: Path, graph: GraphOut) -> tuple[list[Point], float] | None:
    """(The centre line, the width) of a coloured path whose outlines are
    thin and follow each other across the plot, or None."""
    rgb = p.fill_rgb
    if not p.fill or p.stroke or rgb is None or not is_coloured(rgb):
        return None
    x0, y0, x1, y1 = graph["rect"]
    pieces: list[tuple[float, list[Point], float]] = []      # (left end, outline, width)
    for sp in p.subpaths:
        pts = list(flatten_subpath(sp))
        if len(pts) < 3:
            continue
        b = bbox_of(pts)
        if b[0] < x0 - 1 or b[2] > x1 + 1 or b[1] < y0 - 1 or b[3] > y1 + 1:
            return None
        pieces.append((b[0], pts, _width(pts)))
    if not pieces:
        return None
    pieces.sort(key=lambda q: q[0])
    width = median([w for _x, _q, w in pieces])
    lo, hi = pieces[0][0], max(max(v[0] for v in q) for _x, q, _w in pieces)
    if not _WIDTH_PT[0] <= width <= _WIDTH_PT[1] or hi - lo < _ACROSS_FRAC * (x1 - x0) or \
            any(max(v[0] for v in a[1]) - b[0] > _LAP_WIDTHS * width for a, b in zip(pieces, pieces[1:])):
        return None
    line: list[Point] = []
    for k, (_x, q, w) in enumerate(pieces):
        b = bbox_of(q)
        if b[2] - b[0] <= _DASH_WIDTHS * width:
            # (a dash: its middle, its ends' corners rounded too coarsely -
            # but the first one's start and the last one's end)
            mid = mid_point(b)
            line.append((b[0], mid[1]) if k == 0 else (b[2], mid[1]) if k == len(pieces) - 1 else mid)
            continue
        for v in centre_across(q, b, max(w, _WIDTH_PT[0]), width):
            if not line or v[0] > line[-1][0]:
                line.append(v)
    line.sort()
    return simplify(line, width / 3), width


def _lengths(p: Path) -> list[float]:
    """The lengths of a path's outlined dashes, from the left."""
    boxes = sorted(bbox_of(list(flatten_subpath(sp))) for sp in p.subpaths)
    return [math.hypot(b[2] - b[0], b[3] - b[1]) for b in boxes]


def dashed_wholes(graph: GraphOut, paths: list[Path]) -> tuple[list[LineSeries], set[int]] | None:
    """The lines of a plot each drawn as one path of filled outlines, the
    dashes of its line or the whole of it, in a colour of its own, three
    or more and one at least of twenty dashes (PhysRevA.104.012214-007:
    five lines to a panel, one solid, four dashed, running together over
    half the plot).  Returns the lines and their steps, or None."""
    found: dict[RGB, tuple[list[Point], float, Path]] = {}
    for p in paths:
        got = _dashes(p, graph)
        if got is None or p.fill_rgb is None:
            continue
        if p.fill_rgb in found:
            return None
        found[p.fill_rgb] = (*got, p)
    if len(found) < _LINES_MIN or max(len(p.subpaths) for _l, _w, p in found.values()) < _DASHES_MIN:
        return None
    out: list[LineSeries] = [{"pts": ln, "points": ln, "rgb": rgb, "dashed": len(p.subpaths) != 1, "width": round(w, 2),
                              "idx": p.idx, "pieces": len(p.subpaths)} for rgb, (ln, w, p) in found.items()]
    for line, (_l, _w, p) in zip(out, found.values()):
        if line["dashed"]:
            line["dash_lens"], line["steps"] = _lengths(p), [p.idx]
    return out, {p.idx for _l, _w, p in found.values()}
