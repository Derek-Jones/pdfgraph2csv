"""Box plots: boxes, medians, whiskers, also boxes of no length (violins:
violins.py).
"""

from __future__ import annotations

import collections
import math
from collections.abc import Sequence
from typing import NamedTuple, TypedDict, get_args

from ..colours import is_grey
from ..geometry import (
    exact_sum,
    height,
    longer_side,
    median,
    mid_point,
    mid_x,
    path_bbox,
    same_box,
    single_line,
    subpath_bbox,
    swap_xy,
    tolerance,
    traced_box,
    vertices,
    width,
)
from ..model import (
    RGB,
    Box,
    GraphOut,
    LetterShape,
    Orient,
    Path,
    Point,
    Pt,
    Segs,
    Shape,
    Subpath,
    Symbol,
    is_nominal,
    resolve_named_tuple,
)
from ..outlined_strokes import pen_strokes
from ..scope import once_a_page
from ..shapes import subpath_shape
from ..spatial import SortedIndex
from .frame import Frame, frame_of

# a letter-value (boxen) plot's boxes beyond the fourths (charts.letters):
# the eighths, sixteenths, ... - lv-8-lower is the 12.5th percentile,
# lv-8-upper the 87.5th (vub-tr-soft-20-08-006: down to the 2048ths)
LETTER_SHAPES: tuple[Shape, ...] = get_args(LetterShape)
LETTER_PAIRS: tuple[tuple[Shape, Shape], ...] = tuple(zip(LETTER_SHAPES[::2], LETTER_SHAPES[1::2]))   # (lower, upper) of each depth
# (and a bean plot's line in each half: charts.beans)
BOX_SHAPES: tuple[Shape, ...] = ("box-min", "box-q1", "box-median", "box-q3", "box-max", *LETTER_SHAPES, "bean-line")

Stroke = tuple[float, float, float]     # an upright stroke (x, lo, hi) or a level one (lo, hi, y)


_BOX_CLOSE_PT = 0.01  # a box's outline closed within 0.01 pt
_BOX_MIN_PT = 0.5     # a box is 0.5 pt or more one way


_NOTCH_SAME_PT = 0.05  # a notched box's corners level or upright within 0.05 pt (diss_finalfinal-138: 0)


def _notched_box(sp: Subpath) -> tuple[Box, float] | None:
    """A notched box (matplotlib's boxplot(notch=True), diss_finalfinal-138):
    ten straight edges round from the lower left corner - across the
    first quartile, up the right side to the notch, in to the median and
    out again, up to the third quartile, across, and down the left side
    likewise - its notch ends past the quartiles where the notch is wider
    than the box (the "hinges").  (box from quartile to quartile, median),
    else None."""
    pts = vertices(sp)
    if len(pts) > 10 and math.dist(pts[0], pts[-1]) <= _NOTCH_SAME_PT:
        pts = pts[:-1]
    if len(pts) == 11 and math.dist(pts[0], pts[10]) <= _NOTCH_SAME_PT:
        pts = pts[:10]
    if len(pts) != 10 or sp.segs.has_curves():
        return None
    # (from any corner, either way round: ggplot2's geom_boxplot(notch =
    # TRUE) starts at the upper left corner and goes down - pdf-stress case
    # 1e83bc6dc7dd)
    for k in range(10):
        for order in (pts[k:] + pts[:k], (pts[k:] + pts[:k])[::-1]):
            got = _notched_from(order)
            if got is not None:
                return got
    return None


_NOTCH_CENTRE_PT = 0.15    # boxes-nbox-matplotlib-cairo-bc86 (pdf-stress), coordinates rounded to 0.2 pt: the notch's middle within 0.15 pt of the box's (0.1)


def _notched_from(pts: list[Point]) -> tuple[Box, float] | None:
    """_notched_box for ten corners starting at the lower left one and going
    round to the right.  (The median may be a quartile, its notch then
    past the box: the user's ESEUR-227.)"""
    (ax, q1), (bx, q1b), (cx, _), (dx, med), (ex, _), (fx, q3), (gx, q3b), (hx, _), (ix, medb), (jx, _) = pts
    t = _NOTCH_SAME_PT
    x0, x1 = min(ax, bx), max(ax, bx)
    if abs(q1 - q1b) > t or abs(q3 - q3b) > t or abs(med - medb) > t or x1 - x0 <= t or \
            any(abs(x - x1) > t for x in (cx, ex, fx) if bx > ax) or \
            any(abs(x - x0) > t for x in (gx, hx, jx) if bx > ax) or \
            not (x0 + t < min(dx, ix) and max(dx, ix) < x1 - t) or \
            abs((dx + ix) / 2 - (x0 + x1) / 2) > _NOTCH_CENTRE_PT or not (abs(q3 - q1) > t and min(q1, q3) - t <= med <= max(q1, q3) + t):
        return None
    return (x0, min(q1, q3), x1, max(q1, q3)), med


_NOTCH_EDGES = 10       # a notched box's edges


def _notched_strokes(paths: list[Path]) -> list[tuple[Subpath, Path]]:
    """Notched boxes drawn edge by edge, ten strokes of one path each, every
    one starting where the last ended, the tenth ending where the first
    began: each as one outline, with its first stroke (pdf-stress seed
    20's a5e6c4aaf583)."""
    out: list[tuple[Subpath, Path]] = []
    run: list[tuple[Point, Point, Path]] = []
    for p in paths:
        seg = single_line(p.subpaths[0]) if p.stroke and len(p.subpaths) == 1 else None
        if seg is None:
            run = []
            continue
        if run and (math.dist(run[-1][1], seg[0]) > _NOTCH_SAME_PT or p.stroke_rgb != run[-1][2].stroke_rgb):
            run = []
        run.append((seg[0], seg[1], p))
        if len(run) >= _NOTCH_EDGES and math.dist(run[-_NOTCH_EDGES][0], seg[1]) <= _NOTCH_SAME_PT:
            loop = run[-_NOTCH_EDGES:]
            out.append((Subpath(loop[0][0], Segs([("l", b) for _, b, _ in loop]), True), loop[0][2]))
            run = []
    return out


_BOX_RECT_SEGS = 12   # a box outline of 12 segments at most (repeated corners, side midpoints)


def _box_rect(sp: Subpath) -> Box | None:
    """The rectangle a subpath traces, one of no height too (a box whose
    quartiles coincide), or None."""
    # (0.5 pt across in one direction at least: a horizontal box may be
    # shorter along x - 2305.15675v1-015's are 0.42 pt long, 9 pt thick;
    # the thickness across is tested with the boxes)
    b = traced_box(sp) if len(sp.segs) <= _BOX_RECT_SEGS else None
    return b if b is not None and longer_side(b) >= _BOX_MIN_PT else None


# a box (or a violin's box) and its five points: box-min, box-q1, box-median, box-q3, box-max
BoxPoints = tuple[Box, list[Symbol]]

_CAPPED_TALL_PT = 2.0      # capped boxes: two 2 pt tall or more (LLMisBoxChocolatesNon-determinis-05: 14 and 56)
_CAP_FOOT_FRAC = 0.9       # a cap at a box's foot: narrower than 90% of the box (LLMisBoxChocolatesNon-determinis-05: 50%)


_BOX_GRID_LINES = 3     # three level lines across the plot or more are its grid (ARTEAGA_PhD-056: 8)
_BOX_GRID_FRAC = 0.98  # an upright stroke across 98% of the plot is a grid line
_BOX_GRID_LIGHT = 0.85  # so is a light grey one (85% or more) from an edge of the plot
_BOX_EDGE_PT = 1.0      # (within 1 pt)
_BOX_SIDE_FRAC = 0.02   # or 2% of the plot's width (ARTEAGA_PhD-056: 1.0 pt of 145)
_BOX_TOL_PT = 0.3       # box plot parts meet within 0.3 pt
_BOX_SAME_PT = 0.2      # boxes alike within 0.2 pt
_BOX_AXIS_PT = 0.01     # box edges axis-aligned within 0.01 pt
_BOX_BASE_PT = 0.75     # boxes on the baseline: within 0.75 pt
_BOX_BASE_FRAC = 0.005  # or 0.5% of the plot's height


