"""Making an axis from a group of tick places and its labels, and the
helpers the ways of finding axes share.
"""

from __future__ import annotations

import bisect
import math
import re
import sys
from collections.abc import Sequence
from typing import TYPE_CHECKING, Callable, cast

from ..geometry import bbox_of, height, median, mid_x, mid_y, union_box, vertices, width
from ..model import (
    Axis,
    AxisMap,
    Blob,
    Box,
    FuncMap,
    Label,
    Labelled,
    LabelPairs,
    Line,
    LinearMap,
    LogMap,
    NameLabel,
    NameTicks,
    NumberLabel,
    Path,
    ScaleTicks,
    Text,
    TickGroup,
    Ticks,
    is_nominal,
    new_axis,
    pieces_of,
    text_of,
)
from ..parse import month_index, parse_date_time, parse_number
from ..parts import parts_of
from ..rules import PlugPoint, Step
from ..scales import fit_axis, nominal_map, piecewise_axis
from ..spatial import SortedIndex
from ..text.label_pieces import (
    join_digits_at_ticks,
    join_label_pieces,
    split_labels_at_ticks,
)
from ..text.label_values import (
    compose_month_axis,
    duration_axis,
    fix_short_year_centuries,
    mixed_unit_durations,
    spread_unit_prefix,
)
from ..text.labels import label_anchor, nominal_axis, snapped_angle
from ..text.tick_labels import assign_labels

if TYPE_CHECKING:
    from ..page import Page


TICK_SAME_PT = 0.05         # ticks this close (pt) are one tick (filled and outlined)
RUN_MIN_TICKS = 3    # an even run has 3 ticks or more
_INTERIOR_MIN_PT = 5  # a line runs into the plot by more than 5 pt


def interior_side(a: Axis, perp_lines: list[Line]) -> int:
    """+1 / -1: the side of an axis line on which its plot box lies, from
    the perpendicular frame lines that meet the axis' ends (0 = unknown)."""
    if not a["has_line"]:
        return 0
    side = 0
    for end in (a["lo"], a["hi"]):
        for lo, hi, pos in perp_lines:
            if abs(pos - end) > 1.0:
                continue
            if abs(lo - a["pos"]) < 1.0 and hi - a["pos"] > _INTERIOR_MIN_PT:
                side += 1
            elif abs(hi - a["pos"]) < 1.0 and a["pos"] - lo > _INTERIOR_MIN_PT:
                side -= 1
    return (side > 0) - (side < 0)


def labels_in_use(axes: list[Axis], strong: bool = False) -> set[int]:
    """Ids of the text items that already label one of `axes` (with
    strong=True: of an axis fitted to three labels or more, or a category
    axis); a label read from words or fragments of texts (tick_reading)
    counts those texts too."""
    return {id(t) for a in axes
            if not strong or is_nominal(a) or a["map"].get("n", 0) > 2
            for _, tx in a.get("labels", ())
            for t in (tx, *pieces_of(tx))}


def zero_lines(axes: list[Axis]) -> list[tuple[Axis, float]]:
    """Each y axis on a linear scale, with the page place of its value 0
    (where bars stand): (axis, y)."""
    out = []
    for ya in axes:
        m = ya["map"]
        if ya["orient"] == "y" and m["kind"] == "linear" and m.get("a"):
            out.append((ya, -m["b"] / m["a"]))
    return out


def axes_on(axes: list[Axis], orient: str, line: Line, tol: float) -> list[Axis]:
    """The axes of `axes` lying along `line` (lo, hi, pos), within `tol`."""
    lo, hi, pos = line
    return [b for b in axes if b["orient"] == orient and abs(b["pos"] - pos) <= tol and
            b["lo"] < hi and lo < b["hi"]]


_EVEN_GAPS_FRAC = 0.05  # evenly spaced: every gap within 5% of the median


def evenly_spaced(cs: list[float]) -> bool:
    """Whether the sorted positions cs step evenly (within 5%; one position
    does, with no step)."""
    gaps = [q - p for p, q in zip(cs, cs[1:])]
    if not gaps:
        return True
    med = median(gaps)
    return med > 0 and all(abs(d - med) <= _EVEN_GAPS_FRAC * med for d in gaps)


_KEY_BOX_MAX_PT = 20  # a legend key box is 1 to 20 pt each way


def small_filled_boxes(paths: list[Path]) -> list[Box]:
    """Small filled boxes (bboxes of single four-sided subpaths no larger
    than 20 pt): a stroke spanning one exactly, inside it, is the median
    line of a box plot's legend key (ticks._key_medians); one just before a
    name, at its height, is the name's legend key (categories)."""
    out = []
    for p in paths:
        if not p.fill:
            continue
        for sp in p.subpaths:
            if len(sp.segs) not in (3, 4):
                continue
            vs = vertices(sp)
            xs, ys = [q[0] for q in vs], [q[1] for q in vs]
            w, h = max(xs) - min(xs), max(ys) - min(ys)
            if 1.0 <= w <= _KEY_BOX_MAX_PT and 1.0 <= h <= _KEY_BOX_MAX_PT:
                out.append((min(xs), min(ys), max(xs), max(ys)))
    return out


_LABEL_TICK_EMS = 0.25  # ticks made up for labels: a quarter of the font size long


def label_tick_group(line: Line, cs: list[float], size: float, *,
                     extended: bool = False, frame_ends: bool = False) -> TickGroup:
    """A tick group for an axis without tick marks whose label centres `cs`
    stand in for the ticks: notional ticks a quarter of the labels' size
    long across the line (they decide how far away labels are looked for)."""
    pos = line[2]
    L = _LABEL_TICK_EMS * size
    g: TickGroup = {"lo": pos - L, "hi": pos + L, "len": L, "grid": False, "label_ticks": True,
                    "pos": cs, "span": cs[-1] - cs[0]}
    if extended:
        g["extended"] = True
    if frame_ends:
        g["frame_ends"] = True
    return g


GROUP_TOL_PT = 0.05        # a tick group's line: within 0.05 pt
GROUP_TOL_TICKS = 0.3      # or 0.3 tick lengths
GRID_TOL_PT = 0.5           # line tolerances: at least 0.5 pt
LINE_TOL_FRAC = 0.01       # positions on a line: within 1% of its length
PANEL_BORDER_TICKS = 0.15  # a panel border is 0.15 tick spacings from any tick
BORDER_LONGEST_FRAC = 0.4  # panel borders are 40% of the longest crossing line or more
FRAME_MIN_PT = 30          # a frame side is 30 pt long or more (phd-thesis-048)


# other places a group's category labels may be set, tried first:
# run(group, orient, line, map, axes, debug, page) -> the labels, or None
# (Excel's labels set low: producers/habits/excel.py)
CATEGORY_LABELS: PlugPoint[Step[Callable[[TickGroup, str, Line | None, AxisMap | None, list[Axis], bool, Page],
                                         list[NameLabel] | None]]] = PlugPoint("CATEGORY_LABELS")


