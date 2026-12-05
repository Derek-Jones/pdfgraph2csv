"""Naming the points: the steps of NAMING_STEPS, run in order on a page's
symbols once the graphs are known (legends, end names, data labels,
value columns, series, twin scales, error bars, heat map values, bar
lists).
"""

from __future__ import annotations

import math
import sys

from ..charts.valuecol import value_column
from ..naming.datalabels import add_data_labels
from ..naming.endnames import series_end_names
from ..charts.errbars import find_error_bars
from ..naming.barlist import bar_list_labels, category_value
from ..charts.colourbar import heatmap_values
from ..graphs import (
    graph_for_symbol)
from ..graphs.lookup import clip_graph
from ..read.interpreter import Interpreter
from ..naming.legend import SeriesNamer, find_page_legend, patch_swatches
from ..geometry import vertices
from ..text.items import parse_number
from ..model import BAND_SHAPES, Box, Graph, Point, Symbol, Text
from ..page import Page
from ..parts import parts_of
from ..output.rows import legend_looks, marker_sized
from ..graphs.twin_axes import twin_axes
from typing import Any, Callable, TYPE_CHECKING

if TYPE_CHECKING:
    pass


from ..options import Options


class NamingStep:
    """One step of naming and labelling: `run(naming)` changes the page's
    symbols or what names them; `why` says what it does."""

    __slots__ = ("name", "run", "why")

    def __init__(self, name: str, run: Callable[..., Any], why: str | None) -> None:
        self.name = name
        self.run = run
        self.why = why

    def __repr__(self) -> str:
        return "NamingStep(%r)" % self.name


class _Naming:
    """What the naming steps share for one page: the graphs, the symbols
    (changed in place), the texts and unread words, the note boxes, the
    drawing, the names of line series, and what the steps find - the
    legend, the names at series' ends, the series namer, the error bars."""

    def __init__(self, graphs: list[Graph], symbols: list[Symbol], texts: list[Text], blobs: list | list[dict], boxes: list[Box], it: Interpreter,
                 line_names: dict[int, str], opts: Options, page: Page) -> None:
        self.graphs, self.symbols, self.texts, self.blobs, self.boxes = graphs, symbols, texts, blobs, boxes
        self.it, self.line_names, self.opts, self.page = it, line_names, opts, page
        self.legend, self.end_names, self.errbars = {}, {}, {}
        self.namer: SeriesNamer | None = None     # (made by the series_namer step)

    def graph_of(self, s: Symbol) -> Graph:
        return graph_for_symbol(self.graphs, s)[1]


def _swatches(n: _Naming) -> None:
    """Bar-legend patches, too oblong to be markers, are swatches."""
    n.symbols += patch_swatches(n.it.paths, n.texts, n.graphs, [s for s in n.symbols if s["shape"] == "bar"],
                                parts_of(n.page))


def _past_caption(n: _Naming) -> None:
    """Symbols past a graph's caption are none of its points."""
    n.symbols[:] = _not_past_caption(n.graphs, n.symbols)


def _page_legend(n: _Naming) -> None:
    """The page's legends: each key's label (legend.page)."""
    n.legend = find_page_legend(n.symbols, n.texts, n.blobs, n.graphs, n.it.paths, page=n.page)
    # (a vertex of a line its legend sample already names is no key of
    # another label: 2406.11717v3-011's orange line, named by its sample,
    # passing behind the "pos -3" entry; a line named by a word beside one
    # of its vertices, with no sample of its own, keeps that key: ESEUR-intro)
    # (nor is the end of a slope chart's line named by the word beside it:
    # charts.assemble._name_slope_lines)
    n.legend = {i: v for i, v in n.legend.items()
                if not (n.symbols[i]["shape"] == "line" and id(n.symbols[i]) in n.line_names
                        and (n.line_names[id(n.symbols[i])] != v or n.symbols[i].get("series_name")))}
    if n.legend:
        n.legend = _drop_joined_keys(n.legend, n.symbols, n.it.paths)
    if n.opts.debug and n.legend:
        print("[debug] legend keys: %s" % sorted(set(n.legend.values())), file=sys.stderr)


_NOT_MARKERS = ("line", "bar", "stem", "tick", "tile", "area", "errorbar")   # (no markers: their own lines join them)
_JOIN_END_PT = 0.5     # a line's end on a marker's middle within 0.5 pt
_JOIN_LONG = 3         # the line over 3 marker sizes long
_JOINED_NAMES_MIN = 2  # lines named by their end labels: two or more