def _clipped_in(r: Box, clip: Box | None, plot: Box, tol: Pt) -> bool:
    """Is box r, running out of the plot along one direction by more than
    the plot's size, clipped to the plot, the part shown inside it?  A quartile at 0 on a log scale is
    drawn at a huge distance and clipped (ISCME2019Zeinab-008's seaborn
    boxes, their first quartiles at y = -14810): the box's ends stay as
    drawn, read as 0."""
    if clip is None or not (plot[0] - tol <= clip[0] and plot[1] - tol <= clip[1] and
                            clip[2] <= plot[2] + tol and clip[3] <= plot[3] + tol):
        return False
    across_x = plot[0] - tol <= r[0] and r[2] <= plot[2] + tol
    across_y = plot[1] - tol <= r[1] and r[3] <= plot[3] + tol
    shown = min(r[2], clip[2]) > max(r[0], clip[0]) and min(r[3], clip[3]) > max(r[1], clip[1])
    # (past the plot by more than its own size: a value no scale holds -
    # not a marker or a bar cut by the plot's edge)
    w, h = plot[2] - plot[0], plot[3] - plot[1]
    far_y = r[1] < plot[1] - h or r[3] > plot[3] + h
    far_x = r[0] < plot[0] - w or r[2] > plot[2] + w
    return shown and ((across_x and far_y) or (across_y and far_x))


_OUTLINED_BOTH = 0.5       # half of them with a whisker at both ends (0a8a25d6bd45: 0.98; bars with outlined error bars, 0)


def outlined_boxes(graph: GraphOut, paths: list[Path]) -> list[BoxPoints]:
    """Box plots whose whiskers, caps and medians are outlines
    (pen_strokes), half of the boxes or more with a whisker at
    both ends: bars with error bars have none at their feet."""
    out = find_boxes(graph, pen_strokes(paths), short_caps=True)

    def both(r: Box, pts: list[Symbol]) -> bool:
        lying = pts[0].cx != pts[-1].cx
        lo, hi = (r[0], r[2]) if lying else (r[1], r[3])
        at = [q.cx if lying else q.cy for q in pts]
        return min(at) < lo - _CAP_OFF_PT and max(at) > hi + _CAP_OFF_PT
    return out if sum(1 for r, pts in out if both(r, pts)) >= _OUTLINED_BOTH * len(out) else []


_GROUND_PT = 0.5     # gg-facets-lone-names: a panel's ground reaches the plot's foot and top within 0.5 pt (0.0)
_GROUNDS_MIN = 2     # two such panels or more (3)


def _panel_grounds(graph: GraphOut, paths: list[Path]) -> set[int]:
    """The drawing steps of the grounds of facet panels side by side: two
    rectangles or more filled alike, each as high as the plot and none
    over another - no boxes, with their grid lines for medians and
    whiskers (gg-facets-lone-names: ggplot2's facets of one category)."""
    x0, y0, x1, y1 = graph["rect"]
    tall: dict[RGB | None, list[tuple[float, float, int]]] = {}
    for p in paths:
        if p.fill and not p.stroke and len(p.subpaths) == 1 and (r := _box_rect(p.subpaths[0])) is not None and \
                abs(r[1] - y0) <= _GROUND_PT and abs(r[3] - y1) <= _GROUND_PT and x0 - _GROUND_PT <= r[0] and r[2] <= x1 + _GROUND_PT:
            tall.setdefault(p.fill_rgb, []).append((r[0], r[2], p.idx))
    out: set[int] = set()
    for rows in tall.values():
        rows.sort()
        if len(rows) >= _GROUNDS_MIN and all(a[1] <= b[0] + _GROUND_PT for a, b in zip(rows, rows[1:])):
            out.update(i for _a, _b, i in rows)
    return out


class _BoxPiece(NamedTuple):
    """What a subpath may be of a box plot: a whisker's bracket cap (its
    level stroke), a box (of a notched one, its median too), or a stroke."""
    path: Path
    cap: Stroke | None
    box: Box | None
    median: float | None
    stroke: tuple[Point, Point] | None


resolve_named_tuple(_BoxPiece, globals())


_BEAM_SEGS = 8             # a whisker and its caps in one subpath: up, across, down, across (zheng-phd-182: 8 segments)
_BEAM_SAME_PT = 0.05       # its points on its stem or level with an end within 0.05 pt (0.0)


def _capped_whisker(sp: Subpath) -> tuple[tuple[Stroke, Stroke], tuple[Point, Point]] | None:
    """An upright whisker with a cap at both ends drawn in one go, the pen
    going back over its lines (SPSS: up the stem, across the cap and back,
    down again): ((lower cap, upper cap), the stem), or None."""
    if len(sp.segs) != _BEAM_SEGS or sp.segs.has_curves():
        return None
    pts = vertices(sp)
    x = (min(q[0] for q in pts) + max(q[0] for q in pts)) / 2
    lo, hi = min(q[1] for q in pts), max(q[1] for q in pts)
    ends = [[q[0] for q in pts if abs(q[1] - y) <= _BEAM_SAME_PT] for y in (lo, hi)]
    if len(ends[0]) + len(ends[1]) != len(pts) or hi - lo <= _BEAM_SAME_PT or any(
            not min(e) < x < max(e) or sum(1 for v in e if abs(v - x) <= _BEAM_SAME_PT) < 2 for e in ends):
        return None
    caps = (min(ends[0]), max(ends[0]), lo), (min(ends[1]), max(ends[1]), hi)
    return caps, ((x, lo), (x, hi))


@once_a_page
def _box_pieces(paths: list[Path]) -> list[_BoxPiece]:
    """The subpaths that may be a part of a box plot, in drawing order, the
    boxes drawn edge by edge after them."""
    out: list[_BoxPiece] = []
    drawn = [(p, sp) for p in paths if p.fill or p.stroke for sp in p.subpaths]
    drawn += [(p, sp) for sp, p in _notched_strokes(paths)]
    beams: list[tuple[int, Path, tuple[tuple[Stroke, Stroke], tuple[Point, Point]]]] = []
    closed_line = False
    for p, sp in drawn:
        if p.stroke and not p.fill and (cap := _bracket_cap(sp)) is not None:
            out.append(_BoxPiece(p, cap, None, None, None))
        elif p.stroke and (beam := _capped_whisker(sp)) is not None:
            beams.append((len(out), p, beam))
        elif (r := _box_rect(sp)) is not None:
            out.append(_BoxPiece(p, None, r, None, None))
        elif (nb := _notched_box(sp)) is not None:
            out.append(_BoxPiece(p, None, nb[0], nb[1], None))
        elif (r := _box_rect_flat(sp)) is not None:
            out.append(_BoxPiece(p, None, r, None, None))
            if p.stroke and len(sp.segs) == 1:
                # (or a median, its one line closed: zheng-phd-182)
                out.append(_BoxPiece(p, None, None, None, (sp.start, sp.segs[0][-1])))
                closed_line = True
        elif p.stroke and (seg := single_line(sp)) is not None:
            out.append(_BoxPiece(p, None, None, None, seg))
    # (whiskers in one go are SPSS's, whose medians are closed lines: alone
    # they are the error bars of MATLAB's bars, 2020.01.30.927558.full-023)
    for k, p, ((lo, hi), stem) in reversed(beams if closed_line else []):
        out[k:k] = [_BoxPiece(p, lo, None, None, None), _BoxPiece(p, hi, None, None, None), _BoxPiece(p, None, None, None, stem)]
    return out


def _on_zero(graph: GraphOut, out: list[BoxPoints], hs: list[Stroke]) -> bool:
    """Boxes that all end on the line of value 0 are bars hanging from (or
    standing on) zero with error bars: the cap inside a bar looked like a
    median, the bar beyond its end like a whisker -
    2020.01.30.927558.full-023."""
    m = graph["y"]["map"]
    if m.get("kind") != "linear" or not m.get("a"):
        return False
    yz = -m["b"] / m["a"]
    base = tolerance(_BOX_BASE_PT, _BOX_BASE_FRAC, height(graph["rect"]))
    # (unless a cap stands at a box's foot on 0: a whisker of no
    # length, which no bar has - LLMisBoxChocolatesNon-determinis-05's
    # seaborn boxes of mostly zero values, their lower caps on 0)
    def capped_foot(r: Box) -> bool:
        cx, foot = (r[0] + r[2]) / 2, (r[1] if abs(r[1] - yz) <= abs(r[3] - yz) else r[3])
        return any(abs(y - foot) <= _BOX_TOL_PT and lo < cx < hi and hi - lo < _CAP_FOOT_FRAC * (r[2] - r[0]) and
                   abs((lo + hi) / 2 - cx) <= _BOX_TOL_PT for lo, hi, y in hs)
    # (nor boxes with a whisker at both ends: a bar has none past its
    # foot - ICSE24_Extrapolation-007's flat boxes just over 0)
    def both_ends(r: Box, pts: list[Symbol]) -> bool:
        return pts[0].cy < r[1] - _BOX_TOL_PT and pts[-1].cy > r[3] + _BOX_TOL_PT
    return all(min(abs(r[1] - yz), abs(r[3] - yz)) <= base for r, _ in out) and not any(capped_foot(r) for r, _ in out) and \
            not all(both_ends(r, pts) for r, pts in out)


