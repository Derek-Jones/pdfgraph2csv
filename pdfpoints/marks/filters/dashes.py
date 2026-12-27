"""Dashes and dots of lines taken for markers, and markers that are dashes."""

from __future__ import annotations

import collections
import math
from typing import TYPE_CHECKING, NamedTuple

from ...geometry import (
    box_of,
    encloses,
    exact_sum,
    inside_rect,
    median,
    path_bbox,
    polyline_distance,
    principal_axis,
    rect_area,
    subpath_bbox,
)
from ...model import (
    RGB,
    Box,
    GraphGeometry,
    Path,
    Point,
    Symbol,
    Text,
    resolve_named_tuple,
)
from ...spatial import BoxGrid, DisjointSets, PointGrid

if TYPE_CHECKING:
    from ...page import Page


class DashPiece(NamedTuple):
    """A small filled piece that may be a dash of a patterned line."""
    x: float                               # its middle
    idx: int                               # its path's drawing step
    shape: tuple[float, float, float]      # its short side, long side and angle
    y: float
    oblong: bool
    many: bool                             # its path has several subpaths


resolve_named_tuple(DashPiece, globals())


_NOTE_MAX_GRAPH_FRAC = 0.25  # a note's box is under a quarter of the largest graph (else a plot frame)
_DASH_EDGE_SIZES = 0.75      # a dash lies on the box's edge: within 0.75 of its size
_DASH_EDGE_PT = 0.5          # plus 0.5 pt
_DASH_MAX_BOX_FRAC = 0.25    # dashes are under a quarter of the box's shorter side
_DASHES_PER_EDGE = 4         # an edge has 4 or more dashes of one size


_SAMPLE_DASH_THIN = 0.6   # a sample's dash: under 0.6 of its marker's size thick (Memory_systems_cacheDRAMdisk-788)
_SAMPLE_DASH_REACH = 2.0  # within twice the marker's size of it, either side
_SAMPLE_LEVEL_FRAC = 0.1  # level with its middle within a tenth of its size


def drop_sample_dashes(symbols: list[Symbol], paths: list[Path]) -> list[Symbol]:
    """Thin filled rectangles level with a marker of their colour on both
    sides of it, close by, are the dashes of a legend's line sample, no
    markers: Memory_systems_cacheDRAMdisk-788's "Write cache enabled", a
    dash, the square key and a short dash by the name (2 x 1.2 pt), which
    was taken for the key while the square became a point.  A rectangle
    goes when a dash of its look (a filled rectangle as thick, within 0.1
    pt, symbol or not) stands level on the marker's other side."""
    marks = [s for s in symbols if s.shape not in ("rectangle", "bar", "line") and s.filled]
    if not marks:
        return symbols
    rects = []
    for p in paths:
        if not p.fill or len(p.subpaths) != 1:
            continue
        b = subpath_bbox(p.subpaths[0])
        if len(p.subpaths[0].segs) in (3, 4) and not p.subpaths[0].segs.has_curves():
            rects.append((b, p.fill_rgb))

    def sample_dash(s: Symbol) -> bool:
        if s.shape != "rectangle":
            return False
        th = s.tall
        for m in marks:
            if m.rgb != s.rgb or th >= _SAMPLE_DASH_THIN * m.size or \
                    abs(s.cy - m.cy) > _SAMPLE_LEVEL_FRAC * m.size or \
                    abs(s.cx - m.cx) > (_SAMPLE_DASH_REACH + 0.5) * m.size + s.size:
                continue
            side = 1 if s.cx > m.cx else -1
            for b, rgb in rects:
                c = (b[0] + b[2]) / 2
                if rgb == s.rgb and side * (c - m.cx) < 0 and abs((b[1] + b[3]) / 2 - m.cy) <= _SAMPLE_LEVEL_FRAC * m.size and \
                        abs((b[3] - b[1]) - th) <= 0.1 and abs(c - m.cx) <= (_SAMPLE_DASH_REACH + 0.5) * m.size + (b[2] - b[0]):
                    return True
        return False
    return [s for s in symbols if not sample_dash(s)]


