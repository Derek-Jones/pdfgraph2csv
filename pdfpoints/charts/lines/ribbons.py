"""The filled ribbons that translucent lines are flattened into, and the
colours of their blends: shared by cut.py (one line to a colour) and
tangled.py (several).
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import NamedTuple

from ...colours import is_coloured
from ...geometry import bbox_of, exact_sum, flatten_subpath, polygon_area
from ...model import RGB, Box, GraphOut, Path, Point
from ...model.basic import resolve_named_tuple

LINE_WIDTH_PT = (0.1, 1.5)    # a line's width (Fine_grainedDataSetAndAnalysi-033: 0.5)
_LONG_WIDTHS = 8          # a ribbon: half its outline 8 widths long or more (a square tile: 4)
BLEND_OFF = 0.02          # a blend within 0.02 a channel of what the two colours give (0.005)
_ALPHA = (0.3, 0.95)      # each line's opacity (0.7)
_ROOM_MIN = 0.1           # the colour under is no near-white: a channel 0.1 from white or more


class Piece(NamedTuple):
    polygon: Sequence[Point]
    box: Box
    area: float
    width: float
    idx: int


resolve_named_tuple(Piece, globals())


def ribbon_pieces(graph: GraphOut, paths: list[Path], greys: bool = False) -> tuple[dict[RGB, list[Piece]], float, float]:
    """The coloured fills inside the plot by colour, and the shares of
    their area that are thin, and long and thin.  `greys`: the greys too."""
    x0, y0, x1, y1 = graph["rect"]
    out: dict[RGB, list[Piece]] = {}
    thin = long = total = 0.0
    for p in paths:
        rgb = p.fill_rgb
        if not p.fill or p.stroke or rgb is None or not greys and not is_coloured(rgb):
            continue
        for sp in p.subpaths:
            pts = flatten_subpath(sp)
            if len(pts) < 3:
                continue
            b = bbox_of(pts)
            if b[0] < x0 - 1 or b[2] > x1 + 1 or b[1] < y0 - 1 or b[3] > y1 + 1:
                continue
            area = abs(polygon_area(pts))
            half = exact_sum(abs(a[0] - c[0]) + abs(a[1] - c[1]) for a, c in zip(pts, [*pts[1:], pts[0]])) / 2
            width = area / half if half else 0.0
            total += area
            if width <= LINE_WIDTH_PT[1]:
                thin += area
                long += area if half >= _LONG_WIDTHS * width else 0.0
                out.setdefault(rgb, []).append(Piece(pts, b, area, width, p.idx))
    return (out, thin / total, long / total) if total else (out, 0.0, 0.0)


def blend_share(c: RGB, under: RGB, over: RGB) -> float | None:
    """Is `c` the colour `over`, translucent on white, laid on `under`?
    (`over` as seen on white: 1 - a + a k; on another colour u: (1 - a) u
    + a k.)  The share of what is under that shows, 1 - a, or None."""
    room = [1 - u for u in under]
    gone = [o - v for o, v in zip(over, c)]
    if max(room) < _ROOM_MIN:
        return None
    share = exact_sum(g * r for g, r in zip(gone, room)) / exact_sum(r * r for r in room)
    fits = 1 - _ALPHA[1] <= share <= 1 - _ALPHA[0] and all(abs(g - share * r) <= BLEND_OFF for g, r in zip(gone, room))
    return share if fits else None
