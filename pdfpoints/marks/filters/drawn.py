"""Filters judged from the drawn shapes alone: dots hidden in a line of
their own colour, bits covered by a later marker, one-off specks, outline
rings and highlight circles drawn round a point, white halos drawn under
markers, boxes round a point, lone turned shapes.  (Faces of markers
drawn in layers: faces.py; heads of arrows: arrowheads.py.)
"""

from __future__ import annotations

import collections
import itertools
import math
from collections.abc import Sequence
from typing import Callable

from ...geometry import (
    bbox_of,
    box_of,
    flatten_subpath,
    inside_rect,
    longer_side,
    median,
    path_bbox,
    polyline_distance,
    shorter_side,
    subpath_bbox,
    union_box,
    vertices,
)
from ...model import RGB, Box, Path, Point, Shape, Subpath, Symbol, Text, has_box
from ...spatial import BoxGrid, PointGrid

_HIDDEN_CELL_PT = 5.0          # line segments filed in cells of 5 pt
_HIDDEN_MIN_LINE_PT = 0.5      # only lines 0.5 pt wide or more hide dots
_HIDDEN_DOT_WIDTHS = 1.3       # a hidden dot is at most 1.3 line widths across
_HIDDEN_DOT_PT = 0.05          # plus 0.05 pt
_HIDDEN_ON_LINE_WIDTHS = 0.25  # its centre within a quarter of a width of the line
_HIDDEN_KIND_FRAC = 0.5        # dropped when half the dots of their kind are so hidden


_HALO_WHITE = 0.95             # a halo's fill: every channel 0.95 or more
_HALO_CENTRE_FRAC = 0.05       # the marker's centre within 5% of the halo's size of its own
_HALO_SIZE_MIN = 0.15          # the marker 0.15 (pdf-stress seed 27, a8c936fb6789: 0.17) to 0.95 of the halo's size
_HALO_SIZE_MAX = 0.95
_HALO_COVERED = 1.001          # (or its very size, drawn over it at once: stress-gnuplot-yerrorlines)
_HALO_STEPS = 2                # drawn within 2 drawing steps after it


_HALO_STROKES = ("cross", "plus", "asterisk", "circle")     # (an open circle: pdf-stress seed 27, b2e6fc267309, 0.67)
_HALO_STROKES_MAX = 0.8    # 22689e662572: the cross at most 0.8 of the disc's size (0.67)
_NO_MARKS = ("line", "bar", "stem", "tick", "tile", "area")


def drop_marker_halos(symbols: list[Symbol]) -> list[Symbol]:
    """A white filled shape drawn just before a smaller filled marker of
    its shape in another colour, on the same centre, is the marker's halo,
    not a point (pdf-stress seed 6 bundle, 0925ca372d63: gnuplot's
    PostScript draws a white disc 1.6 pt across under each blue one of
    1.05 pt, every point reported twice) - or of its very size, wholly
    under it, only its white edge showing (gnuplot's pdfcairo yerrorlines,
    stress-gnuplot-yerrorlines) - or, white-edged, under a smaller mark of
    strokes (a cross, a ring: gnuplot's yerrorbars, pdf-stress seed 23's
    41e74bc33056) - or, with no edge, under a cross or plus well within it
    (gnuplot's PostScript yerrorbars, seed 24's 22689e662572), or a ring
    (seed 27's b2e6fc267309)."""
    if len(symbols) < 2:
        return symbols
    grid: dict[tuple[int, int], list[Symbol]] = collections.defaultdict(list)
    for s in symbols:
        if s.rgb is not None and s.shape not in _NO_MARKS:
            grid[(int(s.cx), int(s.cy))].append(s)
    halos: set[int] = set()
    for s in symbols:
        rgb = s.rgb
        if not s.filled or rgb is None or min(rgb) < _HALO_WHITE:
            continue
        cx, cy, size = s.cx, s.cy, s.size
        near = _HALO_CENTRE_FRAC * size
        # (of the marker's size only when its edge is white too: a white
        # face under a mark is a point - Memory_systems_cacheDRAMdisk-602)
        edge = s.outline_rgb
        white_edged = edge is not None and min(edge) >= _HALO_WHITE
        for gx in (int(cx) - 1, int(cx), int(cx) + 1):
            for gy in (int(cy) - 1, int(cy), int(cy) + 1):
                for t in grid.get((gx, gy), ()):
                    trgb = t.rgb
                    if t is s or trgb is None or min(trgb) >= _HALO_WHITE or \
                            not (t.shape == s.shape and t.filled or (white_edged or edge is None and t.shape in _HALO_STROKES and
                                                                     t.size <= _HALO_STROKES_MAX * size) and
                                 not t.filled and s.shape == "circle"):
                        continue
                    if abs(t.cx - cx) <= near and abs(t.cy - cy) <= near and \
                            _HALO_SIZE_MIN * size <= t.size and \
                            0 < (after := t.idx - s.idx) <= _HALO_STEPS and \
                            (t.size <= _HALO_SIZE_MAX * size or white_edged and after == 1 and size <= t.size <= _HALO_COVERED * size):
                        halos.add(id(s))
    return [s for s in symbols if id(s) not in halos] if halos else symbols


