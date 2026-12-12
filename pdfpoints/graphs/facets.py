"""Facet grids (ggplot2's facet_grid): panels in rows and columns, a strip
naming each column along the top and a strip naming each row down the
right side, the x axis drawn under the bottom row only and the y axis left
of the first column only (Strategies of Deception UnderLies-016: four
grids of bar charts, columns all ... some, rows cooperative / unstrategic /
strategic).  Every cell is a graph read against its column's x axis and
its row's y axis; the cells of one grid are reported as one graph whose
category values carry the strips' names ("win,all,cooperative").
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from typing import TYPE_CHECKING, TypedDict

from ..geometry import height, mid_x, mid_y, width
from ..model import (
    Axis,
    Box,
    GraphGeometry,
    GraphText,
    Labelled,
    LabelPairs,
    Line,
    Text,
    axis_copy,
    new_axis,
    text_of,
)
from ..parse import parse_number
from ..parts import parts_of
from .lookup import order_graphs

if TYPE_CHECKING:
    from ..page import Page
    from . import GraphSearch


_STRIP_THIN = 0.35     # a strip is at most 0.35 as thick as it is long
_STRIP_SAME_PT = 0.5   # the strips of a row (or column) line up within 0.5 pt
_STRIPS_MIN = 2        # a grid has two column strips or more
_COLUMN_GAP = 2.0      # the columns of a grid within 2 strip thicknesses of each other
_TITLE_REACH = 3.0     # its title within 3 strip thicknesses above the strips
_PANEL_LETTER = re.compile(r"^\(?[A-Za-z0-9]\)?$")


def facet_graphs(s: GraphSearch) -> None:
    """Facet grids (find_facet_grids): a graph for every cell, each tagged
    with its grid and the names of its column and row."""
    s.graphs = add_facet_graphs(s.graphs, s.axes, s.texts, page=s.page)


def _inside(t: Text, b: Box) -> bool:
    x0, y0, x1, y1 = t["bbox"]
    cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    return b[0] <= cx <= b[2] and b[1] <= cy <= b[3]


def _strip_name(b: Box, texts: list[Text]) -> str:
    """The words in strip `b`, in reading order (down a turned strip)."""
    words = [t for t in texts if (t.get("text") or "").strip() and _inside(t, b)]
    if height(b) > width(b):
        words.sort(key=lambda t: -t["bbox"][3])
    else:
        words.sort(key=lambda t: t["bbox"][0])
    return " ".join(text_of(t).strip() for t in words)


def _lines_of(blocks: list[Box], k: int) -> list[list[tuple]]:
    """Blocks grouped by their extent across direction k (0: the same
    x0, x1 - a column of row strips; 1: the same y0, y1 - a row of column
    strips), each group sorted along the other direction."""
    groups = []
    for b in sorted(blocks, key=lambda b: (b[k], b[k + 2])):
        for gr in groups:
            if abs(gr[0][k] - b[k]) <= _STRIP_SAME_PT and abs(gr[0][k + 2] - b[k + 2]) <= _STRIP_SAME_PT:
                gr.append(b)
                break
        else:
            groups.append([b])
    j = 1 - k
    return [sorted(gr, key=lambda b: b[j]) for gr in groups]


class FacetGrid(TypedDict):
    """A facet grid's strips (find_facet_grids): column strips with their
    names, row strips with theirs (a one-row grid's row has no strip and
    no name), and the grid's title."""
    cols: list[tuple[Box, str | None]]
    rows: list[tuple[Box, str | None]]
    title: str


