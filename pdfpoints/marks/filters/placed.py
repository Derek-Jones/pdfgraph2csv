"""Filters judged by where marks sit on the page: marks that look like
data-point markers but are not.

symbols.find_symbols accepts any small closed shape, glyph or crossing of
strokes that has the form of a marker.  On real pages many such shapes
belong to something else, and once the page's graphs are known they can be
told apart by where they sit:
- sample markers in a caption or the body text ("Binomial(20, 1/2) (o o o)"),
  bullets, and full stops drawn as shapes after formulas;
- the '+' that tick marks crossing the axis line make where the axes meet;
- symbols far from every graph, or a crowd of another drawing's.
The dashes and dots of lines are dashes.py's.
"""

from __future__ import annotations

import collections
import re
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ...colours import is_grey
from ...geometry import (
    bbox_of,
    exact_sum,
    in_a_plot,
    inside_rect,
    median,
    overlap_area,
    path_bbox,
    rect_area,
    rect_distance,
    vertices,
)
from ...model import (
    RGB,
    Box,
    GraphGeometry,
    Label,
    Path,
    Shape,
    Symbol,
    Text,
    text_of,
)
from ...spatial import BoxGrid, PointGrid, SortedIndex
from ...text.items import WORD_RE

if TYPE_CHECKING:
    from ...page import Page

# a line of horizontal text: (baseline, font size, its items' x spans, whether it has three words or more)
TextLine = tuple[float, float, list[tuple[float, float]], bool]


_ICON_GRID_PT = 20                # (boxes filed in cells of 20 pt)
_PROSE_RUN_LOOKBACK = 50          # runs of markers looked back at for one to continue
_PROSE_RUN_LEVEL_SIZES = 0.3      # markers of a run on one baseline: within 0.3 of the bigger one's size
_PROSE_RUN_GAP_SIZES = 3          # and at most 3 sizes (plus _PROSE_RUN_GAP_PT) apart
_PROSE_RUN_GAP_PT = 2             # (the gap's fixed part, pt)
_PROSE_BEYOND_GRAPHS_FRAC = 0.15  # a line of prose reaches beyond the graphs by 15% of their width


def drop_symbols_in_prose(symbols: list[Symbol], texts: list[Text], graphs: list[GraphGeometry]) -> list[Symbol]:
    """A marker drawn in a line of running text outside every graph is no
    data point and no legend key.  It counts as in the line when there is
    text on both sides of it on its baseline, within 0.75 of a font size,
    in a line of three words or more (of three letters or more: a legend
    row "o Group A o Group B" has fewer) that reaches beyond the page's
    graphs by more than 15% of their width (a legend row stays within
    them), and when it is no bigger than the text (a legend key's box is).
    A run of such markers close together counts as one (text left of the
    first and right of the last).  A dot under 0.3 of the font size just
    after text, on a line within a font size of it, needs no words around
    it: a full stop drawn as a shape after a formula's superscript.
    Symbols with a clipping box belong to the graph they were clipped to."""
    if not symbols or not texts:
        return symbols
    lines = _text_lines(texts)
    if not lines:
        return symbols
    rects = [g["rect"] for g in graphs]
    # (a marker on a plot's side is in it, whatever the last digit says:
    # fmcad-2016-proceedings-140's circles at (0, 0) and (3, 0))
    outside = sorted((s for s in symbols if not s.clip and not any(inside_rect(r, s.cx, s.cy, s.size / 2) for r in rects)),
                     key=lambda s: s.cx)
    # runs of markers along one baseline, left to right
    runs: list[list[Symbol]] = []
    for s in outside:
        for r in reversed(runs[-_PROSE_RUN_LOOKBACK:]):
            q = r[-1]
            if abs(q.cy - s.cy) <= _PROSE_RUN_LEVEL_SIZES * max(s.size, q.size) and \
                    s.cx - q.cx <= _PROSE_RUN_GAP_SIZES * max(s.size, q.size) + _PROSE_RUN_GAP_PT:
                r.append(s)
                break
        else:
            runs.append([s])
    prose = lines
    if graphs:
        gx0 = min(g["rect"][0] for g in graphs)
        gx1 = max(g["rect"][2] for g in graphs)
        reach = _PROSE_BEYOND_GRAPHS_FRAC * (gx1 - gx0)
        prose = [ln for ln in lines if ln[2][0][0] < gx0 - reach or ln[2][-1][1] > gx1 + reach]
    drop: set[int] = set()
    # (a mark in or after a line lies within a font size of its baseline:
    # 2204.07073-010's 60 000 marks, each looked for in 90 lines)
    tallest = max(ln[1] for ln in lines)
    lines_at, prose_at = SortedIndex(lines, key=lambda ln: ln[0]), SortedIndex(prose, key=lambda ln: ln[0])
    for run in runs:
        x0 = min(s.cx - s.size / 2 for s in run)
        x1 = max(s.cx + s.size / 2 for s in run)
        cy = exact_sum(s.cy for s in run) / len(run)
        size = max(s.size for s in run)
        if size > tallest or not (near := lines_at.between(cy - tallest, cy + tallest)):
            continue
        beyond = prose_at.between(cy - tallest, cy + tallest)
        if any(_in_line(ln, x0, x1, cy, size) for ln in beyond) or \
                any(_after_text(ln, x0, cy, size) for ln in near) or \
                (len(run) == 1 and any(_ends_prose(ln, x0, cy, size) for ln in beyond)):
            drop.update(id(s) for s in run)
    return [s for s in symbols if id(s) not in drop]


_END_MARK_EMS = 2.0   # an end mark within two font sizes after a line of prose (SamplingDesign_and_Analysis-318: 1.25)


def _ends_prose(ln: TextLine, x0: float, cy: float, msize: float) -> bool:
    """A lone mark no bigger than the text, within two font sizes after the
    end of a line of prose, on its line: an end-of-proof or end-of-example
    square (SamplingDesign_and_Analysis-318's after "... among the
    strata.")."""
    base, size, spans, words = ln
    return words and msize <= size and base - 0.2 * size <= cy <= base + size and \
        0 <= x0 - spans[-1][1] <= _END_MARK_EMS * size

