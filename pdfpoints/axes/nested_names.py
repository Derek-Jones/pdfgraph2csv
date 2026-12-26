"""Category x axes named in two levels, a group's name under the names of its
categories (Excel's charts of a table with two columns of names): one line,
short ticks parting the categories, longer ones parting the groups.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..geometry import mid_x
from ..model import Axis, NameLabel, NameTicks, Text, is_nominal, text_copy, text_of
from ..model.axes import new_axis
from ..scales import nominal_map

if TYPE_CHECKING:
    from . import AxisSearch

_UNDER_EMS = 2.0       # the groups' names within 2 of their size under the categories' (0.2)
_TICK_PT = 0.5         # a group's long tick at one of the categories' within 0.5 pt (0.0)
_OVER_EMS = 0.2        # (their tops up to 0.2 over the lowest category's foot: a box's height is the font's)
_CATEGORIES_MIN = 2    # two categories or more a group on the whole (10)


def _nested(inner: Axis, outer: Axis) -> dict[int, Text] | None:
    """The group's name of each of inner's categories, by its number, where
    outer's ticks part inner's categories into its groups: at the
    ends of the long ticks (the chart's border) or on inner's own line, the
    outer ticks each at an inner one, the outer names just under inner's
    and each category between two outer ticks; else None."""
    if inner is outer or not is_nominal(inner) or not is_nominal(outer) or outer["pos"] > inner["pos"] + _TICK_PT:
        return None
    cuts, ticks = sorted(outer.get("tick_pos") or []), inner.get("tick_pos") or []
    names = sorted(outer["labels"], key=lambda n: n[0][0])
    n = len(inner["labels"])
    if len(cuts) != len(names) + 1 or len(names) < 2 or n < _CATEGORIES_MIN * len(names) or \
            any(min(abs(c - t) for t in ticks) > _TICK_PT for c in cuts) or \
            any(not isinstance(t, Text) for _c, t in [*names, *inner["labels"]]):
        return None
    size = names[0][1].size
    if not 0 <= min(t.bbox[1] for _c, t in inner["labels"]) - max(t.bbox[3] for _c, t in names) + _OVER_EMS * size <= _UNDER_EMS * size:
        return None
    out: dict[int, Text] = {}
    for i, ((c, _name), _t) in enumerate(inner["labels"]):
        for lo, hi, (_o, text) in zip(cuts, cuts[1:], names):
            if lo < c < hi and lo < mid_x(text.bbox) < hi and isinstance(text, Text):
                out[i] = text
    return out if len(out) == n else None


def nest_category_axes(s: AxisSearch) -> None:
    """Two category x axes under one plot, the ticks of one (longer) parting the
    categories of the other into groups, their names under the categories':
    one axis, each category written with its group's name in the group
    column (3297663.3310314-007: "fp_speed" and "int_speed" under twenty
    benchmarks; the two groups alone were read as the axis)."""
    for outer in [a for a in s.axes if a["orient"] == "x" and is_nominal(a)]:
        for i, inner in enumerate(s.axes):
            if inner["orient"] != "x" or not is_nominal(inner) or (groups := _nested(inner, outer)) is None:
                continue
            labels: list[NameLabel] = []
            for k, ((c, name), t) in enumerate(inner["labels"]):
                if not isinstance(t, Text):
                    continue
                group = text_of(groups[k]).strip()
                label = text_copy(t, text=f"{group},{name}")
                label.group_name = (group, name)
                label.pieces = [t, groups[k]]
                labels.append(((c, f"{group},{name}"), label))
            ticks = NameTicks([p for p, _t in labels], inner["ticks"].angles, [t for _p, t in labels])
            s.axes[i] = new_axis({**inner, "ticks": ticks, "labels": labels, "map": nominal_map(labels)})
            s.axes[:] = [a for a in s.axes if a is not outer]
            break