_CANVAS_PAST_MIN_PT = 0.7  # a marker where a line was cut off, a pixel past the page's edge (pdf-stress seed 20, 965cc7435552: 1.0 pt)
_CANVAS_PAST_MAX_PT = 1.4
_CANVAS_LEAST_PT = 50.0    # a figure's ground: 50 pt each way or more (71c82a8638a1: 183)


def drop_canvas_ends(symbols: list[Symbol], paths: list[Path], media: Box | None) -> list[Symbol]:
    """Markers whose middles lie one pixel past the page's edge, clipped out
    of view: matplotlib's SVG writer cuts a line running off the figure a
    pixel past its edge and sets a marker at each cut, where no point is
    (pdf-stress seed 20's 965cc7435552: two points beyond the plot gave
    three markers along the page's top, all at one height).  So too past the
    figure's own white ground on a larger page, two or more in a line there
    (seed 24's 71c82a8638a1, wkhtmltopdf's)."""
    if media is None:
        return symbols

    def past(s: Symbol, c: Box) -> bool:
        d = max(c[0] - s.cx, s.cx - c[2], c[1] - s.cy, s.cy - c[3])
        return _CANVAS_PAST_MIN_PT <= d <= _CANVAS_PAST_MAX_PT
    ends = [s for s in symbols if past(s, media)]
    for ground in {b for p in paths if p.fill_rgb is not None and min(p.fill_rgb) >= _HALO_WHITE and len(p.subpaths) == 1
                   for b in (path_bbox(p),) if shorter_side(b) >= _CANVAS_LEAST_PT}:
        by = [s for s in symbols if past(s, ground)]
        level = collections.Counter(v for s in by for v in (round(s.cx, 2), round(s.cy, 2)))
        ends += [s for s in by if max(level[round(s.cx, 2)], level[round(s.cy, 2)]) >= 2]
    if not ends:
        return symbols
    clip = {p.idx: p.clip for p in paths}

    def hidden(s: Symbol) -> bool:
        c = clip.get(s.idx)
        return c is not None and not (inside_rect(c, s.cx, s.cy))
    gone = {id(s) for s in ends if hidden(s)}
    return [s for s in symbols if id(s) not in gone] if gone else symbols


_KEY_BG_LIGHT = 0.9            # a legend key's background: every channel 0.9 or more (ggplot2's grey95)
_KEY_BG_SAME = 0.05            # keys of one size within 5%, in one column within 0.5 pt
_KEY_BG_TOUCH_PT = 0.5         # each touching the next (their middles a size apart, within 0.5 pt)
_KEY_BG_NAME_EMS = 1.5         # a name starting within 1.5 font sizes right of each, level with it within half a size


def drop_key_backgrounds(symbols: list[Symbol], texts: Sequence[Text]) -> list[Symbol]:
    """Light grey squares in a column, each touching the next, each with a
    name just right of it: a legend's key backgrounds (ggplot2's grey95
    boxes, a boxplot's key glyph drawn on each - gg-tests, ggplot2 3.4.4's
    "outlier colours", three squares reported beside the plot), not
    points.  (A marker drawn on a key makes its background a halo:
    drop_marker_halos.)"""
    light = [s for s in symbols if s.shape == "square" and s.filled and (rgb := s.rgb) is not None
             and min(rgb) >= _KEY_BG_LIGHT]
    if len(light) < 2:
        return symbols

    def named(s: Symbol) -> bool:
        right = s.cx + s.size / 2
        return any(t.text.strip() and
                   0 <= t.bbox[0] - right <= _KEY_BG_NAME_EMS * t.size and
                   abs(t.center[1] - s.cy) <= 0.5 * t.size for t in texts if has_box(t))
    keys: set[int] = set()
    for s in light:
        col = [t for t in light if abs(t.cx - s.cx) <= 0.5 and abs(t.size - s.size) <= _KEY_BG_SAME * s.size]
        col.sort(key=lambda t: t.cy)
        touching = all(abs((b.cy - a.cy) - a.size) <= _KEY_BG_TOUCH_PT for a, b in zip(col, col[1:]))
        if len(col) >= 2 and touching and all(named(t) for t in col):
            keys.update(id(t) for t in col)
    return [s for s in symbols if id(s) not in keys] if keys else symbols