def find_boxes(graph: GraphOut, paths: list[Path], short_caps: bool = False) -> list[BoxPoints]:
    """Box plots: [(box, [five points])], each point a symbol dict of shape
    box-min, box-q1, box-median, box-q3 or box-max at the box's centre
    line (sarroRE15-008: R's boxplot()).  Vertical boxes first; failing
    those, horizontal ones (Statistical_Test_Coverage_for_Linux page 8:
    estimates with their 95% intervals as grey boxes, each with a line at
    the estimate, no whiskers), whose points stand on the box's middle
    across, their values along x.

    A box is an axis-aligned rectangle inside the plot (filled or outlined;
    a fill and an outline of one rectangle are one box), narrower across
    than a third of the plot, with a median: a single stroke across it
    spanning its width (within 10%) between its ends.  Whiskers are single
    strokes on its centre line (within 0.3 pt) running outward from its
    ends (within 0.3 pt); a whisker's far end is the minimum or maximum
    (caps, the short strokes across those ends, are not needed).  A side
    with no whisker ends at the quartile.

    Bars with error bars look alike, so a graph is a box plot only with
    two or more boxes whose median lies strictly inside the box (more than
    0.3 pt from both ends) and that have a whisker - or, with no whiskers
    at all, three or more boxes with a median strictly inside (a bar has
    no stroke across its middle); then boxes with a median but no whiskers
    (all values within the quartiles) and boxes of no length (quartiles
    equal: just a median line), as wide as the others (within 10%), are
    boxes too.  `short_caps`: a whisker too short to be told from none ends
    at its cap."""
    x0, y0, x1, y1 = graph["rect"]
    tol = _BOX_TOL_PT
    hs, vs, h_rgb, v_rgb, h_paths, allr = _box_strokes(graph, paths)
    _add_dot_medians(graph, paths, allr, vs, hs)
    # a box of no length drawn as strokes only: its two ends and its median
    # one stroke three times over (Energy-Efficient_GPU_AllocFreqMan-008's
    # boxes at 1100 MHz and others, no rectangle drawn)
    have = {(round(r[0], 1), round(r[1], 1)) for r, _ in allr}
    for (lo, hi, y), ps in h_paths.items():
        if len(ps) >= _FLAT_BOX_STROKES and (round(lo, 1), round(y, 1)) not in have and \
                x0 - tol <= lo and hi <= x1 + tol and y0 - tol <= y <= y1 + tol:
            allr.append(((lo, y, hi, y), ps[0]))
    # a box's values are read along its length: never along a category
    # axis (Memory_systems_cacheDRAMdisk-051: the segments of stacked bars
    # over category ticks, with hidden strokes across them, were taken for
    # horizontal boxes)
    def numeric(orient: Orient) -> bool:
        m = graph[orient]["map"]
        return m.get("kind") != "nominal"
    # (violin bodies round boxes - filled outlines of 20 edges or more,
    # straight or curved: ggplot2's geom_violin with a geom_boxplot inside,
    # icsme22-007's one violin, a polygon of straight pieces)
    bodies = [b for p, sp, b in violin_parts(paths)
              if p.fill and len(sp.segs) >= PLAIN_BODY_SEGS and
              width(b) > 2 and height(b) > 2 and x0 - tol <= b[0] and b[2] <= x1 + tol and
              y0 - tol <= b[1] and b[3] <= y1 + tol]
    def lone_tick(k: str) -> float | None:
        mk = (graph["x"] if k == "x" else graph["y"])["map"]
        return mk["ticks"][0][0] if mk["kind"] == "nominal" and len(mk["ticks"]) == 1 else None
    out = _boxes_upright(allr, hs, vs, x1 - x0, tol, held=bodies, lone_at=lone_tick("x"), colours=v_rgb, short_caps=short_caps) if numeric("y") else []
    if out and _on_zero(graph, out, hs):
        return []
    if out or not numeric("x"):
        return out
    # horizontal boxes: the same in the frame with x and y swapped
    f = frame_of(graph, lying=True)
    return f.back(_boxes_upright([(f.box(r), p) for r, p in allr], [(lo, hi, x) for x, lo, hi in vs],
                                 [(y, lo, hi) for lo, hi, y in hs], y1 - y0, tol, swapped=True, colours=h_rgb,
                                 held=[f.box(b) for b in bodies], lone_at=lone_tick("y"), short_caps=short_caps))


_BOX_FLAT_PT = 0.01  # a flat box edge: 0.01 pt thick or less
_FLAT_BOX_STROKES = 3  # a box of no length as strokes: one stroke three times over


_CONST_SAME_PT = 0.05     # pdf-stress seed 20, 71bbd6e5e783: strokes of one constant box level and centred alike within 0.05 pt (0)
_CONST_SPOT_PT = 0.1      # strokes of one box: their middles within 0.1 pt or so (da09a9003903: 0.005)
_CONST_CAPPED = 3         # outline and two caps alike, a dot for the median: three strokes on each other (01c4a8b74a28: 3)
_CONST_CAP_MIN = 0.3      # its caps 0.3 to 0.7 of its width (matplotlib: 0.5; pdf-stress seed 20, ce61b50c9560)
_CONST_CAP_MAX = 0.85     # (pgfplots: 0.8, 4d44606fa56e)
_CAP_HALVES = 2           # 4d44606fa56e: a cap in two halves from the middle
_CONST_BARE = 2           # 5ea8e76ffc82: outline and median alone
_CONST_BOXES_MIN = 2      # two such boxes or more (pdf-stress seed 20: 7)


_CONST_BOXES_FRAC = 0.7   # at 70% of the categories or more (71bbd6e5e783: all)


