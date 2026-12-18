"""Filters judged by where marks sit on the page: marks that look like
data-point markers but are not.

symbols.find_symbols accepts any small closed shape, glyph or crossing of
strokes that has the form of a marker.  On real pages many such shapes
belong to something else, and once the page's graphs are known they can be
told apart by where they sit:
- sample markers in a caption or the body text ("Binomial(20, 1/2) (o o o)"),
  bullets, and full stops drawn as shapes after formulas;
- the '+' that tick marks crossing the axis line make where the axes meet;
- the dashes of a dashed border round a note, drawn as small squares;
- the little squares filling the joints of a table ruled with thin filled
  rectangles.
"""

from __future__ import annotations

import collections
import math
import re
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ...geometry import (
    bbox_of,
    box_of,
    encloses,
    inside_rect,
    median,
    overlap_area,
    polyline_distance,
    principal_axis,
    rect_area,
    rect_distance,
    subpath_bbox,
    vertices,
)
from ...model import RGB, Box, GraphGeometry, Label, Path, Point, Symbol, Text, text_of
from ...spatial import BoxGrid, DisjointSets, PointGrid, SortedIndex
from ...text.items import WORD_RE

if TYPE_CHECKING:
    from ...page import Page

# a line of horizontal text: (baseline, font size, its items' x spans, whether it has three words or more)
TextLine = tuple[float, float, list[tuple[float, float]], bool]
# a small filled piece that may be a dash of a patterned line:
# (x middle, path idx, (short side, long side, angle), y middle, oblong, of several subpaths)
DashPiece = tuple[float, int, tuple[float, float, float], float, bool, bool]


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
    outside = sorted((s for s in symbols if not s.get("clip")
                      and not any(rect_distance(g["rect"], s["cx"], s["cy"]) == 0 for g in graphs)),
                     key=lambda s: s["cx"])
    # runs of markers along one baseline, left to right
    runs = []
    for s in outside:
        for r in reversed(runs[-_PROSE_RUN_LOOKBACK:]):
            q = r[-1]
            if abs(q["cy"] - s["cy"]) <= _PROSE_RUN_LEVEL_SIZES * max(s["size"], q["size"]) and \
                    s["cx"] - q["cx"] <= _PROSE_RUN_GAP_SIZES * max(s["size"], q["size"]) + _PROSE_RUN_GAP_PT:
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
    drop = set()
    for run in runs:
        x0 = min(s["cx"] - s["size"] / 2 for s in run)
        x1 = max(s["cx"] + s["size"] / 2 for s in run)
        cy = sum(s["cy"] for s in run) / len(run)
        size = max(s["size"] for s in run)
        if any(_in_line(ln, x0, x1, cy, size) for ln in prose) or \
                any(_after_text(ln, x0, cy, size) for ln in lines) or \
                (len(run) == 1 and any(_ends_prose(ln, x0, cy, size) for ln in prose)):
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
        if t.get("up", (0, 1))[0] != 0 or not text_of(t).strip():
            continue
        rows[round(t["p0"][1])].append(t)
    out = []
    for items in rows.values():
        items.sort(key=lambda t: t["p0"][0])
        size = median(t.get("size") or 1.0 for t in items)
        prose = len(WORD_RE.findall(" ".join(text_of(t) for t in items))) >= _PROSE_WORDS
        out.append((items[0]["p0"][1], size, [(t["p0"][0], t["p1"][0]) for t in items], prose))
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


def drop_corner_ticks(symbols: list[Symbol], graphs: list[GraphGeometry]) -> list[Symbol]:
    """Ticks drawn across the axis line (seen with Excel) meet where the
    axes meet: the first x tick and the first y tick there make a '+' one
    or two tick lengths across.  Such a plus, on a tick of each axis at the
    corner where the axis lines cross, is not a data point; nor is a plus
    of tick size near another corner of the plot box, where ticks mirrored
    on the top and right edges cross."""
    corners = []
    edges = []              # (corner x, corner y, tick length) of other corners
    for g in graphs:
        ax = {a.get("orient"): a for a in (g["x"], g["y"])}
        if set(ax) != {"x", "y"} or ax["x"].get("pos") is None or ax["y"].get("pos") is None:
            continue
        cx, cy = ax["y"]["pos"], ax["x"]["pos"]
        L = max(ax["x"].get("tick_len") or 0, ax["y"].get("tick_len") or 0)
        tol = max(_CORNER_TOL_PT, _CORNER_TOL_TICKS * L)
        if any(abs(t - cx) <= tol for t in ax["x"].get("tick_pos", ())) and \
                any(abs(t - cy) <= tol for t in ax["y"].get("tick_pos", ())):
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

    def reaches(s: Symbol, qx: float, qy: float, L: float) -> bool:
        h = s["size"] / 2
        return _CORNER_PLUS_MIN_TICKS * L <= s["size"] <= _CORNER_PLUS_MAX_TICKS * L and \
            min(abs(s["cx"] - h - qx), abs(s["cx"] + h - qx)) <= _EDGE_ARM_PT and \
            min(abs(s["cy"] - h - qy), abs(s["cy"] + h - qy)) <= _EDGE_ARM_PT
    return [s for s in symbols if not (
        s["shape"] == "plus" and (any(
            abs(s["cx"] - cx) <= tol and abs(s["cy"] - cy) <= tol and _CORNER_PLUS_MIN_TICKS * L <= s["size"] <= _CORNER_PLUS_MAX_TICKS * L
            for cx, cy, L, tol in corners) or any(reaches(s, *e) for e in edges)))]


