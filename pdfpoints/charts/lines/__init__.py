"""The vertices of data lines: stroked polylines (also as dashes chained),
lines drawn as filled outlines or as dashes, joined across gaps, put on
a common grid; arrowheads and smoothing.

The package: find_line_series (here) gathers the lines of a graph from
stroked (stroked polylines, stroked dashes, staircases, arrowheads),
dashed (lines drawn as filled dashes), outlined (lines drawn as filled
outlines: ribbons, runs, slices) and resample (corners put on a grid or
at category slots); shared holds the helpers they share.
"""


import collections
import math
from collections.abc import Callable, Sequence

from ...geometry import (
    axis_aligned,
    inside_rect,
    longer_side,
    path_bbox,
    vertices,
)
from ...model import AnyLine, Box, GraphOut, LineSeries, Path, Point, StrokePiece
from ..bar_rules import inner_frames
from ..common import LINE_TOL_FRAC
from .dashed import dashed_lines
from .outlined import outlined_lines
from .resample import at_slots, regrid
from .shared import SAME_POINT_PT
from .stroked import (
    drop_arrowheads,
    on_frame,
    staircase,
    step_points,
    stroked_lines,
    without_arrows,
)

_SERIES_MIN = 3        # a line series has 3 points or more


def find_line_series(graph: GraphOut, paths: list[Path], insets: Sequence[Box] = ()) -> list[LineSeries]:
    """Data lines of a line chart without markers, so that such a chart
    still gives its data.  Returns a list of series, each {"points": [(x,
    y), ...], "rgb", "dashed", "width", "idx"}:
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
    rect, tol, inside = _plot_inside(graph, paths, insets)
    paths = without_arrows(paths, rect)
    stroked = regrid(stroked_lines(paths, inside, rect, tol))
    drawn = {id(s) for s in stroked}
    dashed = dashed_lines(graph, paths, inside)
    # (the paths of dashes read are no outlined lines: Ernkvist_PhD-090's
    # round-capped dashes, one path, each traced as a run of a line)
    steps = {i for d in dashed for i in d["steps"]}
    traced: list[AnyLine] = [*dashed, *outlined_lines(graph, [p for p in paths if p.idx not in steps], inside)]
    series: list[AnyLine] = [*stroked, *(at_slots(graph, s) for s in traced)]
    out: list[LineSeries] = []
    pieces: list[LineSeries] = []       # (straight pieces of two corners)
    for s in series:
        # every vertex of a stroked line is a data point, a repeated one
        # too (points with the same x and y are all reported); the corners
        # of lines traced from dashes or outlines repeat by the tracing,
        # and are taken once
        if id(s) in drawn:
            pts = list(s["pts"])
            # (its pieces truly level or upright: a dense trace, its
            # vertices 0.065 pt apart along x, has slanted pieces among
            # them that pass for upright - the user's 12-BA715-028, an
            # MCMC trace of 1580 vertices read as 160)
            slanted = sum(1 for a, b in zip(pts, pts[1:])
                          if abs(b[0] - a[0]) > SAME_POINT_PT and abs(b[1] - a[1]) > SAME_POINT_PT)
            # (and some of them upright: a level line that drops for one
            # sample, 0.31 pt along, is no step plot - 3624062.3624200-
            # 006's (h), 486 vertices read as 9)
            upright = any(abs(b[0] - a[0]) <= SAME_POINT_PT and abs(b[1] - a[1]) > SAME_POINT_PT for a, b in zip(pts, pts[1:]))
            if upright and all(axis_aligned(a, b) or math.hypot(b[0] - a[0], b[1] - a[1]) <= SAME_POINT_PT
                   for a, b in zip(pts, pts[1:])) and staircase(pts) and \
                    slanted <= _STEP_SLANTED_FRAC * (len(pts) - 1):
                pts = step_points(pts)
        else:
            pts = []
            for q in s["pts"]:
                if not pts or math.hypot(q[0] - pts[-1][0], q[1] - pts[-1][1]) > SAME_POINT_PT:
                    pts.append(q)
        # (a line of a few corners along one side of the plot, within 2 pt
        # of it and half its height long, is that side's axis line with a tick joined on: ssrn-
        # 282172-031's right axis and its first tick, slanted 0.75 pt on
        # Excel's coarse grid)
        side = len(pts) <= _SIDE_LINE_CORNERS and \
            max(q[1] for q in pts) - min(q[1] for q in pts) >= _SIDE_LINE_SPAN * (rect[3] - rect[1]) and \
            any(all(abs(q[0] - e) <= _SIDE_LINE_PT for q in pts) for e in (rect[0], rect[2]))
        # (nor strokes of no length on that side: ticks scaled to nothing -
        # pdf-stress seed 20's 84a3e97abb6e, seven on its y axis)
        side = side or (all(math.dist(q, pts[0]) <= SAME_POINT_PT for q in pts) and
                        any(abs(pts[0][0] - e) <= _SIDE_LINE_PT for e in (rect[0], rect[2])))
        if len(pts) >= _SERIES_MIN and not on_frame(pts, rect, tol) and not side:
            out.append({**s, "points": pts})
        elif len(pts) == _SERIES_MIN - 1 and id(s) in drawn and not on_frame(pts, rect, tol) and not side and \
                not axis_aligned(pts[0], pts[1]):
            pieces.append({**s, "points": pts})
    # (a straight piece of two corners in the colour and style of a line
    # kept is that line's, cut off by a missing value: pdf-stress bundle of
    # 2026-12-17, seed 15, matplotlib ln with special=nan - its last two
    # values, after the gap, were lost)
    # (beyond the line's ends along x: no chord, arrowhead or drop line
    # within its span - ESEUR-intro's chords, mpl-line-errorbars' drop
    # lines, stress-mpl-annotate-arrow's head)
    spans: dict[tuple, list[tuple[float, float]]] = {}
    for s in out:
        xs = [q[0] for q in s["points"]]
        spans.setdefault((s["rgb"], s["dashed"], s["width"]), []).append((min(xs), max(xs)))
    for s in pieces:
        lo, hi = sorted((s["points"][0][0], s["points"][1][0]))
        own = spans.get((s["rgb"], s["dashed"], s["width"]))
        if own and all(lo > b or hi < a for a, b in own):
            out.append(s)
    # (or two values of a series the plots beside it have more of, its
    # legend's sample in the plot: pellegrin2021-042's panel (g))
    per_colour = collections.Counter(s["rgb"] for s in pieces)
    out += [s for s in pieces if per_colour[s["rgb"]] <= _LINE_AND_SAMPLE and not any(s is o for o in out) and _next_plots_line(s, paths, rect)]
    # (or from one side of the plot to the other, three or more in colours
    # of their own: functions that are straight lines, 2023-78840-001-010's
    # probabilities of five sample sizes)
    across = [s for s in pieces if not any(s is o for o in out) and
              abs(s["points"][1][0] - s["points"][0][0]) >= _ACROSS_SPAN * (rect[2] - rect[0])]
    if len({s["rgb"] for s in across}) >= _ACROSS_MIN and len({s["rgb"] for s in across}) == len(across):
        out += across
    return drop_arrowheads(out, rect, paths)


_LINE_AND_SAMPLE = 2  # the line and its sample, no more of their colour in the plot
_SAMPLE_SPAN = 0.3    # pellegrin2021-042: a sample 0.3 of the plot long at most (0.15)


def _next_plots_line(s: LineSeries, paths: list[Path], rect: Box) -> bool:
    """Is a straight line of two corners a series of two values: a level
    stroke of its colour, a legend's sample, in its plot, and a line of
    three corners or more of its colour, and nothing of it but level
    strokes, in the plots beside it?"""
    alike = [(b, len(p.subpaths[0].segs)) for p in paths if p.stroke and p.stroke_rgb == s["rgb"] and len(p.subpaths) == 1 and not p.subpaths[0].segs.has_curves()
             for b in [path_bbox(p)]]
    here = [(b, n) for b, n in alike if inside_rect(rect, b[0], b[1]) and inside_rect(rect, b[2], b[3])]
    level = [b for b, n in here if n == 1 and b[3] - b[1] <= SAME_POINT_PT and 0 < b[2] - b[0] <= _SAMPLE_SPAN * (rect[2] - rect[0])]
    others = [(b, n) for b, n in alike if not any(b is c for c, _n in here)]
    return len(level) == 1 and len(here) == len(level) + 1 and any(n > 1 for _b, n in others) and \
        all(n > 1 or b[3] - b[1] <= SAME_POINT_PT for b, n in others)


_ACROSS_SPAN = 0.98   # straight lines from side to side of the plot (2023-78840-001-010: 1.0)
_ACROSS_MIN = 3       # three or more (4)
_STEP_SLANTED_FRAC = 0.1  # a step plot: a tenth of its pieces slanted at most (12-BA715-028's trace: 0.53)
_SIDE_LINE_PT = 2.0   # a line wholly within 2 pt of the plot's left or right side is its axis (ssrn-282172-031)
_SIDE_LINE_CORNERS = 3  # of 3 corners at most (ssrn-282172-031: 3; 2308.00088v1-005's spectrum rises along its side)
_SIDE_LINE_SPAN = 0.5   # running half the plot's height or more (ssrn-282172-031: all of it)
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
        out.append({"pts": [a, b], "points": [a, b], "rgb": p.stroke_rgb, "dashed": False, "width": 1.0,
                    "idx": p.idx})
    return out if len(out) >= _SLOPE_MIN else []


def lone_segment(graph: GraphOut, paths: list[Path]) -> list[LineSeries]:
    """A graph whose only data is one straight stroke of two corners (under
    the 3 corners a line series needs): matplotlib's plot of two values -
    mpl-tests' tight-layout tests, ax.plot([1, 2]) alone in each plot,
    read as no data.  The stroke, not level or upright, inside the plot
    and on none of its sides, is a series of its two ends when no other
    stroke of two or more corners lies across the plot.  [] otherwise."""
    rect, found = _strokes_across(graph, paths)
    if len(found) != 1 or not _two_corner(found[0]):
        return []
    s = found[0]
    return drop_arrowheads([{**s, "points": list(s["pts"])}], rect, paths)


def two_corner_lines(graph: GraphOut, paths: list[Path]) -> list[LineSeries]:
    """The straight strokes of two corners across a graph's plot, neither
    level nor upright, on none of its sides (under the 3 corners a line
    series needs): fitted lines and their kin, for charts.assemble's
    lines tagged by a word (0609184v2-002's "1/tau")."""
    _rect, found = _strokes_across(graph, paths)
    return [{**s, "points": list(s["pts"])} for s in found if _two_corner(s)]


def _plot_inside(graph: GraphOut, paths: list[Path], insets: Sequence[Box] = ()) \
        -> tuple[Box, float, Callable[[Point], bool]]:
    """A graph's plot, the tolerance its lines are read with and the test
    of a point inside it and in none of its inner frames or insets."""
    rect = graph["rect"]
    tol = max(1.0, LINE_TOL_FRAC * longer_side(rect))
    frames = inner_frames(rect, paths) + list(insets)

    x0, y0, x1, y1 = rect[0] - tol, rect[1] - tol, rect[2] + tol, rect[3] + tol

    def inside(q: Point) -> bool:
        x, y = q
        return x0 <= x <= x1 and y0 <= y <= y1 and not (frames and any(inside_rect(f, x, y) for f in frames))
    return rect, tol, inside


def _strokes_across(graph: GraphOut, paths: list[Path]) -> tuple[Box, list[StrokePiece]]:
    """The plot and the stroked lines inside it, neither level nor on
    any of its sides."""
    rect, tol, inside = _plot_inside(graph, paths)
    return rect, [s for s in stroked_lines(paths, inside, rect, tol)
                  if not s["flat"] and not on_frame(s["pts"], rect, tol)]


def _two_corner(s: StrokePiece) -> bool:
    """A straight stroke of two corners (under the 3 a line series needs),
    neither level nor upright."""
    return len(s["pts"]) == _SERIES_MIN - 1 and not axis_aligned(s["pts"][0], s["pts"][1])
