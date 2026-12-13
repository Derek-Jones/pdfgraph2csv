"""Assembling a page's charts: for each graph its bars, stacked areas,
violins, box plots, stems or line vertices, beside or instead of the
marker symbols found (the readers of this package, called graph by graph;
stages.charts runs add_bars_and_lines once per page, as a rule)."""

from __future__ import annotations

import bisect
import math
import sys
from array import array
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any, Callable, Literal

from ..context import PRODUCER
from ..geometry import (
    overlap_area,
    polyline_distance,
    rect_area,
    single_line,
    subpath_bbox,
    union_box,
)
from ..graphs import graph_for_symbol, graph_locator
from ..graphs.nongraphs import labelled_box
from ..model import (
    Box,
    GraphOut,
    LineSeries,
    Path,
    Point,
    Symbol,
    Text,
    check_step,
    label_rgb,
)
from ..observe import changes, found
from ..parts import parts_of, untiled
from ..rules import Step, run_steps
from ..spatial import PointGrid, SortedIndex
from ..text.grouplabels import (
    group_categories,
    label_bar_groups,
    unlabelled_categories,
    unlabelled_groups,
)
from . import (
    find_bars,
    find_baseline_areas,
    find_boxes,
    find_confidence_bands,
    find_line_series,
    find_plain_violins,
    find_price_days,
    find_ridges,
    find_stacked_areas,
    find_stems,
    find_violins,
)
from .line_legend import legend_for_lines
from .lines import slope_lines
from .reflines import reference_lines
from .strokemarks import censor_ticks, rug_ticks, short_strokes, tick_symbols

# a graph's line series and the names its legend gives them ({series number: name})
LineSet = tuple[GraphOut, list[LineSeries], dict[int, str]]

if TYPE_CHECKING:
    from ..page import Page

Across = Literal["cx", "cy"]     # (the coordinate across a bar: x of an upright one)


_ON_BAR_FRAC = 0.3  # a shape on a bar: centred within 30% of its width


class _BarsAcross:
    """Bars sorted by their middle across (x for upright bars, y for
    horizontal ones), so that a shape looks only at those it may be
    centred on (_on_bar: within 30% of a bar's width) - every shape against
    every bar took ten minutes on gopinath2014mutations-004's 9 000 bars."""

    def __init__(self, bars: list[Symbol]) -> None:
        self.sides: list[tuple[Across, SortedIndex[Symbol], float]] = []
        for horizontal in (False, True):
            j: Across = "cy" if horizontal else "cx"
            # (the key used at once, while j is this side's)
            mine = SortedIndex([b for b in bars if bool(b.get("horizontal")) == horizontal],
                               key=lambda b: b[j])
            if mine:
                reach = _ON_BAR_FRAC * max(b["size"] for b in mine.items)
                self.sides.append((j, mine, reach))

    def near(self, s: Symbol) -> Iterator[Symbol]:
        for j, mine, reach in self.sides:
            yield from mine.between(s[j] - reach, s[j] + reach)


_ON_BAR_PT = 0.5  # between its foot and end within 0.5 pt


def _on_bar(s: Symbol, b: Symbol) -> bool:
    """Is shape s centred on bar b (its middle across the bar within 30%
    of the bar's width, along it between its foot and its end)?  For a
    horizontal bar, across is y (2020.01.30.927558.full-026: a short bar's
    outline, as tall as long, taken for a square)."""
    j: Across
    k: Across
    j, k = ("cy", "cx") if b.get("horizontal") else ("cx", "cy")
    end, foot = b[k], b.get("base", b[k])
    return abs(s[j] - b[j]) <= _ON_BAR_FRAC * b["size"] and \
        min(end, foot) - _ON_BAR_PT <= s[k] <= max(end, foot) + _ON_BAR_PT


_TICK_ROW_FRAC = 0.5      # a tick centred on its row within half the row's thickness
_TICK_LEN_LO = 0.8        # and 0.8 to 2.5 times as long as the row is thick
_TICK_LEN_HI = 2.5
_TICKS_MIN = 3            # three or more of them in the graph


def _row_ticks(g: GraphOut, bars: list[Symbol], paths: list[Path]) -> list[Symbol]:
    """Short upright strokes across the rows of horizontal bars, in another
    colour: values marked along each row, one point each at the stroke
    (x its value, y the row's category) - workload-icse-2023-007's black
    marks, the influence under each workload, over the red and green
    ranges.  Strokes 0.8 to 2.5 times as long as the bars are thick,
    centred on a bar's row (within half its thickness) and inside the
    plot, not from its foot to its top (grid lines); three or more."""
    hbars = [b for b in bars if b.get("horizontal")]
    if not hbars:
        return []
    x0, y0, x1, y1 = g["rect"]
    colours = {tuple(b["rgb"] or ()) for b in hbars}
    rows = sorted({(round(b["cy"], 2), b["size"]) for b in hbars})
    ys = [r[0] for r in rows]
    out: list[Symbol] = []
    for p in paths:
        if not p.stroke or p.fill or tuple(p.stroke_rgb or ()) in colours:
            continue
        for sp in p.subpaths:
            seg = single_line(sp)
            if seg is None:
                continue
            a, b = seg
            if abs(a[0] - b[0]) > 0.01 or not x0 <= a[0] <= x1:
                continue
            mid, ln = (a[1] + b[1]) / 2, abs(a[1] - b[1])
            # (a stroke from the plot's foot to its top is a grid line:
            # phd-thesis-048's one-row facet panels, as high as their bar)
            if min(a[1], b[1]) <= y0 + _ON_BAR_PT and max(a[1], b[1]) >= y1 - _ON_BAR_PT:
                continue
            k = bisect.bisect_left(ys, mid)
            for cy, th in rows[max(0, k - 1):k + 1]:
                if abs(mid - cy) <= _TICK_ROW_FRAC * th and _TICK_LEN_LO * th <= ln <= _TICK_LEN_HI * th:
                    out.append({"shape": "tick", "cx": a[0], "cy": cy, "size": ln, "filled": True,
                                "rgb": p.stroke_rgb, "idx": p.idx})
                    break
    return out if len(out) >= _TICKS_MIN else []


