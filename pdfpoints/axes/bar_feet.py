"""Category x axes at the feet of bars: upright bar charts whose x axis
has no line (R's barplot() draws none, nor do many Excel charts), or a
line whose labels the other detectors could not read (two categories
only), the labels standing under the bars' feet.
"""

from __future__ import annotations

import bisect
import sys
from typing import TYPE_CHECKING

from ..geometry import median
from ..model import Axis, Label, Line, RectPart
from ..parts import filled_rects
from .build import (
    _LINE_TOL_FRAC,
    axes_from_group,
    axes_on,
    label_tick_group,
    zero_lines,
)
from .categories import category_label_ticks_axis, number_category_ticks_axis
from .labelled import label_ticks_axis

if TYPE_CHECKING:
    from . import AxisSearch

_FEET_PT = 0.75        # bars stand on the zero level within 0.75 pt
_FEET_MIN_PT = 0.1     # a bar taller than 0.1 pt
_FEET_BARS_MIN = 2     # two bars or more
_FEET_WIDE_FRAC = 0.5  # a bar no wider than half the row of bars
_FEET_TALL = 2.0       # nor reaching more than twice the axis's span above its foot
_FEET_GAP_BARS = 4.0   # bars of one chart: gaps between them under 4 bar widths
_FEET_AXIS_GAP_FRAC = 1.0  # the first bar within the row's width of the y axis (bars of height 0 before it may be drawn as lines: boxer 29)


def detect_bar_feet_axes(s: AxisSearch) -> None:
    """For a y axis with a linear scale whose zero level lies on it, and no
    x axis at that level: the filled rectangles standing on that level to
    its right are the bars of its chart, two or more.  A line along their
    feet, from the y axis to the last bar, is the x axis: its labels (words,
    numbers that fit no scale, or evenly spaced numbers) are read as for a
    drawn line without ticks.  Failing three labels, two do where each
    stands under bars of its own and every bar has one (a pair of grouped
    bars under each).  boxer 16, 25, 29 and 45 (R and Excel bar charts with
    no x axis line); boxer 1 and 31 (two categories)."""
    axes, debug, page = s.axes, s.debug, s.page
    rects = filled_rects(page)
    for ya, y0 in zero_lines(axes):
        span = ya["hi"] - ya["lo"]
        if not ya["lo"] - _FEET_PT <= y0 <= ya["hi"]:
            continue
        bars = _bars_on(rects, ya, y0, span)
        if len(bars) < _FEET_BARS_MIN:
            continue
        lo, hi = min(ya["pos"], bars[0]["box"][0]), bars[-1]["box"][2]
        line = Line(lo, hi, y0)
        if axes_on(axes, "x", line, max(1.0, _LINE_TOL_FRAC * (hi - lo))) or any(
                a["orient"] == "x" and abs(a["pos"] - y0) <= _FEET_PT + max(1.0, _LINE_TOL_FRAC * (hi - lo)) and
                a["lo"] <= bars[0]["cx"] and bars[-1]["cx"] <= a["hi"] for a in axes):
            continue
        n0 = len(axes)
        # (numbers under groups of bars name the groups: boxer 25's pairs
        # of bars over 10, 20 ... 100 are categories, not each bar a value)
        made = (_grouped(bars) and category_label_ticks_axis("x", line, axes, debug, page=page, numbers=True)) or \
            category_label_ticks_axis("x", line, axes, debug, page=page) or \
            number_category_ticks_axis("x", line, axes, debug, page=page) or \
            label_ticks_axis("x", line, s.numeric, axes, debug, page=page)
        if not made:
            trial = list(axes)
            if category_label_ticks_axis("x", line, trial, debug, page=page, least=2) and \
                    len(trial) == n0 + 1 and _one_label_per_group(trial[-1], bars):
                axes[:] = trial
                made = True
        if not made:
            made = _unread_names_axis(s, line, bars)
        if made and debug:
            m = axes[-1]["map"]
            print(f'[debug] x-axis at the feet of {len(bars)} bars at y={y0:.2f}: {([lab for _, lab in m["ticks"]] if m["kind"] == "nominal" else m["kind"])}',
                file=sys.stderr)


