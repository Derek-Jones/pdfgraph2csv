"""Strokes drawn as their filled outlines - by Illustrator, Distiller, cairo,
Ghostscript or matplotlib's violins - told from other filled shapes and read
as strokes again: every form of them is recognised here, once.

  thin_stroke     a thin upright or level bar, its ends butt, square or round
  slanted_stroke  a short stroke in any direction, 4 to 8 corners
  long_strokes    the two sides of a long band (a panel's border)
  ring_box        a rectangle's outline as a band; paired_rings: several
  as_strokes      the page's paths with each thin bar a stroke again
  pen_strokes     the same, short pieces and projecting ends seen to

A page is not rewritten so for good: the same thin rectangle is a bar, a
tick mark or a minus sign to other steps, so each asks for the form it
needs.  (Curves drawn as outlines are traced in charts.lines.outlined,
which needs the plot box.)
"""

from __future__ import annotations

import math

from .geometry import (
    axis_aligned,
    bbox_of,
    exact_sum,
    flatten_subpath,
    height,
    memoized,
    mid_x,
    mid_y,
    straight_segments,
    subpath_bbox,
    vertices,
    width,
)
from .model import Box, DrawStyle, Path, Point, Segs, Subpath
from .scope import once_a_page


def thin_stroke(sp: Subpath) -> tuple[Point, Point] | None:
    """A thin axis-aligned filled shape - a straight stroke converted to an
    outline, with butt ends (a rectangle) or round/square caps - -> its
    centre line ((x0, y0), (x1, y1)), else None."""
    return memoized("thin", sp, _thin_stroke)


_THIN_MAX_PT = 2.0  # a stroke drawn as a thin rectangle is at most 2 pt thick
_THIN_FRAC = 0.4    # and 0.4 of its length
_THIN_FILL = 0.8    # filling 80% of its box


def _thin_stroke(sp: Subpath) -> tuple[Point, Point] | None:
    if not sp.segs:
        return None
    x0, y0, x1, y1 = subpath_bbox(sp)
    w, h = x1 - x0, y1 - y0
    t, L = min(w, h), max(w, h)
    if L <= 0 or t > _THIN_MAX_PT or t > _THIN_FRAC * L:
        return None
    # the long sides must be straight, and the shape must fill its bounding
    # box like a stroke does (a capsule fills > 85 %; a digit '1' ~40 %)
    straight = sum(1 for s in sp.segs if s[0] == "l")
    if straight < 2:
        return None
    pts = list(flatten_subpath(sp))       # (its points once: a Poly's slices each make them all)
    area = abs(exact_sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(pts, pts[1:] + pts[:1]))) / 2
    if area < _THIN_FILL * w * h:
        return None
    if w >= h:
        ym = (y0 + y1) / 2
        return ((x0, ym), (x1, ym))
    xm = (x0 + x1) / 2
    return ((xm, y0), (xm, y1))


_OUTLINED_MIN_CORNERS = 4  # a stroke drawn as its outline: 4 to 8 corners
_OUTLINED_MAX_CORNERS = 8  # (the most corners)
_OUTLINED_MAX_PT = 30      # at most 30 pt long
_OUTLINED_MIN_WIDTHS = 3   # and 3 widths or more


def slanted_stroke(sp: Subpath) -> tuple[Point, Point] | None:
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
    cx = exact_sum(p[0] for p in pts) / len(pts)
    cy = exact_sum(p[1] for p in pts) / len(pts)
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


_OUTLINED_OVERLAP_FRAC = 0.8  # the two sides of an outlined stroke overlap by 80%
_OUTLINED_SIDE_PT = 0.01      # and are more than 0.01 pt apart


