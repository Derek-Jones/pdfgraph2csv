"""Dotted lines drawn as one path of filled squares: a grid line of
Octave's Qt printer, 41 squares of 0.4 to 0.6 pt (pdf-stress's marks-octave-qt-
9be5cbac3085: 192 such lines, 62 of the 7000 squares read as markers in
each panel and two minutes spent looking for letters among them).  Each
becomes the dotted stroke it stands for.
"""

from __future__ import annotations

from ..colours import is_grey
from ..geometry import median, subpath_bbox, vertices
from ..model import Path, Point
from .runs import Dot, as_line, runs, with_lines

_DOTS_MIN = 20        # a line of 20 squares or more (33)
_DOT_MAX_PT = 0.8     # each 0.8 pt or less either way (0.6)
_LEVEL_PT = 0.05      # their middles on one line within 0.05 pt (0.0)
_EVEN_PT = 0.25       # as far apart within 0.25 pt (corners rounded to 0.2)
_APART = 2.0          # their pitch twice their size or more (1.8 pt to 0.6)
_CORNERS = 4          # a rectangle's four sides, or five points


def _dotted(p: Path) -> Path | None:
    """The dotted stroke a path of squares in a row stands for, or None."""
    if not p.fill or p.stroke or len(p.subpaths) < _DOTS_MIN:
        return None
    boxes = []
    for sp in p.subpaths:
        if sp.segs.has_curves() or len(sp.segs) > _CORNERS:
            return None
        x0, y0, x1, y1 = b = subpath_bbox(sp)
        if max(x1 - x0, y1 - y0) > _DOT_MAX_PT or any(x not in (x0, x1) or y not in (y0, y1) for x, y in vertices(sp)):
            return None
        boxes.append(b)
    mids = [((x0 + x1) / 2, (y0 + y1) / 2) for x0, y0, x1, y1 in boxes]
    size = max(max(x1 - x0, y1 - y0) for x0, y0, x1, y1 in boxes)
    for k in (0, 1):
        across = [m[1 - k] for m in mids]
        if max(across) - min(across) > _LEVEL_PT:
            continue
        mids.sort(key=lambda m, k=k: m[k])      # type: ignore[misc]
        gaps = [b[k] - a[k] for a, b in zip(mids, mids[1:])]
        pitch = median(gaps)
        if pitch >= _APART * size and max(abs(g - pitch) for g in gaps) <= _EVEN_PT:
            return as_line(p, [mids[0], mids[-1]], size, p.fill_rgb, (size, pitch - size))
    return None


_RUN_MIN = 15          # a grid line of grey dots, a path each: 15 or more (pdf-stress seed 24, 41bc95d16c7e: 60 to 193)
_RUN_DOT_PT = 1.5      # each 1.5 pt across or less (0.8)
_RUN_SAME_PT = 0.02    # of one size within 0.02 pt (0.0)


def _dot(p: Path) -> Dot | None:
    """A path of one grey dot, a tiny square; or None."""
    if not p.fill or p.stroke or p.fill_rgb is None or len(p.subpaths) != 1 or not is_grey(p.fill_rgb):
        return None
    sp = p.subpaths[0]
    if sp.segs.has_curves() or len(sp.segs) > _CORNERS:
        return None
    x0, y0, x1, y1 = subpath_bbox(sp)
    w, h = x1 - x0, y1 - y0
    return Dot(p, ((x0 + x1) / 2, (y0 + y1) / 2), w) if 0 < w <= _RUN_DOT_PT and abs(w - h) <= _RUN_SAME_PT else None


def _step(a: Dot, b: Dot) -> Point:
    return b.at[0] - a.at[0], b.at[1] - a.at[1]


def _follows(run: list[Dot], d: Dot) -> bool:
    """Is d alike, and one step on: the run's first, level or upright and
    twice a dot's size or more?"""
    a = run[0]
    if d.path.fill_rgb != a.path.fill_rgb or abs(d.size - a.size) > _RUN_SAME_PT:
        return False
    dx, dy = _step(run[-1], d)
    if len(run) == 1:
        return min(abs(dx), abs(dy)) <= _LEVEL_PT and max(abs(dx), abs(dy)) >= _APART * a.size
    ux, uy = _step(a, run[1])
    return abs(dx - ux) <= _EVEN_PT and abs(dy - uy) <= _EVEN_PT


def dotted_rules(paths: list[Path]) -> list[Path]:
    """Each such path as a dotted stroke; and each run of 15 single dots or
    more, a path each, level or upright, one step apart (a dotted grid whose
    strokes were made outlines, each dot of it: read as 1356 square points)."""
    paths = [_dotted(p) or p for p in paths]
    lines: dict[int, tuple[int, Path]] = {}
    for r in runs(paths, _dot, _follows, _RUN_MIN):
        a, last = r.pieces[0], r.pieces[-1]
        lines[r.start] = (r.stop, as_line(a.path, [a.at, last.at], a.size, a.path.fill_rgb, (a.size, max(map(abs, _step(a, r.pieces[1]))) - a.size)))
    return with_lines(paths, lines)
