"""Axes from tick marks: groups of short parallel strokes of one length (or
grid lines) touching an axis line, split by the lines they touch, at
runs of even spacing and at panel borders.
"""

from __future__ import annotations

import bisect
import math
import sys
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..colours import is_coloured, is_grey
from ..geometry import median, tolerance
from ..model import (
    Axis,
    Box,
    Line,
    Orient,
    Pt,
    Text,
    TickGroup,
    is_nominal,
    label_centre,
)
from ..parts import filled_boxes, parts_of
from ..scales import map_number
from ..spatial import PointGrid, SortedIndex
from .build import axes_from_group
from .checks import scattered_ticks
from .group_tools import (
    BORDER_LONGEST_FRAC,
    FRAME_MIN_PT,
    GRID_TOL_PT,
    GROUP_TOL_PT,
    GROUP_TOL_TICKS,
    LINE_TOL_FRAC,
    PANEL_BORDER_TICKS,
    RUN_MIN_TICKS,
    TICK_SAME_PT,
    axes_on,
    crossed_samples,
    far_from_all,
    small_filled_boxes,
)

if TYPE_CHECKING:
    from ..page import Page
    from . import AxisSearch


_TICK_GROUP_TOL_TICKS = 0.1  # ticks of a group share their extent within 0.1 tick length
_GRID_SPAN_TICKS = 0.25      # ticks longer than a quarter of their spread are grid lines
_GRID_GAP_TICKS = 3          # or longer than 3 gaps


class _Bucketed:
    """Segments of one extent gathered (tick_groups): the extent and their
    places along the line."""
    __slots__ = ("hi", "lo", "pos")

    def __init__(self, lo: float, hi: float, pos: float) -> None:
        self.lo, self.hi, self.pos = lo, hi, [pos]


def tick_groups(segs: list[Line]) -> list[TickGroup]:
    """Groups of short parallel segments with identical extent."""
    groups: list[_Bucketed] = []
    # groups filed by their low end in buckets of 1 pt (the largest
    # tolerance): a segment joins the first group made that matches
    buckets: dict[int, list[int]] = {}
    for lo, hi, pos in sorted(segs):
        L = hi - lo
        # long grid lines of side-by-side plots differ only slightly in
        # extent: keep their groups apart
        tol = max(TICK_SAME_PT, min(_TICK_GROUP_TOL_TICKS * L, 1.0))
        b = math.floor(lo)
        best = None
        for bb in (b - 1, b, b + 1):
            for k in buckets.get(bb, ()):
                g = groups[k]
                if (best is None or k < best) and abs(g.lo - lo) <= tol and \
                        abs(g.hi - hi) <= tol:
                    best = k
        if best is not None:
            groups[best].pos.append(pos)
        else:
            buckets.setdefault(b, []).append(len(groups))
            groups.append(_Bucketed(lo, hi, pos))
    res: list[TickGroup] = []
    for g in groups:
        run: list[float] = []
        # (positions kept as drawn: rounding them to 4 decimals put the
        # ticks of matplotlib's 6-decimal axes 5e-5 pt off, more than the
        # program's own accuracy - mpl-errorbars)
        for q in sorted(g.pos):
            if not run or q - run[-1] > TICK_SAME_PT:   # the same tick filled and outlined
                run.append(q)
        if len(run) < 2:
            continue
        L = g.hi - g.lo
        for grid in _stacked_grids(run, L):
            span = grid[-1] - grid[0]
            if span <= 0:
                continue
            # short segments are tick marks; long ones may be grid lines, which
            # stand in for ticks on plots that have none (used only as fallback)
            # (against the grid of lines, or against their spacing: a row of grid
            # lines may grid through several side-by-side panels)
            gap = median(b - a for a, b in zip(grid, grid[1:]))
            res.append({"lo": g.lo, "hi": g.hi, "pos": grid, "len": L, "span": span,
                        "grid": _GRID_SPAN_TICKS * span < L or _GRID_GAP_TICKS * gap < L})
    res.sort(key=lambda g: g["grid"])          # real ticks first
    return res


_EVEN_RUN_FRAC = 0.03  # evenly spaced: steps within 3%
_STACK_RUN_MIN = 3     # grids stacked apart: each run of 3 lines or more
_STACK_GAP_STEPS = 2   # and a gap between them over twice the step of each


def _stacked_grids(pos: list[float], L: float) -> list[list[float]]:
    """Grid lines of identical extent split into the grids of charts
    stacked one above the other (one beside the other): evenly spaced runs
    of three lines or more, the gap between two runs wider than twice the
    step of each.  Peruma_PhD-096 stacks two Google Sheets bar charts with
    grid lines of the same width: taken as one grid, the tallest bar of
    the upper chart took its lines as an axis and the lower chart's lines,
    left with the upper chart's top line, made no axis.  Short ticks, and
    grid lines not in such runs, stay one group."""
    if len(pos) < 2 * _STACK_RUN_MIN or not (_GRID_SPAN_TICKS * (pos[-1] - pos[0]) < L):
        return [pos]
    runs, cur = [], [pos[0]]
    for p in pos[1:]:
        step = cur[1] - cur[0] if len(cur) >= 2 else None
        if step is not None and abs((p - cur[-1]) - step) > _EVEN_RUN_FRAC * step:
            runs.append(cur)
            cur = [p]
        else:
            cur.append(p)
    runs.append(cur)
    # a run's first line may belong to the gap before it ([a, b] gap c d e:
    # c starts its own run of c d e only if it is even with d e)
    out = [runs[0]]
    for r in runs[1:]:
        prev = out[-1]
        if len(prev) >= _STACK_RUN_MIN and len(r) >= _STACK_RUN_MIN:
            s1, s2 = prev[1] - prev[0], r[1] - r[0]
            if r[0] - prev[-1] > _STACK_GAP_STEPS * max(s1, s2):
                out.append(r)
                continue
        return [pos]           # not cleanly stacked grids: one group
    return out if len(out) > 1 else [pos]


def _even_runs(pos: list[float]) -> list[list[float]] | None:
    """Split sorted tick positions into runs of even spacing (within 3%;
    each run starts at the tick that breaks the last one's mean step); None
    unless there are two or more runs, each of two or more ticks."""
    runs, cur = [], [pos[0]]
    for p in pos[1:]:
        # (against the run's mean step so far: Excel's rounded places step
        # 10.4, 10.8, 10.7 ... - electronics-11-03827-016)
        step = (cur[-1] - cur[0]) / (len(cur) - 1) if len(cur) >= 2 else 0.0
        if len(cur) >= 2 and abs((p - cur[-1]) - step) > _EVEN_RUN_FRAC * step:
            runs.append(cur)
            cur = [p]
        else:
            cur.append(p)
    runs.append(cur)
    if len(runs) < 2 or any(len(r) < 2 for r in runs):
        return None
    return runs


_SPLIT_MIN_TICKS = 6  # a tick group is split into even runs only with 6 ticks or more
_PANEL_GAP_STEPS = 2.0  # grid line ends of panels one above another: a gap of 2 steps or more (electronics-11-03827-016)