_NOTE_MAX_GRAPH_FRAC = 0.25  # a note's box is under a quarter of the largest graph (else a plot frame)
_DASH_EDGE_SIZES = 0.75      # a dash lies on the box's edge: within 0.75 of its size
_DASH_EDGE_PT = 0.5          # plus 0.5 pt
_DASH_MAX_BOX_FRAC = 0.25    # dashes are under a quarter of the box's shorter side
_DASHES_PER_EDGE = 4         # an edge has 4 or more dashes of one size


_ICON_BOX_MIN = 1.5   # a diagram icon's box: 1.5 to 6 times the shape's size across
_ICON_BOX_MAX = 6.0
_ICON_LABEL_SIDES = 1.0  # a legend label within a box width beside it


_FAR_SIDE_FRAC = 0.5  # a symbol far from every graph: farther than half the nearest one's smaller side
_FAR_MIN_PT = 30      # and 30 pt
_FAR_LABEL_EMS = 2.0  # a key's label: within 2 font sizes right of it
_FAR_FEW = 5          # five shapes of their kind on the page or fewer (an icon's)
_FIGURE_LINE = re.compile(r"(?i)\s*fig(?:ure|\.)\s*\d")   # a figure caption's start
_RULE_DOTS_MIN = 6    # a dotted rule: 6 alike shapes or more in one row or column,
_RULE_LEVEL_PT = 0.5  # their middles in line within 0.5 pt,
_RULE_EVEN = 0.1      # evenly spaced (every gap within 10% of the median)
_RULE_FILL = 0.25     # (and a quarter of its places or more taken: 48 dots of 126) (evolution-debian-linux-software-net-005)
_RULE_LONG_MIN = 12   # near a plot: 12 or more, every gap a whole number of spacings (evolution-debian-linux-software-net-005)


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
            if rect_distance(g["rect"], s["cx"], s["cy"]) <= reach:
                return False
        return True
    inside = {symbol_signature(s) for s in symbols
              if any(inside_rect(g["rect"], s["cx"], s["cy"]) for g in graphs)}
    def labelled(s: Symbol) -> bool:
        right = s["cx"] + s["size"] / 2
        # (unread words, drawn as outlines, too: 1-s2.0-S2001037021003627-
        # main page 4's legend names, its open "Atomic" circle)
        return any(("text" not in t or (not t.get("rotated") and text_of(t).strip())) and
                   0 <= t["bbox"][0] - right <= _FAR_LABEL_EMS * (t["size"] or 1.0) and
                   abs(t["center"][1] - s["cy"]) <= 0.6 * (t["size"] or 1.0) for t in texts)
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
                            not any(inside_rect(g["rect"], s["cx"], s["cy"]) for g in graphs)],
                           _RULE_LONG_MIN)
    # (shapes beyond a figure caption from the graph nearest them, above or
    # below it, are another figure's: Fuchs_PhD-062's diagram over
    # "Figure 3.12: ...", its box behind "C0" 81 pt above the scatter plot
    # of Figure 3.13)
    caps = [t for t in texts if "text" in t and not t.get("rotated") and _FIGURE_LINE.match(text_of(t))]
    if caps:
        for sy in symbols:
            if any(inside_rect(g["rect"], sy["cx"], sy["cy"]) for g in graphs):
                continue
            # (a mark clipped to a plot is that plot's, wherever it stands:
            # plus-symbols-log-axes's markers beyond the axis ranges)
            if (clip := sy.get("clip")) is not None and any(overlap_area(clip, g["rect"]) > 0 for g in graphs):
                continue
            g = min(graphs, key=lambda g: rect_distance(g["rect"], sy["cx"], sy["cy"]))
            x0, y0, x1, y1 = g["rect"]
            lo, hi = (y1, sy["cy"]) if sy["cy"] > y1 else (sy["cy"], y0) if sy["cy"] < y0 else (0.0, 0.0)
            if hi > lo and any(lo < t["center"][1] < hi and t["bbox"][0] < x1 and t["bbox"][2] > x0 for t in caps):
                rules.add(id(sy))
    return [s for s in symbols if id(s) not in rules and (
        s["shape"] in ("square", "rectangle") or symbol_signature(s) in inside or
        count[symbol_signature(s)] > _FAR_FEW or not far(s) or labelled(s))]


_SAMPLE_DASH_THIN = 0.6   # a sample's dash: under 0.6 of its marker's size thick (Memory_systems_cacheDRAMdisk-788)
_SAMPLE_DASH_REACH = 2.0  # within twice the marker's size of it, either side
_SAMPLE_LEVEL_FRAC = 0.1  # level with its middle within a tenth of its size


