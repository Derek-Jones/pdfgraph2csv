"""Axes from labels only: axis lines without tick marks, whose numbers
(upright or slanted) mark the places.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Callable, cast

from ..geometry import least_squares, median, mid_y, path_bbox
from ..model import Axis, Line, Path, Text
from ..text.labels import label_anchor
from .build import (
    _FRAME_MIN_PT,
    _LABEL_LEVEL_EMS,
    _LINE_TOL_FRAC,
    _RUN_MIN_TICKS,
    advance_centre,
    axes_from_group,
    axes_on,
    evenly_spaced,
    fitted_grid,
    is_slanted,
    label_tick_group,
    labels_in_use,
)
from .categories import (
    _CATS_MIN,
    category_label_ticks_axis,
    grouped_category_ticks_axis,
    number_category_ticks_axis,
    small_multiple_lines,
)

if TYPE_CHECKING:
    from ..page import Page
    from . import AxisSearch


def detect_tickless_axes(s: AxisSearch) -> None:
    """Axis lines without tick marks: numbers beside the line mark their
    places, else category labels (words, unread outlines, numbers that fit
    no scale)."""
    axes, debug, page = s.axes, s.debug, s.page
    hs_lines, vs_lines, numeric = s.hs_lines, s.vs_lines, s.numeric
    # axis lines without any tick marks (ggplot2 with axis.ticks blank):
    # the labels beside the line mark the positions
    for orient, lines in (("x", hs_lines), ("y", vs_lines)):
        small = small_multiple_lines(lines)
        for lo, hi, pos in lines:
            if hi - lo < _FRAME_MIN_PT and (lo, hi, pos) not in small:
                continue
            there = axes_on(axes, orient, Line(lo, hi, pos), max(1.0, _LINE_TOL_FRAC * (hi - lo)))
            # (an axis made of two "ticks" - the frame's side lines - and
            # two labels near them gives way to a longer row of labels)
            if any(b["map"]["kind"] == "nominal" or b["map"].get("n", 0) > 2 for b in there):
                continue
            others = [b for b in axes if not any(b is t for t in there)]
            trial = list(others)
            if label_ticks_axis(orient, Line(lo, hi, pos), numeric, trial, debug, page=page) and \
                    trial[-1]["map"].get("n", 0) > max([b["map"].get("n", 0) for b in there] or [0]):
                axes[:] = trial
            elif not there:
                # category labels (words, or outlines that cannot be read)
                n0 = len(axes)
                # (two names do at a plot's corner, as two numbers do:
                # BEHROOZI_PhD-107's seaborn box plot, "public" and
                # "private" under its grey panel, no ticks)
                least = _CORNER_CATS if orient == "x" and _at_foot(Line(lo, hi, pos), axes) else _CATS_MIN
                if not category_label_ticks_axis(orient, Line(lo, hi, pos), axes, debug, page=page,
                                                  small=(lo, hi, pos) in small, least=least):
                    if not grouped_category_ticks_axis(orient, Line(lo, hi, pos), axes, debug, page=page):
                        number_category_ticks_axis(orient, Line(lo, hi, pos), axes, debug, page=page)
                elif (rival := _rival_line(orient, Line(lo, hi, pos), axes[n0:], lines, s.texts, s.paths)) is not None:
                    trial = axes[:n0]
                    if category_label_ticks_axis(orient, rival, trial, debug, page=page,
                                                 small=rival in small):
                        axes[:] = trial
    # (a second look along the x lines for two names at a plot's corner,
    # once the y axes found from their labels are known: the x lines come
    # first - experimental_psychology-book-450's "Heavy" and "Light" under
    # a panel whose y axis is its labels 70 ... 80)
    for lo, hi, pos in hs_lines:
        line = Line(lo, hi, pos)
        if hi - lo < _FRAME_MIN_PT or axes_on(axes, "x", line, max(1.0, _LINE_TOL_FRAC * (hi - lo))) or \
                not _at_foot(line, axes):
            continue
        category_label_ticks_axis("x", line, axes, debug, page=page, least=_CORNER_CATS)


_RIVAL_GAP_EMS = 0.5  # a rival line: as near the labels as the axis line, within half a label size


def _rival_line(orient: str, line: Line, made: list[Axis],
                lines: list[Line], texts: list[Text], paths: list[Path]) -> Line | None:
    """A longer line across the far side of a category axis's labels, as
    near them, spanning them all: theirs rather than this one's
    (2411.16433v1-050's panel B: its x labels between the frame's bottom
    and the top of the legend box under it, the box's line no longer than
    the row of labels - the frame's bottom is the axis)."""
    if len(made) != 1 or not made[0].get("labels"):
        return None
    lo, hi, pos = line
    k = 1 if orient == "x" else 0
    labs = [tx for _, tx in made[0]["labels"] if tx.get("bbox")]
    if not labs:
        return None
    size = median(tx.get("size") or 1.0 for tx in labs)
    near = min(tx["bbox"][k] for tx in labs)
    far = max(tx["bbox"][k + 2] for tx in labs)
    cs = [c for (c, _), _ in made[0]["labels"]]
    side = 1 if near >= pos else -1
    gap = near - pos if side > 0 else pos - far
    # (only the side of a box with words in it, away from the labels: a
    # legend's frame - not 2411.16433v1-066's zero lines above the plots'
    # feet, the labels under them)
    j = 2 + k if side > 0 else k      # (the box's side facing the line)
    # (its frame may have rounded corners: matplotlib's legend box)
    boxes = [b for p in paths if p.fill and p.fill_rgb is not None
             for b in (path_bbox(p),) if abs(b[j] - pos) <= 1.0 and b[1 - k] <= lo + 1.0 and b[3 - k] >= hi - 1.0]
    if not any(b[k] < (t["bbox"][k] + t["bbox"][k + 2]) / 2 < b[k + 2] and b[1 - k] < t["center"][1 - k] < b[3 - k]
               for b in boxes for t in texts):
        return None
    for rlo, rhi, rpos in lines:
        rgap = rpos - far if side > 0 else near - rpos
        if 0 <= rgap <= gap + _RIVAL_GAP_EMS * size and rhi - rlo > hi - lo and \
                rlo <= min(cs) and max(cs) <= rhi:
            return Line(rlo, rhi, rpos)
    return None


def label_ticks_axis(orient: str, line: Line, numeric: list[Text], axes: list[Axis], debug: bool, *, page: Page) -> bool:
    """An axis line without tick marks whose labels mark the positions
    (Excel's category axis of a line chart: 1, 101, 201, ... evenly along the
    line, no ticks): a row of at least three numbers beside the line, within
    its span, evenly spaced, whose centres are the tick positions.  The
    values step evenly (linear) or by a constant ratio (log).  Two labels
    do when the line meets, at one end, an axis of the other direction
    fitted to three labels or more: the corner of a plot
    (cheyette2024limited-011's panel (a): y labels 40% and 60% only, no
    ticks, under an x axis 40% ... 80%)."""
    lo, hi, pos = line
    tol = max(1.0, _LINE_TOL_FRAC * (hi - lo))
    # (numbers that follow no scale, perhaps in two alternating rows, are
    # categories: of two rows only two labels might share a baseline and
    # pass for a corner's scale - VaskeBeaman2006-Lessonslearned-003)
    if orient == "x" and number_category_ticks_axis(orient, line, axes, debug, page=page):
        return True
    # labels that already serve an axis with ticks are not this line's -
    # unless that axis fits only two of them: cheyette2024limited-011's
    # error-bar caps in panel (c) read as ticks reached the y labels 0, 1, 2
    # of panel (d), 36 pt away; the labels go to the nearer axis line later
    # (labels.resolve_shared_labels)
    taken = labels_in_use(axes, strong=True)
    least = 2 if _at_corner(orient, line, axes) else _RUN_MIN_TICKS
    row = []
    for t in numeric:
        slant = is_slanted(t, orient)
        if (t.get("rotated") and not slant) or t.get("month") is not None or id(t) in taken:
            continue
        b, size = t["bbox"], t["size"] or 1.0
        # (a slanted label points at its place with its end nearest the
        # line: Energy-Efficient_GPU_AllocFreqMan-008's "500MHz" ...
        # "1700MHz" at 70 degrees under the execution time plot)
        c = label_anchor(t, orient, pos) if slant else \
            advance_centre(t) if orient == "x" else mid_y(b)
        near, far = (b[1], b[3]) if orient == "x" else (b[0], b[2])
        gap = max(near - pos, pos - far)
        if lo - tol <= c <= hi + tol and 0 <= gap <= 2 * size and \
                not _nearer_line_beyond(orient, line, c, near, far, gap, page=page):
            row.append((c, t, -1 if far <= pos + 0.5 * size else 1))
    if len(row) < least:
        return False
    # one side of the line, one baseline (x) / one edge (y)
    side = max((-1, 1), key=lambda k: sum(1 for r in row if r[2] == k))
    row = sorted((r for r in row if r[2] == side), key=lambda r: r[0])
    slanted = sum(1 for _, t, _ in row if is_slanted(t, orient)) > 0.5 * len(row)
    key: Callable[[Text], float]
    if slanted:
        # (slanted labels end level at the line, their other ends ragged)
        key = (lambda t: t["bbox"][3]) if side < 0 else (lambda t: t["bbox"][1])
    else:
        key = (lambda t: t["bbox"][1]) if orient == "x" else \
            (lambda t: t["bbox"][2] if side < 0 else t["bbox"][0])
    ref = median(key(t) for _, t, _ in row)
    row = [r for r in row if abs(key(r[1]) - ref) <= _LABEL_LEVEL_EMS * (r[1]["size"] or 1.0)]
    if len(row) < least:
        return False
    cs = [c for c, _, _ in row]
    if slanted:
        fitted = fitted_grid(cs)
        if fitted is None:
            return False
        cs = _snap_to_columns(fitted, orient, line, median(t["size"] or 1.0 for _, t, _ in row), page=page)
    elif not evenly_spaced(cs):
        return False
    vals = cast("list[float]", [t["value"] for _, t, _ in row])   # (labels in `numeric` only)
    steps = [q - p for p, q in zip(vals, vals[1:])]
    if any(abs(d - steps[0]) > 1e-9 * max(1.0, abs(steps[0])) for d in steps) or steps[0] == 0:
        # or a log axis: a constant ratio (1E-21, 1E-19, ... 1E-03)
        if not all(v > 0 for v in vals):
            return False
        logs = [math.log10(q / p) for p, q in zip(vals, vals[1:])]
        if logs[0] == 0 or any(abs(d - logs[0]) > 1e-6 * abs(logs[0]) for d in logs):
            return False
    if len(row) == 2:
        g = label_tick_group(line, cs, median(t["size"] or 1.0 for _, t, _ in row),
                              extended=True)
    else:
        g = label_tick_group(line, cs, median(t["size"] or 1.0 for _, t, _ in row),
                              frame_ends=True)
    n = len(axes)
    ok = axes_from_group(g, orient, line, [t for _, t, _ in row], axes, debug, page=page)
    for a in axes[n:]:
        a["from_labels"] = True           # (placed by its labels: _labels_inside)
    return ok


_BEYOND_ENDS = 0.05  # a line beyond a label: its ends those of the axis line, within 5%


def _nearer_line_beyond(orient: str, line: Line, c: float, near: float, far: float, gap: float, *, page: Page) -> bool:
    """Does a label (spanning near ... far across the line, at c along it)
    stand between this line and a nearer parallel line with the same ends
    (within 5% of its length: the side of a plot beside it, not a bar's
    edge)?  Then it is the label of
    that line: 2411.16433v1-066's y labels stand in the 5.5 pt gaps
    between side-by-side scatter plots, 0.8 pt from the plot they belong
    to, 3 pt from the right side of the one before."""
    lo, hi, pos = line
    lines = page.axis_facts.all_lines[0] if orient == "x" else page.axis_facts.all_lines[1]
    for olo, ohi, opos in lines:
        if abs(opos - pos) < 1e-6 or not olo <= c <= ohi or \
                abs(olo - lo) > _BEYOND_ENDS * (hi - lo) or abs(ohi - hi) > _BEYOND_ENDS * (hi - lo):
            continue
        if pos <= near and far <= opos and opos - far < gap:
            return True
        if opos <= near and far <= pos and near - opos < gap:
            return True
    return False


_SNAP_REACH_EMS = 0.8   # slanted labels within 0.8 of a font size of their columns, on average
_SNAP_COLS_MIN = 2      # columns: two or more per label
_SNAP_STEP_FRAC = 0.05  # labels every k columns: their step k column steps within 5%


def _snap_to_columns(cs: list[float], orient: str, line: Line, size: float, *, page: Page) -> list[float]:
    """Places of slanted labels (where their ends point) put on the columns
    of the plot when the labels name every k-th column: programs anchor
    turned text differently, and some set it loosely (Energy-Efficient_
    GPU_AllocFreqMan-008: "500MHz" ... "1700MHz" at 74 degrees under 61
    box plots, one every 20 MHz, the labels up to 2.5 pt - a whole box -
    off their boxes).  Columns: upright strokes drawn twice or more at one
    place above the axis line inside the plot (each box's two whiskers;
    grid lines and stems in pairs), two or more per label, on an evenly
    spaced lattice; the labels' step k lattice steps (within 5%); the first
    label on the column that puts all of them on columns, nearest their
    anchors (within 0.8 of a font size on average).  Else the places as
    they are."""
    if orient != "x" or len(cs) < _RUN_MIN_TICKS:
        return cs
    lo, hi, pos = line
    # (only the plot standing on the line, up to the top of its frame side
    # when it has one: Energy-Efficient_GPU_AllocFreqMan-002 stacks two box
    # plots, and the sides of the upper plot's boxes, one stroke each, made
    # two strokes at each place with the lower plot's)
    top = min((phi for plo, phi, p in page.axis_facts.all_lines[1]
               if abs(plo - pos) <= 1.0 and (abs(p - lo) <= 1.0 or abs(p - hi) <= 1.0) and phi > pos + 1.0),
              default=None)
    count: dict[float, int] = {}
    for plo, phi, p in page.axis_facts.all_lines[1]:
        if lo + 1.0 < p < hi - 1.0 and plo >= pos - 1.0 and (top is None or phi <= top + 1.0):
            count[round(p, 2)] = count.get(round(p, 2), 0) + 1
    out = _snap_on(cs, sorted(p for p, n in count.items() if n >= 2), size)
    return cs if out is None else out


def _snap_on(cs: list[float], cols: list[float], size: float) -> list[float] | None:
    """_snap_to_columns on these columns; None if they are no evenly spaced
    lattice the labels fit."""
    if len(cols) < _SNAP_COLS_MIN * len(cs):
        return None
    step = median([b - a for a, b in zip(cols, cols[1:])])
    if step <= 0:
        return None
    # (numbered gap by gap: steps rounded alternately, 3.44 and 3.67 pt,
    # drift from any one step over sixty columns)
    idx = [0]
    for p0, p1 in zip(cols, cols[1:]):
        g = round((p1 - p0) / step)
        if g < 1:
            return None
        idx.append(idx[-1] + g)
    # the lattice: least squares of place on column number
    line = least_squares(idx, cols)
    if line is None:
        return None
    b, a = line
    if any(abs(a + b * k - x) > 0.25 * step for k, x in zip(idx, cols)):
        return None                   # not evenly spaced
    lab = (cs[-1] - cs[0]) / (len(cs) - 1)
    k = round(lab / b)
    if k < 2 or abs(lab - k * b) > _SNAP_STEP_FRAC * lab:
        return None
    top = max(idx)
    best = None
    for n0 in range(top - k * (len(cs) - 1) + 1):
        err = sum(abs(a + b * (n0 + k * j) - c) for j, c in enumerate(cs)) / len(cs)
        if best is None or err < best[0]:
            best = (err, n0)
    if best is None or best[0] > _SNAP_REACH_EMS * size:
        return None
    return [a + b * (best[1] + k * j) for j in range(len(cs))]


_CORNER_PT = 1.5  # an axis at a corner: within 1.5 pt
_CORNER_CATS = 2  # two category names under a plot's foot make an axis (BEHROOZI_PhD-107)


def _at_foot(line: Line, axes: list[Axis]) -> bool:
    """Does a y axis fitted to three labels or more stand on x line `line`:
    its lower end on the line, its line at one of the line's ends?  (Two
    category names under a plot's foot; not at its top, where two words
    are a heading or a legend.)"""
    lo, hi, pos = line
    return any(a["orient"] == "y" and a["has_line"] and a["map"]["kind"] != "nominal" and
               a["map"].get("n", 0) >= 3 and abs(min(a["lo"], a["hi"]) - pos) <= _CORNER_PT and
               min(abs(a["pos"] - lo), abs(a["pos"] - hi)) <= _CORNER_PT for a in axes)


def _at_corner(orient: str, line: Line, axes: list[Axis]) -> bool:
    """Does an axis of the other direction, fitted to three labels or more,
    have its line end where `line` (lo, hi, pos) runs, near one of its ends?"""
    lo, hi, pos = line
    for a in axes:
        if a["orient"] == orient or not a["has_line"] or a["map"]["kind"] == "nominal" or \
                a["map"].get("n", 0) < 3:
            continue
        if min(abs(a["lo"] - pos), abs(a["hi"] - pos)) <= _CORNER_PT and \
                min(abs(a["pos"] - lo), abs(a["pos"] - hi)) <= _CORNER_PT:
            return True
    return False