def _bar_outline(s: Symbol, b: Symbol) -> bool:
    """Is square s the outline of bar b - its box the bar's (within
    0.5 pt), whatever step drew it?  heuristics-improve-precision-
    erroneous-010's segment 16.6 pt tall on a bar 17 pt wide: pgfplots
    fills all the bars of a series in one path, then strokes each, four
    steps after."""
    if "base" not in b:
        return False
    if b.get("horizontal"):
        # (and of a horizontal bar: phd-thesis-048's bars of 344 and 412,
        # 4.3 pt long, 4.7 thick)
        return abs(s["cy"] - b["cy"]) <= _ON_BAR_PT and abs(s.get("h", s["size"]) - b["size"]) <= _ON_BAR_PT and \
            abs(s["cx"] - (b["cx"] + b["base"]) / 2) <= _ON_BAR_PT
    return abs(s["cx"] - b["cx"]) <= _ON_BAR_PT and abs(s["size"] - b["size"]) <= _ON_BAR_PT and \
        abs(s["cy"] - (b["cy"] + b["base"]) / 2) <= _ON_BAR_PT


_OUTSIDE_CROWD = 100  # markers outside a box are its own unless 100 or more
_IN_BOX_PT = 0.5      # a mark in a box (violin, box plot): within 0.5 pt
_BARS_OVER = 3        # bars outnumber other squares 3 to 1
_STEM_ON_LINE_PT = 0.5  # a stem at a line's vertex (within 0.5 pt) is its error bar
_LONE_MARKS = 2        # a mark or two among lines is a note on them
_PILED_SIZES = 3       # markers piled on one spot: middles within 3 marker sizes
_LONE_MARKS_LINES = 3  # (among three lines or more of other colours)
_ON_LINE_PT = 0.5      # a cross on a line: its middle within 0.5 pt of it
_TWIN_BARS_MIN = 3    # 3 bars or more under line series
_OUTLINE_WIDTH = 0.2  # a bar's outline as wide within 20%


_NEAR_PLOT_FRAC = 0.1  # paths near a plot: within a tenth of its size
_NEAR_PLOT_PT = 5.0    # and 5 pt


class _Assembly:
    """What the steps share for one page: the graphs, the symbols (extended
    in place), the paths and texts, each graph's markers, the bars found
    (asked for up to three times), the paths near each plot, and the line
    series named so far."""

    def __init__(self, graphs: list[GraphOut], symbols: list[Symbol], paths: list[Path], texts: list[Text],
                 reportable: Callable[..., Any] | None, page: Page) -> None:
        self.graphs, self.symbols, self.paths, self.texts, self.page = graphs, symbols, paths, texts, page
        self.line_names = {}
        self._squares: list[Symbol] | None = None    # (squares(): made when first asked for)
        self.line_sets: list[LineSet] = []            # the line series of each graph and their names
        self.sym_of: dict[tuple[int, int], list[Symbol]] = {}  # the symbols of each line
        self.owner = {}
        outside = {}
        locate = graph_locator(graphs, page=page)
        for s in symbols:
            if s["shape"] != "rectangle" or s.get("marker"):
                d, g = locate(s)
                if reportable is not None and not reportable(s, g, d):
                    continue
                (outside if d > 0 else self.owner).setdefault(id(g), []).append(s)
        # markers outside a graph's box are its own unless they crowd there
        # (100 or more, over twice as many as inside): a drawing beside the
        # plot (the networks above 2204.07073-010's bars), reported, but no
        # reason to leave out the bars inside
        for gid, outs in outside.items():
            if len(outs) < _OUTSIDE_CROWD or len(outs) <= 2 * len(self.owner.get(gid, ())):
                self.owner.setdefault(gid, []).extend(outs)
        self.plain = untiled(paths, page)
        self.found = {}               # id(graph) -> its bars
        # (the stacked-area, violin and box finders see only the paths near
        # each plot: they read pieces inside it, within a point or 1% of its
        # size, and no.ntnu_inspera_146721987_149459097-060's ten scatter plots
        # of 117 000 dots each read every dot ten times - 12 s)
        # (each path's box kept as four numbers of one array, beside the
        # list of the paths: a (path, box) tuple per path took about 220
        # bytes, 66 MB on 2305.15675v1-015's 306 000 paths, held through
        # the chart rules where that page peaks - claude/refactor-2026-12-08b.md)
        self.near_paths: list[Path] = []
        self.near_boxes = array("d")
        for p in paths:
            sps = p.subpaths
            if len(sps) == 1:
                self.near_paths.append(p)
                self.near_boxes.extend(subpath_bbox(sps[0]))
            elif sps:
                bs = [subpath_bbox(sp) for sp in sps]
                self.near_paths.append(p)
                self.near_boxes.extend((min(b[0] for b in bs), min(b[1] for b in bs),
                                        max(b[2] for b in bs), max(b[3] for b in bs)))

    def squares(self) -> list[Symbol]:
        """The page's square and rectangle symbols (made once)."""
        if self._squares is None:
            self._squares = [s for s in self.symbols if s["shape"] in ("square", "rectangle")]
        return self._squares

    def bars_of(self, g: GraphOut) -> list[Symbol]:
        if id(g) not in self.found:
            self.found[id(g)] = [b for b in find_bars(g, self.plain) if graph_for_symbol(self.graphs, b, page=self.page)[1] is g]
        return [b.copy() for b in self.found[id(g)]]

    def paths_near(self, g: GraphOut) -> list[Path]:
        x0, y0, x1, y1 = g["rect"]
        m = _NEAR_PLOT_FRAC * max(x1 - x0, y1 - y0) + _NEAR_PLOT_PT
        lx, hx, ly, hy = x0 - m, x1 + m, y0 - m, y1 + m
        a = self.near_boxes
        return [p for k, p in enumerate(self.near_paths)
                if a[4 * k] <= hx and a[4 * k + 2] >= lx and a[4 * k + 1] <= hy and a[4 * k + 3] >= ly]

    def line_series(self, g: GraphOut) -> list[LineSeries]:
        """The graph's data lines (charts.lines.find_line_series), less
        those inside the plot of a graph found within it (an inset), and
        never of a heat map's tiles (2510.06844v1-047: cells of one colour
        down a column chained into "dashed lines")."""
        x0, y0, x1, y1 = g["rect"]
        insets = [h["rect"] for h in self.graphs if h is not g and
                  x0 <= h["rect"][0] and h["rect"][2] <= x1 and y0 <= h["rect"][1] and h["rect"][3] <= y1 and
                  rect_area(h["rect"]) < rect_area(g["rect"])]
        tiles = parts_of(self.page).tile_paths
        paths = [p for p in self.paths if p.idx not in tiles] if tiles else self.paths
        return find_line_series(g, paths, insets)

    def stems_of(self, g: GraphOut, marks: list[Symbol] | tuple[Symbol, ...]) -> tuple[list[Symbol], set[int]]:
        stems, dots = find_stems(g, self.paths, marks)
        return [s for s in stems if graph_for_symbol(self.graphs, s, page=self.page)[1] is g], dots

    def drop(self, gone: set[int]) -> None:
        """Take the symbols whose ids are in `gone` out (in place)."""
        self.symbols[:] = [s for s in self.symbols if id(s) not in gone]
        self._squares = None


