"""Which numbers belong to a group of ticks: those on its side of the axis
line, beside a tick each, one scale's (axes.build)."""

from __future__ import annotations

import bisect
import re
from typing import TYPE_CHECKING

from ..geometry import (
    exact_sum,
    steps_between,
)
from ..model import (
    Axis,
    Line,
    LinearMap,
    Orient,
    Pt,
    ScaleTicks,
    Side,
    Text,
    TickGroup,
    label_box,
)
from ..parse import parse_number
from ..parts import map_boxes, parts_of
from ..scales import fit_axis
from ..text.label_pieces import (
    join_digits_at_ticks,
    join_label_pieces,
    split_labels_at_ticks,
)
from ..text.labels import (
    label_anchor,
)
from ..text.tick_labels import assign_labels
from .group_tools import (
    LABEL_REACH_EMS,
    SIDE_MIN,
    SPREAD_LEVEL_EMS,
    at_bar_ends,
    by_place,
    labels_in_use,
    on_bars,
)

if TYPE_CHECKING:
    from ..page import Page


_OUTER_LINE_SPANS = 4.0  # pdf-stress seed 20, 19e102a55037: a line over four times the ticks' span is an outer plot's (6.1)
_OUTER_TICKS_MIN = 8     # and the ticks eight or more (9; Energy-Efficient_GPU_AllocFreqMan-002's whiskers: 2 to 6)


def _line_between(g: TickGroup, orient: Orient, tx: Text, t_lo: float, t_hi: float, *, page: Page) -> bool:
    """Does a line across the ticks of a group with no axis line, spanning
    all of them, stand between their ends and a label?  Then the label is
    that line's: Energy-Efficient_GPU_AllocFreqMan-002's lower box plot has
    six whiskers of one extent, 25 pt above its foot, that took the
    1400MHz ... 1600MHz labels below the foot for an axis of their own.
    A line over four times as long is a grid line of a plot the group's
    own is set in (pdf-stress seed 20's 19e102a55037)."""
    b = tx.bbox
    near_lo, near_hi = (b[1], b[3]) if orient == "x" else (b[0], b[2])
    lines = by_place(orient, page.axis_facts.all_lines[0 if orient == "x" else 1], page)
    # (only the lines whose position lies in one of the two gaps: the
    # page's lines sorted by position once - 10 600 calls scanning every
    # line took 12 s over the slowest test files)
    for p_lo, p_hi in ((near_hi, g["lo"]), (g["hi"], near_lo)):
        for lo, hi, _pos in lines.between(p_lo, p_hi):
            if lo <= t_lo and hi >= t_hi and (
                    hi - lo <= _OUTER_LINE_SPANS * (t_hi - t_lo) or len(g["pos"]) < _OUTER_TICKS_MIN):
                return True
    return False


def labels_near(g: TickGroup, orient: Orient, line: Line | None, numeric: list[Text], axes: list[Axis],
                 outers: list[float], page: Page) -> list[Text]:
    """Only labels that can pair with these ticks: along the axis by the
    ticks, across it within reach of a tick end - the pairing allows 5
    label sizes - which spares a page of thousands of tick groups a scan
    of every label for each: ArianeWuerbach-Phd-219."""
    ka = 0 if orient == "x" else 1
    t_lo, t_hi = min(g["pos"]), max(g["pos"])
    o_lo, o_hi = min(outers), max(outers)
    near = [tx for tx in numeric
            if tx.bbox[ka + 2] >= t_lo - 2 * tx.size - 0.5 * (t_hi - t_lo) and
            tx.bbox[ka] <= t_hi + 2 * tx.size + 0.5 * (t_hi - t_lo) and
            tx.bbox[3 - ka] >= o_lo - LABEL_REACH_EMS * tx.size and
            tx.bbox[1 - ka] <= o_hi + LABEL_REACH_EMS * tx.size]
    if line is None:
        near = [tx for tx in near if not _line_between(g, orient, tx, t_lo, t_hi, page=page)]
    if near and line is not None:
        near = _not_behind_names(g, orient, line, near, page)
    if g["grid"]:
        # (grid lines reach labels at either end: not those a stronger
        # axis with no line of its own - a colour bar's - already reads:
        # 2602.04824v1-010's hidden grid at the heat map's row middles took
        # 1, 4 and 7 of the colour bar beyond its right end, not the row
        # names at its left)
        taken = labels_in_use([a for a in axes if not a["has_line"]], strong=True)
        near = [tx for tx in near if id(tx) not in taken]
        if near and orient == "x":
            near = _not_over_strip(g, near, page)
    # (a number within a heat map's block of tiles is a cell's value, no
    # tick label: 3030207.3030221-007's -9 and -3 printed in table (a)'s
    # cells, read with the rows of table (c) beside it as a scale)
    if near and (maps := map_boxes(page)):
        near = [tx for tx in near
                if not any(b[0] < tx.center[0] < b[2] and b[1] < tx.center[1] < b[3] for b in maps)]
    return near


