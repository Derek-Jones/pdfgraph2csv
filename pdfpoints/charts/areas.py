"""Stacked area charts: the boundaries of the bands, sampled at the x
ticks; confidence bands: a lone band's two edges.
"""

from __future__ import annotations

import bisect
import math

from ..geometry import inside_rect, vertices
from ..model import Box, GraphOut, Path, Subpath, Symbol
from .common import _LINE_TOL_FRAC

_BAND_MIN_SEGS = 20    # a band's outline has 20 segments or more
_BAND_STEP_PT = 0.01   # band vertices apart by 0.01 pt
_BAND_MIN_POINTS = 10  # a band has 10 x positions or more
_BAND_SPAN_FRAC = 0.5  # spanning half the plot or more
_BAND_THIN_PT = 1.0    # a band with a corner given twice: 1 pt thick somewhere


_STRAIGHT_PT = 0.01     # a curve whose control points lie on its chord within 0.01 pt is straight


def _curves_straight(sp: Subpath) -> bool:
    """Whether every curve of a subpath is a straight line drawn as a
    curve (its control points on the chord): Excel draws a stacked area's
    baseline so (ssrn-1029383-026)."""
    q = sp.start
    for seg in sp.segs:
        if seg[0] == "c":
            a, b, end = seg[1], seg[2], seg[3]
            dx, dy = end[0] - q[0], end[1] - q[1]
            length = math.hypot(dx, dy)
            if length == 0:
                return False
            if any(abs((c[0] - q[0]) * dy - (c[1] - q[1]) * dx) / length > _STRAIGHT_PT for c in (a, b)):
                return False
            q = end
        else:
            q = seg[1]
    return True


def _band_chains(p: Path, rect: Box, tol: float, min_points: int = _BAND_MIN_POINTS,
                 inside: bool = True, repeats: bool = False) -> tuple | None:
    """A filled path that is one band of a stacked area chart: a closed
    polygon of straight segments running left to right along one edge and
    back along the other at the same x positions (plotly / matplotlib
    stackplot and fill_between); where the band is of no thickness (a
    series not yet started, economies-open-intelligence-005) the two edges
    share a vertex.  Returns (xs, top ys, bottom ys) left to right, or
    None."""
    if not p.fill or len(p.subpaths) != 1:
        return None
    sp = p.subpaths[0]
    # (the lowest band of a stack may run back along a straight baseline
    # of two corners: ggplot2 through cairo, gnuplot and pgfplots in the
    # user's styles pages "Stacked area chart" - a top of 10 x positions
    # or more is still asked for below, and a stack of two bands sharing
    # an edge)
    least = min(_BAND_MIN_SEGS, 2 * min_points) if not inside else min_points + 1
    if len(sp.segs) < least or (sp.segs.has_curves() and not _curves_straight(sp)):
        return None
    pts = vertices(sp)
    if len(pts) > 2 and math.dist(pts[0], pts[-1]) < _BAND_STEP_PT:
        pts = pts[:-1]
    if repeats:
        # (a vertex repeated: matplotlib's fill_between doubles the last
        # one - mpl-bands; confidence bands only, stacked areas are read
        # as they were)
        pts = [q for k, q in enumerate(pts) if k == 0 or math.dist(q, pts[k - 1]) >= _BAND_STEP_PT]
    # x positions (within 0.01 pt), and the outline's walk over them: up
    # to the right end, then back down to the left
    xs = []
    for x in sorted(q[0] for q in pts):
        if not xs or x - xs[-1] > _BAND_STEP_PT:
            xs.append(x)
    if len(xs) < min_points:
        return None
    at = [bisect.bisect_left(xs, q[0] - _BAND_STEP_PT) for q in pts]
    k0 = at.index(0)
    walk = at[k0:] + at[:k0]
    turn = 0
    while turn + 1 < len(walk) and walk[turn + 1] >= walk[turn]:
        turn += 1
    if walk[turn] != len(xs) - 1 or any(walk[k + 1] > walk[k] for k in range(turn, len(walk) - 1)):
        return None
    ys = [[] for _ in xs]
    for q, a in zip(pts, at):
        ys[a].append(q[1])
    # an edge that passes x positions without a corner there (the straight
    # baseline of the lowest band, drawn from its last corner back to its
    # first: Excel's stacked areas, ssrn-1029383-026) gives its height at
    # each of them
    for k in range(len(pts)):
        (x0, y0), (x1, y1) = pts[k], pts[(k + 1) % len(pts)]
        a0, a1 = sorted((at[k], at[(k + 1) % len(pts)]))
        for j in range(a0 + 1, a1):
            if x1 != x0:
                ys[j].append(y0 + (y1 - y0) * (xs[j] - x0) / (x1 - x0))
    # (a corner given twice adds no height: matplotlib's stackplot repeats
    # the right-hand corner where the band turns back - the user's
    # matplotlib-pdf-styles page 54, whose bands had three heights there)
    if inside and any(len(v) > 2 for v in ys):
        for k, v in enumerate(ys):
            if len(v) > 2:
                v.sort()
                ys[k] = [y for j, y in enumerate(v) if j == 0 or y != v[j - 1]]
        # (only bands of some thickness: flat slivers along the foot of a
        # plot, the shaded bands of 2602.03839v2-029's lines, are no stack)
        if max(max(v) - min(v) for v in ys) < _BAND_THIN_PT:
            return None
    if any(not 1 <= len(v) <= 2 for v in ys):
        return None
    x0, y0, x1, y1 = rect
    if inside:
        if xs[-1] - xs[0] < _BAND_SPAN_FRAC * (x1 - x0) or not all(
                inside_rect(rect, q[0], q[1], tol) for q in pts):
            return None
    elif sum(1 for q in pts if inside_rect(rect, q[0], q[1], tol)) < _CI_INSIDE * len(pts):
        return None
    return xs, [max(v) for v in ys], [min(v) for v in ys]


