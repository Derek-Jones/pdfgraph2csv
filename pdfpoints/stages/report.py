"""After the rows are made: the record of why each graph exists, axis
titles for the meta file, and the graphs numbered across the document.
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, Callable, cast

from ..geometry import (
    exact_sum,
    mid_point,
    overlap_area,
    path_bbox,
    rect_area,
    union_box,
)
from ..graphs.figures import describe, page_figures
from ..graphs.lookup import facet_grid
from ..graphs.twin_axes import axis_title
from ..model import (
    Axis,
    Box,
    GraphGeometry,
    GraphOut,
    Orient,
    Path,
    Picture,
    Point,
    Text,
    axes_of,
    axis_copy,
    label_box,
)
from ..normalise.outlined_text.glyphs import sliver_paths
from ..observe import found
from ..output.meta import RunInfo
from ..output.row_record import panel_key
from ..read.images import one_value
from ..text.axis_ends import end_description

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
        for k, a in axes_of(g):
            m = a["map"]
            parts.append(f'{k}: {a.get("made_by", "?")}, {m["kind"]}, {len(a["labels"])} labels{(", shared" if a.get("shared") else "")}')
        if told.get(i):
            parts.append("figure: " + ", ".join(told[i]))
        if g.get("checks"):
            # (what a well-read graph shows and this one does not:
            # graphs.invariants, stages.validate)
            parts.append("checks: " + ", ".join(g["checks"]))
        out.append("; ".join(parts))
    return out


def _axis_brief(a: Axis) -> str:
    """One axis as the why lines give it: "y: ticks, linear, 4 labels"."""
    m = a["map"]
    return f'{a["orient"]}: {a.get("made_by", "?")}, {m["kind"]}, {len(a["labels"])} labels'


def _axis_key(a: Axis) -> tuple[str, float, float, float]:
    return (a["orient"], round(a["pos"], 1), round(a["lo"], 1), round(a["hi"], 1))


def unpaired_lines(pno: int, axes: Sequence[Axis], graphs: Sequence[GraphGeometry]) -> list[str]:
    """What a page's axes came to, for the record of why each graph exists
    (with PDFPOINTS_PROVENANCE, for pdf-stress): "page 3 none: only y axes;
    y: ticks, linear, 4 labels" when no graph was made, the reason first -
    no axis, only x axes, only y axes, or axes not paired; else "page 3
    unpaired: x: tickless, nominal, 1 labels" for the axes no graph took.
    pdf-stress names the step of a missing graph by it (seed 14's 311
    cases of "graph none found", 23 kinds, were one step)."""
    used = {_axis_key(a) for g in graphs for _k, a in axes_of(g)}
    left = [a for a in axes if _axis_key(a) not in used]
    briefs = "; ".join(_axis_brief(a) for a in left[:6]) + ("; ..." if len(left) > 6 else "")
    if not graphs:
        orients = {a["orient"] for a in axes}
        why = "no axis" if not axes else "only x axes" if orients == {"x"} else \
            "only y axes" if orients == {"y"} else "axes not paired"
        return [f"page {pno} none: {why}" + (f"; {briefs}" if briefs else "")]
    return [f"page {pno} unpaired: {briefs}"] if left else []


_NAME_CENTRE_FRAC = 0.25  # an axis title centred on its axis within 25% of its length
_NAME_WIDTH_FRAC = 1.5    # and at most 1.5 times as long
_NAME_WORDS_MAX = 12      # an axis title has at most 12 words
_NAME_CAPTION = re.compile(r"(?i)\s*(fig(ure|\.)?|table)\s*\d")


def _gap_to(r: Box, t: Text) -> float:
    """Distance from text t's centre to box r (0 inside)."""
    b = t.bbox
    cx, cy = mid_point(b)
    return math.hypot(max(r[0] - cx, 0.0, cx - r[2]), max(r[1] - cy, 0.0, cy - r[3]))


