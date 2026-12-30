"""The chart steps for graphs of markers, box plots, violins and short bars
(charts.assemble)."""

from __future__ import annotations

import math
from collections.abc import Iterator

from ..colours import color_name
from ..geometry import (
    path_bbox,
    polyline_distance,
)
from ..graphs import graph_for_symbol
from ..graphs.twin_axes import axis_colours, axis_title
from ..model import (
    Bar,
    Box,
    GraphOut,
    Path,
    Symbol,
    Text,
    is_nominal,
)
from ..spatial import SortedIndex
from ..text.grouplabels import (
    divider_groups,
    group_categories,
    label_bar_groups,
    unlabelled_categories,
    unlabelled_groups,
)
from . import (
    boxless_boxes,
    constant_boxes,
    find_boxes,
    find_plain_violins,
    find_violins,
    outlined_boxes,
)
from .assembly import Across, Assembly, Chart
from .boxes import BoxPoints
from .letters import find_letter_values
from .line_naming import (
    in_band,
    joins,
    legend_named_lines,
    mark_grid,
    swatch_keys,
    text_tagged_lines,
)
from .reflines import RefLine, reference_lines
from .violin_outlines import find_outline_violins

_ON_BAR_FRAC = 0.3  # a shape on a bar: centred within 30% of its width


class BarsAcross:
    """Bars sorted by their middle across (x for upright bars, y for
    horizontal ones), so that a shape looks only at those it may be
    centred on (on_bar: within 30% of a bar's width) - every shape against
    every bar took ten minutes on gopinath2014mutations-004's 9 000 bars."""

    def __init__(self, bars: list[Symbol]) -> None:
        self.sides: list[tuple[Across, SortedIndex[Symbol], float]] = []
        for horizontal in (False, True):
            j: Across = "cy" if horizontal else "cx"
            # (the key used at once, while j is this side's)
            mine = SortedIndex([b for b in bars if bool(b.horizontal) == horizontal],
                               key=lambda b: getattr(b, j))
            if mine:
                reach = _ON_BAR_FRAC * max(b.size for b in mine.items)
                self.sides.append((j, mine, reach))

    def near(self, s: Symbol) -> Iterator[Symbol]:
        for j, mine, reach in self.sides:
            yield from mine.between(getattr(s, j) - reach, getattr(s, j) + reach)


ON_BAR_PT = 0.5  # between its foot and end within 0.5 pt


def on_bar(s: Symbol, b: Symbol) -> bool:
    """Is shape s centred on bar b (its middle across the bar within 30%
    of the bar's width, along it between its foot and its end)?  For a
    horizontal bar, across is y (2020.01.30.927558.full-026: a short bar's
    outline, as tall as long, taken for a square)."""
    off, along, end = (s.cy - b.cy, s.cx, b.cx) if b.horizontal else (s.cx - b.cx, s.cy, b.cy)
    foot = b.foot(end)
    return abs(off) <= _ON_BAR_FRAC * b.size and \
        min(end, foot) - ON_BAR_PT <= along <= max(end, foot) + ON_BAR_PT


def _bar_outline(s: Symbol, b: Symbol) -> bool:
    """Is square s the outline of bar b - its box the bar's (within
    0.5 pt), whatever step drew it?  heuristics-improve-precision-
    erroneous-010's segment 16.6 pt tall on a bar 17 pt wide: pgfplots
    fills all the bars of a series in one path, then strokes each, four
    steps after."""
    if b.base is None:
        return False
    if b.horizontal:
        # (and of a horizontal bar: phd-thesis-048's bars of 344 and 412,
        # 4.3 pt long, 4.7 thick)
        return abs(s.cy - b.cy) <= ON_BAR_PT and abs(s.tall - b.size) <= ON_BAR_PT and \
            abs(s.cx - (b.cx + b.foot()) / 2) <= ON_BAR_PT
    return abs(s.cx - b.cx) <= ON_BAR_PT and abs(s.size - b.size) <= ON_BAR_PT and \
        abs(s.cy - (b.cy + b.foot()) / 2) <= ON_BAR_PT


