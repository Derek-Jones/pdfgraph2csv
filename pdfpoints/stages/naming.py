"""Naming the points: the steps of NAMING_STEPS, run in order on a page's
symbols once the graphs are known (legends, end names, data labels,
value columns, series, twin scales, error bars, heat map values, bar
lists).
"""

from __future__ import annotations

import math
import sys
from typing import Callable

from ..charts.boxes import BOX_SHAPES
from ..charts.colourbar import heatmap_values
from ..charts.eligible import legend_looks, marker_sized
from ..charts.errbars import find_error_bars
from ..charts.valuecol import value_column
from ..context import PRODUCER
from ..geometry import mid_y, vertices
from ..graphs import graph_for_symbol, graph_locator
from ..graphs.lookup import clip_graph
from ..graphs.twin_axes import twin_axes
from ..model import BAND_SHAPES, GraphOut, Legend, Path, Point, Symbol, Text, is_nominal
from ..naming.barlist import bar_list_labels, category_value
from ..naming.barpairs import bar_end_pairs
from ..naming.datalabels import add_data_labels
from ..naming.endnames import series_arrow_names, series_end_names
from ..naming.legend import SeriesNamer, find_page_legend, patch_swatches
from ..options import Options
from ..page import Page
from ..parse import parse_number
from ..parts import parts_of
from ..rules import Step
from ..scales import map_value

# Imported at run time, not only for type checking: NamingStep's
# Callable[[NamingRun], None] must resolve for typeguard (dyn7, dyn8).
from .run import NamingRun

# a step of NAMING_STEPS (pipeline runs them): it sees the page's run as a
# NamingRun, the part of PageRun naming may read and set
NamingStep = Step[Callable[[NamingRun], None]]


def _swatches(n: NamingRun) -> None:
    """Bar-legend patches, too oblong to be markers, are swatches (of
    filled areas too: Bach-PhD-132's two coverage areas)."""
    # (and the boxes of box plots: ISCME2019Zeinab-008's red and blue
    # boxes, keyed by patches over each plot)
    n.symbols += patch_swatches(n.it.paths, n.texts, n.graphs,
                                [s for s in n.symbols if s["shape"] in ("bar", "area") or s["shape"] in BOX_SHAPES],
                                parts_of(n.page))


def _past_caption(n: NamingRun) -> None:
    """Symbols past a graph's caption are none of its points."""
    n.symbols[:] = _not_past_caption(n.graphs, n.symbols, page=n.page)


def _page_legend(n: NamingRun) -> None:
    """The page's legends: each key's label (legend.page)."""
    legend = find_page_legend(n.symbols, n.texts, n.blobs, n.graphs, n.it.paths, page=n.page)
    # (a vertex of a line its legend sample already names is no key of
    # another label: 2406.11717v3-011's orange line, named by its sample,
    # passing behind the "pos -3" entry; a line named by a word beside one
    # of its vertices, with no sample of its own, keeps that key: ESEUR-intro)
    # (nor is the end of a slope chart's line named by the word beside it:
    # charts.assemble._name_slope_lines)
    legend = {i: v for i, v in legend.items()
                if not (n.symbols[i]["shape"] == "line" and id(n.symbols[i]) in n.line_names
                        and (n.line_names[id(n.symbols[i])] != v or n.symbols[i].get("series_name")))}
    if legend:
        legend = _drop_joined_keys(legend, n.symbols, n.it.paths)
    for i, v in _size_legend_keys(n.symbols, n.texts, n.graphs).items():
        legend.setdefault(i, v)
    # (from here on each key is the symbol itself: model.Legend)
    n.legend = Legend.of(legend, n.symbols)
    if n.opts.debug and n.legend:
        print(f"[debug] legend keys: {sorted(set(n.legend.labels()))}", file=sys.stderr)


_NOT_MARKERS = ("line", "bar", "stem", "tick", "tile", "area", "errorbar")   # (no markers: their own lines join them)
_SIZE_KEYS_MIN = 3        # a size legend: three keys or more
_SIZE_COLUMN_PT = 1.0     # centred in one column, within 1 pt
_SIZE_LABEL_EMS = 4       # each number within 4 of its sizes right of its marker
_SIZE_LEVEL_EMS = 0.6     # level with it, within 0.6 of its size