_PROSE_WORDS = 3  # a line of prose has 3 or more words (of 3 letters or more)


def _text_lines(texts: list[Text]) -> list[TextLine]:
    """Lines of horizontal text: (baseline, font size, the items' x spans,
    whether the line has three words or more)."""
    rows = collections.defaultdict(list)
    for t in texts:
        if (t.up or (0, 1))[0] != 0 or not t.text.strip():
            continue
        rows[round(t.p0[1])].append(t)
    out = []
    for items in rows.values():
        items.sort(key=lambda t: t.p0[0])
        size = median(t.size for t in items)
        prose = len(WORD_RE.findall(" ".join(t.text for t in items))) >= _PROSE_WORDS
        out.append((items[0].p0[1], size, [(t.p0[0], t.p1[0]) for t in items], prose))
    return out


_FULL_STOP_EMS = 0.3     # a mark under 0.3 of the font size is a full stop drawn as a shape
_TEXT_BEFORE_EMS = 0.75  # text ends at most 0.75 of a font size before a mark set in it
_TEXT_OVERLAP_EMS = 0.1  # or overlaps it by 0.1 of a font size


def _after_text(ln: TextLine, x0: float, cy: float, msize: float) -> bool:
    """A tiny mark (under 0.3 of the font size) just after text on a line
    within a font size of it (a full stop after a superscript)."""
    base, size, spans, _ = ln
    if msize >= _FULL_STOP_EMS * size or not base - size <= cy <= base + size:
        return False
    return any(x0 - _TEXT_BEFORE_EMS * size <= e <= x0 + _TEXT_OVERLAP_EMS * size for _, e in spans)


_BELOW_BASELINE_EMS = 0.3  # a mark set in a line lies from 0.3 of a font size below its baseline
_ABOVE_BASELINE_EMS = 0.9  # to 0.9 of a font size above it


def _in_line(ln: TextLine, x0: float, x1: float, cy: float, msize: float) -> bool:
    """A mark spanning x0..x1 set in line `ln`: text ends just left of it
    and starts just right of it."""
    base, size, spans, prose = ln
    if msize > size or not (prose or msize < _FULL_STOP_EMS * size):
        return False        # (a mark in a line of text is no bigger than the text)
    if not base - _BELOW_BASELINE_EMS * size <= cy <= base + _ABOVE_BASELINE_EMS * size:
        return False
    left = any(x0 - _TEXT_BEFORE_EMS * size <= e <= x0 + _TEXT_OVERLAP_EMS * size for _, e in spans)
    right = any(x1 - _TEXT_OVERLAP_EMS * size <= b <= x1 + _TEXT_BEFORE_EMS * size for b, _ in spans)
    return left and right


_CORNER_TOL_PT = 0.5          # a tick at the corner where the axes cross: within 0.5 pt
_CORNER_TOL_TICKS = 0.15      # or 0.15 of a tick length
_CORNER_PLUS_MIN_TICKS = 0.7  # a corner plus is 0.7 to 2.2 tick lengths across
_CORNER_PLUS_MAX_TICKS = 2.2  # (the widest corner plus, in tick lengths)
_EDGE_ARM_PT = 0.3            # a plus near another corner: its arms end within 0.3 pt of both edges
_MINOR_TICK_FRAC = 0.5        # (or minor ticks there, half the axis's tick length)


_GRID_PALE = 0.9      # 4945566-018: a pale plus, every channel 0.9 or more (0.94)
_GRID_ON_PT = 0.5     # centred on a tick of each axis within 0.5 pt (0.0)


def drop_grid_crossings(symbols: list[Symbol], graphs: list[GraphGeometry]) -> list[Symbol]:
    """A pale plus inside a plot, centred where an x tick's line crosses a
    y tick's, is where two grid lines cross, not a data point
    (4945566-018: a #f0f0f0 plus at Jan 24, 0.2, in a plot of one black
    line - it made the graph a marker chart, its line unread)."""
    marks = [(x0, y0, x1, y1, [t for t in gx["tick_pos"]], [t for t in gy["tick_pos"]])
             for g in graphs for gx, gy in ((g["x"], g["y"]),) for x0, y0, x1, y1 in (g["rect"],)]
    if not marks:
        return symbols

    def crossing(s: Symbol) -> bool:
        rgb = s.rgb
        if s.shape not in ("plus", "cross") or rgb is None or min(rgb) < _GRID_PALE:
            return False
        return any(x0 < s.cx < x1 and y0 < s.cy < y1 and any(abs(t - s.cx) <= _GRID_ON_PT for t in xt) and
                   any(abs(t - s.cy) <= _GRID_ON_PT for t in yt) for x0, y0, x1, y1, xt, yt in marks)
    return [s for s in symbols if not crossing(s)]


_SIDE_TICKS_MIN = 3      # 1-s2.0-S0166497225000653-main-018: three ticks or more to a side (4)
_SIDE_TICK_PT = 0.3      # each at a tick's place within 0.3 pt (0.0), ending on the plot's side


def drop_side_ticks(symbols: list[Symbol], graphs: list[GraphGeometry]) -> list[Symbol]:
    """Tick marks filled as slivers, read as rectangles: one look, one at
    every tick of an axis (three or more), each ending on the plot's side
    there or opposite, a tick long, are no points (the period axes of
    1-s2.0-S0166497225000653-main-018, a page Adobe outlined)."""
    gone: set[int] = set()
    slivers = [s for s in symbols if s.filled and s.shape in ("rectangle", "square")]
    if not slivers:
        return symbols
    for g in graphs:
        x0, y0, x1, y1 = g["rect"]
        for a in (g["x"], g["y"]):
            ticks = a.get("tick_pos") or []
            if len(ticks) < _SIDE_TICKS_MIN:
                continue
            up = a.get("orient") == "y"
            for side in ((x0, x1) if up else (y0, y1)):
                at: dict[tuple[RGB | None, float], dict[int, list[int]]] = {}
                for s in slivers:
                    along, across = (s.cy, s.cx) if up else (s.cx, s.cy)
                    if abs(abs(across - side) - s.size / 2) > _SIDE_TICK_PT:
                        continue
                    k = next((k for k, t in enumerate(ticks) if abs(t - along) <= _SIDE_TICK_PT), None)
                    if k is not None:
                        at.setdefault((s.rgb, round(s.size, 1)), {}).setdefault(k, []).append(id(s))
                for found in at.values():
                    if len(found) == len(ticks):
                        gone.update(i for ids in found.values() for i in ids)
    return [s for s in symbols if id(s) not in gone] if gone else symbols


