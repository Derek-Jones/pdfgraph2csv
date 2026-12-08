"""Marker symbols drawn as vector paths.

find_symbols classifies each closed subpath (classify_subpath: circle,
square, triangle, diamond, polygon) and pairs straight strokes into plus
signs, crosses and asterisks (match_crossing_strokes).  Programs draw
markers in many ways - four or eight Bezier arcs, two half circles, a
20-gon, a fan of triangles, a filled body plus a stroked outline, every
outline written twice - so each way has its own rule here.

The shapes that have a marker's form but are no data points are removed
by the filters (the filters package: filters/drawn.py judges from the
shapes alone, filters/placed.py from where they sit on the page).
"""

from __future__ import annotations

from typing import AbstractSet, Any, Callable, Iterator, NamedTuple, Optional, Sequence, cast

import bisect
import collections
import math

from ..colours import color_name
from ..geometry import (
    axis_aligned,
    bbox_of,
    encloses,
    flatten_subpath,
    median,
    memoized,
    polygon_area,
    rect_area,
    subpath_bbox,
    vertices)
from ..spatial import DisjointSets
from ..model import Box, PartKey, Path, Point, RGB, Subpath, Symbol, resolve_named_tuple

# a straight stroke that may be an arm of a '+', 'x' or '*': (path idx, one end, the other, colour)
OpenLine = tuple[int, Point, Point, Optional[RGB]]   # (Optional: a quoted "RGB | None" here was a string typeguard could not resolve, dyn6)


_TURNED_EQUAL = 0.92  # a turned square: sides and diagonals equal within 8%


def _cardinal_octagon(uniq: list[Point], x0: float, y0: float, x1: float, y1: float) -> bool:
    """Are the eight corners of a regular octagon (radii within 12%) at the
    compass points - one at the middle of each side of its box (within 12%)
    and four between?"""
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    rs = [math.hypot(v[0] - cx, v[1] - cy) for v in uniq]
    r = sum(rs) / len(rs)
    if r <= 0 or any(abs(q - r) > _DIAMOND_TIP_FRAC * r for q in rs):
        return False
    tx, ty = _DIAMOND_TIP_FRAC * (x1 - x0), _DIAMOND_TIP_FRAC * (y1 - y0)
    sides = set()
    for v in uniq:
        if abs(v[1] - cy) < ty and abs(v[0] - x0) < tx:
            sides.add("l")
        elif abs(v[1] - cy) < ty and abs(v[0] - x1) < tx:
            sides.add("r")
        elif abs(v[0] - cx) < tx and abs(v[1] - y0) < ty:
            sides.add("b")
        elif abs(v[0] - cx) < tx and abs(v[1] - y1) < ty:
            sides.add("t")
    return sides == {"l", "r", "t", "b"}


def _round_polygon(uniq: list[Point], x0: float, y0: float, x1: float, y1: float) -> bool:
    """Do the corners all lie on one circle about the box's middle (within
    the diamond tolerance of its radius)?"""
    cx0, cy0 = (x0 + x1) / 2, (y0 + y1) / 2
    rs = [math.hypot(v[0] - cx0, v[1] - cy0) for v in uniq]
    r = sum(rs) / len(rs)
    return r > 0 and all(abs(q - r) <= _DIAMOND_TIP_FRAC * r for q in rs)


_RAYS_MIN = 3          # rays from a hub: three or more,
_RAYS_EVEN = 0.1       # as long as each other within 10%