def _gap_runs(pos: list[float]) -> list[list[float]]:
    """Sorted grid line ends cut at each gap twice the usual step or more:
    one run per chart (_panel_gap); [] unless every run has three ticks
    or more (a chart's own)."""
    steps = [b - a for a, b in zip(pos, pos[1:])]
    cut = _PANEL_GAP_STEPS * median(steps)
    runs, cur = [], [pos[0]]
    for a, b in zip(pos, pos[1:]):
        if b - a >= cut:
            runs.append(cur)
            cur = []
        cur.append(b)
    runs.append(cur)
    return runs if all(len(r) >= RUN_MIN_TICKS for r in runs) else []


def _panel_gap(pos: list[float]) -> bool:
    """Does a row of grid line ends (sorted) hold a gap twice its usual
    step or more - the grid lines of charts one above another, Excel's,
    their left ends on one line with no axis line (electronics-11-03827-
    016's four charts in a column)?"""
    if len(pos) < _SPLIT_MIN_TICKS:
        return False
    steps = [b - a for a, b in zip(pos, pos[1:])]
    return max(steps) >= _PANEL_GAP_STEPS * median(steps)


def _split_even_runs(g: TickGroup, orient: Orient, line: Line | None, numeric: list[Text], axes: list[Axis], debug: bool, segs: Sequence[Line] = (), *, page: Page,
                     runs: list[list[float]] | None = None) -> bool:
    """Ticks of panels side by side (or one above another) with no axis
    lines of their own (at most the edges of the panels' backgrounds, run
    together) form one row: Seongmin-PhD-044's ggplot panels (no axis
    lines) put the ticks of four Iteration axes, labelled 1 ... 6, 1 ... 6,
    1 ... 5, 1 ... 5, in one row, which reads as no scale.  When the whole
    row gives no numeric scale, it is split into runs of evenly spaced
    ticks, kept when every run gives a numeric scale of its own (three or
    more labels, or every tick of a run of two labelled: the replace panel's
    time axis shows only 1000 and 2000) and together they read two or more labels more than the
    whole row (whose scale may fit one panel's labels alone).  Returns True
    if the split was used."""
    if len(g["pos"]) < _SPLIT_MIN_TICKS:
        return False
    apart = runs is not None
    if runs is None:
        runs = _even_runs(g["pos"])
    # (runs of two ticks only are no panels: Memory_systems_cacheDRAMdisk-051's
    # category ticks 0.8, 1.6 ... 25.6 are spaced 24, 35, 41, 35, 24 pt)
    if not runs or max(len(r) for r in runs) < RUN_MIN_TICKS:
        return False
    if line is not None and segs:
        # (only the pieces at the line's position can hold its runs: looked
        # up by position, not every line of the page read for each run -
        # ESEUR page 308's 525 runs, 7 s)
        all_segs = segs

        def build() -> tuple[list[Line], list[float]]:
            ordered = sorted(all_segs, key=lambda ln: ln[2])
            return ordered, [ln[2] for ln in ordered]
        ordered, keys = page.index.get("segments by position " + orient, all_segs, build)
        segs = ordered[bisect.bisect_left(keys, line[2] - _CLIP_TOL_PT):
                       bisect.bisect_right(keys, line[2] + _CLIP_TOL_PT)]
    whole: list[Axis] = []
    nb = len(page.axis_facts.bare_axes)
    axes_from_group({**g}, orient, line, numeric, whole, debug=False, page=page)
    del page.axis_facts.bare_axes[nb:]
    n_whole = whole[-1]["map"].get("n", 0) if whole and not is_nominal(whole[-1]) else 0
    trial: list[Axis] = []
    bare = 0                 # (runs with no labels: alternating axes)
    for r in runs:
        nb = len(page.axis_facts.bare_axes)
        before = len(trial)
        axes_from_group({**g, "pos": r}, orient, _clip_line(line, runs, r, segs, g["grid"]), numeric, trial, debug=False, page=page)
        del page.axis_facts.bare_axes[nb:]
        # (a run with no labels at all makes no axis: R lattice's
        # alternating axes, labelled under the left panel and over the
        # right one - ESEUR-333's upper figure, both its rows of ticks
        # running over both panels)
        if len(trial) == before and not _run_labelled(r, orient, line, numeric):
            bare += 1
            continue
        if len(trial) != before + 1 or is_nominal(trial[-1]) or \
                trial[-1]["map"].get("n", 0) < min(RUN_MIN_TICKS, len(r)):
            return False
        # (a run's scale explains every label of the run: 2021-GPCE_Gabriela-
        # 010's commit numbers 591, 1147, 2487 ... at even spacing - category
        # names - fell into runs of 591, 1147 and 2487 ... 4921, the second
        # "linear" through three of its four labels)
        # (or, the runs far apart, nearly explains them: 1-s2.0-
        # S1877050923012188-main-002's grid lines of Project P3, the first
        # step 6.8 pt, the others 7.2)
        if trial[-1]["map"].get("n", 0) < len(trial[-1]["labels"]) and not (apart and _nearly_fits(trial[-1])):
            return False
    # (the whole row may fit the labels of one of its panels: the runs
    # must explain more labels - or, with bare runs, all of them, in
    # fewer panels than the whole row)
    if not trial or sum(a["map"]["n"] for a in trial) < n_whole + (0 if bare else 2):  # whole numbers
        return False
    for r in runs:
        axes_from_group({**g, "pos": r}, orient, _clip_line(line, runs, r, segs, g["grid"]), numeric, axes, debug, page=page)
    return True


_NEARLY_FRAC = 0.02   # every label within 2% of the labels' range of its scale (0.012)


def _nearly_fits(a: Axis) -> bool:
    """Does every number of the axis stand within 2% of its scale?"""
    m = a["map"]
    if is_nominal(a) or m["kind"] != "linear":
        return False
    return all(abs(map_number(m, c) - v) <= _NEARLY_FRAC * m["range"] for (c, v), _t in a["labels"])


_RUN_LABEL_EMS = 3.0  # ESEUR-333: a run's labels within 3 of their size of the line, across


def _run_labelled(run: list[float], orient: Orient, line: Line | None, numeric: list[Text]) -> bool:
    """Does a number stand by a run of ticks (along it, within half a step
    of its ends, and within 3 of its size of the line)?"""
    if line is None or len(run) < 2:
        return True
    half = 0.5 * (run[1] - run[0])
    lo, hi, pos = run[0] - half, run[-1] + half, line[2]
    for t in numeric:
        b, s = t.bbox, t.size
        c, near, far = (0.5 * (b[0] + b[2]), b[1], b[3]) if orient == "x" else (0.5 * (b[1] + b[3]), b[0], b[2])
        if lo <= c <= hi and min(abs(near - pos), abs(far - pos)) <= _RUN_LABEL_EMS * s:
            return True
    return False


_CLIP_TOL_PT = 0.5  # ticks on a line's run: within 0.5 pt