IN_BOX_PT = 0.5      # a mark in a box (violin, box plot): within 0.5 pt
_BARS_OVER = 3        # bars outnumber other squares 3 to 1
_LONE_MARKS = 2        # a mark or two among lines is a note on them
_PILED_SIZES = 3       # markers piled on one spot: middles within 3 marker sizes
_LONE_MARKS_LINES = 3  # (among three lines or more of other colours)
_ON_LINE_PT = 0.5      # a cross on a line: its middle within 0.5 pt of it
_TWIN_BARS_MIN = 3    # 3 bars or more under line series


def violin_plots(a: Assembly, c: Chart) -> bool:
    """Violin plots with inner boxes: five points each, instead of the marks
    their strokes made; failing those, violins drawn as a body, a bar and
    marks across it (charts.violins.find_plain_violins), upright or lying;
    failing those, violins drawn as outlines alone, their ends
    (charts.violin_outlines)."""
    # (drawn before the plot's ground, they lie hidden under it: the letters
    # of the legend beside the plot at its left, running on under it -
    # pdf-stress seed 13's 807e4c18604d)
    near = [p for p in c.near if p.idx >= c.g.get("bg", -1)]
    violins = find_violins(c.g, near) or find_plain_violins(c.g, near)
    if not violins:
        # (outlines alone: the dots in them, their medians, stay points)
        outlines = find_outline_violins(c.g, near)
        for _, pts in outlines:
            a.symbols += pts
        if outlines:
            # (groups of violins parted by dotted lines, named under them)
            divider_groups(c.g, [s for _, pts in outlines for s in pts] + c.marks, a.paths, a.texts)
        return bool(outlines)
    a.drop({id(s) for s in c.marks if any(
        r[0] - IN_BOX_PT <= s.cx <= r[2] + IN_BOX_PT and r[1] - IN_BOX_PT <= s.cy <= r[3] + IN_BOX_PT
        for r, _ in violins)})
    for _, pts in violins:
        a.symbols += pts
    return True


def letter_value_plots(a: Assembly, c: Chart) -> bool:
    """A letter-value (boxen) plot: its boxes' ends and medians
    (charts.letters), instead of the rectangle "markers" they made; other
    markers (outliers) stay."""
    stacks = find_letter_values(c.g, c.near)
    if not stacks:
        return False

    def in_box(s: Symbol) -> bool:
        return s.shape in ("square", "rectangle") and any(
            r[0] - IN_BOX_PT <= s.cx <= r[2] + IN_BOX_PT and r[1] - IN_BOX_PT <= s.cy for r, _ in stacks)
    a.drop({id(s) for s in c.marks if in_box(s)})
    for _, pts in stacks:
        a.symbols += pts
    return True


_KEY_MIDDLE_PT = 0.5    # a legend key's marker on the middle of its ground within 0.5 pt (pdf-stress seed 21, ccdd473cc5b4: 0.0)
_KEY_GROUNDS_MIN = 2    # two grounds or more, of one size within 0.5 pt


def _key_grounds(boxes: list[BoxPoints], marks: list[Symbol]) -> bool:
    """Are the "boxes" the grounds of a legend's keys: with no whiskers,
    two or more of one size with a marker on the very middle of each, a
    level line through it (ggplot2's keys through tikz: pdf-stress seed
    21's ccdd473cc5b4, four "boxes" beside 19 points)?"""
    keys: list[Box] = []
    for r, pts in boxes:
        at = {q.shape: (q.cx, q.cy) for q in pts}
        if at.get("box-min") != at.get("box-q1") or at.get("box-max") != at.get("box-q3") or at.get("box-q1") == at.get("box-q3"):
            return False
        cx, cy = (r[0] + r[2]) / 2, (r[1] + r[3]) / 2
        if any(abs(m.cx - cx) <= _KEY_MIDDLE_PT and abs(m.cy - cy) <= _KEY_MIDDLE_PT for m in marks):
            keys.append(r)
    return len(keys) >= _KEY_GROUNDS_MIN and all(
        abs((k[2] - k[0]) - (keys[0][2] - keys[0][0])) <= _KEY_MIDDLE_PT and
        abs((k[3] - k[1]) - (keys[0][3] - keys[0][1])) <= _KEY_MIDDLE_PT for k in keys)


