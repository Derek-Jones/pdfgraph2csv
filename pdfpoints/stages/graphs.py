"""Finding a page's graphs: its axes found and checked (colour bars
left out), then the graphs built from them.
"""

from __future__ import annotations

import sys

from ..axes import (
    drop_duplicate_axes,
    drop_scattered_tick_axes,
    find_axes,
    merge_corner_labels,
    merge_tickless_labels,
)
from ..axes.added import add_asked_axes
from ..axes.numbered import add_described_axes, add_numbered_axes
from ..axes.tick_reading import read_tick_labels
from ..geometry import fmt_rect, height, median, transform_box, width
from ..graphs import build_page_graphs, set_graph_backgrounds
from ..graphs.invariants import record_soft_problems
from ..graphs.nongraphs import axis_labels, labelled_box
from ..graphs.timeline import event_timelines
from ..model import Axis, Box, ColourStrip, GraphGeometry, Path, Point, Text
from ..page import Page
from ..read.interpreter import Interpreter
from ..text.axis_notes import apply_axis_multipliers
from ..text.shared_labels import resolve_shared_labels

_STRIP_AXIS_PT = 1.5  # an axis along a colour bar: within 1.5 pt
_STRIP_COVER = 0.8    # over 80% of its length
_STRIP_BAR_THIN = 0.25  # a colour bar drawn at most a quarter as wide as it is long
_STRIP_AXIS_SHARE = 0.5  # and half the axis long or more (gg-tests: a 86 pt bar on a 395 pt y axis's line is no scale of its own)


def _off_colour_bars(axes: list[Axis], strips: list[ColourStrip]) -> list[Axis]:
    """Axes less those running along the long side of a colour bar (a
    colour strip image drawn at most a quarter as wide as it is long;
    within 1.5 pt, over most of its length): the bar's
    own scale, which is no graph's axis (2020.01.30.927558.full-048: the
    ticks 0 ... 40 beside its bar were the y axis of the bar chart left of
    it).  Not an axis over twice the bar's length: a legend inside the plot
    puts its bar against the plot's y axis line (gg-tests, ggplot2 3.4.4's
    "legend inside plot, bottom left", the y axis dropped)."""
    boxes = []
    for st in strips or ():
        a, b, c, d, _e, _f = st["ctm"]
        if not ((abs(b) < 1e-6 and abs(c) < 1e-6) or (abs(a) < 1e-6 and abs(d) < 1e-6)):
            # (an image turned at a slant is no colour bar: 2308.16729-015's
            # category names, pictures of text set at 45 degrees under each
            # tick, square boxes along its x axes)
            continue
        box = transform_box(st["ctm"])
        w, h = width(box), height(box)
        if min(w, h) > _STRIP_BAR_THIN * max(w, h):
            # (a strip stretched over a plot is its shaded background, no
            # colour bar: 418878main_FSWC_Final_Report-031's 1 x 2600 image
            # under its 293 x 156 pt plot took its x axis with it)
            continue
        boxes.append(box)

    def along(ax: Axis) -> bool:
        for x0, y0, x1, y1 in boxes:
            if ax["orient"] == "y" and y1 - y0 > x1 - x0 and \
                    min(abs(ax["pos"] - x0), abs(ax["pos"] - x1)) <= _STRIP_AXIS_PT and \
                    min(ax["hi"], y1) - max(ax["lo"], y0) >= _STRIP_COVER * (y1 - y0) and \
                    y1 - y0 >= _STRIP_AXIS_SHARE * (ax["hi"] - ax["lo"]):
                return True
            if ax["orient"] == "x" and x1 - x0 > y1 - y0 and \
                    min(abs(ax["pos"] - y0), abs(ax["pos"] - y1)) <= _STRIP_AXIS_PT and \
                    min(ax["hi"], x1) - max(ax["lo"], x0) >= _STRIP_COVER * (x1 - x0) and \
                    x1 - x0 >= _STRIP_AXIS_SHARE * (ax["hi"] - ax["lo"]):
                return True
        return False
    return [ax for ax in axes if not along(ax)]


_LEADER_LEVEL_PT = 0.05  # a leader line's segments upright or level within 0.05 pt
_LEADER_MAX_SEGS = 3     # two or three of them (an elbow)


def _leaders(paths: list[Path]) -> list[tuple[Point, Point]]:
    """The ends of the open strokes of two or three segments, each upright
    or level: a callout's elbowed leader line (Bach-PhD-132's lines from
    "90 % coverage OAG" down into the plot)."""
    out: list[tuple[Point, Point]] = []
    for p in paths:
        if not p.stroke or p.fill:
            continue
        for sp in p.subpaths:
            if sp.closed or not 2 <= len(sp.segs) <= _LEADER_MAX_SEGS or sp.segs.has_curves():
                continue
            q = [sp.start] + [seg[-1] for seg in sp.segs]
            if all(abs(a[0] - b[0]) <= _LEADER_LEVEL_PT or abs(a[1] - b[1]) <= _LEADER_LEVEL_PT
                   for a, b in zip(q, q[1:])):
                out.append((q[0], q[-1]))
    return out


def find_page_graphs(it: Interpreter, texts: list[Text], boxes: list[Box], pno: int, debug: bool, *, page: Page) -> list[GraphGeometry]:
    """Axes (ticks + labels + value mapping) paired into graphs, less the
    candidates that are tables or text (nongraphs.py)."""
    axes = merge_tickless_labels(drop_duplicate_axes(_off_colour_bars(resolve_shared_labels(drop_scattered_tick_axes(
        find_axes(it.paths, texts, debug, page=page))), it.colour_strips)))
    axes = merge_corner_labels(axes)
    # (labels the axes lack, and rows of bare ticks, read top-down)
    axes = read_tick_labels(axes, texts, debug, page=page)
    apply_axis_multipliers(axes, texts)
    axes = add_asked_axes(add_described_axes(add_numbered_axes(axes, page=page), texts, page=page), page=page)
    page.graph_facts.axes = axes
    graphs = build_page_graphs(axes, it.paths, texts, boxes, debug, page=page)
    # (event timelines: dated ticks on a line, no scale - graphs/timeline.py)
    graphs = event_timelines(graphs, it.paths, texts, debug, page=page)
    if debug:
        for g in graphs:
            print(f'[debug] page {pno} graph rect {fmt_rect(g["rect"])}  x:{g["x"]["map"]}  y:{g["y"]["map"]}', file=sys.stderr)
    if graphs:
        page.graph_facts.graph_rects = [g["rect"] for g in graphs]
        page.graph_facts.labelled = {tuple(g["rect"]): labelled_box(g) for g in graphs}
        # where each graph's x tick labels end: text just below them is its
        # axis title, not the title of a graph further down
        page.graph_facts.xlabel_zones = [(g["rect"][0], g["rect"][2],
                              min(tx.bbox[1] for _, tx in g["x"]["labels"]), tuple(g["rect"]))
                             for g in graphs if g["x"]["labels"] and g["x"]["orient"] == "x"]
        # the page's typical tick-label size: a graph's title is set no
        # smaller than its labels (titles.py)
        page.graph_facts.label_size = median((t.size for g in graphs for t in axis_labels(g)), 0.0)
        set_graph_backgrounds(graphs, it.paths, page=page)
        page.graph_facts.leaders = _leaders(it.paths)
        # (what a well-read page shows and this one may not: written in the
        # record of why each graph exists - graphs.invariants)
        record_soft_problems(graphs)
    return graphs
