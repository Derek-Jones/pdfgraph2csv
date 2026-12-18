"""Marker symbols drawn as vector paths.

find_symbols classifies each closed subpath (shapes.classify_subpath:
circle, square, triangle, diamond, polygon) and pairs straight strokes into plus
signs, crosses and asterisks (match_crossing_strokes).  Programs draw
markers in many ways - four or eight Bezier arcs, two half circles, a
20-gon, a fan of triangles, a filled body plus a stroked outline, every
outline written twice - so each way has its own rule here.

The shapes that have a marker's form but are no data points are removed
by the filters (the filters package: filters/drawn.py judges from the
shapes alone, filters/placed.py from where they sit on the page).
"""

from __future__ import annotations

import bisect
import collections
import math
from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from typing import Any, NamedTuple, Optional

from ..colours import color_name
from ..context import PRODUCER
from ..geometry import (
    axis_aligned,
    bbox_of,
    encloses,
    median,
    rect_area,
    subpath_bbox,
    vertices,
)
from ..model import RGB, Box, PartKey, Path, Point, Subpath, Symbol, resolve_named_tuple
from ..shapes import RAYS_MIN, VERTEX_SAME_FRAC, as_closed, classify_subpath
from ..spatial import DisjointSets

# a straight stroke that may be an arm of a '+', 'x' or '*': (path idx, one end, the other, colour)
OpenLine = tuple[int, Point, Point, Optional[RGB]]   # (Optional: a quoted "RGB | None" here was a string typeguard could not resolve, dyn6)


_BIG_CELLS = 400  # boxes spanning over 400 cells are tested directly


