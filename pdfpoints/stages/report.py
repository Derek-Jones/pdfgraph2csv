"""After the rows are made: the record of why each graph exists, axis
titles for the meta file, and the graphs numbered across the document.
"""

from __future__ import annotations

import math
import re

from ..model import Axis, Box, Graph, Picture, Text, text_of
from ..output.meta import RunInfo
from ..graphs.lookup import facet_grid
from ..graphs.twin_axes import axis_title
from ..marks.image_marks import one_value
from ..roles import FIRM
from typing import Callable, TYPE_CHECKING

if TYPE_CHECKING:
    from ..output.rows import Row
    from ..page import Page




def why_lines(pno: int, graphs: list[Graph]) -> list[str]:
    """The record of why each graph of a page exists, one line a graph:
    the graph steps that made it (graphs.GRAPH_STEPS) and, for each of its
    axes, the detectors that made it (axes.DETECTORS), its kind of scale
    and its labels - "page 1 graph 3: corner_pairs; x: tickless, nominal,
    5 labels; y: ticks, linear, 4 labels".  Graphs without points (no
    number) are listed as "graph -".  PDFPOINTS_WHY=FILE writes these
    lines; the regression tests keep them next to each expected output, so
    that a change in a graph names the step behind it."""
    out = []
    for g in graphs:
        parts = ["page %d graph %s: %s" % (pno, g["no"] if g["no"] else "-", g.get("made_by", "?"))]
        for k in ("x", "y", "x2", "y2"):
            a = g[k] if k in g else None
            if not a:
                continue
            m = a["map"]
            parts.append("%s: %s, %s, %d labels%s" % (
                k, a.get("made_by", "?"), m.get("kind", "?"), len(a.get("labels") or ()),
                ", shared" if a.get("shared") else ""))
        out.append("; ".join(parts))
    return out


_NAME_CENTRE_FRAC = 0.25  # an axis title centred on its axis within 25% of its length
_NAME_WIDTH_FRAC = 1.5    # and at most 1.5 times as long
_NAME_WORDS_MAX = 12      # an axis title has at most 12 words
_NAME_CAPTION = re.compile(r"(?i)\s*(fig(ure|\.)?|table)\s*\d")


def _gap_to(r: Box, t: Text) -> float:
    """Distance from text t's centre to box r (0 inside)."""
    b = t["bbox"]
    cx, cy = 0.5 * (b[0] + b[2]), 0.5 * (b[1] + b[3])
    return math.hypot(max(r[0] - cx, 0.0, cx - r[2]), max(r[1] - cy, 0.0, cy - r[3]))


def axis_names(pno: int, graphs: list[Graph], texts: list[Text], info: RunInfo, *, page: Page | None = None) -> None:
    """The description (title) of each numbered graph's x and y axes, for
    --namecol: info.axis_names[(page, graph)] = (x name, y name), ""
    where there is none.  The words beside the axis beyond its tick labels
    (twin.axis_title), centred on the axis (within 25% of its length) and
    at most 1.5 times as long: not the tag of the panel below
    (2610.30307v1-003's "LAGGING", set flush left) nor a line of notes
    under the figure ("Sources: ...").  A facet grid's axes span the whole
    grid, their labels those of every cell (graphs/facets.py): not the next
    grid's strip names (Strategies of Deception UnderLies-016).  Words
    nearer another graph than this one are that graph's (the next grid's
    title and strips); a figure caption ("Fig. 5. ...", 2308.08991-009)
    or a line of more than 12 words ("Source: ...") is no title."""
    names = info.axis_names
    grids = {}
    for g in graphs:
        if g["no"] and g.get("facet"):
            grids.setdefault(g["facet"]["grid"], []).append(g)
    done = set()
    for g in graphs:
        if not g["no"] or (pno, g["no"]) in done or g.get("radial"):
            continue                      # (polar, radar, ternary: no x and y axis titles)
        done.add((pno, g["no"]))
        cells = grids.get(facet_grid(g), [g])
        x0 = min(c["rect"][0] for c in cells)
        y0 = min(c["rect"][1] for c in cells)
        x1 = max(c["rect"][2] for c in cells)
        y1 = max(c["rect"][3] for c in cells)
        own = {id(c) for c in cells}
        others = [h["rect"] for h in graphs if id(h) not in own]
        box = (x0, y0, x1, y1)
        got: list[str] = []
        for k in ("x", "y"):
            axes: list[Axis] = [c[k] for c in cells]
            a: Axis = {**min(axes, key=lambda a: a["pos"]),
                       "labels": [lab for a in axes for lab in a.get("labels") or ()]}
            if a["orient"] == "x":
                a["lo"], a["hi"], mid = x0, x1, 0.5 * (y0 + y1)
            else:
                a["lo"], a["hi"], mid = y0, y1, 0.5 * (x0 + x1)
            words = [t for t in axis_title(a, texts, -1 if a["pos"] <= mid else 1) if text_of(t).strip() and
                     not any(_gap_to(r, t) < _gap_to(box, t) for r in others)]
            j = 0 if a["orient"] == "x" else 1          # along the axis
            span = a["hi"] - a["lo"]
            if words:
                lo = min(t["bbox"][j] for t in words)
                hi = max(t["bbox"][j + 2] for t in words)
                if abs(0.5 * (lo + hi) - 0.5 * (a["lo"] + a["hi"])) > _NAME_CENTRE_FRAC * span or \
                        hi - lo > _NAME_WIDTH_FRAC * span:
                    words = []
            name = " ".join(text_of(t).strip() for t in words)
            if _NAME_CAPTION.match(name) or len(name.split()) > _NAME_WORDS_MAX:
                name = ""
            if name and page is not None and page.roles is not None:
                page.roles.claim_texts(words, "axis title", FIRM, "axis_names")
            got.append(name)
        names[(pno, g["no"])] = (got[0], got[1])


