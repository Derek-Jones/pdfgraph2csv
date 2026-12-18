"""Which symbols may be a graph's data points: near it (or drawn in it)
and of a marker's size.  Asked by chart recognition (stages/charts.py:
whether a graph has markers of its own) and by naming and output alike,
so the decision lives here, below them all (it was in output/rows.py,
which recognition then had to import)."""

from __future__ import annotations

from collections.abc import Set as AbstractSet
from typing import TYPE_CHECKING

from ..colours import color_name
from ..geometry import overlap_area, rect_area
from ..graphs import clip_graph
from ..model import GraphOut, Legend, Symbol
from . import BOX_SHAPES
from .finance import PRICE_SHAPES

if TYPE_CHECKING:
    from ..options import Options
    from ..page import Page


def legend_looks(legend: Legend) -> set[tuple[str, str]]:
    """(shape, colour) of the legend keys: markers that look like a key."""
    return {(k["shape"], color_name(k["rgb"])[1]) for k in legend.symbols()}


_MARKER_MAX_PT = 3.5    # markers up to 3.5 pt are reported in any plot
_MARKER_MAX_SIDE = 0.4  # (or 0.4 of a small plot's side)
_KEY_MAX_SIDE = 0.25    # a bigger legend-like marker up to a quarter of the side


def marker_sized(s: Symbol, g: GraphOut, opts: Options, keyed: AbstractSet[tuple[str, str]] = frozenset()) -> bool:
    """Whether a symbol is small enough to be a marker of graph g.  Markers
    are small: at most --max-symbol-frac (0.1) of the plot's shorter side,
    but in tiny panels (small multiples) a few points of marker are still
    a large share of the panel, so 3.5 pt (at most 0.4 of the side) always
    passes.  A shape with the shape and colour of a legend key is a marker
    up to a quarter of the side (charts that print an id inside each big
    marker); the keys themselves are not (ggplot draws a big white square
    behind each key).  Bars, line corners, lone error bars and heat-map
    tiles have no marker size (2602.04824v1-010: a 5 x 5 map's tiles, 36
    pt wide)."""
    if s["shape"] in ("bar", "line", "stem", "tick", "errorbar", "tile") or s["shape"] in BOX_SHAPES or s["shape"] in PRICE_SHAPES or \
            s.get("cell") or s.get("marker"):
        return True
    x0, y0, x1, y1 = g["rect"]
    side = min(x1 - x0, y1 - y0)
    if s["size"] <= max(opts.max_frac * side, min(_MARKER_MAX_PT, _MARKER_MAX_SIDE * side)):
        return True
    return s["size"] <= _KEY_MAX_SIDE * side and (s["shape"], color_name(s["rgb"])[1]) in keyed


_OUTSIDE_SIDES = 0.5  # a point outside its graph by half its size is not reported
_CLIP_SHARE = 0.1     # a clip sharing under 10% with its graph belongs elsewhere
_EDGE_SIZES = 0.25    # (unless it holds the graph, the marker's middle within a quarter of its size)


def reportable(graphs: list[GraphOut], s: Symbol, g: GraphOut, d: float, opts: Options, key: bool = False, keyed: AbstractSet[tuple[str, str]] = frozenset(), *, page: Page) -> bool:
    """Whether a symbol at distance d from its graph g may be one of its
    data points: not far from every graph (more than half the graph's
    larger side) nor drawn in a plot box that is not a graph found, unless
    drawn in g or a legend key; and of marker size."""
    x0, y0, x1, y1 = g["rect"]
    w, h = x1 - x0, y1 - y0
    if not key and clip_graph(graphs, s, page=page) is not g:
        if d > _OUTSIDE_SIDES * max(w, h):
            return False                  # far from every graph (and not drawn in one)
        c = s.get("clip")
        # (a clip holding the whole graph - the page's - is no other plot's
        # box for a marker on the box's edge, its middle within a quarter
        # of its size: SensitizationDegenChanges-010's triangles at 0, their
        # middles 0.04 pt under the x axis, the page their clip; drawings
        # further off stay out: song2025rigorous-002's stippled hare)
        if d > 0 and c and overlap_area(g["rect"], c) < _CLIP_SHARE * max(rect_area(c), 1e-9) and \
                not (d <= _EDGE_SIZES * s["size"] and c[0] <= x0 and c[1] <= y0 and c[2] >= x1 and c[3] >= y1):
            return False                  # drawn in a plot box that is not a graph found
    return marker_sized(s, g, opts, keyed if not key else frozenset())