def drop_corner_ticks(symbols: list[Symbol], graphs: list[GraphGeometry]) -> list[Symbol]:
    """Ticks drawn across the axis line (seen with Excel) meet where the
    axes meet: the first x tick and the first y tick there make a '+' one
    or two tick lengths across.  Such a plus, on a tick of each axis at the
    corner where the axis lines cross, is not a data point; nor is a plus
    of tick size near another corner of the plot box, where ticks mirrored
    on the top and right edges cross."""
    corners = []
    edges: list[tuple[float, float, float]] = []  # (corner x, corner y, tick length) of other corners
    for g in graphs:
        ax = {a.get("orient"): a for a in (g["x"], g["y"])}
        if set(ax) != {"x", "y"} or ax["x"].get("pos") is None or ax["y"].get("pos") is None:
            continue
        cx, cy = ax["y"]["pos"], ax["x"]["pos"]
        L = max(ax["x"]["tick_len"], ax["y"]["tick_len"])
        tol = max(_CORNER_TOL_PT, _CORNER_TOL_TICKS * L)
        if any(abs(t - cx) <= tol for t in ax["x"]["tick_pos"]) and \
                any(abs(t - cy) <= tol for t in ax["y"]["tick_pos"]):
            corners.append((cx, cy, L, tol))
        # ticks mirrored on the top and right edges cross near the plot
        # box's other corners too (the last minor ticks of each edge): a plus
        # whose arms run in from both edges of that corner
        # (of minor ticks, commonly half the major ticks' length, when the
        # axes are read from their major ticks: 0307278v2-003)
        if L > 0:
            x0, y0, x1, y1 = g["rect"]
            edges.extend((qx, qy, f * L) for qx, qy in ((x0, y1), (x1, y1), (x1, y0))
                         for f in (1.0, _MINOR_TICK_FRAC))
    if not corners and not edges:
        return symbols

    # (the corners by size of plus, a page's pluses being of a few sizes:
    # ThomasBockPhD-073's tens of thousands)
    by_size: dict[float, list[tuple[float, float]]] = {}

    def fitting(size: float) -> list[tuple[float, float]]:
        got = by_size.get(size)
        if got is None:
            got = by_size[size] = [(qx, qy) for qx, qy, L in edges if _CORNER_PLUS_MIN_TICKS * L <= size <= _CORNER_PLUS_MAX_TICKS * L]
        return got

    def reaches(s: Symbol, qx: float, qy: float) -> bool:
        h = s.size / 2
        return min(abs(s.cx - h - qx), abs(s.cx + h - qx)) <= _EDGE_ARM_PT and \
            min(abs(s.cy - h - qy), abs(s.cy + h - qy)) <= _EDGE_ARM_PT
    # (a coloured one is a marker: a point at the corner itself - pdf-stress
    # seed 24's 318560fd14e9)
    return [s for s in symbols if not (
        s.shape == "plus" and (s.rgb is None or is_grey(s.rgb)) and (any(
            abs(s.cx - cx) <= tol and abs(s.cy - cy) <= tol and _CORNER_PLUS_MIN_TICKS * L <= s.size <= _CORNER_PLUS_MAX_TICKS * L
            for cx, cy, L, tol in corners) or any(reaches(s, *e) for e in fitting(s.size))))]


_ICON_BOX_MIN = 1.5   # a diagram icon's box: 1.5 to 6 times the shape's size across
_ICON_BOX_MAX = 6.0
_ICON_LABEL_SIDES = 1.0  # a legend label within a box width beside it


_FAR_SIDE_FRAC = 0.5  # a symbol far from every graph: farther than half the nearest one's smaller side
_FAR_MIN_PT = 30      # and 30 pt
_FAR_LABEL_EMS = 2.0  # a key's label: within 2 font sizes right of it
_BULLETS_MIN = 3    # a list's bullets: three or more in a column, farther off than the plot is high
_FAR_FEW = 5          # five shapes of their kind on the page or fewer (an icon's)
_FIGURE_LINE = re.compile(r"(?i)\s*fig(?:ure|\.)\s*\d")   # a figure caption's start
_RULE_DOTS_MIN = 6    # a dotted rule: 6 alike shapes or more in one row or column,
_RULE_LEVEL_PT = 0.5  # their middles in line within 0.5 pt,
_RULE_EVEN = 0.1      # evenly spaced (every gap within 10% of the median)
_RULE_FILL = 0.25     # (and a quarter of its places or more taken: 48 dots of 126) (evolution-debian-linux-software-net-005)
_RULE_LONG_MIN = 12   # near a plot: 12 or more, every gap a whole number of spacings (evolution-debian-linux-software-net-005)


_FIGURE_WORD = re.compile(r"(?i)\s*fig(?:ure|\.)\s*$")   # or its first word, the number set apart
_FIGURE_NUMBER = re.compile(r"\s*\d")
_FIGURE_NUMBER_EMS = 1.0  # within a text size after it (BehavioralNetworkScience-298: 0.28)


def _caption_heads(texts: Sequence[Label]) -> list[Label]:
    """The texts that begin a figure's caption: "Figure 5 ...", or "Figure"
    with "17.1" after it (the user's BehavioralNetworkScience-298)."""
    flat = [t for t in texts if t.text is not None and not t.rotated]
    return [t for t in flat if _FIGURE_LINE.match(text_of(t)) or _FIGURE_WORD.match(text_of(t)) and any(
        _FIGURE_NUMBER.match(text_of(u)) and 0 <= u.bbox[0] - t.bbox[2] <= _FIGURE_NUMBER_EMS * t.size and
        abs(u.center[1] - t.center[1]) <= t.size / 2 for u in flat)]


