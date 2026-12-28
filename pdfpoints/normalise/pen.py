"""Lines drawn with a square pen: each piece of a line a filled polygon,
the outline of the pen dragged from one point to the next (the user's
Dev_productivity_commercial_software-005, written by Acrobat Distiller 2.0
from a Macintosh: corners at whole points, pen 1 pt), and each dot of a
dotted line a filled speck of a point or less.  A chain of pieces becomes
one stroked line through the pen's middles; a run of specks one dashed line.
"""

from __future__ import annotations

import bisect
import math
from typing import NamedTuple

from ..geometry import subpath_bbox, vertices
from ..model import RGB, Path, Point
from .runs import Dot, as_line, runs, with_lines

_PIECES_MIN = 3        # a chain has three pieces or more (16)
_PEN_MAX_PT = 3.0      # the pen under 3 pt (1)
_SLACK_PT = 0.05       # corners meeting within 0.05 pt (0)
_SPECK_MAX_PT = 2.5    # a dot 2.5 pt or less either way (1 by 2)
_SPECK_GAP_PT = 4.0    # each within 4 pt of the last (2.2)
_SPECKS_MIN = 40       # a dotted line has 40 dots or more (99)
_KEY_SPECKS_MIN = 5    # a legend's sample five or more (7)
_KEY_MAX_PT = 40.0     # a legend's sample 40 pt long or less (9)
_KEY_MIN_PENS = 5.0    # and five pens or more (9)
_COVERED = 0.8         # a dotted line has a chain's x where the chain spans 0.8 of its length (1.0)

class _PenPiece(NamedTuple):
    """A piece's ends (the pen's middles, left to right), the pen's size
    and its colour."""
    start: Point
    end: Point
    width: float
    rgb: RGB | None


def _pen_piece(p: Path) -> _PenPiece | None:
    """The ends (the pen's middles, left to right) and the pen's size of a
    piece drawn with a square pen: a filled polygon of six corners, two
    opposite corners of its box cut off by the line's slant."""
    if not p.fill or p.stroke or len(p.subpaths) != 1 or p.subpaths[0].segs.has_curves():
        return None
    vs = vertices(p.subpaths[0])
    pts = [q for i, q in enumerate(vs) if i == 0 or q != vs[i - 1]]
    if len(pts) > 1 and pts[0] == pts[-1]:
        pts.pop()
    if len(pts) != 6:
        return None
    x0, y0, x1, y1 = subpath_bbox(p.subpaths[0])
    # (the pen's size: from the box's lower left or upper left corner along its side)
    for rising in (True, False):
        ya, yb = (y0, y1) if rising else (y1, y0)
        side = [abs(x - x0) for x, y in pts if abs(y - ya) <= _SLACK_PT and x - x0 > _SLACK_PT]
        if not side:
            continue
        w = min(side)
        s = w if rising else -w
        want = {(x0, ya), (x0 + w, ya), (x0, ya + s), (x1, yb), (x1 - w, yb), (x1, yb - s)}
        if w < _PEN_MAX_PT and all(any(math.dist(q, c) <= _SLACK_PT for q in pts) for c in want):
            return _PenPiece((x0 + w / 2, ya + s / 2), (x1 - w / 2, yb - s / 2), w, p.fill_rgb)
    return None


def _speck(p: Path) -> Dot | None:
    """A filled dot 2.5 pt or less either way, or None."""
    if not p.fill or p.stroke or len(p.subpaths) != 1 or p.subpaths[0].segs.has_curves():
        return None
    x0, y0, x1, y1 = subpath_bbox(p.subpaths[0])
    size = max(x1 - x0, y1 - y0)
    return Dot(p, ((x0 + x1) / 2, (y0 + y1) / 2), size) if size <= _SPECK_MAX_PT else None


def _goes_on(run: list[_PenPiece], q: _PenPiece) -> bool:
    """Does a piece begin where the last ended, in the run's pen?"""
    return math.dist(q.start, run[-1].end) <= _SLACK_PT and abs(q.width - run[0].width) <= _SLACK_PT and q.rgb == run[0].rgb


def _next_dot(run: list[Dot], d: Dot) -> bool:
    """Is a dot near the last, not left of it, in the run's colour?"""
    return d.path.fill_rgb == run[0].path.fill_rgb and math.dist(d.at, run[-1].at) <= _SPECK_GAP_PT and d.at[0] >= run[-1].at[0] - 1.0


def _at(dots: list[Point], x: float) -> float:
    """The height of a dotted line at x, between the dots either side."""
    k = min(max(bisect.bisect_left([d[0] for d in dots], x), 1), len(dots) - 1)
    (xa, ya), (xb, yb) = dots[k - 1], dots[k]
    return (ya + yb) / 2 if xb - xa < _SLACK_PT else ya + (yb - ya) * min(max((x - xa) / (xb - xa), 0.0), 1.0)


def pen_lines(paths: list[Path]) -> list[Path]:
    """Chains of three pen pieces or more, each beginning where the last
    ended, as one line each; on a page with such a chain, runs of 40 dots
    or more drawn one after another left to right as a dotted line, with
    its corners at the x of a chain over the same span (a chart's lines
    share their x: specks at whole points say no better where it turns),
    and single level pieces and runs of five dots as legend samples."""
    chains = [(r.start, r.stop, [r.pieces[0].start, *(q.end for q in r.pieces)], r.pieces[0].width) for r in runs(paths, _pen_piece, _goes_on)]
    long = [c for c in chains if c[1] - c[0] >= _PIECES_MIN]
    if not long:
        return paths
    lines: dict[int, tuple[int, Path]] = {}
    for a, b, pts, w in chains:
        level = abs(pts[-1][1] - pts[0][1]) <= _SLACK_PT and _KEY_MIN_PENS * w <= pts[-1][0] - pts[0][0] <= _KEY_MAX_PT
        if b - a >= _PIECES_MIN or b - a == 1 and level:
            lines[a] = (b, as_line(paths[a], pts, w, paths[a].fill_rgb))
    pens = {id(paths[k]) for a, (b, _line) in lines.items() for k in range(a, b)}
    pen = long[0][3]
    for r in runs(paths, lambda p: None if id(p) in pens else _speck(p), _next_dot, _KEY_SPECKS_MIN):
        dots = [d.at for d in r.pieces]
        first, last = dots[0], dots[-1]
        if len(dots) >= _SPECKS_MIN:
            over = [pts for _a, _b, pts, _w in long if min(pts[-1][0], last[0]) - max(pts[0][0], first[0]) >= _COVERED * (last[0] - first[0])
                    and min(q[1] for q in pts) <= max(d[1] for d in dots) and max(q[1] for q in pts) >= min(d[1] for d in dots)]
            dots.sort()
            if over:
                dots = [(x, _at(dots, x)) for x, _ in over[0]]
        elif all(abs(d[1] - first[1]) <= _SLACK_PT for d in dots):
            dots = [first, last]
        else:
            continue
        lines[r.start] = (r.stop, as_line(paths[r.start], dots, pen, paths[r.start].fill_rgb, (pen, pen)))
    return with_lines(paths, lines)