def drop_box_dashes(symbols: list[Symbol], texts: list[Text], boxes: list[Box], graphs: list[GraphGeometry]) -> list[Symbol]:
    """A dashed border round a note drawn as a row of small filled squares
    (ITRS charts): four or more squares of one size on an edge of a box
    that encloses text, and is smaller than a quarter of the largest graph,
    are its dashes.  A marker alone on a frame's edge is a data point.
    Dashes are small beside their box: under a quarter of its shorter side
    (2308.04785-006: each cell of a correlation matrix is a filled square
    round its number, and its neighbours, as big as it, are no dashes)."""
    if not boxes or not texts or not graphs:
        return symbols
    big = max(rect_area(g["rect"]) for g in graphs)
    notes = [b for b in boxes if rect_area(b) <= _NOTE_MAX_GRAPH_FRAC * big        # (else a plot frame)
             and any(encloses(b, t.bbox) for t in texts if t.text.strip())]
    if not notes:
        return symbols
    edges = collections.defaultdict(list)       # (box, side, size) -> squares on it
    for s in symbols:
        if s.shape not in ("square", "rectangle"):
            continue
        tol = _DASH_EDGE_SIZES * s.size + _DASH_EDGE_PT
        for bi, (x0, y0, x1, y1) in enumerate(notes):
            if s.size >= _DASH_MAX_BOX_FRAC * min(x1 - x0, y1 - y0):
                continue
            if not inside_rect(notes[bi], s.cx, s.cy, tol):
                continue
            for side, d in (("l", abs(s.cx - x0)), ("r", abs(s.cx - x1)),
                            ("b", abs(s.cy - y0)), ("t", abs(s.cy - y1))):
                if d <= tol:
                    edges[(bi, side, round(s.size, 1))].append(id(s))
    dashes = {i for ids in edges.values() if len(ids) >= _DASHES_PER_EDGE for i in ids}
    return [s for s in symbols if id(s) not in dashes]


_RULE_MAX_PT = 1.5       # a rule (and its joint square) is at most 1.5 pt thick
_RULE_MIN_LENGTHS = 3    # and at least 3 times as long as thick
_JOINT_TOL_SIZES = 0.15  # a joint fits its rule within 0.15 of its size
_JOINT_TOL_PT = 0.05     # plus 0.05 pt
_STROKE_JOINT_WIDTHS = 2.0  # a line's joint square within 2 line widths of its end, plus 0.05 pt (EAST_2017_paper_4-006: 0.13 pt off 0.06 pt lines)


_WHITE_JOINTS_MIN = 10    # RankPseudo-RankIndependentObs-065: ten white joints or more on the page (52)
_JOINT_WHITE = 0.98       # white: every channel 0.98 or more


