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
from ..charts.legend_blocks import Block, page_blocks
from ..charts.samples import legend_samples
from ..charts.valuecol import value_column
from ..context import PRODUCER
from ..geometry import inside_rect, mid_y, path_bbox, vertices
from ..graphs import graph_for_symbol, graph_locator
from ..graphs.lookup import clip_graph
from ..graphs.twin_axes import twin_axes
from ..model import (
    BAND_SHAPES,
    RGB,
    GraphOut,
    Legend,
    Path,
    Point,
    Shape,
    Symbol,
    Text,
    has_box,
    is_nominal,
)
from ..naming.barlist import bar_list_labels, category_value
from ..naming.barpairs import bar_end_pairs
from ..naming.boxed_names import name_by_boxes
from ..naming.captionnames import caption_names, name_by_text_swatches
from ..naming.datalabels import add_data_labels
from ..naming.endnames import series_arrow_names, series_end_names
from ..naming.legend import (
    GreyKeys,
    SeriesNamer,
    caption_lines,
    find_page_legend,
    heading_patches,
    lone_patches,
    name_from_blocks,
    patch_swatches,
    settle,
    two_part_legend,
)
from ..naming.line_styles import name_by_line_style
from ..naming.own_colours import own_colour_names
from ..naming.stack_order import group_order_names, stack_order_names
from ..options import Options
from ..page import Page
from ..parse import parse_number
from ..parts import parts_of
from ..rules import Step
from ..scales import map_number

# Imported at run time, not only for type checking: NamingStep's
# Callable[[NamingRun], None] must resolve for typeguard (dyn7, dyn8).
from .run import NamingRun

# a step of NAMING_STEPS (pipeline runs them): it sees the page's run as a
# NamingRun, the part of PageRun naming may read and set
NamingStep = Step[Callable[[NamingRun], None]]


_KEY_LIGHT = 0.9        # a legend key's background: every channel 0.9 or more
_KEY_LINE_IN_PT = 0.5   # the line sample on it within its sides, 0.5 pt to spare, and level within that
_KEY_NAME_EMS = 1.5     # its name within 1.5 font sizes right of it (technology-and-development-exploration-data-035: 0.66)


def _key_line_colours(n: NamingRun) -> None:
    """A light box with a level line drawn on it next, across its middle,
    and a name just right of it is a line sample on its key's background:
    the key takes the line's colour (technology-and-development-
    exploration-data-035: ggplot2's keys "end" and "start", 3 x 4 pt white
    boxes, a thick line 2.5 pt long on each, taken for white squares)."""
    light = [s for s in n.symbols if s.shape in ("square", "rectangle") and s.filled and
             (rgb := s.rgb) is not None and min(rgb) >= _KEY_LIGHT]
    if not light:
        return
    lines = {p.idx: p for p in n.it.paths if p.stroke and not p.fill and len(p.subpaths) == 1 and len(p.subpaths[0].segs) == 1}
    for s in light:
        p = lines.get(s.idx + 1)
        if p is None or p.stroke_rgb is None:
            continue
        # (a key with its marker on it too: the marker is its key - dpqv-022)
        if any(o is not s and o.shape in _PATCH_NAMED and abs(o.cx - s.cx) <= _KEY_LINE_IN_PT and
               abs(o.cy - s.cy) <= _KEY_LINE_IN_PT for o in n.symbols):
            continue
        x0, y0, x1, y1 = path_bbox(p)
        w, h = s.w or s.size, s.h or s.size
        t = _KEY_LINE_IN_PT
        if x0 >= s.cx - w / 2 - t and x1 <= s.cx + w / 2 + t and x1 - x0 >= w / 2 and \
                y1 - y0 <= t and abs(0.5 * (y0 + y1) - s.cy) <= min(t, h / 4) and any(
                    0 <= q.bbox[0] - (s.cx + w / 2) <= _KEY_NAME_EMS * q.size and
                    abs(mid_y(q.bbox) - s.cy) <= 0.5 * q.size and q.text.strip() for q in n.texts):
            s.rgb = p.stroke_rgb


# the markers (or bars) a row of patches over a figure may name (heading_patches)
_PATCH_NAMED: tuple[Shape, ...] = ("circle", "square", "triangle", "diamond", "plus", "cross", "asterisk", "bar")