def _clip_line(line: Line | None, runs: list[list[float]], run: list[float], segs: Sequence[Line] = (), grid: bool = False) -> Line | None:
    """The part of an axis line (lo, hi, pos) shared by runs of ticks that
    belongs to `run`: the piece of the line (unmerged `segs`, such as the
    edge of a panel's background) its ticks lie along; failing that, half a
    tick spacing beyond its ticks (no further than
    midway to the neighbouring run), and the line's own end beyond an outer
    run (None stays None).  Ticks that are the ends of grid lines (`grid`)
    end the plot themselves, the first and last of them its foot and top
    (Excel's charts one over another, electronics-11-03827-017)."""
    if line is None:
        return None
    lo, hi, pos = line
    # the shortest unmerged piece of the line (the edge of a panel's
    # background) that the run's ticks lie along
    holding = [(b - a, a, b) for a, b, q in segs
               if abs(q - pos) <= _CLIP_TOL_PT and a - _CLIP_TOL_PT <= run[0] and run[-1] <= b + _CLIP_TOL_PT]
    if holding:
        _, a, b = min(holding)
        if b - a < hi - lo - 1.0:
            return Line(max(lo, a), min(hi, b), pos)
    k = runs.index(run)
    h = 0.0 if grid else 0.5 * (run[1] - run[0])
    a = max((runs[k - 1][-1] + run[0]) / 2, run[0] - h) if k > 0 else lo
    b = min((run[-1] + runs[k + 1][0]) / 2, run[-1] + h) if k + 1 < len(runs) else hi
    return Line(max(lo, a), min(hi, b), pos)


_KEY_CELL_PT = 21.0  # key boxes filed in cells just over their largest size