_FOOT_WIDE_PT = 3.0  # as wide as the grid within 3 pt either side (0.0)
_FOOT_NEARER = 0.5   # its foot at half the distance or less (0.26)
_STRIP_ON_PT = 0.5   # a strip standing on the plot, its foot at the grid's top within 0.5 pt (d3249ff90088: 0.0)


def _not_over_strip(g: TickGroup, near: list[Text], page: Page) -> list[Text]:
    """The numbers less those over the strip on this grid's plot that stand
    nearer the foot of the plot above: that one's x labels (pdf-stress
    seed 13's d3249ff90088, two ggplot2 facets of free x scales, one over
    the other, whose grid lines stand at nearly the same places)."""
    top, x0, x1 = g["hi"], min(g["pos"]), max(g["pos"])
    # (nor those between the grid and a line as wide above, nearer it: the
    # plot above's foot - d073bc8968f2, twelve plots in two rows; not where
    # a scale breaks off: grid-line-axes)
    above = [t.bbox for t in near if t.bbox[1] > top]
    if above and not page.text_facts.break_marks:
        low, high = min(b[1] for b in above), max(b[3] for b in above)
        feet = [ln.pos for ln in page.axis_facts.all_lines[0] if ln.pos >= high and ln.lo <= x0 + _FOOT_WIDE_PT and x1 - _FOOT_WIDE_PT <= ln.hi and
                abs((ln.lo + ln.hi) - (x0 + x1)) <= _FOOT_WIDE_PT * 4]
        if feet and min(feet) - high < _FOOT_NEARER * (low - top):
            near = [t for t in near if not (t.bbox[1] > top and t.bbox[3] <= min(feet))]
    over = [b for bs in parts_of(page).light_rects.values() for b in bs if b[0] <= x0 and x1 <= b[2] and b[1] >= top - _STRIP_ON_PT]
    strips = [b for b in over if b[1] <= top + _STRIP_ON_PT]
    if not strips:
        return near
    strip = min(b[3] for b in strips)
    feet = [b[1] for b in over if b[1] > strip]
    if not feet:
        return near
    foot = min(feet)
    return [t for t in near if not (t.bbox[1] >= strip and t.bbox[3] <= foot and foot - t.bbox[3] < t.bbox[1] - strip)]


_NUMBERISH = re.compile(r"^[-+\u2212]?[\d.,]+%?$")
_BEHIND_NAMES_FRAC = 0.9   # names at nine tenths of the ticks or more stand between
_BEHIND_TICKS_MIN = 10     # of ten ticks or more
_BEHIND_FAR = 3.0          # the number three times as far off (94c84370e5ff: 50 pt against 5)


