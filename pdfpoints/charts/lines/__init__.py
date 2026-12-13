"""The vertices of data lines: stroked polylines (also as dashes chained),
lines drawn as filled outlines or as dashes, joined across gaps, put on
a common grid; arrowheads and smoothing.

The package: find_line_series (here) gathers the lines of a graph from
stroked (stroked polylines, stroked dashes, staircases, arrowheads),
dashed (lines drawn as filled dashes), outlined (lines drawn as filled
outlines: ribbons, runs, slices) and resample (corners put on a grid or
at category slots); shared holds the helpers they share.
"""


import math
from collections.abc import Sequence

from ...geometry import (
    axis_aligned,
    inside_rect,
    vertices,
)
from ...model import Box, GraphOut, LineSeries, Path, Point
from ..bars import inner_frames
from ..common import _LINE_TOL_FRAC
from .dashed import dashed_lines
from .outlined import outlined_lines
from .resample import at_slots, regrid
from .shared import _SAME_POINT_PT
from .stroked import drop_arrowheads, on_frame, staircase, step_points, stroked_lines

_SERIES_MIN = 3        # a line series has 3 points or more


def find_line_series(graph: GraphOut, paths: list[Path], insets: Sequence[Box] = ()) -> list[LineSeries]:
    """Data lines of a line chart without markers, so that such a chart
    still gives its data.  Returns a list of series, each {"points": [(x,
    y), ...], "rgb", "style", "idx"}:
      * stroked polylines: their corners (pieces that continue each other
        are joined first);
      * dashed lines drawn as many small filled dashes (some programs
        expand the dash pattern into shapes): the dashes are chained and
        each corner is recovered where the dash direction changes;
      * lines converted to outlines (one long thin filled shape): their
        centre line traced and simplified (outlined_lines).
    Axis-parallel straight lines (grid, axes, frames) are not data lines,
    nor are lines inside a framed box within the plot (an inset with axes
    of its own, as the density curves of 2204.07073-010, or a legend), nor
    inside the plot boxes `insets` of graphs found within this one
    (1209.1411v2-012's inset, its axes drawn as lines with no frame: its
    curves went to the panel around it as well)."""
    rect = graph["rect"]
    tol = max(1.0, _LINE_TOL_FRAC * max(rect[2] - rect[0], rect[3] - rect[1]))
    frames = inner_frames(rect, paths) + list(insets)

    def inside(q: Point) -> bool:
        return inside_rect(rect, q[0], q[1], tol) and not any(
            inside_rect(f, q[0], q[1]) for f in frames)

    stroked = regrid(stroked_lines(paths, inside, rect, tol))
    drawn = {id(s) for s in stroked}
    dashed = dashed_lines(graph, paths, inside)
    # (the paths of dashes read are no outlined lines: Ernkvist_PhD-090's
    # round-capped dashes, one path, each traced as a run of a line)
    steps = {i for d in dashed for i in d.get("steps", ())}
    traced = dashed + outlined_lines(graph, [p for p in paths if p.idx not in steps], inside)
    series = stroked + [at_slots(graph, s) for s in traced]
    out: list[LineSeries] = []
    for s in series:
        # every vertex of a stroked line is a data point, a repeated one
        # too (points with the same x and y are all reported); the corners
        # of lines traced from dashes or outlines repeat by the tracing,
        # and are taken once
        if id(s) in drawn:
            pts = list(s["pts"])
            if all(axis_aligned(a, b) or math.hypot(b[0] - a[0], b[1] - a[1]) <= _SAME_POINT_PT
                   for a, b in zip(pts, pts[1:])) and staircase(pts):
                pts = step_points(pts)
        else:
            pts = []
            for q in s["pts"]:
                if not pts or math.hypot(q[0] - pts[-1][0], q[1] - pts[-1][1]) > _SAME_POINT_PT:
                    pts.append(q)
        if len(pts) >= _SERIES_MIN and not on_frame(pts, rect, tol):
            out.append({**s, "points": pts})
    return drop_arrowheads(out, rect)


_SLOPE_END_PT = 1.0   # a slope line's ends on two categories' places within 1 pt


_SLOPE_MIN = 2        # a slope chart has 2 such lines or more


def slope_lines(graph: GraphOut, paths: list[Path]) -> list[LineSeries]:
    """The lines of a slope chart drawn without markers (each a straight
    stroke of two corners, under the 3 corners a line series needs): on a
    category x axis, two or more strokes each from one category's place to
    another's (within 1 pt), inside the plot - slope_lines.pdf of the
    variations tried for mpl-slope.  Each is a series of its two ends."""
    mx = graph["x"]["map"]
    if graph.get("rot") or mx["kind"] != "nominal" or len(mx["ticks"]) < 2:
        return []
    places = sorted({p for p, _ in mx["ticks"]})
    _x0, y0, _x1, y1 = graph["rect"]
    out: list[LineSeries] = []
    for p in paths:
        if not p.stroke or len(p.subpaths) != 1 or p.subpaths[0].segs.has_curves():
            continue
        pts = vertices(p.subpaths[0])
        if len(pts) != 2 or not all(y0 - 1 <= q[1] <= y1 + 1 for q in pts):
            continue
        at = [min(places, key=lambda c: abs(c - q[0])) for q in pts]
        if at[0] == at[1] or any(abs(c - q[0]) > _SLOPE_END_PT for c, q in zip(at, pts)):
            continue
        a, b = sorted(pts)
        out.append({"pts": [a, b], "points": [a, b], "rgb": p.stroke_rgb, "style": ("solid", 1.0),
                    "idx": p.idx})
    return out if len(out) >= _SLOPE_MIN else []
