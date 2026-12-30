"""Panels that have not both scales written beside them: small multiples,
labelled along the outer panels only, stacks on one x axis, rows on one y
axis.  One rule finds them all:

  1. a place for a panel is where the column of an x axis meets the row of
     a y axis, no graph there yet (_places);
  2. it holds a panel if the page shows one there, by any of the signs of
     _shown: a frame, a plot box, its own axis lines or ticks, a facet
     strip, a background, grid lines;
  3. the panel is read on the x axis nearest it in its column and the y
     axis nearest it in its row (_closer_axes).

The one kind of panel with no axis in its column, a frame beside a graph,
is _frames_beside.  An axis left over in line with a graph's (in_line_pairs)
is settled before, while axes are still being paired: else it would be
taken for one that crosses another inside a plot.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from typing import TYPE_CHECKING

from ..geometry import (
    as_box,
    height,
    mid_x,
    overlap_area,
    path_bbox,
    rect_area,
    rect_of,
    same_box,
    subpath_bbox,
    tolerance,
    width,
)
from ..model import (
    Axis,
    Box,
    GraphGeometry,
    Line,
    Orient,
    axis_copy,
    is_nominal,
)
from ..outlined_strokes import thin_stroke
from ..panel_grid import (
    borrowed,
    column_of,
    covered_by_half,
    row_of,
    same_stretch,
    shared_panel,
    stretches,
)
from ..parts import parts_of
from ..spatial import PointGrid, SortedIndex
from .common import own_number
from .lookup import order_graphs
from .panels import dark_frame_lines, trim_strips

if TYPE_CHECKING:
    from ..page import Page
    from . import GraphSearch

_LEVEL_PT = 1.0     # sides, lines and ticks at one place, within 1 pt (2020.01.30.927558.full-012, 460-171, matplotlib-pdf-styles page 62)


# ----------------------------------------------- an axis left over, in line

_GAP_FRAC = 0.5       # the next panel within half its axis's length (song2025rigorous-002)
_JOINED_PT = 2.0      # or beginning where the last one ends, within 2 pt (2020.01.30.927558.full-023)


def in_line_pairs(s: GraphSearch) -> None:
    """An axis with a line, left without a graph, in line with an axis of a
    graph and next to it, takes that graph's other axis: stacked panels
    each with a y axis of its own over one x axis (plot d of
    song2025rigorous-002), a row of panels with the y scale at its left
    only (2020.01.30.927558.full-023).  Not one that has a line of its own
    for the other axis (_own_line), nor, over another panel, numbers of its
    own under its foot.  Repeated along the row."""
    for orient, axes, others in (("y", s.ys, s.xs), ("x", s.xs, s.ys)):
        k = 1 if orient == "y" else 0           # an axis's place in its pair
        waiting = [i for i, a in enumerate(axes) if a["has_line"] and (orient == "x" or a["labels"]) and
                   not any(p[k] == i for p in s.pairs)]
        found = True
        while found and waiting:
            found = False
            for i in list(waiting):
                j = _in_line_with(axes[i], axes, others, [(p[k], p[1 - k]) for p in s.pairs], s.page)
                if j is not None:
                    s.pairs.add((j, i) if k else (i, j))
                    waiting.remove(i)
                    found = True


def _in_line_with(a: Axis, axes: list[Axis], others: list[Axis], pairs: Iterable[tuple[int, int]], page: Page) -> int | None:
    """The other axis (its index) of the nearest graph whose axis `a` goes
    on from, or None."""
    span = a["hi"] - a["lo"]
    best: tuple[float, int] | None = None
    for i, j in pairs:
        b, other = axes[i], others[j]
        if abs(b["pos"] - a["pos"]) > max(_LEVEL_PT, _LEVEL_FRAC * span) or \
                a["orient"] == "y" and not other["lo"] - _LEVEL_PT <= a["pos"] <= other["hi"] + _LEVEL_PT:
            continue
        gap = max(b["lo"] - a["hi"], a["lo"] - b["hi"])
        most = _GAP_FRAC * span if a["orient"] == "y" or is_nominal(other) else _JOINED_PT
        if -_JOINED_PT <= gap <= most and (best is None or gap < best[0]):
            best = (gap, j)
    if best is None:
        return None
    other = others[best[1]]
    if a["orient"] == "y" and (_own_line(other, a, page) or other["pos"] < a["lo"] and own_number(other, a["lo"], page)):
        return None
    return best[1]


_LEVEL_FRAC = 0.01     # in line within 1% of its length (song2025rigorous-002)
_OWN_LINE_FRAC = 0.05  # a panel's own x line within 5% of its height of an end
_OWN_LINE_COVER = 0.5  # and half as long as the shared one


def _own_line(xa: Axis, ya: Axis, page: Page) -> bool:
    """Does a level line (of any shade) lie at an end of y axis `ya`, over
    half as long as x axis `xa` and across from it?  Then the panel has an
    x axis (or frame) of its own and borrows no other - unless the line is
    the shared axis's drawn again, unlabelled (2020.01.30.927558.full-012)."""
    tol = _OWN_LINE_FRAC * (ya["hi"] - ya["lo"])
    need = _OWN_LINE_COVER * (xa["hi"] - xa["lo"])
    return any(min(hi, xa["hi"]) - max(lo, xa["lo"]) >= need and min(abs(at - ya["lo"]), abs(at - ya["hi"])) <= tol and
               not _drawn_again(lo, hi, at, xa, page)
               for lo, hi, at in _level_lines(page))


