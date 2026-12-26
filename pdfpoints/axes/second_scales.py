"""A second y scale with no line and no tick of its own: numbers at the
right ends of a plot's grid lines, the first scale's numbers at their left
ends."""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..model import Axis, Line, is_nominal
from .group_tools import axes_on, labels_in_use
from .labelled import label_ticks_axis

if TYPE_CHECKING:
    from . import AxisSearch

# (all from pdf-stress seed 13, 7a7986099687: ggplot2's theme_minimal with sec_axis,
# grid lines of 76.8 pt at each of the 4 numbers either side)
_LINE_PT = 0.3          # a grid line at each of its numbers, within 0.3 pt (0.05), and starting at the axis (0.0)
_LINES_MIN = 3          # three numbers or more (4)
_FLUSH_PT = 0.7         # the second scale's numbers begin level within 0.7 pt (0.1)
_NEAR_EMS = 1.0         # within a font size of the lines' ends (0.45)
_SIDE_FRAC = 0.1        # ff266e055f49: a scale read at the grid line of 0, a tenth of the panel or less from its side (0.008)
_ROW_MIN = 3            # ff266e055f49: three panels or more (3) - two may be two graphs, a scale each
_CLEAR_EMS = 1.0        # nothing drawn starting within a font size past them: another panel's plot


def detect_second_scales(s: AxisSearch) -> None:
    """For a numeric y scale at the left ends of grid lines, one at each of
    its numbers: the numbers no axis has at the lines' right ends, each at
    a line, are a second scale there (pdf-stress seed 13's 7a7986099687:
    0 ... 0.006 right of a plot of 0 ... 6e-04)."""
    firsts = [a for a in s.axes if a["orient"] == "y" and not is_nominal(a) and len(a.get("labels") or []) >= _LINES_MIN]
    if not firsts:
        return
    _across_rows(s, firsts)
    used = labels_in_use(s.axes)
    free = [t for t in s.numeric if id(t) not in used and not t.rotated and t.month is None]
    if len(free) < _LINES_MIN:
        return
    for a in firsts:
        lines = [ln for ln in s.hs_lines if abs(ln[0] - a["pos"]) <= _LINE_PT and a["lo"] - _LINE_PT <= ln[2] <= a["hi"] + _LINE_PT]
        ends: dict[float, list[Line]] = {}
        for ln in lines:
            ends.setdefault(round(ln[1], 1), []).append(ln)
        if not ends:
            continue
        rows = max(ends.values(), key=len)
        end = rows[0][1]
        if len(rows) < _LINES_MIN or axes_on(s.axes, "y", Line(a["lo"], a["hi"], end), 1.0) or \
                any(not any(abs(ln[2] - c) <= _LINE_PT for ln in rows) for (c, _v), _t in a.get("labels") or ()):
            continue
        beside = [t for t in free if 0 < t.bbox[0] - end <= _NEAR_EMS * t.size and
                  a["lo"] - _LINE_PT <= t.center[1] <= a["hi"] + _LINE_PT]
        if len(beside) < _LINES_MIN or max(t.bbox[0] for t in beside) - min(t.bbox[0] for t in beside) > _FLUSH_PT:
            continue
        far = max(t.bbox[2] for t in beside) + _CLEAR_EMS * max(t.size for t in beside)
        if any(end < ln[0] <= far and a["lo"] <= ln[2] <= a["hi"] for ln in s.hs_lines) or \
                any(end + 1.0 < ln[2] <= far and ln[0] < a["hi"] and a["lo"] < ln[1] for ln in s.vs_lines):
            continue
        # (as tall as the plot: its grid lines across run past the outer numbers)
        ups = [ln for ln in s.vs_lines if a["pos"] - _LINE_PT <= ln[2] <= end + _LINE_PT and
               ln[0] <= a["lo"] + _LINE_PT and a["hi"] - _LINE_PT <= ln[1]]
        lo, hi = min((ln[0] for ln in ups), default=a["lo"]), max((ln[1] for ln in ups), default=a["hi"])
        trial: list[Axis] = []
        if label_ticks_axis("y", Line(lo, hi, end), beside, trial, s.debug, page=s.page):
            s.axes += trial
            a["lo"], a["hi"] = lo, hi
            # (the x axis, known by its grid lines alone, runs from the one
            # to the other)
            for x in s.axes:
                if x["orient"] == "x" and a["pos"] - _LINE_PT <= x["lo"] and x["hi"] <= end + _LINE_PT and \
                        any(abs(ln[2] - c) <= _LINE_PT and abs(ln[0] - x["pos"]) <= _LINE_PT
                            for (c, _v), _t in x.get("labels") or () for ln in s.vs_lines):
                    x["lo"], x["hi"] = a["pos"], end


def _across_rows(s: AxisSearch, firsts: Sequence[Axis]) -> None:
    """A row of panels ruled at the same levels, the first scale's numbers
    left of the first panel and the second's right of the last (pdf-stress
    seed 13's ff266e055f49, ggplot2's 3 by 3 facets with sec_axis: the
    last two panels were read against the second scale alone): the second
    stands at the last panel's right side, and graphs.twins.twin_rows gives
    every panel both."""
    def right_of(b: Axis, end: float) -> bool:
        return all(t.bbox[0] > end for _c, t in b["labels"])
    for a in firsts:
        levels = [c for (c, _v), _t in a["labels"]]
        # (the panels: the grid lines at its lowest number, side by side)
        rows = [sorted((ln[0], ln[1]) for ln in s.hs_lines if abs(ln[2] - c) <= _LINE_PT and ln[1] > a["pos"])
                for c in (levels[0], levels[-1])]
        panels = rows[0]
        if len(panels) < _ROW_MIN or not -_LINE_PT <= a["pos"] - panels[0][0] <= _SIDE_FRAC * (panels[0][1] - panels[0][0]) or len(rows[1]) != len(panels) or \
                any(max(abs(p[0] - q[0]), abs(p[1] - q[1])) > _LINE_PT for p, q in zip(*rows)) or \
                any(p[1] >= q[0] for p, q in zip(panels, panels[1:])) or right_of(a, panels[0][1]):
            continue
        last = panels[-1]
        seconds = [b for b in firsts if b is not a and last[0] - 1.0 <= b["pos"] <= last[1] + 1.0 and right_of(b, last[1]) and
                   abs(b["lo"] - a["lo"]) <= 1.0 and abs(b["hi"] - a["hi"]) <= 1.0]
        if not seconds:
            continue
        b = max(seconds, key=lambda q: len(q["labels"]))
        # (by identity, and the first scale of several rows may have taken
        # them away already: bars-gnuplot-postscript-6b594847a28d, pdf-stress)
        s.axes[:] = [q for q in s.axes if q is b or not any(q is r for r in seconds)]
        b["pos"] = last[1]
