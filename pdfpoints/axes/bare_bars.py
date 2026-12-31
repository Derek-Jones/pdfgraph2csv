"""Axes of bar charts drawn with nothing but the bars and their labels: no
axis lines, no tick marks, no grid.  Lying bars are read as upright ones
with x and y exchanged (_Frame), so each rule is written once.
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from typing import TYPE_CHECKING, NamedTuple

from ..geometry import median, mid_x, mid_y, steps_between, swap_xy, width
from ..model import (
    Axis,
    Box,
    Label,
    Line,
    NameTicks,
    Orient,
    Text,
    is_nominal,
    new_axis,
)
from ..model.basic import resolve_named_tuple
from ..parts import filled_rects, flat_fills
from ..spatial import SortedIndex
from .build import axes_from_group
from .group_tools import label_tick_group, labels_in_use
from .lone_names import one_shapes

if TYPE_CHECKING:
    from . import AxisSearch

_BARE_COLS_MIN = 3        # three columns of bars or more (S1383762124002030; 2028-36058-001-007: 40)
_BARE_FOOT_PT = 0.5       # their feet level within 0.5 pt
_BARE_THICK_FRAC = 0.1    # all as wide as each other within 10%
_BARE_GAP_FRAC = 0.5      # columns apart by half their width at most
_BARE_LABELS_MIN = 3      # a column of three numbers or more
_BARE_LEVEL_EMS = 0.5     # ending level within half a label size
_BARE_BESIDE_EMS = 3.0    # left of the bars within 3 label sizes
_BARE_ZERO_EMS = 0.5      # one number level with the bars' feet within half a size
_BARE_WIDTH_PT = 1.0      # bars 1 pt wide or more (S1383762124002030's stems are no columns)
_BARE_SAME_COL = 0.25     # stacked segments centred on their column within a quarter of its width (2028-36058-001-007)


class _Num(NamedTuple):
    """A number and its box in the frame of upright bars."""
    text: Text
    box: Box
    size: float


resolve_named_tuple(_Num, globals())


class _Frame(NamedTuple):
    """The page's bars and numbers with the bars upright; `lying`: x and y
    exchanged from the page's."""
    rects: list[Box]
    nums: list[_Num]
    lying: bool


resolve_named_tuple(_Frame, globals())


def detect_bare_bar_axes(s: AxisSearch) -> None:
    """Axes of a chart of lying bars drawn with no axis lines, tick marks
    or grid (2028-36058-001-007: ggplot's 40 stacked bars of stereotype
    valence, the percentages 0 ... 100 under them and the group names to
    their left, all text outlined): _detect with x and y exchanged."""
    _detect(s, lying=True)


def detect_bare_column_axes(s: AxisSearch) -> None:
    """Axes of an upright bar chart drawn so (the user's pdf-stress seed 18,
    09e94aafc77b: base R's barplot with ticks=none, axline=gridonly, its
    grid not drawn)."""
    _detect(s, lying=False)