def _not_behind_names(g: TickGroup, orient: Orient, line: Line, near: list[Text], page: Page) -> list[Text]:
    """The numbers less those standing behind a row of names that labels
    the ticks: where words stand level with nine tenths of ten ticks or
    more, a third as far from the axis as a number or less and level with
    it, the number belongs to
    something beyond (the user's pdf-stress seed 18, 94c84370e5ff: base R's
    dumbbell chart of 25 named rows beside a table, the table's Mean column
    0.50 ... 4.25 50 pt off taken for a y scale over the names 5 pt off)."""
    ka = 0 if orient == "x" else 1          # along the axis
    kb = 1 - ka                             # across it
    if len(g["pos"]) < _BEHIND_TICKS_MIN:
        return near
    texts = page.text_facts.nominal_texts
    words = page.index.get("texts that are no numbers", texts, lambda: [
        w for w in texts if w.text.strip() and not _NUMBERISH.match(w.text.strip())])
    if not words:
        return near
    pos = line[2]
    named = [w for w in words if any(w.bbox[ka] <= p <= w.bbox[ka + 2] for p in g["pos"]) and
             abs(0.5 * (w.bbox[kb] + w.bbox[kb + 2]) - pos) <= LABEL_REACH_EMS * w.size]
    if len(named) < _BEHIND_NAMES_FRAC * len(g["pos"]):
        return near

    def behind(tx: Text) -> bool:
        d = abs(0.5 * (tx.bbox[kb] + tx.bbox[kb + 2]) - pos)
        return any(w.bbox[ka] < tx.bbox[ka + 2] and tx.bbox[ka] < w.bbox[ka + 2] and
                   _BEHIND_FAR * abs(0.5 * (w.bbox[kb] + w.bbox[kb + 2]) - pos) <= d and
                   (0.5 * (w.bbox[kb] + w.bbox[kb + 2]) - pos) * (0.5 * (tx.bbox[kb] + tx.bbox[kb + 2]) - pos) > 0
                   for w in named)
    return [tx for tx in near if not behind(tx)]


_SIDE_NEARER = 0.5     # labels on two sides of a grid: at half the other row's distance (pdf-stress seed 20, 0e1b18c17cc2: 0.3)


def _label_gap(pairs: ScaleTicks, orient: Orient, outer: float, by_edge: bool = False) -> float:
    """The mean distance of paired labels' middles from the side they stand
    at; `by_edge`, of their near edges."""
    k = 1 if orient == "x" else 0
    if by_edge:
        return exact_sum(max(0.0, tx.bbox[k] - outer, outer - tx.bbox[k + 2]) for tx in pairs.items) / len(pairs)
    return exact_sum(abs(tx.center[k] - outer) for tx in pairs.items) / len(pairs)


_SPREAD_OFF_EMS = 0.1     # and those of another scale: spread over 0.1 of it or more (0.135)


def label_spread(pairs: ScaleTicks, orient: Orient) -> float:
    """How much the labels' places off their ticks vary, in font sizes."""
    k = 0 if orient == "x" else 1
    off = [(t.center[k] - c) / t.size for (c, _), t in zip(pairs, pairs.items)]
    return max(off) - min(off)


_RUN_TOGETHER_RE = re.compile(r"-?\d+\.\d+(?:\.\d+)+$")   # pdf-stress seed 23, 63635d1fe515: two points or more, no space


_ODD_SIZE = 2.0         # CanariesintheCoalMine_Nov25-029: a number twice the size of the others or more (2.6)
_ODD_OF = 4             # beside four others or more (5)


def _of_one_size(pairs: ScaleTicks) -> ScaleTicks:
    """Paired labels less one alone twice as large as the others: the page's
    number, level with a panel's (CanariesintheCoalMine_Nov25-029's "29",
    turned, left of the last row of plots)."""
    sizes = [t.size for t in pairs.items]
    if len(sizes) <= _ODD_OF:
        return pairs
    k = max(range(len(sizes)), key=lambda i: sizes[i])
    if sizes[k] < _ODD_SIZE * max(z for i, z in enumerate(sizes) if i != k):
        return pairs
    keep = [i for i in range(len(sizes)) if i != k]
    return ScaleTicks([pairs[i] for i in keep], [pairs.angles[i] for i in keep], [pairs.items[i] for i in keep])