def constant_boxes(graph: GraphOut, paths: list[Path]) -> list[BoxPoints]:
    """The boxes of a plot whose every sample is one value repeated: each
    drawn flat, its outline and its median two level strokes on each other
    and its two caps two more, half as wide, on their middle - all five
    points at one value (matplotlib's boxplot(): pdf-stress seed 20's
    71bbd6e5e783 and ce61b50c9560; the outline filled, seaborn's: seed
    23's 58a17443f085; its caps as wide as the box, lattice's bwplot():
    01c4a8b74a28); or, with no caps, its outline filled
    too and its whiskers two strokes of no length on the outline's middle
    (ggplot2's geom_boxplot, stress-ggplot-constant-boxes).  Two or more on a category axis; []
    if there is any other.  For such a page find_boxes has no box with a
    length to tell the others by."""
    if is_nominal(graph["y"]) == is_nominal(graph["x"]):
        return []
    f = frame_of(graph, is_nominal(graph["y"]))
    x0, y0, x1, y1 = f.rect
    groups: dict[tuple[float, float], list[tuple[float, float, Path]]] = {}
    dots: collections.Counter[tuple[float, float]] = collections.Counter()      # (whiskers of no length)
    keys: dict[tuple[int, int], tuple[float, float]] = {}

    def spot(u: float, v: float) -> tuple[float, float]:
        """The place of the strokes at (u, v): the first one's within 0.1 pt."""
        i, j = round(u / _CONST_SPOT_PT), round(v / _CONST_SPOT_PT)
        return next((keys[k] for k in ((i + a, j + b) for a in (0, -1, 1) for b in (0, -1, 1)) if k in keys), None) or \
            keys.setdefault((i, j), (u, v))
    for p in paths:
        if not p.stroke:
            continue
        # (a cap drawn in two halves, one path: pgfplots, 4d44606fa56e)
        level = [f.point(q) for sp in p.subpaths for q in vertices(sp)] if len(p.subpaths) == _CAP_HALVES else []
        halves = bool(level) and max(q[1] for q in level) - min(q[1] for q in level) <= _BOX_FLAT_PT and \
            math.dist(p.subpaths[0].start, p.subpaths[1].start) <= _CONST_SAME_PT
        for sp in p.subpaths[:1] if halves else p.subpaths:
            if not sp.segs or sp.segs.has_curves():
                continue
            pts = level if halves else [f.point(q) for q in vertices(sp)]
            us, vs = [q[0] for q in pts], [q[1] for q in pts]
            lo, hi = min(us), max(us)
            if not p.fill and hi - lo <= _BOX_FLAT_PT and max(vs) - min(vs) <= _BOX_FLAT_PT:
                dots[spot(lo, vs[0])] += 1
            if max(vs) - min(vs) > _BOX_FLAT_PT or hi - lo <= _BOX_AXIS_PT:
                continue
            groups.setdefault(spot((lo + hi) / 2, vs[0]), []).append((hi - lo, vs[0], p))
    out: list[BoxPoints] = []
    for (u, at), strokes in sorted(groups.items(), key=lambda kv: kv[0]):
        wide = max(w for w, _, _ in strokes)
        full = [s for s in strokes if s[0] >= wide * (1 - _BOX_EDGE_FRAC)]
        caps = [s for s in strokes if _CONST_CAP_MIN * wide <= s[0] <= _CONST_CAP_MAX * wide]
        v = full[0][1]
        whiskers = len(caps) or (dots[(u, at)] if any(s[2].fill for s in full) or len(full) >= _CONST_CAPPED else 0)
        # (cairo and librsvg leave whiskers of no length out: 5ea8e76ffc82)
        bare = len(strokes) == len(full) == _CONST_BARE and whiskers == 0
        if len(full) < 2 or whiskers != 2 and not bare or not _BOX_MIN_W_PT <= wide <= (x1 - x0) / _BOX_MAX_SPAN or not y0 < v < y1 or \
                max(abs(s[1] - v) for s in strokes) > _CONST_SAME_PT:
            continue
        p = full[0][2]
        half = wide / 2
        pts5: list[Symbol] = [Symbol(shape=name, cx=u, cy=v, size=wide,
                               filled=True, rgb=p.stroke_rgb, idx=p.idx, clip=p.clip) for name in BOX_SHAPES[:5]]
        out.append(((u - half, v, u + half, v), pts5))
    # (one a place: the edges of stacked bars' pieces, two on each other,
    # are several - WRL-98-9-098)
    out.sort(key=lambda b: b[0][0])
    if any(b[0] < (a[0] + a[2]) / 2 for (a, _), (b, _) in zip(out, out[1:])):
        return []
    # (at most of the categories: ten of twenty-one squashed flat by the
    # scale of their outliers are no constant samples - S1383762124002030
    # page 9)
    return f.back(out) if len(out) >= max(_CONST_BOXES_MIN, _CONST_BOXES_FRAC * len(f.ticks())) else []


_ORDER_PT = 0.02          # Story_Points_Changes_in_Agile-050: a box's parts meet within 0.02 pt (0.005)


def boxes_in_order(graph: GraphOut, paths: list[Path]) -> list[BoxPoints]:
    """Box plots known by the order ggplot2 draws them in, however flat:
    the upper whisker, the lower one, the box filled, then outlined (or
    both at once), the median from side to side; each part meeting the next
    (Story_Points_Changes_in_Agile-050's boxes 0.06 pt high in panels of
    15 pt: too flat for find_boxes to tell a median from a side).  A box of
    no height, all its values one: filled, outlined and its median, one line
    three times over at a category, its whiskers left out; in the colour of
    its outline, as constant_boxes's."""
    if is_nominal(graph["y"]) == is_nominal(graph["x"]):
        return []
    f = frame_of(graph, is_nominal(graph["y"]))
    x0, y0, x1, y1 = f.rect
    drawn = [(p, f.box(path_bbox(p))) for p in paths if (p.fill or p.stroke) and len(p.subpaths) == 1 and not p.subpaths[0].segs.has_curves()]
    out: list[BoxPoints] = []
    for (p, r), (q, u), (mid, m) in zip(drawn, drawn[1:], drawn[2:]):
        if p.fill and q.stroke and not q.fill and mid.stroke and not mid.fill and height(r) <= _BOX_FLAT_PT < width(r) and len(mid.subpaths[0].segs) == 1 and \
                all(math.dist(b[:2], r[:2]) + math.dist(b[2:], r[2:]) <= _ORDER_PT for b in (u, m)) and any(abs(c - mid_x(r)) <= _BOX_TOL_PT for c in f.ticks()):
            out.append((r, [Symbol(shape=name, cx=mid_x(r), cy=r[1], size=width(r), filled=True, rgb=q.stroke_rgb, idx=p.idx, clip=p.clip) for name in BOX_SHAPES[:5]]))
    for k in range(len(drawn) - 3):
        (up, u), (low, w) = drawn[k], drawn[k + 1]
        if up.fill or low.fill or len(up.subpaths[0].segs) != 1 or len(low.subpaths[0].segs) != 1 or width(u) > _ORDER_PT or width(w) > _ORDER_PT or \
                abs(u[0] - w[0]) > _ORDER_PT:
            continue
        body = [d for d in drawn[k + 2:k + 4] if len(d[0].subpaths[0].segs) in (3, 4)]
        after = drawn[k + 2 + len(body)] if body and k + 2 + len(body) < len(drawn) else None
        if after is None or not body[0][0].fill or not body[-1][0].stroke or any(math.dist(d[1][:2], body[0][1][:2]) > _ORDER_PT or
                                                                                math.dist(d[1][2:], body[0][1][2:]) > _ORDER_PT for d in body):
            continue
        (p, r), (mid, m) = body[0], after
        if mid.fill or len(mid.subpaths[0].segs) != 1 or height(m) > _ORDER_PT or abs(m[0] - r[0]) > _ORDER_PT or abs(m[2] - r[2]) > _ORDER_PT or \
                not r[1] - _ORDER_PT <= m[1] <= r[3] + _ORDER_PT or abs(mid_x(r) - u[0]) > _ORDER_PT or \
                abs(u[1] - r[3]) > _ORDER_PT or abs(w[3] - r[1]) > _ORDER_PT or not (x0 <= r[0] and r[2] <= x1 and y0 <= r[1] and r[3] <= y1):
            continue
        out.append((r, [Symbol(shape=name, cx=u[0], cy=y, size=width(r), filled=True, rgb=p.fill_rgb if height(r) > _BOX_FLAT_PT else mid.stroke_rgb, idx=p.idx, clip=p.clip)
                        for name, y in zip(BOX_SHAPES, (w[1], r[1], m[1], r[3], u[3]))]))
    return f.back(out)


_BARE_CAP_MIN = 0.3       # mpltest-box-nobox: its caps 0.3 to 0.7 of its median's width (matplotlib: 0.5)
class _BoxStrokes(NamedTuple):
    """What a plot's boxes may be made of."""

    level: list[Stroke]                             # (lo, hi, y)
    upright: list[Stroke]                           # (x, lo, hi)
    level_rgb: dict[Stroke, RGB | None]             # their colours by _stroke_key
    upright_rgb: dict[Stroke, RGB | None]
    level_paths: dict[Stroke, list[Path]]           # the level ones' paths, by (lo, hi, y) to 0.01 pt
    rects: list[tuple[Box, Path]]


def _less_medians(rects: list[tuple[Box, Path]]) -> list[tuple[Box, Path]]:
    """The rectangles less those of no height that are one line across
    another, side to side: its median, no box of its own (zheng-phd-182's
    closed lines)."""
    tall = SortedIndex([r for r, _ in rects if height(r) > _BOX_TOL_PT], key=lambda r: r[0])

    def median_line(r: Box, p: Path) -> bool:
        return height(r) <= _BOX_FLAT_PT and p.stroke and len(p.subpaths[0].segs) == 1 and any(
            abs(b[2] - r[2]) <= _BOX_SAME_PT and b[1] - _BOX_TOL_PT <= r[1] <= b[3] + _BOX_TOL_PT
            for b in tall.between(r[0] - _BOX_SAME_PT, r[0] + _BOX_SAME_PT))
    return [(r, p) for r, p in rects if not median_line(r, p)]


