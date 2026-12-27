"""The shapes a bar is drawn as: a filled or outlined axis-aligned rectangle
(its corners, a rounded top drawn with curves or with short straight pieces,
an outline left open), a thick stroke, and its paint; the sizes bars are
told apart by.
"""

from __future__ import annotations

import math
from typing import NamedTuple

from ..geometry import (
    bbox_of,
    on_box_outline,
    outline_corners,
    single_line,
    vertices,
)
from ..model import RGB, Box, Path, Point, Subpath
from ..model.basic import resolve_named_tuple
from ..scope import once_a_page


def open_bar_outlines(p: Path) -> list[Box]:
    """Bars drawn as outlines only (R's hist() with no fill colour,
    through InDesign: 460-201's histogram of residuals): [box] for each
    subpath of an unfilled stroked path that is three or four straight
    segments making an axis-aligned rectangle, closed or drawn back to its
    start (BayesianModelsCog_ReverseEngMind-445's white bars, all of a
    chart in one path, each ending where it began; bars of no height drawn
    there as level strokes out and back, and the axis line drawn in the
    same path, are passed over); else [] (a
    subpath of any other kind: no bar outlines).  find_bars keeps them
    only when three or more stand on the baseline, or beside filled bars
    of their width."""
    if p.fill or not p.stroke:
        return []
    out: list[Box] = []
    for sp in p.subpaths:
        pts = vertices(sp)
        if len(p.subpaths) > 1 and not sp.segs.has_curves() and all(abs(v[1] - pts[0][1]) < 1e-3 for v in pts) and \
                (len(sp.segs) == 1 or (len(sp.segs) == 2 and math.dist(pts[0], pts[-1]) < _OUTLINE_END_PT)):
            continue                       # (a bar of no height, out and back, or the axis line drawn with them)
        # (segments of no length left out: prob-book-232's bars end with a
        # line to the point already reached, five segments)
        nseg = len(sp.segs)
        if not sp.segs.has_curves():
            pts = [v for k, v in enumerate(pts) if k == 0 or math.dist(v, pts[k - 1]) > 1e-6]
            nseg = len(pts) - 1
        ring = sp.closed or (nseg == 4 and math.dist(pts[0], pts[-1]) < _OUTLINE_END_PT)
        if not ring and nseg == 3 and not sp.segs.has_curves() and _footless(pts):
            # (an outline without its foot, its two sides ending level: a
            # bar of a log axis whose foot, at 0, matplotlib drew beyond
            # the page - mpl-tests' test_hist_log, ten bars of
            # hist(fill=False, log=True) from y = -1, none read)
            out.append(bbox_of(pts))
            continue
        if not ring or nseg not in (3, 4) or sp.segs.has_curves():
            return []
        if len(pts) > 4 and math.dist(pts[0], pts[-1]) < _OUTLINE_END_PT:
            pts = pts[:-1]
        if len(pts) != 4 or not all(abs(a[0] - b[0]) < 1e-3 or abs(a[1] - b[1]) < 1e-3
                                    for a, b in zip(pts, pts[1:] + pts[:1])):
            return []
        out.append(bbox_of(pts))
    return out


_OUTLINE_END_PT = 0.01  # an outline drawn back to its start: within 0.01 pt


def _footless(pts: list[Point]) -> bool:
    """Four corners up, across and down (or the reverse): two upright sides
    ending level, a level top between them - a bar's outline less its
    foot."""
    (ax, ay), (bx, by), (cx, cy), (dx, dy) = pts
    return abs(ax - bx) < 1e-3 and abs(cx - dx) < 1e-3 and abs(by - cy) < 1e-3 and \
        abs(ay - dy) < 1e-3 and abs(bx - cx) > 1e-3 and abs(ay - by) > 1e-3


class PaintedRect(NamedTuple):
    """A filled rectangle, its path, and the colour it is painted in (bar_paint)."""
    x0: float
    y0: float
    x1: float
    y1: float
    path: Path
    rgb: RGB | None

    @property
    def box(self) -> Box:
        return (self.x0, self.y0, self.x1, self.y1)


resolve_named_tuple(PaintedRect, globals())


