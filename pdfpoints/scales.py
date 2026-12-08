"""Labels into a map: fitting label values against tick positions (linear
or logarithmic; failing both, symlog, logit, probit, square-root or
reciprocal: func_fit), month/year and '95-style year axes, durations, category
(nominal) axes, and broken axes that are mapped piecewise on either side
of a wiggle line; reading values through a map (map_value).
"""

from __future__ import annotations

import bisect
import math
from statistics import NormalDist
from typing import Any, Callable, Sequence, TYPE_CHECKING, cast

from .geometry import bbox_of, control_points, median
from .text.items import SHORT_YEAR_RE, duration_parts
from . import model as _model
from .model import AxisMap, Box, FuncMap, Label, Labelled, LinearMap, LogMap, NominalMap, Path, PiecewiseMap, Point, Text, text_of

if TYPE_CHECKING:
    from .page import Page


class LabelPairs(list[tuple[float, Any]]):
    """List of (tick position, label value) that also remembers the reading
    direction (degrees) and the text items of the labels used: the reading
    direction tells whether a graph is turned, and the items are needed to
    find month/year rows and to give each label to one axis only."""
    def __init__(self, pairs: list[tuple[float, Any]], angles: list[float], items: Sequence[Label] = ()) -> None:
        list.__init__(self, pairs)
        self.angles = angles
        self.items: list[Label] = list(items)
        self.between: float = 0.0         # labels set between the ticks: the value step (labels._between_ticks)

    @classmethod
    def of(cls, labelled: list[Labelled]) -> LabelPairs:
        """From [((tick, value), text item)]."""
        return cls([tv for tv, _ in labelled], [tx.get("angle", 0.0) for _, tx in labelled],
                   [tx for _, tx in labelled])




# (model.py's annotations name LabelPairs (Axis.ticks), but model.py cannot
# import this module: it is given the name here, for readers of the
# annotations at run time - typeguard)
setattr(_model, "LabelPairs", LabelPairs)

def fit_axis(pairs: LabelPairs | list[Point], rescue: bool = False) -> LinearMap | LogMap | FuncMap | None:
    """See _fit_axis; when no scale fits, labels whose unit's SI prefix
    steps up along the axis are tried (_prefix_steps)."""
    m = _fit_axis(pairs, rescue)
    if m is None:
        stepped = _prefix_steps(pairs)
        if stepped is not None:
            m = _fit_axis(stepped, False)
            if m is not None and m["kind"] == "log" and m["n"] == len(stepped):
                m["prefix_steps"] = True
                return m
            return None
    return m


_PREFIX_MIN = 4    # prefixed labels (k, M) judged with 4 or more
_PREFIX_LO = 300   # a prefix step is 300 to 3000 times the value
_PREFIX_HI = 3000  # (a factor of 1000 between prefixes)


def _prefix_steps(pairs: LabelPairs | list[Point]) -> list[Point] | None:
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


_LINEAR_SPREAD = 0.01  # a linear fit off by over 0.01 may be log
_FIT_RESID = 0.02      # a fit's residuals within 0.02 of the range
_RESCUE_MIN = 4        # a misread label is dropped from 4 labels or more
_RESCUE_FIT = 3        # the rest fitted with 3 or more
_RESCUE_RESID = 0.002  # the rest fitting within 0.002
_MISREAD_OFF = 0.1     # a misread label off its fit by 0.1 of the range


