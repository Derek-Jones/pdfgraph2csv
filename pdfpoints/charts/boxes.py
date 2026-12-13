"""Box plots (boxes, medians, whiskers, also boxes of no length) and
violins.
"""

from __future__ import annotations

import bisect
import collections
import math
from typing import Literal, TypedDict

from ..geometry import (
    height,
    median,
    mid_x,
    mid_y,
    same_box,
    single_line,
    subpath_bbox,
    tolerance,
    vertices,
    width,
)
from ..model import RGB, Box, GraphOut, Path, Subpath, Symbol, is_nominal
from ..scope import PageCache
from ..spatial import SortedIndex

BOX_SHAPES = ("box-min", "box-q1", "box-median", "box-q3", "box-max")

# an upright stroke or thin piece of a violin: (x, low end, high end, width, path)
_Upright = tuple[float, float, float, float, Path]

_BOX_CLOSE_PT = 0.01  # a box's outline closed within 0.01 pt
_BOX_MIN_PT = 0.5     # a box is 0.5 pt or more one way


def _box_rect(sp: Subpath) -> Box | None:
    """(x0, y0, x1, y1) of an axis-aligned rectangle traced by a subpath of
    straight segments (closed, or ending where it began), allowing one of
    no height (a box whose quartiles coincide), or None."""
    # (3 or 4 segments: 4 or 5 vertices - tested first, so that the
    # hundreds of thousands of one-stroke marks of a scatter cost nothing)
    if len(sp.segs) not in (3, 4) or sp.segs.has_curves():
        return None
    pts = vertices(sp)
    if len(pts) == 5 and math.hypot(pts[4][0] - pts[0][0], pts[4][1] - pts[0][1]) <= _BOX_CLOSE_PT:
        pts = pts[:4]
    if len(pts) != 4:
        return None
    for p, q in zip(pts, pts[1:] + pts[:1]):
        if abs(p[0] - q[0]) > _BOX_CLOSE_PT and abs(p[1] - q[1]) > _BOX_CLOSE_PT:
            return None
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    # (0.5 pt across in one direction at least: a horizontal box may be
    # shorter along x - 2305.15675v1-015's are 0.42 pt long, 9 pt thick;
    # the thickness across is tested with the boxes)
    if max(xs) - min(xs) < _BOX_MIN_PT and max(ys) - min(ys) < _BOX_MIN_PT:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


# a box (or a violin's box) and its five points: box-min, box-q1, box-median, box-q3, box-max
BoxPoints = tuple[Box, list[Symbol]]

_VIOLIN_EDGE_PT = 0.3      # violin pieces at one x, colours and edges within 0.3
_VIOLIN_MIN_SEGS = 20      # a violin outline has 20 segments or more
_VIOLIN_LONG_SEGS = 8      # or 8 or more when 3 times as long as wide (2355585.2355594-022)
_VIOLIN_LONG = 3
_VIOLIN_MIN_PT = 0.5       # pieces 0.5 pt or more
_VIOLIN_STROKE_PT = 1.5    # thin upright strokes at most 1.5 pt wide
_VIOLIN_MIN_H_PT = 0.02    # and over 0.02 pt tall
_VIOLIN_SQUAT_PT = 0.8     # (not as wide as tall when 0.8 pt or more)
_VIOLIN_LEVEL_MAX_PT = 12  # level marks at most 12 pt wide
_VIOLIN_THIN_PT = 0.05     # a hairline: 0.05 pt or less
_VIOLINS_MIN_STROKES = 6   # 6 upright strokes or more
_VIOLIN_THICK = 1.6        # a thick stroke: 1.6 times the thin one or more
_VIOLIN_MEDIAN_MIN = 1.5   # a median mark 1.5 to 6 times the thick stroke's width
_VIOLIN_MEDIAN_MAX = 6     # (the widest median mark, in thick widths)
_VIOLINS_MIN = 3           # 3 violins or more
_VIOLIN_REF_FRAC = 0.8     # a reference level in 80% of the violins


