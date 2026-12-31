"""Axes of panels drawn as plain background frames in a grid, with grid
lines and no axis lines or ticks, the numbers under the bottom frame of
each column only (seaborn's and matplotlib's styles without spines).
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from ..geometry import median, mid_y
from ..model import (
    Axis,
    Box,
    LabelPairs,
    Line,
    NameLabel,
    Text,
    axis_copy,
    is_nominal,
    new_axis,
    text_copy,
)
from ..panel_grid import column_of, lend_scales, same_stretch, stretches
from ..parse import parse_number
from ..parts import filled_rects
from .build import axes_from_group
from .group_tools import label_tick_group

if TYPE_CHECKING:
    from . import AxisSearch

_FRAME_MIN_PT = 20       # a panel frame is 20 pt or more each way
_FRAME_LIGHT = 0.9       # filled in a light colour (each channel over 0.9)
_FRAME_SAME_PT = 0.5     # the frames of a column: their sides level within 0.5 pt
_FRAME_GAP_FRAC = 0.5    # stacked: gaps under half a frame's height
_COLUMN_FRAMES = 2       # a column of two frames or more
_GRID_SPAN_PT = 0.5      # a grid line spans its frame's height within 0.5 pt
_UNDER_EMS = 3.0         # the column's numbers within 3 of their sizes under its bottom frame
_ON_GRID_EMS = 0.5       # each centred on a grid line within half a size
_LABELS_MIN = 2          # two numbers or more
_NAME_REACH_PT = 40      # a row's turned name within 40 pt right of the row's last frame


def _grid_xs(frame: Box, vs: list[Line]) -> list[float]:
    """The places of the upright lines inside `frame` that run its whole
    height (grid lines)."""
    x0, y0, x1, y1 = frame
    return sorted({round(p, 2) for lo, hi, p in vs
                   if x0 - _GRID_SPAN_PT <= p <= x1 + _GRID_SPAN_PT and
                   abs(lo - y0) <= _GRID_SPAN_PT and abs(hi - y1) <= _GRID_SPAN_PT})


def _grid_ys(frame: Box, hs: list[Line]) -> list[float]:
    """The places of the level lines inside `frame` that run its whole
    width, its sides apart."""
    x0, y0, x1, y1 = frame
    return sorted({round(p, 2) for lo, hi, p in hs
                   if y0 + _GRID_SPAN_PT < p < y1 - _GRID_SPAN_PT and
                   abs(lo - x0) <= _GRID_SPAN_PT and abs(hi - x1) <= _GRID_SPAN_PT})


def _columns(frames: list[Box]) -> list[list[Box]]:
    """The frames in columns (sides level), each column stacked closely,
    top to bottom; columns of two frames or more."""
    out = []
    left = sorted(frames, key=lambda b: (b[0], -b[3]))
    for side in stretches(map(column_of, left), _FRAME_SAME_PT):
        c = sorted((f for f in left if same_stretch(side, column_of(f), _FRAME_SAME_PT)), key=lambda b: -b[3])
        h = median(b[3] - b[1] for b in c)
        if len(c) >= _COLUMN_FRAMES and all(a[1] - b[3] <= _FRAME_GAP_FRAC * h and a[1] >= b[3] - _FRAME_SAME_PT
                                            for a, b in zip(c, c[1:])):
            out.append(c)
    return out


def _row_of(frame: Box, frames: list[Box]) -> list[Box]:
    """The frames level with `frame`, it among them."""
    return [f for f in frames if abs(f[1] - frame[1]) <= _FRAME_SAME_PT and abs(f[3] - frame[3]) <= _FRAME_SAME_PT]


def _numbers_left(frame: Box, frames: list[Box], numeric: list[Text]) -> bool:
    """Are there numbers left of the first frame of `frame`'s row (within 3
    of their sizes, their middles within its height): a y scale?"""
    x0 = min(f[0] for f in _row_of(frame, frames))
    return any(0 <= x0 - t.bbox[2] <= _UNDER_EMS * t.size and frame[1] <= mid_y(t.bbox) <= frame[3]
               for t in numeric)


def _numbers_right(frame: Box, frames: list[Box], numeric: list[Text]) -> bool:
    """Do two numbers or more start just right of the last frame of
    `frame`'s row (within 3 of their sizes) in one column: a y scale at the
    right (pdf-stress seed 13's 9955e8d45ed6, octave's white panels, all
    but the sides of their grids under the legends)?"""
    x1 = max(f[2] for f in _row_of(frame, frames))
    starts = [t.bbox[0] for t in numeric if not t.rotated and 0 <= t.bbox[0] - x1 <= _UNDER_EMS * t.size and
              frame[1] <= mid_y(t.bbox) <= frame[3]]
    return len(starts) >= _LABELS_MIN and max(starts) - min(starts) <= _FRAME_SAME_PT


def _names_left(frame: Box, frames: list[Box], texts: list[Text], hs: list[Line]) -> bool:
    """Do two names or more, no numbers, end just left of the first frame
    of `frame`'s row (within 3 of their sizes), each on one of the frame's
    level grid lines?"""
    x0 = min(f[0] for f in _row_of(frame, frames))
    grid = _grid_ys(frame, hs)
    on = {g for t in texts if not t.rotated and parse_number(t.text.strip()) is None and t.text.strip() and
          0 <= x0 - t.bbox[2] <= _UNDER_EMS * t.size
          for g in grid if abs(mid_y(t.bbox) - g) <= _ON_GRID_EMS * t.size}
    return len(on) >= _LABELS_MIN


def _row_name(frame: Box, frames: list[Box], texts: list[Text]) -> Text | None:
    """The turned words naming the row of `frame`: right of the row's last
    frame (within 40 pt), their middle within the frame's height; the
    nearest such."""
    _x0, y0, _x1, y1 = frame
    row = _row_of(frame, frames)
    end = max(f[2] for f in row)
    names = [t for t in texts if t.rotated and t.text.strip() and parse_number(t.text.strip()) is None and
             end <= t.bbox[0] <= end + _NAME_REACH_PT and y0 < mid_y(t.bbox) < y1]
    return min(names, key=lambda t: t.bbox[0]) if names else None


def detect_frame_panel_axes(s: AxisSearch) -> None:
    """Axes of panels drawn as light frames with grid lines in a grid, no
    axis lines or ticks (3650212.3652114-010: two 4 x 3 grids of seaborn
    panels of horizontal bars, Precision, Recall and Static CG Size over
    the columns, the programs turned right of the rows).  A column of two
    light filled frames or more of one width, stacked closely, the bottom
    one with upright grid lines over its whole height and, within 3 sizes
    under it, two numbers or more each centred on a grid line: an x scale
    for every frame of the column (the bottom one's, copied, shared).
    Each frame whose row is named by turned words right of the row's last
    frame gets a category y axis of that one name, at the frame's level
    grid line (else its middle).  Not where an axis runs along a frame
    already."""
    axes, debug, page = s.axes, s.debug, s.page
    frames = [r.box for r in filled_rects(page)
              if r.w >= _FRAME_MIN_PT and r.h >= _FRAME_MIN_PT and
              (c := r.path.fill_rgb) is not None and min(c) > _FRAME_LIGHT]
    if len(frames) < _COLUMN_FRAMES:
        return
    for col in _columns(frames):
        bottom = col[-1]
        x0, y0, x1, _y1 = bottom
        grid = _grid_xs(bottom, s.vs_all)
        # (one of them inside it: its own two sides are no grid - pdf-stress
        # seed 27's de28b3a5565e, "20" and "100" of a plot's five numbers
        # by the sides, lent to the plot over it)
        if len(grid) < _LABELS_MIN or not any(x0 + _GRID_SPAN_PT < g < x1 - _GRID_SPAN_PT for g in grid):
            continue
        nums = [t for t in s.numeric if not t.rotated and 0 <= y0 - t.bbox[3] <= _UNDER_EMS * t.size and
                any(abs(t.center[0] - g) <= _ON_GRID_EMS * t.size for g in grid)]
        if len(nums) < _LABELS_MIN:
            continue
        top = max(t.center[1] for t in nums)
        size = median(t.size for t in nums)
        nums = sorted((t for t in nums if abs(t.center[1] - top) <= 0.5 * size), key=lambda t: t.center[0])
        if len(nums) < _LABELS_MIN:
            continue
        if any(a["orient"] == "x" and abs(a["pos"] - f[1]) <= 1 and a["lo"] < f[2] and a["hi"] > f[0]
               for f in col for a in axes):
            continue
        # (no tick marks between the frame and its numbers, and no numbers
        # left of the first frame of its rows: ggplot2's grey panels have
        # both, and are read by their ticks - multiparty-tangrams-005)
        foot = max(t.bbox[3] for t in nums)
        if any(abs(p - t.center[0]) <= _GRID_SPAN_PT and lo >= foot - _GRID_SPAN_PT and hi <= y0 + _GRID_SPAN_PT
               for lo, hi, p in s.vs_all for t in nums):
            continue
        # (nor names there, on its level grid lines: a category axis -
        # pdf-stress seed 21's d64fa538fd5d)
        if any(_numbers_left(f, frames, s.numeric) or _numbers_right(f, frames, s.numeric) or
               _names_left(f, frames, page.text_facts.nominal_texts, s.hs_all)
               for f in col):
            continue
        n0 = len(axes)
        line = Line(x0, x1, y0)
        g = label_tick_group(line, [t.center[0] for t in nums], size, extended=True)
        if not axes_from_group(g, "x", line, nums, axes, debug, page=page):
            del axes[n0:]
            continue
        made = [a for a in axes[n0:] if a["orient"] == "x" and not is_nominal(a)]
        if not made:
            del axes[n0:]
            continue
        base = axis_copy(made[0], lo=x0, hi=x1, pos=y0, made_by="frame_panels")
        axes[n0:] = [base]
        axes += [ln.axis for ln in lend_scales([base], col, _GRID_SPAN_PT)]
        for f in col:
            t = _row_name(f, frames, s.texts)
            if t is None:
                continue
            ys = _grid_ys(f, s.hs_all)
            at = ys[0] if len(ys) == 1 else mid_y(f)
            name = t.text.strip()
            # (a copy of the name for each panel of the row: one label
            # per axis - text.shared_labels.resolve_shared_labels)
            labelled: list[NameLabel] = [((at, name), text_copy(t))]
            axes.append(new_axis({"orient": "y", "pos": f[0], "lo": f[1], "hi": f[3], "has_line": False,
                                  "tick_len": 0.0, "tick_unc": 0.0, "label_ticks": True, "label_angle": 90,
                                  "made_by": "frame_panels", "ticks": LabelPairs.of(labelled), "labels": labelled,
                                  "tick_pos": [at],
                                  "map": {"kind": "nominal", "ticks": [(at, name)], "a": 0.0, "b": 0.0, "n": 1,
                                          "resid": 0.0, "range": 1.0}}))
        s.frame_grids.append((x0, y0, x1, col[0][3]))
        if debug:
            print(f"[debug] frame panel axes: column x {x0:.1f}..{x1:.1f}, {len(col)} frames, "
                  f"numbers {[t.text for t in nums]}", file=sys.stderr)


def keep_frame_panel_axes(s: AxisSearch) -> None:
    """The panels of a frame grid (detect_frame_panel_axes) keep only its
    own axes: any other axis whose line runs inside a grid's columns
    (within 1 pt), along or across them, goes - its "ticks" the grid
    lines, its labels the numbers printed by the bars or the rows' names
    (3650212.3652114-010's y scale "86200 ... 91" across a column)."""
    if not s.frame_grids:
        return
    boxes = s.frame_grids

    def inside(a: Axis) -> bool:
        lo, hi, pos = a["lo"], a["hi"], a["pos"]
        for x0, y0, x1, y1 in boxes:
            if a["orient"] == "x":
                if y0 - 1 <= pos <= y1 + 1 and lo < x1 - 1 and hi > x0 + 1:
                    return True
            elif x0 - 1 <= pos <= x1 + 1 and lo < y1 - 1 and hi > y0 + 1:
                return True
        return False
    s.axes[:] = [a for a in s.axes if a.get("made_by") in ("frame_panels", "framed_grid") or not inside(a)]