def _one_stroke(sp: Subpath) -> tuple[Point, Point]:
    """The ends of a subpath of one straight segment (two like points: none)."""
    pts = vertices(sp)
    return (pts[0], pts[1]) if len(pts) == 2 and not sp.segs.has_curves() else ((0.0, 0.0), (0.0, 0.0))


def drop_hidden_dots(symbols: list[Symbol], paths: list[Path]) -> list[Symbol]:
    """Dots hardly wider than a line of their colour drawn through them
    (at most 1.3 times its width: points at the vertices of a model curve,
    the curve drawn about as thick as they are) cannot be told from the
    line: they are not data points.  Only when they are at least half the
    filled circles of their colour and size: those are the curve's
    vertices.  A few of a scatter's dots that happen to lie under the
    smooth drawn through it are data (monotonicity-025: 194 of 9 928 Stata
    dots under the lowess curves, 17 of graph 1's 1 638)."""
    cell = _HIDDEN_CELL_PT
    # (only lines wide enough to hide the smallest filled circle of their
    # colour are filed: 16016-064's 34 468 stacked percentile dots, each
    # outlined in its own colour, otherwise compared every dot with every
    # outline in its cell)
    smallest: dict[RGB | None, float] = {}
    for s in symbols:
        if s.filled and s.shape == "circle":
            smallest[s.rgb] = min(smallest.get(s.rgb, s.size), s.size)
    # (the stem of an error bar capped at both ends stands in a point of its
    # own: a small dot on it is that point - pdf-stress seed 21's
    # 4e3028571959, 1 pt dots on 1 pt bars)
    middles = {(round((a[0] + b[0]) / 2, 1), round((a[1] + b[1]) / 2, 1), abs(a[0] - b[0]) < abs(a[1] - b[1]))
               for p in paths if p.stroke and p.stroke_rgb in smallest for sp in p.subpaths
               for a, b in (_one_stroke(sp),) if a != b}
    segs: dict[RGB, BoxGrid[tuple[Point, Point, float]]] = {}  # colour -> its lines' pieces (p, q, width)
    # (a dot's own outline is no line drawn through it, nor through the dots
    # beside it: monotonicity-025's, stroked 0.54 pt wide)
    dots = {s.idx for s in symbols if s.filled and s.shape == "circle"}
    for p in paths:
        if p.idx in dots:
            continue
        lw = p.line_width
        if not p.stroke or not lw or lw < _HIDDEN_MIN_LINE_PT or p.stroke_rgb is None:
            continue
        if p.stroke_rgb not in smallest or smallest[p.stroke_rgb] > _HIDDEN_DOT_WIDTHS * lw + _HIDDEN_DOT_PT:
            continue
        for sp in p.subpaths:
            a, b = _one_stroke(sp)
            if a != b and all((round(q[0], 1), round(q[1], 1), abs(a[0] - b[0]) >= abs(a[1] - b[1])) in middles
                              for q in (a, b)):
                continue
            pts = flatten_subpath(sp)
            for a, b in zip(pts, pts[1:]):
                if p.stroke_rgb not in segs:
                    segs[p.stroke_rgb] = BoxGrid(cell)
                segs[p.stroke_rgb].add((a, b, lw), bbox_of((a, b)))
    if not segs:
        return symbols

    memo = {}                            # stacked copies of a dot share one answer

    def hidden(s: Symbol) -> bool:
        if not s.filled or s.shape != "circle":
            return False
        k = (s.rgb, s.cx, s.cy, s.size)
        if k not in memo:
            memo[k] = on_line(s)
        return memo[k]

    def on_line(s: Symbol) -> bool:
        if s.rgb is None or s.rgb not in segs:
            return False
        for a, b, lw in segs[s.rgb].near((s.cx, s.cy, s.cx, s.cy)):
            if s.size > _HIDDEN_DOT_WIDTHS * lw + _HIDDEN_DOT_PT:
                continue
            if polyline_distance((s.cx, s.cy), (a, b)) <= _HIDDEN_ON_LINE_WIDTHS * lw:
                return True
        return False
    gone = [s for s in symbols if hidden(s)]
    if not gone:
        return symbols
    kind: Callable[[Symbol], tuple] = lambda s: (s.rgb, round(s.size, 2))
    total = collections.Counter(kind(s) for s in symbols if s.filled and s.shape == "circle")
    under = collections.Counter(kind(s) for s in gone)
    drop = {id(s) for s in gone if under[kind(s)] >= _HIDDEN_KIND_FRAC * total[kind(s)]}
    return [s for s in symbols if id(s) not in drop]


