"""Labels off the scale of the others: one of another kind is no label of
the axis, and an outlined one whose shapes are as good as the number the
others lead to expect is that number (6 between 4 and 8, read "9").
Numbers the shapes do not support are never put in, so a misprint stays,
with its warning (1209.1411v2-012's "0" between 1 and 100).
"""

from __future__ import annotations

import itertools
import math

from ..model import AxisMap, Orient, ScaleTicks, Text, has_box, text_copy
from ..parse import parse_number
from ..scales import fit_axis, map_number

_AGREE_FRAC = 0.01     # on the scale: within 1% of the labels' range
_SUPPORT = 3           # three labels on the scale tell the number of another (2401.02772-027: 4)
_BETWEEN = 2           # or two, on either side of it
_TRIED_MAX = 64        # no more than 64 choices of readings tried where the labels as read fit no scale
_STRAY_SUPPORT = 4     # four labels alike on the scale show another kind of label to be none (220222_2-169: 7)


def _choices(t: object) -> dict[float, str]:
    """The numbers a label's shapes are nearly as good as: {number: text}
    (what was put before the digits since, a minus sign, kept)."""
    if not isinstance(t, Text) or not t.close or not t.text.endswith(t.close[0]):
        return {}
    before = t.text[:len(t.text) - len(t.close[0])]
    texts = [before + c for c in t.close[1:]]
    return {v: s for s in reversed(texts) if (v := parse_number(s)) is not None}


def _on(m: AxisMap, pairs: ScaleTicks) -> list[bool]:
    """Which labels are on the scale."""
    log = m["kind"] == "log"
    vals = [v for _c, v in pairs if v > 0 or not log]
    span = (math.log10(max(vals) / min(vals)) if log else max(vals) - min(vals)) if vals else 0.0
    return [_agrees(m, c, v, span) for c, v in pairs]


def _agrees(m: AxisMap, at: float, v: float, span: float) -> bool:
    want = map_number(m, at)
    if m["kind"] == "log":
        return v > 0 and want > 0 and abs(math.log10(want / v)) <= _AGREE_FRAC * span
    return abs(want - v) <= _AGREE_FRAC * span


def _supported(at: float, places: list[float]) -> bool:
    """Do the labels at these places tell the number at another?"""
    return len(places) >= _SUPPORT or len(places) == _BETWEEN and min(places) < at < max(places)


def _changed(pairs: ScaleTicks, new: dict[int, tuple[float, str]]) -> ScaleTicks:
    items = [text_copy(t, text=new[k][1], value=new[k][0], pieces=[t], first_read=t.text) if k in new and isinstance(t, Text) else t
             for k, t in enumerate(pairs.items)]
    return ScaleTicks([(c, new[k][0] if k in new else v) for k, (c, v) in enumerate(pairs)], pairs.angles, items)


def expected_readings(pairs: ScaleTicks, m: AxisMap | None) -> ScaleTicks | None:
    """The labels with those off the scale `m` of the others read as the
    number expected at their tick, where their shapes are nearly as good as
    it; where they fit no scale, with the one choice of close readings that
    fits every label.  None where nothing changes."""
    choices = [_choices(t) for t in pairs.items]
    if not any(choices):
        return None
    if m is not None and m["kind"] in ("linear", "log"):
        on = _on(m, pairs)
        good = [pairs[k][0] for k, ok in enumerate(on) if ok]
        vals = [pairs[k][1] for k, ok in enumerate(on) if ok]
        if len(good) >= _BETWEEN:
            span = math.log10(max(vals) / min(vals)) if m["kind"] == "log" else max(vals) - min(vals)
            new: dict[int, tuple[float, str]] = {}
            for k, ok in enumerate(on):
                at = pairs[k][0]
                fits = [] if ok or not _supported(at, good) else [(v, s) for v, s in choices[k].items() if _agrees(m, at, v, span)]
                if len(fits) == 1:
                    new[k] = fits[0]
            if new:
                return _changed(pairs, new)
    slots = [[(v, ""), *c.items()] for (_c, v), c in zip(pairs, choices)]
    if math.prod(len(s) for s in slots) > _TRIED_MAX:
        return None
    found: list[dict[int, tuple[float, str]]] = []
    for tried in itertools.product(*slots):
        new = {k: vs for k, vs in enumerate(tried) if vs[1]}
        kept = [c for k, (c, _v) in enumerate(pairs) if k not in new]
        if not new or not all(_supported(pairs[k][0], kept) for k in new):
            continue
        mt = fit_axis([(c, v) for (c, _), (v, _s) in zip(pairs, tried)])
        if mt is not None and mt["kind"] in ("linear", "log") and mt["n"] == len(pairs):
            found.append(new)
    return _changed(pairs, found[0]) if len(found) == 1 else None


def without_strays(pairs: ScaleTicks, m: AxisMap, orient: Orient) -> ScaleTicks | None:
    """The labels less those off the scale that are of another kind: turned
    where the others are not, or in a row or column of their own (the "2"
    of "CO2" in the y title, level with a minor tick: 220222_2-169).
    None where there is none."""
    if m["kind"] not in ("linear", "log") or not all(has_box(t) for t in pairs.items):
        return None
    on = _on(m, pairs)
    good = [t for t, ok in zip(pairs.items, on) if ok]
    if len(good) < _STRAY_SUPPORT or len({t.rotated for t in good}) > 1:
        return None
    k = 1 if orient == "x" else 0
    low, high = min(t.bbox[k] for t in good), max(t.bbox[k + 2] for t in good)
    keep = [i for i, (t, ok) in enumerate(zip(pairs.items, on))
            if ok or t.rotated == good[0].rotated and t.bbox[k] < high and t.bbox[k + 2] > low]
    if len(keep) == len(pairs):
        return None
    return ScaleTicks([pairs[i] for i in keep], [pairs.angles[i] for i in keep], [pairs.items[i] for i in keep])