def _level_lines(page: Page) -> list[tuple[float, float, float]]:
    return [*page.axis_facts.dark_lines[0], *page.axis_facts.all_lines[0]]


_AGAIN_TICK_PT = 5.0   # the shared axis drawn again: its left end within a tick's length, 5 pt (0bea66188c4d: 3.5)


def _drawn_again(lo: float, hi: float, at: float, xa: Axis, page: Page) -> bool:
    """Is the level line lo...hi at height `at` the line under x axis `xa`
    drawn again for another panel: the ends of a line at xa's own place
    (one of them run on past the corner by the y axis's tick at its foot:
    pdf-stress seed 18's 0bea66188c4d), and any ticks on it at xa's?  A
    line ticked elsewhere is a scale of its own (mpl-shared-axes)."""
    # (a frame's two corners are no ticks; nor is one tick under each of
    # three panels side by side: 0bea66188c4d)
    rows = [row for b in page.axis_facts.bare_axes if b["orient"] == "x" and abs(b["pos"] - at) <= _LEVEL_PT
            for row in ([t for t in b["tick_pos"] if lo - _LEVEL_PT <= t <= hi + _LEVEL_PT],) if len(row) >= _TICKS_MIN]
    if rows and not any(_ticks_agree(row, xa["tick_pos"]) for row in rows):
        return False
    return any(abs(l2 - lo) <= _AGAIN_TICK_PT and abs(h2 - hi) <= _JOINED_PT and abs(p2 - xa["pos"]) <= _JOINED_PT
               for l2, h2, p2 in _level_lines(page))


_TICKS_MIN = 3     # ticks that repeat a scale's: three or more
_TICKS_SHARE = 0.8  # and 80% of the row


def _ticks_agree(row: Sequence[float], want: Sequence[float]) -> bool:
    """Does a row of ticks repeat the ticks `want`: three or more, and 80%
    of the row, within 1 pt of them?"""
    n = sum(1 for t in row if any(abs(t - u) <= _LEVEL_PT for u in want))
    return n >= _TICKS_MIN and n >= _TICKS_SHARE * len(row)


# ------------------------------------------------------------- the panels

_FEW = 4            # a lattice has 4 panels or more; 2 or 3 only where each has a plot box or an x axis of its own (gg-tests' facet_wrap rows)
_COVER_PT = 0.6     # a panel side covered by a line within 0.6 pt
_BOX_PT = 4.0       # a panel fits a plot box: sides within 4 pt, as graphs.plotboxes matches (2510.06844v1-028)
_ROW_STEP = 2       # a panel with an x axis of its own: its left side within twice the y axis's length of the last one's (2411.16433v1-066)


