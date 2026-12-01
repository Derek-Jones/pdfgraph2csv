"""Assembling a page's charts: for each graph its bars, stacked areas,
violins, box plots, stems or line vertices, beside or instead of the
marker symbols found (the readers of this package, called graph by graph;
pipeline.extract_page calls add_bars_and_lines once per page)."""

from ..geometry import subpath_bbox
from ..graphs import graph_for_symbol
from ..grouplabels import group_categories, label_bar_groups, unlabelled_categories
from ..legend import legend_for_lines
from ..parts import untiled
from ..spatial import SortedIndex
from . import find_bars, find_boxes, find_line_series, find_stacked_areas, find_stems, find_violins
from .reflines import reference_lines


_ON_BAR_FRAC = 0.3  # a shape on a bar: centred within 30% of its width


class _BarsAcross:
    """Bars sorted by their middle across (x for upright bars, y for
    horizontal ones), so that a shape looks only at those it may be
    centred on (_on_bar: within 30% of a bar's width) - every shape against
    every bar took ten minutes on gopinath2014mutations-004's 9 000 bars."""

    def __init__(self, bars):
        self.sides = []
        for horizontal in (False, True):
            j = "cy" if horizontal else "cx"
            mine = SortedIndex([b for b in bars if bool(b.get("horizontal")) == horizontal],
                               key=lambda b, j=j: b[j])
            if mine:
                reach = _ON_BAR_FRAC * max(b["size"] for b in mine.items)
                self.sides.append((j, mine, reach))

    def near(self, s):
        for j, mine, reach in self.sides:
            yield from mine.between(s[j] - reach, s[j] + reach)


_ON_BAR_PT = 0.5  # between its foot and end within 0.5 pt


def _on_bar(s, b):
    """Is shape s centred on bar b (its middle across the bar within 30%
    of the bar's width, along it between its foot and its end)?  For a
    horizontal bar, across is y (2020.01.30.927558.full-026: a short bar's
    outline, as tall as long, taken for a square)."""
    j, k = ("cy", "cx") if b.get("horizontal") else ("cx", "cy")
    end, foot = b[k], b.get("base", b[k])
    return abs(s[j] - b[j]) <= _ON_BAR_FRAC * b["size"] and \
        min(end, foot) - _ON_BAR_PT <= s[k] <= max(end, foot) + _ON_BAR_PT


def _bar_outline(s, b):
    """Is square s the outline of upright bar b - its box the bar's (within
    0.5 pt), whatever step drew it?  heuristics-improve-precision-
    erroneous-010's segment 16.6 pt tall on a bar 17 pt wide: pgfplots
    fills all the bars of a series in one path, then strokes each, four
    steps after."""
    if b.get("horizontal") or "base" not in b:
        return False
    return abs(s["cx"] - b["cx"]) <= _ON_BAR_PT and abs(s["size"] - b["size"]) <= _ON_BAR_PT and \
        abs(s["cy"] - (b["cy"] + b["base"]) / 2) <= _ON_BAR_PT


_OUTSIDE_CROWD = 100  # markers outside a box are its own unless 100 or more
_IN_BOX_PT = 0.5      # a mark in a box (violin, box plot): within 0.5 pt
_BARS_OVER = 3        # bars outnumber other squares 3 to 1
_STEM_ON_LINE_PT = 0.5  # a stem at a line's vertex (within 0.5 pt) is its error bar
_LONE_MARKS = 2        # a mark or two among lines is a note on them
_LONE_MARKS_LINES = 3  # (among three lines or more of other colours)
_TWIN_BARS_MIN = 3    # 3 bars or more under line series
_OUTLINE_WIDTH = 0.2  # a bar's outline as wide within 20%


_NEAR_PLOT_FRAC = 0.1  # paths near a plot: within a tenth of its size
_NEAR_PLOT_PT = 5.0    # and 5 pt


