"""Scales other than linear or log, each a function scale: a label value v
is drawn at position c where t(v / mult) = a * c + b for the scale's
transform t (FuncMap).  Fitted (func_fit) only when neither a linear nor
a log scale fits every label (scales.fit_axis).

Every kind is one FuncScale: its fit to the labels, the value at a
transformed value t and the transformed value of a label value.  The
kinds without a parameter, or with one searched for (Box-Cox's lambda,
asinh's linear width), are built here from their transform and its
inverse (ParamScale); symlog, linear within a threshold and logarithmic beyond
it (matplotlib's), has functions of its own.

| kind | t(p) | parameter |
|---|---|---|
| sqrt | sqrt(p) | |
| reciprocal | 1 / p | |
| logit | ln(p / (1 - p)), 0 < p < 1 | |
| probit | the standard normal quantile of p | |
| log1p | log10(1 + p) | |
| asn | arcsin(sqrt(p)), 0 <= p <= 1 (arcsine square root) | |
| atanh | atanh(p), -1 < p < 1 (Fisher's z) | |
| asinh | asinh(p / w) (matplotlib's asinh; ggplot2's pseudo_log(sigma) is w = 2 sigma) | w |
| boxcox | (p^lam - 1) / lam, p > 0 | lam |
| modulus | sign(p) ((abs(p) + 1)^lam - 1) / lam (John and Draper) | lam |
| yj | Yeo and Johnson's transform | lam |
| linlog | p up to T, T + log10(p - T + 1) beyond (one unit a decade: 2503.19548v3-004) | T, one of the labels |

p = v / mult: mult is 100 for probabilities labelled in percent, and an
axis multiplier (x10^n, text.axis_notes) scales it too.  Several kinds
can read the labels alike (Box-Cox with lambda 0.5 is the square root,
asinh and symlog differ little): fits that read every position between
the labels alike are one reading, and the simplest kind (`rank`) names it.
"""

from __future__ import annotations

import math
from collections.abc import Callable, Sequence
from statistics import NormalDist
from typing import Optional

from .geometry import LineFits
from .model import FuncMap, Point

FUNC_MIN = 3           # another scale judged with 3 labels or more (gg-tests sec-axis: 0.1 0.2 0.3 on a probit scale)
_ONE_OFF_MIN = 4       # one label off a linear or log scale: judged when the rest are 4 or more
_PARAM_MIN = 5         # one with a parameter searched for: 5 labels or more (3 free numbers: an affine fit and the parameter)
_FUNC_RESID = 0.003    # fitting every label within 0.003 of the range
_FUNC_BETTER = 5       # and 5 times better than the next other reading
_SAME_READING = 0.003  # two fits read alike: every position between the labels within 0.3% of their range
_SAME_SAMPLES = 41     # (judged at 41 positions)
_PARAM_GRID = 60       # a parameter searched on 60 points of its range
_PARAM_REFINE = 40     # then narrowed by 40 golden-section steps
_LAMBDA_LO = -3.0      # Box-Cox family lambdas from -3 ...
_LAMBDA_HI = 3.0       # ... to 3
_LAMBDA_ZERO = 1e-6    # (lambda 0: the log's limit)
_WIDTH_DECADES = 3     # asinh widths from 3 decades under the smallest label size to its largest
_LINLOG_SIDE = 2       # linlog: two labels or more on either side of its threshold (2503.19548v3-004: 4 below 5, 4 over it)

_NORMAL = NormalDist()
Transform = Callable[[float, float], Optional[float]]   # (p, parameter) -> t, or None outside the domain
Inverse = Callable[[float, float], float]            # (t, parameter) -> p


class ScaleFits:
    """Fits of t = a * c + b by least squares at the same positions c."""

    __slots__ = ("cs", "lines")

    def __init__(self, cs: list[float]) -> None:
        self.cs, self.lines = tuple(cs), LineFits(cs)

    def fit(self, ts: list[float]) -> tuple[float, float, float] | None:
        """(a, b, largest residual as a share of the range of t), or None."""
        if len(ts) != len(self.cs):
            raise ValueError(f"{len(ts)} values at {len(self.cs)} places")
        rng = max(ts) - min(ts)
        line = self.lines.line(ts) if rng > 0 else None
        if line is None:
            return None
        a, b = line
        return a, b, max(abs(a * c + b - t) for c, t in zip(self.cs, ts)) / rng


