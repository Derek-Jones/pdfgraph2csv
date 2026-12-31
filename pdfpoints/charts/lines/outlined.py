"""Lines drawn as filled outlines: ribbons read along their middles,
runs of one path, pieces sliced as one outline (trace_centre).
"""

from __future__ import annotations

import bisect
import itertools
import math
from collections.abc import Sequence
from typing import Callable

from ...geometry import (
    axis_aligned,
    bbox_of,
    exact_sum,
    flatten_subpath,
    mean_point,
    median,
    nearest_on_segment,
    path_bbox,
    point_in_polys,
    polygon_area,
)
from ...model import RGB, Box, GraphOut, LinePiece, Path, Point, Pt, Subpath
from ...spatial import DisjointSets, PointGrid
from .shared import SAME_POINT_PT, simplify


def _round_capped(sp: Subpath) -> bool:
    """Whether an outline has two round caps: two runs of two curves or
    more, the outline taken round (Ernkvist_PhD-109's lines: a cap at each
    end of each run, "cc")."""
    kinds = "".join(seg[0] for seg in sp.segs)
    if "l" not in kinds:
        return False
    k = kinds.index("l")
    ring = kinds[k:] + kinds[:k]             # (from a straight edge: no run cut in two)
    return sum(1 for run in ring.split("l") if len(run) >= _CAP_CURVES) >= 2


def _chorded(sp: Subpath) -> list[Point]:
    """An outline's corners, each run of curves (a round cap or join) one
    edge from its start to its end; the closing point left out when it
    repeats the first."""
    pts = [sp.start]
    segs = list(sp.segs)
    for k, seg in enumerate(segs):
        if seg[0] == "c" and k + 1 < len(segs) and segs[k + 1][0] == "c":
            continue                        # (within a run of curves)
        pts.append(seg[-1])
    if len(pts) > 2 and math.dist(pts[0], pts[-1]) < _OUTLINE_CLOSE_PT:
        pts.pop()
    return pts


def _smooth(pts: list[Point], reach: Pt) -> list[Point]:
    """Polyline `pts` averaged over the points within `reach` along it of
    each (its ends kept)."""
    arc = [0.0]
    for a, b in zip(pts, pts[1:]):
        arc.append(arc[-1] + math.dist(a, b))
    out, lo, hi, sx, sy = [], 0, 0, 0.0, 0.0
    for k in range(len(pts)):
        while hi < len(pts) and arc[hi] <= arc[k] + reach:
            sx += pts[hi][0]; sy += pts[hi][1]; hi += 1
        while arc[lo] < arc[k] - reach:
            sx -= pts[lo][0]; sy -= pts[lo][1]; lo += 1
        out.append((sx / (hi - lo), sy / (hi - lo)))
    out[0], out[-1] = pts[0], pts[-1]
    return out


_CAP_CURVES = 2             # a round cap: two curves or more in a row (Ernkvist_PhD-109)
_OUTLINE_PLAIN_SEGS = 40    # straight-edged: 40 segments or more (978-3-031-36060-2_2-006; 1-s2.0-S0166497225000653-main-010)
_OUTLINE_MIN_SEGS = 30      # an outlined line has 30 segments or more (978-3-031-36060-2_2-006: 1 600 and more; Ernkvist_PhD-109: 34, 13 segments round-capped)


_OUTLINE_CLOSE_PT = 0.01    # its outline closed within 0.01 pt


_OUTLINE_SPAN_FRAC = 0.2    # small outlines span under 20% of the plot both ways


_RUN_SPAN_FRAC = 0.05       # a run of a line of several runs: 5% (Ernkvist_PhD-090: 7%)


_OUTLINE_MAX_W_PT = 3.0     # an outlined line is at most 3 pt wide


_OUTLINE_MIN_W_PT = 0.05    # and at least 0.05 pt


_OUTLINE_MAX_SLICES = 100000  # slices across one shape, each way, at most


_OUTLINE_MAX_W_FRAC = 0.02  # and 2% of the plot's diagonal


_OUTLINE_MIN_LENGTHS = 15   # and at least 15 widths long (978-3-031-36060-2_2-006)


_OUTLINE_SPREAD_WIDTHS = 6  # a slice's crossings within 6 widths


_OUTLINE_REACH_WIDTHS = 12  # slice middles chained within 12 widths


_OUTLINE_FOUND_FRAC = 0.8   # 80% of the slices on the centre line


