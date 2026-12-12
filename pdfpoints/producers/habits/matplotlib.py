"""matplotlib's habits: the symmetrical log scale (`symlog`: log10 of |v|
beyond a threshold lt either side of 0, linear within it), which no other
program draws.

Plugged in as a scale kind (scales.FUNC_SCALES), tried after sqrt,
reciprocal, logit and probit.
"""

from __future__ import annotations

import math

from ...model import FuncMap, Point
from ...rules import plug
from ...scales import FUNC_SCALES, FuncScale, lsq_fit

_SYMLOG_MIN = 4        # a symlog scale judged with 4 labels or more
_SYMLOG_MIN_PLAIN = 5  # (5 unless they are 0 and decades)
_SYMLOG_REFINE = 60    # golden-section steps narrowing its threshold
_SYMLOG_EXACT = 1e-6   # (not narrowed when the grid fits within 1e-6
_SYMLOG_GAIN = 0.5     # and only to halve the residual)
_SYMLOG_GRID = 120     # linear-part thresholds tried between the labels
_SYMLOG_ZERO = 1e-6    # a symlog value within 1e-6 of lt of 0 is 0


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
        fit = lsq_fit([c for c, _ in pairs], [_symlog_t(v, lt, k) for v in vals])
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


def symlog_value(m: FuncMap, t: float) -> float:
    """The label value at transformed value t of a symlog FuncMap."""
    lt, k = m.get("lt", 1.0), m.get("k", 1.0)
    if abs(t) >= k:
        try:
            return math.copysign(lt * 10 ** (abs(t) - k), t)
        except OverflowError:
            return math.copysign(math.inf, t)
    v = t * lt / k
    return 0.0 if abs(v) < _SYMLOG_ZERO * lt else v     # (fitting noise at 0)


def symlog_transform(m: FuncMap, v: float) -> float | None:
    """The transformed value of label value v on a symlog FuncMap."""
    return _symlog_t(v, m.get("lt", 1.0), m.get("k", 1.0))


def install() -> None:
    """Plug matplotlib's habits into the analysis."""
    plug(FUNC_SCALES, FuncScale("symlog", _symlog_fit, symlog_value, symlog_transform), "matplotlib",
         "FUNC_SCALES")