def drop_sample_dashes(symbols: list[Symbol], paths: list[Path]) -> list[Symbol]:
    """Thin filled rectangles level with a marker of their colour on both
    sides of it, close by, are the dashes of a legend's line sample, no
    markers: Memory_systems_cacheDRAMdisk-788's "Write cache enabled", a
    dash, the square key and a short dash by the name (2 x 1.2 pt), which
    was taken for the key while the square became a point.  A rectangle
    goes when a dash of its look (a filled rectangle as thick, within 0.1
    pt, symbol or not) stands level on the marker's other side."""
    marks = [s for s in symbols if s["shape"] not in ("rectangle", "bar", "line") and s.get("filled")]
    if not marks:
        return symbols
    rects = []
    for p in paths:
        if not p.fill or len(p.subpaths) != 1:
            continue
        b = subpath_bbox(p.subpaths[0])
        if len(p.subpaths[0].segs) in (3, 4) and not p.subpaths[0].segs.has_curves():
            rects.append((b, p.fill_rgb))

    def sample_dash(s: Symbol) -> bool:
        if s["shape"] != "rectangle":
            return False
        th = s.get("h", s["size"])
        for m in marks:
            if m["rgb"] != s["rgb"] or th >= _SAMPLE_DASH_THIN * m["size"] or \
                    abs(s["cy"] - m["cy"]) > _SAMPLE_LEVEL_FRAC * m["size"] or \
                    abs(s["cx"] - m["cx"]) > (_SAMPLE_DASH_REACH + 0.5) * m["size"] + s["size"]:
                continue
            side = 1 if s["cx"] > m["cx"] else -1
            for b, rgb in rects:
                c = (b[0] + b[2]) / 2
                if rgb == s["rgb"] and side * (c - m["cx"]) < 0 and abs((b[1] + b[3]) / 2 - m["cy"]) <= _SAMPLE_LEVEL_FRAC * m["size"] and \
                        abs((b[3] - b[1]) - th) <= 0.1 and abs(c - m["cx"]) <= (_SAMPLE_DASH_REACH + 0.5) * m["size"] + (b[2] - b[0]):
                    return True
        return False
    return [s for s in symbols if not sample_dash(s)]


def drop_caption_marks(symbols: list[Symbol], graphs: list[GraphGeometry], texts: Sequence[Label]) -> list[Symbol]:
    """Shapes outside every graph with a figure caption ("Figure 5 ...")
    just right of them, on its line (within two font sizes), are the
    caption's mark, no points nor keys: Maj-Petr_PhD-135's gold square
    before "Figure 5 TypeScript over time" (LIPIcs) was a legend key
    named by the caption."""
    if not graphs:
        return symbols

    def caption_mark(s: Symbol) -> bool:
        if any(inside_rect(g["rect"], s["cx"], s["cy"]) for g in graphs):
            return False
        right = s["cx"] + s["size"] / 2
        return any("text" in t and not t.get("rotated") and _FIGURE_LINE.match(text_of(t)) is not None and
                   0 <= t["bbox"][0] - right <= _FAR_LABEL_EMS * (t["size"] or 1.0) and
                   abs(t["center"][1] - s["cy"]) <= 0.6 * (t["size"] or 1.0) for t in texts)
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
                return s["cx"] if k == 0 else s["cy"]

            def along(s: Symbol, k: int = k) -> float:
                return s["cy"] if k == 0 else s["cx"]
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
    out = [s for s in symbols if not any(inside_rect(g["rect"], s["cx"], s["cy"]) for g in graphs)]
    if not out:
        return symbols
    # (every closed shape in `grid`, for the drawing inside a box; in
    # `frames` only those large enough to frame the smallest shape:
    # 2204.07073-010's 60 000 shapes outside its graph, each against the
    # outlines of all its neighbours - 42 s)
    grid, frames, boxes = BoxGrid(_ICON_GRID_PT), BoxGrid(_ICON_GRID_PT), {}
    smallest = _ICON_BOX_MIN * max(min(s["size"] for s in out), 1e-6)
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
    words = SortedIndex([t for t in texts if text_of(t).strip()], key=lambda t: t["center"][1])
    judged: dict[int, bool] = {}

    def wordless(idx: int, b: Box, w: float, h: float) -> bool:
        """No word inside box b nor level with it just beside it."""
        if idx not in judged:
            judged[idx] = not any(
                inside_rect(b, *t["center"]) or
                0 <= t["bbox"][0] - b[2] <= _ICON_LABEL_SIDES * w or 0 <= b[0] - t["bbox"][2] <= _ICON_LABEL_SIDES * w
                for t in words.between(b[1], b[3]))
        return judged[idx]
    gone = set()
    for s in out:
        size = max(s["size"], 1e-6)
        for idx in frames.near((s["cx"], s["cy"], s["cx"], s["cy"])):
            b = boxes[idx]                    # (its own fill and outline are no bigger than it)
            w, h = b[2] - b[0], b[3] - b[1]
            if not (_ICON_BOX_MIN * size <= min(w, h) and max(w, h) <= _ICON_BOX_MAX * size):
                continue
            if not inside_rect(b, s["cx"], s["cy"]):
                continue
            # (a legend key's box has its label level with it, beside it;
            # an icon holds more drawing than the shape - the diode's bar)
            if not wordless(idx, b, w, h):
                continue
            own = {s["idx"] + d for d in (-1, 0, 1)}
            if not any(j not in own and j != idx and boxes[j][0] >= b[0] and boxes[j][2] <= b[2] and
                       boxes[j][1] >= b[1] and boxes[j][3] <= b[3] and
                       not (boxes[j][0] <= s["cx"] <= boxes[j][2] and boxes[j][1] <= s["cy"] <= boxes[j][3])
                       for j in grid.near(b)):
                continue
            gone.add(id(s))
            break
    return [s for s in symbols if id(s) not in gone]


