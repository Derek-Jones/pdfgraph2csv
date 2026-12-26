"""Y axes whose numbers stand on the ends of the plot's grid lines, one
just over each line, inside the plot or across its side (The Economist's
style, ggplot2's labels moved over the panel).
"""

from __future__ import annotations

import sys
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..geometry import median
from ..model import Axis, LabelPairs, NumberLabel, Text, is_nominal, new_axis
from ..scales import fit_axis

if TYPE_CHECKING:
    from . import AxisSearch

_GRID_MIN_PT = 30.0     # a grid line is 30 pt long or more (technology-and-development-exploration-data-035: 60)
_SAME_END_PT = 0.1      # grid lines of one plot: their ends level within 0.1 pt (0.0)
_LINES_MIN = 3          # three grid lines or more, each numbered (3 to 5)
_LINES_FEW = 2          # two, beside plots with three or more numbered so
_FOOT_PT = 0.1          # the lowest over the x axis by more than 0.1 pt (technology-and-development-exploration-data-034: 0.3)
_OVER_EMS = 1.0         # a number's foot within its size over its line (0.37)
_SAME_OFF_EMS = 0.15    # every number as far over its line, within 0.15 of its size (0.02)
_SIDE_EMS = 4.0         # the numbers across the plot's side or beside it, within 4 of their size (1.2)
_FLUSH_PT = 0.5         # their right or left ends level within 0.5 pt (0.0)
_CLIP_PT = 0.5          # a panel's clip box on the grid lines' ends and the x axis within 0.5 pt (0.0)
_TICK_MAX_PT = 6.0      # tick marks along the side at most 6 pt long (3)
_TICK_ON_PT = 0.2       # starting on it within 0.2 pt (0.0)
_ROW_PT = 0.5           # plots of a row: feet level within 0.5 pt (0.0)
_READ_LABELS = 3        # a side whose numbers an axis has read, three or more, is left to it


def detect_over_line_axes(s: AxisSearch) -> None:
    """Y axes numbered over their grid lines: over an x axis, three level
    lines or more of one extent, each with a number just over it, all as
    far over (within 0.15 of their size), their ends level, across the
    plot's left side or beside it, that fit a scale at the lines
    (technology-and-development-exploration-data-035's thirty ggplot2
    panels on log scales of their own, the numbers 3 pt over dotted grid
    lines and reaching 5 pt into the plots; paired with tick marks they
    fitted none).  The axis runs from the x axis to the highest of its grid
    lines and of the tick marks along the plot's side."""
    grids: dict[tuple[float, float], list[float]] = {}
    for lo, hi, pos in s.hs_open:
        if hi - lo >= _GRID_MIN_PT:
            grids.setdefault((round(lo / _SAME_END_PT), round(hi / _SAME_END_PT)), []).append(pos)
    feet = [a for a in s.axes if a["orient"] == "x" and a["has_line"] and not is_nominal(a)]
    if not feet:
        return
    made: list[Axis] = []
    _number_grids(s, grids, feet, made, _LINES_MIN)
    if made:
        # (and those of two lines, beside plots numbered so: technology-and-
        # development-exploration-data-034's "0" and "50")
        _number_grids(s, grids, feet, made, _LINES_FEW)
    # (the plots of a row, their feet level, are of one height: to the
    # highest line or tick of any)
    for a in made:
        a["hi"] = max(b["hi"] for b in made if abs(b["lo"] - a["lo"]) <= _ROW_PT)
    s.axes += made


def _number_grids(s: AxisSearch, grids: dict[tuple[float, float], list[float]], feet: Sequence[Axis], made: list[Axis],
                  least: int) -> None:
    """The axes of the grids of `least` lines or more numbered over their
    ends, added to `made`; a plot that has one is left as it is."""
    clips = {p.clip for p in s.paths if p.clip is not None}
    for (klo, khi), every in grids.items():
        x0, x1 = klo * _SAME_END_PT, khi * _SAME_END_PT
        if len(every) < least:
            continue
        under = sorted({round(a["pos"], 1): a["pos"] for a in feet
                        if abs(a["lo"] - x0) <= 1.0 and abs(a["hi"] - x1) <= 1.0}.values())
        for foot, roof in zip(under, [*under[1:], float("inf")]):
            if any(abs(a["pos"] - x0) <= _TICK_ON_PT and abs(a["lo"] - foot) <= _TICK_ON_PT for a in made):
                continue
            lines = sorted({round(p, 2) for p in every if foot + _FOOT_PT < p < roof - 1.0})
            got = _numbered(lines, x0, s.numeric, least)
            if got is None:
                continue
            there = [a for a in s.axes if a["orient"] == "y" and abs(a["pos"] - x0) <= _TICK_MAX_PT and
                     a["lo"] < lines[-1] and a["hi"] > lines[0] and not is_nominal(a) and a["map"].get("n", 0) >= _READ_LABELS]
            # (one with no line of its own gives way: its tick marks run
            # from the lowest number's line to the highest's only, and fall
            # in its own numbers)
            if any(a["has_line"] for a in there):
                continue
            s.axes[:] = [a for a in s.axes if not any(a is b for b in there)]
            labelled: list[NumberLabel] = [((p, float(t.value)), t) for p, t in zip(lines, got) if t.value is not None]
            pairs = LabelPairs.of(labelled)
            m = fit_axis(pairs)
            if m is None or m["n"] < len(lines):
                continue
            stubs = [p for lo, hi, p in s.hs_open if hi - lo <= _TICK_MAX_PT and foot < p < roof and
                     min(abs(lo - x0), abs(hi - x0)) <= _TICK_ON_PT]
            # (the plot's side ends with the ticks: those of the plot above
            # lie past a gap, over its own x axis)
            top = max([lines[-1], *stubs])
            # (or with the panel, where its drawing is clipped to it: bands
            # rise past the highest number - technology-and-development-
            # exploration-data-034)
            top = max([top, *(c[3] for c in clips if abs(c[0] - x0) <= _CLIP_PT and abs(c[2] - x1) <= _CLIP_PT and
                              abs(c[1] - foot) <= _CLIP_PT and c[3] < roof)])
            made.append(new_axis({
                "orient": "y", "pos": x0, "lo": foot, "hi": top, "has_line": True, "tick_len": 0.0,
                "label_ticks": False, "label_angle": 0, "ticks": pairs, "labels": labelled, "tick_pos": lines, "map": m}))
            if s.debug:
                print(f"[debug] y axis numbered over its grid lines at x {x0:.1f}: {[t.text for t in got]}", file=sys.stderr)


def _numbered(lines: list[float], x0: float, numeric: list[Text], least: int) -> list[Text] | None:
    """The numbers just over the ends of level lines at x0, one for each
    line, all as far over it and flush; None unless every line has one."""
    if len(lines) < least:
        return None
    out: list[Text] = []
    for p in lines:
        near = [t for t in numeric if not t.rotated and 0 <= t.bbox[1] - p <= _OVER_EMS * t.size and
                t.bbox[0] <= x0 + _SIDE_EMS * t.size and t.bbox[2] >= x0 - _SIDE_EMS * t.size]
        if len(near) != 1:
            return None
        out.append(near[0])
    size = median(t.size for t in out)
    off = [t.center[1] - p for t, p in zip(out, lines)]
    flush = any(max(t.bbox[k] for t in out) - min(t.bbox[k] for t in out) <= _FLUSH_PT for k in (0, 2))
    return out if flush and max(off) - min(off) <= _SAME_OFF_EMS * size else None
