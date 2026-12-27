"""Log scales told by their ticks' spacing: too few labels, or labels that
fit a straight line as well (axes.build)."""

from __future__ import annotations

import bisect
import math
import re

from ..geometry import (
    exact_sum,
)
from ..model import (
    AxisMap,
    LogMap,
    Orient,
    ScaleTicks,
    Text,
)
from .group_tools import (
    TICK_SAME_PT,
)

POWER_LABEL = re.compile(r"^10\^[-\u2212]?\d+$")  # a label written as a power of ten marks a log axis
_PATTERN_TICKS = 3       # a log axis by its ticks: 3 unlabelled ticks or more
_PATTERN_HIT_FRAC = 0.8  # 80% of the ticks at d x 10^n
_PATTERN_HIT = 0.01      # (within 1% of the value)
_PATTERN_UNEVEN = 0.1    # their gaps varying by more than 10% (a linear axis's ticks are even)
_PATTERN_END_PT = 0.5    # ticks within 0.5 pt of the axis's ends are its frame's corners


def log_by_tick_pattern(m: AxisMap, pairs: ScaleTicks, pos: list[float], lo: float, hi: float) -> LogMap | None:
    """A linear fit to two labels whose other ticks are uneven and fall, on
    a log scale through the two labels, on the values d x 10^n (d = 1 ...
    9): a log axis spanning about one decade, labelled at one decade and
    one minor tick (matplotlib's "6 x 10^-1" and "10^0": the odds-ratio
    axis of a forest plot), along an axis line (the strokes of markers fall
    on the pattern by chance).  80% of three or more unlabelled ticks must hit
    (within 1%), and the gaps between ticks vary by more than 10%.  The log
    map counts the ticks that hit as fitted, so the axis is kept."""
    if m["kind"] != "linear" or len(pairs) < 2:
        return None
    nums = sorted((float(v), c) for c, v in pairs if v > 0)
    if len(nums) != len(pairs):
        return None
    (v1, c1), (v2, c2) = nums[0], nums[-1]
    if c1 == c2 or v1 == v2:
        return None
    at = [c for _, c in nums]
    ticks = sorted(pos)
    free = [t for t in ticks if all(abs(t - c) > TICK_SAME_PT for c in at) and
            lo + _PATTERN_END_PT < t < hi - _PATTERN_END_PT]
    if len(free) < _PATTERN_TICKS:
        return None
    gaps = [b - x for x, b in zip(ticks, ticks[1:]) if b - x > TICK_SAME_PT]
    if not gaps:
        return None
    mean = exact_sum(gaps) / len(gaps)
    if math.sqrt(exact_sum((g - mean) ** 2 for g in gaps) / len(gaps)) <= _PATTERN_UNEVEN * mean:
        return None
    la = (math.log10(v2) - math.log10(v1)) / (c2 - c1)
    lb = math.log10(v1) - la * c1

    def nice(t: float) -> bool:
        v = 10.0 ** (la * t + lb)
        d = v / 10.0 ** math.floor(math.log10(v) + 1e-12)
        return bool(abs(d - round(d)) <= _PATTERN_HIT * d and 1 <= round(d) <= 10)
    hits = sum(1 for t in free if nice(t))
    if hits < _PATTERN_TICKS or hits < _PATTERN_HIT_FRAC * len(free):
        return None
    return {"kind": "log", "a": la, "b": lb, "n": len(nums) + hits, "resid": 0.0,
            "range": math.log10(v2) - math.log10(v1)}


_DECADE_LABELS = 3        # and 3 powers of ten
_DECADE_BIN_PT = 0.05     # the decade: the commonest distance between two ticks, to 0.05 pt
_DECADE_HIT_PT = 0.3      # ticks on d x 10^n within 0.3 pt
_DECADE_HIT_FRAC = 0.8    # 80% of them
_DECADE_LABEL_FRAC = 0.25  # each power of ten within a quarter decade of its decade


