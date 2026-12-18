"""Stacked area charts: the boundaries of the bands, sampled at the x
ticks; confidence bands: a lone band's two edges.
"""

from __future__ import annotations

import bisect
import math

from ..geometry import height, inside_rect, vertices, width
from ..model import Box, GraphOut, Path, Point, Subpath, Symbol
from .common import LINE_TOL_FRAC

_BAND_MIN_SEGS = 20    # a band's outline has 20 segments or more
_BAND_STEP_PT = 0.01   # band vertices apart by 0.01 pt
_BAND_CURVES_FRAC = 0.05  # a band outline may hold curves, 5% of its edges at most (460-314)
_RESAMPLE_MAX = 2000      # such a band read across at 2000 corners at most (each against every edge; 460-314: 179)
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


# a band's x positions and its top and bottom edge at each (band_chains)
BandChain = tuple[list[float], list[float], list[float]]


def _smoothed(p: Path) -> bool:
    """Is a band's outline drawn with curves that are not straight (its
    first subpath)?"""
    sp = p.subpaths[0]
    return sp.segs.has_curves() and not _curves_straight(sp)


def _resampled_edges(pts: list[Point]) -> BandChain | None:
    """A closed outline of two edges read across at every x position of its corners
    (rounded to 0.01 pt): the band there runs from the lowest to the
    highest point where the outline crosses that x (straight between
    corners; both ends of an upright edge).  (xs, top, bottom), or None
    for fewer than two positions, more than 2000 corners, or an edge
    (from the leftmost corner to the rightmost, or back) that turns back."""
    xs = sorted({round(q[0], 2) for q in pts})
    if len(xs) < 2 or len(pts) > _RESAMPLE_MAX:
        return None
    # (two edges, each running left to right: cut at the leftmost and the
    # rightmost corner)
    k_lo = min(range(len(pts)), key=lambda k: pts[k][0])
    walk = pts[k_lo:] + pts[:k_lo]
    k_hi = max(range(len(walk)), key=lambda k: walk[k][0])
    for e in (walk[:k_hi + 1], walk[k_hi:] + walk[:1]):
        d = [b[0] - a[0] for a, b in zip(e, e[1:])]
        if any(v > _BAND_STEP_PT for v in d) and any(v < -_BAND_STEP_PT for v in d):
            return None
    edges = list(zip(pts, pts[1:] + pts[:1]))
    top, bot = [], []
    for x in xs:
        ys = []
        for a, b in edges:
            lo, hi = min(a[0], b[0]), max(a[0], b[0])
            if not lo - _BAND_STEP_PT <= x <= hi + _BAND_STEP_PT:
                continue
            if hi - lo <= _BAND_STEP_PT:
                ys += [a[1], b[1]]
            else:
                ys.append(a[1] + (b[1] - a[1]) * (x - a[0]) / (b[0] - a[0]))
        top.append(max(ys))
        bot.append(min(ys))
    return [float(x) for x in xs], top, bot


