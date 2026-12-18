"""Bars of bar charts and histograms: upright and horizontal, filled,
outlined, hanging, stacked, thick strokes drawn as bars, rounded bars;
bands and inner frames that are no bars.
"""

from __future__ import annotations

import math
from collections.abc import Iterator

from ..geometry import (
    bbox_of,
    height,
    median,
    rect_area,
    rect_of,
    tolerance,
    vertices,
    width,
)
from ..model import RGB, Axis, Box, GraphOut, Path, Point, Symbol, is_nominal
from .bar_ranges import (
    floating_columns,
    floating_stacks,
    signed_ranges,
    span_bars,
    stacked_bars,
    time_ranges,
    waterfall_steps,
)
from .bar_shapes import (
    ABUT_PT,
    BAR_MIN_PT,
    BAR_WIDTH_SAME,
    CATEGORY_CENTRED_FRAC,
    PaintedRect,
    RectOf,
    bar_paint,
    open_bar_outlines,
    rect_corners,
    rounded_bar_box,
    thick_strokes,
)

_BAR_BASE_PT = 0.75         # a bar stands on the baseline: within 0.75 pt
_BAR_BASE_FRAC = 0.005      # or 0.5% of the plot's height
_PLOT_FILL_FRAC = 0.98  # a rectangle over 98% of the plot both ways is its background (pdf-stress seed 14, 37f63b4fab11: 1.0 both ways)
_CATEGORY_WIDTH_FRAC = 0.9  # a bar is at most 90% of the category spacing wide
_CATEGORY_WIDTH_SLACK = 0.01  # ... and 1% more (a bar exactly 90% wide, rounded)
_BARS_MIN = 3               # 3 bars or more (outlined, hanging)
_OUTLINE_SAME_FRAC = 0.05   # outlined bars as wide as the filled ones within 5% (a second series)
_LAYER_PT = 0.3             # a second layer of a bar (a frame): every side within 0.3 pt
_BAR_MAX_FRAC = 0.25        # and at most a quarter of the plot wide (or past the top)
_BAR_CLIP_PT = 1.0          # a clip box that is the plot's own: sides and foot within 1 pt
_BAR_FOOT_FRAC = 0.1  # an x axis line above the plot box's foot: within 10% of its height
_BACKGROUND_PT = 0.15  # one-bar-134656f72cc6 (pdf-stress): a rectangle filling the plot box within 0.15 pt is its background (matplotlib: 0; octave's gnuplot, pdf-stress case c947a69e6ca5: 0.1, its frame's corners rounded to 0.05 pt)
_AXIS_BAR_PT = 1.0    # a filled strip on the y axis line, up to 1 pt wide, is that line
_AXIS_SPAN_FRAC = 0.9  # 787c29bea4c8 (pdf-stress): a level stroke that thin across 90% of the plot is the x axis line