def _caption_line(head: Label, texts: Sequence[Label]) -> tuple[float, float]:
    """How far the first line of a caption runs, from its head on."""
    x0, x1 = head.bbox[0], head.bbox[2]
    for u in sorted((u for u in texts if not u.rotated and abs(u.center[1] - head.center[1]) <= head.size / 2), key=lambda u: u.bbox[0]):
        if 0 <= u.bbox[0] - x1 <= _FIGURE_NUMBER_EMS * head.size:
            x1 = u.bbox[2]
    return x0, x1


def drop_far_symbols(symbols: list[Symbol], graphs: list[GraphGeometry], texts: Sequence[Label]) -> list[Symbol]:
    """Shapes outside every graph and far from all of them (farther than
    half the nearest graph's smaller side, and than 30 pt) that are like
    no shape inside a graph (shape, fill and colour), five of their kind
    on the page or fewer, are no points nor
    keys: the white bubble of BanditAlgorithms_book-102's flask icon in
    the margin, 100 pt above the plot, was its only marker and hid its two
    lines.  A legend's keys are like the points they name, wherever the
    legend stands, or have their label just right of them (within two
    font sizes, on their line: 2411.16433v1-066's "Falcon-7b-instruct"
    triangle, a series with no such points; `texts` holds unread words
    too); squares and rectangles (bar-legend patches) stay.  Shapes
    beyond a figure caption from their nearest graph go, whatever their
    kind (another figure's)."""
    from ..symbols import symbol_signature
    if not graphs:
        return symbols

    def far(s: Symbol) -> bool:
        for g in graphs:
            x0, y0, x1, y1 = g["rect"]
            reach = max(_FAR_MIN_PT, _FAR_SIDE_FRAC * min(x1 - x0, y1 - y0))
            if rect_distance(g["rect"], s.cx, s.cy) <= reach:
                return False
        return True
    inside = {symbol_signature(s) for s in symbols
              if in_a_plot(graphs, s.cx, s.cy)}
    def labelled(s: Symbol) -> bool:
        right = s.cx + s.size / 2
        # (unread words, drawn as outlines, too: 1-s2.0-S2001037021003627-
        # main page 4's legend names, its open "Atomic" circle)
        return any((t.text is None or (not t.rotated and t.text.strip())) and
                   0 <= t.bbox[0] - right <= _FAR_LABEL_EMS * t.size and
                   abs(t.center[1] - s.cy) <= 0.6 * t.size for t in texts)
    # (a few only: a drawing beside the plot of many shapes is reported -
    # the networks above 2204.07073-010's bars)
    count: dict[tuple[str, bool, str], int] = {}
    for s in symbols:
        count[symbol_signature(s)] = count.get(symbol_signature(s), 0) + 1
    # (far shapes in an evenly spaced row or column are a dotted rule of a
    # diagram, of whatever kind or number: Google-consumer-workloads-data-
    # movement-004's tiny squares down the columns of Figure 3, 60 pt
    # from the bar chart they were given to)
    rules = _dotted_rules([s for s in symbols if symbol_signature(s) not in inside and far(s)])
    # (a long rule of dots outside every plot, near one or not: evolution-
    # debian-linux-software-net-005's 130 dots 2 pt apart down the right
    # margin, 20 and 33 pt beside two plots, given to them as 46 points)
    rules |= _dotted_rules([s for s in symbols if symbol_signature(s) not in inside and
                            not in_a_plot(graphs, s.cx, s.cy)],
                           _RULE_LONG_MIN)
    # (three marks or more down one column, of a kind no plot has, each
    # farther from every plot than its plot is high: a list's bullets, no
    # legend's keys - IT_Measurement_Compendium-112's, 149 pt over a chart
    # of 111)
    columns: dict[tuple[tuple[str, bool, str], int], list[Symbol]] = {}
    for s in symbols:
        if symbol_signature(s) not in inside and s.shape not in ("square", "rectangle"):
            columns.setdefault((symbol_signature(s), round(s.cx)), []).append(s)
    for col in columns.values():
        if len(col) >= _BULLETS_MIN and all(rect_distance(g["rect"], s.cx, s.cy) > max(_FAR_MIN_PT, g["rect"][3] - g["rect"][1])
                                            for s in col for g in graphs):
            rules.update(id(s) for s in col)
    # (shapes beyond a figure caption from the graph nearest them, above or
    # below it, are another figure's: Fuchs_PhD-062's diagram over
    # "Figure 3.12: ...", its box behind "C0" 81 pt above the scatter plot
    # of Figure 3.13)
    caps = [(t.center[1], *_caption_line(t, texts)) for t in _caption_heads(texts)]
    if caps:
        for sy in symbols:
            if in_a_plot(graphs, sy.cx, sy.cy):
                continue
            # (a mark clipped to a plot is that plot's, wherever it stands:
            # plus-symbols-log-axes's markers beyond the axis ranges)
            if (clip := sy.clip) is not None and any(overlap_area(clip, g["rect"]) > 0 for g in graphs):
                continue
            g = min(graphs, key=lambda g: rect_distance(g["rect"], sy.cx, sy.cy))
            x0, y0, x1, y1 = g["rect"]
            lo, hi = (y1, sy.cy) if sy.cy > y1 else (sy.cy, y0) if sy.cy < y0 else (0.0, 0.0)
            if hi > lo and any(lo < at < hi and c0 < x1 and c1 > x0 for at, c0, c1 in caps):
                rules.add(id(sy))
    return [s for s in symbols if id(s) not in rules and (
        s.shape in ("square", "rectangle") or symbol_signature(s) in inside or
        count[symbol_signature(s)] > _FAR_FEW or not far(s) or labelled(s))]


