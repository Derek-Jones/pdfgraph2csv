"""A line drawn as a brush: a run of tiny stroked circles drawn one after
another along a curve, each moved on evenly by 0.3 of its size or less
(the user's 61676858-134: its solid line 998 stroked circles 1.3 pt
across, 0.35 pt apart - each was read as a marker).  Such a run becomes
one stroked line through their middles.  Or a line drawn as dust: a
stroke too short to be seen for each step of a long table (dust_lines).
"""

from __future__ import annotations

import math

from ..geometry import exact_sum, median, subpath_bbox
from ..model import Path, Seg, Segs, Subpath
from .runs import Dot, runs, with_lines

_CIRCLE_MAX_PT = 3.0  # each under 3 pt across (61676858-134: 1.3)
_STEP_SIZES = 0.35   # each within 0.35 of its size of the last (61676858-134: 0.35 pt of 1.3, 0.27; 61676858-107: 0.33)
_EVEN_STEPS = 3.0    # its longest step at most three times the median (61676858-134: 0.35, once 0.70)
_EVEN_NEAR = 20      # of the twenty steps round it (61676858-107: 0.33 to 0.07 along the curve)
_SHORT_STEP_SIZES = 0.3  # (0.3 in a shorter run: King_PhD-261's scatter circles)
_LONG_RUN_MIN = 1000  # (in a run of a thousand circles or more: 9999)
_ALONG_FRAC = 0.5    # the run moving along x by half its length or more (61676858-134: 0.95)
_RUN_MIN = 20        # twenty circles or more (61676858-134: 998)


def _circle(p: Path) -> Dot | None:
    """A tiny stroked circle - one subpath of curves under 3 pt across,
    stroked only - or None."""
    # (a little circle: curves only - straight strokes are pieces of a
    # line already, or markers' arms: 61676858-74's 441 000 strokes of
    # 0.01 pt, symbols-on-axes' plus signs)
    if not p.stroke or p.fill or len(p.subpaths) != 1 or p.subpaths[0].segs.curves() < len(p.subpaths[0].segs):
        return None
    x0, y0, x1, y1 = subpath_bbox(p.subpaths[0])
    size = max(x1 - x0, y1 - y0)
    return Dot(p, ((x0 + x1) / 2, (y0 + y1) / 2), size) if 0 < size < _CIRCLE_MAX_PT else None


def _follows(run: list[Dot], c: Dot) -> bool:
    """Is c drawn right after the run, in its pen, a small step on?"""
    last = run[-1]
    return c.path.stroke_rgb == last.path.stroke_rgb and c.path.style == last.path.style and c.path.idx == last.path.idx + 1 and \
        0 < math.dist(c.at, last.at) <= _STEP_SIZES * c.size


def _brushed(run: list[Dot]) -> bool:
    """Are the steps of a run even, going one way along x?"""
    steps = [math.dist(a.at, b.at) for a, b in zip(run, run[1:])]
    # (evenly: a brush moves on by about one step each time - points of
    # a scatter drawn in order of x overlap unevenly,
    # Statistical_Test_Coverage_for_Linux's open circles; a long run next to
    # the steps round it: a curve of even steps along x climbs in long ones
    # and levels off in short ones, 61676858-107)
    if len(run) < _LONG_RUN_MIN:
        even = max(steps) <= min(_EVEN_STEPS * median(steps), _SHORT_STEP_SIZES * run[0].size)
    else:
        even = steps[0] <= _EVEN_STEPS * median(steps[:_EVEN_NEAR]) and all(
            steps[i] <= _EVEN_STEPS * median(steps[max(0, i - _EVEN_NEAR // 2):i + _EVEN_NEAR // 2 + 1]) for i in range(1, len(steps)))
    # (and along x, one way, as a curve over the x axis goes: a box
    # plot's outliers stacked in a column are points - S1383762124002030)
    xs = [c.at[0] for c in run]
    one_way = all(b >= a for a, b in zip(xs, xs[1:])) or all(b <= a for a, b in zip(xs, xs[1:]))
    return even and abs(xs[-1] - xs[0]) >= _ALONG_FRAC * exact_sum(steps) and one_way


def brush_lines(paths: list[Path]) -> list[Path]:
    """Runs of twenty such circles or more, drawn one after another in one
    colour and width, each within 0.35 of its size of the last, the steps
    even (each at most three times the median; of those round it, in a run of a thousand) and the run going
    one way along x for half its length or more: one line each."""
    lines: dict[int, tuple[int, Path]] = {}
    for r in runs(paths, _circle, _follows, _RUN_MIN):
        if _brushed(r.pieces):
            first = r.pieces[0].path
            segs: list[Seg] = [("l", c.at) for c in r.pieces[1:]]
            lines[r.start] = (r.stop, first.replace(subpaths=[Subpath(r.pieces[0].at, Segs(segs), False)]))
    return with_lines(paths, lines)


_DUST_PT = 0.1       # 61676858-107: a curve of 1.5 million strokes each under 0.1 pt long (most 0.0), one after another
_DUST_GAP_PT = 0.1   # each begun within 0.1 pt of the last one's end (0.0)
_DUST_MIN = 1000     # a thousand strokes or more
_DUST_STEP_PT = 0.1  # drawn as one line, its corners 0.1 pt apart or more


def dust_lines(paths: list[Path]) -> list[Path]:
    """Runs of a thousand strokes or more in one colour and width, each a
    straight piece too short to be seen begun where the last one ended: one
    solid line each, with a corner every 0.1 pt (61676858-107's and -74's
    simulated waiting times, the lines() of a million values: read stroke
    by stroke they took minutes and gave a row for each)."""
    if len(paths) < _DUST_MIN:
        return paths
    lines: dict[int, tuple[int, Path]] = {}
    start, pts = 0, [(0.0, 0.0)]
    first: Path | None = None
    end = (0.0, 0.0)

    def close(stop: int) -> None:
        if first is not None and stop - start >= _DUST_MIN and len(pts) > 2:
            lines[start] = (stop, first.replace(subpaths=[Subpath(pts[0], Segs([("l", q) for q in pts[1:]]), False)], dash=None))

    for i, p in enumerate(paths):
        to = p.subpaths[0].segs.single_line_end() if p.stroke and not p.fill and len(p.subpaths) == 1 else None
        if to is None or math.dist(p.subpaths[0].start, to) > _DUST_PT:
            close(i)
            first = None
            continue
        a = p.subpaths[0].start
        if first is None or p.stroke_rgb != first.stroke_rgb or p.line_width != first.line_width or math.dist(a, end) > _DUST_GAP_PT:
            close(i)
            first, start, pts = p, i, [a]
        end = to
        if math.dist(to, pts[-1]) >= _DUST_STEP_PT:
            pts.append(to)
    close(len(paths))
    return with_lines(paths, lines)