def find_facet_grids(texts: list[Text], *, page: Page) -> list[FacetGrid]:
    """Facet grids from the page's light blocks holding words: a row of two
    or more column strips (level, thin, one above each panel, each within
    two strip thicknesses of the next) and a run of row strips (likewise)
    (upright, thin) whose top meets the column strips'
    bottom and whose left side meets the last column strip's right end
    (within half a strip's thickness, at least 1 pt).  Returns
    [{"cols": [(box, name)], "rows": [(box, name)], "title": str}]."""
    if page.drawn is None:
        return []
    blocks = [tuple(b) for bs in parts_of(page).light_rects.values() for b in bs]
    blocks = list(dict.fromkeys(blocks))
    flat = [b for b in blocks if 0 < height(b) <= _STRIP_THIN * (width(b)) and _strip_name(b, texts)]
    tall = [b for b in blocks if 0 < width(b) <= _STRIP_THIN * (height(b)) and _strip_name(b, texts)]
    if len(flat) < _STRIPS_MIN:
        return []
    grids: list[FacetGrid] = []
    for line in _lines_of(flat, 1):
        thick = height(line[0])
        tol = max(1.0, 0.5 * thick)
        for column in _lines_of(tall, 0):
            # (the rows: the run of strips down from the one meeting the
            # column strips, each within two strip thicknesses of the next -
            # grids one above another share one column of strips)
            column = sorted(column, key=lambda b: -b[3])
            top = next((i for i, b in enumerate(column) if abs(b[3] - line[0][1]) <= tol), None)
            if top is None:
                continue
            j = top
            while j + 1 < len(column) and column[j][1] - column[j + 1][3] <= _COLUMN_GAP * thick:
                j += 1
            rows = column[top:j + 1]
            # (the columns: the run of strips ending at the row strips, each
            # within two strip thicknesses of the next - grids side by side
            # share one line of strips)
            end = next((i for i, b in enumerate(line) if abs(rows[0][0] - b[2]) <= tol), None)
            if end is None:
                continue
            i = end
            while i > 0 and line[i][0] - line[i - 1][2] <= _COLUMN_GAP * thick:
                i -= 1
            cols = line[i:end + 1]
            if len(cols) < _STRIPS_MIN:
                continue
            grids.append({"cols": [(b, _strip_name(b, texts)) for b in cols],
                          "rows": [(b, _strip_name(b, texts)) for b in rows],
                          "title": _grid_title(cols, rows, texts)})
    # a row of column strips with no row strips (one row of panels, as
    # facet_wrap or a one-row facet_grid draws it: s10664-022-10192-9-024's
    # seven projects AS ... XD): a grid of one row, its height found from
    # the axes (add_facet_graphs)
    used = {b for g in grids for b, _ in g["cols"]}
    # (a strip of a short name is not thin, but level with thin ones, of
    # their height, it is one of their row: s10664-022-10192-9-024's "UG")
    level = flat + [b for b in blocks if b not in flat and _strip_name(b, texts) and
                    any(abs(b[1] - f[1]) <= _STRIP_SAME_PT and abs(b[3] - f[3]) <= _STRIP_SAME_PT for f in flat)]
    for line in _lines_of(level, 1):
        thick = height(line[0])
        run: list[Box] = []
        for b in line + [None]:              # (None closes the last run)
            if b is not None and b not in used and (not run or b[0] - run[-1][2] <= _COLUMN_GAP * thick):
                run.append(b)
                continue
            if len(run) >= _STRIPS_MIN:
                # (no title of its own: the words above may be the page's
                # running head)
                grids.append({"cols": [(q, _strip_name(q, texts)) for q in run], "rows": [], "title": ""})
            run = [b] if b is not None and b not in used else []
    return grids


_SIDE_STRIPS_MIN = 2     # a column of row strips beside one column of panels: 2 strips or more
_SIDE_GAP_PT = 2.0       # the strips (and panels) of the column within 2 pt of each other
_SIDE_MEET_PT = 1.0      # each panel's frame level with its strip and ending on it, within 1 pt
_SIDE_LIGHT = (0.6, 0.95)  # strips filled light grey (outlined or not)
_SIDE_THIN_FRAC = 0.6    # a side strip under 0.6 of its panel's width (phd-thesis-048: 0.42; 16016-065: Stata panels side by side, 1.0)


def _box(b: Sequence[float]) -> Box:
    """Four numbers as a Box."""
    return (b[0], b[1], b[2], b[3])


_ABOVE_PT = 3.0   # a column strip over a panel: its foot within 3 pt above the panel's top


def _strip_above(f: Box, blocks: list[Box], texts: list[Text]) -> bool:
    """Is a light strip holding words standing on frame f's top (its foot
    within 3 pt above it, over half f's width, flatter than tall)?"""
    return any(0 <= b[1] - f[3] <= _ABOVE_PT and width(b) > height(b) and
               min(b[2], f[2]) - max(b[0], f[0]) > 0.5 * width(f) for b in blocks)