def shared_panels(s: GraphSearch) -> None:
    """The panels of small multiples that have not both scales beside them
    (see the module's notes); and the strips over panels cut off them."""
    n = len(s.graphs)
    _between_axes(s)
    _in_the_grid(s)
    _frames_beside(s)
    if len(s.graphs) > n:
        s.graphs = order_graphs(s.graphs)
    # (or panels each with axes of its own, a strip on two of them or
    # more: cheyette2024limited-008's "50ms", "150ms", "450ms", their
    # rows of labels under each - over them, not gg-free-space-facets'
    # beside its panels, which are titled by them)
    panels = [g.copy() for g in s.graphs]
    over = [b for b in trim_strips(panels, s.paths, s.texts)
            if any(b[1] >= g["rect"][3] - _COVER_PT and g["rect"][0] <= mid_x(b) <= g["rect"][2] for g in panels)]
    if len(s.graphs) > n or len(over) >= _STRIPS_OWN_MIN:
        s.page.graph_facts.strips = trim_strips(s.graphs, s.paths, s.texts)


_STRIPS_OWN_MIN = 2     # strips on two panels with axes of their own, or more (3)


def _between_axes(s: GraphSearch) -> None:
    """The panels where the column of an x axis meets the row of a y axis,
    both axes with lines.  (A clip box alone shows no panel: matplotlib
    clips every subplot, its own axes or not - 2610.30307v1-003's bar chart
    F, its clip box paired with the y axis of line chart E beside it.)"""
    xs = [a for a in s.axes if a["orient"] == "x" and a["has_line"]]
    ys = [a for a in s.axes if a["orient"] == "y" and a["has_line"]]
    if len(xs) * len(ys) < 2:
        return
    shown = _Shown(s, few=len(xs) * len(ys) < _FEW)
    found = [g["rect"] for g in s.graphs]
    have = list(found)
    used = {id(a) for g in s.graphs for a in (g["x"], g["y"])}
    # (the graphs filed by their lower left corner: those within 1 pt of a
    # panel's are the only ones it may repeat - BehavioralNetworkScience-
    # 319's hundreds of panels sharing a left side were all compared, 17
    # million times)
    by_corner: PointGrid[Box] = PointGrid(_LEVEL_PT)
    for h in have:
        by_corner.add(h, h[0], h[1])
    made: dict[Box, GraphGeometry] = {}    # the panels this step adds, by their axes' box
    lent: list[GraphGeometry] = []         # and those of them with an x axis of their own
    for xa in xs:
        for ya in ys:
            r = (xa["lo"], ya["lo"], xa["hi"], ya["hi"])
            same = [h for h in by_corner.near_within(r[0], r[1], _LEVEL_PT) if same_box(h, r, _LEVEL_PT)]
            if same:                          # already a graph
                if (g := made.get(same[0])) is not None:
                    _closer_axes(g, xa, ya)
                continue
            # (a row's y axis standing right of the panel takes no panel
            # that a graph already covers by half, a framed one too: the
            # top left panel of a matplotlib 2x2 grid, its y axis line run
            # on 3.5 pt below the plot by the x tick of 2, was framed again
            # with the x axis under its column and the y axis of the panel
            # to its right - grid-panel-scale-bc2e315b758b, pdf-stress; a
            # y axis on the left may give a panel its row's scale over a
            # graph found by its corner, 2020.01.30.927558.full-012)
            if width(r) <= 0 or height(r) <= 0 or ya["pos"] > r[2] + _COVER_PT and covered_by_half(r, found) or _axis_between(xa, ya, xs):
                continue
            box, own = shown.panel(r, xa, ya, have, own_x=id(xa) not in used)
            if box is None:
                continue
            g = {"x": xa, "y": ya, "rect": box}
            s.graphs.append(g)
            if own:
                lent.append(g)
            # (filed by the axes' box, so that the other axes of its
            # column and row find it again)
            made[r] = g
            have.append(r)
            by_corner.add(r, r[0], r[1])
    for g in lent:
        g["y"] = borrowed(g["y"], g["rect"])


