"""Excel's habits (and Office charts printed through other programs):
category labels set low, at the foot of the y axis, while the x axis line
is drawn at zero inside the plot ("label position: low").

Plugged in as another place for category labels (axes.group_tools.CATEGORY_LABELS).
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from ...axes.group_tools import CATEGORY_LABELS
from ...model import Axis, AxisMap, Line, NameLabel, Orient, TickGroup, is_nominal
from ...rules import Step, plug
from ...text.labels import nominal_axis

if TYPE_CHECKING:
    from ...page import Page

_LOW_LABEL_LINE_PT = 1.5  # labels set low: the y axis starts within 1.5 pt of the x line


_LOW_LABEL_DROP_PT = 3.0  # and runs 3 pt below it


def low_category_labels(g: TickGroup, orient: Orient, line: Line | None, m: AxisMap | None, axes: list[Axis],
                        debug: bool, page: Page) -> list[NameLabel] | None:
    """Category labels of an x axis drawn at a zero line inside the plot
    and set below the plot, at the foot of its y axis (Excel's "label
    position: low" - 3832783.3834484-004: the ticks at 0.00%, the names
    SELECT ... TPC-C under -5.00%, the bars below 0 kept clear of them).
    For an x axis line with ticks whose numbers are none or two (bar value
    labels by the line, "0.42%", "2.88%"), starting within 1.5 pt of a
    lined y axis with a scale that runs on below it (by 3 pt or more):
    category labels found as if the axis line were at that y axis's foot,
    one between each pair of ticks or at each tick, all of them.  Returns
    the labels, or None."""
    if orient != "x" or line is None or (m is not None and m["n"] > 2):
        return None
    alo, ahi, apos = line
    for y in axes:
        if y["orient"] != "y" or not y["has_line"] or is_nominal(y) or \
                abs(y["pos"] - alo) > _LOW_LABEL_LINE_PT or not y["lo"] < apos - _LOW_LABEL_DROP_PT < y["hi"]:
            continue
        lab = nominal_axis(g, orient, Line(alo, ahi, y["lo"]), debug, page=page)
        if lab is not None and len(lab) >= len(g["pos"]) - 1:
            return lab
    return None


def install() -> None:
    """Plug Excel's habits into the analysis."""
    step: Step[Callable[[TickGroup, Orient, Line | None, AxisMap | None, list[Axis], bool, Page], list[NameLabel] | None]]
    step = Step("low_category_labels", low_category_labels, low_category_labels.__doc__)
    plug(CATEGORY_LABELS, step, "excel")
