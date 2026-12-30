"""Points drawn as strokes of no length: Mathematica's PostScript sets a
point as a line to where it began, its round caps all that shows
(2001.10488v4-225: two scatter plots, 4,926 strokes 2.16 pt wide).  Each
becomes a filled circle as wide as the stroke, the shape every other
program's points have.
"""

from __future__ import annotations

import collections
from typing import Optional

from ..model import RGB, Path, Point, Seg, Segs, Subpath

_NO_LENGTH_PT = 0.01       # a stroke ending within 0.01 pt of its start (2001.10488v4-225: 0.0)
_POINT_MIN_PT = 1.4        # 1.4 pt wide or more (2.16; a minor tick of no length is under 1: R with tcl = 0, 0.75)
_POINTS_MIN = 10           # ten places or more in one width and colour (337 and 1318)
_EVEN_FRAC = 0.05          # a dotted line's dots, each as far from the last as the others within 5%, are no points
_EVEN_SHARE = 0.5          # (half of its steps or more; 2001.10488v4-225: under 0.1)
_KAPPA = 0.5522847498      # a quarter circle's control points, so far along its tangents

_Pen = tuple[float, Optional[RGB]]


def _place(p: Path) -> tuple[_Pen, Point] | None:
    """The pen (width, colour) and place of a round-capped stroke of no
    length wide enough for a point, else None."""
    if not p.stroke or p.fill or len(p.subpaths) != 1 or p.style is None or p.style.cap != 1 or \
            not p.line_width or p.line_width < _POINT_MIN_PT:
        return None
    sp = p.subpaths[0]
    if len(sp.segs) != 1 or sp.segs.has_curves():
        return None
    (x, y), end = sp.start, sp.segs[0][-1]
    if abs(end[0] - x) > _NO_LENGTH_PT or abs(end[1] - y) > _NO_LENGTH_PT:
        return None
    return (round(p.line_width, 2), p.stroke_rgb), (x, y)


def _evenly_apart(places: list[Point]) -> bool:
    """Do most of the places, in drawing order, follow each other at one
    distance: the dots of a dotted line?"""
    steps = sorted(((b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2) ** 0.5 for a, b in zip(places, places[1:]))
    mid = steps[len(steps) // 2]
    return sum(1 for d in steps if abs(d - mid) <= _EVEN_FRAC * mid) >= _EVEN_SHARE * len(steps)


def _disc(c: Point, r: float) -> Subpath:
    """A circle in four curves."""
    x, y = c
    k = _KAPPA * r
    segs: list[Seg] = [
        ("c", (x + r, y + k), (x + k, y + r), (x, y + r)), ("c", (x - k, y + r), (x - r, y + k), (x - r, y)),
        ("c", (x - r, y - k), (x - k, y - r), (x, y - r)), ("c", (x + k, y - r), (x + r, y - k), (x + r, y))]
    return Subpath((x + r, y), Segs(segs), True)


def point_strokes(paths: list[Path]) -> list[Path]:
    """Each such stroke made a filled circle, where ten or more in one
    width and colour are set at places of their own, not evenly apart."""
    found = [_place(p) for p in paths]
    places: dict[_Pen, list[Point]] = collections.defaultdict(list)
    for f in found:
        if f is not None:
            places[f[0]].append(f[1])
    pens = {pen for pen, ps in places.items()
            if len(own := list(dict.fromkeys(ps))) >= _POINTS_MIN and not _evenly_apart(own)}
    if not pens:
        return paths
    return [p if f is None or f[0] not in pens else
            p.replace(subpaths=[_disc(f[1], (p.line_width or 0.0) / 2)], fill=True, stroke=False, fill_rgb=p.stroke_rgb)
            for p, f in zip(paths, found)]
