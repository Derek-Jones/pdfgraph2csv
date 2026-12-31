"""Numbers under an axis that are names, told by the points: no scale fits
the numbers, and every point stands at one of them (numbers_at_points).
"""

from __future__ import annotations

from ..axes.numbers_as_names import named_axis
from ..geometry import marks_in, steps_between
from ..model import Axis, GraphOut, Symbol, text_of
from ..scales import map_number

_STRAY_FRAC = 0.1    # RankPseudo-RankIndependentObs-252: a number off the best scale by over 10% of their range (25%)
_LABELS_MIN = 3      # of three numbers or more (3)
_AT_TICK_FRAC = 0.05  # a point at a tick: within 5% of the least gap between ticks (0.2%)
_POINTS_MIN = 2      # two points or more, at two ticks or more (3)


def _strays(a: Axis) -> bool:
    """Do the axis's numbers fit no scale: the best straight one misses one
    of them by over 10% of their range?"""
    m = a["map"]
    if m["kind"] == "piecewise":
        return bool(m.get("evened"))
    if m["kind"] != "linear" or a.get("multiplier") or a.get("offset") or m.get("prefix_steps"):
        return False
    pairs = [(float(c), float(v)) for (c, v), _t in a["labels"] if isinstance(v, (int, float)) and not isinstance(v, bool)]
    if len(pairs) < _LABELS_MIN or len(pairs) < len(a["labels"]):
        return False
    # (three or more on one line, a misread one left out, are a scale: "1990"
    # turned, read "1", before 1991 ... 1994 - pdf-stress seed 20's e662b928c8dc)
    if _LABELS_MIN <= m["n"] < len(pairs):
        return False
    span = max(v for _, v in pairs) - min(v for _, v in pairs)
    return span > 0 and max(abs(map_number(m, c) - v) for c, v in pairs) > _STRAY_FRAC * span


def numbers_at_points(graphs: list[GraphOut], symbols: list[Symbol]) -> None:
    """A number axis whose numbers fit no known scale, with every point of
    the plot at one of its ticks, is a category axis, the numbers its names
    (RankPseudo-RankIndependentObs-252: 1, 2 and 5 ppm evenly spaced, read
    as 1.002, 3.001 and 5.001; the user's rule)."""
    for g in graphs:
        x0, y0, x1, y1 = g["rect"]
        inside = marks_in((x0, y0, x1, y1), symbols)
        if len(inside) < _POINTS_MIN:
            continue
        for a, places in ((g["x"], [s.cx for s in inside]), (g["y"], [s.cy for s in inside])):
            if not _strays(a):
                continue
            ticks = sorted(float(c) for (c, _v), _t in a["labels"])
            near = _AT_TICK_FRAC * min(steps_between(ticks))
            at = {min(ticks, key=lambda t: abs(t - c)) for c in places}
            if len(at) < _POINTS_MIN or any(min(abs(t - c) for t in ticks) > near for c in places):
                continue
            new = named_axis(a, [((float(c), text_of(t).strip()), t) for (c, _v), t in a["labels"]])
            if a is g["x"]:
                g["x"] = new
            else:
                g["y"] = new