_WHITE_MIN = 0.99  # white: every component over 0.99


def _white_background(r: RectPart, ya: Axis) -> bool:
    """Is rectangle r white, with no outline, its top at the top of y axis
    ya's line (within _FEET_PT)?  Then it is the plot's background."""
    rgb = r["path"].fill_rgb
    return rgb is not None and min(rgb) >= _WHITE_MIN and not r["path"].stroke and \
        abs(r["box"][3] - ya["hi"]) <= _FEET_PT


def _bars_on(rects: list[RectPart], ya: Axis, y0: float, span: float) -> list[RectPart]:
    """The bars standing on the zero level y0 right of the y axis: filled
    rectangles, their feet at y0 (two or more taller than 0.1 pt), one chart's run (gaps under four bar
    widths), the first no further from the axis than the row is wide."""
    # (bars of height 0 count for the row, not as bars: boxer 29's flat
    # bars between its two tall groups)
    # (a white box with no outline up to the axis's top is a plot's
    # background, no bar: 2612.13254v1-029's top row of matplotlib panels,
    # each panel's white axes box standing on the shared zero level)
    cands = sorted((r for r in rects if abs(r["box"][1] - y0) <= _FEET_PT and r["h"] >= 0
                    and r["box"][0] >= ya["pos"] - _FEET_PT and r["box"][3] - y0 <= _FEET_TALL * span
                    and not _white_background(r, ya)),
                   key=lambda r: r["box"][0])
    # (a box over two bars' middles or more is the plot's background, no
    # bar: boxer 45's white plot area stands on the zero level too)
    # (layers of one bar - fill, frame, outline - are no two bars: boxer 3)
    # (one of each box: a drawing copied many times over - 460-201's
    # 17 000 rectangles on one level - is compared once)
    uniq: dict[tuple[float, ...], RectPart] = {}
    for q in cands:
        uniq.setdefault(tuple(round(2 * v) / 2 for v in q["box"]), q)
    by_cx = sorted(uniq.values(), key=lambda q: q["cx"])
    cxs = [q["cx"] for q in by_cx]

    def background(r: RectPart) -> bool:
        lo, hi = bisect.bisect_right(cxs, r["box"][0]), bisect.bisect_left(cxs, r["box"][2])
        if hi - lo < 2:
            return False
        n = 0
        for q in by_cx[lo:hi]:
            if q is not r and not _same_box(q, r):
                n += 1
                if n >= 2:
                    return True
        return False
    cands = [r for r in cands if not background(r)]
    if not cands:
        return []
    run = [cands[0]]
    right, narrow = cands[0]["box"][2], cands[0]["w"]
    for r in cands[1:]:
        if r["box"][0] - right > _FEET_GAP_BARS * max(narrow, 0.5):
            break
        run.append(r)
        right, narrow = max(right, r["box"][2]), min(narrow, r["w"])
    width = run[-1]["box"][2] - run[0]["box"][0]
    if run[0]["box"][0] - ya["pos"] > _FEET_AXIS_GAP_FRAC * max(width, 1.0) or \
            any(r["w"] > _FEET_WIDE_FRAC * width for r in run) or \
            sum(r["h"] > _FEET_MIN_PT for r in run) < _FEET_BARS_MIN:
        return []
    return run


_FEET_TOUCH_FRAC = 0.25  # bars of one group: apart by under a quarter of a bar width
_FEET_GROUPS_FRAC = 0.5  # bars in groups: over half the groups hold two bars or more


def _grouped(bars: list[RectPart]) -> bool:
    """Do the bars stand in groups of two or more side by side (each gap
    within a group under a quarter of a bar's width, the groups further
    apart; over half the groups of two or more)?"""
    groups = _bar_groups(bars)
    # (most groups: a bar of height 0 is not drawn - boxer 25's last two
    # groups hold one bar each)
    return len(groups) >= 2 and sum(len(g) >= 2 for g in groups) > _FEET_GROUPS_FRAC * len(groups)


