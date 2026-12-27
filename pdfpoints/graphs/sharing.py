"""Panels sharing another panel's axis: stacked panels on the bottom one's
x axis, a row on the first one's y axis, small multiples on one y scale.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..geometry import (
    as_box,
    mid_x,
    mid_y,
    overlap_area,
    path_bbox,
    rect_area,
    rect_of,
    subpath_bbox,
    tolerance,
)
from ..model import Axis, Box, GraphGeometry, Orient, Path, Text, axis_copy, is_nominal
from ..outlined_strokes import thin_stroke
from ..panel_grid import (
    Stretch,
    borrowed,
    column_of,
    row_of,
    same_stretch,
    shared_panel,
    stretches,
)
from ..parts import parts_of
from .common import BARE_MIN_TICKS, END_TOL_FRAC, TICK_TOL_FRAC, TICK_TOL_PT, own_number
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
        if not a["has_line"] or is_nominal(a) or a.get("shared"):
            continue
        span = a["hi"] - a["lo"]
        ttol = tolerance(TICK_TOL_PT, TICK_TOL_FRAC, span)
        etol = max(1.0, END_TOL_FRAC * span)
        want = sorted(a["tick_pos"])
        if len(want) < BARE_MIN_TICKS:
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
            box = (b["pos"], a["lo"], xa["hi"], a["hi"])
            out.append({"x": xa, "y": borrowed(a, box), "rect": box})
    out += _under_strips(out, orphans, page)
    return order_graphs(out) if len(out) > len(graphs) else graphs


_STRIP_ON_PT = 1.0       # a strip's sides and foot on its panel's sides and top within 1 pt (pdf-stress seed 41's ddcb2c908e18: 0.0)
_STRIP_LENGTH_FRAC = 0.01  # panels of a row as wide as each other within 1%
_STRIP_NEXT_FRAC = 0.25  # the next panel within a quarter of a panel's width (ddcb2c908e18: 0.02)


def _under_strips(graphs: list[GraphGeometry], orphans: list[Axis], page: Page) -> list[GraphGeometry]:
    """The panels right of a graph whose y axis is drawn at the first of
    the row only, with neither line nor ticks of their own there: an x axis
    left without a graph, level with the graph's and as long, a strip on
    each plot's top from side to side (ggplot2's theme_classic: pdf-stress
    seed 41's ddcb2c908e18)."""
    out: list[GraphGeometry] = []
    if not orphans:
        return out
    boxes = [r["box"] for r in parts_of(page).rects]

    def strip(x0: float, x1: float, top: float) -> Box | None:
        return next((b for b in boxes if abs(b[0] - x0) <= _STRIP_ON_PT and abs(b[2] - x1) <= _STRIP_ON_PT and abs(b[1] - top) <= _STRIP_ON_PT), None)
    for g in graphs:
        left, (x0, y0, x1, y1) = g["x"], g["rect"]
        wide = x1 - x0
        if is_nominal(g["y"]) or (first := strip(x0, x1, y1)) is None:
            continue
        for xa in sorted((a for a in orphans if a["lo"] > x0), key=lambda a: a["lo"]):
            if abs(xa["pos"] - left["pos"]) > _STRIP_ON_PT or abs((xa["hi"] - xa["lo"]) - wide) > _STRIP_LENGTH_FRAC * wide or \
                    not 0 <= xa["lo"] - x1 <= _STRIP_NEXT_FRAC * wide or (own := strip(xa["lo"], xa["hi"], y1)) is None or \
                    abs(own[3] - first[3]) > _STRIP_ON_PT:
                continue
            box = (xa["lo"], y0, xa["hi"], y1)
            out.append({"x": xa, "y": borrowed(g["y"], box), "rect": box})
            x1 = xa["hi"]
    return out


def stacked_panels(s: GraphSearch) -> None:
    """Stacked panels sharing the bottom one's x axis (stack_on_shared_x)."""
    stack_on_shared_x(s.xs, s.ys, s.pairs, page=s.page)


def row_panels(s: GraphSearch) -> None:
    """A row of panels sharing the first one's y axis (row_on_shared_y)."""
    row_on_shared_y(s.xs, s.ys, s.pairs)


def row_scale_graphs(s: GraphSearch) -> None:
    """Small multiples with one y scale for the row (share_row_scales)."""
    s.graphs = share_row_scales(s.graphs, s.axes, page=s.page)