_COVER_MAX_PT = 20        # an opaque marker that covers bits is at most 20 pt
_BIT_MAX_FRAC = 0.4       # a covered bit is at most 0.4 times the biggest (and its cover's) size
_COVER_CELL_MIN_PT = 0.5  # covers filed in cells of their median size, at least 0.5 pt
_SQUARE_INSCRIBED = 0.95  # a square cover's inner radius: 0.95 of its half side


def drop_covered_bits(symbols: list[Symbol], paths: list[Path]) -> list[Symbol]:
    """Small shapes painted before an opaque filled marker that covers them
    entirely (pieces of error bars traced from a bitmap, under the points
    drawn over them) are not seen and are no data points.  Only shapes at
    most 0.4 times the covering marker's size count: a duplicate point
    under an equal marker is still reported."""
    opaque = {p.idx for p in paths if p.opaque}
    covers = [s for s in symbols if s.filled and s.idx in opaque and 0 < s.size <= _COVER_MAX_PT]
    if not covers:
        return symbols
    biggest = max(c.size for c in covers)
    if not any(s.size <= _BIT_MAX_FRAC * biggest for s in symbols):
        return symbols
    # of a stack of identical covers only the last painted one matters
    last: dict[tuple[str, float, float, float], Symbol] = {}
    for c in covers:
        k = (c.shape, round(c.cx, 2), round(c.cy, 2), round(c.size, 2))
        if k not in last or c.idx > last[k].idx:
            last[k] = c
    covers = list(last.values())
    grid: BoxGrid[int] = BoxGrid(max(median(c.size for c in covers), _COVER_CELL_MIN_PT))
    for c in covers:
        r = c.size / 2
        grid.add(id(c), (c.cx - r, c.cy - r, c.cx + r, c.cy + r))
    by_id = {id(c): c for c in covers}

    def covered(s: Symbol) -> bool:
        if s.size > _BIT_MAX_FRAC * biggest:
            return False
        r = s.size / 2
        for k in grid.near((s.cx - r, s.cy - r, s.cx + r, s.cy + r)):
            c = by_id[k]
            if c is s or c.idx <= s.idx or s.size > _BIT_MAX_FRAC * c.size:
                continue
            R = c.size / 2 if c.shape == "circle" else c.size / 2 * _SQUARE_INSCRIBED
            if math.hypot(s.cx - c.cx, s.cy - c.cy) + r <= R:
                return True
        return False
    return [s for s in symbols if not covered(s)]


_SPECK_PAGE_MIN = 100     # only on pages of 100 markers or more
_SPECK_MAX_FRAC = 0.35    # a speck is under 0.35 of the median size
_SPECK_RARE_MIN = 2       # of a look seen at most twice
_SPECK_RARE_FRAC = 0.005  # or on 0.5% of the markers
_SPECK_INK_FRAC = 0.01    # or 1%, in a colour no marker has (LogicProbPragSyllogistic_Reasoning-018: 0.007)
_SPECKS_MAX_FRAC = 0.02   # more than 2% such shapes are a series, not specks


_MIDDLE_FRAC = 0.2     # a dot at the middle of a marker, a fifth of its size or less (tbc-146: 0.13)
_MIDDLE_PT = 0.02      # its centre the marker's within 0.02 pt (0.00001)
_MIDDLE_RARE = 0.25    # under a quarter of the markers of that look have one (0.07: a marker with a dot in it has it everywhere)


