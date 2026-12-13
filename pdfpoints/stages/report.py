"""After the rows are made: the record of why each graph exists, axis
titles for the meta file, and the graphs numbered across the document.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from typing import TYPE_CHECKING, Callable

from ..geometry import mid_x, mid_y
from ..graphs.figures import describe, page_figures
from ..graphs.lookup import facet_grid
from ..graphs.twin_axes import axis_title
from ..model import Axis, Box, GraphOut, Picture, Point, Text, axis_copy, text_of
from ..observe import found
from ..output.meta import RunInfo
from ..read.images import one_value

if TYPE_CHECKING:
    from ..output.row_record import Row
    from ..page import Page




def why_lines(pno: int, graphs: list[GraphOut]) -> list[str]:
    """The record of why each graph of a page exists, one line a graph:
    the graph steps that made it (graphs.GRAPH_STEPS) and, for each of its
    axes, the detectors that made it (axes.DETECTORS), its kind of scale
    and its labels - "page 1 graph 3: corner_pairs; x: tickless, nominal,
    5 labels; y: ticks, linear, 4 labels".  Graphs without points (no
    number) are listed as "graph -".  PDFPOINTS_WHY=FILE writes these
    lines; the regression tests keep them next to each expected output, so
    that a change in a graph names the step behind it."""
    out = []
    # (the composites each graph is part of that its axes do not show: a
    # broken axis's stretches, an inset - graphs.figures)
    told: dict[int, list[str]] = {}
    for f in page_figures(list(graphs)):
        if f["kind"] in ("broken_axis", "inset"):
            for i in f["members"]:
                told.setdefault(i, []).append(describe(f))
    for i, g in enumerate(graphs):
        parts = [f'page {pno} graph {(g["no"] if g["no"] else "-")}: {g.get("made_by", "?")}']
        for k in ("x", "y", "x2", "y2"):
            a = g[k] if k in g else None  # noqa: SIM401 - keeps the TypedDict value type
            if not a:
                continue
            m = a["map"]
            parts.append(f'{k}: {a.get("made_by", "?")}, {m.get("kind", "?")}, {len(a.get("labels") or ())} labels{(", shared" if a.get("shared") else "")}')
        if told.get(i):
            parts.append("figure: " + ", ".join(told[i]))
        if g.get("checks"):
            # (what a well-read graph shows and this one does not:
            # graphs.invariants, stages.validate)
            parts.append("checks: " + ", ".join(g["checks"]))
        out.append("; ".join(parts))
    return out


_NAME_CENTRE_FRAC = 0.25  # an axis title centred on its axis within 25% of its length
_NAME_WIDTH_FRAC = 1.5    # and at most 1.5 times as long
_NAME_WORDS_MAX = 12      # an axis title has at most 12 words
_NAME_CAPTION = re.compile(r"(?i)\s*(fig(ure|\.)?|table)\s*\d")


def _gap_to(r: Box, t: Text) -> float:
    """Distance from text t's centre to box r (0 inside)."""
    b = t["bbox"]
    cx, cy = mid_x(b), mid_y(b)
    return math.hypot(max(r[0] - cx, 0.0, cx - r[2]), max(r[1] - cy, 0.0, cy - r[3]))


def axis_names(pno: int, graphs: list[GraphOut], texts: list[Text], info: RunInfo, *, page: Page | None = None) -> None:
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
    or a line of more than 12 words ("Source: ...") is no title.  A
    second scale's too, along the top or at the right: the name of its
    column (info.twin_names: (top name, right name))."""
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
            got.append(_axis_name(axes, box, others, texts, page))
        names[(pno, g["no"])] = (got[0], got[1])
        # (a second scale, along the top or at the right: its column's name)
        if "x2" in g or "y2" in g:
            top = _axis_name([g["x2"]], g["rect"], others, texts, page) if "x2" in g else ""
            right = _axis_name([g["y2"]], g["rect"], others, texts, page) if "y2" in g else ""
            info.twin_names[(pno, g["no"])] = (top, right)


def _axis_name(axes: list[Axis], box: Box, others: list[Box], texts: list[Text], page: Page | None) -> str:
    """The description of an axis drawn in each of a grid's cells (or of
    one graph's axis: one), the cells spanning `box`, the other graphs on
    the page at `others` (axis_names: not 2610.30307v1-003's panel tag
    nor 2308.08991-009's figure caption)."""
    x0, y0, x1, y1 = box
    a = axis_copy(min(axes, key=lambda a: a["pos"]),
                  labels=[lab for a in axes for lab in a.get("labels") or ()])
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
    if name and page is not None and page.observers:
        found(page, "axis title", words=words)
    return name


def renumber_graphs(graphs: list[GraphOut], rows: list[Row]) -> None:
    """Number a page's graphs that have rows 1, 2, 3 ... in the order
    found, counting from 1 on each page (the user asked for this); a
    graph without points gets no number (its meta record shows none).
    The numbers given while reading the page (and shown in debug output)
    count every graph found on the page, with points or not."""
    used = {r["graph"] for r in rows}
    new = {}
    grid_no = {}
    out_no = 0
    for g in graphs:
        if g["no"] in used:
            # (the cells of one facet grid are one graph: graphs/facets.py)
            grid = facet_grid(g)
            if grid is not None and grid in grid_no:
                new[g["no"]] = grid_no[grid]
            else:
                out_no += 1
                new[g["no"]] = out_no
                if grid is not None:
                    grid_no[grid] = out_no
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
_PIC_HEAT = 0.9       # (filling 90% of it: read as a heat map)


def warn_pictures(pno: int, graphs: list[GraphOut], pictures: list[Picture], warn: Callable[[str], None],
                  tiles: Sequence[Point] = ()) -> None:
    """Warn of a picture inside a plot: most likely many data points
    drawn as one image (matplotlib's rasterized=True, a dense scatter or
    density plot exported as a bitmap), whose points are not read - a
    picture covering a fifth of the plot or more, half of it or more
    inside the plot box (grown by 5% each way).  Not a picture read as a
    heat map (filling 90% of the plot, which holds tiles read from a
    picture, `tiles`: colourbar.image_tiles).  A picture holding 90% of
    the plot or more counts however far it reaches past it (one picture
    under all five plots of cultural-macroevolution-arcade-video-games-
    007's figure).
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
            holds = w > 0 and h > 0 and (min(bx1, x1) - max(bx0, x0)) * (min(by1, y1) - max(by0, y0)) >= _PIC_HEAT * area
            if pa <= 0 or w <= 0 or h <= 0 or (w * h < _PIC_INSIDE * pa and not holds):
                continue
            cover = min(1.0, (min(bx1, x1) - max(bx0, x0)) * (min(by1, y1) - max(by0, y0)) / area) \
                if min(bx1, x1) > max(bx0, x0) and min(by1, y1) > max(by0, y0) else 0.0
            if cover < _PIC_COVER:
                continue
            if cover >= _PIC_HEAT and not g.get("radial") and \
                    any(x0 <= tx <= x1 and y0 <= ty <= y1 for tx, ty in tiles):
                continue                  # (read as a heat map's tiles)
            if one_value(pic["xobj"]):
                continue                  # (a plain box, no points: boxer 45)
            which = f'page {pno} graph {g["no"]}' if g["no"] else f"page {pno}, a graph with no points"
            warn(f"{which}: a picture covers {round(100 * cover)}% of its plot, most likely many data points drawn as "
                 f"one image (rasterised); they are not read")
            break
