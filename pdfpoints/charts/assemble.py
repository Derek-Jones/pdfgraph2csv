"""Assembling a page's charts: for each graph its bars, stacked areas,
violins, box plots, stems or line vertices, beside or instead of the
marker symbols found (the readers of this package, called graph by graph;
stages.charts runs add_bars_and_lines once per page, as a rule).  The
steps for graphs of markers, box plots, violins and short bars are in
marker_charts."""

from __future__ import annotations

import bisect
import math
import sys
from typing import TYPE_CHECKING, Callable

from ..colours import is_coloured, is_grey
from ..geometry import (
    inside_rect,
    line_strokes,
    overlap_area,
    path_bbox,
    rect_area,
    subpath_bbox,
)
from ..graphs import graph_for_symbol
from ..model import (
    RGB,
    Bar,
    Box,
    GraphOut,
    LineSeries,
    Path,
    Point,
    PrintedValue,
    Symbol,
    Text,
    check_step,
    is_nominal,
    label_rgb,
)
from ..observe import changes
from ..parts import map_boxes
from ..rules import Step, run_steps
from ..text.axis_ends import end_texts
from ..text.grouplabels import (
    group_categories,
    groups_on_numbers,
    label_bar_groups,
    unlabelled_categories,
    unlabelled_groups,
    unlabelled_rows,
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
)
from .arrows import find_arrows
from .assembly import Assembly, Chart
from .beans import find_beans
from .expected_lines import add_expected_lines
from .line_legend import legend_for_lines
from .line_naming import (
    in_band,
    name_by_stack_order,
    name_contours,
    name_tagged_curves,
    name_valued_curves,
    overpainted_keys,
    swatch_bars,
)
from .lines import lone_segment, slope_lines
from .lines.cut import cut_lines
from .lines.tangled import tangled_lines
from .lines.whole import dashed_wholes, whole_lines
from .marker_charts import (
    IN_BOX_PT,
    ON_BAR_PT,
    BarsAcross,
    add_reference_lines,
    box_plots,
    letter_value_plots,
    marker_chart,
    marks_outside,
    on_bar,
    short_bars,
    violin_plots,
)
from .reflines import dashed_curves_over_bars
from .strokemarks import rug_ticks, short_strokes, tick_symbols

if TYPE_CHECKING:
    from ..page import Page


_TICK_ROW_FRAC = 0.5      # a tick centred on its row within half the row's thickness
_TICK_LEN_LO = 0.8        # and 0.8 to 2.5 times as long as the row is thick
_TICK_LEN_HI = 2.5
_TICKS_MIN = 3            # three or more of them in the graph
_TICK_FOOT_FRAC = 0.1     # an x axis line within 10% of the plot box's height over its foot is the plot's foot (mpltest-bar-single: 1.3%)


def _row_ticks(g: GraphOut, bars: list[Symbol], paths: list[Path]) -> list[Symbol]:
    """Short upright strokes across the rows of horizontal bars, in another
    colour: values marked along each row, one point each at the stroke
    (x its value, y the row's category) - workload-icse-2023-007's black
    marks, the influence under each workload, over the red and green
    ranges.  Strokes 0.8 to 2.5 times as long as the bars are thick,
    centred on a bar's row (within half its thickness) and inside the
    plot, not from its foot to its top (grid lines); three or more."""
    hbars = [b for b in bars if b.horizontal]
    if not hbars:
        return []
    x0, y0, x1, y1 = g["rect"]
    # (from the x axis line, the plot box starting at the corner tick's end:
    # mpltest-bar-single's lying bar over grid lines)
    if g["x"]["has_line"] and g["x"].get("orient") == "x" and y0 < g["x"]["pos"] < y0 + _TICK_FOOT_FRAC * (y1 - y0):
        y0 = g["x"]["pos"]
    colours = {tuple(b.rgb or ()) for b in hbars}
    rows = sorted({(round(b.cy, 2), b.size) for b in hbars})
    ys = [r[0] for r in rows]
    out: list[Symbol] = []
    for p, seg in line_strokes(q for q in paths if tuple(q.stroke_rgb or ()) not in colours):
        a, b = seg
        if abs(a[0] - b[0]) > 0.01 or not x0 <= a[0] <= x1:
            continue
        mid, ln = (a[1] + b[1]) / 2, abs(a[1] - b[1])
        # (a stroke from the plot's foot to its top is a grid line:
        # phd-thesis-048's one-row facet panels, as high as their bar)
        if min(a[1], b[1]) <= y0 + ON_BAR_PT and max(a[1], b[1]) >= y1 - ON_BAR_PT:
            continue
        k = bisect.bisect_left(ys, mid)
        for cy, th in rows[max(0, k - 1):k + 1]:
            if abs(mid - cy) <= _TICK_ROW_FRAC * th and _TICK_LEN_LO * th <= ln <= _TICK_LEN_HI * th:
                out.append(Symbol(shape="tick", cx=a[0], cy=cy, size=ln, filled=True,
                            rgb=p.stroke_rgb, idx=p.idx))
                break
    return out if len(out) >= _TICKS_MIN else []