class _Shown:
    """What a page draws where a panel may be: the signs that one is."""

    def __init__(self, s: GraphSearch, few: bool) -> None:
        self.page, self.few = s.page, few
        self.plot_boxes = [pb["box"] for pb in s.plot_boxes if {"frame", "background", "heatmap"} & set(pb["evidence"])]
        self.xs = [a for a in s.axes if a["orient"] == "x"]
        self.level, self.upright = dark_frame_lines(s.paths)
        # (lines filed by position: BehavioralNetworkScience-319's grids)
        self.level_at = SortedIndex(self.level, key=lambda ln: ln[2])
        self.upright_at = SortedIndex(self.upright, key=lambda ln: ln[2])
        self.rects = [as_box(r.box) for r in parts_of(s.page).rects] if s.graphs else []
        self.graphs = s.graphs

    def panel(self, r: Box, xa: Axis, ya: Axis, have: list[Box], own_x: bool) -> tuple[Box | None, bool]:
        """The panel at `r`, the column of xa and the row of ya, or None (and
        whether it is known by an x axis of its own):
        framed by dark lines on all four sides; or, no graph covering half
        of it, on a plot box of any shade; with axis lines or ticks of its
        own; with an x axis no graph has and a strip as the row's first
        panel has; framed less its strips."""
        if not self.few and self.framed(r):
            return r, False
        if not covered_by_half(r, have):
            if any(same_box(b, r, _BOX_PT) for b in self.plot_boxes) or not self.few and self.open(r, ya):
                return r, False
            if own_x and (box := self.ticked_side(r, xa, ya) or self.under_strip(r, xa)) is not None:
                return box, True
        box = None if self.few else _strip_trimmed(r, self.level_at, self.upright_at)
        return None if box is None or covered_by_half(box, have) else box, False

    def framed(self, r: Box) -> bool:
        """Is r framed on all four sides by dark lines?"""
        def along(lines: SortedIndex[Line], at: float, lo: float, hi: float) -> bool:
            return any(l0 <= lo + _COVER_PT and l1 >= hi - _COVER_PT for l0, l1, _at in lines.between(at - _COVER_PT, at + _COVER_PT))
        return along(self.level_at, r[1], r[0], r[2]) and along(self.level_at, r[3], r[0], r[2]) and \
            along(self.upright_at, r[0], r[1], r[3]) and along(self.upright_at, r[2], r[1], r[3])

    def open(self, r: Box, ya: Axis) -> bool:
        """Open axes: a line along the foot and one up the left side (within
        2 pt of the column's and row's ends), the left one with two or more
        of the row's y ticks, unlabelled - 2020.01.30.927558.full-012's
        upper right panel, both axes drawn again without labels."""
        # (more by as much as the row's labelled y axis is set in from the
        # start of the nearest x axis below it in its column: 2609.19924v1-
        # 0017's matplotlib spines set out 2 pt)
        col = [xa for xa in self.xs if 0 <= ya["pos"] - xa["lo"] <= _SET_APART_PT and xa["pos"] <= ya["lo"] + _LEVEL_PT]
        e = _JOINED_PT + (ya["pos"] - max(col, key=lambda xa: xa["pos"])["lo"] if col else 0.0)
        side = [at for l0, l1, at in self.upright_at.between(r[0] - e, r[0] + e) if l0 <= r[1] + e and l1 >= r[3] - e]
        return bool(side) and any(l0 <= r[0] + e and l1 >= r[2] - e for l0, l1, _at in self.level_at.between(r[1] - e, r[1] + e)) and \
            any(b["orient"] == "y" and any(abs(b["pos"] - at) <= _LEVEL_PT for at in side) and
                sum(1 for t in b["tick_pos"] if any(abs(t - u) <= _LEVEL_PT for u in ya["tick_pos"])) >= _OPEN_TICKS_MIN
                for b in self.page.axis_facts.bare_axes)

    def ticked_side(self, r: Box, xa: Axis, ya: Axis) -> Box | None:
        """An x axis no graph has, in the row, and at its low end all the
        ticks of the row's y axis, unlabelled, the panels stepping along
        from that axis: 2411.16433v1-066's twelve bar charts with grid lines
        at 0 ... 3, labelled left of the first only (their x axes are their
        zero lines, above the plots' feet, so no corner meets)."""
        want = sorted(ya["tick_pos"])
        if not r[1] <= xa["pos"] <= r[3] or is_nominal(ya) or ya.get("shared") or len(want) < _TICKS_MIN or \
                not any(0 < r[0] - g["rect"][0] <= _ROW_STEP * height(r) + _JOINED_PT and
                        same_stretch(row_of(g["rect"]), row_of(r), _JOINED_PT) for g in self.graphs):
            return None
        for b in self.page.axis_facts.bare_axes:
            ticks = sorted(b["tick_pos"])
            if b["orient"] == "y" and abs(b["pos"] - r[0]) <= _JOINED_PT and len(ticks) == len(want) and \
                    all(abs(u - v) <= _LEVEL_PT for u, v in zip(ticks, want)) and same_stretch((b["lo"], b["hi"]), row_of(r), _LEVEL_PT):
                return b["pos"], r[1], r[2], r[3]
        return None

    def under_strip(self, r: Box, xa: Axis) -> Box | None:
        """An x axis no graph has, level with that of the graph at its left
        and as long, a strip as high on each plot's top from side to side
        (ggplot2's theme_classic: pdf-stress seed 41's ddcb2c908e18)."""
        for g in self.graphs:
            q, left = g["rect"], g["x"]
            if not 0 <= r[0] - q[2] <= _STRIP_FRAC * width(q) or abs(xa["pos"] - left["pos"]) > _LEVEL_PT or is_nominal(g["y"]) or \
                    abs(width(r) - width(q)) > _LEVEL_FRAC * width(q) or not same_stretch(row_of(q), row_of(r), _LEVEL_PT):
                continue
            tops = [next((b[3] for b in self.rects if same_stretch(column_of(b), column_of(p), _LEVEL_PT) and
                          abs(b[1] - p[3]) <= _LEVEL_PT), math.inf) for p in (q, r)]
            if abs(tops[0] - tops[1]) <= _LEVEL_PT:
                return r[0], q[1], r[2], q[3]
        return None