# Helvetica / Arial digit metrics (1/1000 em): advance, ink left, ink right.
# Labels are centred by their advance width; a label drawn as outlines has
# only its ink box, which "1" (ink well right of its middle) and others pull
# off centre by up to 0.04 em.
_DIGIT_INK = {"0": (556, 37, 519), "1": (556, 101, 359), "2": (556, 26, 507),
              "3": (556, 34, 522), "4": (556, 25, 523), "5": (556, 32, 514),
              "6": (556, 38, 518), "7": (556, 37, 523), "8": (556, 38, 517),
              "9": (556, 42, 514), ".": (278, 87, 191), ",": (278, 87, 191),
              "-": (333, 44, 289), "\u2212": (584, 39, 545)}


def advance_centre(t: Text) -> float:
    """Middle of a horizontal label along x: of its advance box when known
    (real text), estimated from the ink box with standard digit metrics for
    a label drawn as outlines."""
    b = t["bbox"]
    s = (t.get("text") or "").strip()
    if not t.get("outlined") or not s or any(ch not in _DIGIT_INK for ch in s):
        return mid_x(b)
    adv = sum(_DIGIT_INK[ch][0] for ch in s)
    ink_l = _DIGIT_INK[s[0]][1]
    ink_r = adv - _DIGIT_INK[s[-1]][0] + _DIGIT_INK[s[-1]][2]
    if ink_r <= ink_l:
        return mid_x(b)
    scale = (width(b)) / (ink_r - ink_l)
    return b[0] + (0.5 * adv - ink_l) * scale


LABEL_LEVEL_EMS = 0.3  # labels in a row: level within 0.3 of a font size
_SLANT_MIN_DEG = 5    # slanted labels: 5 to 175 degrees
_SLANT_MAX_DEG = 175  # (not upright)
_SLANT_OFF_DEG = 15   # and over 15 degrees from vertical


def is_slanted(t: Label, orient: str) -> bool:
    """A label turned at a slant to an x axis (not upright, not level)."""
    if orient != "x" or not t.get("rotated"):
        return False
    ang = abs(t.get("angle", 0.0)) % 180
    return _SLANT_MIN_DEG < ang < _SLANT_MAX_DEG and abs(ang - 90) > _SLANT_OFF_DEG


_FITTED_FRAC = 0.15  # labels on a fitted grid: within 15% of a step


def fitted_grid(cs: list[float]) -> list[float] | None:
    """Evenly spaced positions fitted (least squares on their order) to
    the sorted positions cs, or None when one is more than 15% of a step
    off its place; None for fewer than two (LLMisBoxChocolatesNon-
    determinis-05: one slanted name divided by zero)."""
    n = len(cs)
    if n < 2:
        return None
    mi = (n - 1) / 2.0
    mc = sum(cs) / n
    den = sum((i - mi) ** 2 for i in range(n))
    step = sum((i - mi) * (c - mc) for i, c in enumerate(cs)) / den
    if step <= 0:
        return None
    grid = [mc + (i - mi) * step for i in range(n)]
    if any(abs(c - q) > _FITTED_FRAC * step for c, q in zip(cs, grid)):
        return None
    return grid


def far_from_all(x: float, sorted_vals: list[float], d: float) -> bool:
    """Is x more than d away from every value of the sorted list?"""
    k = bisect.bisect_left(sorted_vals, x)
    return all(abs(x - sorted_vals[j]) > d for j in (k - 1, k) if 0 <= j < len(sorted_vals))


_FIT_MIN_TICKS = 3        # a fitted scale needs 3 ticks
_EXT_SPACING_FRAC = 0.03  # an extended tick: on the spacing within 3%
_EXTRA_GAPS_FRAC = 0.02   # extra ticks: gaps within 2% of the spacing
_RESID_SLACK = 1e-4       # residual allowance when comparing fits
_LONG_TICKS_PT = 8.0      # ticks spanning less than 8 pt
_LABEL_REACH_EMS = 6      # labels within 6 font sizes across the axis
_FEW_LABELS_TICKS = 6     # a two-label scale with 6 ticks or more


def _line_between(g: TickGroup, orient: str, tx: Text, t_lo: float, t_hi: float, *, page: Page) -> bool:
    """Does a line across the ticks of a group with no axis line, spanning
    all of them, stand between their ends and a label?  Then the label is
    that line's: Energy-Efficient_GPU_AllocFreqMan-002's lower box plot has
    six whiskers of one extent, 25 pt above its foot, that took the
    1400MHz ... 1600MHz labels below the foot for an axis of their own."""
    b = tx["bbox"]
    near_lo, near_hi = (b[1], b[3]) if orient == "x" else (b[0], b[2])
    lines, poss = _lines_by_pos(orient, page)
    # (only the lines whose position lies in one of the two gaps: the
    # page's lines sorted by position once - 10 600 calls scanning every
    # line took 12 s over the slowest test files)
    for p_lo, p_hi in ((near_hi, g["lo"]), (g["hi"], near_lo)):
        for k in range(bisect.bisect_left(poss, p_lo), bisect.bisect_right(poss, p_hi)):
            lo, hi, _pos = lines[k]
            if lo <= t_lo and hi >= t_hi:
                return True
    return False


def _lines_by_pos(orient: str, page: Page) -> tuple[list[Line], list[float]]:
    """The page's lines of one orientation (Page.all_lines) sorted by their
    position, with the positions: made once per list of lines."""
    lines = page.axis_facts.all_lines[0] if orient == "x" else page.axis_facts.all_lines[1]

    def build() -> tuple[list[Line], list[float]]:
        ordered = sorted(lines, key=lambda ln: ln[2])
        return ordered, [ln[2] for ln in ordered]
    return page.index.get("lines by position " + orient, lines, build)


_PATTERN_TICKS = 3       # a log axis by its ticks: 3 unlabelled ticks or more
_PATTERN_HIT_FRAC = 0.8  # 80% of the ticks at d x 10^n
_PATTERN_HIT = 0.01      # (within 1% of the value)
_PATTERN_UNEVEN = 0.1    # their gaps varying by more than 10% (a linear axis's ticks are even)
_PATTERN_END_PT = 0.5    # ticks within 0.5 pt of the axis's ends are its frame's corners


def _has_clock_times(page: Page) -> bool:
    """Whether any category label candidate of the page holds a clock time
    ("00:00"), worked out once per page."""
    tf = page.text_facts
    if tf.clock_times is None:
        tf.clock_times = any(_CLOCK_RE.search(text_of(t)) for t in tf.nominal_labels)
    return tf.clock_times


def _month_pieces(mm: AxisMap, mp: ScaleTicks) -> AxisMap:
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
    if len(pts) < 3 or any(v != round(v) for _, v in pts) or \
            any(not (q[0] > p[0] and q[1] > p[1]) for p, q in zip(pts, pts[1:])):
        return mm
    out: LinearMap = {**mm, "months": pts}
    return out