def _box_strokes(graph: GraphOut, paths: list[Path]) -> _BoxStrokes:
    """What a plot's boxes may be made of: rectangles, level and upright
    strokes, the strokes' colours, and the level ones by place."""
    x0, y0, x1, y1 = graph["rect"]
    tol = _BOX_TOL_PT
    rects: dict[tuple[int, int], list[tuple[Box, Path]]] = {}
    hs: list[Stroke] = []
    vs: list[Stroke] = []
    # (the strokes' colours: a whisker stopping short of its box is of the
    # box's outline colour - _boxes_upright)
    h_rgb: dict[Stroke, RGB | None] = {}
    v_rgb: dict[Stroke, RGB | None] = {}
    h_paths: dict[Stroke, list[Path]] = {}
    grounds = _panel_grounds(graph, paths)
    for p, cap, r, median_at, seg in _box_pieces(paths):
        if cap is not None:
            # (a whisker's cap drawn as a bracket, no box: SamplingDesign_
            # and_Analysis-318's S-PLUS box plots - its level stroke)
            hs.append(cap)
            continue
        if r is not None and median_at is not None:
            # (a notched box: its quartiles and median from its corners,
            # the median line drawn across the notch only)
            hs.append((r[0], r[2], median_at))
        if r is not None:
            if p.fill and not p.stroke and p.idx in grounds:
                continue
            if (x0 - tol <= r[0] and r[2] <= x1 + tol and y0 - tol <= r[1] and r[3] <= y1 + tol) or \
                    _clipped_in(r, p.clip, (x0, y0, x1, y1), tol):
                # a fill and an outline of one box (within 0.2 pt, not by
                # rounding: S1383762124002030's differ across a rounding edge)
                key = (round(r[0]), round(r[1]))
                same = None
                for kk in ((key[0] + i, key[1] + j) for i in (-1, 0, 1) for j in (-1, 0, 1)):
                    for n, (q, _) in enumerate(rects.get(kk, ())):
                        if same_box(q, r, _BOX_SAME_PT):
                            same = (kk, n)
                if same is None:
                    rects.setdefault(key, []).append((r, p))
                elif p.fill:
                    rects[same[0]][same[1]] = (r, p)
            continue
        if seg is None:
            continue
        a, b = seg
        if abs(a[1] - b[1]) <= _BOX_AXIS_PT and abs(a[0] - b[0]) > _BOX_AXIS_PT:
            hs.append((min(a[0], b[0]), max(a[0], b[0]), a[1]))
            h_rgb[_stroke_key(a[1], hs[-1][0], hs[-1][1])] = p.stroke_rgb
            h_paths.setdefault((round(hs[-1][0], 2), round(hs[-1][1], 2), round(a[1], 2)), []).append(p)
        elif abs(a[0] - b[0]) <= _BOX_AXIS_PT and abs(a[1] - b[1]) > _BOX_AXIS_PT:
            rgb = p.stroke_rgb or (0.0, 0.0, 0.0)
            lo, hi = min(a[1], b[1]), max(a[1], b[1])
            if (hi - lo >= _BOX_GRID_FRAC * (y1 - y0) and
                    lo >= y0 - _BOX_EDGE_PT and hi <= y1 + _BOX_EDGE_PT) or (
                    exact_sum(rgb) / 3 >= _BOX_GRID_LIGHT and is_grey(rgb) and
                    (lo <= y0 + _BOX_EDGE_PT or hi >= y1 - _BOX_EDGE_PT)):
                continue      # (a grid line through the plot, or a light piece of one
                              # from its edge, is no whisker: 2308.16729-015's ggplot
                              # lines at each category, broken where a box stands;
                              # MSR23_Anisha-003's whiskers run on past the top,
                              # clipped, and its moccasin ones are not grey)
            vs.append(((a[0] + b[0]) / 2, min(a[1], b[1]), max(a[1], b[1])))
            v_rgb[_stroke_key(*vs[-1])] = p.stroke_rgb
    # (nor are level lines from side to side of the plot, three or more in
    # one colour, medians: the grid over ARTEAGA_PhD-056's one bar, 91% of
    # its plot wide)
    side = max(_BOX_EDGE_PT, _BOX_SIDE_FRAC * (x1 - x0))
    across = [h for h in hs if abs(h[0] - x0) <= side and abs(h[1] - x1) <= side]
    if len({round(h[2], 1) for h in across}) >= _BOX_GRID_LINES:
        inks = collections.Counter(h_rgb.get(_stroke_key(h[2], h[0], h[1])) for h in across)
        ink = inks.most_common(1)[0]
        if ink[1] >= _BOX_GRID_LINES:
            hs = [h for h in hs if h not in across or h_rgb.get(_stroke_key(h[2], h[0], h[1])) != ink[0]]
    allr = _less_medians([rp for lst in rects.values() for rp in lst])
    return _BoxStrokes(hs, vs, h_rgb, v_rgb, h_paths, allr)


def _add_dot_medians(graph: GraphOut, paths: list[Path], allr: list[tuple[Box, Path]], vs: list[Stroke],
                     hs: list[Stroke]) -> None:
    """Add the medians drawn as dots to the strokes."""
    tol = _BOX_TOL_PT
    # a filled dot inside a box, centred across it, is its median (lattice's
    # bwplot: a box outline, dashed whiskers and a dot - pdf-stress bundle of
    # 2026-12-15, seed 3, e523469b45f1): a stroke through it across the
    # box, level for boxes up a number y axis, upright for lying ones
    # (with a whisker at the end of one such box at least: a dot in the
    # middle of a square is a legend's key - pdf-stress seed 20's
    # e55731a57c5d and 1639d245fb57, three keys and more read as boxes)
    upright = graph["x"]["map"].get("kind") == "nominal"
    dots: list[Stroke] = []
    whiskered = False
    for p in paths:
        if not p.fill or len(p.subpaths) != 1 or subpath_shape(p.subpaths[0]) != "circle":
            continue
        d = subpath_bbox(p.subpaths[0])
        cx, cy = mid_point(d)
        for r, _q in allr:
            w, h = r[2] - r[0], r[3] - r[1]
            if upright and r[0] < d[0] and d[2] < r[2] and r[1] + tol < cy < r[3] - tol and \
                    abs(cx - (r[0] + r[2]) / 2) <= _BOX_EDGE_FRAC * w:
                dots.append((r[0], r[2], cy))
                whiskered = whiskered or any(abs(u - cx) <= tol and min(abs(lo - r[3]), abs(hi - r[1])) <= tol
                                             for u, lo, hi in vs)
            elif not upright and r[1] < d[1] and d[3] < r[3] and r[0] + tol < cx < r[2] - tol and \
                    abs(cy - (r[1] + r[3]) / 2) <= _BOX_EDGE_FRAC * h:
                dots.append((cx, r[1], r[3]))
                whiskered = whiskered or any(abs(v - cy) <= tol and min(abs(lo - r[2]), abs(hi - r[0])) <= tol
                                             for lo, hi, v in hs)
    if whiskered:
        (hs if upright else vs).extend(dots)


_BARE_CAP_MAX = 0.7
_BARE_MIN = 2             # two such boxes or more (mpltest-box-nobox: 3)
_BARE_SAME_FRAC = 0.05    # their medians as wide as each other within 5%


def boxless_boxes(graph: GraphOut, paths: list[Path]) -> list[BoxPoints]:
    """The boxes of a box plot drawn without them (matplotlib's
    boxplot(showbox=False), mpltest-box-nobox): a median, a level stroke
    with nothing touching it, and on its middle two upright strokes, one
    ending above it and one below, each with a cap at its far end about
    half the median's width.  The whiskers' inner ends are the quartiles.
    Two or more alike; standing, or failing that lying."""
    return next((f.back(out) for f in (frame_of(graph, lying=False), frame_of(graph, lying=True)) if (out := _boxless(f, paths))), [])