def paired_labels(g: TickGroup, orient: Orient, near: list[Text], outers: list[float], apos: float | None,
                   far: float, page: Page) -> tuple[ScaleTicks, float]:
    """(The labels paired with the ticks on the side where most pair, that
    side's place)."""
    best: tuple[ScaleTicks, float] | None = None
    # (and numbers with no space between, "0.2970.2980.299")
    rows = page.index.get("numbers run together", page.drawn.texts, lambda: [
        t for t in page.drawn.texts if label_box(t) and t.value is None and not t.rotated and _RUN_TOGETHER_RE.match(t.text.strip())])
    near = near + [t for t in split_labels_at_ticks(g["pos"], orient, rows) if t.value is not None] if rows else near
    for outer in outers:
        if apos is not None and abs(outer - apos) > 1e-9:
            sign = 1 if outer > apos else -1
        elif apos is not None:             # labels opposite the tick direction
            sign = -1 if far > apos else 1
        else:
            sign = 1 if outer == g["hi"] else -1
        pairs = _of_one_size(assign_labels(g["pos"], orient, outer, sign,
                                           split_labels_at_ticks(g["pos"], orient,
                                                                 join_digits_at_ticks(g["pos"], orient, join_label_pieces(near)))))
        # (on both sides of a grid: the row standing much nearer it - pdf-
        # stress seed 20's 0e1b18c17cc2, two rows of panels, the upper one's
        # eight numbers 6.3 pt over the lower one's grid, its own six 1.9 pt
        # under it)
        # (not where a scale breaks off, its last label beyond the break:
        # grid-line-axes)
        if best is not None and g["grid"] and min(len(pairs), len(best[0])) >= SIDE_MIN and not page.text_facts.break_marks:
            # (labels set on end, long and short: their near edges - pdf-
            # stress seed 13's f4efc7f2e4f0, "1990" 0.5 pt over the grid,
            # "0" of the panel below 2.0 pt under it)
            on_end = orient == "x" and any(t.rotated for t in (*pairs.items, *best[0].items))
            gap, other = _label_gap(pairs, orient, outer, on_end), _label_gap(best[0], orient, best[1], on_end)
            if min(gap, other) <= _SIDE_NEARER * max(gap, other):
                if gap < other:
                    best = (pairs, outer)
                continue
            # (as near on both sides: x labels stand under their plot -
            # pdf-stress seed 20's 1223eb910867, three numbers 2.9 pt over
            # the grid, those of the panel above, and two 2.4 pt under it)
            if orient == "x" and 2 * min(len(pairs), len(best[0])) >= max(len(pairs), len(best[0])):
                if outer < best[1]:
                    best = (pairs, outer)
                continue
            # (the row level with the lines, not one off them by different
            # amounts - the scale of the panel beside, its numbers paired
            # with this one's lines: pdf-stress seed 13's 5b2ca938d15d,
            # twelve panels each on a scale of its own at the right)
            spread, others = label_spread(pairs, orient), label_spread(best[0], orient)
            if min(spread, others) <= SPREAD_LEVEL_EMS and max(spread, others) >= _SPREAD_OFF_EMS:
                if spread < others:
                    best = (pairs, outer)
                continue
        if best is None or len(pairs) > len(best[0]):
            best = (pairs, outer)
    if best is None:
        raise ValueError("no side to look for labels on")       # (outers is never empty)
    return best