def _detect(s: AxisSearch, lying: bool) -> None:
    """Three or more columns of filled rectangles as wide as each other
    (within 10%), set close (gaps under half their width), standing on one
    level (within 0.5 pt): the bars' feet.  Left of the first column
    (within 3 label sizes), a column of three or more numbers, one of them
    level with the feet (within half a size), three or more of them fitting
    a scale, makes the axis of values, from the feet to the highest bar top
    or number; the feet make a category axis, a category at each column
    named by the label under it.  Not where an axis already runs along the
    bars, nor with numbers an axis along the feet reads already
    (S1383762124002030's autocorrelation stems and the x labels 0, 5000,
    15000 beside them) or an axis of values that meets one (the panels of
    stress-ggplot-facet-title-under-name, 0 to 100 left of them); an axis of
    values alone may read them, its line off the bars: stress-r-barh-names.
    (`lying`: "left" is under the bars, "level" across them.)"""
    places = "y" if lying else "x"
    along = [a for a in s.axes if a["orient"] == places]
    taken = labels_in_use(along + [a for a in s.axes if a["orient"] != places and any(_meet(a, b) for b in along)])
    f = _Frame([b for q in [*(r.box for r in filled_rects(s.page)), *flat_fills(s.page, lying)] if (b := swap_xy(q, lying))[2] - b[0] >= _BARE_WIDTH_PT],
               [_Num(t, swap_xy(t.bbox, lying), t.size) for t in s.numeric if id(t) not in taken], lying)
    by_foot: dict[int, list[Box]] = {}
    for b in f.rects:
        by_foot.setdefault(round(b[1] / _BARE_FOOT_PT), []).append(b)
    # (one number must be level with the feet: looked for first, the
    # cheapest test)
    largest = max((n.size for n in f.nums), default=0.0)
    up = SortedIndex(f.nums, key=lambda n: mid_y(n.box))
    # (the numbers by their right end, for the test of numbers beside the
    # bars; the bars by their middle, so that a column looks only at the
    # rectangles above it: ESEUR-161's thousands of rectangles against every
    # row of every group of feet took 10 s)
    by_end = SortedIndex(f.nums, key=lambda n: n.box[2])
    as_wide: dict[float, SortedIndex[Box]] = {}
    done: list[float] = []
    for key in sorted(by_foot):
        foot = median(b[1] for b in by_foot[key])
        if not up.between(foot - _BARE_ZERO_EMS * largest, foot + _BARE_ZERO_EMS * largest):
            continue
        feet = [b for k in (key - 1, key, key + 1) for b in by_foot.get(k, ()) if abs(b[1] - foot) <= _BARE_FOOT_PT]
        if len(feet) < _BARE_COLS_MIN or any(abs(foot - d) <= 2 * _BARE_FOOT_PT for d in done):
            continue
        wide = median(width(b) for b in feet)
        cols, middles = _columns([b for b in feet if abs(width(b) - wide) <= _BARE_THICK_FRAC * wide], wide)
        if not cols:
            continue
        # (no number beside the columns at all, wherever their far end: no
        # axis - before that end is looked for, which took ESEUR page 30's
        # diagram of 189 000 little boxes 11 s)
        xlo, xhi = cols[0][0], cols[-1][2]
        nums = [n for n in by_end.between(xlo - _BARE_BESIDE_EMS * largest, xlo)
                if xlo - n.box[2] <= _BARE_BESIDE_EMS * n.size and foot - 2 * n.size <= mid_y(n.box)]
        if not nums:
            continue
        # the bars' far ends: every rectangle as wide as the bars over a
        # column (its middle within a quarter of their width), above the feet
        # (not the strokes of the numbers beside them, minus signs and the
        # stems of 1s)
        if wide not in as_wide:
            as_wide[wide] = SortedIndex([b for b in f.rects if abs(width(b) - wide) <= _BARE_THICK_FRAC * wide], key=mid_x)
        top = max(b[3] for c in cols for b in as_wide[wide].between(mid_x(c) - _BARE_SAME_COL * wide, mid_x(c) + _BARE_SAME_COL * wide)
                  if b[1] >= foot - _BARE_FOOT_PT)
        if _axis_there(s, (xlo, foot, xhi, top), lying):
            continue
        scale = _scale_numbers([n for n in nums if mid_y(n.box) <= top + 2 * n.size], foot)
        if scale and _make_axes(s, (xlo, foot, xhi, top), middles, scale, lying):
            done.append(foot)
            if s.debug:
                print(f'[debug] bare {"bar" if lying else "column"} axes: feet {foot:.2f}, {len(cols)} bars, '
                      f'numbers {[n.text.text for n in scale]}', file=sys.stderr)


def _meet(a: Axis, b: Axis) -> bool:
    """Do two axes, one each way, meet or cross, within a point?"""
    return a["lo"] - 1 <= b["pos"] <= a["hi"] + 1 and b["lo"] - 1 <= a["pos"] <= b["hi"] + 1