_CLOCK_RE = re.compile(r"\d:[0-5]\d")
_YEAR_MONTH_RE = re.compile(r"((?:1[89]|2[01])\d\d)-(0[1-9]|1[0-2])")
_MONTHS_MIN = 3        # a month axis from 3 read labels or more (electronics-11-03827-016)
_MONTHS_UNREAD = 0.25  # a quarter of them unread at most


def _date_time_axis(lab: list[NameLabel]) -> tuple[LinearMap | LogMap | FuncMap, ScaleTicks] | None:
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
    # range makes them all months: electronics-11-03827-016's Excel axes)
    # (a few left unread, their outlines spoilt, among three or more
    # read: the scale from the others)
    read = [(c, tx, m) for c, tx in lab if text_of(tx).strip() and
            (m := _YEAR_MONTH_RE.fullmatch(text_of(tx).strip())) is not None]
    unread = sum(1 for _, tx in lab if not text_of(tx).strip())
    if len(read) + unread == len(lab) and len(read) >= _MONTHS_MIN and unread <= _MONTHS_UNREAD * len(lab) and \
            any(int(m.group(2)) < int(m.group(1)[2:]) for _c, _tx, m in read):
        vals = [int(m.group(1)) + (int(m.group(2)) - 1) / 12.0 for _c, _tx, m in read]
        if all(b > a for a, b in zip(vals, vals[1:])):
            months: list[Label] = [cast(Text, {**tx, "value": v, "date": True}) for (_c, tx, _m), v in zip(read, vals)]
            mp = ScaleTicks([(c[0], v) for (c, _tx, _m), v in zip(read, vals)], [0.0] * len(read), months)
            mm = fit_axis(mp)
            if mm is not None and mm["n"] == len(read):
                return mm, mp
    for order in (None, "dm", "md"):
        dt = [parse_date_time(text_of(tx), order) for _, tx in lab]
        vals = [v for v in dt if v is not None]
        if len(vals) != len(lab) or not all(b > a for a, b in zip(vals, vals[1:])):
            continue
        items: list[Label] = [cast(Text, {**tx, "value": v, "date": True}) for (_, tx), v in zip(lab, vals)]
        mp = ScaleTicks([(t, v) for ((t, _), _), v in zip(lab, vals)], [0.0] * len(lab), items)
        mm = fit_axis(mp)
        if mm is not None and mm["n"] == len(lab):
            return mm, mp
    return None


def _log_by_tick_pattern(m: AxisMap, pairs: ScaleTicks, pos: list[float], lo: float, hi: float) -> LogMap | None:
    """A linear fit to two labels whose other ticks are uneven and fall, on
    a log scale through the two labels, on the values d x 10^n (d = 1 ...
    9): a log axis spanning about one decade, labelled at one decade and
    one minor tick (matplotlib's "6 x 10^-1" and "10^0": the odds-ratio
    axis of a forest plot), along an axis line (the strokes of markers fall
    on the pattern by chance).  80% of three or more unlabelled ticks must hit
    (within 1%), and the gaps between ticks vary by more than 10%.  The log
    map counts the ticks that hit as fitted, so the axis is kept."""
    if m["kind"] != "linear" or len(pairs) < 2:
        return None
    nums = sorted((float(v), c) for c, v in pairs if v > 0)
    if len(nums) != len(pairs):
        return None
    (v1, c1), (v2, c2) = nums[0], nums[-1]
    if c1 == c2 or v1 == v2:
        return None
    at = [c for _, c in nums]
    ticks = sorted(pos)
    free = [t for t in ticks if all(abs(t - c) > TICK_SAME_PT for c in at) and
            lo + _PATTERN_END_PT < t < hi - _PATTERN_END_PT]
    if len(free) < _PATTERN_TICKS:
        return None
    gaps = [b - x for x, b in zip(ticks, ticks[1:]) if b - x > TICK_SAME_PT]
    if not gaps:
        return None
    mean = sum(gaps) / len(gaps)
    if math.sqrt(sum((g - mean) ** 2 for g in gaps) / len(gaps)) <= _PATTERN_UNEVEN * mean:
        return None
    la = (math.log10(v2) - math.log10(v1)) / (c2 - c1)
    lb = math.log10(v1) - la * c1

    def nice(t: float) -> bool:
        v = 10.0 ** (la * t + lb)
        d = v / 10.0 ** math.floor(math.log10(v) + 1e-12)
        return bool(abs(d - round(d)) <= _PATTERN_HIT * d and 1 <= round(d) <= 10)
    hits = sum(1 for t in free if nice(t))
    if hits < _PATTERN_TICKS or hits < _PATTERN_HIT_FRAC * len(free):
        return None
    return {"kind": "log", "a": la, "b": lb, "n": len(nums) + hits, "resid": 0.0,
            "range": math.log10(v2) - math.log10(v1)}


_DECADE_TICKS = 8         # a log axis by its decades: 8 ticks or more (Fuchs_PhD-062: 34)
_DECADE_LABELS = 3        # and 3 powers of ten
_DECADE_BIN_PT = 0.05     # the decade: the commonest distance between two ticks, to 0.05 pt
_DECADE_HIT_PT = 0.3      # ticks on d x 10^n within 0.3 pt
_DECADE_HIT_FRAC = 0.8    # 80% of them
_DECADE_LABEL_FRAC = 0.25  # each power of ten within a quarter decade of its decade