def log_by_decades(pos: list[float], pairs: ScaleTicks, near: list[Text], orient: Orient,
                    lo: float, hi: float) -> tuple[LogMap, ScaleTicks] | None:
    """A log axis whose powers of ten are set off their decades, its ticks
    all minor ones (Fuchs_PhD-062: matplotlib 2.1's turned labels 0.01 ...
    10, their top ends 4.1 pt above the decades, their middles up to 8 pt
    off, nearer the 9 x 10^n ticks than any decade, which have no tick but
    a grid line): with only two labels fitted to the ticks, the labels in
    their column (within half a font size across of those two), three or
    more, all powers of ten; the decade, the commonest distance between two
    ticks (to 0.05 pt; within half to one and a half times the labels'
    spacing per decade); the ticks on d x 10^n for one phase (80% of them,
    within 0.3 pt); each label on the decade of its power, the decades
    shifted as a whole to put them nearest (each within a quarter decade).
    The log map and the labels on their decades, or None."""
    k = 0 if orient == "x" else 1
    angles = list(pairs.angles)
    col = [tx.center[1 - k] for tx in pairs.items]
    cmid = exact_sum(col) / len(col)
    labs: list[tuple[float, float, Text]] = []
    for tx in near:
        v = tx.value
        if v is None or v <= 0 or abs(tx.center[1 - k] - cmid) > 0.5 * tx.size:
            continue
        e = math.log10(v)
        if abs(e - round(e)) > 1e-9 or not lo - 0.5 * (hi - lo) <= tx.center[k] <= hi + 0.5 * (hi - lo):
            continue
        labs.append((float(round(e)), tx.center[k], tx))
    if len(labs) < _DECADE_LABELS or len({e for e, _, _ in labs}) != len(labs):
        return None
    labs.sort()
    d0 = (labs[-1][1] - labs[0][1]) / (labs[-1][0] - labs[0][0])
    if d0 <= 0:
        return None
    ticks = sorted(pos)
    bins: dict[int, list[float]] = {}
    for i, a in enumerate(ticks):
        for b in ticks[i + 1:]:
            if 0.5 * d0 <= b - a <= 1.5 * d0:
                bins.setdefault(round((b - a) / _DECADE_BIN_PT), []).append(b - a)
    if not bins:
        return None
    top = max(bins.values(), key=len)
    dec = exact_sum(top) / len(top)
    steps = [dec * math.log10(d) for d in range(1, 10)]

    # (each tick's place in its decade: the ticks at one step are a run of
    # them - ESEUR-161's 450 ticks, 4000 phases tried)
    places = sorted(t % dec for t in ticks)
    apart = min(b - a for a, b in zip(steps, [*steps[1:], dec])) > 2 * _DECADE_HIT_PT

    def hits(phi: float, more_than: int) -> int:
        """The ticks on the decades from phi on, or -1 once they can't be
        more than `more_than`."""
        if apart:
            found = 0
            for s in steps:
                at = (phi + s) % dec
                a, b = at - _DECADE_HIT_PT, at + _DECADE_HIT_PT
                found += bisect.bisect_right(places, b) - bisect.bisect_left(places, a)
                if a < 0:
                    found += len(places) - bisect.bisect_left(places, a + dec)
                if b >= dec:
                    found += bisect.bisect_right(places, b - dec)
            return found
        n, left = 0, len(ticks)
        for t in ticks:
            r = (t - phi) % dec
            if any(abs(r - s) <= _DECADE_HIT_PT or abs(r - s - dec) <= _DECADE_HIT_PT for s in steps):
                n += 1
            left -= 1
            if n + left <= more_than:
                return -1
        return n
    phase, got = 0.0, -1
    for phi in dict.fromkeys((t - s) % dec for t in ticks for s in steps):
        if (n := hits(phi, got)) > got:
            phase, got = phi, n
    if got < _DECADE_HIT_FRAC * len(ticks):
        return None
    shift = round(exact_sum((c - phase) / dec - e for e, c, _ in labs) / len(labs))
    placed = [(phase + (e + shift) * dec, 10.0 ** e, tx) for e, _c, tx in labs]
    if any(abs(c - p) > _DECADE_LABEL_FRAC * dec for (_e, c, _), (p, _v, _t) in zip(labs, placed)):
        return None
    lm: LogMap = {"kind": "log", "a": 1.0 / dec, "b": -phase / dec - shift, "n": len(placed) + got, "resid": 0.0,
                  "range": labs[-1][0] - labs[0][0]}
    return lm, ScaleTicks([(p, v) for p, v, _ in placed], [angles[0]] * len(placed), [tx for _, _, tx in placed])
