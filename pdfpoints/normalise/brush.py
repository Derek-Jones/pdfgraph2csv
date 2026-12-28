"""A line drawn as a brush: a run of tiny stroked circles drawn one after
another along a curve, each moved on evenly by 0.3 of its size or less
(the user's 61676858-134: its solid line 998 stroked circles 1.3 pt
across, 0.35 pt apart - each was read as a marker).  Such a run becomes
one stroked line through their middles.
"""

from __future__ import annotations

import math

from ..geometry import exact_sum, subpath_bbox
from ..model import Path, Seg, Segs, Subpath
from .runs import Dot, runs, with_lines

_CIRCLE_MAX_PT = 3.0  # each under 3 pt across (61676858-134: 1.3)
_STEP_SIZES = 0.3    # each within 0.3 of its size of the last (61676858-134: 0.35 pt of 1.3, 0.27)
_EVEN_STEPS = 3.0    # its longest step at most three times the median (61676858-134: 0.35, once 0.70)
_ALONG_FRAC = 0.5    # the run moving along x by half its length or more (61676858-134: 0.95)
_RUN_MIN = 20        # twenty circles or more (61676858-134: 998)


def _circle(p: Path) -> Dot | None:
    """A tiny stroked circle - one subpath of curves under 3 pt across,
    stroked only - or None."""
    # (a little circle: curves only - straight strokes are pieces of a
    # line already, or markers' arms: 61676858-74's 441 000 strokes of
    # 0.01 pt, symbols-on-axes' plus signs)
    if not p.stroke or p.fill or len(p.subpaths) != 1 or any(q[0] != "c" for q in p.subpaths[0].segs):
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
    steps = sorted(math.dist(a.at, b.at) for a, b in zip(run, run[1:]))
    # (evenly: a brush moves on by about one step each time - points of
    # a scatter drawn in order of x overlap unevenly,
    # Statistical_Test_Coverage_for_Linux's open circles)
    # (and along x, one way, as a curve over the x axis goes: a box
    # plot's outliers stacked in a column are points - S1383762124002030)
    xs = [c.at[0] for c in run]
    one_way = all(b >= a for a, b in zip(xs, xs[1:])) or all(b <= a for a, b in zip(xs, xs[1:]))
    return steps[-1] <= _EVEN_STEPS * steps[len(steps) // 2] and abs(xs[-1] - xs[0]) >= _ALONG_FRAC * exact_sum(steps) and one_way


def brush_lines(paths: list[Path]) -> list[Path]:
    """Runs of twenty such circles or more, drawn one after another in one
    colour and width, each within 0.3 of its size of the last, the steps
    even (the longest at most three times the median) and the run going
    one way along x for half its length or more: one line each."""
    lines: dict[int, tuple[int, Path]] = {}
    for r in runs(paths, _circle, _follows, _RUN_MIN):
        if _brushed(r.pieces):
            first = r.pieces[0].path
            segs: list[Seg] = [("l", c.at) for c in r.pieces[1:]]
            lines[r.start] = (r.stop, first.replace(subpaths=[Subpath(r.pieces[0].at, Segs(segs), False)]))
    return with_lines(paths, lines)