def golden_min(f: Callable[[float], float], lo: float, hi: float, steps: int) -> float:
    """The x in [lo, hi] where f is least, by golden-section search
    (f taken as having one minimum there)."""
    g = (math.sqrt(5) - 1) / 2
    for _ in range(steps):
        m1, m2 = hi - g * (hi - lo), lo + g * (hi - lo)
        if f(m1) < f(m2):
            hi = m2
        else:
            lo = m1
    return (lo + hi) / 2


class FuncScale:
    """One kind of function scale: `fit(pairs)` its best fit to the
    (position, label value) pairs as a FuncMap, or None when the labels
    cannot be on it; `value(m, t)` the label value at transformed value t
    of a FuncMap of the kind and `transform(m, v)` the transformed value
    of label value v (None outside the domain).  `rank`: the simpler kind
    names a reading several kinds share (lower is simpler)."""

    __slots__ = ("fit", "name", "rank", "transform", "value")

    def __init__(self, name: str, fit: Callable[[list[Point]], FuncMap | None],
                 value: Callable[[FuncMap, float], float],
                 transform: Callable[[FuncMap, float], float | None], rank: int) -> None:
        self.name, self.fit, self.value, self.transform, self.rank = name, fit, value, transform, rank


def _one(m: FuncMap) -> float:
    """The one parameter of a FuncMap of a ParamScale kind (0 for none)."""
    return m["params"][0] if m["params"] else 0.0


class ParamScale(FuncScale):
    """A kind built from its transform and inverse, on p = v / mult for
    each of `mults`, with no parameter (`params` None) or one searched for
    over the candidates `params(ps)` gives for the labels' p values, then
    narrowed by golden section between the best candidate's neighbours."""

    __slots__ = ("forward", "inverse", "mults", "params")

    def __init__(self, name: str, forward: Transform, inverse: Inverse, rank: int,
                 params: Callable[[list[float]], list[float]] | None = None,
                 mults: Sequence[float] = (1.0,)) -> None:
        self.forward, self.inverse, self.params, self.mults = forward, inverse, params, tuple(mults)
        super().__init__(name, self._fit, self._value, self._transform, rank)

    def _value(self, m: FuncMap, t: float) -> float:
        try:
            return self.inverse(t, _one(m)) * m["mult"]
        except (ValueError, OverflowError, ZeroDivisionError):
            return math.nan             # (beyond the scale's range: a stray mark)

    def _transform(self, m: FuncMap, v: float) -> float | None:
        return self._t(v / m["mult"], _one(m))

    def _t(self, p: float, q: float) -> float | None:
        try:
            return self.forward(p, q)
        except (ValueError, OverflowError, ZeroDivisionError):
            return None

    def _fit_at(self, at: ScaleFits, ps: list[float], q: float) -> tuple[float, float, float] | None:
        ts: list[float] = []
        for p in ps:
            t = self._t(p, q)
            if t is None:
                return None
            ts.append(t)
        return at.fit(ts)

    def _fit(self, pairs: list[Point]) -> FuncMap | None:
        if self.params is not None and len(pairs) < _PARAM_MIN:
            return None
        at = ScaleFits([c for c, _ in pairs])
        vals = [v for _, v in pairs]
        best: tuple[float, float, float, float, float] | None = None    # (resid, a, b, mult, param)
        for mult in self.mults:
            if mult != 1.0 and max(abs(v) for v in vals) <= 1:
                continue                # (percent: labels over 1)
            ps = [v / mult for v in vals]
            for q in self._best_param(at, ps):
                fit = self._fit_at(at, ps, q)
                if fit is not None and (best is None or fit[2] < best[0]):
                    best = (fit[2], fit[0], fit[1], mult, q)
        if best is None:
            return None
        resid, a, b, mult, q = best
        return FuncMap(kind="func", fn=self.name, mult=mult, a=a, b=b, n=len(pairs), resid=resid,
                       range=max(vals) - min(vals), params=() if self.params is None else (q,))

    def _best_param(self, at: ScaleFits, ps: list[float]) -> list[float]:
        """The parameter to fit with: [0.0] for none; else the best of the
        candidates, narrowed between its neighbours ([] when none fits)."""
        if self.params is None:
            return [0.0]
        grid = self.params(ps)
        scored = [(fit[2], i) for i, q in enumerate(grid) if (fit := self._fit_at(at, ps, q)) is not None]
        if not scored:
            return []
        _r, i = min(scored)
        lo, hi = grid[max(i - 1, 0)], grid[min(i + 1, len(grid) - 1)]

        def resid(q: float) -> float:
            fit = self._fit_at(at, ps, q)
            return math.inf if fit is None else fit[2]
        return [grid[i], golden_min(resid, lo, hi, _PARAM_REFINE)]


