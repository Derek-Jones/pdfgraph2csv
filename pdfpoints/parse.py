"""Values parsed from strings, with no page or drawing: numbers (with units, SI
prefixes, thousands separators, signs), quantities, durations, months and
dates, pairs and ranges.
"""

from __future__ import annotations

import calendar
import datetime
import math
import re

from .context import SETTINGS
from .scope import PageCache

NUMTXT_RE = re.compile(r"^[+-]?(\d+(\.\d*)?|\.\d+)([eE][+-]?\d+)?$")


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
              "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9, "T": 1e12,
              # (femto: HSPICE's bare "1f", read through the words of a
              # label - normalise.words)
              "f": 1e-15}


_SI_RE = re.compile(r"([+-]?(?:\d+\.?\d*|\.\d+))\s*([pnu\u00b5\u03bcmkKMGT]?)(W|Hz|V|A|J|F|\u03a9|Ohm)"
                    r"|([+-]?(?:\d+\.?\d*|\.\d+))\s*([pnu\u00b5\u03bcmk])(m)")


# a bare SI prefix that cannot be anything else (HSPICE's "1n", "3n"
# seconds: 640000.640010-007); a bare "m" is milli only where the page
# says so (milli_labels)
BARE_PREFIX_RE = re.compile(r"([+-]?(?:\d+\.?\d*|\.\d+))([fpnu\u00b5\u03bc])")


# ranges in words, one or several set as one string: "0 to 0.5 0.5 to 1"
RANGES_RE = re.compile(r"[-\u2212]?[\d.]+ to [-\u2212]?[\d.]+(?: [-\u2212]?[\d.]+ to [-\u2212]?[\d.]+)*")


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


# an amount of money in thousands, millions, billions or trillions, the
# letter between the number and the currency or after both: "70 b\u20ac"
# (embeddedsystems-study-181105_en-136), "$5B", "\u00a32bn"
_MONEY_RE = re.compile(r"([+-]?(?:\d+\.?\d*|\.\d+))([kKmMbBtT]|[mM]n|[bB]n|[tT]n)")
_MONEY = {"k": 1e3, "m": 1e6, "b": 1e9, "t": 1e12}


def _money(rest: str) -> float | None:
    """An amount less its currency sign: "70b" -> 7e10, "300" -> 300."""
    m = _MONEY_RE.fullmatch(rest)
    return float(m.group(1)) * _MONEY[m.group(2)[0].lower()] if m else parse_number(rest)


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
    if "$" in t and (m := _MONEY_RE.fullmatch(t.replace("$", "", 1))):
        return _money(m.group())
    if t and (t[0] in _CURRENCY or t[-1] in _CURRENCY or t[:2] in ("-" + c for c in _CURRENCY)):
        rest = t.replace(t[0] if t[0] in _CURRENCY else t[-1] if t[-1] in _CURRENCY else t[1], "", 1)
        if rest and not any(c in _CURRENCY for c in rest):
            return _money(rest)
        return None
    m = _FRACTION_RE.fullmatch(t)
    if m and int(m.group(2)) > 0:
        return int(m.group(1)) / int(m.group(2))
    if len(t) <= 2 and t[-1:] in _VULGAR and (len(t) == 1 or t[0] in "+-" or t[0].isdecimal()):
        # (isdecimal: a raised "\u00b2" is a digit too, and float() refuses it)
        whole = float(t[0]) if len(t) == 2 and t[0].isdecimal() else 0.0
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


# 2^3, e^-1: powers of 2 and e (log axes of base 2 or e)
_OTHER_POWER_RE = re.compile(r"(2|e|2\.71828\d*)\^([+-]?(?:\d+(?:\.\d*)?|\.\d+))")


# (each string's value read once a page: cbook1_2's pages of words were
# read three times over, 357 000 times in all)
_NUMBERS: PageCache[tuple[str, bool], float | None] = PageCache()


def plain_number(s: str) -> bool:
    """Is s a number written plainly (a true minus or commas allowed)?"""
    try:
        float(s.replace("\u2212", "-").replace(",", ""))
    except ValueError:
        return False
    return True


