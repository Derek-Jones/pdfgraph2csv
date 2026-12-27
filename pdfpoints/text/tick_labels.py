"""Numeric tick labels paired with their ticks: each tick with the label just
beyond it (centred on it, or justified to it when turned), and labels set
between the ticks that part categories.
"""

from __future__ import annotations

import bisect
import math
from typing import cast

from ..geometry import exact_sum, median
from ..model import (
    Label,
    Orient,
    Pt,
    ScaleTicks,
    Text,
    centres_of,
)

SLANT_DEG = 15     # turned labels within 15 degrees of upright
SIDEWAYS_DEG = 75  # sideways labels: within 75 degrees of vertical
_ENDS_TURN_DEG = 1.0  # x labels paired by their ends: all turned by 1 degree or more
ANCHOR_UP = 0.35   # a turned label's anchor: 0.35 of its size up from its end (3485513-020)


def assign_labels(ticks: list[float], orient: Orient, outer: float, sign: int, numeric: list[Text]) -> ScaleTicks:
    """Pair each tick with the numeric label just beyond it (on the `sign`
    side of `outer`, centred on the tick).  Each label and each tick is used
    once, best matches first.  Returns a ScaleTicks list of (tick, value).

    A y label turned along the axis may end at its tick instead
    (Seongmin-PhD-044: ggplot's turned y labels, justified to the tick),
    and so may x labels all slanted (1 to 75 degrees):
    pairing by either end is used only when it pairs two or more labels
    more than centring does (an end may lie near the next tick)."""
    centred = _assign_labels(ticks, orient, outer, sign, numeric, by_ends=False)
    between = _between_ticks(ticks, orient, outer, sign, numeric, centred)
    if between is not None:
        # (unless the labels are oblique and their middles stand exactly on
        # ticks, nearer than the ends they point with to the midpoints:
        # centred labels over minor grid lines - pdf-stress seed 20's
        # 0e1b18c17cc2, 0.065 pt against 0.16, grid lines 0.65 pt apart)
        if orient == "x" and all(_points_at(tx, outer) is not None for tx in between.items):
            mid = _assign_labels(ticks, orient, outer, sign, numeric, by_ends=False, centred_oblique=True)
            # (or as near and one more of them, its lower row's years; or all
            # off by one amount, the ends not: 1223eb910867's 0, 25, 50)
            off = _offset(mid, centred=True, outer=outer)
            # (or not quite on them, the page's coordinates rounded to 0.2 pt,
            # but far nearer: boxes-nbox-matplotlib-cairo-bc86, pdf-stress)
            if len(mid) >= len(between) and off <= max(_MID_EXACT_PT, _MID_FAR_NEARER * _offset(between, centred=False, outer=outer)) and \
                    (len(mid) > len(between) or off <= _MID_NEARER * _offset(between, centred=False, outer=outer) or
                     _spread(mid, True, outer) <= _MID_EVEN * _spread(between, False, outer)):
                return mid
        return between
    if len(centred) < len(ticks):
        # (labels reaching over the tick ends: reportlab places them by
        # Helvetica's widths, an SVG renderer draws them in a wider font -
        # the user's reportlab-svg-libreoffice-sigdigits page 4, its y
        # labels up to 5.5 pt into the ticks and over the axis line)
        loose = _assign_labels(ticks, orient, outer, sign, numeric, by_ends=False, loose=True)
        if len(loose) >= len(centred) + 2:
            centred = loose
    # (x labels by their ends only when slanted - make-test-pdfs.sh's
    # thr-axes.group_tools._SLANT_MIN_DEG, labels turned 4.5 to 5.5 degrees ending at
    # their ticks; upright or quarter-turned years between the ticks stay
    # centred: 2518106-005, ssrn-305481-031)
    turned = numeric if orient == "y" else \
        [t for t in numeric if _ENDS_TURN_DEG <= abs((t.angle + 90) % 180 - 90) <= SIDEWAYS_DEG]
    if not turned:
        return centred
    ends = _assign_labels(ticks, orient, outer, sign, turned, by_ends=True)
    best = ends if len(ends) >= len(centred) + 2 else centred
    if orient == "x" and len(best) < len(ticks):
        # oblique labels offset from their ticks by one amount, all alike:
        # paired at that offset (Gold_1-s2.0-S016764232400131X-main-031's
        # labels turned 60 degrees, their ends 4.2 pt past their ticks, the
        # ticks 3.8 pt apart where crowded - each end nearer the next tick)
        shift = _common_offset(ticks, outer, numeric)
        if shift is not None:
            shifted = _assign_labels(ticks, orient, outer, sign, numeric, by_ends=False, shift=shift, tol=_SHIFT_TOL_PT)
            if len(shifted) >= len(best) + 2:
                return shifted
    if orient == "x" and any(_oblique_ref(t, outer) is not None for t in numeric):
        # oblique labels centred on their ticks (matplotlib's rotation=
        # with its default centring): paired by their middles when that
        # pairs as many and lies nearer its ticks than their ends do - the
        # ends of "Jan 2020" ... turned 25 degrees lay half a step past
        # their ticks, each label taken for the next month (pdf-stress
        # seed 6 bundle, 99b6a9d72b73; half of its slanted cases failed)
        # (also where their ends pair none: 3 pt labels turned 45 degrees,
        # ends 5.5 pt past their ticks - a17585a586c8, drawn here)
        mid = _assign_labels(ticks, orient, outer, sign, numeric, by_ends=False, centred_oblique=True)
        if len(mid) >= max(_MID_MIN, len(best)) and _offset(mid, centred=True, outer=outer) < _MID_NEARER * _offset(best, centred=False, outer=outer):
            return mid
        # (or, among minor ticks as close as the names are off, two labels
        # with their middles exactly on ticks, or one more than their ends
        # pair: pdf-stress seed 20's 1223eb910867, panels 23 pt wide)
        if len(mid) >= max(_MID_FEW, len(best)) and _offset(mid, centred=True, outer=outer) <= _MID_EXACT_PT and (
                len(mid) > len(best) or _offset(mid, centred=True, outer=outer) < _MID_NEARER * _offset(best, centred=False, outer=outer)):
            return mid
    return best


