"""Labels into a map: fitting label values against tick positions (linear
or logarithmic; failing both, another function scale: funcscales), month/year and '95-style year axes, durations, category
(nominal) axes, and broken axes that are mapped piecewise on either side
of a wiggle line; reading values through a map (map_number).
"""

from __future__ import annotations

import bisect
import calendar
import datetime
import math
import re
from collections.abc import Sequence
from typing import TYPE_CHECKING, Protocol

from .funcscales import FUNC_MIN, func_fit, func_transform, func_value
from .geometry import (
    bbox_of,
    control_points,
    even_step,
    height,
    least_squares,
    longer_side,
    median,
    steps_between,
    width,
)
from .model import (
    AxisMap,
    Box,
    FittedMap,
    LinearMap,
    LogMap,
    NameLabel,
    NominalMap,
    Orient,
    Path,
    PiecewiseMap,
    Point,
    ScaleTicks,
    text_of,
)
from .parse import parse_number
from .scope import once_a_page
from .typing_compat import assert_never

if TYPE_CHECKING:
    from .page import Page


class LeastSquares(Protocol):
    """A least-squares line through (position, value) pairs, of the values
    or (logv) of their logarithms: (slope, intercept, residuals), or None
    (fit_axis's lsq)."""

    def __call__(self, pp: list[Point], logv: bool = ...) -> tuple[float, float, list[float]] | None: ...

def fit_axis(pairs: list[Point], rescue: bool = False) -> FittedMap | None:
    """See _fit_axis; when no scale fits, labels whose unit's SI prefix
    steps up along the axis are tried (_prefix_steps)."""
    m = _fit_axis(pairs, rescue)
    if m is None:
        stepped = _prefix_steps(pairs)
        if stepped is not None:
            m = _fit_axis(stepped, rescue=False)
            if m is not None and m["kind"] == "log" and m["n"] == len(stepped):
                m["prefix_steps"] = True
                return m
            return None
    return m


def fit_log(pairs: Sequence[Point]) -> LogMap | None:
    """The log scale through labels known to stand on one (all above 0,
    each within 2% of the range of the line), or None."""
    if len(pairs) < 2 or any(v <= 0 for _, v in pairs) or len({v for _, v in pairs}) < len(pairs):
        return None
    xs, ys = [c for c, _ in pairs], [math.log10(v) for _, v in pairs]
    line = least_squares(xs, ys)
    if line is None:
        return None
    a, b = line
    resid = max(abs(a * x + b - y) for x, y in zip(xs, ys)) / (max(ys) - min(ys))
    if resid > _FIT_RESID:
        return None
    vals = [v for _, v in pairs]
    return LogMap(kind="log", a=a, b=b, n=len(pairs), resid=resid, range=max(vals) - min(vals))


_PREFIX_MIN = 4    # prefixed labels (k, M) judged with 4 or more
_PREFIX_LO = 300   # a prefix step is 300 to 3000 times the value
_PREFIX_HI = 3000  # (a factor of 1000 between prefixes)


def _prefix_steps(pairs: list[Point]) -> list[Point] | None:
    """Labels such as 10, 20, 50, ... 500 MHz, 1, 2, 5 GHz whose units
    could not be read (drawn as outlines): along the axis the values grow
    and then fall back where the unit's SI prefix steps up, a factor of
    1000.  Returns the pairs with the values after each fall multiplied by
    1000 (in the unit of the lowest labels), or None if the labels do not
    fall, or fall by other than about 1000 times what the steps before
    them lead to expect."""
    ps = sorted(pairs)
    if len(ps) < _PREFIX_MIN or any(v <= 0 for _, v in ps):
        return None
    ups = sum(1 for a, b in zip(ps, ps[1:]) if b[1] > a[1])
    if ups < len(ps) - 1 - ups:
        ps = ps[::-1]                    # (values grow along the list, mostly)
    out, scale, falls = [ps[0]], 1.0, 0
    for (_c0, v0), (c1, v1) in zip(ps, ps[1:]):
        if v1 < v0:
            # the value expected next, from the ratio of the step before
            prev = out[-2][1] / scale if len(out) >= 2 else None
            ratio = v0 / prev if prev else 2.0
            expect = v0 * ratio
            if not _PREFIX_LO <= expect / v1 <= _PREFIX_HI:
                return None
            scale *= 1000.0
            falls += 1
        out.append((c1, v1 * scale))
    return out if falls else None


def prefix_stepped(pairs: list[Point]) -> list[Point]:
    """The (position, value) pairs of a scale whose map has prefix_steps
    with each value in the unit of the lowest labels (10, ... 500 MHz,
    1 GHz -> 1000), as fit_axis fitted them; the pairs unchanged if their
    values do not step (stages.validate, horowitz2014-004)."""
    return _prefix_steps(pairs) or list(pairs)


