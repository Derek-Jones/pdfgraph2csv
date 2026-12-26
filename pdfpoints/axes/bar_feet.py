"""Category x axes at the feet of bars: upright bar charts whose x axis
has no line (R's barplot() draws none, nor do many Excel charts), or a
line whose labels the other detectors could not read (two categories
only), the labels standing under the bars' feet.
"""

from __future__ import annotations

import bisect
import math
import sys
from typing import TYPE_CHECKING

from ..geometry import median, path_bbox
from ..model import (
    Axis,
    Label,
    LabelPairs,
    Line,
    NameLabel,
    RectPart,
    is_nominal,
    new_axis,
)
from ..parts import filled_rects
from .build import axes_from_group
from .categories import category_label_ticks_axis, number_category_ticks_axis
from .group_tools import (
    LINE_TOL_FRAC,
    axes_on,
    is_slanted,
    label_tick_group,
    zero_lines,
)
from .labelled import label_ticks_axis

if TYPE_CHECKING:
    from ..page import Page
    from . import AxisSearch

_FEET_PT = 0.75        # bars stand on the zero level within 0.75 pt
_FEET_MIN_PT = 0.1     # a bar taller than 0.1 pt
_FEET_BARS_MIN = 2     # two bars or more
_FEET_FOOT_FRAC = 0.1   # a panel's foot within a tenth of its height under the zero level (ggplot2's 5%: 8d045799b4a0, 0.045)
_FEET_WIDE_FRAC = 0.5  # a bar no wider than half the row of bars
_FEET_SPECK_FRAC = 0.1  # a bar a tenth as wide as the others or more (c08c2dff4945's frame corner: 0.01)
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
    # (a scale starting above 0: its bars stand on its foot - pdf-stress seed
    # 13's c08c2dff4945, gnuplot's 6.02x10^7 ... 6.18x10^7)
    for ya, y0 in ((a, a["lo"] if y < a["lo"] - _FEET_PT and a["map"].get("a", 0.0) > 0 else y) for a, y in zero_lines(axes)):
        span = ya["hi"] - ya["lo"]
        if not ya["lo"] - _FEET_PT <= y0 <= ya["hi"]:
            continue
        # (up to the next y axis, that of a panel beside: pdf-stress seed
        # 13's 4e055493f191, one bar in each panel of a row)
        end = min((b["pos"] for b in axes if b["orient"] == "y" and b["pos"] > ya["pos"] + _FEET_PT and
                   not is_nominal(b) and _labels_left(b) and abs(b["lo"] - ya["lo"]) <= _FEET_PT and
                   abs(b["hi"] - ya["hi"]) <= _FEET_PT), default=math.inf)
        bars = _bars_on([r for r in rects if r["cx"] < end], ya, y0, span)
        if len(bars) < _FEET_BARS_MIN:
            continue
        lo, hi = min(ya["pos"], bars[0]["box"][0]), _hanging_end(rects, bars, y0)
        hi = min(_flat_end(bars, hi, y0, page), end)
        line = Line(lo, hi, y0)
        _named_groups(axes, bars, y0, debug, page=page)
        if axes_on(axes, "x", line, max(1.0, LINE_TOL_FRAC * (hi - lo))) or any(
                a["orient"] == "x" and abs(a["pos"] - y0) <= _FEET_PT + max(1.0, LINE_TOL_FRAC * (hi - lo)) and
                a["lo"] <= bars[0]["cx"] and bars[-1]["cx"] <= a["hi"] for a in axes):
            continue
        # (nor where each bar stands over an x axis of its own panel, at the
        # panel's foot a little under the zero level: pdf-stress seed 21's
        # 8d045799b4a0, a row of ggplot2 facets of one bar each)
        if all(any(a["orient"] == "x" and a["lo"] <= b["cx"] <= a["hi"] and 0 <= y0 - a["pos"] <= _FEET_FOOT_FRAC * span
                   for a in axes) for b in bars):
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


def _labels_left(a: Axis) -> bool:
    """Do a y axis's labels stand left of it (its plot to its right)?"""
    return bool(a["labels"]) and all(tx.center[0] < a["pos"] for _, tx in a["labels"])