def _log_by_decades(pos: list[float], pairs: ScaleTicks, near: list[Text], orient: str,
                    lo: float, hi: float) -> tuple[LogMap, ScaleTicks] | None:
    """A log axis whose powers of ten are set off their decades, its ticks
    all minor ones (Fuchs_PhD-062: matplotlib 2.1's turned labels 0.01 ...
    10, their top ends 4.1 pt above the decades, their middles up to 8 pt
    off, nearer the 9 x 10^n ticks than any decade, which have no tick but
    a grid line): with only two labels fitted to the ticks, the labels in
    their column (within half a font size across of those two), three or
    more, all powers of ten; the decade, the commonest distance between two
    ticks (to 0.05 pt; within half to one and a half times the labels'
    spacing per decade); the ticks on d x 10^n for one phase (80% of them,
    within 0.3 pt); each label on the decade of its power, the decades
    shifted as a whole to put them nearest (each within a quarter decade).
    The log map and the labels on their decades, or None."""
    k = 0 if orient == "x" else 1
    angles = list(pairs.angles)
    col = [tx["center"][1 - k] for tx in pairs.items]
    cmid = sum(col) / len(col)
    labs: list[tuple[float, float, Text]] = []
    for tx in near:
        v = tx.get("value")
        if v is None or v <= 0 or abs(tx["center"][1 - k] - cmid) > 0.5 * (tx.get("size") or 1.0):
            continue
        e = math.log10(v)
        if abs(e - round(e)) > 1e-9 or not lo - 0.5 * (hi - lo) <= tx["center"][k] <= hi + 0.5 * (hi - lo):
            continue
        labs.append((float(round(e)), tx["center"][k], tx))
    if len(labs) < _DECADE_LABELS or len({e for e, _, _ in labs}) != len(labs):
        return None
    labs.sort()
    d0 = (labs[-1][1] - labs[0][1]) / (labs[-1][0] - labs[0][0])
    if d0 <= 0:
        return None
    ticks = sorted(pos)
    bins: dict[int, list[float]] = {}
    for i, a in enumerate(ticks):
        for b in ticks[i + 1:]:
            if 0.5 * d0 <= b - a <= 1.5 * d0:
                bins.setdefault(round((b - a) / _DECADE_BIN_PT), []).append(b - a)
    if not bins:
        return None
    top = max(bins.values(), key=len)
    dec = sum(top) / len(top)
    steps = [dec * math.log10(d) for d in range(1, 10)]

    def hits(phi: float) -> int:
        n = 0
        for t in ticks:
            r = (t - phi) % dec
            if any(abs(r - s) <= _DECADE_HIT_PT or abs(r - s - dec) <= _DECADE_HIT_PT for s in steps):
                n += 1
        return n
    phase = max(((t - s) % dec for t in ticks for s in steps), key=hits)
    got = hits(phase)
    if got < _DECADE_HIT_FRAC * len(ticks):
        return None
    shift = round(sum((c - phase) / dec - e for e, c, _ in labs) / len(labs))
    placed = [(phase + (e + shift) * dec, 10.0 ** e, tx) for e, _c, tx in labs]
    if any(abs(c - p) > _DECADE_LABEL_FRAC * dec for (_e, c, _), (p, _v, _t) in zip(labs, placed)):
        return None
    lm: LogMap = {"kind": "log", "a": 1.0 / dec, "b": -phase / dec - shift, "n": len(placed) + got, "resid": 0.0,
                  "range": labs[-1][0] - labs[0][0]}
    return lm, ScaleTicks([(p, v) for p, v, _ in placed], [angles[0]] * len(placed), [tx for _, _, tx in placed])


def _codes(pairs: ScaleTicks) -> bool:
    """Whether the labels of `pairs` are codes: whole numbers written with
    one number of digits (two or more), all different (BayesianModelsCog_
    ReverseEngMind-445's figure codes 424, 224, 324, 514)."""
    words = [text_of(tx).strip() for tx in pairs.items]
    return len(words) == len(pairs) and all(w.isdigit() for w in words) and \
        len({len(w) for w in words}) == 1 and len(words[0]) >= 2 and len(set(words)) == len(words)