_LINEAR_LABELS = 2     # 1 and 10: two labels tell no scale, linear is taken
_LINEAR_SPREAD = 0.01  # a linear fit off by over 0.01 may be log
_FIT_RESID = 0.02      # a fit's residuals within 0.02 of the range
_RESCUE_MIN = 4        # a misread label is dropped from 4 labels or more
_RESCUE_FIT = 3        # the rest fitted with 3 or more
_RESCUE_RESID = 0.002  # the rest fitting within 0.002
_MISREAD_OFF = 0.1     # a misread label off its fit by 0.1 of the range


def _fit_axis(pairs: list[Point], rescue: bool = False) -> FittedMap | None:
    """Fit tick positions to label values: [(coord, value)] -> mapping dict
    (see map_number) or None.

    A straight line value = a*coord + b is fitted by least squares, or
    log10(value) = a*coord + b when the labels are successive powers of ten
    or fit a log scale ten times better.  Two labels fit both: linear, the
    commoner (the user, 2026-12-27), unless something else tells - the
    minor ticks, labels written 10^k (axes.logs, axes.log_patterns) or
    --log.  A fit is accepted when every label
    lies within 2% of the value range of the line.  Otherwise the worst
    label (probably a misread or misassigned one) is dropped and the fit
    repeated, as long as more than half of the labels remain.

    With `rescue` (axes that have an axis line), if that fails, dropping
    the one label whose removal leaves an acceptable fit is tried: a wrong
    label pulls the line towards itself, so the label farthest from it can
    be a right one ("0.5 0.0 0.5 1.0", where the first should read -0.5,
    loses the 0.0).  Not for axes without a line: short strokes of '+'
    markers pass for their ticks, and some subset of stray numbers nearby
    nearly always fits."""
    pairs = list(pairs)
    original = list(pairs)

    def lsq(pp: list[Point], logv: bool = False) -> tuple[float, float, list[float]] | None:
        """(a, b, relative residual of each pair) or None."""
        xs = [c for c, _ in pp]
        ys = [math.log10(v) if logv else v for _, v in pp]
        line = least_squares(xs, ys)
        if line is None:
            return None
        a, b = line
        rng = max(ys) - min(ys)
        if rng <= 0:
            return None
        res = [abs(a * x + b - y) / rng for x, y in zip(xs, ys)]
        return a, b, res

    n0 = len(pairs)
    rounded = _rounded_log_steps(pairs, lsq)
    if rounded is not None:
        return rounded
    steps = _rounded_linear_steps(pairs, lsq)
    if steps is not None:
        return steps
    if _end_of_its_own(pairs):
        return None
    if len(pairs) >= FUNC_MIN and not _linear_or_log_fits(pairs, lsq):
        # (linear and log scales are by far the most common: another
        # scale is tried only when neither fits every label, and must fit
        # every label closely - before labels are dropped one by one, which
        # would read a square-root scale's ticks as a linear one through
        # three of them)
        func = func_fit(pairs)
        if func is not None:
            return func
    while len(pairs) >= max(2, n0 // 2 + 1):
        if len({v for _, v in pairs}) < 2:
            return None
        lin = lsq(pairs)
        if lin is None:
            return None
        best = ("linear", lin)
        vals = sorted(v for _, v in pairs)
        decades = all(v > 0 and abs(math.log10(v) - round(math.log10(v))) < 1e-9 for v in vals)
        if decades and len(set(vals)) == len(vals) > _LINEAR_LABELS and \
                all(abs(b / a - 10) < 1e-6 for a, b in zip(vals, vals[1:])):
            # 1, 10, 100, ... : a log10 axis, unless they stand where a
            # linear one has them (ticks at 1, 10, 100, 1000 of 0 .. 1100:
            # read as names until 2026-12-24)
            lg = lsq(pairs, logv=True)
            if lg is not None and not (max(lin[2]) <= _LINEAR_SPREAD and max(lin[2]) < max(lg[2]) / 10):
                best = ("log", lg)
        elif all(v > 0 for _, v in pairs) and max(lin[2]) > _LINEAR_SPREAD:
            lg = lsq(pairs, logv=True)
            if lg is not None and max(lg[2]) < max(lin[2]) / 10:
                best = ("log", lg)
        kind, (a, b, res) = best
        if max(res) <= _FIT_RESID or (len(pairs) == 2 and n0 == 2):
            vals = [v for _, v in pairs]
            if kind == "log":
                return LogMap(kind="log", a=a, b=b, n=len(pairs), resid=max(res), range=max(vals) - min(vals))
            return LinearMap(kind="linear", a=a, b=b, n=len(pairs), resid=max(res), range=max(vals) - min(vals))
        worst = max(range(len(pairs)), key=lambda i: res[i])
        pairs.pop(worst)  # drop a mismatched label and refit
    if rescue and len(original) >= _RESCUE_MIN:
        # a misread label lies far off the line through the others, which
        # fit almost exactly; labels that only roughly follow a scale (a
        # category axis of sizes 250, 180, 130, 100, 70) are no misreading
        misread = None
        for i in range(len(original)):
            rest = original[:i] + original[i + 1:]
            m = fit_axis(rest) if len(rest) >= _RESCUE_FIT else None
            if m is None or m["n"] != len(rest) or m["resid"] > _RESCUE_RESID:
                continue
            c, v = original[i]
            pred = map_number(m, c)
            off = abs(pred - v) / m["range"] if m["kind"] != "log" else \
                abs(math.log10(max(pred, 1e-300)) - math.log10(v)) / max(
                    math.log10(max(x for _, x in rest) / min(x for _, x in rest)), 1e-12) \
                if v > 0 else float("inf")
            if off >= _MISREAD_OFF and (misread is None or m["resid"] < misread["resid"]):
                misread = m
        return misread
    return None


_OWN_END_MIN = 5     # AER-2022-0522_app-094: five labels or more, evenly spaced, at even steps but for an end one (6)
_OWN_END_STEP = 2.0  # its step twice the others' or more (4.3)


def _end_of_its_own(pairs: list[Point]) -> bool:
    """Are labels evenly spaced and rising evenly names of groups, the
    first or last of them much farther from the next in value (1980, 1993,
    1996, 1999, 2002, 2005: cohorts of firms, not years on a scale)?"""
    # (whole numbers: roache_fundamentals_2009-266's "-03" before -0.2 is a
    # misprint)
    if len(pairs) < _OWN_END_MIN or any(v != int(v) for _c, v in pairs):
        return False
    pairs = sorted(pairs)
    gaps = [b[0] - a[0] for a, b in zip(pairs, pairs[1:])]
    steps = [b[1] - a[1] for a, b in zip(pairs, pairs[1:])]
    if max(gaps) - min(gaps) > _EVEN_FRAC * max(gaps) or not (all(v > 0 for v in steps) or all(v < 0 for v in steps)):
        return False
    for own, rest, end, due in ((steps[0], steps[1:], pairs[0][1], pairs[1][1] - steps[1]),
                                (steps[-1], steps[:-1], pairs[-1][1], pairs[-2][1] + steps[-2])):
        # (not a number of which only some digits were read, "1" of 1990
        # before 1991: pdf-stress seed 20's e662b928c8dc)
        whole, read = str(round(due)), str(round(end))
        if whole.startswith(read) or whole.endswith(read):
            continue
        if max(abs(v - rest[0]) for v in rest) <= _EVEN_FRAC * abs(rest[0]) and abs(own) >= _OWN_END_STEP * abs(rest[0]):
            return True
    return False


def _linear_or_log_fits(pairs: list[Point], lsq: LeastSquares) -> bool:
    """Whether a linear scale, or a log one, fits every label within
    _FIT_RESID."""
    if len({v for _, v in pairs}) < 2:
        return True
    lin = lsq(pairs)
    if lin is None or max(lin[2]) <= _FIT_RESID:
        return True
    if all(v > 0 for _, v in pairs):
        lg = lsq(pairs, logv=True)
        if lg is None or max(lg[2]) <= _FIT_RESID:
            return True
    return False


_ROUNDED_MIN = 4    # rounded log steps judged with 4 labels or more
_EVEN_FRAC = 0.02   # evenly spaced within 2%
_DECADE_FIT = 1e-3  # decades fitted within 0.001
_ROUNDED_OFF = 0.1  # labels within 10% of the decade fit


def _rounded_log_steps(pairs: list[Point], lsq: LeastSquares) -> LogMap | None:
    """A log axis whose ticks step evenly (a constant ratio) but whose
    labels between the decades are rounded names: 1x, 2x, 5x, 10x at equal
    spacing are 1, 2.15, 4.64, 10.  With 2+ labels that are exact powers of
    ten, ticks evenly spaced (within 2%) and the other labels within 10% of
    the values the decades give them, the mapping is fitted to the decades
    alone.  None otherwise."""
    if len(pairs) < _ROUNDED_MIN or any(v <= 0 for _, v in pairs):
        return None
    ps = sorted(pairs)
    if even_step([c for c, _v in ps], _EVEN_FRAC) is None:
        return None
    dec = [(c, v) for c, v in ps if abs(math.log10(v) - round(math.log10(v))) < 1e-9]
    if len(dec) < 2 or len(dec) == len(ps) or len({v for _, v in dec}) < 2:
        return None
    fit = lsq(dec, logv=True)
    if fit is None or max(fit[2]) > _DECADE_FIT:
        return None
    a, b, _ = fit
    if any(abs(10 ** (a * c + b) - v) > _ROUNDED_OFF * v for c, v in ps):
        return None
    vals = [v for _, v in ps]
    return {"kind": "log", "a": a, "b": b, "n": len(ps), "resid": max(fit[2]),
            "range": max(vals) - min(vals)}


_HALF_UNIT = 0.5001  # a rounded label: within half its last digit's unit of the value


def _rounded_linear_steps(pairs: list[Point], lsq: LeastSquares) -> LinearMap | None:
    """A linear axis whose ticks step evenly but whose labels are written
    with too few digits: 0, 2, 5, 8, 10, 12 at equal spacing are 0, 2.5, 5,
    7.5, 10, 12.5 (pstricks, pdf-stress seed 20's 796bc40c39be, its points
    0.3 off).  With four labels or more at evenly spaced ticks (within 2%),
    the labels' own steps uneven, and one step of a half (or failing that a
    quarter) of the last digit's unit whose multiples round to every label:
    the scale of those multiples.  None otherwise."""
    if len(pairs) < _ROUNDED_MIN:
        return None
    ps = sorted(pairs)
    if even_step([c for c, _v in ps], _EVEN_FRAC) is None:
        return None
    vs = [v for _, v in ps]
    unit = next((10.0 ** -d for d in range(5) if all(abs(v * 10 ** d - round(v * 10 ** d)) < 1e-6 for v in vs)), None)
    if unit is None:
        return None
    steps = [round((b - a) / unit) for a, b in zip(vs, vs[1:])]
    if len(set(steps)) == 1 or max(steps) - min(steps) > 1 or 0 in steps:
        return None
    mean = sum(steps) / len(steps)  # whole numbers
    for part in (2, 4):
        fits = []
        for k in range(math.floor((abs(mean) - 1) * part), math.ceil((abs(mean) + 1) * part) + 1):
            if k <= 0 or k % part == 0:
                continue
            step = k / part * unit * (1 if mean > 0 else -1)
            first = round(vs[0] / step)
            for n0 in (first - 1, first, first + 1):
                if all(abs((n0 + i) * step - v) <= _HALF_UNIT * unit for i, v in enumerate(vs)):
                    fits.append((n0, step))
        if len(fits) == 1:
            n0, step = fits[0]
            exact = [(c, (n0 + i) * step) for i, (c, _v) in enumerate(ps)]
            fit = lsq(exact)
            if fit is None:
                return None
            return LinearMap(kind="linear", a=fit[0], b=fit[1], n=len(ps), resid=max(fit[2]), range=max(vs) - min(vs))
        if fits:
            return None
    return None


_REPEAT_STEPS = (2.0, 2.5, 5.0, 1.0)  # the steps a program chooses, likeliest first (3510003.3510230-006, "6.4k 6.5k 6.5k 6.5k": 0.02k)
_REPEAT_DECADES = 3                     # from the labels' last digit's unit down to a thousandth of it


def rounded_repeats(pairs: Sequence[Point], unit: float) -> LinearMap | None:
    """A linear axis whose labels are written with so few digits that
    neighbours read alike: "6.4k 6.5k 6.5k 6.5k", or "2.4k" at all four
    ticks (ggplot2 panels with x scales of their own, 3510003.3510230-006).
    With four labels or more at evenly spaced ticks, `unit` their last
    digit's: the largest step of 1, 2, 2.5 or 5 times a power of ten whose
    multiples round to every label, the likeliest first among steps of one
    decade, the multiples lying nearest the labels.  The values are good to
    the labels' rounding only (stages.validate says so).  None otherwise."""
    ps = sorted(pairs)
    if len(ps) < _ROUNDED_MIN or unit <= 0:
        return None
    vs = [v for _, v in ps]
    ups = steps_between(vs)
    if even_step([c for c, _v in ps], _EVEN_FRAC) is None or 0 not in ups or \
            min(ups) < 0 < max(ups):
        return None
    sign = -1 if min(ups) < 0 else 1
    for d in range(_REPEAT_DECADES):
        for k in _REPEAT_STEPS:
            step = sign * k * unit * 10.0 ** -(d + 1)
            fits = []
            for n0 in range(math.floor((vs[0] - unit) / step * sign) - 1, math.ceil((vs[0] + unit) / step * sign) + 2):
                offs = [abs((n0 * sign + i) * step - v) for i, v in enumerate(vs)]
                if max(offs) <= _HALF_UNIT * unit:
                    fits.append((max(offs), n0 * sign))
            if fits:
                n0 = min(fits)[1]
                fit = least_squares([c for c, _ in ps], [(n0 + i) * step for i in range(len(ps))])
                if fit is None:
                    return None
                return LinearMap(kind="linear", a=fit[0], b=fit[1], n=len(ps), resid=0.0, range=abs(step) * (len(ps) - 1))
    return None


def category_slot_number(m: AxisMap, v: float) -> float:
    """Value v on a scale whose ticks part categories (between: the
    labels between the ticks, axes/build.py): the category's own value."""
    step, at = m.get("between", (0.0, 0.0))
    if not step:
        return v
    return at + round((v - at) / step) * step


def axis_reading(m: AxisMap, c: float) -> tuple[float | None, str | None]:
    """Page coordinate c through an axis mapping, as (number, None) on a
    scale or (None, category name) on a category axis: the two kinds of
    value kept apart."""
    if m["kind"] == "nominal":
        return None, _nearest_tick(m, c)
    return map_number(m, c), None


def value_at(m: AxisMap, c: float) -> float | None:
    """Page coordinate c -> the number there, None on a category axis."""
    return None if m["kind"] == "nominal" else map_number(m, c)


def year_to_day(v: float) -> float:
    """A decimal year as dates are written (year + (month - 1 + fraction of
    the month) / 12: parse.parse_date) -> its day number (proleptic
    Gregorian ordinal, with the fraction of the day)."""
    y = math.floor(v)
    mf = (v - y) * 12.0
    mo = min(int(mf), 11)
    dim = calendar.monthrange(y, mo + 1)[1]
    return datetime.date(y, mo + 1, 1).toordinal() + (mf - mo) * dim


def day_to_year(d: float) -> float:
    """A day number (year_to_day) -> its decimal year, months twelfths."""
    day = datetime.date.fromordinal(math.floor(d))
    dim = calendar.monthrange(day.year, day.month)[1]
    return day.year + (day.month - 1 + (day.day - 1 + d - math.floor(d)) / dim) / 12.0


_ZERO_AT_PT = 0.05   # Liao_Large-scale_Empirical_Study-009: a point at the label 0 of a log scale, within 0.05 pt (0.004)


def map_number(m: AxisMap, c: float) -> float:
    """Page coordinate -> value through a mapping that is not nominal (a
    scale): a number.  Values closer to zero than the fit's own error are
    reported as 0."""
    assert m["kind"] != "nominal", "a nominal axis read as a number"
    if m["kind"] == "piecewise":
        for cut, a, b in reversed(m["pieces"]):
            if c > cut:
                return a * c + b
    if m["kind"] == "linear" and (months := m.get("months")):
        # (month names alone: between the ticks of the months either side,
        # the outer months' beyond - axes.date_scales.month_pieces)
        k = max(0, min(len(months) - 2, bisect.bisect_right([p for p, _ in months], c) - 1))
        (c0, v0), (c1, v1) = months[k], months[k + 1]
        return v0 + (v1 - v0) * (c - c0) / (c1 - c0)
    if m["kind"] == "linear" and (days := m.get("days")):
        # (a date axis drawn in days, its labels months of unequal length:
        # the day, written as a decimal year - axes.checks.date_days)
        try:
            return day_to_year(days[0] * c + days[1])
        except (ValueError, OverflowError):   # (far beyond the calendar: a stray mark)
            pass
    v = m["a"] * c + m["b"]
    if m["kind"] == "func":
        return func_value(m, v)
    if m["kind"] == "log":
        if (zero := m.get("zero_at")) is not None and abs(c - zero) <= _ZERO_AT_PT:
            return 0.0
        try:
            return 10 ** v
        except OverflowError:             # far beyond the axis (a stray mark)
            return math.inf
    if m["kind"] != "linear" and m["kind"] != "piecewise":
        assert_never(m)                   # (a new kind of map: say here how it reads)
    # values closer to zero than the axis fit's own residual are fitting noise
    eps = min(max(2 * m.get("resid", 0.0), 1e-9), 2e-6) * m["range"]
    return 0.0 if abs(v) < eps else v


@once_a_page
def _places(m: NominalMap) -> tuple[list[float], list[tuple[int, str]]]:
    """A category axis's distinct tick positions in order, and the first
    tick (its number, its label) at each (once: every point of the axis is
    looked up, and graphs may hold 100 000)."""
    first: dict[float, tuple[int, str]] = {}
    for k, (p, label) in enumerate(m["ticks"]):
        first.setdefault(p, (k, label))
    places = sorted(first)
    return places, [first[q] for q in places]


def _nearest_tick(m: NominalMap, c: float) -> str:
    """The label of the tick nearest c (the first such tick on a tie), by
    binary search over the distinct tick positions."""
    ticks, best = _nearest(m, c)
    name: str = ticks[best][1]
    return name


def nominal_rank(m: NominalMap, c: float) -> int:
    """Where the category nearest c comes along a category axis (0 for the
    first position), for putting categories in axis order."""
    return _nearest(m, c)[1]


def _nearest(m: NominalMap, c: float) -> tuple[list[tuple[int, str]], int]:
    """(distinct ticks in position order, index of the one nearest c)."""
    pos, ticks = _places(m)
    i = bisect.bisect_left(pos, c)
    cands = [j for j in (i - 1, i) if 0 <= j < len(pos)]
    best = min(cands, key=lambda j: (abs(pos[j] - c), ticks[j][0]))
    return ticks, best


def nominal_map(labelled: list[NameLabel]) -> NominalMap:
    """Mapping of a category axis: [((position, label), text item)].  Names
    of two rows (axes.categories.grouped_category_ticks_axis) are kept with
    their group's name and their own apart, for the group column."""
    ticks: list[tuple[float, str]] = []
    groups: dict[str, tuple[str, str]] = {}
    for (p, v), t in labelled:
        ticks.append((p, v))
        if (gn := t.group_name) is not None:
            groups[v] = gn
    m: NominalMap = {"kind": "nominal", "ticks": ticks, "a": 0.0, "b": 0.0,
                     "n": len(labelled), "resid": 0.0, "range": 1.0}
    if groups:
        m["groups"] = groups
    return m


_BREAK_MAX_PT = 20  # an axis-break wiggle is under 20 pt
_BREAK_ENDS = 0.6   # its ends 60% of its size apart


def find_break_marks(paths: list[Path]) -> list[Box]:
    """Boxes of short open curved strokes (pieces of the wiggle lines
    that mark broken axes).  They decide where a piecewise axis is cut, and
    keep the wiggles from being read as outlined glyphs."""
    out = []
    for p in paths:
        if not p.stroke or p.fill:
            continue
        for sp in p.subpaths:
            if sp.closed or not sp.segs or sp.segs.curves() < len(sp.segs):
                continue
            pts = control_points(sp)
            b = bbox_of(pts)
            ends = math.hypot(pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1])
            # an open stroke whose ends are well apart (not a circle)
            if width(b) < _BREAK_MAX_PT and height(b) < _BREAK_MAX_PT and \
                    ends > _BREAK_ENDS * longer_side(b):
                out.append(b)
    return out