def find_bars(graph: GraphOut, paths: list[Path], log_origin: bool = False) -> list[Symbol]:
    """Bars of a bar chart: filled axis-aligned rectangles standing on the
    graph's baseline (its x axis line, or the line of value 0).  Each bar is
    one data point at the middle of its top edge (its value is its height;
    a bar going down from 0 has its value at its bottom edge)."""
    if is_nominal(graph["y"]) and graph["x"]["map"]["kind"] in ("linear", "log"):
        # (bars along a log x axis too, standing on the plot's left edge:
        # 2503.15021v1-004's forges by SBOM files, 10^2 to 10^4)
        return _find_hbars(graph, paths)
    x0, y0, x1, y1 = graph["rect"]
    w, h = x1 - x0, y1 - y0
    bases = [y0]
    zero_base: float | None = None     # where value 0 is, inside the plot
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
            zero_base = yz
    my = graph["y"]["map"]
    if log_origin and my["kind"] == "log" and my["a"]:
        # (on a log axis, bars from the line of value 1 - 10^0, ggplot2's
        # bars from 0 in the log scale's terms, when none stand elsewhere
        # (`log_origin`): pdf-stress bundle of 2026-12-16, seed 11,
        # e1cf193c7616, one bar of 633 on 1, 10, 100; not the boxes at 1
        # of 2017_End-of-Moores-Law-004 or ESEUR-intro's legend)
        y_one = -my["b"] / my["a"]                 # where log10 of the value is 0
        if y0 + tolerance(_BAR_BASE_PT, _BAR_BASE_FRAC, h) < y_one < y1:
            bases.append(y_one)
    tol = tolerance(_BAR_BASE_PT, _BAR_BASE_FRAC, h)
    # (axis lines and ticks drawn as thin filled rectangles are no bars:
    # Google-consumer-workloads-data-movement-004's y axis line, standing
    # on the x axis; the tick of 0 left of it, on the x axis's line; and the
    # x ticks hanging from that line to the plot box's foot, the corner
    # tick having carried the y axis line down so far)
    ya = graph["y"]
    # (the y axis line on the left, at most a tenth of the width in: boxer-
    # 15's stands on the right, its bars all left of it)
    y_line = ya["pos"] if ya.get("has_line") and ya.get("orient") == "y" and \
        ya["pos"] <= x0 + _BAR_FOOT_FRAC * w else None
    x_line = xa["pos"] if xa.get("has_line") and xa.get("orient") == "x" and \
        y0 + 0.5 < xa["pos"] < y0 + _BAR_FOOT_FRAC * h else None
    # (on a category axis a bar may be as wide as 90% of the categories'
    # spacing: 2020.01.30.927558.full-030's panel A, three bars 17 pt wide
    # in a plot 64 pt wide)
    cat_w = 0.0
    cs: list[float] = []
    step = 0.0
    mx = graph["x"]["map"]
    if mx["kind"] == "nominal" and len(mx["ticks"]) == 1:
        # (one category, the plot its room: a facet cell of free x scales -
        # phd-thesis-055's "Off-Heap Get", a bar 90% of the cell wide)
        cs = [mx["ticks"][0][0]]
        step = graph["rect"][2] - graph["rect"][0]
        cat_w = _CATEGORY_WIDTH_FRAC * (1 + _CATEGORY_WIDTH_SLACK) * step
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
    outl = {id(p): open_bar_outlines(p) for p in paths if not p.fill}
    for p in [p for p in paths if not outl.get(id(p))] + [p for p in paths if outl.get(id(p))]:
        thick = thick_strokes(p, upright=True)
        opened = [] if p.fill or thick else outl.get(id(p), [])
        if not p.fill and not thick and not opened:
            continue
        for sp in (thick or opened or p.subpaths):
            if isinstance(sp, tuple):
                bx0, by0, bx1, by1 = sp
            else:
                pts = rect_corners(sp)
                if pts is None:
                    rb = rounded_bar_box(sp)    # a bar with rounded corners?
                    if rb is None:
                        continue
                    bx0, by0, bx1, by1 = rb
                else:
                    bx0, by0, bx1, by1 = bbox_of(pts)
                    if not all(abs(a[0] - b[0]) < 1e-3 or abs(a[1] - b[1]) < 1e-3
                               for a, b in zip(pts, pts[1:] + pts[:1])):
                        continue                 # not an axis-aligned rectangle
            bw, bh = bx1 - bx0, by1 - by0
            # (the plot's own background, filling its box, is no bar: a
            # lone category's bar may be as wide as the plot - one-bar-
            # 134656f72cc6, pdf-stress: matplotlib's white axes patch)
            # (from the y axis line: the plot box may start at the end of
            # the y axis's tick that carries the x axis line on)
            # (exactly: phd-thesis-055's lone bars fill 90% of facet cells
            # 5 pt wide, within the base tolerance of their sides)
            if (abs(bx0 - x0) <= _BACKGROUND_PT or (y_line is not None and abs(bx0 - y_line) <= _BACKGROUND_PT)) and \
                    abs(bx1 - x1) <= _BACKGROUND_PT and abs(by0 - y0) <= _BACKGROUND_PT and abs(by1 - y1) <= _BACKGROUND_PT:
                continue
            if y_line is not None and not thick and not opened and (
                    (bw <= _AXIS_BAR_PT and bx0 - tol <= y_line <= bx1 + tol) or
                    (y_line > x0 + 0.5 and bx1 <= y_line + tol)):
                continue
            if x_line is not None and not thick and not opened and abs(by0 - y0) <= tol and by1 <= x_line + tol:
                continue
            # (the box of a category axis ends at the outer categories'
            # centres: a bar's middle must be inside it, not the whole bar)
            # (or wider, up to the whole spacing, centred on a category:
            # 2401.16228v1-004's bars, 34.8 pt of a 35.65 pt spacing)
            wide = bool(cs) and bw < step and \
                min(abs(c - (bx0 + bx1) / 2) for c in cs) <= CATEGORY_CENTRED_FRAC * step
            # (wider bars are kept aside: each joins the bars if it abuts
            # one - the widest columns of a Marimekko chart or a histogram
            # of unequal bins, mpl-marimekko and mpl-varwidth)
            too_wide = bw > max(_BAR_MAX_FRAC * w, cat_w) and not wide and not (opened and p.hatched)
            if bw <= BAR_MIN_PT or (too_wide and (cs or bw > _WIDE_MAX_FRAC * w)) or bh <= 0 or \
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
                               "filled": not opened, "rgb": bar_paint(p, thick or opened), "idx": p.idx,
                               "base": by0 if top == by1 else by1}
                if opened:
                    bar["outline"] = True
                    if p.hatched:
                        bar["hatched"] = True
                (wide_bars if too_wide else bars).append(bar)
                break
            else:
                if by1 <= y1 + tol and not opened:
                    loose.append((bx0, by0, bx1, by1, p, bar_paint(p, thick)))
    # (a bar from the plot's foot up to the line of value 0, among bars
    # standing on that line, goes down from 0 to the foot: base R's
    # barplot() sets the plot's foot at the lowest negative bar's end -
    # negative-bars-zero-5c238b0bc6d9, pdf-stress, -11.14 read as 0)
    yz0 = zero_base if zero_base is not None and zero_base > y0 + tol else None
    if yz0 is not None and any(abs(b.get("base", y0) - yz0) <= tol and b["cy"] > yz0 + tol for b in bars):
        for b in bars:
            if abs(b.get("base", y0) - y0) <= tol and abs(b["cy"] - yz0) <= tol and not b.get("outline"):
                b["cy"], b["base"] = b["base"], b["cy"]
    outlined = [b for b in bars if b.get("outline")]
    filled = [b for b in bars if not b.get("outline")]
    # (outlined bars as wide as the filled ones, three bars or more in all:
    # a second series beside them - BayesianModelsCog_ReverseEngMind-445's
    # white "Model" bars beside the black "Human" ones, one or two of them
    # taller than nothing in each chart)
    paired = bool(outlined) and bool(filled) and len(bars) >= _BARS_MIN and all(
        abs(b["size"] - median(f["size"] for f in filled)) <= _OUTLINE_SAME_FRAC * b["size"] for b in outlined)
    if len(outlined) < _BARS_MIN and not paired:
        # (a box or two: no bars - unless hatched, make-test-pdfs.sh's
        # thr-stages.symbols._HATCH_MIN: one outlined bar filled with dots)
        bars = [b for b in bars if not b.get("outline") or b.get("hatched")]
    _abutting_wide_bars(bars, wide_bars, w)
    stacked_bars(bars, loose, tol, seen)
    span_bars(graph, bars)
    if hanging and len(bars) >= _BARS_MIN:
        wm = median(b["size"] for b in bars)
        for cx, top, bw, p in hanging:
            key = (round(cx - bw / 2, 2), round(cx + bw / 2, 2), round(top, 2))
            if abs(bw - wm) <= BAR_WIDTH_SAME * wm and key not in seen:
                seen.add(key)
                bars.append({"shape": "bar", "cx": cx, "cy": top, "size": bw,
                             "filled": True, "rgb": p.fill_rgb, "idx": p.idx})
    # bars none of which rises a point above the baseline are a line lying
    # on it: ssrn-305481-031's dashed series at 0, drawn as flat filled
    # dashes standing on the x axis (21 "bars" of 0.17) - on a category
    # axis five or more: one or two bars of tiny values there are bars
    # (s10664-023-10339-2-027's 1e-05 and 0.0043, printed over them)
    if bars and (len(bars) >= _FLAT_LINE_MIN or not is_nominal(graph["x"])) and \
            all(abs(b["cy"] - b.get("base", y0)) <= _FLAT_BARS_PT for b in bars):
        return []
    if cs:
        _zero_bars(bars, paths, bases, tol)
    bars = _drop_bands(bars, y1, tol, paths)
    if bars and loose:
        bars = _drop_dash_feet(bars, loose)
    if bars:
        bars = _drop_legend_boxes(bars, paths)
    if bars and loose and cs and not graph.get("rot"):
        steps = waterfall_steps(bars, loose, cs, step, graph["rect"], tol)
        bars += steps
        if not steps and len(bars) < _BARS_MIN:
            floating = _with_floating_columns(bars, loose, cs, step, graph["rect"], tol)
            if floating:
                return floating
    if not bars and cs and not log_origin and graph["y"]["map"]["kind"] == "log":
        # (none on the plot's foot: bars of categories from the line of 1)
        origin = find_bars(graph, paths, log_origin=True)
        if origin:
            return origin
    if not bars and loose and cs:
        floating = floating_columns(loose, cs, step, graph["rect"], tol)
        if floating:
            return floating
    if not bars and not graph.get("rot") and graph["x"]["map"]["kind"] in ("linear", "log") and \
            graph["y"]["map"]["kind"] in ("linear", "log"):
        return _numeric_hbars(graph, paths) or _numbered_rows(graph, paths)
    return bars