_STEM_ON_LINE_PT = 0.5  # a stem at a line's vertex (within 0.5 pt) is its error bar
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
        a.symbols.append(PrintedValue(shape="tick", cx=x, cy=y, size=0.0, filled=False, rgb=rgb,
                          idx=idx, x_value=year, series_name=name))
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
        by_rgb.setdefault(s.rgb, []).append(s)
    series: list[LineSeries] = [{"pts": pts, "points": pts, "rgb": rgb, "dashed": False, "width": 0.0, "idx": ss[0].idx}
                                for rgb, ss in by_rgb.items()
                                for pts in [[(s.cx, s.cy) for s in ss]]]
    names = legend_for_lines(series, a.paths, a.texts, c.g["rect"], page=a.page)
    for k, ln in enumerate(series):
        if k in names:
            for s in by_rgb[ln["rgb"]]:
                s.series_name = names[k]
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


_DENSITY_ROWS_MIN = 3      # 2607.04614v1-022: rows of densities, three or more (4)
_DENSITY_CORNERS = 40      # each a filled outline of 40 pieces or more (401)
_DENSITY_SPAN = 0.5        # half the plot wide or more (1.1)
_DENSITY_HEIGHT = 0.4      # and at most 0.4 of it high (0.2)


def _density_medians(a: Assembly, c: Chart) -> bool:
    """Rows of density curves on a category axis, each with a mark at its
    median and no height scale: nothing is read, by the user's word (their
    2607.04614v1-022's Figure 6, ten panels of four ridges, only the
    medians' diamonds had been given)."""
    if not is_nominal(c.g["y"]) or not c.marks or any(s.shape != "diamond" or not s.filled for s in c.marks):
        return False
    x0, y0, x1, y1 = c.g["rect"]
    rows: list[Box] = []
    for p in c.near:
        if p.fill and len(p.subpaths) == 1 and len(p.subpaths[0].segs) >= _DENSITY_CORNERS:
            b = subpath_bbox(p.subpaths[0])
            if min(b[2], x1) - max(b[0], x0) >= _DENSITY_SPAN * (x1 - x0) and b[3] - b[1] <= _DENSITY_HEIGHT * (y1 - y0) and \
                    y0 - 1.0 <= b[1] and b[3] <= y1 + 1.0 and all(abs(b[1] - r[1]) > 0.5 * (b[3] - b[1]) for r in rows):
                rows.append(b)
    if len(rows) < _DENSITY_ROWS_MIN or not all(any(
            r[0] <= s.cx <= r[2] and r[1] - s.size <= s.cy <= r[3] + s.size for r in rows) for s in c.marks):
        return False
    a.drop({id(s) for s in c.marks})
    return True


def _price_days(a: Assembly, c: Chart) -> bool:
    """A candlestick or OHLC chart: each day's prices (charts.finance),
    instead of the square "markers" short bodies made; other markers stay."""
    # (not in a heat map: its tiles with lines through them -
    # Energy-Efficient_GPU_AllocFreqMan-008)
    if any(s.shape == "tile" for s in c.marks):
        return False
    days, bodies = find_price_days(c.g, c.near)
    if not days:
        return False

    def on_body(s: Symbol) -> bool:
        return any(inside_rect(r, s.cx, s.cy, IN_BOX_PT)
                   for r in bodies)
    a.drop({id(s) for s in c.marks if s.shape in ("square", "rectangle") and on_body(s)})
    a.symbols += [s for s in days if graph_for_symbol(a.graphs, s, page=a.page)[1] is c.g]
    return True


