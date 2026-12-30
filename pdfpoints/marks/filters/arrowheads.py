"""Triangles that are the heads of arrows."""

from __future__ import annotations

import math
from collections.abc import Iterator
from typing import Callable

from ...geometry import (
    axis_aligned,
    exact_sum,
    line_strokes,
    single_line,
    vertices,
)
from ...model import Box, Path, Point, Symbol
from ...parts import upright_rect
from ...spatial import BoxGrid
from .drawn import FRAME_MIN_PT

_ARROW_CELL_PT = 5.0      # symbols filed in cells of 5 pt
_SHAFT_REACH_SIZES = 0.7  # a shaft starts within 0.7 of the triangle's size of its centre
_SHAFT_ANGLE_DEG = 25     # and points through its farthest corner within 25 degrees
_ELBOW_SEGS = 6           # a shaft with bends: six pieces at most (cellBiologyByTheNumbersJuly2015-174: 3 and 6)
_ELBOW_BASE_SIZES = 0.25  # and it ends at the head's base, a quarter of its size from its middle or more (0.42; a line through markers 0)
_SHAFT_END_MIN_PT = 1.0   # no symbol at the shaft's other end: within 1 pt
_SHAFT_END_SIZES = 0.7    # or 0.7 of that symbol's size
_SHAFT_END_PT = 5         # (symbols looked for within 5 pt of the end)
_SHAFT_THIN = 4           # a shaft filled as a rectangle: 4 times as long as wide or more
_SHAFT_SLANT_FRAC = 0.45  # a slanted shaft: under 0.45 of the head's size wide,
_SHAFT_PARALLEL = 0.02    # its long sides parallel (sine of the angle between them under 0.02)
_LINE_HEAD_SIZES = 4      # an axis's arrowhead: on a straight line 4 times its size or longer (RankPseudo-RankIndependentObs-282)
_LINE_HEAD_TIP_FRAC = 0.25  # its tip within 0.25 of its size of the line's end
_LINE_HEAD_OFF_FRAC = 0.2   # its middle within 0.2 of its size of the line


_FROM_FRAME_PT = 2.5  # a slanted shaft starts on it, within 2.5 pt of its edge


def _frames(paths: list[Path]) -> list[Box]:
    """The boxes of stroked closed upright rectangles 10 pt across or
    more: the frames callouts are written in (a filled box with no stroke
    is no frame: ITRS_2011ExecSum-031's yellow notes, their borders
    dashed, the arrow from one to the 2005 triangle that point's line)."""
    out = []
    for p in paths:
        if not p.stroke:
            continue
        for sp in p.subpaths:
            b = upright_rect(sp)
            if b is not None and min(b[2] - b[0], b[3] - b[1]) >= FRAME_MIN_PT:
                out.append(b)
    return out


def _from_box(shaft: tuple[Point, Point], head: Point, frames: list[Box]) -> bool:
    """Whether a slanted shaft's free end (the one away from the head)
    lies on a frame's edge, within 2.5 pt: an arrow from a callout - a
    slanted bar ending at a marker otherwise is a line to it
    (ITRS_2011ExecSum-031's 2005 triangle)."""
    a, b = shaft
    end = a if math.dist(a, head) > math.dist(b, head) else b
    return any(f[0] - _FROM_FRAME_PT <= end[0] <= f[2] + _FROM_FRAME_PT and
               f[1] - _FROM_FRAME_PT <= end[1] <= f[3] + _FROM_FRAME_PT and
               min(abs(end[0] - f[0]), abs(end[0] - f[2]), abs(end[1] - f[1]), abs(end[1] - f[3])) <= _FROM_FRAME_PT
               for f in frames)


