"""Panels whose scales are written beside the outer ones only, found from the
axes: each place where a column's x axis meets a row's y axis, framed, on a
plot box, or drawn open (R's lattice, ggplot2's facets, matplotlib's shared
subplots: 2609.19924v1-0017), and the facet strips their boxes take in.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..geometry import (
    exact_sum,
    height,
    mid_x,
    rect_area,
    same_box,
    subpath_bbox,
    width,
)
from ..model import Axis, Box, GraphGeometry, Line, Path, Text
from ..panel_grid import covered_by_half
from ..scope import once_a_page
from ..spatial import PointGrid, SortedIndex
from .lookup import order_graphs
from .panels import dark_frame_lines

if TYPE_CHECKING:
    from ..page import Page
    from . import GraphSearch


def panel_graphs(s: GraphSearch) -> None:
    """Panels of small multiples framed or drawn open (add_panel_graphs)."""
    n = len(s.graphs)
    s.graphs = add_panel_graphs(s.graphs, s.axes, s.paths, page=s.page,
                                plot_boxes=[pb["box"] for pb in s.plot_boxes
                                            if "frame" in pb["evidence"] or "background" in pb["evidence"]
                                            or "heatmap" in pb["evidence"]])
    # (or panels each with axes of its own, a strip on two of them or
    # more: cheyette2024limited-008's "50ms", "150ms", "450ms", their
    # rows of labels under each - over them, not gg-free-space-facets'
    # beside its panels, which are titled by them)
    panels = [g.copy() for g in s.graphs]
    over = [b for b in trim_strips(panels, s.paths, s.texts)
            if any(b[1] >= g["rect"][3] - _PANEL_COVER_PT and g["rect"][0] <= mid_x(b) <= g["rect"][2] for g in panels)]
    if len(s.graphs) > n or len(over) >= _STRIPS_OWN_MIN:
        s.page.graph_facts.strips = trim_strips(s.graphs, s.paths, s.texts)


_STRIPS_OWN_MIN = 2     # strips on two panels with axes of their own, or more (3)
_PANELS_MIN = 4        # a lattice has 4 panels or more
_FEW_PANELS_MIN = 2    # (or 2 or 3, each fitting a plot box: gg-tests' facet_wrap rows)
_PANEL_COVER_PT = 0.6  # a panel side covered by a line within 0.6 pt
_PANEL_OVERLAP = 0.5   # a panel over half covered by a graph is no new graph
_PANEL_BOX_PT = 4.0    # a panel fits a plot box: sides within 4 pt, as graphs.plotboxes matches (2510.06844v1-028)


def add_panel_graphs(graphs: list[GraphGeometry], axes: list[Axis], paths: list[Path], *, page: Page,
                     plot_boxes: Sequence[Box] = ()) -> list[GraphGeometry]:
    """Small multiples (lattice / facet plots): only the outer panels carry
    labelled axes; every panel shares the x scale of its column and the y
    scale of its row.  Each framed rectangle spanned by a column's x axis
    and a row's y axis is a graph: framed by dark lines, or fitting a plot
    box drawn as a frame of any shade or a light background (graphs.
    plotboxes; sides within 4 pt) that no graph already covers by half.  A
    clip box alone is no panel: matplotlib clips every subplot, its own
    axes or not (2610.30307v1-003's bar chart F, its clip box paired with
    the y axis of line chart E beside it).  (2510.06844v1-028's facet
    cells on grey backgrounds are found so here, as the facet step finds
    them after.)"""
    xs = [a for a in axes if a["orient"] == "x" and a["has_line"]]
    all_xs = [a for a in axes if a["orient"] == "x"]
    ys = [a for a in axes if a["orient"] == "y" and a["has_line"]]
    # (fewer panels - a row of three, facet_wrap(~z): ggplot2 labels the
    # y scale left of the first only - are panels only where each fits a
    # plot box of its own; the others read NA - gg-tests, ggplot2 3.4.4's
    # "titles aligned to entire plot")
    few = len(xs) * len(ys) < _PANELS_MIN
    if few and (len(xs) * len(ys) < _FEW_PANELS_MIN or not plot_boxes):
        return graphs
    hl, vl = dark_frame_lines(paths)
    # (lines filed by position, rectangles made by their left side:
    # BehavioralNetworkScience-319's grids, every x axis against every y
    # axis against every graph made, compared 64 million rectangles - 85 s)
    hl_at = SortedIndex(hl, key=lambda ln: ln[2])
    vl_at = SortedIndex(vl, key=lambda ln: ln[2])

    def covered(lines: SortedIndex[Line], pos: float, lo: float, hi: float, tol: float = _PANEL_COVER_PT) -> bool:
        """Is there a frame line at `pos` running at least from lo to hi?"""
        return any(l0 <= lo + tol and l1 >= hi - tol for l0, l1, _pp in lines.between(pos - tol, pos + tol))

    have = [g["rect"] for g in graphs]
    # (the graphs found by their lower left corner: those within 1 pt of a
    # panel's corner each way are the only ones it may repeat -
    # BehavioralNetworkScience-319's hundreds of panels sharing a left side
    # were all compared, 17 million times)
    by_corner: PointGrid[Box] = PointGrid(1.0)
    for h in have:
        by_corner.add(h, h[0], h[1])
    out = list(graphs)
    made: dict[Box, GraphGeometry] = {}    # the panels this step adds, by plot box
    for xa in xs:
        for ya in ys:
            r = (xa["lo"], ya["lo"], xa["hi"], ya["hi"])
            same = [h for h in by_corner.near_within(r[0], r[1], 1.0) if all(abs(u - v) < 1.0 for u, v in zip(r, h))]
            if same:                          # already a graph
                g = made.get(same[0])
                if g is not None:
                    _closer_axes(g, xa, ya)
                continue
            if width(r) <= 0 or height(r) <= 0:
                continue
            # (a row's y axis standing right of the panel takes no panel
            # that a graph already covers by half, a framed one too: the
            # top left panel of a matplotlib 2x2 grid, its y axis line run
            # on 3.5 pt below the plot by the x tick of 2, was framed again
            # with the x axis under its column and the y axis of the panel
            # to its right - grid-panel-scale-bc2e315b758b, pdf-stress; a
            # y axis on the left may give a panel its row's scale over a
            # graph found by its corner, 2020.01.30.927558.full-012)
            if ya["pos"] > r[2] + _PANEL_COVER_PT and covered_by_half(r, (g["rect"] for g in graphs), _PANEL_OVERLAP):
                continue
            if _axis_between(xa, ya, xs):
                continue

            def framed(q: Box) -> bool:
                """Is q framed on all four sides by dark lines?"""
                return (covered(hl_at, q[1], q[0], q[2]) and covered(hl_at, q[3], q[0], q[2]) and
                        covered(vl_at, q[0], q[1], q[3]) and covered(vl_at, q[2], q[1], q[3]))
            # a panel is a rectangle framed on all four sides by dark lines
            fits = any(same_box(b, r, _PANEL_BOX_PT) for b in plot_boxes)
            if few:
                box: Box | None = r if fits and not covered_by_half(r, have, _PANEL_OVERLAP) else None
            else:
                box = r if framed(r) or ((_open_panel(r, ya, all_xs, hl, vl, page=page) or fits) and
                                         not covered_by_half(r, have, _PANEL_OVERLAP)) else None
            if box is None and not few:
                box = _strip_trimmed(r, hl_at, vl_at)
                if box is not None and covered_by_half(box, have, _PANEL_OVERLAP):
                    box = None
            if box is not None:
                g = {"x": xa, "y": ya, "rect": box}
                out.append(g)
                # (filed by the axes' box, so that the other axes of its
                # column and row find it again)
                made[r] = g
                have.append(r)
                by_corner.add(r, r[0], r[1])
    return order_graphs(out) if len(out) > len(graphs) else graphs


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


_STRIP_LIGHT_SUM = 1.5  # a strip is filled light: channels sum 1.5 or more


@once_a_page
def _light_boxes(paths: list[Path]) -> list[Box]:
    """The light filled boxes drawn alone that may be a facet strip."""
    out = []
    for p in paths:
        if p.fill and len(p.subpaths) == 1 and exact_sum(p.fill_rgb or (0, 0, 0)) >= _STRIP_LIGHT_SUM:
            b = subpath_bbox(p.subpaths[0])
            if width(b) > 0 and height(b) > 0:
                out.append(b)
    return out


def trim_strips(graphs: list[GraphGeometry], paths: list[Path], texts: list[Text]) -> list[Box]:
    """The panels of a lattice whose boxes take in a facet strip - a light
    filled rectangle holding words, across the box's top or down its right
    side (each within 1 pt, at most a quarter of its side) - lose it
    (2510.06844v1-028: the axes of each facet grid's top row run up its
    column strips and those of its last column along its row strips; the
    strips, inside the plots, were read as bars).  Returns the strips cut
    off."""
    if not graphs:
        return []
    named = SortedIndex((t.center for t in texts if t.text.strip()), key=lambda c: c[0])
    strips = [b for b in _light_boxes(paths) if any(b[1] <= y <= b[3] for _x, y in named.between(b[0], b[2]))]
    if not strips:
        return []
    cut = []
    for g in graphs:
        x0, y0, x1, y1 = g["rect"]
        top, right = y1, x1
        for b in strips:
            # (a strip may stop short of the box's far corner by the other
            # strip's breadth: the top right panel of a grid with strips on
            # top and at the right, the corner between them empty -
            # FSE21-010's zlib panels)
            if abs(b[3] - y1) <= 1.0 and abs(b[0] - x0) <= 1.0 and -1.0 <= x1 - b[2] <= _STRIP_MAX_FRAC * (x1 - x0) and \
                    0 < height(b) <= _STRIP_MAX_FRAC * (y1 - y0):
                top = min(top, b[1])
                cut.append(b)
            elif abs(b[2] - x1) <= 1.0 and abs(b[1] - y0) <= 1.0 and -1.0 <= y1 - b[3] <= _STRIP_MAX_FRAC * (y1 - y0) and \
                    0 < width(b) <= _STRIP_MAX_FRAC * (x1 - x0):
                right = min(right, b[0])
                cut.append(b)
        g["rect"] = (x0, y0, right, top)
    return cut


_STRIP_MAX_FRAC = 0.25  # a strip trimmed off a panel: at most a quarter of its side


def _strip_trimmed(r: Box, hl_at: SortedIndex[Line], vl_at: SortedIndex[Line]) -> Box | None:
    """The panel inside the axes' box `r` when the axes run on along facet
    strips: the box less a band at its top, its right side or both (each
    at most a quarter of its side), cut at frame lines, the largest one
    framed on all four sides; None if there is none (2510.06844v1-028: the
    top right panel of each facet grid, its column's x axis running on
    under the row strip and its row's y axis up the column strip - the
    corner between the strips is empty, so the whole box has no frame)."""
    x0, y0, x1, y1 = r
    tol = _PANEL_COVER_PT

    def reach(lines: SortedIndex[Line], pos: float, lo: float) -> float:
        """How far the frame lines at `pos` starting by `lo` run on."""
        return max((ln[1] for ln in lines.between(pos - tol, pos + tol) if ln[0] <= lo + tol), default=-math.inf) + tol
    # (the foot and the left side reach no further than their lines: the
    # cuts past them make no frame)
    foot, side = reach(hl_at, y0, x0), reach(vl_at, x0, y0)
    tops = {y1, *(ln[2] for ln in hl_at.between(y1 - _STRIP_MAX_FRAC * (y1 - y0), y1 - 1.0))}
    rights = {x1, *(ln[2] for ln in vl_at.between(x1 - _STRIP_MAX_FRAC * (x1 - x0), x1 - 1.0))}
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
    if xa["pos"] <= r[1] + 1.0:
        return 0, r[1] - xa["pos"]
    return 1, xa["pos"] - r[3]


def _closer_axes(g: GraphGeometry, xa: Axis, ya: Axis) -> None:
    """A panel found again through other axes of its column and row takes
    the x axis nearest below it and the y axis nearest its left side
    (2510.06844v1-028: two facet grids one above the other, every panel
    with its own y axis and the x labels under each grid's bottom row - the
    upper grid's panels took the lower grid's x axes, found first, and the
    panels of a row the first panel's y axis)."""
    r = g["rect"]
    if _x_distance(xa, r) < _x_distance(g["x"], r):
        g["x"] = xa
    if abs(ya["pos"] - r[0]) < abs(g["y"]["pos"] - r[0]):
        g["y"] = ya


_OPEN_END_PT = 2.0   # an open panel's lines within 2 pt of its column's and row's ends
_SET_APART_PT = 3.0  # (more by as much as the row's y axis is set in from its column's x axis, up to 3 pt)


def _open_panel(r: Box, ya: Axis, xs: list[Axis], hl: list[Line], vl: list[Line], *, page: Page) -> bool:
    """A panel of open axes in a lattice: a line along its foot and one up
    its left side (within 2 pt of the column's and row's ends, more by as
    much as the row's y axis is set in from its column's x axis), the left
    one ticked at two or more of the row's y ticks (an unlabelled tick row
    there, within 1 pt) - 2020.01.30.927558.full-012's upper right panel,
    its x scale that of the panel below, its y scale that of the panel to
    its left, both axes drawn again without labels.  (The caller refuses a
    rectangle over half covered by a graph: a twin-scale plot's right axis
    paired with its own x axis, PhysRevResearch.3.033169-009.)"""
    x0, y0, x1, y1 = r
    # (and by as much more as the row's labelled y axis is set in from the
    # start of the nearest x axis below it in its column: 2609.19924v1-0017's matplotlib spines set out 2 pt, the
    # backward-pass panels' lines 2.07 pt in from the ends of the axes
    # they share)
    col = [xa for xa in xs if 0 <= ya["pos"] - xa["lo"] <= _SET_APART_PT and xa["pos"] <= ya["lo"] + 1.0]
    e = _OPEN_END_PT + (ya["pos"] - max(col, key=lambda xa: xa["pos"])["lo"] if col else 0.0)
    foot = any(abs(pp - y0) <= e and l0 <= x0 + e and l1 >= x1 - e for l0, l1, pp in hl)
    side = [pp for l0, l1, pp in vl if abs(pp - x0) <= e and l0 <= y0 + e and l1 >= y1 - e]
    if not foot or not side:
        return False
    ticks = list(ya.get("tick_pos") or ())
    return any(b["orient"] == "y" and any(abs(b["pos"] - pp) <= 1.0 for pp in side) and
               sum(1 for t in b.get("tick_pos") or () if any(abs(t - u) <= 1.0 for u in ticks)) >= 2
               for b in page.axis_facts.bare_axes)