def find_violins(graph: GraphOut, paths: list[Path]) -> list[BoxPoints]:
    """Violin plots with an inner box, standing (_violins) or else lying
    down on the rows of a category y axis (2355585.2355594-022: seven lying
    violins of one row each, their inner boxes along x)."""
    out = _violins(graph, paths, False)
    if out or not is_nominal(graph["y"]):
        return out                      # (lying violins stand on the rows of a category y axis)
    return _violins(graph, paths, True)


def _violins(graph: GraphOut, paths: list[Path], lying: bool) -> list[BoxPoints]:
    """Violin plots with an inner box (2355585.2355594-006: matplotlib
    violins of 31 benchmarks in four stacked panels, every stroke written
    as a filled outline): [(outline box, [points])] like find_boxes, the
    points box-min, box-q1, box-median, box-q3 and box-max on the violin's
    centre line.  At one x (within 0.3 pt), thin upright strokes (filled
    outlines at most 1.5 pt wide, or stroked lines) of which some are 1.6
    times as thick as the thinnest: the thick ones span the quartiles, all
    of them the minimum to the maximum; a short level stroke centred on
    that x (1.5 to 6 times the thick one's width, within 0.3 pt) between
    the quartiles is the median.  The thick ones are 1.6 times as wide as
    the commonest width (slivers where pieces overlap are no measure).
    Pieces may be of any height from 0.02 pt (a flat violin's whisker and
    box are specks: the IPC panel's), but not wider than tall when 0.8 pt
    wide or more (the dots of dotted grid lines); a group keeps the pieces
    of its widest piece's colour (within 0.3 per channel: not the slivers
    of a red reference line crossing the violins).  A
    violin stands round them: a closed outline of 20 edges or more, curved,
    centred on that x (within 2 pt), holding the middle of the group's
    longest widest piece (the density runs on past the minimum and
    maximum), the pieces sticking out past it (by over 1 pt) left out;
    groups round one outline are one.  A violin with no thick piece (the quartiles coincide) but a
    median line gives the minimum, median and maximum.  Level marks at one
    height (within 0.5 pt) in 80% of the violins marked or more are a reference
    line's marks, not medians: then no medians are reported.  Three
    violins or more in the graph, or none.  `lying`: all of it in the frame
    with x and y swapped (violins lying down), the boxes and points given
    back in the page's."""

    def turn(b: Box) -> Box:
        return (b[1], b[0], b[3], b[2]) if lying else b
    x0, y0, x1, y1 = turn(graph["rect"])
    ups: list[_Upright] = []
    levels: list[tuple[float, float, float, float, Path]] = []   # level marks: (x, y, width, thickness, path)
    outlines: list[Box] = []
    for p in paths:
        for sp in p.subpaths:
            if not sp.segs:
                continue
            b = turn(subpath_bbox(sp))
            w, h = width(b), height(b)
            cx, cy = mid_x(b), mid_y(b)
            if not (x0 <= cx <= x1 and y0 - 1 <= cy <= y1 + 1):
                continue
            # (tick marks start on the plot's edge: no part of a violin)
            on_edge = b[1] <= y0 + _VIOLIN_EDGE_PT or b[3] >= y1 - _VIOLIN_EDGE_PT
            # (a flat violin may be under 2 pt tall: the bottom panel's #26)
            # (or of 8 edges or more when three times as long as wide: a
            # violin pointed as a diamond, 2355585.2355594-022's top row -
            # no round marker is so long)
            if p.fill and w > 2 and h > _VIOLIN_MIN_PT and sp.segs.has_curves() and \
                    (len(sp.segs) >= _VIOLIN_MIN_SEGS or
                     (len(sp.segs) >= _VIOLIN_LONG_SEGS and h >= _VIOLIN_LONG * w)):
                outlines.append(b)
            if p.fill and not p.stroke:
                # (pieces of any height: a flat violin's whisker and box are
                # specks - not the dots of a dotted grid line, wider than tall)
                if w <= _VIOLIN_STROKE_PT and h >= _VIOLIN_MIN_H_PT and not on_edge and not (w >= _VIOLIN_SQUAT_PT and h < w):
                    ups.append((cx, b[1], b[3], w, p))
                elif h <= _VIOLIN_STROKE_PT and w >= _VIOLIN_STROKE_PT * h and w <= _VIOLIN_LEVEL_MAX_PT:
                    levels.append((cx, cy, w, h, p))
            elif p.stroke and not p.fill and not p.dash and sp.segs.single_line_end() is not None:
                # (no dashed or dotted line: grid lines and reference lines
                # through the violins - 2355585.2355594-022's dotted rows,
                # along each lying violin's middle)
                lw = (p.style or (1.0,))[0] or 0.1
                if w <= _VIOLIN_THIN_PT and h > _VIOLIN_MIN_PT and not on_edge:
                    ups.append((cx, b[1], b[3], lw, p))
                elif h <= _VIOLIN_THIN_PT and _VIOLIN_STROKE_PT * lw <= w <= _VIOLIN_LEVEL_MAX_PT:
                    levels.append((cx, cy, w, lw, p))
    if len(ups) < _VIOLINS_MIN_STROKES or not outlines:
        return []
    ups.sort(key=lambda u: u[0])
    groups: list[list[_Upright]] = []
    cur = [ups[0]]
    for u in ups[1:]:
        if u[0] - cur[-1][0] <= _VIOLIN_EDGE_PT:
            cur.append(u)
        else:
            groups.append(cur)
            cur = [u]
    groups.append(cur)
    # (groups round one violin outline are one: an off-centre sliver may
    # break a chain of pieces - the IPC panel's #16)
    by_box: dict[Box, list[_Upright]] = {}

    def colour(u: _Upright) -> RGB:
        p = u[4]
        return (p.fill_rgb if p.fill else p.stroke_rgb) or (0.0, 0.0, 0.0)
    for grp in groups:
        # (one colour family, the widest piece's - the longest of the
        # widest: a red line's sliver crossing a box is as wide as the box,
        # 2355585.2355594-022's dashed line at 1.00 - slivers of a reference
        # line laid over the violins - dark red where it crosses them - are
        # no part of them)
        ref = colour(max(grp, key=lambda u: (round(u[3], 2), u[2] - u[1])))
        grp = [u for u in grp if max(abs(a - b) for a, b in zip(colour(u), ref)) <= _VIOLIN_EDGE_PT]
        if not grp or max(u[2] - u[1] for u in grp) < _VIOLIN_MIN_PT:
            continue            # (specks alone - slivers - make no violin)
        gx = sum(u[0] for u in grp) / len(grp)
        # (the largest: a violin's black outline holds its white body;
        # holding the middle of the group's main piece, the longest of the
        # widest - pieces sticking out past it, a whisker's end drawn on
        # beyond the violin's tip, are dropped: 2355585.2355594-022's grey
        # ends 1.4 pt past each violin's right tip)
        main = max(grp, key=lambda u: (round(u[3], 2), u[2] - u[1]))
        mm = 0.5 * (main[1] + main[2])
        box = max((ob for ob in outlines if abs(mid_x(ob) - gx) <= 2.0 and ob[1] <= mm <= ob[3]),
                  key=lambda ob: (width(ob)) * (height(ob)), default=None)
        inside = [u for u in grp if box[1] - 1.0 <= u[1] and u[2] <= box[3] + 1.0] if box is not None else []
        if box is not None and inside:
            by_box.setdefault(box, []).extend(inside)
    out = []
    for box, grp in by_box.items():
        ref = colour(max(grp, key=lambda u: (round(u[3], 2), u[2] - u[1])))
        grp = [u for u in grp if max(abs(a - b) for a, b in zip(colour(u), ref)) <= _VIOLIN_EDGE_PT]
        # (the commonest width is the whisker's: slivers 0.2 pt wide, where
        # pieces overlap, are no measure)
        widths = collections.Counter(round(u[3], 2) for u in grp)
        thin = min(w for w, n in widths.items() if n == max(widths.values()))
        thick = [u for u in grp if u[3] >= _VIOLIN_THICK * thin]
        if len(thick) == len(grp):
            continue
        x = sum(u[0] for u in grp) / len(grp)
        lo, hi = min(u[1] for u in grp), max(u[2] for u in grp)
        if thick:
            q1, q3 = min(u[1] for u in thick), max(u[2] for u in thick)
            tw = max(u[3] for u in thick)
        else:
            # (no box: the quartiles coincide - a median line and the
            # whisker only, reported without them)
            q1, q3, tw = lo, hi, 2 * thin
        meds = [lv for lv in levels if abs(lv[0] - x) <= _VIOLIN_EDGE_PT and q1 - _VIOLIN_MIN_PT <= lv[1] <= q3 + _VIOLIN_MIN_PT
                and _VIOLIN_MEDIAN_MIN * tw <= lv[2] <= _VIOLIN_MEDIAN_MAX * tw]
        ys = [lo, q1 if thick else None, None, q3 if thick else None, hi]
        if meds:
            # (the darkest, drawn first: a reference line laid over it is
            # another colour)
            m = min(meds, key=lambda lv: (sum(lv[4].fill_rgb or lv[4].stroke_rgb
                                              or (0, 0, 0)), lv[4].idx))
            ys[2] = m[1]
        elif not thick:
            continue                    # a bare line in an outline: no violin known
        if not thick:
            ys[1] = ys[3] = None
        p0 = (thick or grp)[0][4]
        rgb = p0.fill_rgb if p0.fill else p0.stroke_rgb
        pts: list[Symbol] = [{"shape": name, "cx": y if lying else x, "cy": x if lying else y, "size": tw,
                              "filled": True, "rgb": rgb, "idx": p0.idx, "clip": p0.clip}
                             for name, y in zip(BOX_SHAPES, ys) if y is not None]
        out.append((turn(box), pts))
    # level marks at one height in most violins are a reference, not their
    # medians (2355585.2355594-006: every violin marked at 10^0, the value
    # each benchmark is normalised to, the mark below some violins' first
    # quartile): no medians
    med_ys = [p["cx"] if lying else p["cy"] for _, pts in out for p in pts if p["shape"] == "box-median"]
    if len(med_ys) >= _VIOLINS_MIN:
        common = max(sum(1 for mc in med_ys if abs(mc - c) <= _VIOLIN_MIN_PT) for c in med_ys)
        if common >= _VIOLIN_REF_FRAC * len(med_ys):
            out = [(box, [p for p in pts if p["shape"] != "box-median"]) for box, pts in out]
    if len(out) >= _VIOLINS_MIN:
        return out
    # (two, each on a category's tick: 2355585.2355594-027's lower panel,
    # whose third violin is flat against the plot's top, no whisker in it)
    mx = graph["y" if lying else "x"]["map"]
    ticks = [t for t, _ in mx["ticks"]] if mx["kind"] == "nominal" else []
    if len(out) >= _VIOLINS_ON_TICKS_MIN and ticks and \
            all(any(abs((pts[0]["cy"] if lying else pts[0]["cx"]) - t) <= _VIOLIN_TICK_PT for t in ticks)
                for _, pts in out):
        return out
    return []