CATEGORY_CENTRED_FRAC = 0.05  # or nearly the whole spacing, centred on its category within 5% of it
TICK_SAME_PT = 0.5   # hbar-ticks-as-bars-82d907f64160 (pdf-stress): a stroke as long as the y axis's ticks (within 0.5 pt), at one of them, from its line
BAR_MIN_PT = 0.3           # a bar is over 0.3 pt wide
BAR_WIDTH_SAME = 0.05      # bars of one width: within 5%


_LONG_SEGS = 8   # outlines of more segments than this are looked at once a page, not once a graph (stress-wk-plot-over-names' words: 33 s, now 17)


def rect_corners(sp: Subpath) -> list[Point] | None:
    """The corners of a subpath of straight pieces that may be a rectangle
    (3 or 4 pieces; more when the outline starts partway along a side:
    madsk-mysql-on-itanium-020's bar segments, from the middle of the
    bottom), else None."""
    if sp.segs.has_curves():
        return None
    if len(sp.segs) in (3, 4):
        return vertices(sp)
    return _corners_of_many(sp) if len(sp.segs) > _LONG_SEGS else _corners_of(sp)


def _corners_of(sp: Subpath) -> list[Point] | None:
    """rect_corners of a subpath of five pieces or more."""
    if len(sp.segs) > 4 and on_box_outline(vertices(sp), 1e-3):
        corners = outline_corners(vertices(sp), 1e-3)
        if len(corners) == 4:
            return corners
    return None


_corners_of_many = once_a_page(_corners_of)


_THICK_STROKE_PT = 0.5  # a thick upright stroke drawn as a bar: 0.5 pt wide or more
_UPRIGHT_PT = 0.01      # upright: its ends within 0.01 pt across
_UPRIGHT_MIN_PT = 0.05  # and over 0.05 pt long


def thick_strokes(p: Path) -> list[Box]:
    """A bar drawn as a line stroked as wide as the bar
    (Memory_systems_cacheDRAMdisk-051: the black "CPU + DRAM" segment of
    each stacked bar is a vertical line 2.3 pt wide down the bar's centre):
    the rectangle it paints, [(x0, y0, x1, y1)] for each such subpath, an
    upright line (lying bars are read turned: charts.frame).  Only
    strokes of butt caps (the default) at least 0.5 pt wide, and only as a
    segment of a stack on a filled bar (w21074-042's Excel line chart has
    thick vertical strokes standing on its axis: no bars)."""
    if not p.stroke or p.fill:
        return []
    lw = p.line_width or 0.0
    if lw < _THICK_STROKE_PT or (p.style is not None and p.style.cap):
        return []
    out = []
    for sp in p.subpaths:
        seg = single_line(sp)
        if seg is None:
            continue
        a, b = seg
        if abs(a[0] - b[0]) <= _UPRIGHT_PT and abs(a[1] - b[1]) > _UPRIGHT_MIN_PT:
            m = (a[0] + b[0]) / 2
            out.append((m - lw / 2, min(a[1], b[1]), m + lw / 2, max(a[1], b[1])))
    return out


def bar_paint(p: Path, stroked: bool) -> RGB | None:
    """The colour a bar shows: its stroke's when it is a thick stroke or an
    outline, else its fill's."""
    return p.stroke_rgb if stroked else p.fill_rgb


_ROUNDED_MAX_SEGS = 16   # a rounded bar has at most 16 segments
_ROUNDED_MAX_CURVES = 4  # and 1 to 4 curves
_ROUNDED_EPS_PT = 0.01   # corner arcs found within 0.01 pt
_ROUNDED_STRAIGHT = 0.3  # its straight sides 30% of its outline or more


def _on_box_edge(q: Point, b: Box, e: float) -> bool:
    """Is point q on an edge of box b (within e, either way)?"""
    return abs(q[0] - b[0]) <= e or abs(q[0] - b[2]) <= e or abs(q[1] - b[1]) <= e or abs(q[1] - b[3]) <= e


