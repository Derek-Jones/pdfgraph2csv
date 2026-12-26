"""matplotlib's habits: the symmetrical log scale (`symlog`: log10 of |v|
beyond a threshold lt either side of 0, linear within it), which no other
program draws.

Plugged in as a function scale kind (funcscales.FUNC_SCALES), after the
built-in ones.
"""

from __future__ import annotations

import math

from ...funcscales import FUNC_SCALES, FuncScale, golden_min, lsq_fit, nice_width
from ...model import FuncMap, Point
from ...rules import plug

_SYMLOG_MIN = 4        # a symlog scale judged with 4 labels or more
_SYMLOG_MIN_PLAIN = 5  # (5 unless they are 0 and decades)
_SYMLOG_REFINE = 60    # golden-section steps narrowing its threshold
_SYMLOG_EXACT = 1e-6   # (not narrowed when the grid fits within 1e-6
_SYMLOG_GAIN = 0.5     # and only to halve the residual)
_SYMLOG_GRID = 120     # linear-part thresholds tried between the labels
_SYMLOG_ZERO = 1e-6    # a symlog value within 1e-6 of lt of 0 is 0
_SYMLOG_K = 10 / 9     # its linear part as long as matplotlib draws it unless told (linscale 1): 1 / (1 - 1/10) decades (mpltest-symlog-few)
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
            abs(math.log10(mags[0]) - round(math.log10(mags[0]))) > 1e-9 or not any(v == 0 for _, v in pairs) or \
            len({v for _, v in pairs}) != len(pairs) or any(v < 0 for _, v in pairs) != (len(pairs) == max(_SYMLOG_FEW)):
        return None
    at = {v: c for c, v in pairs}
    side = 1 if mags[0] in at and mags[1] in at else -1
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
    fit = lsq_fit([c for c, _ in pairs], [_symlog_t(v, lt, _SYMLOG_K) for _, v in pairs])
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


def symlog_value(m: FuncMap, t: float) -> float:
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


def symlog_transform(m: FuncMap, v: float) -> float | None:
    """The transformed value of label value v on a symlog FuncMap."""
    lt, k = m["params"]
    return _symlog_t(v / m["mult"], lt, k)


_SYMLOG_RANK = 3       # symlog named before Box-Cox and after asinh when both read the labels alike


def install() -> None:
    """Plug matplotlib's habits into the analysis."""
    plug(FUNC_SCALES, FuncScale("symlog", _symlog_fit, symlog_value, symlog_transform, _SYMLOG_RANK),
         "matplotlib")
