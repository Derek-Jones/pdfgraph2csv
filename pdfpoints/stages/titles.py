"""Graph titles and descriptions: titles over pairs of panels, captions
shared along a row, and each graph described (title, figure, caption,
turn) once the page's symbols are known.
"""

from __future__ import annotations

import re
import sys

from ..graphs import (
    graph_rotation)
from ..model import Graph, Symbol, Text
from ..page import Page
from ..text.titles import CaptionPlace, find_figure_caption, text_lines
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    pass




_PAIR_GAP_FRAC = 0.1  # a pair of graphs side by side within a tenth of their width


_LEFT_PAIR_GAP_FRAC = 0.5  # a pair under a flush-left title: a gap under half their width


def share_pair_titles(graphs: list[Graph], texts: list[Text], symbols: list[Symbol], *, page: Page) -> None:
    """Two panels side by side under one title, centred over the pair
    (Seongmin-PhD-044: "commons-cli criterion5" over its deleted-lines and
    time panels): graphs left without a title look for one over the union
    of their box and a neighbour's of the same height (to 2 pt) a little
    way off (a gap under a tenth of their width); both take it."""
    from ..text.titles import find_title
    for g in graphs:
        if g["title"] or g["rot"]:
            continue
        x0, y0, x1, y1 = g["rect"]
        for o in graphs:
            if o is g or o["rot"] or o["title"]:
                continue
            ox0, oy0, ox1, oy1 = o["rect"]
            gap = max(ox0 - x1, x0 - ox1)
            if abs(oy0 - y0) > 2 or abs(oy1 - y1) > 2 or not 0 <= gap < _PAIR_GAP_FRAC * min(x1 - x0, ox1 - ox0):
                continue
            title = find_title((min(x0, ox0), min(y0, oy0), max(x1, ox1), max(y1, oy1)),
                               texts, symbols, page=page)
            # (the figure's caption is no title, as in describe_graphs:
            # 2401.16228v1-004's "Figure 2: Causes of parsing errors ...")
            fig = g.get("figure") or o.get("figure")
            if title and fig and re.match(r"(?i)\s*fig(ure|\.)?\s*%s\b" % re.escape(fig), title):
                continue
            if title:
                g["title"] = o["title"] = title
                break
    # (a title flush left over a pair, found by the left panel alone, is
    # the right one's too when the pair's union finds it: 2411.16433v1-
    # 066's "A. Core" over its PO and DO charts)
    for g in graphs:
        if not g["title"] or g["rot"]:
            continue
        x0, y0, x1, y1 = g["rect"]
        for o in graphs:
            ox0, oy0, ox1, oy1 = o["rect"]
            if o is g or o["rot"] or o["title"] or abs(oy0 - y0) > 2 or abs(oy1 - y1) > 2 or \
                    not 0 <= ox0 - x1 < _LEFT_PAIR_GAP_FRAC * min(x1 - x0, ox1 - ox0):
                continue
            if find_title((x0, min(y0, oy0), ox1, max(y1, oy1)), texts, symbols, page=page) == g["title"]:
                o["title"] = g["title"]



_ROW_LEVEL_FRAC = 0.8  # graphs in a row: overlapping up the page by 80% of the smaller


def _share_row_captions(graphs: list[Graph]) -> None:
    """A graph with no caption beside graphs of a figure in a row with it
    (overlapping up the page by 80% of the smaller height, the figure the
    only one of the row) takes their figure and caption: the caption
    starts under the left panels (s41586-025-09215-4-005's Fig. 4, its
    panel c over the caption's second column)."""
    for g in graphs:
        if g.get("figure"):
            continue
        y0, y1 = g["rect"][1], g["rect"][3]
        row = [h for h in graphs if h is not g and h.get("figure") and
               min(y1, h["rect"][3]) - max(y0, h["rect"][1]) >=
               _ROW_LEVEL_FRAC * min(y1 - y0, h["rect"][3] - h["rect"][1])]
        if row and len({(h["figure"], h["caption"]) for h in row}) == 1:
            g["figure"], g["caption"] = row[0]["figure"], row[0]["caption"]


def describe_graphs(graphs: list[Graph], texts: list[Text], symbols: list[Symbol], first_no: int, debug: bool, *, page: Page) -> None:
    """Number, title, figure number and caption, and orientation of each
    graph (for the -meta file; the orientation also decides which axis
    gives x and which y)."""
    lines = None
    for no, g in enumerate(graphs, first_no):
        g["no"] = no
        g["rot"], g["title"] = graph_rotation(g, texts, symbols, page=page)
        if lines is None:
            lines = text_lines(texts)
        where: CaptionPlace = {}
        g["figure"], g["caption"] = find_figure_caption(g["rect"], lines, page.graph_facts.graph_rects, where)
        if "box" in where:
            g["caption_box"] = where["box"]
        if g["figure"] and g["title"] and re.match(
                r"(?i)\s*fig(ure|\.)?\s*%s\b" % re.escape(g["figure"]), g["title"]):
            g["title"] = ""     # the caption below, taken for want of a title: not one
        if g.get("facet"):
            # (a facet grid's cell: the grid's title, not its strip's name)
            g["title"] = g["facet"]["title"]
        if g["rot"]:
            # turned graph: the axis running across the page carries the
            # data y values, the one running up/down the page the x values
            g["x"], g["y"] = g["y"], g["x"]
            if "x2" in g or "y2" in g:            # a second scale follows its axis
                x2, y2 = g.pop("x2", None), g.pop("y2", None)
                if y2 is not None:
                    g["x2"] = y2
                if x2 is not None:
                    g["y2"] = x2
        if debug:
            print("[debug] graph %d title: %r rotation: %d" % (no, g["title"], g["rot"]),
                  file=sys.stderr)
            if g["figure"]:
                print("[debug] graph %d figure %s: %r" % (no, g["figure"], g["caption"]),
                      file=sys.stderr)
    _share_row_captions(graphs)
