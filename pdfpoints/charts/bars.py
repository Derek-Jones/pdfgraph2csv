"""Bars of bar charts and histograms: upright and horizontal, filled,
outlined, hanging, stacked, thick strokes drawn as bars, rounded bars;
bands and inner frames that are no bars.
"""

from __future__ import annotations

import bisect
import math
from collections.abc import Sequence
from typing import Any, Optional

from ..geometry import (
    bbox_of,
    median,
    on_box_outline,
    outline_corners,
    rect_area,
    rect_of,
    vertices,
)
from ..model import RGB, Box, GraphOut, Path, Point, Subpath, Symbol
from ..parts import ring_box
from ..spatial import PointGrid


def _open_bar_outlines(p: Path) -> list[Box]:
    """Bars drawn as outlines only (R's hist() with no fill colour,
    through InDesign: 460-201's histogram of residuals): [box] for an
    unfilled stroked path of one closed subpath of three or four straight
    segments making an axis-aligned rectangle; else [].  find_bars keeps
    them only when three or more stand on the baseline."""
    if p.fill or not p.stroke or len(p.subpaths) != 1:
        return []
    sp = p.subpaths[0]
    if not sp.closed or len(sp.segs) not in (3, 4) or sp.segs.has_curves():
        return []
    pts = vertices(sp)
    if len(pts) > 4 and math.dist(pts[0], pts[-1]) < 1e-6:
        pts = pts[:-1]
    if len(pts) != 4 or not all(abs(a[0] - b[0]) < 1e-3 or abs(a[1] - b[1]) < 1e-3
                                for a, b in zip(pts, pts[1:] + pts[:1])):
        return []
    return [bbox_of(pts)]


# a filled rectangle and the path that drew it: (x0, y0, x1, y1, path)
RectOf = tuple[float, float, float, float, Path]
# the same with the colour it is painted in (_bar_paint)
PaintedRect = tuple[float, float, float, float, Path, Optional[RGB]]   # (Optional: a quoted "RGB | None" here was a string typeguard could not resolve, dyn6)

_BAR_BASE_PT = 0.75         # a bar stands on the baseline: within 0.75 pt
_BAR_BASE_FRAC = 0.005      # or 0.5% of the plot's height
_CATEGORY_WIDTH_FRAC = 0.9  # a bar is at most 90% of the category spacing wide
_CATEGORY_WIDTH_SLACK = 0.01  # ... and 1% more (a bar exactly 90% wide, rounded)
_CATEGORY_CENTRED_FRAC = 0.05  # or nearly the whole spacing, centred on its category within 5% of it
_BARS_MIN = 3               # 3 bars or more (outlined, hanging)
_LAYER_PT = 0.3             # a second layer of a bar (a frame): every side within 0.3 pt
_BAR_MIN_PT = 0.3           # a bar is over 0.3 pt wide
_BAR_MAX_FRAC = 0.25        # and at most a quarter of the plot wide (or past the top)
_BAR_CLIP_PT = 1.0          # a clip box that is the plot's own: sides and foot within 1 pt
_BAR_WIDTH_SAME = 0.05      # bars of one width: within 5%
_BAR_FOOT_FRAC = 0.1  # an x axis line above the plot box's foot: within 10% of its height


def _rect_corners(sp: Subpath) -> list[Point] | None:
    """The corners of a subpath of straight pieces that may be a rectangle
    (3 or 4 pieces; more when the outline starts partway along a side:
    madsk-mysql-on-itanium-020's bar segments, from the middle of the
    bottom), else None."""
    if sp.segs.has_curves():
        return None
    if len(sp.segs) in (3, 4):
        return vertices(sp)
    if len(sp.segs) > 4 and on_box_outline(vertices(sp), 1e-3):
        corners = outline_corners(vertices(sp), 1e-3)
        if len(corners) == 4:
            return corners
    return None