_BREAK_MIN_TICKS = 4    # a broken axis has 4 ticks or more
_BREAK_SIDE_MIN = 3     # 3 on one side of the break
_BREAK_SCALE_LO = 0.85  # the two sides' scales within 0.85
_BREAK_SCALE_HI = 1.18  # to 1.18 of each other
_BREAK_GAP = 0.5        # a real gap: half a step or more


def piecewise_axis(pairs: ScaleTicks, orient: Orient, apos: float, *, page: Page) -> PiecewiseMap | None:
    """An axis broken by a wiggle line: the labels form two linear runs with
    the same scale and a jump in value where the wiggle crosses the axis.
    Returns a 'piecewise' mapping (cut at the wiggle) or None."""
    pp = sorted(pairs)
    n = len(pp)
    if n < _BREAK_MIN_TICKS:
        return None
    k = 0 if orient == "x" else 1
    found = None
    for i in range(2, n):
        lo, hi = pp[:i], pp[i:]
        if max(len(lo), len(hi)) < _BREAK_SIDE_MIN:
            continue
        m1 = fit_axis(lo)
        m2: FittedMap | None
        if len(hi) == 1 and m1:
            # one label beyond the break: the same scale continues there
            c, v = hi[0]
            m2 = m1.copy()
            m2["b"], m2["n"] = v - m1["a"] * c, 1
        else:
            m2 = fit_axis(hi)
        if not m1 or not m2 or m1["kind"] != "linear" or m2["kind"] != "linear" or \
                m1["n"] < len(lo) or m2["n"] < len(hi) or m1["a"] * m2["a"] <= 0:
            continue
        if not _BREAK_SCALE_LO < m1["a"] / m2["a"] < _BREAK_SCALE_HI:
            continue
        c0, c1 = lo[-1][0], hi[0][0]
        # the second run continues beyond where the first run would be
        gap = (m2["a"] * c1 + m2["b"]) - (m1["a"] * c1 + m1["b"])
        if gap * m1["a"] <= 0 or abs(gap) < _BREAK_GAP * abs(m1["a"]) * (c1 - c0):
            continue
        # a wiggle crossing the axis line between the two runs
        marks = [b for b in page.text_facts.break_marks
                 if c0 < (b[k] + b[k + 2]) / 2 < c1
                 and b[1 - k] - 2 <= apos <= b[3 - k] + 2]
        if not marks:
            continue
        if found is not None:
            return None                      # ambiguous
        found = (median((b[k] + b[k + 2]) / 2 for b in marks), m1, m2)
    if found is None:
        return None
    cut, m1, m2 = found
    vals = [v for _, v in pp]
    return {"kind": "piecewise", "a": m1["a"], "b": m1["b"], "pieces": [(cut, m2["a"], m2["b"])],
            "n": n, "resid": max(m1["resid"], m2["resid"]), "range": max(vals) - min(vals)}


