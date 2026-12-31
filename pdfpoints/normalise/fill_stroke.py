"""Fill and stroke drawn apart: a marker filled and then stroked as two
paths (Excel, Stata, LibreOffice, LaTeX, matplotlib) becomes one path
painted both ways, so that the marks stage meets one marker.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Set as AbstractSet

from ..context import PRODUCER
from ..geometry import (
    longer_side,
    median,
    mid_point,
    overlap_area,
    path_bbox,
    rect_area,
    rect_of,
    shorter_side,
    subpath_bbox,
    vertices,
)
from ..model import RGB, Box, PartKey, Path, Point, Seg, Segs, Subpath
from ..model.basic import DrawStyle
from ..shapes import classify_subpath
from ..spatial import PointGrid, SortedIndex

_RESTROKED_MIN = 20       # n9qCEP9fd2QoJRYZr-010: letters filled, then stroked too, twenty on the page or more (330)
_RESTROKED_PT = 0.08      # the stroke's contours beside the fill's by 0.08 pt at most (0.04)
_RESTROKED_EMS = 0.02     # or 0.02 of the letter's size
_LETTER_MAX_PT = 20.0     # letters up to 20 pt tall (5)
_LETTER_PARTS = 5         # of five contours or fewer (a percent sign: 5)
_LETTER_CURVES = 4        # a letter has four curves or more
_LETTER_DOT = 0.35        # a full stop: at most 0.35 of the letters' height (0.17)


def _restroked(a: Path, b: Path) -> bool:
    """Is b the outline of a stroked over it: filled, then stroked in its
    colour, as many contours in the same places, in any order?"""
    if not (a.fill and not a.stroke and b.stroke and not b.fill and b.idx == a.idx + 1 and a.fill_rgb == b.stroke_rgb) or \
            len(a.subpaths) != len(b.subpaths) or len(a.subpaths) > _LETTER_PARTS:
        return False
    u, v = (sorted(subpath_bbox(sp) for sp in p.subpaths) for p in (a, b))
    x0, y0, x1, y1 = path_bbox(a)
    near = max(_RESTROKED_PT, _RESTROKED_EMS * max(x1 - x0, y1 - y0))
    return max(x1 - x0, y1 - y0) <= _LETTER_MAX_PT and all(any(max(abs(p - q) for p, q in zip(c, d)) <= near for d in v) for c in u)


def bold_letters(paths: list[Path]) -> list[Path]:
    """Letters drawn as outlines, filled and then stroked too, to look bold
    (n9qCEP9fd2QoJRYZr-010, a Word chart: every letter twice, the second
    0.03 pt aside), are their fills: the strokes over them, and over the
    full stops between them, go.  Marker shapes keep their edges."""
    letters = {i for i, (a, b) in enumerate(zip(paths, paths[1:])) if _restroked(a, b)}
    sizes = [path_bbox(paths[i])[3] - path_bbox(paths[i])[1] for i in letters
             if sum(sp.segs.curves() for sp in paths[i].subpaths) >= _LETTER_CURVES and      # whole numbers
             classify_subpath(paths[i].subpaths[0]) is None]
    if len(sizes) < _RESTROKED_MIN:
        return paths
    dot = _LETTER_DOT * median(sizes)
    gone = {i + 1 for i in letters if len(paths[i].subpaths) > 1 or classify_subpath(paths[i].subpaths[0]) is None or
            path_bbox(paths[i])[3] - path_bbox(paths[i])[1] <= dot}
    return [p for i, p in enumerate(paths) if i not in gone]


def fill_stroke_pairs(paths: list[Path], text_parts: AbstractSet[PartKey] = frozenset()) -> list[Path]:
    """A shape filled, then stroked as a separate path of the very same
    outline (or stroked, then filled), drawn one right after the other, is
    one path painted both ways, when it is a marker shape (_marker_outline):
    in the first one's place (drawing step),
    with the filled one's outline, fill and stroke colours both
    (no.ntnu_inspera_146721987_149459097-037 draws each of its 11 700
    markers so; Excel does too).  Parts read as text are left alone.
    Returns the paths.  (_painted_twice finds the pairs; _one_marker
    decides.)"""
    out: list[Path] = []
    i, n = 0, len(paths)
    while i < n:
        a = paths[i]
        if i + 1 < n:
            b = paths[i + 1]
            if _painted_twice(a, b) and _one_ring(a, b, text_parts):
                # (the ring's fill is the marker: its two edges stroked add nothing)
                f, st = (a, b) if a.fill else (b, a)
                out.append(f.replace(idx=a.idx, stroke_rgb=st.stroke_rgb, style=st.style))
                i += 2
                continue
            if _painted_twice(a, b) and _one_marker(a, b, text_parts):
                f, st = (a, b) if a.fill else (b, a)
                out.append(f.replace(idx=a.idx, stroke=True, stroke_rgb=st.stroke_rgb,
                                     style=st.style, painted="fill and stroke"))
                i += 2
                continue
        out.append(a)
        i += 1
    return out


_HALF_MAX_PT = 30.0       # mpltest-fillstyles: a marker of two halves is 30 pt across or less (12)
_HALF_MAX_SEGS = 9        # each half 9 segments at most (a half disc: 4; a star: 7)
_HALF_THIN = 0.85         # one half's box at most 0.85 as wide as long (0.5; a thin diamond's: 0.83)
_HALF_OVERLAP = 0.5       # their boxes overlapping by under half the smaller's (a disc cut on the slant: 0.25; two bars on one foot: 1.0)
_HALF_CHORD = 0.35        # the side they share 0.35 of the marker's size or more (a star's: 0.38; a triangle's top half: 0.5)
_HALF_SAME_PT = 0.02      # their shared corners, and the markers' sizes, alike within 0.02 pt
_HALF_GRID_PT = 0.05      # their sides filed by their middles in cells of 0.05 pt (more than twice the tolerance; 2600821.2600841: thousands of discs on a few spots)
_CURVE = Segs([("c", (0.0, 0.0), (0.0, 0.0), (0.0, 0.0))]).kinds   # how a curve is noted among a subpath's kinds
_HALF_ALIKE = 2           # two such markers or more

_Edge = tuple[Point, Point]


def _around(sp: Subpath) -> list[tuple[Point, Seg]]:
    """A closed outline's segments, each with the point it starts at, the
    closing one written out."""
    out: list[tuple[Point, Seg]] = []
    at = sp.start
    for g in sp.segs:
        if math.dist(at, g[-1]) > _HALF_SAME_PT or g[0] == "c":
            out.append((at, g))
        at = g[-1]
    if math.dist(at, sp.start) > _HALF_SAME_PT:
        out.append((at, ("l", sp.start)))
    return out


def _same_edge(a: _Edge, b: _Edge) -> bool:
    """Are two sides one, whichever way each is drawn?"""
    return any(math.dist(a[0], u) <= _HALF_SAME_PT and math.dist(a[1], v) <= _HALF_SAME_PT for u, v in (b, b[::-1]))


def _joined(a: list[tuple[Point, Seg]], b: list[tuple[Point, Seg]], key: _Edge) -> Subpath | None:
    """The outline round two halves, less the side `key` they share."""
    def rest(r: list[tuple[Point, Seg]]) -> list[tuple[Point, Seg]]:
        k = next(i for i, (at, g) in enumerate(r) if g[0] == "l" and _same_edge((at, g[-1]), key))
        return r[k + 1:] + r[:k]
    u, v = rest(a), rest(b)
    if not u or not v:
        return None
    if math.dist(u[-1][1][-1], v[0][0]) > 2 * _HALF_SAME_PT:
        # (both drawn the same way round the side: the second backwards)
        v = [(g[-1], ("c", g[2], g[1], at) if g[0] == "c" else ("l", at)) for at, g in reversed(v)]
    if math.dist(u[-1][1][-1], v[0][0]) > 2 * _HALF_SAME_PT or math.dist(v[-1][1][-1], u[0][0]) > 2 * _HALF_SAME_PT:
        return None
    ring = u + v
    # (the shared side's ends midway along straight edges are no corners)
    kept: list[tuple[Point, Seg]] = []
    for at, g in ring:
        if kept and g[0] == "l" and kept[-1][1][0] == "l" and _in_line(kept[-1][0], at, g[-1]):
            kept[-1] = (kept[-1][0], g)
        else:
            kept.append((at, g))
    if len(kept) > 1 and kept[0][1][0] == "l" and kept[-1][1][0] == "l" and _in_line(kept[-1][0], kept[0][0], kept[0][1][-1]):
        kept[-1] = (kept[-1][0], kept[0][1])
        del kept[0]
    return Subpath(kept[0][0], Segs([g for _, g in kept]), True)


def _in_line(a: Point, b: Point, c: Point) -> bool:
    """Is b on the straight line from a to c, within the shared corners' tolerance?"""
    n = math.dist(a, c)
    return n > 0 and abs((c[0] - a[0]) * (b[1] - a[1]) - (c[1] - a[1]) * (b[0] - a[0])) / n <= _HALF_SAME_PT and \
        math.dist(a, b) + math.dist(b, c) <= n + _HALF_SAME_PT