def _rays_from_hub(sp: Subpath, size: float) -> tuple[str, Point] | None:
    """A subpath of straight rays out from one point and back: every other
    vertex that point (within 1% of the size), the others tips as far from
    it as each other (within 10%), three or more.  Returns ("plus" for
    four level and upright rays, "cross" for four diagonal ones, else
    "asterisk", the hub) or None."""
    verts = vertices(sp)
    if len(verts) > 1 and math.dist(verts[0], verts[-1]) <= _VERTEX_SAME_FRAC * size:
        verts = verts[:-1]
    if len(verts) < 2 * _RAYS_MIN or len(verts) % 2:
        return None
    for start in (0, 1):
        hubs, tips = verts[start::2], verts[1 - start::2]
        hub = hubs[0]
        if all(math.dist(q, hub) <= _VERTEX_SAME_FRAC * size for q in hubs):
            break
    else:
        return None
    rs = [math.dist(q, hub) for q in tips]
    if min(rs) <= 0 or max(rs) > (1 + _RAYS_EVEN) * min(rs):
        return None
    if len(tips) == 4:
        level = all(abs(q[0] - hub[0]) <= _VERTEX_SAME_FRAC * size or abs(q[1] - hub[1]) <= _VERTEX_SAME_FRAC * size
                    for q in tips)
        return ("plus" if level else "cross"), hub
    return "asterisk", hub


_TIE_CORNER_FRAC = 0.05  # a bow tie's corners: within 5% of the box's size of its corners


def _bow_tie(uniq: list[Point], x0: float, y0: float, x1: float, y1: float,
             edges: list[tuple[str, float, float, float] | None]) -> str | None:
    """Four corners of the box joined across it, two sides along it and two
    diagonals crossing at its middle: "bowtie" (the sides upright:
    triangles pointing left and right to the middle), "hourglass" (the
    sides level), or None."""
    t = _TIE_CORNER_FRAC * max(x1 - x0, y1 - y0)
    corners = {(round((v[0] - x0) / max(x1 - x0, 1e-9)), round((v[1] - y0) / max(y1 - y0, 1e-9))) for v in uniq
               if min(abs(v[0] - x0), abs(v[0] - x1)) <= t and min(abs(v[1] - y0), abs(v[1] - y1)) <= t}
    kinds = [e[0] for e in edges if e is not None]
    if len(corners) != 4 or len(kinds) != 2 or kinds[0] != kinds[1]:
        return None
    return "bowtie" if kinds[0] == "v" else "hourglass"


def _turned_square(v: list[Point]) -> bool:
    """Are the four corners v those of a square at any angle: four equal
    sides and equal diagonals (within 8%)?"""
    sides = [math.hypot(v[k][0] - v[k - 1][0], v[k][1] - v[k - 1][1]) for k in range(4)]
    d1 = math.hypot(v[2][0] - v[0][0], v[2][1] - v[0][1])
    d2 = math.hypot(v[3][0] - v[1][0], v[3][1] - v[1][1])
    return min(sides) > _TURNED_EQUAL * max(sides) and min(d1, d2) > _TURNED_EQUAL * max(d1, d2)


_SYMMETRY_TOL = 0.08  # rotational symmetry: corners within 0.08 of the size


def _rotationally_symmetric(verts: list[Point], size: float) -> bool:
    """Regular polygons, stars and filled plus signs map onto themselves
    when turned by 360/k degrees about their centre (k = 2..8); letters
    drawn as outlines ('v', 'A', 'k', ...) do not.  A half turn alone is
    not enough: the letters 'N', 'Z' and 'S' map onto themselves that way
    too (Peruma_PhD-096's outlined category names, each lone 'N' taken for
    a marker).  A marker turned onto itself only by a half turn is a
    regular one squashed by unequal scales, which keeps its mirror line
    across or along the page; those letters have none."""
    cx = sum(v[0] for v in verts) / len(verts)
    cy = sum(v[1] for v in verts) / len(verts)
    tol = _SYMMETRY_TOL * size

    def maps(f: Callable[..., Any]) -> bool:
        return all(min(math.hypot(rx - u, ry - w) for u, w in verts) <= tol
                   for rx, ry in (f(x, y) for x, y in verts))
    for k in (2, 3, 4, 5, 6, 8):
        a = 2 * math.pi / k
        ca, sa = math.cos(a), math.sin(a)
        if maps(lambda x, y: (cx + (x - cx) * ca - (y - cy) * sa, cy + (x - cx) * sa + (y - cy) * ca)):
            if k > 2:
                return True
            if maps(lambda x, y: (2 * cx - x, y)) or maps(lambda x, y: (x, 2 * cy - y)):
                return True
    return False


