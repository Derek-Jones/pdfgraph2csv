"""The shape of a subpath: circle, square, triangle, diamond, polygon,
plus, cross, asterisk ... (classify_subpath), and its memoised short forms
(subpath_shape, is_marker_subpath); a disc rebuilt as one classified
circle (disc_subpath: normalise.discs).

A layer below everything that reads the drawing: the text reader tells
glyphs from markers by it, the style guess counts the markers, the marker
finder (marks.symbols) builds symbols from it.  Moved here from
marks/symbols.py (2026-12-08); its thresholds are named by this module.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence
from typing import Callable, NamedTuple

from .geometry import (
    axis_aligned,
    bbox_of,
    exact_sum,
    flatten_subpath,
    mean_point,
    memoized,
    polygon_area,
    vertices,
)
from .model import Box, LineWay, MarkerShape, Point, Seg, Segs, Subpath, Symbol

_TURNED_EQUAL = 0.92  # a turned square: sides and diagonals equal within 8%


def _tips_mid_side(uniq: list[Point], x0: float, y0: float, x1: float, y1: float) -> bool:
    """Is a corner at the middle of each side of the box (within 12% of it)?"""
    xm, ym = (x0 + x1) / 2, (y0 + y1) / 2
    tx, ty = _DIAMOND_TIP_FRAC * (x1 - x0), _DIAMOND_TIP_FRAC * (y1 - y0)
    level = [v[0] for v in uniq if abs(v[1] - ym) < ty]
    upright = [v[1] for v in uniq if abs(v[0] - xm) < tx]
    return any(abs(x - x0) < tx for x in level) and any(abs(x - x1) < tx for x in level) and \
        any(abs(y - y0) < ty for y in upright) and any(abs(y - y1) < ty for y in upright)


def _radii(corners: list[Point], cx: float, cy: float) -> tuple[list[float], float]:
    """The corners' distances from (cx, cy), and their mean."""
    rs = [math.hypot(v[0] - cx, v[1] - cy) for v in corners]
    return rs, exact_sum(rs) / len(rs)


def _cardinal_octagon(uniq: list[Point], x0: float, y0: float, x1: float, y1: float) -> bool:
    """Are the eight corners of a regular octagon (radii within 12%) at the
    compass points - one at the middle of each side of its box (within 12%)
    and four between?"""
    rs, r = _radii(uniq, (x0 + x1) / 2, (y0 + y1) / 2)
    if r <= 0 or any(abs(q - r) > _DIAMOND_TIP_FRAC * r for q in rs):
        return False
    return _tips_mid_side(uniq, x0, y0, x1, y1)


def _round_polygon(uniq: list[Point], x0: float, y0: float, x1: float, y1: float) -> bool:
    """Do the corners all lie on one circle about the box's middle (within
    the diamond tolerance of its radius)?"""
    rs, r = _radii(uniq, (x0 + x1) / 2, (y0 + y1) / 2)
    return r > 0 and all(abs(q - r) <= _DIAMOND_TIP_FRAC * r for q in rs)


RAYS_MIN = 3          # rays from a hub: three or more,
_RAYS_EVEN = 0.1       # as long as each other within 10%


def _rays_from_hub(sp: Subpath, size: float) -> tuple[MarkerShape, Point] | None:
    """A subpath of straight rays out from one point and back: every other
    vertex that point (within 1% of the size), the others tips as far from
    it as each other (within 10%), three or more.  Returns ("plus" for
    four level and upright rays, "cross" for four diagonal ones, else
    "asterisk", the hub) or None."""
    verts = vertices(sp)
    if len(verts) > 1 and math.dist(verts[0], verts[-1]) <= VERTEX_SAME_FRAC * size:
        verts = verts[:-1]
    if len(verts) < 2 * RAYS_MIN or len(verts) % 2:
        return None
    for start in (0, 1):
        hubs, tips = verts[start::2], verts[1 - start::2]
        hub = hubs[0]
        if all(math.dist(q, hub) <= VERTEX_SAME_FRAC * size for q in hubs):
            break
    else:
        return None
    rs = [math.dist(q, hub) for q in tips]
    if min(rs) <= 0 or max(rs) > (1 + _RAYS_EVEN) * min(rs):
        return None
    if len(tips) == 4:
        level = all(abs(q[0] - hub[0]) <= VERTEX_SAME_FRAC * size or abs(q[1] - hub[1]) <= VERTEX_SAME_FRAC * size
                    for q in tips)
        return ("plus" if level else "cross"), hub
    return "asterisk", hub