def frame_twin_graphs(s: GraphSearch) -> None:
    """A drawn plot frame beside a graph, of its size, with no axis of its
    own: a panel on that graph's scales (frame_twins)."""
    s.graphs = frame_twins(s.graphs, s.paths)


_TWIN_FRAME_PT = 1.0    # BayesianModelsCog_ReverseEngMind-114: a frame level with a graph's plot and of its size, within 1 pt (0.1)
_TWIN_REACH_FRAC = 0.5  # BayesianModelsCog_ReverseEngMind-114: right of the plot within half its width (0.32)
_TWIN_MARKS_MIN = 1     # holding a filled mark at least


def frame_twins(graphs: list[GraphGeometry], paths: list[Path]) -> list[GraphGeometry]:
    """A plot frame drawn the size of a graph's plot, level with it on its
    right (within half its width), with marks inside and no graph of its
    own or axis line: a panel on that graph's y scale (marked shared) and
    its x scale moved along to the frame - but only an x scale of no
    labels, numbered from the marks (bars 1, 2, 3), so that nothing is
    read off a scale that is not there.  BayesianModelsCog_ReverseEngMind-
    114: each row's "Bayesian model" bars beside its "Human data" chart,
    in white frames with one stray tick and no labels; the user: one
    lattice with the "Human data" charts, read on the row's y scale.
    Returns the graphs with the new ones added."""
    # (the graphs that may have a twin first: an x scale numbered from its
    # marks, no labels - most pages have none, and no path is looked at)
    twins = [g for g in graphs if not is_nominal(g["y"]) and not g["y"].get("shared") and g["y"]["labels"] and
             not g["x"]["labels"] and g["x"].get("made_by") == "numbered" and g["x"]["map"]["kind"] == "linear"]
    if not twins:
        return graphs
    frames: list[tuple[float, float, float, float]] = []
    for p in paths:
        if not p.fill or len(p.subpaths) != 1 or len(p.subpaths[0].segs) > 5:
            continue
        r = rect_of(p.subpaths[0])
        if r is not None and r[2] - r[0] > 0 and r[3] - r[1] > 0:
            frames.append(r)
    if not frames:
        return graphs
    out = list(graphs)
    for g in twins:
        a, xa = g["y"], g["x"]
        x0, y0, x1, y1 = g["rect"]
        w = x1 - x0
        near = [f for f in frames if abs(f[1] - y0) <= _TWIN_FRAME_PT and abs(f[3] - y1) <= _TWIN_FRAME_PT and
                abs((f[2] - f[0]) - w) <= _TWIN_FRAME_PT and 0 < f[0] - x1 <= _TWIN_REACH_FRAC * w]
        if not near:
            continue
        f = min(near, key=lambda f: f[0])
        if any(overlap_area(h["rect"], f) > 0 for h in out):
            continue
        marks = [p for p in paths if p.fill and p.fill_rgb is not None and min(p.fill_rgb) < 1.0 and
                 f[0] - _TWIN_FRAME_PT <= (b := path_bbox(p))[0] and b[2] <= f[2] + _TWIN_FRAME_PT and
                 f[1] - _TWIN_FRAME_PT <= b[1] and b[3] <= f[3] + _TWIN_FRAME_PT]
        if len(marks) < _TWIN_MARKS_MIN:
            continue
        dx = f[0] - x0
        m = xa["map"]
        if is_nominal(xa) or m["kind"] != "linear":
            continue                      # (none of `twins` is)
        xb = axis_copy(xa, lo=xa["lo"] + dx, hi=xa["hi"] + dx,
                       ticks=xa["ticks"].moved(dx),
                       tick_pos=[u + dx for u in xa["tick_pos"]],
                       map={**m, "b": m["b"] - m["a"] * dx}, shared=True)
        out.append({"x": xb, "y": borrowed(a, f), "rect": (f[0], y0, f[2], y1)})
    return order_graphs(out) if len(out) > len(graphs) else graphs


def strip_cell_graphs(s: GraphSearch) -> None:
    """A panel frame under a strip with no graph of its own: a panel on the
    scales of its column and row (strip_cells)."""
    s.graphs = strip_cells(s.graphs, s.axes, s.texts, page=s.page)