_HANG_WIDTH_FRAC = 0.1  # bars of one chart above and below 0: widths within 10% (pdf-stress seed 20, b5f9b31b82f1: 0)


def _hanging_end(rects: list[RectPart], bars: list[RectPart], y0: float) -> float:
    """The right end of the row of bars, with the bars of the same width
    that hang below the zero level y0 after the last standing on it: its
    values below 0 (pdf-stress seed 20's b5f9b31b82f1, asymptote: the last
    bar, "Gnu", at -16)."""
    w, hi = bars[-1]["w"], bars[-1]["box"][2]
    for r in sorted((r for r in rects if abs(r["box"][3] - y0) <= _FEET_PT and r["h"] > _FEET_MIN_PT and
                     abs(r["w"] - w) <= _HANG_WIDTH_FRAC * w), key=lambda r: r["box"][0]):
        if hi < r["box"][2] and r["box"][0] - hi <= _FEET_GAP_BARS * w:
            hi = r["box"][2]
    return hi


_FLAT_PT = 1e-3          # a bar of no height, drawn there and back: level within 0.001 pt
_FLAT_GAP_FRAC = 0.5     # each within half a bar's width of the last (Stated Preference Methods Using R-189: 0.2)


def _flat_end(bars: list[RectPart], hi: float, y0: float, page: Page) -> float:
    """The right end of the row of bars with the bars of no height after
    the last one, each a level line filled as wide as the bars (Stated
    Preference Methods Using R-189: base R's bars of 2, 3 and 4, none of
    them counted, their numbers standing under them)."""
    paths = page.drawn.paths
    flat = page.index.get("filled level lines", paths, lambda: [
        b for p in paths if p.fill and len(p.subpaths) == 1 and not p.subpaths[0].segs.has_curves() and
        (b := path_bbox(p))[3] - b[1] <= _FLAT_PT and b[2] > b[0]])
    w = bars[-1]["w"]
    for b in sorted(flat):
        if abs(b[1] - y0) <= _FEET_PT and abs(b[2] - b[0] - w) <= _HANG_WIDTH_FRAC * w and hi < b[2] and \
                0 <= b[0] - hi <= _FLAT_GAP_FRAC * w:
            hi = b[2]
    return hi


_PANEL_GREY = 0.9   # a panel's grey ground: every component over 0.9 (pdf-stress seed 21, 4d8767b227a3: ggplot2's 0.92)
_GREY_EVEN = 0.01   # and alike within 0.01
_GRID_LINE_PT = 1.0  # a grid line's outline: 1 pt high or less (4d8767b227a3: 0.2)
_GRID_LINE_LONG = 20.0  # and 20 times as long or more (250)
_WHITE_MIN = 0.99  # white: every component over 0.99


def _white_background(r: RectPart, ya: Axis) -> bool:
    """Is rectangle r white, or ggplot2's light grey, with no outline, its
    top at the top of y axis ya's line (within _FEET_PT)?  Then it is the
    plot's background."""
    rgb = r["path"].fill_rgb
    # (or a white grid line drawn as its outline: 4d8767b227a3's, across a
    # grey panel, 0.2 pt high)
    if rgb is not None and min(rgb) >= _WHITE_MIN and not r["path"].stroke and r["w"] >= _GRID_LINE_LONG * r["h"] and \
            r["h"] <= _GRID_LINE_PT:
        return True
    return rgb is not None and (min(rgb) >= _WHITE_MIN or min(rgb) >= _PANEL_GREY and max(rgb) - min(rgb) <= _GREY_EVEN) and not r["path"].stroke and \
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
    # (nor the frame's corner, a speck: pdf-stress seed 13's c08c2dff4945)
    least = _FEET_SPECK_FRAC * median(r["w"] for r in cands)
    cands = [r for r in cands if r["w"] >= least]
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
_FEET_CLEAR_FRAC = 0.05  # gaps over 0.05 of a bar's width, alike within as much, part bars, not groups (c08c2dff4945: 0.249)
_FEET_GROUPS_FRAC = 0.5  # bars in groups: over half the groups hold two bars or more


