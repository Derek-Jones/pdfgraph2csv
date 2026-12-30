"""Violin plots: outlines round an inner box of thick strokes, or round a
bar with caps."""

from __future__ import annotations

import collections
from typing import NamedTuple

from ..geometry import (
    exact_sum,
    height,
    mid_x,
    mid_y,
    subpath_bbox,
    width,
)
from ..model import (
    RGB,
    Box,
    GraphOut,
    Path,
    Shape,
    Symbol,
    is_nominal,
    resolve_named_tuple,
)
from .boxes import BOX_SHAPES, PLAIN_BODY_SEGS, BoxPoints, Stroke, violin_parts
from .frame import Frame, frame_of


class _Upright(NamedTuple):
    """An upright stroke or thin piece of a violin."""
    x: float
    lo: float
    hi: float
    width: float
    path: Path


resolve_named_tuple(_Upright, globals())


_VIOLIN_EDGE_PT = 0.3      # violin pieces at one x, colours and edges within 0.3
_VIOLIN_MIN_SEGS = 20      # a violin outline has 20 segments or more
_VIOLIN_LONG_SEGS = 8      # or 8 or more when 3 times as long as wide (2355585.2355594-022)
_VIOLIN_LONG = 3
_VIOLIN_MIN_PT = 0.5       # pieces 0.5 pt or more
_VIOLIN_SLIM_PT = 0.2      # an outline of straight edges over 0.2 pt wide (0d197bbef2cf, pdf-stress seed 1: 0.26 beside 23)
_VIOLIN_STROKE_PT = 1.5    # thin upright strokes at most 1.5 pt wide
_VIOLIN_LEVEL_ASPECT = 1.5  # a filled level mark: 1.5 times as wide as tall or more
_VIOLIN_LEVEL_WIDTHS = 1.5  # a stroked one: 1.5 of its line widths long or more
_VIOLIN_MIN_H_PT = 0.02    # and over 0.02 pt tall
_VIOLIN_SQUAT_PT = 0.8     # (not as wide as tall when 0.8 pt or more)
_VIOLIN_LEVEL_MAX_PT = 12  # level marks at most 12 pt wide
_VIOLIN_THIN_PT = 0.05     # a hairline: 0.05 pt or less
_VIOLINS_MIN_STROKES = 6   # 6 upright strokes or more
_LONE_VIOLIN_STROKES = 2   # e504017ba97c (pdf-stress): 2 for a lone violin (its whisker and box)
_VIOLIN_THICK = 1.6        # a thick stroke: 1.6 times the thin one or more
_VIOLIN_MEDIAN_MIN = 1.5   # a median mark 1.5 to 6 times the thick stroke's width
_VIOLIN_MEDIAN_MAX = 6     # (the widest median mark, in thick widths)
_VIOLIN_MEDIAN_WIDE = 11.0  # or this wide where there is none such (2355585.2355594-027: 9.7)
_VIOLINS_MIN = 3           # 3 violins or more
_VIOLIN_POLY_SEGS = 40     # seaborn-violin-396006cfc931 (pdf-stress): a violin of straight edges has 40 or more (seaborn 0.13: about 200)
_VIOLIN_MEDIAN_IN = 0.5    # seaborn-violin-396006cfc931 (pdf-stress): a median mark inside the box, half to all its width (0.83)
_VIOLIN_REF_FRAC = 0.8     # a reference level in 80% of the violins


def _ink(u: _Upright) -> RGB:
    p = u[4]
    return (p.fill_rgb if p.fill else p.stroke_rgb) or (0.0, 0.0, 0.0)


def _mark_ink(p: Path) -> RGB:
    """A level mark's colour: its fill, or its stroke when not filled (the
    fill colour in force meanwhile, black through Inkscape, is not its own:
    apiace-msr2024-apistic-007's white medians)."""
    return (p.fill_rgb if p.fill else p.stroke_rgb) or (0.0, 0.0, 0.0)


def find_violins(graph: GraphOut, paths: list[Path]) -> list[BoxPoints]:
    """Violin plots with an inner box, standing (_violins) or else lying
    down on the rows of a category y axis (2355585.2355594-022: seven lying
    violins of one row each, their inner boxes along x)."""
    out = _violins(frame_of(graph, lying=False), paths)
    if out or not is_nominal(graph["y"]):
        return out                      # (lying violins stand on the rows of a category y axis)
    f = frame_of(graph, lying=True)
    return f.back(_violins(f, paths))