def find_bars(graph: GraphOut, paths: list[Path]) -> list[Symbol]:
    """Bars of a bar chart: filled axis-aligned rectangles standing on the
    graph's baseline (its x axis line, or the line of value 0).  Each bar is
    one data point at the middle of its top edge (its value is its height;
    a bar going down from 0 has its value at its bottom edge)."""
    if graph["y"]["map"]["kind"] == "nominal" and graph["x"]["map"]["kind"] in ("linear", "log"):
        # (bars along a log x axis too, standing on the plot's left edge:
        # 2503.15021v1-004's forges by SBOM files, 10^2 to 10^4)
        return _find_hbars(graph, paths)
    x0, y0, x1, y1 = graph["rect"]
    w, h = x1 - x0, y1 - y0
    bases = [y0]
    # (the x axis line itself, when the plot box reaches past it: the
    # corner ticks of Energy-Efficient_GPU_AllocFreqMan-008's bar charts,
    # drawn outwards, continue the axis lines 1.9 pt beyond the corner)
    xa = graph["x"]
    if xa.get("has_line") and xa.get("orient") == "x" and y0 + 0.5 < xa["pos"] < y0 + _BAR_FOOT_FRAC * h:
        bases.append(xa["pos"])
    if graph["y"]["map"]["kind"] == "linear" and graph["y"]["map"]["a"]:
        yz = -graph["y"]["map"]["b"] / graph["y"]["map"]["a"]      # where value 0 is
        if y0 < yz < y1:
            bases.append(yz)
    tol = max(_BAR_BASE_PT, _BAR_BASE_FRAC * h)
    # (on a category axis a bar may be as wide as 90% of the categories'
    # spacing: 2020.01.30.927558.full-030's panel A, three bars 17 pt wide
    # in a plot 64 pt wide)
    cat_w = 0.0
    cs: list[float] = []
    step = 0.0
    mx = graph["x"]["map"]
    if mx["kind"] == "nominal" and len(mx["ticks"]) >= 2:
        cs = sorted(c for c, _ in mx["ticks"])
        step = min(b - a for a, b in zip(cs, cs[1:]))
        # (and ggplot2's geom_bar draws them exactly 90% wide: 1% over, so
        # rounding does not decide - Strategies of Deception UnderLies-016's
        # bars of 8.69 pt against a limit of 8.687 pt)
        cat_w = _CATEGORY_WIDTH_FRAC * (1 + _CATEGORY_WIDTH_SLACK) * min(b - a for a, b in zip(cs, cs[1:]))
    bars: list[Symbol] = []
    hanging = []                    # bars going down from the lowest line
    wide_bars: list[Symbol] = []    # bars over a quarter of the plot wide
    loose: list[PaintedRect] = []   # rectangles off the baseline: stacked segments?
    seen = set()
    # (outlined bars after all others: a filled bar's own outline, drawn
    # before or after it, must not take its place)
    outl = {id(p): _open_bar_outlines(p) for p in paths if not p.fill}
    for p in [p for p in paths if not outl.get(id(p))] + [p for p in paths if outl.get(id(p))]:
        thick = _thick_strokes(p, upright=True)
        opened = [] if p.fill or thick else outl.get(id(p), [])
        if not p.fill and not thick and not opened:
            continue
        for sp in (thick or opened or p.subpaths):
            if isinstance(sp, tuple):
                bx0, by0, bx1, by1 = sp
            else:
                pts = _rect_corners(sp)
                if pts is None:
                    rb = _rounded_bar_box(sp)    # a bar with rounded corners?
                    if rb is None:
                        continue
                    bx0, by0, bx1, by1 = rb
                else:
                    bx0, by0, bx1, by1 = bbox_of(pts)
                    if not all(abs(a[0] - b[0]) < 1e-3 or abs(a[1] - b[1]) < 1e-3
                               for a, b in zip(pts, pts[1:] + pts[:1])):
                        continue                 # not an axis-aligned rectangle
            bw, bh = bx1 - bx0, by1 - by0
            # (the box of a category axis ends at the outer categories'
            # centres: a bar's middle must be inside it, not the whole bar)
            # (or wider, up to the whole spacing, centred on a category:
            # 2401.16228v1-004's bars, 34.8 pt of a 35.65 pt spacing)
            wide = bool(cs) and bw < step and \
                min(abs(c - (bx0 + bx1) / 2) for c in cs) <= _CATEGORY_CENTRED_FRAC * step
            # (wider bars are kept aside: each joins the bars if it abuts
            # one - the widest columns of a Marimekko chart or a histogram
            # of unequal bins, mpl-marimekko and mpl-varwidth)
            too_wide = bw > max(_BAR_MAX_FRAC * w, cat_w) and not wide and not (opened and p.hatched)
            if bw <= _BAR_MIN_PT or (too_wide and (cs or bw > _WIDE_MAX_FRAC * w)) or bh <= 0 or \
                    not x0 - tol <= (bx0 + bx1) / 2 <= x1 + tol:
                continue
            for base in (() if thick else bases):
                # (a bar may rise above the plot box by a quarter of its
                # height: a chart without a frame ends its box at the top
                # grid line, and 3485513-020's tallest bars pass it)
                clip = p.clip
                # (or up to the box it is clipped to, when that box is the
                # plot's own, its sides and foot the plot box's: matplotlib's
                # axes box, its top above the top grid line -
                # 2609.07542v1-011's bars of 137 and 131 on a scale
                # labelled to 100)
                reach = y1 + max(tol, _BAR_MAX_FRAC * h)
                if clip and clip[3] > reach and abs(clip[0] - x0) <= _BAR_CLIP_PT and \
                        abs(clip[2] - x1) <= _BAR_CLIP_PT and abs(clip[1] - y0) <= _BAR_CLIP_PT:
                    reach = clip[3] + tol
                if abs(by0 - base) <= tol and by1 <= reach:
                    top = by1
                elif base == y0 and by0 < y0 - tol and y0 + tol < by1 <= reach and \
                        clip and abs(clip[1] - y0) <= max(tol, 1.0):
                    # (on a log axis a bar's foot, at 0, lies far below:
                    # clipped at the plot's bottom, it stands there -
                    # 2305.15675v1-015's histogram reaches y = -13 826)
                    top = by1
                    by0 = y0
                elif abs(by1 - base) <= tol and by0 >= y0 - tol and base != y0:
                    top = by0                # a bar going down from zero
                elif abs(by1 - base) <= tol and base == y0 and by0 >= y0 - _BAR_MAX_FRAC * h:
                    # going down from the lowest line, which is not 0 (bars of
                    # ratios from 1x): kept if as wide as the standing bars
                    hanging.append(((bx0 + bx1) / 2, by0, bw, p))
                    break
                else:
                    continue
                key = (round(bx0, 2), round(bx1, 2), round(top, 2))
                if key in seen:
                    continue                 # fill and outline of one bar
                # (or a frame drawn as a filled band a little bigger: boxer
                # 3's grey frames, 0.17 pt out from the bars' fills)
                if any(abs(b["cx"] - b["size"] / 2 - bx0) <= _LAYER_PT and abs(b["cx"] + b["size"] / 2 - bx1) <= _LAYER_PT and
                       abs(b["cy"] - top) <= _LAYER_PT and abs(b.get("base", by0) - (by0 if top == by1 else by1)) <= _LAYER_PT and
                       abs(b["size"] - bw) <= 2 * _LAYER_PT for b in bars):
                    continue
                if opened and any(abs(b["cx"] - (bx0 + bx1) / 2) <= tol + 0.5 * bw and
                                  abs(b["cy"] - top) <= tol + 2.0 for b in bars):
                    continue                 # (a filled bar's outline, a stroke's width out)
                seen.add(key)
                bar: Symbol = {"shape": "bar", "cx": (bx0 + bx1) / 2, "cy": top, "size": bw,
                               "filled": not opened, "rgb": _bar_paint(p, thick or opened), "idx": p.idx,
                               "base": by0 if top == by1 else by1}
                if opened:
                    bar["outline"] = True
                    if p.hatched:
                        bar["hatched"] = True
                (wide_bars if too_wide else bars).append(bar)
                break
            else:
                if by1 <= y1 + tol and not opened:
                    loose.append((bx0, by0, bx1, by1, p, _bar_paint(p, thick)))
    if sum(1 for b in bars if b.get("outline")) < _BARS_MIN:
        # (a box or two: no bars - unless hatched, make-test-pdfs.sh's
        # thr-stages.symbols._HATCH_MIN: one outlined bar filled with dots)
        bars = [b for b in bars if not b.get("outline") or b.get("hatched")]
    _abutting_wide_bars(bars, wide_bars)
    _stack(bars, loose, tol, seen)
    _spans(graph, bars)
    if hanging and len(bars) >= _BARS_MIN:
        wm = median(b["size"] for b in bars)
        for cx, top, bw, p in hanging:
            key = (round(cx - bw / 2, 2), round(cx + bw / 2, 2), round(top, 2))
            if abs(bw - wm) <= _BAR_WIDTH_SAME * wm and key not in seen:
                seen.add(key)
                bars.append({"shape": "bar", "cx": cx, "cy": top, "size": bw,
                             "filled": True, "rgb": p.fill_rgb, "idx": p.idx})
    # bars none of which rises a point above the baseline are a line lying
    # on it: ssrn-305481-031's dashed series at 0, drawn as flat filled
    # dashes standing on the x axis (21 "bars" of 0.17)
    if bars and all(abs(b["cy"] - b.get("base", y0)) <= _FLAT_BARS_PT for b in bars):
        return []
    bars = _drop_bands(bars, y1, tol, paths)
    if bars and loose and cs and not graph.get("rot"):
        bars += _waterfall_steps(bars, loose, cs, step, graph["rect"], tol)
    if not bars and loose and cs:
        floating = _floating_columns(loose, cs, step, graph["rect"], tol)
        if floating:
            return floating
    if not bars and not graph.get("rot") and graph["x"]["map"]["kind"] in ("linear", "log") and \
            graph["y"]["map"]["kind"] in ("linear", "log"):
        return _numeric_hbars(graph, paths)
    return bars