_OPEN_TICKS_MIN = 2    # open axes: two ticks of the row's or more (2020.01.30.927558.full-012)
_SET_APART_PT = 3.0    # an open panel's lines off its column's ends by as much as the row's y axis is, up to 3 pt (2609.19924v1-0017: 2.07)
_STRIP_FRAC = 0.25     # a facet strip: at most a quarter of its panel's side; the next panel within a quarter of its width (ddcb2c908e18: 0.02)


def _strip_trimmed(r: Box, hl_at: SortedIndex[Line], vl_at: SortedIndex[Line]) -> Box | None:
    """The panel inside the axes' box `r` when the axes run on along facet
    strips: the box less a band at its top, its right side or both (each
    at most a quarter of its side), cut at frame lines, the largest one
    framed on all four sides; None if there is none (2510.06844v1-028: the
    top right panel of each facet grid, its column's x axis running on
    under the row strip and its row's y axis up the column strip - the
    corner between the strips is empty, so the whole box has no frame)."""
    x0, y0, x1, y1 = r
    tol = _COVER_PT

    def reach(lines: SortedIndex[Line], pos: float, lo: float) -> float:
        """How far the frame lines at `pos` starting by `lo` run on."""
        return max((ln[1] for ln in lines.between(pos - tol, pos + tol) if ln[0] <= lo + tol), default=-math.inf) + tol
    # (the foot and the left side reach no further than their lines: the
    # cuts past them make no frame)
    foot, side = reach(hl_at, y0, x0), reach(vl_at, x0, y0)
    tops = {y1, *(ln[2] for ln in hl_at.between(y1 - _STRIP_FRAC * (y1 - y0), y1 - 1.0))}
    rights = {x1, *(ln[2] for ln in vl_at.between(x1 - _STRIP_FRAC * (x1 - x0), x1 - 1.0))}
    over = [(t, reach(hl_at, t, x0)) for t in tops if t <= side]        # (a cut and how far its line runs)
    beside = [(rt, reach(vl_at, rt, y0)) for rt in rights if rt <= foot]
    best: Box | None = None
    for t, across in over:
        for rt, up in beside:
            if (t, rt) != (y1, x1) and rt <= across and t <= up and \
                    (best is None or (rt - x0) * (t - y0) > rect_area(best)):
                best = (x0, y0, rt, t)
    return best


def _x_distance(xa: Axis, r: Box) -> tuple[int, float]:
    """How far x axis `xa` lies from panel `r`: below its foot first (the
    nearer the better), then above its top."""
    if xa["pos"] <= r[1] + _LEVEL_PT:
        return 0, r[1] - xa["pos"]
    return 1, xa["pos"] - r[3]