def half_markers(paths: list[Path], text_parts: AbstractSet[PartKey] = frozenset()) -> list[Path]:
    """Markers drawn as two halves, one filled, the other left open or in
    another colour (matplotlib's fillstyle left, right, top, bottom:
    mpltest-fillstyles): two outlined shapes sharing one side and touching
    no other so, which together outline a marker, two such markers or more
    of one size.  Each becomes one path, in the filled half's place and
    colour."""
    boxes: dict[int, Box] = {}
    for i, p in enumerate(paths):
        if not p.stroke or len(p.subpaths) != 1:
            continue
        sp = p.subpaths[0]
        if not 2 <= len(sp.segs) <= _HALF_MAX_SEGS or (p.idx, 0) in text_parts:
            continue
        # (an open half may leave out the shared side: a hexagon's)
        b = subpath_bbox(sp)
        if 1 < longer_side(b) <= _HALF_MAX_PT:
            boxes[i] = b
    thin = {i for i, b in boxes.items() if shorter_side(b) <= _HALF_THIN * longer_side(b)}
    if len(thin) < _HALF_ALIKE:
        return paths
    # (a closed outline of curves alone, a circle, has no side to share:
    # apiace-msr2024-apistic-007's 173 000)
    held = {i: (_around(sp), b) for i, b in boxes.items() if (sp := paths[i].subpaths[0]).segs.kinds.strip(_CURVE) or
            math.dist(sp.start, sp.segs[-1][-1]) > _HALF_SAME_PT}
    # (the long sides, filed by their middles)
    sides: list[tuple[int, _Edge]] = []
    grid: PointGrid[tuple[int, tuple[Point, Point]]] = PointGrid(_HALF_GRID_PT)
    for i, (r, b) in held.items():
        for at, g in r:
            if g[0] == "l" and math.dist(at, g[-1]) >= _HALF_CHORD * longer_side(b):
                grid.add((i, (at, g[-1])), (at[0] + g[-1][0]) / 2, (at[1] + g[-1][1]) / 2)
                sides.append((i, (at, g[-1])))

    def partners(i: int, side: _Edge) -> list[int]:
        near = grid.near((side[0][0] + side[1][0]) / 2, (side[0][1] + side[1][1]) / 2)
        # (two are as good as more, neither being a half then:
        # 2600821.2600841's 609 markers on one spot)
        return list(itertools.islice((k for k, other in near if k != i and _same_edge(side, other)), 2))
    shared: dict[int, list[tuple[int, _Edge]]] = {}
    for i, side in sides:
        for k in partners(i, side):
            shared.setdefault(i, []).append((k, side))
    pairs: dict[tuple[str, float], list[tuple[int, int, Subpath]]] = {}
    for i in sorted(shared):
        k, key = shared[i][0]
        if k < i or len(shared[i]) != 1 or len(shared[k]) != 1 or not thin & {i, k}:
            continue
        a, c = paths[i], paths[k]
        if not (a.fill or c.fill) or (a.fill and c.fill and a.fill_rgb == c.fill_rgb) or a.stroke_rgb != c.stroke_rgb:
            continue
        # (one on each side of it: not two bars on one foot, the lower drawn
        # over the higher - 2505.02346v1-006's run times on two machines)
        (ba, bc) = held[i][1], held[k][1]
        if overlap_area(ba, bc) > _HALF_OVERLAP * min(rect_area(ba), rect_area(bc)):
            continue
        whole = _joined(held[i][0], held[k][0], key)
        mark = classify_subpath(whole) if whole is not None else None
        if whole is None or mark is None or mark.shape == "rectangle" or \
                math.dist(*key) < _HALF_CHORD * mark.size:
            continue
        pairs.setdefault((mark.shape, round(mark.size, 1)), []).append((i, k, whole))
    made: dict[int, Path] = {}
    gone: set[int] = set()
    for alike in pairs.values():
        if len(alike) < _HALF_ALIKE:
            continue
        for i, k, whole in alike:
            i, k = (i, k) if paths[i].fill else (k, i)
            made[i] = paths[i].replace(subpaths=[whole])
            gone.add(k)
    return [made.get(i, p) for i, p in enumerate(paths) if i not in gone] if made else paths