def _line_keys(boxes: list[BoxPoints]) -> bool:
    """Are the boxes the grounds of a legend's keys: two or more, one over
    another, of one size, with no whiskers, a line sample across the middle
    of each (ggplot2's lines: pdf-stress seed 23's 590eede22bde)?"""
    if len(boxes) < _KEY_GROUNDS_MIN:
        return False
    x0, y0, x1, y1 = boxes[0][0]
    for r, pts in boxes:
        at = {q.shape: (q.cx, q.cy) for q in pts}
        if at.get("box-min") != at.get("box-q1") or at.get("box-max") != at.get("box-q3") or \
                abs(r[0] - x0) > _KEY_MIDDLE_PT or abs(r[2] - x1) > _KEY_MIDDLE_PT or abs((r[3] - r[1]) - (y1 - y0)) > _KEY_MIDDLE_PT or \
                r[3] == r[1] or abs(at["box-median"][1] - (r[1] + r[3]) / 2) > _KEY_MIDDLE_PT:
            return False
    return True


def box_plots(a: Assembly, c: Chart) -> bool:
    """A box plot: its boxes, instead of the square / rectangle "markers"
    their rectangles made; other markers (outliers) stay."""
    boxes = find_boxes(c.g, c.near) or constant_boxes(c.g, c.near) or boxless_boxes(c.g, c.near)
    outlined = [] if boxes else outlined_boxes(c.g, c.near)
    boxes = boxes or outlined
    if not boxes or _key_grounds(boxes, c.marks) or _line_keys(boxes):
        return False
    # (the marks its outlined whiskers and caps made)
    spans = [(min(q.cx for q in pts), min(q.cy for q in pts), max(q.cx for q in pts), max(q.cy for q in pts))
             for _, pts in outlined]

    def in_box(s: Symbol) -> bool:
        return s.shape in ("square", "rectangle") and any(
            r[0] - IN_BOX_PT <= s.cx <= r[2] + IN_BOX_PT and r[1] - IN_BOX_PT <= s.cy <= r[3] + IN_BOX_PT
            for r in [r for r, _ in boxes] + spans)

    # (one filled dot at the median of a box longer than twice the dot is
    # its median mark: lattice's bwplot - pdf-stress bundle of 2026-12-15,
    # seed 3, e523469b45f1; not the outliers at the median of a flat box,
    # s10664-022-10192-9-033's)
    # (and so are dots of that look on the medians of the shorter boxes
    # beside it: pdf-stress seed 20's 5d7268bd87cf, boxes of 3 and 11 pt
    # with dots of 6)
    upright = is_nominal(c.g["x"])
    on_median: list[tuple[Symbol, bool]] = []
    for r, pts in boxes:
        med = next((q for q in pts if q.shape == "box-median"), None)
        if med is None:
            continue
        for s in c.marks:
            if s.shape == "circle" and s.filled and all(s is not m for m, _long in on_median) and \
                    abs(med.cx - s.cx) <= IN_BOX_PT and abs(med.cy - s.cy) <= IN_BOX_PT:
                on_median.append((s, ((r[3] - r[1]) if upright else (r[2] - r[0])) > 2 * s.size))
                break
    # (or every box is flat, with a dot of one look on each: 01c4a8b74a28)
    flat = len(on_median) == len(boxes) and all(r[1] == r[3] or r[0] == r[2] for r, _ in boxes)
    looks = {(round(s.size, 1), s.rgb) for s, long in on_median if long or flat}
    dots = {id(s) for s, _long in on_median if (round(s.size, 1), s.rgb) in looks}
    a.drop({id(s) for s in c.marks if in_box(s)} | dots)
    for _, pts in boxes:
        a.symbols += pts
    return True