def outlined_lines(graph: GraphOut, paths: list[Path], inside: Callable[[Point], bool]) -> list[LinePiece]:
    """Lines converted to outlines (978-3-031-36060-2_2-006: each d3 curve
    of Figure 2.3 is one filled shape of 1 600 - 2 300 edges, a staircase of
    0.42 pt steps where the short square-capped strokes overlapped): a
    filled, unstroked single closed contour of 30 edges or more inside the
    plot, spanning a fifth of its width or height, not all axis-parallel,
    long and thin - its width, area over half its perimeter, at most 3 pt
    and 2% of the plot's diagonal, its half perimeter 15 widths or more.
    The centre line is the middle of each slice across the shape: up and
    down every half width, and across (for steep parts), slices 6 widths
    long or less; the middles are chained from the end farthest from the
    shape's centre, averaged along the chain over a width either way, and
    simplified to within half the width (the original vertices cannot be
    told from the steps of the outline: each loop of its contour, one
    short stroke, touches both sides)."""
    x0, y0, x1, y1 = graph["rect"]
    # (strokes outlined as ribbons first: their centre points are exact)
    out, taken = _ribbon_lines(graph, paths, inside)
    paths = [p for p in paths if p.idx not in taken]
    for p in paths:
        if not p.fill or p.stroke:
            continue
        # (each closed contour of the path a run of the line: Ernkvist_PhD-
        # 090's Excel lines, each one path of two runs either side of a
        # missing year, round-capped - spanning a fifth of the plot together)
        whole = path_bbox(p)
        if whole[2] - whole[0] < _OUTLINE_SPAN_FRAC * (x1 - x0) and whole[3] - whole[1] < _OUTLINE_SPAN_FRAC * (y1 - y0):
            continue
        if (ring := _outlined_ring(p, graph, inside)) is not None:
            out.append(ring)
            continue
        for sp in p.subpaths:
            # (a run of a path of several: as a piece - Ernkvist_PhD-090's
            # three years before a gap, 35 edges)
            if len(sp.segs) < (_OUTLINE_MIN_SEGS if len(p.subpaths) == 1 else _PIECE_MIN_SEGS):
                continue
            # (under 40 edges: a line with two round caps - a stacked area
            # chart's band, thin where its value is small, has none:
            # 1-s2.0-S0166497225000653-main-010's light green, 33 edges)
            if len(p.subpaths) == 1 and len(sp.segs) < _OUTLINE_PLAIN_SEGS and not _round_capped(sp):
                continue
            got = _outline_centre(p, sp, graph, inside, single=len(p.subpaths) == 1)
            if got is not None:
                out.append(got)
    done = {p.idx for p in paths if any(r["idx"] == p.idx for r in out)}
    return out + _outlined_pieces(graph, [p for p in paths if p.idx not in done], inside)


def _outlined_ring(p: Path, graph: GraphOut, inside: Callable[[Point], bool]) -> LinePiece | None:
    """A closed line converted to an outline (Modern_Directional_Statistics-
    054's Mathematica contours: each a filled path of two closed contours,
    the outer and the inner side of the stroke): two contours of 40 edges or
    more, the inner inside the outer's box, all inside the plot, the band
    between them thin (its area over its mean half perimeter... as for
    outlined lines: 0.05 to 3 pt and 2% of the plot's diagonal).  The line
    runs through the middle of each inner corner and the nearest point of
    the outer contour, closed, simplified to within half the width; None
    otherwise."""
    if len(p.subpaths) != 2:
        return None
    flats: list[list[Point]] = []
    for sp in p.subpaths:
        if len(sp.segs) < _OUTLINE_PLAIN_SEGS:
            return None
        f = list(flatten_subpath(sp))
        if len(f) > 2 and math.dist(f[0], f[-1]) < _OUTLINE_CLOSE_PT:
            f = f[:-1]
        if not all(inside(q) for q in f):
            return None
        flats.append(f)
    outer, inner = sorted(flats, key=lambda f: -abs(polygon_area(f)))
    ob, ib = bbox_of(outer), bbox_of(inner)
    if not (ob[0] <= ib[0] and ob[1] <= ib[1] and ib[2] <= ob[2] and ib[3] <= ob[3]):
        return None
    x0, y0, x1, y1 = graph["rect"]
    diag = math.hypot(x1 - x0, y1 - y0)

    def perim(f: list[Point]) -> float:
        return exact_sum(math.dist(f[k], f[(k + 1) % len(f)]) for k in range(len(f)))
    half = (perim(outer) + perim(inner)) / 2
    width = (abs(polygon_area(outer)) - abs(polygon_area(inner))) / half if half else 0.0
    if not _OUTLINE_MIN_W_PT <= width <= min(_OUTLINE_MAX_W_PT, _OUTLINE_MAX_W_FRAC * diag) or \
            half < _OUTLINE_MIN_LENGTHS * width:
        return None
    segs = [(outer[k], outer[(k + 1) % len(outer)]) for k in range(len(outer))]
    grid: PointGrid[int] = PointGrid(max(1.0, 4 * width))
    for k, (a, _b) in enumerate(segs):
        grid.add(k, a[0], a[1])
    mids: list[Point] = []
    for q in inner:
        near = [segs[k] for k in grid.near(q[0], q[1])] or segs
        c = min((nearest_on_segment(q, a, b) for a, b in near), key=lambda c: math.dist(c, q))
        mids.append(((q[0] + c[0]) / 2, (q[1] + c[1]) / 2))
    line = simplify(mids + mids[:1], max(SAME_POINT_PT, 0.5 * width))
    return {"pts": line, "rgb": p.fill_rgb, "dashed": False, "width": round(width, 2), "idx": p.idx}