_STRAY_REST_PT = 0.15    # the other labels' ticks on one line within 0.15 pt (2311.12139-014: 0.01)
_STRAY_STEPS = (0.05, 0.3)   # the end one off it by 0.05 to 0.3 of their step (0.13)
_STRAY_SCALE_FRAC = 0.05  # the labels of the scale: within 5% of its range (0.4%)
_STRAY_MIN = 4           # of four labels or more


def without_stray_end(pairs: Sequence[Point], m: LinearMap, ticks: Sequence[float]) -> LinearMap | None:
    """The scale of the other labels when one at an end is a little off
    the line all the others stand on exactly: a plot's side drawn short of
    its label's place (2311.12139-014's -80, 4.3 pt in, by which every bar
    read up to 1.4 too high) - or by less, with a tick just where it should
    be (stress-wk-twelve-scales: a 0 set 0.96 pt off, to the plot's corner,
    its own tick taken by another panel's 100 printed over it).  Labels far
    off the scale `m` found, as that 100, are left out first.  None
    otherwise."""
    ps = sorted(p for p in pairs if abs(map_number(m, p[0]) - p[1]) <= _STRAY_SCALE_FRAC * m["range"])
    if len(ps) < _STRAY_MIN:
        return None
    for end, rest in ((ps[0], ps[1:]), (ps[-1], ps[:-1])):
        (c0, v0), (c1, v1) = rest[0], rest[-1]
        if v0 == v1 or c0 == c1:
            continue
        a = (v1 - v0) / (c1 - c0)
        step = (c1 - c0) / (len(rest) - 1)
        due = c0 + (end[1] - v0) / a
        off = abs(end[0] - due)
        least = _STRAY_REST_PT if any(abs(t - due) <= _STRAY_REST_PT for t in ticks) else _STRAY_STEPS[0] * step
        if least < off <= _STRAY_STEPS[1] * step and \
                all(abs(c - (c0 + (v - v0) / a)) <= _STRAY_REST_PT for c, v in rest):
            own = fit_axis(rest)
            if own is not None and own["kind"] == "linear" and own["n"] == len(rest):
                return own
    return None