_PLUS_BAR_ASPECT = 1.5    # pdf-stress seed 21, f8b1b270fab6: each bar of a plus 1.5 times as long as wide or more (2.3)
_PLUS_ALIKE_PT = 0.05     # the two alike, crossing at their middles, within 0.05 pt (0.004)


def crossed_bars(paths: list[Path], text_parts: AbstractSet[PartKey] = frozenset()) -> list[Path]:
    """A plus sign as two filled bars drawn one after the other, one level
    and one upright, alike, crossing at their middles, is two strokes
    (pdf-stress seed 21's f8b1b270fab6: Ghostscript's outlines of base R's
    plus markers)."""
    out = list(paths)
    pluses: list[tuple[float, float, RGB]] = []
    for i, (a, b) in enumerate(zip(paths, paths[1:])):
        if not (a.fill and b.fill) or a.stroke or b.stroke or b.idx != a.idx + 1 or a.fill_rgb != b.fill_rgb or \
                a.fill_rgb is None or len(a.subpaths) != 1 or len(b.subpaths) != 1 or out[i] is not a:
            continue
        r, q = rect_of(a.subpaths[0]), rect_of(b.subpaths[0])
        if r is None or q is None or (a.idx, 0) in text_parts or (b.idx, 0) in text_parts:
            continue
        w, h = r[2] - r[0], r[3] - r[1]
        if max(w, h) > _MARKER_MAX_PT or max(w, h) < _PLUS_BAR_ASPECT * min(w, h) or \
                abs(q[2] - q[0] - h) > _PLUS_ALIKE_PT or abs(q[3] - q[1] - w) > _PLUS_ALIKE_PT or \
                abs(q[0] + q[2] - r[0] - r[2]) > 2 * _PLUS_ALIKE_PT or abs(q[1] + q[3] - r[1] - r[3]) > 2 * _PLUS_ALIKE_PT:
            continue
        out[i], out[i + 1] = _middle_line(a, r), _middle_line(b, q)
        pluses.append(((r[0] + r[2]) / 2, (r[1] + r[3]) / 2, a.fill_rgb))
    return _bars_through(out, pluses, text_parts) if len(pluses) >= _PLUSES_MIN else out