_ROW_ON_TICK_FRAC = 0.1  # a numbered row's bar centred on its tick within a tenth of the tick step (icsme22-007)
_ROW_THICK_FRAC = 0.3    # and 0.3 of the step thick or more: icsme22-007's 0.7; Ernkvist_PhD-090's grid bands are none


def _numbered_rows(graph: GraphOut, paths: list[Path]) -> list[Symbol]:
    """Horizontal bars in rows numbered up a y scale (icsme22-007's rules
    1 to 8, ggplot2's geom_col on a numeric y turned flat): _find_hbars's
    bars, stacks too, when every one is centred on a labelled y tick
    (within a tenth of the tick step), 0.3 of the step thick or more (grid
    lines drawn as thin filled bands at the ticks are none: Ernkvist_PhD-
    090), and they stand in two rows or more.  Up to half the plot thick:
    matplotlib's barh of three values, 0.8 thick, is 27% of it (mpl-
    tests, the barh twin of test_data_kwarg[bar]).  [] otherwise."""
    ticks = sorted(t for (t, _v), _tx in graph["y"].get("labels") or ())
    if len(ticks) < 2:
        return []
    step = median([b - a for a, b in zip(ticks, ticks[1:])])
    for thick in (0.0, _ROW_WIDE_MAX * (graph["rect"][3] - graph["rect"][1])):
        # (the thicker bars only when none of the usual thickness are rows:
        # icsme22-007's grey bands would join its rows)
        bars = _find_hbars(graph, paths, thick)
        if not bars or step <= 0 or any(min(abs(b["cy"] - t) for t in ticks) > _ROW_ON_TICK_FRAC * step or
                                        b["size"] < _ROW_THICK_FRAC * step for b in bars):
            continue
        # (the thicker ones of one colour only, one series: a heat map of
        # 2 x 2 tiles, each half the plot, is no rows of bars - 2407.03385v3
        # page 21)
        if len({round(b["cy"], 1) for b in bars}) >= 2 and \
                (not thick or len({b.get("rgb") for b in bars}) == 1):
            return bars
    return []