def _swatches(n: NamingRun) -> None:
    """Bar-legend patches, too oblong to be markers, are swatches (of
    filled areas too: Bach-PhD-132's two coverage areas)."""
    _key_line_colours(n)
    # (and the boxes of box plots: ISCME2019Zeinab-008's red and blue
    # boxes, keyed by patches over each plot)
    # (less those found as square markers already: 3297663.3310314-007's
    # keys, three of six drawn a hair less oblong)
    found = [s for s in n.symbols if s.shape in ("square", "rectangle")]

    def known(s: Symbol) -> bool:
        return any(o.idx == s.idx and abs(o.cx - s.cx) <= _KEY_LINE_IN_PT and abs(o.cy - s.cy) <= _KEY_LINE_IN_PT for o in found)
    n.symbols += [s for s in patch_swatches(n.it.paths, n.texts, n.graphs,
                                            [s for s in n.symbols if s.shape in ("bar", "area") or s.shape in BOX_SHAPES],
                                            parts_of(n.page)) if not known(s)]
    # (or a row of patches over a figure, in its markers' or bars'
    # colours: 2020.01.30.927558.full-029, ipdps25-1-010)
    have = {s.idx for s in n.symbols if s.patch}
    n.symbols += [s for s in heading_patches(n.it.paths, n.texts, n.graphs,
                                             [s for s in n.symbols if s.shape in _PATCH_NAMED], parts_of(n.page))
                  if s.idx not in have and not known(s)]
    # (or the patch of a legend of one entry)
    if not any(s.patch for s in n.symbols):
        n.symbols += [s for s in lone_patches(n.it.paths, n.texts, n.graphs, [s for s in n.symbols if s.shape in ("bar", "area") or s.shape in BOX_SHAPES],
                                              parts_of(n.page)) if not known(s)]


def _past_caption(n: NamingRun) -> None:
    """Symbols past a graph's caption are none of its points."""
    n.symbols[:] = _not_past_caption(n.graphs, n.symbols, page=n.page)


_BLANK_KEYS_MIN = 3     # 2411.16433v1-211: a legend's column of three keys or more (15)
_BLANK_COLUMN_PT = 0.1  # the blank entry's mark on their middle line, within 0.1 pt (0.0)
_WHITE = 0.99           # white: every channel over 0.99 (1.0)


def _blank_entry(s: Symbol, keys: list[Symbol]) -> bool:
    """Is s the unseen white mark of a legend's blank line, in the column
    of its keys and like the one beside a heading (2411.16433v1-211:
    seaborn's line between the models and "Token")?"""
    rgb = s.rgb
    if rgb is None or min(rgb) < _WHITE:
        return False
    column = [k for k in keys if abs(k.cx - s.cx) <= _BLANK_COLUMN_PT]
    return len(column) >= _BLANK_KEYS_MIN and min(k.cy for k in column) < s.cy < max(k.cy for k in column) and \
        any(k.shape == s.shape and k.rgb == rgb for k in column)


_NAMED_POINTS_MIN = 3    # three points or more, a name beside each (2403.05812v1-008: 3 of 5)
_NAMED_APART = 3.0       # no two in one column or row: over three of their sizes apart each way (18)


def _drop_named_points(legend: dict[int, str], n: NamingRun) -> dict[int, str]:
    """The legend less a graph's points each named by a word at its right:
    three or more in a plot, of one shape, colour and size, each name its
    own, no two in a column or a row as a legend's keys stand
    (2403.05812v1-008's "LSTM", "GPT-2", "Turing-NLG" among its five
    models: data labels, no keys)."""
    looks: dict[tuple[int, str, RGB | None, float], list[int]] = {}
    for i in legend:
        s = n.symbols[i]
        g = n.graph_of(s)
        r = g["rect"]
        if s.shape != "line" and r[0] < s.cx < r[2] and r[1] < s.cy < r[3]:
            looks.setdefault((id(g), s.shape, s.rgb, round(s.size, 1)), []).append(i)
    gone: set[int] = set()
    for same in looks.values():
        at = [n.symbols[i] for i in same]
        if len(same) >= _NAMED_POINTS_MIN and len({legend[i] for i in same}) == len(same) and all(
                min(abs(a.cx - b.cx), abs(a.cy - b.cy)) > _NAMED_APART * a.size for k, a in enumerate(at) for b in at[k + 1:]):
            gone.update(same)
    return {i: v for i, v in legend.items() if i not in gone}