def _side_strip_grids(texts: list[Text], *, page: Page) -> list[FacetGrid]:
    """Facet grids of one column of panels, each named by a strip down its
    right side and none along the top (ggplot2's facet_grid(rows ~ .)):
    phd-thesis-048's sixteen panels of horizontal bars, Alloc ... Volatile
    Put, the x axis under the last one only.  The strips: light filled
    rectangles holding words, of one left and right side (within 0.5 pt),
    stacked within 2 pt of each other, two or more, each beside a stroked
    frame level with it whose right side meets its left one (within 1 pt),
    the strip under 0.6 of the frame's width (phd-thesis-048's long
    method names: 0.42; 16016-065: the
    light panels of a Stata figure's right column, B and D, beside the
    frames of A and C, are panels, not strips naming them).  One column,
    unnamed (its box the frames' span across)."""
    if page.drawn is None:
        return []
    pt = parts_of(page)
    blocks: list[Box] = list(dict.fromkeys(_box(r["box"]) for r in pt.rects
                                           if r["fill"] is not None and _SIDE_LIGHT[0] <= min(r["fill"]) <= _SIDE_LIGHT[1]))
    blocks = [b for b in blocks if _strip_name(b, texts)]
    if len(blocks) < _SIDE_STRIPS_MIN:
        return []
    blocks_all = list(blocks)
    frames = [_box(r["box"]) for r in pt.frames]
    grids: list[FacetGrid] = []
    for column in _lines_of(blocks, 0):
        column = sorted(column, key=lambda b: -b[3])
        run: list[tuple[Box, Box]] = []
        for b in column + [None]:                  # (None closes the last run)
            f = None if b is None else next(
                (f for f in frames if abs(f[1] - b[1]) <= _SIDE_MEET_PT and abs(f[3] - b[3]) <= _SIDE_MEET_PT and
                 abs(f[2] - b[0]) <= _SIDE_MEET_PT and f[0] < b[0] - (b[2] - b[0]) and
                 b[2] - b[0] <= _SIDE_THIN_FRAC * (f[2] - f[0])), None)
            if b is not None and f is not None and (not run or run[-1][0][1] - b[3] <= _SIDE_GAP_PT):
                run.append((b, f))
                continue
            # (a column strip over the top panel: the run is the row strips
            # of a two-way grid, its last column - Liyanage_PhD-051's
            # Residual Risk, Mean Bias, Variance down the right of 3 x 6
            # panels under zlib ... freetype - whose panels are graphs of
            # their own, not one column)
            if len(run) >= _SIDE_STRIPS_MIN and not _strip_above(run[0][1], blocks_all, texts):
                x0 = min(f[0] for _b, f in run)
                x1 = max(f[2] for _b, f in run)
                y0, y1 = min(f[1] for _b, f in run), max(f[3] for _b, f in run)
                cols: list[tuple[Box, str | None]] = [((x0, y0, x1, y1), None)]
                # (columns of panels further left, a frame level with each
                # row's: the strips name their rows too, each column named
                # by the turned title left of it - ICSE24_Extrapolation-
                # 009's figure 7a, relative bias left of the differences)
                more = _columns_left(run, frames, x0)
                if more:
                    cols = [(c, None) for c in more] + cols
                    cols = [(c, _column_title(c, cols[i - 1][0][2] if i else None, texts))
                            for i, (c, _n) in enumerate(cols)]
                grids.append({"cols": cols,
                              "rows": [(sb, _strip_name(sb, texts)) for sb, _f in run], "title": ""})
            run = [(b, f)] if b is not None and f is not None else []
    return grids


_COLUMN_LEFT_GAP_FRAC = 0.5  # a column further left: within half a panel's width of the next (ICSE24_Extrapolation-009)


def _columns_left(run: list[tuple[Box, Box]], frames: list[Box], x0: float) -> list[Box]:
    """Columns of panels left of a side-strip column `run` [(strip, frame)]
    whose left side is x0: frames level with every row's frame (within
    1 pt), each column within half a panel's width of the next; their
    boxes, left to right ([] for none)."""
    out: list[Box] = []
    left = x0
    w = min(f[2] - f[0] for _b, f in run)
    while True:
        found = []
        for _b, f in run:
            g = max((q for q in frames if abs(q[1] - f[1]) <= _SIDE_MEET_PT and abs(q[3] - f[3]) <= _SIDE_MEET_PT and
                     q[2] < left and left - q[2] <= _COLUMN_LEFT_GAP_FRAC * w), key=lambda q: q[2], default=None)
            if g is None:
                return out
            found.append(g)
        box = (min(q[0] for q in found), min(q[1] for q in found), max(q[2] for q in found), max(q[3] for q in found))
        out.insert(0, box)
        left = box[0]


