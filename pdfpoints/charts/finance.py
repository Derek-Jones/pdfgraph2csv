"""Price charts: candlestick and OHLC charts, a day's prices drawn as a
high-low stroke with a body (open to close) or with two ticks (open left,
close right).
"""

from __future__ import annotations

from typing import Any, Callable

from ..geometry import height, median, mid_x, vertices, width
from ..model import RGB, Bar, Box, GraphOut, Path, Point, Shape, Symbol

PRICE_SHAPES: tuple[Shape, ...] = ("candle-high", "candle-body", "candle-low", "ohlc-open", "ohlc-high", "ohlc-low", "ohlc-close")
_DAYS_MIN = 5          # a price chart has five days or more
_ON_STROKE_PT = 0.5    # a body or tick on its high-low stroke: within 0.5 pt
_UPRIGHT_PT = 0.05     # a high-low stroke upright within 0.05 pt
_TICK_MAX_FRAC = 0.6   # a tick at most 0.6 of the spacing between days long
_DAYS_SHARE = 0.8      # bodies or tick pairs on 80% of the strokes
_CAP_CENTRE_FRAC = 0.1  # cheyette2024limited-010-12: a level stroke centred on its upright, within a tenth of its length (0.0), is an error bar's cap
_DAYS_MAX = 5000       # (more upright strokes: no price chart - plus markers, ESEUR-102's 81 942)
_WICK_SHARE = 0.5      # half the candles or more with a wick past their body
_APART_SHARE = 0.5     # and half the bodies or more apart from the next (heat map tiles abut)
_GRID_EDGE_FRAC = 0.01 # an upright reaching both plot edges (within 1% of its height): a grid line
_SAME_BODY_SHARE = 0.8 # 80% of the bodies or more one height (not zero): markers on error bars
_ONE_FOOT_PT = 0.1       # green-fuzzing-011: bodies standing on one level within 0.1 pt (0.0) are bars
_BODY_MIN_PT = 0.3     # a candle's body is over 0.3 pt wide (EAST_2017_paper_4-006: dots of 0.06 pt)


def _segments(p: Path) -> list[tuple[tuple[float, float], tuple[float, float]]]:
    """The straight two-point strokes of a path (a LineCollection draws
    each as a subpath of its own)."""
    out: list[tuple[Point, Point]] = []
    if not p.stroke:
        return out
    for sp in p.subpaths:
        q = vertices(sp)
        if len(q) == 2 and not sp.segs.has_curves():
            out.append((q[0], q[1]))
    return out


def _bodies(p: Path) -> list[Box]:
    """The filled axis-aligned rectangles of a path (a zero-height one, a
    doji's body, too)."""
    out: list[Box] = []
    if not p.fill:
        return out
    for sp in p.subpaths:
        if sp.segs.has_curves():
            continue
        q = vertices(sp)
        if not 4 <= len(q) <= 5:
            continue
        xs, ys = sorted({round(v[0], 3) for v in q}), sorted({round(v[1], 3) for v in q})
        if len(xs) == 2 and len(ys) <= 2:
            out.append((xs[0], ys[0], xs[1], ys[-1]))
    return out


def _day(shape: Shape, x: float, y: float, rgb: RGB | None, idx: int) -> Symbol:
    """One price of a day (a wick end, an open or close tick): a whole
    Symbol record (a partial one, completed by copying, broke typeguard on
    osdi23-berger pages 8 and 11)."""
    return Symbol(shape=shape, cx=x, cy=y, size=0.0, filled=True, rgb=rgb, idx=idx)


def _cap(level: tuple[float, float, float, int], x: float) -> bool:
    """Does a level stroke stand across the upright at x, no open or close
    tick on one side of it (caps 0.9 pt wide, both their ends within the
    tolerance of the upright: cheyette2024limited-010-12)?"""
    return abs((level[0] + level[1]) / 2 - x) <= _CAP_CENTRE_FRAC * (level[1] - level[0])