def values_inside(g: TickGroup, orient: Orient, line: Line | None, apos: float | None, far: float, outer: float,
                   tol: Pt, pairs: ScaleTicks, page: Page) -> tuple[ScaleTicks, TickGroup]:
    """No labels, and the names' side marked, when the numbers paired are
    bar values inside the plot and a name stands beyond the line at every
    tick."""
    if pairs and line is not None and apos is not None and not g["grid"] and abs(outer - apos) > 1e-9 and \
            not (g["lo"] + tol < apos < g["hi"] - tol) and abs(outer - far) <= 1e-9 and \
            _named_outside(g, orient, apos, far, page=page):
        # numbers beyond inward ticks, inside the plot, while a name stands
        # beyond the line at every tick: the numbers are the bars' values
        # written over them, the names the categories (issta21-004's
        # ranges "1-5", "6-10" ... under bars counted 1,564, 410 ...)
        return ScaleTicks([], [], []), {**g, "label_side": -1 if far > apos else 1}     # (names on that side only)
    if orient == "x" and pairs and (all(tx.rotated for tx in pairs.items) or on_bars(pairs.items, page=page)) and \
            line is not None and apos is not None and not g["grid"] and abs(outer - apos) <= 1e-9 and \
            abs(far - apos) > 1e-9 and not (g["lo"] + tol < apos < g["hi"] - tol) and \
            _named_outside(g, orient, apos, far, toward=[c for c, _ in pairs], page=page):
        # the same with outward ticks: turned numbers on the line's other
        # side, inside the plot, names beyond the ticks (s10664-022-10192-9-
        # 032's bar values "6", "7", "4" turned a quarter by the bars' feet,
        # slanted category names under each panel; upright numbers there
        # are a heat map's cells, 2610.03095v1-019, unless each stands on
        # a bar's top: SoftwareCostEstMetricsManualDefenseSystems-103's
        # "3", "5", "5" over its three short bars).  The names, found at
        # every numbered tick, may lie under a panel narrower than an axis
        # and be two: TI's and XD's panels, 19.5 to 28.4 pt wide
        return ScaleTicks([], [], []), {**g, "label_side": -1 if far < apos else 1, "small_multiple": True,
                                        "two_known": True}
    if orient == "y" and g["grid"] and pairs and at_bar_ends(pairs.items, page=page):
        # (values at the ends of lying bars, a grid line through each
        # group's middle: this panel's, or those of the panel at its left)
        return ScaleTicks([], [], []), g
    return pairs, g


_COLUMN_EDGE_PT = 1.0   # labels of one column: their ends level within 1 pt (2305.04309v2-013: 0.0)


def column_between(orient: Orient, pairs: ScaleTicks, numeric: list[Text]) -> bool:
    """Are there more numbers in the two labels' column between them than
    the two: the labels of two scales, each the end of its own (2305.
    04309v2-013's stacked panels, their x axis lines taken for the grid
    lines of one y scale from 18,000, the lower panel's foot, to 67,000,
    the upper's, with 22,000 ... 30,000 and nothing else between)?"""
    k = 1 if orient == "y" else 0           # along the axis
    (c0, _v0), (c1, _v1) = sorted(pairs, key=lambda p: p[0])
    ends = [t for t in numeric if any(abs(t.center[k] - c) <= 0.5 * t.size for c in (c0, c1))]
    if not ends:
        return False
    # (the column's end: right for a y axis's labels, the top for an x axis's)
    edge = 2 if orient == "y" else 3
    cols = {round(t.bbox[edge], 1) for t in ends}
    between = [t for t in numeric if t.value is not None and c0 + 0.5 * t.size < t.center[k] < c1 - 0.5 * t.size
               and any(abs(t.bbox[edge] - e) <= _COLUMN_EDGE_PT for e in cols)]
    return len(between) > len(pairs)


_MIRROR_ZERO_MIN = 3   # or three labels in all, the middle one 0 (Vul_management_Linux_distrib-024: 3)
_MIRROR_SIDE_MIN = 3   # a mirrored scale: three labels or more each side (ESEUR-382: 8)


def on_lines_between(g: TickGroup, pairs: ScaleTicks, numeric: list[Text], used: set[int]) -> bool:
    """Is a number between the two labels, in their column, as near level
    with one of the grid lines as they are, or no other axis's (2305.04309v2-
    013's bare columns)?"""
    a, b = pairs.items
    size = a.size
    off = max(abs(t.center[1] - c) for (c, _v), t in zip(pairs, pairs.items)) + SPREAD_LEVEL_EMS * size
    return any(pairs[0][0] < t.center[1] < pairs[1][0] and t is not a and t is not b and
               a.bbox[0] - size <= t.center[0] <= a.bbox[2] + size and
               (id(t) not in used or any(abs(t.center[1] - p) <= off for p in g["pos"])) for t in numeric)


