"""Tick label values read as one run: durations in mixed units, month names
composed with their years, two-digit years given their century, a unit's
prefix written on one label only.
"""

from __future__ import annotations

import math
import re
from typing import cast

from ..model import (
    Label,
    Orient,
    ScaleTicks,
    Text,
    number_of,
)
from ..parse import SHORT_YEAR_RE, duration_parts, month_index


def duration_axis(pairs: ScaleTicks) -> tuple[ScaleTicks, ScaleTicks | None] | None:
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
    calendar = ScaleTicks([(c, n * u / unit) for (c, _), (n, u, _) in zip(pairs, parts)],
                          pairs.angles, items)
    if all(u == w for _, u, w in parts):
        return calendar, None
    work = ScaleTicks([(c, n * w / unit) for (c, _), (n, _, w) in zip(pairs, parts)],
                      pairs.angles, items)
    return calendar, work


def mixed_unit_durations(pairs: ScaleTicks) -> bool:
    """Are the labels durations in more than one unit ("2 d", "8 w")?"""
    items = getattr(pairs, "items", None)
    if not items:
        return False
    parts = [duration_parts(tx["text"]) for tx in items]
    return all(p is not None for p in parts) and len({p[1] for p in parts if p is not None}) > 1


_MONTH_DAY_RE = re.compile(r"^(\d{1,2})(/)(\d{1,2})$")
_MONTH_DAY_MIN = 3      # a month/day axis: three labels or more
_MONTH_LENGTHS = (31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31)   # (no year shown: not a leap year)


def month_day_axis(pairs: ScaleTicks) -> ScaleTicks:
    """Labels that are dates of a month and a day with no year ("03/01",
    "04/01" ...: ggplot2's date_format("%m/%d"), read as 3 with a unit
    "/01" - gg-tests, ggplot2 3.4.4's scale-date) are months, as month
    names are (compose_month_axis: January 0; with no year the months are
    compared, the user's rule): month - 1 plus the day's share of the
    month.  The month is the field that runs 1 to 12 and changes from
    label to label at an even step while the other stays (or the other
    goes past 12): no fractions; only "/" parts them (not decimals
    "2.5", nor ranges "1-5").  Months run on past December into the next
    year.  Other labels are
    returned as they are."""
    items = getattr(pairs, "items", None)
    if not items or len(items) != len(pairs) or len(items) < _MONTH_DAY_MIN:
        return pairs
    if (named := _named_month_days([tx.text.strip() for tx in items], [v for _c, v in pairs])) is not None:
        return _as_months(pairs, items, *named, marked=False)
    ms = [_MONTH_DAY_RE.match(tx.text.strip()) for tx in items]
    if not all(ms):
        return pairs
    fields = [(int(m.group(1)), int(m.group(3))) for m in ms if m]
    if len({m.group(2) for m in ms if m}) != 1:
        return pairs
    a, b = [f[0] for f in fields], [f[1] for f in fields]

    def month_field(u: list[int], v: list[int]) -> bool:
        # (months at an even step, December running on to January - not
        # fractions, 1/8 1/4 1/2; and the days alike, or past 12)
        steps = {(y - x) % 12 for x, y in zip(u, u[1:])}
        return all(1 <= x <= 12 for x in u) and all(1 <= x <= 31 for x in v) and \
            len(steps) == 1 and 0 not in steps and (len(set(v)) == 1 or max(v) > 12)
    if month_field(a, b) and not month_field(b, a):
        mo, dy = a, b
    elif month_field(b, a) and not month_field(a, b):
        mo, dy = b, a
    else:
        return pairs
    return _as_months(pairs, items, mo, dy)


NAMED_DAY_RE = re.compile(r"([A-Za-z]{3,9})\.? ?(\d\d)")
_WEEK_DAYS = 7          # b4a14c9e1565 (pdf-stress seed 23): "Jan 06", "Jan 13" ... a week apart


def _named_month_days(texts: list[str], years: list[float]) -> tuple[list[int], list[int]] | None:
    """The months and days of labels "Jan 01", "Jan 15", "Feb 01" (base R's
    axis.Date over a month or two: pdf-stress seed 23's 59aed4ca37ca, read
    as January 2001, January 2015 ...): a day after each month's name, no
    year, when as years they go back along the axis and as days they do
    not, or are the weeks of one month."""
    ms = [NAMED_DAY_RE.fullmatch(t) for t in texts]
    found = [(mi + 1, int(m.group(2))) for m in ms if m is not None and (mi := month_index(m.group(1))) is not None]
    if len(found) != len(texts) or any(not 1 <= d <= _MONTH_LENGTHS[m - 1] for m, d in found):
        return None
    steps = [((b[0] - a[0]) % 12, b[1] - a[1]) for a, b in zip(found, found[1:])]
    onward = all(m > 0 or d > 0 for m, d in steps)
    back = any(b <= a for a, b in zip(years, years[1:]))
    if not onward or not back and set(steps) != {(0, _WEEK_DAYS)}:
        return None
    return [m for m, _d in found], [d for _m, d in found]


def _as_months(pairs: ScaleTicks, items: list[Label], mo: list[int], dy: list[int], *, marked: bool = True) -> ScaleTicks:
    """The labels as months, January 0, each day its share of its month;
    `marked` as months, for compose_month_axis to give their year (not
    where a month comes twice: that would be the next year's)."""
    out, wrap = [], 0
    for i, ((c, _), m, d) in enumerate(zip(pairs, mo, dy)):
        if i and m < mo[i - 1]:
            wrap += 12
        out.append((c, wrap + m - 1 + (d - 1) / _MONTH_LENGTHS[m - 1]))
    # (the labels themselves marked as months - kept, not copied: the
    # label checks know them by identity, stages/validate.py)
    for tx, m in zip(items, mo) if marked else ():
        cast(Text, tx).month = m - 1
    return ScaleTicks(out, pairs.angles, items)