def _with_labels(g: GraphOut) -> Box:
    """A graph's plot with the labels of its own y scale."""
    r = g["rect"]
    return (min([r[0], *(tx.bbox[0] for _p, tx in g["y"]["labels"] if label_box(tx))]), r[1], r[2], r[3])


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
    column (info.twin_names: (top name, right name, a third scale's))."""
    names = info.axis_names
    if page is not None and (words := page.text_facts.legend_words):
        texts = [t for t in texts if (t.text, t.bbox) not in words]
    grids: dict[str | None, list[GraphOut]] = {}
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
        if (parts := g.get("legend_parts")) is not None:
            info.part_names[(pno, g["no"])] = parts.heads
        own = {id(c) for c in cells}
        # (each with the sides that carry no axis title of its own: a graph
        # takes a title beyond its right or top side only with a second
        # scale there)
        others = [(h["rect"], "y2" in h, "x2" in h) for h in graphs if id(h) not in own]
        box = (x0, y0, x1, y1)
        got: list[str] = []
        f = g.get("facet")
        titled = f.get("axis_titles") if f else None
        for i, k in enumerate(("x", "y")):
            axes: list[Axis] = [c["x"] if k == "x" else c["y"] for c in cells]
            # (a lattice of described panels: its shared descriptions -
            # lattice.find_lattices)
            # (or the description at the axis's end: 2001.10488v4-210's "n"
            # and "MS(4)", set there by Mathematica - text.axis_ends)
            end = end_description(g["x"] if k == "x" else g["y"], texts) if titled is None else ""
            # (a title set flush left stands over the y axis too: the graph's,
            # where the axis is described beside it - pdf-stress's 3f58d2b54893)
            if end and k == "y" and end == g.get("title"):
                end = _axis_name(axes, box, others, texts, page) or end
            # (nor over a description set along the axis: 2600821.2600841's
            # "Frequency", under the last line of a paragraph)
            elif end and k == "y" and (along := _axis_name(axes, box, others, texts, page)) and any(t.rotated and t.text and t.text in along for t in texts):
                end = along
            got.append(titled[i] if titled is not None else end or _axis_name(axes, box, others, texts, page))
        names[(pno, g["no"])] = (got[0], got[1])
        if len(cells) > 1 and titled is None:
            _panel_descriptions(pno, cells, graphs, (got[0], got[1]), texts, info, page)
        # (a second scale, along the top or at the right: its column's name)
        if "x2" in g or "y2" in g:
            top = _axis_name([g["x2"]], g["rect"], others, texts, page) if "x2" in g else ""
            # (the next panel's own description, left of its labels, is none
            # of this one's right scale: n9qCEP9fd2QoJRYZr-010's
            # "Throughput, ×100000 (operations/s)"; the scale of a row of
            # panels is described beside the last of them: the user's
            # libprobe-ease-25-009, "Clients (%)")
            right = ""
            for c in cells:
                if "y2" in c and not right:
                    beside = [(_with_labels(h), "y2" in h, "x2" in h) for h in cells if h is not c]
                    right = _axis_name([c["y2"]], c["rect"], others + beside, texts, page)
            outer = _axis_name([g["y3"]], g["rect"], others, texts, page) if "y3" in g else ""
            info.twin_names[(pno, g["no"])] = (top, right, outer)


def _panel_descriptions(pno: int, cells: list[GraphOut], graphs: list[GraphOut], shared: tuple[str, str], texts: list[Text],
                        info: RunInfo, page: Page | None) -> None:
    """The descriptions of a lattice's panels that have one each, not all
    the same (2304.10304v3-007's three scatter plots: mu, sigma and
    "Distance" up their sides)."""
    own: list[list[str]] = []
    for i in range(2):
        named = [_axis_name([c["y"] if i else c["x"]], c["rect"], [(h["rect"], "y2" in h, "x2" in h) for h in graphs if h is not c], texts, page)
                 for c in cells]
        own.append(named if all(named) and len(set(named)) > 1 else [shared[i]] * len(cells))
    if any(len(set(named)) > 1 for named in own):
        for c, x, y in zip(cells, *own):
            info.panel_names[(pno, c["no"], panel_key(c["rect"]))] = (x, y)


def _titled_side(r: Box, right: bool, top: bool, t: Text, orient: Orient) -> bool:
    """May the text t, a y (x) axis title, be the title of the graph whose
    box is r - not beyond r's right (top) side unless r has a second scale
    there (`right`, `top`)?  diss_finalfinal-067's "N/ A", 7.5 pt right of
    the bottom left plot, which has no right scale, and 8.9 pt left of
    its own labels."""
    b = t.bbox
    if orient == "y" and b[0] >= r[2]:
        return right
    if orient == "x" and b[1] >= r[3]:
        return top
    return True


def _axis_name(axes: list[Axis], box: Box, others: list[tuple[Box, bool, bool]], texts: list[Text],
               page: Page | None) -> str:
    """The description of an axis drawn in each of a grid's cells (or of
    one graph's axis: one), the cells spanning `box`, the other graphs on
    the page at `others` (axis_names: not 2610.30307v1-003's panel tag
    nor 2308.08991-009's figure caption)."""
    between = {a["between"].text.strip() for a in axes if "between" in a}
    if len(between) == 1 and all("between" in a for a in axes):
        return between.pop()
    x0, y0, x1, y1 = box
    a = axis_copy(min(axes, key=lambda a: a["pos"]),
                  labels=cast("Any", [lab for a in axes for lab in a["labels"]]))   # (of either kind: only their texts are read)
    if a["orient"] == "x":
        a["lo"], a["hi"], mid = x0, x1, 0.5 * (y0 + y1)
    else:
        a["lo"], a["hi"], mid = y0, y1, 0.5 * (x0 + x1)
    # (the graph's box with its own axes' labels: a title just beyond them
    # may lie nearer the plot of the next graph than its own -
    # diss_finalfinal-067's "CWE-664", 9 pt right of the left plot, 3 pt
    # left of its own labels "0" ... "75", 20 pt left of its own plot)
    own = box
    for lab in [tx for ax in axes for _p, tx in ax["labels"] if label_box(tx)]:
        lb = lab.bbox
        own = union_box((own, lb))
    words = [t for t in axis_title(a, texts, -1 if a["pos"] <= mid else 1) if t.text.strip() and
             not any(_gap_to(r, t) < _gap_to(own, t) and _titled_side(r, right, top, t, a["orient"])
                     for r, right, top in others)]
    j = 0 if a["orient"] == "x" else 1          # along the axis
    span = a["hi"] - a["lo"]
    if words:
        lo = min(t.bbox[j] for t in words)
        hi = max(t.bbox[j + 2] for t in words)
        if abs(0.5 * (lo + hi) - 0.5 * (a["lo"] + a["hi"])) > _NAME_CENTRE_FRAC * span or \
                hi - lo > _NAME_WIDTH_FRAC * span:
            words = []
    # (one description written beside each row of a grid is given once:
    # JSS2023_microservice_evolution-011's "atomic changes", four times)
    each = [t.text.strip() for t in words]
    name = each[0] if len(axes) > 1 and len(set(each)) == 1 else " ".join(each)
    if _NAME_CAPTION.match(name) or len(name.split()) > _NAME_WORDS_MAX:
        name = ""
    if name and page is not None and page.observers:
        found(page, "axis title", words=words)
    return name


def renumber_graphs(graphs: list[GraphOut], rows: list[Row], before: int = 0) -> None:
    """Number a page's graphs that have rows 1, 2, 3 ... in the order
    found, counting from 1 on each page (the user asked for this); a
    graph without points gets no number (its meta record shows none).
    The numbers given while reading the page (and shown in debug output)
    count every graph found on the page, with points or not.  `before`:
    the graphs numbered already, of the page less its figures set sideways
    (stages.turned_parts)."""
    used = {r.graph for r in rows}
    new = {}
    grid_no: dict[str, int] = {}
    out_no = before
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
        r.graph = new[r.graph]
    if grid_no:
        rows.sort(key=lambda r: r.graph)       # (stable: each cell's rows in order)


_PIC_COVER = 0.2      # a picture over a fifth of a plot or more
_PIC_INSIDE = 0.5     # half of it or more inside the plot (grown by 5%)
_PIC_GROW = 0.05
_PIC_HEAT = 0.9       # (filling 90% of it: read as a heat map)


def _picture_cover(g: GraphOut, pictures: list[Picture], tiles: Sequence[Point]) -> tuple[float | None, list[float]]:
    """(the share of g's plot covered by one picture of data drawn
    rasterised, else None; the covers of smaller pictures inside it) -
    warn_pictures' tests."""
    x0, y0, x1, y1 = g["rect"]
    pw, ph = x1 - x0, y1 - y0
    area = pw * ph
    pieces: list[float] = []          # (the cover of each smaller picture inside the plot)
    if area <= 0:
        return None, pieces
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
            if cover > 0 and not one_value(pic["xobj"]):
                pieces.append(cover)
            continue
        if cover >= _PIC_HEAT and not g.get("radial") and \
                any(x0 <= tx <= x1 and y0 <= ty <= y1 for tx, ty in tiles):
            continue                  # (read as a heat map's tiles)
        if one_value(pic["xobj"]):
            continue                  # (a plain box, no points: boxer 45)
        return cover, pieces
    return None, pieces


_FLAT_SLIVERS_MIN = 500   # a plot holding 500 slivers or more of a flattened drawing


def drop_flattened(pno: int, graphs: list[GraphOut], rows: list[Row], paths: list[Path],
                   pictures: list[Picture], warn: Callable[[str], None]) -> list[Row]:
    """The rows of a graph whose plot holds a drawing flattened into
    slivers (normalise.outlined_text.glyphs.sliver_paths: 500 or more of
    them in its box, grown by 5%) dropped, with a warning: what is read
    there is pieces of shapes cut by the flattening, no data
    (Flexible-learning-002: range bars, dots and translucent circles over
    shaded bands, cut into 9000 pieces and seven pictures - violins,
    ridges and squares were made of them)."""
    sliv = sliver_paths(paths, len(pictures))
    if not sliv and not any(g.get("flattened") or g.get("tangled") for g in graphs):
        return rows
    mids = []
    for p in paths:
        if p.idx in sliv:
            b = path_bbox(p)
            mids.append(mid_point(b))
    gone = set()
    for g in graphs:
        x0, y0, x1, y1 = g["rect"]
        gx, gy = _PIC_GROW * (x1 - x0), _PIC_GROW * (y1 - y0)
        n = sum(1 for cx, cy in mids if x0 - gx <= cx <= x1 + gx and y0 - gy <= cy <= y1 + gy)
        # (or lines cut into pieces that could not be told apart: charts.
        # lines.cut, Fine_grainedDataSetAndAnalysi-033's middle panel)
        n = max(n, g.get("flattened", 0))
        if read := g.get("tangled"):
            warn(f"page {pno}, graph {g['no']}: its translucent lines were flattened into {n} pieces; {read} of them "
                 f"are read, the others cross lines of their own colour and can't be told apart")
            continue
        if n >= _FLAT_SLIVERS_MIN or g.get("flattened"):
            gone.add(g["no"])
            warn(f"page {pno}, a graph with no points: its plot is a drawing whose transparency was flattened "
                 f"into {n} pieces of shapes (and pictures); its data are not read")
    return [r for r in rows if r.graph not in gone] if gone else rows


def drop_raster_legends(graphs: list[GraphOut], rows: list[Row], pictures: list[Picture],
                        tiles: Sequence[Point] = ()) -> list[Row]:
    """The rows of a graph whose data are a picture (warn_pictures) and
    that holds nothing read but its legend - legend keys, and lines (a
    legend's line samples name them) - dropped: the picture's points are
    anonymous, so the legend alone says nothing (the user asked for this:
    va_Pietri_Antoine-217's four scatter plots, yang2010-003's bars)."""
    by_graph: dict[int, list[Row]] = {}
    for r in rows:
        by_graph.setdefault(r.graph, []).append(r)
    gone = set()
    for g in graphs:
        rs = by_graph.get(g["no"], [])
        if rs and any(r.legend_key for r in rs) and \
                all(r.legend_key or r.symbol == "line" for r in rs) and \
                _picture_cover(g, pictures, tiles)[0] is not None:
            gone.add(g["no"])
    return [r for r in rows if r.graph not in gone] if gone else rows


def _place(g: GraphOut) -> str:
    """Where a graph with no points, so no number, stands: its title and
    its plot's lower left corner, for a warning's end (variability-ibm-
    2006-004's four pictures, warned of in the same words, were warned of
    once); "" for a numbered graph."""
    if g["no"]:
        return ""
    title = g["title"]
    return f" ({title + ', ' if title else ''}the plot with its corner at {g['rect'][0]:.0f}, {g['rect'][1]:.0f} pt)"


def _others_read(g: GraphOut) -> str:
    """What the warning of an image adds for a numbered graph, one with rows:
    the user asked that it say what of the plot is read."""
    return ".  The other data points, using vector graphics, are read" if g["no"] else ""


def warn_pictures(pno: int, graphs: list[GraphOut], pictures: list[Picture], warn: Callable[[str], None],
                  tiles: Sequence[Point] = ()) -> None:
    """Warn of a picture inside a plot: most likely many data points
    drawn as one image (matplotlib's rasterized=True, a dense scatter or
    density plot exported as a bitmap), whose points are not read - a
    picture covering a fifth of the plot or more, half of it or more
    inside the plot box (grown by 5% each way).  Not a picture read as a
    heat map (filling 90% of the plot, which holds tiles read from a
    picture, `tiles`: heat_tiles.image_tiles).  A picture holding 90% of
    the plot or more counts however far it reaches past it (one picture
    under all five plots of cultural-macroevolution-arcade-video-games-
    007's figure).  Smaller pictures inside the plot that cover a fifth
    of it together, two or more, are warned of as one (Modern_Directional_
    Statistics-054's tiles).
    A plot with no points beside one so warned of, a fifth of it under
    pictures though most of each lies outside it, is one of the same
    drawing cut into tiles (460-016: twelve scatter plots 38 pt high under
    35 tiles 67 pt high).
    Made for mpl-rasterised."""
    left: list[GraphOut] = []
    warned = False
    for g in graphs:
        cover, pieces = _picture_cover(g, pictures, tiles)
        if cover is not None:
            which = f'page {pno} graph {g["no"]}' if g["no"] else f"page {pno}, a graph with no points"
            warn(f"{which}: an image covers {round(100 * cover)}% of the plot, most likely multiple data points merged as "
                 f"an image (rasterised); they are not read{_others_read(g)}{_place(g)}")
            warned = True
        else:
            # (pictures in tiles, none a fifth of the plot, a fifth or more
            # together: Modern_Directional_Statistics-054's contours, five
            # to eight JPEG 2000 tiles in each plot, a few vector pieces)
            if len(pieces) >= 2 and exact_sum(pieces) >= _PIC_COVER:
                which = f'page {pno} graph {g["no"]}' if g["no"] else f"page {pno}, a graph with no points"
                warn(f"{which}: {len(pieces)} images cover {round(100 * min(1.0, exact_sum(pieces)))}% of the plot, most "
                     f"likely multiple data points merged as images (rasterised); they are not read{_others_read(g)}")
                warned = True
            elif not g["no"]:
                left.append(g)
    for g in left if warned else ():
        r = g["rect"]
        under = exact_sum(overlap_area(pic["box"], r) for pic in pictures if not one_value(pic["xobj"])) / max(rect_area(r), 1e-9)
        if under >= _PIC_COVER:
            warn(f"page {pno}, a graph with no points: parts of images cover {round(100 * min(1.0, under))}% of the plot, most "
                 f"likely multiple data points merged as images (rasterised); they are not read{_place(g)}")