_PLUSES_MIN = 3           # error bars looked for behind three pluses of filled bars or more (150)
_THROUGH_ASPECT = 4.0     # each four times as long as wide or more (its plus 9)


def _bars_through(paths: list[Path], pluses: list[tuple[float, float, RGB]], text_parts: AbstractSet[PartKey]) -> list[Path]:
    """The error bars of pluses drawn as filled bars are filled bars too:
    each thin one of a plus's colour, its middle line through the plus's
    middle, is a stroke (pdf-stress's errbars-ggplot2-svglite-da76fbc3c114,
    printed through two PDF writers)."""
    at = {"v": SortedIndex(pluses, key=lambda m: m[0]), "h": SortedIndex(pluses, key=lambda m: m[1])}
    out = list(paths)
    for i, p in enumerate(paths):
        if not p.fill or p.stroke or len(p.subpaths) != 1 or (p.idx, 0) in text_parts or (r := rect_of(p.subpaths[0])) is None:
            continue
        w, h = r[2] - r[0], r[3] - r[1]
        if max(w, h) < _THROUGH_ASPECT * min(w, h):
            continue
        k, mid, lo, hi = ("v", (r[0] + r[2]) / 2, r[1], r[3]) if h > w else ("h", (r[1] + r[3]) / 2, r[0], r[2])
        if any(rgb == p.fill_rgb and lo < (y if k == "v" else x) < hi
               for x, y, rgb in at[k].between(mid - _PLUS_ALIKE_PT, mid + _PLUS_ALIKE_PT)):
            out[i] = _middle_line(p, r)
    return out


