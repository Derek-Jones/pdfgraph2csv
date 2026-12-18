"""Assembling a page's charts: for each graph its bars, stacked areas,
violins, box plots, stems or line vertices, beside or instead of the
marker symbols found (the readers of this package, called graph by graph;
stages.charts runs add_bars_and_lines once per page, as a rule)."""

from __future__ import annotations

import bisect
import sys
from collections.abc import Iterator
from typing import TYPE_CHECKING, Any, Callable

from ..geometry import (
    overlap_area,
    polyline_distance,
    rect_area,
    single_line,
)
from ..graphs import graph_for_symbol
from ..model import (
    RGB,
    GraphOut,
    LineSeries,
    Path,
    Point,
    Symbol,
    Text,
    check_step,
    is_nominal,
    label_rgb,
)
from ..observe import changes
from ..parts import parts_of
from ..rules import Step, run_steps
from ..spatial import SortedIndex
from ..text.grouplabels import (
    divider_groups,
    group_categories,
    label_bar_groups,
    unlabelled_categories,
    unlabelled_groups,
)
from . import (
    find_baseline_areas,
    find_boxes,
    find_confidence_bands,
    find_plain_violins,
    find_price_days,
    find_ridges,
    find_stacked_areas,
    find_turned_ridges,
    find_violins,
)
from .arrows import find_arrows
from .assembly import Across, Assembly, Chart
from .beans import find_beans
from .letters import find_letter_values
from .line_legend import legend_for_lines
from .line_naming import (
    GREY_SPREAD,
    in_band,
    joins,
    legend_named_lines,
    mark_grid,
    swatch_keys,
    text_tagged_lines,
)
from .lines import lone_segment, slope_lines
from .reflines import reference_lines
from .strokemarks import rug_ticks, short_strokes, tick_symbols
from .violin_outlines import find_outline_violins

if TYPE_CHECKING:
    from ..page import Page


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


_IN_BOX_PT = 0.5      # a mark in a box (violin, box plot): within 0.5 pt
_BARS_OVER = 3        # bars outnumber other squares 3 to 1
_STEM_ON_LINE_PT = 0.5  # a stem at a line's vertex (within 0.5 pt) is its error bar
_LONE_MARKS = 2        # a mark or two among lines is a note on them
_PILED_SIZES = 3       # markers piled on one spot: middles within 3 marker sizes
_LONE_MARKS_LINES = 3  # (among three lines or more of other colours)
_ON_LINE_PT = 0.5      # a cross on a line: its middle within 0.5 pt of it
_TWIN_BARS_MIN = 3    # 3 bars or more under line series
_OUTLINE_WIDTH = 0.2  # a bar's outline as wide within 20%


def _found_points(a: Assembly, c: Chart, found: list[Symbol]) -> bool:
    """Take the points a chart finder found that lie in this graph; whether
    there were any (ridgelines, stacked areas: whatever marks there are)."""
    if not found:
        return False
    a.symbols += [s for s in found if graph_for_symbol(a.graphs, s, page=a.page)[1] is c.g]
    return True


def _timeline_events(a: Assembly, c: Chart) -> bool:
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


def _arrows(a: Assembly, c: Chart) -> bool:
    """An arrow chart: each arrow a point at its head with its tail
    (charts.arrows), instead of the marks there (the heads not taken for
    arrowheads)."""
    found = find_arrows(c.g, c.near)
    if not found:
        return False
    a.drop({id(s) for s in c.marks})
    c.marks = []
    # (named by a legend of line samples in the arrows' colours: its
    # "Less Concentrated" and "More Concentrated")
    by_rgb: dict[RGB | None, list[Symbol]] = {}
    for s in found:
        by_rgb.setdefault(s["rgb"], []).append(s)
    series: list[LineSeries] = [{"pts": pts, "points": pts, "rgb": rgb, "style": ("solid", 0.0), "idx": ss[0]["idx"]}
                                for rgb, ss in by_rgb.items()
                                for pts in [[(s["cx"], s["cy"]) for s in ss]]]
    names = legend_for_lines(series, a.paths, a.texts, c.g["rect"], page=a.page)
    for k, ln in enumerate(series):
        if k in names:
            for s in by_rgb[ln["rgb"]]:
                s["series_name"] = names[k]
    return _found_points(a, c, found)


