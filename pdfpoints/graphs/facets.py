"""Facet grids (ggplot2's facet_grid): panels in rows and columns, a strip
naming each column along the top and a strip naming each row down the
right side, the x axis drawn under the bottom row only and the y axis left
of the first column only (Strategies of Deception UnderLies-016: four
grids of bar charts, columns all ... some, rows cooperative / unstrategic /
strategic).  Every cell is a graph read against its column's x axis and
its row's y axis; the cells of one grid are reported as one graph whose
category values carry the strips' names ("win,all,cooperative").
"""

import re

from ..parts import parts_of
from .lookup import order_graphs


_STRIP_THIN = 0.35     # a strip is at most 0.35 as thick as it is long
_STRIP_SAME_PT = 0.5   # the strips of a row (or column) line up within 0.5 pt
_STRIPS_MIN = 2        # a grid has two column strips or more
_COLUMN_GAP = 2.0      # the columns of a grid within 2 strip thicknesses of each other
_TITLE_REACH = 3.0     # its title within 3 strip thicknesses above the strips
_PANEL_LETTER = re.compile(r"^\(?[A-Za-z0-9]\)?$")


def facet_graphs(s):
    """Facet grids (find_facet_grids): a graph for every cell, each tagged
    with its grid and the names of its column and row."""
    s.graphs = add_facet_graphs(s.graphs, s.axes, s.texts, page=s.page)


def _inside(t, b):
    x0, y0, x1, y1 = t["bbox"]
    cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    return b[0] <= cx <= b[2] and b[1] <= cy <= b[3]


def _strip_name(b, texts):
    """The words in strip `b`, in reading order (down a turned strip)."""
    words = [t for t in texts if (t.get("text") or "").strip() and _inside(t, b)]
    if b[3] - b[1] > b[2] - b[0]:
        words.sort(key=lambda t: -t["bbox"][3])
    else:
        words.sort(key=lambda t: t["bbox"][0])
    return " ".join(t["text"].strip() for t in words)


def _lines_of(blocks, k):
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


def find_facet_grids(texts, *, page):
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
    if len(flat) < _STRIPS_MIN or not tall:
        return []
    grids = []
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
    return grids


def _grid_title(cols, rows, texts):
    """The line of words just above the column strips (within three strip
    thicknesses), across the grid, a panel letter "(A)" left out."""
    top, thick = cols[0][3], cols[0][3] - cols[0][1]
    x0, x1 = cols[0][0], rows[0][2]
    cand = [t for t in texts if (t.get("text") or "").strip() and not t.get("rotated") and
            top - 0.5 <= t["bbox"][1] <= top + _TITLE_REACH * thick and
            x0 <= 0.5 * (t["bbox"][0] + t["bbox"][2]) <= x1 and
            not _PANEL_LETTER.match(t["text"].strip())]
    if not cand:
        return ""
    low = min(t["bbox"][1] for t in cand)
    line = sorted((t for t in cand if t["bbox"][1] - low <= 0.5 * (t.get("size") or thick)),
                  key=lambda t: t["bbox"][0])
    return " ".join(t["text"].strip() for t in line)


def add_facet_graphs(graphs, axes, texts, *, page):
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
    for gi, grid in enumerate(grids):
        thick = grid["cols"][0][0][3] - grid["cols"][0][0][1]
        tol = max(1.0, 0.5 * thick)
        cells = [((cb[0], rb[1], cb[2], rb[3]), cn, rn)
                 for rb, rn in grid["rows"] for cb, cn in grid["cols"]]

        def holder(cell):
            for g in out:
                r = g["rect"]
                cx, cy = 0.5 * (r[0] + r[2]), 0.5 * (r[1] + r[3])
                if cell[0] - tol <= cx <= cell[2] + tol and cell[1] - tol <= cy <= cell[3] + tol:
                    return g
            return None

        if not any(holder(c[0]) for c in cells):
            continue
        for cell, cn, rn in cells:
            g = holder(cell)
            if g is None:
                xs = [a for a in axes if a["orient"] == "x" and a["lo"] >= cell[0] - tol and
                      a["hi"] <= cell[2] + tol and a["pos"] <= cell[1] + tol]
                ys = [a for a in axes if a["orient"] == "y" and a["lo"] >= cell[1] - tol and
                      a["hi"] <= cell[3] + tol and a["pos"] <= cell[0] + tol]
                if not xs or not ys:
                    continue
                xa = max(xs, key=lambda a: a["pos"])
                ya = max(ys, key=lambda a: a["pos"])
                if abs(xa["pos"] - cell[1]) > tol:
                    xa = dict(xa, pos=cell[1], labels=[], shared=True)
                if abs(ya["pos"] - cell[0]) > tol:
                    ya = dict(ya, pos=cell[0], labels=[], shared=True)
                g = {"x": xa, "y": ya, "rect": (xa["lo"], ya["lo"], xa["hi"], ya["hi"])}
                out.append(g)
            g["facet"] = {"grid": "%d.%d" % (page.number, gi), "names": [cn, rn], "title": grid["title"]}
    return order_graphs(out) if len(out) > len(graphs) else out