_HBAR_END_PT = 0.1  # a horizontal bar's end beyond a marker's centre: by 0.1 pt
_ROW_BAR_FRAC = 0.95   # a bar up to 0.95 of its category row thick
_LEFT_STROKE_PT = 1.0     # a level stroke left of the plot under 1 pt thick is no bar (3dc5ac8fab7e, pdf-stress)
_FLOAT_WITH_STANDING = 3  # floating columns with standing bars among them: three columns or more
_FLOAT_LEAST = 2          # two of them floating at least (650cc9906531, pdf-stress)
_FACET_ROW_FRAC = 0.95  # in a facet panel a horizontal bar up to 95% of its row thick (phd-thesis-048)
_ZERO_BAR_SAME = 0.1    # a bar of no length: as thick as a bar within 10% (phd-thesis-048)
_ZERO_ROW_FRAC = 0.5    # (or, with no bar, half its facet panel's row) (phd-thesis-048)


_ZERO_FLAT_PT = 1e-3  # a bar of no height: level within 0.001 pt (s10664-022-10192-9-032)
_ZERO_LINE_POINTS = 3  # drawn there and back: 3 vertices at most (s10664-022-10192-9-032)
_ZERO_BOX_POINTS = 5   # or, outlined, a rectangle of no height: 5 vertices at most (2309.13638-013)
_ZERO_EDGE_WHITE = 0.97  # its outline not white: some channel under 0.97 (2403.16218v4-016)


def _zero_bars(bars: list[Symbol], paths: list[Path], bases: list[float], tol: float) -> None:
    """Bars of value 0 standing among bars on a category axis: a filled
    level line drawn there and back (two or three vertices, no rectangle)
    on a baseline, as wide as the bars (within _ZERO_BAR_SAME), where no
    bar stands.  R draws geom_col's zeros so: s10664-022-10192-9-032's
    bars printed "0" in MU's and TI's panels.  A rectangle of no height
    filled and outlined is one too: its outline draws a line on the
    baseline (2309.13638-013, ggplot2's geom_col with a black outline).
    (Rectangles of no height not outlined - matplotlib's empty bins,
    2403.16218v4-016's bar not drawn - are left as they were.)  With fewer
    than three bars (a facet panel of one or two) a zero bar must also be
    filled in a bar's colour (2309.13638-013).  Appended to bars."""
    if not bars:
        return
    few = len(bars) < _BARS_MIN
    colours = {b["rgb"] for b in bars}
    wm = median(b["size"] for b in bars)
    spans = [(b["cx"] - b["size"] / 2, b["cx"] + b["size"] / 2) for b in bars]
    done: set[tuple[float, float]] = set()
    # (the boxes of no height outlined, not in white: by the filled path
    # itself or by a stroke of the same box drawn after it - 2309.13638-013;
    # seaborn's white bar edges draw no zero: 2403.16218v4-016)
    outlined: set[tuple[float, ...]] = set()
    for p in paths:
        if p.stroke and (rgb := p.stroke_rgb) is not None and min(rgb) < _ZERO_EDGE_WHITE:
            for sp in p.subpaths:
                if sp.segs and not sp.segs.has_curves() and len(pts := vertices(sp)) <= _ZERO_BOX_POINTS:
                    b = bbox_of(pts)
                    if b[3] - b[1] <= _ZERO_FLAT_PT:
                        outlined.add(tuple(round(v, 2) for v in b))
    for p in paths:
        if not p.fill or (few and p.fill_rgb not in colours):
            continue
        for sp in p.subpaths:
            if not sp.segs or sp.segs.has_curves():
                continue
            pts = vertices(sp)
            if len(pts) > _ZERO_BOX_POINTS or (len(pts) > _ZERO_LINE_POINTS and
                                               tuple(round(v, 2) for v in bbox_of(pts)) not in outlined):
                continue                         # (a rectangle of no height, not outlined: four corners)
            fx0, fy0, fx1, fy1 = bbox_of(pts)
            fw = fx1 - fx0
            if fy1 - fy0 > _ZERO_FLAT_PT or abs(fw - wm) > _ZERO_BAR_SAME * wm or \
                    not any(abs(fy0 - base) <= tol for base in bases):
                continue
            if any(min(fx1, b1) - max(fx0, b0) > 0.5 * fw for b0, b1 in spans):
                continue                         # (a bar's own foot)
            key = (round(fx0, 2), round(fx1, 2))
            if key in done:
                continue
            done.add(key)
            bars.append({"shape": "bar", "cx": (fx0 + fx1) / 2, "cy": fy0, "size": fw, "filled": True,
                         "rgb": p.fill_rgb, "idx": p.idx, "base": fy0})


