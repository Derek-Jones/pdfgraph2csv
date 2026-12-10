"""Text items: merging glyph runs into words/labels, parsing numeric labels
(including 10^n, percentages, '95-style years, month names and dates,
read with python-dateutil) and minus
signs that were drawn as separate dashes.
"""

from __future__ import annotations

import calendar
import datetime
import math
import re
from typing import cast

from dateutil import parser as dateparser

from ..context import SETTINGS
from ..geometry import straight_segments, subpath_bbox
from ..model import Box, Path, Text, text_of

_NUMTXT_RE = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")

# a word of running text: three letters or more (shorter ones - "of",
# "a", unit symbols, variable names - turn up in labels and legends too)
WORD_RE = re.compile(r"[^\W\d_]{3,}")


# a number followed by a unit or scale suffix: byte sizes (SI kB, MB, ...
# and binary KiB, MiB, ...; the value is in bytes), thousands / millions
# ("10k", "2M": ggplot2's label_number(scale_cut)), factors ("1.5x");
# "B" with a decimal point is billions ("2.00B": no fraction of a byte)
_SUFFIX = {"b": 1.0, "kb": 1e3, "mb": 1e6, "gb": 1e9, "tb": 1e12, "pb": 1e15,
           "kib": 1024.0, "mib": 1024.0 ** 2, "gib": 1024.0 ** 3, "tib": 1024.0 ** 4,
           "k": 1e3, "m": 1e6, "x": 1.0, "\u00d7": 1.0}
_SUFFIX_RE = re.compile(r"([+-]?(?:\d+\.?\d*|\.\d+))(B|[kKMGTP]B|[KMGT]iB|k|K|M|x|\u00d7)")


# durations: a number and a unit of time, the value in seconds (a log time
# axis labelled 1 s, 15 s, 1 min, ... 64 h).  A bare "m" (minutes, months
# or metres) is not taken; units are lower case ("2D" is no duration)
_DAY = 86400.0
_DURATION = {"ns": 1e-9, "\u00b5s": 1e-6, "\u03bcs": 1e-6, "us": 1e-6, "ms": 1e-3,
             "s": 1.0, "sec": 1.0, "secs": 1.0, "second": 1.0, "seconds": 1.0,
             "min": 60.0, "mins": 60.0, "minute": 60.0, "minutes": 60.0,
             "h": 3600.0, "hr": 3600.0, "hrs": 3600.0, "hour": 3600.0, "hours": 3600.0,
             "d": _DAY, "day": _DAY, "days": _DAY,
             "w": 7 * _DAY, "wk": 7 * _DAY, "wks": 7 * _DAY, "week": 7 * _DAY, "weeks": 7 * _DAY,
             "mo": 365.25 / 12 * _DAY, "mos": 365.25 / 12 * _DAY, "month": 365.25 / 12 * _DAY,
             "months": 365.25 / 12 * _DAY,
             "y": 365.25 * _DAY, "yr": 365.25 * _DAY, "yrs": 365.25 * _DAY,
             "year": 365.25 * _DAY, "years": 365.25 * _DAY}
_DURATION_RE = re.compile(r"((?:\d+\.?\d*|\.\d+))\s*({})".format("|".join(
    sorted((re.escape(u) for u in _DURATION), key=len, reverse=True))))