def _joined(points: list[int], symbols: list[Symbol], paths: list) -> dict[int, set[int]]:
    """For markers `points`: the markers each is joined to by a straight
    stroke of its colour, over three marker sizes long, from its middle to
    another marker of its shape and colour (within 0.5 pt at both ends)."""
    keys = {i: (symbols[i]["cx"], symbols[i]["cy"]) for i in points
            if symbols[i]["shape"] not in _NOT_MARKERS and symbols[i]["shape"] not in BAND_SHAPES}
    look: dict[tuple, list[tuple[Point, int]]] = {}
    for j, s in enumerate(symbols):
        look.setdefault((s["shape"], s.get("rgb")), []).append(((s["cx"], s["cy"]), j))
    grid: dict[tuple[int, int], list[int]] = {}
    for i, (x, y) in keys.items():
        grid.setdefault((int(x // 4), int(y // 4)), []).append(i)

    def near_keys(q: Point) -> list[int]:
        gx, gy = int(q[0] // 4), int(q[1] // 4)
        return [i for dx in (-1, 0, 1) for dy in (-1, 0, 1) for i in grid.get((gx + dx, gy + dy), ())
                if math.dist(keys[i], q) <= _JOIN_END_PT]
    joined: dict[int, set[int]] = {}
    for p in paths:
        if not p["stroke"]:
            continue
        for sp in p["subpaths"]:
            pts = vertices(sp)
            for k, q in enumerate(pts):
                for i in near_keys(q):
                    s = symbols[i]
                    if p.get("stroke_rgb") != s.get("rgb"):
                        continue
                    for nb in (pts[k - 1] if k > 0 else None, pts[k + 1] if k + 1 < len(pts) else None):
                        if nb is None or math.dist(nb, q) <= _JOIN_LONG * max(s.get("size", 0.0), 1.0):
                            continue
                        ends = [j for o, j in look[(s["shape"], s.get("rgb"))] if math.dist(nb, o) <= _JOIN_END_PT]
                        if ends:
                            joined.setdefault(i, set()).update(ends)
    return joined


def _drop_joined_keys(legend: dict[int, str], symbols: list[Symbol], paths: list) -> dict[int, str]:
    """A "key" joined to another marker of its look by a long straight
    stroke (_joined) is a data point, not a legend key (a key's line
    sample runs through its marker, short): mpl-slope's right-hand
    markers, each with its country's name beside it.  The name is that
    line's series name: the point's and the joined markers'
    (series_name, taken by rows over the namer's)."""
    joined = _joined(list(legend), symbols, paths)
    for i, others in joined.items():
        if parse_number(legend[i]) is not None:
            continue                       # (a value printed beside it names nothing)
        for j in {i} | others:
            symbols[j]["series_name"] = legend[i]
    return {i: v for i, v in legend.items() if i not in joined}


def _joined_label_names(n: _Naming) -> None:
    """A marker whose data label is a word, joined to other markers by a
    line (_joined), names that line: the label is its series name
    (mpl-slope's countries beside the right-hand ends)."""
    cands = [i for i, s in enumerate(n.symbols) if s.get("label") and not s.get("series_name") and
             parse_number(s["label"]) is None and i not in n.legend]
    if not cands:
        return
    joined = _joined(cands, n.symbols, n.it.paths)
    # (two lines or more so named, each its own name: a note beside one
    # line's end - 2610.30307v1-003's "Actual: 986" - names nothing)
    if len({n.symbols[i]["label"] for i in joined}) < _JOINED_NAMES_MIN or \
            len({n.symbols[i]["label"] for i in joined}) < len(joined):
        return
    for i, others in joined.items():
        name = n.symbols[i].pop("label")
        for j in {i} | others:
            n.symbols[j]["series_name"] = name


def _end_names(n: _Naming) -> None:
    """Marker series named by a description at one end, in graphs with no
    keys (naming.endnames)."""
    n.end_names, _end_texts = series_end_names(n.graphs, n.symbols, n.texts, n.legend)


def _data_labels(n: _Naming) -> None:
    """The short texts beside points ("55%"): the label column (no legend
    or series name is a data label)."""
    names = set(n.legend.values()) | set(n.line_names.values()) | set(n.end_names.values()) | \
        {nm for s in n.symbols if s.get("x_value") is None and (nm := s.get("series_name"))}
    add_data_labels(n.graphs, n.symbols, n.texts, n.legend, names, n.boxes,
                    _labellable(n.graphs, n.symbols, n.legend, n.opts), page=n.page)


def _value_column(n: _Naming) -> None:
    """A column of numbers beside a chart's categories: one more value each."""
    n.symbols += value_column(n.graphs, n.texts, page=n.page, debug=n.opts.debug)


def _series_namer(n: _Naming) -> None:
    """Each symbol's series name, from the legend, the line legends and the
    names at series' ends (legend.namer)."""
    n.namer = SeriesNamer(n.symbols, n.legend, n.graphs, n.line_names, n.end_names)


def _twin_axes(n: _Naming) -> None:
    """With a scale on both sides, each series is mapped by its own."""
    assert n.namer is not None              # (made by the step before, series_namer)
    twin_axes(n.graphs, n.symbols, n.namer, n.texts, n.opts.debug)


def _error_bars(n: _Naming) -> None:
    """The ends of each point's error bars (--errbars only)."""
    if n.opts.errbars:
        n.errbars = find_error_bars(n.symbols, n.it.paths, n.graph_of, page=n.page)


def _heatmap_values(n: _Naming) -> None:
    """Markers coloured along a colour bar: the value each colour stands
    for (--heatmap only)."""
    if n.opts.heatmap:
        heatmap_values(n.graphs, n.symbols, n.it.colour_strips, n.texts, n.graph_of)


def _bar_lists(n: _Naming) -> None:
    """Bars named by a framed list beside them ("1968 Apollo (8.5K)" ...):
    their labels (naming.barlist)."""
    bar_list_labels(n.graphs, n.symbols, n.texts, category_value, page=n.page)


NAMING_STEPS = [NamingStep(name, fn, fn.__doc__) for name, fn in (
    ("swatches", _swatches), ("past_caption", _past_caption), ("page_legend", _page_legend),
    ("end_names", _end_names), ("data_labels", _data_labels), ("joined_labels", _joined_label_names),
    ("value_column", _value_column),
    ("series_namer", _series_namer), ("twin_axes", _twin_axes), ("error_bars", _error_bars),
    ("heatmap_values", _heatmap_values), ("bar_lists", _bar_lists))]



def _labellable(graphs: list[Graph], symbols: list[Symbol], legend: dict[int, str], opts: Options) -> Callable[..., Any]:
    """Whether a symbol can carry a data label: a bar, or a marker of a
    size rows.make_rows accepts.  (Line corners are no drawn marks.)"""
    keyed = legend_looks(symbols, legend)

    keys = {id(symbols[i]) for i in legend}

    def test(s: Symbol) -> bool:
        if s["shape"] == "tile":
            return True                   # a heat map's cell (its printed value)
        return s["shape"] != "line" and s["shape"] not in BAND_SHAPES and marker_sized(
            s, graph_for_symbol(graphs, s)[1], opts, keyed if id(s) not in keys else ())
    return test




def _not_past_caption(graphs: list[Graph], symbols: list[Symbol]) -> list[Symbol]:
    """The symbols less those beyond their graph's figure caption: outside
    the plot, below the first line of a caption that stands below the
    plot, within the caption's width, not clipped to the plot - the next
    figure's drawing (2518106-005: the icons of Fig. 2, under Fig. 1's
    caption, read as points of its bar chart at -4.26).  (A line or marker
    clipped to its plot is its own, however far it runs: ESEUR-intro.)"""
    below = [g["caption_box"][1] for g in graphs
             if g.get("caption_box") and g["caption_box"][3] <= g["rect"][1]]
    if not below:
        return symbols
    lowest = max(below)                    # (only shapes under some caption are looked at)
    out = []
    for s in symbols:
        if s["cy"] >= lowest:
            out.append(s)
            continue
        _, g = graph_for_symbol(graphs, s)
        cb = g.get("caption_box")
        if cb is not None and cb[3] <= g["rect"][1] and s["cy"] < cb[1] and cb[0] <= s["cx"] <= cb[2] \
                and clip_graph(graphs, s) is not g:
            continue
        out.append(s)
    return out