_HBAR_END_PT = 0.1  # a horizontal bar's end beyond a marker's centre: by 0.1 pt


def _find_hbars(graph: GraphOut, paths: list[Path]) -> list[Symbol]:
    """Horizontal bars: in a graph with categories up its y axis and a
    number scale along x (2020.01.30.927558.full-026: model names, bars of
    delta AIC to the right), filled axis-aligned rectangles at most a
    quarter of the plot's height thick, centred within it, one end on the
    plot's left side or on the line of value 0.  Each bar is one point at
    the middle of its far end."""
    x0, y0, x1, y1 = graph["rect"]
    w, h = x1 - x0, y1 - y0
    m = graph["x"]["map"]
    bases = [x0]
    if m.get("kind") == "linear" and m.get("a"):
        xz = -m["b"] / m["a"]
        if x0 < xz < x1:
            bases.append(xz)
    tol = max(_BAR_BASE_PT, _BAR_BASE_FRAC * w)
    bars: list[Symbol] = []
    seen: set[tuple[float, float, float]] = set()
    loose: list[RectOf] = []
    flat: list[RectOf] = []
    every: list[RectOf] = []
    sp: Any                                 # (a thick stroke's box, or a subpath)
    for p in paths:
        thick = _thick_strokes(p, upright=False)
        if not p.fill and not thick:
            continue
        for sp in (thick or p.subpaths):
            if thick:
                # (a bar drawn as a level line stroked as thick as the bar:
                # workload-icse-2023-007's red and green ranges, matplotlib
                # hlines 3.6 pt wide either side of 0)
                bx0, by0, bx1, by1 = sp
                p = p.replace(fill_rgb=p.stroke_rgb)
                pts = []                    # (no corners: not looked at)
            else:
                if sp.segs.has_curves() or not sp.segs:
                    continue
                pts = vertices(sp)
                bx0, by0, bx1, by1 = bbox_of(pts)
            if thick:
                pass
            elif len(sp.segs) not in (3, 4):
                # (a rectangle of no width may be drawn as a line there and
                # back: 3368089.3417046-009's shares of 0)
                if bx1 - bx0 <= 0 and _BAR_MIN_PT < by1 - by0 <= _BAR_MAX_FRAC * h and \
                        y0 - tol <= (by0 + by1) / 2 <= y1 + tol:
                    flat.append((bx0, by0, bx1, by1, p))
                continue
            if not thick and not all(abs(a[0] - b[0]) < 1e-3 or abs(a[1] - b[1]) < 1e-3
                                     for a, b in zip(pts, pts[1:] + pts[:1])):
                continue
            bh = by1 - by0
            if bh > _BAR_MIN_PT and bh <= _BAR_MAX_FRAC * h and bx1 - bx0 <= 0 and \
                    y0 - tol <= (by0 + by1) / 2 <= y1 + tol:
                flat.append((bx0, by0, bx1, by1, p))   # (a share of 0 in a floating stack?)
                continue
            if bh <= _BAR_MIN_PT or bh > _BAR_MAX_FRAC * h or bx1 - bx0 <= 0 or \
                    not y0 - tol <= (by0 + by1) / 2 <= y1 + tol:
                continue
            every.append((bx0, by0, bx1, by1, p))
            for base in bases:
                if abs(bx0 - base) <= tol and bx1 <= x1 + max(tol, _BAR_MAX_FRAC * w):
                    end, foot = bx1, bx0
                elif abs(bx1 - base) <= tol and base != x0 and bx0 >= x0 - tol:
                    end, foot = bx0, bx1          # a bar going left from zero
                elif base == x0 and m.get("kind") == "log" and bx0 < x0 - tol and \
                        x0 + tol < bx1 <= x1 + max(tol, _BAR_MAX_FRAC * w) and \
                        (pc := p.clip) and abs(pc[0] - x0) <= max(tol, 1.0):
                    # (on a log axis a bar's foot, at 0, lies far to the
                    # left: clipped at the plot's left edge, it stands
                    # there - 2503.15021v1-004, as 2305.15675v1-015 upright)
                    end, foot = bx1, x0
                else:
                    continue
                key = (round(by0, 2), round(by1, 2), round(end, 2))
                if key not in seen:
                    seen.add(key)
                    bars.append({"shape": "bar", "cx": end, "cy": (by0 + by1) / 2, "size": bh,
                                 "filled": True, "rgb": p.fill_rgb, "idx": p.idx,
                                 "base": foot, "horizontal": True})
                break
            else:
                loose.append((bx0, by0, bx1, by1, p))
    # stacked: a rectangle as thick as a bar starting at its end is the
    # next segment, a point at its own end (2305.15675v1 page 7: shares of
    # four classes in each bar)
    # (the loose rectangles filed by their left end: 3 000 models in each of
    # discrate-023's 22 rows took every end against every rectangle)
    ends = [b for b in bars if b["cx"] > b["base"]]
    reach = math.ceil(tol) + 1

    def file_left(rs: list[RectOf]) -> dict[int, list[tuple[int, RectOf]]]:
        out: dict[int, list[tuple[int, RectOf]]] = {}
        for n, r in enumerate(rs):
            out.setdefault(round(r[0]), []).append((n, r))
        return out
    by_left = file_left(loose)
    while ends and loose:
        nxt: list[Symbol] = []
        for b in ends:
            b0, b1 = b["cy"] - b["size"] / 2, b["cy"] + b["size"] / 2
            k = round(b["cx"])
            # (in their drawn order, as when every one was tried)
            near = sorted((e for i in range(-reach, reach + 1) for e in by_left.get(k + i, ())),
                          key=lambda e: e[0])
            for _, r in near:
                rx0, ry0, rx1, ry1, p = r
                if abs(ry0 - b0) <= tol and abs(ry1 - b1) <= tol and abs(rx0 - b["cx"]) <= tol and \
                        rx1 > b["cx"] + _HBAR_END_PT:
                    key = (round(ry0, 2), round(ry1, 2), round(rx1, 2))
                    if key in seen:
                        continue
                    seen.add(key)
                    seg: Symbol = {"shape": "bar", "cx": rx1, "cy": (ry0 + ry1) / 2, "size": ry1 - ry0,
                                   "filled": True, "rgb": p.fill_rgb, "idx": p.idx, "base": rx0,
                                   "horizontal": True}
                    bars.append(seg)
                    nxt.append(seg)
        ends = nxt
    # (taken ones skipped above: the list is cut once, not at every step of
    # a stack thousands of segments long)
    loose = [r for r in loose if (round(r[1], 2), round(r[3], 2), round(r[2], 2)) not in seen]
    # stacks standing on nothing: then every row is read as a stack, those
    # that touch 0 too (a diverging chart's rows starting or ending there)
    if _floating_stacks(loose, [], tol):
        return _floating_stacks(every, flat, tol, 1)
    ranges = _time_ranges(every, loose, x0 - tol, x1 + tol, paths)
    if ranges:
        return ranges
    if len(bases) > 1:
        ranges = _signed_ranges(every, bases[1], tol)
        if ranges:
            return ranges
    return bars