def _edges(poly: Sequence[Point]) -> Iterator[tuple[Point, Point]]:
    """A polygon's edges, the closing one first (no rotated copy)."""
    if poly:
        a = poly[-1]
        for b in poly:
            yield a, b
            a = b


def elongation(poly: Sequence[Point]) -> float:
    """sqrt(largest / smallest principal second moment of area) of a polygon:
    1 for discs, squares and regular shapes; large for thin strokes."""
    A = cx = cy = 0.0
    for (x0, y0), (x1, y1) in _edges(poly):
        c = x0 * y1 - x1 * y0
        A += c
        cx += (x0 + x1) * c
        cy += (y0 + y1) * c
    if abs(A) < 1e-12:
        return float("inf")
    A /= 2.0
    cx /= 6.0 * A
    cy /= 6.0 * A
    sxx = syy = sxy = 0.0
    for (ax, ay), (bx, by) in _edges(poly):
        x0, x1, y0, y1 = ax - cx, bx - cx, ay - cy, by - cy
        c = x0 * y1 - x1 * y0
        sxx += (y0 * y0 + y0 * y1 + y1 * y1) * c
        syy += (x0 * x0 + x0 * x1 + x1 * x1) * c
        sxy += (x0 * y1 + 2 * x0 * y0 + 2 * x1 * y1 + x1 * y0) * c
    sxx, syy, sxy = abs(sxx) / 12.0, abs(syy) / 12.0, abs(sxy) / 24.0
    tr, det = sxx + syy, sxx * syy - sxy * sxy
    disc = math.sqrt(max(tr * tr / 4 - det, 0.0))
    lo, hi = tr / 2 - disc, tr / 2 + disc
    return math.sqrt(hi / lo) if lo > 1e-15 else float("inf")


def classify_subpath(sp: Subpath) -> Symbol | None:
    """Classify one closed subpath as a marker shape.  Returns None or a
    dict with 'shape' (circle, square, rectangle, triangle, diamond or
    polygon), centre 'cx', 'cy', 'size' (larger side of its box) and
    'ring' when it is the outline ring of an open circle.  (Crosses and
    plus signs are open strokes: see match_crossing_strokes.)"""
    c = memoized("cls", sp, _classify_packed)
    return cast(Symbol, dict(zip(c[0], c[1:]))) if c is not None else None     # (a new dict: callers add to it)


def subpath_shape(sp: Subpath) -> str | None:
    """classify_subpath's shape alone ("circle", "diamond", ...), or None
    for no marker shape: read from the kept result, no dict made (most
    callers ask only this - over 4 million calls on the slowest test
    files)."""
    c = memoized("cls", sp, _classify_packed)
    if c is None:
        return None
    shape: str = c[1 + c[0].index("shape")]
    return shape


def is_marker_subpath(sp: Subpath) -> bool:
    """Whether classify_subpath finds a marker shape (no dict made)."""
    return memoized("cls", sp, _classify_packed) is not None


_KEYSETS: dict[tuple, tuple] = {}


def _classify_packed(sp: Subpath) -> tuple | None:
    """_classify_subpath's dict kept as (keys, value, ...), the keys shared:
    100 bytes on the subpath, not a dict of 270 (1-s2.0-S1383762124002030's
    page 9: 470 000 circles, 80 MB of kept dicts)."""
    c = _classify_subpath(sp)
    if c is None:
        return None
    keys = tuple(c)
    return (_KEYSETS.setdefault(keys, keys),) + tuple(c.values())


