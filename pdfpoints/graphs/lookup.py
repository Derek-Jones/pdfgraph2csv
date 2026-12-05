"""Graphs once built: reading order, turned graphs (frames of text and
symbols), plot backgrounds, which graph a symbol belongs to, clipping to
graphs.
"""

from __future__ import annotations

import math

from ..geometry import (
    bbox_of,
    frame_rect,
    median,
    overlap_area,
    rect_area,
    rect_distance,
    rects_gap,
    to_frame,
    vertices)
from ..text.titles import find_title
from ..model import Box, Graph, Path, Symbol, Text
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from ..page import Page


_ORDER_OVERLAP = 0.5  # graphs of one row overlap by half their height


def order_graphs(graphs: list[Graph]) -> list[Graph]:
    """Reading order: rows from top to bottom (graphs whose vertical extents
    mostly overlap share a row), left to right within a row."""
    rest = sorted(graphs, key=lambda g: -g["rect"][3])
    out = []
    while rest:
        top = rest[0]
        h0 = top["rect"][3] - top["rect"][1]
        row = []
        for g in rest:
            h = g["rect"][3] - g["rect"][1]
            ov = min(top["rect"][3], g["rect"][3]) - max(top["rect"][1], g["rect"][1])
            if ov > _ORDER_OVERLAP * min(h0, h):
                row.append(g)
        rest = [g for g in rest if not any(g is r for r in row)]
        out += sorted(row, key=lambda g: g["rect"][0])
    return out


_UPRIGHT_DEG = 10  # text within 10 degrees of level is not rotated


def frame_texts(texts: list[Text], rot: int) -> list[Text]:
    """Copies of the text items expressed in a turned graph's frame."""
    if not rot:
        return texts
    out: list[Text] = []
    for t in texts:
        u = t.copy()
        u["bbox"] = frame_rect(t["bbox"], rot)
        u["center"] = ((u["bbox"][0] + u["bbox"][2]) / 2, (u["bbox"][1] + u["bbox"][3]) / 2)
        u["p0"], u["p1"] = to_frame(t["p0"], rot), to_frame(t["p1"], rot)
        u["up"] = to_frame(t["up"], rot)
        ang = (t.get("angle", 0.0) - rot + 180) % 360 - 180
        u["angle"] = ang
        u["rotated"] = not (abs(ang) < _UPRIGHT_DEG or abs(abs(ang) - 180) < _UPRIGHT_DEG)
        out.append(u)
    return out


def frame_symbols(symbols: list[Symbol], rot: int) -> list[Symbol]:
    """Symbols seen from a frame turned by `rot` (for legends of turned
    graphs)."""
    if not rot:
        return symbols
    out: list[Symbol] = []
    for s in symbols:
        u = s.copy()
        u["cx"], u["cy"] = to_frame((s["cx"], s["cy"]), rot)
        out.append(u)
    return out


_ROTATION_MARGIN = 1.05  # turned labels must outnumber upright ones by 5%


def graph_rotation(g: Graph, texts: list[Text], symbols: list[Symbol], *, page: Page) -> tuple[int, str]:
    """0, or the angle by which the whole graph is turned.  A graph is turned
    when the tick labels of both axes read in the same non-horizontal
    direction (or the page-y axis's at r and the page-x axis's, not
    horizontal, at r + 90: labels along a turned y axis) and the title found in the turned frame is at least as large
    as any title found in the page frame (a turned graph's former y-axis
    title reads horizontally, so a horizontal heading alone proves nothing)."""
    ax, ay = g["x"].get("label_angle"), g["y"].get("label_angle")
    if ax is not None and ay is not None and ax == ay and ax != 0:
        rot = ax
    elif ax is not None and ay is not None and ax != 0 and ay != 0 and (ax - ay) % 360 == 90:
        # R's default labels (las = 0) turned with the graph: the x labels
        # read across the turned frame, the y labels along their axis, a
        # quarter turn further (ArianeWuerbach-Phd-219's trace plots, turned
        # 90 degrees on the page: iteration labels at 90, the values at 180)
        rot = ay
    else:
        return 0, find_title(g["rect"], texts, symbols, page=page)
    t_rot = find_title(frame_rect(g["rect"], rot), frame_texts(texts, rot),
                       frame_symbols(symbols, rot), with_size=True, page=page)
    t_0 = find_title(g["rect"], texts, symbols, with_size=True, page=page)
    if t_0[0] and (not t_rot[0] or t_0[1] > t_rot[1] * _ROTATION_MARGIN):
        return 0, t_0[0]
    return rot, t_rot[0]