def drop_caption_marks(symbols: list[Symbol], graphs: list[GraphGeometry], texts: Sequence[Label]) -> list[Symbol]:
    """Shapes outside every graph with a figure caption ("Figure 5 ...")
    just right of them, on its line (within two font sizes), are the
    caption's mark, no points nor keys: Maj-Petr_PhD-135's gold square
    before "Figure 5 TypeScript over time" (LIPIcs) was a legend key
    named by the caption."""
    heads = _caption_heads(texts)
    if not graphs or not heads:
        return symbols

    def caption_mark(s: Symbol) -> bool:
        if in_a_plot(graphs, s.cx, s.cy):
            return False
        right = s.cx + s.size / 2
        return any(0 <= t.bbox[0] - right <= _FAR_LABEL_EMS * t.size and
                   abs(t.center[1] - s.cy) <= 0.6 * t.size for t in heads)
    return [s for s in symbols if not caption_mark(s)]


def _dotted_rules(symbols: list[Symbol], least: int = 0) -> set[int]:
    """ids of the symbols that stand in evenly spaced rows or columns of
    six or more of one kind (symbol_signature), level within 0.5 pt.  With
    `least`, rows of that many or more whose every gap is a whole number of
    the smallest (within 10% of it), filling a quarter of the places or
    more: dots of a rule missing where they were read as no shape or
    another."""
    from ..symbols import symbol_signature
    out: set[int] = set()
    kinds: dict[tuple[str, bool, str], list[Symbol]] = {}
    for s in symbols:
        kinds.setdefault(symbol_signature(s), []).append(s)
    for group in kinds.values():
        if len(group) < max(least, _RULE_DOTS_MIN):
            continue
        for k in (0, 1):                  # 0: columns (one x), 1: rows (one y)
            def across(s: Symbol, k: int = k) -> float:
                return s.cx if k == 0 else s.cy

            def along(s: Symbol, k: int = k) -> float:
                return s.cy if k == 0 else s.cx
            lines: dict[int, list[Symbol]] = {}
            for s in group:
                lines.setdefault(round(across(s) / _RULE_LEVEL_PT), []).append(s)
            for run in lines.values():
                if len(run) < max(least, _RULE_DOTS_MIN):
                    continue
                run.sort(key=along)
                gaps = [along(b) - along(a) for a, b in zip(run, run[1:])]
                m = (min(gaps) if least else median(gaps))
                if least and m > 0 and len(run) - 1 < _RULE_FILL * (along(run[-1]) - along(run[0])) / m:
                    continue                  # (too few of the rule's places taken)
                if m > 0 and all(abs(gp - (max(1, round(gp / m)) if least else 1) * m) <= _RULE_EVEN * m
                                 for gp in gaps):
                    out |= {id(s) for s in run}
    return out


def drop_diagram_icons(symbols: list[Symbol], paths: list[Path], texts: list[Text],
                       graphs: list[GraphGeometry]) -> list[Symbol]:
    """Shapes outside every graph, each inside a small closed box drawn
    round it (1.5 to 6 times its size across) that holds no text, are parts
    of the icons of a diagram, not data points: 2308.00088v1-005's
    photodetector, a diode's triangle in a rounded box, under the spectrum
    it was nearest to, stood for that plot's only marker and hid its curve.
    The box must hold more drawing than the shape (the diode's bar) and
    have no text level with it beside it: a legend key's box (R's, ggplot2's)
    has its label there.  Markers inside the graphs stay."""
    if not graphs:
        return symbols
    out = [s for s in symbols if not in_a_plot(graphs, s.cx, s.cy)]
    if not out:
        return symbols
    # (every closed shape in `grid`, for the drawing inside a box; in
    # `frames` only those large enough to frame the smallest shape:
    # 2204.07073-010's 60 000 shapes outside its graph, each against the
    # outlines of all its neighbours - 42 s)
    grid: BoxGrid[int]
    frames: BoxGrid[int]
    grid, frames, boxes = BoxGrid(_ICON_GRID_PT), BoxGrid(_ICON_GRID_PT), {}
    smallest = _ICON_BOX_MIN * max(min(s.size for s in out), 1e-6)
    for p in paths:
        if not (p.fill or any(sp.closed for sp in p.subpaths)):
            continue
        pts = [q for sp in p.subpaths for q in vertices(sp)]
        if pts:
            b = boxes[p.idx] = bbox_of(pts)
            grid.add(p.idx, b)
            if min(b[2] - b[0], b[3] - b[1]) >= smallest:
                frames.add(p.idx, b)
    # (words filed by height, each box judged once: 2204.07073-010's
    # thousands of shapes outside its graphs, each against every word of
    # the page for every box round it - 103 s)
    words = SortedIndex([t for t in texts if t.text.strip()], key=lambda t: t.center[1])
    judged: dict[int, bool] = {}

    def wordless(idx: int, b: Box, w: float) -> bool:
        """No word inside box b nor level with it just beside it."""
        if idx not in judged:
            judged[idx] = not any(
                inside_rect(b, *t.center) or
                0 <= t.bbox[0] - b[2] <= _ICON_LABEL_SIDES * w or 0 <= b[0] - t.bbox[2] <= _ICON_LABEL_SIDES * w
                for t in words.between(b[1], b[3]))
        return judged[idx]
    gone = set()
    for s in out:
        size = max(s.size, 1e-6)
        for idx in frames.near((s.cx, s.cy, s.cx, s.cy)):
            b = boxes[idx]                    # (its own fill and outline are no bigger than it)
            w, h = b[2] - b[0], b[3] - b[1]
            if not (_ICON_BOX_MIN * size <= min(w, h) and max(w, h) <= _ICON_BOX_MAX * size):
                continue
            if not inside_rect(b, s.cx, s.cy):
                continue
            # (a legend key's box has its label level with it, beside it;
            # an icon holds more drawing than the shape - the diode's bar)
            if not wordless(idx, b, w):
                continue
            own = {s.idx + d for d in (-1, 0, 1)}
            if not any(j not in own and j != idx and boxes[j][0] >= b[0] and boxes[j][2] <= b[2] and
                       boxes[j][1] >= b[1] and boxes[j][3] <= b[3] and
                       not (boxes[j][0] <= s.cx <= boxes[j][2] and boxes[j][1] <= s.cy <= boxes[j][3])
                       for j in grid.near(b)):
                continue
            gone.add(id(s))
            break
    return [s for s in symbols if id(s) not in gone]