_SAME_BOX_PT = 1.0  # layers of one bar: sides within 1 pt
_UNREAD_GAP_EMS = 1.5  # an unread name's nearest glyph within 1.5 font sizes below the bars' feet
_UNREAD_SIDE_EMS = 1.0  # and within a font size of its group's span


def _same_box(q: RectPart, r: RectPart) -> bool:
    """Two rectangles drawn over each other, sides within 1 pt: one bar."""
    return all(abs(a - b) <= _SAME_BOX_PT for a, b in zip(q["box"], r["box"]))


def _one_label_per_group(ax: Axis, bars: list[RectPart]) -> bool:
    """Two category labels, each over bars of its own and every bar under
    one: the bars parted at the widest gap between their middles, each
    label's place within its part's span (a slanted label's end, its
    place, may stand off its bar's middle: boxer 3)."""
    m = ax["map"]
    if m["kind"] != "nominal":
        return False
    places = sorted(c for c, _ in m["ticks"])
    if len(places) != 2:
        return False
    bs = sorted(bars, key=lambda b: b["cx"])
    gaps = [(q["cx"] - p["cx"], i) for i, (p, q) in enumerate(zip(bs, bs[1:]), 1)]
    if not gaps:
        return False
    k = max(gaps)[1]
    left, right = bs[:k], bs[k:]
    return min(b["box"][0] for b in left) <= places[0] <= max(b["box"][2] for b in left) < \
        min(b["box"][0] for b in right) <= places[1] <= max(b["box"][2] for b in right)


def _bar_groups(bars: list[RectPart]) -> list[list[RectPart]]:
    """The bars parted into groups side by side (layers of one bar, and
    bars touching, together)."""
    bs = sorted(bars, key=lambda b: b["box"][0])
    groups = [[bs[0]]]
    right, narrow = bs[0]["box"][2], bs[0]["w"]
    for b in bs[1:]:
        if b["box"][0] - right <= _FEET_TOUCH_FRAC * min(b["w"], narrow):
            groups[-1].append(b)
            right, narrow = max(right, b["box"][2]), min(narrow, b["w"])
        else:
            groups.append([b])
            right, narrow = b["box"][2], b["w"]
    return groups


def _unread_names_axis(s: AxisSearch, line: Line, bars: list[RectPart]) -> bool:
    """Names drawn as outlines that cannot be read, under the bars (slanted
    names come glyph by glyph): every group of bars with unread glyphs just
    under its foot, within its span, and no such glyphs elsewhere along the
    line, is a category at the group's middle, numbered #1, #2 ... (boxer
    22: LibreOffice's slanted species names, each an outline in a form of
    its own, under bars with no tick marks)."""
    page, axes = s.page, s.axes
    pos = line[2]
    blobs = [t for t in page.text_facts.nominal_labels if "text" not in t and t["bbox"][3] <= pos + 0.5 and
             pos - t["bbox"][3] <= _UNREAD_GAP_EMS * (t.get("size") or 1.0) and line[0] <= t["center"][0] <= line[1] + 2 * (t.get("size") or 1.0)]
    groups = _bar_groups(bars)
    if len(groups) < 2 or not blobs:
        return False
    pairs: list[tuple[float, Label]] = []
    used = set()
    for gr in groups:
        lo, hi = min(b["box"][0] for b in gr), max(b["box"][2] for b in gr)
        mine = [t for t in blobs if lo - _UNREAD_SIDE_EMS * (t.get("size") or 1.0) <= t["center"][0] <=
                hi + _UNREAD_SIDE_EMS * (t.get("size") or 1.0)]
        if not mine:
            return False
        used.update(id(t) for t in mine)
        near = min(mine, key=lambda t: pos - t["bbox"][3])
        pairs.append(((lo + hi) / 2, near))
    if len(used) < len(blobs):
        return False
    size = median(t.get("size") or 1.0 for _, t in pairs)
    g = label_tick_group(line, [c for c, _ in pairs], size, extended=True)
    g["label_pairs"] = pairs
    if len(pairs) == 2:
        g["two_known"] = True
    return axes_from_group(g, "x", line, [], axes, s.debug, page=page)
