"""Dashes written out one by one: a dashed line whose every dash is a stroked
path of its own.  They are pieces of a line: no two that cross are a "+" or
"x", and none is an error bar."""

from __future__ import annotations

import math
from collections.abc import Sequence

from ..geometry import exact_sum, median, vertices
from ..model import Path

# (all from pdf-stress seed 13, 7d7c758fc028: 16 black dashed lines, some
# 7000 dashes 0.56 pt long, 0.24 pt apart)
_RUN_MIN = 20          # dashes drawn one after another: 20 or more (300)
_LONG_MAX_PT = 6.0     # each 6 pt long or less
_LONG_FRAC = 0.1       # nine tenths of them as long as each other within a tenth
_LIKE_SHARE = 0.9
_GAP = (0.3, 1.5)      # the gaps 0.3 to 1.5 times their median (a corner cuts one short)
_GAP_MAX = 3.0         # which is three dashes long at most
_ON_SHARE = 0.8        # four fifths of them running on (0.97)
_ON_COS = 0.707         # within 45 degrees
_SEGS_MAX = 3          # a dash round a corner or two


def written_dashes(paths: Sequence[Path]) -> set[int]:
    """The paths (their numbers) that are dashes of such lines."""
    out: set[int] = set()
    run: list[tuple[Path, list[tuple[float, float]]]] = []
    for p in [*paths, None]:
        pts = None
        if p is not None and p.stroke and not p.fill and not p.dash and len(p.subpaths) == 1:
            sp = p.subpaths[0]
            if not sp.closed and 1 <= len(sp.segs) <= _SEGS_MAX and all(s[0] == "l" for s in sp.segs):
                pts = vertices(sp)
                if _long(pts) > _LONG_MAX_PT:
                    pts = None
        if p is not None and pts is not None and (not run or (
                p.stroke_rgb == run[-1][0].stroke_rgb and p.style == run[-1][0].style and
                math.dist(run[-1][1][-1], pts[0]) <= _GAP_MAX * _LONG_MAX_PT)):
            run.append((p, pts))
            continue
        _judge(run, out)
        run = [(p, pts)] if p is not None and pts is not None else []
    return out


def _long(pts: list[tuple[float, float]]) -> float:
    return exact_sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


def _judge(run: list[tuple[Path, list[tuple[float, float]]]], out: set[int]) -> None:
    """Add a run's paths where they are dashes: as long as each other, as
    far from the one before, but where one line ends and the next begins."""
    if len(run) < _RUN_MIN:
        return
    longs = [_long(pts) for _p, pts in run]
    mid = median(longs)
    if mid <= 0 or sum(1 for d in longs if abs(d - mid) <= _LONG_FRAC * mid) < _LIKE_SHARE * len(run):
        return
    gaps = [math.dist(a[1][-1], b[1][0]) for a, b in zip(run, run[1:])]
    gap = median(gaps)
    # (each running on into its gap: a plus's two strokes, the second back
    # across the first, are as evenly drawn - ESEUR-013)
    if sum(1 for a, b in zip(run, run[1:]) if _runs_on(a[1], b[1][0])) < _ON_SHARE * len(gaps):
        return
    if 0 < gap <= _GAP_MAX * mid and sum(1 for d in gaps if _GAP[0] * gap <= d <= _GAP[1] * gap) >= _LIKE_SHARE * len(gaps):
        out.update(p.idx for p, _pts in run)


def _runs_on(pts: list[tuple[float, float]], to: tuple[float, float]) -> bool:
    """Does a dash point on to the next one's start, within 45 degrees?"""
    (ax, ay), (bx, by) = pts[-2], pts[-1]
    ux, uy, vx, vy = bx - ax, by - ay, to[0] - bx, to[1] - by
    return ux * vx + uy * vy >= _ON_COS * math.hypot(ux, uy) * math.hypot(vx, vy)
