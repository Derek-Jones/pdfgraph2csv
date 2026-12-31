"""Numbers that name categories in one panel of a row name them in the
panels beside it (detect_numbers_as_names).
"""

from __future__ import annotations

import math
import sys
from typing import TYPE_CHECKING

from ..geometry import median, mid_x, mid_y, steps_between
from ..model import (
    Axis,
    AxisMoves,
    LabelPairs,
    Line,
    NameLabel,
    axis_of_names,
    text_of,
    up_of,
)
from ..parts import filled_boxes, parts_of
from ..scales import nominal_map
from ..typing_compat import Unpack
from .build import axes_from_group
from .group_tools import evenly_spaced, is_slanted, label_tick_group, labels_in_use

if TYPE_CHECKING:
    from ..page import Page
    from . import AxisSearch

_NAMED_MIN = 4         # the panel read: four such names or more (ICSE24_Extrapolation-007: six)
_STEPPED_MIN = 3       # a log axis's labels one step apart: three or more (ipdps25-1-010)
_LOGS_APART = 0.05     # though the steps between their logs differ by 5% or more (100, 300, 1000: 8.7%)
_EVEN_FRAC = 0.01      # numbers in equal steps, within 1%
_LEVEL_PT = 0.5        # the axes of the row level within 0.5 pt
_WIDE_FRAC = 0.02      # its panels as wide as each other within 2%
_MIDDLE_FRAC = 0.03    # one name stands at its panel's middle within 3% of its width (0.1%)


def _steps_as_names(a: Axis, page: Page) -> bool:
    """Are the labels of a log axis, all numbers, one step apart though
    their logs are not: the names of categories (ipdps25-1-010's bars over
    100, 300, 1000, 33.4 pt apart where a log scale has 31.9 and 34.9)?
    With bars standing on the axis, one to a name or more: a scatter
    plot's 1x, 2x, 5x, 10x are a scale (horowitz2014-004)."""
    if a["map"]["kind"] != "log" or len(a["labels"]) < _STEPPED_MIN:
        return False
    places = [float(c) for (c, _v), _t in a["labels"]]
    values = [t.value for _, t in a["labels"] if t.value is not None and t.value > 0]
    if len(values) < len(places):
        return False
    gaps = steps_between(places)
    logs = [abs(math.log10(q / p)) for p, q in zip(values, values[1:])]
    if max(gaps) - min(gaps) > _EVEN_FRAC * min(gaps) or max(logs) - min(logs) < _LOGS_APART * max(logs):
        return False
    # (a bar from 0 runs on below an axis that starts higher)
    standing = [b for b in filled_boxes(page) if b[1] - _LEVEL_PT <= a["pos"] < b[3] and a["lo"] <= b[0] and b[2] <= a["hi"] and
                b[2] - b[0] < min(gaps)]
    return all(any(abs(mid_x(b) - c) < min(gaps) / 2 for b in standing) for c in places)


_OFF_SCALE_MIN = 2     # numbers one step apart that no scale of equal steps has: two or more (tawosi2022esem-009: 8 and 13)


def _uneven_steps(a: Axis) -> bool:
    """Are the numbers of a linear axis one step apart, rising, though two
    or more of them are off its scale: categories (tawosi2022esem-009's
    story points 1, 2, 3, 4, 5, 8, 13 under box plots, five of which passed
    for a scale)?"""
    m = a["map"]
    if m["kind"] != "linear" or len(a["labels"]) < _NAMED_MIN:
        return False
    # (the scale's own values: "2h" is 2 there, 7200 by itself - green-fuzzing-011)
    values = [float(v) for (_c, v), t in a["labels"] if t.value is not None and isinstance(v, (int, float))]
    places = [float(c) for (c, _v), _t in a["labels"]]
    if len(values) < len(places) or any(q <= p for p, q in zip(values, values[1:])):
        return False
    gaps = steps_between(places)
    if max(gaps) - min(gaps) > _EVEN_FRAC * min(gaps):
        return False
    step = min(q - p for p, q in zip(values, values[1:]))
    return sum(abs(m["a"] * c + m["b"] - v) > step / 2 for c, v in zip(places, values)) >= _OFF_SCALE_MIN    # whole numbers


