"""Naming the points: the steps of NAMING_STEPS, run in order on a page's
symbols once the graphs are known (legends, end names, data labels,
value columns, series, twin scales, error bars, heat map values, bar
lists).
"""

from __future__ import annotations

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
from ..model import BAND_SHAPES, Box, Graph, Symbol, Text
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
    n.legend = {i: v for i, v in n.legend.items()
                if not (n.symbols[i]["shape"] == "line" and id(n.symbols[i]) in n.line_names
                        and n.line_names[id(n.symbols[i])] != v)}
    if n.opts.debug and n.legend:
        print("[debug] legend keys: %s" % sorted(set(n.legend.values())), file=sys.stderr)


def _end_names(n: _Naming) -> None:
    """Marker series named by a description at one end, in graphs with no
    keys (naming.endnames)."""
    n.end_names, _end_texts = series_end_names(n.graphs, n.symbols, n.texts, n.legend)


def _data_labels(n: _Naming) -> None:
    """The short texts beside points ("55%"): the label column (no legend
    or series name is a data label)."""
    names = set(n.legend.values()) | set(n.line_names.values()) | set(n.end_names.values())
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
    ("end_names", _end_names), ("data_labels", _data_labels), ("value_column", _value_column),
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
        cb = g.get("caption_box") if g is not None else None
        if cb is not None and cb[3] <= g["rect"][1] and s["cy"] < cb[1] and cb[0] <= s["cx"] <= cb[2] \
                and clip_graph(graphs, s) is not g:
            continue
        out.append(s)
    return out
