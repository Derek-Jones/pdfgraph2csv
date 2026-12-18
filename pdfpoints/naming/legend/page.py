"""The legends of a page: keys with text labels (in turned graphs too),
colour swatches labelled by numbers, and keys whose names are unread
outlines.
"""

from __future__ import annotations

import re
from typing import TYPE_CHECKING

from ...geometry import frame_symbols, frame_texts, height, rect_distance
from ...graphs.nongraphs import labelled_box
from ...marks.symbols import symbol_signature
from ...model import BAND_SHAPES, Blob, Box, GraphOut, Line, Path, Symbol, Text, text_of
from .keys import (
    clean_label,
    clipped_out,
    find_legend,
    legend_line_samples,
    numbered_legend,
    numeric_legend,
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
    if len(shown) < len(symbols):
        keys = _legend_keys([symbols[i] for i in shown], texts, blobs, graphs, paths, page=page)
        return {shown[i]: clean_label(name) for i, name in keys.items()}
    return {i: clean_label(name) for i, name in _legend_keys(symbols, texts, blobs, graphs, paths, page=page).items()}


_CAPTION_START = re.compile(r"(?i)(fig(ure|\.)|table)\s*(?:[a-z]\.?)?[0-9]")


def _caption_between(s: Symbol, rect: Box, caps: list[Box]) -> bool:
    """Does a caption line lie between symbol s and graph rect (across
    s's x, between them up or down)?"""
    x0, y0, x1, y1 = rect
    for bx0, by0, bx1, by1 in caps:
        if not (bx0 <= s["cx"] <= bx1 or bx0 <= (x0 + x1) / 2 <= bx1):
            continue
        if (s["cy"] < by0 and by1 < y0) or (s["cy"] > by1 and by0 > y1):
            return True
    return False


_PAGE_LINE_EMS = 0.3  # texts of one line within 0.3 of a font size


def _legend_keys(symbols: list[Symbol], texts: list[Text], blobs: list[Blob], graphs: list[GraphOut], paths: list[Path], *,
                 page: Page) -> dict[int, str]:
    # a text of marker characters only is a marker, not a label
    # (Seongmin-PhD-044's outliers are "\u25cf" in the plot's own font: one
    # beside another was a legend key named "\u25cf")
    from ...producers.recorded import DINGBAT_BY_UNICODE
    texts = [t for t in texts if not (text_of(t).strip() and
                                      set(text_of(t).strip()) <= set(DINGBAT_BY_UNICODE))]
    hlines = legend_line_samples(paths)
    legend = find_legend(symbols, texts, hlines, page=page)
    for i, label in numbered_legend(symbols, texts).items():
        legend.setdefault(i, label)
    keys, heads = numeric_legend(symbols, texts, legend, hlines)
    for i, label in keys.items():
        legend.setdefault(i, label)
    for i in [i for i, label in legend.items() if label in heads and i not in keys]:
        del legend[i]                     # (the heading over a numeric legend)
    # a key with a figure caption between it and every graph belongs to
    # another figure (10.5445IR1000121285-038: a grey square of Figure
    # 2.11's diagram, under Figure 2.10's caption, keyed "ITO")
    caps = []
    for t in texts:
        if not t["rotated"] and _CAPTION_START.match(text_of(t).strip()):
            # (the caption's whole first line)
            s = t["size"] or 1.0
            line = [o for o in texts if not o["rotated"] and abs(o["p0"][1] - t["p0"][1]) < _PAGE_LINE_EMS * s]
            caps.append((min(o["bbox"][0] for o in line), min(o["bbox"][1] for o in line),
                         max(o["bbox"][2] for o in line), max(o["bbox"][3] for o in line)))
    if caps and graphs:
        for i in list(legend):
            key = symbols[i]
            if all(_caption_between(key, g["rect"], caps) for g in graphs):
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
    return legend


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
    unread: list[Text] = [{"text": "\x00", "value": None, "rotated": False, "bbox": b["bbox"],
               "center": b["center"], "size": b["size"], "idx": b["idx"],
               "p0": (b["bbox"][0], b["bbox"][1]), "p1": (b["bbox"][2], b["bbox"][1])}
              for b in blobs if not b.get("glyph")]
    if not unread:
        return []
    cands, inner, far = {}, {}, {}
    # (each graph with its axis labels: a legend under long slanted names,
    # 1-s2.0-S2001037021003627-main's second chart, is within reach of them)
    labelled = [labelled_box(g) for g in graphs]
    for i, label in find_legend(symbols, texts + unread, hlines, page=page).items():
        s = symbols[i]
        if label != "\x00" or i in legend or s["shape"] in ("line", "bar", "stem", "tick", *BAND_SHAPES) or s["shape"].startswith("box-"):
            continue
        d, gi = min((rect_distance(graphs[k]["rect"], s["cx"], s["cy"]), k)
                     for k in range(len(graphs)))
        if d > 0 and _UNREAD_WITH_LABELS:
            d = min(d, rect_distance(labelled[gi], s["cx"], s["cy"]) or d)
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
            if any(abs(o["cx"] - s["cx"]) < 1.0 and 0 < abs(o["cy"] - s["cy"]) <= _UNREAD_COLUMN_SIZES * s["size"]
                   for o in cands.values()):
                cands[i] = far.pop(i)
                grown = True
    # keys of a legend line up: a lone candidate is something else, unless
    # it lines up with a line sample of the same legend (a marker key above
    # or below the key of a fitted line, left edges aligned)
    def beside_line_sample(s: Symbol) -> bool:
        left = s["cx"] - s["size"] / 2
        return any(abs(x0 - left) <= s["size"] and 0 < abs(y - s["cy"]) <= _UNREAD_COLUMN_SIZES * s["size"]
                   for x0, x1, y in hlines)
    keys = [i for i, s in cands.items()
            if any(j != i and (abs(o["cy"] - s["cy"]) < 1.0 or abs(o["cx"] - s["cx"]) < 1.0)
                   for j, o in cands.items()) or beside_line_sample(s)]
    for i, s in inner.items():
        column = sorted((o for o in inner.values() if abs(o["cx"] - s["cx"]) < 1.0),
                        key=lambda o: o["cy"])
        # (only the run of keys round it, each within 6 sizes of the next:
        # a point of another panel at the same x is no key - cheyette2024
        # limited-008's 450 ms facet over panel (c)'s legend)
        runs, cur = [], [column[0]]
        for a, b in zip(column, column[1:]):
            if b["cy"] - a["cy"] > _UNREAD_RUN_SIZES * max(a["size"], b["size"]):
                runs.append(cur)
                cur = []
            cur.append(b)
        runs.append(cur)
        column = next(r for r in runs if any(o is s for o in r))
        sizes = [o["size"] for o in column]
        def on_sample(o: Symbol) -> bool:
            return any(x0 < o["cx"] < x1 and abs(y - o["cy"]) <= _UNREAD_LEVEL * o["size"]
                       for x0, x1, y in hlines)
        least = 2 if all(on_sample(o) for o in column) else 3
        if (len(column) >= least and len({symbol_signature(o) for o in column}) == len(column)
                and max(sizes) <= 2.0 * min(sizes)   # (shapes of one nominal size differ)
                and all(b["cy"] - a["cy"] >= _UNREAD_SPACING * max(sizes) for a, b in zip(column, column[1:]))):
            keys.append(i)                  # rows of similar keys, one under another
    return keys