_TIE_CORNER_FRAC = 0.05  # a bow tie's corners: within 5% of the box's size of its corners


def _bow_tie(uniq: list[Point], x0: float, y0: float, x1: float, y1: float,
             edges: list[tuple[LineWay, float, float, float] | None]) -> MarkerShape | None:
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
    cx, cy = mean_point(verts)
    tol = _SYMMETRY_TOL * size

    def maps(f: Callable[..., Point]) -> bool:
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


_PLUS_CORNERS = 12      # a plus or cross outline: 12 corners (ec008208d790, f2d926288159)
_PLUS_ARM_FRAC = 0.2    # its arms under 0.2 of its size thick (LibreOffice's: 0.08; matplotlib's filled P and X, 0.33, stay polygons: 3576042-018)
_PLUS_SNAP_FRAC = 0.05  # corners on its four x and four y values within 5% of its size


def _plus_outline(pts: list[Point], size: float) -> MarkerShape | None:
    """"plus" when the 12 corners outline a plus sign - on four x values
    and four y values (2, 4, 4 and 2 corners), the inner two a thin arm
    about the middle, each corner on an arm - "cross" when they do so
    turned 45 degrees, else None."""
    cx, cy = mean_point(pts)
    ways: tuple[tuple[MarkerShape, Point], ...] = (("plus", (1.0, 0.0)), ("cross", (math.sqrt(0.5), math.sqrt(0.5))))
    for name, (c, s_) in ways:
        q = [((p[0] - cx) * c + (p[1] - cy) * s_, -(p[0] - cx) * s_ + (p[1] - cy) * c) for p in pts]
        ok = True
        levels = []
        for k in (0, 1):
            vals = sorted(v[k] for v in q)
            groups: list[list[float]] = []
            for v in vals:
                if groups and v - groups[-1][-1] <= _PLUS_SNAP_FRAC * size:
                    groups[-1].append(v)
                else:
                    groups.append([v])
            # (the arm ends two corners each, the arm's sides four)
            if [len(g) for g in groups] != [2, 4, 4, 2]:
                ok = False
                break
            m = [exact_sum(g) / len(g) for g in groups]
            if not (m[2] - m[1] < _PLUS_ARM_FRAC * (m[3] - m[0]) and abs(m[1] + m[2]) <= _PLUS_SNAP_FRAC * size):
                ok = False
                break
            levels.append(m)
        if not ok:
            continue
        # (each corner on the plus: inside the arm across or along)
        (_x0, x1, x2, _x3), (_y0, y1, y2, _y3) = levels
        tol = _PLUS_SNAP_FRAC * size
        if all((x1 - tol <= u <= x2 + tol) or (y1 - tol <= v <= y2 + tol) for u, v in q):
            return name
    return None


def classify_subpath(sp: Subpath) -> Symbol | None:
    """Classify one closed subpath as a marker shape.  Returns None or a
    mark with its shape (circle, square, rectangle, triangle, diamond or
    polygon), centre, size (larger side of its box) and `ring` when it is
    the outline ring of an open circle.  (Crosses and
    plus signs are open strokes: see match_crossing_strokes.)"""
    c = memoized("cls", sp, _classify_packed)
    if c is None:
        return None
    # (a new mark: callers add to it)
    return Symbol(shape=c.shape, cx=c.cx, cy=c.cy, size=c.size, w=c.w, h=c.h, turned=c.turned, ring=c.ring, down=c.down).pointing(c.direction)


def subpath_shape(sp: Subpath) -> MarkerShape | None:
    """classify_subpath's shape alone ("circle", "diamond", ...), or None
    for no marker shape: read from the kept result, no mark made (most
    callers ask only this - over 4 million calls on the slowest test
    files)."""
    c = memoized("cls", sp, _classify_packed)
    return None if c is None else c.shape


def is_marker_subpath(sp: Subpath) -> bool:
    """Whether classify_subpath finds a marker shape (no mark made)."""
    return memoized("cls", sp, _classify_packed) is not None