_VIOLINS_ON_TICKS_MIN = 2   # two violins are enough when each stands on a category tick
_VIOLIN_TICK_PT = 1.0       # (within 1 pt)


_BOX_GRID_FRAC = 0.98  # an upright stroke across 98% of the plot is a grid line
_BOX_GRID_LIGHT = 0.85  # so is a light grey one (85% or more) from an edge of the plot
_BOX_GREY = 0.05        # (grey: its channels within 0.05)
_BOX_EDGE_PT = 1.0      # (within 1 pt)
_BOX_TOL_PT = 0.3       # box plot parts meet within 0.3 pt
_BOX_SAME_PT = 0.2      # boxes alike within 0.2 pt
_BOX_AXIS_PT = 0.01     # box edges axis-aligned within 0.01 pt
_BOX_BASE_PT = 0.75     # boxes on the baseline: within 0.75 pt
_BOX_BASE_FRAC = 0.005  # or 0.5% of the plot's height


def _clipped_in(r: Box, clip: Box | None, plot: Box, tol: float) -> bool:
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


def find_boxes(graph: GraphOut, paths: list[Path]) -> list[BoxPoints]:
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
    boxes too."""
    x0, y0, x1, y1 = graph["rect"]
    tol = _BOX_TOL_PT
    rects = {}
    hs, vs = [], []
    h_paths = {}
    for p in paths:
        for sp in p.subpaths:
            r = _box_rect(sp) if (p.fill or p.stroke) else None
            if r is None and (p.fill or p.stroke):
                r = _box_rect_flat(sp)
            if r is not None:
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
            seg = single_line(sp) if p.stroke else None
            if seg is None:
                continue
            a, b = seg
            if abs(a[1] - b[1]) <= _BOX_AXIS_PT and abs(a[0] - b[0]) > _BOX_AXIS_PT:
                hs.append((min(a[0], b[0]), max(a[0], b[0]), a[1]))
                h_paths.setdefault((round(hs[-1][0], 2), round(hs[-1][1], 2), round(a[1], 2)), []).append(p)
            elif abs(a[0] - b[0]) <= _BOX_AXIS_PT and abs(a[1] - b[1]) > _BOX_AXIS_PT:
                rgb = p.stroke_rgb or (0.0, 0.0, 0.0)
                lo, hi = min(a[1], b[1]), max(a[1], b[1])
                if (hi - lo >= _BOX_GRID_FRAC * (y1 - y0) and
                        lo >= y0 - _BOX_EDGE_PT and hi <= y1 + _BOX_EDGE_PT) or (
                        sum(rgb) / 3 >= _BOX_GRID_LIGHT and max(rgb) - min(rgb) <= _BOX_GREY and
                        (lo <= y0 + _BOX_EDGE_PT or hi >= y1 - _BOX_EDGE_PT)):
                    continue      # (a grid line through the plot, or a light piece of one
                                  # from its edge, is no whisker: 2308.16729-015's ggplot
                                  # lines at each category, broken where a box stands;
                                  # MSR23_Anisha-003's whiskers run on past the top,
                                  # clipped, and its moccasin ones are not grey)
                vs.append(((a[0] + b[0]) / 2, min(a[1], b[1]), max(a[1], b[1])))
    allr = [rp for lst in rects.values() for rp in lst]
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
    def numeric(orient: Literal["x", "y"]) -> bool:
        m = graph[orient].get("map")
        return m is None or m.get("kind") != "nominal"
    out = _boxes_upright(allr, hs, vs, x1 - x0, tol) if numeric("y") else []
    # (boxes that all end on the line of value 0 are bars hanging from (or
    # standing on) zero with error bars: the cap inside a bar looked like a
    # median, the bar beyond its end like a whisker -
    # 2020.01.30.927558.full-023)
    m = graph["y"]["map"]
    if out and m.get("kind") == "linear" and m.get("a"):
        yz = -m["b"] / m["a"]
        if all(min(abs(r[1] - yz), abs(r[3] - yz)) <= tolerance(_BOX_BASE_PT, _BOX_BASE_FRAC, (y1 - y0)) for r, _ in out):
            return []
    if out or not numeric("x"):
        return out
    # horizontal boxes: the same in the frame with x and y swapped
    sw = [((r[1], r[0], r[3], r[2]), p) for r, p in allr]
    hs_t = [(lo, hi, x) for x, lo, hi in vs]
    vs_t = [(y, lo, hi) for lo, hi, y in hs]
    out = _boxes_upright(sw, hs_t, vs_t, y1 - y0, tol, swapped=True)
    back = []
    for r, pts in out:
        for q in pts:
            q["cx"], q["cy"] = q["cy"], q["cx"]
        back.append(((r[1], r[0], r[3], r[2]), pts))
    return back


_BOX_FLAT_PT = 0.01  # a flat box edge: 0.01 pt thick or less
_FLAT_BOX_STROKES = 3  # a box of no length as strokes: one stroke three times over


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
_BOX_MIN_W_PT = 1.5      # and 1.5 pt or more
_BOX_EDGE_FRAC = 0.1     # box parts line up within 10% of its width
_BOX_WHISKER_FRAC = 0.9  # a box side spans 90% of it
_BOX_MARK_FRAC = 0.3     # a median square at most 0.3 of its box's width (RankPseudo-RankIndependentObs-282)
_BOXES_MIN = 3           # 3 boxes or more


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
    rgb: RGB | None
    idx: int
    clip: Box | None


def _boxes_upright(rects: list[tuple[Box, Path]], hs: list[tuple[float, float, float]], vs: list[tuple[float, float, float]], span: float, tol: float,
                   swapped: bool = False) -> list[BoxPoints]:
    """The upright boxes among rects [(rect, path)] with the horizontal
    strokes hs [(lo, hi, y)] and vertical ones vs [(x, lo, hi)]; span is
    the plot's width (boxes are narrower than a third of it).
    (Strokes filed by their left end and by their x: every rect against
    every stroke took 317 s of ESEUR-102's 100 000 points and 164 000
    strokes.  Medians are taken in their drawn order, as before.)
    `swapped`: rects and strokes are in the frame with x and y swapped
    (horizontal boxes), and so must the paths' clip boxes be."""
    found: list[_FoundBox] = []
    h_ix = SortedIndex(list(enumerate(hs)), key=lambda e: e[1][0])
    v_ix = SortedIndex(vs, key=lambda v: v[0])
    # small squares, by their middle's x: a box's median drawn as a square
    # on its centre line, no stroke across (Statistica's box plots:
    # RankPseudo-RankIndependentObs-282)
    squares = SortedIndex([((q[0] + q[2]) / 2, (q[1] + q[3]) / 2, q[2] - q[0])
                           for q, _ in rects if abs((q[2] - q[0]) - (q[3] - q[1])) <= _BOX_TOL_PT],
                          key=lambda e: e[0])
    for r, p in rects:
        bx0, by0, bx1, by1 = r
        bw, cx = bx1 - bx0, (bx0 + bx1) / 2
        # (at least 1.5 pt thick: logpaper5Rediscoveries-007's data markers,
        # 0.8 pt dashes with a piece of error bar across, are no boxes)
        if bw >= span / _BOX_MAX_SPAN or bw < _BOX_MIN_W_PT:
            continue
        et = _BOX_EDGE_FRAC * bw
        meds = [y for _, (lo, hi, y) in sorted(h_ix.between(bx0 - et, bx0 + et))
                if abs(lo - bx0) <= et and abs(hi - bx1) <= et and by0 - tol <= y <= by1 + tol]
        clipped_med = False
        square_med = False
        if not meds:
            meds = [y for x, y, w in squares.between(cx - tol, cx + tol)
                    if abs(x - cx) <= tol and w <= _BOX_MARK_FRAC * bw and by0 + tol < y < by1 - tol]
            square_med = bool(meds)
        if not meds:
            # (a box running out of its clip box with no median shown has
            # its median at that clipped end: ISCME2019Zeinab-008's boxes
            # of median 0 on a log scale, drawn from y = -14810, the median
            # line left out)
            c = p.clip
            if c is not None and swapped:
                c = (c[1], c[0], c[3], c[2])
            far = c[3] - c[1] if c is not None else 0.0     # (past the clip by more than its height)
            if c is not None and by0 < c[1] - far:
                meds = [by0]
            elif c is not None and by1 > c[3] + far:
                meds = [by1]
            else:
                continue
            clipped_med = True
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
        near = [(x, lo, hi) for x, lo, hi in v_ix.between(cx - tol, cx + tol)
                if abs(x - cx) <= tol and hi >= by0 - tol and lo <= by1 + tol]
        if any(abs(x - cx) <= tol and lo >= by0 - end_tol and hi <= by1 + end_tol and
               hi - lo >= _BOX_WHISKER_FRAC * (by1 - by0) for x, lo, hi in near):
            continue
        low = [lo for x, lo, hi in near if abs(x - cx) <= tol and abs(hi - by0) <= tol and lo < by0 - tol]
        high = [hi for x, lo, hi in near if abs(x - cx) <= tol and abs(lo - by1) <= tol and hi > by1 + tol]
        # (or one stroke from the lowest value to the highest, through the
        # box, drawn under it, capped at both ends: RankPseudo-
        # RankIndependentObs-282's whiskers - not a grid line along a
        # category through every box, 2305.15675v1-015's)
        # (the caps looked for only beside such a stroke: ThomasBockPhD-073's
        # 49 000 level strokes on one spot, against every square, took
        # over ten minutes)
        # (each stroke and cap once, the caps searched by place: there,
        # 49 000 strokes through one spot met 49 000 caps)
        through = sorted({(lo, hi) for x, lo, hi in near if abs(x - cx) <= tol and lo < by0 - tol and hi > by1 + tol})
        if through:
            caps = sorted({cy for _, (lo, hi, cy) in h_ix.between(bx0 - bw, bx1)
                           if abs((lo + hi) / 2 - cx) <= tol and hi - lo <= bw + tol})

            def capped(y: float, caps: list[float] = caps) -> bool:
                i = bisect.bisect_left(caps, y - tol)
                return i < len(caps) and caps[i] <= y + tol
            through = [(lo, hi) for lo, hi in through if capped(lo) and capped(hi)]
        low += [lo for lo, _ in through]
        high += [hi for _, hi in through]
        # (a square counts as a median only in a box with whiskers: a
        # marker on a grey tile of seaborn's darkgrid background is no
        # box plot - mpl-background-grid)
        if square_med and not (low or high):
            continue
        found.append({"rect": r, "cx": cx, "w": bw, "med": med,
                      "min": min(low) if low else by0, "max": max(high) if high else by1,
                      "whisker": bool(low or high),
                      "inside": by0 + tol < med < by1 - tol or clipped_med,
                      "clipped_med": clipped_med,
                      "rgb": p.fill_rgb if p.fill else p.stroke_rgb, "idx": p.idx,
                      "clip": p.clip})
    # (a median at a clipped end counts only beside a box whose median is
    # drawn: bars on a log scale run far below the plot too -
    # 2401.16279-023's bars with error bars)
    if not any(b["whisker"] and b["inside"] and not b["clipped_med"] for b in found):
        found = [b for b in found if not b["clipped_med"]]
    sure = [b for b in found if b["whisker"] and b["inside"]]
    if len(sure) < 2:
        inside = [b for b in found if b["inside"]]
        if any(b["whisker"] for b in found) or len(inside) < _BOXES_MIN:
            return []
        sure = inside
    bw = median([b["w"] for b in sure])
    boxes = [b for b in found if any(b is s for s in sure) or abs(b["w"] - bw) <= _BOX_EDGE_FRAC * bw]
    out = []
    for b in sorted(boxes, key=lambda b: b["cx"]):
        ys = (b["min"], b["rect"][1], b["med"], b["rect"][3], b["max"])
        # (the clipping box ties a whisker end beyond the plot to its graph,
        # as for clipped outliers: MSR23_Anisha-003's 2012 box)
        pts: list[Symbol] = [{"shape": name, "cx": b["cx"], "cy": y, "size": b["w"], "filled": True,
                              "rgb": b["rgb"], "idx": b["idx"], "clip": b["clip"]} for name, y in zip(BOX_SHAPES, ys)]
        out.append((b["rect"], pts))
    return out


