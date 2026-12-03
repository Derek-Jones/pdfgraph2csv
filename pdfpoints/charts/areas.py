"""Stacked area charts: the boundaries of the bands, sampled at the x
ticks.
"""

from __future__ import annotations

import bisect
import math

from ..geometry import inside_rect, vertices
from .common import _LINE_TOL_FRAC
from ..model import Box, Graph, Path, Symbol


_BAND_MIN_SEGS = 20    # a band's outline has 20 segments or more
_BAND_STEP_PT = 0.01   # band vertices apart by 0.01 pt
_BAND_MIN_POINTS = 10  # a band has 10 x positions or more
_BAND_SPAN_FRAC = 0.5  # spanning half the plot or more


def _band_chains(p: Path, rect: Box, tol: float) -> tuple | None:
    """A filled path that is one band of a stacked area chart: a closed
    polygon of straight segments running left to right along one edge and
    back along the other at the same x positions (plotly / matplotlib
    stackplot and fill_between); where the band is of no thickness (a
    series not yet started, economies-open-intelligence-005) the two edges
    share a vertex.  Returns (xs, top ys, bottom ys) left to right, or
    None."""
    if not p["fill"] or len(p["subpaths"]) != 1:
        return None
    sp = p["subpaths"][0]
    if len(sp["segs"]) < _BAND_MIN_SEGS or sp["segs"].has_curves():
        return None
    pts = vertices(sp)
    if len(pts) > 2 and math.dist(pts[0], pts[-1]) < _BAND_STEP_PT:
        pts = pts[:-1]
    # x positions (within 0.01 pt), and the outline's walk over them: up
    # to the right end, then back down to the left
    xs = []
    for x in sorted(q[0] for q in pts):
        if not xs or x - xs[-1] > _BAND_STEP_PT:
            xs.append(x)
    if len(xs) < _BAND_MIN_POINTS:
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
    if any(not 1 <= len(v) <= 2 for v in ys):
        return None
    x0, y0, x1, y1 = rect
    if xs[-1] - xs[0] < _BAND_SPAN_FRAC * (x1 - x0) or not all(
            inside_rect(rect, q[0], q[1], tol) for q in pts):
        return None
    return xs, [max(v) for v in ys], [min(v) for v in ys]


_BAND_SAME_PT = 0.05  # bands share an edge within 0.05 pt


def find_stacked_areas(graph: Graph, paths: list[Path]) -> list[Symbol]:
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
                        "rgb": p["fill_rgb"], "idx": p["idx"], "base_y": b})
    return out