def axes_from_group(g: TickGroup, orient: str, line: Line | None, numeric: list[Text], axes: list[Axis], debug: bool, *, page: Page) -> bool:
    """Turn one group of ticks (and the axis line it touches, if any) into
    an axis with a value mapping; appends to `axes`."""
    if line is not None and not g.get("grid") and not g.get("frame_ends") \
            and not g.get("extended") and len(g["pos"]) >= _FIT_MIN_TICKS:
        # evenly spaced ticks on a frame whose corners carry the end labels
        # without a tick (InDesign, Illustrator): the line's ends one
        # spacing beyond the outer ticks may be ticks too.  Kept only when
        # they let more labels fit than the ticks alone.
        pos = g["pos"]
        gaps = [b - a for a, b in zip(pos, pos[1:])]
        sp = median(gaps)
        extra = [e for e, t in ((line[0], pos[0]), (line[1], pos[-1]))
                 if abs(abs(t - e) - sp) <= _EXT_SPACING_FRAC * sp]
        if extra and all(abs(d - sp) <= _EXTRA_GAPS_FRAC * sp for d in gaps):
            nb = len(page.axis_facts.bare_axes)
            trial = []
            axes_from_group({**g, "pos": sorted(pos + extra), "extended": True}, orient, line,
                            numeric, trial, False, page=page)
            base = []
            axes_from_group({**g, "extended": True}, orient, line, numeric, base, False, page=page)
            del page.axis_facts.bare_axes[nb:]
            mt = trial[0]["map"] if trial and not is_nominal(trial[0]) else None
            mb = base[0]["map"] if base and not is_nominal(base[0]) else None
            n_ext = mt["n"] if mt else 0
            n_base = mb["n"] if mb else 0
            # more labels, and (unless the ticks alone fit too few) a fit as
            # good: a label at the line's end that is not at a tick (an
            # axis starting before its first value) spoils the fit
            if n_ext > n_base and (n_base < _FIT_MIN_TICKS or
                                   (mt or {})["resid"] <= _FIT_MIN_TICKS * (mb or {}).get("resid", 0.0) + _RESID_SLACK):
                g = {**g, "pos": sorted(pos + extra)}
            g = {**g, "extended": True}
    L = g["len"]
    tol = max(GROUP_TOL_PT, GROUP_TOL_TICKS * L)
    tmin, tmax = g["pos"][0], g["pos"][-1]
    # (not for places of labels already found: boxer 3's two slanted
    # names under a chart 20 pt wide, 6.9 pt apart)
    if tmax - tmin < _LONG_TICKS_PT and not g.get("label_pairs"):
        # ticks within a few points of each other: strokes of markers or
        # error bars (with misread "labels" among them), not an axis
        if debug:
            print("[debug] {}-axis candidate: ticks at {} span under 8 pt".format(
                orient, [f"{p:.2f}" for p in g["pos"]]), file=sys.stderr)
        return False
    if line is not None:
        alo, ahi, apos = line
        # the end of the ticks away from the axis line
        far = g["lo"] if abs(apos - g["hi"]) < abs(apos - g["lo"]) else g["hi"]
        if g["lo"] + tol < apos < g["hi"] - tol:      # ticks cross the axis
            outers = [g["lo"], g["hi"]]
        else:
            # ticks normally point outwards with the labels beyond them, but
            # some programs (e.g. Excel) draw them inwards with the labels on
            # the other side of the axis line: try both, keep the better one
            # (grid lines standing in for ticks: labels beyond the axis line
            # first, then beyond the far ends of the grid lines)
            outers = [apos, far] if g.get("grid") else [far, apos]
    else:
        alo, ahi, apos = tmin, tmax, None
        far = g["hi"]                    # (not used without a line)
        outers = [g["lo"], g["hi"]]
    best = None
    # (only labels that can pair with these ticks: along the axis by the
    # ticks, across it within reach of a tick end - the pairing allows 5
    # label sizes - which spares a page of thousands of tick groups a scan
    # of every label for each: ArianeWuerbach-Phd-219)
    ka = 0 if orient == "x" else 1
    t_lo, t_hi = min(g["pos"]), max(g["pos"])
    o_lo, o_hi = min(outers), max(outers)
    near = [tx for tx in numeric
            if tx["bbox"][ka + 2] >= t_lo - 2 * (tx["size"] or 1.0) - 0.5 * (t_hi - t_lo) and
            tx["bbox"][ka] <= t_hi + 2 * (tx["size"] or 1.0) + 0.5 * (t_hi - t_lo) and
            tx["bbox"][3 - ka] >= o_lo - _LABEL_REACH_EMS * (tx["size"] or 1.0) and
            tx["bbox"][1 - ka] <= o_hi + _LABEL_REACH_EMS * (tx["size"] or 1.0)]
    if line is None:
        near = [tx for tx in near if not _line_between(g, orient, tx, t_lo, t_hi, page=page)]
    if g.get("grid"):
        # (grid lines reach labels at either end: not those a stronger
        # axis with no line of its own - a colour bar's - already reads:
        # 2602.04824v1-010's hidden grid at the heat map's row middles took
        # 1, 4 and 7 of the colour bar beyond its right end, not the row
        # names at its left)
        taken = labels_in_use([a for a in axes if not a["has_line"]], strong=True)
        near = [tx for tx in near if id(tx) not in taken]
    # (a number within a heat map's block of tiles is a cell's value, no
    # tick label: 3030207.3030221-007's -9 and -3 printed in table (a)'s
    # cells, read with the rows of table (c) beside it as a scale)
    if near and page.drawn is not None and (maps := parts_of(page).tile_boxes):
        near = [tx for tx in near
                if not any(b[0] < tx["center"][0] < b[2] and b[1] < tx["center"][1] < b[3] for b in maps)]
    for outer in outers:
        if apos is not None and abs(outer - apos) > 1e-9:
            sign = 1 if outer > apos else -1
        elif apos is not None:             # labels opposite the tick direction
            sign = -1 if far > apos else 1
        else:
            sign = 1 if outer == g["hi"] else -1
        pairs = assign_labels(g["pos"], orient, outer, sign,
                              split_labels_at_ticks(g["pos"], orient,
                                                    join_digits_at_ticks(g["pos"], orient, join_label_pieces(near))))
        if best is None or len(pairs) > len(best[0]):
            best = (pairs, outer)
    assert best is not None              # (outers is never empty)
    pairs, outer = best
    if pairs and line is not None and apos is not None and not g.get("grid") and abs(outer - apos) > 1e-9 and \
            not (g["lo"] + tol < apos < g["hi"] - tol) and abs(outer - far) <= 1e-9 and \
            _named_outside(g, orient, apos, far, page=page):
        # numbers beyond inward ticks, inside the plot, while a name stands
        # beyond the line at every tick: the numbers are the bars' values
        # written over them, the names the categories (issta21-004's
        # ranges "1-5", "6-10" ... under bars counted 1,564, 410 ...)
        pairs = ScaleTicks([], [], [])
        g = {**g, "label_side": -1 if far > apos else 1}     # (names on that side only)
    elif orient == "x" and pairs and (all(tx.get("rotated") for tx in pairs.items) or _on_bars(pairs.items, page=page)) and \
            line is not None and apos is not None and not g.get("grid") and abs(outer - apos) <= 1e-9 and \
            abs(far - apos) > 1e-9 and not (g["lo"] + tol < apos < g["hi"] - tol) and \
            _named_outside(g, orient, apos, far, toward=[c for c, _ in pairs], page=page):
        # the same with outward ticks: turned numbers on the line's other
        # side, inside the plot, names beyond the ticks (s10664-022-10192-9-
        # 032's bar values "6", "7", "4" turned a quarter by the bars' feet,
        # slanted category names under each panel; upright numbers there
        # are a heat map's cells, 2610.03095v1-019, unless each stands on
        # a bar's top: SoftwareCostEstMetricsManualDefenseSystems-103's
        # "3", "5", "5" over its three short bars).  The names, found at
        # every numbered tick, may lie under a panel narrower than an axis
        # and be two: TI's and XD's panels, 19.5 to 28.4 pt wide
        pairs = ScaleTicks([], [], [])
        g = {**g, "label_side": -1 if far < apos else 1, "small_multiple": True, "two_known": True}
    pairs = fix_short_year_centuries(pairs)
    pairs = compose_month_axis(pairs, numeric, orient, apos if apos is not None else outer)
    dur = duration_axis(pairs)
    work = None
    if dur is not None:
        pairs, work = dur
    m: AxisMap | None = fit_axis(pairs, rescue=line is not None)
    if m is None or m.get("n", 0) < len(pairs):
        # (a unit written on one label only: "0, 50, 256 MB" -
        # 2609.19924v1-0017; kept when it fits every label)
        spread = spread_unit_prefix(pairs)
        ms = fit_axis(spread, rescue=line is not None) if spread is not None else None
        if spread is not None and ms is not None and ms.get("n", 0) == len(pairs):
            m, pairs = ms, spread
    if m is not None and m["kind"] == "linear" and getattr(pairs, "between", None):
        # labels between the ticks (tick_labels._between_ticks): the ticks part
        # categories, one value step (between_step) each
        m["between_step"] = abs(pairs.between)
        m["between_at"] = pairs[0][1]
    if dur is not None and work is not None and (m is None or m["n"] < len(pairs)):
        # (a day of work, 8 hours, may be what the ticks are spaced by)
        mw = fit_axis(work, rescue=line is not None)
        if mw is not None and (m is None or mw["n"] > m["n"]):
            m, pairs = mw, work
    if apos is not None and (m is None or m["n"] < len(pairs)):
        pw = piecewise_axis(pairs, orient, apos, page=page)
        if pw is not None:
            m = pw
    if dur is not None and len(pairs) == 2 and mixed_unit_durations(pairs):
        # two durations in different units ("2 d", "8 w") are no scale of
        # two points but the names of two times: boxer 31's two groups of
        # bars
        m = None
    if line is not None and m is not None and m["kind"] == "linear" and m["n"] <= 2 and \
            len(g["pos"]) >= _FEW_LABELS_TICKS:
        lm = _log_by_tick_pattern(m, pairs, list(g["pos"]), alo, ahi)
        if lm is not None:
            if debug:
                print(f'[debug] {orient}-axis: two labels and {lm["n"] - 2} other ticks on d x 10^n: log scale', file=sys.stderr)
            m = lm
    if line is not None and m is not None and m["kind"] == "linear" and m["n"] <= 2 and pairs.items and \
            len(g["pos"]) >= _DECADE_TICKS:
        dec = _log_by_decades(list(g["pos"]), pairs, near, orient, alo, ahi)
        if dec is not None:
            if debug:
                print(f'[debug] {orient}-axis: powers of ten placed on the decades of the minor ticks: log scale', file=sys.stderr)
            m, pairs = dec
    if line is None and m is not None and m["kind"] != "nominal" and (
            m["n"] < _FIT_MIN_TICKS):
        # without an axis line, short parallel strokes (e.g. of '+'
        # markers) easily pass for ticks: demand a convincing labelling
        m = None
    if m is not None and line is not None and m["kind"] == "linear" and m["n"] < len(g["pos"]) and \
            _has_clock_times(page):
        # numbers that fit only some ticks may be pieces of date-time labels
        # read on their own ("01/03" as the fraction 1/3: pgfplots' styles
        # axis-datetime page); the whole labels may fit every tick
        nl = nominal_axis(g, orient, line, False, page=page)
        dta = _date_time_axis(nl) if nl else None
        if dta is not None and dta[0]["n"] > m["n"]:
            m, pairs = dta
    if debug:
        print("[debug] {}-axis candidate: ticks at {}, line={}, labels={}, map={}".format(
            orient, [f"{p:.2f}" for p in g["pos"]], line is not None,
            [(round(c, 2), v) for c, v in pairs], m), file=sys.stderr)
    lab = None
    names: NameTicks | None = None
    low = None
    for place in CATEGORY_LABELS:
        low = place.run(g, orient, line, m, axes, debug, page)
        if low is not None:
            break
    if low is not None:
        lab = low
    elif m is None or (m["n"] <= 2 and len(g["pos"]) >= _FEW_LABELS_TICKS) or \
            (m["kind"] == "linear" and m["n"] <= 2 and len(pairs) >= _FIT_MIN_TICKS and _codes(pairs)):
        # no numbers, or two stray "numbers" (misread letters) on a long
        # row of ticks: try category labels (also when only two of three
        # codes or more fit a scale: numbers naming categories,
        # BayesianModelsCog_ReverseEngMind-445's figure codes 224, 324, 514)
        lab = nominal_axis(g, orient, line, debug, page=page)
        if lab is not None and orient == "y" and all(
                tx.get("rotated") and not tx["bbox"][1] <= t <= tx["bbox"][3] for (t, _n), tx in lab if "bbox" in tx):
            # (names of a y axis straddle their ticks: turned labels all off
            # them are the x labels of plots stacked one over another, their
            # x axis lines taken for grid lines - BayesianModelsCog_Reverse-
            # EngMind-445's right column, "423", "432", "344")
            lab = None
        if lab is None and m is None and line is not None and \
                (not pairs or (len(pairs) >= _UNREAD_MIN and all(tx.get("outlined") for tx in pairs.items))):
            # (three numbers or more read from outlines that fit no scale are
            # digits inside outlined names: 2355585.2355594-022's rows
            # "[000]-O3 A B C." ... "[006]-O3 C.", read as -3, 8, -3, ...)
            lab = _unread_tick_labels(g, orient, line, page=page)
            if lab is None and not pairs:
                lab = _heat_row_labels(g, orient, line, page=page)
    if lab is not None:
        mi = [month_index(w) if (w := text_of(tx)) else None for _, tx in lab]
        dated = None
        if all(v is not None for v in mi):
            # category labels that are month names: a date axis after all
            items: list[Label] = [cast(Text, {**tx, "value": float(v or 0), "month": v}) for (_, tx), v in zip(lab, mi)]
            mp = ScaleTicks([(t, float(v or 0)) for ((t, _), _), v in zip(lab, mi)],
                            [0.0] * len(lab), items)
            mp = compose_month_axis(mp, numeric, orient, apos if apos is not None else outer)
            mm = fit_axis(mp)
            if mm is not None and mm["n"] == len(lab):
                dated = (_month_pieces(mm, mp), mp)
        if dated is None:
            dated = _date_time_axis(lab)
        if dated:
            m, pairs = dated
        elif len(lab) > 1 and len({text_of(tx).strip().lower() for _, tx in lab}) == 1 and \
                text_of(lab[0][1]).strip():
            # (one name at every tick is no category axis: categories
            # differ - Seongmin-PhD-036's "W-ORBS" under each of two charts,
            # at the feet of their left axes, taken for ticks; a lone
            # category's one name is its own: icsme22-007)
            m = None
        else:
            m = nominal_map(lab)
            # (the category names - NameTicks; their angles left 0: the
            # reading direction is the scale labels')
            names = LabelPairs.of(lab)
            names.angles = [0.0] * len(lab)

    if g.get("frame_ends") and m is not None and (m["kind"] == "nominal" or m["n"] < _FIT_MIN_TICKS):
        m = None
    if m is None:
        if line is not None and not g.get("frame_ends"):
            # a graph sharing another graph's labelled axis (stacked panels
            # with the labels under the bottom one only) keeps its own ticks
            page.axis_facts.bare_axes.append({"orient": orient, "pos": line.pos, "lo": alo, "hi": ahi,
                                   "tick_pos": list(g["pos"]), "tick_len": L})
        return False
    if names is None and m["kind"] == "linear" and pairs.items and \
            all(t.get("month") is not None for t in pairs.items):
        m = _month_pieces(m, pairs)          # (month names alone: month by month)
    ticks: Ticks = pairs if names is None else names
    labels: list[NumberLabel] | list[NameLabel] = list(zip(pairs, pairs.items)) if names is None else \
        list(zip(names, names.items))
    if g.get("implicit") and labels and m["kind"] == "nominal":
        # (a category axis with no line of its own, grid lines standing
        # in: at the end of the grid its names stand beyond -
        # 2602.04824v1-010's column names over the top of its heat maps,
        # not at the foot; numbers keep the low end: a ruled form's,
        # 2000_005_001_13754-051)
        kc = 1 if orient == "x" else 0
        cs = [tx["bbox"][kc] + tx["bbox"][kc + 2] for _, tx in labels]
        if all(c / 2 > g["hi"] for c in cs):
            apos = g["hi"]
        elif all(c / 2 < g["lo"] for c in cs):
            apos = g["lo"]
    axis = new_axis({"orient": orient, "lo": alo, "hi": ahi,
                    "pos": apos if apos is not None else outer,
                    "has_line": line is not None, "map": m, "ticks": ticks, "labels": labels,
                    "tick_len": L, "tick_pos": list(g["pos"]),
                    "label_ticks": bool(g.get("label_ticks")),
                    "low_labels": low is not None and lab is low,
                    # (the labels' reading direction: a graph turned on the page)
                    "label_angle": snapped_angle(ticks.angles)})
    if g.get("label_ticks"):
        # label centres as ticks: the error bound the user asked for
        unc = label_tick_uncertainty(m, labels)
        if unc is not None:
            axis["tick_unc"] = unc
    axes.append(axis)
    return True