def long_strokes(subpaths: list[Subpath], min_len: float = 20.0, max_width: float = 2.0) -> list[tuple[str, float, float, float]]:
    """The centre lines of long straight strokes converted to filled
    outlines that are not thin bars on their own: a panel border drawn as
    the band between an outer and an inner rectangle (two contours, or one
    contour joining them).  Two parallel edges at most `max_width` apart,
    each at least `min_len` long and overlapping along most of their
    length, are the two sides of one stroke."""
    edges: dict[str, list[tuple[float, float, float]]] = {"h": [], "v": []}
    for a, b in straight_segments(subpaths):
        aa = axis_aligned(a, b)
        if aa and aa[2] - aa[1] >= min_len:
            edges[aa[0]].append(aa[1:])
    out = []
    for k, es in edges.items():
        es.sort(key=lambda e: e[2])
        used: set[int] = set()
        for i, (lo, hi, pos) in enumerate(es):
            if i in used:
                continue
            for j in range(i + 1, len(es)):
                lo2, hi2, pos2 = es[j]
                if pos2 - pos > max_width:
                    break
                if j in used or pos2 - pos <= _OUTLINED_SIDE_PT:
                    continue
                ov = min(hi, hi2) - max(lo, lo2)
                if ov >= _OUTLINED_OVERLAP_FRAC * min(hi - lo, hi2 - lo2):
                    out.append((k, max(lo, lo2), min(hi, hi2), (pos + pos2) / 2))
                    used.update((i, j))
                    break
    return out


_RING_BAND_PT = 2.0  # a ring: an inner rectangle within 2 pt of the outer one


_RING_PAIRS_MIN = 2  # outlines of several boxes in one path: 2 or more
_RING_INNER_PT = 0.1    # its inner outline 0.1 pt inside the outer box or more
_RING_AREA_FRAC = 0.25  # or one contour enclosing a quarter of its box at most
_RING_CORNER_PT = 0.5   # its corners may be curves up to 0.5 pt long


def paired_rings(p: Path) -> list[Box]:
    """The outer boxes of a filled path that draws several rectangle
    outlines as bands, each an outer contour and an inner one inside it,
    every side 0.1 to 2 pt in from the outer box (corners may be rounded
    by curves up to 0.5 pt long): Google-consumer-workloads-data-movement-
    004's bar segments, outlined by Office in one path for each colour
    band of seven stacks, read as seven black bars each.  Every contour
    must pair up, or none counts.  [] when they do not."""
    sps = p.subpaths
    if len(sps) < 2 * _RING_PAIRS_MIN or len(sps) % 2:
        return []
    boxes = []
    for sp in sps:
        prev = sp.start
        for g in sp.segs:
            if g[0] == "c" and math.dist(prev, g[-1]) > _RING_CORNER_PT:
                return []
            prev = g[-1]
        boxes.append(bbox_of(vertices(sp)))
    order = sorted(range(len(boxes)), key=lambda i: -(boxes[i][2] - boxes[i][0]) * (boxes[i][3] - boxes[i][1]))
    used: set[int] = set()
    out = []
    for i in order:
        if i in used:
            continue
        o = boxes[i]
        mate = next((j for j in order if j != i and j not in used and all(
            _RING_INNER_PT <= d <= _RING_BAND_PT for d in (boxes[j][0] - o[0], boxes[j][1] - o[1],
                                                           o[2] - boxes[j][2], o[3] - boxes[j][3]))), None)
        if mate is None:
            return []
        # (a box three times as wide and high as its band, at least: the
        # band no filled box itself)
        q = boxes[mate]
        band = max(q[0] - o[0], q[1] - o[1], o[2] - q[2], o[3] - q[3])
        if min(o[2] - o[0], o[3] - o[1]) <= 3 * band:
            return []
        used |= {i, mate}
        out.append(o)
    return out