_CELL_SIDE_PT = 1.0       # 460-171: a strip on a frame's top, sides and edges within 1 pt (0.0)
_CELL_SPAN_PT = 2.0       # a row's y axis spanning the frame's height within 2 pt (0.0)
_CELL_TAKEN = 0.5         # a frame half covered by a graph is that graph's
_STRIP_FRAC = 0.25        # a strip a quarter of its panel's height or less (460-171: 0.14)
_STRIP_LIGHT = 0.75       # a strip's fill: every channel 0.75 or more (460-171's peach 0.8)


def strip_cells(graphs: list[GraphGeometry], axes: list[Axis], texts: list[Text], *, page: Page) -> list[GraphGeometry]:
    """Panels of a lattice with axes alternating round the outside (R's
    lattice: column 2's x scale labelled above the strips, row 1's y scale
    right of the last panel - 460-171), each a frame with a light strip
    standing on its top edge: a frame no graph covers becomes a graph on
    the x scale labelled within its column (its labels inside the frame's
    span, above it or below it, the nearest) and the y scale labelled
    across its row (spanning its height, left or right of it, the
    nearest), both marked shared at its sides.  A graph covering most of
    the frame, its box off by more than 1 pt and running on into another
    frame (an axis above the strips paired with the row's), takes the
    frame as its box."""
    pt = parts_of(page)
    # (a strip: a light box with words in it)
    strips = [b for r in pt.rects if r["fill"] is not None and _STRIP_LIGHT <= min(r["fill"]) < 1.0
              for b in (as_box(r["box"]),)
              if any(b[0] <= mid_x(t.bbox) <= b[2] and b[1] <= mid_y(t.bbox) <= b[3] for t in texts)]
    if not strips:
        return graphs
    frames = [f for f in dict.fromkeys(as_box(r["box"]) for r in pt.frames)
              if any(abs(b[0] - f[0]) <= _CELL_SIDE_PT and abs(b[2] - f[2]) <= _CELL_SIDE_PT and
                     abs(b[1] - f[3]) <= _CELL_SIDE_PT and b[3] - b[1] <= _STRIP_FRAC * (f[3] - f[1])
                     for b in strips)]
    if len(frames) < 2:
        return graphs
    xs = [a for a in axes if a["orient"] == "x" and not is_nominal(a) and len(a["labels"]) >= 2]
    ys = [a for a in axes if a["orient"] == "y" and not is_nominal(a) and len(a["labels"]) >= 2]
    out = list(graphs)
    for f in frames:
        area = rect_area(f)
        cover = [g for g in out if overlap_area(g["rect"], f) >= _CELL_TAKEN * area]
        if any(all(abs(u - v) <= _CELL_SIDE_PT for u, v in zip(g["rect"], f)) for g in cover):
            continue
        if cover:
            # (snapped only when its box runs on into another of the frames,
            # and the frame is most of it: not one segment of a stacked bar,
            # a light one with its share written in passing for a strip -
            # 2310.10887-017's charts, each became one 7 by 16 pt segment)
            for g in cover:
                if any(f2 != f and overlap_area(g["rect"], f2) > _CELL_SIDE_PT * (f2[3] - f2[1]) for f2 in frames) and \
                        area >= _CELL_TAKEN * rect_area(g["rect"]):
                    g["rect"] = f
            continue
        xa = min((a for a in xs if all(f[0] - _CELL_SIDE_PT <= c <= f[2] + _CELL_SIDE_PT for (c, _v), _t in a["labels"])),
                 key=lambda a: min(abs(a["pos"] - f[1]), abs(a["pos"] - f[3])), default=None)
        ya = min((a for a in ys if abs(a["lo"] - f[1]) <= _CELL_SPAN_PT and abs(a["hi"] - f[3]) <= _CELL_SPAN_PT),
                 key=lambda a: min(abs(a["pos"] - f[0]), abs(a["pos"] - f[2])), default=None)
        if xa is None or ya is None:
            continue
        out.append({"x": borrowed(xa, f, column_of(f)), "y": borrowed(ya, f), "rect": f})
    return order_graphs(out) if out != graphs else graphs


def grid_cell_graphs(s: GraphSearch) -> None:
    """The cell of a grid of panels with no labels of its own (fill_grid_cells)."""
    used = {id(g["x"]) for g in s.graphs}
    s.graphs = fill_grid_cells(s.graphs, page=s.page, spare=[a for a in s.xs if id(a) not in used and a["has_line"]])


