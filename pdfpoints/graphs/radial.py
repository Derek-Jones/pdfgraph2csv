"""Charts with no x and y axes: polar plots (angles labelled in degrees
round a ring, radii along a spoke), radar (spider) charts (categories at
the ends of spokes, values out from the centre), ternary plots (three
scales on the sides of a triangle, each point a composition) and parallel
coordinates (upright axes side by side, each with a scale of its own and
a name, records drawn as lines across them).

They are found apart from the graphs of the graphs package
(find_radial), before the page's markers are read; the markers inside
them are then taken from the page's symbols (take_symbols), and once the
other graphs are done each chart gives its rows (radial_rows):

* polar: x_coord the angle (degrees, as the labels count them), y_coord
  the radius on the radial scale;
* radar: x_coord the category of the nearest spoke, y_coord the value;
* ternary: x_coord, y_coord and z_coord the components read on the
  bottom, right and left sides (each point's barycentric weight of the
  corner its side's labels rise towards, on that side's scale);
* parallel coordinates: x_coord the name of the axis a point stands on,
  y_coord its value on that axis's scale.

Markers are points; so are the corners of data lines and filled
polygons (the polygon's closing corner, a repeat of its first, is not;
nor a filled polygon drawn again as its outline; nor a line joining
markers).  Series take the name of a legend sample of their colour (a
short line or patch beside a text) outside the chart.
"""

from __future__ import annotations

from collections.abc import Sequence

from ..geometry import covered_share, overlap_share
from ..model import (
    Axis,
    Box,
    GraphGeometry,
    Path,
    Symbol,
    Text,
    axes_of,
)
from .parallel import parallel_chart
from .polar import ring_groups, round_chart
from .radial_common import Chart
from .radial_rows import EDGE_SLACK
from .ternary import ternary_chart, triangles_of

# --- rings, spokes and triangles ------------------------------------------


# --- the scales -------------------------------------------------------------


def find_radial(paths: list[Path], texts: list[Text], axes: Sequence[Axis] = (),
                graphs: Sequence[GraphGeometry] = ()) -> list[Chart]:
    """The polar, radar, ternary and parallel-coordinates charts of a page
    (see the module's docstring); `axes` the page's axes and `graphs` its
    graphs of axes (whose axes parallel coordinates do not take)."""
    charts: list[Chart] = []
    used = {id(a) for g in graphs for _k, a in axes_of(g)}
    par = parallel_chart(axes, used, texts)
    if par is not None:
        charts.append(par)
    for group in ring_groups(paths):
        c = round_chart(group, paths, texts)
        if c is not None and not any(_overlap(c.box, o.box) for o in charts):
            charts.append(c)
    for corners, steps in triangles_of(paths):
        t = ternary_chart(corners, steps, paths, texts)
        if t is not None and not any(_overlap(t.box, o.box) for o in charts):
            charts.append(t)
    return charts


def _overlap(a: Box, b: Box) -> bool:
    """Whether two boxes share half the smaller one's area or more."""
    return overlap_share(a, b) >= 0.5


_GRAPH_INSIDE = 0.5  # a graph of axes half inside a chart is a misreading of it


def drop_covered_graphs(graphs: list[GraphGeometry], charts: list[Chart]) -> list[GraphGeometry]:
    """The graphs of x and y axes less those lying half or more inside a
    polar, radar or ternary chart (its labels and grid read as axes)."""
    return [g for g in graphs if not any(covered_share(c.box, g["rect"]) >= _GRAPH_INSIDE for c in charts)]


_MARK_MAX_FRAC = 0.15  # a chart's marker is under 15% of its radius (or side)


def take_symbols(charts: list[Chart], symbols: list[Symbol]) -> list[Symbol]:
    """Give each chart the marker-sized symbols inside it; returns the
    page's other symbols."""
    rest = []
    for s in symbols:
        for c in charts:
            size = c.big if c.kind not in ("ternary", "parallel") else \
                c.sides[0]["length"] if c.kind == "ternary" else c.box[3] - c.box[1]
            if s.idx not in c.grid and s.size <= _MARK_MAX_FRAC * size and \
                    c.inside(s.cx, s.cy, EDGE_SLACK):
                c.symbols.append(s)
                break
        else:
            rest.append(s)
    return rest


# --- rows -------------------------------------------------------------------


