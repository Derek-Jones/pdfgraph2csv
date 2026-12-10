"""Small multiples: panels framed (or drawn open) between a column's x axis
and a row's y axis; one plot found twice.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Callable

from ..geometry import (
    axis_aligned,
    merge_collinear,
    overlap_area,
    rect_area,
    straight_segments,
    subpath_bbox,
)
from ..model import Axis, Box, GraphGeometry, Line, Path, Text
from ..spatial import PointGrid, SortedIndex
from .lookup import order_graphs

if TYPE_CHECKING:
    from ..page import Page
    from . import GraphSearch


def panel_graphs(s: GraphSearch) -> None:
    """Panels of small multiples framed or drawn open (add_panel_graphs)."""
    n = len(s.graphs)
    s.graphs = add_panel_graphs(s.graphs, s.axes, s.paths, page=s.page)
    if len(s.graphs) > n:
        s.page.graph_facts.strips = trim_strips(s.graphs, s.paths, s.texts)


def same_plot_graphs(s: GraphSearch) -> None:
    """One plot found twice: the graph with more labels stays
    (drop_same_plot_graphs)."""
    s.graphs = drop_same_plot_graphs(s.graphs)


_SAME_PLOT = 0.85  # graphs overlapping by 85% are one plot


def drop_same_plot_graphs(graphs: list[GraphGeometry]) -> list[GraphGeometry]:
    """Two graphs whose plot boxes overlap by 85% or more of each are one
    plot found twice (ArianeWuerbach-Phd-219: a trace plot's own axis, and
    the scale of the plot at the foot of its column borrowed along the
    shared iteration axis): the one whose axes carry more labels stays (on
    a tie, the first)."""
    def labels(g: GraphGeometry) -> int:
        return sum(g[k]["map"].get("n", 0) for k in ("x", "y"))
    out = []
    for g in sorted(graphs, key=lambda g: -labels(g)):
        a = rect_area(g["rect"])
        if a > 0 and any(overlap_area(g["rect"], o["rect"]) >= _SAME_PLOT * max(a, rect_area(o["rect"]))
                         for o in out):
            continue
        out.append(g)
    keep = {id(g) for g in out}
    return [g for g in graphs if id(g) in keep]


_DARK_SUM = 1.5  # a dark line: channels sum under 1.5


def dark_frame_lines(paths: list[Path]) -> tuple[list[Line], list[Line]]:
    """Merged dark horizontal and vertical stroked lines (frames, borders)."""
    hs, vs = [], []
    for p in paths:
        if not p.stroke or sum(p.stroke_rgb or (0, 0, 0)) >= _DARK_SUM:
            continue
        for a, b in straight_segments(p.subpaths):
            aa = axis_aligned(a, b)
            if aa:
                (hs if aa[0] == "h" else vs).append(aa[1:])
    return merge_collinear(hs), merge_collinear(vs)


_PANELS_MIN = 4        # a lattice has 4 panels or more
_PANEL_COVER_PT = 0.6  # a panel side covered by a line within 0.6 pt
_PANEL_OVERLAP = 0.5   # a panel over half covered by a graph is no new graph


def add_panel_graphs(graphs: list[GraphGeometry], axes: list[Axis], paths: list[Path], *, page: Page) -> list[GraphGeometry]:
    """Small multiples (lattice / facet plots): only the outer panels carry
    labelled axes; every panel shares the x scale of its column and the y
    scale of its row.  Each framed rectangle spanned by a column's x axis
    and a row's y axis is a graph."""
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
            if r[2] - r[0] <= 0 or r[3] - r[1] <= 0:
                continue

            def framed(q: Box) -> bool:
                """Is q framed on all four sides by dark lines?"""
                return (covered(hl_at, q[1], q[0], q[2]) and covered(hl_at, q[3], q[0], q[2]) and
                        covered(vl_at, q[0], q[1], q[3]) and covered(vl_at, q[2], q[1], q[3]))
            # a panel is a rectangle framed on all four sides by dark lines
            box: Box | None = r if framed(r) or (_open_panel(r, ya, all_xs, hl, vl, page=page) and not any(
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
        if b[2] - b[0] > 0 and b[3] - b[1] > 0 and any(b[0] <= x <= b[2] and b[1] <= y <= b[3] for x, y in named):
            strips.append(b)
    if not strips:
        return []
    cut = []
    for g in graphs:
        x0, y0, x1, y1 = g["rect"]
        for b in strips:
            if abs(b[3] - y1) <= 1.0 and abs(b[0] - x0) <= 1.0 and abs(b[2] - x1) <= 1.0 and \
                    0 < b[3] - b[1] <= _STRIP_MAX_FRAC * (y1 - y0):
                y1 = b[1]
                cut.append(b)
            elif abs(b[2] - x1) <= 1.0 and abs(b[1] - y0) <= 1.0 and abs(b[3] - y1) <= 1.0 and \
                    0 < b[2] - b[0] <= _STRIP_MAX_FRAC * (x1 - x0):
                x1 = b[0]
                cut.append(b)
        g["rect"] = (x0, y0, x1, y1)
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