def drop_rule_joints(symbols: list[Symbol], paths: list[Path]) -> list[Symbol]:
    """A table ruled with thin filled rectangles often fills the joint where
    two rules meet with a separate square as wide as the rules (564-010).
    A filled square no wider than 1.5 pt, flush against the end of a filled
    rule of its own thickness, is such a joint, not a data point."""
    rules = []          # (x0, y0, x1, y1, thickness, horizontal)
    # (and stroked lines: a square as wide as a line, centred on one of its
    # corners or ends, patches the join - EAST_2017_paper_4-006's 0.06 pt
    # strokes and squares at every tick's end and the frame's corners,
    # 27 square "markers" in each of 15 panels)
    ends: PointGrid[tuple[float, float, float]] = PointGrid(1.0)    # (line width, x, y)
    for p in paths:
        lw = p.line_width
        if p.stroke and not p.fill and lw is not None and 0 < lw <= _RULE_MAX_PT:
            for sp in p.subpaths:
                for v in [sp.start] + [seg[-1] for seg in sp.segs]:
                    ends.add((lw, v[0], v[1]), v[0], v[1])
        if not p.fill:
            continue
        for sp in p.subpaths:
            b = box_of(sp)
            if b is None:
                continue
            w, h = b[2] - b[0], b[3] - b[1]
            t = min(w, h)
            if 0 < t <= _RULE_MAX_PT and max(w, h) >= _RULE_MIN_LENGTHS * t:
                rules.append((*b, t, w > h))
    if not rules and not ends.cells:
        return symbols

    def joint(s: Symbol) -> bool:
        if s.shape not in ("square", "rectangle") or not s.filled or s.size > _RULE_MAX_PT:
            return False
        half, tol = s.size / 2, _JOINT_TOL_SIZES * s.size + _JOINT_TOL_PT
        if any(abs(lw - s.size) <= tol and
               math.hypot(vx - s.cx, vy - s.cy) <= _STROKE_JOINT_WIDTHS * lw + _JOINT_TOL_PT
               for lw, vx, vy in ends.near(s.cx, s.cy)):
            return True
        for x0, y0, x1, y1, t, horiz in rules:
            if abs(t - s.size) > tol:
                continue
            if horiz:
                # a horizontal rule starting or ending at the square's side
                if abs((y0 + y1) / 2 - s.cy) <= tol and (
                        abs(x0 - (s.cx + half)) <= tol or abs(x1 - (s.cx - half)) <= tol):
                    return True
            elif abs((x0 + x1) / 2 - s.cx) <= tol and (
                    abs(y0 - (s.cy + half)) <= tol or abs(y1 - (s.cy - half)) <= tol):
                return True
        return False
    joints = {id(s): s for s in symbols if joint(s)}
    # (and white ones like many of them, which show on nothing: Rank-
    # Pseudo-RankIndependentObs-065's last two of 54, on the plots' sides)
    seen = [s.size for s in joints.values() if s.rgb is not None and min(s.rgb) >= _JOINT_WHITE]
    unseen = len(seen) >= _WHITE_JOINTS_MIN
    return [s for s in symbols if id(s) not in joints and
            not (unseen and s.shape == "square" and s.rgb is not None and min(s.rgb) >= _JOINT_WHITE and
                 min(seen) - _JOINT_TOL_PT <= s.size <= max(seen) + _JOINT_TOL_PT)]


_DASH_MAX_PT = 2.0      # a dash of a patterned line is no larger than 2 pt
_LONG_DASH_MAX_PT = 8.0   # or a long dash up to 8 pt
_LONG_DASH_RATIO = 2.5    # two and a half times as long as wide (logpaper5Rediscoveries-008: the steep dashes of T, 2.7 x 1.06 pt)
_DASH_ANGLE_DEG = 10    # dash shapes: the longer side's direction to 10 degrees
_OBLONG_RATIO = 1.6     # an oblong dash: sides 1.6 : 1 or more
_LEVEL_RUN = 4          # a line sample: 4 or more pieces on one level line
_LEVEL_PT = 0.5         # level within 0.5 pt
_RUN_MIN = 8            # a run of dashes: 8 or more pieces
_RUN_SHAPES = 3         # of 3 or more shapes
_RUN_OBLONG_FRAC = 0.4  # two in five of them oblong or more
_DOTS_SHAPES_MAX = 2    # a dotted straight line: pieces of at most 2 shapes
_DOTS_LINE_PT = 0.2     # on one line within 0.2 pt
_DOTS_GAP_SIDES = 5     # the usual gap at most 5 sides
_DOTS_GAP_FRAC = 0.25   # gaps within 25% of the usual one (or twice it)
_DOTS_EVEN_FRAC = 0.8   # four in five gaps so
_RUN_REACH_PT = 6.0     # pieces within 6 pt of one another make one run
_RUN_CELL_PT = 6        # (filed in cells of that size)
_CROWD_CELL_MAX = 12    # more than 12 pieces in a cell is a crowd, no dotted line
_RUN_END_PT = 8.0       # a piece within 8 pt of a run's dash is a dash too


def pattern_dash_paths(paths: list[Path], *, page: Page) -> set[int]:
    """_pattern_dash_paths(paths), worked out once per list of the page's
    paths and kept in its index (drop_pattern_dashes and add_dash_markers
    ask for the same page: 1.3 s each in 460-201).  Returns a set not to be
    changed."""
    return page.index.get("pattern dash paths", paths, lambda: _pattern_dash_paths(paths))


