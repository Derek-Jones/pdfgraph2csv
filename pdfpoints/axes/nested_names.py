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


def _nested(inner: Axis, cuts: list[float], names: list[Text]) -> dict[int, Text] | None:
    """The group's name of each of inner's categories, by its number, where
    `cuts`, the places of longer ticks, part them into the groups named by
    `names`: the cuts each at one of inner's ticks, the names just under
    inner's and each category between two cuts; else None."""
    n = len(inner["labels"])
    if len(cuts) != len(names) + 1 or len(names) < 2 or n < _CATEGORIES_MIN * len(names) or \
            any(min(abs(c - t) for t in inner["tick_pos"]) > _TICK_PT for c in cuts):
        return None
    foot, size = _foot(inner), names[0].size
    if foot is None or not 0 <= foot - max(t.bbox[3] for t in names) + _OVER_EMS * size <= _UNDER_EMS * size:
        return None
    out: dict[int, Text] = {}
    for i, ((c, _name), _t) in enumerate(inner["labels"]):
        for lo, hi, text in zip(cuts, cuts[1:], names):
            if lo < c < hi and lo < mid_x(text.bbox) < hi:
                out[i] = text
    return out if len(out) == n else None


def _foot(inner: Axis) -> float | None:
    """Where the lowest of an axis's names ends."""
    return min((t.bbox[1] for _c, t in inner["labels"] if isinstance(t, Text)), default=None)


def _groups_under(s: AxisSearch, inner: Axis) -> dict[int, Text] | None:
    """_nested, the longer ticks looked for as strokes at inner's own ticks
    that run on to the groups' names under its own
    (embeddedsystems-study-181105_en-136: "EU", "US", "JP" and "Rest Asia"
    under the years 1999 to 2003, four times over)."""
    foot = _foot(inner)
    if foot is None or len(inner["tick_pos"]) < 2 * _CATEGORIES_MIN + 1:
        return None
    lo, hi = min(inner["tick_pos"]) - _TICK_PT, max(inner["tick_pos"]) + _TICK_PT
    under = sorted((t for t in s.texts if not t.rotated and lo < mid_x(t.bbox) < hi and
                    -_OVER_EMS * t.size <= foot - t.bbox[3] <= _UNDER_EMS * t.size), key=lambda t: t.bbox[0])
    if len(under) < 2:
        return None
    reach = max(t.bbox[3] for t in under)
    cuts: list[float] = []
    for v in sorted(s.vs_open, key=lambda v: v.pos):
        if lo <= v.pos <= hi and v.lo < reach and v.hi >= inner["pos"] - _TICK_PT and (not cuts or v.pos - cuts[-1] > _TICK_PT):
            cuts.append(v.pos)
    return _nested(inner, cuts, under)


def _name_groups(s: AxisSearch, i: int, groups: dict[int, Text]) -> None:
    """Axis i with its categories written with their groups' names."""
    inner = s.axes[i]
    labels: list[NameLabel] = []
    for k, ((c, name), t) in enumerate(inner["labels"]):
        if not isinstance(t, Text):
            continue
        group = text_of(groups[k]).strip()
        label = text_copy(t, text=f"{group},{name}")
        label.group_name = (group, str(name))
        label.pieces = [t, groups[k]]
        labels.append(((c, f"{group},{name}"), label))
    ticks = NameTicks([p for p, _t in labels], inner["ticks"].angles, [t for _p, t in labels])
    s.axes[i] = new_axis({**inner, "ticks": ticks, "labels": labels, "map": nominal_map(labels)})


def nest_category_axes(s: AxisSearch) -> None:
    """Two category x axes under one plot, the ticks of one (longer) parting the
    categories of the other into groups, their names under the categories':
    one axis, each category written with its group's name in the group
    column (3297663.3310314-007: "fp_speed" and "int_speed" under twenty
    benchmarks; the two groups alone were read as the axis).  Or the
    longer ticks and the names under them, no axis of their own
    (_groups_under)."""
    for outer in [a for a in s.axes if a["orient"] == "x" and is_nominal(a)]:
        names = sorted(outer["labels"], key=lambda n: n[0][0])
        texts = [t for _c, t in names if isinstance(t, Text)]
        for i, inner in enumerate(s.axes):
            if inner is outer or inner["orient"] != "x" or not is_nominal(inner) or outer["pos"] > inner["pos"] + _TICK_PT or \
                    len(texts) < len(names) or (groups := _nested(inner, sorted(outer["tick_pos"]), texts)) is None:
                continue
            _name_groups(s, i, groups)
            s.axes[:] = [a for a in s.axes if a is not outer]
            break
    for i, inner in enumerate(s.axes):
        if inner["orient"] == "x" and is_nominal(inner) and (groups := _groups_under(s, inner)) is not None:
            _name_groups(s, i, groups)