_NO_SCALE_FRAC = 0.1     # labels off the scale by over a tenth of their range (1217935.1217942-008: 0.21; roache_fundamentals_2009-266's one misread label: 0.82)
_SCALE_LABELS = 4        # four labels on one scale are no chance (uneven-ticks: 3)
_NO_SCALE_MIN = 3        # three labels or more
_DECIMAL_COMMA_RE = re.compile(r"[-\u2212+]?\d+,\d{1,2}(?:[x\u00d7]10\^[-\u2212+]?\d+)?")   # (and "2,5x10^9": pg2c-slow-bars)


def decimal_commas(pairs: ScaleTicks) -> ScaleTicks | None:
    """The labels with the comma of "1,5" read as a decimal point, among
    whole numbers written without ("1", "1,5", "2": gnuplot's in a German
    locale, pdf-stress's gnuplot-key-each); None without one."""
    texts = [text_of(t).strip() for t in pairs.items]
    if not any(_DECIMAL_COMMA_RE.fullmatch(s) for s in texts):
        return None
    points = [parse_number(s.replace(",", ".")) if _DECIMAL_COMMA_RE.fullmatch(s) else None for s in texts]
    vals = [v if p is None else p for p, (_c, v) in zip(points, pairs)]
    return ScaleTicks([(c, v) for (c, _), v in zip(pairs, vals)], pairs.angles, pairs.items)