def _boxless(f: Frame, paths: list[Path]) -> list[BoxPoints]:
    """boxless_boxes one way, in the frame where they stand."""
    x0, y0, x1, y1 = f.rect
    levels: list[tuple[float, float, float, Path]] = []      # (middle, height, width, path)
    ups: list[tuple[float, float, float, Path]] = []         # (place, low end, high end, path)
    for p in paths:
        if not p.stroke or p.fill and len(p.subpaths) > 1:
            continue
        for sp in p.subpaths:
            seg = single_line(sp)
            if seg is None:
                continue
            a, b = map(f.point, seg)
            if not (x0 < (a[0] + b[0]) / 2 < x1 and y0 <= min(a[1], b[1]) and max(a[1], b[1]) <= y1):
                continue
            if abs(a[1] - b[1]) <= _BOX_AXIS_PT < abs(a[0] - b[0]):
                levels.append(((a[0] + b[0]) / 2, a[1], abs(a[0] - b[0]), p))
            elif abs(a[0] - b[0]) <= _BOX_AXIS_PT < abs(a[1] - b[1]):
                ups.append((a[0], min(a[1], b[1]), max(a[1], b[1]), p))
    if len(ups) < 2 * _BARE_MIN or len(levels) < 3 * _BARE_MIN:
        return []
    at_level = SortedIndex(levels, key=lambda e: e[0])
    columns: dict[int, list[tuple[float, float, float, Path]]] = {}
    for u in ups:
        columns.setdefault(round(u[0] / _BOX_TOL_PT), []).append(u)
    found: list[tuple[float, float, float, float, float, float, float, Path]] = []
    for col in columns.values():
        whiskers = sorted({(round(lo, 3), round(hi, 3)) for _, lo, hi, _p in col})
        x = col[0][0]
        if len(whiskers) != 2 or whiskers[0][1] >= whiskers[1][0]:
            continue
        (low, q1), (q3, high) = whiskers
        here = [e for e in at_level.between(x - _BOX_TOL_PT, x + _BOX_TOL_PT) if low - _BOX_TOL_PT <= e[1] <= high + _BOX_TOL_PT]
        meds = [e for e in here if q1 < e[1] < q3]
        if len({round(e[1], 2) for e in meds}) != 1:
            continue
        w = meds[0][2]
        caps = [e for e in here if _BARE_CAP_MIN * w <= e[2] <= _BARE_CAP_MAX * w]
        if len(here) != len(meds) + len(caps) or w * _BOX_MAX_SPAN >= x1 - x0 or \
                not all(any(abs(c[1] - end) <= _BOX_TOL_PT for c in caps) for end in (low, high)) or \
                any(min(abs(c[1] - low), abs(c[1] - high)) > _BOX_TOL_PT for c in caps):
            continue
        found.append((x, low, q1, meds[0][1], q3, high, w, col[0][3]))
    if len(found) < _BARE_MIN:
        return []
    typical = median(e[6] for e in found)
    if any(abs(e[6] - typical) > _BARE_SAME_FRAC * typical for e in found):
        return []
    out: list[BoxPoints] = []
    for x, low, q1, med, q3, high, w, p in sorted(found, key=lambda e: e[0]):
        pts: list[Symbol] = [Symbol(shape=name, cx=x, cy=v, size=w, filled=True,
                              rgb=p.stroke_rgb, idx=p.idx, clip=p.clip)
                             for name, v in zip(BOX_SHAPES[:5], (low, q1, med, q3, high))]
        out.append(((x - w / 2, q1, x + w / 2, q3), pts))
    return out


def _box_rect_flat(sp: Subpath) -> Box | None:
    """A box of no length drawn as a closed outline of two coinciding
    lines (a rectangle of no height or width), or None."""
    # (an open single stroke never is one: its ends are its length apart)
    if not sp.segs or len(sp.segs) > 4 or (len(sp.segs) == 1 and not sp.closed) or sp.segs.has_curves():
        return None
    pts = vertices(sp)
    xs = [q[0] for q in pts]
    ys = [q[1] for q in pts]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    if (w <= _BOX_FLAT_PT) == (h <= _BOX_FLAT_PT):
        return None
    if not sp.closed and math.hypot(pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1]) > _BOX_FLAT_PT:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


_BOX_MAX_SPAN = 2        # a box is under half the plot wide
_BOX_MIN_W_PT = 1.1      # and 1.1 pt or more (2021-GPCE_Gabriela-010: scraps of markers, 0.04 pt; pdf-stress seed 20, 0a8a25d6bd45: 1.26)
_BOX_EDGE_FRAC = 0.1     # box parts line up within 10% of its width
_BOX_WHISKER_FRAC = 0.9  # a box side spans 90% of it
_BOX_MARK_FRAC = 0.3     # a median square at most 0.3 of its box's width (RankPseudo-RankIndependentObs-282)
_BOXES_MIN = 3           # 3 boxes or more
_BOX_LONE_SPAN = 0.9       # b6a0eb3501f6 (pdf-stress): a lone box on its category's tick up to 0.9 of the plot wide (0.63)
_BOX_LONE_PT = 1.0        # one-box-966e9c5ccca6 (pdf-stress): a lone box on its category's tick within 1 pt
_BAND_WHITE = 0.97       # a median band: white (SamplingDesign_and_Analysis-318)
_BAND_THIN = 0.3         # under 0.3 of its box's length thick
_BAND_EDGE_PT = 0.05     # at the box's end when within 0.05 pt of it
_CAP_REACH_PT = 1.0      # a through whisker's cap within 1 pt of its end (SamplingDesign_and_Analysis-318: 0.64 and 0.81)
_CAP_OFF_PT = 0.1       # a cap 0.1 pt or more off the box's end has a whisker to it (pdf-stress seed 20, 0a8a25d6bd45: 0.2)
_BRACKET_LEG_FRAC = 0.5  # a bracket cap's legs under half its width long


def _bracket_cap(sp: Subpath) -> Stroke | None:
    """The level stroke of a bracket drawn as one open stroke of three
    straight segments, a short upright leg, the level stroke, a leg back
    the same way (S-PLUS's whisker caps, SamplingDesign_and_Analysis-318):
    (lo, hi, y), or None."""
    if sp.closed or len(sp.segs) != 3 or sp.segs.has_curves():
        return None
    q = [sp.start] + [g[-1] for g in sp.segs]
    a, b = q[1], q[2]
    if abs(a[1] - b[1]) > _BOX_AXIS_PT or abs(a[0] - b[0]) <= _BOX_AXIS_PT:
        return None
    w = abs(b[0] - a[0])
    for u, v in ((q[0], a), (q[3], b)):
        if abs(u[0] - v[0]) > _BOX_AXIS_PT or abs(u[1] - v[1]) > _BRACKET_LEG_FRAC * w:
            return None
    if (q[0][1] - a[1]) * (q[3][1] - b[1]) <= 0:
        return None                     # (legs one way: a bracket, not a step)
    return (min(a[0], b[0]), max(a[0], b[0]), a[1])
_BOX_IN_VIOLIN_PT = 2.0  # (or one, centred in a violin's body within 2 pt: icsme22-007)


class _FoundBox(TypedDict):
    """A box of a box plot found by _boxes_upright, before the boxes of
    one width are kept."""
    rect: Box
    cx: float
    w: float
    med: float
    min: float              # whisker ends (the box's edges without whiskers)
    max: float
    whisker: bool
    inside: bool            # its median inside the box (or clipped at an end)
    clipped_med: bool
    band_med: bool          # its median a white band (SamplingDesign_and_Analysis-318)
    capped: bool            # caps at both whisker ends (LLMisBoxChocolatesNon-determinis-05)
    rgb: RGB | None
    idx: int
    clip: Box | None


def _stroke_key(x: float, lo: float, hi: float) -> Stroke:
    """A stroke's key: its place across and its ends, to 0.01 pt."""
    return round(x, 2), round(lo, 2), round(hi, 2)


def _sure_boxes(found: list[_FoundBox], lone_at: float | None, held: Sequence[Box], tol: Pt) -> list[_FoundBox]:
    """The boxes that make the plot a box plot, or none."""
    # (a white band is a median wherever it lies, at the box's end too)
    sure = [b for b in found if b["whisker"] and (b["inside"] or b["band_med"])]
    # (two of them 2 pt tall or more: boxes squashed flat, S1383762124002030's
    # graph 1, are none)
    if len(sure) < 2 and sum(1 for b in found if b["capped"] and b["rect"][3] - b["rect"][1] >= _CAPPED_TALL_PT) >= 2:
        sure = [b for b in found if b["capped"]]
    # (one box with whiskers and a median inside, on the one tick of a
    # category axis of one category: a box plot of one group - one-box-
    # 966e9c5ccca6, pdf-stress, matplotlib, base R and ggplot2)
    lone = len(sure) == 1 and lone_at is not None and abs(sure[0]["cx"] - lone_at) <= _BOX_LONE_PT and \
        sure[0]["inside"]
    if len(sure) < 2 and not lone:
        inside = [b for b in found if b["inside"]]
        in_violins = [b for b in inside if any(
            v[0] - tol <= b["rect"][0] and b["rect"][2] <= v[2] + tol and v[1] - tol <= b["rect"][1] and
            b["rect"][3] <= v[3] + tol and abs(mid_x(v) - b["cx"]) <= _BOX_IN_VIOLIN_PT for v in held)]
        if in_violins:
            sure = in_violins
        elif any(b["whisker"] for b in found) or len(inside) < _BOXES_MIN:
            sure = []
        else:
            sure = inside
    return sure


