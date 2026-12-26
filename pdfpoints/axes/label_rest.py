"""An x axis with no tick marks whose labels were shared out among strokes
of one length standing in the plot: the whiskers of a box plot, those of
the boxes alike taken for a row of ticks (apiace-msr2024-apistic-007: the
years 2015 to 2024 under ten boxes, 2017 to 2023 found, the whiskers of
the rest shorter; 2014 to 2024 under eleven, in three rows of "ticks").
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..model import Axis, Line, Text, is_nominal
from .group_tools import LABEL_LEVEL_EMS, RUN_MIN_TICKS, advance_centre
from .labelled import label_ticks_axis

if TYPE_CHECKING:
    from . import AxisSearch

_ON_LINE_PT = 1.0        # axes on one line within 1 pt (0.0)
_FIT_STEPS = 0.05        # a number on the scale of the labels found within a twentieth of the row's step (0.01)
_SPECK_PT = 0.9          # such a "tick" ends under 0.9 pt from the line (0.47, 0.73; true ticks: 1.02, Memory_systems_cacheDRAMdisk-788)
_MISSED_MIN = 2          # two numbers or more left out of the axis (3, and 5)


def _whole_row(a: Axis, numeric: list[Text]) -> list[Text]:
    """The numbers level with an axis's labels, of their size, on its
    scale, from left to right; empty unless they step evenly in value and
    hold every label of the axis."""
    labels = [t for _, t in a["labels"]]
    m, first = a["map"], labels[0]
    if m["kind"] != "linear" or not m["a"]:
        return []
    row = sorted((t for t in numeric if t.value is not None and not t.rotated and t.month is None and
                  abs(t.bbox[1] - first.bbox[1]) <= LABEL_LEVEL_EMS * first.size and
                  abs(t.size - first.size) <= LABEL_LEVEL_EMS * first.size), key=lambda t: t.bbox[0])
    values = [t.value for t in row if t.value is not None]
    steps = [abs(q - p) for p, q in zip(values, values[1:])]
    if not steps or min(steps) <= 0:
        return []
    step = min(steps)
    on = [t for t, v in zip(row, values) if abs(m["a"] * advance_centre(t) + m["b"] - v) <= _FIT_STEPS * step]
    held = [t.value for t in on if t.value is not None]
    if {id(t) for t in labels} - {id(t) for t in on} or any(
            abs(abs(q - p) - step) > _FIT_STEPS * step for p, q in zip(held, held[1:])):
        return []
    return on


def rest_of_labels(s: AxisSearch) -> None:
    """An x axis with a scale, its "ticks" standing in the plot, whose row
    of labels goes on evenly in numbers it has not taken: the axis is read
    from the whole row, on the scale found."""
    for a in list(s.axes):
        if a["orient"] != "x" or is_nominal(a) or not any(b is a for b in s.axes) or a.get("from_labels") or \
                len(a.get("labels") or ()) < RUN_MIN_TICKS:
            continue
        if not isinstance(a["labels"][0][1], Text) or a.get("tick_len", 0.0) > _SPECK_PT:
            continue
        row = _whole_row(a, s.numeric)
        if len(row) < len(a["labels"]) + _MISSED_MIN:
            continue
        x0, x1 = min(t.bbox[0] for t in row), max(t.bbox[2] for t in row)
        line = next((ln for ln in s.hs_lines if abs(ln.pos - a["pos"]) <= _ON_LINE_PT and ln.lo <= a["lo"] + _ON_LINE_PT and
                     ln.lo <= x0 + _ON_LINE_PT + row[0].size and x1 - row[-1].size <= ln.hi + _ON_LINE_PT), None)
        if line is None:
            continue
        ids = {id(t) for t in row}
        mine = [b for b in s.axes if b["orient"] == "x" and abs(b["pos"] - a["pos"]) <= _ON_LINE_PT and b.get("labels") and
                {id(t) for _, t in b["labels"]} <= ids]
        rest = [b for b in s.axes if not any(b is c for c in mine)]
        found = list(rest)
        if label_ticks_axis("x", Line(*line), row, found, s.debug, page=s.page) and len(found) == len(rest) + 1 and \
                len(found[-1].get("labels") or ()) == len(row):
            # (the scale of the strokes, nearer than the labels' middles)
            best = max(mine, key=lambda b: len(b["labels"]))
            if not is_nominal(found[-1]) and not is_nominal(best):
                found[-1]["map"] = best["map"]
                s.axes[:] = found