_CELL_PT = 1.0  # the panels of a grid's row or column line up within 1 pt
_CELL_EDGE_FRAC = 0.05  # a cell's tick rows along its edges within 5% of it across
_CELL_COVERED = 0.5     # a cell over half covered by a graph is none (2020.01.30.927558.full-012)


_GROUND_TOP_FRAC = 0.05  # pdf-stress seed 20, bbd7b73fe3d0: a cell's background ends within 5% of its height of the top (0.02, its strip)
_GROUND_MARKS_MIN = 2    # and holds two drawings or more


def _on_ground(cell: Box, page: Page) -> bool:
    """Is a filled rectangle drawn as this cell's background, with
    drawings inside it?"""
    x0, y0, x1, y1 = cell
    found = False
    inside = 0
    for p in page.drawn.paths:
        b = path_bbox(p)
        if p.fill and len(p.subpaths) == 1 and len(p.subpaths[0].segs) <= 5 and \
                abs(b[0] - x0) <= _CELL_PT and abs(b[2] - x1) <= _CELL_PT and abs(b[1] - y0) <= _CELL_PT and \
                abs(b[3] - y1) <= max(_CELL_PT, _GROUND_TOP_FRAC * (y1 - y0)) and rect_of(p.subpaths[0]) is not None:
            found = True
        elif found and x0 < b[0] and b[2] < x1 and y0 < b[1] and b[3] < y1:
            inside += 1
            if inside >= _GROUND_MARKS_MIN:
                return True
    return False


_GRID_SHARE = 0.8      # grid lines at four fifths of a scale's ticks or more (541e6ac91b1e: all 7 and all 6)
_GRID_TICKS_MIN = 2    # of a scale of two ticks or more, five on both together
_GRID_LINES_MIN = 5
_GRID_PAST = 0.25      # and run on past the outer ticks by a quarter of the plot at most (0.15; b40ceda174b6: 0.02)


def _gridded(cell: Box, xs: list[Axis], ys: list[Axis], page: Page) -> bool:
    """Are grid lines drawn across this cell alone, from side to side and
    from foot to top, at the ticks of its column's x scale and its row's
    y scale?"""
    if not xs or not ys:
        return False
    up, level = [], []
    for p in page.drawn.paths:
        for sp in p.subpaths:
            # (or a line converted to its outline: cfa8f9739a17)
            if len(sp.segs) != 1 if p.stroke else thin_stroke(sp) is None:
                continue
            b = subpath_bbox(sp)
            if b[2] - b[0] <= _CELL_PT and -_GRID_PAST * (cell[3] - cell[1]) <= b[1] - cell[1] <= _CELL_PT and \
                    -_CELL_PT <= b[3] - cell[3] <= _GRID_PAST * (cell[3] - cell[1]) and \
                    cell[0] - _CELL_PT <= b[0] <= cell[2] + _CELL_PT:
                up.append(b[0])
            elif b[3] - b[1] <= _CELL_PT and -_GRID_PAST * (cell[2] - cell[0]) <= b[0] - cell[0] <= _CELL_PT and \
                    -_CELL_PT <= b[2] - cell[2] <= _GRID_PAST * (cell[2] - cell[0]) and \
                    cell[1] - _CELL_PT <= b[1] <= cell[3] + _CELL_PT:
                level.append(b[1])
    seen = 0
    for lines, a in ((up, xs[0]), (level, ys[0])):
        ticks = a["tick_pos"] or [c for (c, _v), _t in a["labels"]]
        on = sum(1 for t in ticks if any(abs(t - q) <= _CELL_PT for q in lines))
        if len(ticks) < _GRID_TICKS_MIN or on < _GRID_SHARE * len(ticks):
            return False
        seen += on
    return seen >= _GRID_LINES_MIN


_UPRIGHT_PT = 0.1      # upright within 0.1 pt
_NAMED_TICKS_MIN = 3   # a column of category names: three ticks or more
_FOOT_TICK_PT = 6.0    # a tick hanging from a cell's foot, 6 pt long or less (0bea66188c4d: 3.5)