def _column_title(col: Box, prev_right: float | None, texts: list[Text]) -> str | None:
    """A column's name: the turned words (its y axis title) left of it,
    right of the column before (if any), their middle level with the
    column's span - the longest such line; None if there is none."""
    cand = [t for t in texts if text_of(t).strip() and t.get("rotated") and
            abs(abs(t.get("angle") or 0.0) - 90.0) < 1.0 and t["bbox"][2] <= col[0] and
            (prev_right is None or t["bbox"][0] >= prev_right) and col[1] <= mid_y(t["bbox"]) <= col[3] and
            parse_number(text_of(t).strip()) is None]
    if not cand:
        return None
    return text_of(max(cand, key=lambda t: len(text_of(t).strip()))).strip()


def _grid_title(cols: list[Box], rows: list[Box], texts: list[Text]) -> str:
    """The line of words just above the column strips (within three strip
    thicknesses), across the grid, a panel letter "(A)" left out."""
    top, thick = cols[0][3], height(cols[0])
    x0, x1 = cols[0][0], (rows[0][2] if rows else cols[-1][2])
    cand = [t for t in texts if (t.get("text") or "").strip() and not t.get("rotated") and
            top - 0.5 <= t["bbox"][1] <= top + _TITLE_REACH * thick and
            x0 <= mid_x(t["bbox"]) <= x1 and
            not _PANEL_LETTER.match(text_of(t).strip())]
    if not cand:
        return ""
    low = min(t["bbox"][1] for t in cand)
    line = sorted((t for t in cand if t["bbox"][1] - low <= 0.5 * (t.get("size") or thick)),
                  key=lambda t: t["bbox"][0])
    return " ".join(text_of(t).strip() for t in line)


