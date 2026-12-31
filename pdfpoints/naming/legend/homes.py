"""Which graph a legend belongs to, and which others it names.

Decided once for a page (LegendHomes), for the legend as a whole."""
from __future__ import annotations

from collections import Counter
from collections.abc import Sequence

from ...charts.legend_blocks import Block
from ...colours import is_coloured
from ...geometry import (
    height,
    in_a_plot,
    inside_rect,
    mid_x,
    mid_y,
    overlap_area,
    rect_distance,
    union_box,
    width,
)
from ...model import Box, GraphOut, Symbol, label_box
from .page import caption_between

_TOUCHING_SIZES = 0.5    # a key within half its size of a plot touches it
_PANEL_SAME = 0.1        # panels sharing a legend: sizes within 10% (2604.07769v1-006; 2607.13438v1-005: 0.02)


def _nearest_graph(graphs: list[GraphOut], s: Symbol) -> GraphOut:
    if not s.frame and not in_a_plot(graphs, s.cx, s.cy):
        on = [g for g in graphs if (pp := g.get("paper")) and
              pp[0] <= s.cx <= pp[2] and pp[1] <= s.cy <= pp[3]]
        if len(on) == 1:
            return on[0]          # (on one chart's paper: graphs.set_graph_backgrounds)
    if s.frame and not in_a_plot(graphs, s.cx, s.cy):
        from ...graphs import nearest_to_frame
        return nearest_to_frame(graphs, s.frame)
    # (outside every graph: the nearest graph with its tick labels - a
    # legend under a chart's slanted labels is that chart's, though the
    # plot below stands nearer: electronics-11-03827-016's Excel legends -
    # but one touching a plot's edge is that plot's)
    near = min(rect_distance(g["rect"], s.cx, s.cy) for g in graphs)
    if near > _TOUCHING_SIZES * s.size:
        return min(graphs, key=lambda g: rect_distance(_with_labels(g), s.cx, s.cy))
    # (inside two plots: the smaller's, an inset's - evolution-debian-linux-
    # software-net-005's Bo, Etch and Stretch keys in Figure 5's inset named
    # the main plot's circles "Etch")
    return min(graphs, key=lambda g: (rect_distance(g["rect"], s.cx, s.cy), width(g["rect"]) * height(g["rect"])))


class LegendHomes:
    """The one graph each legend belongs to, and the others it names, decided
    once for a page: every rule that names a series asks here."""

    def __init__(self, graphs: list[GraphOut], keys: list[Symbol], blocks: list[Block], caps: list[Box], symbols: list[Symbol]) -> None:
        """A legend belongs to one graph, as a whole (_home_of).  A key in no
        legend found as a whole has the graph next to it.  `caps` are the
        first lines of the captions."""
        self.graphs = graphs
        self.caps = caps
        self._symbols = symbols
        self._block_home: dict[Box, GraphOut] = {}
        home = self._home = {id(s): _nearest_graph(_same_side(graphs, s, caps), s) for s in keys}
        for r in blocks:
            patches = [s for e in r if (s := e.key.patch) is not None and id(s) in home]
            marks = [s for e in r for s in e.key.marks if id(s) in home]
            # (two legends side by side, one of patches and one of markers,
            # each under its own plot: 2612.26678v1-019's (a) and (b))
            self._block_home[legend_box(r)] = self.nearest(mid_x(legend_box(r)), mid_y(legend_box(r)))
            sides = [{home[id(s)]["no"] for s in part} for part in (patches, marks)]
            if len(sides[0]) == len(sides[1]) == 1 and sides[0] != sides[1]:
                continue
            mine = patches + marks
            if mine:
                one = self._block_home[legend_box(r)] = self._home_of(r, mine)
                home.update((id(s), one) for s in mine)
        for s in keys:
            s.key_of = home[id(s)]["no"]       # (written with its graph's points)

    def _home_of(self, r: Block, keys: list[Symbol]) -> GraphOut:
        """The graph a legend belongs to: the smallest plot that holds all of
        it, names too (pdf-stress seed 20's 1639d245fb57: the main plot's
        legend over the inset and past its side); else the one most of its
        keys stand in or next to (reaching over the edge of its panel into
        the next: 3650212.3652114-010); where as many are each one's, the one
        that draws most of its markers (2411.16433v1-211's models, points of
        the panels below, not the bars), or the nearest to its middle (over a
        row of panels: ipdps25-1-010)."""
        whole = union_box([b for e in r for b in (e.key.box, e.text.bbox)])
        holding = [g for g in self.graphs if inside_rect(g["rect"], whole[0], whole[1]) and inside_rect(g["rect"], whole[2], whole[3])]
        if holding:
            return min(holding, key=lambda g: width(g["rect"]) * height(g["rect"]))
        votes = Counter(self._home[id(s)]["no"] for s in keys)
        most = max(votes.values())
        level = [g for g in self.graphs if votes[g["no"]] == most]
        if len(level) == 1:
            return level[0]
        x, y = mid_x(b := legend_box(r)), mid_y(b)
        forms = {(s.shape, s.filled) for s in keys}
        mine = {id(s) for s in keys}
        drawn = [s for s in self._symbols if (s.shape, s.filled) in forms and id(s) not in mine]
        return min(level, key=lambda g: (-len({(s.shape, s.filled) for s in drawn if inside_rect(g["rect"], s.cx, s.cy)}), rect_distance(g["rect"], x, y)))

    def of(self, s: Symbol) -> GraphOut:
        """The graph of a legend key."""
        return self._home[id(s)]

    def nearest(self, x: float, y: float) -> GraphOut:
        """The graph whose plot is nearest a point."""
        return min(self.graphs, key=lambda g: rect_distance(g["rect"], x, y))

    def parted(self, x: float, y: float, h: GraphOut, g: GraphOut) -> bool:
        """Is graph g of another figure than the legend at (x, y), which is
        graph h's: a caption between them, and no figure both are of?  (A
        caption beside a figure is not between: SingleLetter17ICPC-004's in
        the other column.)"""
        return not (h["figure"] and h["figure"] == g["figure"]) and caption_between(x, y, g["rect"], self.caps)

    def reach(self, r: Block, g: GraphOut) -> tuple[int, float]:
        """How surely legend r names the series of graph g: 0 it stands in
        it, 1 it is graph g's, in no graph, 2 the same of a panel of its size
        (economies-open-intelligence-005's lower chart, the upper one's legend
        nearer than its own), 3 in a panel of its size, 4 not at all (beyond a caption: ipdps25-1-010's Figure
        10, the next one's legend under it; FSE20.EmpiricalLaw-004's Figure 4
        has Figure 3's, beside it) - and how far off it is."""
        x, y = mid_x(b := legend_box(r)), mid_y(b)
        held = [h for h in self.graphs if inside_rect(h["rect"], x, y)]
        near = held or [self.nearest(x, y)]
        if g in held:
            rank = 0
        elif all(self.parted(x, y, h, g) for h in near) or not any(h is g or like_panels(g, h) for h in near):
            rank = 4
        else:
            rank = 3 if held else 1 if self._block_home.get(legend_box(r)) is g else 2
        return rank, rect_distance(g["rect"], x, y)