class _Chart:
    """One graph as the steps see it: its markers (a step may clear them),
    its bars once asked for, and the paths near its plot."""

    def __init__(self, a: _Assembly, g: GraphOut) -> None:
        self.g = g
        self.marks = a.owner.get(id(g), [])
        self.bars: list[Symbol] | None = None
        self.near = a.paths_near(g)
        self.series: list[LineSeries] = []      # its line series (the line_chart step)
        self.bands: list[list[Symbol]] = []     # its confidence bands' points


def _found_points(a: _Assembly, c: _Chart, found: list[Symbol]) -> bool:
    """Take the points a chart finder found that lie in this graph; whether
    there were any (ridgelines, stacked areas: whatever marks there are)."""
    if not found:
        return False
    a.symbols += [s for s in found if graph_for_symbol(a.graphs, s, page=a.page)[1] is c.g]
    return True


def _timeline_events(a: _Assembly, c: _Chart) -> bool:
    """An event timeline (graphs.timeline): one point per dated tick, its
    x the date as a decimal year, its series the event's name, instead of
    any marks there (the line's arrowhead)."""
    events = c.g.get("timeline")
    if not events:
        return False
    a.drop({id(s) for s in c.marks})
    c.marks = []
    for x, y, year, name, idx, rgb in events:
        a.symbols.append({"shape": "tick", "cx": x, "cy": y, "size": 0.0, "filled": False, "rgb": rgb,
                          "idx": idx, "x_value": year, "series_name": name})
    return True


def _ridgelines(a: _Assembly, c: _Chart) -> bool:
    """A ridgeline plot: each ridge's corners, its category and height
    over its baseline (charts.ridges), whatever marks there are."""
    return _found_points(a, c, find_ridges(c.g, c.near))


def _price_days(a: _Assembly, c: _Chart) -> bool:
    """A candlestick or OHLC chart: each day's prices (charts.finance),
    instead of the square "markers" short bodies made; other markers stay."""
    # (not in a heat map: its tiles with lines through them -
    # Energy-Efficient_GPU_AllocFreqMan-008)
    if any(s["shape"] == "tile" for s in c.marks):
        return False
    days, bodies = find_price_days(c.g, c.near)
    if not days:
        return False

    def on_body(s: Symbol) -> bool:
        return any(r[0] - _IN_BOX_PT <= s["cx"] <= r[2] + _IN_BOX_PT and r[1] - _IN_BOX_PT <= s["cy"] <= r[3] + _IN_BOX_PT
                   for r in bodies)
    a.drop({id(s) for s in c.marks if s["shape"] in ("square", "rectangle") and on_body(s)})
    a.symbols += [s for s in days if graph_for_symbol(a.graphs, s, page=a.page)[1] is c.g]
    return True


def _stacked_areas(a: _Assembly, c: _Chart) -> bool:
    """A stacked area chart: the bands' tops, whatever marks there are
    (economies-open-intelligence-005's legend circles stay keys)."""
    return _found_points(a, c, find_stacked_areas(c.g, c.near))


def _confidence_bands(a: _Assembly, c: _Chart) -> bool:
    """Confidence bands round lines (or among markers): the two edges of
    each lone filled band, reported beside the graph's other points, named
    once the lines are (_name_bands).  Never finishes a graph.  Not round
    violins drawn with a bar along each (find_plain_violins: matplotlib's
    lying violins read as bands)."""
    if find_plain_violins(c.g, c.near):
        return False
    for _p, pts in find_confidence_bands(c.g, c.near):
        mine = [s for s in pts if graph_for_symbol(a.graphs, s, page=a.page)[1] is c.g]
        if mine:
            a.symbols += mine
            c.bands.append(mine)
    return False


def _baseline_areas(a: _Assembly, c: _Chart) -> bool:
    """Filled areas on one baseline drawn over one another (charts.areas.
    find_baseline_areas): each top's vertices, reported beside the graph's
    other points (Bach-PhD-132's markers).  Never finishes a graph."""
    mine = [s for s in find_baseline_areas(c.g, c.near) if graph_for_symbol(a.graphs, s, page=a.page)[1] is c.g]
    a.symbols += mine
    return False