def add_facet_graphs(graphs: list[GraphGeometry], axes: list[Axis], texts: list[Text], *, page: Page) -> list[GraphGeometry]:
    """Each cell of a facet grid (a column strip's span across, a row
    strip's span up) that holds no graph becomes one: its x axis that of
    its column (the nearest x axis below the cell within the column's
    span), its y axis that of its row (the nearest y axis left of the cell
    within the row's span), both marked "shared" and moved to the cell's
    sides.  A grid with no graph in any cell is left alone.  Every cell's
    graph is tagged "facet": its grid, the column's and row's names and
    the grid's title."""
    grids = find_facet_grids(texts, page=page)
    side = _side_strip_grids(texts, page=page)
    grids += side
    if not grids:
        return graphs
    out = list(graphs)
    tagged: dict[int, list[tuple[Box, GraphGeometry]]] = {}
    for gi, grid in enumerate(grids):
        thick = grid["cols"][0][0][3] - grid["cols"][0][0][1]
        # (side strips: the column's box is the panels' span, no strip; its
        # cells stand under 1 pt apart)
        tol = _SIDE_MEET_PT if grid in side else max(1.0, 0.5 * thick)
        one_row = not grid["rows"]
        if one_row:
            # (column strips only: the row runs from the strips down to the
            # x axes under them, the highest one lying within the grid)
            gx0, gx1, sb = grid["cols"][0][0][0], grid["cols"][-1][0][2], grid["cols"][0][0][1]
            # (no deeper than the strips of a grid below it in its span: a
            # facet_wrap's upper row, its x axis shared and unlabelled, ran
            # down to the lower row's axis and took its panels -
            # mpl-combo-facet-log)
            floor = max((b[3] for other in grids if other is not grid for b, _n in other["cols"]
                         if b[3] < sb - tol and b[0] < gx1 and gx0 < b[2]), default=None)
            under = [a["pos"] for a in axes if a["orient"] == "x" and a["pos"] < sb - tol and
                     a["lo"] >= gx0 - tol and a["hi"] <= gx1 + tol and (floor is None or a["pos"] >= floor - tol)]
            foot = max(under) if under else floor
            if foot is None:
                continue
            grid["rows"] = [((gx1, foot, gx1, sb), None)]
        cells = [((cb[0], rb[1], cb[2], rb[3]), cn, rn)
                 for rb, rn in grid["rows"] for cb, cn in grid["cols"]]
        # (one row of panels on one y scale, labelled left of the first:
        # the axis each cell is read against)
        row_y = None
        if one_row:
            c0 = cells[0][0]
            lefts = [a for a in axes if a["orient"] == "y" and a.get("labels") and a["map"]["kind"] != "nominal" and
                     a["pos"] <= c0[0] + tol and a["lo"] < c0[3] and c0[1] < a["hi"]]
            row_y = max(lefts, key=lambda a: a["pos"]) if lefts else None

        def holder(cell: Box, tol: float = tol) -> GraphGeometry | None:
            for g in out:
                r = g["rect"]
                cx, cy = mid_x(r), mid_y(r)
                if cell[0] - tol <= cx <= cell[2] + tol and cell[1] - tol <= cy <= cell[3] + tol:
                    return g
            return None

        if not any(holder(c[0]) for c in cells):
            continue
        if one_row:
            # (strips over panels: a cell's graph spans its strip, sides
            # within half a strip's thickness, for half the cells or more -
            # not a line of highlighted words over a plot: 2308.16729-015's
            # "Overhead on resources usage (RQ4)")
            fits = sum(1 for c, _n, _r in cells if (h := holder(c)) is not None and
                       abs(h["rect"][0] - c[0]) <= tol and abs(h["rect"][2] - c[2]) <= tol)
            if fits * 2 < len(cells):
                grid["rows"] = []
                continue
        for cell, cn, rn in cells:
            g = holder(cell)
            if g is not None and row_y is not None and g["y"] is not row_y and g["y"].get("labels") and \
                    sum(1 for _, tx in g["y"]["labels"]
                        if any(c[0] + 0.5 < tx["center"][0] < c[2] - 0.5 for c, _n, _r in cells)) * 2 > len(g["y"]["labels"]):
                # (a "scale" read from numbers inside the cells - the values
                # printed in its bars or the panel's before it, 12% 16% 18% -
                # gives way to the row's; a free scale labelled in the gap
                # left of its own panel stays: 2308.16729-015's facets)
                sy: Axis = {**row_y, "pos": cell[0], "labels": [], "shared": True}
                g["y"] = sy
                g["rect"] = (g["rect"][0], sy["lo"], g["rect"][2], sy["hi"])
            if g is None:
                xs = [a for a in axes if a["orient"] == "x" and a["lo"] >= cell[0] - tol and
                      a["hi"] <= cell[2] + tol and a["pos"] <= cell[1] + tol]
                ys = [a for a in axes if a["orient"] == "y" and a["lo"] >= cell[1] - tol and
                      a["hi"] <= cell[3] + tol and a["pos"] <= cell[0] + tol]
                if grid in side:
                    # (side strips: the x axis under the column, running on
                    # under the strips; a panel of one or two names, too few
                    # for an axis, read from the words left of it)
                    xs = [a for a in axes if a["orient"] == "x" and a["lo"] <= cell[0] + tol and
                          a["hi"] >= cell[2] - tol and a["pos"] <= cell[1] + tol and a["map"]["kind"] != "nominal"]
                    if not ys:
                        ys = _side_names_axis(cell, texts)
                if not xs and ys and one_row:
                    # (a panel of two categories, too few for an axis of
                    # its own: read with two in the grid, on the line at
                    # its foot - s10664-022-10192-9-024's "UG", Bug and Story)
                    xs = _cell_category_axis(cell, axes, tol, page=page)
                if not xs or not ys:
                    continue
                xa = max(xs, key=lambda a: a["pos"])
                ya = row_y if row_y is not None else max(ys, key=lambda a: a["pos"])
                if abs(xa["pos"] - cell[1]) > tol:
                    xa = axis_copy(xa, pos=cell[1], labels=[], shared=True)
                if abs(ya["pos"] - cell[0]) > tol:
                    ya = axis_copy(ya, pos=cell[0], labels=[], shared=True)
                g = {"x": xa, "y": ya, "rect": (xa["lo"], ya["lo"], xa["hi"], ya["hi"])}
                out.append(g)
            g["facet"] = {"grid": f"{page.number}.{gi}", "names": [n for n in (cn, rn) if n is not None],
                          "title": grid["title"], "x_names": [cn] if cn is not None else [],
                          "y_names": [rn] if rn is not None else []}
            tagged.setdefault(gi, []).append((cell, g))
    _join_stacked_rows(grids, tagged, page=page)
    return order_graphs(out) if len(out) > len(graphs) else out