def rounded_bar_box(sp: Subpath) -> Box | None:
    """(x0, y0, x1, y1) of a rectangle with rounded corners traced by a
    subpath, or None (3485513-020: Google Sheets bars, rounded at the top).
    Its straight segments are horizontal or vertical (the closing one too),
    its curves (one to four) quarter arcs, both ends within half the
    shorter side of one corner of its box, and every segment end lies on
    the box's edges, and straight sides make up half its outline or more (a
    circle's arcs end on its box too).  (The soft shadows drawn round such bars have corner
    points inside their box: not bars.)"""
    segs = sp.segs
    if segs and not segs.has_curves():
        # (six corners or more, so five segments or more: one-stroke marks
        # are no such bar)
        if len(segs) > _LONG_SEGS:
            return _polygon_rounded_once(sp)
        return _polygon_rounded_box(sp) if len(segs) >= _ROUNDED_POLY_MIN_SEGS else None
    if not segs or len(segs) > _ROUNDED_MAX_SEGS or any(s[0] not in ("l", "c") for s in segs):
        return None
    n_c = sum(1 for s in segs if s[0] == "c")
    if not 1 <= n_c <= _ROUNDED_MAX_CURVES:
        return None
    pts = [sp.start] + [s[-1] for s in segs]
    x0, y0, x1, y1 = bbox_of(pts)
    w, h = x1 - x0, y1 - y0
    if w <= BAR_MIN_PT or h <= 0:
        return None
    r = 0.5 * min(w, h)
    e = _ROUNDED_EPS_PT

    if not all(_on_box_edge(q, (x0, y0, x1, y1), e) for q in pts):
        return None
    corners = ((x0, y0), (x0, y1), (x1, y0), (x1, y1))
    prev = sp.start
    straight = 0.0
    for s in [*segs, ("l", sp.start)]:
        q = s[-1]
        if s[0] == "l":
            if abs(q[0] - prev[0]) > 1e-3 and abs(q[1] - prev[1]) > 1e-3:
                return None
            straight += abs(q[0] - prev[0]) + abs(q[1] - prev[1])
        elif not any(max(abs(prev[0] - c[0]), abs(prev[1] - c[1])) <= r + e and
                     max(abs(q[0] - c[0]), abs(q[1] - c[1])) <= r + e for c in corners) or \
                abs(q[0] - prev[0]) <= e or abs(q[1] - prev[1]) <= e:
            return None
        prev = q
    # straight sides: a circle's four arcs also end on its box
    # (jordan-teh-026's dots of atoms of no mass are no bars) - 30% of the
    # outline or more (the user's matplotlib-pdf-styles page 29: bar C,
    # rounded at all four corners, is 48% straight)
    if straight < _ROUNDED_STRAIGHT * 2 * (w + h):
        return None
    return (x0, y0, x1, y1)


_ROUNDED_POLY_MAX_SEGS = 64  # a bar rounded by straight pieces: 64 segments at most
_ROUNDED_POLY_MIN_SEGS = 5   # (and so 5 segments or more)
_ROUNDED_SHARP_MIN = 2       # with two square corners or more


def _polygon_rounded_box(sp: Subpath) -> Box | None:
    """(x0, y0, x1, y1) of a bar whose rounded corners are traced by short
    straight pieces, not curves (ggplot2 with ggchicklet-style rounding,
    gnuplot: the user's styles pages "Bars: rounded corners", drawn as
    polygons), or None.  Its level and upright segments run along its box;
    every slanted one has both ends within half the shorter side of one
    corner that is not itself a vertex, and each such corner's piece bends
    one way only; at least two corners are square (a marker's octagon has
    none); straight sides make up 30% of the outline or more."""
    q: list[Point] = []
    for v in vertices(sp):
        if not q or math.dist(v, q[-1]) > _ROUNDED_EPS_PT:
            q.append(v)
            if len(q) > _ROUNDED_POLY_MAX_SEGS + 1:
                return None               # (a word's letters in one outline: stress-wk-plot-over-names)
    if len(q) > 2 and math.dist(q[0], q[-1]) <= _ROUNDED_EPS_PT:
        q.pop()
    if len(q) < 6 or len(q) > _ROUNDED_POLY_MAX_SEGS:
        return None
    x0, y0, x1, y1 = bbox_of(q)
    w, h = x1 - x0, y1 - y0
    if w <= BAR_MIN_PT or h <= 0:
        return None
    r = 0.5 * min(w, h)
    e = _ROUNDED_EPS_PT
    corners = ((x0, y0), (x0, y1), (x1, y0), (x1, y1))
    sharp = {c for c in corners if any(math.dist(v, c) <= e for v in q)}
    if len(sharp) < _ROUNDED_SHARP_MIN or len(sharp) == 4:
        return None


    def corner_of(v: Point) -> Point | None:
        for c in corners:
            if c not in sharp and max(abs(v[0] - c[0]), abs(v[1] - c[1])) <= r + e:
                return c
        return None
    straight = 0.0
    turns: dict[Point, list[float]] = {}
    n = len(q)
    for k in range(n):
        a, b = q[k], q[(k + 1) % n]
        if abs(a[0] - b[0]) <= 1e-3 or abs(a[1] - b[1]) <= 1e-3:
            if not (_on_box_edge(a, (x0, y0, x1, y1), e) and _on_box_edge(b, (x0, y0, x1, y1), e)):
                return None
            straight += abs(a[0] - b[0]) + abs(a[1] - b[1])
            continue
        ca, cb = corner_of(a), corner_of(b)
        if ca is None or ca != cb:
            return None
        c3 = q[(k + 2) % n]
        turns.setdefault(ca, []).append((b[0] - a[0]) * (c3[1] - b[1]) - (b[1] - a[1]) * (c3[0] - b[0]))
    if not turns:
        return None
    for t in turns.values():
        if any(x > 1e-9 for x in t) and any(x < -1e-9 for x in t):
            return None
    if straight < _ROUNDED_STRAIGHT * 2 * (w + h):
        return None
    return (x0, y0, x1, y1)


