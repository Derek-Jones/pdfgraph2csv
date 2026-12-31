"""Rejecting 'graphs' that are not graphs.

The axis finder looks for lines with evenly spaced marks and numbers or
names beside them.  A ruled table (rules, column headings, row names), a
page of mathematics (rules above and below shaded boxes, bracket glyphs,
numbers in the prose) or a table of numbers ruled with thin rectangles
can pass that test.  A graph, as the user defined it, holds two axes, tick
marks or lines with their labels, and small symbols for the data points,
with at most a few words of text (legends, notes, point labels).  These
tests reject a candidate whose plot area holds what a table or a text page
holds instead: running prose, text in most cells of a grid, or a grid of
numbers.
"""

from __future__ import annotations

import collections
import re
import sys
from collections.abc import Sequence
from typing import TYPE_CHECKING, Callable, Literal

from ..context import SETTINGS
from ..geometry import (
    bbox_of,
    box_of,
    encloses,
    exact_sum,
    flatten_subpath,
    fmt_rect,
    height,
    longer_side,
    median,
    mid_point,
    mid_x,
    mid_y,
    overlap_area,
    point_in_polys,
    rect_area,
    shorter_side,
    subpath_bbox,
    tolerance,
    union_box,
    vertices,
    width,
)
from ..model import (
    RGB,
    Axis,
    AxisMap,
    Box,
    GraphGeometry,
    Label,
    LineWay,
    NominalMap,
    Path,
    Point,
    Subpath,
    Text,
    is_nominal,
    label_box,
    pieces_of,
    text_of,
)
from ..parts import map_boxes
from ..scales import value_at
from ..spatial import BoxGrid, PointGrid
from ..text.items import WORD_RE
from .cell_tables import cell_tables

if TYPE_CHECKING:
    from ..page import Page

# a number in a table cell: digits may come in groups split by thin spaces
# (0.918 6), as some journals set them
# (regression tables too: significance marks after a number, "-.895**",
# and standard errors in brackets, "(.177)": w21074-035)
# (and with a decimal comma, "0,2946": dasilva2016-007's table of
# reliability estimates, read as a graph of its rules)
_CELL_NUM = re.compile(r"^(?:[+-]?(\d[\d ]*)?[.,]?\d[\d ]*%?[*\u2020\u2021]*|"
                       r"[(\[][+-]?(\d[\d ]*)?[.,]?\d[\d ]*%?[)\]][*\u2020\u2021]*)$")


def axis_labels(g: GraphGeometry) -> list[Label]:
    """The text items labelling a graph's x and y axes."""
    return [t for k in ("x", "y") for _, t in g[k]["labels"]]


def labelled_box(g: GraphGeometry) -> Box:
    """A graph's plot box grown to take in its axis labels (a legend
    under long slanted names is within reach of them:
    1-s2.0-S2001037021003627-main, Ernkvist_PhD-090)."""
    return union_box([g["rect"], *(t.bbox for t in axis_labels(g) if label_box(t))])


def axis_label_ids(g: GraphGeometry) -> set[int]:
    """The ids of the page texts labelling a graph's axes: each label and,
    for a label read from words or fragments of texts
    (axes.tick_reading), those texts."""
    return {id(t) for tx in axis_labels(g) for t in (tx, *pieces_of(tx))}


def texts_inside(g: GraphGeometry, texts: list[Text]) -> list[Text]:
    """The text items centred inside a graph's plot box, other than its own
    axis labels (which may sit just inside the box)."""
    own = axis_label_ids(g)
    x0, y0, x1, y1 = g["rect"]
    return [t for t in texts if id(t) not in own
            and x0 <= t.center[0] <= x1 and y0 <= t.center[1] <= y1]


_NOTE_BOX_MIN_PT = 3  # a note box is 3 pt or more each way
_BOX_SIDE_PT = 0.5    # a rounded box's edges on its sides within 0.5 pt


def text_boxes(paths: list[Path], rounded: bool = False) -> list[Box]:
    """Axis-aligned rectangles that may enclose text: filled boxes and
    closed outlines (call-outs with a border, notes on a coloured ground);
    with `rounded`, boxes with rounded corners too (_rounded_box: call-outs,
    but also ggplot's geom_label round each value - small-steps-OBHDP-
    ECformat-034).  Boxes under 3 pt across are rules or markers, not
    boxes."""
    out = []
    for p in paths:
        for sp in p.subpaths:
            b = box_of(sp)
            if b is None and rounded and (p.fill or sp.closed):
                b = _rounded_box(sp)
            if b is None or not (p.fill or sp.closed or len(sp.segs) == 4):
                continue        # (an open 4-point outline is no box: 3 sides)
            if shorter_side(b) >= _NOTE_BOX_MIN_PT:
                out.append(b)
    return out


_ROUND_CORNER_FRAC = 0.25  # a rounded box's corners within a quarter of its smaller side


def _rounded_box(sp: Subpath) -> Box | None:
    """The box of a closed outline that is a rectangle with rounded or cut
    corners (matplotlib's round call-outs, Fuchs_PhD-062's notes): every
    edge (curves flattened) along a side of its bounding box (within 0.5
    pt) or inside a corner's square of a quarter of the smaller side.
    None for any other shape."""
    pts = list(flatten_subpath(sp))
    if len(pts) < 5:
        return None
    x0, y0, x1, y1 = subpath_bbox(sp)
    r = _ROUND_CORNER_FRAC * min(x1 - x0, y1 - y0)
    tol = _BOX_SIDE_PT

    def corner(q: Point) -> bool:
        return min(abs(q[0] - x0), abs(q[0] - x1)) <= r and min(abs(q[1] - y0), abs(q[1] - y1)) <= r
    for a, b in zip(pts, pts[1:] + pts[:1]):
        same_side = any(abs(a[0] - v) <= tol and abs(b[0] - v) <= tol for v in (x0, x1)) or \
            any(abs(a[1] - v) <= tol and abs(b[1] - v) <= tol for v in (y0, y1))
        if not same_side and not (corner(a) and corner(b)):
            return None
    return x0, y0, x1, y1


