"""Axes from tick marks: groups of short parallel strokes of one length (or
grid lines) touching an axis line, split by the lines they touch, at
runs of even spacing and at panel borders.
"""

from __future__ import annotations

import bisect
import math
import sys
from collections.abc import Sequence
from typing import TYPE_CHECKING, Callable

from ..geometry import median, tolerance
from ..model import Axis, Box, Line, Text, TickGroup, is_nominal
from ..parts import parts_of
from ..rules import PlugPoint, Step
from ..spatial import PointGrid, SortedIndex
from .build import (
    BORDER_LONGEST_FRAC,
    GRID_TOL_PT,
    GROUP_TOL_PT,
    GROUP_TOL_TICKS,
    LINE_TOL_FRAC,
    PANEL_BORDER_TICKS,
    RUN_MIN_TICKS,
    TICK_SAME_PT,
    axes_from_group,
    axes_on,
    far_from_all,
    small_filled_boxes,
)
from .checks import scattered_ticks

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
    buckets = {}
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


def _split_even_runs(g: TickGroup, orient: str, line: Line | None, numeric: list[Text], axes: list[Axis], debug: bool, segs: Sequence[Line] = (), *, page: Page,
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
    whole = []
    nb = len(page.axis_facts.bare_axes)
    axes_from_group({**g}, orient, line, numeric, whole, False, page=page)
    del page.axis_facts.bare_axes[nb:]
    n_whole = whole[-1]["map"].get("n", 0) if whole and not is_nominal(whole[-1]) else 0
    trial = []
    for r in runs:
        nb = len(page.axis_facts.bare_axes)
        before = len(trial)
        axes_from_group({**g, "pos": r}, orient, _clip_line(line, runs, r, segs), numeric, trial, False, page=page)
        del page.axis_facts.bare_axes[nb:]
        if len(trial) != before + 1 or is_nominal(trial[-1]) or \
                trial[-1]["map"].get("n", 0) < min(RUN_MIN_TICKS, len(r)):
            return False
        # (a run's scale explains every label of the run: 2021-GPCE_Gabriela-
        # 010's commit numbers 591, 1147, 2487 ... at even spacing - category
        # names - fell into runs of 591, 1147 and 2487 ... 4921, the second
        # "linear" through three of its four labels)
        if trial[-1]["map"].get("n", 0) < len(trial[-1].get("labels") or ()):
            return False
    # (the whole row may fit the labels of one of its panels: the runs
    # must explain more labels)
    if sum(a["map"]["n"] for a in trial) < n_whole + 2:
        return False
    for r in runs:
        axes_from_group({**g, "pos": r}, orient, _clip_line(line, runs, r, segs), numeric, axes, debug, page=page)
    return True


_CLIP_TOL_PT = 0.5  # ticks on a line's run: within 0.5 pt


def _clip_line(line: Line | None, runs: list[list[float]], run: list[float], segs: Sequence[Line] = ()) -> Line | None:
    """The part of an axis line (lo, hi, pos) shared by runs of ticks that
    belongs to `run`: the piece of the line (unmerged `segs`, such as the
    edge of a panel's background) its ticks lie along; failing that, half a
    tick spacing beyond its ticks (no further than
    midway to the neighbouring run), and the line's own end beyond an outer
    run (None stays None)."""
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
    h = 0.5 * (run[1] - run[0])
    a = max((runs[k - 1][-1] + run[0]) / 2, run[0] - h) if k > 0 else lo
    b = min((run[-1] + runs[k + 1][0]) / 2, run[-1] + h) if k + 1 < len(runs) else hi
    return Line(max(lo, a), min(hi, b), pos)


_KEY_CELL_PT = 21.0  # key boxes filed in cells just over their largest size


class _KeyBoxes:
    """Small filled boxes (build.small_filled_boxes: 1 to 20 pt each way) filed by their
    low corner in a PointGrid of 21 pt cells, for the boxes that may hold a
    tick: its position more than 0.8 pt inside across, the tick group's
    span within them along (0.3 pt to spare).  Such a box's low corner lies
    within one cell of (the group's low end, the tick)."""

    def __init__(self, boxes: list[Box]) -> None:
        self.grid = PointGrid(_KEY_CELL_PT)
        for b in boxes:
            self.grid.add(b, b[0], b[1])

    def across(self, orient: str, lo: float, hi: float, t0: float, t1: float) -> list[Box]:
        """The boxes whose low corner lies within a cell before the group's
        low end along (lo) and within a cell before its ticks' range across
        (t0 .. t1): every box that may hold one of its ticks.  The boxes'
        sides along are (a, c) across the strokes and (lo, hi) along them."""
        c = _KEY_CELL_PT
        u0, u1 = lo - c, lo + c           # (the group's low end: within a cell, as near() looked)
        v0, v1 = t0 - c, t1 + c
        out = []
        cells = self.grid.cells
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


def _key_medians(g0: TickGroup, orient: str, boxes: _KeyBoxes) -> bool:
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


_SAMPLES_MIN = 3      # a legend's line samples: 3 or more
_SAMPLE_COLOUR = 0.2  # each clearly coloured (channels differ by over 0.2)


def _legend_samples(g0: TickGroup, k: str, page: Page) -> bool:
    """Whether a group of 'ticks' is the line samples of a legend (the
    densities of 2204.07073-010's inset, one line per year): each in a
    colour, three or more colours, none of them grey or black (tick marks
    are drawn in the axis colour; a coloured axis has one colour)."""
    cols: set[tuple[float, ...] | None] = set()
    for t in g0["pos"]:
        cols |= page.axis_facts.tick_colours[k].get(round(t, 1), set())
    if len(cols) < _SAMPLES_MIN or None in cols:
        return False
    return all(c is not None and max(c) - min(c) > _SAMPLE_COLOUR for c in cols)


_GRID_TOL_TICKS = 0.002     # a grid group's line: 0.002 tick lengths
_GRID_LINE_MIN_TICKS = 0.3  # a grid group's line runs at least 0.3 tick lengths
_TICK_LINE_GAP_PT = 0.6     # ticks up to 0.6 pt short of their axis line (UCL_PhD_LusineTarkhanyan_2015-162: 0.56)
_AXIS_LINE_MIN_TICKS = 3     # an axis line runs at least 3 tick lengths
_SUBLINE_MIN_FRAC = 0.5      # a line covers half its ticks' spread or more
_STANDOFF_PT = 1.0  # ticks standing off their line by over 1 pt
_LONG_TICK_FRAC = 0.1  # "ticks" over a tenth of the axis across long, on its grid line, are no ticks


def _hung_from_grid(axes: list[Axis], orient: str, line: Line, g0: TickGroup) -> bool:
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
        ticks = a.get("tick_pos", ())
        if a["lo"] + 1.0 < pos < a["hi"] - 1.0 and L > _LONG_TICK_FRAC * (a["hi"] - a["lo"]) and \
                any(abs(t - pos) <= 1.0 for t in ticks) and \
                not all(any(abs(t - e) <= 1.0 for t in ticks) for e in (g0["lo"], g0["hi"])):
            return True
    return False


def _text_between(texts: list[Text], orient: str, pos: float, g0: TickGroup, sub: list[float]) -> bool:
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
        c = t.get("center")
        if c and a < c[k] < b and lo <= c[1 - k] <= hi and (t.get("text") or "").strip():
            return True
    return False


_TABLE_RULE_PT = 1.0   # a table's cell borders run from rule to rule, within 1 pt (2604.07769v1-006)
_TABLE_CELLS_FULL = 0.75  # with text in 3 quarters of its cells (fmcad-2016-proceedings-140)
_TABLE_CELL_IN = 0.1   # (its middle a tenth of the cell or more inside its borders)


def _table_row(g0: TickGroup, orient: str, sub: list[float], line: Line, filed: SortedIndex[Line], texts: list[Text]) -> bool:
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
    centres = [c[1 - k] for t in texts if (c := t.get("center")) and (t.get("text") or "").strip()
               and a < c[k] < b]
    cells = list(zip(sub, sub[1:]))
    full = sum(1 for lo_, hi_ in cells
               if any(lo_ + _TABLE_CELL_IN * (hi_ - lo_) < c < hi_ - _TABLE_CELL_IN * (hi_ - lo_) for c in centres))
    return bool(cells) and full >= _TABLE_CELLS_FULL * len(cells)


MIRROR_MIN = 3   # a group read again with no axis of 3 labels fitted; 3 mirrored ticks, 3 others (RAPL_in_Action_Experiences-013)


# other readings of the tick places of a group on a line, tried when the
# group makes no numeric axis with three labels fitted and evenly spaced
# ticks: run(group, orient, line, axes found before) -> the tick places to
# read instead, or None (gnuplot's mirrored ticks: producers/habits/gnuplot.py)
TICK_REREADS: PlugPoint[Step[Callable[[TickGroup, str, Line, list[Axis]], list[float] | None]]] = \
    PlugPoint("TICK_REREADS")


def _reread(g: TickGroup, orient: str, line: Line, numeric: list[Text], axes: list[Axis], n0: int, debug: bool,
            page: Page) -> bool:
    """Group g read again by the first of TICK_REREADS whose tick places
    make an axis with three labels fitted (not nominal): the axes made
    from g (those after the first n0) replaced by it.  Whether one did."""
    for reread in TICK_REREADS:
        again = reread.run(g, orient, line, axes[:n0])
        if again is None:
            continue
        trial = axes[:n0]
        if axes_from_group({**g, "pos": again}, orient, line, numeric, trial, debug, page=page) and \
                any(a["map"].get("n", 0) >= MIRROR_MIN and a["map"].get("kind") != "nominal" for a in trial[n0:]):
            axes[:] = trial
            return True
    return False


_AXIS_LINE_END_PT = 1.0  # a labelled axis's line: its ends within 1 pt of the "grid line"'s


def _axis_lines(axes: list[Axis], orient: str, g0: TickGroup, sub: list[float], page: Page) -> bool:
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
    other = [a for a in axes if a["orient"] != orient and a.get("labels") and
             abs(a["lo"] - g0["lo"]) <= t and abs(a["hi"] - g0["hi"]) <= t]
    if not any(abs(a["pos"] - q) <= t for a in other for q in sub):
        return False              # (no labelled axis among them: no frames sought)
    frames = [r["box"] for r in parts_of(page).rects
              if r["filled"] and abs(r["box"][1 - k] - g0["lo"]) <= t and abs(r["box"][3 - k] - g0["hi"]) <= t]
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


def _frame_side(line: Line, g0: TickGroup, tol: float) -> bool:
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


def detect_tick_axes(s: AxisSearch) -> None:
    """Groups of tick marks (or grid lines) touching an axis line, split by
    the lines they touch and at panel borders along a shared line."""
    paths, texts, debug, page = s.paths, s.texts, s.debug, s.page
    hs_open, vs_open, hs_all, vs_all = s.hs_open, s.vs_open, s.hs_all, s.vs_all
    hs_lines, vs_lines, hs_dark, vs_dark = s.hs_lines, s.vs_lines, s.hs_dark, s.vs_dark
    numeric = s.numeric
    axes = s.axes
    key_boxes = _KeyBoxes(page.index.get("small filled boxes", paths, lambda: small_filled_boxes(paths)))
    # horizontal ticks -> y axis (lines are vertical), vertical ticks -> x axis
    for orient, ticksegs, lines in (("y", hs_open, vs_lines), ("x", vs_open, hs_lines)):
        # (lines sorted by position, so that each tick group visits only
        # those within its reach: ArianeWuerbach-Phd-219's 19 trace plots,
        # thousands of short strokes, gave 21 000 groups x thousands of
        # lines - 57 s)
        filed = SortedIndex(lines, key=lambda ln: ln[2])
        perp_all = SortedIndex(hs_dark if orient == "y" else vs_dark, key=lambda ln: ln[2])
        for g0 in tick_groups(ticksegs):
            if _key_medians(g0, orient, key_boxes):
                if debug:
                    print("[debug] {}-axis candidate: ticks at {} are legend keys' medians".format(orient, [f"{t:.2f}" for t in g0["pos"]]), file=sys.stderr)
                continue
            if _legend_samples(g0, "h" if orient == "y" else "v", page):
                if debug:
                    print("[debug] {}-axis candidate: ticks at {} are a legend's line samples (coloured)".format(orient, [f"{t:.2f}" for t in g0["pos"]]), file=sys.stderr)
                continue
            line: Line | None                # (each set's axis line, or none)
            L = g0["len"]
            tol = max(GROUP_TOL_PT, GROUP_TOL_TICKS * L)
            # a group of identical ticks may belong to several axes (side by
            # side panels): split it by the axis lines the ticks touch
            subgroups = []
            covered = set()
            if g0["grid"]:
                tol = max(GRID_TOL_PT, _GRID_TOL_TICKS * L)
            # (an axis line within a line width of the ticks' ends: SPSS
            # stops its ticks 0.56 pt short of the axis line, a line width -
            # UCL_PhD_LusineTarkhanyan_2015-162's ticks 1.6 pt long)
            across = tol if g0["grid"] else max(tol, _TICK_LINE_GAP_PT)
            for lo, hi, pos in filed.between(g0["lo"] - across, g0["hi"] + across):
                if hi - lo < (_GRID_LINE_MIN_TICKS * L if g0["grid"] else _AXIS_LINE_MIN_TICKS * L) and \
                        not (g0["grid"] and _frame_side(Line(lo, hi, pos), g0, tol)):
                    continue
                sub = [t for t in g0["pos"] if lo - tol <= t <= hi + tol]
                if sub and _text_between(texts, orient, pos, g0, sub):
                    continue
                if not g0["grid"] and _hung_from_grid(axes, orient, Line(lo, hi, pos), g0):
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
                chosen.append((rest, None))
            # grid lines: a piece cut off by a line across them (no axis
            # line: below) whose ticks all lie in another piece cut off by a
            # line is no set of its own - the vertical edges of 3485513-020's
            # bars cut its grid of 0 ... 1.5: the tallest bar's edge spans
            # the whole grid, a lower one only 0, 0.5, which took the axis.
            # (Side-by-side panels' pieces lie within the leftover set, which
            # has no line, and stay.)
            if g0["grid"]:
                def crossing(line: Line | None, glo: float = g0["lo"], ghi: float = g0["hi"]) -> bool:
                    if line is None:
                        return True
                    lo, hi, pos = line
                    tol2 = tolerance(GRID_TOL_PT, LINE_TOL_FRAC, (hi - lo))
                    return not (abs(pos - glo) <= tol2 or abs(pos - ghi) <= tol2)
                chosen = [(sub, line) for sub, line in chosen
                          if not (crossing(line) and any(set(sub) < set(o) and ol is not None
                                                         for o, ol in chosen))]
            for sub, line in chosen:
                if g0["grid"] and _axis_lines(axes, orient, g0, sub, page):
                    if debug:
                        print("[debug] {}-axis candidate: grid lines at {} are the lines of labelled axes across".format(orient, [f"{t:.2f}" for t in sub]), file=sys.stderr)
                    continue
                if g0["grid"]:
                    if line is not None:
                        lo, hi, pos = line
                        tol2 = tolerance(GRID_TOL_PT, LINE_TOL_FRAC, (hi - lo))
                        if not (abs(pos - g0["lo"]) <= tol2 or abs(pos - g0["hi"]) <= tol2):
                            line = None    # a grid line across them, not an axis line
                            # (the only line, a bar's side: the whole grid is
                            # the axis's - 3674805.3686691-005's tallest bar,
                            # 51, stops short of the grid line at 60, which
                            # was left out with its label)
                            if len(chosen) == 1:
                                sub = list(g0["pos"])
                    if line is None:
                        # no axis line at all (ggplot2's theme_minimal: only
                        # grid lines, major and minor): the grid's own low
                        # end is the edge of the panel the labels stand by
                        line = Line(sub[0], sub[-1], g0["lo"])
                        if any(a["orient"] == orient and abs(a["pos"] - line[2]) <= 1.0 and
                               a["lo"] < line[1] and line[0] < a["hi"] for a in axes):
                            continue
                        # (the grid ends of charts one above another, no
                        # axis lines: one axis per chart - electronics-11-
                        # 03827-016's four Excel charts in a column)
                        if _panel_gap(sub) and _split_even_runs(
                                {**g0, "pos": sub, "implicit": True}, orient, line, numeric, axes, debug,
                                vs_all if orient == "y" else hs_all, page=page, runs=_gap_runs(sub)):
                            continue
                        axes_from_group({**g0, "pos": sub, "implicit": True}, orient, line,
                                        numeric, axes, debug, page=page)
                        continue
                    lo, hi, pos = line
                    tol2 = tolerance(GRID_TOL_PT, LINE_TOL_FRAC, (hi - lo))
                    if any(a["has_line"] for a in axes_on(axes, orient, line, tol2)):
                        continue           # this axis already has real ticks
                if not g0["grid"] and line is not None and _table_row(g0, orient, sub, line, filed, texts):
                    if debug:
                        print("[debug] {}-axis candidate: ticks at {} are the cell borders of a ruled table".format(
                            orient, [f"{t:.2f}" for t in sub]), file=sys.stderr)
                    continue
                g = g0.copy()
                g["pos"] = sub
                if not g0["grid"] and _split_even_runs(g, orient, line, numeric, axes, debug,
                                                       vs_all if orient == "y" else hs_all, page=page):
                    continue
                n0 = len(axes)
                made = axes_from_group(g, orient, line, numeric, axes, debug, page=page)
                weak = not any((a.get("map") or {}).get("n", 0) >= MIRROR_MIN and not scattered_ticks(a) and
                               a["map"].get("kind") != "nominal" for a in axes[n0:])
                if weak and line is not None:
                    made = _reread(g, orient, line, numeric, axes, n0, debug, page) or made
                if line is None:
                    continue
                # (an axis made nominal from numeric labels may be panels
                # stacked on one line, each with its own scale - the labels
                # stepping back at each border: 2355585.2355594-006's four
                # log panels): try the split below as well
                nominal_made = made and len(axes) > n0 and \
                    all(is_nominal(a) for a in axes[n0:])
                if made and not nominal_made:
                    continue
                # one long frame line shared by a column (row) of panels, as
                # in lattice / facet plots: split it at the panel borders
                # (perpendicular frame lines meeting it away from any tick)
                lo, hi, pos = line
                tol3 = max(GRID_TOL_PT, GROUP_TOL_TICKS * L)
                perp = perp_all.between(lo + tol3, hi - tol3, lo_open=True, hi_open=True)
                meet = [(plo, phi, pp) for plo, phi, pp in perp
                        if lo + tol3 < pp < hi - tol3 and plo - tol3 <= pos <= phi + tol3
                        and far_from_all(pp, sub, PANEL_BORDER_TICKS)]
                longest = max((phi - plo for plo, phi, pp in meet), default=0)
                # panel borders run across the whole grid; grid lines
                # inside a panel are short
                cuts = sorted({round(pp, 3) for plo, phi, pp in meet
                                  if phi - plo >= BORDER_LONGEST_FRAC * longest})
                if not cuts:
                    continue
                edges = [lo, *cuts, hi]
                trial = list(axes[:n0]) if nominal_made else axes
                for a, b in zip(edges, edges[1:]):
                    part = [t for t in sub if a - PANEL_BORDER_TICKS <= t <= b + PANEL_BORDER_TICKS]
                    if len(part) >= 2 and b - a > _AXIS_LINE_MIN_TICKS * L:
                        # (no line-end ticks: the pieces end at the cuts)
                        axes_from_group({**g0, "pos": part, "extended": True}, orient, Line(a, b, pos),
                                        numeric, trial, debug, page=page)
                if nominal_made:
                    new = trial[n0:]
                    if sum(1 for a in new if not is_nominal(a)) >= 2:
                        axes[:] = trial