def detect_numbers_as_names(s: AxisSearch) -> None:
    """The x axes beside one whose categories are named by numbers (0.5,
    0.75, 1, 1.5, 2, 3 evenly spaced: no scale), in a row of panels of one
    width: labelled by the first of those names, evenly spaced too, they
    name the same categories, though few of them may pass for a scale
    (ICSE24_Extrapolation-007's Figure 5, ggplot facets that each keep
    their own categories: 0.5 ... 1.5, 0.5 ... 1, 0.5 0.75).  A panel's
    line with the first name alone at its middle is such an axis as well
    ("0.5" under its last two columns).  First, a log axis whose numbers
    are only names (_steps_as_names), or a linear one (_uneven_steps)."""
    for k, a in enumerate(s.axes):
        if a["orient"] == "x" and (_steps_as_names(a, s.page) or _uneven_steps(a)):
            s.axes[k] = named_axis(a, [((float(c), text_of(t).strip()), t) for (c, _v), t in a["labels"]])
    named = [a for a in s.axes if a["orient"] == "x" and a["map"]["kind"] == "nominal" and a["has_line"] and
             len(a["labels"]) >= _NAMED_MIN and all(t.value is not None for _, t in a["labels"])]
    done: set[float] = set()
    for a in sorted(named, key=lambda a: -len(a["labels"])):
        if any(abs(a["pos"] - p) <= _LEVEL_PT for p in done):
            continue
        done.add(a["pos"])
        values = [t.value or 0.0 for _, t in a["labels"]]
        steps = steps_between(values)
        if max(steps) - min(steps) <= _EVEN_FRAC * max(abs(v) for v in steps):
            continue                # (evenly spaced numbers may be a scale: ISSRE21-006's 0, 10, 20 ...)
        names = [text_of(t).strip() for _, t in a["labels"]]
        width = a["hi"] - a["lo"]
        row = [b for b in s.axes if b["orient"] == "x" and abs(b["pos"] - a["pos"]) <= _LEVEL_PT and
               abs(b["hi"] - b["lo"] - width) <= _WIDE_FRAC * width]
        for b in row:
            words = [text_of(t).strip() for _, t in b["labels"]]
            if b["map"]["kind"] != "linear" or words != names[:len(words)]:
                continue
            places = [float(c) for (c, _v), _t in b["labels"]]
            if len(places) > 1 and evenly_spaced(places):
                new = named_axis(b, [((c, w), t) for c, w, (_, t) in zip(places, words, b["labels"])])
                s.axes[next(k for k, o in enumerate(s.axes) if o is b)] = new
                if s.debug:
                    print(f"[debug]   numbers as names: {words}", file=sys.stderr)
        # (the panels with one name each)
        used = labels_in_use(s.axes)
        level = [mid_y(t.bbox) for _, t in a["labels"]]
        ones = [t for t in s.numeric if id(t) not in used and t.text.strip() == names[0] and not t.rotated and
                abs(mid_y(t.bbox) - level[0]) <= _LEVEL_PT]
        for line in s.hs_lines:
            lo, hi = line[0], line[0] + width
            if abs(line[2] - a["pos"]) > _LEVEL_PT or line[1] < hi - _WIDE_FRAC * width or \
                    any(b["lo"] < hi - 1 and b["hi"] > lo + 1 for b in row):
                continue
            mine = [t for t in ones if abs(mid_x(t.bbox) - (lo + hi) / 2) <= _MIDDLE_FRAC * width]
            if len(mine) == 1:
                c = (lo + hi) / 2
                new = named_axis(a, [((c, names[0]), mine[0])], lo=lo, hi=hi, tick_pos=[c])
                s.axes.append(new)
                row.append(new)


_COLUMNS_MIN = 4       # a heat map of four columns or more (pdf-stress seed 13, fcbc757cadd6: 25)
_COLUMN_OFF_FRAC = 0.2   # each label's point within 0.2 of a column of its middle (0.03)
_COLUMN_SAME_FRAC = 0.05   # its columns as wide as each other within 5%
_UNDER_EMS = 1.5       # the labels' upper ends within 1.5 sizes under the map (0.6)


def detect_tile_column_names(s: AxisSearch) -> None:
    """Slanted numbers under a heat map's tiles, one to every column: the
    columns' names, no scale, each at its column's middle (pdf-stress seed
    13's fcbc757cadd6: years at 45 degrees under 25 columns 4 pt wide, no
    ticks; read as a scale one column off, the last year lost)."""
    pt = parts_of(s.page)
    slanted = [t for t in s.numeric if is_slanted(t, "x")]
    if len(slanted) < _COLUMNS_MIN:
        return
    for (x0, y0, x1, _y1), block in zip(pt.tile_boxes, pt.tiles):
        columns = sorted({(round(r.box[0], 1), round(r.box[2], 1)) for r in block})
        n = len(columns)
        wide = (x1 - x0) / max(n, 1)
        if n < _COLUMNS_MIN or any(abs(b - a - wide) > max(_COLUMN_SAME_FRAC * wide, 0.1) for a, b in columns):
            continue
        middles = [(a + b) / 2 for a, b in columns]
        under = [t for t in slanted if 0 <= y0 - t.bbox[3] <= _UNDER_EMS * t.size and x0 - wide <= mid_x(t.bbox) <= x1 + wide]
        ends = {id(t): t.p1 if t.p1[1] >= t.p0[1] else t.p0 for t in under}
        # (the upper corner of the label's nearer end, or that end's foot)
        for k in (1, 0):
            points = sorted(((ends[id(t)][0] + k * up_of(t)[0], t) for t in under), key=lambda e: e[0])
            if len(points) == n and all(abs(c - m) <= _COLUMN_OFF_FRAC * wide for (c, _t), m in zip(points, middles)):
                break
        else:
            continue
        reach = max(t.size for t in under)
        lines = [ln for ln in s.hs_lines if 0 <= y0 - ln.pos <= reach and ln.lo <= x0 and x1 <= ln.hi and ln.hi - ln.lo <= (n + 2) * wide]
        line = max(lines, key=lambda ln: ln.pos) if lines else Line(x0, x1, y0)
        if any(a["orient"] == "x" and abs(a["pos"] - line.pos) <= reach and a["lo"] < x1 and x0 < a["hi"] and a["labels"] for a in s.axes):
            continue
        g = label_tick_group(line, middles, median(t.size for t in under), extended=True)
        g["label_pairs"] = [(m, t) for m, (_c, t) in zip(middles, points)]
        first = len(s.axes)
        axes_from_group(g, "x", line, [], s.axes, s.debug, page=s.page)
        for a in s.axes[first:]:
            a["from_labels"] = True


def named_axis(b: Axis, lab: list[NameLabel], **moved: Unpack[AxisMoves]) -> Axis:
    """Axis `b` with category names in place of its scale (`moved`: other
    keys changed)."""
    names = LabelPairs.of(lab)
    names.angles = [0.0] * len(lab)
    return axis_of_names(b, names, nominal_map(lab), list(zip(names, names.items)), **moved)