_BG_MAX_SEGS = 5      # a background box has at most 5 segments
_BG_CORNER_PT = 0.1   # its corners within 0.1 pt of its box
_BG_OUTSIDE_PT = 0.5  # it holds the plot within 0.5 pt
_BG_MAX_AREA = 4      # and is at most 4 times its area
_PAPER_WIDTH = 1.6    # paper at most 1.6 times the plot's width
_BG_TOL_PT = 1.5      # a plot background matches its box within 1.5 pt
_BG_TOL_FRAC = 0.01   # or 1% of its size


def set_graph_backgrounds(graphs: list[Graph], paths: list[Path], *, page: Page) -> None:
    """Drawing step at which each graph's own opaque background box was
    painted (an inset is painted over its parent graph), or -1."""
    boxes = []                       # (box, drawing step) of filled single shapes
    rects = []                       # boxes of single rectangles, filled or stroked
    papers = []                      # boxes of opaque filled single rectangles
    for p in paths:
        if len(p["subpaths"]) != 1:
            continue
        sp = p["subpaths"][0]
        if len(sp["segs"]) < 3:
            continue
        pts = vertices(sp)
        b = bbox_of(pts)
        if p["fill"]:
            boxes.append((b, p["idx"]))
        if not sp["segs"].has_curves() and len(sp["segs"]) <= _BG_MAX_SEGS and all(
                min(abs(x - b[0]), abs(x - b[2])) < _BG_CORNER_PT and min(abs(y - b[1]), abs(y - b[3])) < _BG_CORNER_PT
                for x, y in pts):
            rects.append(b)
            if p["fill"] and p.get("opaque", True):
                papers.append(b)
    # the paper a chart is drawn on (plotly: an opaque rectangle round the
    # plot, its labels and its legend): the smallest such rectangle holding
    # the plot box (within 0.5 pt), no other graph's plot, and no more
    # than four times the plot's area.  Legend keys outside every plot go
    # to the graph whose paper they are on (economies-open-intelligence-
    # 005: the developer legend under the upper chart is nearer the lower
    # plot, on the upper chart's paper)
    for g in graphs:
        x0, y0, x1, y1 = g["rect"]
        best = None
        for b in papers:
            if min(x0 - b[0], y0 - b[1], b[2] - x1, b[3] - y1) >= -_BG_OUTSIDE_PT and \
                    rect_area(b) <= _BG_MAX_AREA * rect_area(g["rect"]) and not any(
                        o is not g and b[0] <= (o["rect"][0] + o["rect"][2]) / 2 <= b[2] and
                        b[1] <= (o["rect"][1] + o["rect"][3]) / 2 <= b[3] for o in graphs) and (
                    best is None or rect_area(b) < rect_area(best)):
                best = b
        g["paper"] = best
    # the box round a whole chart (Excel's chart area): the smallest
    # rectangle holding the plot box with room for its labels, not much
    # bigger; text outside it is not the chart's title
    for g in graphs:
        x0, y0, x1, y1 = g["rect"]
        w, h = x1 - x0, y1 - y0
        best = None
        for b in rects:
            m = min(x0 - b[0], y0 - b[1], b[2] - x1, b[3] - y1)
            if m >= 2.0 and b[2] - b[0] <= _PAPER_WIDTH * w and b[3] - b[1] <= 2.0 * h and (
                    best is None or rect_area(b) < rect_area(best)):
                best = b
        if best:
            page.chart_frames[tuple(g["rect"])] = best
    for g in graphs:
        g["bg"] = -1
        x0, y0, x1, y1 = g["rect"]
        tol = max(_BG_TOL_PT, _BG_TOL_FRAC * max(x1 - x0, y1 - y0))
        for b, idx in boxes:
            if abs(b[0] - x0) <= tol and abs(b[1] - y0) <= tol and \
                    abs(b[2] - x1) <= tol and abs(b[3] - y1) <= tol and idx > g["bg"]:
                g["bg"] = idx


class _GraphAnswers:
    """Answers worked out for one list of graphs: which graph each clipping
    box belongs to (`clip`), and the grid of graph boxes (`at`: its cell
    size and cell -> indexes of the graphs there)."""

    __slots__ = ("graphs", "n", "clip", "at")

    def __init__(self, graphs: list[Graph] | None) -> None:
        self.graphs = graphs
        self.n = len(graphs) if graphs is not None else 0
        self.clip: dict[tuple, Graph | None] = {}
        self.at: tuple[float, dict[tuple[int, int], list[int]]] | None = None


_CACHE = [_GraphAnswers(None)]        # (the answers for the last list asked about)


def _cache_for(graphs: list[Graph]) -> _GraphAnswers:
    """The answers for the page's list of graphs: kept while the same list
    is asked about, dropped when another list (or the same one grown)
    comes."""
    got = _CACHE[0]
    if got.graphs is not graphs or got.n != len(graphs):
        got = _CACHE[0] = _GraphAnswers(graphs)
    return got