def short_bars(a: Assembly, c: Chart) -> bool:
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
        inside = [s for s in a.squares() if x0 <= s.cx <= x1 and y0 <= s.cy <= y1]
        if inside:
            by_path: dict[int, list[Symbol]] = {}
            for b in a.bars_of(g):
                by_path.setdefault(b.idx, []).append(b)
            gone = {id(s) for s in inside if any(_bar_outline(s, b) for b in by_path.get(s.idx, ()))}
            if gone:
                a.drop(gone)
        return False
    if not all(s.shape in ("square", "rectangle", "cross", "plus") for s in marks):
        return False
    bars = c.bars = a.bars_of(g)
    bar_paths = {b.idx for b in bars}
    # (by place too: a square of a bar's fill and outline may carry the
    # outline's path - VaskeBeaman2006-Lessonslearned-003's bars of 1, as
    # tall as wide, the outline drawn right after the fill)
    # (a cross on a bar no longer than it is its error bar over the bar's
    # edge: a bar of almost nothing with its error bar,
    # 2020.01.30.927558.full-023; not plus markers on bar tops)
    # (bars by drawing step: 460-201's 150 000 marks against every bar)
    by_idx: dict[int, list[Symbol]] = {}
    for b in bars:
        by_idx.setdefault(b.idx, []).append(b)
    across = BarsAcross(bars)
    short = [s for s in marks if (s.shape in ("square", "rectangle") and (
        s.idx in bar_paths or any(on_bar(s, b) for d in (-1, 1)
                                     for b in by_idx.get(s.idx + d, ())) or
        any(_bar_outline(s, b) for b in across.near(s)))) or
             (s.shape in ("cross", "plus") and any(
                 on_bar(s, b) and abs((b.cx if b.horizontal else b.cy) -
                                       b.foot(0.0)) <= s.size for b in across.near(s)))]
    # (squares outside the plot in the bars' colours are their legend's
    # keys, and count for nothing: 2408.10327v1-008's charts each name
    # every bar by a legend of as many keys)
    colours = {b.rgb for b in bars}
    x0, y0, x1, y1 = g["rect"]
    short_ids = {id(t) for t in short}
    keys = [s for s in marks if s.shape in ("square", "rectangle") and s.rgb in colours
            and id(s) not in short_ids and
            not (x0 <= s.cx <= x1 and y0 <= s.cy <= y1)]
    if bars and (len(short) == len(marks) or
                 len(bars) >= _BARS_OVER * (len(marks) - len(short) - len(keys))):
        # (and a square drawn by a bar's own path is that bar, if it was not
        # counted among the marks: 2408.10327v1-008's bars of 14 and 22, as
        # tall as wide)
        a.drop(short_ids | {
            id(s) for s in a.symbols if s.shape in ("square", "rectangle") and s.idx in bar_paths
            and graph_for_symbol(a.graphs, s, page=a.page)[1] is g})
        c.marks = []
    return False


def marks_outside(a: Assembly, c: Chart) -> bool:
    """Markers all outside the plot, or all but squares on its bars, are
    its legend's keys, or a drawing beside it, and leave its bars or lines
    to be read
    (s41586-025-09215-4-005's panels b and c, a '+' on each line sample of
    the legend over the plot): the graph's marks are cleared.  Never
    finishes a graph."""
    x0, y0, x1, y1 = c.g["rect"]
    inside = [m for m in c.marks if x0 <= m.cx <= x1 and y0 <= m.cy <= y1]
    if c.marks and not inside:
        c.marks = []
    elif inside and all(m.shape in ("square", "rectangle") for m in inside):
        # (or those inside all squares on its bars, fewer than the bars:
        # short bars or pieces of stacked bars - 2311.12139-014's black
        # segments of a count of 1; any outside the numbered circles
        # between its two charts and its legend's keys)
        c.bars = a.bars_of(c.g) if c.bars is None else c.bars
        bars = c.bars or []
        if len(bars) >= _TWIN_BARS_MIN and len(inside) < len(bars) and all(
                m.idx in {b.idx for b in bars} or any(abs(m.idx - b.idx) <= 1 and on_bar(m, b) for b in bars)
                for m in inside):
            a.drop({id(m) for m in c.marks})
            c.marks = []
    return False