def legend_box(r: Block) -> Box:
    """The box of a legend's keys."""
    return union_box([e.key.box for e in r])


def like_panels(g: GraphOut, h: GraphOut) -> bool:
    """Are two graphs panels of one size, neither over the other?  Small
    multiples share one legend; an inset, or a panel of another kind, does
    not (log-inset's insets; 2610.30307v1-011's bar chart beside its scatter)."""
    a, b = g["rect"], h["rect"]
    return g is h or abs(width(a) - width(b)) <= _PANEL_SAME * width(b) and abs(height(a) - height(b)) <= _PANEL_SAME * height(b) and overlap_area(a, b) <= 0


_SWATCHES = ("square", "rectangle")


def by_colour(key: Symbol, keys: Sequence[Symbol]) -> bool:
    """Does a legend key stand for its colour, whatever the shape of the
    marks: a patch, one of squares only, or a marker of a shape other keys have as well
    (2020.01.30.927558.full-029's squares for circles, 2411.16433v1-066's
    discs for five shapes)?  A shape of its own is part of what it says, and
    of one in black, which says nothing (ITRS_2011ExecSum-031: a black
    arrowhead is no black cross)."""
    alike = sum((k.shape, k.filled) == (key.shape, key.filled) for k in keys)
    return key.patch or all(k.shape in _SWATCHES for k in keys) or alike == len(keys) or alike > 1 and key.rgb is not None and is_coloured(key.rgb)


def _same_side(graphs: list[GraphOut], s: Symbol, caps: list[Box]) -> list[GraphOut]:
    """The graphs a key outside every plot may belong to: those with no
    figure's caption between them and it, or all when none is left
    (1-s2.0-S0166497225000653-main-010: the lower rows of Figure 5's
    legend, over its caption, stand nearer Figure 6's plot)."""
    if in_a_plot(graphs, s.cx, s.cy):
        return graphs
    return [g for g in graphs if not caption_between(s.cx, s.cy, g["rect"], caps)] or graphs


def _with_labels(g: GraphOut) -> Box:
    """A graph's plot box grown by the boxes of its axes' labels."""
    x0, y0, x1, y1 = g["rect"]
    for k in ("x", "y"):
        for _, t in g[k]["labels"]:
            b = label_box(t)
            if b:
                x0, y0, x1, y1 = min(x0, b[0]), min(y0, b[1]), max(x1, b[2]), max(y1, b[3])
    return (x0, y0, x1, y1)
