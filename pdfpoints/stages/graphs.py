"""Finding a page's graphs: its axes found and checked (colour bars
left out), then the graphs built from them.
"""

from __future__ import annotations

import sys

from ..axes import (
    drop_duplicate_axes,
    drop_scattered_tick_axes,
    find_axes,
    merge_tickless_labels,
)
from ..axes.numbered import add_described_axes, add_numbered_axes
from ..geometry import fmt_rect, median
from ..graphs import build_page_graphs, set_graph_backgrounds
from ..graphs.nongraphs import axis_labels
from ..model import Axis, Box, ColourStrip, GraphGeometry, Text
from ..page import Page
from ..read.interpreter import Interpreter
from ..text.labels import apply_axis_multipliers, resolve_shared_labels

_STRIP_AXIS_PT = 1.5  # an axis along a colour bar: within 1.5 pt
_STRIP_COVER = 0.8    # over 80% of its length
_STRIP_BAR_THIN = 0.25  # a colour bar drawn at most a quarter as wide as it is long


def _off_colour_bars(axes: list[Axis], strips: list[ColourStrip]) -> list[Axis]:
    """Axes less those running along the long side of a colour bar (a
    colour strip image drawn at most a quarter as wide as it is long;
    within 1.5 pt, over most of its length): the bar's
    own scale, which is no graph's axis (2020.01.30.927558.full-048: the
    ticks 0 ... 40 beside its bar were the y axis of the bar chart left of
    it)."""
    boxes = []
    for st in strips or ():
        a, b, c, d, e, f = st["ctm"]
        if not ((abs(b) < 1e-6 and abs(c) < 1e-6) or (abs(a) < 1e-6 and abs(d) < 1e-6)):
            # (an image turned at a slant is no colour bar: 2308.16729-015's
            # category names, pictures of text set at 45 degrees under each
            # tick, square boxes along its x axes)
            continue
        cs = [(a * u + c * v + e, b * u + d * v + f) for u, v in ((0, 0), (1, 0), (0, 1), (1, 1))]
        box = (min(p[0] for p in cs), min(p[1] for p in cs), max(p[0] for p in cs), max(p[1] for p in cs))
        w, h = box[2] - box[0], box[3] - box[1]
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
                    min(ax["hi"], y1) - max(ax["lo"], y0) >= _STRIP_COVER * (y1 - y0):
                return True
            if ax["orient"] == "x" and x1 - x0 > y1 - y0 and \
                    min(abs(ax["pos"] - y0), abs(ax["pos"] - y1)) <= _STRIP_AXIS_PT and \
                    min(ax["hi"], x1) - max(ax["lo"], x0) >= _STRIP_COVER * (x1 - x0):
                return True
        return False
    return [ax for ax in axes if not along(ax)]


def find_page_graphs(it: Interpreter, texts: list[Text], boxes: list[Box], pno: int, debug: bool, *, page: Page) -> list[GraphGeometry]:
    """Axes (ticks + labels + value mapping) paired into graphs, less the
    candidates that are tables or text (nongraphs.py)."""
    axes = merge_tickless_labels(drop_duplicate_axes(_off_colour_bars(resolve_shared_labels(drop_scattered_tick_axes(
        find_axes(it.paths, texts, debug, page=page))), it.colour_strips)))
    apply_axis_multipliers(axes, texts)
    axes = add_described_axes(add_numbered_axes(axes, page=page), texts, page=page)
    page.graph_facts.axes = axes
    graphs = build_page_graphs(axes, it.paths, texts, boxes, debug, page=page)
    if debug:
        for g in graphs:
            print(f'[debug] page {pno} graph rect {fmt_rect(g["rect"])}  x:{g["x"]["map"]}  y:{g["y"]["map"]}', file=sys.stderr)
    if graphs:
        page.graph_facts.graph_rects = [g["rect"] for g in graphs]
        # where each graph's x tick labels end: text just below them is its
        # axis title, not the title of a graph further down
        page.graph_facts.xlabel_zones = [(g["rect"][0], g["rect"][2],
                              min(tx["bbox"][1] for _, tx in g["x"]["labels"]), tuple(g["rect"]))
                             for g in graphs if g["x"].get("labels") and g["x"]["orient"] == "x"]
        # the page's typical tick-label size: a graph's title is set no
        # smaller than its labels (titles.py)
        page.graph_facts.label_size = median((t["size"] for g in graphs for t in axis_labels(g)), 0.0)
        set_graph_backgrounds(graphs, it.paths, page=page)
    return graphs