def _flat_bar_boxes(p: Path) -> Iterator[tuple[Box, bool]]:
    """The boxes of a filled path's straight subpaths that may be level
    bars: (box, True) for a rectangle of 3 or 4 sides, each level or
    upright; (box, False) for any other straight subpath (a bar of no
    width drawn as a line there and back)."""
    for sp in p.subpaths:
        if sp.segs.has_curves() or not sp.segs:
            continue
        pts = vertices(sp)
        if len(sp.segs) not in (3, 4):
            yield bbox_of(pts), False
        elif all(abs(a[0] - b[0]) < 1e-3 or abs(a[1] - b[1]) < 1e-3 for a, b in zip(pts, pts[1:] + pts[:1])):
            yield bbox_of(pts), True


TICK_SAME_PT = 0.5   # hbar-ticks-as-bars-82d907f64160 (pdf-stress): a stroke as long as the y axis's ticks (within 0.5 pt), at one of them, from its line


def _is_tick(ya: Axis, bx0: float, bx1: float, cy: float) -> bool:
    """Is a level stroke from bx0 to bx1 at height cy one of the y axis's
    tick marks: as long as they are, at one of them, touching the axis
    line?  ggplot2's ticks of a category axis, stroked 0.78 pt wide, were
    read as seven bars beside the horizontal ones (hbar-ticks-as-bars-
    82d907f64160, pdf-stress)."""
    L = ya.get("tick_len") or 0.0
    return L > 0 and abs((bx1 - bx0) - L) <= TICK_SAME_PT and \
        any(abs(t - cy) <= TICK_SAME_PT for t in ya.get("tick_pos") or ()) and \
        min(abs(bx0 - ya["pos"]), abs(bx1 - ya["pos"])) <= TICK_SAME_PT