def add_bars_and_lines(graphs, symbols, paths, texts, reportable=None, *, page):
    """Graphs without marker symbols: report their bars (bar charts,
    histograms) or, failing that, the vertices of their data lines, so that
    such graphs still give their data.  Short bars that look like squares
    are bars too.  Extends `symbols` in place; returns {id(line vertex
    symbol): series name from a line legend}.  Only shapes that could be
    reported as the graph's points count as its markers (`reportable`):
    the circles of a diagram in the other column of
    Statistical_Test_Coverage_for_Linux's pages 6 and 11, nearest to the
    page's only graph, hid its curve."""
    line_names = {}
    line_sets, sym_of = [], {}     # (graph, series, names) and the symbols of each line
    owner = {}
    outside = {}
    for s in symbols:
        if s["shape"] != "rectangle" or s.get("marker"):
            d, g = graph_for_symbol(graphs, s)
            if reportable is not None and not reportable(s, g, d):
                continue
            (outside if d > 0 else owner).setdefault(id(g), []).append(s)
    # markers outside a graph's box are its own unless they crowd there
    # (100 or more, over twice as many as inside): a drawing beside the
    # plot (the networks above 2204.07073-010's bars), reported, but no
    # reason to leave out the bars inside
    for gid, outs in outside.items():
        if len(outs) < _OUTSIDE_CROWD or len(outs) <= 2 * len(owner.get(gid, ())):
            owner.setdefault(gid, []).extend(outs)

    plain = untiled(paths, page)

    found = {}                    # id(graph) -> its bars (asked for up to three times)

    def bars_of(g):
        if id(g) not in found:
            found[id(g)] = [b for b in find_bars(g, plain) if graph_for_symbol(graphs, b)[1] is g]
        return [dict(b) for b in found[id(g)]]

    # (the stacked-area, violin and box finders see only the paths near
    # each plot: they read pieces inside it, within a point or 1% of its
    # size, and no.ntnu_inspera_146721987_149459097-060's ten scatter plots
    # of 117 000 dots each read every dot ten times - 12 s)
    boxes_of = []
    for p in paths:
        bs = [subpath_bbox(sp) for sp in p["subpaths"]]
        if bs:
            boxes_of.append((p, (min(b[0] for b in bs), min(b[1] for b in bs),
                                 max(b[2] for b in bs), max(b[3] for b in bs))))

    def paths_near(g):
        x0, y0, x1, y1 = g["rect"]
        m = _NEAR_PLOT_FRAC * max(x1 - x0, y1 - y0) + _NEAR_PLOT_PT
        return [p for p, b in boxes_of if b[0] <= x1 + m and b[2] >= x0 - m and b[1] <= y1 + m and b[3] >= y0 - m]

    def stems_of(g, marks):
        stems, dots = find_stems(g, paths, marks)
        return [s for s in stems if graph_for_symbol(graphs, s)[1] is g], dots

    for g in graphs:
        marks = owner.get(id(g), [])
        bars = None
        # a stacked area chart: the bands' tops, whatever marks there are
        # (economies-open-intelligence-005's legend circles stay keys)
        near = paths_near(g)
        areas = find_stacked_areas(g, near)
        if areas:
            symbols += [a for a in areas if graph_for_symbol(graphs, a)[1] is g]
            continue
        # violin plots with inner boxes: five points each, instead of the
        # marks their strokes made
        violins = find_violins(g, near)
        if violins:
            gone = {id(s) for s in marks if any(
                r[0] - _IN_BOX_PT <= s["cx"] <= r[2] + _IN_BOX_PT and r[1] - _IN_BOX_PT <= s["cy"] <= r[3] + _IN_BOX_PT
                for r, _ in violins)}
            symbols[:] = [s for s in symbols if id(s) not in gone]
            for _, pts in violins:
                symbols += pts
            continue
        # a box plot: its boxes, instead of the square/rectangle "markers"
        # their rectangles made; other markers (outliers) stay
        boxes = find_boxes(g, near)
        if boxes:
            def in_box(s, boxes=boxes):
                return s["shape"] in ("square", "rectangle") and any(
                    r[0] - _IN_BOX_PT <= s["cx"] <= r[2] + _IN_BOX_PT and r[1] - _IN_BOX_PT <= s["cy"] <= r[3] + _IN_BOX_PT
                    for r, _ in boxes)
            gone = {id(s) for s in marks if in_box(s)}
            symbols[:] = [s for s in symbols if id(s) not in gone]
            for _, pts in boxes:
                symbols += pts
            continue
        # the only marks are the dots of stems of no height (a stem plot,
        # jordan-teh-026): the stems are the data, unless there are bars
        if marks and all(s["shape"] == "circle" and s["size"] <= 1.0 for s in marks):
            stems, dots = stems_of(g, marks)
            if stems and len(dots) == len(marks) and not bars_of(g):
                symbols[:] = [s for s in symbols if id(s) not in dots]
                symbols += stems
                continue
        # (and so are the thin segments of stacked bars taken for dash
        # markers: Memory_systems_cacheDRAMdisk-051)
        if marks and all(s["shape"] in ("square", "rectangle", "cross", "plus") for s in marks):
            bars = bars_of(g)
            bar_paths = {b["idx"] for b in bars}
            # (by place too: a square of a bar's fill and outline may carry
            # the outline's path - VaskeBeaman2006-Lessonslearned-003's bars
            # of 1, as tall as wide, the outline drawn right after the fill)
            # (a cross on a bar no longer than it is its error bar over the
            # bar's edge: a bar of almost nothing with its error bar,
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
            # (squares outside the plot in the bars' colours are their
            # legend's keys, and count for nothing: 2408.10327v1-008's
            # charts each name every bar by a legend of as many keys)
            colours = {b["rgb"] for b in bars}
            x0, y0, x1, y1 = g["rect"]
            short_ids = {id(t) for t in short}
            keys = [s for s in marks if s["shape"] in ("square", "rectangle") and s.get("rgb") in colours
                    and id(s) not in short_ids and
                    not (x0 <= s["cx"] <= x1 and y0 <= s["cy"] <= y1)]
            # short bars taken for squares are bars; squares that are no
            # bars (legend keys of the bar colours) stay, if the bars are
            # most of the shapes
            if bars and (len(short) == len(marks) or
                         len(bars) >= _BARS_OVER * (len(marks) - len(short) - len(keys))):
                # (and a square drawn by a bar's own path is that bar, if
                # it was not counted among the marks: 2408.10327v1-008's
                # bars of 14 and 22, as tall as wide)
                gone = short_ids | {
                    id(s) for s in symbols if s["shape"] in ("square", "rectangle") and s["idx"] in bar_paths
                    and graph_for_symbol(graphs, s)[1] is g}
                symbols[:] = [s for s in symbols if id(s) not in gone]
                marks = []
        x0, y0, x1, y1 = g["rect"]
        if marks and not any(x0 <= m["cx"] <= x1 and y0 <= m["cy"] <= y1 for m in marks):
            # (markers all outside the plot are its legend's keys, or a
            # drawing beside it, and leave its bars or lines to be read -
            # s41586-025-09215-4-005's panels b and c, a '+' on each line
            # sample of the legend over the plot)
            marks = []
        if marks:
            # bars under line-and-marker series in a graph with a scale on
            # each side (Seongmin-PhD-036: R barplot()s with points() and
            # lines() of ratios over them): three or more bars standing on
            # the baseline are reported too, and squares that are short
            # bars (by path, or the outline drawn next to the fill) are no
            # markers
            # (only in a graph with a scale on each side: elsewhere square
            # markers and background grids pass for bars)
            if "y2" in g or "x2" in g:
                bars = bars_of(g) if bars is None else bars
            if ("y2" in g or "x2" in g) and len(bars) >= _TWIN_BARS_MIN:
                bar_paths = {b["idx"] for b in bars}
                short = {id(s) for s in marks if s["shape"] in ("square", "rectangle") and (
                    s["idx"] in bar_paths or any(
                        abs(s["idx"] - b["idx"]) == 1 and _on_bar(s, b) for b in bars))}
                symbols[:] = [s for s in symbols if id(s) not in short]
                symbols += bars
                label_bar_groups(g, bars, texts)
                group_categories(g, bars)
                unlabelled_categories(g, bars)
            # dashed lines across the plot named by the legend: reference
            # levels beside the marker series (agentic-compiler-auto-tuning-
            # reinforcement-learning-008's GRPO baselines)
            _add_reference_lines(g, paths, texts, line_names, symbols)
            if len(marks) > _LONE_MARKS:
                continue
            # a mark or two among many lines of other colours is a note on
            # them (J41-010's survival curves: a black dot where the
            # overall curve crosses 0.5); the lines are the data too
            series = [ln for ln in find_line_series(g, paths)
                      if ln["rgb"] not in {s.get("rgb") for s in marks}]
            if len(series) < _LONE_MARKS_LINES:
                continue
            _add_line_points(g, series, paths, texts, line_sets, sym_of, line_names, symbols, page=page)
            continue
        bars = bars_of(g) if bars is None else bars
        symbols += bars
        if bars:
            # (rectangles that are short bars' outlines, centred on a bar
            # and as wide, go: 2020.01.30.927558.full-048)
            across = _BarsAcross(bars)
            outl = {id(s) for s in symbols if s["shape"] == "rectangle" and not s.get("marker") and
                    any(abs(s["size"] - b["size"]) <= _OUTLINE_WIDTH * b["size"] and _on_bar(s, b) for b in across.near(s))}
            if outl:
                symbols[:] = [s for s in symbols if id(s) not in outl]
            # a second row of x labels naming groups of bars; categories
            # that each stand for a set of groups
            label_bar_groups(g, bars, texts)
            group_categories(g, bars)
            unlabelled_categories(g, bars)
            continue
        stems = stems_of(g, ())[0]
        series = find_line_series(g, paths)
        if stems and series:
            # (upright strokes at the vertices of a line of their colour are
            # its error bars, not stems: s41586-025-09215-4-005's panel c,
            # the grey control line's bars reaching its x axis)
            at = {}
            for ln in series:
                at.setdefault(tuple(ln["rgb"]), []).extend(q[0] for q in ln["points"])
            stems = [st for st in stems if not any(
                abs(st["cx"] - x) <= _STEM_ON_LINE_PT for x in at.get(tuple(st["rgb"] or ()), ()))]
        if stems:
            symbols += stems
            continue
        _add_line_points(g, series, paths, texts, line_sets, sym_of, line_names, symbols, page=page)
        _add_reference_lines(g, paths, texts, line_names, symbols)
    _share_line_names(line_sets, sym_of, line_names)
    return line_names