_UNREAD_MIN = 3          # unread labels: three ticks or more, evenly spaced
_UNREAD_CELL_FRAC = 0.9  # shapes by a tick 0.9 of a step wide or more are cells, not names (Fuchs_PhD-062)
_UNREAD_EVEN_FRAC = 0.1  # (within 10%)
_UNREAD_REACH_LEN = 4.0  # each mark within 4 tick lengths beyond the axis line and its ticks
_UNREAD_REACH_PT = 12.0  # (or 12 pt)
_UNREAD_REACH_MAX_PT = 24.0  # but never beyond 24 pt (gridlines taken for ticks: 2510.06844v1-028)
_UNREAD_BIG_PT = 30      # its pieces no larger than 30 pt
_UNREAD_MAX_SHAPES = 40  # and a name is at most 40 of them (not a bitmap traced in slivers)
_NAMED_MIN = 3          # numbers inside inward ticks give way to names outside at
_NAMED_REACH_EMS = 2.0  # every one of 3 ticks or more, within 2 label sizes of the line
_NAMED_OVER_EMS = 0.5   # (a name may cross it by half a size)
_NAMED_TOWARD_MIN = 2   # s10664-022-10192-9-032: numbers inside, names beyond outward ticks, at 2 or more


def nearest_index(pos: Sequence[float], c: float) -> int:
    """The index of the value of `pos` (rising) nearest c, the first on a
    tie, by bisection (BehavioralNetworkScience-319: 31 million distances
    to every tick)."""
    i = bisect.bisect_left(pos, c)
    if i == 0:
        return 0
    if i == len(pos):
        return len(pos) - 1
    return i - 1 if abs(pos[i - 1] - c) <= abs(pos[i] - c) else i