def _name_bands(a: _Assembly, c: _Chart) -> None:
    """A confidence band takes the legend name of the line of its colour in
    its graph (the band is that line's: mpl-bands); a grey band, the name
    of the one named line inside it (schumpeter-001's grey ribbons round
    ggplot2's coloured curves)."""
    lines = [s for s in a.symbols if s["shape"] == "line" and id(s) in a.line_names and
             graph_for_symbol(a.graphs, s, page=a.page)[1] is c.g] if c.bands else []
    for pts in c.bands:
        rgb = pts[0]["rgb"]
        names = {a.line_names[id(s)] for s in lines if s["rgb"] == rgb}
        if not names and rgb is not None and max(rgb) - min(rgb) <= _GREY_SPREAD:
            by_name: dict[str, list[Point]] = {}
            for s in lines:
                by_name.setdefault(a.line_names[id(s)], []).append((s["cx"], s["cy"]))
            names = {nm for nm, q in by_name.items()
                     if _in_band({"points": q, "rgb": rgb, "idx": -1, "pts": q, "style": ("solid", 1.0)}, [pts])}
        if len(names) == 1:
            name = names.pop()
            for s in pts:
                a.line_names[id(s)] = name


def _violins(a: _Assembly, c: _Chart) -> bool:
    """Violin plots with inner boxes: five points each, instead of the marks
    their strokes made; failing those, violins drawn as a body, a bar and
    marks across it (charts.boxes.find_plain_violins), upright or lying."""
    violins = find_violins(c.g, c.near) or find_plain_violins(c.g, c.near)
    if not violins:
        return False
    a.drop({id(s) for s in c.marks if any(
        r[0] - _IN_BOX_PT <= s["cx"] <= r[2] + _IN_BOX_PT and r[1] - _IN_BOX_PT <= s["cy"] <= r[3] + _IN_BOX_PT
        for r, _ in violins)})
    for _, pts in violins:
        a.symbols += pts
    return True


def _box_plots(a: _Assembly, c: _Chart) -> bool:
    """A box plot: its boxes, instead of the square / rectangle "markers"
    their rectangles made; other markers (outliers) stay."""
    boxes = find_boxes(c.g, c.near)
    if not boxes:
        return False

    def in_box(s: Symbol) -> bool:
        return s["shape"] in ("square", "rectangle") and any(
            r[0] - _IN_BOX_PT <= s["cx"] <= r[2] + _IN_BOX_PT and r[1] - _IN_BOX_PT <= s["cy"] <= r[3] + _IN_BOX_PT
            for r, _ in boxes)
    a.drop({id(s) for s in c.marks if in_box(s)})
    for _, pts in boxes:
        a.symbols += pts
    return True


def _stem_dots(a: _Assembly, c: _Chart) -> bool:
    """The only marks are the dots of stems of no height (a stem plot,
    jordan-teh-026): the stems are the data, unless there are bars."""
    if not (c.marks and all(s["shape"] == "circle" and s["size"] <= 1.0 for s in c.marks)):
        return False
    stems, dots = a.stems_of(c.g, c.marks)
    if stems and len(dots) == len(c.marks) and not a.bars_of(c.g):
        a.symbols[:] = [s for s in a.symbols if id(s) not in dots]
        a.symbols += stems
        return True
    return False


def _short_bars(a: _Assembly, c: _Chart) -> bool:
    """Short bars taken for square (or rectangle, cross, plus) markers are
    bars, when the bars are most of the shapes (and so are the thin
    segments of stacked bars taken for dash markers:
    Memory_systems_cacheDRAMdisk-051): the graph's marks are cleared.
    Never finishes a graph."""
    marks, g = c.marks, c.g
    if not marks:
        # (squares drawn by a bar's own path, its box, not counted among
        # the marks - too big for markers until a legend key of their look
        # lets them in: phd-thesis-048's short grey bars, as grey keys)
        x0, y0, x1, y1 = g["rect"]
        inside = [s for s in a.squares() if x0 <= s["cx"] <= x1 and y0 <= s["cy"] <= y1]
        if inside:
            by_path: dict[int, list[Symbol]] = {}
            for b in a.bars_of(g):
                by_path.setdefault(b["idx"], []).append(b)
            gone = {id(s) for s in inside if any(_bar_outline(s, b) for b in by_path.get(s["idx"], ()))}
            if gone:
                a.drop(gone)
        return False
    if not all(s["shape"] in ("square", "rectangle", "cross", "plus") for s in marks):
        return False
    bars = c.bars = a.bars_of(g)
    bar_paths = {b["idx"] for b in bars}
    # (by place too: a square of a bar's fill and outline may carry the
    # outline's path - VaskeBeaman2006-Lessonslearned-003's bars of 1, as
    # tall as wide, the outline drawn right after the fill)
    # (a cross on a bar no longer than it is its error bar over the bar's
    # edge: a bar of almost nothing with its error bar,
    # 2020.01.30.927558.full-023; not plus markers on bar tops)
    # (bars by drawing step: 460-201's 150 000 marks against every bar)
    by_idx = {}
    for b in bars:
        by_idx.setdefault(b["idx"], []).append(b)
    across = _BarsAcross(bars)
    short = [s for s in marks if (s["shape"] in ("square", "rectangle") and (
        s["idx"] in bar_paths or any(_on_bar(s, b) for d in (-1, 1)
                                     for b in by_idx.get(s["idx"] + d, ())) or
        any(_bar_outline(s, b) for b in across.near(s)))) or
             (s["shape"] in ("cross", "plus") and any(
                 _on_bar(s, b) and abs(b["cy" if not b.get("horizontal") else "cx"] -
                                       b.get("base", 0.0)) <= s["size"] for b in across.near(s)))]
    # (squares outside the plot in the bars' colours are their legend's
    # keys, and count for nothing: 2408.10327v1-008's charts each name
    # every bar by a legend of as many keys)
    colours = {b["rgb"] for b in bars}
    x0, y0, x1, y1 = g["rect"]
    short_ids = {id(t) for t in short}
    keys = [s for s in marks if s["shape"] in ("square", "rectangle") and s.get("rgb") in colours
            and id(s) not in short_ids and
            not (x0 <= s["cx"] <= x1 and y0 <= s["cy"] <= y1)]
    if bars and (len(short) == len(marks) or
                 len(bars) >= _BARS_OVER * (len(marks) - len(short) - len(keys))):
        # (and a square drawn by a bar's own path is that bar, if it was not
        # counted among the marks: 2408.10327v1-008's bars of 14 and 22, as
        # tall as wide)
        a.drop(short_ids | {
            id(s) for s in a.symbols if s["shape"] in ("square", "rectangle") and s["idx"] in bar_paths
            and graph_for_symbol(a.graphs, s, page=a.page)[1] is g})
        c.marks = []
    return False