_DOT_MIDDLE_FRAC = 0.1   # a dot on its bar's middle line within a tenth of the bar's width (green-fuzzing-011: 0.0)
_RECT_SEGS = 4           # a bar: an outline of four sides at most (3 and its closing)
_DOT_BARS_MIN = 5        # five bars or more, a dot on each (12)
_DOT_BAR_SAME = 0.05     # the bars of one width within 5% (0.0)
_DOT_BAR_FOOT_PT = 0.1   # standing on the line of 0 within 0.1 pt (0.0)


def _bars_under_dots(g: GraphOut, marks: list[Symbol], paths: list[Path]) -> list[Symbol]:
    """The bars of a plot where each has a round marker or more in front of
    it, on its middle line: filled rectangles of one width on the line of
    value 0, bars of no height among them (green-fuzzing-011: a grid of 7
    by 8 plots, the time saved as bars, the bugs missed as dots;
    Derex_etal_NatHumBeh_2019-004: each score's count as dots of its size
    up the bar of their mean).  Empty when a dot has none, or a bar no
    dot."""
    m = g["y"]["map"]
    if m["kind"] != "linear" or not m["a"]:
        return []
    zero = -m["b"] / m["a"]
    x0, y0, x1, y1 = g["rect"]
    dots = sorted((s for s in marks if s.shape == "circle" and x0 <= s.cx <= x1 and y0 <= s.cy <= y1), key=lambda s: s.size)
    if len(dots) < _DOT_BARS_MIN:
        return []
    under: list[tuple[Box, Path]] = []
    for p in paths:
        if not p.fill or p.stroke or len(p.subpaths) != 1 or p.subpaths[0].segs.has_curves():
            continue
        b = path_bbox(p)
        if min(abs(b[1] - zero), abs(b[3] - zero)) <= _DOT_BAR_FOOT_PT and x0 <= (b[0] + b[2]) / 2 <= x1 and \
                dots[-1].size < b[2] - b[0] < (x1 - x0) / 2 and len(p.subpaths[0].segs) <= _RECT_SEGS:
            under.append((b, p))
    if len(under) < _DOT_BARS_MIN:
        return []
    under.sort(key=lambda e: e[0][0] + e[0][2])
    wide = under[0][0][2] - under[0][0][0]
    middles = [(b[0] + b[2]) / 2 for b, _p in under]
    owners = [[i for i, x in enumerate(middles) if abs(x - d.cx) <= _DOT_MIDDLE_FRAC * wide] for d in dots]
    if any(abs(b[2] - b[0] - wide) > _DOT_BAR_SAME * wide for b, _p in under) or not all(owners) or \
            len({i for own in owners for i in own}) != len(under):
        return []
    # (not the boxes of a box plot, a median line across each: J3-009)
    def median_of(b: Box) -> bool:
        return any(q[3] - q[1] <= _DOT_BAR_FOOT_PT and b[1] - _DOT_BAR_FOOT_PT <= q[1] <= b[3] and abs(q[0] - b[0]) <= _DOT_BAR_SAME * wide and
                   abs(q[2] - b[2]) <= _DOT_BAR_SAME * wide for q in levels)
    levels = [path_bbox(p) for p in paths if p.stroke and not p.fill]
    if any(median_of(b) for b, _p in under):
        return []
    return [Bar(shape="bar", cx=(b[0] + b[2]) / 2, cy=b[3] if abs(b[1] - zero) <= abs(b[3] - zero) else b[1], size=b[2] - b[0],
                filled=True, rgb=p.fill_rgb, idx=p.idx, base=zero) for b, p in under]