def parse_number(s: str) -> float | None:
    """_parse_number with the --decimal-comma setting, remembered for the
    page."""
    key = (s, SETTINGS.decimal_comma)
    try:
        return _NUMBERS[key]
    except KeyError:
        v = _NUMBERS[key] = _parse_number(s, SETTINGS.decimal_comma)
        return v


def _parse_number(s: str, decimal_comma: bool) -> float | None:
    """Numeric value of a label: plain numbers, 1,000 / $5 / 25%, 10^3 and
    2x10^3, unicode minus signs, sizes and scaled numbers (10kB, 1MB, 2KiB,
    10k, 1.5x: see _SUFFIX), durations (in seconds, see parse_duration),
    quantities with SI units (in the base unit, see parse_quantity),
    '95-style years and dates (as decimal years, see parse_date); None if
    not a number, or not one a float can hold (such as 10^602 in body
    text; 10^308 and 10^-320 are held).  A comma separates thousands
    ("2,000", "1,000,000"), unless `decimal_comma` (the
    --decimal-comma setting) makes it the decimal point, dots then
    separating thousands ("4,0" is 4, "1.234,5" is 1234.5): the user asked
    for thousands by default and the option for the other convention
    (Korotayev_Doomsday_preprint-005's axis 4,0 ... 0,0 needs it)."""
    if "," in s:
        s = s.replace(".", "").replace(",", ".") if decimal_comma else s.replace(",", "")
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
    # (a plus sign of a font with no map, known by its shape alone and
    # taken for a times sign: "2.0e\u00d701" - pdf-stress seed 21's 9b1ec656fe6f)
    t = re.sub(r"(?<=\d[eE])[\u00d7](?=\d\d$)", "+", t)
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
    # (the times sign may be a dot: pgfplots' "4·10^1", \cdot - pdf-stress
    # seed 6, da580a822ef5)
    m = re.fullmatch(r"([+-]?[\d.]+|[+-])?[x\u00d7\u00b7\u22c5\*]?10\^([+-]?(?:\d+(?:\.\d*)?|\.\d+))", t)
    if m:  # 10^3, 2x10^3 or -10^3
        mant_s, exp_s = m.group(1) or "1", m.group(2)
        if mant_s in "+-":
            if t[1:2] in "x\u00d7\u00b7\u22c5*":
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
    if NUMTXT_RE.match(t):
        return _in_float_range(float(t), re.split(r"[eE]", t)[0])
    m = BARE_PREFIX_RE.fullmatch(t)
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


_FULL_MONTHS = ["january", "february", "march", "april", "may", "june", "july", "august", "september", "october", "november", "december"]
_MONTH_MIN_LETTERS = 3  # a month name is 3 letters or more


def month_index(s: str) -> int | None:
    """'Jan', 'January', 'Sept', 'jan.', 'Janu' -> 0 ... 'Dec' -> 11 (None if
    not a month name)."""
    w = s.strip().rstrip(".").lower()
    if len(w) < _MONTH_MIN_LETTERS or not w.isalpha():
        return None
    return next((i for i, full in enumerate(_FULL_MONTHS) if full.startswith(w)), None)


# dates written out in full: 2010-03-15, Mar 2010, 15 March 2010, March 15, 2010
_MONTH_WORD = r"[A-Za-z]{3,9}\.?"
_DATE_RES = [re.compile(p) for p in (
    r"\d{4}-\d{1,2}-\d{1,2}",
    _MONTH_WORD + r"[\s\-]*\d{4}",
    r"\d{1,2}[\s\-]*" + _MONTH_WORD + r"[\s\-]*\d{4}",
    _MONTH_WORD + r"\s*\d{1,2},?\s*\d{4}")]


_YEAR_MONTH_RE = re.compile(r"((?:1[89]|2[01])\d\d)-(0[1-9]|1[0-2])")


def year_month(s: str) -> re.Match[str] | None:
    """A label written year-month, "2019-04" (its dash a hyphen or, as R's
    pdf() draws it, a minus sign: stress-r-months-minus): the match of its
    two numbers.  "2010-11" is one too, unless its axis reads ranges."""
    return _YEAR_MONTH_RE.fullmatch(s.strip().replace("\u2212", "-"))


