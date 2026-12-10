"""The shape of a subpath: circle, square, triangle, diamond, polygon,
plus, cross, asterisk ... (classify_subpath), and its memoised short forms
(subpath_shape, is_marker_subpath); discs drawn as fans of thin triangles
redrawn as one circle (strip_discs_as_paths, a normaliser).

A layer below everything that reads the drawing: the text reader tells
glyphs from markers by it, the style guess counts the markers, the marker
finder (marks.symbols) builds symbols from it.  Moved here from
marks/symbols.py (2026-12-08); the thresholds' old names still work
(thresholds.MOVED).
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from typing import Any, Callable, cast

from .geometry import (
    axis_aligned,
    bbox_of,
    flatten_subpath,
    is_polygon,
    memoized,
    polygon_area,
    union_box,
    vertices,
)
from .model import Box, Path, Point, Seg, Segs, Subpath, Symbol
from .spatial import PointGrid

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
        if maps(lambda x, y, ca=ca, sa=sa: (cx + (x - cx) * ca - (y - cy) * sa, cy + (x - cx) * sa + (y - cy) * ca)):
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


_STRIP_PIECE_MIN_CORNERS = 3  # a strip piece has 3 to 5 corners
_STRIP_PIECE_MAX_CORNERS = 5  # (the most corners of a strip piece)
_STRIP_PIECE_MAX_PT = 8       # and is at most 8 pt
_STRIP_PIECES_MIN = 6         # a disc is a run of 6 or more pieces
_DISC_ROUND = 0.7             # about round: its sides 0.7 of each other or more
_DISC_AREA_MIN = 0.6          # its area 0.6 to 0.92 of its box (a disc fills pi/4)
_DISC_AREA_MAX = 0.92         # (a square of two triangles fills its box)


_DISC_POLYGON = 24             # a strip disc is redrawn as a 24-gon
_DISC_KEYS = ("shape", "cx", "cy", "size")   # (its classify_subpath memo: _classify_packed)


def strip_discs_as_paths(paths: list[Path]) -> list[Path]:
    """Discs filled as a fan of thin triangles (a 20-gon cut into vertical
    strips, seen in a probability textbook's plots): a run of small filled
    triangles of one colour, painted one after another and touching, whose
    box is about square and whose area is about that of the disc in it
    (pi/4 of the box; a square of two triangles fills its box) is one filled
    circle.  Returns the paths with each such run replaced by one path: a
    filled polygon round the disc, in the first piece's place, its
    classification (a circle, the run's box's centre and larger side) set
    on it, and "rebuilt": "strip disc" (no glyph: outlined_text passes it
    by).  The pieces are gone from the drawing, for every later step."""
    discs = _strip_disc_runs(paths)
    if not discs:
        return paths
    first_of: dict[int, Path] = {}
    gone = set()
    for run, (cx, cy, size, w, h) in discs:
        first: Path = run[0][0]
        pts = [(cx + 0.5 * w * math.cos(2 * math.pi * k / _DISC_POLYGON),
                cy + 0.5 * h * math.sin(2 * math.pi * k / _DISC_POLYGON)) for k in range(_DISC_POLYGON)]
        segs: list[Seg] = [("l", q) for q in pts[1:]]
        segs.append(("l", pts[0]))
        sp = Subpath(pts[0], Segs(segs), True)
        sp._cls = (_DISC_KEYS, "circle", cx, cy, size)
        disc = first.replace(subpaths=[sp], fill=True, stroke=False, rebuilt="strip disc")
        first_of[first.idx] = disc
        gone.update(p.idx for p, _, _ in run)
    return [first_of.get(p.idx, p) for p in paths if p.idx not in gone or p.idx in first_of]


def _strip_disc_runs(paths: list[Path]) -> list[tuple[list[tuple[Path, list[Point], Box]], tuple[float, float, float, float, float]]]:
    """[(run of (path, vertices, box), (cx, cy, size, width, height))] of
    the strip discs (strip_discs_as_paths)."""
    runs, cur = [], []
    box: Any = None                    # (the run's union so far)
    for p in paths:
        piece = None
        if p.fill and not p.stroke and len(p.subpaths) == 1:
            sp = p.subpaths[0]
            if is_polygon(sp):
                v = vertices(sp)
                b = bbox_of(v)
                if _STRIP_PIECE_MIN_CORNERS <= len(v) <= _STRIP_PIECE_MAX_CORNERS and max(b[2] - b[0], b[3] - b[1]) <= _STRIP_PIECE_MAX_PT:
                    piece = (p, v, b)
        if piece and cur and cur[-1][0].idx == piece[0].idx - 1 and \
                cur[-1][0].fill_rgb == piece[0].fill_rgb and _touch(box, piece[2]):
            cur.append(piece)
            pb = piece[2]
            box = (min(box[0], pb[0]), min(box[1], pb[1]), max(box[2], pb[2]), max(box[3], pb[3]))
            if _is_cap_box(piece[2]) and not all(_is_cap_box(b) for _, _, b in cur):
                # a flat end piece after the disc's body closes it: the
                # next disc, touching or overlapping it, starts afresh
                # (prob-book-171's 2 000 dots, crowded, began and ended
                # with a sliver of no width)
                if len(cur) >= _STRIP_PIECES_MIN:
                    runs.append(cur)
                cur, box = [], None
            continue
        if len(cur) >= _STRIP_PIECES_MIN:
            runs.append(cur)
        cur = [piece] if piece else []
        box = piece[2] if piece else None
    if len(cur) >= _STRIP_PIECES_MIN:
        runs.append(cur)
    discs = []
    for run in runs:
        x0, y0, x1, y1 = union_box(b for _, _, b in run)
        w, h = x1 - x0, y1 - y0
        # (about round: prob-book-171's dots are 3.3 x 4.4 pt, their page
        # printed to PDF at unequal scales)
        if min(w, h) <= 0 or min(w, h) < _DISC_ROUND * max(w, h):
            continue
        area = sum(abs(polygon_area(v)) for _, v, _ in run)
        if not _DISC_AREA_MIN * w * h <= area <= _DISC_AREA_MAX * w * h:
            continue
        discs.append((run, ((x0 + x1) / 2, (y0 + y1) / 2, max(w, h), w, h)))
    return discs


_ROW_WIDTH_PT = 0.1        # a pixel row: a stroke 0.1 pt wide or thinner
_ROW_PIECE_MAX_PT = 8      # of one segment, its box at most 8 pt
_ROW_STEP_LO = 0.3         # rows of a block: each the next pixel down, 0.3 to 3 line widths below
_ROW_STEP_HI = 3.0
_ROW_ROWS_MIN = 6          # a disc of rows: 6 rows or more
_HALF_LO = 0.35            # half a disc: 0.35 to 0.65 as tall as wide
_HALF_HI = 0.65
_HALF_SAME = 0.3           # two halves of one disc: centres within 0.3 of its width


def pixel_discs_as_paths(paths: list[Path]) -> list[Path]:
    """Discs painted as rows of pixels (2021-GPCE_Gabriela-010: each round
    marker of a figure traced from a bitmap is 19 horizontal strokes 0.04
    pt wide, one per pixel row from the top down, then its outline in
    single-pixel steps - some 60 paths a marker): a block of six or more
    consecutive one-segment horizontal strokes of one colour, each no
    wider than 0.1 pt, each the next row down (0.3 to 3 line widths
    below the last), whose box is about square and whose rows fill about
    the area of the disc in it (strip discs' limits), is one filled
    circle.  The tiny strokes after it up to the next block, within its
    box (grown by two rows), are its outline and go too.  Returns the
    paths with each such marker replaced by one path, as
    strip_discs_as_paths does."""
    marks = _pixel_disc_runs(paths)
    if not marks:
        return paths
    first_of: dict[int, Path] = {}
    gone: set[int] = set()
    for run, (cx, cy, size, w, h) in marks:
        first = run[0]
        pts = [(cx + 0.5 * w * math.cos(2 * math.pi * k / _DISC_POLYGON),
                cy + 0.5 * h * math.sin(2 * math.pi * k / _DISC_POLYGON)) for k in range(_DISC_POLYGON)]
        segs: list[Seg] = [("l", q) for q in pts[1:]]
        segs.append(("l", pts[0]))
        sp = Subpath(pts[0], Segs(segs), True)
        sp._cls = (_DISC_KEYS, "circle", cx, cy, size)
        disc = first.replace(subpaths=[sp], fill=True, stroke=False, fill_rgb=first.stroke_rgb,
                             rebuilt="pixel disc")
        first_of[first.idx] = disc
        gone.update(p.idx for p in run)
    return [first_of.get(p.idx, p) for p in paths if p.idx not in gone or p.idx in first_of]


def _pixel_piece(p: Path) -> Box | None:
    """The box of a pixel stroke (pixel_discs_as_paths), or None."""
    if not p.stroke or p.fill or len(p.subpaths) != 1 or _line_width(p) > _ROW_WIDTH_PT:
        return None
    sp = p.subpaths[0]
    if len(sp.segs) != 1 or sp.segs.has_curves():
        return None
    b = bbox_of([sp.start, sp.segs[0][-1]])
    return b if max(b[2] - b[0], b[3] - b[1]) <= _ROW_PIECE_MAX_PT else None


def _line_width(p: Path) -> float:
    """A stroke's line width (pt; 1 when not known)."""
    w = p.style[0] if p.style is not None else None
    return float(w) if isinstance(w, (int, float)) else 1.0


def _pixel_disc_runs(paths: list[Path]) -> list[tuple[list[Path], tuple[float, float, float, float, float]]]:
    """[(paths of a marker, (cx, cy, size, width, height))] of the discs
    painted as pixel rows (pixel_discs_as_paths)."""
    out: list[tuple[list[Path], tuple[float, float, float, float, float]]] = []
    halves: set[int] = set()
    n = len(paths)
    i = 0
    while i < n:
        b = _pixel_piece(paths[i])
        if b is None or b[3] - b[1] > 1e-6:
            i += 1
            continue
        # a block of rows, each the next one down
        rgb, wd = paths[i].stroke_rgb, _line_width(paths[i])
        rows = [(paths[i], b)]
        j = i + 1
        while j < n:
            q = paths[j]
            bq = _pixel_piece(q)
            if bq is None or q.stroke_rgb != rgb or q.idx != rows[-1][0].idx + 1 or bq[3] - bq[1] > 1e-6:
                break
            dy = rows[-1][1][1] - bq[1]
            pb = rows[-1][1]
            if not _ROW_STEP_LO * wd <= dy <= _ROW_STEP_HI * max(wd, 1e-3) or bq[0] > pb[2] or pb[0] > bq[2]:
                break                   # (not the next row down, or not under the last one)
            rows.append((q, bq))
            j += 1
        if len(rows) < _ROW_ROWS_MIN:
            i = max(i + 1, j)
            continue
        x0, y0, x1, y1 = union_box(bb for _, bb in rows)
        w, h = x1 - x0, y1 - y0
        step = h / (len(rows) - 1)
        area = sum(bb[2] - bb[0] for _, bb in rows) * step
        h += step                       # (each row stands for a pixel row)
        cy = (y0 + y1) / 2
        if min(w, h) <= 0 or not _DISC_AREA_MIN * w * h <= area <= _DISC_AREA_MAX * w * h:
            i = j
            continue
        if min(w, h) < _DISC_ROUND * max(w, h):
            # half a disc, the rest under the next marker (markers along a
            # flat line, 0.8 pt apart and 0.83 pt wide): its widest row,
            # at one end, is the disc's middle
            widths = [bb[2] - bb[0] for _, bb in rows]
            top = widths[0] >= max(widths) - 2 * step
            bottom = widths[-1] >= max(widths) - 2 * step
            if not (_HALF_LO * w <= h <= _HALF_HI * w) or top == bottom:
                i = j
                continue
            cy = rows[0][1][1] if top else rows[-1][1][1]
            h = w
            halves.add(len(out))
        # its outline: the tiny strokes of its colour after it, inside its box
        run = [p for p, _ in rows]
        grow = 2 * step
        while j < n:
            q = paths[j]
            bq = _pixel_piece(q)
            if bq is None or q.stroke_rgb != rgb or q.idx != run[-1].idx + 1 or \
                    not (x0 - grow <= bq[0] and bq[2] <= x1 + grow and y0 - grow <= bq[1] and bq[3] <= y1 + grow):
                break
            # (the next marker's first row: a block starting)
            if bq[3] - bq[1] <= 1e-6 and bq[2] - bq[0] > 0 and j + 1 < n and \
                    (nb := _pixel_piece(paths[j + 1])) is not None and nb[3] - nb[1] <= 1e-6 and \
                    _ROW_STEP_LO * wd <= bq[1] - nb[1] <= _ROW_STEP_HI * max(wd, 1e-3):
                break
            run.append(q)
            j += 1
        out.append((run, ((x0 + x1) / 2, cy, max(w, h), w, h)))
        i = j
    if not halves:
        return out
    # (half a disc on another disc's place - two halves of one marker, or
    # the part left showing of a copy drawn under it: 2021-GPCE_Gabriela-
    # 010's NOTLB series - is part of that marker)
    grid: PointGrid[int] = PointGrid(1.0)
    for k, (_run, c) in enumerate(out):
        grid.add(k, c[0], c[1])
    joined: dict[int, int] = {}
    for k in sorted(halves):
        _run, (cx, cy, size, _w, _h) = out[k]
        rgb = out[k][0][0].stroke_rgb
        for o in sorted(grid.near(cx, cy)):
            if o != k and joined.get(o) != k and o not in joined and out[o][0][0].stroke_rgb == rgb and \
                    abs(out[o][1][0] - cx) <= _HALF_SAME * size and abs(out[o][1][1] - cy) <= _HALF_SAME * size:
                joined[k] = o
                break
    for k, o in joined.items():
        out[o][0].extend(out[k][0])
    return [x for k, x in enumerate(out) if k not in joined]


def _is_cap_box(b: Box, tol: float = 0.01) -> bool:
    """A piece of no width or no height (its box `b`): a strip disc's end."""
    return b[2] - b[0] <= tol or b[3] - b[1] <= tol


def _touch(a: Box, b: Box, tol: float = 0.05) -> bool:
    return a[0] - tol <= b[2] and b[0] - tol <= a[2] and a[1] - tol <= b[3] and b[1] - tol <= a[3]