def _join_stacked_rows(grids: list[FacetGrid], tagged: dict[int, list[tuple[Box, GraphGeometry]]], *,
                       page: Page) -> None:
    """Rows of panels each named by its own strip, stacked so that every
    panel of the upper row ends on a strip of the lower one (within half a
    strip's thickness, at least 1 pt), the columns lined up (likewise),
    are one grid (R's lattice, facet_wrap: 460-066's 2 x 2 districts, one
    plot the user counts as one)."""
    rows = sorted((gi for gi, g in enumerate(grids) if gi in tagged and all(rn is None for _, rn in g["rows"])),
                  key=lambda gi: -grids[gi]["cols"][0][0][3])
    for a, b in zip(rows, rows[1:]):
        ca, cb = grids[a]["cols"], grids[b]["cols"]
        thick = ca[0][0][3] - ca[0][0][1]
        tol = max(1.0, 0.5 * thick)
        if len(ca) != len(cb) or any(abs(p[0][0] - q[0][0]) > tol or abs(p[0][2] - q[0][2]) > tol
                                     for p, q in zip(ca, cb)):
            continue
        above = {round(c[0], 1): g for c, g in tagged[a]}
        if len(above) != len(ca) or any(
                abs(g["rect"][1] - q[3]) > tol for (q, _n), g in zip(cb, (above[k] for k in sorted(above)))):
            continue
        ga = tagged[a][0][1]["facet"]["grid"]
        for _c, g in tagged[b]:
            g["facet"]["grid"] = ga
        tagged[a] = tagged[a] + tagged[b]


_SIDE_NAME_GAP_PT = 8.0  # a side-strip panel's names: ending within 8 pt left of it


def _side_names_axis(cell: Box, texts: list[Text]) -> list[Axis]:
    """The category y axis of a side-strip panel that has none (too few
    names for an axis: phd-thesis-048's "allocateInstance" alone beside
    Alloc, four names beside Class): the words (no numbers) ending within
    8 pt left of the panel, their middles within its height, each a
    category at its middle.  [] when there are none."""
    names = sorted((t for t in texts if (t.get("text") or "").strip() and not t.get("rotated") and
                    parse_number(text_of(t).strip()) is None and
                    cell[0] - _SIDE_NAME_GAP_PT <= t["bbox"][2] <= cell[0] and cell[1] < mid_y(t["bbox"]) < cell[3]),
                   key=lambda t: mid_y(t["bbox"]))
    if not names:
        return []
    labelled: list[Labelled] = [((mid_y(t["bbox"]), text_of(t).strip()), t) for t in names]
    ticks: list[tuple[float, str]] = [(c, str(n)) for (c, n), _t in labelled]
    ax = new_axis({"orient": "y", "pos": cell[0], "lo": cell[1], "hi": cell[3], "has_line": True,
                   "made_by": "side_names", "ticks": LabelPairs.of(labelled), "labels": labelled,
                   "tick_pos": [c for c, _n in ticks],
                   "map": {"kind": "nominal", "ticks": ticks, "a": 0.0, "b": 0.0, "n": len(ticks), "resid": 0.0,
                           "range": 1.0}})
    return [ax]


_CELL_PAIR_MIN = 2       # a facet cell's category axis: 2 labels or more


def _cell_category_axis(cell: Box, axes: list[Axis], tol: float, *, page: Page) -> list[Axis]:
    """A category x axis for a facet cell that has none, on the page line
    at the cell's foot (within `tol`, along the cell), its labels two or
    more (axes.categories.category_label_ticks_axis with least=2); [] if
    none is found."""
    from ..axes.categories import category_label_ticks_axis
    lines = page.axis_facts.all_lines[0]
    foot = [ln for ln in lines if abs(ln[2] - cell[1]) <= tol and ln[0] <= cell[0] + tol and ln[1] >= cell[2] - tol]
    if not foot:
        return []
    ln = min(foot, key=lambda q: abs(q[2] - cell[1]))
    n0 = len(axes)
    if not category_label_ticks_axis("x", Line(max(ln[0], cell[0]), min(ln[1], cell[2]), ln[2]), axes, False,
                                     page=page, least=_CELL_PAIR_MIN):
        return []
    return axes[n0:]


_ROW_SAME_PT = 1.0       # unnamed facet panels: their plots level within 1 pt
_ROW_GAP_FRAC = 0.25     # side by side, gaps under a quarter of a panel's width


def _category_names(g: GraphGeometry) -> list[str]:
    """The names along a graph's category x axis, in order ([] for an x
    axis of numbers)."""
    m = g["x"]["map"]
    return [str(n) for _, n in m.get("ticks") or ()] if m["kind"] == "nominal" else []