def _stacked_areas(a: Assembly, c: Chart) -> bool:
    """A stacked area chart: the bands' tops, whatever marks there are
    (economies-open-intelligence-005's legend circles stay keys), and the
    lines drawn over them (_lines_over_areas); or the lines the areas lie
    between (_lines_round_areas)."""
    found = find_stacked_areas(c.g, c.near)
    if found and (lines := _lines_round_areas(a, c, found)):
        c.series = lines
        a.add_line_points(c.g, lines)
        return True
    if not _found_points(a, c, found):
        return False
    _lines_over_areas(a, c, found)
    return True


_ROUND_AREAS_PT = 0.05   # an area's top on a line's vertices within 0.05 pt (2607.25361v1-005: 0.00)
_ROUND_AREAS = 0.95      # at 95% of them or more, where the area has a height (1.0; one line alone 0.68)


def _lines_round_areas(a: Assembly, c: Chart, areas: list[Symbol]) -> list[LineSeries]:
    """The lines of a chart whose areas only fill the room under and
    between them, in colours no area has: every area's top is on them, one
    area's now on this line, now on that (the lower of two: a stack's
    outlines each follow one top; 2607.25361v1-005: two step lines, and
    four fills for what both cover and what one does alone).  The lines
    are the data."""
    cols = {tuple(round(v, 3) for v in rgb) for s in areas if (rgb := s.rgb)}
    lines = [ln for ln in a.line_series(c.g) if (rgb := ln["rgb"]) is not None and min(rgb) < _WHITE_MIN and
             tuple(round(v, 3) for v in rgb) not in cols]
    if len(lines) < 2:
        return []
    cell = _ROUND_AREAS_PT
    seen = [{(round(x / cell) + i, round(y / cell) + j) for x, y in ln["pts"] for i in (-1, 0, 1) for j in (-1, 0, 1)} for ln in lines]
    tops: dict[int, list[tuple[int, int]]] = {}
    for s in areas:
        if s.base_y is not None and abs(s.cy - s.base_y) > cell:
            tops.setdefault(s.idx, []).append((round(s.cx / cell), round(s.cy / cell)))
    shared = False
    for top in tops.values():
        on = [sum(1 for q in top if q in at) for at in seen]
        if sum(1 for q in top if any(q in at for at in seen)) < _ROUND_AREAS * len(top):
            return []
        shared = shared or max(on) < _ROUND_AREAS * len(top)
    return lines if shared else []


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
    inks = {tuple(round(v, 3) for v in rgb) for _, tx in g["y2"]["labels"] if (rgb := label_rgb(tx))}
    cols = {tuple(round(v, 3) for v in rgb) for s in areas if (rgb := s.rgb)}
    series = [ln for ln in a.line_series(g)
              if (rgb := ln["rgb"]) is not None and min(rgb) < _WHITE_MIN and
              (k := tuple(round(v, 3) for v in rgb)) not in cols and k in inks]
    if series:
        c.series = series
        a.add_line_points(c.g, series)