def _beans(a: Assembly, c: Chart) -> bool:
    """A two-sided bean plot: its halves' outlines, lines and the line
    across it (charts.beans), whatever marks there are."""
    found = find_beans(c.g, c.near)
    if not found:
        return False
    a.drop({id(s) for s in c.marks})
    c.marks = []
    return _found_points(a, c, found)


def _ridgelines(a: Assembly, c: Chart) -> bool:
    """A ridgeline plot: each ridge's corners, its category and height
    over its baseline (charts.ridges), whatever marks there are; not
    where the shapes are boxes (diss_finalfinal-138's notched boxes, their
    notches wider than the boxes, read as ridges)."""
    found = find_ridges(c.g, c.near) or find_turned_ridges(c.g, c.near)
    if found and find_boxes(c.g, c.near):
        return False
    return _found_points(a, c, found)


def _price_days(a: Assembly, c: Chart) -> bool:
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


def _stacked_areas(a: Assembly, c: Chart) -> bool:
    """A stacked area chart: the bands' tops, whatever marks there are
    (economies-open-intelligence-005's legend circles stay keys), and the
    lines drawn over them (_lines_over_areas)."""
    found = find_stacked_areas(c.g, c.near)
    if not _found_points(a, c, found):
        return False
    _lines_over_areas(a, c, found)
    return True


_WHITE_MIN = 0.95   # a line whose every channel is 0.95 or more: white, the bands' edges


def _lines_over_areas(a: Assembly, c: Chart, areas: list[Symbol]) -> None:
    """Lines drawn over a stacked area chart in colours that no band has,
    nor white (the bands' edges), the colour the second scale is labelled
    in: data lines of their own, read on that scale (2604.20779v1-027: the mean and median share of code
    written by agents, dashed and dotted purple lines over three bands,
    read on the purple scale at the right)."""
    g = c.g
    if "y2" not in g:
        return
    # (in the colour of the second scale's labels: not an Excel chart's
    # drop lines, ssrn-1029383-026)
    inks = {tuple(round(v, 3) for v in rgb) for _, tx in g["y2"].get("labels", ()) if (rgb := label_rgb(tx))}
    cols = {tuple(round(v, 3) for v in rgb) for s in areas if (rgb := s.get("rgb"))}
    series = [ln for ln in a.line_series(g)
              if (rgb := ln["rgb"]) is not None and min(rgb) < _WHITE_MIN and
              (k := tuple(round(v, 3) for v in rgb)) not in cols and k in inks]
    if series:
        c.series = series
        a.add_line_points(c.g, series)


def _confidence_bands(a: Assembly, c: Chart) -> bool:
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


def _baseline_areas(a: Assembly, c: Chart) -> bool:
    """Filled areas on one baseline drawn over one another (charts.areas.
    find_baseline_areas): each top's vertices, reported beside the graph's
    other points (Bach-PhD-132's markers).  Never finishes a graph."""
    mine = [s for s in find_baseline_areas(c.g, c.near) if graph_for_symbol(a.graphs, s, page=a.page)[1] is c.g]
    a.symbols += mine
    return False


def _name_bands(a: Assembly, c: Chart) -> None:
    """A confidence band takes the legend name of the line of its colour in
    its graph (the band is that line's: mpl-bands); a grey band, the name
    of the one named line inside it (schumpeter-001's grey ribbons round
    ggplot2's coloured curves)."""
    lines = [s for s in a.symbols if s["shape"] == "line" and id(s) in a.line_names and
             graph_for_symbol(a.graphs, s, page=a.page)[1] is c.g] if c.bands else []
    for pts in c.bands:
        rgb = pts[0]["rgb"]
        names = {a.line_names[id(s)] for s in lines if s["rgb"] == rgb}
        if not names and rgb is not None and max(rgb) - min(rgb) <= GREY_SPREAD:
            by_name: dict[str, list[Point]] = {}
            for s in lines:
                by_name.setdefault(a.line_names[id(s)], []).append((s["cx"], s["cy"]))
            names = {nm for nm, q in by_name.items()
                     if in_band({"points": q, "rgb": rgb, "idx": -1, "pts": q, "style": ("solid", 1.0)}, [pts])}
        if len(names) == 1:
            name = names.pop()
            for s in pts:
                a.line_names[id(s)] = name