_COPY_X_PT = 0.01      # 2605.22535v1-018: a point drawn in both stretches at one x, within 0.01 pt (0.0)
_COPY_Y_PT = 0.02      # and at one value: the place it has on its own scale within 0.02 pt (0.0)
_STRETCH_PT = 1.0      # its clip the plot of a stretch: foot and top within 1 pt (0.0)


def drop_broken_copies(symbols: list[Symbol], graphs: list[GraphGeometry]) -> list[Symbol]:
    """matplotlib's broken axis draws every point in both plots, each
    clipped to its plot: of a point drawn at one x and one value in two
    stretches of a broken y axis, the one seen is the point (the lower
    where both are, the scales overlapping, or neither, its middle just
    past both edges).  The other, clipped away, lies
    where the other stretch's scale gives it another value (2605.22535v1-
    018: a point at 152 read again as 278.8)."""
    gone: set[int] = set()
    for g in graphs:
        stretches = g.get("stretches")
        if not stretches:
            continue
        x0, _, x1, _ = g["rect"]
        parts: list[list[Symbol]] = [[] for _ in stretches]
        for s in symbols:
            c = s.clip
            if c is None or not x0 - _STRETCH_PT <= s.cx <= x1 + _STRETCH_PT:
                continue
            for k, (lo, hi, _a, _b) in enumerate(stretches):
                if abs(c[1] - lo) <= _STRETCH_PT and abs(c[3] - hi) <= _STRETCH_PT:
                    parts[k].append(s)
        grids: list[PointGrid[Symbol]] = []
        for part in parts:
            grid: PointGrid[Symbol] = PointGrid(1.0)
            for s in part:
                grid.add(s, s.cx, s.cy)
            grids.append(grid)

        def seen(s: Symbol, k: int, spans: list[tuple[float, float, float, float]] = stretches) -> bool:
            return spans[k][0] <= s.cy <= spans[k][1]
        for k, part in enumerate(parts):
            _lo, _hi, a, b = stretches[k]
            for s in part:
                for j, (_l, _h, c2, d2) in enumerate(stretches):
                    if j == k:
                        continue
                    y = (a * s.cy + b - d2) / c2      # (its value's place in stretch j)
                    if any(abs(t.cx - s.cx) <= _COPY_X_PT and abs(t.cy - y) <= _COPY_Y_PT and t.shape == s.shape and
                           t.rgb == s.rgb and (seen(t, j), k) > (seen(s, k), j) for t in grids[j].near(s.cx, y)):
                        gone.add(id(s))
                        break
    return [s for s in symbols if id(s) not in gone] if gone else symbols


def drop_foreign_crowds(symbols: list[Symbol], graphs: list[GraphGeometry], *, page: Page) -> list[Symbol]:
    """Markers of a drawing laid over a plot are not its data: in a graph
    whose markers are clipped to its box (10 or more), 100 or more symbols
    in the box clipped otherwise, over twice as many as its own, are
    dropped (the stippled hare and lynx drawn across plot a of
    song2025rigorous-002, clipped to the whole figure).  Outside a plot
    box, a crowd (100 or more symbols, over twice as many as inside) is
    dropped only when its sizes vary like a stippled drawing's (under 80%
    of them within 25% of the median size: the drawings of panel b in
    song2025rigorous-002; those over three times the median size, legend
    keys, stay); markers of one size stay, as the user wants
    the nodes of the networks drawn above 2204.07073-010's bars, read
    through the bars' axes."""
    if not symbols or not graphs:
        return symbols
    drop = _foreign_crowds(symbols, graphs, page=page) | _stippled_outside(symbols, graphs, page=page)
    return [s for s in symbols if id(s) not in drop] if drop else symbols


_CROWD_MIN = 100           # a crowd: 100 or more symbols
_CROWD_OVER = 2            # over twice as many as the graph's own
_STIPPLE_SIZE_FRAC = 0.25  # a crowd of one size: 80% of its sizes within 25% of the median
_STIPPLE_ALIKE_FRAC = 0.8  # (the share of sizes near the median for one size)
_LEGEND_KEY_SIZES = 3      # symbols over 3 times the median size are legend keys


def _stippled_outside(symbols: list[Symbol], graphs: list[GraphGeometry], *, page: Page) -> set[int]:
    """Ids of the symbols of crowds of mixed sizes outside a plot box (see
    drop_foreign_crowds)."""
    from ...graphs import graph_locator
    outside = collections.defaultdict(list)
    inside: collections.Counter[int] = collections.Counter()
    locate = graph_locator(graphs, page=page)
    for s in symbols:
        d, g = locate(s)
        if d > 0 and locate.clip(s) is None:
            outside[id(g)].append(s)
        else:
            inside[id(g)] += 1
    drop: set[int] = set()
    for gid, outs in outside.items():
        if len(outs) < _CROWD_MIN or len(outs) <= _CROWD_OVER * inside[gid]:
            continue
        m = median(s.size for s in outs)
        if sum(abs(s.size - m) <= _STIPPLE_SIZE_FRAC * m for s in outs) < _STIPPLE_ALIKE_FRAC * len(outs):
            # (bigger ones, over three times the median, are legend keys)
            drop.update(id(s) for s in outs if s.size <= _LEGEND_KEY_SIZES * m)
    return drop


_CLIPPED_OWN_MIN = 10  # a graph whose markers are clipped to its box: 10 or more


def _foreign_crowds(symbols: list[Symbol], graphs: list[GraphGeometry], *, page: Page) -> set[int]:
    """Ids of the markers of a drawing laid over a plot: in a graph whose
    markers are clipped to its box (10 or more), 100 or more symbols in the
    box clipped otherwise, over twice as many as its own, are not its data
    (the stippled hare and lynx drawn across plot a of
    song2025rigorous-002, clipped to the whole figure)."""
    from ...graphs import graph_locator
    own: collections.Counter[int] = collections.Counter()
    own_styles: dict[int, set[tuple]] = collections.defaultdict(set)
    other = collections.defaultdict(list)
    locate = graph_locator(graphs, page=page)
    for s in symbols:
        g = locate.clip(s)
        if g is not None:
            own[id(g)] += 1
            own_styles[id(g)].add(_style(s))
            continue
        d, g = locate(s)
        if d <= 0 and s.clip:
            other[id(g)].append(s)
    drop: set[int] = set()
    for gid, outs in other.items():
        if own[gid] >= _CLIPPED_OWN_MIN and len(outs) >= _CROWD_MIN and len(outs) > _CROWD_OVER * own[gid]:
            # (markers like the graph's own are its own: 1209.1411v2-012's
            # Origin panels clip the markers at the plot's edges to the plot
            # and the rest, of the same shapes and colours, to the figure)
            if sum(_style(s) in own_styles[gid] for s in outs) >= _CROWD_OWN_STYLE_FRAC * len(outs):
                continue
            drop.update(id(s) for s in outs)
    return drop