def drop_box_dashes(symbols: list[Symbol], texts: list[Text], boxes: list[Box], graphs: list[GraphGeometry]) -> list[Symbol]:
    """A dashed border round a note drawn as a row of small filled squares
    (ITRS charts): four or more squares of one size on an edge of a box
    that encloses text, and is smaller than a quarter of the largest graph,
    are its dashes.  A marker alone on a frame's edge is a data point.
    Dashes are small beside their box: under a quarter of its shorter side
    (2308.04785-006: each cell of a correlation matrix is a filled square
    round its number, and its neighbours, as big as it, are no dashes)."""
    if not boxes or not texts or not graphs:
        return symbols
    big = max(rect_area(g["rect"]) for g in graphs)
    notes = [b for b in boxes if rect_area(b) <= _NOTE_MAX_GRAPH_FRAC * big        # (else a plot frame)
             and any(encloses(b, t["bbox"]) for t in texts if text_of(t).strip())]
    if not notes:
        return symbols
    edges = collections.defaultdict(list)       # (box, side, size) -> squares on it
    for s in symbols:
        if s["shape"] not in ("square", "rectangle"):
            continue
        tol = _DASH_EDGE_SIZES * s["size"] + _DASH_EDGE_PT
        for bi, (x0, y0, x1, y1) in enumerate(notes):
            if s["size"] >= _DASH_MAX_BOX_FRAC * min(x1 - x0, y1 - y0):
                continue
            if not inside_rect(notes[bi], s["cx"], s["cy"], tol):
                continue
            for side, d in (("l", abs(s["cx"] - x0)), ("r", abs(s["cx"] - x1)),
                            ("b", abs(s["cy"] - y0)), ("t", abs(s["cy"] - y1))):
                if d <= tol:
                    edges[(bi, side, round(s["size"], 1))].append(id(s))
    dashes = {i for ids in edges.values() if len(ids) >= _DASHES_PER_EDGE for i in ids}
    return [s for s in symbols if id(s) not in dashes]


_RULE_MAX_PT = 1.5       # a rule (and its joint square) is at most 1.5 pt thick
_RULE_MIN_LENGTHS = 3    # and at least 3 times as long as thick
_JOINT_TOL_SIZES = 0.15  # a joint fits its rule within 0.15 of its size
_JOINT_TOL_PT = 0.05     # plus 0.05 pt
_STROKE_JOINT_WIDTHS = 2.0  # a line's joint square within 2 line widths of its end, plus 0.05 pt (EAST_2017_paper_4-006: 0.13 pt off 0.06 pt lines)


def drop_rule_joints(symbols: list[Symbol], paths: list[Path]) -> list[Symbol]:
    """A table ruled with thin filled rectangles often fills the joint where
    two rules meet with a separate square as wide as the rules (564-010).
    A filled square no wider than 1.5 pt, flush against the end of a filled
    rule of its own thickness, is such a joint, not a data point."""
    rules = []          # (x0, y0, x1, y1, thickness, horizontal)
    # (and stroked lines: a square as wide as a line, centred on one of its
    # corners or ends, patches the join - EAST_2017_paper_4-006's 0.06 pt
    # strokes and squares at every tick's end and the frame's corners,
    # 27 square "markers" in each of 15 panels)
    ends: PointGrid[tuple[float, float, float]] = PointGrid(1.0)    # (line width, x, y)
    for p in paths:
        lw = (p.style or (None,))[0]
        if p.stroke and not p.fill and lw is not None and 0 < lw <= _RULE_MAX_PT:
            for sp in p.subpaths:
                for v in [sp.start] + [seg[-1] for seg in sp.segs]:
                    ends.add((lw, v[0], v[1]), v[0], v[1])
        if not p.fill:
            continue
        for sp in p.subpaths:
            b = box_of(sp)
            if b is None:
                continue
            w, h = b[2] - b[0], b[3] - b[1]
            t = min(w, h)
            if 0 < t <= _RULE_MAX_PT and max(w, h) >= _RULE_MIN_LENGTHS * t:
                rules.append((*b, t, w > h))
    if not rules and not ends.cells:
        return symbols

    def joint(s: Symbol) -> bool:
        if s["shape"] not in ("square", "rectangle") or not s.get("filled", True) or s["size"] > _RULE_MAX_PT:
            return False
        half, tol = s["size"] / 2, _JOINT_TOL_SIZES * s["size"] + _JOINT_TOL_PT
        if any(abs(lw - s["size"]) <= tol and
               math.hypot(vx - s["cx"], vy - s["cy"]) <= _STROKE_JOINT_WIDTHS * lw + _JOINT_TOL_PT
               for lw, vx, vy in ends.near(s["cx"], s["cy"])):
            return True
        for x0, y0, x1, y1, t, horiz in rules:
            if abs(t - s["size"]) > tol:
                continue
            if horiz:
                # a horizontal rule starting or ending at the square's side
                if abs((y0 + y1) / 2 - s["cy"]) <= tol and (
                        abs(x0 - (s["cx"] + half)) <= tol or abs(x1 - (s["cx"] - half)) <= tol):
                    return True
            elif abs((x0 + x1) / 2 - s["cx"]) <= tol and (
                    abs(y0 - (s["cy"] + half)) <= tol or abs(y1 - (s["cy"] - half)) <= tol):
                return True
        return False
    return [s for s in symbols if not joint(s)]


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
    inside = collections.Counter()
    locate = graph_locator(graphs, page=page)
    for s in symbols:
        d, g = locate(s)
        if d > 0 and locate.clip(s) is None:
            outside[id(g)].append(s)
        else:
            inside[id(g)] += 1
    drop = set()
    for gid, outs in outside.items():
        if len(outs) < _CROWD_MIN or len(outs) <= _CROWD_OVER * inside[gid]:
            continue
        m = median(s["size"] for s in outs)
        if sum(abs(s["size"] - m) <= _STIPPLE_SIZE_FRAC * m for s in outs) < _STIPPLE_ALIKE_FRAC * len(outs):
            # (bigger ones, over three times the median, are legend keys)
            drop.update(id(s) for s in outs if s["size"] <= _LEGEND_KEY_SIZES * m)
    return drop