def _grouped(bars: list[RectPart]) -> bool:
    """Do the bars stand in groups of two or more side by side (each gap
    within a group under a quarter of a bar's width, the groups further
    apart; over half the groups of two or more)?"""
    groups = _bar_groups(bars)
    # (most groups: a bar of height 0 is not drawn - boxer 25's last two
    # groups hold one bar each)
    return len(groups) >= 2 and sum(len(g) >= 2 for g in groups) > _FEET_GROUPS_FRAC * len(groups)


_SKIPS_MIN = 3           # numbers under every second group or fewer: three or more (pdf-stress seed 18, 9d9240aa72c0: 13)
_SKIPS_ON_FRAC = 0.25    # each within a quarter of the groups' step of a group's middle (0.02)


def _named_groups(axes: list[Axis], bars: list[RectPart], y0: float, debug: bool, *, page: Page) -> None:
    """An x scale read from numbers alone, no ticks, under every k-th group
    of bars (k of 2 or more): the groups' names, those between left out for
    want of room (pdf-stress seed 18's 9d9240aa72c0: LibreOffice's 25 pairs
    of bars, 2005, 2007 ... 2029 under every second), as boxer 25's are."""
    if not _grouped(bars):
        return
    mids = [(min(b["box"][0] for b in g) + max(b["box"][2] for b in g)) / 2 for g in _bar_groups(bars) if len(g) >= 2]
    for i, a in enumerate(axes):
        if a["orient"] != "x" or not a.get("from_labels") or a["map"].get("kind") == "nominal" or \
                abs(a["pos"] - y0) > _FEET_PT or len(a["ticks"]) < _SKIPS_MIN:
            continue
        at = sorted(c for c, _ in a["ticks"])
        step = min((q - p for p, q in zip(mids, mids[1:])), default=0.0)
        if step <= 0 or (at[1] - at[0]) / step < 2 - _SKIPS_ON_FRAC or \
                any(min(abs(m - c) for m in mids) > _SKIPS_ON_FRAC * step for c in at):
            continue
        trial = axes[:i] + axes[i + 1:]
        if category_label_ticks_axis("x", Line(a["lo"], a["hi"], a["pos"]), trial, debug, page=page, numbers=True):
            axes[:] = trial
        return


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
    # (all one group, every gap alike and clear: bars side by side, 0.8 of
    # their places wide - pdf-stress seed 13's c08c2dff4945, gaps 0.249)
    gaps = [q["box"][0] - p["box"][2] for p, q in zip(bs, bs[1:])]
    if len(groups) == 1 and len(bs) > 2 and min(gaps) > _FEET_CLEAR_FRAC * narrow and \
            max(gaps) - min(gaps) <= _FEET_CLEAR_FRAC * narrow:
        return [[b] for b in bs]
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
    blobs = [t for t in page.text_facts.nominal_blobs if t.bbox[3] <= pos + 0.5 and
             pos - t.bbox[3] <= _UNREAD_GAP_EMS * t.size and line[0] <= t.center[0] <= line[1] + 2 * t.size]
    groups = _bar_groups(bars)
    if len(groups) < 2 or not blobs:
        return False
    pairs: list[tuple[float, Label]] = []
    used: set[int] = set()
    for gr in groups:
        lo, hi = min(b["box"][0] for b in gr), max(b["box"][2] for b in gr)
        mine = [t for t in blobs if lo - _UNREAD_SIDE_EMS * t.size <= t.center[0] <=
                hi + _UNREAD_SIDE_EMS * t.size]
        if not mine:
            return False
        used.update(id(t) for t in mine)
        near = min(mine, key=lambda t: pos - t.bbox[3])
        pairs.append(((lo + hi) / 2, near))
    if len(used) < len(blobs):
        return False
    size = median(t.size for _, t in pairs)
    g = label_tick_group(line, [c for c, _ in pairs], size, extended=True)
    g["label_pairs"] = pairs
    if len(pairs) == 2:
        g["two_known"] = True
    return axes_from_group(g, "x", line, [], axes, s.debug, page=page)


