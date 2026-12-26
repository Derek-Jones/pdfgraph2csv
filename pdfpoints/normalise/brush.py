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

_CIRCLE_MAX_PT = 3.0  # each under 3 pt across (61676858-134: 1.3)
_STEP_SIZES = 0.3    # each within 0.3 of its size of the last (61676858-134: 0.35 pt of 1.3, 0.27)
_EVEN_STEPS = 3.0    # its longest step at most three times the median (61676858-134: 0.35, once 0.70)
_ALONG_FRAC = 0.5    # the run moving along x by half its length or more (61676858-134: 0.95)
_RUN_MIN = 20        # twenty circles or more (61676858-134: 998)


def _circle_middle(p: Path) -> tuple[float, float, float] | None:
    """The middle and size of a tiny stroked circle - one subpath of
    curves under 3 pt across, stroked only - or None."""
    # (a little circle: curves only - straight strokes are pieces of a
    # line already, or markers' arms: 61676858-74's 441 000 strokes of
    # 0.01 pt, symbols-on-axes' plus signs)
    if not p.stroke or p.fill or len(p.subpaths) != 1 or any(q[0] != "c" for q in p.subpaths[0].segs):
        return None
    x0, y0, x1, y1 = subpath_bbox(p.subpaths[0])
    size = max(x1 - x0, y1 - y0)
    if not 0 < size < _CIRCLE_MAX_PT:
        return None
    return (x0 + x1) / 2, (y0 + y1) / 2, size


def brush_lines(paths: list[Path]) -> list[Path]:
    """Runs of twenty such circles or more, drawn one after another in one
    colour and width, each within 0.3 of its size of the last, the steps
    even (the longest at most three times the median) and the run going
    one way along x for half its length or more: one line each."""
    out: list[Path] = []
    run: list[tuple[Path, tuple[float, float, float]]] = []

    def flush() -> None:
        steps = sorted(math.hypot(b[1][0] - a[1][0], b[1][1] - a[1][1]) for a, b in zip(run, run[1:]))
        # (evenly: a brush moves on by about one step each time - points of
        # a scatter drawn in order of x overlap unevenly,
        # Statistical_Test_Coverage_for_Linux's open circles)
        # (and along x, one way, as a curve over the x axis goes: a box
        # plot's outliers stacked in a column are points - S1383762124002030)
        xs = [m[0] for _, m in run]
        along = abs(xs[-1] - xs[0]) >= _ALONG_FRAC * exact_sum(steps) if steps else False
        one_way = all(b >= a for a, b in zip(xs, xs[1:])) or all(b <= a for a, b in zip(xs, xs[1:]))
        if len(run) >= _RUN_MIN and steps[-1] <= _EVEN_STEPS * steps[len(steps) // 2] and along and one_way:
            first = run[0][0]
            pts = [(m[0], m[1]) for _, m in run]
            segs: list[Seg] = [("l", q) for q in pts[1:]]
            out.append(first.replace(subpaths=[Subpath(pts[0], Segs(segs), False)]))
        else:
            out.extend(p for p, _ in run)
        run.clear()
    for p in paths:
        m = _circle_middle(p)
        if m is not None and run:
            last, lm = run[-1]
            if p.stroke_rgb == last.stroke_rgb and p.style == last.style and p.idx == last.idx + 1 and \
                    0 < math.hypot(m[0] - lm[0], m[1] - lm[1]) <= _STEP_SIZES * m[2]:
                run.append((p, m))
                continue
        flush()
        if m is not None:
            run.append((p, m))
        else:
            out.append(p)
    flush()
    return out