_PROSE_AREA = 0.5       # prose counted in boxes up to half the graph
_PROSE_LEVEL_EMS = 0.3  # words of a line: level within 0.3 of a font size
_PROSE_BACK_EMS = 0.5   # from half a font size back
_PROSE_GAP_EMS = 1.5    # to 1.5 font sizes apart
_PROSE_WORDS = 3        # a line of 3 words or more


class _ProseLine:
    """A line of words being gathered: its baseline, right end and text."""
    __slots__ = ("right", "text", "y")

    def __init__(self, y: float, right: float, text: str) -> None:
        self.y, self.right, self.text = y, right, text


def prose_inside(g: GraphGeometry, texts: list[Text], boxes: Sequence[Box] = ()) -> int:
    """prose_in_box over the texts inside a graph's plot box, its own axis
    labels apart (texts_inside)."""
    return prose_in_box(g["rect"], texts_inside(g, texts), boxes)


_ENTRIES_MIN = 3          # a legend over most of a plot: three names or more (pdf-stress seed 13, 9955e8d45ed6: 8)
_ENTRY_LEFT_PT = 1.0     # starting level within 1 pt (0.0)
_ENTRY_GAP_EMS = 2.0     # each with a level stroke in a colour of its own ending within 2 of its sizes before it (0.4)
_ENTRY_LEVEL_EMS = 0.5   # at its height within half its size (0.02)


def _legend_entries(rect: Box, texts: list[Text], boxes: Sequence[Box], paths: Sequence[Path]) -> set[int]:
    """The names of a legend in a box over half of a plot (a note's box is
    smaller: prose_in_box) or more, by their ids: in one column, each with
    its line's sample before it (pdf-stress seed 13's 9955e8d45ed6: eight
    long names in a box 0.63 of the plot)."""
    out: set[int] = set()
    strokes: list[tuple[float, float, RGB]] | None = None
    for b in {b for b in boxes if _PROSE_AREA * rect_area(rect) <= rect_area(b) < rect_area(rect) and encloses(rect, b)}:
        held = [t for t in texts if t.text.strip() and not t.rotated and encloses(b, t.bbox)]
        if len(held) < _ENTRIES_MIN or max(t.bbox[0] for t in held) - min(t.bbox[0] for t in held) > _ENTRY_LEFT_PT:
            continue
        if strokes is None:
            strokes = [(max(q[0] for q in sg), sg[0][1], p.stroke_rgb) for p in paths if p.stroke and p.stroke_rgb is not None
                       for sp in p.subpaths if len(sp.segs) == 1 and not sp.segs.has_curves()
                       for sg in ((sp.start, sp.segs[0][-1]),) if abs(sg[0][1] - sg[1][1]) <= _BOX_SIDE_PT < abs(sg[0][0] - sg[1][0])]
        colours: list[RGB] = []
        for t in held:
            size = t.size
            mine = [rgb for x, y, rgb in strokes if 0 <= t.bbox[0] - x <= _ENTRY_GAP_EMS * size and
                    abs(y - mid_y(t.bbox)) <= _ENTRY_LEVEL_EMS * size]
            colours += mine[:1]
        if len(colours) == len(held) and len(set(colours)) == len(held):
            out |= {id(t) for t in held}
    return out


def prose_in_box(rect: Box, texts: list[Text], boxes: Sequence[Box] = ()) -> int:
    """The words (of three letters or more) of running text among `texts`
    centred inside a box (a graph's plot box: prose_inside; a ruled form's
    frame: ruled_form_words).  The text items on one baseline
    are joined into lines, and only lines of three words or more count:
    the names beside points, legend entries and short notes are shorter.
    Text enclosed by a border or a filled box smaller than half the plot box
    does not count either: the user asked for notes describing the data
    (ITRS charts) to be allowed however long they are.  Nor does turned or
    slanted text: running text is set level (the page itself is read
    turned when its text is), while category names may stand at a slant
    over their bars (Memory_systems_cacheDRAMdisk-051's PERL chart: 48
    names such as "1 x 8-bit x 100 Mhz" at 45 degrees inside the plot)."""
    half = _PROSE_AREA * rect_area(rect)
    x0, y0, x1, y1 = rect
    notes = [b for b in boxes if rect_area(b) < half]
    items = sorted((t for t in texts if x0 <= t.center[0] <= x1 and y0 <= t.center[1] <= y1 and
                    t.text.strip() and not t.rotated
                    and not any(encloses(b, t.bbox) for b in notes)),
                   key=lambda t: (-round(t.p0[1], 1), t.p0[0]))
    lines: list[_ProseLine] = []
    for t in items:
        size = t.size
        # (only recent lines can continue: items are sorted top to bottom)
        for ln in lines[-8:]:
            if abs(ln.y - t.p0[1]) <= _PROSE_LEVEL_EMS * size and \
                    -_PROSE_BACK_EMS * size <= t.p0[0] - ln.right <= _PROSE_GAP_EMS * size:
                ln.right = max(ln.right, t.p1[0])
                ln.text += " " + t.text
                break
        else:
            lines.append(_ProseLine(t.p0[1], t.p1[0], t.text))
    return sum(len(WORD_RE.findall(ln.text)) for ln in lines if len(ln.text.split()) >= _PROSE_WORDS)


_GRID_MIN_PT = 3.0      # a table's numbers are 3 pt or more
_GRID_LABEL_FRAC = 0.6  # and 0.6 of the tick labels' size
_CELL_INSIDE_EMS = 0.5  # inside the box by half a font size
_GRID_LINE_EMS = 0.5    # numbers of a row or column within half a font size
_GRID_MIN_NUMS = 9      # a numeric grid has 9 numbers or more
_GRID_MIN_LINE = 3      # rows and columns of 3 or more