_CLIPPED_OWN_MIN = 10  # a graph whose markers are clipped to its box: 10 or more


def _foreign_crowds(symbols: list[Symbol], graphs: list[GraphGeometry], *, page: Page) -> set[int]:
    """Ids of the markers of a drawing laid over a plot: in a graph whose
    markers are clipped to its box (10 or more), 100 or more symbols in the
    box clipped otherwise, over twice as many as its own, are not its data
    (the stippled hare and lynx drawn across plot a of
    song2025rigorous-002, clipped to the whole figure)."""
    from ...graphs import graph_locator
    own = collections.Counter()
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
        if d <= 0 and s.get("clip"):
            other[id(g)].append(s)
    drop = set()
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
    rgb = s.get("rgb")
    return (s["shape"], bool(s.get("filled")), tuple(round(c, 2) for c in rgb) if rgb else None, round(s["size"], 1))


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
        if s["shape"] not in ("square", "rectangle") or not s.get("filled"):
            return False
        for g in graphs:
            x0, y0, x1, y1 = g["rect"]
            if (s["size"] >= _BACKGROUND_FRAC * (x1 - x0) and s["size"] >= _BACKGROUND_FRAC * (y1 - y0)
                    and x0 <= s["cx"] <= x1 and y0 <= s["cy"] <= y1):
                return True
        return False
    return [s for s in symbols if not background(s)]


_DASH_MAX_PT = 2.0      # a dash of a patterned line is no larger than 2 pt
_LONG_DASH_MAX_PT = 8.0   # or a long dash up to 8 pt
_LONG_DASH_RATIO = 2.5    # two and a half times as long as wide (logpaper5Rediscoveries-008: the steep dashes of T, 2.7 x 1.06 pt)
_DASH_ANGLE_DEG = 10    # dash shapes: the longer side's direction to 10 degrees
_OBLONG_RATIO = 1.6     # an oblong dash: sides 1.6 : 1 or more
_LEVEL_RUN = 4          # a line sample: 4 or more pieces on one level line
_LEVEL_PT = 0.5         # level within 0.5 pt
_RUN_MIN = 8            # a run of dashes: 8 or more pieces
_RUN_SHAPES = 3         # of 3 or more shapes
_RUN_OBLONG_FRAC = 0.4  # two in five of them oblong or more
_DOTS_SHAPES_MAX = 2    # a dotted straight line: pieces of at most 2 shapes
_DOTS_LINE_PT = 0.2     # on one line within 0.2 pt
_DOTS_GAP_SIDES = 5     # the usual gap at most 5 sides
_DOTS_GAP_FRAC = 0.25   # gaps within 25% of the usual one (or twice it)
_DOTS_EVEN_FRAC = 0.8   # four in five gaps so
_RUN_REACH_PT = 6.0     # pieces within 6 pt of one another make one run
_RUN_CELL_PT = 6        # (filed in cells of that size)
_CROWD_CELL_MAX = 12    # more than 12 pieces in a cell is a crowd, no dotted line
_RUN_END_PT = 8.0       # a piece within 8 pt of a run's dash is a dash too


def pattern_dash_paths(paths: list[Path], *, page: Page) -> set[int]:
    """_pattern_dash_paths(paths), worked out once per list of the page's
    paths and kept in its index (drop_pattern_dashes and add_dash_markers
    ask for the same page: 1.3 s each in 460-201).  Returns a set not to be
    changed."""
    return page.index.get("pattern dash paths", paths, lambda: _pattern_dash_paths(paths))