def _fit_axis(pairs: LabelPairs | list[Point], rescue: bool = False) -> LinearMap | LogMap | FuncMap | None:
    """Fit tick positions to label values: [(coord, value)] -> mapping dict
    (see map_value) or None.

    A straight line value = a*coord + b is fitted by least squares, or
    log10(value) = a*coord + b when the labels are successive powers of ten
    or fit a log scale ten times better.  A fit is accepted when every label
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
        n = len(xs)
        mx, my = sum(xs) / n, sum(ys) / n
        sxx = sum((x - mx) ** 2 for x in xs)
        if sxx <= 0:
            return None
        a = sum((x - mx) * (y - my) for x, y in zip(xs, ys)) / sxx
        b = my - a * mx
        rng = max(ys) - min(ys)
        if rng <= 0:
            return None
        res = [abs(a * x + b - y) / rng for x, y in zip(xs, ys)]
        return a, b, res

    n0 = len(pairs)
    rounded = _rounded_log_steps(pairs, lsq)
    if rounded is not None:
        return rounded
    if len(pairs) >= _FUNC_MIN and not _linear_or_log_fits(pairs, lsq):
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
        if decades and len(set(vals)) == len(vals) and \
                all(abs(b / a - 10) < 1e-6 for a, b in zip(vals, vals[1:])):
            lg = lsq(pairs, True)   # 1, 10, 100, ... : a log10 axis
            if lg is not None:
                best = ("log", lg)
        elif all(v > 0 for _, v in pairs) and max(lin[2]) > _LINEAR_SPREAD:
            lg = lsq(pairs, True)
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


def _linear_or_log_fits(pairs: list[Point], lsq: Callable[..., Any]) -> bool:
    """Whether a linear scale, or a log one, fits every label within
    _FIT_RESID."""
    if len({v for _, v in pairs}) < 2:
        return True
    lin = lsq(pairs)
    if lin is None or max(lin[2]) <= _FIT_RESID:
        return True
    if all(v > 0 for _, v in pairs):
        lg = lsq(pairs, True)
        if lg is None or max(lg[2]) <= _FIT_RESID:
            return True
    return False


_FUNC_MIN = 4          # another scale judged with 4 labels or more
_FUNC_RESID = 0.003    # fitting every label within 0.003 of the range
_FUNC_BETTER = 5       # and 5 times better than the next other scale
_SYMLOG_MIN = 4        # a symlog scale judged with 4 labels or more
_SYMLOG_MIN_PLAIN = 5  # (5 unless they are 0 and decades)
_SYMLOG_REFINE = 60    # golden-section steps narrowing its threshold
_SYMLOG_EXACT = 1e-6   # (not narrowed when the grid fits within 1e-6
_SYMLOG_GAIN = 0.5     # and only to halve the residual)
_SYMLOG_GRID = 120     # linear-part thresholds tried between the labels
_SYMLOG_ZERO = 1e-6    # a symlog value within 1e-6 of lt of 0 is 0
_NORMAL = NormalDist()


def _transform(fn: str, p: float) -> float | None:
    """The transformed value t of p on scale fn (symlog apart), or None
    outside its domain."""
    if fn == "sqrt":
        return math.sqrt(p) if p >= 0 else None
    if fn == "reciprocal":
        return 1.0 / p if p != 0 else None
    if not 0 < p < 1:
        return None
    if fn == "logit":
        return math.log(p / (1 - p))
    return _NORMAL.inv_cdf(p)            # probit


def _symlog_t(v: float, lt: float, k: float) -> float:
    """symlog transform: sign(v) * (k + log10(|v| / lt)) beyond lt, k * v /
    lt within (matplotlib's SymmetricalLogScale, scaled)."""
    if abs(v) >= lt:
        return math.copysign(k + math.log10(abs(v) / lt), v)
    return k * v / lt


def _lsq_fit(cs: list[float], ts: list[float]) -> tuple[float, float, float] | None:
    """t = a * c + b by least squares: (a, b, largest residual as a share
    of the range of t), or None."""
    n = len(cs)
    mc, mt = sum(cs) / n, sum(ts) / n
    scc = sum((c - mc) ** 2 for c in cs)
    rng = max(ts) - min(ts)
    if scc <= 0 or rng <= 0:
        return None
    a = sum((c - mc) * (t - mt) for c, t in zip(cs, ts)) / scc
    b = mt - a * mc
    return a, b, max(abs(a * c + b - t) for c, t in zip(cs, ts)) / rng


def _nice_magnitude(v: float) -> bool:
    """1, 2 or 5 times a power of ten (symlog labels)."""
    e = math.floor(math.log10(v) + 1e-9)
    m = v / 10 ** e
    return any(abs(m - k) < 1e-6 for k in (1, 2, 5, 10))


def _symlog_fit(pairs: list[Point]) -> tuple[float, float, float, float, float] | None:
    """(a, b, resid, lt, k) of the best symlog fit, or None when the labels
    cannot be a symlog scale's: 5 or more (4 when they are 0 and decades), 1, 2 or 5 times a power of ten
    or 0, some negative or 0 (else a log scale serves), spanning 2 decades
    or more.  For each threshold lt tried, c = p * u + q * w + r is linear
    in (p, q, r) with u = sign(v) log10(|v| / lt) (0 within lt) and w =
    sign(v) beyond lt, v / lt within: then t = u + k w with k = q / p."""
    vals = [v for _, v in pairs]
    mags = sorted({abs(v) for v in vals if v != 0})
    if len(pairs) < _SYMLOG_MIN or len(mags) < 2 or all(v > 0 for v in vals) or \
            not all(_nice_magnitude(m) for m in mags) or mags[-1] < 100 * mags[0]:
        return None
    if len(pairs) < _SYMLOG_MIN_PLAIN and not all(
            abs(math.log10(m) - round(math.log10(m))) < 1e-9 for m in mags):
        return None                       # (four labels: 0 and decades only)

    def trial(lt: float) -> tuple[float, float, float, float, float] | None:
        rows = []
        for c, v in pairs:
            if abs(v) >= lt:
                rows.append((math.copysign(math.log10(abs(v) / lt), v), math.copysign(1.0, v), c))
            else:
                rows.append((0.0, v / lt, c))
        sol = _solve3(rows)
        if sol is None:
            return None
        p, q, _r = sol
        if p == 0 or q / p <= 0:
            return None
        k = q / p
        fit = _lsq_fit([c for c, _ in pairs], [_symlog_t(v, lt, k) for v in vals])
        return None if fit is None else (fit[0], fit[1], fit[2], lt, k)

    lo, hi = math.log10(mags[0]) - 2, math.log10(mags[-1])
    grid = sorted(set(math.log10(m) for m in mags) |
                  {lo + (hi - lo) * i / _SYMLOG_GRID for i in range(_SYMLOG_GRID + 1)}, reverse=True)
    best, at = None, 0
    # (largest first: when every label lies beyond lt, all lt up to the
    # smallest label fit alike - matplotlib puts a tick at lt itself)
    for i, e in enumerate(grid):
        f = trial(10 ** e)
        if f is not None and (best is None or f[2] < best[2] - 1e-12):
            best, at = f, i
    if best is None or best[2] <= _SYMLOG_EXACT:
        return best
    # a label within lt (matplotlib's default lt 2 holds the label 1)
    # places lt between grid points: narrowed by golden section
    a_e, b_e = grid[min(at + 1, len(grid) - 1)], grid[max(at - 1, 0)]
    g = (math.sqrt(5) - 1) / 2
    for _ in range(_SYMLOG_REFINE):
        m1, m2 = b_e - g * (b_e - a_e), a_e + g * (b_e - a_e)
        f1, f2 = trial(10 ** m1), trial(10 ** m2)
        r1 = f1[2] if f1 else math.inf
        r2 = f2[2] if f2 else math.inf
        for f in (f1, f2):
            # (a real gain only: where every lt fits alike, rounding noise
            # would pull lt off the label it stands on)
            if f is not None and f[2] < _SYMLOG_GAIN * best[2]:
                best = f
        if r1 < r2:
            b_e = m2
        else:
            a_e = m1
    return best


def _solve3(rows: list[tuple[float, float, float]]) -> tuple[float, float, float] | None:
    """Least squares c = p u + q w + r over rows (u, w, c): (p, q, r), or
    None when singular."""
    m = [[0.0] * 4 for _ in range(3)]
    for u, w, c in rows:
        f = (u, w, 1.0)
        for i in range(3):
            for j in range(3):
                m[i][j] += f[i] * f[j]
            m[i][3] += f[i] * c
    for i in range(3):                    # Gauss-Jordan with partial pivoting
        piv = max(range(i, 3), key=lambda r: abs(m[r][i]))
        if abs(m[piv][i]) < 1e-12:
            return None
        m[i], m[piv] = m[piv], m[i]
        for r in range(3):
            if r != i:
                k = m[r][i] / m[i][i]
                m[r] = [x - k * y for x, y in zip(m[r], m[i])]
    return m[0][3] / m[0][0], m[1][3] / m[1][1], m[2][3] / m[2][2]


def func_fit(pairs: LabelPairs | list[Point]) -> FuncMap | None:
    """A scale other than linear or log fitted to every label: symlog
    (matplotlib's symlog: 0 and decades either side), logit or probit
    (probabilities: labels between 0 and 1, or in percent between 0 and
    100, packed towards both ends - normal probability paper), square
    root (ggplot2's scale_*_sqrt: ticks crowding towards 0) or reciprocal
    (1/T: an Arrhenius plot's temperatures).  Accepted when the best one
    fits every label within 0.3% of the range and 5 times better than the
    next (logit and probit look alike over a few labels), with 4 labels or
    more (symlog 4, 0 and decades; else 5).  Made for mpl-scale-symlog, -logit, -probit, -sqrt and
    -reciprocal; None otherwise."""
    pairs = list(pairs)
    if len(pairs) < _FUNC_MIN or len({v for _, v in pairs}) < len(pairs):
        return None
    cs = [c for c, _ in pairs]
    vals = [v for _, v in pairs]
    fits: list[tuple[float, FuncMap]] = []
    rng = max(vals) - min(vals)
    for fn in ("sqrt", "reciprocal", "logit", "probit"):
        mults = [1.0]
        if fn in ("logit", "probit") and max(vals) > 1:
            mults = [100.0]                # labels in percent
        for mult in mults:
            ts = [_transform(fn, v / mult) for v in vals]
            if any(t is None for t in ts):
                continue
            fit = _lsq_fit(cs, [t for t in ts if t is not None])
            if fit is not None:
                fits.append((fit[2], FuncMap(kind="func", fn=fn, mult=mult, a=fit[0], b=fit[1],
                                             n=len(pairs), resid=fit[2], range=rng)))
    sym = _symlog_fit(pairs)
    if sym is not None:
        a, b, res, lt, k = sym
        fits.append((res, FuncMap(kind="func", fn="symlog", mult=1.0, a=a, b=b, n=len(pairs),
                                  resid=res, range=rng, lt=lt, k=k)))
    if not fits:
        return None
    fits.sort(key=lambda f: f[0])
    best = fits[0]
    if best[0] > _FUNC_RESID or (len(fits) > 1 and fits[1][0] < _FUNC_BETTER * best[0]):
        return None
    return best[1]


def func_value(m: FuncMap, t: float) -> float:
    """The label value at transformed value t of a FuncMap."""
    fn = m["fn"]
    if fn == "symlog":
        lt, k = m.get("lt", 1.0), m.get("k", 1.0)
        if abs(t) >= k:
            try:
                return math.copysign(lt * 10 ** (abs(t) - k), t)
            except OverflowError:
                return math.copysign(math.inf, t)
        v = t * lt / k
        return 0.0 if abs(v) < _SYMLOG_ZERO * lt else v     # (fitting noise at 0)
    if fn == "sqrt":
        p = math.copysign(t * t, t)
    elif fn == "reciprocal":
        p = 1.0 / t if t != 0 else math.inf
    elif fn == "logit":
        p = 1.0 / (1.0 + math.exp(-t)) if t > -700 else 0.0
    else:
        p = _NORMAL.cdf(t)
    return p * m["mult"]


def func_transform(m: FuncMap, v: float) -> float | None:
    """The transformed value t of label value v on a FuncMap (None outside
    its domain)."""
    if m["fn"] == "symlog":
        return _symlog_t(v, m.get("lt", 1.0), m.get("k", 1.0))
    return _transform(m["fn"], v / m["mult"])


_ROUNDED_MIN = 4    # rounded log steps judged with 4 labels or more
_EVEN_FRAC = 0.02   # evenly spaced within 2%
_DECADE_FIT = 1e-3  # decades fitted within 0.001
_ROUNDED_OFF = 0.1  # labels within 10% of the decade fit


def _rounded_log_steps(pairs: list[Point], lsq: Callable[..., Any]) -> LogMap | None:
    """A log axis whose ticks step evenly (a constant ratio) but whose
    labels between the decades are rounded names: 1x, 2x, 5x, 10x at equal
    spacing are 1, 2.15, 4.64, 10.  With 2+ labels that are exact powers of
    ten, ticks evenly spaced (within 2%) and the other labels within 10% of
    the values the decades give them, the mapping is fitted to the decades
    alone.  None otherwise."""
    if len(pairs) < _ROUNDED_MIN or any(v <= 0 for _, v in pairs):
        return None
    ps = sorted(pairs)
    gaps = [b[0] - a[0] for a, b in zip(ps, ps[1:])]
    med = sorted(gaps)[len(gaps) // 2]
    if med <= 0 or any(abs(g - med) > _EVEN_FRAC * med for g in gaps):
        return None
    dec = [(c, v) for c, v in ps if abs(math.log10(v) - round(math.log10(v))) < 1e-9]
    if len(dec) < 2 or len(dec) == len(ps) or len({v for _, v in dec}) < 2:
        return None
    fit = lsq(dec, True)
    if fit is None or max(fit[2]) > _DECADE_FIT:
        return None
    a, b, _ = fit
    if any(abs(10 ** (a * c + b) - v) > _ROUNDED_OFF * v for c, v in ps):
        return None
    vals = [v for _, v in ps]
    return {"kind": "log", "a": a, "b": b, "n": len(ps), "resid": max(fit[2]),
            "range": max(vals) - min(vals)}


def category_slot_value(m: AxisMap, v: float | str) -> float | str:
    """Value v on a scale whose ticks part categories (between_step: the
    labels between the ticks, axes/build.py): the category's own value."""
    return v if isinstance(v, str) else category_slot_number(m, v)


def category_slot_number(m: AxisMap, v: float) -> float:
    """category_slot_value of a number."""
    step = m.get("between_step")
    if not step:
        return v
    at = m["between_at"]
    return at + round((v - at) / step) * step


def axis_reading(m: AxisMap, c: float) -> tuple[float | None, str | None]:
    """Page coordinate c through an axis mapping, as (number, None) on a
    scale or (None, category name) on a category axis: the two kinds of
    value kept apart (map_value gives either)."""
    if m["kind"] == "nominal":
        return None, _nearest_tick(m, c)
    return map_number(m, c), None


def map_value(m: AxisMap, c: float) -> float | str:
    """Page coordinate -> data value through an axis mapping.  Values
    closer to zero than the fit's own error are reported as 0."""
    if m["kind"] == "nominal":
        return _nearest_tick(m, c)
    if m["kind"] == "piecewise" and c > m["cut"]:
        return m["a2"] * c + m["b2"]
    v = m["a"] * c + m["b"]
    if m["kind"] == "func":
        return func_value(m, v)
    if m["kind"] == "log":
        try:
            return 10 ** v
        except OverflowError:             # far beyond the axis (a stray mark)
            return math.inf
    # values closer to zero than the axis fit's own residual are fitting noise
    eps = min(max(2 * m.get("resid", 0.0), 1e-9), 2e-6) * m["range"]
    return 0.0 if abs(v) < eps else v


def map_number(m: AxisMap, c: float) -> float:
    """map_value through a mapping that is not nominal: a number."""
    v = map_value(m, c)
    assert not isinstance(v, str), "a nominal axis read as a number"
    return v


# id(mapping) -> (mapping, positions, ticks): every point of a category axis
# is looked up, and graphs may hold 100 000 points.  The mapping is kept in
# the entry so that a reused id (a mapping freed and another made) is noticed.
_NOMINAL: dict[int, tuple[NominalMap, list[float], list[tuple[int, str]]]] = {}


def forget_nominal() -> None:
    """Drop the category-axis lookups when a page is done (pipeline.extract:
    they kept every page's mappings to the end of the file)."""
    _NOMINAL.clear()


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
    entry = _NOMINAL.get(id(m))
    if entry is None or entry[0] is not m:
        first: dict[float, tuple[int, str]] = {}
        for k, (p, label) in enumerate(m["ticks"]):
            first.setdefault(p, (k, label))
        places = sorted(first)
        entry = _NOMINAL[id(m)] = (m, places, [first[q] for q in places])
    _, pos, ticks = entry
    i = bisect.bisect_left(pos, c)
    cands = [j for j in (i - 1, i) if 0 <= j < len(pos)]
    best = min(cands, key=lambda j: (abs(pos[j] - c), ticks[j][0]))
    return ticks, best


def nominal_map(labelled: list[Labelled]) -> NominalMap:
    """Mapping of a category axis: [((position, label), text item)]."""
    ticks: list[tuple[float, str]] = []
    for (p, v), _ in labelled:
        assert isinstance(v, str), "a category axis's names are text"
        ticks.append((p, v))
    return {"kind": "nominal", "ticks": ticks, "a": 0.0, "b": 0.0,
            "n": len(labelled), "resid": 0.0, "range": 1.0}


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
            if sp.closed or not sp.segs or any(seg[0] != "c" for seg in sp.segs):
                continue
            pts = control_points(sp)
            b = bbox_of(pts)
            ends = math.hypot(pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1])
            # an open stroke whose ends are well apart (not a circle)
            if b[2] - b[0] < _BREAK_MAX_PT and b[3] - b[1] < _BREAK_MAX_PT and \
                    ends > _BREAK_ENDS * max(b[2] - b[0], b[3] - b[1]):
                out.append(b)
    return out


_BREAK_MIN_TICKS = 4    # a broken axis has 4 ticks or more
_BREAK_SIDE_MIN = 3     # 3 on one side of the break
_BREAK_SCALE_LO = 0.85  # the two sides' scales within 0.85
_BREAK_SCALE_HI = 1.18  # to 1.18 of each other
_BREAK_GAP = 0.5        # a real gap: half a step or more


def piecewise_axis(pairs: LabelPairs, orient: str, apos: float, *, page: Page) -> PiecewiseMap | None:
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
        m2: LinearMap | LogMap | FuncMap | None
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
    return {"kind": "piecewise", "a": m1["a"], "b": m1["b"], "a2": m2["a"], "b2": m2["b"],
            "cut": cut, "n": n, "resid": max(m1["resid"], m2["resid"]),
            "range": max(vals) - min(vals)}


def duration_axis(pairs: LabelPairs) -> tuple[LabelPairs, LabelPairs | None] | None:
    """Labels that are all durations ('1 min', '1 hour', '1 day') are read
    in the smallest unit among them (the user's rule: an axis labelled in
    minutes, hours and days gives values in minutes; one labelled 1 s ...
    64 h gives seconds).  Returns (the pairs in that unit, the same counted
    in working time - a day of 8 hours, a week of 40 - or None when no label
    is in days or longer); None if the labels are not all durations.

    Charts of the length of tasks place '1 day' at 8 hours and '1 week' at
    40 on a log axis; the caller keeps the reading that fits the ticks."""
    items = getattr(pairs, "items", None)
    if not items or len(items) != len(pairs):
        return None
    found = [duration_parts(tx["text"]) for tx in items]
    parts = [p for p in found if p is not None]
    if len(parts) < len(found):
        return None
    unit = min(u for _, u, _ in parts)
    calendar = LabelPairs([(c, n * u / unit) for (c, _), (n, u, _) in zip(pairs, parts)],
                          pairs.angles, items)
    if all(u == w for _, u, w in parts):
        return calendar, None
    work = LabelPairs([(c, n * w / unit) for (c, _), (n, _, w) in zip(pairs, parts)],
                      pairs.angles, items)
    return calendar, work


def mixed_unit_durations(pairs: LabelPairs) -> bool:
    """Are the labels durations in more than one unit ("2 d", "8 w")?"""
    items = getattr(pairs, "items", None)
    if not items:
        return False
    parts = [duration_parts(tx["text"]) for tx in items]
    return all(p is not None for p in parts) and len({p[1] for p in parts if p is not None}) > 1


_YEAR_MIN = 1000        # a four-digit year: 1000 to 2999


_YEAR_MAX = 2999        # (the latest year)


_MONTH_ROW_FAR = 0.8    # a month row farther than 0.8 of the year row


_MONTH_RUN_STEPS = 0.6  # a year's months span its run of ticks plus 0.6 of a step


def compose_month_axis(pairs: LabelPairs, numeric: list[Text], orient: str, apos: float) -> LabelPairs:
    """Month names on an axis read as 0..11.  When year numbers are written
    beyond the month labels (one per run of months), each tick becomes
    year + month/12; months of runs without a year continue the count."""
    items = getattr(pairs, "items", None)
    if not items or not all(tx.get("month") is not None for tx in items):
        return pairs
    k = 0 if orient == "x" else 1
    ticks = [t for t, _ in pairs]
    months = [int(v) for _, v in pairs]
    # runs: a new run starts where the month number goes down
    runs, cur = [], [0]
    for i in range(1, len(months)):
        if months[i] <= months[i - 1]:
            runs.append(cur)
            cur = []
        cur.append(i)
    runs.append(cur)
    if len(runs) == 1 and not any(_YEAR_MIN <= t["value"] <= _YEAR_MAX for t in numeric
                                  if t.get("month") is None and t["value"] is not None):
        return pairs                                  # plain months 0..11
    far = max(abs((tx["bbox"][1 - k] + tx["bbox"][3 - k]) / 2 - apos) for tx in items)
    years = [t for t in numeric if t.get("month") is None and t["value"] is not None
             and float(t["value"]).is_integer() and _YEAR_MIN <= t["value"] <= _YEAR_MAX
             and abs(t["center"][1 - k] - apos) > far * _MONTH_ROW_FAR]
    # a year is written under its run of months (centred on it, or under
    # its first month), a little beyond the month names
    step = ticks[1] - ticks[0] if len(ticks) > 1 else 10
    run_year = []
    for run in runs:
        lo = min(ticks[i] for i in run) - _MONTH_RUN_STEPS * step
        hi = max(ticks[i] for i in run) + _MONTH_RUN_STEPS * step
        ys = [t for t in years if lo <= t["center"][k] <= hi]
        nearest = min(ys, key=lambda t: abs(t["center"][1 - k] - apos)) if ys else None
        run_year.append(int(cast(float, nearest["value"])) if nearest else None)
    if not any(y is not None for y in run_year):
        out = []
        for r, run in enumerate(runs):
            for i in run:
                out.append((ticks[i], float(months[i] + 12 * r)))
        return LabelPairs(out, pairs.angles, items)
    base = next((y - r for r, y in enumerate(run_year) if y is not None))
    out = []
    for r, run in enumerate(runs):
        ry = run_year[r]
        y = ry if ry is not None else base + r
        for i in run:
            out.append((ticks[i], y + months[i] / 12.0))
    return LabelPairs(out, pairs.angles, items)


def fix_short_year_centuries(pairs: LabelPairs) -> LabelPairs:
    """Short years ('95) next to full years on one axis: give each the
    century that keeps the labels in axis order."""
    items = getattr(pairs, "items", None)
    if not items:
        return pairs
    short = [k for k, tx in enumerate(items) if SHORT_YEAR_RE.fullmatch(text_of(tx).strip())]
    full = [k for k, tx in enumerate(items) if k not in short and _YEAR_MIN <= pairs[k][1] <= _YEAR_MAX]
    if not short or not full:
        return pairs
    out = list(pairs)
    for k in short:
        c, v = out[k]
        yy = int(v) % 100
        best: Any = None
        for cent in (1800, 1900, 2000, 2100):
            cand = cent + yy
            # count full-year labels on the wrong side of this candidate
            bad = sum(1 for f in full if (out[f][0] - c) * (out[f][1] - cand) < 0)
            near = min(abs(out[f][1] - cand) for f in full)
            if best is None or (bad, near) < best[0]:
                best = ((bad, near), cand)
        out[k] = (c, float(best[1]))
    return LabelPairs(out, pairs.angles, items)