def forget_graphs() -> None:
    """Drop the cached answers about the last list of graphs."""
    _CACHE[0] = _GraphAnswers(None)


def clip_graph(graphs: list[Graph], s: Symbol) -> Graph | None:
    """The graph whose plot box the symbol was clipped to when drawn (the
    clipping box is about the graph's box), or None.  Worked out once per
    clipping box (thousands of markers share one) and list of graphs."""
    c = s.get("clip")
    if not c:
        return None
    memo = _cache_for(graphs).clip
    key = tuple(c)
    if key not in memo:
        memo[key] = _clip_graph(graphs, c)
    return memo[key]


_CLIP_COVER = 0.9  # a clip holding a graph covers 90% of it
_CLIP_MAX = 1.5    # and is at most 1.5 times its area


def _clip_graph(graphs: list[Graph], c: Box) -> Graph | None:
    """The graph whose box lies (at least 90%) inside clipping box c, c
    being at most 1.5 times its area (the smallest such c's graph), or
    None: plots clip their markers to the plot box or a little beyond it."""
    best = None
    carea = max(0.0, c[2] - c[0]) * max(0.0, c[3] - c[1])
    for g in graphs:
        area = max(rect_area(g["rect"]), 1e-9)
        ov = overlap_area(g["rect"], c)
        if ov >= _CLIP_COVER * area and carea <= _CLIP_MAX * area and (best is None or carea < best[0]):
            best = (carea, g)
    return best[1] if best else None


def graphs_at(graphs: list[Graph], x: float, y: float) -> list[Graph]:
    """The graphs whose box contains (x, y) (edges included), in list
    order.  The boxes are filed in a grid once per list of graphs (pages of
    small multiples have hundreds of panels and thousands of points)."""
    cache = _cache_for(graphs)
    if cache.at is None:
        cell = max(median((max(g["rect"][2] - g["rect"][0], g["rect"][3] - g["rect"][1])
                           for g in graphs), 1.0), 1.0)
        grid = {}
        for k, g in enumerate(graphs):
            x0, y0, x1, y1 = g["rect"]
            for gx in range(math.floor(x0 / cell), math.floor(x1 / cell) + 1):
                for gy in range(math.floor(y0 / cell), math.floor(y1 / cell) + 1):
                    grid.setdefault((gx, gy), []).append(k)
        cache.at = (cell, grid)
    cell, grid = cache.at
    ks = grid.get((math.floor(x / cell), math.floor(y / cell)), ())
    # (inside, edges included: rect_distance 0, tested directly - millions
    # of points on pages of box plots, S1383762124002030)
    return [g for k in ks if (r := (g := graphs[k])["rect"])[0] <= x <= r[2] and r[1] <= y <= r[3]]


def nearest_to_frame(graphs: list[Graph], frame: Box) -> Graph:
    """The graph nearest a legend frame (as a whole)."""
    return min(graphs, key=lambda g: rects_gap(g["rect"], frame))


def graph_for_symbol(graphs: list[Graph], s: Symbol) -> tuple[float, Graph]:
    """The graph a symbol belongs to: the graph it was clipped to; else,
    among the graphs whose box contains it, the innermost one painted before
    the symbol; else, for a key in a legend frame outside all graphs, the
    graph nearest the frame (see filters.placed.mark_legend_frames); otherwise the
    nearest graph.  Returns (distance, graph)."""
    g = clip_graph(graphs, s)
    if g is not None:
        return rect_distance(g["rect"], s["cx"], s["cy"]), g
    inside = graphs_at(graphs, s["cx"], s["cy"])
    if len(inside) == 1:
        return 0.0, inside[0]
    if inside:
        before = [g for g in inside if g.get("bg", -1) < s["idx"]] or inside
        g = max(before, key=lambda g: (g.get("bg", -1), -rect_area(g["rect"])))
        return 0.0, g
    if s.get("frame"):
        g = nearest_to_frame(graphs, s["frame"])
        return rect_distance(g["rect"], s["cx"], s["cy"]), g
    # (on one chart's paper: that chart's - set_graph_backgrounds)
    on = [g for g in graphs if (pp := g.get("paper")) and pp[0] <= s["cx"] <= pp[2] and
          pp[1] <= s["cy"] <= pp[3]]
    if len(on) == 1:
        return rect_distance(on[0]["rect"], s["cx"], s["cy"]), on[0]
    return min(((rect_distance(g["rect"], s["cx"], s["cy"]), g) for g in graphs),
               key=lambda dg: dg[0])


def facet_grid(g: Graph) -> str | None:
    """The facet grid a graph is a cell of, or None (graphs/facets.py)."""
    f = g.get("facet")
    return f["grid"] if f else None
