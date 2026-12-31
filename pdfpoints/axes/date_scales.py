"""Scales of dates and clock times read from their tick labels (axes.build)."""

from __future__ import annotations

import calendar
import datetime
import re
from typing import TYPE_CHECKING

from ..geometry import steps_between
from ..model import (
    AxisMap,
    FittedMap,
    Label,
    LinearMap,
    NameLabel,
    ScaleTicks,
    text_copy,
    text_of,
)
from ..parse import parse_date, parse_date_time, year_month
from ..scales import fit_axis
from ..text.label_values import NAMED_DAY_RE

if TYPE_CHECKING:
    from ..page import Page


def has_clock_times(page: Page) -> bool:
    """Whether any category label candidate of the page holds a clock time
    ("00:00"), worked out once per page."""
    tf = page.text_facts
    if tf.clock_times is None:
        tf.clock_times = any(_CLOCK_RE.search(t.text) for t in tf.nominal_texts)
    return tf.clock_times


def month_pieces(mm: AxisMap, mp: ScaleTicks) -> AxisMap:
    """Month names alone, no year (values 0, 1, 2 ...: "Jan Feb Mar",
    ggplot2's and pgfplots' labels of a span within a year): read month by
    month, each between its own ticks (the map's "months": scales.map_number)
    - months differ in length, and one line through them all put a point on
    the "Mar" tick at 1.98 (pdf-stress bundle of 2026-12-17, seed 16,
    8608486c40bc).  Beyond the outer ticks the outer months go on.  Else
    the fit as it is."""
    if mm["kind"] != "linear" or mm.get("days"):
        return mm
    pts = sorted((c, v) for c, v in mp)
    # (or days of the months: label_values.month_day_axis's "Jan 15")
    whole = all(v == round(v) for _, v in pts) or \
        bool(mp.items) and all(NAMED_DAY_RE.fullmatch(text_of(tx).strip()) for tx in mp.items)
    if len(pts) < 3 or not whole or \
            any(not (q[0] > p[0] and q[1] > p[1]) for p, q in zip(pts, pts[1:])):
        return mm
    out: LinearMap = {**mm, "months": pts}
    return out


_CLOCK_RE = re.compile(r"\d:[0-5]\d")
_MONTHS_MIN = 3        # a month axis from 3 read labels or more (electronics-11-03827-016)
_MONTHS_UNREAD = 0.25  # a quarter of them unread at most


_WEEK_STEPS = (7, 14)     # days between ticks labelled by month (gnuplot's: pdf-stress seed 21's 9397107c7068, 14)
_WEEK_LABELS_MIN = 5      # five labels or more (8)
_WEEK_EVEN = 0.02         # evenly spaced within 2% (0.4%)
_EPOCH = datetime.date(1970, 1, 1).toordinal()


def _week_ticks(lab: list[NameLabel]) -> tuple[FittedMap, ScaleTicks] | None:
    """Ticks every week or two, labelled by their month and year only, so
    that months repeat ("Jan 2020", "Jan 2020", "Feb 2020": gnuplot's time
    axis with a month format, its ticks on whole multiples of the step
    since 1970).  Their days, when one step and one start alone put every
    tick in the month it names."""
    months: list[tuple[int, int]] = []
    for _c, tx in lab:
        v = parse_date(text_of(tx).strip())
        if v is None or not re.fullmatch(r"[A-Za-z]{3,9}\.?[\s\-]*\d{4}", text_of(tx).strip()):
            return None
        months.append((int(v + 1e-6), round((v - int(v + 1e-6)) * 12) + 1))
    at = [c[0] for c, _tx in lab]
    gaps = steps_between(at)
    if len(lab) < _WEEK_LABELS_MIN or len(set(months)) == len(months) or min(gaps) <= 0 or \
            max(gaps) - min(gaps) > _WEEK_EVEN * max(gaps):
        return None
    first = datetime.date(*months[0], 1).toordinal() - _EPOCH
    fits: list[list[datetime.date]] = []
    for step in _WEEK_STEPS:
        for k in range(first // step, (first + 31) // step + 1):
            days = [datetime.date.fromordinal(_EPOCH + step * (k + i)) for i in range(len(lab))]
            if [(d.year, d.month) for d in days] == months:
                fits.append(days)
    if len(fits) != 1:
        return None
    vals = [d.year + (d.month - 1 + (d.day - 1) / calendar.monthrange(d.year, d.month)[1]) / 12.0 for d in fits[0]]
    items: list[Label] = [text_copy(tx, value=v, date=True) for (_c, tx), v in zip(lab, vals)]
    mp = ScaleTicks([(c, v) for c, v in zip(at, vals)], [0.0] * len(lab), items)
    mm = fit_axis(mp)
    return (mm, mp) if mm is not None else None


def date_time_axis(lab: list[NameLabel]) -> tuple[FittedMap, ScaleTicks] | None:
    """Category labels that are a date and a clock time, in two lines joined
    as words ("01 Mar" over "00:00": matplotlib's "%d %b\n%H:%M";
    pgfplots' "01/03" over "00:00"): a date-time axis, read as day of the
    year plus the fraction of the day.  The times alone, 00:00 12:00 00:00
    ..., fit no scale (the styles suite's axis-datetime pages).  Dates of
    two numbers are read day/month or month/day, whichever fits all the
    labels as one scale."""
    if len(lab) < 2:
        return None
    # (year-month labels, "2014-02": a range reads "2010-11", its second
    # part above the first's last two digits - one label that cannot be a
    # range makes them all months: electronics-11-03827-016's Excel axes; or
    # with a point, "2020.12", "2021.01": electronics-11-03827-017)
    # (a few left unread, their outlines spoilt, among three or more
    # read: the scale from the others)
    read = [(c, tx, m) for c, tx in lab if text_of(tx).strip() and
            (m := year_month(text_of(tx).replace(".", "-"))) is not None]
    unread = sum(1 for _, tx in lab if not text_of(tx).strip())
    if len(read) + unread == len(lab) and len(read) >= _MONTHS_MIN and unread <= _MONTHS_UNREAD * len(lab) and \
            any(int(m.group(2)) < int(m.group(1)[2:]) for _c, _tx, m in read):
        vals = [int(m.group(1)) + (int(m.group(2)) - 1) / 12.0 for _c, _tx, m in read]
        if all(b > a for a, b in zip(vals, vals[1:])):
            months: list[Label] = [text_copy(tx, value=v, date=True) for (_c, tx, _m), v in zip(read, vals)]
            mp = ScaleTicks([(c[0], v) for (c, _tx, _m), v in zip(read, vals)], [0.0] * len(read), months)
            mm = fit_axis(mp)
            if mm is not None and mm["n"] == len(read):
                return mm, mp
    if (weeks := _week_ticks(lab)) is not None:
        return weeks
    for order in (None, "dm", "md"):
        dt = [parse_date_time(text_of(tx), order) for _, tx in lab]
        vals = [v for v in dt if v is not None]
        if len(vals) != len(lab) or not all(b > a for a, b in zip(vals, vals[1:])):
            continue
        items: list[Label] = [text_copy(tx, value=v, date=True) for (_, tx), v in zip(lab, vals)]
        mp = ScaleTicks([(t, v) for ((t, _), _), v in zip(lab, vals)], [0.0] * len(lab), items)
        mm = fit_axis(mp)
        if mm is not None and mm["n"] == len(lab):
            return mm, mp
    return None