def _violins(a: Assembly, c: Chart) -> bool:
    """Violin plots with inner boxes: five points each, instead of the marks
    their strokes made; failing those, violins drawn as a body, a bar and
    marks across it (charts.boxes.find_plain_violins), upright or lying;
    failing those, violins drawn as outlines alone, their ends
    (charts.violin_outlines)."""
    violins = find_violins(c.g, c.near) or find_plain_violins(c.g, c.near)
    if not violins:
        # (outlines alone: the dots in them, their medians, stay points)
        outlines = find_outline_violins(c.g, c.near)
        for _, pts in outlines:
            a.symbols += pts
        if outlines:
            # (groups of violins parted by dotted lines, named under them)
            divider_groups(c.g, [s for _, pts in outlines for s in pts] + c.marks, a.paths, a.texts)
        return bool(outlines)
    a.drop({id(s) for s in c.marks if any(
        r[0] - _IN_BOX_PT <= s["cx"] <= r[2] + _IN_BOX_PT and r[1] - _IN_BOX_PT <= s["cy"] <= r[3] + _IN_BOX_PT
        for r, _ in violins)})
    for _, pts in violins:
        a.symbols += pts
    return True


def _letter_values(a: Assembly, c: Chart) -> bool:
    """A letter-value (boxen) plot: its boxes' ends and medians
    (charts.letters), instead of the rectangle "markers" they made; other
    markers (outliers) stay."""
    stacks = find_letter_values(c.g, c.near)
    if not stacks:
        return False

    def in_box(s: Symbol) -> bool:
        return s["shape"] in ("square", "rectangle") and any(
            r[0] - _IN_BOX_PT <= s["cx"] <= r[2] + _IN_BOX_PT and r[1] - _IN_BOX_PT <= s["cy"] for r, _ in stacks)
    a.drop({id(s) for s in c.marks if in_box(s)})
    for _, pts in stacks:
        a.symbols += pts
    return True


def _box_plots(a: Assembly, c: Chart) -> bool:
    """A box plot: its boxes, instead of the square / rectangle "markers"
    their rectangles made; other markers (outliers) stay."""
    boxes = find_boxes(c.g, c.near)
    if not boxes:
        return False

    def in_box(s: Symbol) -> bool:
        return s["shape"] in ("square", "rectangle") and any(
            r[0] - _IN_BOX_PT <= s["cx"] <= r[2] + _IN_BOX_PT and r[1] - _IN_BOX_PT <= s["cy"] <= r[3] + _IN_BOX_PT
            for r, _ in boxes)

    # (one filled dot at the median of a box longer than twice the dot is
    # its median mark: lattice's bwplot - pdf-stress bundle of 2026-12-15,
    # seed 3, e523469b45f1; not the outliers at the median of a flat box,
    # s10664-022-10192-9-033's)
    dots = set()
    upright = is_nominal(c.g["x"])
    for r, pts in boxes:
        med = next((q for q in pts if q["shape"] == "box-median"), None)
        if med is None:
            continue
        for s in c.marks:
            if s["shape"] == "circle" and s.get("filled") and id(s) not in dots and \
                    ((r[3] - r[1]) if upright else (r[2] - r[0])) > 2 * s["size"] and \
                    abs(med["cx"] - s["cx"]) <= _IN_BOX_PT and abs(med["cy"] - s["cy"]) <= _IN_BOX_PT:
                dots.add(id(s))
                break
    a.drop({id(s) for s in c.marks if in_box(s)} | dots)
    for _, pts in boxes:
        a.symbols += pts
    return True


def _stem_dots(a: Assembly, c: Chart) -> bool:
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


def _short_bars(a: Assembly, c: Chart) -> bool:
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


def _marks_outside(a: Assembly, c: Chart) -> bool:
    """Markers all outside the plot are its legend's keys, or a drawing
    beside it, and leave its bars or lines to be read
    (s41586-025-09215-4-005's panels b and c, a '+' on each line sample of
    the legend over the plot): the graph's marks are cleared.  Never
    finishes a graph."""
    x0, y0, x1, y1 = c.g["rect"]
    if c.marks and not any(x0 <= m["cx"] <= x1 and y0 <= m["cy"] <= y1 for m in c.marks):
        c.marks = []
    return False