class _KeyBoxes:
    """Small filled boxes (group_tools.small_filled_boxes: 1 to 20 pt each way) filed by their
    low corner in a PointGrid of 21 pt cells, for the boxes that may hold a
    tick: its position more than 0.8 pt inside across, the tick group's
    span within them along (0.3 pt to spare).  Such a box's low corner lies
    within one cell of (the group's low end, the tick)."""

    def __init__(self, boxes: list[Box]) -> None:
        self.grid: PointGrid[Box] = PointGrid(_KEY_CELL_PT)
        for b in boxes:
            self.grid.add(b, b[0], b[1])

    def across(self, orient: Orient, lo: float, hi: float, t0: float, t1: float) -> list[Box]:
        """The boxes whose low corner lies within a cell before the group's
        low end along (lo) and within a cell before its ticks' range across
        (t0 .. t1): every box that may hold one of its ticks.  The boxes'
        sides along are (a, c) across the strokes and (lo, hi) along them."""
        c = _KEY_CELL_PT
        u0, u1 = lo - c, lo + c           # (the group's low end: within a cell, as near() looked)
        v0, v1 = t0 - c, t1 + c
        out = []
        cells = self.grid.cells
        if (v1 - v0) / c > len(cells):    # (ticks 1e9 pt apart on a damaged page: the boxes there are, then)
            return sorted(b for got in cells.values() for b in got
                          if u0 - c <= (b[0] if orient == "y" else b[1]) <= u1 + c)
        for gu in range(int(u0 // c), int(u1 // c) + 1):
            for gv in range(int(v0 // c), int(v1 // c) + 1):
                got = cells.get((gu, gv) if orient == "y" else (gv, gu))
                if got:
                    out.extend(got)
        return out


_KEY_TICKS_FRAC = 0.6    # a key's median: 60% of a group's ticks in boxes, over 60% of the box
_KEY_SPAN_PT = 0.3       # the tick group within the box, 0.3 pt to spare
_KEY_MIN_DEPTH_PT = 2.5  # the box at least 2.5 pt across
_KEY_INSIDE_PT = 0.8     # the tick more than 0.8 pt inside it


def _key_medians(g0: TickGroup, orient: Orient, boxes: _KeyBoxes) -> bool:
    """Do most of a tick group's strokes lie across a small filled box,
    inside it, over 60% or more of its width?  Those are legend keys: the
    median lines of box-plot keys (Seongmin-PhD-044: ggplot's keys
    MOBS-UNI ... ORBS, their names to the right, read as a category y axis
    that took the place of the panel's numeric one) or the line samples on
    ggplot's grey key backgrounds (wp_21_1036-019: read as a second scale
    on the right)."""
    # (`boxes`: a _KeyBoxes, so that a tick looks only at the boxes across
    # it - BehavioralNetworkScience-319's nine grids of thousands of
    # coloured squares, every tick against every square, took 8 minutes)
    # (the boxes that may hold a stroke of the group, whatever the tick:
    # the group's span within them along, over 60% of their width, thick
    # enough across to hold a stroke well inside - a tick drawn as a thin
    # filled rectangle runs across its own outline, 2510.19281v2-013; each
    # tick then looks only at those reaching across it, found by their
    # low side - BehavioralNetworkScience-319 looked at hundreds per tick)
    pos = g0["pos"]
    if not pos:
        return False
    glo, ghi = g0["lo"], g0["hi"]
    spans = []
    for b in boxes.across(orient, glo, ghi, min(pos), max(pos)):
        lo, hi, a, c = (b[0], b[2], b[1], b[3]) if orient == "y" else (b[1], b[3], b[0], b[2])
        if lo - _KEY_SPAN_PT <= glo and ghi <= hi + _KEY_SPAN_PT and \
                ghi - glo >= _KEY_TICKS_FRAC * (hi - lo) and c - a >= _KEY_MIN_DEPTH_PT:
            spans.append((a, c))
    spans.sort()
    lows = [a for a, _ in spans]
    hits, misses = 0, 0
    need = _KEY_TICKS_FRAC * len(pos)
    for t in pos:
        # (decided as soon as the count is reached or can no longer be)
        if hits >= need:
            return True
        if len(pos) - misses < need:
            return False
        # (the boxes starting more than 0.8 pt before t, within a cell)
        j = bisect.bisect_left(lows, t - _KEY_INSIDE_PT)
        if any(a + _KEY_INSIDE_PT < t < c - _KEY_INSIDE_PT
               for a, c in spans[bisect.bisect_left(lows, t - _KEY_CELL_PT):j]):
            hits += 1
        else:
            misses += 1
    return hits >= need


_KEY_EDGE_PT = 0.3   # WRL-98-9-012: a stroke on a key's top or bottom edge, ends at its sides, within 0.3 pt (0.0)


def _key_edges(g0: TickGroup, orient: Orient, boxes: _KeyBoxes) -> bool:
    """Do most of a tick group's strokes run along the edges of small
    filled boxes as wide as the strokes are long: a column of legend keys
    outlined (WRL-98-9-012's five swatches stacked one on another, their
    top and bottom edges read as six ticks, their right sides as the line
    of a category y axis named by the legend's names)."""
    pos = g0["pos"]
    if len(pos) < _SAMPLES_MIN:
        return False
    glo, ghi = g0["lo"], g0["hi"]
    edges = []
    for b in boxes.across(orient, glo, ghi, min(pos), max(pos)):
        lo, hi, a, c = (b[0], b[2], b[1], b[3]) if orient == "y" else (b[1], b[3], b[0], b[2])
        if abs(lo - glo) <= _KEY_EDGE_PT and abs(hi - ghi) <= _KEY_EDGE_PT:
            edges += [a, c]
    hits = sum(1 for t in pos if any(abs(t - e) <= _KEY_EDGE_PT for e in edges))
    return hits >= _KEY_TICKS_FRAC * len(pos)


_SAMPLES_MIN = 3      # a legend's line samples: 3 or more
_SAMPLES_COLOURED = 0.75  # three quarters of their colours or more clearly coloured (Francis_Carver_Thesis-181: 11 of 13)


def _legend_samples(g0: TickGroup, k: str, page: Page) -> bool:
    """Whether a group of 'ticks' is the line samples of a legend (the
    densities of 2204.07073-010's inset, one line per year): each in a
    colour, three or more colours, few of them grey or black (tick marks
    are drawn in the axis colour; a coloured axis has one colour)."""
    inks = page.axis_facts.tick_colours[k]
    # (filed to 0.1 pt: a place near the edge of a tenth may be in the next -
    # stress-gg-errbars-over on a page 3% larger)
    at = [inks.get(round(t, 1)) or inks.get(round(t - 0.05, 1)) or inks.get(round(t + 0.05, 1)) or set() for t in g0["pos"]]
    cols = set().union(*at)
    if len(cols) < _SAMPLES_MIN or None in cols:
        return False
    coloured = sum(1 for c in cols if c is not None and is_coloured(c))
    # (a few of them pale, grey or black, each place its own one colour:
    # Francis_Carver_Thesis-181's thirteen, "velocity" black and
    # "stringtemplate" a pale purple - not black ticks where the pieces of
    # coloured lines run by, ESEUR-382's)
    # (nor where none is grey or black, whatever strokes of the plots stand
    # level with them: Francis_Carver_Thesis-172)
    alone = len(cols) == len(at) and all(len(c) == 1 for c in at) or \
        all(c is not None and not is_grey(c) for c in cols)
    return coloured == len(cols) or (alone and coloured >= max(_SAMPLES_MIN, _SAMPLES_COLOURED * len(cols)))


_GRID_TOL_TICKS = 0.002     # a grid group's line: 0.002 tick lengths
_GRID_LINE_MIN_TICKS = 0.3  # a grid group's line runs at least 0.3 tick lengths
_TICK_LINE_GAP_PT = 0.6     # ticks up to 0.6 pt short of their axis line (UCL_PhD_LusineTarkhanyan_2015-162: 0.56)
_AXIS_LINE_MIN_TICKS = 3     # an axis line runs at least 3 tick lengths
_SUBLINE_MIN_FRAC = 0.5      # a line covers half its ticks' spread or more
_STANDOFF_PT = 1.0  # ticks standing off their line by over 1 pt
_LONG_TICK_FRAC = 0.1  # "ticks" over a tenth of the axis across long, on its grid line, are no ticks


def _hung_from_grid(axes: list[Axis], orient: Orient, line: Line, g0: TickGroup) -> bool:
    """Is `line` a grid line of an axis across it already found - level
    with one of its ticks, away from its ends, the axis at one end of the
    line - and the "ticks" longer than a tenth of that axis, hanging from
    it or crossing it, not running from one of its ticks to another?  Then
    they are no ticks:
    2602.04824v1-008's panel (b), two error bars of one colour and one
    length (33 pt), ending on the grid line at 0.7, made an x axis there
    whose names were the four categories under the plot.  (A real axis on
    a zero line inside the plot has short ticks; the edges of a grid's
    cells run from one of its lines to another: 2407.03385v3.)"""
    lo, hi, pos = line
    L = g0["len"]
    other = "y" if orient == "x" else "x"
    for a in axes:
        if a["orient"] != other or not (lo - 1.0 <= a["pos"] <= hi + 1.0):
            continue
        ticks = a["tick_pos"]
        if a["lo"] + 1.0 < pos < a["hi"] - 1.0 and L > _LONG_TICK_FRAC * (a["hi"] - a["lo"]) and \
                any(abs(t - pos) <= 1.0 for t in ticks) and \
                not all(any(abs(t - e) <= 1.0 for t in ticks) for e in (g0["lo"], g0["hi"])):
            return True
    return False


def _text_between(texts: list[Text], orient: Orient, pos: float, g0: TickGroup, sub: list[float]) -> bool:
    """Do the ticks of group g0 stand off the line at `pos` (by over 1 pt)
    with text in the gap, among them?  Then they are no ticks of that line:
    labels stand outside their ticks, never between the ticks and their
    line (2411.16433v1-066: the left sides of twelve small bar charts,
    26 pt long, standing 6.5 pt above the top edge of the scatter plots
    below, read as their ticks, with the bar charts' category labels in
    the gap)."""
    if g0["lo"] - pos > _STANDOFF_PT:
        a, b = pos, g0["lo"]
    elif pos - g0["hi"] > _STANDOFF_PT:
        a, b = g0["hi"], pos
    else:
        return False
    k = 1 if orient == "x" else 0          # across the line
    lo, hi = sub[0], sub[-1]
    for t in texts:
        c = label_centre(t)
        if c and a < c[k] < b and lo <= c[1 - k] <= hi and t.text.strip():
            return True
    return False


_TABLE_RULE_PT = 1.0   # a table's cell borders run from rule to rule, within 1 pt (2604.07769v1-006)
_TABLE_CELLS_FULL = 0.75  # with text in 3 quarters of its cells (fmcad-2016-proceedings-140)
_TABLE_CELL_IN = 0.1   # (its middle a tenth of the cell or more inside its borders)


def _table_row(g0: TickGroup, orient: Orient, sub: list[float], line: Line, filed: SortedIndex[Line], texts: list[Text]) -> bool:
    """Are the ticks `sub` of group g0 on `line` the cell borders of one row
    of a ruled table: running from that rule to another as long, parallel
    (within 1 pt at both ends), with text in three quarters of the cells
    between them or more?
    No axis has ticks reaching another such line (2604.07769v1-006: the
    column rules of Table 2's rows read as ticks, its cells as two-line
    category names)."""
    lo, hi, pos = line
    far = g0["hi"] if abs(g0["lo"] - pos) <= abs(g0["hi"] - pos) else g0["lo"]
    if abs(far - pos) <= _TABLE_RULE_PT:
        return False
    if not any(abs(o[0] - lo) <= _TABLE_RULE_PT and abs(o[1] - hi) <= _TABLE_RULE_PT
               for o in filed.between(far - _TABLE_RULE_PT, far + _TABLE_RULE_PT) if o[2] != pos):
        return False
    a, b = min(pos, far), max(pos, far)
    k = 1 if orient == "x" else 0          # across the line
    # (text in three quarters of the cells, inside them: not the letters set
    # on a routing grid's points, fmcad-2016-proceedings-140)
    centres = [c[1 - k] for t in texts if (c := label_centre(t)) and t.text.strip()
               and a < c[k] < b]
    cells = list(zip(sub, sub[1:]))
    full = sum(1 for lo_, hi_ in cells
               if any(lo_ + _TABLE_CELL_IN * (hi_ - lo_) < c < hi_ - _TABLE_CELL_IN * (hi_ - lo_) for c in centres))
    return bool(cells) and full >= _TABLE_CELLS_FULL * len(cells)


_MIRROR_MIN = 3   # a group read again with no axis of 3 labels fitted; 3 mirrored ticks, 3 others (RAPL_in_Action_Experiences-013)


_MIRROR_PT = 0.3  # a mirrored tick: at a tick of the axis across the plot within 0.3 pt


def _without_mirrored(g: TickGroup, orient: Orient, line: Line, axes: list[Axis]) -> list[float] | None:
    """The tick places of group g on `line` less those that repeat the
    ticks of an axis already found across the plot (its span shared), or
    None if fewer than three repeat or fewer than three are left: a second
    scale's ticks mixed with the first scale's ticks mirrored on its side
    (RAPL_in_Action_Experiences-013's panel (a): gnuplot's right axis 20
    ... 80 every 13 pt among the left axis's ticks every 15.6 pt, two of
    them 2.6 pt apart - too close for its labels to be paired)."""
    lo, hi, pos = line
    for a in axes:
        if a["orient"] != orient or not a["tick_pos"] or abs(a["pos"] - pos) <= 1.0 or \
                min(a["hi"], hi) - max(a["lo"], lo) < 0.5 * (hi - lo):
            continue
        # (by bisection in the other axis's sorted ticks: BehavioralNetwork-
        # Science-319's grids, every tick against every tick - 106 s)
        us = sorted(a["tick_pos"])
        mirrored: list[float] = []
        rest: list[float] = []
        for t in g["pos"]:
            k = bisect.bisect_left(us, t - _MIRROR_PT)
            (mirrored if k < len(us) and us[k] <= t + _MIRROR_PT else rest).append(t)
        if len(mirrored) >= _MIRROR_MIN and len(rest) >= _MIRROR_MIN:
            return rest
    return None


def _reread(g: TickGroup, orient: Orient, line: Line, numeric: list[Text], axes: list[Axis], n0: int, debug: bool,
            page: Page) -> bool:
    """Group g, which makes no numeric axis with three labels fitted and
    evenly spaced ticks, read again without the ticks mirrored from an axis
    across the plot, when that makes an axis with three labels fitted (not
    nominal): the axes made from g (those after the first n0) replaced by
    it.  Whether it did."""
    again = _without_mirrored(g, orient, line, axes[:n0])
    if again is None:
        return False
    trial = axes[:n0]
    if axes_from_group({**g, "pos": again}, orient, line, numeric, trial, debug, page=page) and \
            any(a["map"].get("n", 0) >= _MIRROR_MIN and a["map"].get("kind") != "nominal" for a in trial[n0:]):
        axes[:] = trial
        return True
    return False


_AXIS_LINE_END_PT = 1.0  # a labelled axis's line: its ends within 1 pt of the "grid line"'s


def _axis_lines(axes: list[Axis], orient: Orient, g0: TickGroup, sub: list[float], page: Page) -> bool:
    """Whether each of a grid group's lines is the line of a labelled
    axis across, or the side of a panel of its own (2604.20779v1-029's four
    box plots side by side: their y axis lines, all of one height, are no
    grid of an x axis along the plots' tops - named by the titles above
    them; 2411.16433v1-050's three bar panels, a labelled y axis on the
    first only, each panel a filled frame of the lines' extent)."""
    if len(sub) < 2:
        return False
    t = _AXIS_LINE_END_PT
    k = 0 if orient == "x" else 1
    other = [a for a in axes if a["orient"] != orient and a["labels"] and
             abs(a["lo"] - g0["lo"]) <= t and abs(a["hi"] - g0["hi"]) <= t]
    if not any(abs(a["pos"] - q) <= t for a in other for q in sub):
        return False              # (no labelled axis among them: no frames sought)
    frames = [r.box for r in parts_of(page).rects
              if r.filled and abs(r.box[1 - k] - g0["lo"]) <= t and abs(r.box[3 - k] - g0["hi"]) <= t]
    sides: list[int] = []
    for q in sub:
        if any(abs(a["pos"] - q) <= t for a in other):
            sides.append(-1)
            continue
        f = next((j for j, b in enumerate(frames) if abs(b[k] - q) <= t or abs(b[k + 2] - q) <= t), None)
        if f is None or f in sides:
            return False
        sides.append(f)
    return -1 in sides


_FRAME_SIDE_MIN = 3      # a frame side shorter than its grid lines: 3 of them or more
_FRAME_CORNER_PT = 1.0   # running from the first to the last within 1 pt


def _frame_side(line: Line, g0: TickGroup, tol: Pt) -> bool:
    """Is a line too short for a grid's axis line (under 0.3 of the grid
    lines' length) the side of a plot's frame all the same: where the grid
    lines start or end, holding three or more of them, from the first to
    the last (within 1 pt)?  Energy-Efficient_GPU_AllocFreqMan-002 stacks
    two box plots 227 pt wide and 49 pt high, their y labels in one column:
    with no line, the two grids made one axis from 632.9 to 739.8 whose
    labels 99 ... 106, 70 ... 140 were no scale."""
    lo, hi, pos = line
    if min(abs(pos - g0["lo"]), abs(pos - g0["hi"])) > tol:
        return False
    sub = [t for t in g0["pos"] if lo - tol <= t <= hi + tol]
    return len(sub) >= _FRAME_SIDE_MIN and abs(sub[0] - lo) <= _FRAME_CORNER_PT and \
        abs(sub[-1] - hi) <= _FRAME_CORNER_PT


def _one_per_panel(sub: list[float], orient: Orient, g0: TickGroup, page: Page) -> bool:
    """Whether each grid line of a group lies on a light panel of its own,
    two or more: the middles of separate panels, one grid line each (the
    user's method-extractions-in-Java-009: ggplot2's three violin panels,
    each with a vertical grid line at its middle, read as an axis along
    their tops named by the panel titles)."""
    if len(sub) < 2:
        return False
    blocks = [b for bs in parts_of(page).light_rects.values() for b in bs]
    k = 0 if orient == "x" else 1
    owner = []
    for t in sub:
        hold = [i for i, b in enumerate(blocks) if b[k] < t < b[k + 2] and
                b[1 - k] - 1.0 <= g0["lo"] and g0["hi"] <= b[3 - k] + 1.0]
        if len(hold) != 1:
            return False
        owner.append(hold[0])
    return len(set(owner)) == len(owner)


_OWN_LINES_MIN = 3        # 2505.02346v1-006: a row of panels of one tick each: three or more (7)
_OWN_LINE_TICKS = 4.0     # each tick's own line four times as long as it is or more (25)


def _one_per_line(sub: list[float], orient: Orient, g0: TickGroup, page: Page) -> bool:
    """Whether each tick of a row with no line under it all stands alone on
    a line of its own: panels side by side, each the one category named
    under it (2505.02346v1-006's seven benchmarks, strung on one axis
    across the page)."""
    if len(sub) < _OWN_LINES_MIN:
        return False
    lines = [ln for ln in page.axis_facts.dark_lines[0 if orient == "x" else 1]
             if min(abs(ln[2] - g0["lo"]), abs(ln[2] - g0["hi"])) <= _SPINE_END_PT and ln[1] - ln[0] >= _OWN_LINE_TICKS * g0["len"]]
    owner = [[i for i, ln in enumerate(lines) if ln[0] < t < ln[1]] for t in sub]
    return all(len(o) == 1 for o in owner) and len({o[0] for o in owner}) == len(sub)


_BARS_LINE_MIN = 3        # pdf-stress seed 21, fa3ad4739db9: three ticks or more (3)
_BARS_LINE_EVEN = 0.02    # evenly spaced within 2% (0)
_BARS_NAME_EMS = 0.3      # (each name's middle within 0.3 of its size of the tick, under it within one: 0.0, 0.5)
_BARS_LINE_PT = 0.5       # each bar's end at the ticks' end within 0.5 pt (0)


def _bars_line(g: TickGroup, orient: Orient, page: Page) -> Line | None:
    """The line along which a row of ticks with no axis line stands when
    each is the middle of a filled bar that starts there: the categories of
    a chart of level bars either way from 0, no line drawn at 0 (Asymptote's:
    pdf-stress seed 21's fa3ad4739db9)."""
    pos = g["pos"]
    if len(pos) < _BARS_LINE_MIN:
        return None
    step = (pos[-1] - pos[0]) / (len(pos) - 1)
    if any(abs(b - a - step) > _BARS_LINE_EVEN * step for a, b in zip(pos, pos[1:])):
        return None
    k = 1 if orient == "y" else 0           # along the ticks' row
    bars = filled_boxes(page)
    for end in (g["hi"], g["lo"]):
        at = [r for r in bars if min(abs(r[1 - k] - end), abs(r[3 - k] - end)) <= _BARS_LINE_PT and
              r[3 - k] - r[1 - k] > g["len"] and r[k + 2] - r[k] <= step]
        # (bars either way: on one side alone the line is a plot's side -
        # Strategies_of_Deception_UnderLies-016's facets)
        # (or a name under each bar's tick: a chart of grid lines only -
        # pdf-stress seed 18's 664a60598a97)
        if all(any(abs((r[k] + r[k + 2]) / 2 - t) <= _BARS_LINE_PT for r in at) for t in pos) and (
                orient == "y" and {(r[1 - k] + r[3 - k]) / 2 > end for r in at} == {True, False} or
                orient == "x" and end == g["hi"] and all(any(
                    abs(t.center[0] - p) <= _BARS_NAME_EMS * t.size and 0 <= g["lo"] - t.bbox[3] <= t.size
                    for t in page.text_facts.nominal_texts if t.value is None and not t.rotated) for p in pos)):
            return Line(pos[0] - step / 2, pos[-1] + step / 2, end)
    return None


_SPINE_END_PT = 0.5   # pdf-stress seed 13, cbfaa62c9902: ticks ending at an axis line's far end within 0.5 pt (0.0)

_SPINE_TICKS = 3.0    # strokes up to three times as long as these ticks
_FOOT_GAP_FRAC = 0.5  # pdf-stress seed 13, cbfaa62c9902: a tick under half a step above the foot (0.07)


def _spines_across(rest: list[float], g0: TickGroup, spines: SortedIndex[Line], perp: SortedIndex[Line],
                   ticks: Sequence[Line], page: Page, orient: Orient) -> list[Line]:
    """Where ticks on no line of their own stand at the far end of an open
    frame - pgfplots' axis lines left and bottom with the y ticks and
    labels at the right (pdf-stress seed 13, cbfaa62c9902, a grid of 24):
    the frames' own sides, moved to the ticks, one for each panel.  A
    perpendicular axis line ends at the ticks' outer ends and starts at the
    foot of a line that the ticks lie along, itself bare of ticks (a frame
    has them on both sides); [] unless such lines hold every tick, two or
    more each."""
    def build() -> dict[int, list[tuple[float, float, float]]]:
        ends: dict[int, list[tuple[float, float, float]]] = {}
        for ln in perp.items:
            for near, far in ((ln[0], ln[1]), (ln[1], ln[0])):
                for r in {round(near - _SPINE_END_PT), round(near + _SPINE_END_PT)}:
                    ends.setdefault(r, []).append((near, far, ln[2]))
        return ends
    ends = page.index.get("ends of lines across " + orient, perp.items, build)
    short = page.index.get("ticks by place " + orient, ticks, lambda: SortedIndex(ticks, key=lambda ln: ln[2]))
    out: list[Line] = []
    left = sorted(set(rest))
    for end in (g0["hi"], g0["lo"]):
        there: list[Line] | None = None
        for near, far, at in ends.get(round(end), ()):
            if abs(near - end) > _SPINE_END_PT or (far < near) != (end == g0["hi"]) or len(left) < 2:
                continue
            # (a side of the frame there already: histogram.pdf's sixteen small
            # frames, their own sides passing for ticks)
            if there is None:
                there = [ln for ln in spines.between(end - _SPINE_END_PT, end + _SPINE_END_PT) if ln[1] - ln[0] >= FRAME_MIN_PT]
            if any(ln[0] - _SPINE_END_PT <= at <= ln[1] + _SPINE_END_PT for ln in there):
                continue
            for lo, hi, pos in spines.between(far - _SPINE_END_PT, far + _SPINE_END_PT):
                if hi - lo < FRAME_MIN_PT or min(abs(at - lo), abs(at - hi)) > _SPINE_END_PT:
                    continue
                i, j = bisect.bisect_left(left, lo - _SPINE_END_PT), bisect.bisect_right(left, hi + _SPINE_END_PT)
                if j - i >= 2 and sum(
                        1 for ln in short.between(lo + _SPINE_END_PT, hi - _SPINE_END_PT) if ln[1] - ln[0] < g0["len"] * _SPINE_TICKS and
                        min(abs(ln[0] - pos), abs(ln[1] - pos)) <= _SPINE_END_PT) < 2:
                    del left[i:j]
                    out.append(Line(lo, hi, end))
    return out if not left else []


def _grid_end_tol(line: Line) -> float:
    return tolerance(GRID_TOL_PT, LINE_TOL_FRAC, line[1] - line[0])


def _at_grid_end(line: Line, g0: TickGroup) -> bool:
    """Does the line stand at an end of the grid lines, not across them?"""
    return min(abs(line[2] - g0["lo"]), abs(line[2] - g0["hi"])) <= _grid_end_tol(line)


class _TickAxes:
    """The search for the axes of one direction (`orient`): its tick marks
    or grid lines against the lines they may touch."""

    def __init__(self, s: AxisSearch, orient: Orient) -> None:
        self.s, self.orient, self.page = s, orient, s.page
        self.texts, self.numeric, self.axes, self.debug = s.texts, s.numeric, s.axes, s.debug
        # (horizontal ticks -> y axis, its lines vertical; vertical ticks -> x)
        up = orient == "y"
        self.ticksegs, lines = (s.hs_open, s.vs_lines) if up else (s.vs_open, s.hs_lines)
        self.along = s.vs_all if up else s.hs_all
        # (lines sorted by position, so that each tick group visits only
        # those within its reach: ArianeWuerbach-Phd-219's 19 trace plots,
        # thousands of short strokes, gave 21 000 groups x thousands of
        # lines - 57 s)
        self.filed = SortedIndex(lines, key=lambda ln: ln[2])
        self.along_filed = SortedIndex(self.along, key=lambda ln: ln[2])
        self.perp_all = SortedIndex(s.hs_dark if up else s.vs_dark, key=lambda ln: ln[2])

    def _say(self, at: Sequence[float], what: str, which: str = "ticks") -> None:
        if self.debug:
            print(f"[debug] {self.orient}-axis candidate: {which} at {[f'{t:.2f}' for t in at]} are {what}", file=sys.stderr)

    def run(self) -> None:
        paths, page = self.s.paths, self.page
        key_boxes = _KeyBoxes(page.index.get("small filled boxes", paths, lambda: small_filled_boxes(paths)))
        for g0 in tick_groups(self.ticksegs):
            if not g0["grid"] and (crossed := crossed_samples(g0["pos"], g0["lo"], g0["hi"], self.along_filed)):
                self._say(crossed, "a legend's line samples (a plus on each)")
                g0["pos"] = [t for t in g0["pos"] if t not in crossed]
                if len(g0["pos"]) < 2:
                    continue
            if _key_medians(g0, self.orient, key_boxes):
                self._say(g0["pos"], "legend keys' medians")
            elif _key_edges(g0, self.orient, key_boxes):
                self._say(g0["pos"], "legend keys' edges")
            elif _legend_samples(g0, "h" if self.orient == "y" else "v", page):
                self._say(g0["pos"], "a legend's line samples (coloured)")
            else:
                chosen = self._sets(g0)
                for sub, line in chosen:
                    if line is None and _one_per_line(sub, self.orient, g0, page):
                        continue
                    if g0["grid"]:
                        got = self._grid_line(g0, sub, line, len(chosen) == 1)
                        if got is not None:
                            self._read(g0, sub, got)
                    elif line is not None and _table_row(g0, self.orient, sub, line, self.filed, self.texts):
                        self._say(sub, "the cell borders of a ruled table")
                    else:
                        self._read(g0, sub, line)

    def _sets(self, g0: TickGroup) -> list[tuple[list[float], Line | None]]:
        """A group of ticks split by the axis lines they touch: each set
        with its line, or None."""
        L = g0["len"]
        tol = max(GRID_TOL_PT, _GRID_TOL_TICKS * L) if g0["grid"] else max(GROUP_TOL_PT, GROUP_TOL_TICKS * L)
        # a group of identical ticks may belong to several axes (side by
        # side panels): split it by the axis lines the ticks touch
        subgroups: list[tuple[float, list[float], Line]] = []
        covered: set[float] = set()
        # (an axis line within a line width of the ticks' ends: SPSS
        # stops its ticks 0.56 pt short of the axis line, a line width -
        # UCL_PhD_LusineTarkhanyan_2015-162's ticks 1.6 pt long)
        across = tol if g0["grid"] else max(tol, _TICK_LINE_GAP_PT)
        for lo, hi, pos in self.filed.between(g0["lo"] - across, g0["hi"] + across):
            if hi - lo < (_GRID_LINE_MIN_TICKS * L if g0["grid"] else _AXIS_LINE_MIN_TICKS * L) and \
                    not (g0["grid"] and _frame_side(Line(lo, hi, pos), g0, tol)):
                continue
            sub = [t for t in g0["pos"] if lo - tol <= t <= hi + tol]
            if sub and _text_between(self.texts, self.orient, pos, g0, sub):
                continue
            if not g0["grid"] and _hung_from_grid(self.axes, self.orient, Line(lo, hi, pos), g0):
                continue
            if len(sub) >= 2 and (hi - lo) >= _SUBLINE_MIN_FRAC * (sub[-1] - sub[0]):
                d = min(abs(pos - g0["lo"]), abs(pos - g0["hi"]))
                subgroups.append((d, sub, Line(lo, hi, pos)))
        # keep the closest line for each set of ticks
        # (grid lines run between two frame lines: the axis is normally
        # the bottom / left one)
        subgroups.sort(key=lambda s: (s[0] if s[0] > 1.0 else 0.0, -len(s[1]), s[2][2])
                       if g0["grid"] else (s[0],))
        chosen: list[tuple[list[float], Line | None]] = []
        for _d, sub, line in subgroups:
            if covered.issuperset(sub):
                continue
            covered.update(sub)
            chosen.append((sub, line))
        rest = [t for t in g0["pos"] if t not in covered]
        if len(rest) >= 2:
            spines = [] if g0["grid"] else _spines_across(rest, g0, self.filed, self.perp_all, self.ticksegs, self.page, self.orient)
            for ln in spines:
                on = [t for t in rest if ln[0] - _SPINE_END_PT <= t <= ln[1] + _SPINE_END_PT]
                # (the other axis line's end at the foot is no tick,
                # where one stands just above it)
                if len(on) > 2 and abs(on[0] - ln[0]) <= TICK_SAME_PT and \
                        on[1] - on[0] < _FOOT_GAP_FRAC * (on[2] - on[1]):
                    del on[0]
                chosen.append((on, ln))
            if not spines:
                chosen.append((rest, None))
        # grid lines: a piece cut off by a line across them (no axis
        # line: below) whose ticks all lie in another piece cut off by a
        # line is no set of its own - the vertical edges of 3485513-020's
        # bars cut its grid of 0 ... 1.5: the tallest bar's edge spans
        # the whole grid, a lower one only 0, 0.5, which took the axis.
        # (Side-by-side panels' pieces lie within the leftover set, which
        # has no line, and stay.)
        if g0["grid"]:
            chosen = [(sub, line) for sub, line in chosen
                      if not ((line is None or not _at_grid_end(line, g0)) and
                              any(set(sub) < set(o) and ol is not None for o, ol in chosen))]
        return chosen

    def _grid_line(self, g0: TickGroup, sub: list[float], line: Line | None, lone: bool) -> Line | None:
        """The axis line of a set of grid lines (`lone`: the only set), or
        None when there is nothing more to read there."""
        if _axis_lines(self.axes, self.orient, g0, sub, self.page):
            self._say(sub, "the lines of labelled axes across", "grid lines")
            return None
        if line is not None and not _at_grid_end(line, g0):
            line = None    # a grid line across them, not an axis line
            # (the only line, a bar's side: the whole grid is the axis's -
            # 3674805.3686691-005's tallest bar, 51, stops short of the grid
            # line at 60, which was left out with its label)
            if lone:
                sub = list(g0["pos"])
        if line is None:
            # no axis line at all (ggplot2's theme_minimal: only
            # grid lines, major and minor): the grid's own low
            # end is the edge of the panel the labels stand by
            line = Line(sub[0], sub[-1], g0["lo"])
            if _one_per_panel(sub, self.orient, g0, self.page):
                return None
            if any(a["orient"] == self.orient and abs(a["pos"] - line[2]) <= 1.0 and
                   a["lo"] < line[1] and line[0] < a["hi"] for a in self.axes):
                return None
            # (the grid ends of charts one above another, no
            # axis lines: one axis per chart - electronics-11-
            # 03827-016's four Excel charts in a column)
            if _panel_gap(sub) and _split_even_runs(
                    {**g0, "pos": sub, "implicit": True}, self.orient, line, self.numeric, self.axes, self.debug,
                    self.along, page=self.page, runs=_gap_runs(sub)):
                return None
            axes_from_group({**g0, "pos": sub, "implicit": True}, self.orient, line,
                            self.numeric, self.axes, self.debug, page=self.page)
            return None
        if any(a["has_line"] for a in axes_on(self.axes, self.orient, line, _grid_end_tol(line))):
            return None        # this axis already has real ticks
        return line

    def _read(self, g0: TickGroup, sub: list[float], line: Line | None) -> None:
        """Read a set of ticks on its line (or on none) as an axis, or as
        the axes of several panels that share the line."""
        g = g0.copy()
        g["pos"] = sub
        if not g0["grid"] and _split_even_runs(g, self.orient, line, self.numeric, self.axes, self.debug,
                                               self.along, page=self.page):
            return
        n0 = len(self.axes)
        made = axes_from_group(g, self.orient, line, self.numeric, self.axes, self.debug, page=self.page)
        weak = not any(a["map"].get("n", 0) >= _MIRROR_MIN and not scattered_ticks(a) and
                       not is_nominal(a) for a in self.axes[n0:])
        if line is None and not made and not g0["grid"] and \
                (at := _bars_line(g, self.orient, self.page)) is not None:
            axes_from_group({**g, "extended": True}, self.orient, at, [], self.axes, self.debug, page=self.page)
            for ax in self.axes[n0:] if self.orient == "x" else []:
                ax["bars_foot"] = True
        if weak and line is not None:
            made = _reread(g, self.orient, line, self.numeric, self.axes, n0, self.debug, self.page) or made
        if line is None:
            return
        # (an axis made nominal from numeric labels may be panels
        # stacked on one line, each with its own scale - the labels
        # stepping back at each border: 2355585.2355594-006's four
        # log panels): try the split below as well
        nominal_made = made and len(self.axes) > n0 and \
            all(is_nominal(a) for a in self.axes[n0:])
        if made and not nominal_made:
            return
        self._split_at_borders(g0, sub, line, n0, nominal_made)

    def _split_at_borders(self, g0: TickGroup, sub: list[float], line: Line, n0: int, nominal_made: bool) -> None:
        """One long frame line shared by a column (row) of panels, as in
        lattice / facet plots: split it at the panel borders (perpendicular
        frame lines meeting it away from any tick).  `n0`: the axes before
        the line was read; `nominal_made`: it was read as one of names."""
        lo, hi, pos = line
        tol3 = max(GRID_TOL_PT, GROUP_TOL_TICKS * g0["len"])
        perp = self.perp_all.between(lo + tol3, hi - tol3, lo_open=True, hi_open=True)
        meet = [Line(plo, phi, pp) for plo, phi, pp in perp
                if lo + tol3 < pp < hi - tol3 and plo - tol3 <= pos <= phi + tol3
                and far_from_all(pp, sub, PANEL_BORDER_TICKS)]
        at_ticks = not meet and not g0["grid"]
        if at_ticks:
            meet = _borders_at_ticks(perp, self.numeric, self.orient, pos, tol3)
        longest = max((phi - plo for plo, phi, pp in meet), default=0)
        # panel borders run across the whole grid; grid lines
        # inside a panel are short
        cuts = sorted({round(pp, 3) for plo, phi, pp in meet
                          if phi - plo >= BORDER_LONGEST_FRAC * longest})
        if not cuts:
            return
        edges = [lo, *cuts, hi]
        trial = list(self.axes[:n0]) if nominal_made or at_ticks else self.axes
        for a, b in zip(edges, edges[1:]):
            part = [t for t in sub if a - PANEL_BORDER_TICKS <= t <= b + PANEL_BORDER_TICKS]
            if len(part) >= 2 and b - a > _AXIS_LINE_MIN_TICKS * g0["len"]:
                # (no line-end ticks: the pieces end at the cuts)
                axes_from_group({**g0, "pos": part, "extended": True}, self.orient, Line(a, b, pos),
                                self.numeric, trial, self.debug, page=self.page)
        if nominal_made or at_ticks:
            new = trial[n0:]
            if sum(1 for a in new if not is_nominal(a)) >= 2 and _steps_back(new):
                self.axes[:] = trial


def detect_tick_axes(s: AxisSearch) -> None:
    """Groups of tick marks (or grid lines) touching an axis line, split by
    the lines they touch and at panel borders along a shared line."""
    for orient in ("y", "x"):
        _TickAxes(s, orient).run()


_AT_LABEL_PT = 0.5  # a border at a tick: no label within 0.5 pt of it (460-310: 11.7 pt)


def _borders_at_ticks(perp: Sequence[Line], numeric: list[Text], orient: Orient, pos: float, tol: Pt) -> list[Line]:
    """The dark lines across a row of ticks, starting from it, that stand
    at ticks with no number by them: the borders of panels whose scale has
    a tick at either end, left unlabelled (460-310: R's lattice of five
    columns, a tick each at 0, 1, 2, 3, 4 and the numbers 1, 2, 3 under
    every other column)."""
    k = 0 if orient == "x" else 1
    named = []
    for t in numeric:
        c, b = t.center, t.bbox
        if min(abs(b[1 - k] - pos), abs(b[3 - k] - pos)) <= _RUN_LABEL_EMS * t.size:
            named.append(c[k])
    return [ln for ln in perp if ln[0] - tol <= pos <= ln[1] + tol and far_from_all(ln[2], named, _AT_LABEL_PT)]


def _steps_back(parts: list[Axis]) -> bool:
    """Do the numbers of an axis cut at panel borders step back at every
    cut (each piece's first label below the last one before it), as panels'
    own scales do (2355585.2355594-006's four log panels)?  Release names
    3.0 ... 3.7, 3.8/4.2, 4.3 ... 4.8, 4.9, 4.10 cut by dashed lines across
    the plot run on: one category axis (ISCME2019Zeinab-007's figure 6)."""
    vals = [[float(v) for (_p, v), _tx in sorted(a["labels"], key=lambda lab: lab[0][0])]
            for a in parts if not is_nominal(a)]
    vals = [v for v in vals if v]
    # (or run the other way: Derex_etal_NatHumBeh_2019-004's 12 to 1, then 1 to 12)
    return all(b[0] < a[-1] or (a[-1] - a[0]) * (b[-1] - b[0]) < 0 for a, b in zip(vals, vals[1:]))