def fits_no_scale(m: AxisMap, pairs: Sequence[Point]) -> bool:
    """Do the numbers of an axis fit no scale: two or more of them (one of
    three) off the one found through the others, by over a tenth of their
    range?  A single one off among four or more is misread, and four or
    more on one scale are a scale, whatever the others say (grid-line-axes:
    a misread label and one beyond a break)."""
    if m["kind"] not in ("linear", "log") or len(pairs) < _NO_SCALE_MIN or m["n"] >= min(len(pairs), _SCALE_LABELS):
        return False
    log = m["kind"] == "log"
    # (0 before the decades of a log scale is one: 1209.1411v2-012's 0, 1, 100)
    if log and any(v <= 0 for _, v in pairs) or any(v == 0 for _, v in pairs) and fit_log([p for p in pairs if p[1] != 0]) is not None:
        return False
    span = max(v for _, v in pairs) - min(v for _, v in pairs) if not log else \
        math.log10(max(v for _, v in pairs) / min(v for _, v in pairs))
    off = sum(1 for c, v in pairs if abs(m["a"] * c + m["b"] - (math.log10(v) if log else v)) > _NO_SCALE_FRAC * span)
    return off >= (1 if len(pairs) == _NO_SCALE_MIN else 2)


def between_ticks(pairs: Sequence[Point]) -> PiecewiseMap | None:
    """The scale of numbers that rise (or fall) from tick to tick and fit no
    scale: each stretch between two ticks divided evenly, those beyond the
    last ticks as the stretch next to them.  None unless they do."""
    ps = sorted(pairs)
    steps = [(c1 - c0, v1 - v0) for (c0, v0), (c1, v1) in zip(ps, ps[1:])]
    if len(steps) < 2 or any(dc <= 0 for dc, _ in steps) or not (all(dv > 0 for _, dv in steps) or all(dv < 0 for _, dv in steps)):
        return None
    lines = [(dv / dc, v0 - dv / dc * c0) for (dc, dv), (c0, v0) in zip(steps, ps)]
    return PiecewiseMap(kind="piecewise", a=lines[0][0], b=lines[0][1],
                        pieces=[(c, a, b) for (c, _), (a, b) in zip(ps[1:], lines[1:])],
                        n=len(ps), resid=0.0, range=abs(ps[-1][1] - ps[0][1]), evened=True)