def _marks_outside(a: _Assembly, c: _Chart) -> bool:
    """Markers all outside the plot are its legend's keys, or a drawing
    beside it, and leave its bars or lines to be read
    (s41586-025-09215-4-005's panels b and c, a '+' on each line sample of
    the legend over the plot): the graph's marks are cleared.  Never
    finishes a graph."""
    x0, y0, x1, y1 = c.g["rect"]
    if c.marks and not any(x0 <= m["cx"] <= x1 and y0 <= m["cy"] <= y1 for m in c.marks):
        c.marks = []
    return False


def _marker_chart(a: _Assembly, c: _Chart) -> bool:
    """A graph with markers: they are its points.  Bars under the series of
    a graph with a scale on each side are reported too, named dashed
    reference lines are added, and the lines are the data too where the
    markers are piled on one spot or are a note or two on lines of other
    colours."""
    marks, g = c.marks, c.g
    if not marks:
        return False
    # bars under line-and-marker series in a graph with a scale on each
    # side (Seongmin-PhD-036: R barplot()s with points() and lines() of
    # ratios over them): three or more bars standing on the baseline are
    # reported too, and squares that are short bars (by path, or the
    # outline drawn next to the fill) are no markers
    # (only in a graph with a scale on each side: elsewhere square markers
    # and background grids pass for bars)
    if "y2" in g or "x2" in g:
        c.bars = a.bars_of(g) if c.bars is None else c.bars
    if ("y2" in g or "x2" in g) and c.bars is not None and len(c.bars) >= _TWIN_BARS_MIN:
        bars = c.bars
        bar_paths = {b["idx"] for b in bars}
        a.drop({id(s) for s in marks if s["shape"] in ("square", "rectangle") and (
            s["idx"] in bar_paths or any(
                abs(s["idx"] - b["idx"]) == 1 and _on_bar(s, b) for b in bars))})
        a.symbols += bars
        label_bar_groups(g, bars, a.texts)
        group_categories(g, bars)
        unlabelled_groups(g, bars)
        unlabelled_categories(g, bars)
    # dashed lines across the plot named by the legend: reference levels
    # beside the marker series (agentic-compiler-auto-tuning-reinforcement-
    # learning-008's GRPO baselines)
    _add_reference_lines(g, a.paths, a.texts, a.line_names, a.symbols)
    if c.bands:
        # a line inside a confidence band among the markers is the fitted
        # line the band surrounds (mpl-band-scatter: seaborn's regplot)
        # (not a line joining the markers: 2604.19400v1-015's lines through
        # their markers, inside bands of min and max)
        fitted = [ln for ln in a.line_series(g) if _in_band(ln, c.bands) and not _joins(ln, marks)]
        if fitted:
            _add_line_points(g, fitted, a.paths, a.texts, a.line_sets, a.sym_of, a.line_names, a.symbols, a.graphs,
                             page=a.page)
    if len(marks) > _LONE_MARKS:
        # markers all piled on one spot (their middles within three marker
        # sizes) mark where the curves start - HSPICE's symbol for each
        # waveform at 0, 0 (640000.640010-007, eleven of them) - and the
        # lines are the data too (both reported)
        size = max(m["size"] for m in marks)
        xs, ys = [m["cx"] for m in marks], [m["cy"] for m in marks]
        if max(max(xs) - min(xs), max(ys) - min(ys)) <= _PILED_SIZES * size:
            # (less the markers' own outlines drawn as open strokes, within
            # the pile and a marker size round it)
            px0, py0, px1, py1 = min(xs) - size, min(ys) - size, max(xs) + size, max(ys) + size
            series = [ln for ln in a.line_series(g)
                      if not all(px0 <= q[0] <= px1 and py0 <= q[1] <= py1 for q in ln["points"])]
            if len(series) >= _LONE_MARKS_LINES:
                _add_line_points(g, series, a.paths, a.texts, a.line_sets, a.sym_of, a.line_names, a.symbols, a.graphs,
                                 page=a.page)
                return True
        # in a panel of a facet grid, lines that the grid's legend names by
        # line samples and that join no markers are series of their own
        # beside the markers, as in the grid's line panels (FSE21-010's
        # estimators, red and teal lines over the campaigns' crosses and
        # dots; a line through markers is theirs, and its markers the
        # points; elsewhere a named curve among markers is a fitted model)
        every = a.line_series(g) if "facet" in g else []
        if every:
            own = [ln for ln in every if not _joins(ln, marks)]
            named = legend_for_lines(own, a.paths, a.texts, g["rect"], page=a.page, labelled=_reach_box(g, a.graphs), grid="facet" in g) \
                if own else {}
            if named:
                _add_line_points(g, [own[i] for i in sorted(named)], a.paths, a.texts, a.line_sets, a.sym_of,
                                 a.line_names, a.symbols, a.graphs, page=a.page)
        return True
    # a mark or two among many lines of other colours is a note on them
    # (J41-010's survival curves: a black dot where the overall curve
    # crosses 0.5); the lines are the data too
    every = a.line_series(g)
    # (crosses and pluses on the lines of their colour are the lines'
    # own pieces crossing: dropped, and those lines are the data -
    # cbook1_2-1507's lower graph, a solid and a dashed line crossing)
    crossings = [m for m in marks if m["shape"] in ("cross", "plus") and any(
        ln["rgb"] == m.get("rgb") and polyline_distance((m["cx"], m["cy"]), ln["points"]) <= _ON_LINE_PT
        for ln in every)]
    if crossings and len(crossings) == len(marks):
        a.drop({id(m) for m in crossings})
        series = [ln for ln in every if not _in_band(ln, c.bands)]
        _add_line_points(g, series, a.paths, a.texts, a.line_sets, a.sym_of, a.line_names, a.symbols, a.graphs, page=a.page)
        return True
    series = [ln for ln in every if ln["rgb"] not in {s.get("rgb") for s in marks} and
              not _in_band(ln, c.bands)]
    if len(series) >= _LONE_MARKS_LINES:
        _add_line_points(g, series, a.paths, a.texts, a.line_sets, a.sym_of, a.line_names, a.symbols, a.graphs, page=a.page)
    return True


