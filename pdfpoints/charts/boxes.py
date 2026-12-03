"""Box plots (boxes, medians, whiskers, also boxes of no length) and
violins.
"""

from __future__ import annotations

from typing import Any, Literal

import collections
import math

from ..geometry import median, subpath_bbox, vertices
from ..spatial import SortedIndex
from ..model import Box, Graph, Path, RGB, Subpath, Symbol


BOX_SHAPES = ("box-min", "box-q1", "box-median", "box-q3", "box-max")
_BOX_CLOSE_PT = 0.01  # a box's outline closed within 0.01 pt
_BOX_MIN_PT = 0.5     # a box is 0.5 pt or more one way


def _box_rect(sp: Subpath) -> Box | None:
    """(x0, y0, x1, y1) of an axis-aligned rectangle traced by a subpath of
    straight segments (closed, or ending where it began), allowing one of
    no height (a box whose quartiles coincide), or None."""
    if not sp["segs"] or sp["segs"].has_curves():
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


_VIOLIN_EDGE_PT = 0.3      # violin pieces at one x, colours and edges within 0.3
_VIOLIN_MIN_SEGS = 20      # a violin outline has 20 segments or more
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


def find_violins(graph: Graph, paths: list[Path]) -> list[tuple]:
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
    centred on that x (within 2 pt), holding the minimum to the maximum
    (within 1 pt; the density runs on past them); groups round one outline
    are one.  A violin with no thick piece (the quartiles coincide) but a
    median line gives the minimum, median and maximum.  Level marks at one
    height (within 0.5 pt) in 80% of the violins marked or more are a reference
    line's marks, not medians: then no medians are reported.  Three
    violins or more in the graph, or none."""
    x0, y0, x1, y1 = graph["rect"]
    ups, levels, outlines = [], [], []
    for p in paths:
        for sp in p["subpaths"]:
            if not sp["segs"]:
                continue
            b = subpath_bbox(sp)
            w, h = b[2] - b[0], b[3] - b[1]
            cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
            if not (x0 <= cx <= x1 and y0 - 1 <= cy <= y1 + 1):
                continue
            # (tick marks start on the plot's edge: no part of a violin)
            on_edge = b[1] <= y0 + _VIOLIN_EDGE_PT or b[3] >= y1 - _VIOLIN_EDGE_PT
            # (a flat violin may be under 2 pt tall: the bottom panel's #26)
            if p["fill"] and len(sp["segs"]) >= _VIOLIN_MIN_SEGS and w > 2 and h > _VIOLIN_MIN_PT and \
                    sp["segs"].has_curves():
                outlines.append(b)
            if p["fill"] and not p["stroke"]:
                # (pieces of any height: a flat violin's whisker and box are
                # specks - not the dots of a dotted grid line, wider than tall)
                if w <= _VIOLIN_STROKE_PT and h >= _VIOLIN_MIN_H_PT and not on_edge and not (w >= _VIOLIN_SQUAT_PT and h < w):
                    ups.append((cx, b[1], b[3], w, p))
                elif h <= _VIOLIN_STROKE_PT and w >= _VIOLIN_STROKE_PT * h and w <= _VIOLIN_LEVEL_MAX_PT:
                    levels.append((cx, cy, w, h, p))
            elif p["stroke"] and not p["fill"] and len(sp["segs"]) == 1 and \
                    sp["segs"][0][0] == "l":
                lw = (p.get("style") or (1.0,))[0] or 0.1
                if w <= _VIOLIN_THIN_PT and h > _VIOLIN_MIN_PT and not on_edge:
                    ups.append((cx, b[1], b[3], lw, p))
                elif h <= _VIOLIN_THIN_PT and _VIOLIN_STROKE_PT * lw <= w <= _VIOLIN_LEVEL_MAX_PT:
                    levels.append((cx, cy, w, lw, p))
    if len(ups) < _VIOLINS_MIN_STROKES or not outlines:
        return []
    ups.sort(key=lambda u: u[0])
    groups, cur = [], [ups[0]]
    for u in ups[1:]:
        if u[0] - cur[-1][0] <= _VIOLIN_EDGE_PT:
            cur.append(u)
        else:
            groups.append(cur)
            cur = [u]
    groups.append(cur)
    # (groups round one violin outline are one: an off-centre sliver may
    # break a chain of pieces - the IPC panel's #16)
    by_box = {}

    def colour(u: tuple) -> RGB:
        p = u[4]
        return (p.get("fill_rgb") if p["fill"] else p.get("stroke_rgb")) or (0.0, 0.0, 0.0)
    for grp in groups:
        # (one colour family, the widest piece's: slivers of a reference
        # line laid over the violins - dark red where it crosses them - are
        # no part of them)
        ref = colour(max(grp, key=lambda u: u[3]))
        grp = [u for u in grp if max(abs(a - b) for a, b in zip(colour(u), ref)) <= _VIOLIN_EDGE_PT]
        if not grp or max(u[2] - u[1] for u in grp) < _VIOLIN_MIN_PT:
            continue            # (specks alone - slivers - make no violin)
        gx = sum(u[0] for u in grp) / len(grp)
        glo, ghi = min(u[1] for u in grp), max(u[2] for u in grp)
        # (the largest: a violin's black outline holds its white body)
        box = max((ob for ob in outlines if abs((ob[0] + ob[2]) / 2 - gx) <= 2.0 and
                   ob[1] <= glo + 1.0 and ob[3] >= ghi - 1.0),
                  key=lambda ob: (ob[2] - ob[0]) * (ob[3] - ob[1]), default=None)
        if box is not None:
            by_box.setdefault(box, []).extend(grp)
    out = []
    for box, grp in by_box.items():
        ref = colour(max(grp, key=lambda u: u[3]))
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
            m = min(meds, key=lambda lv: (sum(lv[4].get("fill_rgb") or lv[4].get("stroke_rgb")
                                              or (0, 0, 0)), lv[4]["idx"]))
            ys[2] = m[1]
        elif not thick:
            continue                    # a bare line in an outline: no violin known
        if not thick:
            ys[1] = ys[3] = None
        p0 = (thick or grp)[0][4]
        rgb = p0.get("fill_rgb") if p0["fill"] else p0.get("stroke_rgb")
        pts: list[Symbol] = [{"shape": name, "cx": x, "cy": y, "size": tw, "filled": True, "rgb": rgb,
                              "idx": p0["idx"], "clip": p0.get("clip")}
                             for name, y in zip(BOX_SHAPES, ys) if y is not None]
        out.append((box, pts))
    # level marks at one height in most violins are a reference, not their
    # medians (2355585.2355594-006: every violin marked at 10^0, the value
    # each benchmark is normalised to, the mark below some violins' first
    # quartile): no medians
    med_ys = [p["cy"] for _, pts in out for p in pts if p["shape"] == "box-median"]
    if len(med_ys) >= _VIOLINS_MIN:
        common = max(sum(1 for mc in med_ys if abs(mc - c) <= _VIOLIN_MIN_PT) for c in med_ys)
        if common >= _VIOLIN_REF_FRAC * len(med_ys):
            out = [(box, [p for p in pts if p["shape"] != "box-median"]) for box, pts in out]
    return out if len(out) >= _VIOLINS_MIN else []


_BOX_GRID_FRAC = 0.98  # an upright stroke across 98% of the plot is a grid line
_BOX_GRID_LIGHT = 0.85  # so is a light grey one (85% or more) from an edge of the plot
_BOX_GREY = 0.05        # (grey: its channels within 0.05)
_BOX_EDGE_PT = 1.0      # (within 1 pt)
_BOX_TOL_PT = 0.3       # box plot parts meet within 0.3 pt
_BOX_SAME_PT = 0.2      # boxes alike within 0.2 pt
_BOX_AXIS_PT = 0.01     # box edges axis-aligned within 0.01 pt
_BOX_BASE_PT = 0.75     # boxes on the baseline: within 0.75 pt
_BOX_BASE_FRAC = 0.005  # or 0.5% of the plot's height


def find_boxes(graph: Graph, paths: list[Path]) -> list[tuple]:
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
        for sp in p["subpaths"]:
            r = _box_rect(sp) if (p["fill"] or p["stroke"]) else None
            if r is None and (p["fill"] or p["stroke"]):
                r = _box_rect_flat(sp)
            if r is not None:
                if x0 - tol <= r[0] and r[2] <= x1 + tol and y0 - tol <= r[1] and r[3] <= y1 + tol:
                    # a fill and an outline of one box (within 0.2 pt, not by
                    # rounding: S1383762124002030's differ across a rounding edge)
                    key = (round(r[0]), round(r[1]))
                    same = None
                    for kk in ((key[0] + i, key[1] + j) for i in (-1, 0, 1) for j in (-1, 0, 1)):
                        for n, (q, _) in enumerate(rects.get(kk, ())):
                            if all(abs(u - v) <= _BOX_SAME_PT for u, v in zip(q, r)):
                                same = (kk, n)
                    if same is None:
                        rects.setdefault(key, []).append((r, p))
                    elif p["fill"]:
                        rects[same[0]][same[1]] = (r, p)
                continue
            if not p["stroke"] or len(sp["segs"]) != 1 or sp["segs"][0][0] != "l":
                continue
            a, b = sp["start"], sp["segs"][0][-1]
            if abs(a[1] - b[1]) <= _BOX_AXIS_PT and abs(a[0] - b[0]) > _BOX_AXIS_PT:
                hs.append((min(a[0], b[0]), max(a[0], b[0]), a[1]))
                h_paths.setdefault((round(hs[-1][0], 2), round(hs[-1][1], 2), round(a[1], 2)), []).append(p)
            elif abs(a[0] - b[0]) <= _BOX_AXIS_PT and abs(a[1] - b[1]) > _BOX_AXIS_PT:
                rgb = p.get("stroke_rgb") or (0.0, 0.0, 0.0)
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
        m = ((graph[orient] if orient in graph else None) or {}).get("map")
        return m is None or m.get("kind") != "nominal"
    out = _boxes_upright(allr, hs, vs, x1 - x0, tol) if numeric("y") else []
    # (boxes that all end on the line of value 0 are bars hanging from (or
    # standing on) zero with error bars: the cap inside a bar looked like a
    # median, the bar beyond its end like a whisker -
    # 2020.01.30.927558.full-023)
    m = graph["y"]["map"]
    if out and m.get("kind") == "linear" and m.get("a"):
        yz = -m["b"] / m["a"]
        if all(min(abs(r[1] - yz), abs(r[3] - yz)) <= max(_BOX_BASE_PT, _BOX_BASE_FRAC * (y1 - y0)) for r, _ in out):
            return []
    if out or not numeric("x"):
        return out
    # horizontal boxes: the same in the frame with x and y swapped
    sw = [((r[1], r[0], r[3], r[2]), p) for r, p in allr]
    hs_t = [(lo, hi, x) for x, lo, hi in vs]
    vs_t = [(y, lo, hi) for lo, hi, y in hs]
    out = _boxes_upright(sw, hs_t, vs_t, y1 - y0, tol)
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
    if not sp["segs"] or sp["segs"].has_curves() or len(sp["segs"]) > 4:
        return None
    pts = vertices(sp)
    xs = [q[0] for q in pts]
    ys = [q[1] for q in pts]
    w, h = max(xs) - min(xs), max(ys) - min(ys)
    if (w <= _BOX_FLAT_PT) == (h <= _BOX_FLAT_PT):
        return None
    if not sp.get("closed") and math.hypot(pts[-1][0] - pts[0][0], pts[-1][1] - pts[0][1]) > _BOX_FLAT_PT:
        return None
    return (min(xs), min(ys), max(xs), max(ys))


_BOX_MAX_SPAN = 2        # a box is under half the plot wide
_BOX_MIN_W_PT = 1.5      # and 1.5 pt or more
_BOX_EDGE_FRAC = 0.1     # box parts line up within 10% of its width
_BOX_WHISKER_FRAC = 0.9  # a box side spans 90% of it
_BOXES_MIN = 3           # 3 boxes or more


def _boxes_upright(rects: list[tuple], hs: list[tuple[float, float, float]], vs: list[tuple[float, float, float]], span: float, tol: float) -> list[tuple]:
    """The upright boxes among rects [(rect, path)] with the horizontal
    strokes hs [(lo, hi, y)] and vertical ones vs [(x, lo, hi)]; span is
    the plot's width (boxes are narrower than a third of it).
    (Strokes filed by their left end and by their x: every rect against
    every stroke took 317 s of ESEUR-102's 100 000 points and 164 000
    strokes.  Medians are taken in their drawn order, as before.)"""
    found: list[dict[str, Any]] = []
    h_ix = SortedIndex(list(enumerate(hs)), key=lambda e: e[1][0])
    v_ix = SortedIndex(vs, key=lambda v: v[0])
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
        if not meds:
            continue
        med = min(meds, key=lambda y: abs(y - (by0 + by1) / 2))
        # a stroke along the centre line from end to end inside the box
        # crosses the median: a square marker with a plus in it (R's pch
        # 12: wp_21_1036-019), no box (whiskers lie outside a box)
        # (within a tenth of the box's length of its ends: a whisker stub
        # beside a box 0.25 pt long is no such stroke, 2305.15675v1-015)
        end_tol = min(tol, _BOX_EDGE_FRAC * (by1 - by0))
        near = v_ix.between(cx - tol, cx + tol)
        if any(abs(x - cx) <= tol and lo >= by0 - end_tol and hi <= by1 + end_tol and
               hi - lo >= _BOX_WHISKER_FRAC * (by1 - by0) for x, lo, hi in near):
            continue
        low = [lo for x, lo, hi in near if abs(x - cx) <= tol and abs(hi - by0) <= tol and lo < by0 - tol]
        high = [hi for x, lo, hi in near if abs(x - cx) <= tol and abs(lo - by1) <= tol and hi > by1 + tol]
        found.append({"rect": r, "cx": cx, "w": bw, "med": med,
                      "min": min(low) if low else by0, "max": max(high) if high else by1,
                      "whisker": bool(low or high),
                      "inside": by0 + tol < med < by1 - tol,
                      "rgb": p["fill_rgb"] if p["fill"] else p["stroke_rgb"], "idx": p["idx"],
                      "clip": p.get("clip")})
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