def _y_distance(ya: Axis, r: Box) -> tuple[int, float]:
    """How far y axis `ya` lies from panel `r`: at its left or on its right
    side first (the nearer the better), then further right, where it is the
    next panel's (Strategies_of_Deception_UnderLies-016's grids side by
    side, each with y scales of its own at its left)."""
    if ya["pos"] <= r[0] + _LEVEL_PT:
        return 0, abs(r[0] - ya["pos"])
    past = ya["pos"] - r[2]
    return int(past > _LEVEL_PT), abs(past)


def _closer_axes(g: GraphGeometry, xa: Axis, ya: Axis) -> None:
    """A panel found again through other axes of its column and row takes
    the x axis nearest below it and the y axis nearest at its left
    (2510.06844v1-028: two facet grids one above the other, every panel
    with its own y axis and the x labels under each grid's bottom row - the
    upper grid's panels took the lower grid's x axes, found first, and the
    panels of a row the first panel's y axis)."""
    r = g["rect"]
    if _x_distance(xa, r) < _x_distance(g["x"], r):
        g["x"] = xa
    if _y_distance(ya, r) < _y_distance(g["y"], r):
        g["y"] = ya


_BETWEEN_COVER = 0.5   # an x axis between covering half of another's span (2020.01.30.927558.full-012)


def _axis_between(xa: Axis, ya: Axis, xs: list[Axis]) -> bool:
    """Does another x axis lie between x axis xa and the row of y axis ya,
    covering half of xa's span or more?  The panel takes the nearer one:
    2020.01.30.927558.full-012's top right panel, under it its own column's
    axis, further down a panel of the next figure's."""
    lo, hi = min(xa["pos"], ya["lo"]), max(xa["pos"], ya["lo"])
    return any(b is not xa and lo < b["pos"] < hi and
               min(b["hi"], xa["hi"]) - max(b["lo"], xa["lo"]) >= _BETWEEN_COVER * (xa["hi"] - xa["lo"])
               for b in xs)


_NAMED_TICKS_MIN = 3   # a column of category names: three ticks or more
_EDGE_FRAC = 0.05      # a panel's tick rows along its edges within 5% of it across (matplotlib-pdf-styles page 62: 3.5 pt)


def _in_the_grid(s: GraphSearch) -> None:
    """The panels of a grid with no axis found at all, where the row of one
    graph meets the column of another (their plot boxes lined up):
    matplotlib's subplots(2, 2, sharex=True, sharey=True), the top right
    panel - the user's matplotlib-pdf-styles page 62.  Shown by tick rows
    of its own along its foot and left side where the two scales' ticks lie
    (one ticked elsewhere has a scale of its own); under a column of one
    category, by one tick there; by a background as the other panels have;
    or by grid lines at both scales' ticks.  An x axis no graph has, on the
    line of a graph's, heads a column too, its panels known by their grid
    lines (pdf-stress seed 20's b40ceda174b6: the y scale written at the
    right of the first column only)."""
    graphs, page = s.graphs, s.page
    if len(graphs) < _GRID_MIN:
        return
    rows = stretches((row_of(g["rect"]) for g in graphs), _LEVEL_PT)
    cols = stretches((column_of(g["rect"]) for g in graphs), _LEVEL_PT)
    used = {id(g["x"]) for g in graphs}
    spare = [a for a in s.xs if id(a) not in used and a["has_line"] and not is_nominal(a) and
             any(abs(a["pos"] - g["x"]["pos"]) <= _LEVEL_PT for g in graphs) and not any(a["lo"] < c[1] and c[0] < a["hi"] for c in cols)]
    cols.extend((a["lo"], a["hi"]) for a in spare)
    if len(rows) < 2 or len(cols) < 2:
        return

    def ticked(orient: Orient, cell: Box, want: Sequence[float]) -> bool:
        i, j = (0, 1) if orient == "x" else (1, 0)
        return any(b["orient"] == orient and abs(b["pos"] - cell[j]) <= tolerance(_LEVEL_PT, _EDGE_FRAC, cell[j + 2] - cell[j]) and
                   b["lo"] >= cell[i] - _LEVEL_PT and b["hi"] <= cell[i + 2] + _LEVEL_PT and _ticks_agree(b["tick_pos"], want)
                   for b in page.axis_facts.bare_axes)
    for y0, y1 in rows:
        for x0, x1 in cols:
            cell = (x0, y0, x1, y1)
            if any(same_box(g["rect"], cell, _LEVEL_PT) for g in graphs) or \
                    any(overlap_area(cell, g["rect"]) > rect_area(cell) / 2 for g in graphs):
                continue
            under = [g["x"] for g in sorted((g for g in graphs if same_stretch(column_of(g["rect"]), (x0, x1), _LEVEL_PT)),
                                            key=lambda g: _x_distance(g["x"], cell))]
            beside = [g["y"] for g in sorted((g for g in graphs if same_stretch(row_of(g["rect"]), (y0, y1), _LEVEL_PT)),
                                             key=lambda g: _y_distance(g["y"], cell))]
            own = [a for a in spare if same_stretch((a["lo"], a["hi"]), (x0, x1), _LEVEL_PT)]
            if not beside or not (under or own):
                continue
            if not (_ruled(cell, (under + own)[0], beside[0], page) or
                    not own and _on_ground(cell, page) and any(_on_ground(g["rect"], page) for g in graphs)):
                # (its own ticks tell it: the scales numbers, or names under
                # three ticks or more - pdf-stress seed 1's 95ab6e520cac -
                # or the one name's - seed 18's 0bea66188c4d, "Ant")
                under = [a for a in under if not is_nominal(a) or len(a["tick_pos"]) >= _NAMED_TICKS_MIN or
                         len(a["ticks"]) == 1 and _tick_under(cell, a["ticks"][0][0], page)]
                beside = [a for a in beside if not is_nominal(a)]
                if own or not under or not beside or not ticked("y", cell, beside[0]["tick_pos"]) or \
                        not (is_nominal(under[0]) and len(under[0]["ticks"]) == 1 or ticked("x", cell, under[0]["tick_pos"])):
                    continue
            graphs.append(shared_panel((under + own)[0], beside[0], cell))