def unnamed_facet_grids(graphs: list[GraphText], *, page: Page) -> list[GraphText]:
    """A row of facet panels with no strips naming them: two or more
    graphs side by side (their plots level within 1 pt, each beginning
    within a quarter of its width after the one before), every one with a
    category x axis of the same names in the same order, the later ones on
    the first one's y scale (the same mapping, with no labels of their
    own).  They are one graph, as a facet grid is (find_facet_grids), each
    panel named by its number from the left: "encoding error,2"
    (2401.16228v1-004: ggplot facets of the research and CRAN datasets,
    told apart only by colour; the user called the figure one bar graph).
    Graphs already in a facet grid are left alone, and so are panels with
    a title (named panels: 2020.01.30.927558.full-030's E1 ... E8), so this
    runs once the titles are known (pipeline.extract_page)."""

    def same_scale(a: GraphGeometry, b: GraphGeometry) -> bool:
        ma, mb = a["y"]["map"], b["y"]["map"]
        return (ma["kind"] == mb["kind"] and ma["kind"] in ("linear", "log") and
                abs(ma["a"] - mb["a"]) <= 1e-9 * max(abs(ma["a"]), 1.0) and
                abs(ma["b"] - mb["b"]) <= 1e-6 * max(abs(ma["b"]), 1.0))
    cand = sorted((g for g in graphs if not g.get("facet") and not g.get("title") and len(_category_names(g)) >= 2),
                  key=lambda g: g["rect"][0])
    used: set[int] = set()
    for i, first in enumerate(cand):
        if id(first) in used or not first["y"].get("labels"):
            continue
        row = [first]
        for g in cand[i + 1:]:
            last = row[-1]
            w = width(last["rect"])
            if id(g) in used or abs(g["rect"][1] - first["rect"][1]) > _ROW_SAME_PT or \
                    abs(g["rect"][3] - first["rect"][3]) > _ROW_SAME_PT or \
                    not 0 <= g["rect"][0] - last["rect"][2] <= _ROW_GAP_FRAC * w or \
                    _category_names(g) != _category_names(first) or not same_scale(g, first) or \
                    (g["y"].get("labels") and g["y"] is not first["y"] and not g["y"].get("shared")):
                continue
            row.append(g)
        if len(row) < 2:
            continue
        for k, g in enumerate(row, 1):
            used.add(id(g))
            g["facet"] = {"grid": f"{page.number}.u{i}", "names": [str(k)], "title": ""}
    return graphs


_TITLED_GAP_FRAC = 0.5   # titled panels of one scale: gaps under half a panel's width


def titled_facet_rows(graphs: list[GraphText], *, page: Page) -> list[GraphText]:
    """Bar panels side by side, each with a title of its own, read on one
    y scale labelled beside the first only, every one with a category x
    axis of the same names in the same order: one graph, each panel named
    by its title (2411.16433v1-050: "A. Semantic Similarity (§7.1.1)",
    "B. Lexical Overlap (§7.1.2)", "C. Implausible Prime (§7.2)" over
    panels of ACT, PASS, PO, DO, the scale 0 ... 4 left of A only; the user
    called the figure one bar graph).  Panels with scales of their own stay
    apart (2020.01.30.927558.full-030's E1 ... E8)."""
    cand = sorted((g for g in graphs if not g.get("facet") and g.get("title") and len(_category_names(g)) >= 2),
                  key=lambda g: g["rect"][0])
    used: set[int] = set()
    for i, first in enumerate(cand):
        if id(first) in used or not first["y"].get("labels") or first["y"]["pos"] > first["rect"][0] + 1.0:
            continue
        row = [first]
        for g in cand[i + 1:]:
            last = row[-1]
            w = width(last["rect"])
            if id(g) in used or abs(g["rect"][1] - first["rect"][1]) > _ROW_SAME_PT or \
                    abs(g["rect"][3] - first["rect"][3]) > _ROW_SAME_PT or \
                    not 0 < g["rect"][0] - last["rect"][2] <= _TITLED_GAP_FRAC * w or \
                    _category_names(g) != _category_names(first) or g["y"] is not first["y"] or g["title"] in [r["title"] for r in row]:
                continue
            row.append(g)
        if len(row) < 2:
            continue
        for g in row:
            used.add(id(g))
            g["facet"] = {"grid": f"{page.number}.t{i}", "names": [g["title"]], "title": "",
                          "series": True}
    return graphs


_PANEL_STRIP_PT = 3.0     # a strip over (or beside) a panel within 3 pt of its side (ICSE24_Extrapolation-009)
_PANEL_SPAN_FRAC = 0.9    # spanning 90% of it, its column (row) the panels over 90% within its span
_PANEL_TOUCH_PT = 0.5     # (or overlapping it by 0.5 pt: drawn on its side)