def _cut_lines(a: Assembly, c: Chart) -> bool:
    """Translucent lines a flattener cut into filled pieces wherever they
    cross (charts.lines.cut), or converted whole to their outlines
    (charts.lines.whole): the lines, their pieces no markers or bands.
    Of several lines of one colour those that meet no other of it are read
    (charts.lines.tangled; g["tangled"]); where none can be told apart the
    graph is left without points (g["flattened"]; both for the warnings:
    stages.report.drop_flattened)."""
    found = whole_lines(c.g, c.near) or dashed_wholes(c.g, c.near) or cut_lines(c.g, c.near)
    if found is None:
        return False
    c.series, used = found
    # (and markers rebuilt from the blends, with no path of their own)
    x0, y0, x1, y1 = c.g["rect"]
    a.drop({id(s) for s in a.symbols if s.idx in used or
            s.idx < 0 and x0 <= s.cx <= x1 and y0 <= s.cy <= y1})
    if not c.series:
        c.series = tangled_lines(c.g, c.near)
        c.g["tangled" if c.series else "flattened"] = len(c.series) or len(used)
    a.add_line_points(c.g, c.series)
    return True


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
    lines = [s for s in a.symbols if s.shape == "line" and id(s) in a.line_names and
             graph_for_symbol(a.graphs, s, page=a.page)[1] is c.g] if c.bands else []
    for pts in c.bands:
        rgb = pts[0].rgb
        names = {a.line_names[id(s)] for s in lines if s.rgb == rgb}
        if not names and rgb is not None and is_grey(rgb):
            by_name: dict[str, list[Point]] = {}
            for s in lines:
                by_name.setdefault(a.line_names[id(s)], []).append((s.cx, s.cy))
            names = {nm for nm, q in by_name.items()
                     if in_band({"points": q, "rgb": rgb, "idx": -1, "pts": q, "dashed": False, "width": 1.0}, [pts])}
        if len(names) == 1:
            name = names.pop()
            for s in pts:
                a.line_names[id(s)] = name


def _stem_dots(a: Assembly, c: Chart) -> bool:
    """The only marks are the dots of stems of no height (a stem plot,
    jordan-teh-026): the stems are the data, unless there are bars."""
    if not (c.marks and all(s.shape == "circle" and s.size <= 1.0 for s in c.marks)):
        return False
    stems, dots = a.stems_of(c.g, c.marks)
    if stems and len(dots) == len(c.marks) and not a.bars_of(c.g):
        a.symbols[:] = [s for s in a.symbols if id(s) not in dots]
        a.symbols += stems
        return True
    return False


_HEAT_PLOT_FRAC = 0.5  # a heat map's tiles over half the plot: no bar chart (2510.06844v1-047)


_RARE_BARS = 2           # bars of a colour that two bars or fewer have (diss_finalfinal-101: one median, one mean)
_RARE_AMONG = 10         # among ten times as many of another colour (81)
_KEY_FLOOR_PT = 1.0      # a key column beside a plot stands on its floor: within 1 pt (WRL-98-9-098: 0.0)
_KEY_BESIDE_FRAC = 0.25  # and starts within a quarter of the plot's width right of it (WRL-98-9-098: 0.05)


def _key_columns_beside(a: Assembly, g: GraphOut) -> list[Symbol]:
    """Filled boxes standing on the plot's floor just right of it, as bars
    (cx, cy at the top, size the width, base the foot) for
    line_naming.overpainted_keys: a legend's keys painted one over another
    from the axis up, beside the plot (WRL-98-9-098)."""
    x0, y0, x1, _y1 = g["rect"]
    out: list[Symbol] = []
    for p in a.paths_near(g):
        if not p.fill or p.fill_rgb is None:
            continue
        b = path_bbox(p)
        if abs(b[1] - y0) <= _KEY_FLOOR_PT and x1 <= b[0] <= x1 + _KEY_BESIDE_FRAC * (x1 - x0) and b[3] > b[1]:
            out.append(Bar(shape="rectangle", cx=(b[0] + b[2]) / 2, cy=b[3], size=b[2] - b[0],
                        base=b[1], rgb=p.fill_rgb, idx=p.idx))
    return out


