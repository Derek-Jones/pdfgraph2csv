"""Category x axes whose ticks part the categories, each as wide as its
share of the data: names at the middles of uneven intervals.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..geometry import median
from ..model import Label, Line, is_nominal
from .build import axes_from_group
from .group_tools import FRAME_MIN_PT, axes_on, label_tick_group, labels_in_use

if TYPE_CHECKING:
    from . import AxisSearch

_INTERVALS_MIN = 3     # three categories or more (AnalAppTypeDomainProductivity-078: 4)
_TOUCH_PT = 0.5        # a tick from the line down, or a y axis at its start, within 0.5 pt (0.0)
_TICK_PT = (1.0, 12.0)  # the ticks between: 1 to 12 pt long (3.8)
_UNEVEN = 1.5          # the widest interval 1.5 times the narrowest or more (23)
_MIDDLE_FRAC = 0.05    # a name at its interval's middle within 0.05 of its width (0.01) ...
_MIDDLE_PT = 1.5       # ... or 1.5 pt (0.9: "RT")
_BELOW_EMS = 1.0       # its near end within a size of the line (0.2)


def detect_interval_name_axes(s: AxisSearch) -> None:
    """The x axis of JMP's oneway plots (AnalAppTypeDomainProductivity-
    078: AIS, ENG, MS and RT, intervals 19, 54, 10 and 228 pt wide): a
    line from the foot of a number y axis, short ticks under it at uneven
    places, and one name, level or turned, at the middle of every interval
    between ticks, the line's ends counted.  The categories stand at the
    middles.  Evenly parted names are the other detectors'."""
    ys = [a for a in s.axes if a["orient"] == "y" and not is_nominal(a) and a["has_line"]]
    if not ys:
        return
    taken = None
    for end, hi, pos in s.hs_lines:
        ya = next((a for a in ys if -_TOUCH_PT <= a["pos"] - end <= _TICK_PT[1] and abs(a["lo"] - pos) <= _TOUCH_PT), None)
        if ya is None:
            continue
        # (from the y axis, whose tick at 0 the line runs on into, to the
        # plot's far side, the frame of the circles beside it joining on)
        lo = ya["pos"]
        hi = min([x for a, b, x in s.vs_lines if a <= pos + _TOUCH_PT and b >= ya["hi"] - _TOUCH_PT and lo + FRAME_MIN_PT < x < hi], default=hi)
        if hi - lo < FRAME_MIN_PT:
            continue
        line = Line(lo, hi, pos)
        if any(is_nominal(a) or a["map"].get("n", 0) > 2 for a in axes_on(s.axes, "x", line, _TOUCH_PT)):
            continue
        ticks = sorted({round(x, 1) for a, b, x in s.vs_open if abs(b - pos) <= _TOUCH_PT and
                        _TICK_PT[0] <= b - a <= _TICK_PT[1] and lo + _TOUCH_PT < x < hi - _TOUCH_PT})
        edges = [lo, *ticks, hi]
        wide = [q - p for p, q in zip(edges, edges[1:])]
        if len(wide) < _INTERVALS_MIN or max(wide) < _UNEVEN * min(wide):
            continue
        taken = labels_in_use(s.axes) if taken is None else taken
        near = [t for t in s.page.text_facts.nominal_labels
                if id(t) not in taken and t.value is None and 0 <= pos - t.bbox[3] <= _BELOW_EMS * t.size and lo < t.center[0] < hi]
        named: list[tuple[float, Label]] = []
        for p, q in zip(edges, edges[1:]):
            here = [t for t in near if p < t.center[0] < q]
            if len(here) != 1 or abs(here[0].center[0] - (p + q) / 2) > max(_MIDDLE_PT, _MIDDLE_FRAC * (q - p)):
                break
            named.append(((p + q) / 2, here[0]))
        if len(named) != len(wide):
            continue
        g = label_tick_group(line, [c for c, _ in named], median(t.size for _, t in named), extended=True)
        g["label_pairs"] = named
        axes_from_group(g, "x", line, [], s.axes, s.debug, page=s.page)