def _lambdas(_ps: list[float]) -> list[float]:
    """Box-Cox family lambdas: -3 to 3, 0 left out (the log's limit, a
    lambda next to it standing in)."""
    step = (_LAMBDA_HI - _LAMBDA_LO) / _PARAM_GRID
    return [q for q in (_LAMBDA_LO + i * step for i in range(_PARAM_GRID + 1)) if abs(q) > _LAMBDA_ZERO]


def _widths(ps: list[float]) -> list[float]:
    """asinh linear widths: log-spaced from 3 decades under the smallest
    non-zero label size to the largest."""
    mags = [abs(p) for p in ps if p != 0]
    if not mags:
        return []
    lo, hi = math.log10(min(mags)) - _WIDTH_DECADES, math.log10(max(mags))
    return [10 ** (lo + (hi - lo) * i / _PARAM_GRID) for i in range(_PARAM_GRID + 1)]


def _boxcox(p: float, lam: float) -> float | None:
    if p <= 0:
        return None
    return (math.pow(p, lam) - 1) / lam


def _boxcox_inv(t: float, lam: float) -> float:
    return math.pow(lam * t + 1, 1 / lam)


def _modulus(p: float, lam: float) -> float:
    return math.copysign((math.pow(abs(p) + 1, lam) - 1) / lam, p)


def _modulus_inv(t: float, lam: float) -> float:
    return math.copysign(math.pow(lam * abs(t) + 1, 1 / lam) - 1, t)


def _yj(p: float, lam: float) -> float:
    if p >= 0:
        return (math.pow(p + 1, lam) - 1) / lam
    if abs(2 - lam) <= _LAMBDA_ZERO:
        return -math.log1p(-p)
    return -(math.pow(1 - p, 2 - lam) - 1) / (2 - lam)


def _yj_inv(t: float, lam: float) -> float:
    if t >= 0:
        return math.pow(lam * t + 1, 1 / lam) - 1
    if abs(2 - lam) <= _LAMBDA_ZERO:
        return -math.expm1(-t)
    return 1 - math.pow(1 - (2 - lam) * t, 1 / (2 - lam))


def _thresholds(ps: list[float]) -> list[float]:
    """linlog's thresholds: the labels with two or more below them (the
    linear stretch) and two or more over them."""
    return sorted(p for p in ps if p > 0)[_LINLOG_SIDE - 1:-_LINLOG_SIDE]


def _linlog(p: float, thr: float) -> float:
    return p if p <= thr else thr + math.log10(p - thr + 1)


def _linlog_inv(t: float, thr: float) -> float:
    return t if t <= thr else thr - 1 + math.pow(10, t - thr)


def _open_unit(f: Callable[[float], float]) -> Transform:
    """A transform of p in (0, 1) only."""
    return lambda p, _q: f(p) if 0 < p < 1 else None


def _logistic(t: float) -> float:
    return 1.0 / (1.0 + math.exp(-t)) if t > -700 else 0.0


_NICE_WIDTH = 0.005    # an asinh width set by hand: 1, 2 or 5 times a power of ten within 0.5% (mpltest-symlog-few: asinh would need 1.09)


def nice_width(w: float, within: float) -> bool:
    """1, 2 or 5 times a power of ten, within a fraction."""
    m = w / 10 ** math.floor(math.log10(w))
    return any(abs(m - k) <= within * k for k in (1, 2, 5, 10))


# the symmetrical log scale: log10 of |v| beyond a threshold lt either
# side of 0, linear within it
_SYMLOG_MIN = 4        # a symlog scale judged with 4 labels or more
_SYMLOG_MIN_PLAIN = 5  # (5 unless they are 0 and decades)
_SYMLOG_REFINE = 60    # golden-section steps narrowing its threshold
_SYMLOG_EXACT = 1e-6   # (not narrowed when the grid fits within 1e-6
_SYMLOG_GAIN = 0.5     # and only to halve the residual)
_SYMLOG_GRID = 120     # linear-part thresholds tried between the labels
_SYMLOG_ZERO = 1e-6    # a symlog value within 1e-6 of lt of 0 is 0
_SYMLOG_K = 10 / 9     # its linear part as long as matplotlib draws it unless told (linscale 1): 1 / (1 - 1/10) decades (mpltest-symlog-few)
_SYMLOG_K_SAME = 0.005  # stress-symlog-one-sided: that length within 0.5% (0.0)
_SYMLOG_FEW = (3, 5)   # labels that leave its threshold and that length open: 0, a decade and the next, on one side or both (mpltest-symlog-few: 5)
_SYMLOG_NICE = 0.005   # of three labels only when its threshold is 1, 2 or 5 times a power of ten within 0.5%