_COLUMNS_MIN = 3        # floating columns: three or more,
_COLUMNS_UNEVEN = 1.2   # their heights uneven (the tallest 1.2 times the lowest or more)
_COLUMNS_LONG = 2.0     # or typically twice as tall as wide


def _floating_columns(loose: list[PaintedRect], cs: list[float], step: float, rect: Box, tol: float) -> list[Symbol]:
    """Upright bars that each span a stretch of the scale, standing on
    nothing, in a chart with no bar on its baseline: matplotlib's
    bar(bottom=...) - the user's matplotlib-pdf-styles page 28, five
    ranges from low to low + v2.  Three or more rectangles of one width
    (within 5%), one to a column, within the plot, of uneven heights or
    tall (square markers in a row are neither), each centred on a category
    of the x axis (only on a category axis: thin rectangles of a line
    chart's legend or frame are none - Statistical_Test_Coverage_for_Linux
    page 11).  Each is a point at its top with its bottom
    in floor_y (y_coord "min,max", like a floating horizontal bar's x)."""
    x0, y0, x1, y1 = rect
    rs = []
    seen = set()
    for bx0, by0, bx1, by1, p, paint in loose:
        if not (x0 - tol <= bx0 and bx1 <= x1 + tol and y0 - tol <= by0 and by1 <= y1 + tol):
            continue
        key = (round(bx0, 2), round(by0, 2), round(bx1, 2), round(by1, 2))
        if key not in seen:                 # (a fill and its outline: one bar)
            seen.add(key)
            rs.append((bx0, by0, bx1, by1, p, paint))
    if len(rs) < _COLUMNS_MIN:
        return []
    groups: list[tuple[float, list[tuple]]] = []
    for r in sorted(rs, key=lambda r: r[2] - r[0]):
        wd = r[2] - r[0]
        if groups and wd - groups[-1][0] <= _BAR_WIDTH_SAME * groups[-1][0]:
            groups[-1][1].append(r)
        else:
            groups.append((wd, [r]))
    cols = max((g for _, g in groups), key=lambda g: sum(r[3] - r[1] for r in g))
    if len(cols) < _COLUMNS_MIN:
        return []
    cols.sort(key=lambda r: r[0])
    if any(b[0] < a[2] - tol for a, b in zip(cols, cols[1:])):
        return []                           # (two in one column: a stack, or markers)
    wd = median(r[2] - r[0] for r in cols)
    hs = [r[3] - r[1] for r in cols]
    if min(hs) <= 0 or (max(hs) < _COLUMNS_UNEVEN * min(hs) and median(hs) < _COLUMNS_LONG * wd):
        return []
    if cs and step > 0 and any(min(abs(c - (r[0] + r[2]) / 2) for c in cs) > _CATEGORY_CENTRED_FRAC * step
                               for r in cols):
        return []
    return [{"shape": "bar", "cx": (bx0 + bx1) / 2, "cy": by1, "size": bx1 - bx0, "filled": True,
             "rgb": paint, "idx": p.idx, "base": by0, "floor_y": by0}
            for bx0, by0, bx1, by1, p, paint in sorted(cols, key=lambda r: r[4]["idx"])]


_STEPS_MIN = 2    # a waterfall: two steps or more


def _waterfall_steps(bars: list[Symbol], loose: list[PaintedRect], cs: list[float], step: float, rect: Box,
                     tol: float) -> list[Symbol]:
    """The steps of a waterfall chart (mpl-waterfall: a start and an end
    total on the baseline, six changes between them): on a category axis,
    rectangles standing on nothing, as wide as the bars on the baseline
    (within 5%), each centred alone on a category no bar stands on, read
    left to right with the bars, each step starting where the bar before it
    ends (within the tolerance: its bottom at that level, rising, or its
    top, falling) - two steps or more, all in the chain.  Each is a point
    at its top with its bottom in floor_y (y_coord "min,max", like a
    floating column)."""
    x0, y0, x1, y1 = rect
    wd = median(b["size"] for b in bars)
    taken = {min(range(len(cs)), key=lambda k: abs(cs[k] - b["cx"])) for b in bars}
    cand: dict[int, list[tuple]] = {}
    for r in loose:
        bx0, by0, bx1, by1 = r[:4]
        if not (x0 - tol <= bx0 and bx1 <= x1 + tol and y0 - tol <= by0 and by1 <= y1 + tol) or \
                abs((bx1 - bx0) - wd) > _BAR_WIDTH_SAME * wd:
            continue
        k = min(range(len(cs)), key=lambda k: abs(cs[k] - (bx0 + bx1) / 2))
        if k in taken or abs(cs[k] - (bx0 + bx1) / 2) > _CATEGORY_CENTRED_FRAC * step:
            continue
        if all(max(abs(a - b) for a, b in zip(q[:4], r[:4])) > tol for q in cand.get(k, [])):
            cand.setdefault(k, []).append(r)     # (a fill and its outline: one)
    if len(cand) < _STEPS_MIN or any(len(v) > 1 for v in cand.values()):
        return []
    grounded = {min(range(len(cs)), key=lambda k: abs(cs[k] - b["cx"])): b for b in bars}
    level = None
    for k in range(len(cs)):
        if k in grounded:
            level = grounded[k]["cy"]
        elif k in cand:
            r = cand[k][0]
            if level is None:
                return []
            if abs(r[1] - level) <= tol:
                level = r[3]
            elif abs(r[3] - level) <= tol:
                level = r[1]
            else:
                return []
    return [{"shape": "bar", "cx": (r[0] + r[2]) / 2, "cy": r[3], "size": r[2] - r[0], "filled": True,
             "rgb": r[5], "idx": r[4]["idx"], "base": r[1], "floor_y": r[1]}
            for k in sorted(cand) for r in cand[k]]


_RANGES_MIN = 2   # signed ranges: two bars or more off 0
_SPANS_MIN = 3      # a chart of spans (a timeline): three bars or more,
_SPANS_SAME = 0.05  # all of one thickness within 5%, most standing on nothing
_SPAN_WHITE = 0.98     # a white bar: every channel 0.98 or more
_SPAN_LONG = 2.0       # spans typically twice as long as thick or more
_SPAN_FRAME_PT = 2.0   # framed by a band within 2 pt of its edges