_SAME_X_PT = 0.01           # a band's two sides at the same x within 0.01 pt (0.000)


def _band_sides(pts: Sequence[Point]) -> bool:
    """A confidence band's contour, its upper side and its lower side at the
    same x values, there and back - not a line's outline, whose mitred
    corners stand apart (pdf-stress seed 13's 429fcf4f8ab9: a band about a
    line that climbs so steeply that the band is 2 pt thin)."""
    n = len(pts)
    if n % 2:
        return False
    k = min(range(n), key=lambda i: (round(pts[i][0], 2), pts[i][1]))
    for ring in (list(pts[k:]) + list(pts[:k]), list(pts[k::-1]) + list(pts[:k:-1])):
        there, back = ring[:n // 2], ring[:n // 2 - 1:-1]
        if all(abs(a[0] - b[0]) <= _SAME_X_PT for a, b in zip(there, back)) and \
                all(a[0] + _SAME_X_PT < b[0] for a, b in zip(there, there[1:])):
            return True
    return False


def _outline_centre(p: Path, sp: Subpath, graph: GraphOut, inside: Callable[[Point], bool], single: bool) -> LinePiece | None:
    """The centre line of one outlined run of a line (outlined_lines), or
    None; `single`: the path's only contour, which itself spans a fifth
    of the plot."""
    x0, y0, x1, y1 = graph["rect"]
    diag = math.hypot(x1 - x0, y1 - y0)
    flat = flatten_subpath(sp)
    # (the outline's points, its closing point left out when it repeats the first)
    pts: Sequence[Point] = (flat[:-1] if len(flat) > 2 and math.dist(flat[0], flat[-1]) < _OUTLINE_CLOSE_PT
                            else flat)
    if not all(inside(q) for q in pts):
        return None
    bx0, by0, bx1, by1 = bbox_of(pts)
    # (a run of a path of several, a twentieth of the plot: no speck of a
    # band - 1-s2.0-S0166497225000653-main-010's, 0.2 years wide)
    span = _OUTLINE_SPAN_FRAC if single else _RUN_SPAN_FRAC
    if bx1 - bx0 < span * (x1 - x0) and by1 - by0 < span * (y1 - y0):
        return None
    n = len(pts)
    half = exact_sum(math.dist(pts[k], pts[(k + 1) % n]) for k in range(n)) / 2
    width = abs(polygon_area(pts)) / half if half else 0.0
    # (a band of a stacked area chart where its value is about 0 has
    # an area of almost nothing: 1-s2.0-S0166497225000653-main-010's
    # widths of 1e-14 pt asked for 10^16 slices, tens of gigabytes)
    if not _OUTLINE_MIN_W_PT <= width <= min(_OUTLINE_MAX_W_PT, _OUTLINE_MAX_W_FRAC * diag) or \
            half < (_OUTLINE_MIN_LENGTHS if single else _PIECE_MIN_LENGTHS) * width:
        return None
    if all(axis_aligned(pts[k], pts[(k + 1) % n]) for k in range(n)) and \
            (bx1 - bx0 < 3 * width or by1 - by0 < 3 * width):
        return None                     # an outlined axis or grid line
    if _band_sides(pts):
        return None
    edges = [(pts[k], pts[(k + 1) % n]) for k in range(n)]
    line = trace_centre(edges, (bx0, by0, bx1, by1), width)
    if line is None:
        return None
    return {"pts": line, "rgb": p.fill_rgb, "dashed": False, "width": round(width, 2), "idx": p.idx}


_RIBBON_PAIR_LO = 0.5     # a ribbon's sides 0.5 to 2 of its width apart (w11093-031)


_RIBBON_PAIR_HI = 2.0     # (w11093-031)


_RIBBON_REACH_FRAC = 0.1  # its pieces within 10% of the plot's size past it


_RIBBON_BACK = -0.98      # a cap's neighbouring edges turn back, parallel: cosine under -0.98 (w11093-031: -1; its spike tops -0.5 to -0.96)


_RIBBON_JOIN = 0.75       # centre points within 0.75 of a width are one (w11093-031: a join's two outer corners)


_RIBBON_TIP = 5.0         # a spike's tip at most 5 widths off the other side (w11093-031: 2.1)


_RIBBON_INSIDE = 0.8      # 80% of its centre points in the plot
_RIBBON_CAP_TRIES = 3     # round-capped: the 3 pairs of turns back farthest apart tried as caps (Google-consumer-workloads-data-movement-005)


def _near_on(q: Point, side: list[Point]) -> tuple[float, Point, float]:
    """(distance, nearest point, position: segment index plus fraction) of
    point q to polyline `side`."""
    near = [nearest_on_segment(q, a, b) for a, b in zip(side, side[1:])]
    if not near:
        return math.inf, side[0], 0.0
    far = list(map(math.dist, itertools.repeat(q), near))
    d = min(far)
    k = far.index(d)
    long = math.dist(side[k], side[k + 1])
    return d, near[k], k + (math.dist(side[k], near[k]) / long if long else 0.0)


def _ribbon(pts: Sequence[Point], width: float, tries: int = 1, *, jointed: bool = False) -> list[Point] | None:
    """The centre points of a stroke outlined as a ribbon: an outline with
    two caps - short edges (0.5 to 2 widths) whose neighbouring edges turn
    back, parallel (their directions' cosine under -0.98), no other corner between
    those edges (a spike's top has the other side's corner there) -
    between which it runs out along one side and back along
    the other.  Each vertex's midpoint with the nearest point of the other
    side is a centre point, ordered along the first side; points within
    0.75 of a width of the one before are one (their mean: a join's two
    outer corners).  None if the outline is no ribbon (not two caps, or
    sides not 0.5 to 2 widths apart at the median, or a corner over 5
    widths off the other side).  With `tries` over 1, only an outline of
    more turns back than two (spikes) is read, the pairs of them farthest
    apart tried as its caps, that many at most."""
    n = len(pts)
    if n < 4:
        return None
    caps = []
    ends = []                               # (those with a joint's corners at the foot of their sides, too)
    turns = []                              # (every turn back, spike tips included)
    for k in range(n):
        a, b = pts[k], pts[(k + 1) % n]
        if not _RIBBON_PAIR_LO * width <= math.dist(a, b) <= _RIBBON_PAIR_HI * width:
            continue
        p0, p1 = pts[(k - 1) % n], pts[(k + 2) % n]
        u, v = (a[0] - p0[0], a[1] - p0[1]), (p1[0] - b[0], p1[1] - b[1])
        lu, lv = math.hypot(*u), math.hypot(*v)
        if not lu or not lv or (u[0] * v[0] + u[1] * v[1]) / (lu * lv) > _RIBBON_BACK:
            continue                        # (the sides go on: no turn back)
        turns.append(k)
        # (a spike's top turns back too, but the other side's corner
        # stands between its two edges: w11093-031's peaks)
        # (with `jointed`, the corners of the next joint, within a width of
        # where the two edges end, are none: 2000_005_001_13754's page 38)
        quad = [p0, a, b, p1]
        between = [min(math.dist(q, p0), math.dist(q, p1)) for j, q in enumerate(pts)
                   if j not in ((k - 1) % n, k, (k + 1) % n, (k + 2) % n) and point_in_polys([quad], q[0], q[1])]
        if not between:
            caps.append(k)
        if all(d <= width for d in between):
            ends.append(k)
    if jointed and len(ends) == 2:
        caps = ends
    if tries > 1 and len(turns) <= 2:
        return None                         # (no spikes: left to outlined_lines - Ernkvist_PhD-109's 13 segments)
    if len(caps) == 2:
        return _ribbon_sides(pts, width, caps[0], caps[1])
    if tries <= 1:
        return None
    # (more turns back than two - spike tips with round joins, taken as
    # chords: Google-consumer-workloads-data-movement-005 - the caps are
    # the two farthest apart whose sides lie a width apart; any turns back
    # if fewer than two pass as caps: a run's start looped where it joins
    # the run before)
    if len(caps) < 2:
        caps = turns
    if len(caps) < 2:
        return None
    mid = {k: ((pts[k][0] + pts[(k + 1) % n][0]) / 2, (pts[k][1] + pts[(k + 1) % n][1]) / 2) for k in caps}
    pairs = sorted(((a, b) for i, a in enumerate(caps) for b in caps[i + 1:]),
                   key=lambda ab: -math.dist(mid[ab[0]], mid[ab[1]]))
    for c1, c2 in pairs[:tries]:
        got = _ribbon_sides(pts, width, c1, c2, lo=0.0)
        if got is not None:
            return got
    return None


def _ribbon_sides(pts: Sequence[Point], width: float, c1: int, c2: int,
                  lo: float = _RIBBON_PAIR_LO) -> list[Point] | None:
    """The centre points of a ribbon whose caps are edges c1 and c2
    (c1 < c2) of outline `pts` (_ribbon), or None if its sides are not a
    width apart: their gaps' median `lo` to 2 widths (`lo` 0 for an
    outline whose joins loop across to the other side: Google-consumer-
    workloads-data-movement-005's Excel outlines, median 0.1 to 0.2)."""
    n = len(pts)
    side_a = [pts[(c1 + 1 + j) % n] for j in range((c2 - c1) % n)]        # (cap 1's end to cap 2's start)
    side_b = [pts[(c2 + 1 + j) % n] for j in range((c1 - c2) % n)][::-1]  # (back: cap 1's start to cap 2's end)
    if len(side_a) < 2 or len(side_b) < 2:
        return None
    placed: list[tuple[float, Point]] = []
    gaps = []
    for k, q in enumerate(side_a):
        d, c, _t = _near_on(q, side_b)
        gaps.append(d)
        placed.append((float(k), ((q[0] + c[0]) / 2, (q[1] + c[1]) / 2)))
    for q in side_b:
        d, c, t = _near_on(q, side_a)
        gaps.append(d)
        placed.append((t, ((q[0] + c[0]) / 2, (q[1] + c[1]) / 2)))
    # (the sides a width apart, but for a spike's tip: w11093-031's sharp
    # peaks, their outer corner 2 widths off the inner side)
    if not lo * width <= median(gaps) <= _RIBBON_PAIR_HI * width or \
            max(gaps) > _RIBBON_TIP * width:
        return None
    placed.sort(key=lambda r: r[0])
    out: list[Point] = []
    group: list[Point] = []
    for _t, q in placed:
        if group and math.dist(q, group[-1]) > _RIBBON_JOIN * width:
            out.append((exact_sum(g[0] for g in group) / len(group), exact_sum(g[1] for g in group) / len(group)))
            group = []
        group.append(q)
    if group:
        out.append((exact_sum(g[0] for g in group) / len(group), exact_sum(g[1] for g in group) / len(group)))
    return out


def _ribbon_lines(graph: GraphOut, paths: list[Path], inside: Callable[[Point], bool]) -> tuple[list[LinePiece], set[int]]:
    """Strokes converted to outlines as ribbons (w11093-031: each 1.4 pt line
    of Figure 19 is filled outlines of 4 to 219 edges, each a run of the
    polyline, one side out and the other back, the next run starting where
    it ends): filled, unstroked single closed contours, not all
    axis-parallel, thin (as _outlined_pieces), each a ribbon (_ribbon),
    within 10% of the plot's size past it, chained by colour where one's
    end point meets the next's start or end (within a width).  A chain
    spanning a fifth of the plot's width or height, 80% of its points in
    the plot, is a line: the pairs' midpoints, a joint's two copies one.
    Returns the lines and the step numbers of their pieces."""
    x0, y0, x1, y1 = graph["rect"]
    diag = math.hypot(x1 - x0, y1 - y0)
    mx, my = _RIBBON_REACH_FRAC * (x1 - x0), _RIBBON_REACH_FRAC * (y1 - y0)
    by_colour: dict[RGB, list[tuple[Path, list[Point], float]]] = {}
    for p in paths:
        piece = _thin_piece(p, lambda q: x0 - mx <= q[0] <= x1 + mx and y0 - my <= q[1] <= y1 + my, diag)
        if piece is None or p.fill_rgb is None:
            continue
        pts, area, half = piece
        width = area / half
        mids = _ribbon(pts, width)
        if mids is None and _round_capped(p.subpaths[0]):
            # (round caps and joins: each run of curves taken as its chord,
            # so a cap is one short edge - Google-consumer-workloads-data-
            # movement-005's Excel lines, outlined with round caps and joins)
            mids = _ribbon(_chorded(p.subpaths[0]), width, tries=_RIBBON_CAP_TRIES)
        if mids is None:
            mids = _ribbon(pts, width, jointed=True)
        if mids is None or len(mids) < 2:
            continue
        by_colour.setdefault(p.fill_rgb, []).append((p, mids, width))
    out: list[LinePiece] = []
    used: set[int] = set()
    for rgb, pieces in by_colour.items():
        left = set(range(len(pieces)))
        while left:
            # (a chain from the leftmost piece, then on from either end)
            first = min(left, key=lambda i: min(q[0] for q in pieces[i][1]))
            left.discard(first)
            chain = list(pieces[first][1])
            parts = [pieces[first][0]]
            w = pieces[first][2]
            grew = True
            while grew:
                grew = False
                for i in sorted(left):
                    m = pieces[i][1]
                    for at_end in (True, False):
                        end = chain[-1] if at_end else chain[0]
                        if math.dist(end, m[0]) <= w:
                            seq = m
                        elif math.dist(end, m[-1]) <= w:
                            seq = m[::-1]
                        else:
                            continue
                        if at_end:
                            chain += seq[1:]
                        else:
                            chain = list(reversed(seq))[:-1] + chain
                        parts.append(pieces[i][0])
                        left.discard(i)
                        grew = True
                        break
            bx0, by0, bx1, by1 = bbox_of(chain)
            if (bx1 - bx0 < _OUTLINE_SPAN_FRAC * (x1 - x0) and by1 - by0 < _OUTLINE_SPAN_FRAC * (y1 - y0)) or \
                    sum(1 for q in chain if inside(q)) < _RIBBON_INSIDE * len(chain):
                continue
            if chain[0][0] > chain[-1][0]:
                chain.reverse()
            # (a spike's tip and its sides give a centre point or two off
            # the line: hidden within half a width, as outlined_lines does)
            chain = simplify(chain, max(SAME_POINT_PT, 0.5 * w))
            out.append({"pts": chain, "rgb": rgb, "dashed": False, "width": round(w, 2),
                        "idx": min(p.idx for p in parts), "pieces": len(parts)})
            used.update(p.idx for p in parts)
    return out, used


_PIECES_MIN = 2           # a line outlined in pieces: two or more


_PIECE_MIN_SEGS = 4       # each a closed contour of 4 edges or more, the closing one counted (2000_005_001_13754 page 39: seven of 4)


_PIECE_MIN_LENGTHS = 2    # at least 2 widths long


_PIECE_TOUCH_WIDTHS = 1   # pieces of one line within a width of each other


def _thin_piece(p: Path, inside: Callable[[Point], bool], diag: float) -> tuple[list[Point], float, float] | None:
    """Path p as a piece of an outlined line: its corners, area and half
    perimeter when it is a filled, unstroked single contour of 4 edges or
    more, all `inside`, not all axis-parallel (bars, frames, grid lines)
    and thin (its width, area over half its perimeter, within
    outlined_lines's limits for a plot `diag` across), two widths long or
    more; else None."""
    if not p.fill or p.stroke or len(p.subpaths) != 1 or p.fill_rgb is None or len(p.subpaths[0].segs) + p.subpaths[0].closed < _PIECE_MIN_SEGS or \
            not inside(p.subpaths[0].start):
        return None
    flat = flatten_subpath(p.subpaths[0])
    pts = list(flat[:-1] if len(flat) > 2 and math.dist(flat[0], flat[-1]) < _OUTLINE_CLOSE_PT else flat)
    n = len(pts)
    if n < _PIECE_MIN_SEGS or not all(inside(q) for q in pts) or \
            all(axis_aligned(pts[k], pts[(k + 1) % n]) for k in range(n)):
        return None
    half = exact_sum(math.dist(pts[k], pts[(k + 1) % n]) for k in range(n)) / 2
    area = abs(polygon_area(pts))
    width = area / half if half else 0.0
    if not _OUTLINE_MIN_W_PT <= width <= min(_OUTLINE_MAX_W_PT, _OUTLINE_MAX_W_FRAC * diag) or \
            half < _PIECE_MIN_LENGTHS * width:
        return None
    return pts, area, half


def _outlined_pieces(graph: GraphOut, paths: list[Path], inside: Callable[[Point], bool]) -> list[LinePiece]:
    """Lines converted to outlines in pieces (w11093-031: each 1.4 pt line
    of Figure 19 is filled shapes of 4 to 219 edges, each a run of the
    line, every one overlapping the next at its ends): filled, unstroked
    single closed contours of 4 edges or more inside the plot, not all
    axis-parallel (no bars), each thin (its width, area over half its
    perimeter, within outlined_lines's limits, its half perimeter two
    widths or more), of one colour, joined into chains of pieces within a
    width of each other (their boxes).  A chain of two or more pieces of 40
    edges or more in all, spanning a fifth of the plot's width or height,
    is one outline: its centre line traced as outlined_lines does."""
    x0, y0, x1, y1 = graph["rect"]
    diag = math.hypot(x1 - x0, y1 - y0)
    by_colour: dict[RGB, list[tuple[Path, list[Point], Box, float, float]]] = {}
    for p in paths:
        piece = _thin_piece(p, inside, diag)
        if piece is None or p.fill_rgb is None:
            continue
        pts, area, half = piece
        by_colour.setdefault(p.fill_rgb, []).append((p, pts, bbox_of(pts), area, half))
    out: list[LinePiece] = []
    for rgb, pieces in by_colour.items():
        if len(pieces) < _PIECES_MIN:
            continue
        # chains: pieces whose boxes come within a width of each other
        w_all = exact_sum(a for *_, a, _h in pieces) / exact_sum(h for *_, h in pieces)
        reach = _PIECE_TOUCH_WIDTHS * w_all
        sets = DisjointSets(len(pieces))
        order = sorted(range(len(pieces)), key=lambda i: pieces[i][2][0])
        for a_i, i in enumerate(order):
            bi = pieces[i][2]
            for j in order[a_i + 1:]:
                bj = pieces[j][2]
                if bj[0] > bi[2] + reach:
                    break
                if bj[1] <= bi[3] + reach and bi[1] <= bj[3] + reach:
                    sets.union(i, j)
        for members in sets.groups():
            if len(members) < _PIECES_MIN or \
                    sum(len(pieces[i][1]) for i in members) < _OUTLINE_PLAIN_SEGS:
                continue
            box = (min(pieces[i][2][0] for i in members), min(pieces[i][2][1] for i in members),
                   max(pieces[i][2][2] for i in members), max(pieces[i][2][3] for i in members))
            if box[2] - box[0] < _OUTLINE_SPAN_FRAC * (x1 - x0) and box[3] - box[1] < _OUTLINE_SPAN_FRAC * (y1 - y0):
                continue
            width = exact_sum(pieces[i][3] for i in members) / exact_sum(pieces[i][4] for i in members)
            edges = [(q[k], q[(k + 1) % len(q)]) for i in members for q in (pieces[i][1],) for k in range(len(q))]
            line = trace_centre(edges, box, width)
            if line is None:
                continue
            out.append({"pts": line, "rgb": rgb, "dashed": False, "width": round(width, 2),
                        "idx": min(pieces[i][0].idx for i in members)})
    return out


def _runs(cs: list[float], spread: float) -> list[list[float]]:
    """Sorted values cut into runs, each spanning `spread` at most (a
    run whole while it can stay so: a new one where the next would make
    it wider)."""
    out: list[list[float]] = []
    for c in cs:
        if out and c - out[-1][0] <= spread:
            out[-1].append(c)
        else:
            out.append([c])
    return out


def trace_centre(edges: list[tuple[Point, Point]], box: Box, width: float) -> list[Point] | None:
    """The centre line of a long thin filled shape of the given edges
    (bounding box `box`, width `width`): see outlined_lines.  None when
    too few slices chain up, even with the slices that cross the shape
    more than once taken run by run (_trace)."""
    return _trace(edges, box, width, by_runs=False) or _trace(edges, box, width, by_runs=True)


def centre_across(q: Sequence[Point], box: Box, thick: float, width: float) -> list[Point]:
    """The centre line, left to right, of a thin outline q running along x
    (`thick`: its own width, `width`: the line's): traced, or from the
    middle of its left end to that of its right end."""
    ends = []
    for side in (box[0], box[2]):
        near = [v for v in q if abs(v[0] - side) <= width / 2]
        ends.append(mean_point(near))
    line = trace_centre(list(zip(q, [*q[1:], q[0]])), box, thick) or []
    if line and line[0][0] > line[-1][0]:
        line.reverse()
    return [ends[0], *(v for v in line if ends[0][0] < v[0] < ends[1][0]), ends[1]]


def _trace(edges: list[tuple[Point, Point]], box: Box, width: float, by_runs: bool) -> list[Point] | None:
    """trace_centre's tracing; `by_runs`: a slice crossing the shape
    twice, two crossings each time, gives both middles."""
    bx0, by0, bx1, by1 = box
    # the centre line: the middle of each slice across the shape - up
    # and down every half width where it is shallow, across where it is
    # steep (slices of 6 widths or less) - chained from one end, across
    # gaps of up to 12 widths (a steep run of steps, too wide both ways)
    step = 0.5 * width
    if max(bx1 - bx0, by1 - by0) > _OUTLINE_MAX_SLICES * step:
        return None                     # (never so many slices)
    mids = []
    for k in (0, 1):                    # 0: vertical slices at x; 1: level ones at y
        lo_b, hi_b = (bx0, bx1) if k == 0 else (by0, by1)
        vs = []
        v = lo_b + step / 2
        while v < hi_b:
            vs.append(v)
            v += step
        # each edge cuts only the slices between its ends (every slice
        # against every edge took minutes on 2602.03839v2-029's
        # outlines of thousands of edges)
        cuts: list[list[float]] = [[] for _ in vs]
        for a, b in edges:
            e0, e1 = (a[k], b[k]) if a[k] <= b[k] else (b[k], a[k])
            i = max(0, bisect.bisect_left(vs, e0))
            while i < len(vs) and vs[i] < e1:
                v = vs[i]
                if (a[k] - v) * (b[k] - v) < 0:
                    f = (v - a[k]) / (b[k] - a[k])
                    cuts[i].append(a[1 - k] + f * (b[1 - k] - a[1 - k]))
                i += 1
        for v, cs in zip(vs, cuts):
            # (by runs, each run of crossings close together: a slice may
            # cross the line where it rises and again where it falls -
            # Derex_Mesoudi_TICS_2020 page 3's density curve, a steep edge
            # 6 pt long met by level slices that also crossed its far
            # side, broke the chain there)
            runs = _runs(sorted(cs), _OUTLINE_SPREAD_WIDTHS * width)
            if len(runs) > 1 and not (by_runs and len(runs) == 2 and all(len(r) == 2 for r in runs)):
                continue
            for run in runs:
                c = (run[0] + run[-1]) / 2
                mids.append((v, c) if k == 0 else (c, v))
    if len(mids) < 3:
        return None
    cx, cy = (bx0 + bx1) / 2, (by0 + by1) / 2
    cur = max(mids, key=lambda q: math.hypot(q[0] - cx, q[1] - cy))
    left = set(range(len(mids)))
    left.discard(mids.index(cur))
    centre = [cur]
    # (the nearest slice found through cells of the 12 widths a step may
    # span: every slice against every other took minutes on
    # 2602.03839v2-029's long outlined curves)
    reach = _OUTLINE_REACH_WIDTHS * width
    grid: PointGrid[int] = PointGrid(reach)
    for k, q in enumerate(mids):
        grid.add(k, q[0], q[1])
    while left:
        best = None
        for k in grid.near(cur[0], cur[1]):
            if k in left:
                d = math.dist(mids[k], cur)
                if best is None or (d, k) < best:
                    best = (d, k)
        if best is None or best[0] > reach:
            break                       # (a stray slice off the line)
        m = best[1]
        left.discard(m)
        cur = mids[m]
        centre.append(cur)
    if len(centre) < _OUTLINE_FOUND_FRAC * len(mids) or len(centre) < 3:
        return None
    # the slices' middles wobble where the outline steps: averaged along
    # the trace over a width either way, the ends kept; then wiggles
    # within half a width are hidden in the line
    return simplify(_smooth(centre, width), max(SAME_POINT_PT, 0.5 * width))
