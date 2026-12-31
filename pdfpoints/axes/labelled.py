"""Axes from labels only: axis lines without tick marks, whose numbers
(upright or slanted) mark the places.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Sequence
from typing import TYPE_CHECKING, Callable

from ..colours import is_coloured
from ..geometry import (
    encloses,
    exact_sum,
    least_squares,
    median,
    mid_x,
    mid_y,
    path_bbox,
    steps_between,
)
from ..model import (
    Axis,
    Box,
    Line,
    Orient,
    Path,
    Pt,
    Text,
    axis_copy,
    is_nominal,
    label_box,
    number_of,
    up_of,
)
from ..parse import parse_number
from ..parts import filled_rects
from ..spatial import SortedIndex
from ..text.labels import label_anchor, label_middle
from .build import axes_from_group
from .categories import (
    category_label_ticks_axis,
    grouped_category_ticks_axis,
    number_category_ticks_axis,
    small_multiple_lines,
)
from .category_labels import CATS_MIN
from .group_tools import (
    FRAME_MIN_PT,
    LABEL_LEVEL_EMS,
    LINE_TOL_FRAC,
    RUN_MIN_TICKS,
    advance_centre,
    axes_on,
    evenly_spaced,
    fitted_grid,
    hung_over,
    is_slanted,
    label_tick_group,
    labels_in_use,
    middles_straighter,
)

_TURNED_OFF_DEG = 2.0  # numbers turned a quarter: within 2 degrees of 90 (HasanHassan-PhDMarch2023-054: 0)
# labels beside a line without ticks: within 2 font sizes of it; x labels
# within 2.75 (pdf-stress bundle of 2026-12-17, seed 16, 00a61cb14ae1: base
# R with tcl = 0 sets its x labels a margin line further out, 2.54 sizes;
# a floor in points took labels of neighbouring plots in boxer-45, y at
# 2.34 sizes, and 2411.16433v1-066, x at 3.6 sizes of 3 pt)
_LABEL_GAP_EMS = 2.0   # labels within 2 font sizes of a line without ticks
_LABEL_GAP_X_EMS = 2.75  # x labels within 2.75 (seed 16's 00a61cb14ae1: base R, 2.54)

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
    pb = page.media
    orient: Orient
    for orient, lines in (("x", hs_lines), ("y", vs_lines)):
        small = small_multiple_lines(lines)
        for lo, hi, pos in lines:
            if hi - lo < FRAME_MIN_PT and (lo, hi, pos) not in small:
                continue
            if _page_border(orient, Line(lo, hi, pos), pb):
                continue
            there = axes_on(axes, orient, Line(lo, hi, pos), max(1.0, LINE_TOL_FRAC * (hi - lo)))
            # (several category axes in pieces on one line, each of a few
            # "ticks" of one length - box plots' lower whiskers, 2305.04309v2-
            # 015's 64 boxes in 16 pieces of 2 to 5 names - give way to one
            # axis read from the row of names, when it holds more)
            # (or one such piece when the row holds twice its names or more:
            # 2505.12925v1-009's nine bins, three of them on ticks of one length)
            noms = [b for b in axes if b["orient"] == orient and is_nominal(b) and abs(b["pos"] - pos) <= 1.0 and
                    b["lo"] < hi and lo < b["hi"]]
            if noms and orient == "x":
                most = max(len(b["labels"]) for b in noms)
                trial = [b for b in axes if not any(b is t for t in there) and not any(b is t for t in noms)]
                if category_label_ticks_axis(orient, Line(lo, hi, pos), trial, debug, page=page) and \
                        len(trial[-1]["labels"]) > (most if len(noms) >= _FRAGMENTS_MIN else _FRAGMENT_GAIN * most):
                    axes[:] = trial
                    continue
            # (an axis made of two "ticks" - the frame's side lines - and
            # two labels near them gives way to a longer row of labels)
            # (and so does one of numbers taken for names, on bars' sides of
            # one length: King_PhD-248's "200", "400" and "600" of 0 ... 2200)
            if any((is_nominal(b) and any(parse_number(n) is None for _c, n in b["map"]["ticks"])) or
                   (not is_nominal(b) and b["map"].get("n", 0) > 2) for b in there):
                continue
            others = [b for b in axes if not any(b is t for t in there)]
            trial = list(others)
            if label_ticks_axis(orient, Line(lo, hi, pos), numeric, trial, debug, page=page) and \
                    trial[-1]["map"].get("n", 0) > max([b["map"].get("n", 0) for b in there] or [0]):
                if orient == "y" and _ruled_past(trial[-1], hs_lines):
                    continue
                axes[:] = trial
            elif there and all(_on_loan(b, axes) for b in there):
                # (the two end numbers of a colour bar as tall as its heat map,
                # read on the map's other side: the names there, where there
                # are any, before them - pdf-stress seed 27's 8b6ee989c3ce)
                trial = list(others)
                if category_label_ticks_axis(orient, Line(lo, hi, pos), trial, debug, page=page) and not _names_of_scale(trial[len(others):], others, orient):
                    axes[:] = trial
            elif not there:
                # category labels (words, or outlines that cannot be read)
                n0 = len(axes)
                # (two names do at a plot's corner, as two numbers do:
                # BEHROOZI_PhD-107's seaborn box plot, "public" and
                # "private" under its grey panel, no ticks)
                least = _CORNER_CATS if orient == "x" and (_at_foot(Line(lo, hi, pos), axes, vs_lines, page=page) or
                                                           _beside_few(Line(lo, hi, pos), axes)) and not _over_foot(Line(lo, hi, pos), hs_lines) else CATS_MIN
                if not category_label_ticks_axis(orient, Line(lo, hi, pos), axes, debug, page=page,
                                                  small=(lo, hi, pos) in small, least=least):
                    if not grouped_category_ticks_axis(orient, Line(lo, hi, pos), axes, debug, page=page):
                        number_category_ticks_axis(orient, Line(lo, hi, pos), axes, debug, page=page)
                elif orient == "x" and len(axes) == n0 + 1 and len(axes[n0]["labels"]) == 1 and \
                        _ruled_for_below(axes[n0], axes[:n0], vs_lines):
                    del axes[n0]
                elif _names_of_scale(axes[n0:], axes[:n0], orient):
                    del axes[n0:]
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
        if hi - lo < FRAME_MIN_PT or axes_on(axes, "x", line, max(1.0, LINE_TOL_FRAC * (hi - lo))) or \
                not (_at_foot(line, axes, vs_lines, page=page) or _beside_few(line, axes)) or _over_foot(line, hs_lines):
            continue
        # (and two numbers there, as two names: pdf-stress bundle of
        # 2026-12-16, seed 11, c4440a9efcd0 - reportlab, no ticks, "5" and
        # "10" under the frame, the y axis's 20 ... 80 found after it)
        if not label_ticks_axis("x", line, numeric, axes, debug, page=page):
            n0 = len(axes)
            if category_label_ticks_axis("x", line, axes, debug, page=page, least=_CORNER_CATS) and len(axes) == n0 + 1 and \
                    len(axes[n0]["labels"]) == 1 and _ruled_for_below(axes[n0], axes[:n0], vs_lines):
                del axes[n0]


def _on_loan(b: Axis, axes: list[Axis]) -> bool:
    """Has axis b two numbers only, both those of a longer scale on another
    line?"""
    mine = {id(t) for _v, t in b["labels"]}
    return not is_nominal(b) and len(mine) == 2 and any(
        a is not b and a["orient"] == b["orient"] and a["pos"] != b["pos"] and len(a["labels"]) >= RUN_MIN_TICKS and
        mine <= {id(t) for _v, t in a["labels"]} for a in axes)


_AS_NEAR_EMS = 0.5      # numbers as near the next plot's line, within half their size (0.05)


def _whose_labels(axes: list[Axis]) -> Axis | None:
    """The axis that the numbers of the last one made belong to: one of two
    of those numbers, other strokes near them taken for its ticks, its line
    about as near right of them, or over them (pdf-stress seed 27's 401e2337b873:
    the caps of error bars, "60" and "80" of a plot's 20 ... 80)."""
    a = axes[-1]
    i = 0 if a["orient"] == "y" else 1

    def gap(b: Axis) -> float:
        return min(max(t.bbox[i] - b["pos"], b["pos"] - t.bbox[i + 2]) for _v, t in a["labels"])
    size = median([t.size for _v, t in a["labels"]]) if a["labels"] else 0.0
    return next((b for b in axes[:-1] if b["has_line"] and _on_loan(b, [a]) and 0 <= gap(b) <= gap(a) + _AS_NEAR_EMS * size and
                 a["pos"] < a["labels"][0][1].center[i] < b["pos"]), None)


def _names_of_scale(made: list[Axis], axes: list[Axis], orient: Orient) -> bool:
    """Are the names of the axes made the numbers of a scale already found,
    on another line (pdf-stress seed 25's 61c015ab5dc4: a histogram's 26
    slanted numbers, "-2 -1.5" and the rest in twos along the bars' feet)?"""
    used = [t.bbox for a in axes if a["orient"] == orient and not is_nominal(a) and a["map"].get("n", 0) >= RUN_MIN_TICKS for _v, t in a["labels"]]
    mine = [t.bbox for a in made for _v, t in a["labels"]]
    return len([m for m in mine if any(encloses(m, u, _SAME_BOX_PT) for u in used)]) > len(mine) / 2     # whole numbers


_PAST_PT = 1.0         # n9qCEP9fd2QoJRYZr-010: grid lines run on past a bar's side by over 1 pt (5.3), ending before the numbers


def _ruled_past(a: Axis, levels: Sequence[Line]) -> bool:
    """Do three of the grid lines at the numbers of a y scale without ticks,
    or more, run across its line and on, to end just before the numbers:
    the line is a bar's side, the scale stands at the grid's end
    (second_scales finds it there: n9qCEP9fd2QoJRYZr-010's last white bar
    beside "0.00%" ... "25.00%")?"""
    pos = a["pos"]
    near = min(t.bbox[0] for _c, t in a["labels"])
    return sum(1 for lo, hi, y in levels if lo < pos - _PAST_PT and pos + _PAST_PT < hi <= near and a["lo"] - _PAST_PT <= y <= a["hi"] + _PAST_PT) >= _RULED_MIN


_RULED_MIN = 3         # pdf-stress seed 13, ff266e055f49: three labelled grid lines or more (5)
_RULED_PT = 0.5        # at the places of the scale below, on a line as long, within 0.5 pt (0.0)


def _ruled_for_below(a: Axis, axes: list[Axis], uprights: Sequence[Line]) -> bool:
    """Is the one name under a panel the next panel's strip: is the panel
    ruled at every labelled place of a number scale further down its
    column (pdf-stress seed 13's ff266e055f49: ggplot2's 3 by 3 facets of
    one scale, "P7" between the second row and the third)?"""
    for b in axes:
        if b["orient"] != "x" or is_nominal(b) or b["pos"] >= a["pos"] or len(b["labels"]) < _RULED_MIN or \
                max(abs(b["lo"] - a["lo"]), abs(b["hi"] - a["hi"])) > _RULED_PT:
            continue
        if all(any(abs(ln[2] - c) <= _RULED_PT and ln[0] <= a["pos"] + _RULED_PT and ln[1] >= a["pos"] + FRAME_MIN_PT for ln in uprights)
               for (c, _v), _t in b["labels"]):
            return True
    return False


_BORDER_PT = 1.0      # a line along the page's border, within 1 pt, from end to end (seed 17's 8582449e889d)


_FRAGMENTS_MIN = 3       # category axes in pieces on one line: three or more (2305.04309v2-015: 16)
_FRAGMENT_GAIN = 2.0     # one piece gives way to a row of twice its names or more (2505.12925v1-009: 9 of 3)
_OPEN_LABELS_MIN = 3     # fc1c63da4776 (pdf-stress seed 14): a y scale with no line, three labels or more (6)
_COLUMN_MIN = 3          # a bare column of numbers: three or more (2305.04309v2-013: 4)
_COLUMN_FOOT_EMS = 1.0   # its lowest level with the x axis line, within a label size (0.1)
_COLUMN_GAP_EMS = 3.0    # its right edge within 3 label sizes left of the axis's start (1.2)
_COLUMN_AXIS_PT = 18.0   # no y axis within 18 pt of there already (three sizes of a 6 pt label)
_COLUMN_EDGE_PT = 1.0    # set flush right: right edges within 1 pt (0.0)


def detect_label_column_axes(s: AxisSearch) -> None:
    """A y scale written as a bare column of numbers, no line and no tick
    marks, at the start of an x axis line: three numbers or more set
    flush right just left of the line's start, evenly spaced, the lowest
    level with the line (2305.04309v2-013's two stacked latency panels,
    18,000 ... 30,000 and 67,000 ... 82,000, a frame round each panel 14
    pt further left).  The scale stands on a line up from the x axis's
    start, as high as the column (label_ticks_axis)."""
    axes, numeric, debug, page = s.axes, s.numeric, s.debug, s.page
    taken = labels_in_use(axes, strong=True)
    for xa in [a for a in axes if a["orient"] == "x" and a["has_line"]]:
        x0, pos = xa["lo"], xa["pos"]
        if any(a["orient"] == "y" and abs(a["pos"] - x0) <= _COLUMN_AXIS_PT and
               a["lo"] - 1.0 <= pos <= a["hi"] + 1.0 for a in axes):
            continue
        col = [t for t in numeric if id(t) not in taken and not t.rotated and
               0 <= x0 - t.bbox[2] <= _COLUMN_GAP_EMS * t.size and t.center[1] >= pos - _COLUMN_FOOT_EMS * t.size]
        if len(col) < _COLUMN_MIN:
            continue
        right = median([t.bbox[2] for t in col])
        col = sorted((t for t in col if abs(t.bbox[2] - right) <= _COLUMN_EDGE_PT), key=lambda t: t.center[1])
        # (the run of the column from the axis up, evenly spaced: the next
        # panel's labels above stop it)
        if len(col) < _COLUMN_MIN or abs(col[0].center[1] - pos) > _COLUMN_FOOT_EMS * col[0].size:
            continue
        step = col[1].center[1] - col[0].center[1]
        run = col[:2]
        for t in col[2:]:
            if abs(t.center[1] - run[-1].center[1] - step) <= 0.1 * step:
                run.append(t)
            else:
                break
        if len(run) < _COLUMN_MIN:
            continue
        top = run[-1].center[1] + 0.5 * run[-1].size
        trial = list(axes)
        if label_ticks_axis("y", Line(pos, top, x0), numeric, trial, debug, page=page) and len(trial) > len(axes):
            axes[:] = trial


_ROW_MIN = 4             # a bare row of numbers: four or more (pdf-stress seed 20, 84a3e97abb6e: 7)
_ROW_GAP_EMS = 3.5       # its tops within 3.5 label sizes under the y axis's foot (84a3e97abb6e: 2.9)
_ROW_EVEN = 0.02         # evenly spaced within 2% (84a3e97abb6e: 0.0)
_ROW_LEVEL_EMS = 0.1     # on one baseline within 0.1 of a size


def detect_label_row_axes(s: AxisSearch) -> None:
    """An x scale written as a bare row of numbers, no line and no tick
    marks, under the foot of a drawn y axis labelled with three numbers or
    more: four numbers or more on one baseline right of the y axis, evenly
    spaced (base R's plot with bty = "l" cut to its y axis, years under
    it: pdf-stress seed 20's 84a3e97abb6e).  The scale stands on a line
    from the y axis's foot to the last label (label_ticks_axis)."""
    axes, numeric, debug, page = s.axes, s.numeric, s.debug, s.page
    taken = labels_in_use(axes, strong=True)
    for ya in [a for a in axes if a["orient"] == "y" and a["has_line"] and not is_nominal(a) and
               a["map"].get("n", 0) >= RUN_MIN_TICKS]:
        pos, foot = ya["pos"], ya["lo"]
        if any(a["orient"] == "x" and a["hi"] > pos and a["lo"] < pos + (ya["hi"] - foot) and
               foot - 0.5 * (ya["hi"] - foot) <= a["pos"] <= ya["hi"] + 1.0 for a in axes):
            continue
        row = [t for t in numeric if id(t) not in taken and not t.rotated and t.month is None and t.bbox[0] > pos and
               0 <= foot - t.bbox[3] <= _ROW_GAP_EMS * t.size]
        if len(row) < _ROW_MIN:
            continue
        size = median([t.size for t in row])
        base = median([t.p0[1] for t in row])
        row = sorted((t for t in row if abs(t.p0[1] - base) <= _ROW_LEVEL_EMS * size), key=lambda t: t.center[0])
        gaps = [b.center[0] - a.center[0] for a, b in zip(row, row[1:])]
        # (a row that another y axis's plot stands over is that one's too:
        # only the stretch before it)
        if len(row) < _ROW_MIN or max(gaps) - min(gaps) > _ROW_EVEN * max(gaps) or row[0].center[0] - pos > max(gaps):
            continue
        trial = list(axes)
        if label_ticks_axis("x", Line(pos, row[-1].bbox[2], foot), numeric, trial, debug, page=page) and len(trial) > len(axes):
            axes[:] = trial


def _page_border(orient: Orient, line: Line, pb: Box | None) -> bool:
    """Whether a line runs along an edge of the page from end to end: the
    edge of a page-sized background rectangle, no axis line (ggplot2's
    white plot background, its ticks blank: the labels inside it, the
    page's bottom edge taken for the x axis - pdf-stress bundle of
    2026-12-18, seed 17, 8582449e889d)."""
    if pb is None:
        return False
    lo, hi, pos = line
    a0, a1, b0, b1 = (pb[0], pb[2], pb[1], pb[3]) if orient == "x" else (pb[1], pb[3], pb[0], pb[2])
    return lo <= a0 + _BORDER_PT and hi >= a1 - _BORDER_PT and \
        (abs(pos - b0) <= _BORDER_PT or abs(pos - b1) <= _BORDER_PT)


_SAME_BOX_PT = 0.5    # a number within a name's box, by 0.5 pt (0.0)
_NEARER_FRAC = 0.5    # much nearer: at under half the distance (0.1; between columns 0.4)
_RIVAL_GAP_EMS = 0.5  # a rival line: as near the labels as the axis line, within half a label size


def _rival_line(orient: Orient, line: Line, made: list[Axis],
                lines: list[Line], texts: list[Text], paths: list[Path]) -> Line | None:
    """A longer line across the far side of a category axis's labels, as
    near them, spanning them all: theirs rather than this one's
    (2411.16433v1-050's panel B: its x labels between the frame's bottom
    and the top of the legend box under it, the box's line no longer than
    the row of labels - the frame's bottom is the axis)."""
    if len(made) != 1 or not made[0]["labels"]:
        return None
    lo, hi, pos = line
    k = 1 if orient == "x" else 0
    labs = [tx for _, tx in made[0]["labels"] if label_box(tx)]
    if not labs:
        return None
    size = median(tx.size for tx in labs)
    near = min(tx.bbox[k] for tx in labs)
    far = max(tx.bbox[k + 2] for tx in labs)
    cs = [c for (c, _), _ in made[0]["labels"]]
    side = 1 if near >= pos else -1
    gap = near - pos if side > 0 else pos - far
    # (names between two panels are those of the panel over them, or right
    # of them, where they stand much nearer to its side, as long: ggplot2's
    # facets without ticks - pdf-stress seed 25's 5687db7c3c6f, 1.7 pt under
    # one row of panels and 18 over the next)
    for rlo, rhi, rpos in lines:
        rgap = rpos - far if side > 0 else near - rpos
        if side > 0 and 0 <= rgap < _NEARER_FRAC * gap and rlo <= min(cs) and max(cs) <= rhi and rhi - rlo >= hi - lo - 1.0:
            return Line(rlo, rhi, rpos)
    # (only the side of a box with words in it, away from the labels: a
    # legend's frame - not 2411.16433v1-066's zero lines above the plots'
    # feet, the labels under them)
    j = 2 + k if side > 0 else k      # (the box's side facing the line)
    # (its frame may have rounded corners: matplotlib's legend box)
    boxes = [b for p in paths if p.fill and p.fill_rgb is not None
             for b in (path_bbox(p),) if abs(b[j] - pos) <= 1.0 and b[1 - k] <= lo + 1.0 and b[3 - k] >= hi - 1.0]
    if not any(b[k] < (t.bbox[k] + t.bbox[k + 2]) / 2 < b[k + 2] and b[1 - k] < t.center[1 - k] < b[3 - k]
               for b in boxes for t in texts):
        return None
    for rlo, rhi, rpos in lines:
        rgap = rpos - far if side > 0 else near - rpos
        if 0 <= rgap <= gap + _RIVAL_GAP_EMS * size and rhi - rlo > hi - lo and \
                rlo <= min(cs) and max(cs) <= rhi:
            return Line(rlo, rhi, rpos)
    return None


_BESIDE_LEVEL_PT = 1.0   # 2311.12139-014: another axis on the line's level within 1 pt (0.0)
_BESIDE_GAP_FRAC = 1.0   # ending before it within this line's length (31 pt of 51)


def _beside_scaled(orient: Orient, line: Line, axes: list[Axis]) -> bool:
    """Whether an axis of three labels or more runs on the line's level
    and ends before it within its length: two charts side by side on one baseline, the
    second's scale labelled twice only (2311.12139-014's positive impacts,
    0 and 20, beside the negative ones, -80 ... 0)."""
    lo, hi, pos = line
    return any(a["orient"] == orient and not is_nominal(a) and a["map"].get("n", 0) >= RUN_MIN_TICKS and
               abs(a["pos"] - pos) <= _BESIDE_LEVEL_PT and 0 <= lo - a["hi"] <= _BESIDE_GAP_FRAC * (hi - lo)
               for a in axes)


def _off_their_rows(orient: Orient, axes: list[Axis]) -> set[int]:
    """The labels of the axes across this direction that stand off the row
    of their axis's others."""
    out = set()
    k = 1 if orient == "y" else 0
    for a in axes:
        labels = [t for _v, t in a["labels"] if not t.rotated]
        if a["orient"] == orient or len(labels) < RUN_MIN_TICKS:
            continue
        ref = median(t.bbox[k] for t in labels)
        out |= {id(t) for t in labels if abs(t.bbox[k] - ref) > LABEL_LEVEL_EMS * t.size}
    return out


def _spread(vs: list[float]) -> float:
    """The largest less the smallest."""
    return max(vs) - min(vs)


def _middle_level(t: Text) -> float:
    """The height of a label's middle."""
    return mid_y(t.bbox)


_RowNumber = tuple[float, Text, int]     # (its place along the line, the number, the side of the line it is on)


def _lie(orient: Orient, row: Sequence[tuple[float, Text, int]]) -> tuple[bool, bool]:
    """Are most of a row's labels slanted; or, under an x axis, turned?"""
    slanted = sum(1 for _, t, _ in row if is_slanted(t, orient)) > 0.5 * len(row)
    return slanted, not slanted and orient == "x" and sum(1 for _, t, _ in row if t.rotated) > 0.5 * len(row)


def _number_row(orient: Orient, line: Line, numeric: list[Text], taken: set[int], least: int, *, page: Page,
                middles: bool = False) -> list[_RowNumber]:
    """The row of `least` or more numbers beside an axis line, on one side
    of it and at one level, each with its place along the line (its middle;
    a slanted one's end, or its middle with `middles`) and its side; empty
    when there is none."""
    lo, hi, pos = line
    tol = max(1.0, LINE_TOL_FRAC * (hi - lo))
    row: list[_RowNumber] = []
    for t in numeric:
        slant = is_slanted(t, orient)
        # (numbers turned a quarter under an x axis mark their places by
        # their middles: HasanHassan-PhDMarch2023-054's Excel refresh
        # intervals 8, 40 ... 488, set upright)
        # (as text: outlined glyphs turned a quarter are misread pieces of
        # names - Peruma_PhD-096's "0", "10")
        turned = orient == "x" and bool(t.rotated) and not slant and not t.outlined and \
            abs(abs(t.angle) % 180 - 90) <= _TURNED_OFF_DEG
        if (t.rotated and not slant and not turned) or t.month is not None or id(t) in taken:
            continue
        b, size = t.bbox, t.size
        # (a slanted label points at its place with its end nearest the
        # line: Energy-Efficient_GPU_AllocFreqMan-008's "500MHz" ...
        # "1700MHz" at 70 degrees under the execution time plot)
        c = label_middle(t) if slant and middles else label_anchor(t, orient, pos) if slant else (b[0] + b[2]) / 2 if turned else \
            advance_centre(t) if orient == "x" else mid_y(b)
        near, far = (b[1], b[3]) if orient == "x" else (b[0], b[2])
        gap = max(near - pos, pos - far)
        if middles and slant and hung_over(t, pos):
            gap = 0.0
        if lo - tol <= c <= hi + tol and 0 <= gap <= (_LABEL_GAP_X_EMS if orient == "x" else _LABEL_GAP_EMS) * size and \
                not _nearer_line_beyond(orient, line, c, near, far, gap, page=page):
            row.append((c, t, -1 if far <= pos + 0.5 * size or (middles and slant and mid_y(b) < pos) else 1))
    # (numbers set as text, three or more, before shapes read as numbers:
    # cheyette2024limited-010-12's 5, 10 and 15 under slivers of the curves
    # over the line, seven of them read "1")
    if len(texts := [r for r in row if not r[1].outlined]) >= RUN_MIN_TICKS:
        row = texts
    if len(row) < least:
        return []
    # one side of the line, one baseline (x) / one edge (y)
    side = max((-1, 1), key=lambda k: sum(1 for r in row if r[2] == k))
    row = sorted((r for r in row if r[2] == side), key=lambda r: r[0])
    slanted, turned_row = _lie(orient, row)
    key: Callable[[Text], float]
    if slanted or turned_row:
        # (slanted labels end level at the line, their other ends ragged)
        key = (lambda t: t.bbox[3]) if side < 0 else (lambda t: t.bbox[1])
        if middles and _spread([mid_y(r[1].bbox) for r in row]) < _spread([key(r[1]) for r in row]):
            key = _middle_level       # (or their middles level: ggplot2's)
    else:
        key = (lambda t: t.bbox[1]) if orient == "x" else \
            (lambda t: t.bbox[2] if side < 0 else t.bbox[0])
    ref = median(key(t) for _, t, _ in row)
    row = [r for r in row if abs(key(r[1]) - ref) <= LABEL_LEVEL_EMS * r[1].size]
    if len(row) < least:
        return []
    return row


def label_ticks_axis(orient: Orient, line: Line, numeric: list[Text], axes: list[Axis], debug: bool, *, page: Page) -> bool:
    """An axis line without tick marks whose labels mark the positions
    (Excel's category axis of a line chart: 1, 101, 201, ... evenly along the
    line, no ticks): a row of at least three numbers beside the line, within
    its span, evenly spaced, whose centres are the tick positions.  The
    values step evenly (linear) or by a constant ratio (log).  Two labels
    do when the line meets, at one end, an axis of the other direction
    fitted to three labels or more: the corner of a plot
    (cheyette2024limited-011's panel (a): y labels 40% and 60% only, no
    ticks, under an x axis 40% ... 80%); or when an axis of three labels
    or more runs on its level and ends just before it (_beside_scaled)."""
    # (numbers that follow no scale, perhaps in two alternating rows, are
    # categories: of two rows only two labels might share a baseline and
    # pass for a corner's scale - VaskeBeaman2006-Lessonslearned-003)
    if orient == "x" and number_category_ticks_axis(orient, line, axes, debug, page=page):
        return True
    # labels that already serve an axis with ticks are not this line's -
    # unless that axis fits only two of them: cheyette2024limited-011's
    # error-bar caps in panel (c) read as ticks reached the y labels 0, 1, 2
    # of panel (d), 36 pt away; the labels go to the nearer axis line later
    # (shared_labels.resolve_shared_labels)
    # (nor is a number off the row of the axis across that holds it: the "1"
    # at the foot of Bach-PhD-132's second scale, right of 0 ... 220)
    taken = labels_in_use(axes, strong=True) - _off_their_rows(orient, axes)
    least = 2 if _at_corner(orient, line, axes) or _beside_scaled(orient, line, axes) else RUN_MIN_TICKS
    row = _number_row(orient, line, numeric, taken, least, page=page)
    if orient == "x" and any(is_slanted(t, orient) for t in numeric):
        # (slanted numbers turned about their middles, matplotlib's own way:
        # by their ends the scale is off by up to 2.5% of its length)
        mids = _number_row(orient, line, numeric, taken, least, page=page, middles=True)
        if sum(1 for _, t, _ in mids if is_slanted(t, orient)) > 0.5 * len(mids) and \
                middles_straighter([c for c, _, _ in row], [c for c, _, _ in mids], median(t.size for _, t, _ in mids)):
            row = mids
    if not row:
        return False
    slanted, turned_row = _lie(orient, row)
    if orient == "y" and _legend_names([t for _, t, _ in row], page=page):
        if debug:
            names = [t.text for _, t, _ in row]
            print(f"[debug] y-axis candidate: labels {names} are a legend's names (a line sample or marker key before each)",
                  file=sys.stderr)
        return False
    cs = [c for c, _, _ in row]
    if slanted:
        fitted = fitted_grid(cs)
        if fitted is None:
            return False
        cs = (_on_bar_sides([t for _, t, _ in row], line, page=page) or
              _under_marks([t for _, t, _ in row], line, page=page)) if orient == "x" else []
        cs = cs or _snap_to_columns(fitted, orient, line, median(t.size for _, t, _ in row), page=page)
    elif not turned_row:
        cs = _snap_to_lines(cs, orient, line, median(t.size for _, t, _ in row), page=page)
    vals = [number_of(t) for _, t, _ in row]   # (labels in `numeric` only)
    placed = not slanted and _placed_by_value(cs, vals, [t for _, t, _ in row])
    if not slanted and not placed and not evenly_spaced(cs, _LABELS_EVEN if len(cs) >= _LABELS_EVEN_MIN else _EVEN_FEW):
        return False
    steps = steps_between(vals)
    if placed:
        pass        # (values rounded, each where it falls on the scale)
    elif any(abs(d - steps[0]) > 1e-9 * max(1.0, abs(steps[0])) for d in steps) or steps[0] == 0:
        # or a log axis: a constant ratio (1E-21, 1E-19, ... 1E-03)
        if not all(v > 0 for v in vals):
            return False
        logs = [math.log10(q / p) for p, q in zip(vals, vals[1:])]
        if logs[0] == 0 or any(abs(d - logs[0]) > 1e-6 * abs(logs[0]) for d in logs):
            return False
    if len(row) == 2 and _scaled_across(axes, orient, line):
        return False
    if len(row) == 2:
        g = label_tick_group(line, cs, median(t.size for _, t, _ in row),
                              extended=True)
    else:
        g = label_tick_group(line, cs, median(t.size for _, t, _ in row),
                              frame_ends=True)
    n = len(axes)
    ok = axes_from_group(g, orient, line, [t for _, t, _ in row], axes, debug, page=page)
    for a in axes[n:]:
        a["from_labels"] = True           # (placed by its labels: _labels_inside)
    if ok and len(axes) == n + 1 and (own := _whose_labels(axes)) is not None:
        # (the whole row of numbers is that plot's, not its neighbour's
        # across the gap)
        axes[:] = [a for a in axes[:n] if a is not own] + [axis_copy(axes[n], pos=own["pos"], lo=own["lo"], hi=own["hi"])]
    return ok


_LABELS_EVEN = 0.07       # five labels or more evenly set within 7% (Memory_systems_cacheDRAMdisk-895: "16" off its place under small panels, 0.063)
_LABELS_EVEN_MIN = 5
_EVEN_FEW = 0.05          # fewer, within 5%
_ACROSS_LABELS = 5         # pdf-stress seed 13, d073bc8968f2: the plot's other side scaled by five labels or more (6)


def _scaled_across(axes: list[Axis], orient: Orient, line: Line) -> bool:
    """Has the plot a scale of five labels or more on the side facing this
    line, the two joined by an axis across?  Two numbers here are then
    strays (the "(s)" of the plot above's "Time (s)", drawn as outlines,
    read as "131" beside a "0")."""
    return any(a["orient"] == orient and not is_nominal(a) and len(a["labels"]) >= _ACROSS_LABELS and
               abs(a["lo"] - line.lo) <= 1.0 and abs(a["hi"] - line.hi) <= 1.0 and
               any(b["orient"] != orient and {round(b["lo"]), round(b["hi"])} == {round(a["pos"]), round(line.pos)} for b in axes)
               for a in axes)


_SNAP_LINE_EMS = 0.35      # labels all within 0.35 of a size of a line across the axis (2311.12139-014: 0.24)
_SNAP_LINE_SIZES = 10.0    # ten sizes long or more (45)


def _snap_to_lines(cs: list[float], orient: Orient, line: Line, size: float, *, page: Page) -> list[float]:
    """The labels' places at the long lines across the axis that every one
    of them stands by - the plot's side and its grid lines: a label is
    centred by eye (2311.12139-014's 0 and 20, 0.9 and 1.5 pt off theirs).
    As they are when any stands by none, or two by one."""
    lo, hi, pos = line
    lines = [p for a, b, p in page.axis_facts.all_lines[1 if orient == "x" else 0]
             if b - a >= _SNAP_LINE_SIZES * size and a <= pos + size and b >= pos - size and lo - 1 <= p <= hi + 1]
    out = []
    for c in cs:
        near = [p for p in lines if abs(p - c) <= _SNAP_LINE_EMS * size]
        if not near:
            return cs
        out.append(min(near, key=lambda p: abs(p - c)))
    return out if all(q > p for p, q in zip(out, out[1:])) else cs


_PLACED_MIN = 5          # labels placed by their values: five or more (BehavioralNetworkScience-059: 8)
_PLACED_FEW = 4          # mpl-linear-decades: four (1, 10, 100, 1000 on 0 .. 1100, no tick marks)
_PLACED_FEW_FRAC = 0.001  # where they fit within 0.001 of their range (0.00002)
_PLACED_ROUND = 0.6      # each within 0.6 of its last digit's unit of the line fitted (0.1)


def _placed_by_value(cs: list[float], vals: list[float], texts: list[Text]) -> bool:
    """Are the labels set each where its value falls on a linear scale,
    their values rounded and unevenly stepped (R's labels at chosen
    values: BehavioralNetworkScience-059's ASPL axis, 1.84 2.06 2.28 2.5
    2.7 2.91 3.13 3.37 over a tick at every value read)?  Five labels or
    more, rising along the line, each value within 0.6 of its last
    digit's unit of the straight line fitted to all; or four that fit it
    all but exactly."""
    if len(cs) < _PLACED_FEW or any(q <= p for p, q in zip(vals, vals[1:])):
        return False
    fit = least_squares(cs, vals)
    if fit is None or fit[0] <= 0:
        return False
    a, b = fit
    most = math.inf if len(cs) >= _PLACED_MIN else _PLACED_FEW_FRAC * (vals[-1] - vals[0])
    for c, v, t in zip(cs, vals, texts):
        digits = t.text.strip().split(".")
        unit = 10.0 ** -len(digits[1]) if len(digits) == 2 else 1.0
        if abs(a * c + b - v) > min(_PLACED_ROUND * unit, most):
            return False
    return True


_SAMPLE_GAP_EMS = 1.5     # a legend name's line sample ends within 1.5 font sizes before it
_SAMPLE_LEVEL_EMS = 0.5   # level with its middle within half a font size
_SAMPLE_LEN_PT = (5.0, 60.0)  # a line sample 5 to 60 pt long
_SAMPLE_NAMES_MIN = 3     # three names or more, each with a sample of its own colour


def _legend_names(labels: list[Text], *, page: Page) -> bool:
    """Are a column's numbers a legend's names: each with a short level
    coloured stroke - its line sample - ending just before it, each sample
    in a colour of its own (pdf-stress seed 8, dbf8840a727e: matplotlib's
    legend "3", "2", "1" in the plot's top right corner taken for a right
    y axis 1 ... 3 along the frame, its keys then read as data); or, with
    no such samples, each with a marker key just before it
    (_marker_keys)."""
    if len(labels) < _SAMPLE_NAMES_MIN:
        return False
    samples = _line_samples(page)
    colours = set()
    for t in labels:
        size = t.size
        x0, cy = t.bbox[0], mid_y(t.bbox)
        hit = [c for x1, y, c in samples.get(round(cy), []) + samples.get(round(cy) - 1, []) + samples.get(round(cy) + 1, [])
               if 0 <= x0 - x1 <= _SAMPLE_GAP_EMS * size and abs(y - cy) <= _SAMPLE_LEVEL_EMS * size]
        if not hit:
            return _marker_keys(labels, page=page)
        colours.add(hit[0])
    return len(colours) == len(labels)


_KEY_SIZE_EMS = 3.0     # a legend's marker key: no larger than 3 font sizes across
_KEY_LEVEL_EMS = 0.3    # centred level with the name, within 0.3 of its size
_KEY_GAP_EMS = 1.7      # its right side within 1.7 font sizes before the name (pdf-stress seed 13, cbfaa62c9902: 1.57)


def _marker_keys(labels: list[Text], *, page: Page) -> bool:
    """Is a column's every number preceded by a marker key, all of one
    size (width and height to 0.1 pt), centred on its level - a legend's keys (pdf-stress seed 20,
    556efdfac00c: seaborn's legend "3", "2", "1" outside the plot on the
    right, black circles all, its names taken for a right y axis 1 ... 3
    along the frame and the keys then read as data)?"""
    keys = _marker_samples(page)
    shapes: set[tuple[float, float]] | None = None
    for t in labels:
        size = t.size
        x0, cy = t.bbox[0], mid_y(t.bbox)
        hit = {(round(w, 1), round(h, 1)) for x1, y, w, h in keys
               if 0 <= x0 - x1 <= _KEY_GAP_EMS * size and abs(y - cy) <= _KEY_LEVEL_EMS * size and
               max(w, h) <= _KEY_SIZE_EMS * size}
        # (a marker of the data beside a key is one size more there:
        # pdf-stress seed 13, cbfaa62c9902)
        shapes = hit if shapes is None else shapes & hit
        if not shapes:
            return False
    return bool(shapes)


_KEYS_CACHE: dict[tuple[int, int, int], list[tuple[float, float, float, float]]] = {}
_KEY_MIN_PT = 1.0       # a marker key 1 pt across or more
_KEY_MAX_PT = 24.0      # and 24 pt at most


def _marker_samples(page: Page) -> list[tuple[float, float, float, float]]:
    """The page's small filled or stroked paths, 1 to 24 pt across, their
    width and height within a factor of 2 of each other (marker keys), as
    (right side, middle level, width, height); made once a page."""
    drawn = page.drawn
    key = (id(page), id(drawn), len(drawn.paths))
    got = _KEYS_CACHE.get(key)
    if got is not None:
        return got
    out = []
    for p in drawn.paths:
        if not (p.fill or p.stroke) or not p.subpaths:
            continue
        b = path_bbox(p)
        w, h = b[2] - b[0], b[3] - b[1]
        if _KEY_MIN_PT <= w <= 2 * h and _KEY_MIN_PT <= h <= 2 * w and max(w, h) <= _KEY_MAX_PT:
            out.append((b[2], (b[1] + b[3]) / 2, w, h))
    _KEYS_CACHE.clear()          # (one page's at a time)
    _KEYS_CACHE[key] = out
    return out


_SAMPLES_CACHE: dict[tuple[int, int, int], dict[int, list[tuple[float, float, tuple[float, ...]]]]] = {}


def _line_samples(page: Page) -> dict[int, list[tuple[float, float, tuple[float, ...]]]]:
    """The page's short level coloured strokes - legend line samples - as
    (right end, level, colour), filed by rounded level; made once a page
    (a page of 26 MB of drawing looked at every path for each candidate
    axis: ThomasBockPhD-073, ESEUR-161)."""
    drawn = page.drawn
    key = (id(page), id(drawn), len(drawn.paths))
    got = _SAMPLES_CACHE.get(key)
    if got is not None:
        return got
    out: dict[int, list[tuple[float, float, tuple[float, ...]]]] = {}
    for p in drawn.paths:
        c = p.stroke_rgb
        if not p.stroke or c is None or not is_coloured(c):
            continue
        for sp in p.subpaths:
            if len(sp.segs) != 1:
                continue
            (ax, ay), (bx, by) = sp.start, sp.segs[0][-1]
            if abs(ay - by) <= 0.1 and _SAMPLE_LEN_PT[0] <= abs(bx - ax) <= _SAMPLE_LEN_PT[1]:
                out.setdefault(round((ay + by) / 2), []).append((max(ax, bx), (ay + by) / 2, c))
    _SAMPLES_CACHE.clear()          # (one page's at a time)
    _SAMPLES_CACHE[key] = out
    return out


_BEYOND_ENDS = 0.05  # a line beyond a label: its ends those of the axis line, within 5%
_BEYOND_INNER_FRAC = 0.5  # Thesis_SJ_Final2020-101: a nearer line within this one's span, half its length or more (0.55)


_INNER_GAP_TIMES = 2.0  # an axis inside a chart's border: up to twice the border's gap off the labels (2305.04309v2-013: 1.2)


_LEVEL_GAPS = 0.6        # labels between two plots, the smaller gap 0.6 of the larger or more (0.90)
_HUNG_LEVEL_PT = 0.5     # the outermost plot's labels as far from it as these, within 0.5 pt (pdf-stress seed 27's 01d0ae6ea594: 0.0)


def _hung_outside(orient: Orient, line: Line, gap: float, *, page: Page) -> bool:
    """In a column (row) of plots with the same ends as `line`, has the
    lowest (leftmost) one labels under it (left of it) `gap` away, and the
    highest (rightmost) none as far over it (right of it)?  Then such
    labels between two of the plots are the upper (right) one's."""
    lo, hi, pos = line
    i = 1 if orient == "x" else 0
    tol = _BEYOND_ENDS * (hi - lo)
    alike = [q for a, b, q in page.axis_facts.all_lines[1 - i] if abs(a - lo) <= tol and abs(b - hi) <= tol]
    texts = [t for t in page.text_facts.nominal_texts if not t.rotated and lo - tol <= t.center[1 - i] <= hi + tol]
    first, last = min(alike, default=pos), max(alike, default=pos)
    return any(abs(first - t.bbox[i + 2] - gap) <= _HUNG_LEVEL_PT for t in texts) and \
        not any(0 <= t.bbox[i] - last <= gap + _HUNG_LEVEL_PT for t in texts)


def _nearer_line_beyond(orient: Orient, line: Line, c: float, near: Pt, far: float, gap: Pt, *, page: Page) -> bool:
    """Does a label (spanning near ... far across the line, at c along it)
    stand between this line and a nearer parallel line with the same ends
    (within 5% of its length: the side of a plot beside it, not a bar's
    edge), or one within this line's span and half its length or more (an
    axis inside a chart's border)?  Then it is the label of
    that line: 2411.16433v1-066's y labels stand in the 5.5 pt gaps
    between side-by-side scatter plots, 0.8 pt from the plot they belong
    to, 3 pt from the right side of the one before."""
    lo, hi, pos = line
    lines = page.axis_facts.all_lines[0] if orient == "x" else page.axis_facts.all_lines[1]
    for olo, ohi, opos in lines:
        # (or a line within this one's span and half its length or more:
        # the axis inside a chart's border, the border's side beyond the
        # labels - Thesis_SJ_Final2020-101's Word chart, its x axis 226 pt
        # long inside the 410 pt chart area, the labels 1 ... 11 between)
        same_ends = abs(olo - lo) <= _BEYOND_ENDS * (hi - lo) and abs(ohi - hi) <= _BEYOND_ENDS * (hi - lo)
        inner = lo <= olo and ohi <= hi and ohi - olo >= _BEYOND_INNER_FRAC * (hi - lo)
        if abs(opos - pos) < 1e-6 or not olo <= c <= ohi or not (same_ends or inner):
            continue
        # (an inner line, the axis, may stand a little further off than
        # the border: 2305.04309v2-013's panels, the labels 5.0 pt under the
        # axis line, 4.3 above the frame's foot)
        # (only for an inner line above an x axis's labels or right of a
        # y axis's, the side labels hang from: not 2311.12139-014's line
        # under the right chart's 0 and 20, inside the chart below them)
        reach = _INNER_GAP_TIMES * gap if inner and not same_ends else gap
        # (about as near both: where the outermost plot has its own - pdf-
        # stress seed 27's 01d0ae6ea594, base R's plots without ticks)
        level = same_ends and _LEVEL_GAPS * max(gap, opos - far, near - opos) <= min(gap, max(opos - far, near - opos))
        if pos <= near and far <= opos and (opos - far < reach or level and _hung_outside(orient, line, opos - far, page=page)):
            return True
        if opos <= near and far <= pos and near - opos < gap and not (level and _hung_outside(orient, line, gap, page=page)):
            return True
    return False


_SNAP_REACH_EMS = 0.8   # slanted labels within 0.8 of a font size of their columns, on average
_SNAP_COLS_MIN = 2      # columns: two or more per label
_SNAP_STEP_FRAC = 0.05  # labels every k columns: their step k column steps within 5%


_BIN_SIDE_EMS = 0.15     # a slanted label's middle within 0.15 of its size of a bar's side (pdf-stress seed 13, 7be5f26fd738: 0.06)
_BIN_FOOT_PT = 0.5       # the bar standing on the line within 0.5 pt (0.0)


def _on_bar_sides(labels: list[Text], line: Line, *, page: Page) -> list[float]:
    """The sides of the bars standing on an x line that slanted labels
    stand under, each by its middle: a histogram's bins named at their
    edges, the labels turned about their middles (matplotlib's ha =
    "center": pdf-stress seed 13's 7be5f26fd738, where their ends point
    0.4 pt off).  Empty unless every label has a side of its own."""
    lo, hi, pos = line
    sides = {v for r in filled_rects(page) for b in (r.box,) if abs(b[1] - pos) <= _BIN_FOOT_PT < b[3] - b[1] and
             lo - 1.0 <= b[0] and b[2] <= hi + 1.0 and r.w < _BIN_WIDE_FRAC * (hi - lo) for v in (b[0], b[2])}
    out: list[float] = []
    for t in labels:
        c = mid_x(t.bbox)
        near = min(sides, key=lambda v: abs(v - c), default=None)
        if near is None or abs(near - c) > _BIN_SIDE_EMS * t.size or (out and near <= out[-1]):
            return []
        out.append(near)
    return out


_MARK_ON_EMS = 0.03      # a label's place on a marker's middle within 0.03 of its size (pdf-stress seed 13, 6ee5deb8ffbd: 0.003)
_MARK_HITS_MIN = 2       # two labels or more so, the markers at places of their own (2 and 5)
_MARK_HITS_SHARE = 0.4   # and two fifths of those the markers reach along (2 of 5)
_MARK_PT = (1.0, 12.0)   # markers 1 to 12 pt across


def _under_marks(labels: list[Text], line: Line, *, page: Page) -> list[float]:
    """The places of slanted labels on an x line with no ticks, by the
    markers over it: of the points of a label a program may set at its
    tick - the upper corner of its nearer end, that end's foot, its middle -
    the one that stands right under a marker's middle for two labels or
    more, where the others do for none (matplotlib's ha = "right" about
    the label's top: pdf-stress seed 13's 6ee5deb8ffbd, monthly labels, a
    marker every fortnight).  Empty when none tells."""
    lo, hi, pos = line
    paths = page.drawn.paths

    def middles() -> SortedIndex[float]:
        boxes = [path_bbox(p) for p in paths if p.fill and len(p.subpaths) == 1]
        return SortedIndex([(b[0] + b[2]) / 2 for b in boxes if b[1] > pos and lo <= (b[0] + b[2]) / 2 <= hi and
                            all(_MARK_PT[0] <= v <= _MARK_PT[1] for v in (b[2] - b[0], b[3] - b[1]))], key=lambda x: x)
    marks = middles()
    if len(marks.items) < _MARK_HITS_MIN:
        return []
    ends = [t.p1 if t.p1[1] >= t.p0[1] else t.p0 for t in labels]
    ups = [up_of(t) for t in labels]
    kinds = [[e[0] + u[0] for e, u in zip(ends, ups)], [e[0] for e in ends], [mid_x(t.bbox) for t in labels]]
    first, last = marks.items[0], marks.items[-1]
    tol = _MARK_ON_EMS * median(t.size for t in labels)

    def hits(cs: list[float]) -> int:
        reached = [c for c in cs if first - tol <= c <= last + tol]
        got = {round(m, 1) for c in reached for m in marks.between(c - tol, c + tol)[:1]}
        return len(got) if len(got) >= _MARK_HITS_SHARE * len(reached) else 0
    found = sorted(((hits(cs), k) for k, cs in enumerate(kinds)), reverse=True)
    if found[0][0] < _MARK_HITS_MIN or found[1][0]:
        return []
    return kinds[found[0][1]]


_BIN_WIDE_FRAC = 0.5     # a bar under half the line wide, no ground


def _snap_to_columns(cs: list[float], orient: Orient, line: Line, size: float, *, page: Page) -> list[float]:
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
    if orient != "x" or len(cs) < RUN_MIN_TICKS:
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
    step = median(steps_between(cols))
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
        err = exact_sum(abs(a + b * (n0 + k * j) - c) for j, c in enumerate(cs)) / len(cs)
        if best is None or err < best[0]:
            best = (err, n0)
    if best is None or best[0] > _SNAP_REACH_EMS * size:
        return None
    return [a + b * (best[1] + k * j) for j in range(len(cs))]


_FOOT_TICK_LEN_PT = 20.0  # pdf-stress seed 20, 12d05f28b6c7: a tick is at most 20 pt long (the bar's sides: 174)
_CORNER_PT = 1.5  # an axis at a corner: within 1.5 pt
_FOOT_LABELS_MIN = 2  # the y axis standing on the line: fitted to 2 labels or more (pdf-stress seed 8, dc4e96dc5cb4: one box, y labels 5 and 10)
_FOOT_TICK_PT = 8.0  # a y line run on below the x line by the x line's tick at the corner: up to 8 pt (pdf-stress seed 6, 1fc75b2d70f7: 5)
_CORNER_CATS = 2  # two category names under a plot's foot make an axis (BEHROOZI_PhD-107)


_BESIDE_SAME_PT = 1.0   # pdf-stress seed 20, e1175643466f: the next panel's line level and as long within 1 pt (0.0)


_FOOT_APART_PT = 0.5     # over 0.5 pt (one line drawn twice is no two)
_OVER_FOOT_PT = 3.0      # a grid line within 3 pt over a panel's foot (d458e5a8afb9: 1.4)


def _over_foot(line: Line, lines: list[Line]) -> bool:
    """Is a level line a grid line just over a panel's foot, as long, which
    the names under it belong to (pdf-stress seed 13's d458e5a8afb9, the
    line of 0 1.4 pt up)?"""
    lo, hi, pos = line
    return any(_FOOT_APART_PT < pos - q[2] <= _OVER_FOOT_PT and abs(q[0] - lo) <= 1.0 and abs(q[1] - hi) <= 1.0 for q in lines)


def _beside_few(line: Line, axes: list[Axis]) -> bool:
    """Is the line the foot of a panel beside one whose category axis,
    level and as long, has one or two names: a row of panels on one y
    scale, labelled at its left only (matplotlib's sharey: e1175643466f)?"""
    lo, hi, pos = line
    return any(a["orient"] == "x" and is_nominal(a) and a["map"].get("n", 0) < CATS_MIN and
               abs(a["pos"] - pos) <= _BESIDE_SAME_PT and abs((a["hi"] - a["lo"]) - (hi - lo)) <= _BESIDE_SAME_PT and
               (a["hi"] <= lo or hi <= a["lo"]) for a in axes)


def _across_open_plot(line: Line, axes: list[Axis], uprights: Sequence[Line]) -> bool:
    """Is x line `line` the foot of a plot drawn with that line and one
    side only, its y scale at the other side: ticks with labels, three or
    more, and no line, rooted over the line's far end within the drawn
    side's height (seaborn's boxen with the scale at the right, pdf-stress
    seed 14's fc1c63da4776)?"""
    lo, hi, pos = line
    for a in axes:
        if a["orient"] != "y" or a["has_line"] or is_nominal(a) or a["map"].get("n", 0) < _OPEN_LABELS_MIN or not a["tick_pos"]:
            continue
        for near, far in ((lo, hi), (hi, lo)):
            # (a scale with no line is placed at its ticks' far ends)
            if min(abs(a["pos"] - far), abs(abs(a["pos"] - far) - a["tick_len"])) <= _CORNER_PT and any(
                    abs(v[2] - near) <= _CORNER_PT and abs(v[0] - pos) <= _CORNER_PT and v[1] >= max(a["tick_pos"]) and
                    min(a["tick_pos"]) >= pos for v in uprights):
                return True
    return False


def _at_foot(line: Line, axes: list[Axis], uprights: Sequence[Line], *, page: Page) -> bool:
    """Does a y axis fitted to two labels or more stand on x line `line`:
    its lower end on the line, its line at one of the line's ends?  (Two
    category names under a plot's foot; not at its top, where two words
    are a heading or a legend.)"""
    lo, hi, pos = line
    if _across_open_plot(line, axes, uprights):
        return True
    # (not along a line ticked twice or more, its ticks unlabelled: the
    # upper panels of 2020.01.30.927558.full-012 redraw the lower x axis,
    # their titles under them no categories)
    # (ticks at the line's far end or at a y axis do not count: reportlab
    # bounds its one category by ticks at the corner and at the far end -
    # pdf-stress seed 6, 1fc75b2d70f7)
    ys = [a["pos"] for a in axes if a["orient"] == "y"]

    def inner(t: float) -> bool:
        return lo + _CORNER_PT < t < hi - _CORNER_PT and all(abs(t - y) > _CORNER_PT for y in ys)
    # (nor are the sides of a bar standing on the line, longer than any
    # tick: Octave's one bar through pdftocairo - pdf-stress seed 20's
    # 12d05f28b6c7, its name "Ant" no axis)
    ticked = any(b["orient"] == "x" and abs(b["pos"] - pos) <= _CORNER_PT and
                 b["tick_len"] <= _FOOT_TICK_LEN_PT and
                 sum(1 for t in b["tick_pos"] if inner(t)) >= 2 for b in page.axis_facts.bare_axes)

    def reach(a: Axis) -> float:
        """How far the y axis stands from an end of the line - none when
        the line starts left of it by its own tick's length, that tick at
        the corner, outwards, on a line not otherwise ticked: matplotlib's tick of 0 at the foot of a
        one-bar chart ran the x line 3.5 pt left of the y axis (one-bar-
        134656f72cc6, pdf-stress)."""
        L = a["tick_len"]
        # (or right of it, the scale at the right: stress-mpl-one-bar-right)
        if L and min(abs(a["pos"] - lo - L), abs(hi - a["pos"] - L)) <= _CORNER_PT and not ticked and \
                any(abs(t - pos) <= _CORNER_PT for t in a["tick_pos"]):
            return 0.0
        return min(abs(a["pos"] - lo), abs(a["pos"] - hi))
    x_ticks = [t for b in page.axis_facts.bare_axes if b["orient"] == "x" and abs(b["pos"] - pos) <= _CORNER_PT
               for t in b["tick_pos"]]

    def foot(a: Axis) -> bool:
        """The y axis's lower end on the line - or below it by a tick of
        the line's at the y axis, which runs the y line on down: reportlab's
        tick bounding its one category at the corner (pdf-stress seed 6,
        1fc75b2d70f7, the y line 5 pt under the x line)."""
        low = min(a["lo"], a["hi"])
        return abs(low - pos) <= _CORNER_PT or (
            pos - _FOOT_TICK_PT <= low < pos and any(abs(t - a["pos"]) <= _CORNER_PT for t in x_ticks))
    return any(a["orient"] == "y" and a["has_line"] and not is_nominal(a) and
               a["map"].get("n", 0) >= _FOOT_LABELS_MIN and foot(a) and reach(a) <= _CORNER_PT for a in axes)


def _at_corner(orient: Orient, line: Line, axes: list[Axis]) -> bool:
    """Does an axis of the other direction, fitted to three labels or more,
    have its line end where `line` (lo, hi, pos) runs, near one of its ends?"""
    lo, hi, pos = line
    for a in axes:
        if a["orient"] == orient or not a["has_line"] or is_nominal(a) or \
                a["map"].get("n", 0) < 3:
            continue
        if min(abs(a["lo"] - pos), abs(a["hi"] - pos)) <= _CORNER_PT and \
                min(abs(a["pos"] - lo), abs(a["pos"] - hi)) <= _CORNER_PT:
            return True
    return False