_ARROW_WIDE_PT = 1.5      # an arrow's lines as outlines: 1.5 pt wide or less (pdf-stress seed 21, 4d8767b227a3: 0.2; seed 21, f8b1b270fab6: 0.8)
_ARROW_THIN = 4.0         # each four times as long as wide or more (5)
_ARROW_HEADS_FRAC = 0.05  # its two head strokes of one length within 5% (0)
_ARROW_HEAD_MAX = 0.5     # and half its shaft or less (0.1)


def arrow_strokes(paths: list[Path]) -> list[Path]:
    """An arrow drawn as three filled slivers one after the other, its shaft
    and the two strokes of its head meeting it at the tip, is three strokes
    (pdf-stress seed 21's 4d8767b227a3: a note's arrow, its shaft's outline
    read as a line of data)."""
    out = list(paths)
    for i in range(len(paths) - 2):
        three = paths[i:i + 3]
        if any(not p.fill or p.stroke or len(p.subpaths) != 1 or p.fill_rgb != three[0].fill_rgb
               for p in three):
            continue
        lines = [_sliver(p) for p in three]
        if any(ln is None for ln in lines):
            continue
        (a, b, w), *heads = [ln for ln in lines if ln is not None]
        long_, (h1, h2) = math.dist(a, b), [math.dist(p, q) for p, q, _ in heads]
        if abs(h1 - h2) > _ARROW_HEADS_FRAC * max(h1, h2) + w or max(h1, h2) > _ARROW_HEAD_MAX * long_ or \
                not any(all(min(math.dist(tip, p), math.dist(tip, q)) <= w for p, q, _ in heads) for tip in (a, b)):
            continue
        for k, ln in enumerate(lines):
            if ln is not None:
                out[i + k] = _stroke(three[k], ln[0], ln[1], ln[2])
    return out


def _sliver(p: Path) -> tuple[Point, Point, float] | None:
    """The middle line of a filled thin four-cornered shape, and its width."""
    if p.subpaths[0].segs.has_curves():
        return None
    v = vertices(p.subpaths[0])
    if len(v) == 5 and math.dist(v[0], v[4]) <= _SAME_OUTLINE_PT:
        v = v[:4]
    if len(v) != 4:
        return None
    if math.dist(v[0], v[1]) > math.dist(v[1], v[2]):
        v = [*v[1:], v[0]]
    w, long_ = math.dist(v[0], v[1]), math.dist(v[1], v[2])
    if w > _ARROW_WIDE_PT or long_ < _ARROW_THIN * w or abs(math.dist(v[2], v[3]) - w) > _SAME_OUTLINE_PT + w / 10:
        return None
    return ((v[0][0] + v[1][0]) / 2, (v[0][1] + v[1][1]) / 2), ((v[2][0] + v[3][0]) / 2, (v[2][1] + v[3][1]) / 2), w


def _stroke(p: Path, a: Point, b: Point, width: float) -> Path:
    """Filled path p as a stroke from a to b."""
    segs: list[Seg] = [("l", b)]
    return p.replace(subpaths=[Subpath(a, Segs(segs), False)], fill=False, stroke=True, stroke_rgb=p.fill_rgb,
                     style=DrawStyle(width, 0, 0))


def _middle_line(p: Path, r: Box) -> Path:
    """A filled bar as the stroke along its middle."""
    x, y = mid_point(r)
    level = r[2] - r[0] > r[3] - r[1]
    ends = ((r[0], y), (r[2], y)) if level else ((x, r[1]), (x, r[3]))
    return _stroke(p, ends[0], ends[1], shorter_side(r))


def _painted_twice(a: Path, b: Path) -> bool:
    """The detector: paths drawn one right after the other, one filled and
    the other stroked."""
    return b.idx == a.idx + 1 and a.fill != b.fill and a.stroke != b.stroke and a.fill != a.stroke