_CROWD_OWN_STYLE_FRAC = 0.5   # a crowd half of whose markers look like the graph's own is its own


def _style(s: Symbol) -> tuple[str, bool, tuple[float, ...] | None, float]:
    """A marker's look: shape, fill, colour and size (to a tenth of a point:
    song2025rigorous-002's stippled dots, of all sizes, are black circles
    like its markers)."""
    rgb = s.rgb
    return (s.shape, bool(s.filled), tuple(round(c, 2) for c in rgb) if rgb else None, round(s.size, 1))


_BACKGROUND_FRAC = 0.9  # a plot background spans 90% of the plot box both ways


def drop_plot_backgrounds(symbols: list[Symbol], graphs: list[GraphGeometry]) -> list[Symbol]:
    """A filled square spanning 90% or more of a graph's plot box both ways
    is the plot's background, not a marker.  matplotlib fills each axes
    with a white rectangle; in a figure of two panels side by side
    (mpl-line-errorbars) that rectangle is nearly square, so it passed for
    a 200 pt marker, and a graph with a marker reports no line vertices:
    the page gave no points at all.  (Too large to be reported anyway: the
    size limit on markers is applied only when rows are written.)"""
    def background(s: Symbol) -> bool:
        if s.shape not in ("square", "rectangle") or not s.filled:
            return False
        for g in graphs:
            x0, y0, x1, y1 = g["rect"]
            if (s.size >= _BACKGROUND_FRAC * (x1 - x0) and s.size >= _BACKGROUND_FRAC * (y1 - y0)
                    and x0 <= s.cx <= x1 and y0 <= s.cy <= y1):
                return True
        return False
    return [s for s in symbols if not background(s)]


_BIG_MIN = 3             # mpltest-big-markers: three or more big markers alike
_BIG_MAX_SIDE = 0.25     # each a quarter of the plot's shorter side or less (0.16)
_BIG_SMALL_SIDE = 0.1    # none in the plot small enough for a marker anyway (--max-symbol-frac)
_BIG_SAME_PT = 0.05      # of one size within 0.05 pt
_BIG_SHAPES: frozenset[Shape] = frozenset(("circle", "diamond", "thin-diamond", "triangle", "polygon"))     # no box, tile or swatch


_HUGE_SIDE = 0.45        # gg-huge-points: discs up to 45% of the plot's shorter side (0.43)


def _huge_discs(g: GraphGeometry, symbols: list[Symbol], paths: list[Path], texts: list[Text]) -> list[Symbol]:
    """Filled circles alike in size and colour that are all there is in a
    plot of two number scales but its grid and ground, no words in it:
    points, however big and few (gg-huge-points: ggplot2's
    geom_point(size = 50), to show its transparency)."""
    if any(g[k]["map"]["kind"] == "nominal" for k in ("x", "y")):
        return []
    x0, y0, x1, y1 = g["rect"]
    side = min(x1 - x0, y1 - y0)
    mine = [s for s in symbols if x0 <= s.cx <= x1 and y0 <= s.cy <= y1]
    if not mine or any(s.shape != "circle" or not s.filled or not _BIG_SMALL_SIDE * side < s.size <= _HUGE_SIDE * side or
                       s.rgb != mine[0].rgb or abs(s.size - mine[0].size) > _BIG_SAME_PT for s in mine):
        return []
    if any(x0 < t.center[0] < x1 and y0 < t.center[1] < y1 and t.text.strip() for t in texts):
        return []
    steps = {s.idx for s in mine}
    for p in paths:
        if p.idx in steps:
            continue
        b = path_bbox(p)
        level = b[2] - b[0] <= _BIG_SAME_PT or b[3] - b[1] <= _BIG_SAME_PT
        round_it = b[0] <= x0 + 1 and b[1] <= y0 + 1 and b[2] >= x1 - 1 and b[3] >= y1 - 1
        if not level and not round_it and b[0] < x1 - 1 and b[2] > x0 + 1 and b[1] < y1 - 1 and b[3] > y0 + 1:
            return []
    return mine


def mark_big_series(symbols: list[Symbol], texts: list[Text], graphs: list[GraphGeometry], paths: list[Path]) -> list[Symbol]:
    """Markers too big to be told from boxes and drawings by their size
    are markers when they are all the plot has: three or more alike in
    shape (no square), colour and size, up to a quarter of the plot's
    shorter side, wholly or partly inside it, with no text in any
    (mpltest-big-markers: matplotlib's 30 pt open diamonds in a plot 266
    pt high); and _huge_discs."""
    out = {}
    for g in graphs:
        x0, y0, x1, y1 = g["rect"]
        side = min(x1 - x0, y1 - y0)
        out.update({id(s): True for s in _huge_discs(g, symbols, paths, texts)})
        mine = [s for s in symbols if x0 <= s.cx <= x1 and y0 <= s.cy <= y1 and s.size < _BIG_MAX_SIDE * 2 * side]
        if len(mine) < _BIG_MIN or any(not _BIG_SMALL_SIDE * side < s.size <= _BIG_MAX_SIDE * side for s in mine):
            continue
        look = mine[0]
        if look.shape not in _BIG_SHAPES or any(
                s.shape != look.shape or s.filled != look.filled or s.rgb != look.rgb or
                abs(s.size - look.size) > _BIG_SAME_PT for s in mine):
            continue
        if any(abs(t.center[0] - s.cx) <= s.size / 2 and abs(t.center[1] - s.cy) <= s.size / 2
               for t in texts for s in mine):
            continue
        out.update({id(s): True for s in mine})
    if not out:
        return symbols
    marked: list[Symbol] = [s.replace(marker=True) if id(s) in out else s for s in symbols]
    return marked