def as_closed(sp: Subpath) -> Subpath:
    """A filled subpath is closed implicitly: the subpath marked closed (the
    subpath itself when it is, so that its cached results serve; else a
    copy)."""
    if sp.closed:
        return sp
    # (results cached on the subpath, its memos, are not the copy's)
    return Subpath(sp.start, sp.segs, True)


_CLOSED_FRAC = 0.02       # a subpath ending within 2% of its size of its start is closed
_FLAT_STEPS = 12          # Bezier curves flattened in 12 steps
_SQUARE_ASPECT = 0.85     # square (or round) shapes: aspect over 0.85
_CIRCLE_ARCS = 3          # a circle: 3 Bezier arcs or more, at most 1 line
_SQUASHED_ASPECT = 0.7    # a circle squashed up to 0.7 (unequal x and y scales)
_ROUND_RECT_ARCS = 6      # a rounded shape: 6 arcs or more
_ROUND_RECT_LINES = 3     # and at most 3 lines
_CIRCLE_FIT = 0.06        # points on a circle within 6% of its radius
_RING_INNER_FRAC = 0.9    # a ring's inner radii are under 0.9 of the outer
_RING_EVEN = 0.1          # inner radii alike within 10% of the outer
_RING_OUTER = 0.95        # outer radii over 95% of the largest
_RING_MIN_INNER = 0.3     # the inner over 30% of it
_VERTEX_SAME_FRAC = 0.01  # vertices within 1% of the size are one
_VERTEX_TIDY_FRAC = 0.05  # (failing a shape, within 5%)
_VERTEX_TIDY_MAX = 8      # (for 8 vertices or fewer, box aspect 0.8 or more,
_VERTEX_TIDY_FILL = 0.4   # what is left covering 40% of the box)
_EQUILATERAL_LO = 0.8     # an equilateral triangle: box aspect 0.8 to 0.93
_EQUILATERAL_HI = 0.93    # (sqrt(3)/2 is 0.866)
_RECT_ASPECT = 0.5        # a rectangle (or diamond) has aspect 0.5 or more
_DIAMOND_TIP_FRAC = 0.12  # a diamond's tips within 12% of the box's middle lines
_ROUND_POLYGON = 13       # a polygon of 13 corners or more, about round, is a circle
_OCTAGON = 8              # (or 8 corners, one at each compass point: _cardinal_octagon)
_DOT_MAX_PT = 1.0         # a polygon under 1 pt of 8 corners or more, about round, is a dot
_DOT_CORNERS = 8
_DOT_ROUGH_LO = 0.06      # its radii spread over 6% of their mean (rounded corners:
_DOT_ROUGH_HI = 0.3       # a true polygon that small is a decimal point) but under 30%
_SYMMETRIC_MIN = 5        # a symmetric polygon (star, hexagon): 5 to 24 corners
_SYMMETRIC_MAX = 24       # (the most corners: a six-armed asterisk drawn as one thick outline has 18 -
                          # the user's powerpoint-libreoffice-sigdigits, its duplicate series)
_ELONGATED = 1.8          # polygons more elongated than 1.8 are no markers
_THIN_ELONGATED = 2.2     # thin diamonds than 2.2


def _radius_spread(uniq: list[Point], x0: float, y0: float, x1: float, y1: float) -> float:
    """How far a polygon's corners stray from one circle: the spread of
    their distances from its box's middle, over their mean."""
    cx, cy = (x0 + x1) / 2, (y0 + y1) / 2
    rs = [math.hypot(v[0] - cx, v[1] - cy) for v in uniq]
    r = sum(rs) / len(rs)
    return (max(rs) - min(rs)) / r if r > 0 else 0.0