def _thin_shaft(q: list[Point], size: float) -> Iterator[tuple[Point, Point]]:
    """The centre line (end, end) of a slanted four-cornered shaft under
    0.35 of a head's size wide, 4 times as long or more, its long sides
    parallel; nothing for any other shape."""
    e1, e2 = math.dist(q[0], q[1]), math.dist(q[1], q[2])
    if min(e1, e2) <= 0 or max(e1, e2) < _SHAFT_THIN * min(e1, e2) or min(e1, e2) > _SHAFT_SLANT_FRAC * size:
        return
    a, b, c, d = (q[0], q[1], q[2], q[3]) if e1 < e2 else (q[1], q[2], q[3], q[0])
    s1 = (d[0] - a[0], d[1] - a[1])
    s2 = (c[0] - b[0], c[1] - b[1])
    if abs(s1[0] * s2[1] - s1[1] * s2[0]) > _SHAFT_PARALLEL * math.hypot(*s1) * math.hypot(*s2):
        return
    yield (((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), ((c[0] + d[0]) / 2, (c[1] + d[1]) / 2))


_SAME_SPOT_SIZES = 0.1    # a marker on a line's vertex, and of one size with another: within a tenth of its size (6ee5deb8ffbd: 0.0)


def _own_shafts(s: Symbol, p: Path, frames: Callable[[], list[Box]]) -> Iterator[tuple[Point, Point]]:
    """The thin filled four-sided pieces of a head's own path, an arrow
    filled as one shape, as (end, end)."""
    for sp in p.subpaths:
        if sp.segs.has_curves() or len(sp.segs) not in (3, 4):
            continue
        q = vertices(sp)
        if len(q) != 4:
            continue
        e1, e2 = math.dist(q[0], q[1]), math.dist(q[1], q[2])
        if min(e1, e2) <= 0 or max(e1, e2) < _SHAFT_THIN * min(e1, e2):
            continue
        # (upright or level: a slanted bar ending at a marker is a
        # line to it, ITRS_2011ExecSum-031's 2005 triangle - unless
        # far thinner than the head, its sides parallel
        # Employee_Retention_and_Turnover-239's callout arrows, 1.1 to 1.5
        # pt shafts under 3.7 pt heads)
        if not all(abs(u[0] - v[0]) < 1e-3 or abs(u[1] - v[1]) < 1e-3 for u, v in zip(q, q[1:] + q[:1])):
            d1 = (q[1][0] - q[0][0], q[1][1] - q[0][1])
            d3 = (q[2][0] - q[3][0], q[2][1] - q[3][1])
            if min(e1, e2) > _SHAFT_SLANT_FRAC * s.size or \
                    abs(d1[0] * d3[1] - d1[1] * d3[0]) > _SHAFT_PARALLEL * math.hypot(*d1) * math.hypot(*d3) or \
                    not any(_from_box(e, (s.cx, s.cy), frames()) for e in _thin_shaft(q, s.size)):
                continue
        if e1 < e2:     # the short sides q0-q1 and q2-q3
            yield (((q[0][0] + q[1][0]) / 2, (q[0][1] + q[1][1]) / 2),
                   ((q[2][0] + q[3][0]) / 2, (q[2][1] + q[3][1]) / 2))
        else:
            yield (((q[1][0] + q[2][0]) / 2, (q[1][1] + q[2][1]) / 2),
                   ((q[3][0] + q[0][0]) / 2, (q[3][1] + q[0][1]) / 2))


def drop_arrowheads(symbols: list[Symbol], paths: list[Path], arrows: list[tuple[Point, Point, Point, float]] | None = None) -> list[Symbol]:
    """Triangles that are the heads of arrows pointing at points
    (1356058.1356080-007: arrows from the labels "-O1" ... "-Os" to the '+'
    markers, each a 6 pt shaft and an open triangle) are no points: a
    triangle with a separate straight stroked shaft, drawn within two paths
    of it, or a thin upright or level filled rectangle in its own path (4
    times as long as wide or more: an arrow filled as one shape), one end of the shaft within 0.7 of its size of the triangle's
    centre, the shaft at least as long as the triangle is big, pointing
    through it to its farthest corner (within 25 degrees), and no symbol at
    the shaft's other end (a line joining markers leads to another one).
    Each arrow (tip, unit direction, free end, head size) is added to
    `arrows`, for labelling the point it points at."""
    by_idx = {p.idx: p for p in paths}
    tri = [s for s in symbols if s.shape == "triangle"]
    if not tri:
        return symbols
    near: BoxGrid[int] = BoxGrid(_ARROW_CELL_PT)
    for i, s in enumerate(symbols):
        near.add(i, (s.cx, s.cy, s.cx, s.cy))
    gone = set()
    # (the frames, read only when a slanted shaft asks: most pages have none)
    known: list[list[Box]] = []

    def frames() -> list[Box]:
        if not known:
            known.append(_frames(paths))
        return known[0]

    def joins_others(p: Path, s: Symbol) -> bool:
        """Has a line in pieces another marker like s on one of its
        vertices: a data line leaving the plot between its points
        (pdf-stress seed 13's 6ee5deb8ffbd)?"""
        reach = _SAME_SPOT_SIZES * s.size
        return any(o is not s and o.rgb == s.rgb and abs(o.size - s.size) <= reach and
                   any(math.dist(q, (o.cx, o.cy)) <= reach for sp in p.subpaths for q in vertices(sp)) for o in tri)

    def shafts(s: Symbol) -> Iterator[tuple[Point, Point]]:
        """Straight stroked lines drawn within two paths of the head, and
        thin filled rectangles in the head's own path (an arrow filled as
        one shape: pgag090_supplementary_data-003's arrows round its heat
        maps, a 1 pt bar and a triangle), as (end, end)."""
        for d in (-2, -1, 1, 2):
            p = by_idx.get(s.idx + d)
            if p is None:
                continue
            # (an outlined triangle and a line in another colour: a marker
            # beside an axis line - pdf-stress seed 13's cbfaa62c9902)
            if p.stroke and not p.fill and not s.filled and p.stroke_rgb != s.rgb:
                continue
            if len(p.subpaths) != 1:
                # (a stroked path of many lines may end in the shaft: gordon_
                # cpu-014's axes, ticks and the "Predicted" arrow's shaft all
                # one path - its lines starting by the head)
                if p.stroke and not p.fill:
                    c = (s.cx, s.cy)
                    if joins_others(p, s):
                        continue
                    for sp in p.subpaths:
                        seg = None if sp.closed else single_line(sp)
                        if seg is not None and min(math.dist(seg[0], c), math.dist(seg[1], c)) <= \
                                _SHAFT_REACH_SIZES * s.size:
                            yield seg
                continue
            sp = p.subpaths[0]
            if p.fill and not p.stroke:
                # (or a thin slanted shaft filled in a path of its own, drawn
                # next to the head: that page's survival-curve callouts)
                q = vertices(sp)
                if not sp.segs.has_curves() and len(q) == 4 and \
                        not all(abs(u[0] - v[0]) < 1e-3 or abs(u[1] - v[1]) < 1e-3 for u, v in zip(q, q[1:] + q[:1])):
                    yield from (e for e in _thin_shaft(q, s.size) if _from_box(e, (s.cx, s.cy), frames()))
                continue
            if not p.stroke or p.fill:
                continue
            seg = None if sp.closed else single_line(sp)
            if seg is not None:
                yield seg
            elif not sp.closed and s.filled and p.stroke_rgb == s.rgb and len(sp.segs) <= _ELBOW_SEGS and not joins_others(p, s):
                # (or an elbow, level and upright, its last leg into the head:
                # the arrows of the diagrams in cellBiologyByTheNumbersJuly2015-
                # 174's plot)
                q = list(dict.fromkeys(vertices(sp)))
                if len(q) > 2 and axis_aligned(q[0], q[1]) and axis_aligned(q[-1], q[-2]):
                    yield from (e for e in ((q[0], q[1]), (q[-1], q[-2]))
                                if _ELBOW_BASE_SIZES * s.size <= math.dist(e[0], (s.cx, s.cy)) <= _SHAFT_REACH_SIZES * s.size)
        p = by_idx.get(s.idx)
        if p is not None and p.fill and len(p.subpaths) > 1:
            yield from _own_shafts(s, p, frames)

    # (the long straight strokes, read only when a head has no shaft of
    # its own: most pages have no triangles)
    long_lines: list[list[tuple[Path, tuple[Point, Point]]]] = []

    def lines() -> list[tuple[Path, tuple[Point, Point]]]:
        if not long_lines:
            long_lines.append(list(line_strokes(paths, open_only=True)))
        return long_lines[0]

    for s in tri:
        size = s.size
        if _line_end_head(s, by_idx, lines):
            gone.add(id(s))
            continue
        for a, b in shafts(s):
            if math.dist(a, b) < size:
                continue
            if math.dist(b, (s.cx, s.cy)) < math.dist(a, (s.cx, s.cy)):
                a, b = b, a                          # a: the end at the head
            if math.dist(a, (s.cx, s.cy)) > _SHAFT_REACH_SIZES * size:
                continue
            p_head = by_idx.get(s.idx)
            corners = vertices(p_head.subpaths[0]) if p_head else []
            tip = a
            if corners:
                tip = max(corners, key=lambda q: math.dist(q, b))
                v1 = (a[0] - b[0], a[1] - b[1])
                v2 = (tip[0] - b[0], tip[1] - b[1])
                n1, n2 = math.hypot(*v1), math.hypot(*v2)
                if n1 == 0 or n2 == 0 or \
                        (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2) < math.cos(math.radians(_SHAFT_ANGLE_DEG)):
                    continue
            if any(symbols[i] is not s and
                   math.dist((symbols[i].cx, symbols[i].cy), b) <= max(_SHAFT_END_MIN_PT, _SHAFT_END_SIZES * symbols[i].size)
                   for i in near.near((b[0] - _SHAFT_END_PT, b[1] - _SHAFT_END_PT, b[0] + _SHAFT_END_PT, b[1] + _SHAFT_END_PT))):
                continue
            gone.add(id(s))
            if arrows is not None:
                L = math.dist(b, tip) or 1.0
                arrows.append((tip, ((tip[0] - b[0]) / L, (tip[1] - b[1]) / L), b, size))
            break
    if arrows is not None:
        arrows += _drawn_arrows(paths, {s.idx for s in tri}, frames)
    return [s for s in symbols if id(s) not in gone]


def _line_end_head(s: Symbol, by_idx: dict[int, Path], lines: Callable[[], list[tuple[Path, tuple[Point, Point]]]]) -> bool:
    """Is triangle `s` the arrowhead at the end of a long straight line (an
    axis drawn as an arrow: RankPseudo-RankIndependentObs-282's x and y
    axes, each head with a stub shorter than itself drawn next to it, the
    axis line long before)?  The line is 4 times the head's size or longer
    and runs under the head: the head's middle within 0.2 of its size of
    the line, short of its end, and its tip - the corner farthest from the
    line's other end - within 0.25 of its size of that end.  (A marker on
    a line's end is centred on it: its tip stands beyond.)  An outlined
    head is in the line's colour: pdf-stress seed 13's cbfaa62c9902, open triangles of
    the data at the corners of plots with open axes."""
    p = by_idx.get(s.idx)
    if p is None or not p.subpaths:
        return False
    corners = vertices(p.subpaths[0])
    size = s.size
    if not corners or size <= 0:
        return False
    c = (s.cx, s.cy)
    for shaft, (a, b) in lines():
        L = math.dist(a, b)
        if L < _LINE_HEAD_SIZES * size or (not s.filled and shaft.stroke_rgb != s.rgb):
            continue
        for far, end in ((a, b), (b, a)):
            if math.dist(end, c) > size:
                continue
            u = ((end[0] - far[0]) / L, (end[1] - far[1]) / L)
            along = (c[0] - far[0]) * u[0] + (c[1] - far[1]) * u[1]
            off = abs((c[0] - far[0]) * u[1] - (c[1] - far[1]) * u[0])
            tip = max(corners, key=lambda q: math.dist(q, far))
            if off <= _LINE_HEAD_OFF_FRAC * size and along < L and \
                    math.dist(tip, end) <= _LINE_HEAD_TIP_FRAC * size:
                return True
    return False


def _drawn_arrows(paths: list[Path], seen: set[int], frames: Callable[[], list[Box]]) -> list[tuple[Point, Point, Point, float]]:
    """Arrows filled as one path of a thin slanted shaft and a triangular
    head that made no symbol (Employee_Retention_and_Turnover-239's "RJP
    Nurses" callout: the shaft drawn first): (tip, unit direction, free
    end, head size) each."""
    out = []
    for p in paths:
        if not p.fill or p.idx in seen or len(p.subpaths) != 2:
            continue
        heads = [vertices(sp) for sp in p.subpaths if len(vertices(sp)) == 3 and not sp.segs.has_curves()]
        quads = [vertices(sp) for sp in p.subpaths if len(vertices(sp)) == 4 and not sp.segs.has_curves()]
        if len(heads) != 1 or len(quads) != 1:
            continue
        h = heads[0]
        c = (exact_sum(q[0] for q in h) / 3, exact_sum(q[1] for q in h) / 3)
        size = max(math.dist(u, v) for u in h for v in h)
        for a, b in _thin_shaft(quads[0], size):
            if not _from_box((a, b), c, frames()):
                continue
            if math.dist(b, c) < math.dist(a, c):
                a, b = b, a
            if math.dist(a, c) > _SHAFT_REACH_SIZES * size or math.dist(a, b) < size:
                continue
            tip = max(h, key=lambda q: math.dist(q, b))
            L = math.dist(b, tip) or 1.0
            out.append((tip, ((tip[0] - b[0]) / L, (tip[1] - b[1]) / L), b, size))
    return out
