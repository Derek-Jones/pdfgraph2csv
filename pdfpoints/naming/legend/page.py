"""The legends of a page: keys with text labels (in turned graphs too),
colour swatches labelled by numbers, and keys whose names are unread
outlines.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ...geometry import (
    frame_symbols,
    frame_texts,
    height,
    inside_rect,
    mid_point,
    mid_x,
    rect_distance,
    union_box,
    width,
)
from ...graphs.nongraphs import labelled_box
from ...marks.symbols import symbol_signature
from ...model import BAND_SHAPES, Blob, Box, GraphOut, Line, Path, Symbol, Text
from ...parse import parse_number
from ...spatial import SortedIndex
from ...text.boxed_legends import boxed_number_legends, row_number_legends
from .keys import (
    COMPARISONS,
    clean_label,
    clipped_out,
    find_legend,
    legend_line_samples,
    numbered_legend,
    numeric_legend,
    sample_runs,
)
from .repeated import (
    beside,
    corner_keys,
    names_first,
)

if TYPE_CHECKING:
    from ...page import Page


def find_page_legend(symbols: list[Symbol], texts: list[Text], blobs: list[Blob], graphs: list[GraphOut], paths: list[Path],
                     *, page: Page) -> dict[int, str]:
    """Legend keys of the page: {symbol index: series name} (the naming
    stage keys them by the symbols themselves from then on: model.Legend).  Combines
    keys with text labels (also in turned graphs), colour swatches labelled
    1, 2, 3 ... and keys whose label is drawn as unreadable outlines (their
    name is left blank).  A marker clipped out of view (an outlier far
    beyond a plot's range, which may land on text elsewhere on the page)
    is no legend key."""
    shown = [i for i, s in enumerate(symbols) if not clipped_out(s)]
    keys = _legend_keys([symbols[i] for i in shown], texts, blobs, graphs, paths, page=page)
    # (a box's end or quartile is a key only with its median, a key drawn as
    # a small box plot - Seongmin-PhD-044 - not alone: pdf-stress seed 21's
    # 0b85bd4aea62, a violin's box-max left of the note "peak load")
    whole = {symbols[shown[i]].idx for i in keys if symbols[shown[i]].shape == "box-median"}
    # (nor are the names of the parts of one box plot, each beside its part,
    # all at the place of a category: ESEUR-slowpages' "Third quartile",
    # "Median", "Potential Outliers")
    parts = {x for g in graphs if g["x"]["map"]["kind"] == "nominal" for x, _n in g["x"]["map"]["ticks"]
             if any(s.shape == "box-median" and abs(s.cx - x) <= _PART_PT and _inside(s, g["rect"]) for s in (symbols[shown[i]] for i in keys))}
    keys = {i: n for i, n in keys.items() if not any(abs(symbols[shown[i]].cx - x) <= _PART_PT for x in parts)}
    return {shown[i]: clean_label(name) for i, name in keys.items()
            if not symbols[shown[i]].shape.startswith(("box-", "lv-")) or symbols[shown[i]].shape == "box-median" or
            symbols[shown[i]].idx in whole}


_PART_PT = 0.5       # ESEUR-slowpages: the marks of a box plot within 0.5 pt of its category's place (0.0)


def _inside(s: Symbol, r: Box) -> bool:
    """Does a mark's centre lie in a plot?"""
    return r[0] <= s.cx <= r[2] and r[1] <= s.cy <= r[3]


_CAPTION_START = re.compile(r"(?i)(?:supplement(?:ary|al)\s+)?(fig(ure|\.)|table)\s*(?:[a-z]\.?)?[0-9]")


def caption_between(cx: float, cy: float, rect: Box, caps: list[Box]) -> bool:
    """Does a caption line lie between a point and graph rect (across
    its x, between them up or down)?"""
    x0, y0, x1, y1 = rect
    for bx0, by0, bx1, by1 in caps:
        if not (bx0 <= cx <= bx1 or bx0 <= (x0 + x1) / 2 <= bx1):
            continue
        if (cy < by0 and by1 < y0) or (cy > by1 and by0 > y1):
            return True
    return False


def caption_lines(texts: list[Text]) -> list[Box]:
    """The first line of each figure's or table's caption, whole."""
    return [union_box(o.bbox for o in texts if not o.rotated and abs(o.p0[1] - t.p0[1]) < _PAGE_LINE_EMS * t.size)
            for t in texts if not t.rotated and _CAPTION_START.match(t.text.strip())]


_PAGE_LINE_EMS = 0.3  # texts of one line within 0.3 of a font size


def _legend_keys(symbols: list[Symbol], texts: list[Text], blobs: list[Blob], graphs: list[GraphOut], paths: list[Path], *,
                 page: Page) -> dict[int, str]:
    # a text of marker characters only is a marker, not a label
    # (Seongmin-PhD-044's outliers are "\u25cf" in the plot's own font: one
    # beside another was a legend key named "\u25cf")
    from ...producers.recorded import DINGBAT_BY_UNICODE
    texts = [t for t in texts if not (t.text.strip() and
                                      set(t.text.strip()) <= set(DINGBAT_BY_UNICODE))]
    hlines = legend_line_samples(paths)
    legend = find_legend(symbols, texts, hlines, page=page)
    _drop_labelled_points(legend, symbols, [g["rect"] for g in graphs])
    legend.update(sample_runs(symbols, texts, blobs))
    for i, label in numbered_legend(symbols, texts).items():
        legend.setdefault(i, label)
    _name_first_of_range(legend, symbols, texts)
    keys, heads = numeric_legend(symbols, texts, legend, hlines)
    for i, label in keys.items():
        legend.setdefault(i, label)
    _take_boxed(legend, symbols, boxed_number_legends(texts, paths, page=page) + row_number_legends(texts, paths, page=page))
    for i in [i for i, label in legend.items() if label in heads and i not in keys]:
        del legend[i]                     # (the heading over a numeric legend)
    if not legend:
        _take_repeated(legend, symbols, *names_first(symbols, texts, graphs))
    elif graphs and not any(g["rot"] for g in graphs):
        _take_corner_keys(legend, symbols, texts, graphs)
    # a key with a figure caption between it and every graph belongs to
    # another figure (10.5445IR1000121285-038: a grey square of Figure
    # 2.11's diagram, under Figure 2.10's caption, keyed "ITO")
    caps = caption_lines(texts)
    if caps and graphs:
        for i in list(legend):
            key = symbols[i]
            if all(caption_between(key.cx, key.cy, g["rect"], caps) for g in graphs):
                del legend[i]
    for i in _unreadable_legend_keys(symbols, texts, blobs, graphs, hlines, legend, page=page):
        legend[i] = ""
    for rot in sorted({g["rot"] for g in graphs} - {0}):
        fs, ft = frame_symbols(symbols, rot), frame_texts(texts, rot)
        for i, label in find_legend(fs, ft, page=page).items():
            legend.setdefault(i, label)
        # (and legends named by numbers, in the graph's frame: pdf-stress
        # bundle of 2026-12-16, seed 11, e1d8a896c31c - keys 1, 2, 3 on a
        # page turned upside down)
        nkeys, _heads = numeric_legend(fs, ft, legend)
        for i, label in {**numbered_legend(fs, ft), **nkeys}.items():
            legend.setdefault(i, label)
        if all(g["rot"] == rot for g in graphs):
            _take_corner_keys(legend, fs, ft, graphs)
    for i in _keys_at_page_edge(symbols, legend, page.media):
        legend[i] = ""
    _drop_stacked_points(legend, symbols, graphs)
    _drop_repeated_notes(legend, symbols, texts, graphs)
    _drop_named_points(legend, symbols, graphs, hlines)
    return legend


_NAMED_POINTS = 2     # points alike with two names or more in one plot (2001.10488v4-225: four)
_NAMED_APART_PT = 0.5     # one name before points 0.5 pt apart or more (2001.10488v4-225: up to 5.6; a key drawn twice: 0)
_NAMED_OUT_SIZES = 3.0    # (or up to three of its sizes off the plot, before the name at an axis's end: 1.0)
_NOT_POINTS = frozenset(BAND_SHAPES) | {"line", "bar", "area"}
_NAMED_ON_FRAC = 0.2  # (a key on a line sample: its middle within a fifth of the sample's length of the sample's, NameRecall22ICPC-006: 0.0)


def _drop_named_points(legend: dict[int, str], symbols: list[Symbol], graphs: list[GraphOut], samples: Sequence[Line]) -> None:
    """Points of one plot that look alike in everything, two names or more
    between them and one name before points at two places, are no keys of
    different series: they happen to stand before notes, or an axis's
    title, or a caption beside the plot (2001.10488v4-225: "Concentration
    of tail events" and the next line, "M[t]" at the axis's end, and "is
    predictive of the regu-" right of the second plot).  A key on a line
    sample may differ from the next by its line alone (NameRecall22ICPC-
    006), and a legend's keys stand at a place each (schumpeter-001)."""
    def sampled(s: Symbol) -> bool:
        return any(abs(ln.pos - s.cy) <= _NAMED_ON_FRAC * s.size and ln.hi - ln.lo > s.size and
                   abs((ln.lo + ln.hi) / 2 - s.cx) <= _NAMED_ON_FRAC * (ln.hi - ln.lo) for ln in samples)

    def apart(ids: list[int]) -> bool:
        return any(math.dist((symbols[ids[0]].cx, symbols[ids[0]].cy), (symbols[i].cx, symbols[i].cy)) > _NAMED_APART_PT for i in ids)
    for i in [i for i, name in legend.items() if _CAPTION_START.match(name)]:
        del legend[i]
    names: dict[tuple[object, ...], dict[str, list[int]]] = {}
    for i, name in legend.items():
        s = symbols[i]
        if not name or not s.size or s.shape in _NOT_POINTS:
            continue
        k = next((k for k, g in enumerate(graphs) if rect_distance(g["rect"], s.cx, s.cy) <= _NAMED_OUT_SIZES * s.size), None)
        if k is not None:
            names.setdefault((k, symbol_signature(s), round(s.size, 1)), {}).setdefault(name, []).append(i)
    for by_name in names.values():
        if len(by_name) < _NAMED_POINTS or not any(apart(ids) for ids in by_name.values()):
            continue
        ids = [i for more in by_name.values() for i in more]
        if not any(sampled(symbols[i]) for i in ids):
            for i in ids:
                del legend[i]


_RANGE_LEVEL_PT = 0.3     # green-fuzzing-011: keys of one row, level within 0.3 pt (0.0)
_RANGE_GAP_EMS = 3.0      # the number within 3 of its size after the key (1.1)


def _name_first_of_range(legend: dict[int, str], symbols: list[Symbol], texts: list[Text]) -> None:
    """In a row of keys named by ranges, "≤ 1" and "> 1", a key like
    them just before a number alone is named by it: "0" (green-fuzzing-
    011's "Avg. Number of Missed Bugs: 0, ≤ 1, > 1")."""
    ranged = [symbols[i] for i, name in legend.items() if name[:1] in COMPARISONS and parse_number(name[1:].strip()) is not None]
    if not ranged:
        return
    numbers = [t for t in texts if t.value is not None and not t.rotated]
    for i, s in enumerate(symbols):
        if i in legend or not any(r.shape == s.shape and abs(r.size - s.size) <= _RANGE_LEVEL_PT and
                                  abs(r.cy - s.cy) <= _RANGE_LEVEL_PT for r in ranged):
            continue
        after = min((t for t in numbers if abs(t.center[1] - s.cy) <= t.size / 2 and
                     0 <= t.bbox[0] - s.cx <= _RANGE_GAP_EMS * t.size), key=lambda t: t.bbox[0], default=None)
        if after is not None and not any(s.cx < r.cx < after.bbox[0] for r in ranged):
            legend[i] = after.text.strip()


_BOXED_AT_PT = 0.3    # pdf-stress seed 13, cbfaa62c9902: a symbol is a key within 0.3 pt of its box's middle (0)


_COLUMN_SAME_PT = 0.5     # 2605.22535v1-018: keys of one column, their middles within 0.5 pt (0.0)


_POINT_NAMES = 3           # 2507.19457v2-030: a column of three names or more in the plot (4)


def _drop_labelled_points(legend: dict[int, str], symbols: list[Symbol], rects: list[Box]) -> None:
    """A mark outside the column of keys in its plot, three names or more,
    that has the look and the name of one of them is a point with its label,
    however level with a row of the legend (2507.19457v2-030: the point
    "GEPA" across the plot from the first key)."""
    for x0, y0, x1, y1 in rects:
        here = [i for i in legend if x0 <= symbols[i].cx <= x1 and y0 <= symbols[i].cy <= y1]
        columns: dict[int, set[str]] = {i: {legend[j] for j in here if abs(symbols[j].cx - symbols[i].cx) <= _COLUMN_SAME_PT}
                                        for i in here} if len(here) <= _COLUMN_KEYS_MAX else {}
        keys = {(legend[i], symbol_signature(symbols[i])) for i, names in columns.items() if len(names) >= _POINT_NAMES}
        for i, names in columns.items():
            if len(names) == 1 and (legend[i], symbol_signature(symbols[i])) in keys:
                del legend[i]


_COLUMN_KEYS_MAX = 200     # (a legend of more marks than that is curves': each is looked at beside every other)
_CORNER_NAMES = 2          # 41fc6ec48623: "alpha" and "beta"


def _take_corner_keys(legend: dict[int, str], symbols: list[Symbol], texts: list[Text], graphs: list[GraphOut]) -> None:
    """A grid of plots, a key in the corner of each: they are the legend, not
    points level with the names (pdf-stress seed 13's 706b11f47c7c).  In one
    plot, two such keys, where one name at most has been given a key: a
    point just before it (seed 23's 41fc6ec48623)."""
    keys_of, names_of = corner_keys(symbols, texts, graphs)
    if len(graphs) == 1 and (len(set(keys_of.values())) < _CORNER_NAMES or len(set(legend.values())) >= _CORNER_NAMES):
        return
    if keys_of and all(any(inside_rect(g['rect'], t.center[0], t.center[1]) for t in names_of)
                       for g in graphs):
        legend.clear()
        _take_repeated(legend, symbols, keys_of, names_of)


def _take_boxed(legend: dict[int, str], symbols: list[Symbol], boxed: list[list[tuple[Text, Box]]]) -> None:
    """The keys of boxed legends named by numbers (boxed_number_legends),
    whatever marker of the data the box covers beside them."""
    if not boxed:
        return
    by_y = SortedIndex(list(enumerate(symbols)), key=lambda e: e[1].cy)
    for entries in boxed:
        names = {t.text.strip() for t, _ in entries}
        x0, y0 = min(k[0] for _, k in entries), min(k[1] for _, k in entries)
        x1, y1 = max(t.bbox[2] for t, _ in entries), max(k[3] for _, k in entries)
        for i, s in by_y.between(y0, y1):
            if x0 <= s.cx <= x1 and legend.get(i) in names:
                del legend[i]
        for t, k in entries:
            cx, cy = mid_point(k)
            for i, s in by_y.between(cy - _BOXED_AT_PT, cy + _BOXED_AT_PT):
                if abs(s.cx - cx) <= _BOXED_AT_PT:
                    legend[i] = t.text.strip()


_EDGE_KEYS_MIN = 2         # pdf-stress seed 12, 7e6f136c7e59: beside two named squares or more of its size (3)
_EDGE_SAME_PT = 0.1        # sizes, and levels, alike within 0.1 pt (0)
_EDGE_NAME_PT = 1.0        # its name would start 1 pt or more past the page's edge (5)


def _keys_at_page_edge(symbols: list[Symbol], legend: dict[int, str], media: Box | None) -> list[int]:
    """Legend keys whose names run off the page: squares like two named
    keys or more, level with one of them, of colours no named key has, so
    near the page's right edge that a name as far from them as theirs would
    start past it (pdf-stress seed 12's 7e6f136c7e59: a legend's second
    column over the plot, its two keys reported as points)."""
    named = [symbols[i] for i, name in legend.items() if name and symbols[i].shape == "square"]
    if media is None or len(named) < _EDGE_KEYS_MIN:
        return []
    colours = {s.rgb for s in named}
    out = []
    for i, s in enumerate(symbols):
        # (a name stands as far from its key as the key is wide, or further)
        if i in legend or s.shape != "square" or s.rgb in colours or s.cx + 1.5 * s.size < media[2] + _EDGE_NAME_PT:
            continue
        alike = [o for o in named if abs(o.size - s.size) <= _EDGE_SAME_PT and o.cx < s.cx]
        if len(alike) >= _EDGE_KEYS_MIN and any(abs(o.cy - s.cy) <= _EDGE_SAME_PT for o in alike):
            out.append(i)
    return out


_NOTE_PANELS = 3    # pdf-stress seed 21, f8b1b270fab6: a note in three plots or more (12), a point beside it in under half of them (1)


_UNDER_EMS = 2.0    # libprobe-ease-25-009: the description of an x axis within two of its sizes under the plot (1.0)
_UNDER_MIDDLE = 0.05    # on its middle within a twentieth of its width (0.0)


def described_plots(texts: list[Text], graphs: list[GraphOut]) -> list[Text]:
    """The words set alike in the middle under three plots or more: what
    their x axes are described as."""
    under: dict[str, dict[int, Text]] = {}
    if len(graphs) < _NOTE_PANELS:
        return []
    for t in texts:
        if t.value is None and any(ch.isalpha() for ch in t.text):
            for k, g in enumerate(graphs):
                r = g["rect"]
                if 0 <= r[1] - t.center[1] <= _UNDER_EMS * t.size and abs(t.center[0] - mid_x(r)) <= _UNDER_MIDDLE * width(r):
                    under.setdefault(t.text.strip(), {})[k] = t
    return [t for by_plot in under.values() if len(by_plot) >= _NOTE_PANELS for t in by_plot.values()]


def _drop_repeated_notes(legend: dict[int, str], symbols: list[Symbol], texts: list[Text], graphs: list[GraphOut]) -> None:
    """A note repeated in the plots of a grid names no series where a point
    happens to stand just before it: a legend repeated in every plot has
    its keys in every plot (pdf-stress seed 21's f8b1b270fab6, "peak load"
    in twelve plots, a point before one of them).  Nor does one under the
    plots, a mark in a plot before it: it describes their x axes (the user's
    libprobe-ease-25-009's "API", points of value 0 just above it)."""
    if len(graphs) < _NOTE_PANELS or len(set(legend.values())) != 1:
        return                      # (a name among a legend's others: 1209.1411v2-012)

    def plot(x: float, y: float) -> int | None:
        return next((k for k, g in enumerate(graphs) if g["rect"][0] < x < g["rect"][2] and g["rect"][1] < y < g["rect"][3]), None)

    for label in set(legend.values()):    # (the one)
        where = {plot(*t.center) for t in texts if t.text.strip() == label} - {None}
        keyed = [i for i, lab in legend.items() if lab == label]
        if any(t.text.strip() == label for t in described_plots(texts, graphs)) and all(any(rect_distance(g["rect"], symbols[i].cx, symbols[i].cy) < symbols[i].size / 2 for g in graphs)
                                              for i in keyed):
            for i in keyed:
                del legend[i]
            continue
        if len(where) >= _NOTE_PANELS and all(plot(symbols[i].cx, symbols[i].cy) is not None for i in keyed) and \
                2 * len({plot(symbols[i].cx, symbols[i].cy) for i in keyed}) < len(where):
            for i in keyed:
                del legend[i]


_POINT_COPIES = 3   # pdf-stress seed 21, eddf1cb4927a: a key drawn three times or more at one spot (3)


def _drop_stacked_points(legend: dict[int, str], symbols: list[Symbol], graphs: list[GraphOut]) -> None:
    """Points with a name beside them are no legend keys when each is drawn
    three times or more at one spot inside a plot and nothing else on the
    page looks like it: the points of a series all at one place, its name
    at the end of its line (pdf-stress seed 21's eddf1cb4927a).  A legend
    draws its key once, or once a layer."""
    spots: dict[tuple, dict[tuple[float, float], int]] = {}
    for s in symbols:
        at = spots.setdefault((s.shape, s.filled, s.rgb), {})
        p = (round(s.cx, 2), round(s.cy, 2))
        at[p] = at.get(p, 0) + 1
    for i in list(legend):
        s = symbols[i]
        at = spots[s.shape, s.filled, s.rgb]
        if len(at) == 1 and next(iter(at.values())) >= _POINT_COPIES and any(
                g["rect"][0] < s.cx < g["rect"][2] and g["rect"][1] < s.cy < g["rect"][3] for g in graphs):
            del legend[i]


def _take_repeated(legend: dict[int, str], symbols: list[Symbol], repeated: dict[int, str], used: list[Text]) -> None:
    """The keys of legends drawn twice, instead of what the names beside
    them alone gave: other marks keyed by those names (a point just left of
    one) are none (pdf-stress seed 20's 351eb6c9767e: gnuplot's legend of a
    graph under its inset's)."""
    if repeated:
        names = set(repeated.values())
        for i in [i for i, label in legend.items() if i not in repeated and beside(symbols[i], used) and
                  (label in names or (label and set(label.split()) <= names))]:
            del legend[i]
        legend.update(repeated)


_UNREAD_REACH_FRAC = 0.75  # unread keys within 0.75 of the graph's height
_UNREAD_FAR = 2            # or twice that, continuing a column of such keys
_UNREAD_RUN_SIZES = 6      # keys stacked inside a graph: each within 6 sizes of the next
_UNREAD_WITH_LABELS = 1    # the reach measured from the graph with its axis labels (1) or without (0)
_UNREAD_COLUMN_SIZES = 3   # keys of a column within 3 sizes
_UNREAD_LEVEL = 0.3        # a key on a sample level within 0.3 of its size
_UNREAD_SPACING = 0.8      # keys spaced 0.8 of the biggest or more


def _unreadable_legend_keys(symbols: list[Symbol], texts: list[Text], blobs: list[Blob], graphs: list[GraphOut], hlines: list[Line],
                            legend: dict[int, str], *, page: Page) -> list[int]:
    """Markers each followed by a word drawn as outlines that could not be
    read: legend keys, when they line up with each other just outside a
    graph (within 0.75 of its height, of it or of its axis labels; or
    within twice that, continuing a column of such keys), or (inside a graph) when at least three of them, all different
    markers, are stacked in a column - or two, when each sits on a line
    sample (the legend of a line chart: cheyette2024limited-011's panels
    (c) and (d), "Low/High localization ..." in outlines)."""
    unread: list[Text] = [Text(text="\x00", value=None, rotated=False, bbox=b.bbox,
               center=b.center, size=b.size, idx=b.idx,
               p0=(b.bbox[0], b.bbox[1]), p1=(b.bbox[2], b.bbox[1]))
              for b in blobs if not b.glyph]
    if not unread:
        return []
    cands, inner, far = {}, {}, {}
    # (each graph with its axis labels: a legend under long slanted names,
    # 1-s2.0-S2001037021003627-main's second chart, is within reach of them)
    labelled = [labelled_box(g) for g in graphs]
    for i, label in find_legend(symbols, texts + unread, hlines, page=page).items():
        s = symbols[i]
        if label != "\x00" or i in legend or s.shape in ("line", "bar", "stem", "tick", *BAND_SHAPES) or s.shape.startswith("box-"):
            continue
        d, gi = min((rect_distance(graphs[k]["rect"], s.cx, s.cy), k)
                     for k in range(len(graphs)))
        if d > 0 and _UNREAD_WITH_LABELS:
            d = min(d, rect_distance(labelled[gi], s.cx, s.cy) or d)
        rect = graphs[gi]["rect"]
        if 0 < d <= _UNREAD_REACH_FRAC * (height(rect)):
            cands[i] = s
        elif d == 0:
            inner[i] = s
        elif d <= _UNREAD_FAR * _UNREAD_REACH_FRAC * (height(rect)):
            far[i] = s
    # (a key a little further continues a column of keys within reach, one
    # key spacing below the last: the lower rows of 1-s2.0-S2001037021003627-
    # main's second legend, under its long slanted names)
    grown = True
    while grown and far:
        grown = False
        for i, s in list(far.items()):
            if any(abs(o.cx - s.cx) < 1.0 and 0 < abs(o.cy - s.cy) <= _UNREAD_COLUMN_SIZES * s.size
                   for o in cands.values()):
                cands[i] = far.pop(i)
                grown = True
    # keys of a legend line up: a lone candidate is something else, unless
    # it lines up with a line sample of the same legend (a marker key above
    # or below the key of a fitted line, left edges aligned)
    def beside_line_sample(s: Symbol) -> bool:
        left = s.cx - s.size / 2
        return any(abs(x0 - left) <= s.size and 0 < abs(y - s.cy) <= _UNREAD_COLUMN_SIZES * s.size
                   for x0, x1, y in hlines)
    keys = [i for i, s in cands.items()
            if any(j != i and (abs(o.cy - s.cy) < 1.0 or abs(o.cx - s.cx) < 1.0)
                   for j, o in cands.items()) or beside_line_sample(s)]
    for i, s in inner.items():
        column = sorted((o for o in inner.values() if abs(o.cx - s.cx) < 1.0),
                        key=lambda o: o.cy)
        # (only the run of keys round it, each within 6 sizes of the next:
        # a point of another panel at the same x is no key - cheyette2024
        # limited-008's 450 ms facet over panel (c)'s legend)
        runs, cur = [], [column[0]]
        for a, b in zip(column, column[1:]):
            if b.cy - a.cy > _UNREAD_RUN_SIZES * max(a.size, b.size):
                runs.append(cur)
                cur = []
            cur.append(b)
        runs.append(cur)
        column = next(r for r in runs if any(o is s for o in r))
        sizes = [o.size for o in column]
        def on_sample(o: Symbol) -> bool:
            return any(x0 < o.cx < x1 and abs(y - o.cy) <= _UNREAD_LEVEL * o.size
                       for x0, x1, y in hlines)
        least = 2 if all(on_sample(o) for o in column) else 3
        if (len(column) >= least and len({symbol_signature(o) for o in column}) == len(column)
                and max(sizes) <= 2.0 * min(sizes)   # (shapes of one nominal size differ)
                and all(b.cy - a.cy >= _UNREAD_SPACING * max(sizes) for a, b in zip(column, column[1:]))):
            keys.append(i)                  # rows of similar keys, one under another
    return keys
