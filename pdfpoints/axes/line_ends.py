"""Axis lines drawn from the first label to the last, no ticks, the labels
far off: base R's axis() at a small text size, its margin lines set for the
usual one.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from ..geometry import median, vertices
from ..model import Line, Orient, Text
from .build import axes_from_group
from .group_tools import FRAME_MIN_PT, axes_on, label_tick_group, labels_in_use

if TYPE_CHECKING:
    from . import AxisSearch

_ENDS_PT = 1.0          # pdf-stress seed 21, 077f0a251a0f: the outer labels' middles at the line's ends within 1 pt (0.8)
_ENDS_MIN = 3           # three labels or more (3 and 7)
_ENDS_REACH_PT = 50.0   # within 50 pt of the line (30 and 46)
_ENDS_NEAR_EMS = 2.0    # and over two of their sizes off it (nearer ones: axes.labelled)
_ENDS_EVEN = 0.02       # evenly spaced within 2% of their step (0.004)
_ENDS_SIZE = 0.1        # of one size within 10% (outlined digits: 1.5 and 1.6 pt - seed 20's e093090c3552)
_ENDS_LEVEL_EMS = 0.3   # in one row (or column) within 0.3 of their size


def detect_line_end_axes(s: AxisSearch) -> None:
    """An axis line no axis stands on, without ticks, that runs exactly
    from the middle of the first of a row of labels to the middle of the
    last, the labels evenly spaced (pdf-stress seed 21's 077f0a251a0f: R's
    bar chart in 3 pt type, "0e+00" ... "7e+07" 46 pt under the x axis
    line, "Ant", "Bee" and "Cat" 30 pt left of the y axis line)."""
    taken = labels_in_use(s.axes)
    texts = [t for t in s.texts if t.text.strip() and id(t) not in taken]
    if len(texts) < _ENDS_MIN:
        return
    # (open strokes: joined to the frame's side in the page's lines)
    orient: Orient
    for orient, lines in (("x", s.hs_open), ("y", s.vs_open)):
        k = 0 if orient == "x" else 1
        for lo, hi, pos in lines:
            line = Line(lo, hi, pos)
            if hi - lo < FRAME_MIN_PT:
                continue
            if axes_on(s.axes, orient, line, _ENDS_PT):
                continue
            # (under an x axis, left of a y axis)
            # (a y axis's numbers may be turned: base R sets them so)
            row = [t for t in texts if (orient == "y" or not t.rotated) and lo - _ENDS_PT <= t.center[k] <= hi + _ENDS_PT and
                   _ENDS_NEAR_EMS * t.size < pos - t.bbox[3 - k] <= _ENDS_REACH_PT]
            ends = [t for t in row if abs(t.center[k] - lo) <= _ENDS_PT]
            for first in ends:
                got = _run(row, first, line, k)
                if got is None:
                    continue
                size = median(t.size for t in got)
                g = label_tick_group(line, [t.center[k] for t in got], size, extended=True)
                # (the notional ticks reach down to the labels: they pair
                # with labels near a tick's end only)
                g["lo"] = max(t.bbox[3 - k] for t in got)
                g["len"] = g["hi"] - g["lo"]
                numeric = [t for t in got if t.value is not None]
                # (numbers with a word among them are a scale with a label
                # misread, no row of names: grid-line-axes's 0 ... 1000, "E68E")
                if len(got) / 2 <= len(numeric) < len(got):
                    continue
                if len(numeric) < len(got):
                    g["label_pairs"] = [(t.center[k], t) for t in got]
                    numeric = []
                n = len(s.axes)
                if axes_from_group(g, orient, line, numeric, s.axes, s.debug, page=s.page):
                    # (as long as the frame's side it is drawn on: seed
                    # 20's e093090c3552, a first label 6 pt in)
                    side = next((ln for ln in (s.hs_lines if orient == "x" else s.vs_lines)
                                 if abs(ln[2] - pos) <= _ENDS_PT and ln[0] <= lo and ln[1] >= hi), None)
                    for a in s.axes[n:]:
                        a["from_labels"] = True
                        if side is not None:
                            a["lo"], a["hi"] = side[0], side[1]
                    if s.debug:
                        print(f"[debug] {orient} axis line from its first label to its last at {pos:.2f}: {[t.text for t in got]}",
                              file=sys.stderr)
                    break
    _one_category(s)


def _one_category(s: AxisSearch) -> None:
    """The y axis of a chart of one bar: its line, from the first label to
    the last, is a point, the one name level with it (pdf-stress seed 21's
    c421da2fb0e7).  Beside an x axis found by its ends only; the axis is
    the frame's side the point lies on."""
    xs = [a for a in s.axes if a["orient"] == "x" and a.get("from_labels")]
    if not xs:
        return
    points = [v[0] for p in s.page.drawn.paths if p.stroke and not p.fill for sp in p.subpaths
              if len(v := vertices(sp)) >= 1 and all(q == v[0] for q in v)]
    for a in xs:
        for x, y in points:
            side = next((ln for ln in s.vs_all if abs(ln[2] - x) <= _ENDS_PT and ln[0] <= y <= ln[1] and
                         abs(ln[0] - a["pos"]) <= _ENDS_PT and ln[1] - ln[0] >= FRAME_MIN_PT), None)
            name = [t for t in s.texts if t.value is None and t.text.strip() and not t.rotated and
                    abs(t.center[1] - y) <= _ENDS_PT and 0 < x - t.bbox[2] <= _ENDS_REACH_PT]
            if side is None or len(name) != 1 or axes_on(s.axes, "y", side, _ENDS_PT):
                continue
            g = label_tick_group(side, [y], name[0].size, extended=True)
            g["label_pairs"] = [(y, name[0])]
            g["two_known"] = True
            g["small_multiple"] = True
            n = len(s.axes)
            axes_from_group(g, "y", side, [], s.axes, s.debug, page=s.page)
            for b in s.axes[n:]:
                b["from_labels"] = True
            break


def _run(row: list[Text], first: Text, line: Line, k: int) -> list[Text] | None:
    """The labels level with `first` (k = 0: in its row; 1: in its column)
    from the line's one end to the other, evenly spaced, or None."""
    size = first.size
    edge = 1 if k == 0 else 2       # (a row's feet level; a column's right edges, or its left ones)
    level = [t for t in row if abs(t.size - size) <= _ENDS_SIZE * size and (
        abs(t.bbox[edge] - first.bbox[edge]) <= _ENDS_LEVEL_EMS * size or
        (k == 1 and abs(t.bbox[0] - first.bbox[0]) <= _ENDS_LEVEL_EMS * size))]
    level.sort(key=lambda t: t.center[k])
    at = [t.center[k] for t in level]
    if len(at) < _ENDS_MIN or abs(at[0] - line.lo) > _ENDS_PT or abs(at[-1] - line.hi) > _ENDS_PT:
        return None
    step = (at[-1] - at[0]) / (len(at) - 1)
    return level if step > 0 and all(abs(b - a - step) <= _ENDS_EVEN * step + _ENDS_LEVEL_EMS for a, b in zip(at, at[1:])) else None