def _bar_chart(a: Assembly, c: Chart) -> bool:
    """A graph without markers whose bars are found: the bars (with the
    tick marks across rows of horizontal bars), less rectangles that are
    short bars' outlines; a second row of x labels names groups of bars."""
    g = c.g
    bars = a.bars_of(g) if c.bars is None else c.bars
    # (no legend's keys: line_naming.swatch_bars)
    painted, painted_names, painted_order = overpainted_keys(bars, a.texts)
    # (or such a column beside the plot, on its floor: WRL-98-9-098's keys
    # just right of each chart, outside its box)
    if not painted_names:
        _, painted_names, painted_order = overpainted_keys(_key_columns_beside(a, g), a.texts)
    keys = swatch_bars(bars, a.texts) | painted
    if keys:
        bars = [b for b in bars if id(b) not in keys]
    # (bars named by such keys, by colour: WRL-98-9-012's white "Cold")
    for b in bars:
        if (rgb := b.rgb) is not None and (nm := painted_names.get(tuple(round(c, 3) for c in rgb))):
            a.line_names[id(b)] = nm
    # (and those of a colour two keys show, by the layer under them)
    if painted_order:
        name_by_stack_order(bars, painted_order, a.line_names)
    # (bars of a colour few bars have, among many of another, named by a
    # legend's line samples of their colour: diss_finalfinal-101's
    # histograms, the bins holding the median and the mean drawn orange
    # and red, the legend's samples lines of those colours)
    counts: dict[tuple[float, ...], int] = {}
    for b in bars:
        if (rgb := b.rgb) is not None:
            counts[tuple(rgb)] = counts.get(tuple(rgb), 0) + 1
    most = max(counts.values(), default=0)
    rare = [b for b in bars if (rgb := b.rgb) is not None and b.base is not None and id(b) not in a.line_names and
            counts[tuple(rgb)] <= _RARE_BARS and most >= _RARE_AMONG * counts[tuple(rgb)]]
    if rare:
        upright: list[LineSeries] = [{"pts": pts, "points": pts, "rgb": b.rgb, "dashed": False, "width": None, "idx": b.idx}
                                     for b in rare for pts in ([(b.cx, b.foot()), (b.cx, b.cy)],)]
        thin = rare
        for i, nm in legend_for_lines(upright, a.paths, a.texts, g["rect"], page=a.page).items():
            a.line_names[id(thin[i])] = nm
    # (no bars in a heat map, its tiles over half the plot: a facet strip's
    # box against its side - 2510.06844v1-047's "AngularJS" strip by the
    # Kaiaulu panel; rectangles found there still finish the graph, no
    # line read from the cells' frames - rationality-handbook-244)
    if bars and any(overlap_area(b, g["rect"]) > _HEAT_PLOT_FRAC * rect_area(g["rect"])
                    for b in map_boxes(a.page)):
        return True
    a.symbols += bars
    a.symbols += _row_ticks(g, bars, a.paths)
    if not bars:
        return False
    # (rectangles that are short bars' outlines, centred on a bar and as
    # wide, go: 2020.01.30.927558.full-048)
    across = BarsAcross(bars)
    # (and squares: a short bar's outline as long as thick - 2311.12139-
    # 014's black first pieces of a count of 1, read as open squares)
    outl = {id(s) for s in a.symbols if s.shape in ("rectangle", "square") and not s.marker and
            any(abs(s.size - b.size) <= _OUTLINE_WIDTH * b.size and on_bar(s, b) for b in across.near(s))}
    if outl:
        a.drop(outl)
    # a second row of x labels naming groups of bars; categories that each
    # stand for a set of groups
    label_bar_groups(g, bars, a.texts)
    group_categories(g, bars)
    groups_on_numbers(g, bars)
    unlabelled_groups(g, bars)
    unlabelled_categories(g, bars)
    unlabelled_rows(g, bars)
    _line_over_bars(a, c, bars)
    return True


_OVER_BARS_VERTICES = 2  # a line over bars: two vertices or more (2309.04414v1-003's fitted dashed lines: 2 and 3; ab-testing-p-hacking-029's curves: 100)
_OVER_BARS_BENT_VERTICES = 5  # one of under 5 corners rising or falling all the way (s10664-023-10339-2-027: a peak of 3)
_OVER_BARS_CURVE_VERTICES = 10  # a curve of the bars' colour: 10 vertices or more (diss_finalfinal-101: 30)
_OVER_BARS_STEP_PT = 0.1   # x rising by over 0.1 pt at each (no upright bar edge)
_OVER_BARS_FLAT_FRAC = 0.1  # but at a tenth of its vertices (diss_finalfinal-101: 1 in 30; a row of bar edges: half)
_OVER_BARS_SPAN = 0.5    # running on along x over half the plot or more (0.98)
_OVER_BARS_RISE_PT = 1.0  # rising or falling by 1 pt or more (1-s2.0-S2001037021003627-main's level guide: 0)


