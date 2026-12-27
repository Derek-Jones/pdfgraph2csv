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

from ..geometry import subpath_bbox, vertices
from ..model import RGB, Path, Point, Seg, Segs, Subpath
from ..model.basic import DrawStyle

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

Piece = tuple[Point, Point, float]


def _pen_piece(p: Path) -> Piece | None:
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
            return (x0 + w / 2, ya + s / 2), (x1 - w / 2, yb - s / 2), w
    return None


def _speck(p: Path) -> Point | None:
    """The middle of a filled dot 2.5 pt or less either way, or None."""
    if not p.fill or p.stroke or len(p.subpaths) != 1 or p.subpaths[0].segs.has_curves():
        return None
    x0, y0, x1, y1 = subpath_bbox(p.subpaths[0])
    return ((x0 + x1) / 2, (y0 + y1) / 2) if max(x1 - x0, y1 - y0) <= _SPECK_MAX_PT else None


def _line(first: Path, pts: list[Point], width: float, dashed: bool) -> Path:
    segs: list[Seg] = [("l", q) for q in pts[1:]]
    return first.replace(subpaths=[Subpath(pts[0], Segs(segs), False)], fill=False, stroke=True,
                         stroke_rgb=first.fill_rgb, style=DrawStyle(width, 0, 0),
                         dash=(width, width) if dashed else None)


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
    chains: list[tuple[int, int, list[Point], float, RGB | None]] = []
    pieces = [_pen_piece(p) for p in paths]
    i = 0
    while i < len(paths):
        first = pieces[i]
        if first is None:
            i += 1
            continue
        pts, w, j = [first[0], first[1]], first[2], i + 1
        while j < len(paths):
            nxt = pieces[j]
            if nxt is None or math.dist(nxt[0], pts[-1]) > _SLACK_PT or abs(nxt[2] - w) > _SLACK_PT or \
                    paths[j].fill_rgb != paths[i].fill_rgb:
                break
            pts.append(nxt[1])
            j += 1
        chains.append((i, j, pts, w, paths[i].fill_rgb))
        i = j
    long = [c for c in chains if c[1] - c[0] >= _PIECES_MIN]
    if not long:
        return paths
    done: dict[int, Path] = {}
    gone: set[int] = set()
    for a, b, pts, w, _rgb in chains:
        level = abs(pts[-1][1] - pts[0][1]) <= _SLACK_PT and _KEY_MIN_PENS * w <= pts[-1][0] - pts[0][0] <= _KEY_MAX_PT
        if b - a >= _PIECES_MIN or b - a == 1 and level:
            done[a] = _line(paths[a], pts, w, False)
            gone.update(range(a, b))
    i = 0
    while i < len(paths):
        at = _speck(paths[i])
        if at is None or i in gone:
            i += 1
            continue
        dots, j = [at], i + 1
        while j < len(paths) and j not in gone and paths[j].fill_rgb == paths[i].fill_rgb:
            nxt_at = _speck(paths[j])
            if nxt_at is None or math.dist(nxt_at, dots[-1]) > _SPECK_GAP_PT or nxt_at[0] < dots[-1][0] - 1.0:
                break
            dots.append(nxt_at)
            j += 1
        span = (dots[0][0], dots[-1][0])
        if len(dots) >= _SPECKS_MIN:
            over = [c for c in long if min(c[2][-1][0], span[1]) - max(c[2][0][0], span[0]) >= _COVERED * (span[1] - span[0])
                    and min(q[1] for q in c[2]) <= max(d[1] for d in dots) and max(q[1] for q in c[2]) >= min(d[1] for d in dots)]
            dots.sort()
            pts = [(x, _at(dots, x)) for x, _ in over[0][2]] if over else dots
            done[i] = _line(paths[i], pts, long[0][3], True)
            gone.update(range(i, j))
        elif len(dots) >= _KEY_SPECKS_MIN and all(abs(d[1] - at[1]) <= _SLACK_PT for d in dots):
            done[i] = _line(paths[i], [dots[0], dots[-1]], long[0][3], True)
            gone.update(range(i, j))
        i = j
    return [done.get(k, p) for k, p in enumerate(paths) if k in done or k not in gone]