_UNREAD_WORDS_EMS = 2  # words by every tick (within 2 font sizes of the line beyond their own half): names (phd-thesis-048)


def _unread_tick_labels(g: TickGroup, orient: str, line: Line, *, page: Page) -> list[NameLabel] | None:
    """Category labels that cannot be read at all: an evenly spaced row of
    ticks on an axis line with no text by them, but under each tick (on the
    side away from the plot) a cluster of small filled shapes - glyph
    outlines too distorted to read (2308.16729-015: ggplot box plots whose
    category names were squashed into slanted slivers).  Each becomes an
    unnamed category, numbered #1, #2, ... as unread outlined names are;
    None unless every tick has one and nothing else stands there."""
    pos = g["pos"]
    if len(pos) < _UNREAD_MIN or page.drawn is None:
        return None
    gaps = [b - a for a, b in zip(pos, pos[1:])]
    sp = median(gaps)
    if sp <= 0 or any(abs(d - sp) > _UNREAD_EVEN_FRAC * sp for d in gaps):
        return None
    _alo, _ahi, apos = line
    k = 0 if orient == "x" else 1           # along the axis
    # (words read by every tick are its names, not shapes: phd-thesis-048's
    # method names left of each ggplot panel, its bars right of it taken
    # for slivers of names)
    words = [t for t in page.text_facts.nominal_labels if "text" in t and text_of(t).strip() and
             parse_number(text_of(t).strip()) is None]
    # (a slanted word points at its tick with its end nearest the line:
    # electronics-11-03827-016's Excel months "2014-02" ..., turned 45
    # degrees, their middles half a step off)
    def at(t: Label) -> float:
        return label_anchor(t, orient, apos) if is_slanted(t, orient) else t["center"][k]

    def off(t: Label) -> float:
        # (a slanted word's nearer edge from the line; else its middle,
        # less half its height)
        b = t["bbox"]
        if is_slanted(t, orient):
            return min(abs(b[1 - k] - apos), abs(b[3 - k] - apos))
        return abs(t["center"][1 - k] - apos) - 0.5 * (b[2 + 1 - k] - b[1 - k])
    if words and all(any(abs(at(t) - q) <= 0.5 * sp and
                         off(t) <= _UNREAD_WORDS_EMS * (t.get("size") or 1.0) for t in words) for q in pos):
        return None
    # the plot lies on the side of the line the ticks' far ends do not -
    # or, for ticks pointing in, on theirs: take the side with the marks
    # (no further than 24 pt: 2510.06844v1-028's facet panels, their
    # gridlines taken for ticks 47 pt long, found the markers of the panels
    # below - up to 130 pt away - under every tick, and the panels above
    # took that row of "names" for their x axis)
    reach = min(max(_UNREAD_REACH_LEN * g["len"], _UNREAD_REACH_PT), _UNREAD_REACH_MAX_PT)
    found = None
    index = _small_fills(page)[k]
    cands = index.between(pos[0] - 0.5 * sp, pos[-1] + 0.5 * sp)
    for sign in (-1, 1):
        marks = [[] for _ in pos]
        for b in cands:
            near_edge = b[3 - k] if sign < 0 else b[1 - k]      # the side facing the line
            # (from the ticks' far ends when they point that way)
            start = min(apos, g["lo"]) if sign < 0 else max(apos, g["hi"])
            gap = (start - near_edge) if sign < 0 else (near_edge - start)
            if not 0 < gap <= reach:
                continue
            c = 0.5 * (b[k] + b[k + 2])
            i = nearest_index(pos, c)
            if abs(pos[i] - c) <= 0.5 * sp:
                marks[i].append(b)
        if all(marks) and max(map(len, marks)) <= _UNREAD_MAX_SHAPES:
            # (LogicProbPragSyllogistic_Reasoning-013's traced facets put
            # thousands of slivers by any three ticks)
            found = marks
            break
    if found is None:
        return None
    # (cells filling the spaces between the ticks are no names: Fuchs_PhD-
    # 062's diagram of green grids, each cell as wide as the grid's step,
    # its grid lines taken for ticks)
    if sum(1 for bs in found if union_box(bs)[k + 2] - union_box(bs)[k] >= _UNREAD_CELL_FRAC * sp) * 2 >= len(found):
        return None
    lab: list[NameLabel] = []
    for n, (t, bs) in enumerate(zip(pos, found), 1):
        b = union_box(bs)
        size = max(min(width(b), height(b)), 1.0)
        tx: Blob = {"bbox": b, "center": (mid_x(b), mid_y(b)), "size": size,
                    "value": None, "rotated": True, "angle": 0.0, "unread": True, "idx": -1,
                    "p0": (b[0], b[1]), "p1": (b[2], b[1])}
        lab.append(((t, f"#{n}"), tx))
    return lab


_HEAT_ROW_MIN = 3       # a heat map's unnamed rows: three ticks or more
_HEAT_ROW_REACH = 2.0   # its tiles within two tick steps of the axis line
_HEAT_ROW_FIT = 0.25    # each tick within a quarter step of a row's middle
_HEAT_ROW_ROWS = 0.8    # on 80% of the map's rows or more