def _without_middles(symbols: list[Symbol]) -> list[Symbol]:
    """The symbols less the few small dots at the middle of open markers of
    their colour."""
    opened = [s for s in symbols if not s.filled and s.shape in _WITH_MIDDLE]
    dots = [s for s in symbols if s.filled and s.shape == "circle"]
    if not opened or not dots:
        return symbols
    least = _MIDDLE_FRAC * max(s.size for s in opened)
    grid: PointGrid[Symbol] = PointGrid(1.0)
    for s in opened:
        grid.add(s, s.cx, s.cy)
    looks = collections.Counter((s.shape, s.rgb) for s in opened)
    within: dict[tuple[Shape, RGB | None], list[Symbol]] = {}
    for d in dots:
        if d.size <= least:
            for s in grid.near(d.cx, d.cy):
                if s.rgb == d.rgb and d.size <= _MIDDLE_FRAC * s.size and math.dist((s.cx, s.cy), (d.cx, d.cy)) <= _MIDDLE_PT:
                    within.setdefault((s.shape, s.rgb), []).append(d)
                    break
    gone = {id(d) for look, ds in within.items() if len(ds) < _MIDDLE_RARE * looks[look] for d in ds}
    return [s for s in symbols if id(s) not in gone] if gone else symbols


_WITH_MIDDLE = frozenset(("circle", "square", "diamond", "triangle"))


def drop_specks(symbols: list[Symbol]) -> list[Symbol]:
    """On a page of many markers, a few tiny one-off shapes - each far
    smaller than the markers and of a shape and colour seen only a few
    times on the page (at most twice, or 0.5% of the markers, 1% in a colour of their own: specks of a
    figure traced from a bitmap) - are no data points.  A
    series of small dots repeats its look and is kept.  Nor, on any page, are
    the few dots at the middle of open markers most of which have none (the
    user's tbc-146: error bars of no length, a stroke's round end each, in 3
    of 45 circles)."""
    symbols = _without_middles(symbols)
    if len(symbols) < _SPECK_PAGE_MIN:
        return symbols
    typical = median(s.size for s in symbols)
    small = [s for s in symbols if s.size < _SPECK_MAX_FRAC * typical]
    if not small:
        return symbols
    looks = collections.Counter((s.shape, s.filled, s.rgb) for s in symbols)
    rare = max(_SPECK_RARE_MIN, _SPECK_RARE_FRAC * len(symbols))
    inks = {s.rgb for s in symbols if s.size >= _SPECK_MAX_FRAC * typical}
    # (an outlined ring in its own grey is a box plot's outlier:
    # 2505.12925v1-009)
    for own in (max(rare, _SPECK_INK_FRAC * len(symbols)), rare):
        specks = {id(s) for s in small if looks[(s.shape, s.filled, s.rgb)] <= (rare if s.rgb in inks or not s.filled else own)}
        if len(specks) <= _SPECKS_MAX_FRAC * len(symbols):
            return [s for s in symbols if id(s) not in specks]
    return symbols


_RING_CENTRE_SIZES = 0.15    # a ring and its body share a centre within 0.15 of the ring's size
_BODY_MIN_SIZES = 0.5        # the body is 0.5 to 1.2 times the ring's size
_BODY_MAX_SIZES = 1.2        # (the biggest body, in ring sizes)
_RING_BODY_MIN_SIZES = 0.75  # (a ring right after its body: 0.75 of its size or more)
_RING_INNER_MIN_SIZES = 0.8  # an inner disc of the ring's colour is 0.8 of its size or more
_HIGHLIGHT_BIGGER = 1.02     # a highlight over a marker: 2% bigger or more


_DOTS_MIN = 8             # a dotted outline: 8 small squares or more in one path
_DOT_MAX_PT = 2.0         # each 2 pt across at most
_DOT_SAME_PT = 0.1        # all of one size, within 0.1 pt
_DOT_SQUARE = 0.1         # square within 10%
_DOTTED_MAX_PT = 40.0     # round a filled shape drawn just before, 40 pt across at most
_DOT_SHAPE_FRAC = 0.25    # the dots under a quarter of its smaller side
_RING_LO, _RING_HI = 0.6, 1.6  # each dot 0.6 to 1.6 of the way from its middle to its edge