def _violin_pieces(paths: list[Path],
                   f: Frame) -> tuple[list[_Upright], list[tuple[float, float, float, float, Path]], list[Box], set[Box]]:
    """The thin upright strokes, level marks and curved outlines of a plot's
    violins, and which outlines have straight edges only."""
    x0, y0, x1, y1 = f.rect
    ups: list[_Upright] = []
    levels: list[tuple[float, float, float, float, Path]] = []   # level marks: (x, y, width, thickness, path)
    outlines: list[Box] = []
    polygons: set[Box] = set()      # (outlines of straight edges only: need an inner box of thick strokes)
    for p in paths:
        for sp in p.subpaths:
            if not sp.segs:
                continue
            b = f.box(subpath_bbox(sp))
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
            # (or of straight edges only, 40 or more, of any width, round
            # an inner box of thick strokes: seaborn 0.13's violins are
            # polygons, those of widely spread values narrower than their
            # boxes, 1.7 pt - seaborn-violin-396006cfc931, pdf-stress)
            if p.fill and h > _VIOLIN_MIN_PT and w > 2 and sp.segs.has_curves() and \
                    (len(sp.segs) >= _VIOLIN_MIN_SEGS or
                     (len(sp.segs) >= _VIOLIN_LONG_SEGS and h >= _VIOLIN_LONG * w)):
                outlines.append(b)
            elif p.fill and h > _VIOLIN_MIN_PT and w > _VIOLIN_SLIM_PT and len(sp.segs) >= _VIOLIN_POLY_SEGS:
                outlines.append(b)
                polygons.add(b)
            if p.fill and not p.stroke:
                # (pieces of any height: a flat violin's whisker and box are
                # specks - not the dots of a dotted grid line, wider than tall)
                if w <= _VIOLIN_STROKE_PT and h >= _VIOLIN_MIN_H_PT and not on_edge and not (w >= _VIOLIN_SQUAT_PT and h < w):
                    ups.append(_Upright(cx, b[1], b[3], w, p))
                elif h <= _VIOLIN_STROKE_PT and w >= _VIOLIN_LEVEL_ASPECT * h and w <= _VIOLIN_LEVEL_MAX_PT:
                    levels.append((cx, cy, w, h, p))
            elif p.stroke and not p.dash and sp.segs.single_line_end() is not None:
                # (a line filled as well as stroked fills nothing: seaborn
                # 0.13's median marks - seaborn-violin-396006cfc931)
                # (no dashed or dotted line: grid lines and reference lines
                # through the violins - 2355585.2355594-022's dotted rows,
                # along each lying violin's middle)
                lw = p.style.width or 0.1 if p.style is not None else 1.0
                if w <= _VIOLIN_THIN_PT and h >= _VIOLIN_MIN_H_PT and not on_edge:
                    ups.append(_Upright(cx, b[1], b[3], lw, p))
                elif h <= _VIOLIN_THIN_PT and _VIOLIN_LEVEL_WIDTHS * lw <= w <= _VIOLIN_LEVEL_MAX_PT:
                    levels.append((cx, cy, w, lw, p))
    return ups, levels, outlines, polygons


def _by_outline(ups: list[_Upright], outlines: list[Box]) -> dict[Box, list[_Upright]]:
    """The upright strokes of each violin, by the outline round them."""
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
    for grp in groups:
        # (one colour family, the widest piece's - the longest of the
        # widest: a red line's sliver crossing a box is as wide as the box,
        # 2355585.2355594-022's dashed line at 1.00 - slivers of a reference
        # line laid over the violins - dark red where it crosses them - are
        # no part of them)
        grp = _of_one_ink(grp)
        if not grp or max(u[2] - u[1] for u in grp) < _VIOLIN_MIN_PT:
            continue            # (specks alone - slivers - make no violin)
        gx = exact_sum(u[0] for u in grp) / len(grp)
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
    return by_box