def _symlog_t(v: float, lt: float, k: float) -> float:
    """symlog transform: sign(v) * (k + log10(|v| / lt)) beyond lt, k * v /
    lt within (matplotlib's SymmetricalLogScale, scaled)."""
    if abs(v) >= lt:
        return math.copysign(k + math.log10(abs(v) / lt), v)
    return k * v / lt


def _nice_magnitude(v: float) -> bool:
    """1, 2 or 5 times a power of ten (symlog labels)."""
    e = math.floor(math.log10(v) + 1e-9)
    m = v / 10 ** e
    return any(abs(m - k) < 1e-6 for k in (1, 2, 5, 10))


def _symlog_fit(pairs: list[Point]) -> FuncMap | None:
    """The best symlog fit, or None when the labels
    cannot be a symlog scale's: 5 or more (4 when they are 0 and decades), 1, 2 or 5 times a power of ten
    or 0, some negative or 0 (else a log scale serves), spanning 2 decades
    or more.  For each threshold lt tried, c = p * u + q * w + r is linear
    in (p, q, r) with u = sign(v) log10(|v| / lt) (0 within lt) and w =
    sign(v) beyond lt, v / lt within: then t = u + k w with k = q / p."""
    vals = [v for _, v in pairs]
    mags = sorted({abs(v) for v in vals if v != 0})
    if len(pairs) < _SYMLOG_MIN or len(mags) < 2 or all(v > 0 for v in vals) or \
            not all(_nice_magnitude(m) for m in mags) or mags[-1] < 100 * mags[0]:
        return _symlog_few(pairs)
    if len(pairs) < _SYMLOG_MIN_PLAIN and not all(
            abs(math.log10(m) - round(math.log10(m))) < 1e-9 for m in mags):
        return None                       # (four labels: 0 and decades only)

    at_labels = ScaleFits([c for c, _ in pairs])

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
        fit = at_labels.fit([_symlog_t(v, lt, k) for v in vals])
        return None if fit is None else (fit[0], fit[1], fit[2], lt, k)

    lo, hi = math.log10(mags[0]) - 2, math.log10(mags[-1])
    grid = sorted({math.log10(m) for m in mags} |
                  {lo + (hi - lo) * i / _SYMLOG_GRID for i in range(_SYMLOG_GRID + 1)}, reverse=True)
    best, at = None, 0
    # (largest first: when every label lies beyond lt, all lt up to the
    # smallest label fit alike - matplotlib puts a tick at lt itself)
    for i, e in enumerate(grid):
        f = trial(10 ** e)
        if f is not None and (best is None or f[2] < best[2] - 1e-12):
            best, at = f, i
    if best is None or best[2] <= _SYMLOG_EXACT:
        return None if best is None else _as_map(best, pairs)
    # a label within lt (matplotlib's default lt 2 holds the label 1)
    # places lt between grid points: narrowed by golden section
    a_e, b_e = grid[min(at + 1, len(grid) - 1)], grid[max(at - 1, 0)]

    def resid(e: float) -> float:
        f = trial(10 ** e)
        return math.inf if f is None else f[2]
    f = trial(10 ** golden_min(resid, a_e, b_e, _SYMLOG_REFINE))
    # (a real gain only: where every lt fits alike, rounding noise would
    # pull lt off the label it stands on)
    return _as_map(f if f is not None and f[2] < _SYMLOG_GAIN * best[2] else best, pairs)