def _one_marker(a: Path, b: Path, text_parts: AbstractSet[PartKey]) -> bool:
    """The decision on such a pair: the same outline (_same_outline), of
    one marker shape (_marker_outline), no part of it read as text."""
    return (_same_outline(a, b) and _marker_outline(a)
            and not any((p.idx, k) in text_parts for p in (a, b) for k in range(len(p.subpaths))))


_RING_CENTRE_FRAC = 0.05  # a ring's two circles on one middle within 5% of the outer (2020.01.30.927558.full-029: 0.2%)
_RING_INNER_FRAC = 0.5    # the inner half the outer or more (2020.01.30.927558.full-029: 0.84)


def _one_ring(a: Path, b: Path, text_parts: AbstractSet[PartKey]) -> bool:
    """Is such a pair an open circle converted to its outline - the ring
    between two circles on one middle - filled and then stroked, both
    written the very same way?  2020.01.30.927558.full-029's 13 000 open
    circles gave three points each: the ring filled, its inner edge and its
    outer edge stroked."""
    if len(a.subpaths) != 2 or len(b.subpaths) != 2 or any(
            p.start != q.start or p.segs != q.segs for p, q in zip(a.subpaths, b.subpaths)):
        return False
    c, d = (classify_subpath(sp) for sp in a.subpaths)
    if c is None or d is None or c.shape != "circle" or d.shape != "circle":
        return False
    small, big = sorted((c, d), key=lambda k: k.size)
    return (big.size <= _MARKER_MAX_PT and small.size >= _RING_INNER_FRAC * big.size and
            max(abs(c.cx - d.cx), abs(c.cy - d.cy)) <= _RING_CENTRE_FRAC * big.size and
            not any((p.idx, k) in text_parts for p in (a, b) for k in (0, 1)))


_MARKER_MAX_PT = 20          # only marker-sized shapes (bars and frames are left as drawn)
_SAME_OUTLINE_PT = 0.01      # one marker outline: centre, size, width and height within 0.01 pt


def _marker_outline(p: Path) -> bool:
    """Is path p one closed marker shape, at most 20 pt (a circle, square,
    triangle, diamond ...: classify_subpath)?  A bar, a frame or a tick's
    rectangle filled and stroked apart is left as drawn: the analysis of
    axes and bars reads such pairs as they are (S1383762124002030-p6-7)."""
    if len(p.subpaths) != 1:
        return False
    c = classify_subpath(p.subpaths[0])
    return c is not None and c.shape not in ("rectangle",) and c.size <= _MARKER_MAX_PT


def _same_outline(a: Path, b: Path) -> bool:
    """Are paths a and b one marker's outline: one subpath each, read as the
    same marker shape (classify_subpath) whose centre, size, width and
    height agree within 0.01 pt?  The same test as the symbols'
    merge_fill_outline (same shape, place and size) but held to 0.01 pt,
    so it joins only what that step joined.  Programs write one outline in
    several ways: Stata's fill and stroke a few millionths of a point
    apart, the stroke left open (monotonicity-025's 9 900 dots); the
    stroke closed by a last segment back to its start where the fill
    closes itself (swed-bank's and horowitz2014-004's diamonds); a
    rounded square's stroke starting at another corner (2308.16729-015,
    read as a circle).  Squares only when written the very same way."""
    if len(a.subpaths) != 1 or len(b.subpaths) != 1:
        return False
    p, q = a.subpaths[0], b.subpaths[0]
    if p.start == q.start and p.segs == q.segs and p.closed == q.closed:
        return True                      # (the very same outline)
    ca, cb = classify_subpath(p), classify_subpath(q)
    if ca is None or cb is None or ca.shape != cb.shape or ca.shape == "square":
        # (a square written two ways may be a heat map's cell, filled then
        # framed: 2407.03385v3's page 21, whose cells joined so were no
        # tiles but bars; the symbols' merge_fill_outline joins square
        # markers)
        return False
    tol = max(_SAME_OUTLINE_PT, PRODUCER.tolerance_pt)    # (the producer's own: context.PRODUCER)
    return (abs(ca.cx - cb.cx) <= tol and abs(ca.cy - cb.cy) <= tol and
            abs(ca.size - cb.size) <= tol and abs((ca.w or 0.0) - (cb.w or 0.0)) <= tol and
            abs((ca.h or 0.0) - (cb.h or 0.0)) <= tol)