_GRID_MIN = 3            # three graphs or more make a grid with a panel missing
_GROUND_TOP_FRAC = 0.05  # pdf-stress seed 20, bbd7b73fe3d0: a cell's background ends within 5% of its height of the top (0.02, its strip)
_GROUND_MARKS_MIN = 2    # and holds two drawings or more


def _on_ground(cell: Box, page: Page) -> bool:
    """Is a filled rectangle drawn as this cell's background, with
    drawings inside it (ggplot2's facets whose strips have no light fill:
    pdf-stress seed 20's bbd7b73fe3d0)?"""
    x0, y0, x1, y1 = cell
    found = False
    inside = 0
    for p in page.drawn.paths:
        b = path_bbox(p)
        if p.fill and len(p.subpaths) == 1 and len(p.subpaths[0].segs) <= _RECT_SEGS and \
                same_box((b[0], b[1], b[2], y1), cell, _LEVEL_PT) and \
                abs(b[3] - y1) <= max(_LEVEL_PT, _GROUND_TOP_FRAC * (y1 - y0)) and rect_of(p.subpaths[0]) is not None:
            found = True
        elif found and x0 < b[0] and b[2] < x1 and y0 < b[1] and b[3] < y1:
            inside += 1
            if inside >= _GROUND_MARKS_MIN:
                return True
    return False


_RECT_SEGS = 5         # a rectangle's outline: five pieces at most
_GRID_TICKS_MIN = 2    # grid lines at a scale of two ticks or more, five on both together
_GRID_LINES_MIN = 5
_GRID_PAST = 0.25      # running on past the outer ticks by a quarter of the plot at most (541e6ac91b1e: 0.15; b40ceda174b6: 0.02)


def _ruled(cell: Box, xa: Axis, ya: Axis, page: Page) -> bool:
    """Are grid lines drawn across this cell alone, from side to side and
    from foot to top, at the ticks of its column's x scale and its row's y
    scale, four fifths of them or more (matplotlib's grid of stacked bars
    with no axis lines: pdf-stress seed 21's 541e6ac91b1e)?"""
    # (a line may be converted to its outline: cfa8f9739a17)
    lines = [subpath_bbox(sp) for p in page.drawn.paths for sp in p.subpaths
             if (len(sp.segs) == 1 if p.stroke else thin_stroke(sp) is not None)]
    seen = 0
    # (along the axis i, across it j)
    for i, j, a in ((0, 1, xa), (1, 0, ya)):
        past = _GRID_PAST * (cell[j + 2] - cell[j])
        at = [b[i] for b in lines if b[i + 2] - b[i] <= _LEVEL_PT and -past <= b[j] - cell[j] <= _LEVEL_PT and
              -_LEVEL_PT <= b[j + 2] - cell[j + 2] <= past and cell[i] - _LEVEL_PT <= b[i] <= cell[i + 2] + _LEVEL_PT]
        ticks = a["tick_pos"] or [c for (c, _v), _t in a["labels"]]
        on = sum(1 for t in ticks if any(abs(t - q) <= _LEVEL_PT for q in at))
        if len(ticks) < _GRID_TICKS_MIN or on < _TICKS_SHARE * len(ticks):
            return False
        seen += on
    return seen >= _GRID_LINES_MIN


