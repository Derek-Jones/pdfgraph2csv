"""A y scale labelled at one tick only, its second value written on the
plot: a number just above a level line inside the panel (a box plot's
median written over its median line) is that line's value
(method-extractions-in-Java-009's Stars panel: "10000" at its one tick,
"7971" over the median of its box); and scales fitted to two labels made
logarithmic where their descriptions say so.
"""

from __future__ import annotations

import math
import re
from typing import TYPE_CHECKING, cast

from ..model import Axis, Line, Text, is_nominal, label_box, text_copy
from ..parts import parts_of
from .build import axes_from_group
from .group_tools import label_tick_group

if TYPE_CHECKING:
    from ..model import ScaleMap
    from . import AxisSearch

_TICK_GAP_EMS = 1.0   # a tick starting within a font size right of its label (0.3)
_TICK_MAX_PT = 6.0    # a tick 6 pt long at most (2.0)
_LEVEL_PT = 1.0       # level with the label's middle within 1 pt (0.1)
_PANEL_PT = 1.0       # its right end on a panel's left side within 1 pt (0.0)
_NOTE_ABOVE_EMS = 1.5  # the note's foot within 1.5 of its size above the line (0.5)
_NOTE_SPAN = 2.0      # the line at least twice as long as the note is wide (5.6)


def detect_noted_axes(s: AxisSearch) -> None:
    """y axes of one labelled tick and a number written over a level line
    inside the panel the tick stands against: the two are the scale's two
    points (the note's line its place).  Only for light panels without a y
    axis of their own."""
    page, axes = s.page, s.axes
    panels = [b for bs in parts_of(page).light_rects.values() for b in bs]
    if not panels:
        return
    for t in s.numeric:
        b, size = t.bbox, t.size
        if t.rotated or t.month is not None:
            continue
        cy = (b[1] + b[3]) / 2
        tick = next((ln for ln in s.hs_open if 0 <= ln[0] - b[2] <= _TICK_GAP_EMS * size and
                     ln[1] - ln[0] <= _TICK_MAX_PT and abs(ln[2] - cy) <= _LEVEL_PT), None)
        if tick is None:
            continue
        panel = next((p for p in panels if abs(p[0] - tick[1]) <= _PANEL_PT and p[1] <= tick[2] <= p[3]), None)
        if panel is None or any(a["orient"] == "y" and abs(a["pos"] - panel[0]) <= _PANEL_PT + _TICK_MAX_PT and
                                a["lo"] < panel[3] and panel[1] < a["hi"] for a in axes):
            continue
        note = _note(s.numeric, s.hs_all, panel, t)
        if note is None:
            continue
        text, place = note
        # (the note stands in as a label beside the axis at its line's
        # height, for the usual fit)
        moved = text_copy(text)
        moved.bbox = (b[0], place - (b[3] - b[1]) / 2, b[2], place + (b[3] - b[1]) / 2)
        moved.center = ((b[0] + b[2]) / 2, place)
        line = Line(panel[1], panel[3], panel[0])
        g = label_tick_group(line, sorted([tick[2], place]), size, extended=True)
        axes_from_group(g, "y", line, [t, moved], axes, s.debug, page=page)


def _note(numeric: list[Text], levels: list[Line], panel: tuple[float, float, float, float],
          label: Text) -> tuple[Text, float] | None:
    """The number inside the panel standing just above a level line under
    it (the line's y), of another value than the label: the nearest such."""
    best: tuple[float, Text, float] | None = None
    for t in numeric:
        b, size = t.bbox, t.size
        if t is label or t.value == label.value or t.rotated or \
                not (panel[0] < b[0] and b[2] < panel[2] and panel[1] < b[1] and b[3] < panel[3]):
            continue
        mx = (b[0] + b[2]) / 2
        for lo, hi, pos in levels:
            gap = b[1] - pos
            if 0 <= gap <= _NOTE_ABOVE_EMS * size and lo <= mx <= hi and hi - lo >= _NOTE_SPAN * (b[2] - b[0]) and \
                    panel[0] - _PANEL_PT <= lo and hi <= panel[2] + _PANEL_PT and (best is None or gap < best[0]):
                best = (gap, t, pos)
    return None if best is None else (best[1], best[2])


_DESC_REACH_PT = 40.0   # an axis description within 40 pt beyond its labels (method-extractions-in-Java-009: 12)
_LOG_RE = re.compile(r"\blog\b|\blogarithmic\b", re.IGNORECASE)


def described_logs(s: AxisSearch) -> None:
    """Number scales fitted to two labels only as linear whose description
    says they are logarithmic ("# of Java Files (log scale)"), both values
    above 0 and a factor of 10 or more apart, are made log scales through
    the same two labels (method-extractions-in-Java-009's Java Files and
    Stars panels: 100 and 10000; 7971 and 10000)."""
    for a in s.axes:
        if is_nominal(a):
            continue
        m = a["map"]
        labels = a.get("labels") or []
        if m["kind"] != "linear" or len(labels) != 2:
            continue
        (p1, v1), _t1 = labels[0]
        (p2, v2), _t2 = labels[1]
        if v1 <= 0 or v2 <= 0 or p1 == p2 or v1 == v2 or not _described_log(a, s.texts):
            continue
        l1, l2 = math.log10(v1), math.log10(v2)
        slope = (l2 - l1) / (p2 - p1)
        a["map"] = cast("ScaleMap", {**m, "kind": "log", "a": slope, "b": l1 - slope * p1, "resid": 0.0})


def _described_log(a: Axis, texts: list[Text]) -> bool:
    """Whether a text beside the axis beyond its labels, along its span,
    names a log scale."""
    k = 0 if a["orient"] == "y" else 1
    labels = [t for _c, t in a.get("labels") or () if label_box(t)]
    if not labels:
        return False
    outer = min(t.bbox[k] for t in labels)
    for t in texts:
        b = t.bbox
        if not _LOG_RE.search(t.text):
            continue
        along = ((b[1] + b[3]) / 2) if k == 0 else ((b[0] + b[2]) / 2)
        if 0 <= outer - b[k + 2] <= _DESC_REACH_PT and a["lo"] <= along <= a["hi"]:
            return True
    return False
