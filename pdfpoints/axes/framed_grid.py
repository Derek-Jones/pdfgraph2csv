"""Axes of a full grid of outlined panels with nothing in them but the
data: no ticks and no grid lines, the numbers under the bottom row and
left of the first column only.
"""

from __future__ import annotations

import sys
from collections.abc import Callable
from typing import TYPE_CHECKING

from ..geometry import distinct_places, height, median, mid_y, width
from ..model import Axis, Box, LabelPairs, Line, NumberLabel, Orient, Text, new_axis
from ..panel_grid import arrange, borrowed
from ..parts import parts_of
from ..scales import fit_axis

if TYPE_CHECKING:
    from . import AxisSearch

_SIDE_MIN_PT = 30.0     # panels 30 pt or more each way (cheyette2024limited-006: 92 by 49)
_SAME_PT = 0.5          # of one size, their sides level, within 0.5 pt (0.1)
_GAP_FRAC = 0.25        # the gaps between them at most a quarter of a panel (0.06)
_WAYS_MIN = 2           # two rows and two columns or more (3 and 3)
_LABELS_MIN = 3         # three numbers or more a scale (3)
_REACH_EMS = 2.0        # the numbers within two of their sizes of the panels (0.4)
_LEVEL_EMS = 0.3        # in one row (one column), within 0.3 of a size (0.0)
_OVER_EMS = 0.5         # a number may stand over the panel's end by half its size (0.2: "0.0")


def detect_framed_grid_axes(s: AxisSearch) -> None:
    """The axes of every panel of a grid of stroked frames of one size, two
    rows and two columns or more, every place filled, no short stroke at
    any frame's foot or left side: under each column three numbers or more
    that fit a scale, and left of each row too (cheyette2024limited-006:
    ggplot2 facets of 15 curves each, 3 x 3, ticks blank).  The labels are
    the bottom and the left panels', the others share them."""
    if s.axes:
        return
    grid = _grid([r["box"] for r in parts_of(s.page).frames if r["w"] >= _SIDE_MIN_PT and r["h"] >= _SIDE_MIN_PT])
    if grid is None:
        return
    cols, rows, boxes = grid
    if any(_ticked(b, s) for b in boxes):
        return
    foot, left = min(rows), min(cols)
    w, h = width(boxes[0]), height(boxes[0])
    xs = [_scale(s, "x", (x, x + w), foot) for x in cols]
    ys = [_scale(s, "y", (y, y + h), left) for y in rows]
    if any(a is None for a in (*xs, *ys)):
        return
    for ax, x in zip(xs, cols):
        for y in rows:
            if ax is not None:
                s.axes.append(ax if y == foot else borrowed(ax, (x, y, x + w, y + h)))
    for ay, y in zip(ys, rows):
        for x in cols:
            if ay is not None:
                s.axes.append(ay if x == left else borrowed(ay, (x, y, x + w, y + h)))
    s.frame_grids.append((left, foot, max(cols) + w, max(rows) + h))
    if s.debug:
        print(f"[debug] framed grid: {len(cols)} by {len(rows)} panels", file=sys.stderr)


def _grid(frames: list[Box]) -> tuple[list[float], list[float], list[Box]] | None:
    """(Left sides, feet, boxes) of the full grid the frames of the most
    common size make, or None."""
    best: list[Box] = []
    for f in frames:
        alike = {b for b in frames if abs(width(b) - width(f)) <= _SAME_PT and abs(height(b) - height(f)) <= _SAME_PT}
        if len(alike) > len(best):
            best = sorted(alike)
    # (a frame drawn twice is one)
    grid = arrange(best, _SAME_PT)
    if not arrange([b for k, b in enumerate(best) if (grid.cols[k], grid.rows[k]) not in
                    zip(grid.cols[:k], grid.rows[:k])], _SAME_PT).full(_WAYS_MIN):
        return None
    cols, rows = distinct_places((b[0] for b in best), _SAME_PT), distinct_places((b[1] for b in best), _SAME_PT)
    w, h = width(best[0]), height(best[0])
    if any(not -_SAME_PT <= q - p - w <= _GAP_FRAC * w for p, q in zip(cols, cols[1:])) or \
            any(not -_SAME_PT <= q - p - h <= _GAP_FRAC * h for p, q in zip(rows, rows[1:])):
        return None
    return cols, rows, best


def _ticked(b: Box, s: AxisSearch) -> bool:
    """Does a short open stroke start at the frame's foot or left side, or
    a grid line cross it?"""
    x0, y0, x1, y1 = b
    return any(x0 + _SAME_PT < p < x1 - _SAME_PT and lo <= y0 + _SAME_PT and hi >= y0 - _SAME_PT and abs(hi - lo) > 0 for lo, hi, p in s.vs_open) or \
        any(y0 + _SAME_PT < p < y1 - _SAME_PT and lo <= x0 + _SAME_PT and hi >= x0 - _SAME_PT and abs(hi - lo) > 0 for lo, hi, p in s.hs_open)


def _scale(s: AxisSearch, orient: Orient, ends: tuple[float, float], pos: float) -> Axis | None:
    """The scale of the numbers under (left of) one side of the grid."""
    lo, hi = ends
    mid: Callable[[Text], float]
    if orient == "x":
        def mid(t: Text) -> float:
            return t.center[0]
        near = [t for t in s.numeric if not t.rotated and 0 <= pos - t.bbox[3] <= _REACH_EMS * t.size]
    else:
        def mid(t: Text) -> float:
            return mid_y(t.bbox)
        near = [t for t in s.numeric if not t.rotated and 0 <= pos - t.bbox[2] <= _REACH_EMS * t.size]
    near = sorted((t for t in near if lo - _OVER_EMS * t.size <= mid(t) <= hi + _OVER_EMS * t.size), key=mid)
    if len(near) < _LABELS_MIN:
        return None
    k = 1 if orient == "x" else 2
    level = median(t.bbox[k] for t in near)
    near = [t for t in near if abs(t.bbox[k] - level) <= _LEVEL_EMS * t.size]
    labelled: list[NumberLabel] = [((mid(t), float(t.value)), t) for t in near if t.value is not None]
    if len(labelled) < _LABELS_MIN:
        return None
    pairs = LabelPairs.of(labelled)
    m = fit_axis(pairs)
    if m is None or m["n"] < len(labelled):
        return None
    line = Line(lo, hi, pos)
    return new_axis({"orient": orient, "pos": line[2], "lo": line[0], "hi": line[1], "has_line": True, "tick_len": 0.0,
                     "label_ticks": True, "label_angle": 0, "ticks": pairs, "labels": labelled, "tick_pos": [c for (c, _v), _t in labelled],
                     "map": m, "made_by": "framed_grid"})