# quarters of a year: Q1'14, Q1 2014, Q1-14 (= the start of 2014), 2014 Q1,
# 2014-Q1 (diss_finalfinal-067's "Q1\u201914" ... "Q1\u201918")
_QUARTER_RE = re.compile(r"[Qq]([1-4])[\s\-/]*['\u2019]?(\d\d|\d{4})")
_YEAR_QUARTER_RE = re.compile(r"(\d{4})[\s\-/]*[Qq]([1-4])")

# Stata's monthly dates: 1943m1, 1945m12 (GovernmentPurchasesPlant-LevelPro_preview-029)
_STATA_MONTH_RE = re.compile(r"(\d{4})m(1[0-2]|[1-9])")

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
    return None if mi is None else _yearless_day(mi + 1, int(day_s))


def _yearless_day(month: int, day: int) -> float | None:
    """The day of a year that is not a leap year; None if there is no such."""
    if not 1 <= month <= 12 or not 1 <= day <= calendar.monthrange(2001, month)[1]:
        return None
    return float(datetime.date(2001, month, day).timetuple().tm_yday)


_NUM_DAY_MONTH_RE = re.compile(r"(\d{1,2})[/.](\d{1,2})")


def _numeric_day_of_year(s: str, order: str) -> float | None:
    """'01/03' -> its day of the year, read as day/month when `order` is
    "dm" (1 March: 60) or month/day when "md" (3 January: 3); None if not
    one."""
    m = _NUM_DAY_MONTH_RE.fullmatch(s)
    if not m:
        return None
    a, b = int(m.group(1)), int(m.group(2))
    return _yearless_day(b, a) if order == "dm" else _yearless_day(a, b)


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
    day = _day_of_year(date_s, month_first=False)
    if day is None:
        day = _day_of_year(date_s, month_first=True)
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
    # (matplotlib draws the dashes of ISO dates as minus signs, U+2212:
    # 2604.20779v1-027's "2026\u221202\u221215")
    s = s.strip().replace("\u2212", "-")
    if ":" in s:
        return parse_date_time(s)
    m = _QUARTER_RE.fullmatch(s) or _YEAR_QUARTER_RE.fullmatch(s)
    if m:
        q, y = (m.group(1), m.group(2)) if m.re is _QUARTER_RE else (m.group(2), m.group(1))
        year = int(y) if len(y) == 4 else (1900 + int(y) if int(y) >= _CENTURY_PIVOT else 2000 + int(y))
        return year + (int(q) - 1) / 4.0
    if (m := _STATA_MONTH_RE.fullmatch(s)) is not None:
        return int(m.group(1)) + (int(m.group(2)) - 1) / 12.0
    m = _MONTH_YY_RE.fullmatch(s)
    if m and (mi := month_index(m.group(1))) is not None:
        yy = int(m.group(2))
        return (1900 + yy if yy >= _CENTURY_PIVOT else 2000 + yy) + mi / 12.0
    if not any(r.fullmatch(s) for r in _DATE_RES):
        return None
    from dateutil import (
        parser as dateparser,  # (loaded for a date written out only: 6 ms)
    )
    try:
        d = dateparser.parse(s, default=datetime.datetime(2000, 1, 1))  # noqa: DTZ001 - labels carry no time zone
    except (ValueError, OverflowError):
        return None
    year, month, day = int(d.year), int(d.month), int(d.day)
    days = calendar.monthrange(year, month)[1]
    return year + (month - 1 + (day - 1) / days) / 12.0


SHORT_YEAR_RE = re.compile("[\u0027\u2019\u2018\u2032`](\\d\\d)")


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
    """A number of a range label as written, in the label's own unit (the
    user's rule: output in the units of the input - gordon_cpu-014's
    "0-1 year" is 0,1, not 0,31557600 seconds).  The unit is only checked:
    a number with it must read as a number."""
    if num.lower().lstrip("+-") == "inf":
        return -math.inf if num.startswith("-") else math.inf
    if unit and parse_number(num + " " + unit) is None and parse_number(num + unit) is None:
        return None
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
    # (one unit however spelt: "year" and "years" are one, so gordon_cpu-
    # 014's ">4" after "3-4 years" is 4 years too)
    units = {u for u in (range_unit(n) for n in names) if u}
    if len(units) > 1 and len({parse_number("1 " + u) for u in units}) == 1:
        units = {min(units, key=len)}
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