def _blocks(n: NamingRun) -> list[Block]:
    """The page's legends as wholes."""
    return page_blocks(n.symbols, n.texts, n.it.paths, n.graphs, page=n.page)


def _unconfirmed_lines(n: NamingRun) -> None:
    """The lines written because a legend names them (charts.expected_lines),
    looked at again now that every mark is known: one whose entry is in no
    legend any more is taken back."""
    early = n.page.graph_facts.expected_lines
    if not early:
        return
    entries = {e.name for r in _blocks(n) for e in r if e.key.line and e.key.bare()}
    n.symbols[:] = [s for s in n.symbols if id(s) not in early or n.line_names.get(id(s)) in entries]


def _own_colours(n: NamingRun) -> None:
    """Curves named by words in their own colours (naming.own_colours):
    before the legends, so that no corner of theirs level with its name is
    a key."""
    named = own_colour_names(n.graphs, n.symbols, n.texts, n.line_names)
    for s in n.symbols if named else ():
        if id(s) in named:
            s.series_name = n.line_names[id(s)] = named[id(s)]


def _page_legend(n: NamingRun) -> None:
    """The page's legends: each key's label (legend.page)."""
    legend = find_page_legend(n.symbols, n.texts, n.blobs, n.graphs, n.it.paths, page=n.page)
    # (a vertex of a line its legend sample already names is no key of
    # another label: 2406.11717v3-011's orange line, named by its sample,
    # passing behind the "pos -3" entry; a line named by a word beside one
    # of its vertices, with no sample of its own, keeps that key: ESEUR-intro)
    # (nor is the end of a slope chart's line named by the word beside it:
    # charts.assemble._name_slope_lines)
    # (nor of its own, where a legend has a sample for it: a line that starts
    # beside its name in the legend, pdf-stress seed 26's 738b6ddd5a2a)
    corners = [i for i in legend if n.symbols[i].shape == "line" and id(n.symbols[i]) in n.line_names]
    sampled = {e.name for r in _blocks(n) for e in r if e.key.line} if corners else set()
    gone = {i for i in corners if (own := n.line_names[id(n.symbols[i])]) != legend[i] or n.symbols[i].series_name or own in sampled}
    legend = {i: v for i, v in legend.items() if i not in gone}
    if legend:
        legend = _drop_note_keys(legend, n.symbols, n.texts, n.it.paths)
    if legend:
        legend = _drop_joined_keys(legend, n.symbols, n.it.paths)
    if legend:
        legend = _drop_named_points(legend, n)
    for i, v in _size_legend_keys(n.symbols, n.texts, n.graphs).items():
        legend.setdefault(i, v)
    # (and as a whole: a data point beside a name is no key, a symbol drawn
    # twice with a line between is one - naming.legend.blocks)
    places = settle(n.symbols, legend, _blocks(n)) if legend else set()
    twice = {id(n.symbols[i]) for i in places}
    # (from here on each key is the symbol itself: model.Legend)
    n.legend = Legend.of({i: v for i, v in legend.items() if i not in places}, n.symbols)
    keys = n.legend.symbols()
    if len(keys) >= _BLANK_KEYS_MIN:
        n.symbols[:] = [s for i, s in enumerate(n.symbols) if i in legend or not _blank_entry(s, keys)]
    if twice:
        n.symbols[:] = [s for s in n.symbols if id(s) not in twice]
    # (nor is a bar drawn in one path with a key: pgfplots' keys of grouped
    # bars are two little bars each - pdf-stress seed 2612's b6997f5e65eb,
    # over the feet of the first group)
    drawn_with = {s.idx for s in keys if s.patch or s.shape in ("square", "rectangle")}
    if any(s.shape == "bar" and s.idx in drawn_with for s in n.symbols):
        n.symbols[:] = [s for s in n.symbols if s.shape != "bar" or s.idx not in drawn_with or s in n.legend]
    if n.opts.debug and n.legend:
        print(f"[debug] legend keys: {sorted(set(n.legend.labels()))}", file=sys.stderr)