def numeric_grid(g: GraphGeometry, texts: list[Text]) -> bool:
    """Whether the plot area holds a table of numbers: at least 3 columns
    and 3 rows that each line up 3 or more numbers, with 9 or more numbers
    in both a column and a row.  Point labels are scattered, a bar's value
    sits alone above it and stacked-bar segment labels do not line up across
    bars, so no graph's numbers make such a grid.  Axis labels well inside
    the box count as cells: a graph's tick labels lie outside its plot box,
    while a column of a table can pass for an axis's labels (a table's
    rules pass for axes).  Only real text counts: at least 3 pt and 60% of
    the axis labels' size (slivers of flattened markers can be read as the
    glyph '1')."""
    least = tolerance(_GRID_MIN_PT, _GRID_LABEL_FRAC, median((t.size for t in axis_labels(g)), 0.0))
    x0, y0, x1, y1 = g["rect"]
    inner = [t for t in axis_labels(g)
             if x0 + _CELL_INSIDE_EMS * t.size < t.center[0] < x1 - _CELL_INSIDE_EMS * t.size and
             y0 + _CELL_INSIDE_EMS * t.size < t.center[1] < y1 - _CELL_INSIDE_EMS * t.size]
    nums = [t for t in texts_inside(g, texts) + inner
            if t.size >= least and _CELL_NUM.match(text_of(t).strip())]
    if len(nums) < _GRID_MIN_NUMS:
        return False

    def lines(pos: Callable[[Label], float]) -> list[list[Label]]:
        # numbers sharing a position (half a font size apart at most)
        out: list[tuple[float, list[Label]]] = []
        for t in sorted(nums, key=pos):
            if out and abs(pos(t) - out[-1][0]) <= _GRID_LINE_EMS * t.size:
                out[-1][1].append(t)
            else:
                out.append((pos(t), [t]))
        return [ts for _, ts in out if len(ts) >= _GRID_MIN_LINE]
    cols = lines(lambda t: t.center[0])        # centred in a column
    rows = lines(lambda t: t.bbox[1])          # on one baseline
    if len(cols) < _GRID_MIN_LINE or len(rows) < _GRID_MIN_LINE:
        return False
    held = {id(t) for ts in cols for t in ts} & {id(t) for ts in rows for t in ts}
    return len(held) >= _GRID_MIN_NUMS


def _text_in_cells(g: GraphGeometry, texts: list[Text]) -> Point:
    """For a graph with a category axis each way: (cells holding text,
    number of cells), a cell being a row category by a column category."""
    mx, my = g["x"]["map"], g["y"]["map"]
    assert mx["kind"] == "nominal" and my["kind"] == "nominal", "a category axis each way"
    xr, yr = ({"x": 0, "y": 1}[g[k]["orient"]] for k in ("x", "y"))
    xt = [p for p, _ in mx["ticks"]]
    yt = [p for p, _ in my["ticks"]]
    cells = set()
    for t in texts_inside(g, texts):
        c = t.center
        cells.add((min(range(len(xt)), key=lambda i: abs(xt[i] - c[xr])),
                   min(range(len(yt)), key=lambda j: abs(yt[j] - c[yr]))))
    return len(cells), len(xt) * len(yt)


_WHITE = 0.97         # channels over 0.97: white
_CELL_MAX_FRAC = 0.5  # a cell is under half the box wide
_CELL_GRID_PT = 20    # cells filed in cells of 20 pt
_NUM_GRID_PT = 10     # numbers looked up in cells of 10 pt
_CELL_CENTRE = 0.3    # a number centred in its cell within 30%
_CELL_FITS = 0.7      # the cell at least 0.7 of a font size tall
_CELLS_HELD = 0.8     # 80% of the numbers in cells
_CELL_WIDTH_LO = 0.5  # cell widths 0.5 to 1.5 times the median
_CELL_WIDTH_HI = 1.5  # (the widest cell)


def _cell_numbers_boxed(g: GraphGeometry, texts: list[Text], paths: Sequence[Path], page: Page) -> bool:
    """Whether the numbers in the plot are cell values of an annotated
    heatmap or correlation matrix: at least 80% of them (9 or more) are
    each centred (within 0.3 of a cell) in a filled rectangle that is not
    white (or white and outlined), no wider than 1.5 times and no narrower than half the median of
    those rectangles, and at least as tall as the number.  A table's
    numbers stand on its page, not each in its own coloured cell
    (2308.04785-006: seaborn correlation matrices, a coloured square with
    its coefficient at each crossing of the category grid).  Rectangles
    are filed in a grid: plots can hold thousands.  Nor does a picture lie
    under a table's numbers (axes.segments.number_maps)."""
    x0, y0, x1, y1 = g["rect"]
    if any(overlap_area(b, g["rect"]) >= _TILED_PLOT * rect_area(g["rect"]) for b in page.axis_facts.number_maps):
        return True
    nums = [t for t in texts_inside(g, texts) if _CELL_NUM.match(t.text.strip())]
    if len(nums) < _GRID_MIN_NUMS:
        return False
    cells: dict[tuple[int, int], list[Box]] = {}
    for p in paths:
        # (white cells too when outlined: 2310.10887-017's stacked bars, their
        # top segments white with black edges, each with its share in it)
        if not p.fill or not (fc := p.fill_rgb) or (min(fc) > _WHITE and not p.stroke):
            continue
        for sp in p.subpaths:
            r = box_of(sp)
            if r is None or not (x0 - 1 <= r[0] and r[2] <= x1 + 1 and y0 - 1 <= r[1] and r[3] <= y1 + 1):
                continue
            if width(r) > _CELL_MAX_FRAC * (x1 - x0):
                continue
            cells.setdefault((int((r[0] + r[2]) / _CELL_GRID_PT), int((r[1] + r[3]) / _CELL_GRID_PT)), []).append(r)
    held, widths = 0, []
    for t in nums:
        cx, cy = t.center
        best = None
        for i in (-1, 0, 1):
            for j in (-1, 0, 1):
                for r in cells.get((int(cx / _NUM_GRID_PT) + i, int(cy / _NUM_GRID_PT) + j), ()):
                    w, h = width(r), height(r)
                    if (abs(mid_x(r) - cx) <= _CELL_CENTRE * w and abs(mid_y(r) - cy) <= _CELL_CENTRE * h
                            and h >= t.size * _CELL_FITS):
                        best = r
        if best is not None:
            held += 1
            widths.append(width(best))
    if held < _GRID_MIN_NUMS or held < _CELLS_HELD * len(nums):
        return numbers_on_colour(g, nums, paths)
    mw = median(widths)
    return all(_CELL_WIDTH_LO * mw <= w <= _CELL_WIDTH_HI * mw for w in widths)