def mirrored_scale(pairs: ScaleTicks, *, few: bool) -> ScaleTicks | None:
    """The labels of a mirrored scale with the side before the least value
    negated: positive labels that fall, in order along the axis, to a
    least value and then rise, three or more each side; else None.  Or the
    same values either side of a 0, one or more (`few`: up a y axis, no
    first labels of three panels in a row; Vul_management_Linux_
    distrib-024: 1000, 0, 1000, two distributions back to back)."""
    order = sorted(range(len(pairs)), key=lambda i: pairs[i][0])
    vals = [pairs[i][1] for i in order]
    middle = len(vals) // 2
    if few and len(vals) >= _MIRROR_ZERO_MIN and vals == vals[::-1] and vals[middle] == 0 and all(a < b for a, b in zip(vals[middle:], vals[middle + 1:])):
        return _negated(pairs, set(order[:middle]))
    if len(pairs) < 2 * _MIRROR_SIDE_MIN or any(v <= 0 for v in vals):
        return None
    k = min(range(len(vals)), key=lambda i: vals[i])
    # (the least value may be on either side of the middle: the lower of
    # the two around it starts the rising side)
    if k < _MIRROR_SIDE_MIN or len(vals) - k < _MIRROR_SIDE_MIN:
        return None
    if not all(a > b for a, b in zip(vals[:k], vals[1:k])) or not all(a < b for a, b in zip(vals[k:], vals[k + 1:])):
        return None
    return _negated(pairs, set(order[:k]))


def _negated(pairs: ScaleTicks, neg: set[int]) -> ScaleTicks:
    """The labels, those at `neg` with the sign turned."""
    out = ScaleTicks([(t, -v if i in neg else v) for i, (t, v) in enumerate(pairs)], pairs.angles, pairs.items)
    out.between = pairs.between
    return out


_APART_EMS = 0.5     # a digit up to half a size left of the rest of its number (BranchingProcesses-255: 0.34)
_APART_LEVEL_EMS = 0.1   # on one line within 0.1 of it
_APART_OFF = 0.02    # the number so made within 2% of the scale's


def first_digit_apart(m: LinearMap, pairs: ScaleTicks, numeric: list[Text]) -> ScaleTicks | None:
    """The labels with the one off the scale joined to the digit set a
    little left of it, when so it fits: BranchingProcesses-255's "150",
    its "1" 2.5 pt from "50", among 50, 100 and 200.  None otherwise."""
    out = list(pairs)
    for i, ((c, v), t) in enumerate(zip(pairs, pairs.items)):
        want = m["a"] * c + m["b"]
        if not isinstance(t, Text) or abs(want - v) <= _APART_OFF * max(abs(want), 1e-9):
            continue
        size = t.size
        for u in numeric:
            if u is t or u.rotated or not 0 <= t.bbox[0] - u.bbox[2] <= _APART_EMS * size or \
                    abs(u.bbox[1] - t.bbox[1]) > _APART_LEVEL_EMS * size:
                continue
            whole = parse_number(u.text.strip() + t.text.strip())
            if whole is not None and abs(whole - want) <= _APART_OFF * abs(want):
                out[i] = (c, whole)
                return ScaleTicks(out, pairs.angles, pairs.items)
    return None


_STRAY_REST_PT = 0.15    # the other labels' ticks on one line within 0.15 pt (2311.12139-014: 0.01)
_STRAY_STEPS = (0.05, 0.3)   # the end one off it by 0.05 to 0.3 of their step (0.13)
_STRAY_MIN = 4           # of four labels or more


def without_stray_end(pairs: ScaleTicks) -> LinearMap | None:
    """The scale of the other labels when one at an end is a little off
    the line all the others stand on exactly: a plot's side drawn short of
    its label's place (2311.12139-014's -80, 4.3 pt in, by which every bar
    read up to 1.4 too high).  None otherwise."""
    ps = sorted(pairs)
    if len(ps) < _STRAY_MIN:
        return None
    for end, rest in ((ps[0], ps[1:]), (ps[-1], ps[:-1])):
        (c0, v0), (c1, v1) = rest[0], rest[-1]
        if v0 == v1 or c0 == c1:
            continue
        a = (v1 - v0) / (c1 - c0)
        step = (c1 - c0) / (len(rest) - 1)
        off = abs(end[0] - (c0 + (end[1] - v0) / a))
        if _STRAY_STEPS[0] * step <= off <= _STRAY_STEPS[1] * step and \
                all(abs(c - (c0 + (v - v0) / a)) <= _STRAY_REST_PT for c, v in rest):
            m = fit_axis(rest)
            if m is not None and m["kind"] == "linear" and m["n"] == len(rest):
                return m
    return None


