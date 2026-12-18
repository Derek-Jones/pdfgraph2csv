"""R's habits (lattice, and ggplot2's facets drawn alike): small multiples
whose inner panels carry no labelled axes of their own, each sharing the x
scale of its column and the y scale of its row; facet strips across the
panels' tops and down their right sides.

Plugged into the graph steps (graphs.GRAPH_STEPS) after twin_graphs.  The
rule also finds matplotlib subplots drawn open (2609.19924v1-0017) and
facet cells on grey backgrounds: which programs need it is for the
habit measurement to say (PDFPOINTS_HABITS=-r.panel_graphs).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Callable

from ...geometry import height, overlap_area, rect_area, same_box, subpath_bbox, width
from ...graphs.lookup import order_graphs
from ...graphs.panels import dark_frame_lines
from ...model import Axis, Box, GraphGeometry, Line, Path, Text
from ...rules import Step, plug
from ...spatial import PointGrid, SortedIndex

if TYPE_CHECKING:
    from ...graphs import GraphSearch
    from ...page import Page


def panel_graphs(s: GraphSearch) -> None:
    """Panels of small multiples framed or drawn open (add_panel_graphs)."""
    n = len(s.graphs)
    s.graphs = add_panel_graphs(s.graphs, s.axes, s.paths, page=s.page,
                                plot_boxes=[pb["box"] for pb in s.plot_boxes
                                            if "frame" in pb["evidence"] or "background" in pb["evidence"]
                                            or "heatmap" in pb["evidence"]])
    if len(s.graphs) > n:
        s.page.graph_facts.strips = trim_strips(s.graphs, s.paths, s.texts)


_PANELS_MIN = 4        # a lattice has 4 panels or more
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
    if len(xs) * len(ys) < _PANELS_MIN:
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
    by_corner = PointGrid(1.0)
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
            if ya["pos"] > r[2] + _PANEL_COVER_PT and any(
                    overlap_area(r, g["rect"]) > _PANEL_OVERLAP * min(rect_area(r), rect_area(g["rect"]))
                    for g in graphs):
                continue
            if _axis_between(xa, ya, xs):
                continue

            def framed(q: Box) -> bool:
                """Is q framed on all four sides by dark lines?"""
                return (covered(hl_at, q[1], q[0], q[2]) and covered(hl_at, q[3], q[0], q[2]) and
                        covered(vl_at, q[0], q[1], q[3]) and covered(vl_at, q[2], q[1], q[3]))
            # a panel is a rectangle framed on all four sides by dark lines
            box: Box | None = r if framed(r) or ((_open_panel(r, ya, all_xs, hl, vl, page=page) or
                                                  any(same_box(b, r, _PANEL_BOX_PT) for b in plot_boxes)) and not any(
                overlap_area(r, h) > _PANEL_OVERLAP * min(rect_area(r), rect_area(h)) for h in have)) else None
            if box is None:
                box = _strip_trimmed(r, hl_at, vl_at, framed)
                if box is not None and any(overlap_area(box, h) > _PANEL_OVERLAP * min(rect_area(box), rect_area(h))
                                           for h in have):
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
    named = [t["center"] for t in texts if (t.get("text") or "").strip()]
    strips = []
    for p in paths:
        if not p.fill or sum(p.fill_rgb or (0, 0, 0)) < _STRIP_LIGHT_SUM or len(p.subpaths) != 1:
            continue
        b = subpath_bbox(p.subpaths[0])
        if width(b) > 0 and height(b) > 0 and any(b[0] <= x <= b[2] and b[1] <= y <= b[3] for x, y in named):
            strips.append(b)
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


def _strip_trimmed(r: Box, hl_at: SortedIndex[Line], vl_at: SortedIndex[Line],
                   framed: Callable[[Box], bool]) -> Box | None:
    """The panel inside the axes' box `r` when the axes run on along facet
    strips: the box less a band at its top, its right side or both (each
    at most a quarter of its side), cut at frame lines, the largest one
    framed on all four sides; None if there is none (2510.06844v1-028: the
    top right panel of each facet grid, its column's x axis running on
    under the row strip and its row's y axis up the column strip - the
    corner between the strips is empty, so the whole box has no frame)."""
    x0, y0, x1, y1 = r
    tops = [y1] + [ln[2] for ln in hl_at.between(y1 - _STRIP_MAX_FRAC * (y1 - y0), y1 - 1.0)]
    rights = [x1] + [ln[2] for ln in vl_at.between(x1 - _STRIP_MAX_FRAC * (x1 - x0), x1 - 1.0)]
    best = None
    for t in set(tops):
        for rt in set(rights):
            if (t, rt) == (y1, x1):
                continue
            q = (x0, y0, rt, t)
            if (best is None or rect_area(q) > rect_area(best)) and framed(q):
                best = q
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


def install() -> None:
    """Plug R's habits into the analysis."""
    from ...graphs import GRAPH_STEPS
    step: Step[Callable[[GraphSearch], None]] = Step("panel_graphs", panel_graphs, panel_graphs.__doc__)
    plug(GRAPH_STEPS, step, "r", after="twin_graphs")