def _pattern_dash_paths(paths: list[Path]) -> set[int]:
    """The dashes of a patterned line drawn as small filled quadrilaterals
    are no markers: logpaper5Rediscoveries-007 (Acrobat Distiller from
    PScript5) draws its dotted D-Pareto curve as 52 small pieces turned
    along the curve - rectangles 0.78 x 1.5 pt, rhombi of 1.07 pt sides,
    longer parallelograms - so that they read as squares, diamonds and
    rectangles.  A colour's fill-only four-sided pieces in the drawing (no
    larger than 2 pt, or long thin dashes up to 8 pt, 2.5 times as long
    as wide: MollickMooresLawIEEE-009's diamonds, 2.9 to 3.5 pt
    with corners on a coarse grid, vary in shape too; not only those taken
    for markers) form runs: pieces within 6 pt of one another, not in a
    crowd of more than 12 in 6 pt square.  A run is dashes when four or
    more of it stand on one level line (a legend's line sample), or when it
    has eight or more pieces of three or more different shapes (side
    lengths to 0.1 pt and the direction of the longer side to 10 degrees:
    markers of a series are drawn alike, and two series of one colour make
    two shapes), two in five of them or more oblong (sides 1.6 : 1 or more;
    a network's nodes, squares at all angles, are not: none of
    2204.07073-010's 60 000).  A piece within 8 pt of a run's dash (a dot
    left over at its end) is a dash too.  Returns the paths' idx."""
    pieces: dict[RGB | None, list[DashPiece]] = {}  # colour -> [(cx, path idx, shape)]
    for p in paths:
        if not p.fill or p.stroke:
            continue
        # (a path of many pieces - a whole dotted line in one path,
        # cheyette2024limited-011 - counts only as a straight run of dots:
        # Excel draws all the markers of a series in one path)
        many = len(p.subpaths) > 1
        for sp in p.subpaths:
            if len(sp.segs) not in (3, 4) or sp.segs.has_curves():
                if many:
                    break
                continue
            q = ([sp.start] + [g[-1] for g in sp.segs])[:4]
            xs = [v[0] for v in q]
            ys = [v[1] for v in q]
            e = [(q[(i + 1) % 4][0] - q[i][0], q[(i + 1) % 4][1] - q[i][1]) for i in range(4)]
            ln = [math.hypot(*v) for v in e]
            # (long thin dashes too, up to 8 pt: ssrn-305481-031's Excel
            # lines of long dashes, 4 to 6 pt, between whose small joint
            # pieces the runs broke, leaving a joint's wedge and square as
            # the chart's only markers)
            big = max(max(xs) - min(xs), max(ys) - min(ys))
            if big > _DASH_MAX_PT and not (big <= _LONG_DASH_MAX_PT and
                                           max(ln[0], ln[1]) >= _LONG_DASH_RATIO * max(1e-9, min(ln[0], ln[1]))):
                continue
            k = 0 if ln[0] >= ln[1] else 1
            ang = round(math.degrees(math.atan2(e[k][1], e[k][0])) % 180 / _DASH_ANGLE_DEG) % 18
            shape = (round(min(ln[0], ln[1]), 1), round(max(ln[0], ln[1]), 1), ang)
            slender = max(ln[0], ln[1]) >= _OBLONG_RATIO * max(1e-9, min(ln[0], ln[1]))
            pieces.setdefault(p.fill_rgb, []).append(
                DashPiece(exact_sum(xs) / 4, p.idx, shape, exact_sum(ys) / 4, slender, many))

    on_stroke = _on_own_stroke(paths, pieces)

    def line_like(run: list[DashPiece]) -> bool:
        # (pieces strung on a stroked line of their colour are its markers:
        # 2021-GPCE_Gabriela-010's squares and diamonds on dashed lines,
        # flat at one level for most of each plot)
        if sum(1 for x in run if x.idx in on_stroke) >= _ON_STROKE_FRAC * len(run):
            return False
        # a line sample: four or more pieces on one level line (a legend's
        # dotted sample, its pieces alike)
        if len(run) >= _LEVEL_RUN and max(x.y for x in run) - min(x.y for x in run) <= _LEVEL_PT:
            return True
        if straight_dots(run):
            return True
        # dashes are mostly oblong (73% of logpaper5Rediscoveries-007's,
        # turned along the curve); scattered nodes of a network are squares
        # at all angles (none of 2204.07073-010's 60 000 is oblong)
        if len(run) < _RUN_MIN or len({x.shape for x in run}) < _RUN_SHAPES:
            return False
        return sum(1 for x in run if x.oblong) >= _RUN_OBLONG_FRAC * len(run)

    def straight_dots(run: list[DashPiece]) -> bool:
        # a dotted straight line in any direction (cheyette2024limited-011's
        # diagonal y = x: 107 squares of 0.5 pt sides, 2.07 pt apart): eight
        # or more alike pieces on one line (within 0.2 pt), close together
        # (the usual gap at most 5 sides) and evenly spaced (four in five
        # gaps within 25% of the usual one, or twice it: a dot hidden under
        # a marker)
        if len(run) < _RUN_MIN or len({x.shape for x in run}) > _DOTS_SHAPES_MAX:
            return False
        pts = [(x.x, x.y) for x in run]
        ang, mx, my = principal_axis(pts)
        ux, uy = math.cos(ang), math.sin(ang)
        if any(abs(-(p[0] - mx) * uy + (p[1] - my) * ux) > _DOTS_LINE_PT for p in pts):
            return False
        along = sorted((p[0] - mx) * ux + (p[1] - my) * uy for p in pts)
        gaps = [b - a for a, b in zip(along, along[1:])]
        g = median(gaps)
        size = max(run[0].shape[1], 0.1)
        if g <= 0 or g > _DOTS_GAP_SIDES * size:
            return False
        even = sum(1 for d in gaps if abs(d - g) <= _DOTS_GAP_FRAC * g or abs(d - 2 * g) <= _DOTS_GAP_FRAC * g)
        return even >= _DOTS_EVEN_FRAC * len(gaps)

    drop = set()
    for rgb, ps in list(pieces.items()):
        # a path of many pieces is judged on its own: a straight dotted line
        by_path: dict[int, list[DashPiece]] = {}
        for x in ps:
            if x.many:
                by_path.setdefault(x.idx, []).append(x)
        for idx, run in by_path.items():
            if straight_dots(sorted(run)):
                drop.add(idx)
        pieces[rgb] = [x for x in ps if not x.many]
    for ps in pieces.values():
        # pieces within 6 pt of one another make one run (a legend's dotted
        # sample is a run apart from the curve it crosses in x)
        sets = DisjointSets(len(ps))
        cells: dict[tuple[int, int], list[int]] = {}
        for i, x in enumerate(ps):
            cells.setdefault((int(x.x // _RUN_CELL_PT), int(x.y // _RUN_CELL_PT)), []).append(i)
        for (cx, cy), idxs in cells.items():
            if len(idxs) > _CROWD_CELL_MAX:
                continue                  # crowded: no dotted line (network nodes)
            # (a long dash reaches further by its length beyond 2 pt: the
            # pieces of ssrn-305481-031's long dashes stand 7 to 8 pt apart)
            for dx in (-2, -1, 0, 1, 2):
                for dy in (-2, -1, 0, 1, 2):
                    for j in cells.get((cx + dx, cy + dy), ()):
                        for i in idxs:
                            reach = _RUN_REACH_PT + 0.5 * (max(0.0, ps[i].shape[1] - _DASH_MAX_PT) +
                                                           max(0.0, ps[j].shape[1] - _DASH_MAX_PT))
                            if i < j and math.hypot(ps[i].x - ps[j].x, ps[i].y - ps[j].y) <= reach:
                                sets.union(j, i)
        mine: set[int] = set()
        for group in sets.groups():
            run = sorted(ps[i] for i in group)
            if line_like(run):
                mine.update(x.idx for x in run)
        if mine:
            # (the run's pieces filed in cells of 8 pt: every piece against
            # every one of a long run took tens of seconds)
            near: PointGrid[DashPiece] = PointGrid(_RUN_END_PT)
            for y in ps:
                if y.idx in mine:
                    near.add(y, y.x, y.y)
            for x in ps:
                if x.idx not in mine and any(math.hypot(x.x - y.x, x.y - y.y) <= _RUN_END_PT
                                            for y in near.near(x.x, x.y)):
                    mine.add(x.idx)
        drop |= mine
    return drop


def drop_pattern_dashes(symbols: list[Symbol], paths: list[Path], *, page: Page) -> list[Symbol]:
    """Symbols drawn by the dashes of a patterned line (pattern_dash_paths)
    are no markers."""
    drop = pattern_dash_paths(paths, page=page)
    return [s for s in symbols if s.idx not in drop]


_ON_STROKE_PT = 0.5        # a piece on a stroked line: its middle within 0.5 pt of it
_ON_STROKE_FRAC = 0.8      # a run of which 80% stand on one is markers on a line
_ON_STROKE_CELL_PT = 8.0   # (segments filed in cells of 8 pt)


def _on_own_stroke(paths: list[Path], pieces: dict[RGB | None, list[DashPiece]]) -> set[int]:
    """The idx of the pieces (_pattern_dash_paths) whose middle lies on a
    straight segment of a stroked path of the piece's colour (within 0.5
    pt)."""
    want = {rgb for rgb in pieces if rgb is not None}
    if not want:
        return set()
    grids: dict[RGB, BoxGrid[tuple[Point, Point]]] = {}
    for p in paths:
        if not p.stroke or p.stroke_rgb not in want:
            continue
        g = grids.setdefault(p.stroke_rgb, BoxGrid(_ON_STROKE_CELL_PT))
        for sp in p.subpaths:
            q = [sp.start] + [seg[-1] for seg in sp.segs]
            for a, b in zip(q, q[1:]):
                g.add((a, b), (min(a[0], b[0]), min(a[1], b[1]), max(a[0], b[0]), max(a[1], b[1])))
    out = set()
    for rgb, ps in pieces.items():
        grid = grids.get(rgb) if rgb is not None else None
        if grid is None:
            continue
        for x in ps:
            c = (x.x, x.y)
            if any(polyline_distance(c, ab) <= _ON_STROKE_PT
                   for ab in grid.near((c[0], c[1], c[0], c[1]), _ON_STROKE_PT)):
                out.add(x.idx)
    return out


_DASH_MARKER_MAX_PT = 6.0   # a dash marker is no larger than 6 pt
_DASH_MARKER_ASPECT = 0.85  # and longer than wide: aspect under 0.85
_DASH_MARKER_SIZE_PT = 0.2  # a set's markers are of one size within 0.2 pt
_DASH_MARKERS_MIN = 5       # a set has 5 or more
_ON_BOTTOM_PT = 0.5         # one within 0.5 pt of the graph's bottom edge makes them bars
_TOUCH_PT = 0.1             # markers touching one another (within 0.1 pt) are no set


_LETTER_SEGS = 12         # a letter flattened to straight pieces: 12 or more (22)


def _in_word(p: Path, b: Box, by_idx: dict[int, Path]) -> bool:
    """Is an upright oblong a letter, "l": a curved shape of its colour drawn
    just before or after it, beside it (pdf-stress seed 20's 1f5850a54ecf, a
    legend's names set as outlines)?"""
    h = b[3] - b[1]
    for k in (p.idx - 1, p.idx + 1):
        q = by_idx.get(k)
        if q is None or q.fill_rgb != p.fill_rgb or not any(sp.segs.has_curves() or len(sp.segs) >= _LETTER_SEGS for sp in q.subpaths):
            continue
        r = path_bbox(q)
        if max(r[0] - b[2], b[0] - r[2]) <= h and min(r[3], b[3]) - max(r[1], b[1]) >= h / 2 and r[3] - r[1] <= 2 * h:
            return True
    return False


def add_dash_markers(symbols: list[Symbol], paths: list[Path], graphs: list[GraphGeometry], *, page: Page) -> list[Symbol]:
    """Thin filled rectangles as markers: Excel's dash marker ("-"), a
    small oblong 3.1 x 0.8 pt in logpaper5Rediscoveries-007, with an error
    bar through each.  Oblongs are otherwise no markers (boxes, bars,
    rules, pieces of lines), so a set must show them to be: five or more
    filled axis-aligned rectangles of one size (within 0.2 pt) and colour,
    no larger than 6 pt, longer than wide (aspect under 0.85; squares are
    markers already), centred inside one graph's box and not touching one
    another, nor dashes of a patterned line (pattern_dash_paths: the
    dotted curves' flat dashes are oblongs of one size too), in a graph
    with no other markers, none standing on the graph's bottom edge (bars:
    S1383762124002030's narrow bars are oblongs of one size too).  They are
    added as rectangles marked as markers (rows keep them)."""
    have = {s.idx for s in symbols} | pattern_dash_paths(paths, page=page)
    cand = []
    for p in paths:
        if not p.fill or p.idx in have or len(p.subpaths) != 1:
            continue
        sp = p.subpaths[0]
        if len(sp.segs) not in (3, 4) or sp.segs.has_curves():
            continue
        q = ([sp.start] + [g[-1] for g in sp.segs])[:4]
        if len(q) < 4:
            continue
        if not all(abs(a[0] - b[0]) < 1e-3 or abs(a[1] - b[1]) < 1e-3 for a, b in zip(q, q[1:] + q[:1])):
            continue
        xs = [v[0] for v in q]
        ys = [v[1] for v in q]
        w, h = max(xs) - min(xs), max(ys) - min(ys)
        if min(w, h) <= 0 or max(w, h) > _DASH_MARKER_MAX_PT or min(w, h) / max(w, h) >= _DASH_MARKER_ASPECT:
            continue
        cand.append((round(w / _DASH_MARKER_SIZE_PT), round(h / _DASH_MARKER_SIZE_PT), p.fill_rgb,
                     (min(xs), min(ys), max(xs), max(ys)), p))
    groups: dict[tuple[int, int, RGB | None], list[tuple[int, int, RGB | None, Box, Path]]] = {}
    for c in cand:
        groups.setdefault(c[:3], []).append(c)
    by_idx = {p.idx: p for p in paths if p.fill} if cand else {}
    out = list(symbols)
    for g in graphs:
        x0, y0, x1, y1 = g["rect"]
        if any(x0 <= s.cx <= x1 and y0 <= s.cy <= y1 for s in symbols
               if s.shape != "rectangle"):
            continue                      # the graph has markers of its own
        for cs in groups.values():
            mine = [c for c in cs if x0 <= (c[3][0] + c[3][2]) / 2 <= x1 and y0 <= (c[3][1] + c[3][3]) / 2 <= y1]
            if len(mine) < _DASH_MARKERS_MIN or any(abs(c[3][1] - y0) <= _ON_BOTTOM_PT for c in mine):
                continue
            boxes = [c[3] for c in mine]
            loose = [c for c in mine if not any(
                b is not c[3] and b[0] <= c[3][2] + _TOUCH_PT and c[3][0] <= b[2] + _TOUCH_PT and
                b[1] <= c[3][3] + _TOUCH_PT and c[3][1] <= b[3] + _TOUCH_PT for b in boxes)]
            if len(loose) < _DASH_MARKERS_MIN or 2 * sum(_in_word(c[4], c[3], by_idx) for c in loose) > len(loose):  # whole numbers
                continue
            for _, _, rgb, b, p in loose:
                out.append(Symbol(shape="rectangle", cx=(b[0] + b[2]) / 2, cy=(b[1] + b[3]) / 2,
                            size=max(b[2] - b[0], b[3] - b[1]), filled=True, rgb=rgb,
                            idx=p.idx, clip=p.clip, res=p.draw.res,
                            tool=p.draw.tool, marker=True))
    return out