_SCALED_LABEL = re.compile(r"[-\u2212+]?\d+(?:\.(\d+))?\s*([kKMG])")   # "2.4k": decimals and the thousands they count
_SCALED_BY = {"k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9}


def scaled_unit(pairs: ScaleTicks) -> float | None:
    """The last digit's unit of labels all written in thousands, millions
    ... with as many decimals each ("6.4k": 100), or None."""
    units = set()
    for tx in pairs.items:
        mt = _SCALED_LABEL.fullmatch((tx.text or "").strip())
        if mt is None:
            return None
        units.add(_SCALED_BY[mt[2]] * 10.0 ** -len(mt[1] or ""))
    return units.pop() if len(units) == 1 else None


_NAMED_MIN = 3          # numbers inside inward ticks give way to names outside at
_NAMED_REACH_EMS = 2.0  # every one of 3 ticks or more, within 2 label sizes of the line
_NAMED_OVER_EMS = 0.5   # (a name may cross it by half a size)
_NAMED_EVERY_MIN = 4   # heat-matplotlib-ps-f984cf07894c: names at every fifth tick, four or more (6)
_NAMED_TOWARD_MIN = 2   # s10664-022-10192-9-032: numbers inside, names beyond outward ticks, at 2 or more


def _named_outside(g: TickGroup, orient: Orient, apos: float, far: float, *, toward: list[float] | None = None, page: Page) -> bool:
    """Whether every one of three or more ticks has a word that is no
    number beside the axis line on the side away from its ticks (within
    two label sizes of the line, pointing at the tick within half a
    spacing).  toward: the ticks numbered on the line's other side, two
    or more, each with such a word on the side of the ticks (the frame's
    corners, taken as ticks too, need none: s10664-022-10192-9-032's
    XD panels)."""
    pos = g["pos"] if toward is None else sorted(toward)
    if len(pos) < (_NAMED_MIN if toward is None else _NAMED_TOWARD_MIN):
        return False
    out = -1 if far > apos else 1
    return all(_named_at(pos, orient, apos, -out if toward is not None else out, page))


def every_few_named(pos: list[float], orient: Orient, apos: float, page: Page) -> tuple[list[float], Side]:
    """The ticks named when a name stands at every so many of them from
    end to end, the minor ones between as long as they are (pdf-stress's
    heat-matplotlib-ps-f984cf07894c, a name at every fifth), and the side
    of the line they stand on; else none."""
    sides: tuple[Side, ...] = (-1, 1) if len(pos) >= 2 * _NAMED_EVERY_MIN else ()
    for out in sides:
        at = [j for j, h in enumerate(_named_at(pos, orient, apos, out, page)) if h]
        steps = {b - a for a, b in zip(at, at[1:])}
        if len(at) >= _NAMED_EVERY_MIN and len(steps) == 1:
            step = next(iter(steps))
            if step > 1 and at[0] < step and len(pos) - 1 - at[-1] < step:
                return [pos[j] for j in at], out
    return [], 0


def _named_at(pos: list[float], orient: Orient, apos: float, out: int, page: Page) -> list[bool]:
    """Which ticks have a word that is no number beside the axis line, on
    the side `out` of it."""
    sp = min(steps_between(pos))
    if sp <= 0:
        return [False]
    k = 0 if orient == "x" else 1
    hit = [False] * len(pos)
    for tx in page.text_facts.nominal_texts:
        if tx.value is not None or not tx.text.strip():
            continue
        b = tx.bbox
        lo, hi = b[1 - k], b[3 - k]
        gap = (apos - hi) if out < 0 else (lo - apos)
        if not -_NAMED_OVER_EMS * tx.size <= gap <= _NAMED_REACH_EMS * tx.size:
            continue
        a = label_anchor(tx, orient, apos)
        i = bisect.bisect_left(pos, a)
        for j in (i - 1, i):
            if 0 <= j < len(pos) and abs(pos[j] - a) <= 0.5 * sp:
                hit[j] = True
    return hit
