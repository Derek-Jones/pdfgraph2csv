"""Graphs once built: reading order, turned graphs (frames of text and
symbols), plot backgrounds, which graph a symbol belongs to, clipping to
graphs.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TYPE_CHECKING, Generic, TypeVar

from ..geometry import (
    bbox_of,
    frame_rect,
    frame_symbols,
    frame_texts,
    height,
    longer_side,
    median,
    mid_x,
    mid_y,
    overlap_area,
    rect_area,
    rect_distance,
    rects_gap,
    tolerance,
    vertices,
    width,
)
from ..model import Box, GraphGeometry, Path, Symbol, Text, Turn, has_box, text_of
from ..text.titles import find_sized_title, find_title

if TYPE_CHECKING:
    from ..page import Page

# a graph record of any stage: the lookups give back the record they were
# given (geometry to the graph rules, described graphs to the naming steps)
G = TypeVar("G", bound=GraphGeometry)


_ORDER_OVERLAP = 0.5  # graphs of one row overlap by half their height


def order_graphs(graphs: list[G]) -> list[G]:
    """Reading order: rows from top to bottom (graphs whose vertical extents
    mostly overlap share a row), left to right within a row."""
    rest = sorted(graphs, key=lambda g: -g["rect"][3])
    out = []
    while rest:
        top = rest[0]
        h0 = height(top["rect"])
        row = []
        for g in rest:
            h = height(g["rect"])
            ov = min(top["rect"][3], g["rect"][3]) - max(top["rect"][1], g["rect"][1])
            # (the top one itself whatever its height: one of no height,
            # Coordination-and-Power-031, overlaps nothing, itself neither)
            if g is top or ov > _ORDER_OVERLAP * min(h0, h):
                row.append(g)
        rest = [g for g in rest if not any(g is r for r in row)]
        out += sorted(row, key=lambda g: g["rect"][0])
    return out


_ROTATION_MARGIN = 1.05  # turned labels must outnumber upright ones by 5%


def graph_rotation(g: GraphGeometry, texts: list[Text], symbols: list[Symbol], *, page: Page) -> tuple[Turn, str]:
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
    t_rot = find_sized_title(frame_rect(g["rect"], rot), frame_texts(texts, rot),
                       frame_symbols(symbols, rot), page=page)
    t_0 = find_sized_title(g["rect"], texts, symbols, page=page)
    if t_0[0] and (not t_rot[0] or t_0[1] > t_rot[1] * _ROTATION_MARGIN) and \
            not _beyond_top_labels(g, t_0[0], texts):
        return 0, t_0[0]
    return rot, t_rot[0]


def _beyond_top_labels(g: GraphGeometry, title: str, texts: list[Text]) -> bool:
    """Is a heading found in the page's frame the description of an axis
    whose turned labels run along the plot's top - over them, beyond the
    axis line: the former y title of a graph turned a quarter (pdftocairo
    bakes a page's /Rotate into its content: pdf-stress bundle of
    2026-12-17, seed 15, ad2f9736d84e's "Response" over 20 ... 80, read
    as the title, so the turned graph was read with its axes swapped)."""
    xa = g["x"]
    _x0, y0, _x1, y1 = g["rect"]
    if not xa.get("label_angle") or xa["pos"] < (y0 + y1) / 2:
        return False
    tops = [tx.bbox[3] for _c, tx in xa["labels"] if has_box(tx)]
    if not tops:
        return False
    return any(text_of(t).strip() == title.strip() and t.bbox[1] >= max(tops) - 0.5 for t in texts)


_BG_MAX_SEGS = 5      # a background box has at most 5 segments
_BG_CORNER_PT = 0.1   # its corners within 0.1 pt of its box
_BG_OUTSIDE_PT = 0.5  # it holds the plot within 0.5 pt
_BG_MAX_AREA = 4      # and is at most 4 times its area
_PAPER_WIDTH = 1.6    # paper at most 1.6 times the plot's width
_BG_TOL_PT = 1.5      # a plot background matches its box within 1.5 pt
_BG_TOL_FRAC = 0.01   # or 1% of its size


def set_graph_backgrounds(graphs: list[GraphGeometry], paths: list[Path], *, page: Page) -> None:
    """Drawing step at which each graph's own opaque background box was
    painted (an inset is painted over its parent graph), or -1."""
    boxes = []                       # (box, drawing step) of filled single shapes
    rects = []                       # boxes of single rectangles, filled or stroked
    papers = []                      # boxes of opaque filled single rectangles
    for p in paths:
        if len(p.subpaths) != 1:
            continue
        sp = p.subpaths[0]
        if len(sp.segs) < 3:
            continue
        pts = vertices(sp)
        b = bbox_of(pts)
        if p.fill:
            boxes.append((b, p.idx))
        if not sp.segs.has_curves() and len(sp.segs) <= _BG_MAX_SEGS and all(
                min(abs(x - b[0]), abs(x - b[2])) < _BG_CORNER_PT and min(abs(y - b[1]), abs(y - b[3])) < _BG_CORNER_PT
                for x, y in pts):
            rects.append(b)
            if p.fill and p.opaque:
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
                        o is not g and b[0] <= mid_x(o["rect"]) <= b[2] and
                        b[1] <= mid_y(o["rect"]) <= b[3] for o in graphs) and (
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
            if m >= 2.0 and width(b) <= _PAPER_WIDTH * w and height(b) <= 2.0 * h and (
                    best is None or rect_area(b) < rect_area(best)):
                best = b
        if best:
            page.graph_facts.chart_frames[tuple(g["rect"])] = best
    for g in graphs:
        g["bg"] = -1
        x0, y0, x1, y1 = g["rect"]
        tol = tolerance(_BG_TOL_PT, _BG_TOL_FRAC, max(x1 - x0, y1 - y0))
        for b, idx in boxes:
            if abs(b[0] - x0) <= tol and abs(b[1] - y0) <= tol and \
                    abs(b[2] - x1) <= tol and abs(b[3] - y1) <= tol and idx > g["bg"]:
                g["bg"] = idx


class _GraphAnswers:
    """Answers worked out for one list of graphs: which graph each clipping
    box belongs to (`clip`), and the grid of graph boxes (`at`: its cell
    size and cell -> places and boxes of the graphs there)."""

    __slots__ = ("at", "clip")

    def __init__(self) -> None:
        self.clip: dict[Box, int | None] = {}      # (the graph's place in the list)
        self.at: tuple[float, dict[tuple[int, int], list[tuple[int, Box]]]] | None = None


def _cache_for(graphs: Sequence[GraphGeometry], page: Page) -> _GraphAnswers:
    """The answers for a list of the page's graphs, kept in the page's
    index while the same list is asked about (made again for another list,
    or the same one grown); they go with the page."""
    return page.index.get("graph answers", graphs, _GraphAnswers)


def clip_graph(graphs: list[G], s: Symbol, *, page: Page) -> G | None:
    """The graph whose plot box the symbol was clipped to when drawn (the
    clipping box is about the graph's box), or None.  Worked out once per
    clipping box (thousands of markers share one) and list of graphs."""
    if not s.clip:
        return None
    return _clip_in(graphs, _cache_for(graphs, page), s)


def _clip_in(graphs: list[G], cache: _GraphAnswers, s: Symbol) -> G | None:
    c = s.clip
    if not c:
        return None
    memo = cache.clip
    key = (c[0], c[1], c[2], c[3])
    if key not in memo:
        memo[key] = _clip_graph(graphs, c)
    k = memo[key]
    return None if k is None else graphs[k]


_CLIP_COVER = 0.9  # a clip holding a graph covers 90% of it
_CLIP_MAX = 1.5    # and is at most 1.5 times its area


def _clip_graph(graphs: Sequence[GraphGeometry], c: Box) -> int | None:
    """The place of the graph whose box lies (at least 90%) inside clipping box c, c
    being at most 1.5 times its area (the smallest such c's graph), or
    None: plots clip their markers to the plot box or a little beyond it."""
    best = None
    carea = max(0.0, width(c)) * max(0.0, height(c))
    for k, g in enumerate(graphs):
        area = max(rect_area(g["rect"]), 1e-9)
        ov = overlap_area(g["rect"], c)
        if ov >= _CLIP_COVER * area and carea <= _CLIP_MAX * area and (best is None or carea < best[0]):
            best = (carea, k)
    return best[1] if best else None


def graphs_at(graphs: list[G], x: float, y: float, *, page: Page) -> list[G]:
    """The graphs whose box contains (x, y) (edges included), in list
    order.  The boxes are filed in a grid once per list of graphs (pages of
    small multiples have hundreds of panels and thousands of points)."""
    return _at_in(graphs, _cache_for(graphs, page), x, y)


_EDGE_PT = 0.02     # a point on a plot's edge, to the drawing's rounding (pdf-stress seed 20, 351eb6c9767e: an inset's, 0.005 pt out)


def _at_in(graphs: list[G], cache: _GraphAnswers, x: float, y: float) -> list[G]:
    if cache.at is None:
        cell = max(median((longer_side(g['rect'])
                           for g in graphs), 1.0), 1.0)
        grid: dict[tuple[int, int], list[tuple[int, Box]]] = {}
        for k, g in enumerate(graphs):
            r = g["rect"]
            box = r[0] - _EDGE_PT, r[1] - _EDGE_PT, r[2] + _EDGE_PT, r[3] + _EDGE_PT
            for gx in range(math.floor(box[0] / cell), math.floor(box[2] / cell) + 1):
                for gy in range(math.floor(box[1] / cell), math.floor(box[3] / cell) + 1):
                    grid.setdefault((gx, gy), []).append((k, box))
        cache.at = (cell, grid)
    cell, grid = cache.at
    near = grid.get((math.floor(x / cell), math.floor(y / cell)), ())
    # (inside, edges included: rect_distance 0, tested directly - millions
    # of points on pages of box plots, S1383762124002030)
    return [graphs[k] for k, (x0, y0, x1, y1) in near if x0 <= x <= x1 and y0 <= y <= y1]


def nearest_to_frame(graphs: list[G], frame: Box) -> G:
    """The graph nearest a legend frame (as a whole)."""
    return min(graphs, key=lambda g: rects_gap(g["rect"], frame))


def _bg(g: GraphGeometry) -> int:
    return g.get("bg", -1)


def _paper(g: GraphGeometry) -> Box | None:
    return g.get("paper")


def graph_for_symbol(graphs: list[G], s: Symbol, *, page: Page) -> tuple[float, G]:
    """The graph a symbol belongs to: the graph it was clipped to; else,
    among the graphs whose box contains it, the innermost one painted before
    the symbol; else, for a key in a legend frame outside all graphs, the
    graph nearest the frame (see filters.placed.mark_legend_frames); otherwise the
    nearest graph.  Returns (distance, graph).  A loop over many symbols
    asks a graph_locator instead (the same answers)."""
    return _locate(graphs, _cache_for(graphs, page), s)


class GraphLocator(Generic[G]):
    """graph_for_symbol for one list of graphs, its answers' cache (the
    page index's) fetched once: called with a symbol, gives (distance,
    graph).  For a loop over the symbols of a page, while the list of
    graphs is not changed (claude/refactor-2026-12-07.md section 3.9)."""

    __slots__ = ("cache", "graphs")

    def __init__(self, graphs: list[G], cache: _GraphAnswers) -> None:
        self.graphs, self.cache = graphs, cache

    def __call__(self, s: Symbol) -> tuple[float, G]:
        return _locate(self.graphs, self.cache, s)

    def clip(self, s: Symbol) -> G | None:
        """clip_graph's answer for `s`."""
        return _clip_in(self.graphs, self.cache, s)


def graph_locator(graphs: list[G], *, page: Page) -> GraphLocator[G]:
    """A GraphLocator for `graphs` (see graph_for_symbol)."""
    return GraphLocator(graphs, _cache_for(graphs, page))


_LOOSE_CLIP_PT = 5.0   # pdf-stress seed 20, 0f43d1ef8de0: a clip 5 pt or more beyond the plot box on every side (8.5)


def _loose_clip(g: GraphGeometry, s: Symbol) -> bool:
    """Whether symbol s's clipping box runs well beyond g's plot box on
    all four sides."""
    c, r = s.clip, g["rect"]
    return c is not None and min(r[0] - c[0], r[1] - c[1], c[2] - r[2], c[3] - r[3]) >= _LOOSE_CLIP_PT


_FRAME_TICKS_PT = 5.0   # stress-gnuplot-inset-ticks: a plot box out to its ticks' ends, 5 pt at most past its axis lines (2.6)
_FRAME_OUT_PT = 0.1     # a point over 0.1 pt outside those lines (1.7) is not in the inset


def _past_axis_lines(g: GraphGeometry, x: float, y: float) -> bool:
    """Whether (x, y), in g's plot box, lies outside its axis lines, among
    the ticks that point out of it (gnuplot's inset, a point of the plot
    round it 1.7 pt left of its y axis: stress-gnuplot-inset-ticks)."""
    x0, y0, _x1, _y1 = g["rect"]
    left, foot = g["y"]["pos"], g["x"]["pos"]
    return bool(0 < left - x0 <= _FRAME_TICKS_PT and x < left - _FRAME_OUT_PT or
                0 < foot - y0 <= _FRAME_TICKS_PT and y < foot - _FRAME_OUT_PT)


def _locate(graphs: list[G], cache: _GraphAnswers, s: Symbol) -> tuple[float, G]:
    g = _clip_in(graphs, cache, s)
    inside = _at_in(graphs, cache, s.cx, s.cy) if g is None or _loose_clip(g, s) else []
    # (a clip well beyond the plot box on every side is the canvas's, and
    # tells no inset's point from the plot's round it: matplotlib's log
    # inset through pdftocairo, its point at the inset's top edge -
    # pdf-stress seed 20, 0f43d1ef8de0)
    if g is not None and not (len(inside) > 1 and any(_bg(q) >= 0 and _bg(q) < s.idx and q is not g and
                                                      rect_area(q["rect"]) < rect_area(g["rect"]) for q in inside)):
        return rect_distance(g["rect"], s.cx, s.cy), g
    if len(inside) > 1:
        inside = [g for g in inside if not _past_axis_lines(g, s.cx, s.cy)] or inside
    if len(inside) == 1:
        return 0.0, inside[0]
    if inside:
        before = [g for g in inside if _bg(g) < s.idx] or inside
        g = max(before, key=lambda g: (_bg(g), -rect_area(g["rect"])))
        return 0.0, g
    if s.frame:
        g = nearest_to_frame(graphs, s.frame)
        return rect_distance(g["rect"], s.cx, s.cy), g
    # (on one chart's paper: that chart's - set_graph_backgrounds)
    on = [g for g in graphs if (pp := _paper(g)) and pp[0] <= s.cx <= pp[2] and
          pp[1] <= s.cy <= pp[3]]
    if len(on) == 1:
        return rect_distance(on[0]["rect"], s.cx, s.cy), on[0]
    return min(((rect_distance(g["rect"], s.cx, s.cy), g) for g in graphs),
               key=lambda dg: dg[0])


def facet_grid(g: GraphGeometry) -> str | None:
    """The facet grid a graph is a cell of, or None (graphs/facets.py)."""
    f = g.get("facet")
    return f["grid"] if f else None