def _line_styles(n: NamingRun) -> None:
    """Markers alike but for their line, solid or dashed, named by it."""
    if n.legend:
        name_by_line_style(n.symbols, n.legend, n.graphs, n.it.paths)


def _boxed_names(n: NamingRun) -> None:
    """Areas and bars take the names written on their legend's boxes, of
    their colours (naming.boxed_names)."""
    name_by_boxes(n.symbols, n.texts, parts_of(n.page).rects, n.graphs)


def _grey_keys(n: NamingRun) -> None:
    """Points, lines and bands named by a legend whose keys are grey: its
    shapes, and the coloured samples beside them (naming.legend.grey_keys)."""
    names = GreyKeys(n.symbols, n.legend, n.graphs, n.texts, n.it.paths, n.graph_of)
    names.two_factors()
    names.shapes_alone()


def _two_parts(n: NamingRun) -> None:
    """A legend of two parts, shapes and colours under a heading each:
    points named by both (naming.legend.two_parts)."""
    if len(n.legend) and (heads := two_part_legend(n.symbols, n.legend, n.graphs, n.texts, n.it.paths, n.graph_of)):
        labels = n.legend.positions(n.symbols)
        n.legend = Legend.of({i: v for i, v in labels.items() if n.symbols[i] not in heads}, n.symbols)
        n.symbols[:] = [s for s in n.symbols if s not in heads]


_NOTE_REACH_EMS = 1.0   # an arrow starting within its size of a note's words (pdf-stress seed 20, ab0e3a1327f1: 0.2)
_NOTE_MIN_EMS = 1.5     # over 1.5 of their size long (4.5)
_NOTE_TIP_PT = 1.0      # its head's tip on its end within 1 pt (0.0)
_NOTE_HEAD_STEPS = 3    # drawn within three steps of it (1)
_NOTE_HEAD_EMS = 1.5    # and no larger than 1.5 of their size (not the legend's own box: horowitz2014-004)
_NOTE_COLUMN_PT = 0.3   # keys one under another: within 0.3 pt (0.0)
_NOTE_KEY_EMS = 3.0     # the "key" within 3 of their size left of them


def _drop_note_keys(legend: dict[int, str], symbols: list[Symbol], texts: list[Text], paths: list[Path]) -> dict[int, str]:
    """A "key" beside words an arrow starts from, the arrow pointing away
    from the key, is a point the note stands by, not one it names (pdf-
    stress seed 20's ab0e3a1327f1: "peak load" to the right of a line's
    corner, its arrow running down to the peak it means)."""
    drop: set[int] = set()
    strokes = {p.idx: p for p in paths if p.stroke and len(p.subpaths) == 1}
    straight = [p for p in strokes.values() if len(p.subpaths[0].segs) == 1 and not p.subpaths[0].segs.has_curves()]
    if not straight:
        return legend

    # (a stroke inside a key is its hatching, no arrow: madsk-mysql-on-
    # itanium-020's "Branch misprediction" beside a hatched swatch)
    def in_key(p: Path) -> bool:
        x0, y0, x1, y1 = path_bbox(p)
        return any(abs((x0 + x1) / 2 - k.cx) <= k.size / 2 and abs((y0 + y1) / 2 - k.cy) <= k.size / 2 and
                   max(x1 - x0, y1 - y0) <= k.size + 1.0 for k in (symbols[j] for j in legend))
    straight = [p for p in straight if not in_key(p)]
    for i, label in legend.items():
        s = symbols[i]
        # (one of a column of keys is no point: pdf-stress seed 23's
        # bae33bb7e953, error bars behind the legend for arrows)
        if any(v != label and abs(symbols[j].cx - s.cx) <= _NOTE_COLUMN_PT for j, v in legend.items()):
            continue
        note = next((t for t in texts if t.text.strip() == label.strip() and not t.rotated and
                     0 <= t.bbox[0] - s.cx <= _NOTE_KEY_EMS * t.size and
                     t.bbox[1] - t.size <= s.cy <= t.bbox[3] + t.size), None)
        if note is None:
            continue
        size = note.size
        x0, y0, x1, y1 = note.bbox

        def gap(q: Point, x0: float = x0, y0: float = y0, x1: float = x1, y1: float = y1) -> float:
            return math.hypot(max(x0 - q[0], 0.0, q[0] - x1), max(y0 - q[1], 0.0, q[1] - y1))
        for p in straight:
            a, b = p.subpaths[0].start, p.subpaths[0].segs[0][1]
            if gap(b) < gap(a):
                a, b = b, a
            if p.stroke_rgb == s.rgb or gap(a) > _NOTE_REACH_EMS * size or gap(b) < _NOTE_MIN_EMS * size or \
                    math.dist(b, (s.cx, s.cy)) <= _NOTE_MIN_EMS * size:
                continue
            if any((h := strokes.get(p.idx + k)) is not None and k and len(h.subpaths[0].segs) >= 2 and
                   any(math.dist(v, b) <= _NOTE_TIP_PT for v in vertices(h.subpaths[0])) and
                   max((hb := path_bbox(h))[2] - hb[0], hb[3] - hb[1]) <= _NOTE_HEAD_EMS * size
                   for k in range(-_NOTE_HEAD_STEPS, _NOTE_HEAD_STEPS + 1)):
                drop.add(i)
                break
    return {i: v for i, v in legend.items() if i not in drop} if drop else legend