def _of_one_ink(grp: list[_Upright]) -> list[_Upright]:
    """The strokes in the colour of the widest (the longest of those)."""
    ref = _ink(max(grp, key=lambda u: (round(u[3], 2), u[2] - u[1])))
    return [u for u in grp if max(abs(a - b) for a, b in zip(_ink(u), ref)) <= _VIOLIN_EDGE_PT]


def _add_violin(grp: list[_Upright], box: Box, polygons: set[Box], lone: bool,
                levels: list[tuple[float, float, float, float, Path]], out: list[BoxPoints]) -> None:
    """Add the violin with outline `box` and strokes `grp`, if it is one."""
    grp = _of_one_ink(grp)
    # (the commonest width is the whisker's: slivers 0.2 pt wide, where
    # pieces overlap, are no measure)
    widths = collections.Counter(round(u[3], 2) for u in grp)
    thin = min(w for w, n in widths.items() if n == max(widths.values()))
    thick = [u for u in grp if u[3] >= _VIOLIN_THICK * thin]
    # (a polygon round a bare whisker is left to the box plots: a
    # matplotlib violin with a box plot drawn over it, its box a
    # rectangle - pdf-stress case 5cf2ceb07637)
    if len(thick) == len(grp) or (not thick and box in polygons):
        return
    # (a lone violin needs its inner box of thick strokes: a ggplot2
    # box plot inside a violin, its box a rectangle, is left to the box
    # plots - fuzzing-effectiveness-004)
    if lone and not thick:
        return
    x = exact_sum(u[0] for u in grp) / len(grp)
    lo, hi = min(u[1] for u in grp), max(u[2] for u in grp)
    if thick:
        q1, q3 = min(u[1] for u in thick), max(u[2] for u in thick)
        tw = max(u[3] for u in thick)
    else:
        # (no box: the quartiles coincide - a median line and the
        # whisker only, reported without them)
        q1, q3, tw = lo, hi, 2 * thin
    # (or a mark inside the box, narrower than it and of another
    # colour: seaborn 0.13's white median line across a box 5.6 pt
    # thick, 4.7 pt long - seaborn-violin-396006cfc931, pdf-stress)
    box_rgb = _ink(thick[0]) if thick else None
    meds = [lv for lv in levels if abs(lv[0] - x) <= _VIOLIN_EDGE_PT and q1 - _VIOLIN_MIN_PT <= lv[1] <= q3 + _VIOLIN_MIN_PT
            and (_VIOLIN_MEDIAN_MIN * tw <= lv[2] <= _VIOLIN_MEDIAN_MAX * tw or
                 (box_rgb is not None and _VIOLIN_MEDIAN_IN * tw <= lv[2] <= tw and
                  max(abs(a - b) for a, b in zip(_mark_ink(lv[4]), box_rgb))
                  > _VIOLIN_EDGE_PT))]
    # (a longer mark only where there is none of that length: a wide sliver
    # beside one is no median - 2355585.2355594-011)
    meds = meds or [lv for lv in levels if thick and abs(lv[0] - x) <= _VIOLIN_EDGE_PT and q1 <= lv[1] <= q3 and
                    _VIOLIN_MEDIAN_MAX * tw < lv[2] <= _VIOLIN_MEDIAN_WIDE * tw]
    ys = [lo, q1 if thick else None, None, q3 if thick else None, hi]
    if meds:
        # (the darkest, drawn first: a reference line laid over it is
        # another colour)
        m = min(meds, key=lambda lv: (exact_sum(_mark_ink(lv[4])), lv[4].idx))
        ys[2] = m[1]
    elif not thick:
        return                    # a bare line in an outline: no violin known
    if not thick:
        ys[1] = ys[3] = None
    p0 = (thick or grp)[0][4]
    rgb = p0.fill_rgb if p0.fill else p0.stroke_rgb
    pts: list[Symbol] = [Symbol(shape=name, cx=x, cy=y, size=tw,
                          filled=True, rgb=rgb, idx=p0.idx, clip=p0.clip)
                         for name, y in zip(BOX_SHAPES, ys) if y is not None]
    out.append((box, pts))