def _tick_under(cell: Box, at: float, page: Page) -> bool:
    """Is a tick at x = `at`, and no other, set on the cell's foot between
    its sides?"""
    found = {round(b[0], 1) for p in page.drawn.paths if p.stroke for sp in p.subpaths if len(sp.segs) == 1
             for b in (subpath_bbox(sp),) if b[2] - b[0] <= _UPRIGHT_PT and 0 < b[3] - b[1] <= _FOOT_TICK_PT and
             min(abs(b[1] - cell[1]), abs(b[3] - cell[1])) <= _CELL_PT and cell[0] + _CELL_PT < b[0] < cell[2] - _CELL_PT}
    return len(found) == 1 and abs(found.pop() - at) <= _CELL_PT


def fill_grid_cells(graphs: list[GraphGeometry], *, page: Page, spare: Sequence[Axis] = ()) -> list[GraphGeometry]:
    """A grid of panels sharing their scales, labelled only along its left
    column and bottom row, can leave a cell with no labelled axis at all:
    matplotlib's subplots(2, 2, sharex=True, sharey=True) - the user's
    matplotlib-pdf-styles page 62, the top-right panel.  A cell missing
    where the row of one graph meets the column of another (their plot
    boxes lined up within 1 pt) is a graph with the column's x scale and
    the row's y scale, if its own unlabelled tick rows lie along its
    bottom and left edges where those scales' ticks lie (80% of three or
    more within 1 pt: a panel ticked elsewhere has a scale of its own).
    `spare`: x axes no graph has; one on the line of a graph's x axis is a
    column of the grid too, its cells those with grid lines of their own
    at both scales' ticks (pdf-stress seed 20's b40ceda174b6: the y scale
    written at the right of the first column only).  Returns the graphs
    with the new ones added (their axes "shared")."""
    if len(graphs) < 3:
        return graphs

    rows = stretches((row_of(g["rect"]) for g in graphs), _CELL_PT)
    cols = stretches((column_of(g["rect"]) for g in graphs), _CELL_PT)

    def in_column(b: Box, col: Stretch) -> bool:
        return same_stretch(column_of(b), col, _CELL_PT)

    def in_row(b: Box, row: Stretch) -> bool:
        return same_stretch(row_of(b), row, _CELL_PT)
    spare = [a for a in spare if not is_nominal(a) and any(abs(a["pos"] - g["x"]["pos"]) <= _CELL_PT for g in graphs) and
             not any(a["lo"] < c[1] and c[0] < a["hi"] for c in cols)]
    cols.extend((a["lo"], a["hi"]) for a in spare)
    if len(rows) < 2 or len(cols) < 2:
        return graphs

    def ticked(orient: Orient, pos: float, lo: float, hi: float, want: Sequence[float], across: float) -> bool:
        # (the row along its edge, within 5% of the cell across: matplotlib
        # files the tick rows 3.5 pt inside the frame of page 62's cells)
        return any(b["orient"] == orient and abs(b["pos"] - pos) <= tolerance(_CELL_PT, _CELL_EDGE_FRAC, across) and
                   b["lo"] >= lo - _CELL_PT and b["hi"] <= hi + _CELL_PT and _ticks_agree(b["tick_pos"], want)
                   for b in page.axis_facts.bare_axes)
    out = list(graphs)
    for y0, y1 in rows:
        for x0, x1 in cols:
            if any(in_column(g["rect"], (x0, x1)) and in_row(g["rect"], (y0, y1)) for g in out):
                continue
            # (nor a cell over half covered by a graph: a lower row's column
            # under a wider panel above - 2020.01.30.927558.full-012's top
            # right chart over two panels of the row below)
            cell = (x0, y0, x1, y1)
            if any(overlap_area(cell, g["rect"]) > _CELL_COVERED * rect_area(cell) for g in out):
                continue
            # (or a cell on a filled background of its own, the row and the
            # column on theirs: ggplot2's facets with strips and no light
            # fill, the last panel left out, category names up the rows -
            # pdf-stress seed 20's bbd7b73fe3d0)
            # (or with grid lines of its own at the ticks of both scales:
            # matplotlib's grid of stacked bars with no axis lines -
            # pdf-stress seed 21's 541e6ac91b1e)
            own = [a for a in spare if same_stretch((a["lo"], a["hi"]), (x0, x1), _CELL_PT)]
            ground = not own and _on_ground(cell, page) and any(_on_ground(g["rect"], page) for g in graphs) or \
                _gridded(cell, [g["x"] for g in graphs if in_column(g["rect"], (x0, x1))] + own,
                         [g["y"] for g in graphs if in_row(g["rect"], (y0, y1))], page)
            # (or, under a column of one category, one tick under the cell
            # at that category: pdf-stress seed 18's 0bea66188c4d, a bar a
            # panel, "Ant" under the bottom row)
            lone = [g for g in graphs if in_column(g["rect"], (x0, x1)) and is_nominal(g["x"]) and
                    len(g["x"]["ticks"]) == 1 and _tick_under(cell, g["x"]["ticks"][0][0], page)]
            beside = [g for g in graphs if in_row(g["rect"], (y0, y1))
                      and (ground or not is_nominal(g["y"]))]
            # (names under the bottom row too, three or more, each at a tick:
            # pdf-stress seed 1's 95ab6e520cac)
            under = [g for g in graphs if in_column(g["rect"], (x0, x1))
                      and (ground or not is_nominal(g["x"]) or len(g["x"]["tick_pos"]) >= _NAMED_TICKS_MIN or any(g is h for h in lone))]
            if not beside or not (under or own) or (own and not ground):
                continue
            ya0, xa0 = beside[0]["y"], under[0]["x"] if under else own[0]
            if not ground and not ((bool(lone) or ticked("x", y0, x0, x1, xa0["tick_pos"], y1 - y0)) and
                                   ticked("y", x0, y0, y1, ya0["tick_pos"], x1 - x0)):
                continue
            out.append(shared_panel(xa0, ya0, cell))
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
                        is_nominal(ys[j]) and 0 < gap <= _ROW_GAP_FRAC * (xa["hi"] - xa["lo"]))):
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
        if j in used_y or not ya["has_line"] or not ya["labels"]:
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
        if best and not _own_x_line(xs[best[1]], ya, page=page) and not (
                xs[best[1]]["pos"] < ya["lo"] and own_number(xs[best[1]], ya["lo"], page)):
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
_COPY_TICK_PT = 5.0  # a copied line's left end within a tick's length, 5 pt (0bea66188c4d: 3.5)
_COPY_AGREE = 0.8    # 80% of them agreeing