_PLAIN_BODY_SEGS = 20     # a violin's body: a filled outline of 20 edges or more
_PLAIN_BODY_MAX_FRAC = 0.5  # a violin body at most half the plot wide
_PLAIN_CENTRE_PT = 0.5    # its bar on its middle line, within 0.5 pt
_PLAIN_BAR_FRAC = 0.5     # the bar spanning half the body's length or more
_PLAIN_IN_PT = 1.0        # and inside it, within 1 pt
_PLAIN_THIN_PT = 0.05     # bars and caps are straight strokes 0.05 pt across or less
_PLAIN_END_PT = 0.5       # a cap at an end of the bar: within 0.5 pt
_PLAIN_MIN = 2            # two violins or more


def find_plain_violins(graph: GraphOut, paths: list[Path]) -> list[BoxPoints]:
    """Violins drawn as a filled body with a line along its middle from the
    lowest to the highest value, and level marks across it (matplotlib's
    violinplot: the bar, caps at its ends, a median line): upright or lying
    down.  [(body box, points)] like find_violins: box-min and box-max at
    the bar's ends and box-median at the one mark between them (none when
    there are several: means and medians both drawn), on the violin's
    middle line.  The body is a filled closed outline of 20 edges or more,
    straight or curved; the bar a straight stroke on its middle (within 0.5
    pt), half its length or more, inside it (within 1 pt); the marks are strokes across the bar,
    centred on it, no longer than the body is wide.  Two violins or more,
    all of one orientation; lying down only where none stand up."""
    for horizontal in (False, True):
        out = _plain_violins(graph, paths, horizontal)
        if len(out) >= _PLAIN_MIN:
            return out
    return []