_ON_COLOURS_MIN = 3   # coloured cells in 3 colours or more (2510.06844v1-039)


def numbers_on_colour(g: GraphGeometry, nums: list[Text], paths: Sequence[Path]) -> bool:
    """Whether the plot's numbers (9 or more), 80% of them, each stand on a
    filled shape that is not white and under half the plot wide, in three
    colours or more: the values of a heat map whose cells are drawn as
    triangles (2510.06844v1-039's four values a cell, one in each quarter,
    each quarter its own colour).  A table's numbers stand on its page."""
    x0, y0, x1, y1 = g["rect"]
    grid: BoxGrid[int] = BoxGrid(_CELL_GRID_PT)
    shapes: list[tuple[Box, list[Point], RGB]] = []
    for p in paths:
        if not p.fill or not (fc := p.fill_rgb) or min(fc) > _WHITE:
            continue
        for sp in p.subpaths:
            r = subpath_bbox(sp)
            if not (x0 - 1 <= r[0] and r[2] <= x1 + 1 and y0 - 1 <= r[1] and r[3] <= y1 + 1) or \
                    width(r) > _CELL_MAX_FRAC * (x1 - x0):
                continue
            grid.add(len(shapes), r)
            shapes.append((r, vertices(sp), fc))
    held = 0
    colours: set[RGB] = set()
    for t in nums:
        cx, cy = t.center
        under = [it for it in (shapes[k] for k in sorted(grid.near((cx, cy, cx, cy))))
                 if it[0][0] <= cx <= it[0][2] and it[0][1] <= cy <= it[0][3] and point_in_polys([it[1]], cx, cy)]
        if under:
            held += 1
            colours.add(under[-1][2])          # (the last drawn: on top)
    return held >= _GRID_MIN_NUMS and held >= _CELLS_HELD * len(nums) and len(colours) >= _ON_COLOURS_MIN


_RULE_JOIN_PT = 0.5  # pieces of a rule join within 0.5 pt
_RULE_MIN_PT = 20    # a rule is over 20 pt long
_RULES_MIN = 5       # a ruled table has 5 rules or more


def ruled_tables(paths: Sequence[Path], *, page: Page) -> list[Box]:
    """Boxes of ruled tables: five or more rules of one extent (ends within
    1 pt), parallel, one under another (or side by side); the box spans the
    rules.  State_IT_Project_Management_in_UK-056's table has 24 rules
    across its full width, its column rules cut cell by cell.  A rule is
    drawn unbroken: pieces join only where they touch (within 0.5 pt), so
    the frames and grid lines of charts side by side, lined up, make no
    rules across them; and the table is closed by a border, rules across
    the whole box at both ends of its rules (3276496-020's three Excel
    scatter plots of one size have frame sides and grid lines of one
    height)."""
    from ..axes import page_segments
    _, segs, _ = page_segments(paths, page=page)
    rules: dict[LineWay, list[tuple[float, float, float]]] = {}
    for which in ("h", "v"):
        by_pos: dict[float, list[Point]] = {}
        for lo, hi, pos in segs[which]:
            by_pos.setdefault(round(pos, 1), []).append((lo, hi))
        rules[which] = []
        for pos, pieces in by_pos.items():
            pieces.sort()
            cur = list(pieces[0])
            for lo, hi in pieces[1:]:
                if lo <= cur[1] + _RULE_JOIN_PT:
                    cur[1] = max(cur[1], hi)
                else:
                    rules[which].append((cur[0], cur[1], pos))
                    cur = [lo, hi]
            rules[which].append((cur[0], cur[1], pos))

    def spans(orient: Literal["h", "v"], lo: float, hi: float, at: float) -> bool:
        """A rule across lo..hi (within 1 pt) at position at (within 1 pt)?"""
        return any(abs(p - at) <= 1.0 and a <= lo + 1.0 and b >= hi - 1.0
                   for a, b, p in rules[orient])
    out = []
    orient: Literal["h", "v"]
    other: Literal["h", "v"]
    for orient, other in (("h", "v"), ("v", "h")):
        groups: list[tuple[float, float, list[float]]] = []
        # (the groups found by their first rule's ends in a grid of 1 pt,
        # the first group made that matches taken, as when each rule was
        # held against every group before: a dense trace's thousands of
        # strokes of different extents made that slow)
        grid: PointGrid[int] = PointGrid(1.0)
        for lo, hi, pos in rules[orient]:
            if hi - lo <= _RULE_MIN_PT:
                continue        # (no table rule; a trace plot's thousands of
                                # short strokes made this loop slow)
            k = min((k for k in grid.near(lo, hi)
                     if abs(groups[k][0] - lo) <= 1.0 and abs(groups[k][1] - hi) <= 1.0), default=None)
            if k is not None:
                groups[k][2].append(pos)
            else:
                grid.add(len(groups), lo, hi)
                groups.append((lo, hi, [pos]))
        for lo, hi, ps in groups:
            if len(ps) < _RULES_MIN or hi - lo <= _RULE_MIN_PT:
                continue
            a, b = min(ps), max(ps)
            # closed by a border: rules across the whole box at both ends
            # (charts of one size side by side are not)
            if not (spans(other, a, b, lo) and spans(other, a, b, hi)):
                continue
            out.append((lo, a, hi, b) if orient == "h" else (a, lo, b, hi))
    return out