# physical quantities with an SI prefix: power (300 mW, 1 W), frequency (500
# MHz, 5 GHz), lengths (22 nm, 0.18 um), voltage, current, energy,
# capacitance, resistance; the value is in the base unit, so that an axis
# labelled 300 mW, 1 W is one scale.  A metre needs its prefix (a bare "m"
# may be minutes, months or millions)
_SI_PREFIX = {"": 1.0, "p": 1e-12, "n": 1e-9, "u": 1e-6, "\u00b5": 1e-6, "\u03bc": 1e-6,
              "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9, "T": 1e12}
_SI_RE = re.compile(r"([+-]?(?:\d+\.?\d*|\.\d+))\s*([pnu\u00b5\u03bcmkKMGT]?)(W|Hz|V|A|J|F|\u03a9|Ohm)"
                    r"|([+-]?(?:\d+\.?\d*|\.\d+))\s*([pnu\u00b5\u03bcmk])(m)")


# a bare SI prefix that cannot be anything else (HSPICE's "1n", "3n"
# seconds: 640000.640010-007); a bare "m" is milli only where the page
# says so (milli_labels)
_BARE_PREFIX_RE = re.compile(r"([+-]?(?:\d+\.?\d*|\.\d+))([fpnu\u00b5\u03bc])")
_SI_PREFIX["f"] = 1e-15
_MILLI_RE = re.compile(r"([+-]?(?:\d+\.?\d*|\.\d+))m")


def parse_quantity(s: str) -> float | None:
    """'300 mW' -> 0.3, '5 GHz' -> 5e9, '0.18 um' -> 1.8e-7; None if `s` is
    not a quantity with a (prefixed) SI unit."""
    m = _SI_RE.fullmatch(s.strip().replace("\u00a0", " "))
    if not m:
        return None
    num, pre = (m.group(1), m.group(2)) if m.group(1) is not None else (m.group(4), m.group(5))
    return float(num) * _SI_PREFIX[pre]


# the same units counted in working time, as charts of task lengths count
# them (METR's "1 day", "1 week", "1 month" of work): a day of 8 hours, a
# week of 5 such days, a month of 167 hours and a year of 2000 hours
_WORK = {"d": 8 * 3600.0, "w": 40 * 3600.0, "mo": 167 * 3600.0, "y": 2000 * 3600.0}
_WORK_UNIT = {u: k for k, units in (("d", ("d", "day", "days")), ("w", ("w", "wk", "wks", "week", "weeks")),
                                    ("mo", ("mo", "mos", "month", "months")),
                                    ("y", ("y", "yr", "yrs", "year", "years")))
              for u in units}


def duration_parts(s: str) -> tuple[float, float, float] | None:
    """'15 min' -> (15.0, seconds in its unit, seconds in its unit counted
    in working time); None if `s` is not a duration."""
    m = _DURATION_RE.fullmatch(s.strip().replace("\u00a0", " "))
    if not m:
        return None
    unit = m.group(2)
    work = _WORK.get(_WORK_UNIT.get(unit, ""), _DURATION[unit])
    return float(m.group(1)), _DURATION[unit], work


def parse_duration(s: str) -> float | None:
    """'1 s', '15 min', '64 h', '2 days', '1.5yr' -> seconds; None if `s` is
    not a duration."""
    m = _DURATION_RE.fullmatch(s.strip().replace("\u00a0", " "))
    return float(m.group(1)) * _DURATION[m.group(2)] if m else None


_CENTURY_PIVOT = 50   # '50 to '99 are 1950 to 1999, '00 to '49 2000 to 2049


# tick labels in other units of their own, read as numbers in that unit:
# clock times, angles, decibels, currencies, fractions and multiples of pi
# (claude/unsupported-formats.md: these axes used to be read as categories,
# each point given its nearest label)
#
# a clock time 08:00, 8:45, 13:15:30, 2:30 (a race time): the first field
# plus the others in sixtieths, so 08:45 is 8.75 (hours, or minutes for a
# race time: the first field's unit)
_CLOCK_RE = re.compile(r"([+-]?)(\d{1,3}):([0-5]\d)(?::([0-5]\d(?:\.\d+)?))?")
# an hour of the clock: 6pm, 12 AM (1 to 12 only: "50pm" is picometres)
_AM_PM_RE = re.compile(r"(1[0-2]|0?[1-9])(?::([0-5]\d))?([aApP])\.?[mM]\.?")
# an angle or a temperature: 50°, -30°, 10°W, 56°N, 45°E, 20°C, 70°F
# (W and S are negative, as on maps; the ordinal sign and ring above are
# drawn for the degree sign by some fonts)
_DEGREE_RE = re.compile("([+-]?(?:\\d+\\.?\\d*|\\.\\d+))[\u00b0\u00ba\u02da]([NSEWCF]?)|"
                        "([+-]?(?:\\d+\\.?\\d*|\\.\\d+))\u2103")
# decibels: -20 dB, 3dBm, 10 dBi, 60 dBA
_DB_RE = re.compile(r"([+-]?(?:\d+\.?\d*|\.\d+))dB[mivAcVW]?")
# currencies besides the dollar (which parse_number drops): before the
# number or after it
_CURRENCY = "\u20ac\u00a3\u00a5\u20b9\u20a9\u20bd\u20ba\u20aa"   # euro pound yen rupee won rouble lira shekel
# a fraction 1/10, -3/4 (numerator and denominator of 1 to 3 digits), and the
# vulgar-fraction characters
_FRACTION_RE = re.compile(r"([+-]?\d{1,3})/(\d{1,3})")   # (not "2020/21", a year)
_VULGAR = {"\u00bd": 0.5, "\u00bc": 0.25, "\u00be": 0.75, "\u2153": 1 / 3, "\u2154": 2 / 3,
           "\u215b": 0.125, "\u215c": 0.375, "\u215d": 0.625, "\u215e": 0.875}
# a multiple of pi: pi, 2pi, -pi/2, 3pi/4 (pi as the Greek letter, its
# mathematical italic, or "pi")
_PI_RE = re.compile(r"([+-]?)(\d*(?:\.\d+)?)(?:\u03c0|\U0001d70b|\U0001d6d1|pi)(?:/(\d{1,3}))?")


def unit_number(t: str) -> float | None:
    """The value of a label in one of the units above (t without spaces,
    its minus signs made ASCII): '08:45' -> 8.75, '6pm' -> 18.0, '10°W' ->
    -10.0, '-20dB' -> -20.0, '€300' -> 300.0, '3/10' -> 0.3, '3π/2' ->
    4.712...; None if it is none of them."""
    m = _CLOCK_RE.fullmatch(t)
    if m:
        v = float(m.group(2)) + float(m.group(3)) / 60.0 + float(m.group(4) or 0) / 3600.0
        return -v if m.group(1) == "-" else v
    m = _AM_PM_RE.fullmatch(t)
    if m:
        h = int(m.group(1)) % 12 + (12 if m.group(3) in "pP" else 0)
        return h + float(m.group(2) or 0) / 60.0
    m = _DEGREE_RE.fullmatch(t)
    if m:
        if m.group(3) is not None:
            return float(m.group(3))
        v = float(m.group(1))
        return -v if m.group(2) in ("W", "S") else v
    m = _DB_RE.fullmatch(t)
    if m:
        return float(m.group(1))
    if t and (t[0] in _CURRENCY or t[-1] in _CURRENCY or t[:2] in ("-" + c for c in _CURRENCY)):
        rest = t.replace(t[0] if t[0] in _CURRENCY else t[-1] if t[-1] in _CURRENCY else t[1], "", 1)
        if rest and not any(c in _CURRENCY for c in rest):
            return parse_number(rest)
        return None
    m = _FRACTION_RE.fullmatch(t)
    if m and int(m.group(2)) > 0:
        return int(m.group(1)) / int(m.group(2))
    if len(t) <= 2 and t[-1:] in _VULGAR and (len(t) == 1 or t[0] in "+-" or t[0].isdigit()):
        whole = float(t[0]) if len(t) == 2 and t[0].isdigit() else 0.0
        v = whole + _VULGAR[t[-1]]
        return -v if t[0] == "-" else v
    m = _PI_RE.fullmatch(t)
    if m and m.group(2) != ".":
        v = float(m.group(2) or 1) * math.pi / float(m.group(3) or 1)
        return -v if m.group(1) == "-" else v
    return None


_ONE_MINUS_RE = re.compile(r"1-10\^(-\d{1,3})")


def _in_float_range(v: float, mantissa: str) -> float | None:
    """v, or None when the number it was read from is beyond the range of
    a float: infinite (over 1.8e308: "10^602" in body text, dm-book-433's
    10^338) or 0 from a mantissa that is not ("1e-400")."""
    if not math.isfinite(v) or (v == 0 and re.search(r"[1-9]", mantissa)):
        return None
    return v


def _power_base(s: str) -> bool:
    """Can s take a raised exponent as a power: it ends in 10 ("10",
    "2x10"), or is the base 2 or e of a log axis labelled 2^n or e^n
    (matplotlib's log axes with base=2 or base=e; it writes e as
    2.718281828459045)."""
    s = s.strip()
    return s.endswith("10") or s in ("2", "e") or s.startswith("2.71828")


# 2^3, e^-1: powers of 2 and e (log axes of base 2 or e)
_OTHER_POWER_RE = re.compile(r"(2|e|2\.71828\d*)\^([+-]?(?:\d+(?:\.\d*)?|\.\d+))")


def parse_number(s: str, decimal_comma: bool | None = None) -> float | None:
    """Numeric value of a label: plain numbers, 1,000 / $5 / 25%, 10^3 and
    2x10^3, unicode minus signs, sizes and scaled numbers (10kB, 1MB, 2KiB,
    10k, 1.5x: see _SUFFIX), durations (in seconds, see parse_duration),
    quantities with SI units (in the base unit, see parse_quantity),
    '95-style years and dates (as decimal years, see parse_date); None if
    not a number, or not one a float can hold (such as 10^602 in body
    text; 10^308 and 10^-320 are held).  A comma separates thousands
    ("2,000", "1,000,000"), unless `decimal_comma` (by default the
    --decimal-comma setting) makes it the decimal point, dots then
    separating thousands ("4,0" is 4, "1.234,5" is 1234.5): the user asked
    for thousands by default and the option for the other convention
    (Korotayev_Doomsday_preprint-005's axis 4,0 ... 0,0 needs it)."""
    if "," in s:
        dc = SETTINGS.decimal_comma if decimal_comma is None else decimal_comma
        s = s.replace(".", "").replace(",", ".") if dc else s.replace(",", "")
    d = parse_duration(s)
    if d is not None:
        return d
    if _AM_PM_RE.fullmatch(s.strip().replace(" ", "")):
        return unit_number(s.strip().replace(" ", ""))    # 6pm is a time, not 6 picometres
    q = parse_quantity(s)
    if q is not None:
        return q
    # (a soft hyphen drawn as the minus: prob-book-171's "\u00ad5", printed
    # to PDF by Microsoft)
    t = (s.strip().replace("\u2212", "-").replace("\u2013", "-")
         .replace("\u2014", "-").replace("\u00ad", "-").replace("\u00a0", "").replace(" ", ""))
    u = unit_number(t)
    if u is not None:
        return u
    t = t.replace(",", "").replace("$", "").replace("%", "")
    # (fractional exponents too: 2355585.2355594-006's "10^+0.2",
    # "10^-1.0")
    m = _OTHER_POWER_RE.fullmatch(t)
    if m:  # 2^3, e^-1
        try:
            return _in_float_range((2.0 if m.group(1) == "2" else math.e) ** float(m.group(2)), "1")
        except OverflowError:
            return None
    m = _ONE_MINUS_RE.fullmatch(t)
    if m:  # 1-10^-2: matplotlib's logit labels near 1
        near_one: float = 1.0 - 10.0 ** float(m.group(1))
        return near_one
    m = re.fullmatch(r"([+-]?[\d.]+|[+-])?[x\u00d7\*]?10\^([+-]?(?:\d+(?:\.\d*)?|\.\d+))", t)
    if m:  # 10^3, 2x10^3 or -10^3
        mant_s, exp_s = m.group(1) or "1", m.group(2)
        if mant_s in "+-":
            if t[1:2] in "x\u00d7*":
                return None               # ("-x10^2")
            mant_s += "1"
        try:
            if re.fullmatch(r"[+-]?\d+", exp_s):
                # (read as "2e308": exact over the float's whole range,
                # down to its smallest subnormal - the user asked for this)
                v = float(mant_s + "e" + exp_s)
            else:
                v = float(mant_s) * 10.0 ** float(exp_s)
        except (ValueError, OverflowError):   # e.g. "1.2.3"
            return None
        return _in_float_range(v, mant_s)
    if _NUMTXT_RE.match(t):
        return _in_float_range(float(t), re.split(r"[eE]", t)[0])
    m = _BARE_PREFIX_RE.fullmatch(t)
    if m:  # 3n, 10p, 2u: SPICE's numbers, a prefix and no unit
        return float(m.group(1)) * _SI_PREFIX[m.group(2)]
    m = _SUFFIX_RE.fullmatch(t)
    if m:  # 10kB, 1MB, 10k, 1.5x
        if m.group(2) == "B" and "." in m.group(1):
            # a fraction of a byte is no size: "2.00B", "18.0B" are billions
            # (d3's number format; 978-3-031-36060-2_2-006's y labels, with
            # "500M" on the same axis)
            return float(m.group(1)) * 1e9
        return float(m.group(1)) * _SUFFIX[m.group(2).lower()]
    m = SHORT_YEAR_RE.fullmatch(t)
    if m:  # '95 = 1995, '05 = 2005 (century checked per axis)
        yy = int(m.group(1))
        return float(1900 + yy if yy >= _CENTURY_PIVOT else 2000 + yy)
    return parse_date(s)


_DATES = dateparser.parserinfo()          # month names: Jan, January, Sept, ...
_FULL_MONTHS = [names[-1].lower() for names in _DATES.MONTHS]


_MONTH_MIN_LETTERS = 3  # a month name is 3 letters or more


def month_index(s: str) -> int | None:
    """'Jan', 'January', 'Sept', 'jan.', 'Janu' -> 0 ... 'Dec' -> 11 (None if
    not a month name).  Month names come from python-dateutil."""
    w = s.strip().rstrip(".")
    if not w.isalpha():
        return None
    m: int | None = _DATES.month(w)
    if m:
        return m - 1
    w = w.lower()                          # other abbreviations of 3+ letters
    if len(w) >= _MONTH_MIN_LETTERS:
        for i, full in enumerate(_FULL_MONTHS):
            if full.startswith(w):
                return i
    return None


# dates written out in full: 2010-03-15, Mar 2010, 15 March 2010, March 15, 2010
_MONTH_WORD = r"[A-Za-z]{3,9}\.?"
_DATE_RES = [re.compile(p) for p in (
    r"\d{4}-\d{1,2}-\d{1,2}",
    _MONTH_WORD + r"[\s\-]*\d{4}",
    r"\d{1,2}[\s\-]*" + _MONTH_WORD + r"[\s\-]*\d{4}",
    _MONTH_WORD + r"\s*\d{1,2},?\s*\d{4}")]
# Excel's "mmm-yy" style: Jan-10, Jan '10 (= January 2010)
_MONTH_YY_RE = re.compile(r"(" + _MONTH_WORD + r")[\s\-]*['\u2019]?(\d\d)")


# a date and a clock time: "2024-03-01 06:00", "01 Mar 2024 06:00", and
# without a year "01 Mar 06:00" or "Mar 01 06:00" (matplotlib's "%d %b
# %H:%M"); the time first is taken too ("06:00 01 Mar")
_TIME_AT_END_RE = re.compile(r"(.*\S)[\sT,]+(\d{1,2}:[0-5]\d(?::[0-5]\d)?)")
_TIME_AT_START_RE = re.compile(r"(\d{1,2}:[0-5]\d(?::[0-5]\d)?)[\s,]+(.*\S)")
_DAY_MONTH_RE = re.compile(r"(\d{1,2})[\s\-.]*(" + _MONTH_WORD + r")")
_MONTH_DAY_RE = re.compile(r"(" + _MONTH_WORD + r")[\s\-.]*(\d{1,2})")


def _day_of_year(s: str, month_first: bool) -> float | None:
    """'01 Mar' (or 'Mar 01' when `month_first`) -> its day of the year,
    1 January being 1 (a year that is not a leap year); None if not one."""
    m = (_MONTH_DAY_RE if month_first else _DAY_MONTH_RE).fullmatch(s)
    if not m:
        return None
    day_s, month_s = (m.group(2), m.group(1)) if month_first else (m.group(1), m.group(2))
    mi = month_index(month_s)
    day = int(day_s)
    if mi is None or not 1 <= day <= calendar.monthrange(2001, mi + 1)[1]:
        return None
    return float(datetime.date(2001, mi + 1, day).timetuple().tm_yday)


_NUM_DAY_MONTH_RE = re.compile(r"(\d{1,2})[/.](\d{1,2})")


def _numeric_day_of_year(s: str, order: str) -> float | None:
    """'01/03' -> its day of the year, read as day/month when `order` is
    "dm" (1 March: 60) or month/day when "md" (3 January: 3); None if not
    one."""
    m = _NUM_DAY_MONTH_RE.fullmatch(s)
    if not m:
        return None
    a, b = int(m.group(1)), int(m.group(2))
    day, month = (a, b) if order == "dm" else (b, a)
    if not 1 <= month <= 12 or not 1 <= day <= calendar.monthrange(2001, month)[1]:
        return None
    return float(datetime.date(2001, month, day).timetuple().tm_yday)


def parse_date_time(s: str, numeric_order: str | None = None) -> float | None:
    """A date with a clock time: as a decimal year when the date has a year
    (the time a fraction of its day, a day being 1/12 of its month's
    share of the year as in parse_date), else as a day of the year plus the
    fraction of the day ('01 Mar 06:00' -> 60.25); None if `s` is not
    one.  With `numeric_order` "dm" or "md" a date of two numbers is
    taken too, as day/month or month/day ('01/03 06:00': pgfplots'
    dd/mm dates); the caller chooses the order that fits its axis."""
    s = s.strip()
    m = _TIME_AT_END_RE.fullmatch(s)
    date_s, time_s = (m.group(1), m.group(2)) if m else (None, None)
    if m is None:
        m = _TIME_AT_START_RE.fullmatch(s)
        if m is None:
            return None
        date_s, time_s = m.group(2), m.group(1)
    assert date_s is not None and time_s is not None
    hours = unit_number(time_s)
    if hours is None or hours >= 24:
        return None
    day = _day_of_year(date_s, False)
    if day is None:
        day = _day_of_year(date_s, True)
    if day is None and numeric_order is not None:
        day = _numeric_day_of_year(date_s, numeric_order)
    if day is not None:
        return day + hours / 24.0
    year = parse_date(date_s)
    if year is None or not re.search(r"\d{4}", date_s):
        return None
    # (a day is 1/12 of its month's share of the year, as in parse_date)
    month = min(int((year - math.floor(year)) * 12 + 1e-9), 11)
    days = calendar.monthrange(math.floor(year), month + 1)[1]
    return year + hours / 24.0 / days / 12.0


def parse_date(s: str) -> float | None:
    """A date label as a decimal year: year + month/12 (months counted 0..11,
    as on month axes) + the fraction of the month; None if `s` is not a
    date.  Only unambiguous forms with a month name or a full ISO date are
    accepted (so ranges such as 2010-11 stay unparsed).  A date and a clock
    time are read by parse_date_time."""
    s = s.strip()
    if ":" in s:
        return parse_date_time(s)
    m = _MONTH_YY_RE.fullmatch(s)
    if m and (mi := month_index(m.group(1))) is not None:
        yy = int(m.group(2))
        return (1900 + yy if yy >= _CENTURY_PIVOT else 2000 + yy) + mi / 12.0
    if not any(r.fullmatch(s) for r in _DATE_RES):
        return None
    try:
        d = dateparser.parse(s, default=datetime.datetime(2000, 1, 1))  # noqa: DTZ001 - labels carry no time zone
    except (ValueError, OverflowError):
        return None
    year, month, day = int(d.year), int(d.month), int(d.day)
    days = calendar.monthrange(year, month)[1]
    return year + (month - 1 + (day - 1) / days) / 12.0


SHORT_YEAR_RE = re.compile("[\u0027\u2019\u2018\u2032`](\\d\\d)")


_SAME_SIZE_FRAC = 0.05  # texts of one size: within 5%
_SIGN_GAP_EMS = 0.3     # an exponent's sign within 0.3 of a font size


def _join_exponent_signs(texts: list[Text]) -> list[Text]:
    """A raised sign drawn on its own before the digits of an exponent (TeX
    sets the minus of "10^{-3}" from a symbol font: "10", "−", "3") is
    joined to the digits that follow it at its size and height, so that
    the exponent is read whole ("−3", then "10^−3")."""
    out: list[Text] = []
    k = 0
    while k < len(texts):
        t = texts[k]
        n = texts[k + 1] if k + 1 < len(texts) else None
        if n is not None and text_of(t).strip() in ("-", "\u2212", "+") and \
                re.fullmatch(r"\s*\d+\s*", text_of(n)) and \
                abs(t["size"] - n["size"]) < _SAME_SIZE_FRAC * max(t["size"], 1e-6) and \
                math.hypot(n["p0"][0] - t["p1"][0], n["p0"][1] - t["p1"][1]) < _SIGN_GAP_EMS * max(t["size"], 1e-6):
            j = t.copy()
            j["text"] = text_of(t).strip() + text_of(n).strip()
            j["p1"] = n["p1"]
            if "glyphs" in t and "glyphs" in n:
                j["glyphs"] = t["glyphs"] + n["glyphs"]
            out.append(j)
            k += 2
            continue
        out.append(t)
        k += 1
    return out


_ACROSS_EMS = 0.1       # texts on one baseline: within 0.1 of a font size across
_WORD_GAP_EMS = 0.15    # pieces of a word: within 0.15 of a font size
_SPACED_GAP_EMS = 0.45  # of a spaced word (or across a times sign): 0.45


def _forwards(t: Text) -> Text:
    """A piece whose glyphs are drawn last first (each glyph ends where the
    one drawn before it begins: InDesign's slanted and turned labels in
    Memory_systems_cacheDRAMdisk-051, "ety" for "yte") in reading order."""
    gl = t.get("glyphs")
    if not gl or len(gl) < 2 or len(gl) != len(text_of(t).replace(" ", "")):
        return t
    s = max(t["size"], 1e-6)
    gaps = [k for k, c in enumerate(text_of(t).replace("  ", " ")) if c == " "]
    k = 0
    for a, b in zip(gl, gl[1:]):
        k += 1
        ux, uy = a[2][0] - a[1][0], a[2][1] - a[1][1]
        n = math.hypot(ux, uy)
        if n < 1e-6 or math.hypot(b[2][0] - b[1][0], b[2][1] - b[1][1]) < 1e-6:
            return t
        gx, gy = a[1][0] - b[2][0], a[1][1] - b[2][1]
        along, across = (gx * ux + gy * uy) / n, abs(gx * uy - gy * ux) / n
        spaced = k in gaps
        if spaced:
            k += 1
        if across > _ACROSS_EMS * s or not (-_WORD_GAP_EMS * s < along < (_SPACED_GAP_EMS if spaced else _WORD_GAP_EMS) * s):
            return t
    t = t.copy()
    t["glyphs"] = gl[::-1]
    t["text"] = text_of(t)[::-1]
    t["p0"], t["p1"] = gl[-1][1], gl[0][2]
    return t


_SAME_DIRECTION = 0.99  # texts running the same way: cosine 0.99 or more
_UP_SAME_EMS = 0.01     # their up vectors equal within 0.01 of a font size


def _goes_before(t: Text, o: Text) -> str | None:
    """Piece t, drawn after o, ends where o begins on o's baseline (text set
    last letter first; Memory_systems_cacheDRAMdisk-051).  Returns the text
    to put between them ("" or a space for a word gap), or None."""
    s = max(o["size"], 1e-6)
    if abs(t["size"] - o["size"]) >= _SAME_SIZE_FRAC * s or not text_of(t).strip() or \
            not text_of(o).strip() or t["up"] != o["up"] and \
            math.hypot(t["up"][0] - o["up"][0], t["up"][1] - o["up"][1]) > _UP_SAME_EMS * s:
        return None
    dx, dy = o["p1"][0] - o["p0"][0], o["p1"][1] - o["p0"][1]
    tx, ty = t["p1"][0] - t["p0"][0], t["p1"][1] - t["p0"][1]
    n, m = math.hypot(dx, dy), math.hypot(tx, ty)
    if n < 1e-6 or m < 1e-6 or (dx * tx + dy * ty) / (n * m) < _SAME_DIRECTION:
        return None
    gx, gy = o["p0"][0] - t["p1"][0], o["p0"][1] - t["p1"][1]
    along = (gx * dx + gy * dy) / n
    across = abs(gx * dy - gy * dx) / n
    if across > _ACROSS_EMS * s:
        return None
    if abs(along) < _WORD_GAP_EMS * s:
        return ""
    if _WORD_GAP_EMS * s <= along < _SPACED_GAP_EMS * s and text_of(t)[-1:] != " " and text_of(o)[:1] != " ":
        return " "
    return None


_BYTE_UNIT = re.compile(r"\d\s*(?:[kKMGTP]i?B|bytes?)\b|\b(?:[kKMGTP]i?B|bytes?)\b")
_WHOLE_B = re.compile(r"[+-]?\d+B")


def billions_not_bytes(texts: list[Text]) -> None:
    """A whole number followed by "B" ("5B", "20B") is billions - as K is
    thousands and M millions (PsychologyToPhylogeny-AnalysisCultEvo-170:
    the user's rule) - unless the page names a byte unit somewhere ("KB",
    "MiB", "bytes": then "512B" is a size).  (A fraction of a byte is no
    size, so "2.00B" is billions anyway: parse_number.)  Sets the texts'
    values in place."""
    if any(_BYTE_UNIT.search(text_of(t)) for t in texts):
        return
    for t in texts:
        s = text_of(t).strip()
        if _WHOLE_B.fullmatch(s):
            t["value"] = float(s[:-1]) * 1e9


_MILLI_MIN = 2         # milli labels: two or more in a column or row
_MILLI_LINE_EMS = 1.0  # labels of one column within a font size (middles or right ends)


def milli_labels(texts: list[Text]) -> None:
    """A number with a bare "m" ("200m") is in thousandths where the page
    writes other bare SI prefixes ("1n": SPICE's labels), or where a column
    or row of labels holds two or more such numbers and two or more plain
    ones, every thousandth below every plain number above zero
    (640000.640010-007's y axis: 0, 200m ... 800m, 1, 1.2 ... 1.6, in
    volts).  Otherwise a bare "m" may be minutes, months or millions and
    stays unread.  Sets the texts' values in place."""
    cands = [t for t in texts if t["value"] is None and _MILLI_RE.fullmatch(text_of(t).strip())]
    if not cands:
        return
    def milli(t: Text) -> float:
        m = _MILLI_RE.fullmatch(text_of(t).strip())
        assert m is not None             # (only the labels that match are read)
        return float(m.group(1)) * 1e-3
    if any(_BARE_PREFIX_RE.fullmatch(text_of(t).strip()) for t in texts):
        for t in cands:
            t["value"] = milli(t)
        return
    plain = [t for t in texts if t["value"] is not None and _NUMTXT_RE.match(text_of(t).strip())]
    for t in cands:
        size = t.get("size") or 1.0
        b = t["bbox"]
        def line(o: Text, _b: Box = b, _size: float = size) -> bool:
            ob = o["bbox"]
            column = abs((ob[0] + ob[2]) / 2 - (_b[0] + _b[2]) / 2) <= _MILLI_LINE_EMS * _size or \
                abs(ob[2] - _b[2]) <= _MILLI_LINE_EMS * _size
            row = abs((ob[1] + ob[3]) / 2 - (_b[1] + _b[3]) / 2) <= 0.5 * _size
            return column or row
        mates = [o for o in cands if line(o)]
        nums = cast("list[float]", [o["value"] for o in plain if line(o)])   # (numbers only)
        positive = [v for v in nums if v > 0]
        if len(mates) >= _MILLI_MIN and len(nums) >= _MILLI_MIN and positive and \
                max(milli(o) for o in mates) < min(positive):
            t["value"] = milli(t)


_REPEAT_EMS = 0.1  # a text drawn again within 0.1 of a font size is a repeat


def drop_repeated_texts(texts: list[Text]) -> list[Text]:
    """Copies of a text drawn again on (nearly) the same spot - same
    string, font, size and colour, its start within a tenth of its size -
    are one text (Mohamed_Rakha_PhD-072: each of ggplot's four quadrant
    labels drawn 25 776 times, once per data row, 0.01 - 0.04 pt apart;
    103 133 texts made the page take minutes).  Keeps the first."""
    kept, seen = [], {}
    for t in texts:
        s = max(t["size"], 1e-6)
        key = (t["text"], t.get("font"), round(s, 2), t.get("rgb"))
        x, y = t["p0"]
        cell = (round(x / s), round(y / s))
        near = seen.setdefault(key, {})
        if any(abs(x - qx) <= _REPEAT_EMS * s and abs(y - qy) <= _REPEAT_EMS * s
               for dx in (-1, 0, 1) for dy in (-1, 0, 1)
               for qx, qy in near.get((cell[0] + dx, cell[1] + dy), ())):
            continue
        near.setdefault(cell, []).append((x, y))
        kept.append(t)
    return kept


_SMALLCAP_LO = 0.6      # small capitals: 0.6 to 0.85 of the capitals' size
_SMALLCAP_HI = 0.85     # (the largest small capitals)
_SUPER_MAX = 0.9        # a superscript is under 0.9 of the base's size
_SUPER_RAISE_LO = 0.15  # raised by 0.15 to 0.8 of its size
_SUPER_RAISE_HI = 0.8   # (the highest raise)
_SUPER_GAP_EMS = 0.3    # within 0.3 of its size after the base
_UPRIGHT_DEG = 10       # text within 10 degrees of level is not rotated
_SUB_MAX = 0.8          # a subscript is under 0.8 of the base's size
_SUB_DROP_LO = 0.05     # lowered by 0.05 to 0.5 of the base's size
_SUB_DROP_HI = 0.5      # (the lowest drop)
_SUB_GAP_EMS = 0.15     # starting within 0.15 of the base's size after it


def _subscript_of(t: Text, o: Text) -> bool:
    """Is t a subscript of o: a small number or letter or two, set just
    lowered right after o's last letter?"""
    if not (t["size"] < _SUB_MAX * o["size"]) or not text_of(o).strip()[-1:].isalpha() or \
            o.get("rotated") or t.get("rotated"):
        return False
    if not re.fullmatch(r"\d{1,2}|[A-Za-z]{1,2}", text_of(t)):
        return False
    u = math.hypot(*o["up"])
    if u < 1e-9:
        return False
    ux, uy = o["up"][0] / u, o["up"][1] / u
    gx, gy = t["p0"][0] - o["p1"][0], t["p0"][1] - o["p1"][1]
    drop = -(gx * ux + gy * uy)
    along = gx * uy - gy * ux
    return (_SUB_DROP_LO * o["size"] < drop < _SUB_DROP_HI * o["size"] and
            -_SUB_GAP_EMS * o["size"] < along < _SUB_GAP_EMS * o["size"])


def join_subscripts(words: list[Text]) -> tuple[list[Text], set[int]]:
    """Words with the subscripts set right after them joined on ("N" and
    "2" -> "N2", "DT" and "3" -> "DT3": 2411.16433v1-066's category labels,
    whose subscripts were read as tick numbers 1, 2, 3), for reading
    category labels; a word ends with its subscript ("DT3" and "N3" set
    close are two labels).  Returns (the words, the ids of the subscripts
    joined)."""
    out: list[Text] = []
    subs: set[int] = set()
    for t in words:
        o = out[-1] if out else None
        if o is not None and not o.get("_sub") and _subscript_of(t, o):
            j: Text = {**o, "text": text_of(o).rstrip() + text_of(t).strip(), "p1": t["p1"],
                       "_sub": True, "value": None}
            if "glyphs" in o and "glyphs" in t:
                j["glyphs"] = o["glyphs"] + t["glyphs"]
            b = o["bbox"]
            tb = t["bbox"]
            j["bbox"] = (min(b[0], tb[0]), min(b[1], tb[1]), max(b[2], tb[2]), max(b[3], tb[3]))
            j["center"] = ((j["bbox"][0] + j["bbox"][2]) / 2, (j["bbox"][1] + j["bbox"][3]) / 2)
            out[-1] = j
            subs.add(id(t))
            continue
        out.append(t)
    for k, t in enumerate(out):
        if t.get("_sub"):
            t = t.copy()
            del t["_sub"]
            out[k] = t
    return out, subs


def _apart_forms(o: Text, t: Text) -> bool:
    """Are two texts drawn in forms whose boxes do not overlap?  Each is a
    label of its own however close (boxer 45: Excel's category labels, one
    form each, "75-106 um" ending where "106-250 um" starts)."""
    a, b = o.get("form_box"), t.get("form_box")
    if a is None or b is None:
        return False
    return a[2] <= b[0] or b[2] <= a[0] or a[3] <= b[1] or b[3] <= a[1]


def merge_texts(texts: list[Text]) -> list[Text]:
    """Join text pieces that continue each other on the same baseline."""
    out: list[Text] = []
    texts = [_forwards(t) for t in _join_exponent_signs(texts)]
    for t in texts:
        if out:
            o = out[-1]
            before = _goes_before(t, o)
            if before is not None:
                o = o.copy()
                o["text"] = text_of(t) + before + text_of(o)
                o["p0"] = t["p0"]
                if "glyphs" in o and "glyphs" in t:
                    o["glyphs"] = t["glyphs"] + o["glyphs"]
                out[-1] = o
                continue
            d = math.hypot(t["p0"][0] - o["p1"][0], t["p0"][1] - o["p1"][1])
            # mathtext spaces a multiplication sign: "3 × 10^1" (matplotlib's
            # log-axis labels)
            times = (text_of(t).strip() == "\u00d7" and text_of(o).strip()[-1:].isdigit()) or \
                (text_of(o).strip().endswith("\u00d7") and text_of(t).strip()[:1].isdigit())
            # and a minus: "1 \u2212 10^-2" (matplotlib's logit labels)
            times = times or (text_of(t).strip() == "\u2212" and text_of(o).strip() == "1") or \
                (text_of(o).strip() == "1" and text_of(t).strip() == "\u22121") or \
                (text_of(o).strip() == "1\u2212" and text_of(t).strip()[:1] == "1")
            # (R's plotmath spaces ":" and "=" as operators too:
            # Seongmin-PhD-036's slanted "VSM(γ : 0.6)" labels, 1.2 pt gaps
            # at 6.6 pt)
            spaced = (text_of(t).strip() in (":", "=") and text_of(o).strip()[-1:].isalnum()) or \
                (text_of(o).strip().endswith((":", "=")) and text_of(t).strip()[:1].isalnum()) or \
                text_of(o).rstrip().endswith(",")
            # (a comma and a word space go on: "M-Avg," and "ε=|Δ|" in two
            # fonts, 2020.01.30.927558.full-026's model names)
            gap = _SPACED_GAP_EMS if times or spaced else _WORD_GAP_EMS
            if (abs(t["size"] - o["size"]) < _SAME_SIZE_FRAC * max(t["size"], 1e-6) and
                    d < gap * max(t["size"], 1e-6) and text_of(t).strip() and
                    text_of(o).strip() and not _apart_forms(o, t) and not t.get("apart")):
                o = o.copy()
                # (a spaced operator keeps its space: "G = 0.9")
                if spaced and d >= _WORD_GAP_EMS * max(t["size"], 1e-6) and not text_of(o).endswith(" ") \
                        and not text_of(t).startswith(" "):
                    o["text"] = text_of(o) + " "
                o["text"] = text_of(o) + text_of(t)
                o["p1"] = t["p1"]
                if "glyphs" in o and "glyphs" in t:
                    o["glyphs"] = o["glyphs"] + t["glyphs"]
                out[-1] = o
                continue
            # small capitals: "F" then a smaller "ULL" on the same baseline,
            # touching it (LaTeX \textsc: the word keeps the larger size)
            ts, os_ = text_of(t).strip(), text_of(o).strip()
            if (_SMALLCAP_LO * o["size"] <= t["size"] <= _SMALLCAP_HI * o["size"] and ts.isalpha() and
                    ts.isupper() and os_[-1:].isalpha() and os_[-1:].isupper() and
                    d < _WORD_GAP_EMS * o["size"] and not text_of(t)[:1].isspace()):
                o = o.copy()
                o["text"] = text_of(o) + text_of(t)
                o["p1"] = t["p1"]
                if "glyphs" in o and "glyphs" in t:
                    o["glyphs"] = o["glyphs"] + t["glyphs"]
                out[-1] = o
                continue
            # superscript exponent, e.g. "10" followed by a smaller raised "3"
            raise_ = ((t["p0"][0] - o["p1"][0]) * o["up"][0] +
                      (t["p0"][1] - o["p1"][1]) * o["up"][1]) / max(
                math.hypot(*o["up"]), 1e-9)
            along = math.hypot(t["p0"][0] - o["p1"][0] - (o["up"][0] * raise_ / max(math.hypot(*o["up"]), 1e-9)),
                               t["p0"][1] - o["p1"][1] - (o["up"][1] * raise_ / max(math.hypot(*o["up"]), 1e-9)))
            if (t["size"] < _SUPER_MAX * o["size"] and _SUPER_RAISE_LO * o["size"] < raise_ < _SUPER_RAISE_HI * o["size"]
                    and along < _SUPER_GAP_EMS * o["size"] and _power_base(text_of(o))
                    and re.fullmatch(r"\s*[-\u2212+]?\d+\s*", text_of(t))):
                o = o.copy()
                o["text"] = text_of(o).strip() + "^" + text_of(t).strip()
                # extend the label along its baseline to the exponent's end
                bx, by = o["p1"][0] - o["p0"][0], o["p1"][1] - o["p0"][1]
                bl = math.hypot(bx, by)
                if bl > 1e-9:
                    ux, uy = bx / bl, by / bl
                    d = (t["p1"][0] - o["p0"][0]) * ux + (t["p1"][1] - o["p0"][1]) * uy
                    if d > bl:
                        o["p1"] = (o["p0"][0] + ux * d, o["p0"][1] + uy * d)
                out[-1] = o
                continue
        out.append(t.copy())
    for t in out:
        p0, p1, up = t["p0"], t["p1"], t["up"]
        xs = [p0[0], p1[0], p0[0] + up[0], p1[0] + up[0]]
        ys = [p0[1], p1[1], p0[1] + up[1], p1[1] + up[1]]
        t["bbox"] = (min(xs), min(ys), max(xs), max(ys))
        t["center"] = ((min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2)
        ang = math.degrees(math.atan2(p1[1] - p0[1], p1[0] - p0[0])) if p1 != p0 else 0.0
        t["rotated"] = not (abs(ang) < _UPRIGHT_DEG or abs(abs(ang) - 180) < _UPRIGHT_DEG)
        t["angle"] = ang
        t["value"] = parse_number(text_of(t))
        if t["value"] is None and (pv := parse_pair(text_of(t))) is not None:
            t["value"], t["pair"] = pv
        t["date"] = t["value"] is not None and parse_date(text_of(t)) is not None
    return out


_PAIR_RE = re.compile(r"\s*([^()]+?)\s*\(\s*([^()]+?)\s*\)\s*")


def parse_pair(s: str) -> tuple[float, float] | None:
    """A label of two numbers, the second in brackets: "50% (71)" -> (50.0,
    71.0); None for any other text.  The first is the label's value (its
    place on the scale), the second goes with it (2604.19400v1-015's x
    labels: a share of the samples and their total amount)."""
    m = _PAIR_RE.fullmatch(s)
    if not m:
        return None
    a, b = parse_number(m.group(1)), parse_number(m.group(2))
    return (a, b) if a is not None and b is not None else None


# category labels that name a range of values (the user asked for these
# to be written "min,max"): "30-39", "0-75 um", "425-2000 um", intervals
# "(2,4]", "[-Inf,0]", open ends "< 29", "> 60", "60+".  Letters after a
# number are its unit (the user asked for this): an SI unit gives the
# value in base units, as parse_number does; any other is dropped
_RANGE_NUM = r"[+-]?(?:\d+(?:\.\d*)?|\.\d+)"
_RANGE_UNIT = r"[A-Za-zµμ%][A-Za-zµμ%/\d\^]*"
_RANGE_DASH_RE = re.compile(rf"\s*({_RANGE_NUM})\s*({_RANGE_UNIT})?\s*[-–—]\s*({_RANGE_NUM})\s*({_RANGE_UNIT})?\s*")
_RANGE_ENDS_RE = re.compile(rf"\s*([\[(])\s*([+-]?(?:inf|Inf|INF)|{_RANGE_NUM})\s*[,;]\s*([+-]?(?:inf|Inf|INF)|{_RANGE_NUM})\s*([\])])\s*({_RANGE_UNIT})?\s*")
_RANGE_OPEN_RE = re.compile(rf"\s*(<=?|>=?|≤|≥|≦|≧)\s*({_RANGE_NUM})\s*({_RANGE_UNIT})?\s*")
_RANGE_PLUS_RE = re.compile(rf"\s*({_RANGE_NUM})\s*({_RANGE_UNIT})?\s*\+\s*")


def range_unit(s: str) -> str | None:
    """The unit written after the numbers of a range label ("0-75 um" ->
    "um"), None if it has none or is no range."""
    for rx, k in ((_RANGE_DASH_RE, 4), (_RANGE_ENDS_RE, 5), (_RANGE_OPEN_RE, 3), (_RANGE_PLUS_RE, 2)):
        m = rx.fullmatch(s)
        if m:
            return m.group(k) or (m.group(2) if rx is _RANGE_DASH_RE else None)
    return None


def _range_value(num: str, unit: str | None) -> float | None:
    """A number of a range label in its unit: in base units for an SI unit
    (parse_number), else the number itself."""
    if num.lower().lstrip("+-") == "inf":
        return -math.inf if num.startswith("-") else math.inf
    if unit:
        v = parse_number(num + " " + unit)
        if v is None:
            v = parse_number(num + unit)
        if v is not None:
            return v
    return parse_number(num)


def parse_range(s: str, unit: str | None = None) -> tuple[float, float] | None:
    """The range a category label names, (low, high): "30-39" -> (30, 39),
    "0-75 um" -> (0, 7.5e-05), "(2,4]" -> (2, 4), "[-Inf,0]" -> (-inf, 0),
    "< 29" -> (-inf, 29), "> 60" and "60+" -> (60, inf); None for any other
    text.  `unit`: the unit of a label that writes none (its axis's other
    labels do: boxer 45's "425-2000" with "um" on a line of its own)."""
    m = _RANGE_DASH_RE.fullmatch(s)
    if m:
        u = m.group(4) or m.group(2) or unit
        a, b = _range_value(m.group(1), m.group(2) or u), _range_value(m.group(3), u)
        return (a, b) if a is not None and b is not None and a <= b else None
    m = _RANGE_ENDS_RE.fullmatch(s)
    if m:
        u = m.group(5) or unit
        a, b = _range_value(m.group(2), u), _range_value(m.group(3), u)
        return (a, b) if a is not None and b is not None and a <= b else None
    m = _RANGE_OPEN_RE.fullmatch(s)
    if m:
        v = _range_value(m.group(2), m.group(3) or unit)
        if v is None:
            return None
        return (-math.inf, v) if m.group(1) in ("<", "<=", "≤", "≦") else (v, math.inf)
    m = _RANGE_PLUS_RE.fullmatch(s)
    if m:
        v = _range_value(m.group(1), m.group(2) or unit)
        return (v, math.inf) if v is not None else None
    return None


def category_ranges(names: list[str]) -> dict[str, tuple[float, float]] | None:
    """The ranges of an axis's category labels when every label names one
    (two labels at least, at least one with two finite ends): {name:
    (low, high)}; None otherwise.  A label without a unit takes the unit
    its neighbours share."""
    if len(names) < 2:
        return None
    units = {u for u in (range_unit(n) for n in names) if u}
    unit = units.pop() if len(units) == 1 else None
    out = {}
    for n in names:
        r = parse_range(n, unit)
        if r is None:
            return None
        out[n] = r
    if not any(math.isfinite(a) and math.isfinite(b) for a, b in out.values()):
        return None
    return out


def range_text(r: tuple[float, float]) -> str:
    """A range written "min,max" (-inf and inf for open ends)."""
    return "{},{}".format(*tuple(f"{v:.15g}" for v in r))


def shift_range_label(s: str, delta: float) -> str | None:
    """A range label moved by `delta` in each finite number, written as
    the label is ("(10,12]" by -2 -> "(8,10]"); None if it is no range."""
    if parse_range(s) is None:
        return None

    out, last = [], 0
    for m in re.finditer(r"\d+(?:\.\d*)?|\.\d+", s):
        a = m.start()
        # (a minus just before is the number's sign at the start or after
        # a bracket, comma or space; between two numbers it is the dash)
        before = s[:a].rstrip()
        neg = before.endswith("-") and before[:-1].rstrip()[-1:] in ("", "[", "(", ",", ";", "<", ">")
        if neg:
            a = len(before) - 1
        out.append(s[last:a])
        out.append("%.15g" % ((-1 if neg else 1) * float(m.group(0)) + delta))
        last = m.end()
    out.append(s[last:])
    return "".join(out)


def split_numbers(t: Text) -> list[Text]:
    """A level text of two or more numbers set as one string with spaces
    ("12.8 25.6": Memory_systems_cacheDRAMdisk-051's last two category
    labels, close together) as one item per number, placed by its glyphs;
    any other text as itself.  Returns a list."""
    words = text_of(t).split()
    gl = t.get("glyphs")
    if len(words) < 2 or t.get("rotated") or not gl or \
            any(parse_number(w) is None for w in words) or \
            len([g for g in gl if not g[0].isspace()]) != sum(len(w) for w in words):
        return [t]
    gl = [g for g in gl if not g[0].isspace()]
    out: list[Text] = []
    k = 0
    up = t["up"]
    for w in words:
        part = gl[k:k + len(w)]
        k += len(w)
        p0, p1 = part[0][1], part[-1][2]
        xs = [p0[0], p1[0], p0[0] + up[0], p1[0] + up[0]]
        ys = [p0[1], p1[1], p0[1] + up[1], p1[1] + up[1]]
        u: Text = {**t, "text": w, "p0": p0, "p1": p1, "glyphs": part, "value": parse_number(w),
                   "bbox": (min(xs), min(ys), max(xs), max(ys))}
        u["center"] = ((u["bbox"][0] + u["bbox"][2]) / 2, (u["bbox"][1] + u["bbox"][3]) / 2)
        out.append(u)
    return out


def is_number(t: Text) -> bool:
    """A numeric label (a date such as "May 2020" may also be a title or a
    legend label)."""
    return t["value"] is not None and not t.get("date")


_RULE_AXIS_PT = 0.1       # an axis-aligned rule: ends within 0.1 pt across
_RULE_MIN_PT = 20         # rules 20 pt or more long
_CLIP_SLACK_PT = 0.5      # inside its clip within 0.5 pt
_MINUS_ASPECT = 2.5       # a minus is 2.5 times as long as thick
_MINUS_CELL_PT = 8.0      # minus candidates filed in cells of 8 pt
_MINUS_BEFORE_EMS = 0.5   # a minus ends within 0.5 of a font size before the number
_MINUS_OVERLAP_EMS = 0.1  # or overlaps it by 0.1
_MINUS_MAX_W = 0.9        # a minus is under 0.9 of a font size long
_MINUS_MAX_H = 0.2        # and under 0.2 thick
_MINUS_LO_EMS = 0.1       # its middle 0.1 to 0.55 of a font size above the baseline
_MINUS_HI_EMS = 0.55      # (the highest minus)
_ON_RULE_PT = 0.3         # a dash on a rule's end within 0.3 pt is the rule's
_RULE_ROW_PT = 0.1        # rows of dashes level within 0.1 pt
_DASH_ROW_GAP_PT = 8.0    # dashes of a row 2 to 8 pt apart
_DASH_ALIKE_PT = 0.05     # dashes alike within 0.05 pt


def attach_vector_minus(texts: list[Text], paths: list[Path]) -> None:
    """Some generators (e.g. matplotlib with Type3 fonts) draw the minus sign
    of a tick label as a filled path instead of text.  Find a thin horizontal
    bar just left of a numeric label and make the label negative."""
    bars, uprights, axis_lines = [], set(), []
    for p in paths:
        clip = p.clip
        for a, e in straight_segments(p.subpaths):
            if abs(a[0] - e[0]) < _RULE_AXIS_PT and abs(a[1] - e[1]) >= _RULE_MIN_PT:
                ly0, ly1 = min(a[1], e[1]), max(a[1], e[1])
                if clip is not None:
                    # only the part in view: the error bars of 2401.16279-023's
                    # log bar chart run off the page (to y = -49419), clipped,
                    # past the minus sign of a "10^-1" in another graph
                    if not clip[0] - _CLIP_SLACK_PT <= a[0] <= clip[2] + _CLIP_SLACK_PT:
                        continue
                    ly0, ly1 = max(ly0, clip[1]), min(ly1, clip[3])
                    if ly1 - ly0 < _RULE_MIN_PT:
                        continue
                axis_lines.append((a[0], ly0, ly1))
        for sp in p.subpaths:
            x0, y0, x1, y1 = subpath_bbox(sp)
            w, h = x1 - x0, y1 - y0
            if w > 0 and w > _MINUS_ASPECT * h:
                bars.append((x0, y0, x1, y1))
            elif h > 0 and h > _MINUS_ASPECT * w:
                uprights.add((round((x0 + x1) / 2, 1), round((y0 + y1) / 2, 1)))
    # only dashes that could be a number's minus sign are looked at
    # further (2305.15675v1-015: 34 000 dashes, each compared with every
    # other and every axis line, took four minutes)
    nums = [t for t in texts
            if t["value"] is not None and not t["rotated"] and not text_of(t).strip().startswith("-")]
    cell = _MINUS_CELL_PT
    near = {}
    for t in nums:
        s = t["size"] or 1.0
        for gx in range(int((t["bbox"][0] - _MINUS_BEFORE_EMS * s) // cell), int((t["bbox"][0] + _MINUS_OVERLAP_EMS * s) // cell) + 1):
            near.setdefault((gx, int(t["p0"][1] // cell)), []).append(t)
            near.setdefault((gx, int(t["p0"][1] // cell) + 1), []).append(t)

    def may_be_minus(b: Box) -> bool:
        x0, y0, x1, y1 = b
        for t in near.get((int(x1 // cell), int(((y0 + y1) / 2) // cell)), ()):
            s = t["size"] or 1.0
            if (x1 - x0) < _MINUS_MAX_W * s and (y1 - y0) < _MINUS_MAX_H * s and \
                    t["bbox"][0] - _MINUS_BEFORE_EMS * s <= x1 <= t["bbox"][0] + _MINUS_OVERLAP_EMS * s and \
                    t["p0"][1] + _MINUS_LO_EMS * s <= (y0 + y1) / 2 <= t["p0"][1] + _MINUS_HI_EMS * s:
                return True
        return False
    by_height = {}
    for b in bars:
        by_height.setdefault(round(b[1], 1), []).append(b)
    all_bars = bars
    bars = [b for b in bars if may_be_minus(b)]
    # the cross bar of a '+' marker is no minus sign
    bars = [b for b in bars
            if (round((b[0] + b[2]) / 2, 1), round((b[1] + b[3]) / 2, 1)) not in uprights]
    # nor is a tick mark touching a vertical axis or frame line, or crossed
    # by one (Memory_systems_cacheDRAMdisk-062's right axis: ticks across
    # the line, 50 ... 250 read as -50 ... -250)
    bars = [b for b in bars
            if not any((min(abs(b[0] - lx), abs(b[2] - lx)) <= _ON_RULE_PT or b[0] < lx < b[2]) and
                       ly0 - _CLIP_SLACK_PT <= b[1] <= ly1 + _CLIP_SLACK_PT
                       for lx, ly0, ly1 in axis_lines)]
    # nor a tick of a colour bar: ggplot marks each value on both edges of
    # the bar, two dashes of one length at one height (Maj-Petr_PhD-077's
    # "1e+06" read as "-1e+06")
    def twinned(b: Box) -> bool:
        return any(o is not b and abs(o[1] - b[1]) <= _DASH_ALIKE_PT and abs(o[3] - b[3]) <= _DASH_ALIKE_PT and
                   abs((o[2] - o[0]) - (b[2] - b[0])) <= _DASH_ALIKE_PT and
                   2.0 <= abs(o[0] - b[0]) <= _DASH_ROW_GAP_PT
                   for k in (round(b[1] - _RULE_ROW_PT, 1), round(b[1], 1), round(b[1] + _RULE_ROW_PT, 1))
                   for o in by_height.get(k, ()))
    bars = [b for b in bars if not twinned(b)]
    del all_bars
    found = []                              # (label, its bar)
    for t in texts:
        if t["value"] is None or t["rotated"] or text_of(t).strip().startswith("-"):
            continue
        s = t["size"] or 1.0
        bx0 = t["bbox"][0]
        base = t["p0"][1]
        for b in bars:
            x0, y0, x1, y1 = b
            if (x1 - x0) < _MINUS_MAX_W * s and (y1 - y0) < _MINUS_MAX_H * s and \
                    bx0 - _MINUS_BEFORE_EMS * s <= x1 <= bx0 + _MINUS_OVERLAP_EMS * s and \
                    base + _MINUS_LO_EMS * s <= (y0 + y1) / 2 <= base + _MINUS_HI_EMS * s:
                found.append((t, b))
                break
    # nor are the dashes of a column (one left and right edge) one of
    # which stands before a 0: no axis labels a value -0, so they are the
    # ticks of a colour bar with no outline (2602.04824v1-010: seaborn's
    # 0 ... 7 read as -0 ... -7)
    cols = {}
    for t, b in found:
        cols.setdefault((round(b[0], 1), round(b[2], 1)), []).append(t)
    ticks = {k for k, ts in cols.items() if len(ts) >= 2 and any(t["value"] == 0 for t in ts)}
    for t, (x0, y0, x1, y1) in found:
        if (round(x0, 1), round(x1, 1)) in ticks:
            continue
        t["value"] = -cast(float, t["value"])
        t["text"] = "-" + text_of(t)
        t["bbox"] = (x0, t["bbox"][1], t["bbox"][2], t["bbox"][3])
        t["center"] = ((x0 + t["bbox"][2]) / 2, t["center"][1])
        t["_minus_x0"] = x0
    _join_vector_minus_exponents(texts)


_EXP_BASE_MAX = 0.9    # an exponent is under 0.9 of the base's size
_EXP_BEFORE_EMS = 0.1  # its minus starts from 0.1 of a font size before the base's end
_EXP_AFTER_EMS = 0.4   # to 0.4 after it


def _join_vector_minus_exponents(texts: list[Text]) -> None:
    """'10' and a smaller raised exponent whose minus sign is a drawn bar
    between them (attach_vector_minus made the exponent '-2') are one label,
    10^-2: matplotlib's mathtext draws the minus of 2401.16279-023's
    "10^{-2}" and "10^{-1}" as filled bars, and the gap the bar takes kept
    merge_texts from joining the exponent (both labels read 10).  The bar
    must start within 0.4 of the base's size after the base's end, the
    exponent be smaller than 0.9 of it and raised 0.15 to 0.8 of it above
    its baseline."""
    drop = set()
    for t in texts:
        x0 = t.pop("_minus_x0", None)
        if x0 is None or t["rotated"]:
            continue
        for o in texts:
            if o is t or id(o) in drop or o["rotated"] or o["value"] is None:
                continue
            s = o["size"] or 1.0
            if not _power_base(text_of(o)) or t["size"] >= _EXP_BASE_MAX * s:
                continue
            raise_ = t["p0"][1] - o["p0"][1]
            if (o["bbox"][2] - _EXP_BEFORE_EMS * s <= x0 <= o["bbox"][2] + _EXP_AFTER_EMS * s
                    and _SUPER_RAISE_LO * s < raise_ < _SUPER_RAISE_HI * s):
                o["text"] = text_of(o).strip() + "^" + text_of(t).strip()
                o["value"] = parse_number(text_of(o))
                o["p1"] = (t["p1"][0], o["p1"][1])
                o["bbox"] = (o["bbox"][0], o["bbox"][1], max(o["bbox"][2], t["bbox"][2]), o["bbox"][3])
                o["center"] = ((o["bbox"][0] + o["bbox"][2]) / 2, o["center"][1])
                drop.add(id(t))
                break
    if drop:
        texts[:] = [t for t in texts if id(t) not in drop]


_DATE_DASH_EMS = 0.8     # a date's dash: a drawn bar at most 0.8 of the size long,
_DATE_GAP_EMS = 0.8      # in a gap of at most 0.8 of the size between two numbers,
_DATE_MID_FRAC = 0.35    # at their mid-height (within 35% of their height)
_DATE_LEVEL_FRAC = 0.2   # the numbers level within 20% of their height


def join_dashed_dates(texts: list[Text], paths: list[Path]) -> list[Text]:
    """Numbers set in a row with a drawn dash in each gap between them, read
    as one date when the joined text is one ("2019" "05" "13" ->
    "2019-05-13"): 2101.10789-008's date labels, their digits outlined
    (read by shape) and their hyphens separate filled bars, which the
    digit reader does not take.  The pieces are replaced by the date.
    Returns the texts."""
    nums = sorted((t for t in texts if t["value"] is not None and not t.get("rotated") and
                   re.fullmatch(r"\d{1,4}", (t.get("text") or "").strip())),
                  key=lambda t: t["bbox"][0])
    if len(nums) < 2:
        return texts
    bars = []
    for p in paths:
        if not p.fill:
            continue
        for sp in p.subpaths:
            x0, y0, x1, y1 = subpath_bbox(sp)
            if x1 - x0 > _MINUS_ASPECT * (y1 - y0) > 0:
                bars.append((x0, y0, x1, y1))
    if not bars:
        return texts

    def dash_between(a: Text, b: Text) -> bool:
        ab, bb = a["bbox"], b["bbox"]
        s = max(a["size"] or 1.0, b["size"] or 1.0)
        h = max(ab[3] - ab[1], bb[3] - bb[1])
        if not 0 <= bb[0] - ab[2] <= _DATE_GAP_EMS * s or \
                abs(ab[1] - bb[1]) > _DATE_LEVEL_FRAC * h or abs(ab[3] - bb[3]) > _DATE_LEVEL_FRAC * h:
            return False
        mid = 0.25 * (ab[1] + ab[3] + bb[1] + bb[3])
        return any(ab[2] - 0.5 <= q[0] and q[2] <= bb[0] + 0.5 and q[2] - q[0] <= _DATE_DASH_EMS * s and
                   abs(0.5 * (q[1] + q[3]) - mid) <= _DATE_MID_FRAC * h for q in bars)
    gone: set[int] = set()
    joined: list[Text] = []
    for i, a in enumerate(nums):
        if id(a) in gone:
            continue
        run = [a]
        for b in nums[i + 1:]:
            if id(b) in gone:
                continue
            if b["bbox"][0] - run[-1]["bbox"][2] > _DATE_GAP_EMS * max(run[-1]["size"] or 1.0, 1.0):
                if b["bbox"][0] > run[-1]["bbox"][2]:
                    break
                continue
            if dash_between(run[-1], b):
                run.append(b)
        if len(run) < 2:
            continue
        text = "-".join(text_of(t).strip() for t in run)
        if parse_date(text) is None:
            continue
        bs = [t["bbox"] for t in run]
        box = (min(q[0] for q in bs), min(q[1] for q in bs), max(q[2] for q in bs), max(q[3] for q in bs))
        u: Text = {**a, "text": text, "bbox": box, "value": parse_number(text), "date": True,
                   "center": (0.5 * (box[0] + box[2]), 0.5 * (box[1] + box[3]))}
        if "p1" in run[-1]:
            u["p1"] = run[-1]["p1"]
        joined.append(u)
        gone.update(id(t) for t in run)
    if not joined:
        return texts
    return [t for t in texts if id(t) not in gone] + joined