def _heat_row_labels(g: TickGroup, orient: str, line: Line, *, page: Page) -> list[NameLabel] | None:
    """The rows of a heat map ticked but not named (2510.06844v1-047: each
    project's modules, one tick per row left of the first panel of each
    row of the lattice, no label; the user: nominal values can be used): a
    y axis line with three ticks or more, evenly spaced (10%), no text by
    them, beside a heat map (its tiles from within two steps of the line,
    on either side), every tick within a quarter step of the middle of one
    of its rows, on 80% of its rows or more.  Each row an unnamed category,
    numbered #1, #2, ... up the axis as unread names are; None otherwise,
    or when words stand level with half the ticks or more anywhere left of
    the line (the rows named there, a neighbour's names shared)."""
    pos = sorted(g["pos"])
    if orient != "y" or len(pos) < _HEAT_ROW_MIN:
        return None
    gaps = [b - a for a, b in zip(pos, pos[1:])]
    sp = median(gaps)
    if sp <= 0 or any(abs(d - sp) > _UNREAD_EVEN_FRAC * sp for d in gaps):
        return None
    _alo, _ahi, apos = line
    # (words level with the ticks somewhere left of the line name the rows
    # already: a map sharing its neighbour's y names - 2016syllogisms-
    # indvl-diffs-003's second and third tables)
    named = sum(1 for t in pos if any(tx["bbox"][2] <= apos and tx["bbox"][1] <= t <= tx["bbox"][3]
                                     for tx in page.text_facts.nominal_labels if "text" in tx and text_of(tx).strip()))
    if named * 2 >= len(pos):
        return None
    pt = parts_of(page)
    for block, box in zip(pt.tiles, pt.tile_boxes):
        if min(abs(box[0] - apos), abs(box[2] - apos)) > _HEAT_ROW_REACH * sp or \
                box[1] > pos[0] + sp or box[3] < pos[-1] - sp:
            continue
        rows = sorted({round((r["box"][1] + r["box"][3]) / 2, 2) for r in block})
        merged: list[float] = []
        for c in rows:
            if not merged or c - merged[-1] > _HEAT_ROW_FIT * sp:
                merged.append(c)
        hit = [min(merged, key=lambda c: abs(c - t)) for t in pos]
        if any(abs(c - t) > _HEAT_ROW_FIT * sp for c, t in zip(hit, pos)) or \
                len(set(hit)) < _HEAT_ROW_ROWS * len(merged):
            continue
        lab: list[NameLabel] = []
        for n, t in enumerate(pos, 1):
            b = (apos - 1.0, t - 0.5, apos, t + 0.5)
            tx: Blob = {"bbox": b, "center": (apos - 0.5, t), "size": 1.0,
                        "value": None, "rotated": False, "angle": 0.0, "unread": True, "idx": -1,
                        "p0": (b[0], b[1]), "p1": (b[2], b[1])}
            lab.append(((t, f"#{n}"), tx))
        return lab
    return None


_ON_BAR_EMS = 1.0  # a value on a bar: its foot within a font size above the bar's top


def _on_bars(items: Sequence[Text | Blob], *, page: Page) -> bool:
    """Does every text stand on a filled rectangle's top - over it (its
    middle within the rectangle's width), its foot at most _ON_BAR_EMS
    above the top and not below it?  Values printed over bars (a heat
    map's numbers lie inside their tiles)."""
    rects = [r for r in parts_of(page).rects if r["filled"]]
    for tx in items:
        cx, foot, size = tx["center"][0], tx["bbox"][1], tx.get("size") or 1.0
        if not any(r["box"][0] <= cx <= r["box"][2] and 0 <= foot - r["box"][3] <= _ON_BAR_EMS * size
                   for r in rects):
            return False
    return bool(items)


def _named_outside(g: TickGroup, orient: str, apos: float, far: float, *, toward: list[float] | None = None, page: Page) -> bool:
    """Whether every one of three or more ticks has a word that is no
    number beside the axis line on the side away from its ticks (within
    two label sizes of the line, pointing at the tick within half a
    spacing).  toward: the ticks numbered on the line's other side, two
    or more, each with such a word on the side of the ticks (the frame's
    corners, taken as ticks too, need none: s10664-022-10192-9-032's
    XD panels)."""
    pos = g["pos"] if toward is None else sorted(toward)
    if len(pos) < (_NAMED_MIN if toward is None else _NAMED_TOWARD_MIN):
        return False
    sp = min(b - a for a, b in zip(pos, pos[1:]))
    if sp <= 0:
        return False
    k = 0 if orient == "x" else 1
    out = -1 if far > apos else 1
    if toward is not None:
        out = -out
    hit = [False] * len(pos)
    for tx in page.text_facts.nominal_labels:
        if tx.get("value") is not None or not text_of(tx).strip():
            continue
        b = tx["bbox"]
        lo, hi = b[1 - k], b[3 - k]
        gap = (apos - hi) if out < 0 else (lo - apos)
        if not -_NAMED_OVER_EMS * (tx["size"] or 1.0) <= gap <= _NAMED_REACH_EMS * (tx["size"] or 1.0):
            continue
        a = label_anchor(tx, orient, apos)
        i = bisect.bisect_left(pos, a)
        for j in (i - 1, i):
            if 0 <= j < len(pos) and abs(pos[j] - a) <= 0.5 * sp:
                hit[j] = True
    return all(hit)


def _small_fills(page: Page) -> tuple[SortedIndex[Box], SortedIndex[Box]]:
    """The boxes of the page's small filled shapes, filed by their middle
    along x and along y (made once per drawing, kept on the page)."""
    drawn = page.drawn
    assert drawn is not None, "the page is drawn before its axes are read"
    paths = drawn.paths

    def build() -> tuple[SortedIndex[Box], SortedIndex[Box]]:
        boxes = []
        for p in paths:
            if not p.fill or p.stroke:
                continue
            pts = [q for sp in p.subpaths for q in vertices(sp)]
            if pts:
                b = bbox_of(pts)
                if max(width(b), height(b)) <= _UNREAD_BIG_PT:
                    boxes.append(b)
        return (SortedIndex(boxes, key=lambda b: mid_x(b)),
                SortedIndex(boxes, key=lambda b: mid_y(b)))
    return page.index.get("small fills by middle", paths, build)


_UNC_EMS = 0.2  # tick uncertainty: 0.2 of the label size


def label_tick_uncertainty(m: AxisMap | None, labels: Sequence[Labelled]) -> float | None:
    """How far (page points) the true positions may be from an axis whose
    ticks are its label centres: programs centre a label on its cap height,
    its em box or its ink - up to 0.2 of the font size apart (an R plot's
    labels sit 0.15 em above their ticks: the error bars against the
    paper's confidence intervals show it) - and the centres stray from the
    fitted scale by the largest residual.  None for
    category and broken axes."""
    if m is None or m["kind"] not in ("linear", "log") or not labels or m["a"] == 0:
        return None
    dev = 0.0
    for (c, v), _t in labels:
        if isinstance(v, str):
            continue                     # (a linear or log scale's labels are numbers)
        if m["kind"] == "log":
            if v <= 0:
                continue
            v = math.log10(v)
        dev = max(dev, abs((v - m["b"]) / m["a"] - c))
    return _UNC_EMS * median(t.get("size") or 1.0 for _, t in labels) + dev