_TABLE_COVER = 0.7  # a graph across tables: 70% inside them
_FORM_RULE_PT = 13      # the rules of a form: 13 pt long or more (longer than ticks)
_FORM_TOUCH_PT = 1.0    # meeting within 1 pt
_FORM_WORDS = 3         # its boxes holding 3 times --max-words of running text


def ruled_form_words(rect: Box, paths: Sequence[Path], texts: list[Text], boxes: Sequence[Box] = (), *, page: Page) -> int:
    """The words of running text within the frame of rules around a graph:
    the box spanned by the rules (13 pt long or more) that meet the graph's
    box, the rules meeting those, and so on.  A chart's frame and grid
    lines span little more than the chart; the ruled boxes of a filled-in
    form all meet, and some hold very many words (2000_005_001_13754-051,
    Standard Form 298: its abstract box alone holds 150).  Only text
    within a box of those rules counts.  Short pieces (ticks, the strokes
    of markers) take no part."""
    from ..axes import page_segments
    from ..spatial import SortedIndex
    _, segs, _ = page_segments(paths, page=page)
    t = _FORM_TOUCH_PT
    hs = [sg for sg in segs["h"] if sg[1] - sg[0] >= _FORM_RULE_PT]
    vs = [sg for sg in segs["v"] if sg[1] - sg[0] >= _FORM_RULE_PT]
    if not hs or not vs:
        return 0
    h_ix = SortedIndex(range(len(hs)), key=lambda i: hs[i][2])
    v_ix = SortedIndex(range(len(vs)), key=lambda i: vs[i][2])
    x0, y0, x1, y1 = rect
    seen_h = {i for i in h_ix.between(y0 - t, y1 + t) if hs[i][0] <= x1 + t and hs[i][1] >= x0 - t}
    seen_v = {i for i in v_ix.between(x0 - t, x1 + t) if vs[i][0] <= y1 + t and vs[i][1] >= y0 - t}
    todo = [("h", i) for i in seen_h] + [("v", i) for i in seen_v]
    while todo:
        kind, i = todo.pop()
        lo, hi, pos = (hs if kind == "h" else vs)[i]
        other, ix, seen = (vs, v_ix, seen_v) if kind == "h" else (hs, h_ix, seen_h)
        for j in ix.between(lo - t, hi + t):
            if j not in seen and other[j][0] - t <= pos <= other[j][1] + t:
                seen.add(j)
                todo.append(("v" if kind == "h" else "h", j))
    fx0 = min([hs[i][0] for i in seen_h] + [vs[i][2] for i in seen_v] + [x0])
    fx1 = max([hs[i][1] for i in seen_h] + [vs[i][2] for i in seen_v] + [x1])
    fy0 = min([vs[i][0] for i in seen_v] + [hs[i][2] for i in seen_h] + [y0])
    fy1 = max([vs[i][1] for i in seen_v] + [hs[i][2] for i in seen_h] + [y1])
    frame = (fx0, fy0, fx1, fy1)
    if rect_area(frame) < 2 * rect_area(rect):
        return 0                           # (no more than the chart's own frame)
    # only text inside a box of those rules counts: a rule above and below
    # it, one left and one right (the rules of 2305.15675v1-015's three
    # histograms, chained by their bars, spanned the body text under them)
    rh = [hs[i] for i in seen_h]
    rv = [vs[i] for i in seen_v]

    def boxed(tx: Text) -> bool:
        bx0, by0, bx1, by1 = tx.bbox
        cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
        return (any(p >= by1 - t and lo - t <= cx <= hi + t for lo, hi, p in rh) and
                any(p <= by0 + t and lo - t <= cx <= hi + t for lo, hi, p in rh) and
                any(p <= bx0 + t and lo - t <= cy <= hi + t for lo, hi, p in rv) and
                any(p >= bx1 - t and lo - t <= cy <= hi + t for lo, hi, p in rv))
    inside = [tx for tx in texts if fx0 <= tx.center[0] <= fx1 and fy0 <= tx.center[1] <= fy1]
    # (a box, not a graph: no axis labels of its own - a GraphGeometry of empty
    # axes made for it failed typeguard on ab-testing-p-hacking)
    return prose_in_box(frame, [tx for tx in inside if boxed(tx)], boxes)


def _across_tables(rect: Box, tables: list[Box]) -> bool:
    """Does `rect` lie 70% or more within the boxes `tables`, which overlap
    it and together are twice its size or more?"""
    a = rect_area(rect)
    if a <= 0:
        return False
    hit = [t for t in tables if overlap_area(rect, t) > 0]
    inside = exact_sum(overlap_area(rect, t) for t in hit)
    return bool(hit) and inside >= _TABLE_COVER * a and exact_sum(rect_area(t) for t in hit) >= 2 * a


def _one_name(m: NominalMap) -> bool:
    """Do all the labels of a category axis name the same category?
    Categories differ; the same word at every tick is a heading repeated
    in the columns or tables of a page (roache_fundamentals_2009-193: "R"
    of the headings "R actual" and "R theory" across two tables, "actual"
    of the two "R actual" headings one above the other)."""
    names = {str(lab).strip().lower() for _, lab in m.get("ticks", ())}
    return len(m.get("ticks", ())) >= 2 and len(names) == 1


_PHRASE_GAP_EMS = 0.4  # words of one heading: under 0.4 of a font size apart (a space)
_PHRASE_LEVEL_EMS = 0.2  # on one baseline within 0.2 of a size


def _one_phrase(a: Axis) -> bool:
    """Are the names of a category axis without ticks the words of one
    heading: all of letters only, on one baseline, each a space from the
    next?  download-documents-144's table heading "Other Technology Needs",
    set in small capitals word by word, made three categories of a ruled
    table's cell."""
    labs = sorted((tx for _, tx in a["labels"]), key=lambda t: t.bbox[0])
    if len(labs) < 2 or "tickless" not in a.get("made_by", "") or \
            not all(text_of(t).strip().isalpha() for t in labs):
        return False
    size = max(t.size for t in labs)
    return all(abs(u.bbox[1] - t.bbox[1]) <= _PHRASE_LEVEL_EMS * size and
               0 <= u.bbox[0] - t.bbox[2] <= _PHRASE_GAP_EMS * size for t, u in zip(labs, labs[1:]))