def _columns(feet: list[Box], wide: float) -> tuple[list[Box], list[float]]:
    """The longest run of columns set close, one rectangle to a column, and
    each one's middle; failing three, columns in groups (_grouped); else
    nothing."""
    cols: list[Box] = []
    for b in sorted(feet, key=mid_x):
        if not cols or abs(mid_x(b) - mid_x(cols[-1])) >= 0.5 * wide:
            cols.append(b)
    runs = [cols[:1]]
    for a, b in zip(cols, cols[1:]):
        if b[0] - a[2] <= _BARE_GAP_FRAC * wide:
            runs[-1].append(b)
        else:
            runs.append([b])
    run = max(runs, key=len)
    return (run, [mid_x(b) for b in run]) if len(run) >= _BARE_COLS_MIN else _grouped(cols, wide)


def _axis_there(s: AxisSearch, box: Box, lying: bool) -> bool:
    """Does an axis already run along the bars?"""
    values, places = ("x", "y") if lying else ("y", "x")
    x0, y0, x1, y1 = box
    return any(a["orient"] == values and a["lo"] - 1 <= y0 <= a["hi"] + 1 and x0 - 1 <= a["pos"] <= x1 + 1 or
               a["orient"] == places and a["lo"] - 1 <= x0 <= a["hi"] + 1 and y0 - 1 <= a["pos"] <= y1 + 1 for a in s.axes)


def _scale_numbers(nums: Sequence[_Num], foot: float) -> list[_Num]:
    """The column of numbers nearest the bars, upward, when three or more
    and one of them is level with the feet; else nothing."""
    if not nums:
        return []
    end = max(n.box[2] for n in nums)
    size = median(n.size for n in nums)
    col = sorted((n for n in nums if abs(n.box[2] - end) <= _BARE_LEVEL_EMS * size), key=lambda n: mid_y(n.box))
    return col if len(col) >= _BARE_LABELS_MIN and any(abs(mid_y(n.box) - foot) <= _BARE_ZERO_EMS * size for n in col) else []


def _make_axes(s: AxisSearch, box: Box, places: list[float], nums: list[_Num], lying: bool) -> bool:
    """The axis of values and the category axis of the bars in `box`; both,
    or neither."""
    axes, debug, page = s.axes, s.debug, s.page
    values: Orient = "x" if lying else "y"
    names: Orient = "y" if lying else "x"
    xlo, foot, xhi, top = box
    size = median(n.size for n in nums)
    # (the number level with the bars' feet is theirs, and the others as far
    # off: matplotlib sets a number's digits 1 pt under its tick - pdf-
    # stress seed 25, 44e5282113b8)
    off = min((foot - mid_y(n.box) for n in nums), key=abs)
    at = [mid_y(n.box) + off for n in nums]
    n0 = len(axes)
    line = Line(min(foot, at[0]), max(top, at[-1]), xlo)
    g = label_tick_group(line, at, size, extended=True)
    # (a scale fitted to three of the numbers or more: 1408.3821v2-005's
    # drawing of wire stacks, "130nm", "90nm" ... under its layers, fits
    # two)
    if not axes_from_group(g, values, line, [n.text for n in nums], axes, debug, page=page) or \
            not any(a["orient"] == values and not is_nominal(a) and
                    a["map"].get("n", 0) >= _BARE_LABELS_MIN for a in axes[n0:]):
        del axes[n0:]
        return False
    n1 = len(axes)
    line = Line(xlo, xhi, foot)
    if (marked := _edge_numbers(s, places, foot, lying)) and \
            axes_from_group(label_tick_group(line, [e for e, _t in marked], size, extended=True), names, line, [t for _e, t in marked], axes, debug, page=page) and \
            any(a["orient"] == names and not is_nominal(a) and a["map"].get("n", 0) >= _BARE_LABELS_MIN for a in axes[n1:]):
        return True
    del axes[n1:]
    made = axes_from_group(label_tick_group(line, places, size, extended=True), names, line, [], axes, debug, page=page)
    if not made and (pair := _two_names(s, places, foot, lying)):
        g = label_tick_group(line, [c for c, _ in pair], size, extended=True)
        g["label_pairs"], g["two_known"] = pair, True
        made = axes_from_group(g, names, line, [], axes, debug, page=page)
    if not made or not any(a["orient"] == names and is_nominal(a) for a in axes[n1:]):
        del axes[n0:]
        return False
    return True


