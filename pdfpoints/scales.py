"""Labels into a map: fitting label values against tick positions (linear
or logarithmic), month/year and '95-style year axes, durations, category
(nominal) axes, and broken axes that are mapped piecewise on either side
of a wiggle line; reading values through a map (map_value).
"""

from __future__ import annotations

import bisect
import math
from typing import Any, Callable, Sequence, TYPE_CHECKING, cast

from .geometry import bbox_of, control_points, median
from .text.items import SHORT_YEAR_RE, duration_parts
from . import model as _model
from .model import AxisMap, Box, LinearMap, LogMap, NominalMap, Path, PiecewiseMap, Point, Text

if TYPE_CHECKING:
    from .page import Page


class LabelPairs(list):
    """List of (tick position, label value) that also remembers the reading
    direction (degrees) and the text items of the labels used: the reading
    direction tells whether a graph is turned, and the items are needed to
    find month/year rows and to give each label to one axis only."""
    def __init__(self, pairs: list[tuple], angles: list[float], items: Sequence = ()) -> None:
        list.__init__(self, pairs)
        self.angles = angles
        self.items = list(items)
        self.between: float = 0.0         # labels set between the ticks: the value step (labels._between_ticks)

    @classmethod
    def of(cls, labelled: list[tuple]) -> LabelPairs:
        """From [((tick, value), text item)]."""
        return cls([tv for tv, _ in labelled], [tx.get("angle", 0.0) for _, tx in labelled],
                   [tx for _, tx in labelled])




# (model.py's annotations name LabelPairs (Axis.ticks), but model.py cannot
# import this module: it is given the name here, for readers of the
# annotations at run time - typeguard)
setattr(_model, "LabelPairs", LabelPairs)

def fit_axis(pairs: LabelPairs | list[Point], rescue: bool = False) -> LinearMap | LogMap | None:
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


def _fit_axis(pairs: LabelPairs | list[Point], rescue: bool = False) -> LinearMap | LogMap | None:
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

    def lsq(pp: list[Point], logv: bool = False) -> tuple | None:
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
_NOMINAL = {}


def _nearest_tick(m: NominalMap, c: float) -> str:
    """The label of the tick nearest c (the first such tick on a tie), by
    binary search over the distinct tick positions."""
    ticks, best = _nearest(m, c)
    return ticks[best][1]


def nominal_rank(m: NominalMap, c: float) -> int:
    """Where the category nearest c comes along a category axis (0 for the
    first position), for putting categories in axis order."""
    return _nearest(m, c)[1]


def _nearest(m: NominalMap, c: float) -> tuple:
    """(distinct ticks in position order, index of the one nearest c)."""
    entry = _NOMINAL.get(id(m))
    if entry is None or entry[0] is not m:
        first = {}
        for k, (p, label) in enumerate(m["ticks"]):
            first.setdefault(p, (k, label))
        places = sorted(first)
        entry = _NOMINAL[id(m)] = (m, places, [first[q] for q in places])
    _, pos, ticks = entry
    i = bisect.bisect_left(pos, c)
    cands = [j for j in (i - 1, i) if 0 <= j < len(pos)]
    best = min(cands, key=lambda j: (abs(pos[j] - c), ticks[j][0]))
    return ticks, best


def nominal_map(labelled: list[tuple]) -> NominalMap:
    """Mapping of a category axis: [((position, label), text item)]."""
    return {"kind": "nominal", "ticks": [tv for tv, _ in labelled], "a": 0.0, "b": 0.0,
            "n": len(labelled), "resid": 0.0, "range": 1.0}


_BREAK_MAX_PT = 20  # an axis-break wiggle is under 20 pt
_BREAK_ENDS = 0.6   # its ends 60% of its size apart


def find_break_marks(paths: list[Path]) -> list[Box]:
    """Boxes of short open curved strokes (pieces of the wiggle lines
    that mark broken axes).  They decide where a piecewise axis is cut, and
    keep the wiggles from being read as outlined glyphs."""
    out = []
    for p in paths:
        if not p["stroke"] or p["fill"]:
            continue
        for sp in p["subpaths"]:
            if sp["closed"] or not sp["segs"] or any(seg[0] != "c" for seg in sp["segs"]):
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
        m2: LinearMap | LogMap | None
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
        marks = [b for b in page.break_marks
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


def duration_axis(pairs: LabelPairs) -> tuple | None:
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
    short = [k for k, tx in enumerate(items) if SHORT_YEAR_RE.fullmatch(tx["text"].strip())]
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