_YEAR_MIN = 1000        # a four-digit year: 1000 to 2999
_YEAR_MAX = 2999        # (the latest year)
_MONTH_ROW_FAR = 0.8    # a month row farther than 0.8 of the year row
_MONTH_RUN_STEPS = 0.6  # a year's months span its run of ticks plus 0.6 of a step


def compose_month_axis(pairs: ScaleTicks, numeric: list[Text], orient: Orient, apos: float) -> ScaleTicks:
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
    if len(runs) == 1 and not any(_YEAR_MIN <= t.value <= _YEAR_MAX for t in numeric
                                  if t.month is None and t.value is not None):
        return pairs                                  # plain months 0..11
    far = max(abs((tx["bbox"][1 - k] + tx["bbox"][3 - k]) / 2 - apos) for tx in items)
    years = [t for t in numeric if t.month is None and t.value is not None
             and float(t.value).is_integer() and _YEAR_MIN <= t.value <= _YEAR_MAX
             and abs(t.center[1 - k] - apos) > far * _MONTH_ROW_FAR]
    # a year is written under its run of months (centred on it, or under
    # its first month), a little beyond the month names
    step = ticks[1] - ticks[0] if len(ticks) > 1 else 10
    run_year = []
    for run in runs:
        lo = min(ticks[i] for i in run) - _MONTH_RUN_STEPS * step
        hi = max(ticks[i] for i in run) + _MONTH_RUN_STEPS * step
        ys = [t for t in years if lo <= t.center[k] <= hi]
        nearest = min(ys, key=lambda t: abs(t.center[1 - k] - apos)) if ys else None
        run_year.append(int(number_of(nearest)) if nearest else None)
    if not any(y is not None for y in run_year):
        out = []
        for r, run in enumerate(runs):
            for i in run:
                out.append((ticks[i], float(months[i] + 12 * r)))
        return ScaleTicks(out, pairs.angles, items)
    base = next((y - r for r, y in enumerate(run_year) if y is not None))
    out = []
    for r, run in enumerate(runs):
        ry = run_year[r]
        y = ry if ry is not None else base + r
        for i in run:
            out.append((ticks[i], y + months[i] / 12.0))
    return ScaleTicks(out, pairs.angles, items)


def fix_short_year_centuries(pairs: ScaleTicks) -> ScaleTicks:
    """Short years ('95) next to full years on one axis: give each the
    century that keeps the labels in axis order."""
    items = getattr(pairs, "items", None)
    if not items:
        return pairs
    short = [k for k, tx in enumerate(items) if SHORT_YEAR_RE.fullmatch(tx.text.strip())]
    full = [k for k, tx in enumerate(items) if k not in short and _YEAR_MIN <= pairs[k][1] <= _YEAR_MAX]
    if not short or not full:
        return pairs
    out = list(pairs)
    for k in short:
        c, v = out[k]
        yy = int(v) % 100

        def misfit(cand: int, c: float = c) -> tuple[int, float]:
            """The full-year labels on the wrong side of year `cand` (or
            that year itself, elsewhere on the axis: w11093-031's "'00"
            after 1890, not the 2000 at the axis's end), then its distance
            from the nearest one."""
            bad = sum(1 for f in full if (out[f][0] - c) * (out[f][1] - cand) < 0 or
                      (out[f][1] == cand and out[f][0] != c))
            return bad, min(abs(out[f][1] - cand) for f in full)
        # (the first of equal misfits, as min gives)
        out[k] = (c, float(min((cent + yy for cent in (1800, 1900, 2000, 2100)), key=misfit)))
    return ScaleTicks(out, pairs.angles, items)


_BARE_RE = re.compile(r"[+-]?(?:\d+\.?\d*|\.\d+)")
_LEAD_RE = re.compile(r"\s*([+-]?(?:\d+\.?\d*|\.\d+))\s*[^\d\s.]")
_PREFIX_TOL = 1e-6  # a prefix's factor: a power of 1000 within 1e-6 of a step


def spread_unit_prefix(pairs: ScaleTicks) -> ScaleTicks | None:
    """Labels of which one or more carry a prefixed unit and the rest are
    bare numbers ("0, 50, 256 MB": the unit written once, on the top
    label): the bare numbers in that unit too (50 MB), when every labelled
    number's prefix multiplies by one factor, a power of 1000 other than 1.
    None when the labels are not so (2609.19924v1-0017's DP axis; the
    caller keeps the reading only when it fits the ticks better)."""
    items = getattr(pairs, "items", None)
    if not items or len(items) != len(pairs):
        return None
    factors: set[float] = set()
    bare: list[int] = []
    for k, ((_c, v), tx) in enumerate(zip(pairs, items)):
        t = tx.text.strip()
        if _BARE_RE.fullmatch(t):
            bare.append(k)
            continue
        m = _LEAD_RE.match(t)
        if m is None or float(m.group(1)) == 0:
            return None
        factors.add(v / float(m.group(1)))
    if len(factors) != 1 or not bare:
        return None
    f = factors.pop()
    steps = math.log10(abs(f)) / 3 if f else 0.0
    if f <= 0 or abs(steps - round(steps)) > _PREFIX_TOL or round(steps) == 0:
        return None
    out = [(c, v * f) if k in bare else (c, v) for k, (c, v) in enumerate(pairs)]
    return ScaleTicks(out, pairs.angles, items)