def _find_hbars(graph: GraphOut, paths: list[Path], thick_least: float = 0.0) -> list[Symbol]:
    """Horizontal bars: in a graph with categories up its y axis and a
    number scale along x (2020.01.30.927558.full-026: model names, bars of
    delta AIC to the right), filled axis-aligned rectangles at most a
    quarter of the plot's height thick, centred within it, one end on the
    plot's left side or on the line of value 0.  Each bar is one point at
    the middle of its far end.  `thick_least`: the bars may be at
    least so thick (_numbered_rows: half the plot's height)."""
    x0, y0, x1, y1 = graph["rect"]
    w, h = x1 - x0, y1 - y0
    m = graph["x"]["map"]
    bases = [x0]
    if m.get("kind") in ("linear", "log") and m.get("a"):
        # (where value 0 is; on a log axis where 1 is, 10^0: pgfplots and
        # ggplot2 draw log bars from it - pdf-stress bundle of 2026-12-16,
        # seed 11, 84e7805b1d8d, bars of 0.146 and 0.482 going left of 1)
        xz = -m["b"] / m["a"]
        if x0 < xz < x1:
            bases.append(xz)
    tol = tolerance(_BAR_BASE_PT, _BAR_BASE_FRAC, w)
    # (a facet panel of few rows: a bar as thick as its row - phd-thesis-
    # 048's one-bar panels, 4.7 pt bars in 5.2 pt panels)
    thick_max = max(_BAR_MAX_FRAC * h, thick_least)
    ym = graph["y"]["map"]
    if graph.get("facet") and ym["kind"] == "nominal" and ym["ticks"]:
        ts = sorted(t for t, _n in ym["ticks"])
        row = median([b - a for a, b in zip(ts, ts[1:])]) if len(ts) > 1 else h
        thick_max = max(thick_max, _FACET_ROW_FRAC * row)
    elif ym["kind"] == "nominal" and len(ym["ticks"]) > 1:
        # (a bar as thick as its row, nearly: ggplot2's bars fill 90% of
        # theirs, 58.7 pt of a 209 pt plot with three categories - pdf-
        # stress bundle of 2026-12-15, seed 3, c0dddf66fc59)
        ts = sorted(t for t, _n in ym["ticks"])
        thick_max = max(thick_max, _ROW_BAR_FRAC * median([b - a for a, b in zip(ts, ts[1:])]))
    # (one category: its bar may fill the plot's height, as an upright
    # lone bar its width - base R's barplot of one, 0.93 of the plot: pdf-
    # stress bundle of 2026-12-15, seed 2, 303edd45e93f)
    # (not in a facet panel: phd-thesis-048's one-bar panels hold the
    # strip's frame and grid bands too)
    if ym["kind"] == "nominal" and len(ym["ticks"]) == 1 and not graph.get("facet"):
        thick_max = h
    bars: list[Symbol] = []
    seen: set[tuple[float, float, float]] = set()
    loose: list[RectOf] = []
    flat: list[RectOf] = []
    every: list[RectOf] = []
    for p in paths:
        thick = thick_strokes(p, upright=False)
        if not p.fill and not thick:
            continue
        if thick:
            # (a bar drawn as a level line stroked as thick as the bar:
            # workload-icse-2023-007's red and green ranges, matplotlib
            # hlines 3.6 pt wide either side of 0)
            p = p.replace(fill_rgb=p.stroke_rgb)
        for (bx0, by0, bx1, by1), rect in ([(b, True) for b in thick] if thick else _flat_bar_boxes(p)):
            if not rect:
                # (a rectangle of no width may be drawn as a line there and
                # back: 3368089.3417046-009's shares of 0)
                if bx1 - bx0 <= 0 and BAR_MIN_PT < by1 - by0 <= _BAR_MAX_FRAC * h and \
                        y0 - tol <= (by0 + by1) / 2 <= y1 + tol:
                    flat.append((bx0, by0, bx1, by1, p))
                continue
            bh = by1 - by0
            if thick and _is_tick(graph["y"], bx0, bx1, (by0 + by1) / 2):
                continue
            # (a stroke no thicker than an axis line across nearly the whole
            # plot is one: LibreOffice's Excel x axis, 0.74 pt, read as a
            # bar to 120 - pdf-stress, excel/libreoffice hbar 787c29bea4c8)
            if thick and bh <= _AXIS_BAR_PT and bx1 - bx0 >= _AXIS_SPAN_FRAC * w:
                continue
            if bh > BAR_MIN_PT and bh <= thick_max and bx1 - bx0 <= 0 and \
                    y0 - tol <= (by0 + by1) / 2 <= y1 + tol:
                flat.append((bx0, by0, bx1, by1, p))   # (a share of 0 in a floating stack?)
                continue
            if bh <= BAR_MIN_PT or bh > thick_max or bx1 - bx0 <= 0 or \
                    not y0 - tol <= (by0 + by1) / 2 <= y1 + tol:
                continue
            # (the plot's own box, filled: no lone bar - matplotlib's white
            # axes background over the whole plot, read as a second bar to
            # the plot's right side: pdf-stress bundle of 2026-12-17, seed
            # 14, 37f63b4fab11)
            if thick_max >= h and bh >= _PLOT_FILL_FRAC * h and bx1 - bx0 >= _PLOT_FILL_FRAC * w:
                continue
            # (wholly left of the plot and under 1 pt thick: no bar - the
            # strokes of an outlined category name, ggplot2 through SVG,
            # 0.5 pt, read as two ranges at -14 - pdf-stress bundle of
            # 2026-12-15, seed 4, 3dc5ac8fab7e; not the left chart's 5 pt
            # segments, among the rectangles the right chart's ranges are
            # read from: 2609.01527v1-004)
            if bx1 < x0 - tol and bh < _LEFT_STROKE_PT:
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
    # bars of no length: a rectangle of no width on the base, as thick as
    # the bars, in a row holding no bar, is a bar of value 0 in each colour
    # drawn there (phd-thesis-048's "0 (0)" rows, grey and black)
    row_thick = thick_max / _FACET_ROW_FRAC if thick_max > _BAR_MAX_FRAC * h else 0.0
    if flat and (bars or row_thick):
        # (a facet panel of one row of 0: as thick as half its row or more -
        # phd-thesis-048's "getLoadAverage", alone beside Misc)
        sizes = [b["size"] for b in bars] or [fy1 - fy0 for _fx0, fy0, _fx1, fy1, _p in flat
                                              if fy1 - fy0 >= _ZERO_ROW_FRAC * row_thick]
        rows = [(b["cy"] - b["size"] / 2, b["cy"] + b["size"] / 2) for b in bars]
        done: set[tuple[float, float, RGB | None]] = set()
        for fx0, fy0, _fx1, fy1, p in flat:
            mid = (fy0 + fy1) / 2
            if not any(abs(fx0 - base) <= tol for base in bases) or any(r0 <= mid <= r1 for r0, r1 in rows) or \
                    not any(abs((fy1 - fy0) - z) <= _ZERO_BAR_SAME * z for z in sizes):
                continue
            key0 = (round(fy0, 2), round(fy1, 2), p.fill_rgb)
            if key0 in done:
                continue
            done.add(key0)
            bars.append({"shape": "bar", "cx": fx0, "cy": mid, "size": fy1 - fy0, "filled": True,
                         "rgb": p.fill_rgb, "idx": p.idx, "base": fx0, "horizontal": True})
    # (taken ones skipped above: the list is cut once, not at every step of
    # a stack thousands of segments long)
    loose = [r for r in loose if (round(r[1], 2), round(r[3], 2), round(r[2], 2)) not in seen]
    # stacks standing on nothing: then every row is read as a stack, those
    # that touch 0 too (a diverging chart's rows starting or ending there)
    if floating_stacks(loose, [], tol):
        return floating_stacks(every, flat, tol, 1)
    ranges = time_ranges(every, loose, x0 - tol, x1 + tol, paths)
    if ranges:
        return ranges
    if len(bases) > 1:
        ranges = signed_ranges(every, bases[1], tol)
        if ranges:
            return ranges
    return bars


_FLAT_BARS_PT = 1.0   # bars all within 1 pt of the baseline are a line on it
_FLAT_LINE_MIN = 5    # on a category axis five of them or more (ssrn-305481-031: 21; s10664-023-10339-2-027: two bars of tiny values)


_BAND_LIGHT = 0.6  # a band of one light colour (channels 0.6 or more) is no bar


