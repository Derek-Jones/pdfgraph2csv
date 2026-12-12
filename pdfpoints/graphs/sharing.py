"""Panels sharing another panel's axis: stacked panels on the bottom one's
x axis, a row on the first one's y axis, small multiples on one y scale.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..geometry import overlap_area, rect_area, tolerance
from ..model import Axis, GraphGeometry, axis_copy
from .common import _BARE_MIN_TICKS, _END_TOL_FRAC, _TICK_TOL_FRAC, _TICK_TOL_PT
from .lookup import order_graphs

if TYPE_CHECKING:
    from ..page import Page
    from . import GraphSearch


_ROW_STEP = 2      # the panels of a row step at most twice the axis's length
_ROW_CORNER_PT = 2.0  # a bare axis at the end of an x axis: within 2 pt


def share_row_scales(graphs: list[GraphGeometry], axes: list[Axis], *, page: Page) -> list[GraphGeometry]:
    """Small multiples in a row with the y scale written beside the first
    only, each panel with an axis line and ticks (or grid lines) of its own
    but no labels: an x axis left without a graph whose low end meets a bare
    y axis (page.axis_facts.bare_axes: ticks with no labels; within 2 pt), whose ticks
    lie where the ticks of a graph's labelled y axis lie (as many, within
    0.5 pt or 0.5% of the span) and which spans the same stretch (within
    1%), the panels stepping along the row from that axis (each at most
    twice the axis's length on from the one before), makes a graph with
    that y axis's scale (2411.16433v1-066: twelve bar charts with grid lines
    at 0 ... 3, labelled left of the first only; their x axes are their
    zero lines, above the plots' feet, so the corners do not meet).
    Returns the graphs with the new ones added (their y axes marked
    "shared")."""
    used = {id(g["x"]) for g in graphs}
    orphans = [a for a in axes if a["orient"] == "x" and id(a) not in used and a["has_line"]]
    if not orphans:
        return graphs
    out = list(graphs)
    for g in graphs:
        a = g["y"]
        if not a["has_line"] or a["map"]["kind"] == "nominal" or a.get("shared"):
            continue
        span = a["hi"] - a["lo"]
        ttol = tolerance(_TICK_TOL_PT, _TICK_TOL_FRAC, span)
        etol = max(1.0, _END_TOL_FRAC * span)
        want = sorted(a.get("tick_pos") or [])
        if len(want) < _BARE_MIN_TICKS:
            continue
        same = [b for b in page.axis_facts.bare_axes if b["orient"] == "y" and b["pos"] > a["pos"] and
                abs(b["lo"] - a["lo"]) <= etol and abs(b["hi"] - a["hi"]) <= etol and
                len(b["tick_pos"]) == len(want) and
                all(abs(u - v) <= ttol for u, v in zip(sorted(b["tick_pos"]), want))]
        last = a["pos"]
        for b in sorted(same, key=lambda b: b["pos"]):
            if b["pos"] - last > _ROW_STEP * span:
                break
            last = b["pos"]
            xa = next((x for x in orphans if abs(x["lo"] - b["pos"]) <= _ROW_CORNER_PT and
                       a["lo"] <= x["pos"] <= a["hi"]), None)
            if xa is None:
                continue
            orphans.remove(xa)
            ya: Axis = {**a, "pos": b["pos"], "labels": [], "shared": True}
            out.append({"x": xa, "y": ya, "rect": (b["pos"], a["lo"], xa["hi"], a["hi"])})
    return order_graphs(out) if len(out) > len(graphs) else graphs


def stacked_panels(s: GraphSearch) -> None:
    """Stacked panels sharing the bottom one's x axis (stack_on_shared_x)."""
    stack_on_shared_x(s.xs, s.ys, s.pairs, page=s.page)


def row_panels(s: GraphSearch) -> None:
    """A row of panels sharing the first one's y axis (row_on_shared_y)."""
    row_on_shared_y(s.xs, s.ys, s.pairs)


def row_scale_graphs(s: GraphSearch) -> None:
    """Small multiples with one y scale for the row (share_row_scales)."""
    s.graphs = share_row_scales(s.graphs, s.axes, page=s.page)


def grid_cell_graphs(s: GraphSearch) -> None:
    """The cell of a grid of panels with no labels of its own (fill_grid_cells)."""
    s.graphs = fill_grid_cells(s.graphs, page=s.page)


_CELL_PT = 1.0  # the panels of a grid's row or column line up within 1 pt
_CELL_EDGE_FRAC = 0.05  # a cell's tick rows along its edges within 5% of it across
_CELL_COVERED = 0.5     # a cell over half covered by a graph is none (2020.01.30.927558.full-012)


def fill_grid_cells(graphs: list[GraphGeometry], *, page: Page) -> list[GraphGeometry]:
    """A grid of panels sharing their scales, labelled only along its left
    column and bottom row, can leave a cell with no labelled axis at all:
    matplotlib's subplots(2, 2, sharex=True, sharey=True) - the user's
    matplotlib-pdf-styles page 62, the top-right panel.  A cell missing
    where the row of one graph meets the column of another (their plot
    boxes lined up within 1 pt) is a graph with the column's x scale and
    the row's y scale, if its own unlabelled tick rows lie along its
    bottom and left edges where those scales' ticks lie (80% of three or
    more within 1 pt: a panel ticked elsewhere has a scale of its own).
    Returns the graphs with the new ones added (their axes "shared")."""
    if len(graphs) < 3:
        return graphs

    def same(a: float, b: float) -> bool:
        return abs(a - b) <= _CELL_PT
    rows: list[tuple[float, float]] = []
    cols: list[tuple[float, float]] = []
    for g in graphs:
        x0, y0, x1, y1 = g["rect"]
        if not any(same(r[0], y0) and same(r[1], y1) for r in rows):
            rows.append((y0, y1))
        if not any(same(c[0], x0) and same(c[1], x1) for c in cols):
            cols.append((x0, x1))
    if len(rows) < 2 or len(cols) < 2:
        return graphs

    def agrees(row: Sequence[float], want: Sequence[float]) -> bool:
        n = sum(1 for t in row if any(abs(t - u) <= 1.0 for u in want))
        return n >= _COPY_MIN_TICKS and n >= _COPY_AGREE * len(row)

    def ticked(orient: str, pos: float, lo: float, hi: float, want: Sequence[float], across: float) -> bool:
        # (the row along its edge, within 5% of the cell across: matplotlib
        # files the tick rows 3.5 pt inside the frame of page 62's cells)
        return any(b["orient"] == orient and abs(b["pos"] - pos) <= tolerance(_CELL_PT, _CELL_EDGE_FRAC, across) and
                   b["lo"] >= lo - _CELL_PT and b["hi"] <= hi + _CELL_PT and agrees(b["tick_pos"], want)
                   for b in page.axis_facts.bare_axes)
    out = list(graphs)
    for y0, y1 in rows:
        for x0, x1 in cols:
            if any(same(g["rect"][0], x0) and same(g["rect"][2], x1) and same(g["rect"][1], y0) and
                   same(g["rect"][3], y1) for g in out):
                continue
            # (nor a cell over half covered by a graph: a lower row's column
            # under a wider panel above - 2020.01.30.927558.full-012's top
            # right chart over two panels of the row below)
            cell = (x0, y0, x1, y1)
            if any(overlap_area(cell, g["rect"]) > _CELL_COVERED * rect_area(cell) for g in out):
                continue
            in_row = [g for g in graphs if same(g["rect"][1], y0) and same(g["rect"][3], y1)
                      and g["y"]["map"]["kind"] != "nominal"]
            in_col = [g for g in graphs if same(g["rect"][0], x0) and same(g["rect"][2], x1)
                      and g["x"]["map"]["kind"] != "nominal"]
            if not in_row or not in_col:
                continue
            ya0, xa0 = in_row[0]["y"], in_col[0]["x"]
            if not ticked("x", y0, x0, x1, xa0.get("tick_pos") or (), y1 - y0) or \
                    not ticked("y", x0, y0, y1, ya0.get("tick_pos") or (), x1 - x0):
                continue
            xa = axis_copy(xa0, pos=y0, labels=[], shared=True)
            ya = axis_copy(ya0, pos=x0, labels=[], shared=True)
            out.append({"x": xa, "y": ya, "rect": (x0, y0, x1, y1)})
    return order_graphs(out) if len(out) > len(graphs) else graphs


_ROW_GAP_FRAC = 0.25  # panels of a row within a quarter of the span


def row_on_shared_y(xs: list[Axis], ys: list[Axis], pairs: set[tuple[int, int]]) -> None:
    """A panel's x axis left without a graph, on the line of a graph's x
    axis (within 1 pt) and continuing it (beginning within 2 pt of where
    that one ends), takes that graph's y axis: a row of panels with the y
    scale drawn at the left only (2020.01.30.927558.full-023).  Repeated
    along the row.  Adds the pairs to `pairs`."""
    changed = True
    while changed:
        changed = False
        used_x = {i for i, _ in pairs}
        for i, xa in enumerate(xs):
            if i in used_x or not xa["has_line"]:
                continue
            for k, j in list(pairs):
                xb = xs[k]
                # (or beginning after a gap of at most a quarter of its own
                # length, the y axis of category rows: the "Average" bars of
                # 2020.01.30.927558.full-048 beside its heat map's rows)
                gap = xa["lo"] - xb["hi"]
                if abs(xb["pos"] - xa["pos"]) <= 1.0 and (abs(gap) <= 2.0 or (
                        ys[j]["map"]["kind"] == "nominal" and 0 < gap <= _ROW_GAP_FRAC * (xa["hi"] - xa["lo"]))):
                    pairs.add((i, j))
                    changed = True
                    break


_SHARED_X_TOL_FRAC = 0.01  # a shared x axis lines up within 1%
_STACK_GAP_FRAC = 0.5      # panels stacked within half the span


def stack_on_shared_x(xs: list[Axis], ys: list[Axis], pairs: set[tuple[int, int]], *, page: Page) -> None:
    """Stacked panels each with a labelled y axis line of its own but one x
    axis, under the bottom panel only, and no x axis line in the others
    (plot d of song2025rigorous-002): a y axis left without a graph, on
    the line of a graph's y axis (the same x) and just above or below it
    (a gap under half its length), takes that graph's x axis, if the x
    axis reaches the y axis and the panel has no x axis line or frame of
    its own (_own_x_line).  Adds the pairs to `pairs`."""
    used_y = {j for _, j in pairs}
    for j, ya in enumerate(ys):
        if j in used_y or not ya["has_line"] or not ya.get("labels"):
            continue
        span = ya["hi"] - ya["lo"]
        best = None
        for i, k in pairs:
            yb, xa = ys[k], xs[i]
            if abs(yb["pos"] - ya["pos"]) > max(1.0, _SHARED_X_TOL_FRAC * span) or \
                    not xa["lo"] - 1 <= ya["pos"] <= xa["hi"] + 1:
                continue
            gap = max(yb["lo"] - ya["hi"], ya["lo"] - yb["hi"])
            if 0 <= gap <= _STACK_GAP_FRAC * span and (best is None or gap < best[0]):
                best = (gap, i)
        if best and not _own_x_line(xs[best[1]], ya, page=page):
            pairs.add((best[1], j))


_OWN_LINE_FRAC = 0.05  # a graph's own x line within 5% of its height
_OWN_LINE_COVER = 0.5  # covering half its length


def _own_x_line(xa: Axis, ya: Axis, *, page: Page) -> bool:
    """Does a horizontal line (of any shade) lie at an end of y axis `ya`,
    over half as long as x axis `xa` and across from it?  Then the panel
    has an x axis (or frame) of its own and borrows no other - unless the
    line is a copy of the shared axis's, its ends those of the line the
    shared x axis lies on (within 2 pt) (2020.01.30.927558.full-012: each
    upper panel has the bottom panel's x axis line again, unlabelled; a
    panel whose y axis already has a graph borrows nothing anyway)."""
    tol = _OWN_LINE_FRAC * (ya["hi"] - ya["lo"])
    need = _OWN_LINE_COVER * (xa["hi"] - xa["lo"])
    for lo, hi, pp in list(page.axis_facts.dark_lines[0]) + list(page.axis_facts.all_lines[0]):
        if min(hi, xa["hi"]) - max(lo, xa["lo"]) >= need and \
                min(abs(pp - ya["lo"]), abs(pp - ya["hi"])) <= tol and not _copy_of_axis_line(lo, hi, pp, xa, page=page):
            return True
    return False


_COPY_MIN_TICKS = 3  # a copied axis line has a row of 3 ticks or more
_COPY_AGREE = 0.8    # 80% of them agreeing


def _copy_of_axis_line(lo: float, hi: float, pp: float, xa: Axis, *, page: Page) -> bool:
    """Is the horizontal line lo...hi at height pp a copy of the line under
    x axis xa - the same ends (within 2 pt) as a line at xa's own place,
    and either no tick row (of three or more) on it or one ticked at xa's
    ticks (80% of its ticks within 1 pt of them, three or more: -012's
    0.7 pt ticks)?  Then it
    is the shared axis drawn again for the upper panel, unlabelled.  A
    line ticked elsewhere is a scale of its own (mpl-shared-axes: a panel
    with other unlabelled ticks takes no scale)."""
    ticks = list(xa.get("tick_pos") or ())
    # (rows of three ticks or more: the frame's two corners are no row)
    rows = [b.get("tick_pos") or () for b in page.axis_facts.bare_axes
            if b["orient"] == "x" and abs(b["pos"] - pp) <= 1.0 and len(b.get("tick_pos") or ()) >= _COPY_MIN_TICKS]

    def agrees(row: Sequence[float]) -> bool:
        n = sum(1 for t in row if any(abs(t - u) <= 1.0 for u in ticks))
        return n >= _COPY_MIN_TICKS and n >= _COPY_AGREE * len(row)
    if rows and not any(agrees(r) for r in rows):
        return False
    return any(abs(l2 - lo) <= 2.0 and abs(h2 - hi) <= 2.0 and abs(p2 - xa["pos"]) <= 2.0
               for l2, h2, p2 in list(page.axis_facts.dark_lines[0]) + list(page.axis_facts.all_lines[0]))