def _pattern_dash_paths(paths: list[Path]) -> set[int]:
    """The dashes of a patterned line drawn as small filled quadrilaterals
    are no markers: logpaper5Rediscoveries-007 (Acrobat Distiller from
    PScript5) draws its dotted D-Pareto curve as 52 small pieces turned
    along the curve - rectangles 0.78 x 1.5 pt, rhombi of 1.07 pt sides,
    longer parallelograms - so that they read as squares, diamonds and
    rectangles.  A colour's fill-only four-sided pieces in the drawing (no
    larger than 2 pt, or long thin dashes up to 8 pt, 2.5 times as long
    as wide: MollickMooresLawIEEE-009's diamonds, 2.9 to 3.5 pt
    with corners on a coarse grid, vary in shape too; not only those taken
    for markers) form runs: pieces within 6 pt of one another, not in a
    crowd of more than 12 in 6 pt square.  A run is dashes when four or
    more of it stand on one level line (a legend's line sample), or when it
    has eight or more pieces of three or more different shapes (side
    lengths to 0.1 pt and the direction of the longer side to 10 degrees:
    markers of a series are drawn alike, and two series of one colour make
    two shapes), two in five of them or more oblong (sides 1.6 : 1 or more;
    a network's nodes, squares at all angles, are not: none of
    2204.07073-010's 60 000).  A piece within 8 pt of a run's dash (a dot
    left over at its end) is a dash too.  Returns the paths' idx."""
    pieces = {}                       # colour -> [(cx, path idx, shape)]
    for p in paths:
        if not p.fill or p.stroke:
            continue
        # (a path of many pieces - a whole dotted line in one path,
        # cheyette2024limited-011 - counts only as a straight run of dots:
        # Excel draws all the markers of a series in one path)
        many = len(p.subpaths) > 1
        for sp in p.subpaths:
            if len(sp.segs) not in (3, 4) or sp.segs.has_curves():
                if many:
                    break
                continue
            q = ([sp.start] + [g[-1] for g in sp.segs])[:4]
            xs = [v[0] for v in q]
            ys = [v[1] for v in q]
            e = [(q[(i + 1) % 4][0] - q[i][0], q[(i + 1) % 4][1] - q[i][1]) for i in range(4)]
            ln = [math.hypot(*v) for v in e]
            # (long thin dashes too, up to 8 pt: ssrn-305481-031's Excel
            # lines of long dashes, 4 to 6 pt, between whose small joint
            # pieces the runs broke, leaving a joint's wedge and square as
            # the chart's only markers)
            big = max(max(xs) - min(xs), max(ys) - min(ys))
            if big > _DASH_MAX_PT and not (big <= _LONG_DASH_MAX_PT and
                                           max(ln[0], ln[1]) >= _LONG_DASH_RATIO * max(1e-9, min(ln[0], ln[1]))):
                continue
            k = 0 if ln[0] >= ln[1] else 1
            ang = round(math.degrees(math.atan2(e[k][1], e[k][0])) % 180 / _DASH_ANGLE_DEG) % 18
            shape = (round(min(ln[0], ln[1]), 1), round(max(ln[0], ln[1]), 1), ang)
            slender = max(ln[0], ln[1]) >= _OBLONG_RATIO * max(1e-9, min(ln[0], ln[1]))
            pieces.setdefault(p.fill_rgb, []).append(
                (sum(xs) / 4, p.idx, shape, sum(ys) / 4, slender, many))

    on_stroke = _on_own_stroke(paths, pieces)

    def line_like(run: list[DashPiece]) -> bool:
        # (pieces strung on a stroked line of their colour are its markers:
        # 2021-GPCE_Gabriela-010's squares and diamonds on dashed lines,
        # flat at one level for most of each plot)
        if sum(1 for x in run if x[1] in on_stroke) >= _ON_STROKE_FRAC * len(run):
            return False
        # a line sample: four or more pieces on one level line (a legend's
        # dotted sample, its pieces alike)
        if len(run) >= _LEVEL_RUN and max(x[3] for x in run) - min(x[3] for x in run) <= _LEVEL_PT:
            return True
        if straight_dots(run):
            return True
        # dashes are mostly oblong (73% of logpaper5Rediscoveries-007's,
        # turned along the curve); scattered nodes of a network are squares
        # at all angles (none of 2204.07073-010's 60 000 is oblong)
        if len(run) < _RUN_MIN or len({x[2] for x in run}) < _RUN_SHAPES:
            return False
        return sum(1 for x in run if x[4]) >= _RUN_OBLONG_FRAC * len(run)

    def straight_dots(run: list[DashPiece]) -> bool:
        # a dotted straight line in any direction (cheyette2024limited-011's
        # diagonal y = x: 107 squares of 0.5 pt sides, 2.07 pt apart): eight
        # or more alike pieces on one line (within 0.2 pt), close together
        # (the usual gap at most 5 sides) and evenly spaced (four in five
        # gaps within 25% of the usual one, or twice it: a dot hidden under
        # a marker)
        if len(run) < _RUN_MIN or len({x[2] for x in run}) > _DOTS_SHAPES_MAX:
            return False
        pts = [(x[0], x[3]) for x in run]
        ang, mx, my = principal_axis(pts)
        ux, uy = math.cos(ang), math.sin(ang)
        if any(abs(-(p[0] - mx) * uy + (p[1] - my) * ux) > _DOTS_LINE_PT for p in pts):
            return False
        along = sorted((p[0] - mx) * ux + (p[1] - my) * uy for p in pts)
        gaps = [b - a for a, b in zip(along, along[1:])]
        g = median(gaps)
        size = max(run[0][2][1], 0.1)
        if g <= 0 or g > _DOTS_GAP_SIDES * size:
            return False
        even = sum(1 for d in gaps if abs(d - g) <= _DOTS_GAP_FRAC * g or abs(d - 2 * g) <= _DOTS_GAP_FRAC * g)
        return even >= _DOTS_EVEN_FRAC * len(gaps)

    drop = set()
    for rgb, ps in list(pieces.items()):
        # a path of many pieces is judged on its own: a straight dotted line
        by_path = {}
        for x in ps:
            if x[5]:
                by_path.setdefault(x[1], []).append(x)
        for idx, run in by_path.items():
            if straight_dots(sorted(run)):
                drop.add(idx)
        pieces[rgb] = [x for x in ps if not x[5]]
    for ps in pieces.values():
        # pieces within 6 pt of one another make one run (a legend's dotted
        # sample is a run apart from the curve it crosses in x)
        sets = DisjointSets(len(ps))
        cells = {}
        for i, x in enumerate(ps):
            cells.setdefault((int(x[0] // _RUN_CELL_PT), int(x[3] // _RUN_CELL_PT)), []).append(i)
        for (cx, cy), idxs in cells.items():
            if len(idxs) > _CROWD_CELL_MAX:
                continue                  # crowded: no dotted line (network nodes)
            # (a long dash reaches further by its length beyond 2 pt: the
            # pieces of ssrn-305481-031's long dashes stand 7 to 8 pt apart)
            for dx in (-2, -1, 0, 1, 2):
                for dy in (-2, -1, 0, 1, 2):
                    for j in cells.get((cx + dx, cy + dy), ()):
                        for i in idxs:
                            reach = _RUN_REACH_PT + 0.5 * (max(0.0, ps[i][2][1] - _DASH_MAX_PT) +
                                                           max(0.0, ps[j][2][1] - _DASH_MAX_PT))
                            if i < j and math.hypot(ps[i][0] - ps[j][0], ps[i][3] - ps[j][3]) <= reach:
                                sets.union(j, i)
        mine = set()
        for group in sets.groups():
            run = sorted(ps[i] for i in group)
            if line_like(run):
                mine.update(x[1] for x in run)
        if mine:
            # (the run's pieces filed in cells of 8 pt: every piece against
            # every one of a long run took tens of seconds)
            near = PointGrid(_RUN_END_PT)
            for y in ps:
                if y[1] in mine:
                    near.add(y, y[0], y[3])
            for x in ps:
                if x[1] not in mine and any(math.hypot(x[0] - y[0], x[3] - y[3]) <= _RUN_END_PT
                                            for y in near.near(x[0], x[3])):
                    mine.add(x[1])
        drop |= mine
    return drop


def drop_pattern_dashes(symbols: list[Symbol], paths: list[Path], *, page: Page) -> list[Symbol]:
    """Symbols drawn by the dashes of a patterned line (pattern_dash_paths)
    are no markers."""
    drop = pattern_dash_paths(paths, page=page)
    return [s for s in symbols if s["idx"] not in drop]


_ON_STROKE_PT = 0.5        # a piece on a stroked line: its middle within 0.5 pt of it
_ON_STROKE_FRAC = 0.8      # a run of which 80% stand on one is markers on a line
_ON_STROKE_CELL_PT = 8.0   # (segments filed in cells of 8 pt)


def _on_own_stroke(paths: list[Path], pieces: dict[RGB | None, list[DashPiece]]) -> set[int]:
    """The idx of the pieces (_pattern_dash_paths) whose middle lies on a
    straight segment of a stroked path of the piece's colour (within 0.5
    pt)."""
    want = {rgb for rgb in pieces if rgb is not None}
    if not want:
        return set()
    grids: dict[RGB, BoxGrid[tuple[Point, Point]]] = {}
    for p in paths:
        if not p.stroke or p.stroke_rgb not in want:
            continue
        g = grids.setdefault(p.stroke_rgb, BoxGrid(_ON_STROKE_CELL_PT))
        for sp in p.subpaths:
            q = [sp.start] + [seg[-1] for seg in sp.segs]
            for a, b in zip(q, q[1:]):
                g.add((a, b), (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])))
    out = set()
    for rgb, ps in pieces.items():
        grid = grids.get(rgb) if rgb is not None else None
        if grid is None:
            continue
        for x in ps:
            c = (x[0], x[3])
            if any(polyline_distance(c, ab) <= _ON_STROKE_PT
                   for ab in grid.near((c[0], c[1], c[0], c[1]), _ON_STROKE_PT)):
                out.add(x[1])
    return out


_DASH_MARKER_MAX_PT = 6.0   # a dash marker is no larger than 6 pt
_DASH_MARKER_ASPECT = 0.85  # and longer than wide: aspect under 0.85
_DASH_MARKER_SIZE_PT = 0.2  # a set's markers are of one size within 0.2 pt
_DASH_MARKERS_MIN = 5       # a set has 5 or more
_ON_BOTTOM_PT = 0.5         # one within 0.5 pt of the graph's bottom edge makes them bars
_TOUCH_PT = 0.1             # markers touching one another (within 0.1 pt) are no set


def add_dash_markers(symbols: list[Symbol], paths: list[Path], graphs: list[GraphGeometry], *, page: Page) -> list[Symbol]:
    """Thin filled rectangles as markers: Excel's dash marker ("-"), a
    small oblong 3.1 x 0.8 pt in logpaper5Rediscoveries-007, with an error
    bar through each.  Oblongs are otherwise no markers (boxes, bars,
    rules, pieces of lines), so a set must show them to be: five or more
    filled axis-aligned rectangles of one size (within 0.2 pt) and colour,
    no larger than 6 pt, longer than wide (aspect under 0.85; squares are
    markers already), centred inside one graph's box and not touching one
    another, nor dashes of a patterned line (pattern_dash_paths: the
    dotted curves' flat dashes are oblongs of one size too), in a graph
    with no other markers, none standing on the graph's bottom edge (bars:
    S1383762124002030's narrow bars are oblongs of one size too).  They are
    added as rectangles marked as markers (rows keep them)."""
    have = {s["idx"] for s in symbols} | pattern_dash_paths(paths, page=page)
    cand = []
    for p in paths:
        if not p.fill or p.idx in have or len(p.subpaths) != 1:
            continue
        sp = p.subpaths[0]
        if len(sp.segs) not in (3, 4) or sp.segs.has_curves():
            continue
        q = ([sp.start] + [g[-1] for g in sp.segs])[:4]
        if len(q) < 4:
            continue
        if not all(abs(a[0] - b[0]) < 1e-3 or abs(a[1] - b[1]) < 1e-3 for a, b in zip(q, q[1:] + q[:1])):
            continue
        xs = [v[0] for v in q]
        ys = [v[1] for v in q]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        if min(w, h) <= 0 or max(w, h) > _DASH_MARKER_MAX_PT or min(w, h) / max(w, h) >= _DASH_MARKER_ASPECT:
            continue
        cand.append((round(w / _DASH_MARKER_SIZE_PT), round(h / _DASH_MARKER_SIZE_PT), p.fill_rgb,
                     (min(xs), min(ys), max(xs), max(ys)), p))
    groups = {}
    for c in cand:
        groups.setdefault(c[:3], []).append(c)
    out = list(symbols)
    for g in graphs:
        x0, y0, x1, y1 = g["rect"]
        if any(x0 <= s["cx"] <= x1 and y0 <= s["cy"] <= y1 for s in symbols
               if s["shape"] != "rectangle"):
            continue                      # the graph has markers of its own
        for cs in groups.values():
            mine = [c for c in cs if x0 <= (c[3][0] + c[3][2]) / 2 <= x1 and y0 <= (c[3][1] + c[3][3]) / 2 <= y1]
            if len(mine) < _DASH_MARKERS_MIN or any(abs(c[3][1] - y0) <= _ON_BOTTOM_PT for c in mine):
                continue
            boxes = [c[3] for c in mine]
            loose = [c for c in mine if not any(
                b is not c[3] and b[0] <= c[3][2] + _TOUCH_PT and c[3][0] <= b[2] + _TOUCH_PT and
                b[1] <= c[3][3] + _TOUCH_PT and c[3][1] <= b[3] + _TOUCH_PT for b in boxes)]
            if len(loose) < _DASH_MARKERS_MIN:
                continue
            for _, _, rgb, b, p in loose:
                out.append({"shape": "rectangle", "cx": (b[0] + b[2]) / 2, "cy": (b[1] + b[3]) / 2,
                            "size": max(b[2] - b[0], b[3] - b[1]), "filled": True, "rgb": rgb,
                            "idx": p.idx, "clip": p.clip, "res": p.draw.res,
                            "tool": p.draw.tool, "marker": True})
    return out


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
    out = [s for s in symbols if not graphs_at(graphs, s["cx"], s["cy"], page=page)]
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
        if s.get("idx") is None:
            continue
        holding = [b for b in boxes if b[0] < s["cx"] < b[2] and b[1] < s["cy"] < b[3]
                   and not (b[2] - b[0] < _FRAME_MIN_SIZES * s.get("size", 0) + 1)]
        if not holding:
            continue
        b = min(holding, key=lambda b: (b[2] - b[0]) * (b[3] - b[1]))
        key = tuple(b)
        if key not in held:
            held[key] = sum(1 for o in out if b[0] < o["cx"] < b[2] and b[1] < o["cy"] < b[3])
        if held[key] >= 2:
            s["frame"] = b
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
        if text_of(t).strip() != "\u25cf" or not t.get("up"):
            continue
        (x0, y0), (x1, y1), (ux, uy) = t["p0"], t["p1"], t["up"]
        dots.append(((x0 + x1) / 2 + 0.5 * ux, (y0 + y1) / 2 + 0.5 * uy, t.get("rgb")))
    if not dots:
        return symbols
    grid = PointGrid(_DOT_CELL_PT)
    for k, (x, y, _) in enumerate(dots):
        grid.add(k, x, y)
    for s in symbols:
        if s["shape"] != "circle" or s["filled"]:
            continue
        tol = _DOT_CENTRE_SIZES * max(s.get("size", 0.0), 1.0)
        for k in grid.near(s["cx"], s["cy"]):
            x, y, rgb = dots[k]
            if abs(x - s["cx"]) <= tol and abs(y - s["cy"]) <= tol and \
                    (rgb is None or s["rgb"] is None or
                     max(abs(a - b) for a, b in zip(rgb, s["rgb"])) <= _DOT_COLOUR):
                s["filled"] = True
    return symbols


_CROSSED_CENTRE_SIZES = 0.1  # square and plus centred within a tenth of the square's size
_CROSSED_SIZE_FRAC = 0.15    # their sizes within 15%


def merge_crossed_squares(symbols: list[Symbol]) -> list[Symbol]:
    """An open square and a plus of one colour and centre (within a tenth
    of the square's size; sizes within 15%) are one marker, the square with
    a plus in it (R's pch 12): wp_21_1036-019's "6 weeks from 18 weeks".
    Reported as "square-plus" (open)."""
    plus = {}
    for k, s in enumerate(symbols):
        if s["shape"] == "plus":
            plus.setdefault((round(s["cx"]), round(s["cy"])), []).append(k)
    if not plus:
        return symbols
    gone = set()
    for s in symbols:
        if s["shape"] != "square" or s["filled"]:
            continue
        size = s.get("size", 0.0)
        cx, cy = round(s["cx"]), round(s["cy"])
        for key in ((cx + i, cy + j) for i in (-1, 0, 1) for j in (-1, 0, 1)):
            hit = next((k for k in plus.get(key, ()) if k not in gone and
                        symbols[k]["rgb"] == s["rgb"] and
                        abs(symbols[k]["cx"] - s["cx"]) <= _CROSSED_CENTRE_SIZES * size and
                        abs(symbols[k]["cy"] - s["cy"]) <= _CROSSED_CENTRE_SIZES * size and
                        abs(symbols[k].get("size", 0.0) - size) <= _CROSSED_SIZE_FRAC * size), None)
            if hit is not None:
                gone.add(hit)
                s["shape"] = "square-plus"
                break
    return [s for k, s in enumerate(symbols) if k not in gone]