_WIDE_MAX_FRAC = 0.9    # a wide bar is under 90% of the plot wide
_NEAR_GAP_FRAC = 0.25   # or stand near one of their colour: within a quarter of its width
_ROW_SAME_FRAC = 0.02   # wide bars in a row: widths and gaps alike within 2% of the step (mpl-tests, test_data_kwarg[bar])
_ROW_WIDE_MAX = 0.5     # each under half the plot wide (matplotlib's three bars 0.8 wide: 27% of the plot)


_LEGEND_SAMPLES = 2  # a legend box holds two line samples or more (paper2-011)


def _drop_legend_boxes(bars: list[Symbol], paths: list[Path]) -> list[Symbol]:
    """Bars holding two level strokes or more of different colours wholly
    inside them, each a
    straight level line (in one piece or several) shorter than the bar is
    wide, are legend boxes whose
    line samples they hold: paper2-011's white rounded legend box (eight
    samples r=1 ... r -> inf) stood on the plot's foot as a bar, and the
    eight curves were never read."""
    if any(b.get("horizontal") for b in bars):
        return bars
    lines = []
    for p in paths:
        if not p.stroke or p.fill:
            continue
        for sp in p.subpaths:
            # (a sample may be drawn in pieces along its line: paper2-011's, three points)
            if sp.segs and not sp.segs.has_curves():
                q = [sp.start] + [g[-1] for g in sp.segs]
                xs = [v[0] for v in q]
                if max(v[1] for v in q) - min(v[1] for v in q) <= 0.01 and max(xs) > min(xs):
                    lines.append((min(xs), max(xs), q[0][1], p.stroke_rgb))

    def holds_samples(b: Symbol) -> bool:
        x0, x1 = b["cx"] - b["size"] / 2, b["cx"] + b["size"] / 2
        lo, hi = sorted((b.get("base", b["cy"]), b["cy"]))
        inside = [rgb for u, v, y, rgb in lines if x0 < u and v < x1 and lo < y < hi and v - u < x1 - x0]
        return len(inside) >= _LEGEND_SAMPLES and len(set(inside)) >= _LEGEND_SAMPLES
    return [b for b in bars if not holds_samples(b)]


_DASH_FOOT_PT = 0.1   # a dashed line's dashes in one column: sides within 0.1 pt (Memory_systems_cacheDRAMdisk-788)
_DASH_FOOT_MIN = 3    # three dashes or more above it, each over a gap
_DASH_FOOT_W_PT = 1.0  # a dash foot 1 pt wide or less (Memory_systems_cacheDRAMdisk-788: 0.3)


def _drop_dash_feet(bars: list[Symbol], loose: list[PaintedRect]) -> list[Symbol]:
    """A bar 1 pt wide or less with three rectangles or more of its width
    over it in its column, each above a gap over the one below (stacked
    segments abut), is the first dash of an
    upright dashed line (Memory_systems_cacheDRAMdisk-788's "Average =
    18.46", 0.3 pt dashes, the lowest on the baseline): no bar."""
    def foot(b: Symbol) -> bool:
        if b["size"] > _DASH_FOOT_W_PT:
            return False
        x0, x1 = b["cx"] - b["size"] / 2, b["cx"] + b["size"] / 2
        col = sorted((r for r in loose if abs(r[0] - x0) <= _DASH_FOOT_PT and abs(r[2] - x1) <= _DASH_FOOT_PT and
                      r[1] >= b["cy"]), key=lambda r: r[1])
        # (dashes apart, each over a gap: stacked segments abut)
        ends = [b["cy"]] + [r[3] for r in col]
        return len(col) >= _DASH_FOOT_MIN and all(r[1] - e > _DASH_FOOT_PT for r, e in zip(col, ends))
    return [b for b in bars if b.get("horizontal") or not foot(b)]


def _with_floating_columns(bars: list[Symbol], loose: list[PaintedRect], cs: list[float], step: float,
                           rect: Box, tol: float) -> list[Symbol]:
    """Floating columns with a bar or two among them that stand on the
    baseline: EarlyComputerIndustry-067's rental ranges, GE's range
    starting at 0 and the other systems' above it.  The floating columns
    (floating_columns: three or more) must outnumber the standing bars,
    which must be as wide as them (within BAR_WIDTH_SAME), each on a
    category none of them takes.  The standing bars join them as ranges
    from the baseline (floor_y), so every segment is written "min,max";
    in drawing order.  Else nothing."""
    # (three columns or more with the standing ones: matplotlib's three
    # ranges, the lowest starting at 0.63 on a scale from 0, read as
    # standing - pdf-stress bundle of 2026-12-15, seed 4, 650cc9906531)
    floating = floating_columns(loose, cs, step, rect, tol, least=max(_FLOAT_LEAST, _FLOAT_WITH_STANDING - len(bars)))
    if len(floating) <= len(bars):
        return []
    wd = median(f["size"] for f in floating)

    def category(x: float) -> int:
        return min(range(len(cs)), key=lambda k: abs(cs[k] - x))

    taken = {category(f["cx"]) for f in floating}
    if any(abs(b["size"] - wd) > BAR_WIDTH_SAME * wd or category(b["cx"]) in taken for b in bars):
        return []
    standing: list[Symbol] = [{**b, "floor_y": b.get("base", rect[1])} for b in bars]
    return sorted(floating + standing, key=lambda s: s["idx"])