_EDGE_BELOW_EMS = 4.0  # base R sets its numbers up to 4 sizes under the feet (7497c5001aea: 3.2)
_EDGE_FRAC = 0.1    # pdf-stress seed 25, 7497c5001aea: a number at the side of a bin within 10% of its width (0.0)


def _edge_numbers(s: AxisSearch, places: list[float], foot: float, lying: bool) -> list[tuple[float, Text]]:
    """The numbers of a histogram's scale, set under the sides its bins
    share and at none's middle: (side, number), three or more; else nothing."""
    step = min(steps_between(places), default=0.0)
    if step <= 0 or not all(abs(b - a - step) <= _BARE_THICK_FRAC * step for a, b in zip(places, places[1:])):
        return []
    sides = [places[0] - step / 2 + i * step for i in range(len(places) + 1)]
    out: list[tuple[float, Text]] = []
    for t in s.numeric:
        b = swap_xy(t.bbox, lying)
        if 0 <= foot - b[3] <= _EDGE_BELOW_EMS * t.size and sides[0] - step / 4 <= mid_x(b) <= sides[-1] + step / 4:
            side = min(sides, key=lambda e: abs(e - mid_x(b)))
            if abs(side - mid_x(b)) > _EDGE_FRAC * step:
                return []
            out.append((side, t))
    return sorted(out, key=lambda e: e[0]) if len(out) >= _BARE_LABELS_MIN else []


_BARE_NAMES_FRAC = 0.25    # stress-r-barh-names: a name within a quarter of a column's step of its middle (0.03)


def _two_names(s: AxisSearch, places: list[float], foot: float, lying: bool) -> list[tuple[float, Label]]:
    """The two names of three bars or more, the others left out for want of
    room (base R's names set along the axis: stress-r-barh-names, "Alpha"
    and "Gamma" beside four bars): words under the bars' feet within 3
    label sizes, their tops level with each other, each at a bar of its
    own.  Else nothing."""
    step = min(steps_between(places), default=0.0)
    near = [(t, b) for t in s.texts if any(ch.isalpha() for ch in t.text)
            for b in (swap_xy(t.bbox, lying),) if 0 <= foot - b[3] <= _BARE_BESIDE_EMS * t.size and
            places[0] - step / 2 <= mid_x(b) <= places[-1] + step / 2]
    if len(near) != 2 or abs(near[0][1][3] - near[1][1][3]) > _BARE_LEVEL_EMS * near[0][0].size:
        return []
    pairs: list[tuple[float, Label]] = []
    for t, b in sorted(near, key=lambda tb: mid_x(tb[1])):
        c = min(places, key=lambda c: abs(c - mid_x(b)))
        if abs(c - mid_x(b)) > _BARE_NAMES_FRAC * step or any(c == q for q, _ in pairs):
            return []
        pairs.append((c, t))
    return pairs


_BARE_GROUP_MIN = 2        # stress-r-barh-beside: grouped bars, two to a group or more (2),
_BARE_GROUP_GAP = 1.5      # the groups 1.5 bars apart or less (base R: 1)


def _grouped(cols: list[Box], wide: float) -> tuple[list[Box], list[float]]:
    """Bars in groups, one group to a category (base R's barplot(beside =
    TRUE)): (the bars, each group's middle), the bars of a group touching,
    as many in each, the groups a bar's width or so apart; else nothing."""
    groups = [cols[:1]]
    for a, b in zip(cols, cols[1:]):
        gap = b[0] - a[2]
        if gap <= _BARE_THICK_FRAC * wide:
            groups[-1].append(b)
        elif gap <= _BARE_GROUP_GAP * wide:
            groups.append([b])
        else:
            return [], []
    if len(groups) < _BARE_GROUP_MIN or len(groups[0]) < _BARE_GROUP_MIN or any(len(g) != len(groups[0]) for g in groups) or \
            len(cols) < _BARE_COLS_MIN:
        return [], []
    return cols, [(g[0][0] + g[-1][2]) / 2 for g in groups]