_ASTRAY_FRAC = 0.25  # an axis line astray: beyond its box by a quarter of the box's size
_ASTRAY_PT = 10.0    # (and 10 pt)


_STRUNG_MIN = 3       # 2505.02346v1-006: a box over three plots or more (7)
_STRUNG_PAIR = 2      # s10664-023-10339-2-019: or two, each on an x axis of its own
_STRUNG_OVER = 0.2     # over a fifth of each plot's width or more (WorkFragDevInteractiondata-019: 0.26 of the last)
_STRUNG_PT = 5.0      # its x axis more than 5 pt off it (15)


def _strung_over_panels(g: GraphGeometry, graphs: list[GraphGeometry]) -> bool:
    """Is g one plot's y axis paired with names elsewhere, its box running
    over a row of plots, that one among them (2505.02346v1-006: the last
    row of the table above seven bar charts, over the first one's scale)?
    A legend's frame over a row of titled plots is no axis named by their
    titles either (ipdps25-1-010, its left end 8 pt in from the first's).
    Two plots do where each has a labelled x axis at its own foot
    (s10664-023-10339-2-019: the last row of a table 27 pt above two box
    plots; the user's WorkFragDevInteractiondata-019: 17 pt above three)."""
    x0, y0, x1, y1 = g["rect"]
    # (or over one, on its scale: the user's 2605.17119v1-008's
    # legend, the foot of its frame 4 pt over the plot)
    if is_nominal(g["x"]) and not y0 - 1.0 <= g["x"]["pos"] <= y1 + 1.0 and any(o is not g and o["y"] is g["y"] and o["x"] is not g["x"] and o["x"]["labels"] and abs(o["x"]["pos"] - y0) <= 1.0 and
                                  encloses(o["rect"], g["rect"], 1) for o in graphs):
        return True
    if y0 - _STRUNG_PT <= g["x"]["pos"] <= y1 + _STRUNG_PT:
        return False
    under = [o for o in graphs if o is not g and min(o["rect"][2], x1) - max(o["rect"][0], x0) >= _STRUNG_OVER * width(o["rect"]) and
             abs(o["rect"][1] - y0) <= 1.0 and abs(o["rect"][3] - y1) <= 1.0 and o["x"] is not g["x"]]
    least = _STRUNG_PAIR if all(o["x"]["labels"] and abs(o["x"]["pos"] - y0) <= 1.0 for o in under) else _STRUNG_MIN
    return len({id(o["y"]) for o in under}) >= least and any(o["y"] is g["y"] for o in under)


_ASTRAY_TILES_FRAC = 0.8  # a heat map's tiles over 80% of the box (2510.06844v1-039)


def _axis_astray(g: GraphGeometry, tile_boxes: Sequence[Box] = ()) -> bool:
    """Does an axis of g lie well outside g's box - an x axis beyond its
    foot or top, a y axis beyond its sides, by a quarter of the box's
    height (width) and 10 pt?  Memory_systems_cacheDRAMdisk-342: a circuit's
    "csel" taps in Figure 6.6 paired with the words of a box in Figure 6.5,
    215 pt above.  Judged for two category axes, one read from words
    without ticks."""
    # (only a pair of category axes, one of them read from words without
    # ticks: a panel of a grid takes axes drawn by other panels far off)
    if g.get("radial") or g.get("timeline") or g.get("facet") or \
            not (is_nominal(g["x"]) and is_nominal(g["y"])) or \
            not any("tickless" in g[a].get("made_by", "") for a in ("x", "y")):
        return False
    x0, y0, x1, y1 = g["rect"]
    w, h = x1 - x0, y1 - y0
    # (a heat map's block of tiles filling the box: a matrix over another
    # in one column, named by the labels under the lower one - 2510.
    # 06844v1-039's two correlation matrices)
    if any(overlap_area(b, g["rect"]) >= _ASTRAY_TILES_FRAC * w * h for b in tile_boxes):
        return False
    xp, yp = g["x"]["pos"], g["y"]["pos"]
    far_y = max(_ASTRAY_FRAC * h, _ASTRAY_PT)
    far_x = max(_ASTRAY_FRAC * w, _ASTRAY_PT)
    return (g["x"].get("orient") == "x" and not y0 - far_y <= xp <= y1 + far_y) or \
        (g["y"].get("orient") == "y" and not x0 - far_x <= yp <= x1 + far_x)


_NAMES_MIN = 3          # names inside judged with 3 or more
_NAME_INSIDE_EMS = 0.5  # inside the box by half a font size
_NAMES_INSIDE = 0.8     # 80% of the names inside: a table


def _names_inside(g: GraphGeometry) -> bool:
    """Do most (80%) of the names of one of graph g's category axes - three
    or more - stand inside its plot box, more than half their size in from
    the edge their axis faces?  A chart's category names stand outside its
    box; a table's column of entries, the rule beside it taken for an axis,
    stands within the table (no.ntnu_inspera_146721987_149459097-031: the
    entries of the second column of a LaTeX table with filled cells, its
    headings taken for x categories)."""
    x0, y0, x1, y1 = g["rect"]
    for k in ("x", "y"):
        labs = [t for _, t in g[k]["labels"]]
        if len(labs) < _NAMES_MIN:
            continue
        def inside(t: Label, k: str = k) -> bool:
            s = _NAME_INSIDE_EMS * t.size
            if k == "y":
                return t.bbox[0] > x0 + s and t.bbox[2] < x1 - s
            return t.bbox[1] > y0 + s and t.bbox[3] < y1 - s
        if sum(1 for t in labs if inside(t)) >= _NAMES_INSIDE * len(labs):
            return True
    return False


