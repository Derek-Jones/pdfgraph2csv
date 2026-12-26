"""An x axis with its first and last dates written at the plot's two
corners and its description between them, no ticks.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from ..model import Axis, LabelPairs, NumberLabel, Text, is_nominal, new_axis, text_copy
from ..parse import parse_date, year_month
from ..scales import fit_axis

if TYPE_CHECKING:
    from . import AxisSearch

_FLUSH_EMS = 0.2         # a date's outer edge within 0.2 of its size of the frame's side (JSS2023_microservice_evolution-011: 0.07)
_FRAME_FOOT_PT = 1.0     # the frame's side starts within 1 pt of the axis (0.0)


def _date(t: Text) -> float | None:
    """The date a text gives, as a decimal year: a year and month, or a
    day."""
    m = year_month(t.text)
    if m is not None:
        return int(m.group(1)) + (int(m.group(2)) - 1) / 12
    return parse_date(t.text) if t.date else None


def detect_end_dates(s: AxisSearch) -> None:
    """A category x axis of three names, the first and the last two dates
    set flush with the two sides of the plot's frame, the one between them
    no number: the time scale from the first date, at the left side, to the
    last, at the right, described by the word between (JSS2023_microservice_
    evolution-011's eleven plots, "2017-08", "period", "2021-02": every
    point had come out at one of three names)."""
    for k, a in enumerate(s.axes):
        if a["orient"] != "x" or not is_nominal(a) or len(a.get("labels") or ()) != 3:
            continue
        first, word, last = (t for _, t in a["labels"])
        if not (isinstance(first, Text) and isinstance(word, Text) and isinstance(last, Text)) or \
                first.rotated or last.rotated or word.value is not None or _date(word) is not None:
            continue
        begins, ends = _date(first), _date(last)
        if begins is None or ends is None or begins >= ends:
            continue
        reach = _FLUSH_EMS * first.size
        sides = [ln.pos for ln in s.vs_all if abs(ln.lo - a["pos"]) <= _FRAME_FOOT_PT]
        left = min(sides, key=lambda p: abs(p - first.bbox[0]), default=None)
        right = min(sides, key=lambda p: abs(p - last.bbox[2]), default=None)
        if left is None or right is None or abs(left - first.bbox[0]) > reach or abs(right - last.bbox[2]) > reach:
            continue
        labels: list[NumberLabel] = [((left, begins), text_copy(first, value=begins, date=True)),
                                     ((right, ends), text_copy(last, value=ends, date=True))]
        pairs = LabelPairs.of(labels)
        m = fit_axis(pairs)
        if m is None:
            continue
        made: Axis = new_axis({
            "orient": "x", "pos": a["pos"], "lo": left, "hi": right, "has_line": a["has_line"], "tick_len": 0.0,
            "label_ticks": False, "label_angle": 0, "ticks": pairs, "labels": labels, "tick_pos": [left, right], "map": m,
            "between": word})
        s.axes[k] = made
        if s.debug:
            print(f"[debug] x axis from {first.text!r} to {last.text!r}, written at the plot's corners", file=sys.stderr)