def _classify_subpath(sp: Subpath) -> Symbol | None:
    pts = [sp.start]
    curves = lines = 0
    for seg in sp.segs:
        pts.extend(seg[1:])
        if seg[0] == "c":
            curves += 1
        else:
            lines += 1
    end = pts[-1]
    x0, y0, x1, y1 = bbox_of(pts)
    w, h = x1 - x0, y1 - y0
    size = max(w, h)
    if size <= 1e-9:
        return None
    closed = sp.closed or math.hypot(end[0] - pts[0][0], end[1] - pts[0][1]) < _CLOSED_FRAC * size
    if not closed or min(w, h) <= 1e-9:
        return None
    aspect = min(w, h) / max(w, h)
    shape = None
    ring = False
    turned = None
    centre = ((x0 + x1) / 2, (y0 + y1) / 2)      # the middle of the box
    if curves == 2 and lines <= 1:
        # a circle of two half-circle arcs (GraphPad Prism): their control
        # points stand 4/3 of the radius off the diameter, so the box and
        # the roundness are measured on the curve itself
        flat = flatten_subpath(sp, steps=_FLAT_STEPS)
        fx0, fy0, fx1, fy1 = bbox_of(flat)
        fw, fh = fx1 - fx0, fy1 - fy0
        if min(fw, fh) > _SQUARE_ASPECT * max(fw, fh) > 1e-9:
            cx0, cy0, r = (fx0 + fx1) / 2, (fy0 + fy1) / 2, max(fw, fh) / 2
            if all(abs(math.hypot(q[0] - cx0, q[1] - cy0) - r) < _CIRCLE_FIT * r for q in flat):
                shape, centre, size = "circle", (cx0, cy0), max(fw, fh)
    elif curves >= _CIRCLE_ARCS and lines <= 1:        # a circle: 4, 8, ... Bezier arcs
        # (squashed up to 0.7: a figure placed with unequal x and y scales
        # turns its circles into ellipses)
        shape = "circle" if aspect > _SQUASHED_ASPECT else None
    elif curves >= _ROUND_RECT_ARCS and lines <= _ROUND_RECT_LINES and aspect > _SQUARE_ASPECT:
        # an outline ring drawn as one contour: outer circle, a short line
        # inwards, inner circle back (an open circle with its stroke
        # converted to a filled shape)
        cx0, cy0 = (x0 + x1) / 2, (y0 + y1) / 2
        r_out = size / 2
        rs = [math.hypot(q[0] - cx0, q[1] - cy0) for s in sp.segs if s[0] == "c" for q in (s[3],)]
        inner = [r for r in rs if r < _RING_INNER_FRAC * r_out]
        outer = [r for r in rs if r >= _RING_INNER_FRAC * r_out]
        if inner and outer and max(inner) - min(inner) < _RING_EVEN * r_out and \
                min(outer) > _RING_OUTER * r_out and min(inner) > _RING_MIN_INNER * r_out:
            shape, ring = "circle", True
    elif curves == 0 and (hub := _rays_from_hub(sp, size)) is not None:
        # rays out from the middle and back, one subpath: matplotlib's
        # asterisk marker (6, 2, 0) - the user's matplotlib-pdf-styles pages
        # 1 to 9 - drawn "tip, middle, tip, middle ..."
        shape, centre = hub
    elif curves == 0:                       # a polygon: count its corners
        # (vertices within 1% of the size are one; failing a shape, within
        # 5%: SensitizationDegenChanges-010's triangles each repeat a corner
        # 0.05 pt off and turn back 0.1 pt at the apex - seven corners)
        n = 0
        for vtol in (_VERTEX_SAME_FRAC, _VERTEX_TIDY_FRAC):
            if shape is not None or (vtol != _VERTEX_SAME_FRAC and (n > _VERTEX_TIDY_MAX or aspect < _EQUILATERAL_LO)):
                break           # (compact shapes only: not the slivers and specks of
                                # LogicProbPragSyllogistic_Reasoning-013's traced bitmap)
            verts = vertices(sp)
            uniq = []
            for v in verts:
                if not uniq or math.hypot(v[0] - uniq[-1][0], v[1] - uniq[-1][1]) > vtol * size:
                    uniq.append(v)
            if len(uniq) > 1 and math.hypot(uniq[-1][0] - uniq[0][0], uniq[-1][1] - uniq[0][1]) <= vtol * size:
                uniq.pop()
            n = len(uniq)
            if vtol != _VERTEX_SAME_FRAC and abs(polygon_area(uniq)) < _VERTEX_TIDY_FILL * w * h:
                break           # (what is left must fill its box as a marker does)
            if n == 3:
                shape = "triangle"
                # an equilateral triangle (box aspect sqrt(3)/2) is centred on its
                # centroid, as R draws it (pch 2, 6, 17, 24, 25: apex r above
                # the point, base r/2 below); a triangle filling a square box,
                # as matplotlib draws it, on the middle of the box
                if _EQUILATERAL_LO < aspect < _EQUILATERAL_HI:
                    centre = (sum(v[0] for v in uniq) / 3, sum(v[1] for v in uniq) / 3)
            elif n == 4:
                edges = [axis_aligned(uniq[k], uniq[(k + 1) % 4]) for k in range(4)]
                tie = _bow_tie(uniq, x0, y0, x1, y1, edges)
                if tie is not None and aspect > _SQUARE_ASPECT:
                    # (LibreOffice's "bow tie" and "hourglass" symbols: the
                    # user's libreoffice-calc-sigdigits, its near-duplicate
                    # series - two triangles meeting at the point)
                    shape = tie
                elif all(edges):
                    # oblong boxes are only ever used as legend keys (colour swatches)
                    shape = "square" if aspect > _SQUARE_ASPECT else ("rectangle" if aspect >= _RECT_ASPECT else None)
                elif aspect >= _RECT_ASPECT:
                    # a diamond has one corner at the middle of each side of its
                    # bounding box: left, right (at mid height), top, bottom (mid
                    # width); one in a box of aspect 0.5-0.85 is a thin diamond
                    # (matplotlib's 'd').  The corners may be off the middle by
                    # up to 12% of the box: some programs (seen with Excel via
                    # Distiller) put them on a grid of about a fifth of the
                    # marker's size
                    xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
                    tx, ty = _DIAMOND_TIP_FRAC * (x1 - x0), _DIAMOND_TIP_FRAC * (y1 - y0)
                    sides = set()
                    for v in uniq:
                        if abs(v[1] - ym) < ty and abs(v[0] - x0) < tx:
                            sides.add("l")
                        elif abs(v[1] - ym) < ty and abs(v[0] - x1) < tx:
                            sides.add("r")
                        elif abs(v[0] - xm) < tx and abs(v[1] - y0) < ty:
                            sides.add("b")
                        elif abs(v[0] - xm) < tx and abs(v[1] - y1) < ty:
                            sides.add("t")
                    if sides == {"l", "r", "t", "b"}:
                        shape = "diamond" if aspect > _SQUARE_ASPECT else "thin-diamond"
                    elif _turned_square(uniq):
                        # a square turned by some other angle (the nodes of
                        # 2204.07073-010's network drawings, each network
                        # turned its own way): its edge is its size
                        shape = "square"
                        side = sum(math.hypot(uniq[k][0] - uniq[k - 1][0], uniq[k][1] - uniq[k - 1][1])
                                   for k in range(4)) / 4
                        turned = side
            elif n >= _ROUND_POLYGON and aspect > _SQUARE_ASPECT and _round_polygon(uniq, x0, y0, x1, y1):
                # a circle drawn as a polygon of many short sides (a 20-gon)
                # (one that is not round goes on to the tests below: the
                # user's powerpoint-libreoffice-sigdigits draws an asterisk
                # as one outline of 18 corners)
                shape = "circle"
            elif size <= _DOT_MAX_PT and n >= _DOT_CORNERS and aspect > _SQUARE_ASPECT and \
                    _DOT_ROUGH_LO <= _radius_spread(uniq, x0, y0, x1, y1) <= _DOT_ROUGH_HI:
                # a dot too small for its corners to be placed truly: a circle
                # of 8 or more sides under 1 pt, its corners on a 0.05 pt grid
                # (2308.16729-015's ggplot outliers, 0.35 pt, read only where
                # the rounding happened to leave them symmetric - and then as
                # polygons, their outlines apart from their fills); a true
                # one, its corners exact, is left be (2355585.2355594-006's
                # outlined decimal points, 0.52 pt 9-gons)
                shape = "circle"
            elif n == _OCTAGON and aspect > _SQUARE_ASPECT and _cardinal_octagon(uniq, x0, y0, x1, y1):
                # a circle drawn with eight points, one at each compass point
                # (Memory_systems_cacheDRAMdisk-062's "Phy. Gate Length" dots);
                # matplotlib's octagon marker has flat sides there
                shape = "circle"
            elif _SYMMETRIC_MIN <= n <= _SYMMETRIC_MAX and aspect > _SQUASHED_ASPECT and _rotationally_symmetric(uniq, size):
                shape = "polygon"
                # the centre of symmetry (for a pentagon or a star it is not the
                # middle of the box)
                centre = (sum(v[0] for v in uniq) / n, sum(v[1] for v in uniq) / n)
    if shape is None:
        return None
    # markers are compact; a short diagonal stroke (e.g. the dash of a dashed
    # line converted to an outline) has a square-ish bounding box but is long
    # and thin
    if (shape in ("polygon", "triangle", "diamond") and elongation(flatten_subpath(sp)) > _ELONGATED) or \
            (shape == "thin-diamond" and elongation(flatten_subpath(sp)) > _THIN_ELONGATED):
        return None
    out: Symbol = {"shape": shape, "cx": centre[0], "cy": centre[1], "size": size, "w": w, "h": h}
    if turned is not None:
        out["w"] = out["h"] = turned
        out["turned"] = True
    if shape == "circle" and size != max(w, h):      # measured on the curve
        out["w"] = out["h"] = size
    if ring:
        out["ring"] = True
    return out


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
                if p.stroke and not sp.closed and len(sp.segs) == 1 and sp.segs[0][0] == "l":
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
            elif (p.stroke and not sp.closed and len(sp.segs) == 1
                  and sp.segs[0][0] == "l"):
                open_lines.append((p.idx, sp.start, sp.segs[0][1], p.stroke_rgb))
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
                cross: Callable[[Point], float] = lambda q: abs((q[0] - a[0]) * uy - (q[1] - a[1]) * ux)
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
_HUB_RAY_EVEN = 0.1      # their lengths within 10% of each other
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
        if len(ks) < _RAYS_MIN:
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
            tol = _VERTEX_SAME_FRAC * 2 * max(lens)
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


_ASTERISK_CELL = 0.1     # asterisk parts filed by centre to 0.1 pt
_ASTERISK_CENTRE = 0.05  # a plus and a cross centred within 5% of the smaller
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
        cells[(round(syms[k]["cx"], 1), round(syms[k]["cy"], 1))].append((i, k))
    orders = {c: [i for i, _ in v] for c, v in cells.items()}
    gone = set()
    for k, s in enumerate(syms):
        if k in gone or s["shape"] not in ("plus", "cross"):
            continue
        other = "cross" if s["shape"] == "plus" else "plus"
        spot = {(round(s["cx"] + dx, 1), round(s["cy"] + dy, 1))
                for dx in (-_ASTERISK_CELL, 0.0, _ASTERISK_CELL) for dy in (-_ASTERISK_CELL, 0.0, _ASTERISK_CELL)}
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
    tol = _SAME_PLACE * max(a["size"], b["size"], 1e-9)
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
            tol = _SAME_PLACE * max(a["size"], b["size"], 1e-9)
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