# (each path list's candidate subpaths, made once for all graphs and both
# orientations: ESEUR page 161's 20 graphs each read every path twice) -
# by id of the list, kept with the list (so that its id stays its own)
# and its length (a list grown in place is another), for the page
_VIOLIN_PARTS: PageCache[int, tuple[list[Path], int, list[tuple[Path, Subpath, Box]]]] = PageCache()


def _violin_parts(paths: list[Path]) -> list[tuple[Path, Subpath, Box]]:
    """The subpaths that may be a violin's body or a one-line stroke, with
    their boxes, in drawing order: only those can count (the box of others
    is never needed - S1383762124002030's 472 000 circles were each boxed
    four times over)."""
    got = _VIOLIN_PARTS.get(id(paths))
    if got is not None and got[0] is paths and got[1] == len(paths):
        return got[2]
    out = [(p, sp, subpath_bbox(sp)) for p in paths for sp in p.subpaths
           if (p.fill and len(sp.segs) >= _PLAIN_BODY_SEGS) or (p.stroke and len(sp.segs) == 1)]
    _VIOLIN_PARTS[id(paths)] = (paths, len(paths), out)
    return out


def _plain_violins(graph: GraphOut, paths: list[Path], horizontal: bool) -> list[BoxPoints]:
    """find_plain_violins in one orientation: lying violins are found as
    upright ones with x and y swapped, and swapped back."""
    def sw(b: Box) -> Box:
        return (b[1], b[0], b[3], b[2]) if horizontal else b
    x0, y0, x1, y1 = sw(graph["rect"])
    bodies: list[tuple[Box, Path]] = []
    bars: list[tuple[float, float, float, Path]] = []      # (x, lo, hi, path)
    marks: list[tuple[float, float, float]] = []           # (x middle, y, length)
    for p, sp, box in _violin_parts(paths):
        b = sw(box)
        w, h = width(b), height(b)
        cx, cy = mid_x(b), mid_y(b)
        if not (x0 <= cx <= x1 and y0 <= cy <= y1):
            continue
        if p.fill and len(sp.segs) >= _PLAIN_BODY_SEGS and w > 2 and h > 2 and \
                w <= _PLAIN_BODY_MAX_FRAC * (x1 - x0):
            # (no wider than half the plot: two violins or more stand
            # side by side - Bach-PhD-132's filled areas across the
            # whole plot, a grid line down their middle, were none)
            bodies.append((b, p))
        elif p.stroke and sp.segs.single_line_end() is not None:
            if w <= _PLAIN_THIN_PT and h > _PLAIN_END_PT:
                bars.append((cx, b[1], b[3], p))
            elif h <= _PLAIN_THIN_PT and w > _PLAIN_END_PT:
                marks.append((cx, cy, w))
    out: list[BoxPoints] = []
    for b, _body in bodies:
        mid = mid_x(b)
        on = [bar for bar in bars if abs(bar[0] - mid) <= _PLAIN_CENTRE_PT and
              bar[1] >= b[1] - _PLAIN_IN_PT and bar[2] <= b[3] + _PLAIN_IN_PT and
              bar[2] - bar[1] >= _PLAIN_BAR_FRAC * (height(b))]
        if len(on) != 1:
            continue
        bx, lo, hi, bp = on[0]
        across = [m for m in marks if abs(m[0] - bx) <= _PLAIN_CENTRE_PT and m[2] <= (width(b)) + _PLAIN_IN_PT and
                  lo - _PLAIN_END_PT <= m[1] <= hi + _PLAIN_END_PT]
        inner = [m for m in across if m[1] - lo > _PLAIN_END_PT and hi - m[1] > _PLAIN_END_PT]
        ys: list[tuple[str, float]] = [("box-min", lo)]
        if len({round(m[1], 1) for m in inner}) == 1:
            ys.append(("box-median", inner[0][1]))
        ys.append(("box-max", hi))
        pts: list[Symbol] = []
        for name, y in ys:
            cx, cy = (y, bx) if horizontal else (bx, y)
            pts.append({"shape": name, "cx": cx, "cy": cy, "size": 0.0, "filled": True,
                        "rgb": bp.stroke_rgb, "idx": bp.idx, "clip": bp.clip})
        out.append((sw(b), pts))
    return out