_BAND_SAME_PT = 0.05  # bands share an edge within 0.05 pt


def find_stacked_areas(graph: GraphOut, paths: list[Path]) -> list[Symbol]:
    """The bands of a stacked area chart (economies-open-intelligence-005:
    shares of downloads by developer and by country, one translucent band
    per series): two or more bands of the shape _band_chains reads, inside
    the plot, each sharing a boundary with another (one's bottom the
    other's top, within 0.05 pt at the same x positions) - a lone
    fill_between (a confidence band) is no stack.  Each vertex of a band's
    top is a point ("area") at the band's top, with the band's bottom in
    "base_y": the series' own share is the difference."""
    rect = graph["rect"]
    tol = max(1.0, _LINE_TOL_FRAC * max(rect[2] - rect[0], rect[3] - rect[1]))
    bands = []
    for p in paths:
        ch = _band_chains(p, rect, tol)
        if ch:
            bands.append((p, ch))

    def same(u: list[float], v: list[float]) -> bool:
        return len(u) == len(v) and all(abs(s - t) <= _BAND_SAME_PT for s, t in zip(u, v))
    stacked = [(p, (xs, top, bot)) for p, (xs, top, bot) in bands if any(
        q is not p and same(xs, xs2) and (same(top, bot2) or same(bot, top2))
        for q, (xs2, top2, bot2) in bands)]
    out: list[Symbol] = []
    for p, (xs, top, bot) in stacked:
        for x, t, b in zip(xs, top, bot):
            out.append({"shape": "area", "cx": x, "cy": t, "size": 0.0, "filled": True,
                        "rgb": p.fill_rgb, "idx": p.idx, "base_y": b})
    return out


_CI_MIN_POINTS = 5      # a confidence band has 5 x positions or more
_CI_INSIDE = 0.5        # half its vertices inside the plot (it may be clipped)
_CI_SPAN_FRAC = 0.2     # spanning a fifth of the plot or more
_CI_FLAT_PT = 0.05      # (an edge level within 0.05 pt is a baseline)
_CI_TOUCH_PT = 0.01     # edges apart by 0.01 pt or more at most x positions


def find_confidence_bands(graph: GraphOut, paths: list[Path]) -> list[tuple[Path, list[Symbol]]]:
    """Confidence bands round lines (mpl-bands, mpl-band-scatter:
    matplotlib's fill_between, seaborn's regplot, ggplot2's geom_ribbon and
    geom_smooth): a filled polygon of the shape _band_chains reads (one
    edge left to right, the other back at the same x positions), 5 x
    positions or more spanning a fifth of the plot, half its vertices or
    more inside the plot, that shares no edge with another such band (a
    stack: find_stacked_areas).  Not an area filled down to a baseline
    (one edge level) nor one whose edges meet at most x positions.  Each
    x position gives two points, "band-upper" and "band-lower", at the
    band's edges.  Returns [(band path, its points)]."""
    if graph.get("rot"):
        return []
    rect = graph["rect"]
    tol = max(1.0, _LINE_TOL_FRAC * max(rect[2] - rect[0], rect[3] - rect[1]))
    bands = []
    for p in paths:
        ch = _band_chains(p, rect, tol, _CI_MIN_POINTS, inside=False, repeats=True)
        if ch and ch[0][-1] - ch[0][0] >= _CI_SPAN_FRAC * (rect[2] - rect[0]):
            bands.append((p, ch))

    def same(u: list[float], v: list[float]) -> bool:
        return len(u) == len(v) and all(abs(s - t) <= _BAND_SAME_PT for s, t in zip(u, v))
    out: list[tuple[Path, list[Symbol]]] = []
    for p, (xs, top, bot) in bands:
        if any(q is not p and same(xs, xs2) and (same(top, bot2) or same(bot, top2))
               for q, (xs2, top2, bot2) in bands):
            continue                      # a stacked area chart's band
        if max(top) - min(top) <= _CI_FLAT_PT or max(bot) - min(bot) <= _CI_FLAT_PT:
            continue                      # filled down to a baseline: an area
        if 2 * sum(1 for t, b in zip(top, bot) if t - b >= _CI_TOUCH_PT) < len(xs):
            continue
        pts: list[Symbol] = []
        for x, t, b in zip(xs, top, bot):
            for shape, y in (("band-upper", t), ("band-lower", b)):
                pts.append({"shape": shape, "cx": x, "cy": y, "size": 0.0, "filled": True,
                            "rgb": p.fill_rgb, "idx": p.idx})
        out.append((p, pts))
    return out
