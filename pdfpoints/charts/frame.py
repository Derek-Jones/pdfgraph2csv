"""One orientation for the chart finders: a chart whose values run along x (lying
bars, boxes, violins) is read as an upright one with x and y exchanged, and
what is found is turned back.  So each rule is written once, for values
that run upward.
"""

from __future__ import annotations

from array import array
from collections.abc import Iterable
from typing import NamedTuple

from ..geometry import swap_xy
from ..model import Axis, Box, GraphOut, Path, Point, Segs, Subpath, Symbol, is_nominal
from ..model.basic import resolve_named_tuple
from ..scope import once_a_page


class Frame(NamedTuple):
    """A graph with its values upward: `places` is the axis its bars, boxes
    or violins stand along, `values` the one they are read on, `rect` its
    plot box.  `lying`: x and y are exchanged from the page's."""
    rect: Box
    places: Axis
    values: Axis
    lying: bool

    def box(self, b: Box) -> Box:
        """A box of the page in this frame, or one of this frame in the page."""
        return swap_xy(b, self.lying)

    def point(self, q: Point) -> Point:
        """The same for a point."""
        return (q[1], q[0]) if self.lying else q

    def ticks(self) -> list[float]:
        """The places of the categories (none along a number scale)."""
        m = self.places["map"]
        return [t for t, _ in m["ticks"]] if m["kind"] == "nominal" else []

    def back(self, found: list[tuple[Box, list[Symbol]]]) -> list[tuple[Box, list[Symbol]]]:
        """Boxes and their points found in this frame, in the page's (the
        points changed in place)."""
        if self.lying:
            for _b, pts in found:
                turn_symbols(pts)
        return [(swap_xy(b), pts) for b, pts in found] if self.lying else found


resolve_named_tuple(Frame, globals())


def frame_of(graph: GraphOut, lying: bool) -> Frame:
    """The graph's frame, its values up the page or (`lying`) along it."""
    return Frame(swap_xy(graph["rect"]), graph["y"], graph["x"], True) if lying else \
        Frame(graph["rect"], graph["x"], graph["y"], False)


_CORNER_TICK_FRAC = 0.1  # a plot box run on past its axis lines by corner ticks: a tenth of it at most (97f14f6024ac: 0.01)


def box_inside_axes(g: GraphOut) -> Box:
    """The plot box from its axis lines on, where it begins at the ends of
    the ticks at its corner (pdf-stress seed 21's 97f14f6024ac: a tick at a
    marker's x, below the x axis line, is no error bar; matplotlib's bar's
    box is 3.5 pt wider)."""
    x0, y0, x1, y1 = g["rect"]
    xa, ya = g["x"], g["y"]
    if xa["has_line"] and xa["orient"] == "x" and y0 < xa["pos"] < y0 + _CORNER_TICK_FRAC * (y1 - y0):
        y0 = xa["pos"]
    if ya["has_line"] and ya["orient"] == "y" and x0 < ya["pos"] < x0 + _CORNER_TICK_FRAC * (x1 - x0):
        x0 = ya["pos"]
    return x0, y0, x1, y1


def lies(graph: GraphOut) -> bool:
    """Are the graph's categories up its y axis and its values along x?"""
    return is_nominal(graph["y"]) and not is_nominal(graph["x"])


def turn_symbols(symbols: Iterable[Symbol]) -> None:
    """Symbols of a turned frame put back in the page's (in place)."""
    for s in symbols:
        s.cx, s.cy = s.cy, s.cx


def _turned_subpath(sp: Subpath) -> Subpath:
    c = sp.segs.coords
    t = array("d", c)
    t[0::2], t[1::2] = c[1::2], c[0::2]
    return Subpath((sp.start[1], sp.start[0]), Segs.raw(sp.segs.kinds, t), sp.closed)


@once_a_page
def turned_paths(paths: list[Path]) -> list[Path]:
    """The page's paths with x and y exchanged, those that may be a part of
    a bar: the subpaths of curves alone (round markers: 460-201 has 300 000)
    are left out, and paths of nothing else."""
    out: list[Path] = []
    for p in paths:
        sps = [_turned_subpath(sp) for sp in p.subpaths if sp.segs and (ord("l") in sp.segs.kinds)]
        if sps:
            out.append(p.replace(subpaths=sps, clip=swap_xy(p.clip) if p.clip is not None else None))
    return out