def _line_over_bars(a: Assembly, c: Chart, bars: list[Symbol]) -> None:
    """A line drawn over bars, read against the second scale (2607.25333v1-
    009: a histogram with its cumulative percentage drawn as an orange line,
    the right scale's labels orange): the line series of a colour that no
    bar has and that the second scale's labels are drawn in."""
    g = c.g
    barcols = {tuple(round(v, 3) for v in rgb) for b in bars if (rgb := b.rgb)}
    cols = {tuple(round(v, 3) for v in rgb) for _, tx in g["y2"]["labels"] if (rgb := label_rgb(tx))} \
        if "y2" in g else set()
    if not cols - {(0.0, 0.0, 0.0)}:
        # (on one scale: a line of a colour no bar has, running on along
        # x over half the plot or more - a fitted density over a
        # histogram, ab-testing-p-hacking-029's black beta-uniform fit,
        # 2309.04414v1-003's dashed exponential and Laplace fits; not a
        # reference line, straight across or up; so too with a second
        # scale labelled in black, Derex_Mesoudi_TICS_2020 page 3's
        # density over a histogram of counts, the scale it is read on
        # left to twin_axes)
        w = g["rect"][2] - g["rect"][0]
        last_bar = max((b.idx for b in bars), default=-1)
        fits = []
        for ln in a.line_series(g):
            pts, rgb = ln["points"], ln["rgb"]
            if rgb is None or len(pts) < _OVER_BARS_VERTICES:
                continue
            xs = [q[0] for q in pts]
            # (of the bars' colour only as a smooth curve: x rising at every
            # vertex, no upright run of bar edges - diss_finalfinal-101's
            # blue exponential fits over blue bars, 30 vertices)
            # (a repeated vertex or two aside: diss's curves repeat one)
            # (and no outline of bars: one piece drawn after every bar, few
            # segments level or upright)
            if tuple(round(v, 3) for v in rgb) in barcols and not (
                    len(pts) >= _OVER_BARS_CURVE_VERTICES and all(q >= p for p, q in zip(xs, xs[1:])) and
                    ln.get("pieces", 1) <= 1 and ln["idx"] > last_bar and
                    sum(1 for p, q in zip(pts, pts[1:]) if abs(q[0] - p[0]) <= _OVER_BARS_STEP_PT or
                        abs(q[1] - p[1]) <= _OVER_BARS_STEP_PT) <= _OVER_BARS_FLAT_FRAC * len(xs)):
                continue
            ys = [q[1] for q in pts]
            # (not level: 1-s2.0-S2001037021003627-main's grey guide line
            # across its timeline, a vertex every four years)
            # (of few corners, straight one way: a peak of three is a
            # chain of bar edges - s10664-023-10339-2-027's)
            few = len(pts) < _OVER_BARS_BENT_VERTICES
            steady = all(q >= p for p, q in zip(ys, ys[1:])) or all(q <= p for p, q in zip(ys, ys[1:]))
            if max(xs) - min(xs) >= _OVER_BARS_SPAN * w and all(q >= p for p, q in zip(xs, xs[1:])) and \
                    max(ys) - min(ys) >= _OVER_BARS_RISE_PT and (steady or not few):
                fits.append(ln)
        fits = fits or dashed_curves_over_bars(g, c.near)
        if fits:
            c.series = fits
            a.add_line_points(g, fits)
        return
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
        at: dict[tuple[float, ...], list[float]] = {}
        for ln in c.series:
            # (a line of no colour, painted by a pattern, keys as none)
            at.setdefault(tuple(ln["rgb"] or ()), []).extend(q[0] for q in ln["points"])
        stems = [st for st in stems if not any(
            abs(st.cx - x) <= _STEM_ON_LINE_PT for x in at.get(tuple(st.rgb or ()), ()))]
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
    ESEUR-213's), or of the line's own colour, no grey (pdf-stress seed
    26's 84f49896cb39)."""
    pw = g["rect"][2] - g["rect"][0]
    # (not the x axis's description at its end: 2001.10488v4-210's "n",
    # just past the axis, by a line running along its foot)
    ends = {id(t) for t in end_texts(g["x"], texts)}
    for k, ln in enumerate(series):
        (lx, ly), (rx, ry) = ln["points"][0], ln["points"][-1]
        found = set()
        for t in texts:
            words = t.text.strip()
            # (a word of no letters is no name: BranchingProcesses-255's
            # "???", a label of the next plot's scale in a font with no
            # character map, past the ends of panel (a)'s lines)
            if not words or t.value is not None or t.rotated or id(t) in ends or                     not any(ch.isalpha() for ch in words):
                continue
            s = t.size
            b = t.bbox
            own = t.rgb is not None and is_coloured(t.rgb) and t.rgb == ln["rgb"]
            if short and not own and (len(words) > _END_NAME_CHARS or b[2] - b[0] > _END_NAME_WIDTH * pw):
                continue
            if (0 <= lx - b[2] <= _SLOPE_NAME_EMS * s and abs(t.center[1] - ly) <= _SLOPE_LEVEL_EMS * s) or \
                    (0 <= b[0] - rx <= _SLOPE_NAME_EMS * s and abs(t.center[1] - ry) <= _SLOPE_LEVEL_EMS * s):
                found.add(words)
        if len(found) == 1:
            name = found.pop()
            for sym in sym_of.get((id(g), k), ()):
                line_names[id(sym)] = name
                sym.series_name = name


_EDGE_ON_PT = 0.05   # a band's outline: its vertices on the band's within 0.05 pt (technology-and-development-exploration-data-034: 0.00)


def _traces_edge(ln: LineSeries, bands: list[list[Symbol]]) -> bool:
    """Is a line the drawn edge of a confidence band, a vertex at each of its:
    ggplot2's geom_ribbon with a colour strokes both (technology-and-
    development-exploration-data-034)?  The band's points give it."""
    for pts in bands:
        for shape in ("band-upper", "band-lower"):
            edge = [(s.cx, s.cy) for s in pts if s.shape == shape]
            # (the line's further vertices are where the band has no width)
            if edge and all(any(math.dist(p, q) <= _EDGE_ON_PT for q in ln["points"]) for p in edge):
                return True
    return False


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
    c.series = [ln for ln in c.series if not _traces_edge(ln, c.bands)]
    a.add_line_points(c.g, c.series)
    # (any line, not only a slope chart's: a line labelled at its end, the
    # word just past it - matplotlib's inline legends, pdf-stress bundle of
    # 2026-12-15, seed 5, 86f82f45f443: its last point was read as a key)
    if c.series:
        _name_slope_lines(c.g, c.series, a.texts, a.sym_of, a.line_names, short=not slopes)
        # (and a family of curves labelled by words beside them)
        name_tagged_curves(a, c.g, c.series)
    add_reference_lines(c.g, a.paths, a.texts, a.line_names, a.symbols)
    return True


ChartStep = Step[Callable[[Assembly, Chart], bool]]
CHART_STEPS: list[ChartStep] = [Step(name, fn, fn.__doc__) for name, fn in (
    ("timeline_events", _timeline_events), ("arrows", _arrows), ("beans", _beans), ("violins", violin_plots), ("ridgelines", _ridgelines), ("density_medians", _density_medians), ("stacked_areas", _stacked_areas), ("cut_lines", _cut_lines), ("confidence_bands", _confidence_bands), ("baseline_areas", _baseline_areas), ("letter_values", letter_value_plots), ("box_plots", box_plots),
    ("price_days", _price_days),
    ("stem_dots", _stem_dots), ("short_bars", short_bars), ("marks_outside", marks_outside),
    ("marker_chart", marker_chart), ("bar_chart", _bar_chart), ("stem_chart", _stem_chart),
    ("line_chart", _line_chart))]


def add_bars_and_lines(graphs: list[GraphOut], symbols: list[Symbol], paths: list[Path], texts: list[Text],
                       reportable: Callable[[Symbol, GraphOut, float], bool], *, page: Page) -> dict[int, str]:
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
    done_by: dict[str, int] = {}
    charts: list[Chart] = []
    for g in graphs:
        c = Chart(a, g)
        charts.append(c)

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
    for g, series, _names in a.line_sets:
        name_valued_curves(a, g, series)
        name_contours(a, g, series)
    a.share_line_names()
    add_expected_lines(a, charts)
    if getattr(page, "debug", False) and done_by:
        print("[debug] page {} chart steps: {}".format(
            page.number, ", ".join(f"{st.name} {int(done_by[st.name])}" for st in CHART_STEPS
                                   if st.name in done_by)), file=sys.stderr)
    return a.line_names