def _abutting_wide_bars(bars: list[Symbol], wide: list[Symbol], plot_w: float) -> None:
    """A bar over a quarter of the plot wide (under 90%) is a bar when it
    abuts another (its edge on the other's within 0.75 pt) and overlaps
    none: the widest columns of a Marimekko chart (mpl-marimekko: North,
    40% of the market) or a histogram of unequal bins (mpl-varwidth's
    30-50).  A plot's background box overlaps the bars.  Adds to `bars`."""
    def edges(b: Symbol) -> Point:
        return b["cx"] - b["size"] / 2, b["cx"] + b["size"] / 2
    if not bars and len(wide) >= 2:
        # (no narrower bar: wide bars of one colour edge to edge, none
        # over another, are a histogram of few bins - pgfplots' three
        # bins, each 28% of the plot: pdf-stress bundle of 2026-12-15,
        # seed 3, 80a6c49b7f2f)
        row = sorted(wide, key=lambda b: b["cx"])
        if len({b.get("rgb") for b in row}) == 1 and all(
                abs(edges(a)[1] - edges(b)[0]) <= ABUT_PT for a, b in zip(row, row[1:])):
            bars.extend(row)
            wide.clear()
            return
        # (or wide bars of one colour, one width, evenly spaced with gaps
        # between them, their tops not all level: a bar chart of two or
        # three values at matplotlib's width 0.8 - 27% of the plot each
        # for three, mpl-tests' test_data_kwarg[bar], 4, 5, 6 unread; a
        # row of background bands spans the plot's height alike)
        step = row[1]["cx"] - row[0]["cx"] if len(row) >= 2 else 0.0
        if step > 0 and len({b.get("rgb") for b in row}) == 1 and \
                all(abs(b["size"] - row[0]["size"]) <= _ROW_SAME_FRAC * step for b in row) and \
                all(abs((b["cx"] - a["cx"]) - step) <= _ROW_SAME_FRAC * step for a, b in zip(row, row[1:])) and \
                row[0]["size"] < step - ABUT_PT and \
                max(b["cy"] for b in row) - min(b["cy"] for b in row) > ABUT_PT and \
                all(b["size"] < _ROW_WIDE_MAX * plot_w for b in row):
            bars.extend(row)
            wide.clear()
            return
    changed = True
    while wide and changed:
        changed = False
        for wb in list(wide):
            lo, hi = edges(wb)
            if any(min(hi, e[1]) - max(lo, e[0]) > ABUT_PT for e in map(edges, bars)):
                wide.remove(wb)            # (overlapping a bar: a background)
                continue
            # (or stands near one of its colour: a histogram of unequal
            # bins with gaps between its bars - make-test-pdfs.sh's
            # thr-charts.bar_shapes.ABUT_PT, bars 0.8 pt apart; a background
            # band is seldom the colour of the bars)
            if any(abs(lo - e[1]) <= ABUT_PT or abs(hi - e[0]) <= ABUT_PT for e in map(edges, bars)) or \
                    any(b.get("rgb") == wb.get("rgb") and
                        0 <= max(lo - edges(b)[1], edges(b)[0] - hi) <= _NEAR_GAP_FRAC * b["size"] for b in bars):
                bars.append(wb)
                wide.remove(wb)
                changed = True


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
    tol = tolerance(_BAR_BASE_PT, _BAR_BASE_FRAC, w)
    found: dict[tuple, tuple] = {}
    for p in paths:
        if not p.fill:
            continue
        for sp in p.subpaths:
            pts = rect_corners(sp)
            if pts is None or not all(abs(a[0] - b[0]) < 1e-3 or abs(a[1] - b[1]) < 1e-3
                                      for a, b in zip(pts, pts[1:] + pts[:1])):
                continue
            bx0, by0, bx1, by1 = bbox_of(pts)
            if by1 - by0 <= BAR_MIN_PT or by1 - by0 > _WIDE_MAX_FRAC * h or bx1 - bx0 <= BAR_MIN_PT or \
                    by0 < y0 - tol or by1 > y1 + tol or bx1 > x1 + tol:
                continue
            base = next((b for b in bases if abs(bx0 - b) <= tol), None)
            if base is None:
                continue
            found.setdefault((round(by0, 1), round(by1, 1)), (bx0, by0, bx1, by1, p))
    rects = sorted(found.values(), key=lambda r: r[1])
    if len(rects) < _HBINS_MIN or any(abs(b[1] - a[3]) > ABUT_PT for a, b in zip(rects, rects[1:])):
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
            if b and rect_area(b) < area / _INNER_FRAME_AREA and min(width(b), height(b)) >= _INNER_FRAME_MIN_PT and \
                    rect[0] - _INNER_FRAME_PT <= b[0] and b[2] <= rect[2] + _INNER_FRAME_PT and \
                    rect[1] - _INNER_FRAME_PT <= b[1] and b[3] <= rect[3] + _INNER_FRAME_PT:
                out.append(b)
    return out