_HUNG_BARS_MIN = 5      # a row of five bars or more
_HUNG_WIDTH_FRAC = 0.1  # of one width within 10%
_HUNG_STEP_FRAC = 0.1   # evenly spaced within 10% of a step
_HUNG_NAME_EMS = 1.0    # each name's upper end within a font size of its bar's foot
_HUNG_END_EMS = 0.5     # (its right end within half a size of the foot's middle)


def detect_hung_name_axes(s: AxisSearch) -> None:
    """Category x axes of bars that stand on no common level, each named by
    a slanted label hung from its own foot (the user's ESEUR-382: bars
    centred on a mirrored scale, their feet at -38 ... -28, the benchmark
    names turned 45 degrees under each): five upright filled bars or more
    in a row, of one width, evenly spaced, the bars' feet not level, each
    with a slanted name whose upper end lies within a font size of the
    middle of its foot.  The axis runs at the lowest foot, a category at
    each bar's middle named by its label.  Not where an x axis runs there
    already."""
    rects = [r for r in filled_rects(s.page) if r["h"] > _FEET_MIN_PT and 0 < r["w"]]
    if len(rects) < _HUNG_BARS_MIN:
        return
    slanted = [t for t in s.texts if t.text.strip() and is_slanted(t, "x")]
    if len(slanted) < _HUNG_BARS_MIN:
        return
    # (each name and the bar whose foot it hangs from: the foot's middle
    # within half a size of the name's right end, level with its top)
    named: list[tuple[RectPart, Label]] = []
    for t in sorted(slanted, key=lambda t: t.bbox[2]):
        em = t.size
        hung = [r for r in rects if abs(r["cx"] - t.bbox[2]) <= _HUNG_END_EMS * em and
                abs(r["box"][1] - t.bbox[3]) <= _HUNG_NAME_EMS * em]
        if hung:
            named.append((min(hung, key=lambda r: abs(r["box"][1] - t.bbox[3])), t))
    # (the longest run of named bars of one width, evenly spaced)
    run: list[tuple[RectPart, Label]] = []
    best: list[tuple[RectPart, Label]] = []
    for item in named:
        r = item[0]
        if run and (abs(r["w"] - run[0][0]["w"]) > _HUNG_WIDTH_FRAC * run[0][0]["w"] or
                    (len(run) >= 2 and abs((r["cx"] - run[-1][0]["cx"]) - (run[1][0]["cx"] - run[0][0]["cx"])) >
                     _HUNG_STEP_FRAC * (run[1][0]["cx"] - run[0][0]["cx"]))):
            run = []
        run.append(item)
        if len(run) > len(best):
            best = list(run)
    if len(best) < _HUNG_BARS_MIN:
        return
    ys = [r["box"][1] for r, _t in best]
    if max(ys) - min(ys) <= _FEET_PT:
        return                       # (level feet: bar_feet's)
    pos = min(ys)
    lo, hi = best[0][0]["box"][0], best[-1][0]["box"][2]
    if any(a["orient"] == "x" and abs(a["pos"] - pos) <= 2 * _FEET_PT and a["lo"] < hi and a["hi"] > lo for a in s.axes):
        return
    labelled: list[NameLabel] = [((r["cx"], (t.text or "").strip()), t) for r, t in best]
    s.axes.append(new_axis({"orient": "x", "pos": pos, "lo": lo, "hi": hi, "has_line": False,
                            "tick_len": 0.0, "tick_unc": 0.0, "label_ticks": True,
                            "made_by": "hung_names", "ticks": LabelPairs.of(labelled), "labels": labelled,
                            "tick_pos": [r["cx"] for r, _t in best],
                            "map": {"kind": "nominal", "ticks": [(r["cx"], (t.text or "").strip()) for r, t in best],
                                    "a": 0.0, "b": 0.0, "n": len(best), "resid": 0.0, "range": 1.0}}))
    if s.debug:
        print(f"[debug] hung-name axis: {len(best)} bars, names {[t.text for _r, t in best[:4]]} ...", file=sys.stderr)