def _marker_chart(a: Assembly, c: Chart) -> bool:
    """A graph with markers: they are its points.  Bars under the series of
    a graph with a scale on each side are reported too, named dashed
    reference lines are added, and the lines are the data too where the
    markers are piled on one spot or are a note or two on lines of other
    colours."""
    marks, g = c.marks, c.g
    if not marks:
        return False
    if swatch_keys(marks, a.texts):
        # (the markers are a legend's swatches, a square beside each name,
        # each the colour of a data line that joins no markers: the lines
        # are the data - reportlab's line charts, their legend inside the
        # plot, pdf-stress bundle of 2026-12-16, seed 12, a4437185a6e8)
        on_marks = mark_grid(marks)
        colours = {m.get("rgb") for m in marks}
        lines = [ln for ln in a.line_series(g) if not joins(ln, on_marks) and not in_band(ln, c.bands)]
        if len(lines) >= len(marks) and {ln["rgb"] for ln in lines} >= colours:
            a.add_line_points(g, lines)
            return True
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
        on_marks = mark_grid(marks)
        fitted = [ln for ln in a.line_series(g) if in_band(ln, c.bands) and not joins(ln, on_marks)]
        if fitted:
            a.add_line_points(g, fitted)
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
                a.add_line_points(g, series)
                return True
        if not legend_named_lines(a, c, marks):
            text_tagged_lines(a, c, marks)
        return True
    # a mark or two among many lines of other colours is a note on them
    # (J41-010's survival curves: a black dot where the overall curve
    # crosses 0.5); the lines are the data too
    every = a.line_series(g)
    # (crosses and pluses on the lines of their colour are the lines'
    # own pieces crossing: dropped, and those lines are the data -
    # cbook1_2-1507's lower graph, a solid and a dashed line crossing)
    # (and squares, rectangles and diamonds drawn amid the dashes of a
    # dashed line of their colour - between its first and last in drawing
    # order - are its stubbier dashes: ssrn-282172-031's short-dashed line,
    # a 1.5 pt square where it runs level)
    crossings = [m for m in marks if any(
        ln["rgb"] == m.get("rgb") and (
            (m["shape"] in ("cross", "plus") and polyline_distance((m["cx"], m["cy"]), ln["points"]) <= _ON_LINE_PT) or
            (m["shape"] in ("square", "rectangle", "diamond") and ln.get("style", ("",))[0] == "dashed" and
             bool(st := ln.get("steps") or []) and min(st) < m["idx"] < max(st)))
        for ln in every)]
    if crossings and len(crossings) == len(marks):
        a.drop({id(m) for m in crossings})
        series = [ln for ln in every if not in_band(ln, c.bands)]
        a.add_line_points(g, series)
        return True
    if legend_named_lines(a, c, marks) or text_tagged_lines(a, c, marks):
        return True
    series = [ln for ln in every if ln["rgb"] not in {s.get("rgb") for s in marks} and
              not in_band(ln, c.bands)]
    if len(series) >= _LONE_MARKS_LINES:
        a.add_line_points(g, series)
    return True


_HEAT_PLOT_FRAC = 0.5  # a heat map's tiles over half the plot: no bar chart (2510.06844v1-047)


def _bar_chart(a: Assembly, c: Chart) -> bool:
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


def _line_over_bars(a: Assembly, c: Chart, bars: list[Symbol]) -> None:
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
        a.add_line_points(g, series)


def _stem_chart(a: Assembly, c: Chart) -> bool:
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
_END_NAME_CHARS = 30    # a line's own name past its end: 30 characters at most (body text beside a plot: ESEUR-213)
_END_NAME_WIDTH = 0.5   # and under half the plot wide
_SLOPE_LEVEL_EMS = 0.5  # level with it within half a font size