_JOIN_SHARE = 0.8      # a line joining markers: 80% of its vertices on one
_JOIN_PT = 0.25        # (a marker's middle within 0.25 pt: drawn there)


def _joins(ln: LineSeries, marks: list[Symbol]) -> bool:
    """Whether 80% of a line's vertices or more are the middles of markers
    (it joins them: the markers are the points) - not a curve through a
    dense cloud of dots, whose vertices few dots fall on so exactly
    (monotonicity-025's lowess curves)."""
    if not marks:
        return False
    grid = PointGrid(1.0)
    for m in marks:
        grid.add(m, m["cx"], m["cy"])
    join = max(_JOIN_PT, PRODUCER.tolerance_pt)       # (the producer's own: context.PRODUCER)
    on = sum(1 for x, y in ln["points"] if any(
        math.hypot(m["cx"] - x, m["cy"] - y) <= join for m in grid.near(x, y)))
    return on >= _JOIN_SHARE * len(ln["points"])


_GREY_SPREAD = 0.02    # a grey band: its red, green and blue within 0.02
_OUTLINE_PT = 0.05     # a band's outline: its vertices on its edges within 0.05 pt
_IN_BAND_SHARE = 0.8   # a band's line: 80% of its vertices within the band
_IN_BAND_PT = 0.5      # (within 0.5 pt of its edges)


def _in_band(ln: LineSeries, bands: list[list[Symbol]]) -> bool:
    """Whether a line runs inside a confidence band of its colour (or a
    grey one): 80% of its vertices (3 or more) over the band's x positions
    and between its edges there (interpolated)."""
    pts = ln["points"]
    if len(pts) < 3 or any(ln["idx"] == b[0]["idx"] or ln.get("last") == b[0]["idx"] for b in bands):
        return False                       # (traced from a band's own outline)
    for band in bands:
        rgb = band[0]["rgb"]
        # (of the line's colour, or grey: Stata's and ggplot2's grey bands
        # round coloured curves - monotonicity-025)
        if rgb != ln["rgb"] and not (rgb is not None and max(rgb) - min(rgb) <= _GREY_SPREAD):
            continue
        up = sorted((s["cx"], s["cy"]) for s in band if s["shape"] == "band-upper")
        lo = sorted((s["cx"], s["cy"]) for s in band if s["shape"] == "band-lower")
        xs = [q[0] for q in up]

        def at(edge: list[Point], x: float, xs: list[float] = xs) -> float:
            k = min(max(bisect.bisect_left(xs, x), 1), len(xs) - 1)
            (xa, ya), (xb, yb) = edge[k - 1], edge[k]
            return ya if xb == xa else ya + (yb - ya) * (x - xa) / (xb - xa)
        over = [(x, y) for x, y in pts if xs[0] - _IN_BAND_PT <= x <= xs[-1] + _IN_BAND_PT]
        inside = [(x, y) for x, y in over if at(lo, x) - _IN_BAND_PT <= y <= at(up, x) + _IN_BAND_PT]
        # (not the band's own outline, stroked over it: on its edges -
        # wp_21_1036-019's grey ribbon)
        edge = sum(1 for x, y in inside if min(abs(y - at(lo, x)), abs(y - at(up, x))) <= _OUTLINE_PT)
        if len(inside) >= _IN_BAND_SHARE * len(pts) and edge < _IN_BAND_SHARE * len(inside):
            return True
    return False


_HEAT_PLOT_FRAC = 0.5  # a heat map's tiles over half the plot: no bar chart (2510.06844v1-047)


def _bar_chart(a: _Assembly, c: _Chart) -> bool:
    """A graph without markers whose bars are found: the bars (with the
    tick marks across rows of horizontal bars), less rectangles that are
    short bars' outlines; a second row of x labels names groups of bars."""
    g = c.g
    bars = a.bars_of(g) if c.bars is None else c.bars
    # (no bars in a heat map, its tiles over half the plot: a facet strip's
    # box against its side - 2510.06844v1-047's "AngularJS" strip by the
    # Kaiaulu panel; rectangles found there still finish the graph, no
    # line read from the cells' frames - rationality-handbook-244)
    if bars and any(overlap_area(b, g["rect"]) > _HEAT_PLOT_FRAC * rect_area(g["rect"])
                    for b in parts_of(a.page).tile_boxes):
        return True
    a.symbols += bars
    a.symbols += _row_ticks(g, bars, a.paths)
    if not bars:
        return False
    # (rectangles that are short bars' outlines, centred on a bar and as
    # wide, go: 2020.01.30.927558.full-048)
    across = _BarsAcross(bars)
    outl = {id(s) for s in a.symbols if s["shape"] == "rectangle" and not s.get("marker") and
            any(abs(s["size"] - b["size"]) <= _OUTLINE_WIDTH * b["size"] and _on_bar(s, b) for b in across.near(s))}
    if outl:
        a.drop(outl)
    # a second row of x labels naming groups of bars; categories that each
    # stand for a set of groups
    label_bar_groups(g, bars, a.texts)
    group_categories(g, bars)
    unlabelled_groups(g, bars)
    unlabelled_categories(g, bars)
    _line_over_bars(a, c, bars)
    return True