def _box_points(sure: list[_FoundBox], found: list[_FoundBox]) -> list[BoxPoints]:
    """The points of the plot's boxes: those like the sure ones."""
    bw = median([b["w"] for b in sure])
    # (boxes of any width with a band median and whiskers: widths drawn in
    # proportion to the counts - SamplingDesign_and_Analysis-318)
    boxes = [b for b in found if any(b is s for s in sure) or abs(b["w"] - bw) <= _BOX_EDGE_FRAC * bw or
             (b["band_med"] and b["whisker"])]
    out = []
    for b in sorted(boxes, key=lambda b: b["cx"]):
        ys = (b["min"], b["rect"][1], b["med"], b["rect"][3], b["max"])
        # (the clipping box ties a whisker end beyond the plot to its graph,
        # as for clipped outliers: MSR23_Anisha-003's 2012 box)
        pts: list[Symbol] = [Symbol(shape=name, cx=b["cx"], cy=y, size=b["w"], filled=True,
                              rgb=b["rgb"], idx=b["idx"], clip=b["clip"]) for name, y in zip(BOX_SHAPES, ys)]
        out.append((b["rect"], pts))
    return out


def _boxes_upright(rects: list[tuple[Box, Path]], hs: list[Stroke], vs: list[Stroke], span: float, tol: Pt,
                   swapped: bool = False, held: Sequence[Box] = (), lone_at: float | None = None,
                   colours: dict[Stroke, RGB | None] | None = None, short_caps: bool = False) -> list[BoxPoints]:
    """The upright boxes among rects [(rect, path)] with the horizontal
    strokes hs [(lo, hi, y)] and vertical ones vs [(x, lo, hi)]; span is
    the plot's width (boxes are narrower than a third of it).
    (Strokes filed by their left end and by their x: every rect against
    every stroke took 317 s of ESEUR-102's 100 000 points and 164 000
    strokes.  Medians are taken in their drawn order, as before.)
    `swapped`: rects and strokes are in the frame with x and y swapped
    (horizontal boxes), and so must the paths' clip boxes be.  `held`: the
    boxes of violin bodies; a box with its median inside, held by one and
    centred on it (within 2 pt), is a box plot alone (a violin's inner
    box: icsme22-007, one violin, its whiskers of no length).  `lone_at`:
    the one tick of a category axis of one category, where one box with
    whiskers and its median inside is enough.  `colours`: the strokes'
    colours by _stroke_key (a whisker short of its box is of its colour)."""
    found: list[_FoundBox] = []
    h_ix = SortedIndex(list(enumerate(hs)), key=lambda e: e[1][0])
    v_ix = SortedIndex(vs, key=lambda v: v[0])
    # small squares, by their middle's x: a box's median drawn as a square
    # on its centre line, no stroke across (Statistica's box plots:
    # RankPseudo-RankIndependentObs-282)
    squares = SortedIndex([((q[0] + q[2]) / 2, (q[1] + q[3]) / 2, q[2] - q[0])
                           for q, _ in rects if abs((q[2] - q[0]) - (q[3] - q[1])) <= _BOX_TOL_PT],
                          key=lambda e: e[0])
    # (the white rectangles once, the bands a median may be: every rect
    # against every other took 239 s of 25 000 square markers - pdf-stress
    # bundle of 2026-12-15, seed 4, 1897c3b50559, a TIMEOUT)
    white = [(q, qp) for q, qp in rects if qp.fill and qp.fill_rgb is not None and min(qp.fill_rgb) >= _BAND_WHITE]
    for r, p in rects:
        bx0, by0, bx1, by1 = r
        bw, cx = bx1 - bx0, (bx0 + bx1) / 2
        # (at least 1.1 pt thick: logpaper5Rediscoveries-007's data markers,
        # 0.8 pt dashes with a piece of error bar across, are no boxes)
        # (a lone box on the one category's tick may be wider: ggplot2 4.0
        # draws it across 0.63 of the plot - pdf-stress case b6a0eb3501f6)
        wide = span * (_BOX_LONE_SPAN if lone_at is not None and abs(cx - lone_at) <= _BOX_LONE_PT else 1 / _BOX_MAX_SPAN)
        if bw >= wide or bw < _BOX_MIN_W_PT:
            continue
        meds, clipped_med, square_med, band_med = _medians(r, h_ix, tol, squares, white, p, swapped)
        if not meds:
            continue
        med = min(meds, key=lambda y: abs(y - (by0 + by1) / 2))
        # a stroke along the centre line from end to end inside the box
        # crosses the median: a square marker with a plus in it (R's pch
        # 12: wp_21_1036-019), no box (whiskers lie outside a box)
        # (within a tenth of the box's length of its ends: a whisker stub
        # beside a box 0.25 pt long is no such stroke, 2305.15675v1-015)
        end_tol = min(tol, _BOX_EDGE_FRAC * (by1 - by0))
        # (the strokes at the box's x reaching its height: every test below
        # needs one - ESEUR page 161's columns of thousands of ticks, read
        # four times for each box)
        # (failing a whisker at its end, one stopping up to two line widths
        # short of the box's outline, outside it: UCL_PhD_LusineTarkhanyan_
        # 2015-162's SPSS boxes, outlined 0.56 pt wide, their whiskers 0.56
        # and 1.12 pt off their ends)
        lw = p.line_width or 0.0 if p.stroke else 0.0
        reach = tol + min(_WHISKER_GAP_LWS * lw, _WHISKER_GAP_MAX_PT)
        near = [(x, lo, hi) for x, lo, hi in v_ix.between(cx - tol, cx + tol)
                if abs(x - cx) <= tol and hi >= by0 - reach and lo <= by1 + reach]
        if any(abs(x - cx) <= tol and lo >= by0 - end_tol and hi <= by1 + end_tol and
               hi - lo >= _BOX_WHISKER_FRAC * (by1 - by0) for x, lo, hi in near):
            continue
        low, high = _whiskers(r, colours, p, near, tol, reach, h_ix)
        # (a square counts as a median only in a box with whiskers: a
        # marker on a grey tile of seaborn's darkgrid background is no
        # box plot - mpl-background-grid)
        if square_med and not (low or high):
            continue
        # (caps narrower than the box at both whisker ends - at the box's
        # own ends where a whisker has no length: seaborn draws them, a bar
        # with an error bar has none at its foot.  LLMisBoxChocolatesNon-
        # determinis-05's boxes of mostly zero values, their medians on 0)
        ends = (min(low) if low else by0, max(high) if high else by1)
        end_caps = [cy for _, (lo, hi, cy) in h_ix.between(bx0 - bw, bx1)
                    if abs((lo + hi) / 2 - cx) <= tol and hi - lo < _CAP_FOOT_FRAC * bw]
        whisker = bool(low or high)
        # (a whisker too short to be told from none: its cap stands off the
        # box's end - pdf-stress seed 20's 0a8a25d6bd45, 0.2 pt)
        if not low and short_caps:
            low = [c for c in end_caps if by0 - tol <= c < by0 - _CAP_OFF_PT]
        if not high and short_caps:
            high = [c for c in end_caps if by1 + _CAP_OFF_PT < c <= by1 + tol]
        capped_ends = all(any(abs(c - e) <= tol for c in end_caps) for e in ends)
        found.append({"rect": r, "cx": cx, "w": bw, "med": med, "band_med": band_med, "capped": capped_ends,
                      "min": min(low) if low else by0, "max": max(high) if high else by1,
                      "whisker": whisker,
                      # (nearer an end when the box is flat, with a whisker both
                      # ways: pdf-stress seed 13's f5915ed030ad, 0.67 pt)
                      # (or a notched box's own, wherever: ESEUR-227's at its quartile)
                      "inside": by0 + tol < med < by1 - tol or clipped_med or any(_notched_box(sp) is not None for sp in p.subpaths) or
                      bool(low and high) and by1 - by0 <= _FLAT_MEDIAN * tol and by0 + _FLAT_IN_PT < med < by1 - _FLAT_IN_PT,
                      "clipped_med": clipped_med,
                      "rgb": p.fill_rgb if p.fill else p.stroke_rgb, "idx": p.idx,
                      "clip": p.clip})
    # (a median at a clipped end counts only beside a box whose median is
    # drawn: bars on a log scale run far below the plot too -
    # 2401.16279-023's bars with error bars)
    if not any(b["whisker"] and b["inside"] and not b["clipped_med"] for b in found):
        found = [b for b in found if not b["clipped_med"]]
    sure = _sure_boxes(found, lone_at, held, tol)
    if not sure:
        return []
    return _box_points(sure, found)