def _symlog_few(pairs: list[Point]) -> FuncMap | None:
    """The symlog fit of labels 0, a decade and the next one only, on both
    sides of 0 (-10, -1, 0, 1, 10) or one: they give one ratio for two
    unknowns, so the linear part is taken as long as matplotlib draws it by
    default, which leaves the threshold (mpltest-symlog-few: linthresh 2
    and 20)."""
    mags = sorted({abs(v) for _, v in pairs if v != 0})
    if len(pairs) not in _SYMLOG_FEW or len(mags) != 2 or abs(mags[1] / mags[0] - 10) > 1e-6 or \
            abs(math.log10(mags[0]) - round(math.log10(mags[0]))) > 1e-9:
        return None
    at = {v: c for c, v in pairs}
    if len(at) != len(pairs) or 0 not in at:
        return None
    # Both decades must be on the same side. With five distinct labels
    # both sides are complete, so keep using the positive side.
    if mags[0] in at and mags[1] in at:
        side = 1
    elif -mags[0] in at and -mags[1] in at:
        side = -1
    else:
        return None
    far = at[side * mags[1]] - at[0]
    if far == 0:
        return None
    want = (at[side * mags[0]] - at[0]) / far        # (how far out the first decade stands)
    lo, hi = math.log10(mags[0]) - 2, math.log10(mags[1])

    def ratio(e: float) -> float:
        lt = 10 ** e
        return _symlog_t(mags[0], lt, _SYMLOG_K) / _symlog_t(mags[1], lt, _SYMLOG_K)
    # (falling as the threshold rises: halved down to it)
    if not ratio(hi) < want < ratio(lo):
        return None
    for _ in range(_SYMLOG_REFINE):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if ratio(mid) > want else (lo, mid)
    lt = 10 ** ((lo + hi) / 2)
    fit = ScaleFits([c for c, _ in pairs]).fit([_symlog_t(v, lt, _SYMLOG_K) for _, v in pairs])
    if fit is None or (len(pairs) == min(_SYMLOG_FEW) and not nice_width(lt, _SYMLOG_NICE)):
        return None
    return _as_map((fit[0], fit[1], fit[2], lt, _SYMLOG_K), pairs)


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


def _as_map(fit: tuple[float, float, float, float, float], pairs: list[Point]) -> FuncMap:
    """A symlog fit (a, b, resid, lt, k) as a FuncMap."""
    a, b, resid, lt, k = fit
    vals = [v for _, v in pairs]
    return FuncMap(kind="func", fn="symlog", mult=1.0, a=a, b=b, n=len(pairs), resid=resid,
                   range=max(vals) - min(vals), params=(lt, k))


def _symlog_value(m: FuncMap, t: float) -> float:
    """The label value at transformed value t of a symlog FuncMap (its
    threshold lt in units of v / mult)."""
    lt, k = m["params"]
    if abs(t) >= k:
        try:
            return math.copysign(lt * 10 ** (abs(t) - k), t) * m["mult"]
        except OverflowError:
            return math.copysign(math.inf, t)
    v = t * lt / k
    return 0.0 if abs(v) < _SYMLOG_ZERO * lt else v * m["mult"]     # (fitting noise at 0)


def _symlog_transform(m: FuncMap, v: float) -> float | None:
    """The transformed value of label value v on a symlog FuncMap."""
    lt, k = m["params"]
    return _symlog_t(v / m["mult"], lt, k)


_SYMLOG_RANK = 3       # symlog named before Box-Cox and after asinh when both read the labels alike


# the kinds, simplest first (rank: the simpler names a shared
# reading)
FUNC_SCALES: list[FuncScale] = [
    ParamScale("sqrt", lambda p, _q: math.sqrt(p) if p >= 0 else None,
               lambda t, _q: math.copysign(t * t, t), 1),
    ParamScale("reciprocal", lambda p, _q: 1.0 / p if p != 0 else None,
               lambda t, _q: 1.0 / t if t != 0 else math.inf, 1),
    ParamScale("logit", _open_unit(lambda p: math.log(p / (1 - p))), lambda t, _q: _logistic(t), 1,
               mults=(1.0, 100.0)),
    ParamScale("probit", _open_unit(_NORMAL.inv_cdf), lambda t, _q: _NORMAL.cdf(t), 1, mults=(1.0, 100.0)),
    ParamScale("log1p", lambda p, _q: math.log10(1 + p) if p > -1 else None,
               lambda t, _q: math.pow(10, t) - 1, 2),
    ParamScale("asn", lambda p, _q: math.asin(math.sqrt(p)) if 0 <= p <= 1 else None,
               lambda t, _q: math.sin(min(max(t, 0.0), math.pi / 2)) ** 2, 2, mults=(1.0, 100.0)),
    ParamScale("atanh", lambda p, _q: math.atanh(p) if -1 < p < 1 else None, lambda t, _q: math.tanh(t), 2),
    ParamScale("asinh", lambda p, w: math.asinh(p / w), lambda t, w: w * math.sinh(t), 3, params=_widths),
    ParamScale("boxcox", _boxcox, _boxcox_inv, 4, params=_lambdas),
    ParamScale("modulus", _modulus, _modulus_inv, 5, params=_lambdas),
    ParamScale("yj", _yj, _yj_inv, 5, params=_lambdas),
    ParamScale("linlog", _linlog, _linlog_inv, 6, params=_thresholds),
    FuncScale("symlog", _symlog_fit, _symlog_value, _symlog_transform, _SYMLOG_RANK),
]