def _size_legend_keys(symbols: list[Symbol], texts: list[Text], graphs: list[GraphOut]) -> dict[int, str]:
    """A bubble chart's size legend (mpl-bubble's "size" box: circles for
    10, 100, 1000 and 10000 beside the plot): markers outside every plot,
    centred in one column (within 1 pt), each with a number to its right
    (starting right of its middle, within 4 of the number's sizes past it, level with its middle
    within 0.6 of a size) and growing with the numbers - three or more
    are legend keys, named by their numbers."""
    def outside(s: Symbol) -> bool:
        return all(not (g["rect"][0] <= s["cx"] <= g["rect"][2] and g["rect"][1] <= s["cy"] <= g["rect"][3])
                   for g in graphs)
    nums = [t for t in texts if t.get("value") is not None and not t.get("rotated") and "bbox" in t]
    found: list[tuple[int, float, str]] = []
    for i, s in enumerate(symbols):
        if s["shape"] in _NOT_MARKERS or s["shape"] in BAND_SHAPES or not outside(s):
            continue
        r = s["cx"] + s.get("size", 0.0) / 2
        # (the number may start over the largest circle: right of its middle)
        near = [t for t in nums if t["bbox"][0] > s["cx"] and t["bbox"][0] - r <= _SIZE_LABEL_EMS * t["size"] and
                abs(mid_y(t["bbox"]) - s["cy"]) <= _SIZE_LEVEL_EMS * t["size"]]
        if near:
            t = min(near, key=lambda t: t["bbox"][0])
            found.append((i, float(t["value"] or 0.0), (t.get("text") or "").strip()))
    out: dict[int, str] = {}
    used: set[int] = set()
    for i, _, _ in found:
        if i in used:
            continue
        col = sorted((f for f in found if abs(symbols[f[0]]["cx"] - symbols[i]["cx"]) <= _SIZE_COLUMN_PT),
                     key=lambda f: f[1])
        used.update(f[0] for f in col)
        sizes = [symbols[f[0]].get("size", 0.0) for f in col]
        if len(col) >= _SIZE_KEYS_MIN and len({f[1] for f in col}) == len(col) and \
                all(a < b for a, b in zip(sizes, sizes[1:])):
            out.update({f[0]: f[2] for f in col})
    return out

_JOIN_END_PT = 0.5     # a line's end on a marker's middle within 0.5 pt
_JOIN_LONG = 3         # the line over 3 marker sizes long
_JOINED_NAMES_MIN = 2  # lines named by their end labels: two or more