def find_price_days(graph: GraphOut, paths: list[Path]) -> tuple[list[Symbol], list[Box]]:
    """The days of a candlestick or OHLC chart (mpl-candlestick,
    mpl-ohlc): upright strokes within the plot (the high-low lines), five
    or more, 80% of them each with either a filled rectangle centred on it
    (within 0.5 pt) and inside its span - a candle's body - or a short
    level stroke leaving it to the left and one to the right (at most 0.6
    of the spacing between days long) - the open and close ticks.  A
    candle gives three points: `candle-high` and `candle-low` at the
    stroke's ends and `candle-body` at its body's top, with the bottom in
    floor_y (y "min,max": which end is the open the colour alone says).
    An OHLC day gives four: `ohlc-open` and `ohlc-close` at the ticks,
    `ohlc-high` and `ohlc-low` at the stroke's ends.  Candles need wicks
    past their bodies (half of them) and bodies that no other filled
    rectangle touches at the sides, or above or below as wide (half of
    them): a heat map's tiles abut.  (Box plots, whose boxes and
    whiskers look like candles, are read first: charts.assemble.)  Over 5000 upright strokes are no
    price chart (plus markers).  An upright reaching from the plot's bottom
    edge to its top (within 1% of its height) is a grid line, not a day:
    osdi23-berger page 8's white grid lines, one at each x tick, made the
    py-spy squares on them candle bodies.  Bodies of one height (80% of
    them, not zero) are markers on error bars, not candles; so are OHLC days
    whose open and close are level, their ticks of one length (80% of
    them: plus markers).  Returns the points
    and the bodies' boxes ([] and [] for no price chart)."""
    if graph.get("rot"):
        return [], []
    x0, y0, x1, y1 = graph["rect"]
    tol = _ON_STROKE_PT
    edge = max(tol, _GRID_EDGE_FRAC * (y1 - y0))
    ups: list[tuple[float, float, float, RGB | None, int]] = []
    levels: list[tuple[float, float, float, int]] = []
    bodies: list[tuple[Box, RGB | None, int]] = []
    for p in paths:
        for a, b in _segments(p):
            if not all(x0 - tol <= v[0] <= x1 + tol and y0 - tol <= v[1] <= y1 + tol for v in (a, b)):
                continue
            if abs(a[0] - b[0]) <= _UPRIGHT_PT and abs(a[1] - b[1]) > _UPRIGHT_PT:
                if min(a[1], b[1]) <= y0 + edge and max(a[1], b[1]) >= y1 - edge:
                    continue             # (a grid line, not a high-low stroke: osdi23-berger p8)
                ups.append(((a[0] + b[0]) / 2, min(a[1], b[1]), max(a[1], b[1]), p.stroke_rgb, p.idx))
            elif abs(a[1] - b[1]) <= _UPRIGHT_PT and abs(a[0] - b[0]) > _UPRIGHT_PT:
                levels.append((min(a[0], b[0]), max(a[0], b[0]), (a[1] + b[1]) / 2, p.idx))
        for r in _bodies(p):
            # (no dot of a dotted line: EAST_2017_paper_4-006's fitted
            # curves, dots 0.06 pt square on the histograms' bar sides,
            # read as 15 candlestick charts)
            if width(r) <= _BODY_MIN_PT:
                continue
            if x0 - tol <= r[0] and r[2] <= x1 + tol and y0 - tol <= r[1] and r[3] <= y1 + tol:
                bodies.append((r, p.fill_rgb, p.idx))
    if not _DAYS_MIN <= len(ups) <= _DAYS_MAX:
        return [], []
    # (by place, then colour: a stroke in a pattern has none - pg2c's
    # insets-lm-matplotlib-pdf-808f-uncolour-some)
    ups.sort(key=lambda u: (*u[:3], u[3] or (), u[4]))
    # (strokes and bodies filed by place: a lookup each, not a pass over all)
    cell = tol

    def file(items: list, key: Callable[[Any], float]) -> dict[int, list]:
        out: dict[int, list] = {}
        for it in items:
            out.setdefault(round(key(it) / cell), []).append(it)
        return out

    def near(index: dict[int, list], x: float) -> list:
        k = round(x / cell)
        return [it for j in (k - 1, k, k + 1) for it in index.get(j, ())]
    by_right = file(levels, lambda lv: lv[1])
    by_left = file(levels, lambda lv: lv[0])
    by_centre = file(bodies, lambda b: mid_x(b[0]))
    xs = [u[0] for u in ups]
    gaps = [b - a for a, b in zip(xs, xs[1:]) if b - a > tol]
    if not gaps:
        return [], []
    spacing = median(gaps)
    candles: list[Symbol] = []
    ohlc: list[Symbol] = []
    ticks: list[tuple[tuple[float, float, float, int], tuple[float, float, float, int]]] = []   # each OHLC day's (open, close) ticks
    used: list[Box] = []
    for x, lo, hi, rgb, idx in ups:
        body = [(r, c, i) for r, c, i in near(by_centre, x)
                if abs(mid_x(r) - x) <= tol and width(r) <= spacing and
                lo - tol <= r[1] and r[3] <= hi + tol]
        left = [lv for lv in near(by_right, x) if abs(lv[1] - x) <= tol and x - lv[0] <= _TICK_MAX_FRAC * spacing and not _cap(lv, x) and
                lo - tol <= lv[2] <= hi + tol]
        right = [lv for lv in near(by_left, x) if abs(lv[0] - x) <= tol and lv[1] - x <= _TICK_MAX_FRAC * spacing and not _cap(lv, x) and
                 lo - tol <= lv[2] <= hi + tol]
        if body:
            r, c, i = max(body, key=lambda b: b[0][2] - b[0][0])
            used.append(r)
            mid: Symbol = Bar(shape="candle-body", cx=x, cy=r[3], floor_y=r[1], size=r[2] - r[0],
                           filled=True, rgb=c, idx=i)
            candles += [_day("candle-high", x, hi, rgb, idx), mid, _day("candle-low", x, lo, rgb, idx)]
        elif left and right:
            o = min(left, key=lambda lv: lv[0])
            cl = max(right, key=lambda lv: lv[1])
            ticks.append((o, cl))
            ohlc += [_day("ohlc-open", x, o[2], rgb, idx), _day("ohlc-high", x, hi, rgb, idx),
                     _day("ohlc-low", x, lo, rgb, idx), _day("ohlc-close", x, cl[2], rgb, idx)]
    n = len(candles) // 3
    if n >= max(_DAYS_MIN, _DAYS_SHARE * len(ups)):
        # (real candles: wicks reaching past their bodies, bodies standing
        # apart - not a heat map's tiles with lines through them,
        # 2602.04824v1-010 and Energy-Efficient_GPU_AllocFreqMan-008)
        wicks = sum(1 for k in range(n) if candles[3 * k].cy > candles[3 * k + 1].cy + tol or
                    candles[3 * k + 2].cy < (candles[3 * k + 1].floor_y or 0.0) - tol)
        def alone(r: Box) -> bool:
            # (no other filled rectangle touching its sides, level with it)
            w, cx = width(r), mid_x(r)
            side = any(o != r and o[1] < r[3] - tol and o[3] > r[1] + tol and
                       (abs(o[0] - r[2]) <= tol or abs(o[2] - r[0]) <= tol)
                       for x in (cx - w, cx + w) for o, _c, _i in near(by_centre, x))
            # (or above or below it, as wide: a heat map's column)
            stacked = any(o != r and abs(o[0] - r[0]) <= tol and abs(o[2] - r[2]) <= tol and
                          (abs(o[1] - r[3]) <= tol or abs(o[3] - r[1]) <= tol)
                          for o, _c, _i in near(by_centre, cx))
            return not side and not stacked
        apart = sum(1 for r in used if alone(r))
        # (bodies of one height are markers: a day's open and close differ -
        # squares on error bars, mpl-errorbars graph 2, once the plot's frame
        # sides no longer counted as days without bodies)
        hs = sorted(height(r) for r in used)
        mh = hs[len(hs) // 2]
        one_size = mh > tol and sum(1 for h in hs if abs(h - mh) <= tol) >= _SAME_BODY_SHARE * len(hs)
        # (bodies all from one level are bars, their error bars for wicks:
        # green-fuzzing-011's panels of near-zero bars)
        on_foot = max(r[1] for r in used) - min(r[1] for r in used) <= _ONE_FOOT_PT
        if not on_foot and wicks >= _WICK_SHARE * n and apart >= _APART_SHARE * len(used) and not one_size:
            return candles, used
    # (open and close level, ticks of one length either side, on 80% of the
    # days or more: plus markers on error bars, their bar the stroke -
    # pdf-stress bundle of 2026-12-15, seed 5, ca92f7664465's base R pch 3
    # through tikz; a day's open and close differ)
    if len(ohlc) // 4 >= max(_DAYS_MIN, _DAYS_SHARE * len(ups)) and \
            sum(1 for o, cl in ticks if abs(o[2] - cl[2]) <= tol and
                abs((o[1] - o[0]) - (cl[1] - cl[0])) <= tol) < _SAME_BODY_SHARE * len(ticks):
        return ohlc, []
    return [], []