class _Shape(NamedTuple):
    """What is kept of a subpath's shape: 100 bytes on the subpath, not a
    mark of 340 (1-s2.0-S1383762124002030's page 9: 470 000 circles)."""
    shape: MarkerShape
    cx: float
    cy: float
    size: float
    w: float | None = None
    h: float | None = None
    turned: bool = False
    ring: bool = False
    down: bool = False
    direction: str = ""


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
VERTEX_SAME_FRAC = 0.01  # vertices within 1% of the size are one
_VERTEX_TIDY_FRAC = 0.05  # (failing a shape, within 5%)
_VERTEX_TIDY_MAX = 8      # (for 8 vertices or fewer, box aspect 0.8 or more,
_VERTEX_TIDY_FILL = 0.4   # what is left covering 40% of the box)
_EQUILATERAL_LO = 0.8     # an equilateral triangle: box aspect 0.8 to 0.93
_EQUILATERAL_HI = 0.93    # (sqrt(3)/2 is 0.866)
_RECT_ASPECT = 0.5        # a rectangle (or diamond) has aspect 0.5 or more
_DIAMOND_TIP_FRAC = 0.12  # a diamond's tips within 12% of the box's middle lines
_ROUND_POLYGON = 10       # a polygon of 10 corners or more, about round, is a circle (ea5a2e23ea0f, pdf-stress: octave's circles are decagons; no marker has 10 corners round)
_OCTAGON = 8              # (or 8 corners, one at each compass point: _cardinal_octagon)
_POINTS_FRAC = 0.08       # a triangle's middle off its box's by 0.08 of its size (0.17)
_TIP_FRAC = 0.25          # a triangle's corners at its top or foot: within a quarter of its height (opeq-012: 0)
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
    rs, r = _radii(uniq, (x0 + x1) / 2, (y0 + y1) / 2)
    return (max(rs) - min(rs)) / r if r > 0 else 0.0


_SPUR_MIN_PT = 1e-3  # a spur is 0.001 pt long or more (unified-noise-bayes-019)
_SPUR_FRAC = 0.1  # a spur out and back at a round shape's start: under a tenth of its size (evolution-debian-linux-software-net-005)


def _without_spur(sp: Subpath) -> Subpath | None:
    """A round shape (three arcs or more) begun with a short line out from
    its start and ended by the line back to it, a spur under a tenth of the
    shape's size, the curves of no length dropped: the shape alone, or None
    if it has none.  A stroke converted to outlines leaves such a slit:
    evolution-debian-linux-software-net-005's Figure 5 discs each start
    0.2 pt out at the ring round them (2.1 pt in radius)."""
    segs = list(sp.segs)
    if len(segs) < 2 + _CIRCLE_ARCS or segs[0][0] != "l" or segs[-1][0] != "l":
        return None
    first, last = segs[0][1], segs[-1][1]
    if math.hypot(last[0] - sp.start[0], last[1] - sp.start[1]) > 1e-6:
        return None
    pt = first
    inner: list[Seg] = []
    for seg in segs[1:-1]:
        if seg[0] == "c" and all(math.hypot(q[0] - pt[0], q[1] - pt[1]) <= 1e-6 for q in seg[1:]):
            continue                        # (a curve of no length)
        inner.append(seg)
        pt = seg[-1]
    if sum(1 for seg in inner if seg[0] == "c") < _CIRCLE_ARCS or \
            math.hypot(pt[0] - first[0], pt[1] - first[1]) > 1e-6:
        return None
    x0, y0, x1, y1 = bbox_of([first, *(q for seg in inner for q in seg[1:])])
    spur = math.hypot(first[0] - sp.start[0], first[1] - sp.start[1])
    # (a line of no length is no spur: unified-noise-bayes-019's MATLAB
    # circles, a line to their start at each end, are rebuilt from their
    # fragments as before)
    if spur < _SPUR_MIN_PT or spur >= _SPUR_FRAC * max(x1 - x0, y1 - y0):
        return None
    return Subpath(first, Segs(inner), True)


_SQUARE_RING_VERTS = 8     # a square ring: 8 corners or more
_SQUARE_RING_GRID = 0.01   # (distances within 1% of the size are one: the ring 3% wide)
_SQUARE_RING_INNER = 0.6   # the inner square at least 0.6 of the outer one across