# linear and log scales as function scales: a family member that reads
# the labels as one of them does (Box-Cox with lambda 1 or 0) is no
# other scale (func_fit)
_PLAIN: list[FuncScale] = [
    ParamScale("linear", lambda p, _q: p, lambda t, _q: t, 0),
    ParamScale("log", lambda p, _q: math.log10(p) if p > 0 else None, lambda t, _q: math.pow(10, t), 0),
]


def _kind(fn: str) -> FuncScale:
    for fs in (*FUNC_SCALES, *_PLAIN):
        if fs.name == fn:
            return fs
    raise KeyError(f"no function scale {fn}")


_PARAM_NAMES = {"asinh": "width", "boxcox": "lambda", "modulus": "lambda", "yj": "lambda", "linlog": "linthresh"}


def func_parameters(m: FuncMap) -> dict[str, float]:
    """A FuncMap's parameters by name, in label units where they have
    units (asinh's width, symlog's linear threshold): for the JSON
    report."""
    if m["fn"] == "symlog":
        return {"linthresh": m["params"][0] * m["mult"]}
    if not m["params"]:
        return {}
    q = m["params"][0]
    name = _PARAM_NAMES.get(m["fn"], "parameter")
    return {name: q * m["mult"] if name in ("width", "linthresh") else q}


def func_value(m: FuncMap, t: float) -> float:
    """The label value at transformed value t of a FuncMap."""
    return _kind(m["fn"]).value(m, t)


def func_transform(m: FuncMap, v: float) -> float | None:
    """The transformed value t of label value v on a FuncMap (None outside
    its domain)."""
    return _kind(m["fn"]).transform(m, v)


def _same_reading(m1: FuncMap, m2: FuncMap, cs: list[float]) -> bool:
    """Do two fits read every position between the labels alike (within
    0.3% of the labels' range)?"""
    lo, hi = min(cs), max(cs)
    tol = _SAME_READING * max(m1["range"], 1e-300)
    for i in range(_SAME_SAMPLES):
        c = lo + (hi - lo) * i / (_SAME_SAMPLES - 1)
        v1, v2 = func_value(m1, m1["a"] * c + m1["b"]), func_value(m2, m2["a"] * c + m2["b"])
        if not (abs(v1 - v2) <= tol):          # (nan: no)
            return False
    return True


_PSEUDO = ParamScale("asinh", lambda p, w: math.asinh(p / w), lambda t, w: w * math.sinh(t), 3, params=lambda _ps: [2.0])
_PSEUDO_MIN = 5         # 0 and four decades or more (Maj-Petr_PhD-154: 7)
_PSEUDO_RESID = 1e-4    # every label within 0.0001 of the range (0.000009)
_PSEUDO_BETTER = 5      # five times nearer than on a log scale with its 1 called 0 (71)


def _pseudo_log(pairs: list[Point]) -> FuncMap | None:
    """ggplot2's pseudo-log scale as it comes (sigma 1), labelled 0 and
    decades: 10 stands 1.0043 decades over the 0 and 100 2.00004 - a hair
    off the log scale whose 1 is called 0 (the user's Maj-Petr_PhD-154: 18.63
    and 37.10 pt, a decade 18.55; its bars are then whole numbers, 1, 4, 5)."""
    vals = [v for _c, v in pairs]
    if len(pairs) < _PSEUDO_MIN or 0 not in vals or any(v < 0 or v > 0 and (v < 1 or abs(math.log10(v) - round(math.log10(v))) > _SYMLOG_ZERO) for v in vals):
        return None
    m = _PSEUDO.fit(pairs)
    plain = _PLAIN[1].fit([(c, v or 1.0) for c, v in pairs]) if 1 not in vals else None
    return m if m is not None and m["resid"] <= _PSEUDO_RESID and (plain is None or _PSEUDO_BETTER * m["resid"] < plain["resid"]) else None