def drop_dotted_outlines(symbols: list[Symbol], paths: list[Path]) -> list[Symbol]:
    """A filled shape's dotted outline, drawn as small filled squares in the
    next path, ringing it (eight or more of one size, each 0.6 to 1.6 of
    the way from the shape's middle to its edge, on every side of it), is
    no data: neither the dots nor the shape (ITRS_2011ExecSum-031: a 12 pt
    yellow burst over the plot, ringed by 16 black squares of 1.5 pt, read
    as points of the black 2005 series).  A series' markers in one path
    lie along their curve, not round the shape before them."""
    by_idx = {p.idx: p for p in paths}
    gone: set[int] = set()
    for p in paths:
        if not p.fill or p.stroke or len(p.subpaths) < _DOTS_MIN:
            continue
        dots = [box_of(sp) for sp in p.subpaths]
        if any(b is None for b in dots):
            continue
        boxes = [b for b in dots if b is not None]
        sides = [longer_side(b) for b in boxes]
        if max(sides) > _DOT_MAX_PT or max(sides) - min(sides) > _DOT_SAME_PT or \
                any(abs((b[2] - b[0]) - (b[3] - b[1])) > _DOT_SQUARE * sd for b, sd in zip(boxes, sides)):
            continue
        prev = by_idx.get(p.idx - 1)
        if prev is None or not prev.fill or not prev.subpaths:
            continue
        bbs = [subpath_bbox(sp) for sp in prev.subpaths]
        sx0, sy0, sx1, sy1 = union_box(bbs)
        hw, hh = (sx1 - sx0) / 2, (sy1 - sy0) / 2
        if min(hw, hh) <= 0 or 2 * max(hw, hh) > _DOTTED_MAX_PT or max(sides) >= _DOT_SHAPE_FRAC * 2 * min(hw, hh):
            continue
        mx, my = (sx0 + sx1) / 2, (sy0 + sy1) / 2
        quads = set()
        ok = True
        for b in boxes:
            dx, dy = ((b[0] + b[2]) / 2 - mx) / hw, ((b[1] + b[3]) / 2 - my) / hh
            if not _RING_LO <= math.hypot(dx, dy) <= _RING_HI:
                ok = False
                break
            quads.add((dx > 0, dy > 0))
        if ok and len(quads) == 4:
            gone.update((p.idx, prev.idx))
    return [s for s in symbols if s.idx not in gone] if gone else symbols


def drop_outline_rings(symbols: list[Symbol]) -> list[Symbol]:
    """A marker's outline drawn as a filled ring right after its filled
    body (or stroked just before it, ccd7235919f9) (a stroke converted to an outline: ggplot2 points through some
    converters) is found as an open circle round a filled one: the same
    colour, the same centre, a little bigger, painted next.  Drop the ring.
    A ring of another colour painted directly after a body that nearly
    fills it is the border of a filled point (ggplot2's shape 21: coloured
    inside, black border) and is dropped too.  So is a filled marker of the
    same shape but another look painted directly over a filled marker,
    a little bigger (up to 1.25 times) and on the same centre: it
    highlights that point (a blue dot under a white circle with a blue
    outline), which keeps its own series.  (A marker as big as the one
    under it - within 2% - is a point of its own, close to the other:
    2411.16433v1-066's triangles of two series, 0.3 pt apart.)"""
    filled: dict[int, list[Symbol]]
    filled_any: dict[int, list[Symbol]]
    rings: dict[int, list[Symbol]]
    filled, filled_any, rings = {}, {}, {}
    for s in symbols:
        if not s.filled and s.shape == "circle":
            rings.setdefault(s.idx, []).append(s)
        if s.filled:
            filled_any.setdefault(s.idx, []).append(s)
            if s.shape == "circle":
                filled.setdefault(s.idx, []).append(s)
    white_faces: set[int] = set()
    out = []
    for s in symbols:
        if not s.filled and s.shape == "circle":
            # (three steps back when the step before is a ring on the same
            # centre, and the ring's inner edge a little inside the body:
            # 2020.01.30.927558.full-012 fills a disc, strokes it, fills its
            # outline as a ring and strokes that too, leaving two circles,
            # 0.9 and 1.1 times the disc; an open circle three steps after a
            # filled one with no ring between is a point of its own,
            # horowitz2014-004)
            chain = any(math.hypot(o.cx - s.cx, o.cy - s.cy) < _RING_CENTRE_SIZES * s.size
                        for o in rings.get(s.idx - 1, ()))
            body = [f for d in ((1, 2, 3) if chain else (1, 2)) for f in filled.get(s.idx - d, ())
                    if ((f.rgb == s.rgb and _BODY_MIN_SIZES * s.size <= f.size <= _BODY_MAX_SIZES * s.size) or
                        (d == 1 and s.ring and _RING_BODY_MIN_SIZES * s.size <= f.size <= s.size))
                    and math.hypot(f.cx - s.cx, f.cy - s.cy) < _RING_CENTRE_SIZES * s.size]
            # (or a filled body of its colour painted just after it, up to
            # three steps on: Octave's qt toolkit strokes each marker's
            # outline, then draws its error bar, then fills it - pdf-stress
            # bundle of 2026-12-15, seed 2, ccd7235919f9)
            if not body and any(f.rgb == s.rgb and _BODY_MIN_SIZES * s.size <= f.size <= _BODY_MAX_SIZES * s.size
                                and math.hypot(f.cx - s.cx, f.cy - s.cy) < _RING_CENTRE_SIZES * s.size
                                for d in (1, 2, 3) for f in filled.get(s.idx + d, ())):
                continue
            if body:
                if s.ring and all(min(f.rgb or (0.0,)) >= _WHITE_FACE for f in body):
                    # (a white face under a ring is no colour of the
                    # marker: the ring is the open circle seen -
                    # 1-s2.0-S2001037021003627-main's atomic and molecular
                    # media, grey and black rings over white discs)
                    white_faces.update(id(f) for f in body)
                    out.append(s)
                continue
        if s.filled and any(
                f.shape == s.shape and (f.rgb, f.outline_rgb) != (s.rgb, s.outline_rgb)
                and _RING_INNER_MIN_SIZES * s.size <= f.size <= s.size / _HIGHLIGHT_BIGGER
                and math.hypot(f.cx - s.cx, f.cy - s.cy) < _RING_CENTRE_SIZES * s.size
                for f in filled_any.get(s.idx - 1, ())):
            continue
        out.append(s)
    return [s for s in out if id(s) not in white_faces] if white_faces else out


