"""Axes of bar charts drawn with nothing but the bars and their labels: no
axis lines, no tick marks, no grid.
"""

from __future__ import annotations

import bisect
import sys
from typing import TYPE_CHECKING

from ..geometry import median
from ..model import Line, is_nominal
from ..parts import filled_rects
from .build import axes_from_group, label_tick_group

if TYPE_CHECKING:
    from . import AxisSearch

_BARE_ROWS_MIN = 3        # three rows of bars or more
_BARE_FOOT_PT = 0.5       # their left ends level within 0.5 pt
_BARE_THICK_FRAC = 0.1    # all as thick as each other within 10%
_BARE_GAP_FRAC = 0.5      # rows apart by half their thickness at most
_BARE_LABELS_MIN = 3      # a row of three numbers or more
_BARE_LEVEL_EMS = 0.5     # level within half a label size
_BARE_BELOW_EMS = 3.0     # under the bars within 3 label sizes
_BARE_ZERO_EMS = 0.5      # one number centred on the bars' feet within half a size


def detect_bare_bar_axes(s: AxisSearch) -> None:
    """Axes of a horizontal bar chart drawn with no axis lines, tick marks
    or grid (2028-36058-001-007: ggplot's 40 stacked bars of stereotype
    valence, the percentages 0 ... 100 under them and the group names to
    their left, all text outlined).  Three or more rows of filled
    rectangles as thick as each other (within 10%), set close (gaps under
    half their thickness), each row starting at one x (within 0.5 pt):
    the bars' feet.  Under the lowest row (within 3 label sizes), a row of
    three or more numbers, one of them centred on the feet (within half a
    size), three or more of them fitting a scale, makes the x axis, running along the bars' bottom from the feet
    to the farthest bar end or number; the feet make a category y axis, a
    category at each row named by the label to its left.  Not where an
    axis already runs along the bars."""
    axes, debug, page = s.axes, s.debug, s.page
    rects = [r for r in filled_rects(page) if r["w"] > 0 and r["h"] > 0]
    # (by height on the page, so that a row looks only at the rectangles
    # level with it: ESEUR-161's thousands of rectangles against every row
    # of every group of feet took 10 s)
    by_cy = sorted(rects, key=lambda r: r["cy"])
    cy_keys = [r["cy"] for r in by_cy]
    by_foot = {}
    for r in rects:
        by_foot.setdefault(round(r["box"][0] / _BARE_FOOT_PT), []).append(r)
    # (the numbers by their lower edge, for the test of numbers under a
    # row: those within reach looked up)
    nums_by_foot = sorted(s.numeric, key=lambda t: t["bbox"][3])
    foot_keys = [t["bbox"][3] for t in nums_by_foot]
    below = _BARE_BELOW_EMS * max((t.get("size") or 1.0 for t in nums_by_foot), default=1.0)
    done = []
    for key in sorted(by_foot):
        feet = by_foot.get(key - 1, []) + by_foot[key] + by_foot.get(key + 1, [])
        xb = median(r["box"][0] for r in by_foot[key])
        feet = [r for r in feet if abs(r["box"][0] - xb) <= _BARE_FOOT_PT]
        if len(feet) < _BARE_ROWS_MIN or any(abs(xb - d) <= 2 * _BARE_FOOT_PT for d in done):
            continue
        th = median(r["h"] for r in feet)
        feet = sorted((r for r in feet if abs(r["h"] - th) <= _BARE_THICK_FRAC * th),
                      key=lambda r: r["cy"])
        # one rectangle per row, the rows close together
        rows = []
        for r in feet:
            if rows and abs(r["cy"] - rows[-1]["cy"]) < 0.5 * th:
                continue
            rows.append(r)
        runs, run = [], rows[:1]
        for a, b in zip(rows, rows[1:]):
            if b["box"][1] - a["box"][3] <= _BARE_GAP_FRAC * th:
                run.append(b)
            else:
                runs.append(run)
                run = [b]
        runs.append(run)
        run = max(runs, key=len)
        if len(run) < _BARE_ROWS_MIN:
            continue
        ylo, yhi = run[0]["box"][1], run[-1]["box"][3]
        # (no number under the rows at all, wherever their far end: no
        # axis - before that end is looked for, which took ESEUR page 30's
        # diagram of 189 000 little boxes 11 s)
        if not any(ylo - t["bbox"][3] <= _BARE_BELOW_EMS * (t.get("size") or 1.0) and
                   xb - 2 * (t.get("size") or 1.0) <= t["center"][0]
                   for t in nums_by_foot[bisect.bisect_left(foot_keys, ylo - below):
                                         bisect.bisect_right(foot_keys, ylo)]):
            continue
        cys = [r["cy"] for r in run]
        # the bars' far ends: every rectangle as thick as the bars level
        # with a row (within a quarter of their thickness), past the feet
        # (not the strokes of the numbers beside them, minus signs and the
        # stems of 1s)
        xhi = max(r["box"][2] for row in run
                  for r in by_cy[bisect.bisect_left(cy_keys, row["cy"] - 0.25 * th):
                                 bisect.bisect_right(cy_keys, row["cy"] + 0.25 * th)]
                  if r["box"][0] >= xb - _BARE_FOOT_PT and abs(r["h"] - th) <= _BARE_THICK_FRAC * th)
        if any(a["lo"] - 1 <= (xb if a["orient"] == "x" else ylo) <= a["hi"] + 1 and
               (ylo - 1 <= a["pos"] <= yhi + 1 if a["orient"] == "x" else xb - 1 <= a["pos"] <= xhi + 1)
               for a in axes):
            continue
        nums = [t for t in s.numeric if t["bbox"][3] <= ylo and
                ylo - t["bbox"][3] <= _BARE_BELOW_EMS * (t.get("size") or 1.0) and
                xb - 2 * (t.get("size") or 1.0) <= t["center"][0] <= xhi + 2 * (t.get("size") or 1.0)]
        if not nums:
            continue
        top = max(t["center"][1] for t in nums)          # the row nearest the bars
        size = median(t.get("size") or 1.0 for t in nums)
        nums = sorted((t for t in nums if abs(t["center"][1] - top) <= _BARE_LEVEL_EMS * size),
                      key=lambda t: t["center"][0])
        if len(nums) < _BARE_LABELS_MIN or not any(
                abs(t["center"][0] - xb) <= _BARE_ZERO_EMS * size for t in nums):
            continue
        n0 = len(axes)
        lo, hi = min(xb, nums[0]["center"][0]), max(xhi, nums[-1]["center"][0])
        line = Line(lo, hi, ylo)
        g = label_tick_group(line, [t["center"][0] for t in nums], size, extended=True)
        # (a scale fitted to three of the numbers or more: 1408.3821v2-005's
        # drawing of wire stacks, "130nm", "90nm" ... under its layers, fits
        # two)
        if not axes_from_group(g, "x", line, nums, axes, debug, page=page) or \
                not any(a["orient"] == "x" and not is_nominal(a) and
                        a["map"].get("n", 0) >= _BARE_LABELS_MIN for a in axes[n0:]):
            del axes[n0:]
            continue
        n1 = len(axes)
        yline = Line(ylo, yhi, xb)
        gy = label_tick_group(yline, cys, size, extended=True)
        if not axes_from_group(gy, "y", yline, [], axes, debug, page=page) or \
                not any(a["orient"] == "y" and is_nominal(a) for a in axes[n1:]):
            del axes[n0:]
            continue
        done.append(xb)
        if debug:
            print(f'[debug] bare bar axes: feet x={xb:.2f}, {len(run)} rows, numbers {[t["text"] for t in nums]}', file=sys.stderr)
