"""What the chart steps of a page share (charts.assemble): the page's
graphs, symbols, paths and texts, each graph's markers and bars, the
paths near each plot and the line series named so far (Assembly), and
one graph as the steps see it (Chart)."""

from __future__ import annotations

from array import array
from collections.abc import Sequence
from typing import TYPE_CHECKING, Callable, Literal

from ..geometry import rect_area, subpath_bbox, union_box
from ..graphs import graph_for_symbol, graph_locator
from ..graphs.lookup import graphs_at
from ..graphs.nongraphs import labelled_box
from ..marks.line_styles import pieces_name
from ..model import RGB, Box, GraphOut, LineSeries, Path, Symbol, Text
from ..observe import found
from ..parts import parts_of, untiled
from ..spatial import DisjointSets
from . import find_bars, find_line_series, find_stems
from .bar_rules import printed_zeros
from .line_legend import legend_for_lines
from .strokemarks import censor_ticks, short_strokes, tick_symbols

if TYPE_CHECKING:
    from ..page import Page

# a graph's line series and the names its legend gives them ({series number: name})
LineSet = tuple[GraphOut, list[LineSeries], dict[int, str]]

Across = Literal["cx", "cy"]     # (the coordinate across a bar: x of an upright one)

_OUTSIDE_CROWD = 100  # markers outside a box are its own unless 100 or more
_NEAR_PLOT_FRAC = 0.1  # paths near a plot: within a tenth of its size
_STOP_MAX_PT = 4.0     # a full stop is 4 pt across or less (a4614f1292a6: 1.6, in 16 pt type)
_STOP_SQUARE = 0.3     # and as high as wide within 30% (0.25, on a foot 0.4 pt up)
_NEAR_PLOT_PT = 5.0    # and 5 pt