def _add_reference_lines(g, paths, texts, line_names, symbols):
    """Named dashed reference lines across graph g (charts.reflines): the
    two ends of each, as points of shape "line"."""
    for ref in reference_lines(g, paths, texts):
        for q in ref["points"]:
            sym = {"shape": "line", "cx": q[0], "cy": q[1], "size": 0.0,
                   "filled": False, "rgb": ref["rgb"], "idx": ref["idx"]}
            if ref.get("clip"):
                sym["clip"] = ref["clip"]
            line_names[id(sym)] = ref["name"]
            symbols.append(sym)


def _add_line_points(g, series, paths, texts, line_sets, sym_of, line_names, symbols, *, page):
    """A graph's line series named by its legend, their vertices added to
    `symbols` as points of shape "line"."""
    names = legend_for_lines(series, paths, texts, g["rect"], page=page)
    line_sets.append((g, series, names))
    for k, line in enumerate(series):
        for q in line["points"]:
            sym = {"shape": "line", "cx": q[0], "cy": q[1], "size": 0.0,
                   "filled": False, "rgb": line["rgb"], "idx": line["idx"]}
            if line.get("clip"):
                # (a vertex clipped out of view stays with its graph)
                sym["clip"] = line["clip"]
            if k in names:
                line_names[id(sym)] = names[k]
            sym_of.setdefault((id(g), k), []).append(sym)
            symbols.append(sym)


def _share_line_names(line_sets, sym_of, line_names):
    """Panels of one lattice share a legend: a graph whose lines found no
    legend of their own takes the names that a graph it shares an axis
    with (directly or through others: the same x or y axis, borrowed)
    found for lines of the same style and colour, when each such style and
    colour has one name only (2020.01.30.927558.full-012: "True value" and
    "Slider value" beside the upper right panel name the lines of all
    four)."""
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
        if names or not series:
            continue
        keys = {}
        for h, ser, nm in named:
            if id(h) not in groups[id(g)]:
                continue
            for k, n in nm.items():
                keys.setdefault((ser[k]["style"][0], ser[k]["rgb"]), set()).add(n)
        for k, line in enumerate(series):
            n = keys.get((line["style"][0], line["rgb"]))
            if n and len(n) == 1:
                for sym in sym_of.get((id(g), k), ()):
                    line_names[id(sym)] = next(iter(n))
