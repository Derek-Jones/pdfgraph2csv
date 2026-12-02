"""Axes from labels only: axis lines without tick marks, whose numbers
(upright or slanted) mark the places.
"""

import math

from ..geometry import median
from ..text.labels import label_anchor
from .build import (
    _FRAME_MIN_PT,
    _LABEL_LEVEL_EMS,
    _LINE_TOL_FRAC,
    _RUN_MIN_TICKS,
    advance_centre,
    axes_on,
    evenly_spaced,
    fitted_grid,
    label_tick_group,
    labels_in_use,
    is_slanted,
    axes_from_group)
from .categories import category_label_ticks_axis, number_category_ticks_axis, small_multiple_lines


def detect_tickless_axes(s):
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
            there = axes_on(axes, orient, (lo, hi, pos), max(1.0, _LINE_TOL_FRAC * (hi - lo)))
            # (an axis made of two "ticks" - the frame's side lines - and
            # two labels near them gives way to a longer row of labels)
            if any(b["map"]["kind"] == "nominal" or b["map"].get("n", 0) > 2 for b in there):
                continue
            others = [b for b in axes if not any(b is t for t in there)]
            trial = list(others)
            if label_ticks_axis(orient, (lo, hi, pos), numeric, trial, debug, page=page) and \
                    trial[-1]["map"].get("n", 0) > max([b["map"].get("n", 0) for b in there] or [0]):
                axes[:] = trial
            elif not there:
                # category labels (words, or outlines that cannot be read)
                if not category_label_ticks_axis(orient, (lo, hi, pos), axes, debug, page=page,
                                                  small=(lo, hi, pos) in small):
                    number_category_ticks_axis(orient, (lo, hi, pos), axes, debug, page=page)


def label_ticks_axis(orient, line, numeric, axes, debug, *, page):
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
            advance_centre(t) if orient == "x" else 0.5 * (b[1] + b[3])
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
    vals = [t["value"] for _, t, _ in row]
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


def _nearer_line_beyond(orient, line, c, near, far, gap, *, page):
    """Does a label (spanning near ... far across the line, at c along it)
    stand between this line and a nearer parallel line with the same ends
    (within 5% of its length: the side of a plot beside it, not a bar's
    edge)?  Then it is the label of
    that line: 2411.16433v1-066's y labels stand in the 5.5 pt gaps
    between side-by-side scatter plots, 0.8 pt from the plot they belong
    to, 3 pt from the right side of the one before."""
    lo, hi, pos = line
    lines = page.all_lines[0] if orient == "x" else page.all_lines[1]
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


def _snap_to_columns(cs, orient, line, size, *, page):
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
    count = {}
    for plo, phi, p in page.all_lines[1]:
        if lo + 1.0 < p < hi - 1.0 and plo >= pos - 1.0:
            count[round(p, 2)] = count.get(round(p, 2), 0) + 1
    cols = sorted(p for p, n in count.items() if n >= 2)
    if len(cols) < _SNAP_COLS_MIN * len(cs):
        return cs
    step = median([b - a for a, b in zip(cols, cols[1:])])
    if step <= 0:
        return cs
    # (numbered gap by gap: steps rounded alternately, 3.44 and 3.67 pt,
    # drift from any one step over sixty columns)
    idx = [0]
    for p0, p1 in zip(cols, cols[1:]):
        g = round((p1 - p0) / step)
        if g < 1:
            return cs
        idx.append(idx[-1] + g)
    # the lattice: least squares of place on column number
    n = len(cols)
    mi, mx = sum(idx) / n, sum(cols) / n
    sxx = sum((k - mi) ** 2 for k in idx)
    if sxx <= 0:
        return cs
    b = sum((k - mi) * (x - mx) for k, x in zip(idx, cols)) / sxx
    a = mx - b * mi
    if any(abs(a + b * k - x) > 0.25 * step for k, x in zip(idx, cols)):
        return cs                     # not evenly spaced
    lab = (cs[-1] - cs[0]) / (len(cs) - 1)
    k = round(lab / b)
    if k < 2 or abs(lab - k * b) > _SNAP_STEP_FRAC * lab:
        return cs
    top = max(idx)
    best = None
    for n0 in range(0, top - k * (len(cs) - 1) + 1):
        err = sum(abs(a + b * (n0 + k * j) - c) for j, c in enumerate(cs)) / len(cs)
        if best is None or err < best[0]:
            best = (err, n0)
    if best is None or best[0] > _SNAP_REACH_EMS * size:
        return cs
    return [a + b * (best[1] + k * j) for j in range(len(cs))]


_CORNER_PT = 1.5  # an axis at a corner: within 1.5 pt


def _at_corner(orient, line, axes):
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