def _paired_edges(pts: list[Point]) -> BandChain | None:
    """A band whose edges run through the same x positions, some of them
    more than once (a step up or down at one x), read vertex by vertex:
    the outline from its first leftmost vertex rightwards is one edge, the
    rest, walked back, the other; the two are paired in order, a vertex
    at either end shared when the band is of no thickness there.  Excel
    draws two values of one month so (electronics-11-03827-016's Project
    P2: DEV 681.4 then 679.4 at one x, over a bottom edge 675.1 twice).
    (xs, top, bottom), xs repeated at such steps, or None."""
    n = len(pts)
    left = min(q[0] for q in pts)
    splits = []
    # (from each leftmost vertex: the outline may start at either left
    # corner; each split: the first edge and the other, both left to right)
    for k0 in (k for k, q in enumerate(pts) if q[0] - left <= _BAND_STEP_PT):
        walk = pts[k0:] + pts[:k0]
        if n % 2 == 0:
            splits.append((walk[:n // 2], walk[n // 2:][::-1]))
        else:
            h = n // 2
            splits.append((walk[:h + 1], [walk[0]] + walk[h + 1:][::-1]))   # no thickness at the left end
            splits.append((walk[:h + 1], walk[h:][::-1]))                   # or at the right end
    for fwd, back in splits:
        if len(fwd) != len(back):
            continue
        if any(q[0] < o[0] - _BAND_STEP_PT for o, q in zip(fwd, fwd[1:])):
            continue                             # (the first edge must run rightwards)
        if any(abs(o[0] - q[0]) > _BAND_STEP_PT for o, q in zip(fwd, back)):
            continue
        return ([o[0] for o in fwd], [max(o[1], q[1]) for o, q in zip(fwd, back)],
                [min(o[1], q[1]) for o, q in zip(fwd, back)])
    return None


def band_chains(p: Path, rect: Box, tol: float, min_points: int = _BAND_MIN_POINTS,
                 inside: bool = True, repeats: bool = False, smoothed: bool = False) -> BandChain | None:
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
    # (a fill closes its outline: an edge back to the start counts, drawn
    # or not - c1f7db509401's band of three points, five edges drawn)
    pts0 = vertices(sp)
    n_segs = len(sp.segs) + (0 if len(pts0) < 2 or math.dist(pts0[0], pts0[-1]) < _BAND_STEP_PT else 1)
    # (a few curves among the straight edges, their end points the band's
    # corners: InDesign's smoothing - 460-314's credible band, 3 of 178)
    if n_segs < least or (sp.segs.has_curves() and not _curves_straight(sp) and
                          (not smoothed or sum(1 for q in sp.segs if q[0] == "c") > _BAND_CURVES_FRAC * len(sp.segs))):
        return None
    pts = vertices(sp)
    if len(pts) > 2 and math.dist(pts[0], pts[-1]) < _BAND_STEP_PT:
        pts = pts[:-1]
    if repeats:
        # (a vertex repeated: matplotlib's fill_between doubles the last
        # one - mpl-bands; confidence bands only, stacked areas are read
        # as they were)
        pts = [q for k, q in enumerate(pts) if k == 0 or math.dist(q, pts[k - 1]) >= _BAND_STEP_PT]
        # (and the start given again at the end, twice: matplotlib's pgf
        # backend - pdf-stress bundle of 2026-12-15, seed 4, b9bd858f38df)
        while len(pts) > 2 and math.dist(pts[0], pts[-1]) < _BAND_STEP_PT:
            pts = pts[:-1]
    # x positions (within 0.01 pt), and the outline's walk over them: up
    # to the right end, then back down to the left
    xs = []
    for x in sorted(q[0] for q in pts):
        if not xs or x - xs[-1] > _BAND_STEP_PT:
            xs.append(x)
    if len(xs) < min_points:
        return None
    at = [bisect.bisect_left(xs, q[0] - _BAND_STEP_PT) for q in pts]
    if sp.segs.has_curves() and not _curves_straight(sp):
        # (smoothed: the edges' corners at different x positions - each
        # edge read at every x of either, 460-314)
        res = _resampled_edges(pts)
        if res is None or len(res[0]) < min_points:
            return None
        if not inside and sum(1 for q in pts if inside_rect(rect, q[0], q[1], tol)) < _CI_INSIDE * len(pts):
            return None
        return res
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
        paired = _paired_edges(pts) if inside else None
        if paired is None:
            return None
        xs, top, bot = paired
        ys = [[t, b] for t, b in zip(top, bot)]
    x0, y0, x1, y1 = rect
    # (a band clipped to a box within the plot may run past the plot,
    # unseen there: 2604.20779v1-027's rolling averages start 54 pt left
    # of their plot, clipped at its left side)
    c = p.clip
    clip: Box | None = c if c is not None and inside_rect(rect, c[0], c[1], tol) and \
        inside_rect(rect, c[2], c[3], tol) else None
    if inside:
        if xs[-1] - xs[0] < _BAND_SPAN_FRAC * (x1 - x0) or not all(
                inside_rect(rect, q[0], q[1], tol) or (clip is not None and not inside_rect(clip, q[0], q[1], tol))
                for q in pts):
            return None
    elif sum(1 for q in pts if inside_rect(rect, q[0], q[1], tol)) < _CI_INSIDE * len(pts):
        return None
    return xs, [max(v) for v in ys], [min(v) for v in ys]


_BAND_SAME_PT = 0.05  # bands share an edge within 0.05 pt
_STACK_MIN_POINTS = 4  # stacked bands: 4 x positions or more (stacked-area-mpl-a36e909a5038, pdf-stress: 7)



def _same_run(u: list[float], v: list[float]) -> bool:
    """Two runs of coordinates alike, point for point (within 0.05 pt)."""
    return len(u) == len(v) and all(abs(s - t) <= _BAND_SAME_PT for s, t in zip(u, v))


def _on_another_band(p: Path, ch: BandChain, bands: list[tuple[Path, BandChain]]) -> bool:
    """Does band ch (its xs, top and bottom) share its xs with another band
    and its top or bottom with that band's bottom or top?  Bands stacked
    on one another (a stacked area chart)."""
    xs, top, bot = ch
    return any(q is not p and _same_run(xs, xs2) and (_same_run(top, bot2) or _same_run(bot, top2))
               for q, (xs2, top2, bot2) in bands)

_PAD_FRAC = 0.02        # ggplot2's stat_align padding: a vertex within 2% of its other step from a neighbour (seed 16's 77ed31ccaa6d)
_PAD_LINE_PT = 0.05     # on the straight piece between its neighbours within 0.05 pt; steps under it none


def _without_padding(xs: list[float], top: list[float], bot: list[float]) -> tuple[list[float], list[float], list[float]]:
    """A band's vertices without ggplot2's alignment padding (stat_align,
    3.4 on: a vertex just before and after each x, on the straight pieces
    between them, and at the ends one of no thickness - pdf-stress bundle
    of 2026-12-17, seed 16, 77ed31ccaa6d: 7 x positions read as 21): a
    vertex nearer a neighbour than 2% of its step to its other neighbour,
    on the line through its neighbours (top and bottom); an end that near
    its neighbour (against that one's next step) and of no thickness.
    Steps are compared where they meet, so data of uneven steps keeps its
    points (electronics-11-03827-016's months beside wider gaps)."""
    n = len(xs)
    if n < 4:
        return xs, top, bot

    def step(i: int, j: int) -> float:
        return abs(xs[j] - xs[i])
    # (inside first: a vertex with steps of both sizes, neither of them
    # under 0.05 pt - a vertex repeated at one x is a step of Excel's, kept;
    # ggplot2's padding is a quarter of a point or more)
    keep = [0]
    for i in range(1, n - 1):
        a, b = step(i - 1, i), step(i, i + 1)
        if min(a, b) <= _PAD_LINE_PT or min(a, b) > _PAD_FRAC * max(a, b):
            keep.append(i)
            continue
        f = (xs[i] - xs[i - 1]) / (xs[i + 1] - xs[i - 1])
        if not all(abs(v[i - 1] + f * (v[i + 1] - v[i - 1]) - v[i]) <= _PAD_LINE_PT for v in (top, bot)):
            keep.append(i)
    keep.append(n - 1)
    # (then the ends, against their neighbour's next step)
    if len(keep) >= 4:
        for e, j, k in ((keep[0], keep[1], keep[2]), (keep[-1], keep[-2], keep[-3])):
            if _PAD_LINE_PT < step(e, j) <= _PAD_FRAC * step(j, k) and abs(top[e] - bot[e]) <= _PAD_LINE_PT:
                keep.remove(e)
    if len(keep) == n or len(keep) < 2:
        return xs, top, bot
    return [xs[i] for i in keep], [top[i] for i in keep], [bot[i] for i in keep]


def find_stacked_areas(graph: GraphOut, paths: list[Path]) -> list[Symbol]:
    """The bands of a stacked area chart (economies-open-intelligence-005:
    shares of downloads by developer and by country, one translucent band
    per series): two or more bands of the shape band_chains reads, inside
    the plot, each sharing a boundary with another (one's bottom the
    other's top, within 0.05 pt at the same x positions) - a lone
    fill_between (a confidence band) is no stack.  Each vertex of a band's
    top is a point ("area") at the band's top, with the band's bottom in
    "base_y": the series' own share is the difference."""
    rect = graph["rect"]
    tol = max(1.0, LINE_TOL_FRAC * max(width(rect), height(rect)))
    bands: list[tuple[Path, BandChain]] = []
    for p in paths:
        # (fewer x positions when bands stack: the sharing of their edges
        # is evidence enough - pdf-stress's stacked areas of 7 years,
        # matplotlib's stackplot and Octave's area(), stacked-area-mpl-
        # a36e909a5038 and stacked-area-octave-e8716aac8668)
        ch = band_chains(p, rect, tol, min_points=_STACK_MIN_POINTS)
        if ch:
            bands.append((p, ch))

    stacked = [(p, ch) for p, ch in bands if _on_another_band(p, ch, bands)]
    out: list[Symbol] = []
    for p, ch in stacked:
        for x, t, b in zip(*_without_padding(*ch)):
            out.append({"shape": "area", "cx": x, "cy": t, "size": 0.0, "filled": True,
                        "rgb": p.fill_rgb, "idx": p.idx, "base_y": b})
    return out


_BASE_FLAT_PT = 0.05    # areas on a baseline: each bottom level within 0.05 pt
_BASE_SAME_PT = 0.5     # all on one level within 0.5 pt
_BASE_MIN = 2           # two areas or more
_BASE_TRACED_PT = 0.05  # a top traced by a line of its own: its vertices within 0.05 pt
_BASE_TRACED = 0.8      # at 80% of them or more


def _traced_tops(bands: list[tuple[Path, BandChain]], paths: list[Path]) -> set[int]:
    """The ids of the bands whose top a separate stroked line traces (at
    80% of its vertices, within 0.05 pt): a line drawn over its own fill,
    reported as the line (1209.1411v2-012's four distributions)."""
    cell = _BASE_TRACED_PT
    seen: set[tuple[int, int]] = set()
    for p in paths:
        if not p.stroke or p.fill:
            continue
        for sp in p.subpaths:
            if len(sp.segs) < _BAND_MIN_POINTS:
                continue
            for q in vertices(sp):
                seen.add((round(q[0] / cell), round(q[1] / cell)))
    out = set()
    for p, (xs, top, _bot) in bands:
        hit = sum(1 for x, y in zip(xs, top) if any((round(x / cell) + dx, round(y / cell) + dy) in seen
                                                    for dx in (-1, 0, 1) for dy in (-1, 0, 1)))
        if hit >= _BASE_TRACED * len(xs):
            out.add(id(p))
    return out


def find_baseline_areas(graph: GraphOut, paths: list[Path]) -> list[Symbol]:
    """Filled areas standing on one baseline and drawn over one another
    (Bach-PhD-132's "Overlap-Aware Greedy" and "Standard Greedy" coverage,
    pgfplots fills down to the axis, the second over the first): two or
    more bands of the shape band_chains reads, inside the plot and
    spanning half of it, of different fill colours, each bottom level
    (within 0.05 pt) and all on one level (within 0.5 pt), none stacked
    on another (find_stacked_areas reads those), and none traced by a
    line of its own (_traced_tops: the line is reported).  Each vertex of a band's
    top is a point ("area") with the baseline in "base_y"."""
    rect = graph["rect"]
    tol = max(1.0, LINE_TOL_FRAC * max(width(rect), height(rect)))
    bands: list[tuple[Path, BandChain]] = []
    for p in paths:
        ch = band_chains(p, rect, tol)
        if ch and max(ch[2]) - min(ch[2]) <= _BASE_FLAT_PT:
            bands.append((p, ch))
    if bands:
        traced = _traced_tops(bands, paths)
        bands = [(p, ch) for p, ch in bands if id(p) not in traced]
    if len(bands) < _BASE_MIN or len({p.fill_rgb for p, _ in bands}) < len(bands):
        return []
    if max(ch[2][0] for _, ch in bands) - min(ch[2][0] for _, ch in bands) > _BASE_SAME_PT or \
            any(_on_another_band(p, ch, bands) for p, ch in bands):
        return []
    out: list[Symbol] = []
    for p, ch in bands:
        for x, t, b in zip(*_without_padding(*ch)):
            out.append({"shape": "area", "cx": x, "cy": t, "size": 0.0, "filled": True,
                        "rgb": p.fill_rgb, "idx": p.idx, "base_y": b})
    return out


_CI_MIN_POINTS = 5      # a confidence band has 5 x positions or more
_CI_FEW_POINTS = 3      # or 3 with a line of its colour through each
_CI_LINE_RGB = 0.01     # (its colour within 0.01 a channel)
_CI_INSIDE = 0.5        # half its vertices inside the plot (it may be clipped)
_CI_SPAN_FRAC = 0.2     # spanning a fifth of the plot or more
_CI_FLAT_PT = 0.05      # (an edge level within 0.05 pt is a baseline)
_CI_TOUCH_PT = 0.01     # edges apart by 0.01 pt or more at most x positions
_CI_ON_PLACES = 0.8     # d409beafe707 (pdf-stress): over category places, 80% of its x positions on them


def _line_through(p: Path, ch: BandChain, paths: list[Path], tol: float) -> bool:
    """Does a stroked line of band p's fill colour have a vertex at each of
    the band's x positions (within tol), between its edges?"""
    xs, top, bot = ch
    rgb = p.fill_rgb
    for q in paths:
        if not q.stroke or q.fill or q.stroke_rgb is None or rgb is None or \
                max(abs(u - v) for u, v in zip(q.stroke_rgb, rgb)) > _CI_LINE_RGB:
            continue
        for sp in q.subpaths:
            vs = vertices(sp)
            if all(any(abs(v[0] - x) <= tol and b - tol <= v[1] <= t + tol for v in vs)
                   for x, t, b in zip(xs, top, bot)):
                return True
    return False


def find_confidence_bands(graph: GraphOut, paths: list[Path]) -> list[tuple[Path, list[Symbol]]]:
    """Confidence bands round lines (mpl-bands, mpl-band-scatter:
    matplotlib's fill_between, seaborn's regplot, ggplot2's geom_ribbon and
    geom_smooth): a filled polygon of the shape band_chains reads (one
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
    tol = max(1.0, LINE_TOL_FRAC * max(width(rect), height(rect)))
    bands: list[tuple[Path, BandChain]] = []
    for p in paths:
        ch = band_chains(p, rect, tol, _CI_MIN_POINTS, inside=False, repeats=True, smoothed=True)
        if ch is None and p.fill and len(p.subpaths) == 1 and len(p.subpaths[0].segs) < 2 * _CI_MIN_POINTS:
            # (fewer x positions, three or four, when a line of the band's
            # colour runs through it at each of them: matplotlib's
            # fill_between of three points through Inkscape, a hexagon -
            # pdf-stress bundle of 2026-12-15, seed 3, c1f7db509401)
            ch = band_chains(p, rect, tol, _CI_FEW_POINTS, inside=False, repeats=True)
            if ch is not None and not _line_through(p, ch, paths, tol):
                ch = None
        if ch and ch[0][-1] - ch[0][0] >= _CI_SPAN_FRAC * (width(rect)):
            bands.append((p, ch))

    # (a smoothed band - curves among its edges, read across: band_chains -
    # only when it is the graph's one band; the bands of a stack shared
    # their edges before smoothing, unseen at different x positions:
    # 1-s2.0-S0166497225000653-main-010's 41 ggplot bands, 460-314's one)
    if len(bands) > 1:
        bands = [(p, ch) for p, ch in bands if not _smoothed(p)]
    out: list[tuple[Path, list[Symbol]]] = []
    for p, (xs, top, bot) in bands:
        if _on_another_band(p, (xs, top, bot), bands):
            continue                      # a stacked area chart's band
        if max(top) - min(top) <= _CI_FLAT_PT or max(bot) - min(bot) <= _CI_FLAT_PT:
            continue                      # filled down to a baseline: an area
        if 2 * sum(1 for t, b in zip(top, bot) if t - b >= _CI_TOUCH_PT) < len(xs):
            continue
        # (over category x places a band's corners stand on them: a
        # matplotlib violin's outline round its box plot, 200 corners round
        # one category, is none - pdf-stress case d409beafe707)
        mx = graph["x"]["map"]
        if mx["kind"] == "nominal":
            places = [t for t, _ in mx["ticks"]]
            if sum(1 for x in xs if any(abs(x - t) <= tol for t in places)) < _CI_ON_PLACES * len(xs):
                continue
        pts: list[Symbol] = []
        for x, t, b in zip(xs, top, bot):
            for shape, y in (("band-upper", t), ("band-lower", b)):
                pts.append({"shape": shape, "cx": x, "cy": y, "size": 0.0, "filled": True,
                            "rgb": p.fill_rgb, "idx": p.idx})
        out.append((p, pts))
    return out