def _lines_of_other_scale(a: Assembly, c: Chart, marks: list[Symbol]) -> None:
    """Lines of a graph with a scale on each side, in the colour one scale is
    written in, the markers all in the other's: the first scale's data
    (220222_2-166's carbon dioxide, a blue curve and a blue axis title at
    the left, among the temperatures' red dots and red title)."""
    g = c.g
    if "y2" not in g:
        return
    inks = [axis_colours(g[k], axis_title(g[k], a.texts, side)) for k, side in (("y", -1), ("y2", 1))]  # type: ignore[literal-required]
    marked = {color_name(m.rgb)[1] for m in marks}
    for own, other in (inks, inks[::-1]):
        if marked and marked <= own and other and not other & marked:
            lines = [ln for ln in a.line_series(g) if color_name(ln["rgb"])[1] in other]
            if lines:
                a.add_line_points(g, lines)
            return


def marker_chart(a: Assembly, c: Chart) -> bool:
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
        colours = {m.rgb for m in marks}
        lines = [ln for ln in a.line_series(g) if not joins(ln, on_marks) and not in_band(ln, c.bands)]
        if len(lines) >= len(marks) and {ln["rgb"] for ln in lines} >= colours:
            a.add_line_points(g, lines)
            return True
        # (or the bars are: ggplot2's legend placed inside a bar chart, a
        # key square beside each name - gg-tests, ggplot2 3.4.4's "legend
        # inside plot, centered", the bars not read; the next step reads them)
        if a.bars_of(g):
            return False
    # bars under line-and-marker series in a graph with a scale on each
    # side (Seongmin-PhD-036: R barplot()s with points() and lines() of
    # ratios over them): three or more bars standing on the baseline are
    # reported too, and squares that are short bars (by path, or the
    # outline drawn next to the fill) are no markers
    # (only in a graph with a scale on each side: elsewhere square markers
    # and background grids pass for bars)
    # (or where each bar has a round marker of its own in front of it)
    dotted = [] if "y2" in g or "x2" in g else _bars_under_dots(g, marks, c.near)
    if dotted:
        c.bars = dotted
    elif "y2" in g or "x2" in g:
        c.bars = a.bars_of(g) if c.bars is None else c.bars
    if (dotted or "y2" in g or "x2" in g) and c.bars is not None and len(c.bars) >= _TWIN_BARS_MIN:
        bars = c.bars
        bar_paths = {b.idx for b in bars}
        a.drop({id(s) for s in marks if s.shape in ("square", "rectangle") and (
            s.idx in bar_paths or any(
                abs(s.idx - b.idx) == 1 and on_bar(s, b) for b in bars))})
        if dotted:
            # (and the short bars let in among the squares by a key of their look)
            a.drop({id(s) for s in a.symbols if s.shape in ("square", "rectangle") and s.idx in bar_paths})
        a.symbols += bars
        label_bar_groups(g, bars, a.texts)
        group_categories(g, bars)
        unlabelled_groups(g, bars)
        unlabelled_categories(g, bars)
    # dashed lines across the plot named by the legend: reference levels
    # beside the marker series (agentic-compiler-auto-tuning-reinforcement-
    # learning-008's GRPO baselines)
    add_reference_lines(g, a.paths, a.texts, a.line_names, a.symbols)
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
        size = max(m.size for m in marks)
        xs, ys = [m.cx for m in marks], [m.cy for m in marks]
        if max(max(xs) - min(xs), max(ys) - min(ys)) <= _PILED_SIZES * size:
            # (less the markers' own outlines drawn as open strokes, within
            # the pile and a marker size round it)
            px0, py0, px1, py1 = min(xs) - size, min(ys) - size, max(xs) + size, max(ys) + size
            series = [ln for ln in a.line_series(g)
                      if not all(px0 <= q[0] <= px1 and py0 <= q[1] <= py1 for q in ln["points"])]
            if len(series) >= _LONE_MARKS_LINES:
                a.add_line_points(g, series)
                return True
        if not legend_named_lines(a, c, marks) and not text_tagged_lines(a, c, marks):
            _lines_of_other_scale(a, c, marks)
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
        ln["rgb"] == m.rgb and (
            (m.shape in ("cross", "plus") and polyline_distance((m.cx, m.cy), ln["points"]) <= _ON_LINE_PT) or
            (m.shape in ("square", "rectangle", "diamond") and ln["dashed"] and
             bool(st := ln.get("steps") or []) and min(st) < m.idx < max(st)))
        for ln in every)]
    if crossings and len(crossings) == len(marks):
        a.drop({id(m) for m in crossings})
        series = [ln for ln in every if not in_band(ln, c.bands)]
        a.add_line_points(g, series)
        return True
    if legend_named_lines(a, c, marks) or text_tagged_lines(a, c, marks):
        return True
    series = [ln for ln in every if ln["rgb"] not in {s.rgb for s in marks} and
              not in_band(ln, c.bands)]
    # (or marks each level with a word just beside it: notes - the
    # lines, of any colour, are the data.  A mark on no line is a letter of
    # the note drawn as an outline, dropped: 2105.11679-003's "µ = 1.1";
    # one on a line, or at a pin's end, is a point the note names, kept:
    # ab-testing-p-hacking-029's "S*: -5" on its step histogram)
    if len(series) < _LONE_MARKS_LINES and every and all(_beside_words(m, a.texts) for m in marks):
        a.drop({id(m) for m in marks if all(
            polyline_distance((m.cx, m.cy), ln["points"]) > _ON_LINE_PT and
            not (len(ln["points"]) == 2 and min(math.dist((m.cx, m.cy), q) for q in ln["points"]) <= m.size)
            for ln in every)})
        a.add_line_points(g, [ln for ln in every if not in_band(ln, c.bands)])
        return True
    if len(series) >= _LONE_MARKS_LINES:
        a.add_line_points(g, series)
    return True