def _violins(f: Frame, paths: list[Path]) -> list[BoxPoints]:
    """Violin plots with an inner box (2355585.2355594-006: matplotlib
    violins of 31 benchmarks in four stacked panels, every stroke written
    as a filled outline): [(outline box, [points])] like find_boxes, the
    points box-min, box-q1, box-median, box-q3 and box-max on the violin's
    centre line.  At one x (within 0.3 pt), thin upright strokes (filled
    outlines at most 1.5 pt wide, or stroked lines) of which some are 1.6
    times as thick as the thinnest: the thick ones span the quartiles, all
    of them the minimum to the maximum; a short level stroke centred on
    that x (1.5 to 6 times the thick one's width, or to 11 with
    none such, within 0.3 pt) between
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
    violins or more in the graph, or none.  (In the frame `f` the violins
    stand upright.)"""
    ups, levels, outlines, polygons = _violin_pieces(paths, f)
    # (two strokes, a whisker and a box, are enough for a violin on the one
    # tick of a category axis of one category - pdf-stress case e504017ba97c)
    ticks = f.ticks()
    lone = len(ticks) == 1
    if len(ups) < (_LONE_VIOLIN_STROKES if lone else _VIOLINS_MIN_STROKES) or not outlines:
        return []
    by_box = _by_outline(ups, outlines)
    out: list[tuple[Box, list[Symbol]]] = []
    for box, grp in by_box.items():
        _add_violin(grp, box, polygons, lone, levels, out)
    # level marks at one height in most violins are a reference, not their
    # medians (2355585.2355594-006: every violin marked at 10^0, the value
    # each benchmark is normalised to, the mark below some violins' first
    # quartile): no medians
    med_ys = [p.cy for _, pts in out for p in pts if p.shape == "box-median"]
    if len(med_ys) >= _VIOLINS_MIN:
        common = max(sum(1 for mc in med_ys if abs(mc - c) <= _VIOLIN_MIN_PT) for c in med_ys)
        if common >= _VIOLIN_REF_FRAC * len(med_ys):
            out = [(box, [p for p in pts if p.shape != "box-median"]) for box, pts in out]
    if len(out) >= _VIOLINS_MIN:
        return out + _collapsed_violins(ticks, outlines, levels, out)
    # (two, each on a category's tick: 2355585.2355594-027's lower panel,
    # whose third violin is flat against the plot's top, a median mark in it)
    if len(out) >= _VIOLINS_ON_TICKS_MIN and ticks and \
            all(any(abs(pts[0].cx - t) <= _VIOLIN_TICK_PT for t in ticks)
                for _, pts in out):
        return out + _collapsed_violins(ticks, outlines, levels, out)
    # (one, on the tick of a category axis of one category: a violin plot of
    # one group - pdf-stress case e504017ba97c, seaborn)
    if len(out) == 1 and len(ticks) == 1 and abs(out[0][1][0].cx - ticks[0]) <= _VIOLIN_TICK_PT:
        return out
    return []


_MARK_SAME_FRAC = 0.1   # 2355585.2355594-011: a collapsed violin's median mark as wide as the others' within 10% (0.0)


def _collapsed_violins(ticks: list[float], outlines: list[Box], levels: list[tuple[float, float, float, float, Path]],
                       found: list[BoxPoints]) -> list[BoxPoints]:
    """The violins among those `found` whose whisker and box have no length,
    their values all alike but for the few in the outline's tail: an outline
    on a category's tick with none found in it, and in it on the tick a
    median mark like the others' - the median (2355585.2355594-011's
    "qsort1", 1.00 for all but a few datasets)."""
    marks = {p.idx for _, pts in found for p in pts}
    medians = [p for _, pts in found for p in pts if p.shape == "box-median"]
    level = [lv for lv in levels if any(abs(lv[0] - m.cx) <= _VIOLIN_EDGE_PT and
                                        abs(lv[1] - m.cy) <= _VIOLIN_THIN_PT for m in medians)]

    def paint(lv: tuple[float, float, float, float, Path]) -> RGB | None:
        return lv[4].fill_rgb if lv[4].fill else lv[4].stroke_rgb

    def alike(lv: tuple[float, float, float, float, Path]) -> bool:
        """Of the width and colour of three of the medians' marks or more,
        or of both where there are two (2355585.2355594-027's "ferret (I)")
        (slivers of a reference line laid over some stand there too)."""
        return sum(1 for m in level if abs(m[2] - lv[2]) <= _MARK_SAME_FRAC * lv[2] and paint(m) == paint(lv)) >= \
            max(_VIOLINS_ON_TICKS_MIN, min(_VIOLINS_MIN, len(medians)))
    taken = [m.cx for m in medians]
    out: list[BoxPoints] = []
    for t in ticks:
        if any(abs(t - c) <= _VIOLIN_TICK_PT for c in taken):
            continue
        mine = [lv for lv in levels if abs(lv[0] - t) <= _VIOLIN_TICK_PT and lv[4].idx not in marks and alike(lv)]
        around = [ob for ob in outlines if abs(mid_x(ob) - t) <= 2.0 and any(ob[1] <= lv[1] <= ob[3] for lv in mine)]
        if not mine or not around:
            continue
        box = max(around, key=lambda ob: width(ob) * height(ob))
        x, y, w, _h, p = min((lv for lv in mine if box[1] <= lv[1] <= box[3]), key=lambda lv: lv[4].idx)
        out.append((box, [Symbol(shape="box-median", cx=x, cy=y, size=w, filled=True,
                           rgb=p.fill_rgb if p.fill else p.stroke_rgb, idx=p.idx, clip=p.clip)]))
    return out