_NO_ZERO_SIDE = 2       # two labels or more on each side of the missing zero (WorkFragDevInteractiondata-015: 4 and 6)
_NO_ZERO_EVEN = 0.05    # each label at its own tick, the ticks a unit apart, within 0.05 of a unit (0.02)


def axis_without_zero(pairs: ScaleTicks, pos: Sequence[float]) -> PiecewiseMap | None:
    """An axis counting ... -2, -1, 1, 2 ...: whole numbers, a tick at each,
    and one tick fewer between the last label below zero and the first above
    it than their difference (WorkFragDevInteractiondata-015's minutes
    before and after an interruption, -7 seven ticks from 1; on one straight
    scale the last minute before read -0.45).  None for any other."""
    pp = sorted(pairs)
    below, above = [p for p in pp if p[1] < 0], [p for p in pp if p[1] > 0]
    if len(below) + len(above) != len(pp) or min(len(below), len(above)) < _NO_ZERO_SIDE or \
            any(v != round(v) for _, v in pp) or len(pos) < 2:
        return None
    unit = (max(pos) - min(pos)) / (len(pos) - 1)
    c0 = below[0][0]
    if unit <= 0 or any(abs((c - below[0][0]) / unit - (v - below[0][1])) > _NO_ZERO_EVEN for c, v in below) or \
            any(abs((c - c0) / unit - (v - 1 - below[0][1])) > _NO_ZERO_EVEN for c, v in above) or \
            any(abs((p - pos[0]) / unit - i) > _NO_ZERO_EVEN for i, p in enumerate(pos)):
        return None
    a = 1 / unit
    b = below[0][1] - a * c0
    cut = (-0.5 - b) / a                          # (half a tick beyond -1, where 1 is a tick beyond it)
    return {"kind": "piecewise", "a": a, "b": b, "pieces": [(cut, a, b + 1)], "n": len(pp),
            "resid": max(abs(a * c + b + (v > 0) - v) for c, v in pp), "range": pp[-1][1] - pp[0][1]}