_TILED_PLOT = 0.5       # a plot half covered by a heat map's tiles is no table of words


def _mostly_tiles(g: GraphGeometry, page: Page) -> bool:
    """Is half of graph g's plot or more covered by one heat map's tiles?
    A table of coloured cells is a heat map, its row names within its frame
    (3030207.3030221-007: Excel tables of speedups, coloured by rule, the
    library names in the first column of the ruled table)."""
    a = rect_area(g["rect"])
    return a > 0 and any(overlap_area(b, g["rect"]) >= _TILED_PLOT * a for b in map_boxes(page))


_TABLE_GRAPH = 0.5      # a graph under half a table is part of it
_TABLE_NUMS_MIN = 4     # a table holds 4 numbers or more
_TABLE_NUMS_HELD = 0.5  # half of them in it


_COLUMN_CELLS = 1.0  # 144071_NEDELEC_2024_archivage-187: other numbers between a scale's labels, in their column, as many as its labels (6 against 2)


_ON_SCALE_EMS = 0.5  # a number within half its size of its value's place (JSS2023_microservice_evolution-011: 0.1)


def _on_scale(m: AxisMap, c: float, t: Text) -> bool:
    """Does number t, its middle at c along the axis, stand at its value on
    the scale m?"""
    at, step = value_at(m, c), value_at(m, c + t.size)
    return t.value is not None and at is not None and step is not None and abs(t.value - at) <= _ON_SCALE_EMS * abs(step - at)


def _labels_in_number_column(a: Axis, texts: list[Text], second: set[int]) -> bool:
    """Do a number scale's labels stand in a column of other numbers - as
    many other numbers or more, in line with the labels and between the
    first and the last of them - a table's column of cells taken for tick
    labels?  (144071_NEDELEC_2024_archivage-187: two estimates of a
    regression table, 21.41 and 20.19, as a y scale 290 pt long, its
    ticks the table's rules, four more estimates between them; the user's
    16016-061: one of them the "category name" of the column.)  `second`:
    a neighbour's numbers, not counted."""
    labels = [t for _v, t in a["labels"]]
    if is_nominal(a) or len(labels) < 2:
        return False
    j = 0 if a["orient"] == "y" else 1           # the labels' column runs across this
    lo = min(t.bbox[j] for t in labels)
    hi = max(t.bbox[j + 2] for t in labels)
    k = 1 - j
    own = second | {id(t) for t in labels}
    first = min(0.5 * (t.bbox[k] + t.bbox[k + 2]) for t in labels)
    last = max(0.5 * (t.bbox[k] + t.bbox[k + 2]) for t in labels)
    others = [t for t in texts if id(t) not in own and _CELL_NUM.match(t.text.strip()) and
              t.bbox[j] < hi and lo < t.bbox[j + 2] and first < 0.5 * (t.bbox[k] + t.bbox[k + 2]) < last]
    # (the scale's own labels, read with other ticks of the same line: JSS2023_
    # microservice_evolution-011's 0% and 100% at the frame's corners, 20% to
    # 80% at ticks of their own)
    if others and all(_on_scale(a["map"], 0.5 * (t.bbox[k] + t.bbox[k + 2]), t) for t in others):
        return False
    return len(others) >= _COLUMN_CELLS * len(labels)


_SLIVER_PT = 12.0   # a sliver: under 12 pt across (plus-symbols-log-axes: 8.4 pt)
_SLIVER_LABELS = 2  # its scales each fitted to two labels at most
_SLIVER_POINTS = 3  # with points at three places along it or more, a thin plot (stress-thin-plot: 12; a legend's two columns of markers: 2)


def _points_along(rect: Box, paths: Sequence[Path]) -> int:
    """At how many places along a sliver, to a tenth of its thickness, are
    there points within it: shapes smaller than it is thick, crossed
    strokes, or the vertices of one line (no tick or grid line)?"""
    x0, y0, x1, y1 = rect
    k = 0 if x1 - x0 >= y1 - y0 else 1
    thick = min(x1 - x0, y1 - y0)
    strokes: list[Point] = []
    at: set[int] = set()
    for p in paths:
        for sp in p.subpaths:
            pts = [q for q in vertices(sp) if x0 < q[0] < x1 and y0 < q[1] < y1]
            b = bbox_of(vertices(sp))
            mid = mid_point(b)
            if longer_side(b) >= thick:
                if len(pts) >= _SLIVER_POINTS:
                    at |= {round(q[k] / thick * 10) for q in pts}
            elif x0 < mid[0] < x1 and y0 < mid[1] < y1:
                if shorter_side(b) == 0 and p.stroke:
                    strokes.append(mid)
                else:
                    at.add(round(mid[k] / thick * 10))
    crossed = collections.Counter((round(x, 1), round(y, 1)) for x, y in strokes)
    return len(at | {round(c[k] / thick * 10) for c, n in crossed.items() if n > 1})


def _two_label_sliver(g: GraphGeometry, paths: Sequence[Path]) -> bool:
    """A plot under 12 pt across whose scales each rest on two labels:
    strokes of markers taken for ticks and the numbers of a legend for
    their labels (plus-symbols-log-axes: '+' markers and the legend's 7
    and 5, 2 and 4, a plot 60 by 8.4 pt).  One with points along it is a
    thin plot, and stays (stress-thin-plot)."""
    x0, y0, x1, y1 = g["rect"]
    if min(x1 - x0, y1 - y0) >= _SLIVER_PT:
        return False
    for a in (g["x"], g["y"]):
        m = a["map"]
        if m["kind"] not in ("linear", "log") or m.get("n", 0) > _SLIVER_LABELS:
            return False
    return _points_along(g["rect"], paths) < _SLIVER_POINTS