def _square_ring(pts: list[Point], centre: Point, size: float) -> bool:
    """Do the corners of a straight contour lie on two concentric upright
    squares, the four corners of each among them, the inner at least 0.6
    of the outer across?  (A polygonal circle - an octagon, a decagon - has
    its corners on no two squares, four at the corners of each.)"""
    q = _SQUARE_RING_GRID * size
    uniq = {(round((p[0] - centre[0]) / q), round((p[1] - centre[1]) / q)) for p in pts}
    if len(uniq) < _SQUARE_RING_VERTS:
        return False
    levels: list[int] = []
    for c in sorted({max(abs(u[0]), abs(u[1])) for u in uniq}):
        if not levels or c - levels[-1] > 1:
            levels.append(c)           # (one grid step apart: one level)
    if len(levels) != 2:
        return False
    inner, outer = levels
    if inner < _SQUARE_RING_INNER * outer:
        return False
    return all(sum(1 for u in uniq if abs(abs(u[0]) - d) <= 1 and abs(abs(u[1]) - d) <= 1) >= 4
               for d in (inner, outer))


def _on_its_tip(sp: Subpath, y0: float, y1: float) -> bool:
    """Has a triangle, its box from y0 to y1, more corners at the top than
    at the foot?"""
    corners = set(vertices(sp))
    return sum(1 for v in corners if y1 - v[1] <= _TIP_FRAC * (y1 - y0)) > sum(1 for v in corners if v[1] - y0 <= _TIP_FRAC * (y1 - y0))  # whole numbers


def _points_to(sp: Subpath, box: Box) -> str:
    """Which way a triangle points: from the middle of its area to that of
    its box (2304.10304v3-007's four kinds in one legend)."""
    pts = flatten_subpath(sp)
    turns = [(a[0] * b[1] - b[0] * a[1], a[0] + b[0], a[1] + b[1]) for a, b in zip(pts, [*pts[1:], *pts[:1]])]
    area = exact_sum(t for t, _x, _y in turns) / 2
    size = max(box[2] - box[0], box[3] - box[1])
    if abs(area) <= 1e-9 * size * size:
        return ""
    dx = (box[0] + box[2]) / 2 - exact_sum(t * x for t, x, _y in turns) / (6 * area)
    dy = (box[1] + box[3]) / 2 - exact_sum(t * y for t, _x, y in turns) / (6 * area)
    if max(abs(dx), abs(dy)) < _POINTS_FRAC * size:
        return ""
    if abs(dx) > abs(dy):
        return "right" if dx > 0 else "left"
    return "up" if dy > 0 else "down"