_WHITE_FACE = 0.98     # a white face: every channel 0.98 or more
_HIGHLIGHT_WHITE = 0.98  # a white marker inside a ring is its face, not a highlighted point,
_FACE_FILL = 0.6         # when painted just before it and 0.6 of its size or more


_HIGHLIGHT_CELL_PT = 4            # markers filed in cells of 4 pt
_HIGHLIGHT_INNER_MAX_SIZES = 0.8  # the highlighted marker is under 0.8 of the box's size
_HIGHLIGHT_CENTRE_SIZES = 0.25    # centred within a quarter of its size


def drop_highlight_boxes(symbols: list[Symbol]) -> list[Symbol]:
    """An open square or circle drawn round a smaller marker of another
    colour highlights that point (not a white disc painted just before it
    and filling most of it: that is its face); it is not a data point
    itself.  One drawn just after a disc that fills most of it is the
    disc's edge, and leaves it its colour (1-s2.0-S2001037021003627-main
    page 4: grey in a blue ring, "Magneto-Optical")."""
    # grid cell -> colour -> symbols: only markers of another colour count,
    # so thousands of stacked markers of one colour are never compared
    grid: dict[tuple[int, int], dict[RGB | None, list[Symbol]]] = {}
    for t in symbols:
        if t.size > 0:
            cell = grid.setdefault((int(t.cx // _HIGHLIGHT_CELL_PT), int(t.cy // _HIGHLIGHT_CELL_PT)), {})
            cell.setdefault(t.rgb, []).append(t)
    def highlights(s: Symbol) -> Symbol | None:
        gx, gy = int(s.cx // _HIGHLIGHT_CELL_PT), int(s.cy // _HIGHLIGHT_CELL_PT)
        r = int(_HIGHLIGHT_CENTRE_SIZES * s.size // _HIGHLIGHT_CELL_PT) + 1
        own, lim, cut = s.rgb, _HIGHLIGHT_INNER_MAX_SIZES * s.size, _HIGHLIGHT_CENTRE_SIZES * s.size
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                cell = grid.get((gx + dx, gy + dy))
                if not cell or (len(cell) == 1 and own in cell):
                    continue                  # empty, or only its own colour
                for rgb, ts in cell.items():
                    if rgb == own:
                        continue
                    white = rgb and min(rgb) >= _HIGHLIGHT_WHITE
                    for t in ts:
                        # (a white disc painted just before, filling most of
                        # it, is the ring's face, no point it highlights:
                        # 1-s2.0-S2001037021003627-main's black and grey
                        # rings over white discs)
                        if white and \
                                0 < s.idx - t.idx <= 2 and t.size >= _FACE_FILL * s.size:
                            continue
                        if t.size < lim and \
                                math.hypot(t.cx - s.cx, t.cy - s.cy) < cut:
                            return t
        return None

    # highlight boxes are a style of their own, each around a point; open
    # markers of a series that only sometimes surround another marker
    # (means drawn over the per-generator markers at the same value) stay
    cand = [s for s in symbols
            if not s.filled and s.shape in ("square", "circle") and s.size > 0]
    def style(s: Symbol) -> tuple[str, RGB | None, float]:
        return (s.shape, s.rgb, round(s.size, 1))
    total: collections.Counter[tuple[str, RGB | None, float]]
    hits: collections.Counter[tuple[str, RGB | None, float]]
    total, hits = collections.Counter(), collections.Counter()
    hl = set()
    memo: dict[tuple[RGB | None, float, float, float], Symbol | None] = {}                     # stacked copies of a marker share one answer
    for s in cand:
        total[style(s)] += 1
        k = (s.rgb, s.cx, s.cy, s.size)
        if k not in memo:
            memo[k] = highlights(s)
        if memo[k] is not None:
            hl.add(id(s))
            hits[style(s)] += 1
    out: list[Symbol] = []
    for s in symbols:
        if not (id(s) in hl and hits[style(s)] == total[style(s)]):
            out.append(s)
        elif (disc := memo[s.rgb, s.cx, s.cy, s.size]) is not None and disc.filled and disc.shape == s.shape and disc.outline_rgb is None and \
                0 < s.idx - disc.idx <= 2 and disc.size >= _FACE_FILL * s.size:
            disc.outline_rgb = s.rgb
    return out


FRAME_MIN_PT = 10    # a callout's frame: a stroked closed upright rectangle 10 pt across or more


_TURNED_MIN = 20  # squares turned by an odd angle are markers in groups of 20 or more


def drop_lone_turned(symbols: list[Symbol]) -> list[Symbol]:
    """Squares turned by an odd angle are markers only in numbers: 20 or
    more of one colour and size (the nodes of a network drawing).  A few
    are the dashes of a line or bits of a drawing (month-axis)."""
    turned = [s for s in symbols if s.turned]
    if not turned:
        return symbols
    groups = collections.Counter((s.rgb, round(s.wide, 2)) for s in turned)
    lone = {id(s) for s in turned if groups[(s.rgb, round(s.wide, 2))] < _TURNED_MIN}
    return [s for s in symbols if id(s) not in lone] if lone else symbols


_TWIN_PT = 0.05      # a filled marker and its outline: centres within 0.05 pt
_TWIN_SIZE = 0.02    # sizes within 2%
_TWINS_MIN = 3       # three such pairs or more


def drop_outlines_of_fills(symbols: list[Symbol]) -> list[Symbol]:
    """Markers drawn as outlines all first and then their fills (the user's
    pdf-stress seed 18, 253c6dda546e: Octave's qt device strokes the seven
    circles of a series, then fills them, each point read twice, open and
    filled): where every open marker of a shape and colour has a filled
    one of that shape and colour on its centre (within 0.05 pt), as big
    (within 2%), three or more, all drawn before every filled one - in each
    panel of several in turn (4f94cb49984f, pdf-stress seed 1) - the open
    ones are dropped."""
    filled: dict[tuple[str, RGB | None], list[Symbol]] = {}
    opened: dict[tuple[str, RGB | None], list[Symbol]] = {}
    for s in symbols:
        (filled if s.filled else opened).setdefault((s.shape, s.rgb), []).append(s)
    drop: set[int] = set()
    for k, os_ in opened.items():
        fs = filled.get(k)
        if not fs or len(os_) < _TWINS_MIN:
            continue
        # (all the outlines drawn before all the fills: two passes over the
        # series, not open and filled points of two series side by side -
        # horowitz2014-004's open and filled diamonds)
        runs = [list(g) for _, g in itertools.groupby(sorted(os_ + fs, key=lambda s: (s.idx, s.filled)), key=lambda s: s.filled)]
        if not runs[0][0].filled and len(runs) % 2 == 0 and all(len(r) >= _TWINS_MIN for r in runs[::2]) and \
                all(_twin(o, by_place) for r, after in zip(runs[::2], runs[1::2])
                    for by_place in [{(round(f.cx / _TWIN_PT), round(f.cy / _TWIN_PT)): f for f in after}] for o in r):
            drop.update(id(o) for o in os_)
    return [s for s in symbols if id(s) not in drop] if drop else symbols


def _twin(o: Symbol, by_place: dict[tuple[int, int], Symbol]) -> bool:
    """Is there a filled marker as big as `o` on its centre (drop_outlines_of_fills)?"""
    qx, qy = round(o.cx / _TWIN_PT), round(o.cy / _TWIN_PT)
    return any((f := by_place.get((qx + i, qy + j))) is not None and
               abs(f.size - o.size) <= _TWIN_SIZE * max(o.size, 1e-9)
               for i in (-1, 0, 1) for j in (-1, 0, 1))