def _containers(boxes: list[Box]) -> list[tuple[int, int]]:
    """(k, m) for each box k lying inside a larger box m (the first such m
    in order).  A box containing box k covers k's centre, so only the boxes
    covering that point are tested (grid index; boxes spanning very many
    cells are tested directly)."""
    cell = max(median(max(b[2] - b[0], b[3] - b[1]) for b in boxes), 1e-3)
    grid, big = {}, []
    for m, o in enumerate(boxes):
        gx0, gy0, gx1, gy1 = int(o[0] // cell), int(o[1] // cell), int(o[2] // cell), int(o[3] // cell)
        if (gx1 - gx0 + 1) * (gy1 - gy0 + 1) > _BIG_CELLS:
            big.append(m)
            continue
        for gx in range(gx0, gx1 + 1):
            for gy in range(gy0, gy1 + 1):
                grid.setdefault((gx, gy), []).append(m)
    out = []
    for k, b in enumerate(boxes):
        area = rect_area(b)
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        for m in sorted(grid.get((int(cx // cell), int(cy // cell)), []) + big):
            o = boxes[m]
            if m != k and rect_area(o) > area and encloses(o, b, 0.0):
                out.append((k, m))
                break
    return out


_MARKER_MIN_PT = 0.05  # a marker is 0.05 pt across or more (tsai2013-002's 0.04 pt dots of a dotted line; song2025rigorous-002's 0.084 pt circles and 2204.07073-010's 0.082 pt squares are markers)
_WORD_OUTLINES = 3   # a path of 3 outlines or more
_WORD_FRAC = 0.5     # fewer than half of them marker shapes: a word of outlined letters
_HOLE_CENTRE = 0.15  # a marker's hole is centred within 0.15 of its size
_RING_HOLE = 0.1     # a ring's hole within 0.1 of its size


def find_symbols(paths: list[Path], glyph_symbols: Sequence[Symbol] = (), text_parts: AbstractSet[PartKey] = frozenset(),
                 blob_parts: AbstractSet[PartKey] = frozenset()) -> list[Symbol]:
    """All marker symbols of the page: vector shapes (filled, outlined or
    both), crossing strokes (+, x) and ZapfDingbats glyphs.  Outline parts
    that belong to text (`text_parts`) are ignored - except that a part of
    an unread "word" (`blob_parts`) that is a stroke drawn as its filled
    outline may still be an arm of a '+' or 'x' (1356058.1356080-007)."""
    syms = [g.copy() for g in glyph_symbols]
    open_lines: list[OpenLine] = []
    marker_edges = set()    # the edges of polygon markers
    for p in paths:
        holes = set()
        hole_of = {}        # outer contour -> its holes
        inner = set()       # strokes inside a contour (no holes, no letters)
        if p.fill and len(p.subpaths) > 1:
            # a contour inside another contour of the same path is a hole
            boxes = [subpath_bbox(sp) for sp in p.subpaths]
            for k, m in _containers(boxes):
                sp = p.subpaths[k]
                if p.stroke and not sp.closed and sp.segs.single_line_end() is not None:
                    # (a single stroke inside paints no hole: pgfplots'
                    # oplus* marks, a circle filled and stroked with a
                    # cross in it - agentic-compiler-auto-tuning-
                    # reinforcement-learning-008's green circles)
                    inner.add(k)
                    continue
                holes.add(k)
                hole_of.setdefault(m, []).append(k)
        # (filling closes every outline implicitly; classified path by path:
        # a table of every path's took 250 MB on 61676858-107's 1.5 million
        # strokes)
        cls = [classify_subpath(as_closed(sp) if p.fill else sp) for sp in p.subpaths]
        if p.fill:
            outer = [k for k in range(len(cls)) if k not in holes and k not in inner]
            if len(outer) >= _WORD_OUTLINES and sum(1 for k in outer if cls[k]) < _WORD_FRAC * len(outer):
                continue            # a word of outlined letters, not markers
        for k, sp in enumerate(p.subpaths):
            if k in inner:
                continue            # (part of its marker: no '+' of its own)
            if (p.idx, k) in text_parts or k in holes:
                if (p.idx, k) in blob_parts and p.fill and not p.stroke and \
                        len(p.subpaths) == 1:
                    ln = _outlined_stroke(sp)
                    if ln:
                        open_lines.append((p.idx, ln[0], ln[1], p.fill_rgb))
                continue
            c = cls[k]
            if c and c["size"] < _MARKER_MIN_PT:
                # (a shape under 0.05 pt is no marker: tsai2013-002's dotted
                # lines, each dot a filled square 0.04 pt wide)
                c = None
            if c and k in hole_of:
                # a marker's hole repeats its shape around the same centre
                # (an open marker drawn as an outline); any other hole means
                # a letter such as 'A', 'e' or 'o'
                for h in hole_of[k]:
                    ch = cls[h]
                    if not ch or ch["shape"] != c["shape"] or \
                            math.hypot(ch["cx"] - c["cx"], ch["cy"] - c["cy"]) > _HOLE_CENTRE * c["size"]:
                        c = None
                        break
            if c:
                filled = p.fill
                if filled and c["shape"] == "circle" and any(
                        h != k and abs(hc["cx"] - c["cx"]) < _RING_HOLE * c["size"]
                        for h in holes if (hc := classify_subpath(p.subpaths[h]))):
                    filled = False      # a ring: an open circle drawn as outline
                    # (the colour it is painted in, for telling a marker's
                    # face: cheyette2024limited-011's pale annuli)
                    c["paint_rgb"] = p.fill_rgb
                if c.get("ring"):
                    filled = False          # only the outline is painted
                    c["rgb"] = p.fill_rgb if p.fill else p.stroke_rgb
                else:
                    c["rgb"] = p.fill_rgb if filled else p.stroke_rgb
                c["filled"] = filled
                c["idx"] = p.idx
                if filled and p.stroke and p.stroke_rgb is not None:
                    c["outline_rgb"] = p.stroke_rgb      # (filled and stroked at once)
                syms.append(c)
                if not sp.segs.has_curves():
                    verts = vertices(sp)
                    for a, b in zip(verts, verts[1:] + verts[:1]):
                        marker_edges.add(_edge_key(a, b))
            elif p.stroke and not sp.closed and (end := sp.segs.single_line_end()) is not None:
                open_lines.append((p.idx, sp.start, end, p.stroke_rgb))
            elif p.fill and not p.stroke and len(p.subpaths) == 1:
                ln = _outlined_stroke(sp)
                if ln:
                    open_lines.append((p.idx, ln[0], ln[1], p.fill_rgb))
    # a marker's outline stroked as separate edges (seen with Excel via
    # Distiller: each filled diamond, then its four edges) is no '+' or 'x':
    # crossing edges of overlapping diamonds would read as such
    if marker_edges:
        open_lines = [ln for ln in open_lines if _edge_key(ln[1], ln[2]) not in marker_edges]
    syms.extend(match_crossing_strokes(open_lines))
    syms.sort(key=lambda s: s["idx"])
    return merge_fill_outline(syms)


_OUTLINED_MIN_CORNERS = 4  # a stroke drawn as its outline: 4 to 8 corners
_OUTLINED_MAX_CORNERS = 8  # (the most corners)
_OUTLINED_MAX_PT = 30      # at most 30 pt long
_OUTLINED_MIN_WIDTHS = 3   # and 3 widths or more


def _outlined_stroke(sp: Subpath) -> tuple[Point, Point] | None:
    """The centre line (two ends) of a short stroke drawn as its filled
    outline - one closed contour of 4 to 8 straight edges, its length
    (along the line through its two farthest corners) at least 3 times its
    width and at most 30 pt - or None (1356058.1356080-007: Excel's 'x'
    marker drawn as four filled half-arms, thin hexagons 2.8 pt long)."""
    if sp.segs.has_curves():
        return None
    pts = vertices(sp)
    if len(pts) > 2 and math.dist(pts[0], pts[-1]) < 1e-6:
        pts = pts[:-1]
    if not _OUTLINED_MIN_CORNERS <= len(pts) <= _OUTLINED_MAX_CORNERS:
        return None
    a, b = max(((p, q) for i, p in enumerate(pts) for q in pts[i + 1:]),
               key=lambda pq: math.dist(*pq))
    L = math.dist(a, b)
    if L <= 1e-6 or L > _OUTLINED_MAX_PT:
        return None
    ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
    cx = sum(p[0] for p in pts) / len(pts)
    cy = sum(p[1] for p in pts) / len(pts)
    along = [(p[0] - cx) * ux + (p[1] - cy) * uy for p in pts]
    across = [(p[0] - cx) * -uy + (p[1] - cy) * ux for p in pts]
    width = max(across) - min(across)
    length = max(along) - min(along)
    if width <= 0 or length < _OUTLINED_MIN_WIDTHS * width:
        return None
    # (the ends: half a width in from the farthest corners, the caps)
    lo, hi = min(along) + 0.5 * width, max(along) - 0.5 * width
    if hi <= lo:
        return None
    return ((cx + lo * ux, cy + lo * uy), (cx + hi * ux, cy + hi * uy))


def _edge_key(a: Point, b: Point) -> tuple[Point, Point]:
    """A straight edge whichever way it is drawn (to 0.01 pt)."""
    a, b = (round(a[0], 2), round(a[1], 2)), (round(b[0], 2), round(b[1], 2))
    return (a, b) if a <= b else (b, a)


_HALF_LENGTH = 0.2   # stroke halves: lengths within 20%
_HALF_INLINE = 0.05  # in line within 0.05 (pt across, of the shorter as a gap)
_HALF_REACH = 1.5    # together 1.5 times the longer or more


def _join_stroke_halves(lines: list[OpenLine]) -> list[OpenLine]:
    """Consecutive collinear halves of one stroke joined (match_crossing_strokes)."""
    out = []
    lines = sorted(lines, key=lambda ln: ln[0])
    k = 0
    while k < len(lines):
        idx, a, b, rgb = lines[k]
        if k + 1 < len(lines):
            idx2, c, d, rgb2 = lines[k + 1]
            L1, L2 = math.dist(a, b), math.dist(c, d)
            if idx2 - idx == 1 and rgb2 == rgb and L1 > 1e-9 and L2 > 1e-9 and \
                    abs(L1 / L2 - 1) < _HALF_LENGTH:
                ux, uy = (b[0] - a[0]) / L1, (b[1] - a[1]) / L1
                def cross(q: Point, a: Point = a, ux: float = ux, uy: float = uy) -> float:
                    return abs((q[0] - a[0]) * uy - (q[1] - a[1]) * ux)
                vx, vy = (d[0] - c[0]) / L2, (d[1] - c[1]) / L2
                if abs(ux * vy - uy * vx) < math.sin(math.radians(2)) and \
                        cross(c) < _HALF_INLINE and cross(d) < _HALF_INLINE:
                    t = sorted([0.0, L1, (c[0] - a[0]) * ux + (c[1] - a[1]) * uy,
                                (d[0] - a[0]) * ux + (d[1] - a[1]) * uy])
                    s1 = (0.0, L1)
                    s2 = tuple(sorted(((c[0] - a[0]) * ux + (c[1] - a[1]) * uy,
                                       (d[0] - a[0]) * ux + (d[1] - a[1]) * uy)))
                    gap = max(s1[0], s2[0]) - min(s1[1], s2[1])   # < 0: overlap
                    # (halves extend each other; a stroke drawn again on
                    # itself - a duplicate point - covers the same span)
                    if gap <= _HALF_INLINE * min(L1, L2) and t[-1] - t[0] >= _HALF_REACH * max(L1, L2):
                        lo, hi = t[0], t[-1]
                        out.append((idx, (a[0] + lo * ux, a[1] + lo * uy),
                                    (a[0] + hi * ux, a[1] + hi * uy), rgb))
                        k += 2
                        continue
        out.append(lines[k])
        k += 1
    return out


_CROSS_CLASS = 1.2       # strokes filed in length classes 1.2 times apart
_CROSS_MID = 0.15        # crossing strokes' middles within 0.15 of the shorter
_CROSS_CLASSES = 3       # lengths compared over neighbouring classes
_CROSS_LENGTH = 0.2      # crossing strokes' lengths within 20%
_DIRECTION_DEG = 10      # strokes of one direction: within 10 degrees
_PERPENDICULAR_DEG = 25  # a plus or cross: arms within 25 degrees of square


class _Stroke(NamedTuple):
    """A straight stroke being matched (match_crossing_strokes): a tuple,
    not a dict of seven keys - 61676858-107's 1.5 million strokes of a
    curve drawn piece by piece took 750 MB as dicts."""
    idx: int
    a: Point
    b: Point
    rgb: RGB | None
    L: float
    mid: Point
    ang: float


resolve_named_tuple(_Stroke)   # (its annotations as types: model.resolve_named_tuple)


_HUB_SAME_PT = 0.01      # rays from one hub: their inner ends within 0.01 pt
_HUB_RAY_EVEN = 0.15     # their lengths within 15% of each other (logpaper4DynamicCodecoveraage-007's
                         # "+": arms 3.2 pt across, 3.54 pt up and down)
_HUB_APART_DEG = 20.0    # their directions at least 20 degrees apart
_HUB_MAX_PT = 20.0       # and the marker at most 20 pt across (not a radar chart's spokes)


def _hub_rays(lines: list[OpenLine]) -> tuple[list[Symbol], list[OpenLine]]:
    """Markers drawn as three or more straight strokes out from one point,
    each its own subpath of one painting operation (pgfplots' "star" mark:
    five rays "m hub l tip", the user's pgfplots styles page 1, which
    matched no crossing strokes since the rays do not cross at their
    middles).  Returns (the symbols, centred on the hub, and the lines
    left over).  Four rays level and upright are a plus, four diagonal a
    cross, others an asterisk."""
    groups: dict[tuple[Any, ...], list[int]] = collections.defaultdict(list)
    for k, (idx, a, b, rgb) in enumerate(lines):
        for end in (a, b):
            groups[(idx, rgb, round(end[0] / _HUB_SAME_PT), round(end[1] / _HUB_SAME_PT))].append(k)
    taken: set[int] = set()
    out: list[Symbol] = []
    for (idx, rgb, _hx, _hy), ks in groups.items():
        ks = [k for k in ks if k not in taken]
        if len(ks) < RAYS_MIN:
            continue
        hub_end = []
        for k in ks:
            _i, a, b, _c = lines[k]
            # (which end is the hub: the one in this group)
            ha = (round(a[0] / _HUB_SAME_PT), round(a[1] / _HUB_SAME_PT)) == (_hx, _hy)
            hub_end.append((a, b) if ha else (b, a))
        hub = hub_end[0][0]
        lens = [math.dist(h, t) for h, t in hub_end]
        if min(lens) <= 1e-9 or max(lens) > (1 + _HUB_RAY_EVEN) * min(lens) or 2 * max(lens) > _HUB_MAX_PT:
            continue
        angs = sorted(math.degrees(math.atan2(t[1] - h[1], t[0] - h[0])) % 360.0 for h, t in hub_end)
        gaps = [b2 - a2 for a2, b2 in zip(angs, angs[1:])] + [angs[0] + 360.0 - angs[-1]]
        if min(gaps) < _HUB_APART_DEG:
            continue
        tips = [t for _h, t in hub_end]
        shape = "asterisk"
        if len(tips) == 4:
            tol = VERTEX_SAME_FRAC * 2 * max(lens)
            level = all(abs(q[0] - hub[0]) <= tol or abs(q[1] - hub[1]) <= tol for q in tips)
            shape = "plus" if level else "cross"
        out.append({"shape": shape, "cx": hub[0], "cy": hub[1], "size": 2 * max(lens),
                    "filled": False, "rgb": rgb, "idx": idx, "last": idx})
        taken.update(ks)
    if not taken:
        return [], lines
    return out, [ln for k, ln in enumerate(lines) if k not in taken]


def match_crossing_strokes(lines: list[OpenLine]) -> list[Symbol]:
    """Plus signs, crosses and asterisks drawn as separate straight strokes.

    The strokes of one symbol need not be drawn together: R, for example,
    draws all vertical bars of all '+' markers first and then all horizontal
    bars.  So strokes are matched globally: strokes of the same colour and
    similar length whose midpoints coincide form a group; inside a group the
    strokes are sorted by direction and the symbols are formed from one
    stroke of each direction.  Two directions (perpendicular) make a plus
    (axis aligned) or a cross (diagonal); three or more make an asterisk.
    Coincident symbols (duplicate data points) give several strokes per
    direction and are all reported.  Unmatched strokes (tick marks, legend
    lines, ...) are ignored.

    A stroke may be drawn in two halves (1356058.1356080-007: Excel's '+'
    drawn as four 2.8 pt arms, each pair of halves overlapping at the
    centre): two consecutive strokes (drawing order) of one colour, in line
    with each other (within 2 degrees and 0.05 pt), of lengths within 20%,
    that overlap or touch end to end, together reaching 1.5 times the
    longer or more (a stroke drawn twice over is a duplicate point), are
    one stroke first.  Dashes of a dashed line leave gaps and are not
    joined."""
    lines = _join_stroke_halves(lines)
    stars, lines = _hub_rays(lines)
    segs: list[_Stroke] = []
    for idx, a, b, rgb in lines:
        L = math.hypot(b[0] - a[0], b[1] - a[1])
        if L <= 1e-9:
            continue
        mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
        ang = math.degrees(math.atan2(b[1] - a[1], b[0] - a[0])) % 180.0
        segs.append(_Stroke(idx, a, b, rgb, L, mid, ang))
    if not segs:
        return _join_asterisks(stars) if stars else []
    sets = DisjointSets(len(segs))
    # strokes drawn on top of each other (duplicate points: stacks of 30 in
    # the corpus) join each other; only one of each needs comparing
    first = {}
    reps = []
    for i, s in enumerate(segs):
        key = (s.mid, s.L, s.rgb)
        j = first.get(key)
        if j is None:
            first[key] = i
            reps.append(i)
        else:
            sets.union(j, i)
    # strokes join only when their lengths are within 20% of each other and
    # their midpoints closer than 0.15 of the shorter one: file the
    # midpoints by length class (factors of 1.2), each class in a grid of
    # cells 0.15 times its longest stroke, and look only in the neighbouring
    # classes - a few cells per stroke, whatever the mix of lengths (curves
    # drawn as thousands of 0.01 pt strokes beside 300 pt axes once made a
    # single grid scan 10^8 cells per long stroke)
    step = math.log(_CROSS_CLASS)
    # (a list by stroke number, not a dict: 61676858-107's 1.5 million strokes)
    klass = [0] * len(segs)
    for i in reps:
        klass[i] = math.floor(math.log(max(segs[i].L, 1e-9)) / step)
    grids = {}
    for i in reps:
        k = klass[i]
        cell = _CROSS_MID * _CROSS_CLASS ** (k + 1)
        m = segs[i].mid
        grids.setdefault(k, (cell, {}))[1].setdefault(
            (int(m[0] // cell), int(m[1] // cell)), []).append(i)
    for i in reps:
        s = segs[i]
        mx, my = s.mid
        r = _CROSS_MID * s.L                       # >= the reach of any pair with s
        for k in range(klass[i] - 2, klass[i] + _CROSS_CLASSES):
            got = grids.get(k)
            if got is None:
                continue
            cell, grid = got
            for gx in range(int((mx - r) // cell), int((mx + r) // cell) + 1):
                for gy in range(int((my - r) // cell), int((my + r) // cell) + 1):
                    for j in grid.get((gx, gy), ()):
                        if j <= i:
                            continue
                        t = segs[j]
                        if (t.rgb == s.rgb and abs(t.L / s.L - 1) < _CROSS_LENGTH and
                                math.hypot(t.mid[0] - mx, t.mid[1] - my)
                                < _CROSS_MID * min(s.L, t.L)):
                            sets.union(i, j)
    out: list[Symbol] = []
    for g in ([segs[i] for i in members] for members in sets.groups()):
        if len(g) < 2:
            continue
        # bucket by direction (within 10 degrees, wrapping at 180)
        buckets = []
        for s in sorted(g, key=lambda s: s.idx):
            for bk in buckets:
                d = abs(bk[0].ang - s.ang)
                if min(d, 180 - d) < _DIRECTION_DEG:
                    bk.append(s)
                    break
            else:
                buckets.append([s])
        if len(buckets) < 2:
            continue
        if len(buckets) == 2:
            d = abs(buckets[0][0].ang - buckets[1][0].ang)
            if min(d, 180 - d) < _PERPENDICULAR_DEG:
                continue
            aligned = all(axis_aligned(bk[0].a, bk[0].b) for bk in buckets)
            shape = "plus" if aligned else "cross"
        elif len(buckets) == 3 and (diag := _cross_under_bar(buckets)) is not None:
            # (a cross with a level or upright stroke through it is no
            # asterisk - an asterisk's rays are spread evenly - but a cross
            # marker on an error bar without caps, the bar's line as long
            # as its arms: pdf-stress seed 8, b1c4a25d78bc, e252287f85cb)
            buckets, shape = diag, "cross"
        else:
            shape = "asterisk"
        for k in range(min(len(bk) for bk in buckets)):
            parts = [bk[k] for bk in buckets]
            pts = [p for s in parts for p in (s.a, s.b)]
            x0, y0, x1, y1 = bbox_of(pts)
            out.append({"shape": shape, "cx": (x0 + x1) / 2, "cy": (y0 + y1) / 2,
                        "size": max(x1 - x0, y1 - y0), "filled": False,
                        "rgb": parts[0].rgb, "idx": min(s.idx for s in parts),
                        "last": max(s.idx for s in parts)})
    return _join_asterisks(stars + out)


def _cross_under_bar(buckets: list[list[_Stroke]]) -> list[list[_Stroke]] | None:
    """Of strokes in three directions, the two diagonal ones when they are
    perpendicular and the third is level or upright: a cross with a bar
    through it.  None otherwise."""
    straight = [bk for bk in buckets if axis_aligned(bk[0].a, bk[0].b)]
    diag = [bk for bk in buckets if not axis_aligned(bk[0].a, bk[0].b)]
    if len(straight) != 1 or len(diag) != 2:
        return None
    d = abs(diag[0][0].ang - diag[1][0].ang)
    return diag if abs(min(d, 180 - d) - 90) < _PERPENDICULAR_DEG else None


_ASTERISK_CELL = 0.5     # asterisk parts filed by centre in cells of 0.5 pt (0.1 missed UCL_PhD_LusineTarkhanyan_2015-162's parts 0.28 pt apart)
_ASTERISK_CENTRE = 0.1   # a plus and a cross centred within 10% of the smaller (UCL_PhD_LusineTarkhanyan_2015-162: SPSS draws the plus's level arm 0.28 pt off its middle, 5.6%)
_ASTERISK_SIZES = 0.5    # of sizes within a factor 2


def _join_asterisks(syms: list[Symbol]) -> list[Symbol]:
    """An asterisk whose diagonal rays are longer than its straight ones
    (or the other way round) comes out of the stroke matching as a plus and
    a cross: the strokes' lengths differ too much to be grouped.  A plus and
    a cross of one colour around the same centre, drawn one right after the
    other, are one asterisk.

    Partners are looked up by drawing order, not by place: thousands of
    markers stacked on one spot (ThomasBockPhD-073) made a search by place
    quadratic."""
    marks = sorted((s["idx"], k) for k, s in enumerate(syms) if s["shape"] in ("plus", "cross"))
    if not marks:
        return syms
    span = max(syms[k]["last"] - syms[k]["idx"] for _, k in marks) + 2
    # (filed by rounded centre as well, each cell in drawing order: one
    # long path among them widened the window of drawing order for all -
    # ESEUR-102's 82 000 pluses each scanned thousands, 8 s)
    cells = collections.defaultdict(list)
    for i, k in marks:
        cells[(round(syms[k]["cx"] / _ASTERISK_CELL), round(syms[k]["cy"] / _ASTERISK_CELL))].append((i, k))
    orders = {c: [i for i, _ in v] for c, v in cells.items()}
    gone = set()
    for k, s in enumerate(syms):
        if k in gone or s["shape"] not in ("plus", "cross"):
            continue
        other = "cross" if s["shape"] == "plus" else "plus"
        kx, ky = round(s["cx"] / _ASTERISK_CELL), round(s["cy"] / _ASTERISK_CELL)
        spot = {(kx + dx, ky + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
        # drawn together: o.idx <= s.last + 2 and o.last >= s.idx - 2
        cands = []
        for c in spot:
            cell = cells.get(c)
            if cell is None:
                continue
            order = orders[c]
            lo = bisect.bisect_left(order, s["idx"] - span)
            hi = bisect.bisect_right(order, s["last"] + 2)
            cands += [j for _, j in cell[lo:hi] if syms[j]["rgb"] == s["rgb"]]
        for j in sorted(set(cands)):
            o = syms[j]
            if j in gone or j == k or o["shape"] != other:
                continue
            tol = _ASTERISK_CENTRE * min(s["size"], o["size"])
            near = abs(o["cx"] - s["cx"]) <= tol and abs(o["cy"] - s["cy"]) <= tol
            # drawn one right after the other (in one path, or in
            # consecutive painting operations)
            together = o["idx"] <= s["last"] + 2 and s["idx"] <= o["last"] + 2
            if near and together and _ASTERISK_SIZES < o["size"] / s["size"] < 2:
                s.update({"shape": "asterisk", "size": max(s["size"], o["size"]),
                          "idx": min(s["idx"], o["idx"]), "last": max(s["last"], o["last"])})
                gone.add(j)
                break
    return [s for k, s in enumerate(syms) if k not in gone]


_SAME_PLACE = 0.02  # markers at one place: within 2% of the bigger
_SAME_SIZE = 0.1    # of one size within 10%


def _same_place(a: Symbol, b: Symbol) -> bool:
    tol = max(_SAME_PLACE * max(a["size"], b["size"], 1e-9), PRODUCER.tolerance_pt)
    return (a["shape"] == b["shape"] and abs(a["idx"] - b["idx"]) <= 2 and
            abs(a["cx"] - b["cx"]) <= tol and abs(a["cy"] - b["cy"]) <= tol and
            abs(a["size"] - b["size"]) <= _SAME_SIZE * max(a["size"], b["size"]))


def _drop_pattern_overlays(syms: list[Symbol]) -> list[Symbol]:
    gone = set()
    for i, a in enumerate(syms):
        if a["rgb"] is None and a["filled"] and (
                (i > 0 and syms[i - 1]["rgb"] is not None and _same_place(a, syms[i - 1])) or
                (i + 1 < len(syms) and syms[i + 1]["rgb"] is not None and _same_place(a, syms[i + 1]))):
            gone.add(i)
    return [s for i, s in enumerate(syms) if i not in gone] if gone else syms


_FILL_OUTLINE_SIZE = 0.15  # a fill and its outline: sizes within 15%


def merge_fill_outline(syms: list[Symbol]) -> list[Symbol]:
    """Many programs (e.g. Excel) draw one marker as a filled shape followed
    immediately by a separate stroke of the same outline, or vice versa.
    Such a pair is one data point: report it once, as a filled symbol.
    Only directly consecutive fill/stroke pairs are merged, so genuinely
    repeated data points (two fills or two outlines) are all kept.
    A fill in a pattern (whose colour is unknown) of the outline drawn just
    before or after it is a texture laid over that marker, not another
    point: it is dropped first (white fill, pattern fill, black outline is
    one marker).  The two sizes may differ by 15% (the fill reaching the
    outer edge of the stroke)."""
    syms = _drop_pattern_overlays(syms)
    out: list[Symbol] = []
    i = 0
    while i < len(syms):
        a = syms[i]
        if i + 1 < len(syms):
            b = syms[i + 1]
            tol = max(_SAME_PLACE * max(a["size"], b["size"], 1e-9), PRODUCER.tolerance_pt)
            if (a["shape"] == b["shape"] and a["filled"] != b["filled"] and
                    b["idx"] - a["idx"] <= 2 and
                    abs(a["cx"] - b["cx"]) <= tol and abs(a["cy"] - b["cy"]) <= tol and
                    abs(a["size"] - b["size"]) <= _FILL_OUTLINE_SIZE * max(a["size"], b["size"])):
                # (sizes within 15%: 1356058.1356080-007's 2.21 pt dots carry
                # a 1.97 pt outline, their centre line, 11% smaller)
                fill = a if a["filled"] else b
                m = fill.copy()
                m["idx"] = min(a["idx"], b["idx"])
                m["outline_rgb"] = (b if a["filled"] else a)["rgb"]
                out.append(m)
                i += 2
                continue
        out.append(a)
        i += 1
    return out


LINE_SHAPES = ("plus", "cross", "asterisk")


def symbol_signature(s: Symbol) -> tuple[str, bool, str]:
    """What makes markers of one series alike: shape, filled, colour."""
    return (s["shape"], s["shape"] in LINE_SHAPES or s["filled"], color_name(s["rgb"])[1])