def strip_named_panels(graphs: list[GraphText], texts: list[Text], *, page: Page) -> None:
    """Panels that stay graphs of their own (each with its own scale, so no
    facet grid joins them) named by the strips of their grid: a light
    strip holding words (outlined or not) just over the top panel of a
    column names every panel of that column, and one just right of the
    last panel of a row every panel of that row (ICSE24_Extrapolation-009's
    figure 8: alpha, beta over two columns of five panels, freetype2 ...
    readelf down the right; 2510.06844v1-028, Liyanage_PhD-051).  The
    names are written with the values, as a top or right axis's are (the
    user's rule): `strip_names` {"x": column, "y": row}."""
    if page.drawn is None:
        return
    pt = parts_of(page)
    strips = [b for b in dict.fromkeys(_box(r["box"]) for r in pt.rects
                                       if r["fill"] is not None and _SIDE_LIGHT[0] <= min(r["fill"]) <= _SIDE_LIGHT[1])
              if _strip_name(b, texts)]
    # (strips are thin and come in sets: two or more in a line, of one
    # thickness - not a legend or a note box holding words over a plot,
    # 2205.01842-004's, 2017_End-of-Moores-Law-002's)
    level = [b for b in strips if height(b) <= _STRIP_THIN * width(b)]
    upright = [b for b in strips if width(b) <= _STRIP_THIN * height(b)]
    strips = [b for b in level if sum(1 for q in level if abs(q[1] - b[1]) <= _STRIP_SAME_PT and
                                      abs(q[3] - b[3]) <= _STRIP_SAME_PT) >= _STRIPS_MIN] + \
             [b for b in upright if sum(1 for q in upright if abs(q[0] - b[0]) <= _STRIP_SAME_PT and
                                        abs(q[2] - b[2]) <= _STRIP_SAME_PT) >= _STRIPS_MIN]
    if not strips:
        return
    # (each graph's box without the strips lying inside it along its top
    # and right side: a grid's top right panel, its axes running on under
    # both strips, takes them in - Liyanage_PhD-051's zlib panels)
    def trimmed(r: Box) -> Box:
        x0, y0, x1, y1 = r
        for b in strips:
            if r[0] - _PANEL_TOUCH_PT <= b[0] and b[2] <= r[2] + _PANEL_TOUCH_PT and \
                    r[1] - _PANEL_TOUCH_PT <= b[1] and b[3] <= r[3] + _PANEL_TOUCH_PT:
                if width(b) > height(b) and abs(b[3] - r[3]) <= _PANEL_TOUCH_PT:
                    y1 = min(y1, b[1])
                elif height(b) > width(b) and abs(b[2] - r[2]) <= _PANEL_TOUCH_PT:
                    x1 = min(x1, b[0])
        return (x0, y0, x1, y1)
    rects = {id(g): trimmed(g["rect"]) for g in graphs}
    # (the nearest strip over a panel, or right of it, names it: the
    # lowest strips first, the leftmost - multiparty-tangrams-005's strip
    # row over each row of panels)
    strips.sort(key=lambda b: b[1] if width(b) > height(b) else b[0])
    panels = [g for g in graphs if not g.get("facet")]

    def across(a: tuple[float, float], b: tuple[float, float]) -> bool:
        over = min(a[1], b[1]) - max(a[0], b[0])
        return over >= _PANEL_SPAN_FRAC * (a[1] - a[0]) and over >= _PANEL_SPAN_FRAC * (b[1] - b[0])
    for b in strips:
        flat = width(b) > height(b)
        name = _strip_name(b, texts)
        if flat:
            # (over a panel: its foot on the panel's top)
            if not any(-_PANEL_TOUCH_PT <= b[1] - (r := rects[id(g)])[3] <= _PANEL_STRIP_PT and
                       across((b[0], b[2]), (r[0], r[2])) for g in graphs):
                continue
            for g in panels:
                r = rects[id(g)]
                if r[3] <= b[1] + _PANEL_STRIP_PT and across((b[0], b[2]), (r[0], r[2])):
                    g.setdefault("strip_names", {}).setdefault("x", name)
        else:
            # (beside a panel: its left side on the panel's right)
            if not any(-_PANEL_TOUCH_PT <= b[0] - (r := rects[id(g)])[2] <= _PANEL_STRIP_PT and
                       across((b[1], b[3]), (r[1], r[3])) for g in graphs):
                continue
            for g in panels:
                r = rects[id(g)]
                if r[2] <= b[0] + _PANEL_STRIP_PT and across((b[1], b[3]), (r[1], r[3])):
                    g.setdefault("strip_names", {}).setdefault("y", name)