def _joined(points: list[int], symbols: list[Symbol], paths: list[Path]) -> dict[int, set[int]]:
    """For markers `points`: the markers each is joined to by a straight
    stroke of its colour, over three marker sizes long, from its middle to
    another marker of its shape and colour (within 0.5 pt at both ends)."""
    keys = {i: (symbols[i]["cx"], symbols[i]["cy"]) for i in points
            if symbols[i]["shape"] not in _NOT_MARKERS and symbols[i]["shape"] not in BAND_SHAPES}
    end_pt = max(_JOIN_END_PT, PRODUCER.tolerance_pt)     # (the producer's own: context.PRODUCER)
    look: dict[tuple, list[tuple[Point, int]]] = {}
    for j, s in enumerate(symbols):
        look.setdefault((s["shape"], s.get("rgb")), []).append(((s["cx"], s["cy"]), j))
    if not keys:
        return {}
    grid: dict[tuple[int, int], list[int]] = {}
    for i, (x, y) in keys.items():
        grid.setdefault((int(x // 4), int(y // 4)), []).append(i)
    # (the cells next to a key's: a vertex anywhere else is near none -
    # one look-up, not nine, for each vertex of a page's strokes:
    # ThomasBockPhD-073's 600 000 plus markers made 5.5 million)
    around = {(gx + dx, gy + dy) for gx, gy in grid for dx in (-1, 0, 1) for dy in (-1, 0, 1)}

    def near_keys(q: Point) -> list[int]:
        gx, gy = int(q[0] // 4), int(q[1] // 4)
        if (gx, gy) not in around:
            return []
        return [i for dx in (-1, 0, 1) for dy in (-1, 0, 1) for i in grid.get((gx + dx, gy + dy), ())
                if math.dist(keys[i], q) <= end_pt]
    joined: dict[int, set[int]] = {}
    for p in paths:
        if not p.stroke:
            continue
        for sp in p.subpaths:
            pts = vertices(sp)
            for k, q in enumerate(pts):
                for i in near_keys(q):
                    s = symbols[i]
                    if p.stroke_rgb != s.get("rgb"):
                        continue
                    for nb in (pts[k - 1] if k > 0 else None, pts[k + 1] if k + 1 < len(pts) else None):
                        if nb is None or math.dist(nb, q) <= _JOIN_LONG * max(s.get("size", 0.0), 1.0):
                            continue
                        ends = [j for o, j in look[(s["shape"], s.get("rgb"))] if math.dist(nb, o) <= end_pt]
                        if ends:
                            joined.setdefault(i, set()).update(ends)
    return joined


def _drop_joined_keys(legend: dict[int, str], symbols: list[Symbol], paths: list[Path]) -> dict[int, str]:
    """A "key" joined to another marker of its look by a long straight
    stroke (_joined) is a data point, not a legend key (a key's line
    sample runs through its marker, short): mpl-slope's right-hand
    markers, each with its country's name beside it.  The name is that
    line's series name: the point's and the joined markers'
    (series_name, taken by rows over the namer's)."""
    joined = _joined(list(legend), symbols, paths)
    # (two keys of one label joined to each other only are one legend
    # sample, a marker at each end of its line: 0609184v2-002's "o-o 1
    # week", the user's two points connected by a line - not a slope line
    # whose far end has no label or another)
    joined = {i: o for i, o in joined.items()
              if not (o and all(legend.get(j) == legend[i] for j in o) and
                      all(joined.get(j, set()) <= {i} for j in o))}
    for i, others in joined.items():
        if parse_number(legend[i]) is not None:
            continue                       # (a value printed beside it names nothing)
        for j in {i} | others:
            symbols[j]["series_name"] = legend[i]
    return {i: v for i, v in legend.items() if i not in joined}


def _without_own_value(name: str, s: Symbol, g: GraphOut) -> str:
    """A name ending in its marker's own value, to that number's decimals
    ("Austria 41.2" at 41.2: mpl-slope's left-hand labels, name and value
    in one string), without the value."""
    head, _, last = name.rpartition(" ")
    v = parse_number(last) if head.strip() else None
    if v is None or is_nominal(g["y"]):
        return name
    y = map_value(g["y"]["map"], s["cy"])
    dec = len(last.split(".")[1]) if "." in last else 0
    return head.strip() if abs(y - v) <= 0.5 * 10 ** -dec else name


def _joined_label_names(n: NamingRun) -> None:
    """A marker whose data label is a word, joined to other markers by a
    line (_joined), names that line: the label is its series name
    (mpl-slope's countries beside the right-hand ends)."""
    cands = [i for i, s in enumerate(n.symbols) if s.get("label") and not s.get("series_name") and
             parse_number(s["label"]) is None and s not in n.legend]
    if not cands:
        return
    joined = _joined(cands, n.symbols, n.it.paths)
    # (two lines or more so named, each its own name: a note beside one
    # line's end - 2610.30307v1-003's "Actual: 986" - names nothing)
    if len({n.symbols[i]["label"] for i in joined}) < _JOINED_NAMES_MIN or \
            len({n.symbols[i]["label"] for i in joined}) < len(joined):
        return
    for i, others in joined.items():
        name = _without_own_value(n.symbols[i].pop("label"), n.symbols[i], n.graph_of(n.symbols[i]))
        for j in {i} | others:
            n.symbols[j]["series_name"] = name


def _end_names(n: NamingRun) -> None:
    """Marker series named by a description at one end, or by a callout
    whose arrow points at them, in graphs with no keys (naming.endnames)."""
    n.end_names, n.end_texts = series_end_names(n.graphs, n.symbols, n.texts, n.legend)
    # (and series named by callouts: words at an arrow's free end, its tip
    # on the series - Employee_Retention_and_Turnover-239)
    named = {g for g, _k in n.end_names}
    by_sig, by_line, used = series_arrow_names([g for g in n.graphs if g["no"] not in named], n.symbols, n.texts,
                                               n.legend, n.page.symbol_facts.arrows, set(n.end_texts), n.it.paths)
    n.end_names.update(by_sig)
    for k, v in by_line.items():
        n.line_names.setdefault(k, v)
    n.end_texts |= used


def _data_labels(n: NamingRun) -> None:
    """The short texts beside points ("55%"): the label column (no legend
    or series name is a data label)."""
    names = set(n.legend.labels()) | set(n.line_names.values()) | set(n.end_names.values()) | \
        {nm for s in n.symbols if s.get("x_value") is None and (nm := s.get("series_name"))}
    add_data_labels(n.graphs, n.symbols, n.texts, n.legend, names, n.boxes,
                    _labellable(n.graphs, n.legend, n.opts, page=n.page), page=n.page)


def _bar_end_pairs(n: NamingRun) -> None:
    """Values printed at horizontal bars' ends as "N (M)": each bar's
    printed value (naming.barpairs)."""
    bar_end_pairs(n.symbols)


def _value_column(n: NamingRun) -> None:
    """A column of numbers beside a chart's categories: one more value each."""
    n.symbols += value_column(n.graphs, n.texts, page=n.page, debug=n.opts.debug)


def _series_namer(n: NamingRun) -> None:
    """Each symbol's series name, from the legend, the line legends and the
    names at series' ends (legend.namer)."""
    n.namer = SeriesNamer(n.symbols, n.legend, n.graphs, n.line_names, n.end_names)


def _twin_axes(n: NamingRun) -> None:
    """With a scale on both sides, each series is mapped by its own."""
    assert n.namer is not None              # (made by the step before, series_namer)
    twin_axes(n.graphs, n.symbols, n.namer, n.texts, n.opts.debug, page=n.page)


def _error_bars(n: NamingRun) -> None:
    """The ends of each point's error bars (--errbars only)."""
    if n.opts.errbars:
        n.errbars = find_error_bars(n.symbols, n.it.paths, n.graph_of, page=n.page)


def _heatmap_values(n: NamingRun) -> None:
    """Markers coloured along a colour bar: the value each colour stands
    for."""
    heatmap_values(n.graphs, n.symbols, n.it.colour_strips, n.texts, n.graph_of)


def _bar_lists(n: NamingRun) -> None:
    """Bars named by a framed list beside them ("1968 Apollo (8.5K)" ...):
    their labels (naming.barlist)."""
    bar_list_labels(n.graphs, n.symbols, n.texts, category_value, page=n.page)


NAMING_STEPS: list[NamingStep] = [Step(name, fn, fn.__doc__) for name, fn in (
    ("swatches", _swatches), ("past_caption", _past_caption), ("page_legend", _page_legend),
    ("end_names", _end_names), ("data_labels", _data_labels), ("bar_end_pairs", _bar_end_pairs),
    ("joined_labels", _joined_label_names),
    ("value_column", _value_column),
    ("series_namer", _series_namer), ("twin_axes", _twin_axes), ("error_bars", _error_bars),
    ("heatmap_values", _heatmap_values), ("bar_lists", _bar_lists))]



def _labellable(graphs: list[GraphOut], legend: Legend, opts: Options, *, page: Page) -> Callable[[Symbol], bool]:
    """Whether a symbol can carry a data label: a bar, or a marker of a
    size rows.make_rows accepts.  (Line corners are no drawn marks.)"""
    keyed = legend_looks(legend)
    locate = graph_locator(graphs, page=page)

    def test(s: Symbol) -> bool:
        if s["shape"] == "tile":
            return True                   # a heat map's cell (its printed value)
        return s["shape"] != "line" and s["shape"] not in BAND_SHAPES and marker_sized(
            s, locate(s)[1], opts, keyed if s not in legend else frozenset())
    return test




def _not_past_caption(graphs: list[GraphOut], symbols: list[Symbol], *, page: Page) -> list[Symbol]:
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
        _, g = graph_for_symbol(graphs, s, page=page)
        cb = g.get("caption_box")
        if cb is not None and cb[3] <= g["rect"][1] and s["cy"] < cb[1] and cb[0] <= s["cx"] <= cb[2] \
                and clip_graph(graphs, s, page=page) is not g:
            continue
        out.append(s)
    return out