def _name_slope_lines(g: GraphOut, series: list[LineSeries], texts: list[Text], sym_of: dict[tuple[int, int], list[Symbol]], line_names: dict[int, str],
                      short: bool = False) -> None:
    """A slope chart's line takes the word just past either end (left of
    its left end, right of its right end), both ends saying the same when
    both have one: its name, for both its points (and no legend key).
    `short`: only a name of 30 characters at most, under half the plot
    wide (any other line's: not a line of body text beside the plot,
    ESEUR-213's)."""
    pw = g["rect"][2] - g["rect"][0]
    for k, ln in enumerate(series):
        (lx, ly), (rx, ry) = ln["points"][0], ln["points"][-1]
        found = set()
        for t in texts:
            words = (t.get("text") or "").strip()
            if not words or t.get("value") is not None or t.get("rotated"):
                continue
            s = t.get("size") or 1.0
            b = t["bbox"]
            if short and (len(words) > _END_NAME_CHARS or b[2] - b[0] > _END_NAME_WIDTH * pw):
                continue
            if (0 <= lx - b[2] <= _SLOPE_NAME_EMS * s and abs(t["center"][1] - ly) <= _SLOPE_LEVEL_EMS * s) or \
                    (0 <= b[0] - rx <= _SLOPE_NAME_EMS * s and abs(t["center"][1] - ry) <= _SLOPE_LEVEL_EMS * s):
                found.add(words)
        if len(found) == 1:
            name = found.pop()
            for sym in sym_of.get((id(g), k), ()):
                line_names[id(sym)] = name
                sym["series_name"] = name


def _line_chart(a: Assembly, c: Chart) -> bool:
    """The vertices of the graph's data lines, named by their legend, and
    its named reference lines; failing lines, the straight strokes from
    one category to another of a slope chart (charts.lines.slope_lines);
    and the ticks of a rug or event plot (strokemarks.rug_ticks)."""
    a.symbols += tick_symbols(rug_ticks(c.g, short_strokes(a.paths, c.g["rect"])))
    slopes = not c.series
    if slopes:
        c.series = slope_lines(c.g, a.paths)
    if not c.series:
        # (or one straight stroke alone in the plot: a line of two values)
        c.series = lone_segment(c.g, a.paths)
    a.add_line_points(c.g, c.series)
    # (any line, not only a slope chart's: a line labelled at its end, the
    # word just past it - matplotlib's inline legends, pdf-stress bundle of
    # 2026-12-15, seed 5, 86f82f45f443: its last point was read as a key)
    if c.series:
        _name_slope_lines(c.g, c.series, a.texts, a.sym_of, a.line_names, short=not slopes)
    _add_reference_lines(c.g, a.paths, a.texts, a.line_names, a.symbols)
    return True


ChartStep = Step[Callable[[Assembly, Chart], bool]]
CHART_STEPS: list[ChartStep] = [Step(name, fn, fn.__doc__) for name, fn in (
    ("timeline_events", _timeline_events), ("arrows", _arrows), ("beans", _beans), ("violins", _violins), ("ridgelines", _ridgelines), ("stacked_areas", _stacked_areas), ("confidence_bands", _confidence_bands), ("baseline_areas", _baseline_areas), ("letter_values", _letter_values), ("box_plots", _box_plots),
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
    a = Assembly(graphs, symbols, paths, texts, reportable, page)
    done_by = {}
    for g in graphs:
        c = Chart(a, g)

        def call(step: ChartStep, c: Chart = c) -> bool:
            with changes(page, a.symbols, "chart step " + step.name):
                return step.run(a, c)

        def checked(where: str, n_before: int, g: GraphOut = g) -> None:
            # (the symbols the step added, and its graph)
            check_step(where, symbols=a.symbols[n_before:], described=[g])
        # (how the graph's points came to be what they are: each step that
        # changed the number of symbols, by how many, and the step that
        # finished the graph - g["chart_by"], in the JSON with --internal
        # and in --debug: "short_bars -3; finished by bar_chart")
        trail: list[str] = []

        def after(st: ChartStep, n: int, done: bool, trail: list[str] = trail) -> bool:
            if len(a.symbols) != n:
                trail.append(f"{st.name} {len(a.symbols) - n:+d}")
            if done:
                trail.append(f"finished by {st.name}")
            return done
        finished = run_steps(CHART_STEPS, call, where="chart step", before=lambda _st: len(a.symbols),
                             after=after, check=checked)
        g["chart_by"] = "; ".join(trail) if trail else "no chart step changed it"
        if getattr(page, "debug", False):
            print(f'[debug] page {page.number} graph at {tuple(round(v, 1) for v in g["rect"])}: {g["chart_by"]}',
                  file=sys.stderr)
        if finished is not None:
            done_by[finished.name] = done_by.get(finished.name, 0) + 1
        _name_bands(a, c)
    a.share_line_names()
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
