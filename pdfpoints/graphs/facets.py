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
from typing import TYPE_CHECKING, TypedDict

from ..model import Axis, Box, GraphGeometry, GraphText, Line, Text, text_of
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
    if b[3] - b[1] > b[2] - b[0]:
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
    cols: list[tuple[Box, str]]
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
    flat = [b for b in blocks if 0 < b[3] - b[1] <= _STRIP_THIN * (b[2] - b[0]) and _strip_name(b, texts)]
    tall = [b for b in blocks if 0 < b[2] - b[0] <= _STRIP_THIN * (b[3] - b[1]) and _strip_name(b, texts)]
    if len(flat) < _STRIPS_MIN:
        return []
    grids: list[FacetGrid] = []
    for line in _lines_of(flat, 1):
        thick = line[0][3] - line[0][1]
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
        thick = line[0][3] - line[0][1]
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


def _grid_title(cols: list[Box], rows: list[Box], texts: list[Text]) -> str:
    """The line of words just above the column strips (within three strip
    thicknesses), across the grid, a panel letter "(A)" left out."""
    top, thick = cols[0][3], cols[0][3] - cols[0][1]
    x0, x1 = cols[0][0], (rows[0][2] if rows else cols[-1][2])
    cand = [t for t in texts if (t.get("text") or "").strip() and not t.get("rotated") and
            top - 0.5 <= t["bbox"][1] <= top + _TITLE_REACH * thick and
            x0 <= 0.5 * (t["bbox"][0] + t["bbox"][2]) <= x1 and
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
    if not grids:
        return graphs
    out = list(graphs)
    tagged: dict[int, list[tuple[Box, GraphGeometry]]] = {}
    for gi, grid in enumerate(grids):
        thick = grid["cols"][0][0][3] - grid["cols"][0][0][1]
        tol = max(1.0, 0.5 * thick)
        one_row = not grid["rows"]
        if one_row:
            # (column strips only: the row runs from the strips down to the
            # x axes under them, the highest one lying within the grid)
            gx0, gx1, sb = grid["cols"][0][0][0], grid["cols"][-1][0][2], grid["cols"][0][0][1]
            under = [a["pos"] for a in axes if a["orient"] == "x" and a["pos"] < sb - tol and
                     a["lo"] >= gx0 - tol and a["hi"] <= gx1 + tol]
            if not under:
                continue
            grid["rows"] = [((gx1, max(under), gx1, sb), None)]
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
                cx, cy = 0.5 * (r[0] + r[2]), 0.5 * (r[1] + r[3])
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
                    xa = {**xa, "pos": cell[1], "labels": [], "shared": True}
                if abs(ya["pos"] - cell[0]) > tol:
                    ya = {**ya, "pos": cell[0], "labels": [], "shared": True}
                g = {"x": xa, "y": ya, "rect": (xa["lo"], ya["lo"], xa["hi"], ya["hi"])}
                out.append(g)
            g["facet"] = {"grid": f"{page.number}.{gi}", "names": [n for n in (cn, rn) if n is not None],
                          "title": grid["title"]}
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
            w = last["rect"][2] - last["rect"][0]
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
            w = last["rect"][2] - last["rect"][0]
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
