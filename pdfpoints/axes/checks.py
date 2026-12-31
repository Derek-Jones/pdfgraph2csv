"""Checks on the axes found: labels inside the plot, shadowed axes, labels
nearer other lines or past the plot, duplicate and scattered axes.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TYPE_CHECKING, cast

from ..colours import is_coloured
from ..geometry import (
    inside_rect,
    least_squares,
    median,
    rect_of,
    steps_between,
    tolerance,
)
from ..model import (
    Axis,
    BareAxis,
    Box,
    Labelled,
    LabelPairs,
    ScaleAxis,
    Text,
    is_nominal,
    label_centre,
    pieces_of,
    text_of,
)
from ..parse import parse_number
from ..parts import parts_of
from ..scales import year_to_day
from ..spatial import BucketIndex
from .categories import drop_part_category_axes
from .group_tools import far_from_all, interior_side

if TYPE_CHECKING:
    from ..page import Page
    from . import AxisSearch


_ROW_LEVEL_EMS = 0.6  # an x scale's two labels level within 0.6 of their size
_ROW_SIZE_FRAC = 0.15  # and of one size within 15%


def _labels_out_of_row(a: Axis) -> bool:
    """An x scale fitted to two upright numbers that do not stand level
    (middles apart by over 0.6 of their size) or are of different sizes
    (by over 15%) is no axis: x labels stand in a row, in one font.
    2605.01575v1-024: the "809." starting a plot title (5.6 pt) and a
    letter of it in outlines read as "5" (4.2 pt), taken for a top x axis
    on the frame side under them, took the plot's left y axis from its x
    axis."""
    m = a["map"]
    labels = a["labels"]
    if a["orient"] != "x" or m["kind"] == "nominal" or len(labels) != 2 or \
            any(t.rotated for _, t in labels):
        return False
    (_, t1), (_, t2) = labels
    size = max(t1.size, t2.size)
    return abs(t1.center[1] - t2.center[1]) > _ROW_LEVEL_EMS * size or \
        abs(t1.size - t2.size) > _ROW_SIZE_FRAC * size


_IN_SPAN_FRAC = 0.02   # a line well inside an x axis: 2% of its length from both ends
_ON_AXIS_PT = 3.0      # starting on the x axis line (within 3 pt)
_NEAR_END_FRAC = 0.1   # (the plot's y axes: within a tenth of its length past its ends)


def _category_line_in_plot(a: Axis, axes: list[Axis]) -> bool:
    """A category y axis made from a line without ticks (the tickless
    detector) that rises from an x axis line well inside its span (2% of
    its length from either end), or from inside the plot over it, is no
    axis: the line is a stroke of the
    data and its "categories" words beside it - 2605.01575v1-024's spikes
    of a jagged line up into the legend, its three unread names taken for
    categories."""
    if a["orient"] != "y" or not is_nominal(a) or "tickless" not in a.get("made_by", ""):
        return False
    for b in axes:
        if b["orient"] != "x" or not b["has_line"] or is_nominal(b):
            continue
        span = b["hi"] - b["lo"]
        if not b["lo"] + _IN_SPAN_FRAC * span < a["pos"] < b["hi"] - _IN_SPAN_FRAC * span:
            continue
        # (its foot on the x axis line, or inside the plot over it: below
        # the top of a numeric y axis standing on that line at its end)
        top = max((c["hi"] for c in axes if c["orient"] == "y" and not is_nominal(c) and
                   abs(c["lo"] - b["pos"]) <= _ON_AXIS_PT and
                   b["lo"] - _NEAR_END_FRAC * span <= c["pos"] <= b["hi"] + _NEAR_END_FRAC * span),
                  default=b["pos"])
        if b["pos"] - _ON_AXIS_PT <= a["lo"] <= top + _ON_AXIS_PT:
            return True
    return False


def _bare(a: Axis) -> BareAxis:
    """Axis `a` without its labels: ticks that may lend, or take, a scale."""
    return {"orient": a["orient"], "pos": a["pos"], "lo": a["lo"], "hi": a["hi"], "tick_pos": list(a["tick_pos"]), "tick_len": a["tick_len"]}


def finish_axes(s: AxisSearch) -> list[Axis]:
    """The axes found, checked: each axis's inside side, axes whose labels
    stand inside the plot (values printed in bars: kept as bare axes),
    shadowed by others or nearer other lines, dropped; a long line's
    labels shared out; a category axis that is part of a longer one
    dropped."""
    axes, page = s.axes, s.page
    hs_lines, vs_lines = s.hs_lines, s.vs_lines
    for a in axes:
        a["inside"] = interior_side(a, hs_lines if a["orient"] == "y" else vs_lines)
    # category labels stand outside the plot: a row of them all on the
    # plot's side of the axis line is the values printed in its bars
    # (2204.07073-010: "87%" ... "77%" inside the stacked bars made a
    # category axis of the bar chart's own ticks).  Its ticks stay a bare
    # axis, to take the labels of a stacked graph's shared axis.
    out = []
    # (numbers following no scale made categories on a line: a scale fitted
    # to two of them on that line - its first and last at the line's ends,
    # the plot's sides taken for ticks - is no axis: VaskeBeaman2006-
    # Lessonslearned-003's Figure 1f)
    numcats = [a for a in axes if a.get("number_categories")]
    known: list[list[Box]] = []

    def frames() -> list[Box]:
        if not known:
            known.append([r.box for r in parts_of(page).frames if max(r.w, r.h) >= FRAME_MIN_PT and
                          min(r.w, r.h) >= _FRAME_THIN_PT])
        return known[0]
    for a in axes:
        if any(c is not a and c["orient"] == a["orient"] and abs(c["pos"] - a["pos"]) <= 1.0 and
               min(c["hi"], a["hi"]) - max(c["lo"], a["lo"]) > 0.5 * (a["hi"] - a["lo"]) and
               not is_nominal(a) and a["map"].get("n", 3) <= 2 for c in numcats):
            continue
        if _shadowed(a, axes) or _names_on_scale(a, axes):
            continue
        if _values_on_bars(a, page) and _across_panels(a, axes):
            continue
        if _described_only(a, axes, page):
            continue
        if _stray_unread(a) and any(c is not a and c["orient"] == a["orient"] and is_nominal(c) and not _stray_unread(c) and
                                    c["lo"] < a["hi"] and a["lo"] < c["hi"] for c in axes):
            continue
        if a.get("legend_names") or a.get("inside_names"):
            # (its names are the legend's, wherever it stands - beside the
            # chart, above the line: boxer 28 - not labels by the line)
            out.append(a)
            continue
        if _labels_out_of_row(a) or _category_line_in_plot(a, axes):
            continue
        if _labels_nearer_other(a, axes):
            continue
        if _labels_past_plot(a, axes):
            continue
        if _labels_in_frame(a, frames()) or _through_frames(a, frames()):
            continue
        if _labels_in_other_plot(a, axes):
            if a["has_line"]:             # (its ticks may share another graph's scale)
                page.axis_facts.bare_axes.append(_bare(a))
            continue
        if not _labels_inside(a):
            out.append(a)
        elif a["has_line"]:
            page.axis_facts.bare_axes.append(_bare(a))
    out = _drop_mirror_misfits(out)
    _share_out_line(out)
    out = drop_part_category_axes(out)
    for a in out:
        date_days(a)
    return out


_YEAR_LO = 1000        # dates read in days between years 1000 and 9000 (the calendar's own range is 1 to 9999)
_YEAR_HI = 9000
_DATE_LABELS_MIN = 3          # a date axis drawn in days: 3 labels or more (pdf-stress bundle of 2026-12-17, seed 14, 86ea5ee5c901)
_DAYS_BETTER = 0.5     # its labels fit a scale of days with under half the largest residual of a scale of twelfths
_DAYS_RESID = 1.0      # and within a day


def date_days(a: Axis) -> None:
    """A linear axis labelled with dates (each label a date or a month)
    whose labels stand in proportion to the days between them: read in
    days (map "days": day number = a * position + b), each day written as
    a decimal year.  A date's decimal year counts months as twelfths, so on
    an axis drawn in days (matplotlib's, Excel's date axes) a straight line
    through month labels is off by up to a day (pdf-stress bundle of
    2026-12-17, seed 14, 86ea5ee5c901: Jan to Apr 2020, two values 0.0016
    of a year off).  Labels evenly spaced by month (months as categories,
    quarters) keep their scale of twelfths (synthetic-date-axis,
    diss_finalfinal-067)."""
    m = a["map"]
    labels = a["labels"]
    if m["kind"] != "linear" or len(labels) < _DATE_LABELS_MIN or \
            not all(t.date or t.month for _, t in labels):
        return
    pts = [(float(pv[0]), float(pv[1])) for pv, _t in labels if isinstance(pv[1], (int, float))]
    if len(pts) != len(labels) or len({c for c, _ in pts}) < _DATE_LABELS_MIN or \
            not all(_YEAR_LO <= v < _YEAR_HI for _, v in pts):
        return
    days = [(c, year_to_day(v)) for c, v in pts]
    fd = least_squares([c for c, _ in days], [d for _, d in days])
    fy = least_squares([c for c, _ in pts], [v for _, v in pts])
    if fd is None or fy is None:
        return
    rd = max(abs(fd[0] * c + fd[1] - d) for c, d in days)
    ry = max(abs(fy[0] * c + fy[1] - v) for c, v in pts) * 365.25    # (in days)
    if rd <= _DAYS_RESID and rd < _DAYS_BETTER * ry:
        m["days"] = (fd[0], fd[1])


FRAME_MIN_PT = 20        # a plot's frame: a stroked rectangle 20 pt long or more, (phd-thesis-048)
_FRAME_THIN_PT = 5        # 5 pt across or more (a ggplot panel of one bar: 5.2) (phd-thesis-048)
_IN_FRAME_FRAC = 0.5      # a scale whose labels, over half of them, stand inside one
_FRAME_LABELS = 3.0       # or cut by its edge, a frame over 3 font sizes high (d82f8de4bf97, pdf-stress seed 23: a legend's box, 1.9, over half of the labels above it)
_FRAME_REACH_PT = 0.25    # that does not reach its line within 0.25 pt


def _labels_in_frame(a: Axis, frames: list[Box]) -> bool:
    """A scale over half of whose labels stand inside plots' frames that
    does not reach its line (within 0.25 pt; ggplot's panels stand 0.7 pt
    apart): the numbers printed at the bars'
    ends in the panel below, reached by the grid lines ending on the panel
    above (phd-thesis-048: "228 (3)", "1174 (3)" ... under each of its
    sixteen stacked ggplot panels, taken for x scales)."""
    if is_nominal(a) or not a["labels"] or not frames:
        return False
    k = 1 if a["orient"] == "x" else 0
    others = [f for f in frames if not f[k] - _FRAME_REACH_PT <= a["pos"] <= f[k + 2] + _FRAME_REACH_PT]
    inside = sum(1 for _, tx in a["labels"]
                 if any(f[0] < tx.center[0] < f[2] and f[1] < tx.center[1] < f[3] and
                        (f[1] <= tx.bbox[1] and tx.bbox[3] <= f[3] or f[0] <= tx.bbox[0] and tx.bbox[2] <= f[2] and f[3] - f[1] > _FRAME_LABELS * tx.size)
                        for f in others))
    return inside > _IN_FRAME_FRAC * len(a["labels"])


_THROUGH_FRAMES = 2       # green-fuzzing-011: a line through the inside of two plots or more (5)
_THROUGH_IN_PT = 1.0      # inside each by over 1 pt (6 pt)


def _through_frames(a: Axis, frames: list[Box]) -> bool:
    """A category axis of unread names whose line runs through the inside
    of two frames or more, one beyond another: pieces of the marks of
    several plots, no axis (green-fuzzing-011's grid of 7 by 8 bar charts:
    the ends of bars of no height, level in five rows, for ticks, specks
    beside them for names)."""
    if not _stray_names(a) or not frames:
        return False
    k = 0 if a["orient"] == "y" else 1
    inside = sorted({(f[1 - k], f[3 - k]) for f in frames if f[k] + _THROUGH_IN_PT < a["pos"] < f[k + 2] - _THROUGH_IN_PT and
                     f[3 - k] > a["lo"] + _THROUGH_IN_PT and f[1 - k] < a["hi"] - _THROUGH_IN_PT}, key=lambda q: q[1])      # (the figure's own frame round them last)
    apart = 0
    end = -math.inf
    for lo, hi in inside:
        if lo >= end:
            apart, end = apart + 1, hi
    return apart >= _THROUGH_FRAMES


_DESCRIPTION_EMS = 0.25   # a description this much further off than the numbers in line with it (the user's 2303.07071-007: 0.29)
_BOX_IN_FRAC = 0.1        # a box in a plot: a tenth of its width or more (icsme22-007: 0.25)


def _described_only(a: Axis, axes: list[Axis], page: Page) -> bool:
    """Is an x axis's one name its description, and no category's: further
    under the line than the numbers of the axis in line with it, drawn
    alike (the user's 2303.07071-007: "Participants" under a violin,
    matplotlib's 4 pt further than the tick labels of the plot beside it)?
    Such an axis has no scale, and its violin no place.  (One with a box in
    it has a box plot's five values: icsme22-007.)"""
    if a["orient"] != "x" or not is_nominal(a) or len(a["labels"]) != 1:
        return False
    names = [t for _c, t in a["labels"] if isinstance(t, Text)]
    if any(a["lo"] < r.box[0] and r.box[2] < a["hi"] and r.w >= _BOX_IN_FRAC * (a["hi"] - a["lo"]) and r.box[1] > a["pos"] and
           any(y["orient"] == "y" and abs(y["pos"] - a["lo"]) <= 1.0 and r.box[3] < y["hi"] for y in axes) for r in parts_of(page).rects):
        return False
    return bool(names) and any(
        b["pos"] - max(t.bbox[3] for t in nums) + _DESCRIPTION_EMS * names[0].size <= a["pos"] - names[0].bbox[3]
        for b in axes if b["orient"] == "x" and not is_nominal(b) and abs(b["pos"] - a["pos"]) <= _MIRROR_TICK_PT and
        (b["hi"] < a["lo"] or a["hi"] < b["lo"]) and
        (nums := [t for _c, t in b["labels"] if isinstance(t, Text)]) and max(t.bbox[3] for t in nums) < b["pos"])


def _stray_names(a: Axis) -> bool:
    """Is a category axis all of unread names?"""
    m = a["map"]
    return m["kind"] == "nominal" and all(n.startswith("#") for _, n in m["ticks"])


_MIRROR_TICK_PT = 0.1     # mirrored ticks: within 0.1 pt of the other side's
_MIRROR_END_PT = 1.0      # on a line spanning the same stretch (within 1 pt)
_MIRROR_FRAC = 0.9        # 90% of its ticks or more
_MIRROR_MIN_TICKS = 3     # of 3 ticks or more


def _drop_mirror_misfits(axes: list[Axis]) -> list[Axis]:
    """An axis fitted to two labels whose ticks (3 or more) mirror those
    of the opposite side of its box (90% of them on that side's ticks,
    within 0.1 pt, the lines spanning the same stretch, an axis across
    running from one line to the other), where the opposite axis
    fits three labels or more to a scale of another kind (log against
    linear): the mirrored ticks carry that axis's scale, and the two
    "labels" are stray numbers beyond them (0307278v2-004: the bottom row
    of a table above the graph, 1488 and 3526, read as a linear top axis on
    the mirrored log ticks of graph A)."""
    def misfit(a: Axis) -> bool:
        m = a["map"]
        if m["kind"] not in ("linear", "log") or m.get("n", 3) > 2 or not a["tick_pos"]:
            return False
        mine = sorted(a["tick_pos"])
        for b in axes:
            mb = b["map"]
            if b is a or b["orient"] != a["orient"] or abs(b["pos"] - a["pos"]) <= _MIRROR_END_PT or \
                    mb["kind"] not in ("linear", "log") or mb["kind"] == m["kind"] or mb.get("n", 0) < 3 or \
                    abs(b["lo"] - a["lo"]) > _MIRROR_END_PT or abs(b["hi"] - a["hi"]) > _MIRROR_END_PT:
                continue
            theirs = sorted(b["tick_pos"])
            if not theirs or len(mine) < _MIRROR_MIN_TICKS:
                continue
            # (opposite sides of one box: an axis across runs from one line
            # to the other - not panels side by side whose ticks happen to
            # stand level: mpl-two-panels-log)
            near, far = min(a["pos"], b["pos"]), max(a["pos"], b["pos"])
            if not any(c["orient"] != a["orient"] and abs(c["lo"] - near) <= _MIRROR_END_PT and
                       abs(c["hi"] - far) <= _MIRROR_END_PT for c in axes):
                continue
            on = sum(1 for p in mine if not far_from_all(p, theirs, _MIRROR_TICK_PT))
            if on >= _MIRROR_FRAC * len(mine):
                return True
        return False
    return [a for a in axes if not misfit(a)]


def _share_out_line(axes: list[Axis]) -> None:
    """Panels side by side on one axis line, each with ticks and labels
    of its own (2020.01.30.927558.full-023: 1 2 ... 8 under each of three
    and four panels, the line drawn across the row, the y axis at the left
    end only): numeric axes on one line (within 1 pt), spanning the same
    stretch (within 2 pt), whose ticks do not overlap, share the line out
    at the midpoints between their tick ranges (each a panel's axis; one
    left on the whole line would be one plot found three times)."""
    groups: list[list[ScaleAxis]] = []
    for a in axes:
        if not a["has_line"] or not a["tick_pos"] or is_nominal(a):
            continue
        for gr in groups:
            b = gr[0]
            if b["orient"] == a["orient"] and abs(a["pos"] - b["pos"]) <= 1.0 and \
                    abs(a["lo"] - b["lo"]) <= 2.0 and abs(a["hi"] - b["hi"]) <= 2.0:
                gr.append(a)
                break
        else:
            groups.append([a])
    for gr in groups:
        if len(gr) < 2:
            continue
        gr.sort(key=lambda a: min(a["tick_pos"]))
        if any(max(a["tick_pos"]) >= min(b["tick_pos"]) for a, b in zip(gr, gr[1:])):
            continue
        for a, b in zip(gr, gr[1:]):
            cut = 0.5 * (max(a["tick_pos"]) + min(b["tick_pos"]))
            a["hi"], b["lo"] = cut, cut


_PAST_PLOT_FRAC = 0.05  # an axis well inside the plot: 5% of its span from either end


def _labels_past_plot(a: Axis, axes: list[Axis]) -> bool:
    """A category x axis on a line that a y axis with a scale spans well
    inside (beyond 5% of it from either end), whose labels all lie past
    that y axis's ends: a zero line inside the plot, the panel titles
    above the plot taken for its categories (2020.01.30.927558.full-023:
    "IIAB", "Delta", "M-Avg" over bars hanging from 0)."""
    if a["orient"] != "x" or not is_nominal(a) or not a["labels"] or \
            a.get("low_labels"):
        return False            # (labels set low on purpose: axes.tick_names)
    for y in axes:
        if y["orient"] != "y" or is_nominal(y) or not y["has_line"]:
            continue
        span = y["hi"] - y["lo"]
        if not (y["lo"] + _PAST_PLOT_FRAC * span < a["pos"] < y["hi"] - _PAST_PLOT_FRAC * span) or \
                not a["lo"] - 2 <= y["pos"] <= a["hi"] + 2:
            continue
        # (between the y axis's labelled ticks, not under its lowest: 1217935.
        # 1217942-011's log axis line runs 3 pt past its "1", below the x axis)
        yt = [t for t, _v in y.get("ticks", ())]
        if yt and not min(yt) < a["pos"] < max(yt):
            continue
        if all(not y["lo"] <= tx.center[1] <= y["hi"] for _, tx in a["labels"]):
            return True
    return False


_OTHER_PLOT_FRAC = 0.5  # a category axis with over half its labels inside another plot
_CORNER_MEET_PT = 1.0   # (a plot box: an x and a y axis meeting at a corner, within 1 pt)


def _labels_in_other_plot(a: Axis, axes: list[Axis]) -> bool:
    """A category axis over half of whose labels stand inside the plot box
    of another graph - an x axis and a y axis with a scale whose lines meet
    at the box's lower left corner - that does not hold the axis's own
    line: the words written in that graph's bars, reached by the grid lines
    of the panel beside it (2401.16228v1-004: the right panel's grid lines
    took "missing", "29.3%", "newline" ... from the left panel's stacked
    bars for a category y axis)."""
    if not is_nominal(a) or not a["labels"]:
        return False
    # (y axes filed by position, so each x axis meets only those at its
    # left end: BehavioralNetworkScience-319, every x axis against every y
    # axis for each of a thousand category axes - 28 s)
    ys: BucketIndex[ScaleAxis] = BucketIndex(_CORNER_MEET_PT)
    for ya in axes:
        if ya is not a and ya["orient"] == "y" and ya["has_line"] and not is_nominal(ya):
            ys.add(ya, ya["pos"])
    if not ys:
        return False
    for xa in axes:
        if xa["orient"] != "x" or not xa["has_line"]:
            continue
        for ya in ys.near(xa["lo"]):
            if abs(ya["pos"] - xa["lo"]) > _CORNER_MEET_PT or abs(xa["pos"] - ya["lo"]) > _CORNER_MEET_PT:
                continue
            x0, y0, x1, y1 = xa["lo"], ya["lo"], xa["hi"], ya["hi"]
            k = 0 if a["orient"] == "y" else 1
            if (x0, y0)[k] - _CORNER_MEET_PT <= a["pos"] <= (x1, y1)[k] + _CORNER_MEET_PT:
                continue                  # (its own plot)
            inside = sum(1 for _, tx in a["labels"]
                         if x0 < tx.center[0] < x1 and y0 < tx.center[1] < y1)
            if inside > _OTHER_PLOT_FRAC * len(a["labels"]):
                return True
    return False


_NEARER_EMS = 3         # labels nearer another axis: within 3 font sizes
_NEARER_COL_FRAC = 0.5  # columns within half that distance


def _labels_nearer_other(a: Axis, axes: list[Axis]) -> bool:
    """Is axis a, placed by its labels (no ticks), labelled from a column
    that stands nearer another parallel axis line, on whose side they are,
    an axis with more labels of that column?  (VaskeBeaman2006-Lessons-
    learned-003: the right frame side of Figure 1e took the top three
    labels, 100 ... 140, of Figure 1f's y axis just right of it.)"""
    if not a.get("from_labels") or not a["labels"]:
        return False
    k = 0 if a["orient"] == "y" else 1
    cs = [tx.center[k] for _, tx in a["labels"]]
    mine = median(abs(c - a["pos"]) for c in cs)
    for b in axes:
        if b is a or b["orient"] != a["orient"] or not b["labels"] or \
                len(b["labels"]) <= len(a["labels"]):
            continue
        if b["lo"] > a["hi"] or a["lo"] > b["hi"]:
            continue
        theirs = median(abs(c - b["pos"]) for c in cs)
        col = [tx.center[k] for _, tx in b["labels"]]
        if theirs < mine and abs(median(col) - median(cs)) <= _NEARER_COL_FRAC * max(
                tx.size for _, tx in a["labels"]) * _NEARER_EMS:
            return True
    return False


_TICKS_IN_LABELS_FRAC = 0.5  # half the labels with a tick in them


def ticks_in_labels(a: Axis) -> bool:
    """An axis without a line whose "ticks" run through its own labels:
    the minus signs of labels -4 ... -1 drawn as separate dashes
    (cheyette2024limited-011's panel (c)).  A real tick stands beside its
    label, never inside it."""
    if a["has_line"] or not a["labels"]:
        return False
    k = 0 if a["orient"] == "y" else 1
    inside = sum(1 for _, tx in a["labels"] if tx.bbox[k] < a["pos"] < tx.bbox[k + 2])
    return inside >= max(2, _TICKS_IN_LABELS_FRAC * len(a["labels"]))


_SHADOW_SPANS = 3.0     # pdf-stress seed 20, f4c863b09253: no "axis" across a row of panels, over 3 times as long (13)
_SHADOW_OVERLAP_FRAC = 0.8  # over 80% of its length


def _names_on_scale(a: Axis, axes: list[Axis]) -> bool:
    """Is a category axis of unread names a second reading of a scale of
    three numbers or more, its line within 3 pt of the scale's and no longer:
    the marks along the plot's side taken for names (s41467-018-04494-0-02-3's
    "Sensor", a log scale of 4, 6 and 8: its two lines 1.7 pt apart)?"""
    return _stray_names(a) and any(
        b["orient"] == a["orient"] and b["map"]["kind"] != "nominal" and len(b["labels"]) >= _SCALE_LABELS and abs(b["pos"] - a["pos"]) <= _ON_SCALE_PT and
        min(a["hi"], b["hi"]) - max(a["lo"], b["lo"]) >= _SHADOW_OVERLAP_FRAC * max(a["hi"] - a["lo"], b["hi"] - b["lo"]) for b in axes)


_SCALE_LABELS = 3        # a scale of three numbers or more
_ON_SCALE_PT = 3.0       # s41467-018-04494-0-02-3: lines within 3 pt of each other (1.7)


_SAME_ROW_EMS = 0.3      # ArianeWuerbach-Phd-241: its labels level with that axis's within 0.3 of their size


def _shadowed(a: Axis, axes: list[Axis]) -> bool:
    """An axis fitted to two labels whose line runs within 2 pt of an axis
    fitted to three or more, along most (80%) of the same stretch, its
    labels on the far side of that axis's line from that axis's own: a grid
    line beside the axis that took a legend's numbers
    (10.5445IR1000121285-038's panel (f): "0.2" and "1" read for an x axis
    on its 10^-11 grid line, 1.2 pt above the real one)."""
    m = a["map"]
    if m["kind"] == "nominal" or m.get("n", 3) > 2:
        return False
    for b in axes:
        mb = b["map"]
        if b is a or b["orient"] != a["orient"] or mb["kind"] == "nominal" or mb.get("n", 0) < 3:
            continue
        over = min(a["hi"], b["hi"]) - max(a["lo"], b["lo"])
        if abs(a["pos"] - b["pos"]) > 2.0 or over < _SHADOW_OVERLAP_FRAC * (a["hi"] - a["lo"]) or \
                b["hi"] - b["lo"] > _SHADOW_SPANS * (a["hi"] - a["lo"]):
            continue
        # (its labels on the other side of the stronger axis's line from
        # that axis's own labels: inside the plot)
        k = 1 if a["orient"] == "x" else 0
        side_b = [tx.center[k] - b["pos"] for _, tx in b["labels"]]
        side_a = [tx.center[k] - b["pos"] for _, tx in a["labels"]]
        # (or in the row of that axis's own labels: the zero line 1.4 pt
        # over the foot of ArianeWuerbach-Phd-241's plots, their stems' feet
        # taken for its ticks, "8" and "0" of the numbers under them)
        if side_a and side_b and all(
                min(abs(sa - sb) for sb in side_b) <= _SAME_ROW_EMS * tx.size for sa, (_c, tx) in zip(side_a, a["labels"])):
            return True
        if side_a and side_b and all(sa * median(side_b) < 0 for sa in side_a):
            return True
    return False


_LONG_GRID_PT = 20.0   # grid lines standing in for ticks: over 20 pt long (79ada833faa6: 116)


def _labels_inside(a: Axis) -> bool:
    """A category x axis whose labels all lie on its plot's side.  (Not y:
    ggplot panels side by side share one column of category names between
    them, on the right panel's side of its axis line: 2610.20068v1-009.)
    Nor an axis placed by its labels alone (no tick marks) whose labels all
    lie inside its plot: those are a legend's numeric names beside the
    frame (10.5445IR1000121285-038: V_DS 0.4, 0.6, 0.8, 1 in a column by
    the plot's right side read as a right y axis)."""
    if not a.get("inside") or not a["labels"]:
        return False
    k = 1 if a["orient"] == "x" else 0
    # (a label read from pieces stands where they all do: a category named
    # by two rows, one inside the plot and one outside -
    # RankPseudo-RankIndependentObs-282's M, F over P, D1 ...)
    inside = all((p.center[k] - a["pos"]) * a["inside"] > 0
                 for _, tx in a["labels"] for p in (pieces_of(tx) or [cast("Text", tx)]))
    if (a.get("from_labels") or a["map"].get("n", 3) <= 2) and not is_nominal(a):
        # (or fitted to two labels only: panel (f)'s grid line at 10^-11
        # took the legend's "0.2" and "1" for an x axis)
        # (not beyond the far end of its grid lines, a scale written at the
        # top of a plot of grid lines: pdf-stress seed 20's 79ada833faa6)
        far = a["pos"] + a["inside"] * a["tick_len"]
        beyond = a["tick_len"] > _LONG_GRID_PT and not a.get("from_labels") and \
            all((tx.center[k] - far) * a["inside"] > 0 for _, tx in a["labels"])
        return inside and not beyond
    if a["orient"] != "x" or not is_nominal(a):
        return False
    return inside


_DUP_TICKS = 0.5    # duplicate axes: within half a tick length
_DUP_MAX_PT = 10.0  # but at most 10 pt


_ON_BARS_MIN = 2          # numbers for names, each on a coloured shape: two or more (3)


def _across_panels(a: Axis, axes: list[Axis]) -> bool:
    """Does an x axis run along the feet of two plots or more (y axes
    rising from it)?  In one plot the numbers in its lowest bars are the
    names they have (2204.07073-010: five bars, 87% ... 77%)."""
    at = sorted(b["pos"] for b in axes if a["orient"] == "x" and b["orient"] == "y" and b["lo"] - _DUP_MAX_PT <= a["pos"] <= b["lo"] + _DUP_MAX_PT and
                a["lo"] - _DUP_MAX_PT <= b["pos"] <= a["hi"] + _DUP_MAX_PT)
    return sum(1 for p, q in zip(at, at[1:]) if q - p > _DUP_MAX_PT) >= 1


def _values_on_bars(a: Axis, page: Page) -> bool:
    """Are a category axis's names numbers printed in coloured bars (pdf-
    stress seed 21's 8d045799b4a0 through Ghostscript: "2.04e-05" in the
    lowest layer of three stacks, one to a panel, along the panels' feet)?"""
    if not is_nominal(a):
        return False
    labels = [t for _, t in a["labels"]]
    if len(labels) < _ON_BARS_MIN or any(
            (words := text_of(t).split()) == [] or any(parse_number(w) is None for w in words) for t in labels):
        return False
    boxes = page.index.get("coloured rectangles", page.drawn.paths, lambda: [
        # (what shows of them: a log chart's bars run on under the axis, clipped -
        # 2605.17119v1-005)
        r if p.clip is None else (max(r[0], p.clip[0]), max(r[1], p.clip[1]), min(r[2], p.clip[2]), min(r[3], p.clip[3]))
        for p in page.drawn.paths if p.fill and p.fill_rgb is not None and is_coloured(p.fill_rgb)
        for sp in p.subpaths if (r := rect_of(sp)) is not None])
    return all((c := label_centre(t)) is not None and any(inside_rect(b, c[0], c[1]) for b in boxes) for t in labels)


_STRAY_GAPS = 2.0         # unread names at gaps differing by over twice (3.2)


def _stray_unread(a: Axis) -> bool:
    """Is a category axis all of unread names at uneven places: a legend's
    lines, its keys' sides for ticks (pdf-stress seed 20's 1f5850a54ecf,
    six of them before the three names of the axis under the plot)?"""
    m = a["map"]
    if m["kind"] != "nominal":
        return False
    at = sorted(c for c, _ in m["ticks"])
    gaps = steps_between(at)
    return len(gaps) >= 2 and all(n.startswith("#") for _, n in m["ticks"]) and max(gaps) > _STRAY_GAPS * max(min(gaps), 0.1)


_NAMED_ROWS_MIN = 3     # grid lines named one and all: three or more (6)


def drop_duplicate_axes(axes: list[Axis]) -> list[Axis]:
    """Major and minor ticks on one axis line can both end up matched to
    labels (the same ones, or stray numbers nearby).  Keep one axis per
    line: the one whose ticks match the most labels, then the one with the
    longer ticks (the major ticks), then the better fit.  The tolerance is
    half a tick; for two numeric axes that share no label it takes ticks
    of at most 10 pt: grid lines standing in for ticks are long - 204 pt in
    3485513-020, whose middle chart's y axis (labels 0 ... 3) was taken
    for a duplicate of the left chart's (0.0 ... 1.5), 86 pt away.  (A
    category axis of grid lines labelled with axis titles still gives way
    to the real axis half a grid line away: 3276496-020; one with a name at
    every line does not: the rows of the heat map right of a colour bar,
    95374c0fd1c3, pdf-stress seed 1.)"""
    def loose(a: Axis) -> bool:
        # (names read, not the squares of BehavioralNetworkScience-319)
        return is_nominal(a) and (len(a["labels"]) < _NAMED_ROWS_MIN or len(a["labels"]) < len(a["tick_pos"]) or
                                  any(str(n).startswith("#") for _c, n in a["map"]["ticks"]))

    def shared(a: Axis, b: Axis) -> bool:
        return (loose(a) or loose(b) or
                bool({id(t) for _, t in a["labels"]} & {id(t) for _, t in b["labels"]}))

    keep: list[Axis] = []
    order = sorted(axes, key=lambda a: (is_nominal(a), _stray_unread(a), -len(a["ticks"]),
                                        -a["tick_len"], a["map"]["resid"]))
    for a in order:
        dup = False
        for b in keep:
            if (b["orient"] == a["orient"] and b["has_line"] == a["has_line"] and
                    abs(b["pos"] - a["pos"]) <= max(_DUP_TICKS, _DUP_TICKS * (max(a["tick_len"], b["tick_len"]) if shared(a, b)
                                                         else min(_DUP_MAX_PT, max(a["tick_len"], b["tick_len"])))) + 1e-9 and
                    b["lo"] < a["hi"] and a["lo"] < b["hi"]):
                dup = True
                break
        if not dup:
            keep.append(a)
    return [a for a in axes if any(a is k for k in keep)]


_SCATTER_MIN = 4          # scattered ticks: judged with 4 ticks or more
_SCATTER_TOL_PT = 0.1     # gaps alike within 0.1 pt
_SCATTER_TOL_FRAC = 0.01  # or 1%
_SCATTER_FRAC = 0.5       # under half the gaps alike: scattered
_SAME_AXIS_PT = 0.5       # the same axis: ends and position within 0.5 pt


def scattered_ticks(a: Axis) -> bool:
    """Whether linear axis a's tick marks are not evenly spaced (see
    drop_scattered_tick_axes)."""
    m = a["map"]
    pos = sorted(a["tick_pos"])
    if m["kind"] != "linear" or len(pos) < _SCATTER_MIN:
        return False
    gaps = steps_between(pos)
    best = max(sum(abs(h - g) <= tolerance(_SCATTER_TOL_PT, _SCATTER_TOL_FRAC, g) for h in gaps) for g in gaps)
    return best < _SCATTER_FRAC * len(gaps)


def drop_scattered_tick_axes(axes: list[Axis]) -> list[Axis]:
    """A linear axis whose tick marks are not evenly spaced is no axis, when
    another, evenly spaced one covers the same stretch of the same line:
    its "ticks" are strokes that happen to stand on the axis line at one
    length.  The atoms of jordan-teh-026's stem plots stand on the x axis
    like tick marks; stems of one length (0.126, 0.395 pt ...) made groups
    of four to seven "ticks", two or three of them near labels, and these
    axes took labels from the axis of the real ticks, which then fitted a
    slightly wrong scale to the two labels it kept.  Evenly spaced: with
    four ticks or more, at least half the gaps between neighbouring ticks
    are one gap (within 1%, or 0.1 pt).  (The real axis keeps its gap
    though stems of its tick length join it: 8 of its 13 gaps are 9.62 pt.)
    Log and category axes are left alone."""
    def same_stretch(a: Axis, b: Axis) -> bool:
        return (a is not b and a["orient"] == b["orient"] and abs(a["pos"] - b["pos"]) <= _SAME_AXIS_PT and
                abs(a["lo"] - b["lo"]) <= _SAME_AXIS_PT and abs(a["hi"] - b["hi"]) <= _SAME_AXIS_PT)

    drop = {id(a) for a in axes if scattered_ticks(a) and
            any(same_stretch(a, b) and b["labels"] and not scattered_ticks(b) for b in axes)}
    return [a for a in axes if id(a) not in drop]


_CORNER_LINE_PT = 2.0     # the two axes' ends level within 2 pt (JSS2023_microservice_evolution-011: 0.0)
_CORNER_END_PT = 0.5     # a label's place at the line's end within 0.5 pt (0.0)
_CORNER_FIT_PT = 0.5     # and within 0.5 pt of its value on the ticked scale (0.15)


def _one_column(labels: Sequence[Labelled], k: int) -> bool:
    """Do labels overlap one another across their axis (k = 0: a y axis's
    column; 1: a row)?"""
    starts, ends = [tx.bbox[k] for _, tx in labels], [tx.bbox[k + 2] for _, tx in labels]
    return max(starts) < min(ends)


def merge_corner_labels(axes: list[Axis]) -> list[Axis]:
    """An axis of two labels at the ends of its line, level with a scale of
    three ticks or more whose labels stand in their column, both values on
    that scale: the scale's own first
    and last labels, their ticks hidden by the frame, placed at the frame's
    corners.  They join it, at the places its ticks give them, and the axis
    of two goes (JSS2023_microservice_evolution-011: 0% and 100% beside 20% ...
    80%, made of the frame's foot and top and standing on its right side;
    the corner is 0.15 pt off 100%, and the panels to the right had been
    read by the two)."""
    gone: set[int] = set()
    for a in axes:
        la = a["labels"]
        if is_nominal(a) or a["map"]["kind"] != "linear" or len(la) != 2 or \
                abs(la[0][0][0] - a["lo"]) > _CORNER_END_PT or abs(la[1][0][0] - a["hi"]) > _CORNER_END_PT:
            continue
        for b in axes:
            if b is a or b["orient"] != a["orient"] or is_nominal(b) or b["map"]["kind"] != "linear" or not b["map"]["a"] or \
                    len(b["labels"]) < 3 or not _one_column([*la, *b["labels"]], 0 if a["orient"] == "y" else 1) or \
                    abs(b["lo"] - a["lo"]) > _CORNER_LINE_PT or abs(b["hi"] - a["hi"]) > _CORNER_LINE_PT:
                continue
            m = b["map"]
            at = [((float(v) - m["b"]) / m["a"], float(v), tx) for (_t, v), tx in la]
            if any(abs(t - c) > _CORNER_FIT_PT for (t, _v, _tx), ((c, _w), _tx2) in zip(at, la)):
                continue
            labs = [((at[0][0], at[0][1]), at[0][2]), *b["labels"], ((at[1][0], at[1][1]), at[1][2])]
            b["labels"] = labs
            b["ticks"] = LabelPairs.of(labs)
            b["tick_pos"] = [at[0][0], *b["tick_pos"], at[1][0]]
            gone.add(id(a))
            break
    return [a for a in axes if id(a) not in gone]


_MERGE_FIT_FRAC = 0.02   # labels on another axis's scale: within 2% of its range


def merge_tickless_labels(axes: list[Axis]) -> list[Axis]:
    """A tickless axis (labels only) whose labels stand in one column with a
    ticked axis's labels (their extents across overlapping, along within
    its span) and whose values all lie on that axis's scale (within 2% of
    its range) is the rest of that axis's labels: they join it and the
    tickless axis goes (Bach-PhD-132's right axis 1 ... 1.5: the ticks of
    1.1 ... 1.4 hidden under the filled areas, 1.2, 1.3 and 1.4 read as an
    axis of their own, which made a graph of the legend box)."""
    out = list(axes)
    for a in axes:
        if not (a.get("made_by") or "").startswith("tickless") or a["map"]["kind"] != "linear":
            continue
        k = 0 if a["orient"] == "y" else 1          # across the axis
        alabs = a["labels"]
        if not alabs:
            continue
        a0 = min(tx.bbox[k] for _, tx in alabs)
        a1 = max(tx.bbox[k + 2] for _, tx in alabs)
        for b in axes:
            if b is a or b["orient"] != a["orient"] or (b.get("made_by") or "").startswith("tickless") or \
                    b["map"]["kind"] != "linear" or not b["labels"]:
                continue
            blabs = b["labels"]
            b0 = min(tx.bbox[k] for _, tx in blabs)
            b1 = max(tx.bbox[k + 2] for _, tx in blabs)
            if b1 < a0 or a1 < b0 or not all(b["lo"] - 1 <= t <= b["hi"] + 1 for (t, _v), _tx in alabs):
                continue
            m, rng = b["map"], b["map"]["range"]
            if not rng or not all(abs(m["a"] * t + m["b"] - v) <= _MERGE_FIT_FRAC * rng
                                  for (t, v), _tx in alabs):
                continue
            labs = sorted(list(blabs) + list(alabs), key=lambda lab: lab[0][0])
            b["labels"] = labs
            b["ticks"] = LabelPairs.of(labs)
            b["tick_pos"] = sorted(set(list(b["tick_pos"]) + [t for (t, _v), _tx in alabs]))
            out = [x for x in out if x is not a]
            break
    return out