_NOT_MARKERS: tuple[Shape, ...] = ("line", "bar", "stem", "tick", "tile", "area", "errorbar")   # (no markers: their own lines join them)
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
        return all(not (inside_rect(g['rect'], s.cx, s.cy))
                   for g in graphs)
    nums = [t for t in texts if t.value is not None and not t.rotated and has_box(t)]
    found: list[tuple[int, float, str]] = []
    for i, s in enumerate(symbols):
        if s.shape in _NOT_MARKERS or s.shape in BAND_SHAPES or not outside(s):
            continue
        r = s.cx + s.size / 2
        # (the number may start over the largest circle: right of its middle)
        near = [t for t in nums if t.bbox[0] > s.cx and t.bbox[0] - r <= _SIZE_LABEL_EMS * t.size and
                abs(mid_y(t.bbox) - s.cy) <= _SIZE_LEVEL_EMS * t.size]
        if near:
            t = min(near, key=lambda t: t.bbox[0])
            found.append((i, float(t.value or 0.0), t.text.strip()))
    out: dict[int, str] = {}
    used: set[int] = set()
    for i, _, _ in found:
        if i in used:
            continue
        col = sorted((f for f in found if abs(symbols[f[0]].cx - symbols[i].cx) <= _SIZE_COLUMN_PT),
                     key=lambda f: f[1])
        used.update(f[0] for f in col)
        sizes = [symbols[f[0]].size for f in col]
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
    keys = {i: (symbols[i].cx, symbols[i].cy) for i in points
            if symbols[i].shape not in _NOT_MARKERS and symbols[i].shape not in BAND_SHAPES}
    end_pt = max(_JOIN_END_PT, PRODUCER.tolerance_pt)     # (the producer's own: context.PRODUCER)
    look: dict[tuple, list[tuple[Point, int]]] = {}
    for j, s in enumerate(symbols):
        look.setdefault((s.shape, s.rgb), []).append(((s.cx, s.cy), j))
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
                    if p.stroke_rgb != s.rgb:
                        continue
                    for nb in (pts[k - 1] if k > 0 else None, pts[k + 1] if k + 1 < len(pts) else None):
                        if nb is None or math.dist(nb, q) <= _JOIN_LONG * max(s.size, 1.0):
                            continue
                        ends = [j for o, j in look[(s.shape, s.rgb)] if math.dist(nb, o) <= end_pt]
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
            symbols[j].series_name = legend[i]
    return {i: v for i, v in legend.items() if i not in joined}


def _without_own_value(name: str, s: Symbol, g: GraphOut) -> str:
    """A name ending in its marker's own value, to that number's decimals
    ("Austria 41.2" at 41.2: mpl-slope's left-hand labels, name and value
    in one string), without the value."""
    head, _, last = name.rpartition(" ")
    v = parse_number(last) if head.strip() else None
    if v is None or is_nominal(g["y"]):
        return name
    y = map_number(g["y"]["map"], s.cy)
    dec = len(last.split(".")[1]) if "." in last else 0
    return head.strip() if abs(y - v) <= 0.5 * 10 ** -dec else name