def ring_box(p: Path) -> Box | None:
    """The outer box of a filled path that is a rectangle's outline drawn
    as a band - a stroke turned into a fill: every vertex within 2 pt of
    the box's edge, and three or more of them 0.1 to 2 pt inside it (the
    inner outline; a bevelled corner stands nearer the edge), or two boxes
    the inner one sharing sides with the outer, or one contour enclosing a
    quarter of the box at most - or None.  Each of
    rationality-handbook-244's table cells is framed so (InDesign), as an
    outer and an inner contour, one contour joining them or an open band
    with an inner box: the outer box was a black tile and the hole another,
    and the frames were unread words and markers."""
    pts = []
    middles: list[Point] = []
    for sp in p.subpaths:
        pts.append(sp.start)
        for g in sp.segs:
            # (corners rounded by tiny curves still make a ring: the
            # outlines of Google-consumer-workloads-data-movement-004's bar
            # segments, Office's, 0.13 pt wide with curves 0.2 pt long - a
            # circle's quarters are no such corners)
            if g[0] == "c" and math.dist(pts[-1], g[-1]) > _RING_CORNER_PT:
                return None
            # (nor a side aslant by more than the band is wide: DejaVu's
            # "A", 6.7 pt wide - "Alpha" read "lpha", stress-rsvg-letter-a)
            if min(abs(g[-1][0] - pts[-1][0]), abs(g[-1][1] - pts[-1][1])) > _RING_BAND_PT:
                return None
            middles.append(((g[-1][0] + pts[-1][0]) / 2, (g[-1][1] + pts[-1][1]) / 2))
            pts.append(g[-1])
    if len(pts) < 6:
        return None
    o = bbox_of(pts)
    if o[2] - o[0] <= 3 * _RING_BAND_PT or o[3] - o[1] <= 3 * _RING_BAND_PT:
        return None
    # (its edges all run along the box's sides: not the stem of a "1" 16 pt
    # high, whose foot and flag alone are near them - a4614f1292a6's labels,
    # pdf-stress seed 21, lost their 1s)
    if any(min(x - o[0], y - o[1], o[2] - x, o[3] - y) > _RING_BAND_PT for x, y in middles):
        return None
    inner = 0
    for x, y in pts:
        d = min(x - o[0], y - o[1], o[2] - x, o[3] - y)
        if d > _RING_BAND_PT:
            return None
        if d >= _RING_INNER_PT:
            inner += 1
    if inner >= 3:
        return o
    # (or one contour enclosing a quarter of its box at most: a band traced
    # round part of the cell)
    if len(p.subpaths) == 1:
        q = pts
        area = abs(exact_sum(q[k][0] * q[k + 1][1] - q[k + 1][0] * q[k][1] for k in range(-1, len(q) - 1))) / 2
        if area <= _RING_AREA_FRAC * (o[2] - o[0]) * (o[3] - o[1]):
            return o
    # (or two boxes, the inner one sharing sides with the outer one: a
    # band down two sides of a cell)
    if len(p.subpaths) == 2:
        boxes = []
        for sp in p.subpaths:
            boxes.append(bbox_of(vertices(sp)))
        big, small = sorted(boxes, key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))
        gaps = (small[0] - big[0], small[1] - big[1], big[2] - small[2], big[3] - small[3])
        if all(-0.01 <= g <= _RING_BAND_PT for g in gaps) and any(g > 0.01 for g in gaps):
            return o
    return None


@once_a_page
def as_strokes(paths: list[Path]) -> list[Path]:
    """The page's paths with each thin upright or level filled bar, alone in
    its path, a stroke along its middle."""
    out: list[Path] = []
    for p in paths:
        line = thin_stroke(p.subpaths[0]) if p.fill and not p.stroke and len(p.subpaths) == 1 else None
        if line is not None:
            b = subpath_bbox(p.subpaths[0])
            p = _stroked(p, line[0], line[1], min(width(b), height(b)))
        out.append(p)
    return out


def _stroked(p: Path, a: Point, b: Point, pen: float) -> Path:
    """Path p as the stroke from a to b."""
    return p.replace(subpaths=[Subpath(a, Segs([("l", b)]), False)], fill=False, stroke=True, fill_rgb=None,
                     stroke_rgb=p.fill_rgb, style=DrawStyle(pen, 0, 0))