_polygon_rounded_once = once_a_page(_polygon_rounded_box)


ABUT_PT = 0.75         # bars abut: an edge on another's within 0.75 pt


_SHOULDER_PT = 0.5      # a bin's corners and feet in line within 0.5 pt
_SHOULDERS_MIN = 3      # three bins or more, edge to edge


def shouldered_bins(paths: list[Path]) -> dict[int, list[Box]]:
    """A histogram drawn bin by bin as a level top and the bin's right side
    down to the foot, the left side being the bin before's right side (or
    the y axis) - the user's ReliabilityCompSystems-Networks-447: each bin
    a path of two strokes, or three when it rises first from the bin
    before's top.  {id(path): [box]} for unfilled stroked paths of one
    subpath each so drawn (corners and feet within 0.5 pt), in runs of
    three or more edge to edge (a bin's left end where the bin before's
    right side stands), their feet level; else {}."""
    pieces: list[tuple[Box, Path]] = []
    for p in paths:
        if p.fill or not p.stroke:
            continue
        for sp in p.subpaths:
            if len(sp.segs) in (2, 3) and not (sp.closed or sp.segs.has_curves()):
                piece = _shoulder(vertices(sp))
                if piece is not None:
                    pieces.append((piece, p))
    # (by their feet, level within 0.5 pt, then along each foot)
    pieces.sort(key=lambda bp: bp[0][1])
    feet: list[list[tuple[Box, Path]]] = []
    for bp in pieces:
        if feet and bp[0][1] - feet[-1][-1][0][1] <= _SHOULDER_PT:
            feet[-1].append(bp)
        else:
            feet.append([bp])
    out: dict[int, list[Box]] = {}
    for foot in feet:
        foot.sort(key=lambda bp: bp[0][0])
        runs: list[list[tuple[Box, Path]]] = []
        for b, p in foot:
            if runs and abs(b[0] - runs[-1][-1][0][2]) <= _SHOULDER_PT:
                runs[-1].append((b, p))
            else:
                runs.append([(b, p)])
        for run in runs:
            if len(run) >= _SHOULDERS_MIN:
                for b, p in run:
                    out.setdefault(id(p), []).append(b)
    return out


def _shoulder(pts: list[Point]) -> Box | None:
    """A bin's top and right side (shouldered_bins): its box, else None."""
    pts = [v for k, v in enumerate(pts) if k == 0 or math.dist(v, pts[k - 1]) > 1e-6]
    if len(pts) == 4 and abs(pts[0][0] - pts[1][0]) <= _SHOULDER_PT and pts[1][1] > pts[0][1]:
        pts = pts[1:]               # (a rise from the bin before's top)
    if len(pts) != 3:
        return None
    (ax, ay), (bx, by), (cx, cy) = pts
    if abs(ay - by) > _SHOULDER_PT or bx - ax <= _SHOULDER_PT or abs(bx - cx) > _SHOULDER_PT or cy >= by - _SHOULDER_PT:
        return None
    return (ax, cy, max(bx, cx), ay)