def _polygon_shape(sp: Subpath, shape: MarkerShape | None, centre: Point, size: float, box: Box) -> tuple[MarkerShape | None, Point, float | None]:
    """The marker a polygon draws, by its corners: its name (or None), its
    centre, and the edge of a square turned on its side."""
    x0, y0, x1, y1 = box
    w, h = x1 - x0, y1 - y0
    aspect = min(w, h) / max(w, h)
    turned: float | None = None
    n = 0
    for vtol in (VERTEX_SAME_FRAC, _VERTEX_TIDY_FRAC):
        if shape is not None or (vtol != VERTEX_SAME_FRAC and (n > _VERTEX_TIDY_MAX or aspect < _EQUILATERAL_LO)):
            break           # (compact shapes only: not the slivers and specks of
                            # LogicProbPragSyllogistic_Reasoning-013's traced bitmap)
        verts = vertices(sp)
        uniq: list[Point] = []
        for v in verts:
            if not uniq or math.hypot(v[0] - uniq[-1][0], v[1] - uniq[-1][1]) > vtol * size:
                uniq.append(v)
        if len(uniq) > 1 and math.hypot(uniq[-1][0] - uniq[0][0], uniq[-1][1] - uniq[0][1]) <= vtol * size:
            uniq.pop()
        n = len(uniq)
        if vtol != VERTEX_SAME_FRAC and abs(polygon_area(uniq)) < _VERTEX_TIDY_FILL * w * h:
            break           # (what is left must fill its box as a marker does)
        if n == 3:
            shape = "triangle"
            # an equilateral triangle (box aspect sqrt(3)/2) is centred on its
            # centroid, as R draws it (pch 2, 6, 17, 24, 25: apex r above
            # the point, base r/2 below); a triangle filling a square box,
            # as matplotlib draws it, on the middle of the box
            if _EQUILATERAL_LO < aspect < _EQUILATERAL_HI:
                centre = (exact_sum(v[0] for v in uniq) / 3, exact_sum(v[1] for v in uniq) / 3)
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
                if _tips_mid_side(uniq, x0, y0, x1, y1):
                    shape = "diamond" if aspect > _SQUARE_ASPECT else "thin-diamond"
                elif _turned_square(uniq):
                    # a square turned by some other angle (the nodes of
                    # 2204.07073-010's network drawings, each network
                    # turned its own way): its edge is its size
                    shape = "square"
                    side = exact_sum(math.hypot(uniq[k][0] - uniq[k - 1][0], uniq[k][1] - uniq[k - 1][1])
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
        elif n == _PLUS_CORNERS and aspect > _SQUARE_ASPECT and (pc := _plus_outline(uniq, size)) is not None:
            # a plus or a cross drawn as one filled outline of 12 corners
            # (LibreOffice's: pdf-stress bundle of 2026-12-18, seed 17,
            # ec008208d790 and f2d926288159, read as polygons)
            shape = pc
        elif _SYMMETRIC_MIN <= n <= _SYMMETRIC_MAX and aspect > _SQUASHED_ASPECT and _rotationally_symmetric(uniq, size):
            shape = "polygon"
            # the centre of symmetry (for a pentagon or a star it is not the
            # middle of the box)
            centre = (exact_sum(v[0] for v in uniq) / n, exact_sum(v[1] for v in uniq) / n)
    return shape, centre, turned


def _classify_packed(sp: Subpath) -> _Shape | None:
    pts = [sp.start]
    curves = lines = 0
    for seg in sp.segs:
        pts.extend(seg[1:])
        if seg[0] == "c":
            curves += 1
        else:
            lines += 1
    if lines == 2 and curves >= _CIRCLE_ARCS and (bare := _without_spur(sp)) is not None:
        return _classify_packed(bare)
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
    shape: MarkerShape | None = None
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
    elif curves >= _CIRCLE_ARCS and lines <= 1:        # a circle: 3 Bezier arcs or more (4, 8, ...)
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
    elif curves == 0 and aspect > _SQUARE_ASPECT and _square_ring(pts, centre, size):
        # (a square's outline drawn as one filled contour, outer square,
        # a step in, inner square back: Complex_networks_Principles_
        # methods_apps-363's grey squares, the ring 0.17 pt wide)
        shape, ring = "square", True
    elif curves == 0 and (hub := _rays_from_hub(sp, size)) is not None:
        # rays out from the middle and back, one subpath: matplotlib's
        # asterisk marker (6, 2, 0) - the user's matplotlib-pdf-styles pages
        # 1 to 9 - drawn "tip, middle, tip, middle ..."
        shape, centre = hub
    elif curves == 0:                       # a polygon: count its corners
        # (vertices within 1% of the size are one; failing a shape, within
        # 5%: SensitizationDegenChanges-010's triangles each repeat a corner
        # 0.05 pt off and turn back 0.1 pt at the apex - seven corners)
        shape, centre, turned = _polygon_shape(sp, shape, centre, size, (x0, y0, x1, y1))
    if shape is None:
        return None
    # markers are compact; a short diagonal stroke (e.g. the dash of a dashed
    # line converted to an outline) has a square-ish bounding box but is long
    # and thin
    if (shape in ("polygon", "triangle", "diamond") and elongation(flatten_subpath(sp)) > _ELONGATED) or \
            (shape == "thin-diamond" and elongation(flatten_subpath(sp)) > _THIN_ELONGATED):
        return None
    if turned is not None:
        w = h = turned
    if shape == "circle" and size != max(w, h):      # measured on the curve
        w = h = size
    return _Shape(shape, centre[0], centre[1], size, w, h, turned is not None, bool(ring), shape == "triangle" and _on_its_tip(sp, y0, y1),
                  _points_to(sp, (x0, y0, x1, y1)) if shape == "triangle" else "")


_DISC_POLYGON = 24             # a strip disc is redrawn as a 24-gon


def disc_subpath(cx: float, cy: float, size: float, w: float, h: float) -> Subpath:
    """A disc rebuilt as a closed 24-gon round (cx, cy), w wide and h high,
    already classified as a circle of `size` (strip and pixel discs)."""
    pts = [(cx + 0.5 * w * math.cos(2 * math.pi * k / _DISC_POLYGON),
            cy + 0.5 * h * math.sin(2 * math.pi * k / _DISC_POLYGON)) for k in range(_DISC_POLYGON)]
    segs: list[Seg] = [("l", q) for q in pts[1:]]
    segs.append(("l", pts[0]))
    sp = Subpath(pts[0], Segs(segs), True)
    sp._cls = _Shape("circle", cx, cy, size)
    return sp