def renumber_graphs(graphs: list[Graph], rows: list[Row], info: RunInfo) -> None:
    """Number the graphs that have rows 1, 2, 3 ... through the document,
    in the order found; a graph without points gets no number (its meta
    record shows none).  The numbers given while reading the page (and
    shown in debug output) count every graph found: in
    Statistical_Test_Coverage_for_Linux the graphs of pages 6, 8 and 11
    give no points, and the CSV's graphs were numbered 2 and 4."""
    used = {r["graph"] for r in rows}
    new = {}
    grid_no = {}
    for g in graphs:
        if g["no"] in used:
            # (the cells of one facet grid are one graph: graphs/facets.py)
            grid = facet_grid(g)
            if grid is not None and grid in grid_no:
                new[g["no"]] = grid_no[grid]
            else:
                info.out_no += 1
                new[g["no"]] = info.out_no
                if grid is not None:
                    grid_no[grid] = info.out_no
            g["no"] = new[g["no"]]
        else:
            g["no"] = 0                 # (no rows: no number, written "")
    for r in rows:
        r["graph"] = new[r["graph"]]
    if grid_no:
        rows.sort(key=lambda r: r["graph"])       # (stable: each cell's rows in order)


_PIC_COVER = 0.2      # a picture over a fifth of a plot or more
_PIC_INSIDE = 0.5     # half of it or more inside the plot (grown by 5%)
_PIC_GROW = 0.05
_PIC_HEAT = 0.9       # (filling 90% of it: --heatmap reads it as a heat map)


def warn_pictures(pno: int, graphs: list[Graph], pictures: list[Picture], heatmap: bool, warn: Callable[[str], None]) -> None:
    """Warn of a picture inside a plot: most likely many data points
    drawn as one image (matplotlib's rasterized=True, a dense scatter or
    density plot exported as a bitmap), whose points are not read - a
    picture covering a fifth of the plot or more, half of it or more
    inside the plot box (grown by 5% each way).  Not a picture read as a
    heat map with --heatmap (filling 90% of the plot: colourbar.image_tiles).
    Made for mpl-rasterised."""
    for g in graphs:
        x0, y0, x1, y1 = g["rect"]
        pw, ph = x1 - x0, y1 - y0
        area = pw * ph
        if area <= 0:
            continue
        gx0, gy0, gx1, gy1 = x0 - _PIC_GROW * pw, y0 - _PIC_GROW * ph, x1 + _PIC_GROW * pw, y1 + _PIC_GROW * ph
        for pic in pictures:
            bx0, by0, bx1, by1 = pic["box"]
            pa = (bx1 - bx0) * (by1 - by0)
            w = min(bx1, gx1) - max(bx0, gx0)
            h = min(by1, gy1) - max(by0, gy0)
            if pa <= 0 or w <= 0 or h <= 0 or w * h < _PIC_INSIDE * pa:
                continue
            cover = min(1.0, (min(bx1, x1) - max(bx0, x0)) * (min(by1, y1) - max(by0, y0)) / area) \
                if min(bx1, x1) > max(bx0, x0) and min(by1, y1) > max(by0, y0) else 0.0
            if cover < _PIC_COVER:
                continue
            if heatmap and cover >= _PIC_HEAT and not g.get("radial"):
                continue                  # (read as a heat map's tiles)
            if one_value(pic["xobj"]):
                continue                  # (a plain box, no points: boxer 45)
            which = "page %d graph %s" % (pno, g["no"]) if g["no"] else "page %d, a graph with no points" % pno
            hint = " (--heatmap reads a picture filling the plot as a heat map)" \
                if cover >= _PIC_HEAT and not heatmap else ""
            warn("%s: a picture covers %d%% of its plot, most likely many data points drawn as "
                 "one image (rasterised); they are not read%s" % (which, round(100 * cover), hint))
            break