def _time_ranges(every: list[RectOf], loose: list[RectOf], lo: float, hi: float, paths: Sequence[Path] = ()) -> list[Symbol]:
    """Bars that each span a stretch of the scale, standing on nothing: a
    timeline (Gantt chart) of one bar per row - 1-s2.0-S2001037021003627-
    main page 4's storage media, each bar from the year a medium came in to
    the year it went out (or 2020).  Three bars or more, of one thickness
    (within 5%), most of them clear of the plot's side and of 0
    (one may start at the side: drum memory's 1932).  Each is a point at
    its far (right) end with its near end in base_x (x_coord "min,max").
    Only rectangles within the plot across (lo .. hi) count: the pieces of
    names drawn as outlines beside it are none; of those, the bars are the
    ones of one thickness covering the most length.  A white bar framed by
    a band drawn as a filled outline (within 2 pt) has the band's colour."""
    every = [r for r in every if lo <= r[0] and r[2] <= hi]
    if len(every) < _SPANS_MIN:
        return []
    # (the bars: the rectangles of one thickness covering the most length -
    # not the tick marks drawn as thin filled rectangles, 2.54 pt tall)
    groups = []
    for r in sorted(every, key=lambda r: r[3] - r[1]):
        hgt = r[3] - r[1]
        if groups and hgt - groups[-1][0] <= _SPANS_SAME * groups[-1][0]:
            groups[-1][1].append(r)
        else:
            groups.append((hgt, [r]))
    every = max((g for _, g in groups), key=lambda g: sum(r[2] - r[0] for r in g))
    taken = {(r[0], r[1], r[2], r[3], r[4].idx) for r in every}
    loose = [r for r in loose if (r[0], r[1], r[2], r[3], r[4].idx) in taken]
    if len(every) < _SPANS_MIN or 2 * len(loose) <= len(every):
        return []
    # (spans are long: their typical length twice their thickness or more -
    # not square markers floating in rows, emse-20-perf-bugs-033)
    ws = sorted(r[2] - r[0] for r in every)
    if ws[len(ws) // 2] < _SPAN_LONG * (every[0][3] - every[0][1]):
        return []
    # (a white bar framed by a band drawn as a filled outline takes the
    # band's colour: the atomic and molecular media, white boxes framed in
    # grey and black - parts.ring_box)
    rings = []
    for q in paths:
        if q.fill and not q.stroke and q.fill_rgb is not None:
            b = ring_box(q)
            if b is not None:
                rings.append((b, q.fill_rgb))
    out: list[Symbol] = []
    seen = set()
    for rx0, ry0, rx1, ry1, p in sorted(every, key=lambda r: r[4].idx):
        key = (round(rx0, 2), round(ry0, 2), round(rx1, 2), round(ry1, 2))
        if key in seen:
            continue
        seen.add(key)
        rgb = p.fill_rgb
        if rgb and min(rgb) >= _SPAN_WHITE:
            for b, ring_rgb in rings:
                if b[0] - _SPAN_FRAME_PT <= rx0 and rx1 <= b[2] + _SPAN_FRAME_PT and \
                        b[1] - _SPAN_FRAME_PT <= ry0 and ry1 <= b[3] + _SPAN_FRAME_PT and \
                        rx0 - b[0] <= _SPAN_FRAME_PT and b[2] - rx1 <= _SPAN_FRAME_PT:
                    rgb = ring_rgb
                    break
        out.append({"shape": "bar", "cx": rx1, "cy": (ry0 + ry1) / 2, "size": ry1 - ry0,
                    "filled": True, "rgb": rgb, "idx": p.idx, "base": rx0,
                    "base_x": rx0, "horizontal": True})
    return out


def _signed_ranges(every: list[RectOf], xz: float, tol: float) -> list[Symbol]:
    """Horizontal bars that are ranges on either side of 0: the bars of one
    colour all left of 0 and of another all right of it (by their middles,
    none across 0), two or more of them with neither end on 0 - workload-icse-2023-007's red ranges of
    negative and green ranges of positive influences, each from its least
    to its greatest value.  Each is a point at its far (right) end with its
    near end in base_x (x_coord "min,max": cli.x_cell, the zero end left
    out).  [] if the bars are not such."""
    # (off 0: neither end on it - a bar from the plot's left side, Mono's
    # from -3, stands on no 0 either)
    if sum(1 for r in every if abs(r[0] - xz) > tol and abs(r[2] - xz) > tol) < _RANGES_MIN:
        return []
    side = {}
    for bx0, by0, bx1, by1, p in every:
        if bx0 < xz - tol and bx1 > xz + tol:
            return []                    # (a bar across 0)
        side.setdefault(p.fill_rgb, set()).add(-1 if (bx0 + bx1) / 2 < xz else 1)
    if len(side) < 2 or any(len(v) > 1 for v in side.values()) or \
            {next(iter(v)) for v in side.values()} != {-1, 1}:
        return []
    out: list[Symbol] = []
    for bx0, by0, bx1, by1, p in sorted(every, key=lambda r: r[4].idx):
        out.append({"shape": "bar", "cx": bx1, "cy": (by0 + by1) / 2, "size": by1 - by0,
                    "filled": True, "rgb": p.fill_rgb, "idx": p.idx, "base": bx0,
                    "base_x": bx0, "horizontal": True})
    return out


_FLAT_BARS_PT = 1.0   # bars all within 1 pt of the baseline are a line on it
_FLOAT_ROWS_MIN = 2   # floating stacks: two rows or more
_FLOAT_SEGS_MIN = 2   # each of two segments or more, edge to edge


def _floating_stacks(loose: list[RectOf], flat: list[RectOf], tol: float, min_segs: int = _FLOAT_SEGS_MIN) -> list[Symbol]:
    """Stacks of horizontal bars that stand on nothing: in a row, two or
    more rectangles of one thickness, each starting where the one before
    it ends, in colours that change at each joint - a diverging stacked bar
    chart of Likert answers, the neutral share centred on 0
    (3368089.3417046-009: six questions, five answers each).  Each segment
    is a point at its far (right) end, with its near end in base_x (its
    x_coord is written "min,max": cli.x_cell).  A segment drawn with no
    width within the row's span is a share of 0, a point too.  Two rows or
    more.  When such stacks are found, find_bars reads every row so (a
    row may start or end on 0 and pass for bars standing there).  A row of
    one segment is a stack of one."""
    rows: dict[tuple[float, float], list[RectOf]] = {}
    for r in loose:
        rows.setdefault((round(r[1], 1), round(r[3], 1)), []).append(r)
    chains: list[tuple[tuple[float, float], list[RectOf]]] = []
    for key, rs in rows.items():
        rs.sort(key=lambda r: r[0])
        cur = [rs[0]]
        for r in rs[1:]:
            if abs(r[0] - cur[-1][2]) <= tol and r[4].fill_rgb != cur[-1][4].fill_rgb:
                cur.append(r)
                continue
            if len(cur) >= min_segs:
                chains.append((key, cur))
            cur = [r]
        if len(cur) >= min_segs:          # (the row's last chain)
            chains.append((key, cur))
    if sum(1 for _, c in chains if len(c) >= _FLOAT_SEGS_MIN) < _FLOAT_ROWS_MIN:
        return []
    out: list[Symbol] = []
    # each share of 0 joins one chain of its row: the one it lies in, else
    # the nearest within tol (discrate pages 23, 40 and 43: 31 000 shares
    # of 0 packed at the right end of rows of thousands of one-segment
    # chains; each was reported once per chain within tol of it, 822 times
    # over at the most - 1.5 million points for 66 000 cells)
    by_row: dict[tuple[float, float], list[tuple[float, float, int]]] = {}
    for ci, (key, chain) in enumerate(chains):
        by_row.setdefault(key, []).append((chain[0][0], chain[-1][2], ci))
    starts: dict[tuple[float, float], list[float]] = {}
    for key, spans in by_row.items():
        spans.sort()
        starts[key] = [sp[0] for sp in spans]
    joined: dict[int, list[RectOf]] = {}
    for r in flat:
        key = (round(r[1], 1), round(r[3], 1))
        row = by_row.get(key)
        if not row:
            continue
        x = r[0]
        k = bisect.bisect_right(starts[key], x)      # row[k - 1]: the last starting at or before x
        best: tuple[float, int] | None = None
        for j in (k - 1, k):
            if 0 <= j < len(row):
                lo, hi, ci = row[j]
                d = 0.0 if lo <= x <= hi else min(abs(x - lo), abs(x - hi))
                if d <= tol and (best is None or d < best[0]):
                    best = (d, ci)
        if best is not None:
            joined.setdefault(best[1], []).append(r)
    for ci, (_key, chain) in enumerate(chains):
        segs = list(chain) + joined.get(ci, [])
        for rx0, ry0, rx1, ry1, p in sorted(segs, key=lambda r: r[4].idx):
            out.append({"shape": "bar", "cx": rx1, "cy": (ry0 + ry1) / 2, "size": ry1 - ry0,
                        "filled": True, "rgb": p.fill_rgb, "idx": p.idx, "base": rx0,
                        "base_x": rx0, "horizontal": True})
    return out


_THICK_STROKE_PT = 0.5  # a thick upright stroke drawn as a bar: 0.5 pt wide or more
_UPRIGHT_PT = 0.01      # upright: its ends within 0.01 pt across
_UPRIGHT_MIN_PT = 0.05  # and over 0.05 pt long


def _thick_strokes(p: Path, upright: bool) -> list[Box]:
    """A bar drawn as a line stroked as wide as the bar
    (Memory_systems_cacheDRAMdisk-051: the black "CPU + DRAM" segment of
    each stacked bar is a vertical line 2.3 pt wide down the bar's centre):
    the rectangle it paints, [(x0, y0, x1, y1)] for each such subpath -
    upright lines for upright bars, level ones for horizontal bars.  Only
    strokes of butt caps (the default) at least 0.5 pt wide, and only as a
    segment of a stack on a filled bar (w21074-042's Excel line chart has
    thick vertical strokes standing on its axis: no bars)."""
    if not p.stroke or p.fill:
        return []
    style: tuple[object, ...] = p.style or ()
    lw = style[0] if style and isinstance(style[0], (int, float)) else 0.0
    cap = style[1] if len(style) > 1 else None
    if lw < _THICK_STROKE_PT or cap not in (None, 0):
        return []
    along, across = (1, 0) if upright else (0, 1)
    out = []
    for sp in p.subpaths:
        if len(sp.segs) != 1 or sp.segs[0][0] != "l":
            continue
        a, b = sp.start, sp.segs[0][-1]
        if abs(a[across] - b[across]) <= _UPRIGHT_PT and abs(a[along] - b[along]) > _UPRIGHT_MIN_PT:
            m = (a[across] + b[across]) / 2
            lo, hi = min(a[along], b[along]), max(a[along], b[along])
            out.append((m - lw / 2, lo, m + lw / 2, hi) if upright else (lo, m - lw / 2, hi, m + lw / 2))
    return out


def _bar_paint(p: Path, thick: list[Box]) -> RGB | None:
    return p.stroke_rgb if thick else p.fill_rgb


_ROUNDED_MAX_SEGS = 16   # a rounded bar has at most 16 segments
_ROUNDED_MAX_CURVES = 4  # and 1 to 4 curves
_ROUNDED_EPS_PT = 0.01   # corner arcs found within 0.01 pt
_ROUNDED_STRAIGHT = 0.3  # its straight sides 30% of its outline or more


def _rounded_bar_box(sp: Subpath) -> Box | None:
    """(x0, y0, x1, y1) of a rectangle with rounded corners traced by a
    subpath, or None (3485513-020: Google Sheets bars, rounded at the top).
    Its straight segments are horizontal or vertical (the closing one too),
    its curves (one to four) quarter arcs, both ends within half the
    shorter side of one corner of its box, and every segment end lies on
    the box's edges, and straight sides make up half its outline or more (a
    circle's arcs end on its box too).  (The soft shadows drawn round such bars have corner
    points inside their box: not bars.)"""
    segs = sp.segs
    if segs and not segs.has_curves():
        return _polygon_rounded_box(sp)
    if not segs or len(segs) > _ROUNDED_MAX_SEGS or any(s[0] not in ("l", "c") for s in segs):
        return None
    n_c = sum(1 for s in segs if s[0] == "c")
    if not 1 <= n_c <= _ROUNDED_MAX_CURVES:
        return None
    pts = [sp.start] + [s[-1] for s in segs]
    x0, y0, x1, y1 = bbox_of(pts)
    w, h = x1 - x0, y1 - y0
    if w <= _BAR_MIN_PT or h <= 0:
        return None
    r = 0.5 * min(w, h)
    e = _ROUNDED_EPS_PT

    def on_edge(q: Point) -> bool:
        return abs(q[0] - x0) <= e or abs(q[0] - x1) <= e or abs(q[1] - y0) <= e or abs(q[1] - y1) <= e

    if not all(on_edge(q) for q in pts):
        return None
    corners = ((x0, y0), (x0, y1), (x1, y0), (x1, y1))
    prev = sp.start
    straight = 0.0
    for s in [*segs, ("l", sp.start)]:
        q = s[-1]
        if s[0] == "l":
            if abs(q[0] - prev[0]) > 1e-3 and abs(q[1] - prev[1]) > 1e-3:
                return None
            straight += abs(q[0] - prev[0]) + abs(q[1] - prev[1])
        elif not any(max(abs(prev[0] - c[0]), abs(prev[1] - c[1])) <= r + e and
                     max(abs(q[0] - c[0]), abs(q[1] - c[1])) <= r + e for c in corners) or \
                abs(q[0] - prev[0]) <= e or abs(q[1] - prev[1]) <= e:
            return None
        prev = q
    # straight sides: a circle's four arcs also end on its box
    # (jordan-teh-026's dots of atoms of no mass are no bars) - 30% of the
    # outline or more (the user's matplotlib-pdf-styles page 29: bar C,
    # rounded at all four corners, is 48% straight)
    if straight < _ROUNDED_STRAIGHT * 2 * (w + h):
        return None
    return (x0, y0, x1, y1)


_ROUNDED_POLY_MAX_SEGS = 64  # a bar rounded by straight pieces: 64 segments at most
_ROUNDED_SHARP_MIN = 2       # with two square corners or more


def _polygon_rounded_box(sp: Subpath) -> Box | None:
    """(x0, y0, x1, y1) of a bar whose rounded corners are traced by short
    straight pieces, not curves (ggplot2 with ggchicklet-style rounding,
    gnuplot: the user's styles pages "Bars: rounded corners", drawn as
    polygons), or None.  Its level and upright segments run along its box;
    every slanted one has both ends within half the shorter side of one
    corner that is not itself a vertex, and each such corner's piece bends
    one way only; at least two corners are square (a marker's octagon has
    none); straight sides make up 30% of the outline or more."""
    pts = [sp.start] + [seg[-1] for seg in sp.segs]
    q: list[Point] = []
    for v in pts:
        if not q or math.dist(v, q[-1]) > _ROUNDED_EPS_PT:
            q.append(v)
    if len(q) > 2 and math.dist(q[0], q[-1]) <= _ROUNDED_EPS_PT:
        q.pop()
    if len(q) < 6 or len(q) > _ROUNDED_POLY_MAX_SEGS:
        return None
    x0, y0, x1, y1 = bbox_of(q)
    w, h = x1 - x0, y1 - y0
    if w <= _BAR_MIN_PT or h <= 0:
        return None
    r = 0.5 * min(w, h)
    e = _ROUNDED_EPS_PT
    corners = ((x0, y0), (x0, y1), (x1, y0), (x1, y1))
    sharp = {c for c in corners if any(math.dist(v, c) <= e for v in q)}
    if len(sharp) < _ROUNDED_SHARP_MIN or len(sharp) == 4:
        return None

    def on_edge(v: Point) -> bool:
        return abs(v[0] - x0) <= e or abs(v[0] - x1) <= e or abs(v[1] - y0) <= e or abs(v[1] - y1) <= e

    def corner_of(v: Point) -> Point | None:
        for c in corners:
            if c not in sharp and max(abs(v[0] - c[0]), abs(v[1] - c[1])) <= r + e:
                return c
        return None
    straight = 0.0
    turns: dict[Point, list[float]] = {}
    n = len(q)
    for k in range(n):
        a, b = q[k], q[(k + 1) % n]
        if abs(a[0] - b[0]) <= 1e-3 or abs(a[1] - b[1]) <= 1e-3:
            if not (on_edge(a) and on_edge(b)):
                return None
            straight += abs(a[0] - b[0]) + abs(a[1] - b[1])
            continue
        ca, cb = corner_of(a), corner_of(b)
        if ca is None or ca != cb:
            return None
        c3 = q[(k + 2) % n]
        turns.setdefault(ca, []).append((b[0] - a[0]) * (c3[1] - b[1]) - (b[1] - a[1]) * (c3[0] - b[0]))
    if not turns:
        return None
    for t in turns.values():
        if any(x > 1e-9 for x in t) and any(x < -1e-9 for x in t):
            return None
    if straight < _ROUNDED_STRAIGHT * 2 * (w + h):
        return None
    return (x0, y0, x1, y1)


_STACK_CELL_PT = 0.5  # stacked segments' corners filed in cells of at least 0.5 pt
_STACK_END_PT = 0.1   # a segment's top above the bar's by 0.1 pt
_STACK_LIGHT_SUM = 1.5  # (or less, in a light colour: channels summing to 1.5 or more)


def _stack(bars: list[Symbol], loose: list[PaintedRect], tol: float, seen: set[tuple[float, float, float]]) -> None:
    """Stacked bars: a rectangle as wide as a bar, standing on its top, is
    the next segment of the stack (2204.07073-010: the share of physical
    jobs on that of cognitive ones).  It is a data point at its own top, as
    every bar is.  Adds to `bars`."""
    tops = list(bars)
    # (rectangles filed once by their bottom left corner, a bar looking
    # only around its top left one: 460-201's Q-Q plot gave 6 000 "bars"
    # against 31 000 squares, each pair tried - 90 s; candidates in their
    # order in `loose`, those taken skipped by their key - refiling the
    # rest for each layer cost gopinath2014mutations-004 seconds)
    # (an exact copy of an earlier rectangle - its corners and colour - can
    # add no segment the first does not: it is never filed; 460-201's Q-Q
    # plot, drawn twice, left 2 650 candidates to each look, 16 s)
    corners = PointGrid(max(tol, _STACK_CELL_PT))
    copies = set()
    for i, r in enumerate(loose):
        copy_key = (r[0], r[1], r[2], r[3], r[5])
        if copy_key in copies:
            continue
        copies.add(copy_key)
        corners.add((i, r), r[0], r[1])
    while tops and loose:
        nxt: list[Symbol] = []
        for b in tops:
            bx0, bx1 = b["cx"] - b["size"] / 2, b["cx"] + b["size"] / 2
            by = b["cy"]
            # (the corner's place checked before the candidates are put in
            # order: most fail it)
            for _i, r in sorted((ir for ir in corners.near(bx0, by)
                                 if abs(ir[1][0] - bx0) <= tol and abs(ir[1][1] - by) <= tol),
                                key=lambda ir: ir[0]):
                rx0, ry0, rx1, ry1, p, rgb = r
                # (a segment may be thin: Memory_systems_cacheDRAMdisk-051's
                # 0.17 pt grey layers between the black and white ones)
                # (thinner still in a light colour of its own, no edge:
                # heuristics-improve-precision-erroneous-010's "C Arrays",
                # 0.04 to 0.07 pt, between two segments)
                if abs(rx0 - bx0) <= tol and abs(rx1 - bx1) <= tol and abs(ry0 - b["cy"]) <= tol and \
                        (ry1 > b["cy"] + _STACK_END_PT or
                         (ry1 > b["cy"] and rgb != b["rgb"] and rgb is not None and sum(rgb) >= _STACK_LIGHT_SUM)):
                    place = (round(rx0, 2), round(rx1, 2), round(ry1, 2))
                    if place in seen:
                        continue
                    seen.add(place)
                    seg: Symbol = {"shape": "bar", "cx": (rx0 + rx1) / 2, "cy": ry1, "size": rx1 - rx0,
                                   "filled": True, "rgb": rgb, "idx": p.idx, "base": ry0}
                    bars.append(seg)
                    nxt.append(seg)
        tops = nxt


_BAND_LIGHT = 0.6  # a band of one light colour (channels 0.6 or more) is no bar


_WIDE_MAX_FRAC = 0.9    # a wide bar is under 90% of the plot wide
_ABUT_PT = 0.75         # bars abut: an edge on another's within 0.75 pt
_NEAR_GAP_FRAC = 0.25   # or stand near one of their colour: within a quarter of its width
_SPAN_WIDTHS = 0.05     # bars of widths apart by over 5% ...


def _abutting_wide_bars(bars: list[Symbol], wide: list[Symbol]) -> None:
    """A bar over a quarter of the plot wide (under 90%) is a bar when it
    abuts another (its edge on the other's within 0.75 pt) and overlaps
    none: the widest columns of a Marimekko chart (mpl-marimekko: North,
    40% of the market) or a histogram of unequal bins (mpl-varwidth's
    30-50).  A plot's background box overlaps the bars.  Adds to `bars`."""
    def edges(b: Symbol) -> Point:
        return b["cx"] - b["size"] / 2, b["cx"] + b["size"] / 2
    changed = True
    while wide and changed:
        changed = False
        for wb in list(wide):
            lo, hi = edges(wb)
            if any(min(hi, e[1]) - max(lo, e[0]) > _ABUT_PT for e in map(edges, bars)):
                wide.remove(wb)            # (overlapping a bar: a background)
                continue
            # (or stands near one of its colour: a histogram of unequal
            # bins with gaps between its bars - make-test-pdfs.sh's
            # thr-charts.bars._ABUT_PT, bars 0.8 pt apart; a background
            # band is seldom the colour of the bars)
            if any(abs(lo - e[1]) <= _ABUT_PT or abs(hi - e[0]) <= _ABUT_PT for e in map(edges, bars)) or \
                    any(b.get("rgb") == wb.get("rgb") and
                        0 <= max(lo - edges(b)[1], edges(b)[0] - hi) <= _NEAR_GAP_FRAC * b["size"] for b in bars):
                bars.append(wb)
                wide.remove(wb)
                changed = True


def _spans(graph: GraphOut, bars: list[Symbol]) -> None:
    """Bars of different widths (over 5% apart) on a numeric x axis, that
    abut one another, carry a value in their width: each records its span
    (`span_x`, its left and right edges), written as x "min,max" (rows),
    and its foot (y_base): a histogram of unequal bins, a Marimekko
    chart's columns as wide as their share (mpl-varwidth, mpl-marimekko)."""
    if graph["x"]["map"]["kind"] not in ("linear", "log") or graph.get("rot") or len(bars) < 2:
        return
    ws = [b["size"] for b in bars]
    if max(ws) <= (1 + _SPAN_WIDTHS) * min(ws):
        return
    lefts = sorted(b["cx"] - b["size"] / 2 for b in bars)
    rights = [b["cx"] + b["size"] / 2 for b in bars]
    if not all(any(abs(r - lft) <= _ABUT_PT for lft in lefts) or r >= max(rights) - _ABUT_PT for r in rights):
        return                             # (bars standing apart)
    for b in bars:
        b["span_x"] = (b["cx"] - b["size"] / 2, b["cx"] + b["size"] / 2)


_HBINS_MIN = 3      # horizontal bins: three bars or more


def _numeric_hbars(graph: GraphOut, paths: list[Path]) -> list[Symbol]:
    """Horizontal bars on two number scales: a histogram turned on its
    side, its bins up the y axis (mpl-varwidth-horizontal: unequal bins of
    age, the widest 40% of the plot's height).  Filled axis-aligned
    rectangles standing on the plot's left side (or the line of value 0),
    three or more stacked edge to edge up the plot, none overlapping
    another.  Each is a point at the middle of its far end, with its bin
    (`span_y`, its bottom and top) written as y with y_base, and its foot
    as x "min,max" (rows).  Tried only when no upright bars are found."""
    x0, y0, x1, y1 = graph["rect"]
    w, h = x1 - x0, y1 - y0
    m = graph["x"]["map"]
    bases = [x0]
    if m["kind"] == "linear" and m.get("a"):
        xz = -m["b"] / m["a"]
        if x0 < xz < x1:
            bases.append(xz)
    tol = max(_BAR_BASE_PT, _BAR_BASE_FRAC * w)
    found: dict[tuple, tuple] = {}
    for p in paths:
        if not p.fill:
            continue
        for sp in p.subpaths:
            pts = _rect_corners(sp)
            if pts is None or not all(abs(a[0] - b[0]) < 1e-3 or abs(a[1] - b[1]) < 1e-3
                                      for a, b in zip(pts, pts[1:] + pts[:1])):
                continue
            bx0, by0, bx1, by1 = bbox_of(pts)
            if by1 - by0 <= _BAR_MIN_PT or by1 - by0 > _WIDE_MAX_FRAC * h or bx1 - bx0 <= _BAR_MIN_PT or \
                    by0 < y0 - tol or by1 > y1 + tol or bx1 > x1 + tol:
                continue
            base = next((b for b in bases if abs(bx0 - b) <= tol), None)
            if base is None:
                continue
            found.setdefault((round(by0, 1), round(by1, 1)), (bx0, by0, bx1, by1, p))
    rects = sorted(found.values(), key=lambda r: r[1])
    if len(rects) < _HBINS_MIN or any(abs(b[1] - a[3]) > _ABUT_PT for a, b in zip(rects, rects[1:])):
        return []                           # (not one column of bins edge to edge)
    return [{"shape": "bar", "cx": bx1, "cy": (by0 + by1) / 2, "size": by1 - by0, "filled": True,
             "rgb": p.fill_rgb, "idx": p.idx, "base": bx0, "horizontal": True, "span_y": (by0, by1)}
            for bx0, by0, bx1, by1, p in rects]


def _drop_bands(bars: list[Symbol], y1: float, tol: float, paths: list[Path]) -> list[Symbol]:
    """Bars that all run the full height of the plot box in one light
    colour are bands shading periods of the x axis (2204.07073-010: grey
    bands behind the years of some editions), not data: a bar chart's bars
    differ in height.  A colour painted translucent is light too
    (1209.1411v2-012's "Scaling Regime" band, turquoise at low opacity:
    read as the panel's one bar, it hid its four curves)."""
    if not bars or not all(abs(b["cy"] - y1) <= tol for b in bars):
        return bars
    rgbs = {b["rgb"] for b in bars}
    if len(rgbs) != 1 or (only := next(iter(rgbs))) is None:
        return bars
    if min(only) >= _BAND_LIGHT:
        return []
    idx = {b["idx"] for b in bars}
    if all(not p.opaque for p in paths if p.idx in idx):
        return []
    return bars


_DARK_SUM = 1.5          # a dark frame: its colour's channels sum under 1.5
_INNER_FRAME_AREA = 3    # an inner frame is under a third of the plot
_INNER_FRAME_MIN_PT = 5  # and 5 pt or more across
_INNER_FRAME_PT = 0.5    # inside the plot box within 0.5 pt


def inner_frames(rect: Box, paths: list[Path]) -> list[Box]:
    """Dark outlined rectangles well inside a plot box and smaller than a
    third of it: the frames of insets and legends."""
    area = rect_area(rect)
    out = []
    for p in paths:
        if not p.stroke or sum(p.stroke_rgb or (0, 0, 0)) >= _DARK_SUM:
            continue
        for sp in p.subpaths:
            b = rect_of(sp)
            if b and rect_area(b) < area / _INNER_FRAME_AREA and min(b[2] - b[0], b[3] - b[1]) >= _INNER_FRAME_MIN_PT and \
                    rect[0] - _INNER_FRAME_PT <= b[0] and b[2] <= rect[2] + _INNER_FRAME_PT and \
                    rect[1] - _INNER_FRAME_PT <= b[1] and b[3] <= rect[3] + _INNER_FRAME_PT:
                out.append(b)
    return out