_OUTLINED_CAP_PT = 0.05    # pdf-stress seed 20, 0a8a25d6bd45: a whisker's outline ends at its cap's far edge within 0.05 pt (0)

_OUTLINED_STUB_PT = 2.0    # and a whisker too short to be a thin rectangle is 2 pt long at most (0a8a25d6bd45: 0.45 wide, 0.6 to 1.1 long)
_OUTLINED_MEET_PT = 0.3    # pieces across one another at a place, within 0.3 pt (0a8a25d6bd45: 0)


def pen_strokes(paths: list[Path]) -> list[Path]:
    """The paths with each thin upright or level filled rectangle (a stroke
    converted to an outline) a stroke again, along its middle, or [] when
    there is none.  Where a piece ends on the far edge of one across it,
    the strokes had projecting ends: every piece's are cut back by half its
    width (pdf-stress seed 20's 0a8a25d6bd45: matplotlib's box plots, every
    stroke outlined)."""
    thin: dict[int, tuple[Box, bool]] = {}        # (its box, is it upright)
    stubs: dict[int, Box] = {}
    edges: set[tuple[bool, int, int]] = set()     # (of an upright piece?, the place across, an edge met there)

    def key(up: bool, across: float, end: float) -> tuple[bool, int, int]:
        return up, round(across / _OUTLINED_MEET_PT), round(end / _OUTLINED_CAP_PT)
    for i, p in enumerate(paths):
        if not p.fill or p.stroke or len(p.subpaths) != 1:
            continue
        b = subpath_bbox(p.subpaths[0])
        if thin_stroke(p.subpaths[0]) is not None:
            up = height(b) > width(b)
            thin[i] = b, up
            edges.update(key(not up, mid_y(b) if up else mid_x(b), e) for e in ((b[0], b[2]) if up else (b[1], b[3])))
        elif max(width(b), height(b)) <= _OUTLINED_STUB_PT and _is_rect(p.subpaths[0]):
            stubs[i] = b
    if not thin:
        return []

    def capped(up: bool, across: float, end: float) -> bool:
        _, a, e = key(up, across, end)
        return any((up, a + i, e + j) in edges for i in (-1, 0, 1) for j in (-1, 0, 1))
    projecting = any(capped(up, across, e) for b, up in thin.values()
                     for across, ends in [(mid_x(b), (b[1], b[3])) if up else (mid_y(b), (b[0], b[2]))] for e in ends)
    # (a whisker or cap hardly longer than its pen is wide: as wide as the others)
    pens = {(up, round(width(b) if up else height(b), 2)) for b, up in thin.values()}
    for i, b in stubs.items():
        up = (True, round(width(b), 2)) in pens and not width(b) > height(b)
        if up or (False, round(height(b), 2)) in pens:
            thin[i] = b, up
    out = []
    for i, p in enumerate(paths):
        if i not in thin:
            out.append(p)
            continue
        b, up = thin[i]
        across, lo, hi, w = (mid_x(b), b[1], b[3], width(b)) if up else (mid_y(b), b[0], b[2], height(b))
        cut = w / 2 if projecting else 0.0
        if hi - lo <= 2 * cut:
            continue
        a, z = ((across, lo + cut), (across, hi - cut)) if up else ((lo + cut, across), (hi - cut, across))
        out.append(_stroked(p, a, z, w))
    return out


def _is_rect(sp: Subpath) -> bool:
    """Is a subpath an axis-aligned rectangle of four straight sides?"""
    pts = vertices(sp)
    if len(pts) == 5 and math.dist(pts[0], pts[4]) <= _RECT_CLOSE_PT:
        pts = pts[:4]
    return len(pts) == 4 and not sp.segs.has_curves() and \
        all(min(abs(p[0] - q[0]), abs(p[1] - q[1])) <= _RECT_CLOSE_PT for p, q in zip(pts, pts[1:] + pts[:1]))


_RECT_CLOSE_PT = 0.01   # its sides upright or level, and its end at its start, within 0.01 pt
