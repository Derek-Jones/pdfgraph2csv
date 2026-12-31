"""Small multiples: panels in rows and columns, the outer ones carrying the
scales the others are read on.  The one place that says how boxes make a
grid and how a panel borrows the scales of its column and row, for every
step that finds panels: axes.frame_panels and axes.framed_grid (grids of
frames), graphs.facets (ggplot2's strips), graphs.sharing (panels that
have not both scales beside them) and graphs.lattice (what is one graph).
"""

from __future__ import annotations

from collections.abc import Iterable, Sequence
from typing import NamedTuple

from .geometry import overlap_area, rect_area
from .model import Axis, Box, GraphGeometry, Pt, axis_copy
from .model.basic import resolve_named_tuple

Stretch = tuple[float, float]     # from, to: a column's sides or a row's foot and top


class Arrangement(NamedTuple):
    """Boxes in rows and columns: each one's column and row, from 1, left
    to right and top to bottom."""
    cols: list[int]
    rows: list[int]

    @property
    def size(self) -> tuple[int, int]:
        """How many columns and rows."""
        return len(set(self.cols)), len(set(self.rows))

    def full(self, least: int = 1) -> bool:
        """Is every place of the grid filled, once, with `least` columns
        and rows or more?"""
        nc, nr = self.size
        return min(nc, nr) >= least and len(self.cols) == nc * nr and len(set(zip(self.cols, self.rows))) == nc * nr


resolve_named_tuple(Arrangement, globals())


def ranks(vals: Sequence[float], near: Pt, down: bool = False) -> list[int]:
    """Each value's place, 1 up, among the distinct values (those within
    `near` of one taken for it), from the least or (`down`) the greatest."""
    sign = -1 if down else 1
    levels: list[float] = []
    for v in sorted(vals, key=lambda v: sign * v):
        if not levels or abs(v - levels[-1]) > near:
            levels.append(v)
    return [next(i for i, lv in enumerate(levels, 1) if abs(v - lv) <= near) for v in vals]


def arrange(boxes: Sequence[Box], near: Pt) -> Arrangement:
    """Boxes in columns by their left sides and rows by their tops, level
    within `near` (their other sides may differ: labels of other widths)."""
    return Arrangement(ranks([b[0] for b in boxes], near), ranks([b[3] for b in boxes], near, down=True))


def same_stretch(a: Stretch, b: Stretch, near: Pt) -> bool:
    """Do two columns (rows) run from and to the same places?"""
    return abs(a[0] - b[0]) <= near and abs(a[1] - b[1]) <= near


def column_of(b: Box) -> Stretch:
    return b[0], b[2]


def row_of(b: Box) -> Stretch:
    return b[1], b[3]


def stretches(found: Iterable[Stretch], near: Pt) -> list[Stretch]:
    """The distinct columns (or rows) among those given, in their order."""
    out: list[Stretch] = []
    for s in found:
        if not any(same_stretch(t, s, near) for t in out):
            out.append(s)
    return out


def covered_by_half(box: Box, others: Iterable[Box], share: float = 0.5) -> bool:
    """Does one of the plot boxes `others` share over half (`share`) of
    itself or of `box`: is a panel there already?"""
    return any(overlap_area(box, h) > share * min(rect_area(box), rect_area(h)) for h in others)


def at_side(a: Axis, pos: float) -> Axis:
    """Axis `a` at another panel's side, at `pos`: without labels, which
    stay with `a`, and marked shared."""
    return axis_copy(a, pos=pos, labels=[], shared=True)


def borrowed(a: Axis, box: Box, along: Stretch | None = None) -> Axis:
    """Axis `a` of a panel's column or row at the panel itself: at its foot
    or left side, without labels, marked shared (`along`: running so far)."""
    pos = box[1] if a["orient"] == "x" else box[0]
    if along is None:
        return at_side(a, pos)
    return axis_copy(a, pos=pos, lo=along[0], hi=along[1], labels=[], shared=True)


class Lent(NamedTuple):
    """A scale lent to a panel that has none of its own that way."""
    panel: Box
    axis: Axis


resolve_named_tuple(Lent, globals())


def lend_scales(scales: Iterable[Axis], panels: Iterable[Box], near: Pt) -> list[Lent]:
    """The scales some panels lack, from the panels in line with them: the
    one rule for a panel without a scale of its own.  It is read on the x
    scale of its column (panels of the same two sides, within `near`) and on
    the y scale of its row (the same foot and top): the nearest panel's that
    has one, at the side where it stands there, its labels left behind."""
    panels, scales = list(panels), list(scales)
    out: list[Lent] = []
    for i, k in enumerate(("x", "y")):
        foot, top = 1 - i, 3 - i
        placed: list[tuple[Box, int, Axis]] = []       # a panel, the side its scale stands at, the scale
        for a in scales:
            if a["orient"] == k and (own := [(abs(a["pos"] - q[j]), j, q) for q in panels for j in (foot, top)
                                             if same_stretch((a["lo"], a["hi"]), (q[i], q[i + 2]), near)]):
                _off, side, q = min(own)
                placed.append((q, side, a))
        have = {q for q, _side, _a in placed}
        for b in panels:
            line = [(abs(q[foot] - b[foot]), n) for n, (q, _side, _a) in enumerate(placed) if same_stretch((q[i], q[i + 2]), (b[i], b[i + 2]), near)]
            if line and b not in have:
                _q, side, a = placed[min(line)[1]]
                out.append(Lent(b, at_side(a, b[side])))
    return out


def shared_panel(xa: Axis, ya: Axis, box: Box) -> GraphGeometry:
    """A panel on the scales of its column and its row."""
    return {"x": borrowed(xa, box), "y": borrowed(ya, box), "rect": box}