class Assembly:
    """What the steps share for one page: the graphs, the symbols (extended
    in place), the paths and texts, each graph's markers, the bars found
    (asked for up to three times), the paths near each plot, and the line
    series named so far."""

    def __init__(self, graphs: list[GraphOut], symbols: list[Symbol], paths: list[Path], texts: list[Text],
                 reportable: Callable[[Symbol, GraphOut, float], bool], page: Page) -> None:
        self.graphs, self.symbols, self.paths, self.texts, self.page = graphs, symbols, paths, texts, page
        self.line_names: dict[int, str] = {}
        self._squares: list[Symbol] | None = None    # (squares(): made when first asked for)
        self.line_sets: list[LineSet] = []            # the line series of each graph and their names
        self.sym_of: dict[tuple[int, int], list[Symbol]] = {}  # the symbols of each line
        self.owner: dict[int, list[Symbol]] = {}
        outside: dict[int, list[Symbol]] = {}
        locate = graph_locator(graphs, page=page)
        for s in symbols:
            if s.shape != "rectangle" or s.marker:
                d, g = locate(s)
                if not reportable(s, g, d):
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
        self.found: dict[int, list[Symbol]] = {}   # id(graph) -> its bars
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
                self.near_boxes.extend(union_box(bs))

    def squares(self) -> list[Symbol]:
        """The page's square and rectangle symbols (made once)."""
        if self._squares is None:
            self._squares = [s for s in self.symbols if s.shape in ("square", "rectangle")]
        return self._squares

    def bars_of(self, g: GraphOut) -> list[Symbol]:
        if id(g) not in self.found:
            facts = self.page.text_facts

            def full_stop(b: Symbol) -> bool:
                # (the point of an outlined number read, a small square on
                # the plot's foot: pdf-stress seed 21's a4614f1292a6)
                return b.size <= _STOP_MAX_PT and abs(abs(b.cy - b.foot(b.cy)) - b.size) <= _STOP_SQUARE * b.size and \
                    (b.idx, 0) in facts.outlined_parts and (b.idx, 0) not in facts.blob_parts

            def owned(b: Symbol) -> bool:
                """Is a bar this graph's: its end in it, or its foot, the
                end behind an inset (eee4dd9151b3, pdf-stress seed 1: two
                of seven bars were lost)?"""
                if graph_for_symbol(self.graphs, b, page=self.page)[1] is g:
                    return True
                x0, y0, x1, y1 = g["rect"]
                at = (x0 if b.base_x is None else b.base_x, b.cy) if b.horizontal else (b.cx, b.foot(y0))
                # (the foot in this graph alone, the end in it too)
                if not (x0 <= b.cx <= x1 and y0 <= b.cy <= y1 and
                        [h["rect"] for h in graphs_at(self.graphs, at[0], at[1], page=self.page)] == [g["rect"]]):
                    return False
                b.clip = g["rect"]
                return True
            self.found[id(g)] = [b for b in find_bars(g, self.plain) if not full_stop(b) and owned(b)]
            self.found[id(g)] += printed_zeros(g, self.found[id(g)], self.texts)
        return [b.copy() for b in self.found[id(g)]]

    def paths_near(self, g: GraphOut) -> list[Path]:
        x0, y0, x1, y1 = g["rect"]
        m = _NEAR_PLOT_FRAC * max(x1 - x0, y1 - y0) + _NEAR_PLOT_PT
        lx, hx, ly, hy = x0 - m, x1 + m, y0 - m, y1 + m
        a = self.near_boxes
        # (a scan, not a spatial index: over all the test PDFs this took
        # 1.2 s in 737 s - FSE21-010's 36 panels 0.11 s)
        return [p for k, p in enumerate(self.near_paths)
                if a[4 * k] <= hx and a[4 * k + 2] >= lx and a[4 * k + 1] <= hy and a[4 * k + 3] >= ly]

    def line_series(self, g: GraphOut, among: list[Path] | None = None) -> list[LineSeries]:
        """The graph's data lines (charts.lines.find_line_series), less
        those inside the plot of a graph found within it (an inset), and
        never of a heat map's tiles (2510.06844v1-047: cells of one colour
        down a column chained into "dashed lines"); `among`: of these
        paths only."""
        x0, y0, x1, y1 = g["rect"]
        insets = [h["rect"] for h in self.graphs if h is not g and
                  x0 <= h["rect"][0] and h["rect"][2] <= x1 and y0 <= h["rect"][1] and h["rect"][3] <= y1 and
                  rect_area(h["rect"]) < rect_area(g["rect"])]
        tiles = (pt := parts_of(self.page)).tile_paths | pt.pattern_paths
        paths = self.paths if among is None else among
        if tiles:
            paths = [p for p in paths if p.idx not in tiles]
        return find_line_series(g, paths, insets)

    def stems_of(self, g: GraphOut, marks: Sequence[Symbol]) -> tuple[list[Symbol], set[int]]:
        stems, dots = find_stems(g, self.paths, marks)
        return [s for s in stems if graph_for_symbol(self.graphs, s, page=self.page)[1] is g], dots

    def add_line_points(self, g: GraphOut, series: list[LineSeries]) -> None:
        """A graph's line series named by its legend, their vertices added to
        `symbols` as points of shape "line", and the ticks across each line in
        its colour (censored times on a survival curve: strokemarks.censor_ticks)
        as points of shape "tick" in its series."""
        paths, texts, line_sets, sym_of, line_names = self.paths, self.texts, self.line_sets, self.sym_of, self.line_names
        symbols, graphs, page = self.symbols, self.graphs, self.page
        # (markers, not rectangles: a rectangle amid a dashed sample's dashes
        # is a stubby dash of it - ssrn-282172-031's Baseline)
        markers = [(sy.cx, sy.cy) for sy in symbols
                   if sy.shape not in ("line", "tick", "rectangle") and sy.size > 0]
        names = legend_for_lines(series, paths, texts, g["rect"], page=page, labelled=reach_box(g, graphs), grid="facet" in g,
                                 markers=markers)
        line_sets.append((g, series, names))
        if page.observers:
            found(page, "line series", series=series, names=names, texts=texts, rect=g["rect"])
        strokes = short_strokes(paths, g["rect"]) if series else []
        for k, line in enumerate(series):
            ticks = tick_symbols(censor_ticks(line, strokes, g["rect"])) if strokes else []
            for tick in ticks:
                if line.get("clip"):
                    tick.clip = line["clip"]
                if k in names:
                    line_names[id(tick)] = names[k]
                sym_of.setdefault((id(g), k), []).append(tick)
                symbols.append(tick)
            # (gathered from dashes drawn as shapes: no path tells its style)
            style = pieces_name(line["dash_lens"]) if line.get("dashed") and line.get("dash_lens") and "steps" in line else ""
            for q in line["points"]:
                sym: Symbol = Symbol(shape="line", cx=q[0], cy=q[1], size=0.0,
                               filled=False, rgb=line["rgb"], idx=line["idx"])
                sym.line_style = style
                if line.get("clip"):
                    # (a vertex clipped out of view stays with its graph)
                    sym.clip = line["clip"]
                else:
                    # (and a line drawn unclipped with the graph it was found
                    # in: 0609184v2-003's inset curve, its last vertex 0.1 pt
                    # past the inset's box, was put in the main graph)
                    sym.clip = g["rect"]
                if k in names:
                    line_names[id(sym)] = names[k]
                sym_of.setdefault((id(g), k), []).append(sym)
                symbols.append(sym)

    def share_line_names(self) -> None:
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
        line_sets, sym_of, line_names = self.line_sets, self.sym_of, self.line_names
        named = [(g, ser, nm) for g, ser, nm in line_sets if nm]
        if not named:
            return
        # graphs joined by shared axes (each graph joined to the first that had
        # its x axis or its y axis: one pass, not every pair)
        gs = [g for g, _s, _n in line_sets]
        sets = DisjointSets(len(gs))
        first: dict[int, int] = {}
        for i, g in enumerate(gs):
            for ax in (g["x"], g["y"]):
                j = first.setdefault(id(ax), i)
                if j != i:
                    sets.union(j, i)
        at = {id(g): i for i, g in reversed(list(enumerate(gs)))}
        for g, series, names in line_sets:
            if not series or len(names) >= len(series):
                continue
            keys: dict[tuple[bool, RGB | None], set[str]] = {}
            for h, ser, nm in named:
                if sets.find(at[id(h)]) != sets.find(at[id(g)]):
                    continue
                for k, n in nm.items():
                    keys.setdefault((ser[k]["dashed"], ser[k]["rgb"]), set()).add(n)
            own = set(names.values())
            for k, line in enumerate(series):
                if k in names:
                    continue
                shared = keys.get((line["dashed"], line["rgb"]))
                if shared and len(shared) == 1 and not shared & own:
                    for sym in sym_of.get((id(g), k), ()):
                        line_names[id(sym)] = next(iter(shared))

    def drop(self, gone: set[int]) -> None:
        """Take the symbols whose ids are in `gone` out (in place)."""
        self.symbols[:] = [s for s in self.symbols if id(s) not in gone]
        self._squares = None


class Chart:
    """One graph as the steps see it: its markers (a step may clear them),
    its bars once asked for, and the paths near its plot."""

    def __init__(self, a: Assembly, g: GraphOut) -> None:
        self.g = g
        self.marks = a.owner.get(id(g), [])
        self.bars: list[Symbol] | None = None
        self.near = a.paths_near(g)
        self.series: list[LineSeries] = []      # its line series (the line_chart step)
        self.bands: list[list[Symbol]] = []     # its confidence bands' points


def reach_box(g: GraphOut, graphs: list[GraphOut]) -> Box:
    """Where a graph's legend is looked for from: the graph with its axis
    labels, or, for a panel of a facet grid, the whole grid with its
    labels (FSE21-010's legends under each lattice of 18 panels: the
    upper panels' legend 60 pt below their own boxes)."""
    f = g.get("facet")
    if f is None:
        return labelled_box(g)
    return union_box([labelled_box(h) for h in graphs if h.get("facet", {}).get("grid") == f["grid"]] or
                     [labelled_box(g)])