def _line_over_bars(a: _Assembly, c: _Chart, bars: list[Symbol]) -> None:
    """A line drawn over bars, read against the second scale (2607.25333v1-
    009: a histogram with its cumulative percentage drawn as an orange line,
    the right scale's labels orange): the line series of a colour that no
    bar has and that the second scale's labels are drawn in."""
    g = c.g
    if "y2" not in g:
        return
    cols = {tuple(round(v, 3) for v in rgb) for _, tx in g["y2"].get("labels", ()) if (rgb := label_rgb(tx))}
    barcols = {tuple(round(v, 3) for v in rgb) for b in bars if (rgb := b.get("rgb"))}
    series = [ln for ln in a.line_series(g)
              if (rgb := ln["rgb"]) is not None and
              tuple(round(v, 3) for v in rgb) in cols - barcols - {(0.0, 0.0, 0.0)}]
    if series:
        c.series = series
        _add_line_points(g, series, a.paths, a.texts, a.line_sets, a.sym_of, a.line_names, a.symbols, a.graphs,
                         page=a.page)


def _stem_chart(a: _Assembly, c: _Chart) -> bool:
    """Stems from the baseline: the data (not upright strokes at the
    vertices of a line of their colour: its error bars -
    s41586-025-09215-4-005's panel c, the grey control line's bars reaching
    its x axis)."""
    g = c.g
    stems = a.stems_of(g, ())[0]
    c.series = a.line_series(g)
    if stems and c.series:
        at = {}
        for ln in c.series:
            # (a line of no colour, painted by a pattern, keys as none)
            at.setdefault(tuple(ln["rgb"] or ()), []).extend(q[0] for q in ln["points"])
        stems = [st for st in stems if not any(
            abs(st["cx"] - x) <= _STEM_ON_LINE_PT for x in at.get(tuple(st["rgb"] or ()), ()))]
    if not stems:
        return False
    a.symbols += stems
    return True


_SLOPE_NAME_EMS = 1.5   # a slope line's name within 1.5 font sizes past an end
_SLOPE_LEVEL_EMS = 0.5  # level with it within half a font size


def _name_slope_lines(g: GraphOut, series: list[LineSeries], texts: list[Text], sym_of: dict[tuple[int, int], list[Symbol]], line_names: dict[int, str]) -> None:
    """A slope chart's line takes the word just past either end (left of
    its left end, right of its right end), both ends saying the same when
    both have one: its name, for both its points (and no legend key)."""
    for k, ln in enumerate(series):
        (lx, ly), (rx, ry) = ln["points"][0], ln["points"][-1]
        found = set()
        for t in texts:
            words = (t.get("text") or "").strip()
            if not words or t.get("value") is not None:
                continue
            s = t.get("size") or 1.0
            b = t["bbox"]
            if (0 <= lx - b[2] <= _SLOPE_NAME_EMS * s and abs(t["center"][1] - ly) <= _SLOPE_LEVEL_EMS * s) or \
                    (0 <= b[0] - rx <= _SLOPE_NAME_EMS * s and abs(t["center"][1] - ry) <= _SLOPE_LEVEL_EMS * s):
                found.add(words)
        if len(found) == 1:
            name = found.pop()
            for sym in sym_of.get((id(g), k), ()):
                line_names[id(sym)] = name
                sym["series_name"] = name


def _line_chart(a: _Assembly, c: _Chart) -> bool:
    """The vertices of the graph's data lines, named by their legend, and
    its named reference lines; failing lines, the straight strokes from
    one category to another of a slope chart (charts.lines.slope_lines);
    and the ticks of a rug or event plot (strokemarks.rug_ticks)."""
    a.symbols += tick_symbols(rug_ticks(c.g, short_strokes(a.paths, c.g["rect"])))
    slopes = not c.series
    if slopes:
        c.series = slope_lines(c.g, a.paths)
    _add_line_points(c.g, c.series, a.paths, a.texts, a.line_sets, a.sym_of, a.line_names, a.symbols, a.graphs,
                     page=a.page)
    if slopes and c.series:
        _name_slope_lines(c.g, c.series, a.texts, a.sym_of, a.line_names)
    _add_reference_lines(c.g, a.paths, a.texts, a.line_names, a.symbols)
    return True


ChartStep = Step[Callable[[_Assembly, _Chart], bool]]
CHART_STEPS: list[ChartStep] = [Step(name, fn, fn.__doc__) for name, fn in (
    ("timeline_events", _timeline_events), ("ridgelines", _ridgelines), ("stacked_areas", _stacked_areas), ("confidence_bands", _confidence_bands), ("baseline_areas", _baseline_areas), ("violins", _violins), ("box_plots", _box_plots),
    ("price_days", _price_days),
    ("stem_dots", _stem_dots), ("short_bars", _short_bars), ("marks_outside", _marks_outside),
    ("marker_chart", _marker_chart), ("bar_chart", _bar_chart), ("stem_chart", _stem_chart),
    ("line_chart", _line_chart))]


def add_bars_and_lines(graphs: list[GraphOut], symbols: list[Symbol], paths: list[Path], texts: list[Text],
                       reportable: Callable[..., Any] | None = None, *, page: Page) -> dict[int, str]:
    """Graphs without marker symbols: report their bars (bar charts,
    histograms) or, failing that, the vertices of their data lines, so that
    such graphs still give their data.  Short bars that look like squares
    are bars too.  Each graph goes through CHART_STEPS in order until one
    finishes it.  Extends `symbols` in place; returns {id(line vertex
    symbol): series name from a line legend}.  Only shapes that could be
    reported as the graph's points count as its markers (`reportable`):
    the circles of a diagram in the other column of
    Statistical_Test_Coverage_for_Linux's pages 6 and 11, nearest to the
    page's only graph, hid its curve.  `--debug` reports the step that
    finished each graph."""
    a = _Assembly(graphs, symbols, paths, texts, reportable, page)
    done_by = {}
    for g in graphs:
        c = _Chart(a, g)

        def call(step: ChartStep, c: _Chart = c) -> bool:
            with changes(page, a.symbols, "chart step " + step.name):
                return step.run(a, c)

        def checked(where: str, n_before: int, g: GraphOut = g) -> None:
            # (the symbols the step added, and its graph)
            check_step(where, symbols=a.symbols[n_before:], described=[g])
        finished = run_steps(CHART_STEPS, call, where="chart step", before=lambda _st: len(a.symbols),
                             after=lambda _st, _n, done: done, check=checked)
        if finished is not None:
            done_by[finished.name] = done_by.get(finished.name, 0) + 1
        _name_bands(a, c)
    _share_line_names(a.line_sets, a.sym_of, a.line_names)
    if getattr(page, "debug", False) and done_by:
        print("[debug] page {} chart steps: {}".format(
            page.number, ", ".join(f"{st.name} {int(done_by[st.name])}" for st in CHART_STEPS
                                   if st.name in done_by)), file=sys.stderr)
    return a.line_names