_VIOLINS_ON_TICKS_MIN = 2   # two violins are enough when each stands on a category tick
_VIOLIN_TICK_PT = 1.0       # (within 1 pt)


_PLAIN_BODY_LEAST_PT = 2.0  # over 2 pt either way
_PLAIN_BODY_FLAT_PT = 0.5  # or 0.5 pt beside two bigger ones (pdf-stress seed 21, b86cac5f9b88: 1.7)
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
    for f in (frame_of(graph, lying=False), frame_of(graph, lying=True)):
        if len(_plain_violins(f, paths)) >= _PLAIN_MIN:
            # (beside them the flat ones too: pdf-stress seed 21's b86cac5f9b88)
            return f.back(_plain_violins(f, paths, _PLAIN_BODY_FLAT_PT))
    return []


def _plain_violins(f: Frame, paths: list[Path], least: float = _PLAIN_BODY_LEAST_PT) -> list[BoxPoints]:
    """find_plain_violins in one orientation, in the frame where they stand."""
    x0, y0, x1, y1 = f.rect
    bodies: list[tuple[Box, Path]] = []
    bars: list[tuple[float, float, float, Path]] = []      # (x, lo, hi, path)
    marks: list[Stroke] = []           # (x middle, y, length)
    for p, sp, box in violin_parts(paths):
        b = f.box(box)
        w, h = width(b), height(b)
        cx, cy = mid_x(b), mid_y(b)
        if not (x0 <= cx <= x1 and y0 <= cy <= y1):
            continue
        if p.fill and len(sp.segs) >= PLAIN_BODY_SEGS and min(w, h) > least and \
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
        # (with another over or under it, a box between them, the whiskers of
        # a box plot in the violin: pdf-stress seed 25's aa6c29fe613b, on a
        # log scale one whisker 0.64 of the body long)
        if any(abs(o[0] - bx) <= _PLAIN_CENTRE_PT and b[1] - _PLAIN_IN_PT <= o[1] and o[2] <= b[3] + _PLAIN_IN_PT and
               (o[1] > hi + _PLAIN_END_PT or o[2] < lo - _PLAIN_END_PT) for o in bars):
            continue
        across = [m for m in marks if abs(m[0] - bx) <= _PLAIN_CENTRE_PT and m[2] <= (width(b)) + _PLAIN_IN_PT and
                  lo - _PLAIN_END_PT <= m[1] <= hi + _PLAIN_END_PT]
        inner = [m for m in across if m[1] - lo > _PLAIN_END_PT and hi - m[1] > _PLAIN_END_PT]
        ys: list[tuple[Shape, float]] = [("box-min", lo)]
        if len({round(m[1], 1) for m in inner}) == 1:
            ys.append(("box-median", inner[0][1]))
        ys.append(("box-max", hi))
        out.append((b, [Symbol(shape=name, cx=bx, cy=y, size=0.0, filled=True,
                         rgb=bp.stroke_rgb, idx=bp.idx, clip=bp.clip) for name, y in ys]))
    return out