def _ticks_agree(row: Sequence[float], want: Sequence[float]) -> bool:
    """Does a row of ticks repeat the ticks `want`: three or more, and 80%
    of the row, within 1 pt of them?"""
    n = sum(1 for t in row if any(abs(t - u) <= 1.0 for u in want))
    return n >= _COPY_MIN_TICKS and n >= _COPY_AGREE * len(row)


def _copy_of_axis_line(lo: float, hi: float, pp: float, xa: Axis, *, page: Page) -> bool:
    """Is the horizontal line lo...hi at height pp a copy of the line under
    x axis xa - the same ends (within 2 pt) as a line at xa's own place,
    and either no tick row (of three or more) on it or one ticked at xa's
    ticks (80% of its ticks within 1 pt of them, three or more: -012's
    0.7 pt ticks)?  Then it
    is the shared axis drawn again for the upper panel, unlabelled.  A
    line ticked elsewhere is a scale of its own (mpl-shared-axes: a panel
    with other unlabelled ticks takes no scale)."""
    ticks = list(xa["tick_pos"])
    # (rows of three ticks or more: the frame's two corners are no row)
    # (of the line itself: one tick under each of three panels side by
    # side is no row - 0bea66188c4d)
    rows = [r for b in page.axis_facts.bare_axes if b["orient"] == "x" and abs(b["pos"] - pp) <= 1.0
            for r in ([t for t in b["tick_pos"] if lo - 1 <= t <= hi + 1],) if len(r) >= _COPY_MIN_TICKS]
    if rows and not any(_ticks_agree(r, ticks) for r in rows):
        return False
    # (one of them run on past the corner by the y axis's tick at its foot:
    # pdf-stress seed 18's 0bea66188c4d, 3.5 pt)
    return any(abs(l2 - lo) <= _COPY_TICK_PT and abs(h2 - hi) <= 2.0 and abs(p2 - xa["pos"]) <= 2.0
               for l2, h2, p2 in list(page.axis_facts.dark_lines[0]) + list(page.axis_facts.all_lines[0]))