def func_fit(pairs: Sequence[Point]) -> FuncMap | None:
    """The function scale fitting every label: the best fit of every kind
    (FUNC_SCALES), accepted when it fits each label within 0.3% of the
    range, with 3 labels or more (5 for a kind with a parameter), and the
    fits within 5 times its residual read the labels' span alike (logit
    and probit look alike over a few labels and part over more; Box-Cox
    with lambda 0.5 is the square root): then the simplest kind among
    them names the scale (none when a linear or log scale reads them
alike: scales.fit_axis's, or all labels but one do).  Made for mpl-scale-symlog, -logit, -probit,
    -sqrt, -reciprocal and the mpl-scale-funcs cases; None otherwise."""
    pairs = list(pairs)
    if len(pairs) < FUNC_MIN or len({v for _, v in pairs}) < len(pairs):
        return None
    if (pseudo := _pseudo_log(pairs)) is not None:
        return pseudo
    fits: list[tuple[float, int, FuncMap]] = []
    for fs in (*FUNC_SCALES, *_PLAIN):
        m = fs.fit(pairs)
        if m is not None:
            fits.append((m["resid"], fs.rank, m))
    if not fits:
        return None
    fits.sort(key=lambda f: f[0])
    resid, _rank, best = fits[0]
    if resid > _FUNC_RESID:
        return None
    cs = [c for c, _ in pairs]
    near = [f for f in fits[1:] if f[0] < _FUNC_BETTER * resid]
    if any(not _same_reading(best, m, cs) for _r, _k, m in near):
        return _asinh_or_symlog([best, *(m for _r, _k, m in near)])
    alike = [f for f in [fits[0], *near] if f[0] <= _FUNC_RESID]
    m = min(alike, key=lambda f: (f[1], f[0]))[2]
    if any(f[2]["fn"] in ("linear", "log") for f in alike) or _one_label_off(pairs) and not _zero_as_drawn(m, pairs):
        return None
    return m


def _zero_as_drawn(m: FuncMap, pairs: list[Point]) -> bool:
    """Is it the label 0 that leaves the logarithmic scale of the others,
    as far below the first of them as matplotlib's symlog puts it unless
    told?  Then it is no stray (labels 0, 1, 10, 100, 1000 of an axis from
    0 up, stress-symlog-one-sided: 1.1111 decades)."""
    return m["fn"] == "symlog" and abs(m["params"][1] - _SYMLOG_K) <= _SYMLOG_K_SAME * _SYMLOG_K and \
        any(v == 0 for _c, v in pairs) and all(v >= 0 for _c, v in pairs)


def _asinh_or_symlog(fits: list[FuncMap]) -> FuncMap | None:
    """Of an asinh and a symlog scale that fit the few labels alike and
    read the stretches between them apart (labels -10, -1, 0, 1, 10: one
    ratio, which either meets): the one whose width is a round number, the
    commoner symlog when both are or neither.  None for any other fits."""
    by = {m["fn"]: m for m in fits}
    if "symlog" not in by or not {"asinh"} <= set(by) <= {"asinh", "symlog", "modulus"}:
        return None                     # (a modulus scale, too, meets any such ratio)
    round_asinh, round_symlog = (nice_width(m["params"][0] * m["mult"], _NICE_WIDTH) for m in (by["asinh"], by["symlog"]))
    return by["asinh"] if round_asinh and not round_symlog else by["symlog"]


def _one_label_off(pairs: list[Point]) -> bool:
    """Do all labels but one fit a linear or log scale?  Then that one
    label alone bends the scale: a stray or a label set apart (gnuplot's 0
    at the foot of a log scale: langdon_2022_TELO-019, fitted by asinh
    with a narrow width).  Judged only when the rest are 4 or more (three
    labels of logit's 0.1, 0.5, 0.9 are evenly spaced)."""
    if len(pairs) <= _ONE_OFF_MIN:
        return False
    for i in range(len(pairs)):
        rest = pairs[:i] + pairs[i + 1:]
        for fs in _PLAIN:
            m = fs.fit(rest)
            if m is not None and m["resid"] <= _FUNC_RESID:
                return True
    return False