_BOXES_NEXT_PT = 12.0    # a panel, or words, within 12 pt of the scale's end (1.5; 8)
_BOXES_MIN = 2            # ESEUR-slowpages: two box plots side by side or more (2)
_BOXES_WIDE_FRAC = 0.05   # as wide as each other within 5% (0.0)
_BOXES_ON_PT = 0.5        # a line on a box's side, within 0.5 pt (0.0)


def detect_bare_box_axes(s: AxisSearch) -> None:
    """Box plots beside a scale with nothing under them, no line and no
    names: two or more boxes between whiskers, as wide as each other, right
    of the scale's line and level with it, no axis along their feet:
    categories #1, #2 ... from the left (ESEUR-slowpages' Figure 8.20, base
    R's boxplot(axes = FALSE) with its parts named beside the first box -
    names that made an axis on the box's side, which goes)."""
    scales = [a for a in s.axes if a["orient"] == "y" and a["has_line"] and not is_nominal(a) and a["map"].get("n", 0) >= _BARE_LABELS_MIN]
    if not scales:
        return
    found = one_shapes(s)[2]
    for a in scales:
        boxes = sorted(b for b in found if a["pos"] < b[0] <= a["pos"] + 2 * (a["hi"] - a["lo"]) and a["lo"] <= b[1] and b[3] <= a["hi"])
        if len(boxes) < _BOXES_MIN or any(abs(width(b) - width(boxes[0])) > _BOXES_WIDE_FRAC * width(boxes[0]) for b in boxes) or \
                any(q[0] <= p[2] for p, q in zip(boxes, boxes[1:])):
            continue
        on_box = [b for b in s.axes if b["orient"] == "y" and is_nominal(b) and any(abs(b["pos"] - x) <= _BOXES_ON_PT for q in boxes for x in (q[0], q[2]))]
        # (another scale before the last box: another plot)
        if any(b is not a and b["orient"] == "y" and not any(b is o for o in on_box) and a["pos"] < b["pos"] < boxes[-1][2] and
               b["lo"] < a["hi"] and a["lo"] < b["hi"] for b in s.axes) or \
                any(b["orient"] == "x" and b["lo"] < boxes[-1][2] and boxes[0][0] < b["hi"] and
                    a["lo"] - 1 - (a["hi"] - a["lo"]) / 2 <= b["pos"] <= a["hi"] for b in s.axes):
            continue
        # (a panel over or under it on the same line: their x axis is the
        # lowest one's, ICSE24_Extrapolation-009; or words under the boxes,
        # names not read: Statistical_Test_Coverage_for_Linux's page 9)
        if any(b is not a and b["orient"] == "y" and abs(b["pos"] - a["pos"]) <= _BOXES_ON_PT and
               min(abs(a["lo"] - b["hi"]), abs(b["lo"] - a["hi"])) <= _BOXES_NEXT_PT for b in s.axes) or \
                sum(1 for t in s.texts if 0 <= a["lo"] - t.bbox[3] <= _BOXES_NEXT_PT and boxes[0][0] <= mid_x(t.bbox) <= boxes[-1][2]) >= _BOXES_MIN:
            continue
        s.axes[:] = [b for b in s.axes if not any(b is o for o in on_box)]
        at = [mid_x(b) for b in boxes]
        ends = (a["pos"], at[-1] + (at[1] - at[0]) / 2)
        named = [(x, f"#{k}") for k, x in enumerate(at, 1)]
        s.axes.append(new_axis({"orient": "x", "pos": a["lo"], "lo": ends[0], "hi": ends[1], "ticks": NameTicks(named, [0.0] * len(named)),
                                "tick_pos": at, "tick_len": 0.0, "labels": [], "has_line": False,
                                "map": {"kind": "nominal", "ticks": named, "a": 0.0, "b": 0.0, "n": len(named), "resid": 0.0, "range": 1.0}}))