_FLAT_MEDIAN = 3.0        # a flat box: up to 3 times the 0.3 pt its parts meet within (0.67 pt)
_FLAT_IN_PT = 0.1         # its median 0.1 pt or more inside (0.28)
_WHISKER_GAP_LWS = 2.0    # a whisker's gap to its box: up to twice the box's line width (UCL_PhD_LusineTarkhanyan_2015-162: 0.56 and 1.12 pt off boxes outlined 0.56 pt wide)
_WHISKER_GAP_MAX_PT = 1.5  # and 1.5 pt at most (UCL_PhD_LusineTarkhanyan_2015-162)
PLAIN_BODY_SEGS = 20     # a violin's body: a filled outline of 20 edges or more


# (once for all graphs and both orientations: ESEUR page 161's 20 graphs
# each read every path twice)
@once_a_page
def violin_parts(paths: list[Path]) -> list[tuple[Path, Subpath, Box]]:
    """The subpaths that may be a violin's body or a one-line stroke, with
    their boxes, in drawing order: only those can count (the box of others
    is never needed - S1383762124002030's 472 000 circles were each boxed
    four times over)."""
    return [(p, sp, subpath_bbox(sp)) for p in paths for sp in p.subpaths
           if (p.fill and len(sp.segs) >= PLAIN_BODY_SEGS) or (p.stroke and len(sp.segs) == 1)]


def _medians(r: Box, h_ix: SortedIndex[tuple[int, Stroke]], tol: Pt,
             squares: SortedIndex[tuple[float, float, float]], white: list[tuple[Box, Path]], p: Path,
             swapped: bool) -> tuple[list[float], bool, bool, bool]:
    """The heights where a box's median may be, and how it is drawn: as a
    square, as a white band, or cut off with the box's end."""
    bx0, by0, bx1, by1 = r
    bw, cx = bx1 - bx0, (bx0 + bx1) / 2
    et = _BOX_EDGE_FRAC * bw
    meds = [y for _, (lo, hi, y) in sorted(h_ix.between(bx0 - et, bx0 + et))
            if abs(lo - bx0) <= et and abs(hi - bx1) <= et and by0 - tol <= y <= by1 + tol]
    clipped_med = False
    square_med = False
    if not meds:
        meds = [y for x, y, w in squares.between(cx - tol, cx + tol)
                if abs(x - cx) <= tol and w <= _BOX_MARK_FRAC * bw and by0 + tol < y < by1 - tol]
        square_med = bool(meds)
    band_med = False
    if not meds:
        # (a white band across the box, its median: S-PLUS -
        # SamplingDesign_and_Analysis-318; at the box's end when it
        # touches it, else its middle)
        for q, qp in white:
            if qp is not p and abs(q[0] - bx0) <= et and abs(q[2] - bx1) <= et and by0 - tol <= q[1] and q[3] <= by1 + tol and \
                    q[3] - q[1] <= _BAND_THIN * (by1 - by0):
                meds = [by1 if abs(q[3] - by1) <= _BAND_EDGE_PT else by0 if abs(q[1] - by0) <= _BAND_EDGE_PT
                        else (q[1] + q[3]) / 2]
                band_med = True
                break
    if not meds:
        # (a box running out of its clip box with no median shown has
        # its median at that clipped end: ISCME2019Zeinab-008's boxes
        # of median 0 on a log scale, drawn from y = -14810, the median
        # line left out)
        c = p.clip
        if c is not None and swapped:
            c = swap_xy(c)
        far = c[3] - c[1] if c is not None else 0.0     # (past the clip by more than its height)
        if c is not None and by0 < c[1] - far:
            meds = [by0]
        elif c is not None and by1 > c[3] + far:
            meds = [by1]
        clipped_med = True
    return meds, clipped_med, square_med, band_med


def _whiskers(r: Box, colours: dict[Stroke, RGB | None] | None, p: Path,
              near: list[Stroke], tol: Pt, reach: Pt,
              h_ix: SortedIndex[tuple[int, Stroke]]) -> tuple[list[float], list[float]]:
    """The far ends of a box's whiskers, below and above it."""
    bx0, by0, bx1, by1 = r
    bw, cx = bx1 - bx0, (bx0 + bx1) / 2
    # (of the outline's colour: not a light grid line broken where the
    # box stands, 2308.16729-015's)
    def own(x: float, lo: float, hi: float) -> bool:
        return colours is not None and p.stroke and colours.get(_stroke_key(x, lo, hi)) == p.stroke_rgb
    low = [lo for x, lo, hi in near if abs(x - cx) <= tol and abs(hi - by0) <= tol and lo < by0 - tol] or \
        [lo for x, lo, hi in near if abs(x - cx) <= tol and by0 - reach <= hi < by0 and lo < by0 - reach and own(x, lo, hi)]
    high = [hi for x, lo, hi in near if abs(x - cx) <= tol and abs(lo - by1) <= tol and hi > by1 + tol] or \
        [hi for x, lo, hi in near if abs(x - cx) <= tol and by1 < lo <= by1 + reach and hi > by1 + reach and own(x, lo, hi)]
    # (or one stroke from the lowest value to the highest, through the
    # box, drawn under it, capped at both ends: RankPseudo-
    # RankIndependentObs-282's whiskers - not a grid line along a
    # category through every box, 2305.15675v1-015's)
    # (the caps looked for only beside such a stroke: ThomasBockPhD-073's
    # 49 000 level strokes on one spot, against every square, took
    # over ten minutes)
    # (each stroke and cap once, the caps searched by place: there,
    # 49 000 strokes through one spot met 49 000 caps)
    # (or from an end of a box crossed by its median, side to side: zheng-
    # phd-182's boxes up to 100% - not a bar's error bar from its foot, a
    # cap in the bar, 2020.01.30.927558.full-048)
    def crossed() -> bool:
        # (a flat bar filled is noted as the line along its middle too)
        return any(abs(lo - bx0) <= tol and abs(hi - bx1) <= tol and by0 - tol <= cy <= by1 + tol and
                   abs(cy - (by0 + by1) / 2) > _BOX_FLAT_PT for _, (lo, hi, cy) in h_ix.between(bx0 - bw, bx1))
    through = sorted({(lo, hi) for x, lo, hi in near if abs(x - cx) <= tol and lo <= by0 + tol and hi >= by1 - tol and
                      (lo < by0 - tol and hi > by1 + tol or (lo < by0 - tol or hi > by1 + tol) and crossed())})
    if through:
        caps = sorted({cy for _, (lo, hi, cy) in h_ix.between(bx0 - bw, bx1)
                       if abs((lo + hi) / 2 - cx) <= tol and hi - lo <= bw + tol})

        def capped(y: float) -> float | None:
            # (the cap nearest the end, within 1 pt: a dashed whisker's
            # dashes may stop short of it - SamplingDesign_and_Analysis-318)
            near = [c for c in caps if abs(c - y) <= max(tol, _CAP_REACH_PT)]
            return min(near, key=lambda c: abs(c - y)) if near else None
        through = [(clo, chi) for lo, hi in through
                   if (clo := capped(lo)) is not None and (chi := capped(hi)) is not None]
    # (to the box's own end on a side without a whisker: zheng-phd-182's
    # boxes up to 100%)
    low += [lo for lo, _ in through if lo < by0 - tol]
    high += [hi for _, hi in through if hi > by1 + tol]
    return low, high