def drop_tables(graphs: list[GraphGeometry], texts: list[Text], debug: bool = False, boxes: Sequence[Box] = (), paths: Sequence[Path] = (), *,
                page: Page) -> list[GraphGeometry]:
    """The graphs that are graphs.  Dropped:
    - a 'plot' holding more words of running text than --max-words
      (default 20): a text page whose rules and numbers passed for axes;
      real graphs hold a few words at most (legends, notes);
    - a plot holding a grid of numbers (numeric_grid): a table whose rules
      and row names passed for axes;
    - a graph with a category axis each way whose cells hold text in at
      least half of them, or one of whose axes names one category at every
      tick (_one_name), or whose names stand inside its box (_names_inside):
      a ruled table (its column headings and row names are the
      categories).  A chart with categories both ways, such as a
      dot matrix, holds markers in its cells, not text;
    - a graph lying inside a ruled table (ruled_tables) twice its size or
      more, whose box holds a grid of numbers: a few rows of the table
      taken for a plot
      (State_IT_Project_Management_in_UK-056: one row of a 24-rule table,
      its cell values read as categories);
    - a graph lying 70% or more within ruled tables of numbers twice its
      size or more together: a column of cells running through tables one
      above another (w21074-035: one column of two regression tables, its
      x categories two words of the note below);
    - a graph lying within a table ruled into cells that hold words
      (graphs.cell_tables), its rules and numbers taken for a plot;
    - a scale whose labels stand in a column of other numbers between
      them (_labels_in_number_column): a table's column;
    - a y axis paired with names off its foot, over a row of plots of
      which it belongs to one (_strung_over_panels);
    - a plot under 12 pt across between scales of two labels each, with no
      points along it (_two_label_sliver)."""
    out = []
    tables = None
    worded: list[Box] = []
    # (the names along the graphs' axes are no running text, though a frame
    # round the whole figure holds them: ggplot2's outlined plot background
    # round 28 long names - pdf-stress seed 20's f20188e44270)
    named = {id(t) for g in graphs for k in ("x", "y") for _, t in (g["x"] if k == "x" else g["y"])["labels"]}
    running = [t for t in texts if id(t) not in named]
    # (the right scale of the plot at the left, its numbers among this one's
    # own: pdf-stress seed 13's 807e4c18604d, six twin plots in a row)
    second = {id(t) for g in graphs for a in (g["y"], g.get("y2")) if a is not None and a["pos"] >= g["rect"][2] - 1.0
              for _, t in a["labels"]}
    for g in graphs:
        why = None
        mx, my = g["x"]["map"], g["y"]["map"]
        if tables is None:
            tables = [t for t in ruled_tables(paths, page=page) if numeric_grid({**g, "rect": t}, texts)] \
                if paths else []
            worded = cell_tables(paths, texts, page=page) if paths else []
        x0, y0, x1, y1 = g["rect"]
        # (a slice of a table at most half its size: a plot's own grid
        # lines make a "table" of its own box - 2308.04785-006's correlation
        # matrices, an Excel scatter's grid)
        if any(t[0] - 1 <= x0 and x1 <= t[2] + 1 and t[1] - 1 <= y0 and y1 <= t[3] + 1 and
               rect_area(g["rect"]) <= _TABLE_GRAPH * rect_area(t) for t in tables) and \
                not _cell_numbers_boxed(g, texts, paths, page):
            why = "lies in a ruled table of numbers"
        elif _across_tables(g["rect"], tables) and not _cell_numbers_boxed(g, texts, paths, page):
            # (an annotated heat map's own grid lines, drawn under its
            # tiles, make "tables" of its box: 2607.04614v1-022's Fig. 7)
            why = "lies across ruled tables of numbers"
        elif any(overlap_area(g["rect"], t) >= _TABLE_COVER * rect_area(g["rect"]) > 0 for t in worded) and not _cell_numbers_boxed(g, texts, paths, page):
            why = "lies in a table ruled into cells"
        elif prose_inside(g, texts, boxes) > SETTINGS.max_words and \
                (not (keyed := _legend_entries(g["rect"], texts, boxes, paths)) or
                 prose_inside(g, [t for t in texts if id(t) not in keyed], boxes) > SETTINGS.max_words):
            why = "holds running text: no graph"
        elif paths and ruled_form_words(g["rect"], paths, running, boxes, page=page) > \
                _FORM_WORDS * SETTINGS.max_words:
            why = "is a box of a ruled form full of text"
        elif numeric_grid(g, texts) and not _cell_numbers_boxed(g, texts, paths, page):
            why = "holds a grid of numbers: a table"
        elif mx["kind"] == "nominal" and my["kind"] == "nominal":
            held, n = _text_in_cells(g, texts)
            # (numbers each in its own coloured cell: an annotated heat
            # map's values - 2604.07769v1-006's 5 x 5 correlations)
            if n >= _TABLE_NUMS_MIN and held >= _TABLE_NUMS_HELD * n and not _cell_numbers_boxed(g, texts, paths, page):
                why = f"is a table: text in {int(held)} of its {int(n)} cells"
            elif _one_name(mx) or _one_name(my):
                why = "is a table: a category axis naming one category over and over"
            elif _names_inside(g) and not _mostly_tiles(g, page):
                why = "is a table: a category axis's names stand inside its box"
        if why is None and (_one_phrase(g["x"]) or _one_phrase(g["y"])):
            why = "is no graph: a category axis's names are the words of one heading"
        if why is None and _axis_astray(g, map_boxes(page)):
            why = "is no graph: an axis lies far outside its box"
        if why is None and _strung_over_panels(g, graphs):
            why = "is no graph: names off its foot, over a row of plots of their own"
        if why is None and (_labels_in_number_column(g["x"], texts, set()) or _labels_in_number_column(g["y"], texts, second)):
            why = "is a table: a scale's labels stand in a column of other numbers"
        if why is None and _two_label_sliver(g, paths):
            why = "is no graph: a sliver between two-label scales"
        if why is None:
            out.append(g)
        elif debug:
            print("[debug] graph rect {} {}".format(fmt_rect(g["rect"]), why), file=sys.stderr)
    return out