def _add_reference_lines(g: GraphOut, paths: list[Path], texts: list[Text], line_names: dict[int, str], symbols: list[Symbol]) -> None:
    """Named dashed reference lines across graph g (charts.reflines): the
    two ends of each, as points of shape "line"."""
    for ref in reference_lines(g, paths, texts):
        for q in ref["points"]:
            sym: Symbol = {"shape": "line", "cx": q[0], "cy": q[1], "size": 0.0,
                           "filled": False, "rgb": ref["rgb"], "idx": ref["idx"]}
            if ref.get("clip"):
                sym["clip"] = ref["clip"]
            line_names[id(sym)] = ref["name"]
            symbols.append(sym)


def _reach_box(g: GraphOut, graphs: list[GraphOut]) -> Box:
    """Where a graph's legend is looked for from: the graph with its axis
    labels, or, for a panel of a facet grid, the whole grid with its
    labels (FSE21-010's legends under each lattice of 18 panels: the
    upper panels' legend 60 pt below their own boxes)."""
    f = g.get("facet")
    if f is None:
        return labelled_box(g)
    return union_box([labelled_box(h) for h in graphs if h.get("facet", {}).get("grid") == f["grid"]] or
                     [labelled_box(g)])


def _add_line_points(g: GraphOut, series: list[LineSeries], paths: list[Path], texts: list[Text], line_sets: list[LineSet], sym_of: dict[tuple[int, int], list[Symbol]], line_names: dict[int, str],
                     symbols: list[Symbol], graphs: list[GraphOut], *, page: Page) -> None:
    """A graph's line series named by its legend, their vertices added to
    `symbols` as points of shape "line", and the ticks across each line in
    its colour (censored times on a survival curve: strokemarks.censor_ticks)
    as points of shape "tick" in its series."""
    names = legend_for_lines(series, paths, texts, g["rect"], page=page, labelled=_reach_box(g, graphs), grid="facet" in g)
    line_sets.append((g, series, names))
    if page.observers:
        found(page, "line series", series=series, names=names, texts=texts, rect=g["rect"])
    strokes = short_strokes(paths, g["rect"]) if series else []
    for k, line in enumerate(series):
        ticks = tick_symbols(censor_ticks(line, strokes, g["rect"])) if strokes else []
        for tick in ticks:
            if line.get("clip"):
                tick["clip"] = line["clip"]
            if k in names:
                line_names[id(tick)] = names[k]
            sym_of.setdefault((id(g), k), []).append(tick)
            symbols.append(tick)
        for q in line["points"]:
            sym: Symbol = {"shape": "line", "cx": q[0], "cy": q[1], "size": 0.0,
                           "filled": False, "rgb": line["rgb"], "idx": line["idx"]}
            if line.get("clip"):
                # (a vertex clipped out of view stays with its graph)
                sym["clip"] = line["clip"]
            else:
                # (and a line drawn unclipped with the graph it was found
                # in: 0609184v2-003's inset curve, its last vertex 0.1 pt
                # past the inset's box, was put in the main graph)
                sym["clip"] = g["rect"]
            if k in names:
                line_names[id(sym)] = names[k]
            sym_of.setdefault((id(g), k), []).append(sym)
            symbols.append(sym)


def _share_line_names(line_sets: list[LineSet], sym_of: dict[tuple[int, int], list[Symbol]], line_names: dict[int, str]) -> None:
    """Panels of one lattice share a legend: a graph whose lines found no
    legend of their own takes the names that a graph it shares an axis
    with (directly or through others: the same x or y axis, borrowed)
    found for lines of the same style and colour, when each such style and
    colour has one name only (2020.01.30.927558.full-012: "True value" and
    "Slider value" beside the upper right panel name the lines of all
    four).  A graph that named some of its lines takes names for the
    rest, but no name one of its own lines already has (Liyanage_PhD-051:
    the legend between two panels gave the left one Good_Turing and the
    right one Laplace, each panel holding both lines)."""
    named = [(g, ser, nm) for g, ser, nm in line_sets if nm]
    if not named:
        return
    # graphs joined by shared axes
    groups = {id(g): {id(g)} for g, _s, _n in line_sets}
    gs = [g for g, _s, _n in line_sets]
    for i, g in enumerate(gs):
        for h in gs[i + 1:]:
            if g["x"] is h["x"] or g["y"] is h["y"]:
                u = groups[id(g)] | groups[id(h)]
                for k in u:
                    groups[k] = u
    for g, series, names in line_sets:
        if not series or len(names) >= len(series):
            continue
        keys = {}
        for h, ser, nm in named:
            if id(h) not in groups[id(g)]:
                continue
            for k, n in nm.items():
                keys.setdefault((ser[k]["style"][0], ser[k]["rgb"]), set()).add(n)
        own = set(names.values())
        for k, line in enumerate(series):
            if k in names:
                continue
            found = keys.get((line["style"][0], line["rgb"]))
            if found and len(found) == 1 and not found & own:
                for sym in sym_of.get((id(g), k), ()):
                    line_names[id(sym)] = next(iter(found))
