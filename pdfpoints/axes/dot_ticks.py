"""Axes whose tick marks have no length: base R's axis(tcl = 0, lwd = 0),
the labels with a dot of round cap at each, no line.
"""

from __future__ import annotations

import math
import sys
from typing import TYPE_CHECKING

from ..geometry import median
from ..model import Line
from .build import axes_from_group
from .group_tools import label_tick_group, labels_in_use

if TYPE_CHECKING:
    from . import AxisSearch

_DOT_PT = 0.01          # a stroke of no length: under 0.01 pt
_DOT_LEVEL_PT = 0.5     # a row (column) of them level within 0.5 pt
_DOTS_MIN = 3           # three or more
_DOT_LABEL_EMS = 3.0    # each with a label within 3 label sizes beyond it, across
_DOT_AXIS_NEAR_PT = 4.0  # dots within 4 pt of an axis found are its (J3-009: 2.5 pt)


def _dots(s: AxisSearch) -> list[tuple[float, float]]:
    """The strokes of no length: one subpath, one straight segment."""
    out = []
    for p in s.paths:
        if not p.stroke or p.fill or len(p.subpaths) != 1:
            continue
        sp = p.subpaths[0]
        if len(sp.segs) != 1 or sp.segs.has_curves():
            continue
        (x0, y0), (x1, y1) = sp.start, sp.segs.ends()[-1]
        if math.hypot(x1 - x0, y1 - y0) < _DOT_PT:
            out.append((x0, y0))
    return out


def detect_dot_tick_axes(s: AxisSearch) -> None:
    """Axes drawn as labels with a tick mark of no length at each and no
    line (the user's pdf-stress seed 18, 494c4bb10a1c: base R's arrows with
    axline=none, "10" ... "50" under a row of five dots and "Ant", "Bee",
    "Cat" beside a column of three).  Three or more such dots level with
    each other (within 0.5 pt), each with a label beyond it across the
    axis (within 3 label sizes, below a row, left of a column), make an
    axis along them, its ticks at the dots: a scale where the labels fit
    one, else categories.  Not where an axis already runs."""
    dots = _dots(s)
    if len(dots) < _DOTS_MIN:
        return
    made: list = []
    for orient in ("x", "y"):
        across = 1 if orient == "x" else 0
        rows: dict[int, list[tuple[float, float]]] = {}
        for d in dots:
            rows.setdefault(round(d[across] / _DOT_LEVEL_PT), []).append(d)
        for key in sorted(rows):
            near = rows[key] + rows.get(key + 1, [])
            pos = median(d[across] for d in near)
            row = sorted({round(d[1 - across], 3) for d in near if abs(d[across] - pos) <= _DOT_LEVEL_PT})
            # (less the dots along an axis found already: J3-009's R box
            # plots, their axes found, a row of dots across two panels)
            row = [v for v in row if not any(a["orient"] == orient and abs(a["pos"] - pos) <= _DOT_AXIS_NEAR_PT and
                                             a["lo"] - 1 <= v <= a["hi"] + 1 for a in s.axes)]
            if len(row) < _DOTS_MIN:
                continue
            lo, hi = row[0], row[-1]
            taken = labels_in_use(s.axes)
            labels = [t for t in s.texts if t.text.strip() and not t.rotated and id(t) not in taken and
                      (0 <= pos - t.bbox[3] <= _DOT_LABEL_EMS * t.size if orient == "x" else
                       0 <= pos - t.bbox[2] <= _DOT_LABEL_EMS * t.size) and
                      any(abs(t.center[1 - across] - v) <= 0.5 * t.size for v in row)]
            if len(labels) < _DOTS_MIN:
                continue
            size = median(t.size for t in labels)
            line = Line(lo, hi, pos)
            g = label_tick_group(line, list(row), size, extended=True)
            nums = [t for t in labels if t in s.numeric]
            n0 = len(s.axes)
            if not axes_from_group(g, orient, line, nums, s.axes, s.debug, page=s.page):
                del s.axes[n0:]
                continue
            step = median(b - a for a, b in zip(row, row[1:]))
            for a in s.axes[n0:]:
                a["has_line"] = False
                a["hi"] = max(a["hi"], hi + step)   # (the plot runs on past the last dot: Cat's arrow, 10 pt)
                made.append(a)
            if s.debug:
                print(f"[debug] dot-tick {orient} axis at {pos:.2f}: {len(row)} dots, labels "
                      f"{[t.text for t in labels]}", file=sys.stderr)

    # (an x and a y axis so made meet at the corner the dots point to: each
    # runs on to the other - the two dot rows end short of it, where R's
    # plot region starts)
    for xa in (a for a in made if a["orient"] == "x"):
        for ya in (a for a in made if a["orient"] == "y"):
            if ya["pos"] <= xa["lo"] and xa["pos"] <= ya["lo"]:
                xa["lo"], ya["lo"] = ya["pos"], xa["pos"]