_MID_MIN = 3          # oblique labels paired by their middles: 3 pairs or more
_MID_FEW = 2          # two, when exactly on their ticks: within 0.15 pt (pdf-stress seed 20, 1223eb910867: 0.1)
_MID_EXACT_PT = 0.15
_MID_FAR_NEARER = 0.2  # boxes-nbox-matplotlib-cairo-bc86: or a fifth as far as their ends (0.15 of 1.25 pt)
_MID_NEARER = 0.5     # their middles under half as far from their ticks as their ends (median)


_MID_EVEN = 0.1       # their middles' offsets within a tenth of the range of their ends' (1223eb910867: 0.01 of 0.54 pt)


def _spread(st: ScaleTicks, centred: bool, outer: float) -> float:
    """The range of the distances _offset takes the median of, signed."""
    ds = []
    for (t, _v), tx in zip(st, st.items):
        ref = None if centred else _points_at(tx, outer)
        ds.append((tx.center[0] if ref is None else ref) - t)
    return max(ds) - min(ds) if ds else 0.0


def _offset(st: ScaleTicks, centred: bool, outer: float) -> float:
    """The median distance along the axis from each tick to its label's
    middle (`centred`) or the end it points with (oblique labels)."""
    ds = []
    for (t, _v), tx in zip(st, st.items):
        ref = None if centred else _points_at(tx, outer)
        ds.append(abs((tx.center[0] if ref is None else ref) - t))
    ds.sort()
    return ds[len(ds) // 2] if ds else math.inf


_SHIFT_TOL_PT = 0.5     # labels at one offset from their ticks: within 0.5 pt of it
_SHIFT_MIN = 3          # three labels or more at it


def _points_at(tx: Label, outer: float) -> float | None:
    """Where a slanted x label points along the axis: an outlined word's
    glyph nearest the axis, else the middle of its end nearer it
    (_oblique_ref, moved up 0.35 of its size); None if it is not slanted."""
    if tx.rotated and centres_of(tx):
        return min(centres_of(tx), key=lambda c: abs(c[1] - outer))[0]
    ref = _oblique_ref(cast(Text, tx), outer)    # (an unread word's box ends as its baseline's)
    up = tx.up
    if ref is not None and isinstance(up, tuple) and (up[0] or up[1]):
        # (the middle of its end, as labels.label_anchor)
        ref += up[0] / math.hypot(up[0], up[1]) * ANCHOR_UP * tx.size
    return ref


def _oblique_ref(tx: Text, outer: float) -> float | None:
    """Where an oblique x label points along the axis: the end of its
    baseline nearer the axis (None: not oblique)."""
    ang = abs(tx.angle) % 180
    if not tx.rotated or abs(ang - 90) <= SLANT_DEG:
        return None
    p0, p1 = tx.p0, tx.p1
    return (p1 if abs(p1[1] - outer) < abs(p0[1] - outer) else p0)[0]


def _common_offset(ticks: list[float], outer: float, numeric: list[Text]) -> float | None:
    """The offset from their ticks that most oblique x labels share (each
    label's offsets to the ticks within 1.5 font sizes; the offset most
    agree on within 0.5 pt, three labels or more), or None
    (Gold_1-s2.0-S016764232400131X-main-031: 4.2 pt)."""
    offs: list[tuple[float, int]] = []
    for j, tx in enumerate(numeric):
        ref = _oblique_ref(tx, outer)
        if ref is None or tx.value is None:
            continue
        reach = _PAIR_FAR_EMS * tx.size
        lo = bisect.bisect_left(ticks, ref - reach)
        offs.extend((ref - ticks[i], j) for i in range(lo, bisect.bisect_right(ticks, ref + reach)))
    best: tuple[int, float] | None = None
    for d, _j in offs:
        n = len({j for e, j in offs if abs(e - d) <= _SHIFT_TOL_PT})
        if n >= _SHIFT_MIN and (best is None or n > best[0] or (n == best[0] and abs(d) < abs(best[1]))):
            best = (n, d)
    if best is None:
        return None
    near = [e for e, _j in offs if abs(e - best[1]) <= _SHIFT_TOL_PT]
    return exact_sum(near) / len(near)


_BETWEEN_MIN = 3        # labels between ticks: three or more
_BETWEEN_NEARER = 0.5   # their mean offset from the midpoints under half that from the ticks
_BETWEEN_SPARSE = 2     # slanted labels as many at the ticks: on every other one at most (Ernkvist_PhD-090)


def _between_ticks(ticks: list[float], orient: Orient, outer: float, sign: int, numeric: list[Text], centred: ScaleTicks) -> ScaleTicks | None:
    """Labels centred between the ticks, as Excel sets them when the ticks
    separate the categories (418878main_FSWC_Final_Report-031: years
    1968, 1970 ... each centred in its year's slot, half a slot past the
    tick before it): paired with the ticks' midpoints when pairing at the
    ticks pairs three or more but leaves some out, the midpoints pair more,
    and their mean offset is under half that from the ticks.  The pairs are marked .between with the
    value of one slot (the labels' values over the slots between them);
    None when the labels are at the ticks."""
    if len(ticks) < 3 or not all(a < b for a, b in zip(ticks, ticks[1:])):
        return None
    mids = [0.5 * (a + b) for a, b in zip(ticks, ticks[1:])]
    halves = _assign_labels(mids, orient, outer, sign, numeric, by_ends=False)
    # (more labels than at the ticks: 19 years against 12 - labels that
    # pair as well at the ticks are at the ticks, swed-bank's and
    # 2407.03385v3's category numbers)
    # (slanted labels pairing as many either way, at most every other tick
    # labelled: where they point decides, below - Ernkvist_PhD-090's years
    # turned 45 degrees, each centred in its year, all 13 also paired with
    # the tick after it, 32 ticks; 2407.03385v3's four numbers under five
    # ticks stay categories)
    oblique = orient == "x" and _BETWEEN_SPARSE * len(halves) <= len(ticks) and \
        all(_points_at(tx, outer) is not None for tx in halves.items)
    if len(halves) < _BETWEEN_MIN or len(halves) < len(centred) or (len(halves) == len(centred) and not oblique):
        return None
    # (and only labels already made a scale at the ticks, leaving some out:
    # fewer go on to be read as categories midway between the ticks,
    # nominal_axis - 2014_JPL-State_of_SW_Jun-29-031's years)
    if len(centred) < _BETWEEN_MIN:
        return None
    k = 0 if orient == "x" else 1

    def off(pairs: ScaleTicks) -> float:
        total = 0.0
        for (t, _), tx in zip(pairs, pairs.items):
            at = _points_at(tx, outer) if oblique else None
            total += abs((tx.center[k] if at is None else at) - t)
        return total / len(pairs)
    if centred and off(halves) >= _BETWEEN_NEARER * off(centred):
        return None
    # (the value of one slot: the labels' values over the slots between
    # them - the ticks are drawn on whole points, 7.26 or 7.86 pt apart)
    i0, i1 = mids.index(halves[0][0]), mids.index(halves[-1][0])
    if i1 == i0 or not all(isinstance(v, (int, float)) for _, v in halves):
        return None
    halves.between = (halves[-1][1] - halves[0][1]) / (i1 - i0)
    return halves


_PAIR_REACH_EMS = 0.8   # a label within 0.8 font sizes along
_PAIR_ENDS_EMS = 0.3    # a turned label's ends within 0.3 of a font size
_PAIR_FAR_EMS = 1.5     # 1.5 font sizes for turned labels
_PAIR_BEFORE_EMS = 0.5  # a label from half a font size inside
_PAIR_LOOSE_EMS = 1.0   # (a font size when that pairs more: assign_labels, its middle still outside)
_PAIR_AFTER_EMS = 5     # to 5 font sizes outside its axis
# (or to 18 pt: R sets ticks and labels by margin lines whatever the font
# size - pdf-stress bundle of 2026-12-17, seed 16, 4c450e81b3ef: base R at
# 3 pt, the x labels 16.6 pt beyond the tick ends, 5.5 sizes)
_PAIR_AFTER_PT = 18.0   # or to 18 pt outside it (seed 16's 4c450e81b3ef: base R at 3 pt, 16.6 pt)
_PAIR_LIMIT = 0.5       # at most half a spacing from its tick
_PAIR_GAP_COST = 0.2    # cost of a label's distance from the axis
_ROW_MIN = 2            # upright x labels in a row: two or more others
_ROW_OFF_EMS = 2.5      # a label beyond their row by over 2.5 of their sizes is none of theirs (plus-symbols-log-axes)


def _off_row_dropped(trip: list[tuple[float, float, Text]], outer: float, sign: int) -> list[tuple[float, float, Text]]:
    """Upright x labels without a label left far beyond the row the others
    form (its distance from the axis over 2.5 label sizes past theirs):
    plus-symbols-log-axes's panel numbers 42 and 26, below the axis title
    of the panel above, taken for the 1000 that R left unprinted."""
    if len(trip) <= _ROW_MIN or any(tx.rotated for _t, _v, tx in trip):
        return trip
    def gap(tx: Text) -> float:
        return (outer - tx.bbox[3]) if sign < 0 else (tx.bbox[1] - outer)
    gaps = sorted(gap(tx) for _t, _v, tx in trip)
    sizes = sorted(tx.size for _t, _v, tx in trip)
    row, size = gaps[len(gaps) // 2], sizes[len(sizes) // 2]
    kept = [p for p in trip if gap(p[2]) - row <= _ROW_OFF_EMS * size]
    return kept if len(kept) > _ROW_MIN else trip


_STEP_NONE_FRAC = 0.015  # under 0.015 of the median step (0.01; MollickMooresLawIEEE-009: ticks drawn twice, 0.024 apart)
_STEPS_EVEN = 0.02       # even within 2% (0.000)
_STEPS_MIN = 4           # of four steps or more (6)


def _assign_labels(ticks: list[float], orient: Orient, outer: float, sign: int, numeric: list[Text], by_ends: bool,
                   loose: bool = False, shift: float = 0.0, tol: Pt | None = None,
                   centred_oblique: bool = False) -> ScaleTicks:
    steps = [b - a for a, b in zip(ticks, ticks[1:])]
    # (less a step next to nothing: a grid line beside the plot's side -
    # pdf-stress seed 13's 807e4c18604d, "100" 0.35 pt under the top of a
    # plot of steps of 35)
    # (of two steps, one next to nothing beside the other: 7830718436d1's
    # ticks 0, 2 and 1990.5, 0.2 and 113 pt)
    least = _STEP_NONE_FRAC * median(steps) if len(steps) >= _STEPS_MIN else _STEP_NONE_FRAC * max(steps, default=0.0)
    # (nor the bits between an even row of grid lines and the plot's sides:
    # d073bc8968f2's 5.6 pt beside steps of 18.6)
    inner = steps[1:-1]
    if len(inner) >= _STEPS_MIN and max(inner) - min(inner) <= _STEPS_EVEN * max(inner) and max(steps[0], steps[-1]) < min(inner):
        steps = inner
    spacing = min((d for d in steps if d >= least), default=0) or 1e9
    ordered = all(a <= b for a, b in zip(ticks, ticks[1:]))
    cands = []
    for j, tx in enumerate(numeric):
        size = tx.size
        x0, y0, x1, y1 = tx.bbox
        cx, cy = tx.center
        # ref: the label's position along the axis; gap: its distance
        # beyond the tick ends; ptol: how far off-centre it may be
        refs = None
        if orient == "y":           # tick is horizontal, labels left/right
            ref = cy
            gap = (outer - x1) if sign < 0 else (x0 - outer)
            ptol = _PAIR_REACH_EMS * size
            ang = abs(tx.angle) % 180
            if by_ends and tx.rotated and abs(ang - 90) <= SLANT_DEG:
                # (either end may point at the tick, at a small cost)
                refs = [(cy, 0.0), (y0, _PAIR_ENDS_EMS * size), (y1, _PAIR_ENDS_EMS * size)]
        else:                       # tick is vertical, labels below/above
            ang = abs(tx.angle) % 180
            if tx.rotated and abs(ang - 90) > SLANT_DEG and not centred_oblique:
                # oblique labels point at their tick with the end
                # nearest to the axis
                p0, p1 = tx.p0, tx.p1
                anc = p1 if abs(p1[1] - outer) < abs(p0[1] - outer) else p0
                ref = anc[0] - shift
                ptol = _PAIR_FAR_EMS * size if tol is None else tol
            else:
                ref = cx
                ptol = _PAIR_REACH_EMS * size
                if by_ends:
                    # (either end may point at the tick: labels turned a
                    # little, right end at the tick - make-test-pdfs.sh's
                    # thr-axes.group_tools._SLANT_MIN_DEG, 4.5 to 5.5 degrees)
                    refs = [(cx, 0.0), (x0, _PAIR_ENDS_EMS * size), (x1, _PAIR_ENDS_EMS * size)]
            gap = (outer - y1) if sign < 0 else (y0 - outer)
        if gap < -(_PAIR_LOOSE_EMS if loose else _PAIR_BEFORE_EMS) * size or gap > max(_PAIR_AFTER_EMS * size, _PAIR_AFTER_PT):
            continue                          # on the wrong side, or too far
        if loose and ((cx if orient == "y" else cy) - outer) * sign <= 0:
            continue                          # (its middle on the label side)
        lim = min(ptol, _PAIR_LIMIT * spacing + 1e-9)
        for at, cost in refs or [(ref, 0.0)]:
            # the ticks it may be centred on (by bisection: rows of ticks
            # can be long and labels many)
            if ordered:
                near = range(bisect.bisect_left(ticks, at - lim),
                             bisect.bisect_right(ticks, at + lim))
            else:
                near = range(len(ticks))
            for i in near:
                dperp = abs(at - ticks[i])
                if dperp > lim:
                    continue                  # not centred on this tick
                cands.append((dperp + cost + _PAIR_GAP_COST * max(gap, 0), i, j))
    # greedy matching: the best centred, closest pairs first
    cands.sort()
    used_t, used_x, trip = set(), set(), []
    for _, i, j in cands:
        v = numeric[j].value
        if i in used_t or j in used_x or v is None:
            continue
        used_t.add(i)
        used_x.add(j)
        trip.append((ticks[i], v, numeric[j]))
    trip.sort(key=lambda t: t[0])
    if orient == "x":
        trip = _off_row_dropped(trip, outer, sign)
    return ScaleTicks([(t, v) for t, v, _ in trip], [tx.angle for _, _, tx in trip],
                      [tx for _, _, tx in trip])