_NOTE_GAP_EMS = 2.0    # 2105.11679-003: a note's word within 2 of its size beside the mark (1.1)
_NOTE_LEVEL_EMS = 0.5  # level with it within half its size (0.2)
_NOTE_OVER_EMS = 1.0   # or over the mark, within its size (ab-testing-p-hacking-029's "S*: 0": 0.4)


def _beside_words(m: Symbol, texts: list[Text]) -> bool:
    """Does a word stand level with mark m, just after or before it (the
    mark a letter of a note drawn as an outline), or just over it (a point
    the note names: ab-testing-p-hacking-029's "S*: 0")?"""
    half = 0.5 * m.size
    for t in texts:
        if not t.text.strip() or t.rotated:
            continue
        s = t.size
        b = t.bbox
        if abs(0.5 * (b[1] + b[3]) - m.cy) <= _NOTE_LEVEL_EMS * s and (
                0 <= b[0] - (m.cx + half) <= _NOTE_GAP_EMS * s or 0 <= (m.cx - half) - b[2] <= _NOTE_GAP_EMS * s):
            return True
        if b[0] <= m.cx <= b[2] and 0 <= b[1] - (m.cy + half) <= _NOTE_OVER_EMS * s:
            return True
    return False


def add_reference_lines(g: GraphOut, paths: list[Path], texts: list[Text], line_names: dict[int, str], symbols: list[Symbol]) -> None:
    """Named dashed reference lines across graph g (charts.reflines)."""
    add_level_lines(reference_lines(g, paths, texts), line_names, symbols)


def add_level_lines(refs: list[RefLine], line_names: dict[int, str], symbols: list[Symbol]) -> None:
    """The two ends of each, as points of shape "line"."""
    for ref in refs:
        for q in ref["points"]:
            sym: Symbol = Symbol(shape="line", cx=q[0], cy=q[1], size=0.0,
                           filled=False, rgb=ref["rgb"], idx=ref["idx"])
            if ref.get("clip"):
                sym.clip = ref["clip"]
            line_names[id(sym)] = ref["name"]
            symbols.append(sym)