def _joined_label_names(n: NamingRun) -> None:
    """A marker whose data label is a word, joined to other markers by a
    line (_joined), names that line: the label is its series name
    (mpl-slope's countries beside the right-hand ends)."""
    cands = [i for i, s in enumerate(n.symbols) if s.label and not s.series_name and
             parse_number(s.label) is None and s not in n.legend]
    if not cands:
        return
    joined = _joined(cands, n.symbols, n.it.paths)
    # (two lines or more so named, each its own name: a note beside one
    # line's end - 2610.30307v1-003's "Actual: 986" - names nothing)
    if len({n.symbols[i].label for i in joined}) < _JOINED_NAMES_MIN or \
            len({n.symbols[i].label for i in joined}) < len(joined):
        return
    for i, others in joined.items():
        name = _without_own_value(n.symbols[i].label, n.symbols[i], n.graph_of(n.symbols[i]))
        n.symbols[i].label = ""
        for j in {i} | others:
            n.symbols[j].series_name = name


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
    # (or by their looks as the caption tells them)
    for key, name in caption_names(n.graphs, n.symbols, n.legend, page=n.page).items():
        n.end_names.setdefault(key, name)
    name_by_text_swatches(n.graphs, n.symbols, n.texts, n.legend, page=n.page)


def _data_labels(n: NamingRun) -> None:
    """The short texts beside points ("55%"): the label column (no legend
    or series name is a data label)."""
    names = set(n.legend.labels()) | set(n.line_names.values()) | set(n.end_names.values()) | \
        {nm for s in n.symbols if s.x_value is None and (nm := s.series_name)}
    add_data_labels(n.graphs, n.symbols, n.texts, n.legend, names, n.boxes,
                    _labellable(n.graphs, n.legend, n.opts, page=n.page), page=n.page)


def _bar_end_pairs(n: NamingRun) -> None:
    """Values printed at horizontal bars' ends as "N (M)": each bar's
    printed value (naming.barpairs)."""
    bar_end_pairs(n.symbols)


def _value_column(n: NamingRun) -> None:
    """A column of numbers beside a chart's categories: one more value each."""
    n.symbols += value_column(n.graphs, n.texts, page=n.page, debug=n.opts.debug)


def _namer(n: NamingRun) -> SeriesNamer:
    """The names the page's keys give, each legend one graph's as a whole."""
    return SeriesNamer(n.symbols, n.legend, n.graphs, n.line_names, n.end_names, _blocks(n) if len(n.legend) else [], caption_lines(n.texts))


def _series_namer(n: NamingRun) -> None:
    """Each symbol's series name, from the legend, the line legends and the
    names at series' ends (legend.namer); bars side by side whose looks are
    not told apart by their place in the group (naming.stack_order)."""
    n.namer = _namer(n)
    keys = [(s, lab) for s, lab in n.legend.items() if lab and s.shape in ("square", "rectangle")]
    if len(keys) < 2:
        return
    named = {id(s): n.namer.name(s, n.graph_of(s)) for s in n.symbols if s.shape == "bar"}
    if (more := group_order_names(n.graphs, n.symbols, keys, named)):
        for k, v in more.items():
            n.line_names.setdefault(k, v)
        n.namer = _namer(n)


def _block_names(n: NamingRun) -> None:
    """Series no key named, from the legends found as a whole
    (naming.legend.blocks)."""
    assert n.namer is not None              # (made by the step before, series_namer)
    keys = name_from_blocks(n.symbols, n.legend, n.graphs, _blocks(n), n.it.paths, n.graph_of, n.namer.name, n.namer.homes, n.serving)
    if keys:
        have = {id(s) for s in n.symbols}
        n.symbols += [s for s in {id(s): s for s, _name in keys}.values() if id(s) not in have]
        # (a box's own body, near a square, is no marker for its key being a square: BEHROOZI_PhD-107)
        middles = [(s.cx, s.cy) for s in n.symbols if s.shape == "box-median"]
        n.symbols = [s for s in n.symbols if s.shape != "square" or id(s) in {id(k) for k, _name in keys} or s in n.legend or
                     not any(abs(x - s.cx) <= 1.0 and abs(y - s.cy) <= s.tall / 2 for x, y in middles)]
        new = {id(s): name for s, name in keys}
        labels = n.legend.positions(n.symbols)
        # (a key whose name cannot be read has none still: pdf-stress seed 23, a371d1aa6eec)
        n.legend = Legend.of({i: new.get(id(s)) or labels.get(i, "") for i, s in enumerate(n.symbols) if i in labels or id(s) in new}, n.symbols)
        n.namer = _namer(n)