_UPRIGHT_PT = 0.1      # upright within 0.1 pt
_FOOT_TICK_PT = 6.0    # a tick hanging from a cell's foot, 6 pt long or less (0bea66188c4d: 3.5)


def _tick_under(cell: Box, at: float, page: Page) -> bool:
    """Is a tick at x = `at`, and no other, set on the cell's foot between
    its sides?"""
    found = {round(b[0], 1) for p in page.drawn.paths if p.stroke for sp in p.subpaths if len(sp.segs) == 1
             for b in (subpath_bbox(sp),) if b[2] - b[0] <= _UPRIGHT_PT and 0 < b[3] - b[1] <= _FOOT_TICK_PT and
             min(abs(b[1] - cell[1]), abs(b[3] - cell[1])) <= _LEVEL_PT and cell[0] + _LEVEL_PT < b[0] < cell[2] - _LEVEL_PT}
    return len(found) == 1 and abs(found.pop() - at) <= _LEVEL_PT


_BESIDE_FRAC = 0.5  # BayesianModelsCog_ReverseEngMind-114: right of the plot within half its width (0.32)


def _frames_beside(s: GraphSearch) -> None:
    """A frame drawn the size of a graph's plot, level with it on its right,
    with marks inside and no axis: a panel on that graph's y scale, and on
    its x scale moved along to the frame - but only an x scale of no
    labels, numbered from the marks (bars 1, 2, 3), so that nothing is read
    off a scale that is not there.  BayesianModelsCog_ReverseEngMind-114:
    each row's "Bayesian model" bars beside its "Human data" chart, in
    white frames with one stray tick; the user: one lattice with the "Human
    data" charts, read on the row's y scale."""
    # (the graphs that may have one first: most pages have none, and no
    # path is looked at)
    hosts = [g for g in s.graphs if g["y"]["labels"] and not is_nominal(g["y"]) and not g["y"].get("shared") and
             not g["x"]["labels"] and g["x"].get("made_by") == "numbered"]
    filled = [p for p in s.paths if p.fill] if hosts else []
    frames = [r for p in filled if len(p.subpaths) == 1 and len(p.subpaths[0].segs) <= _RECT_SEGS
              if (r := rect_of(p.subpaths[0])) is not None and width(r) > 0 and height(r) > 0]
    for g in hosts:
        q, xa = g["rect"], g["x"]
        m = xa["map"]
        near = [f for f in frames if same_box((f[0], f[1], f[0] + width(q), f[3]), (f[0], q[1], f[2], q[3]), _LEVEL_PT) and
                0 < f[0] - q[2] <= _BESIDE_FRAC * width(q)]
        f = min(near, key=lambda f: f[0], default=None)
        if f is None or is_nominal(xa) or m["kind"] != "linear" or any(overlap_area(h["rect"], f) > 0 for h in s.graphs) or \
                not any(min(p.fill_rgb or (1.0,)) < 1.0 and overlap_area(b := path_bbox(p), f) > 0 and
                        same_box((min(b[0], f[0]), min(b[1], f[1]), max(b[2], f[2]), max(b[3], f[3])), f, _LEVEL_PT) for p in filled):
            continue
        dx = f[0] - q[0]
        xb = axis_copy(xa, lo=xa["lo"] + dx, hi=xa["hi"] + dx, ticks=xa["ticks"].moved(dx),
                       tick_pos=[u + dx for u in xa["tick_pos"]], map={**m, "b": m["b"] - m["a"] * dx}, shared=True)
        s.graphs.append({"x": xb, "y": borrowed(g["y"], f), "rect": (f[0], q[1], f[2], q[3])})