def value_digits(m: AxisMap, v: float | None, res: float | None, least: int = 6, most: int = 15, guard: int = 1) -> int:
    """Significant digits to write a value with: the digits the PDF's
    coordinates resolve (one unit of their last decimal, carried through the
    axis mapping) and `guard` more (one: rounding the output adds at most a
    tenth of that resolution); never fewer than `least`.  With the
    accuracy of the program that drew the graph (tools.tool_accuracy) the
    digits are just those it resolves, at least one."""
    # (an int is no reading of a scale: as before, the least digits)
    if res is None or not isinstance(v, float) or not math.isfinite(v) or v == 0:
        return least
    if m["kind"] == "log":
        rv = abs(v) * math.log(10) * abs(m["a"]) * res
    elif m["kind"] == "piecewise":
        rv = max([abs(m["a"])] + [abs(a) for _c, a, _b in m["pieces"]]) * res
    elif m["kind"] == "linear":
        rv = abs(m["a"]) * res
    elif m["kind"] == "func":
        # (the change of value over one unit of resolution where v lies)
        t = func_transform(m, v)
        if t is None:
            return least
        rv = abs(func_value(m, t + abs(m["a"]) * res) - v)
    elif m["kind"] == "nominal":
        return least
    else:
        assert_never(m)
    if not rv > 0 or not math.isfinite(rv):
        return least                      # (a value near the float limit: its step overflows)
    sig = math.floor(math.log10(abs(v))) - math.floor(math.log10(rv)) + 1 + guard
    return max(least, min(most, sig))