_SAMPLE_NAME_EMS = 1.5   # pdf-stress seed 20, d45c70a1be3c: a legend's name within 1.5 font sizes after its sample (0.8)


def _twin_axes(n: NamingRun) -> None:
    """With a scale on both sides, each series is mapped by its own."""
    assert n.namer is not None              # (made by the step before, series_namer)
    texts = n.texts
    if any("y2" in g or "x2" in g for g in n.graphs):
        # (no legend's name is a scale's title: pdf-stress seed 20's
        # d45c70a1be3c, "alpha" with its line sample over the right scale)
        samples = legend_samples(n.it.paths)
        texts = [t for t in texts if t.rotated or not any(
            0 <= t.bbox[0] - sm.box[2] <= _SAMPLE_NAME_EMS * t.size and t.bbox[1] <= mid_y(sm.box) <= t.bbox[3]
            for sm in samples)]
    twin_axes(n.graphs, n.symbols, n.namer, texts, n.opts.debug, page=n.page)


def _error_bars(n: NamingRun) -> None:
    """The ends of each point's error bars (--errbars only)."""
    if n.opts.errbars:
        n.errbars = find_error_bars(n.symbols, n.it.paths, n.graph_of, page=n.page)


def _heatmap_values(n: NamingRun) -> None:
    """Markers coloured along a colour bar: the value each colour stands
    for."""
    heatmap_values(n.graphs, n.symbols, n.it.colour_strips, n.texts, n.graph_of)


def _stack_order(n: NamingRun) -> None:
    """The layers of stacked bars in a legend's order, its colours used
    twice (naming.stack_order)."""
    for k, v in stack_order_names(n.graphs, n.symbols, n.legend.items()).items():
        n.line_names.setdefault(k, v)


def _bar_lists(n: NamingRun) -> None:
    """Bars named by a framed list beside them ("1968 Apollo (8.5K)" ...):
    their labels (naming.barlist)."""
    bar_list_labels(n.graphs, n.symbols, n.texts, category_value, page=n.page)


NAMING_STEPS: list[NamingStep] = [Step(name, fn, fn.__doc__) for name, fn in (
    ("swatches", _swatches), ("past_caption", _past_caption), ("unconfirmed_lines", _unconfirmed_lines), ("own_colours", _own_colours), ("page_legend", _page_legend), ("line_styles", _line_styles), ("boxed_names", _boxed_names),
    ("grey_keys", _grey_keys), ("two_parts", _two_parts),
    ("end_names", _end_names), ("data_labels", _data_labels), ("bar_end_pairs", _bar_end_pairs),
    ("joined_labels", _joined_label_names),
    ("value_column", _value_column),
    ("stack_order", _stack_order),
    ("series_namer", _series_namer), ("block_names", _block_names), ("twin_axes", _twin_axes), ("error_bars", _error_bars),
    ("heatmap_values", _heatmap_values), ("bar_lists", _bar_lists))]



def _labellable(graphs: list[GraphOut], legend: Legend, opts: Options, *, page: Page) -> Callable[[Symbol], bool]:
    """Whether a symbol can carry a data label: a bar, or a marker of a
    size rows.make_rows accepts.  (Line corners are no drawn marks.)"""
    keyed = legend_looks(legend)
    locate = graph_locator(graphs, page=page)

    def test(s: Symbol) -> bool:
        if s.shape == "tile":
            return True                   # a heat map's cell (its printed value)
        return s.shape != "line" and s.shape not in BAND_SHAPES and marker_sized(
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
        if s.cy >= lowest:
            out.append(s)
            continue
        _, g = graph_for_symbol(graphs, s, page=page)
        cb = g.get("caption_box")
        if cb is not None and cb[3] <= g["rect"][1] and s.cy < cb[1] and cb[0] <= s.cx <= cb[2] \
                and clip_graph(graphs, s, page=page) is not g:
            continue
        out.append(s)
    return out