_FRAME_MIN_W_PT = 5    # a legend frame is at least 5 pt wide
_FRAME_MIN_H_PT = 3    # and 3 pt tall
_FRAME_MAX_GRAPHS = 3  # no larger than a third of the largest graph
_FRAME_MIN_SIZES = 3   # a frame round a symbol is over 3 sizes (plus 1 pt) wide


def mark_legend_frames(symbols: list[Symbol], paths: list[Path], graphs: list[GraphGeometry], *, page: Page) -> list[Symbol]:
    """A legend's keys go to one graph together: the one nearest the
    legend's frame, not each the graph nearest itself.  3576042-018
    (matplotlib, six panels in three rows) puts each legend, framed, under
    its graph's x axis label; the frame's lower row of keys lies nearer
    the top of the graph below.  A symbol outside every graph gets
    "frame", the box of the smallest closed path holding it (no larger
    than a third of the nearest graph, and holding no graph) that holds two
    or more such symbols."""
    from ...graphs import graphs_at
    if not graphs:
        return symbols
    out = [s for s in symbols if not graphs_at(graphs, s.cx, s.cy, page=page)]
    if len(out) < 2:
        return symbols
    gmax = max(rect_area(g["rect"]) for g in graphs)
    boxes = []
    for p in paths:
        for sp in p.subpaths:
            if not sp.closed and not p.fill:
                continue
            if len(sp.segs) < 3:
                continue
            b = bbox_of(vertices(sp))
            w, h = b[2] - b[0], b[3] - b[1]
            if w < _FRAME_MIN_W_PT or h < _FRAME_MIN_H_PT or w * h > gmax / _FRAME_MAX_GRAPHS:
                continue
            if any(rect_distance(b, (g["rect"][0] + g["rect"][2]) / 2, (g["rect"][1] + g["rect"][3]) / 2) == 0
                   for g in graphs):
                continue
            boxes.append(b)
    if not boxes:
        return symbols
    held = {}          # box -> how many symbols it holds (counted once per box)
    for s in out:
        if s.idx < 0:
            continue
        holding = [b for b in boxes if b[0] < s.cx < b[2] and b[1] < s.cy < b[3]
                   and not (b[2] - b[0] < _FRAME_MIN_SIZES * s.size + 1)]
        if not holding:
            continue
        b = min(holding, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
        key = tuple(b)
        if key not in held:
            held[key] = sum(1 for o in out if b[0] < o.cx < b[2] and b[1] < o.cy < b[3])
        if held[key] >= 2:
            s.frame = b
    return symbols


_DOT_CELL_PT = 5         # dot glyphs filed in cells of 5 pt
_DOT_CENTRE_SIZES = 0.3  # the glyph centred on the circle within 0.3 of its size
_DOT_COLOUR = 0.05       # of its colour within 0.05 in each channel


def fill_circles_under_dots(symbols: list[Symbol], texts: list[Text]) -> list[Symbol]:
    """An open circle with a "\u25cf" character of its colour centred on it
    is a filled circle: Seongmin-PhD-044 (cairo) draws each ggplot outlier
    as a stroked circle and a black-circle glyph of the plot's font over it.
    The glyph's centre: the middle of its advance, half its up vector up
    (within 0.3 of the circle's size)."""
    dots = []
    for t in texts:
        if t.text.strip() != "\u25cf" or not t.up:
            continue
        (x0, y0), (x1, y1), (ux, uy) = t.p0, t.p1, t.up
        dots.append(((x0 + x1) / 2 + 0.5 * ux, (y0 + y1) / 2 + 0.5 * uy, t.rgb))
    if not dots:
        return symbols
    grid: PointGrid[int] = PointGrid(_DOT_CELL_PT)
    for k, (x, y, _) in enumerate(dots):
        grid.add(k, x, y)
    for s in symbols:
        if s.shape != "circle" or s.filled:
            continue
        tol = _DOT_CENTRE_SIZES * max(s.size, 1.0)
        for k in grid.near(s.cx, s.cy):
            x, y, rgb = dots[k]
            if abs(x - s.cx) <= tol and abs(y - s.cy) <= tol and \
                    (rgb is None or s.rgb is None or
                     max(abs(a - b) for a, b in zip(rgb, s.rgb)) <= _DOT_COLOUR):
                s.filled = True
    return symbols


_CROSSED_CENTRE_SIZES = 0.1  # square and plus centred within a tenth of the square's size
_CROSSED_SIZE_FRAC = 0.15    # their sizes within 15%


def merge_crossed_squares(symbols: list[Symbol]) -> list[Symbol]:
    """An open square and a plus of one colour and centre (within a tenth
    of the square's size; sizes within 15%) are one marker, the square with
    a plus in it (R's pch 12): wp_21_1036-019's "6 weeks from 18 weeks".
    Reported as "square-plus" (open)."""
    plus: dict[tuple[int, int], list[int]] = {}
    for k, s in enumerate(symbols):
        if s.shape == "plus":
            plus.setdefault((round(s.cx), round(s.cy)), []).append(k)
    if not plus:
        return symbols
    gone = set()
    for s in symbols:
        if s.shape != "square" or s.filled:
            continue
        size = s.size
        cx, cy = round(s.cx), round(s.cy)
        for key in ((cx + i, cy + j) for i in (-1, 0, 1) for j in (-1, 0, 1)):
            hit = next((k for k in plus.get(key, ()) if k not in gone and
                        symbols[k].rgb == s.rgb and
                        abs(symbols[k].cx - s.cx) <= _CROSSED_CENTRE_SIZES * size and
                        abs(symbols[k].cy - s.cy) <= _CROSSED_CENTRE_SIZES * size and
                        abs(symbols[k].size - size) <= _CROSSED_SIZE_FRAC * size), None)
            if hit is not None:
                gone.add(hit)
                s.shape = "square-plus"
                break
    return [s for k, s in enumerate(symbols) if k not in gone]
