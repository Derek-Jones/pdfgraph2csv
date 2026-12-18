"""Line series named or set apart before a chart is read (charts.assemble):
lines a legend names by line samples (legend_named_lines), lines tagged
by a word beside them (text_tagged_lines), legends of swatches
(swatch_keys), lines joining markers (mark_grid, joins) and lines inside
a confidence band (in_band)."""

from __future__ import annotations

import bisect
import math

from ..context import PRODUCER
from ..geometry import mid_x, mid_y, polyline_distance
from ..model import RGB, GraphOut, LineSeries, Point, Symbol, Text, text_of
from ..spatial import PointGrid
from .assembly import Assembly, Chart, reach_box
from .line_legend import legend_for_lines
from .lines import two_corner_lines


def legend_named_lines(a: Assembly, c: Chart, marks: list[Symbol]) -> bool:
    """The legend read first (top down, the user's rule): a line that the
    legend names by a line sample in its style, and that does not join the
    markers (80% of its vertices on them), is a series of its own beside
    the markers - matplotlib's line and scatter point of one colour (mpl-
    tests, test_not_covering_scatter_transform: "foo" a line sample, "bar"
    a dot), Rescaling_reliability_bounds_new_opprof-002's "1/eT",
    logpaper5Rediscoveries-007's D-Lognormal and D-Pareto, FSE21-010's
    estimators in a facet grid.  A named line through some markers of its
    colour (markers on a few of its vertices only, 2205.01842-004's 49
    points with a marker on every fourth or so) is its series' data: its
    vertices are reported and the markers on them go.  Returns whether a
    line was named (the markers off the lines stay)."""
    g = c.g
    if len(marks) > _LEGEND_FIRST_MARKS_MAX and "facet" not in g:
        # (a cloud of thousands of markers: the lines are not looked for -
        # but in a facet grid's panel, as before: FSE21-010's estimators)
        return False
    every = [ln for ln in a.line_series(g) if not in_band(ln, c.bands)]
    if not every:
        return False
    on_marks = mark_grid(marks)
    by_colour = _marks_by_colour(marks)
    own = [ln for ln in every if not joins(ln, on_marks) and not _runs_through(ln, by_colour) and
           not _flat_ring(ln["points"])]
    named = legend_for_lines(own, a.paths, a.texts, g["rect"], page=a.page, labelled=reach_box(g, a.graphs),
                             grid="facet" in g) if own else {}
    # (a name given to one line only, with a letter or digit in it: two
    # lines of one style both took the "<" of an equation beside
    # Rescaling_reliability_bounds_new_opprof-002's legend)
    # (nor a panel's title: 0609184v2-003's fitted lines, no legend, took
    # "Melissa", the next panel's title inside its corner)
    taken = [n for n in named.values()]
    titles = {(h.get("title") or "").strip() for h in a.graphs}
    named = {i: n for i, n in named.items() if taken.count(n) == 1 and any(ch.isalnum() for ch in n)
             and n.strip() not in titles and not _prose_name(n, a.texts, a.graphs)}
    if not named:
        return False
    lines = [own[i] for i in sorted(named)]
    tol = max(_JOIN_PT, PRODUCER.tolerance_pt)
    on_line = set()
    for ln in lines:
        verts: PointGrid[Point] = PointGrid(1.0)
        for q in ln["points"]:
            verts.add(q, q[0], q[1])
        for m in marks:
            if m.get("rgb") != ln["rgb"]:
                continue
            r = tol             # (on a vertex: markevery's markers stand on them exactly)
            if any(math.hypot(q[0] - m["cx"], q[1] - m["cy"]) <= r
                   for q in verts.near(m["cx"], m["cy"], rings=math.ceil(r) + 1)):
                on_line.add(id(m))
    if on_line:
        a.drop(on_line)
    a.add_line_points(g, lines)
    return True


_LEGEND_FIRST_MARKS_MAX = 1000  # lines named by the legend looked for among 1000 markers at most (ESEUR-161's 14 565: tracing the lines took minutes)
_THROUGH_SHARE = 0.8   # a line through markers: 80% of its vertices within half a marker of one of its colour (Rescaling_reliability_bounds_new_opprof-002)


def _runs_through(ln: LineSeries, by_colour: dict[RGB | None, tuple[int, float, PointGrid[Symbol]]]) -> bool:
    """Whether a line has about as many markers of its colour as vertices
    (80%), and 80% of its vertices or more lie within half a marker's
    size of one: the line drawn through its markers, its vertices a
    little off their middles (Rescaling_reliability_bounds_new_opprof-
    002's lambda = 0.01, open squares) - not a line of its own.
    `by_colour`: _marks_by_colour."""
    got = by_colour.get(ln["rgb"])
    pts = ln["points"]
    if got is None or got[0] < _THROUGH_SHARE * len(pts):
        return False                  # (fewer markers than vertices: markevery's, 2205.01842-004)
    _n, reach, grid = got
    rings = math.ceil(reach) + 1
    need = _THROUGH_SHARE * len(pts)
    on = 0
    for k, (x, y) in enumerate(pts):
        if any(math.hypot(m["cx"] - x, m["cy"] - y) <= m["size"] / 2 for m in grid.near(x, y, rings=rings)):
            on += 1
            if on >= need:
                return True
        elif on + len(pts) - k - 1 < need:
            return False
    return on >= need


def _marks_by_colour(marks: list[Symbol]) -> dict[RGB | None, tuple[int, float, PointGrid[Symbol]]]:
    """The markers of each colour: (how many, half the largest one's size,
    their middles in a grid of 1 pt) - made once for _runs_through."""
    out: dict[RGB | None, tuple[int, float, PointGrid[Symbol]]] = {}
    for m in marks:
        rgb = m.get("rgb")
        n, reach, grid = out.get(rgb) or (0, 0.0, PointGrid(1.0))
        grid.add(m, m["cx"], m["cy"])
        out[rgb] = (n + 1, max(reach, m["size"] / 2), grid)
    return out


_FLAT_PT = 0.01           # a flat ring: its vertices level within 0.01 pt (J3-009)
_PROSE_NAME_WORDS = 5     # a name of 5 words or more ... (J3-009: 8)
_PROSE_REACH_FRAC = 0.15  # ... reaching past the page's graphs by 15% of their width is a line of prose (J3-009)


def _flat_ring(pts: list[Point]) -> bool:
    """A closed outline of no height or width (all vertices level or all
    upright, ending where it began): the box of a box plot of constant
    data drawn flat - J3-009's FD boxes at 0, read as lines."""
    if len(pts) < 3 or math.dist(pts[0], pts[-1]) > _FLAT_PT:
        return False
    return max(q[1] for q in pts) - min(q[1] for q in pts) <= _FLAT_PT or \
        max(q[0] for q in pts) - min(q[0] for q in pts) <= _FLAT_PT


def _prose_name(name: str, texts: list[Text], graphs: list[GraphOut]) -> bool:
    """Whether a name is a line of the page's running text: five words or
    more, the text reaching past the page's graphs by over 15% of their
    width (a legend row stays within them) - J3-009's "For example,
    considering the Apache ecosystem, we can", the column beside its
    lattice, taken for the name of a flat box."""
    if len(name.split()) < _PROSE_NAME_WORDS or not graphs:
        return False
    gx0 = min(g["rect"][0] for g in graphs)
    gx1 = max(g["rect"][2] for g in graphs)
    reach = _PROSE_REACH_FRAC * (gx1 - gx0)
    return any(text_of(t).strip() == name.strip() and (t["bbox"][0] < gx0 - reach or t["bbox"][2] > gx1 + reach)
               for t in texts)


_TAG_EMS = 1.5         # a line's tag: its middle within 1.5 font sizes of the line (0609184v2-002: "1/tau")
_TAG_END_EMS = 3.0     # and over 3 sizes from either end (an arrow's or leader's label stands at its end)
_TAG_MAX_CHARS = 20    # a tag of 20 characters at most


def text_tagged_lines(a: Assembly, c: Chart, marks: list[Symbol]) -> bool:
    """Lines tagged by a word written beside them in the plot, among
    markers: a line that joins no markers (nor is drawn through them), a
    short text (no number, 20 characters at most, no title) whose middle
    lies within 1.5 font sizes of it and over 3 sizes from its ends (not
    an arrow's label), the nearest line to that text - a series named by
    it: 0609184v2-002's "1/tau" over the power-law lines of panels (c)
    and (d).  Returns whether a line was tagged."""
    g = c.g
    if len(marks) > _LEGEND_FIRST_MARKS_MAX and "facet" not in g:
        return False
    # (straight lines of two corners only: fitted lines and the like - a
    # data line's word is a data label, Korotayev_Doomsday_preprint-005's
    # "Abbevillian")
    every = [ln for ln in two_corner_lines(g, a.paths) if not in_band(ln, c.bands)]
    if not every:
        return False
    on_marks = mark_grid(marks)
    by_colour = _marks_by_colour(marks)
    own = [ln for ln in every if not joins(ln, on_marks) and not _runs_through(ln, by_colour) and
           not _flat_ring(ln["points"])]
    if not own:
        return False
    x0, y0, x1, y1 = g["rect"]
    titles = {(h.get("title") or "").strip() for h in a.graphs}
    tagged: dict[int, str] = {}
    for t in a.texts:
        name = text_of(t).strip()
        # (no equation - "R2 = 0.5165" of an Excel trend line, swed-bank -
        # nor a letter alone: evolution-debian-linux-software-net-005's "s")
        if not name or t.get("value") is not None or t.get("rotated") or len(name) > _TAG_MAX_CHARS or \
                name in titles or sum(1 for ch in name if ch.isalnum()) < 2 or "=" in name:
            continue
        b = t["bbox"]
        q = (mid_x(b), mid_y(b))
        if not (x0 <= q[0] <= x1 and y0 <= q[1] <= y1):
            continue
        size = t.get("size") or 1.0
        best = min(range(len(own)), key=lambda k: polyline_distance(q, own[k]["points"]))
        pts = own[best]["points"]
        d_line = polyline_distance(q, pts)
        # (no data label: a word nearer a marker than the line names the
        # marker - Korotayev_Doomsday_preprint-005's "Abbevillian",
        # 2609.00744v2-025's "rent per step")
        if any(math.dist(q, (m["cx"], m["cy"])) - m["size"] / 2 <= d_line for m in marks):
            continue
        if d_line <= _TAG_EMS * size and \
                min(math.dist(q, pts[0]), math.dist(q, pts[-1])) > _TAG_END_EMS * size and best not in tagged:
            tagged[best] = name
    if not tagged:
        return False
    for k in sorted(tagged):
        n0 = len(a.symbols)
        a.add_line_points(g, [own[k]])
        for sym in a.symbols[n0:]:
            a.line_names[id(sym)] = tagged[k]
            sym["series_name"] = tagged[k]
    return True


_SWATCH_KEYS_MIN = 2     # a legend of swatches: two or more (stress-reportlab-line-swatches: three)
_SWATCH_NAME_EMS = 1.5   # a swatch's name starting within 1.5 font sizes right of it, level within half a size (stress-reportlab-line-swatches: 0.6)


def swatch_keys(marks: list[Symbol], texts: list[Text]) -> bool:
    """Are the markers a legend's swatches: two or more filled squares, each
    with a word (no number) starting just right of it and level with it?
    (All of one colour for lines told apart by their dashes: e124ed00dd08's
    black swatches.)"""
    if len(marks) < _SWATCH_KEYS_MIN or any(m["shape"] != "square" or not m.get("filled") for m in marks):
        return False
    for m in marks:
        half = m["size"] / 2
        if not any((t.get("text") or "").strip() and t.get("value") is None and not t.get("rotated") and
                   0 <= t["bbox"][0] - (m["cx"] + half) <= _SWATCH_NAME_EMS * (t.get("size") or 1.0) and
                   abs(t["center"][1] - m["cy"]) <= 0.5 * (t.get("size") or 1.0) for t in texts):
            return False
    return True


_JOIN_SHARE = 0.8      # a line joining markers: 80% of its vertices on one
_JOIN_PT = 0.25        # (a marker's middle within 0.25 pt: drawn there)


def mark_grid(marks: list[Symbol]) -> PointGrid[Symbol] | None:
    """The markers' middles in a grid of 1 pt, for joins (made once for
    all the lines held against them), None for no markers."""
    if not marks:
        return None
    grid: PointGrid[Symbol] = PointGrid(1.0)
    for m in marks:
        grid.add(m, m["cx"], m["cy"])
    return grid


def joins(ln: LineSeries, grid: PointGrid[Symbol] | None) -> bool:
    """Whether 80% of a line's vertices or more are the middles of markers
    (it joins them: the markers are the points) - not a curve through a
    dense cloud of dots, whose vertices few dots fall on so exactly
    (monotonicity-025's lowess curves).  `grid`: the markers (mark_grid).
    The vertices are looked at until the answer is sure."""
    if grid is None:
        return False
    join = max(_JOIN_PT, PRODUCER.tolerance_pt)       # (the producer's own: context.PRODUCER)
    pts = ln["points"]
    need = _JOIN_SHARE * len(pts)
    on = 0
    for k, (x, y) in enumerate(pts):
        if any(math.hypot(m["cx"] - x, m["cy"] - y) <= join for m in grid.near(x, y)):
            on += 1
            if on >= need:
                return True
        if on + len(pts) - k - 1 < need:
            return False
    return on >= need


GREY_SPREAD = 0.02    # a grey band: its red, green and blue within 0.02
_OUTLINE_PT = 0.05     # a band's outline: its vertices on its edges within 0.05 pt
_IN_BAND_SHARE = 0.8   # a band's line: 80% of its vertices within the band
_IN_BAND_PT = 0.5      # (within 0.5 pt of its edges)


def in_band(ln: LineSeries, bands: list[list[Symbol]]) -> bool:
    """Whether a line runs inside a confidence band of its colour (or a
    grey one): 80% of its vertices (3 or more) over the band's x positions
    and between its edges there (interpolated)."""
    pts = ln["points"]
    if len(pts) < 3 or any(ln["idx"] == b[0]["idx"] or ln.get("last") == b[0]["idx"] for b in bands):
        return False                       # (traced from a band's own outline)
    for band in bands:
        rgb = band[0]["rgb"]
        # (of the line's colour, or grey: Stata's and ggplot2's grey bands
        # round coloured curves - monotonicity-025)
        if rgb != ln["rgb"] and not (rgb is not None and max(rgb) - min(rgb) <= GREY_SPREAD):
            continue
        up = sorted((s["cx"], s["cy"]) for s in band if s["shape"] == "band-upper")
        lo = sorted((s["cx"], s["cy"]) for s in band if s["shape"] == "band-lower")
        xs = [q[0] for q in up]

        def at(edge: list[Point], x: float, xs: list[float] = xs) -> float:
            k = min(max(bisect.bisect_left(xs, x), 1), len(xs) - 1)
            (xa, ya), (xb, yb) = edge[k - 1], edge[k]
            return ya if xb == xa else ya + (yb - ya) * (x - xa) / (xb - xa)
        over = [(x, y) for x, y in pts if xs[0] - _IN_BAND_PT <= x <= xs[-1] + _IN_BAND_PT]
        inside = [(x, y) for x, y in over if at(lo, x) - _IN_BAND_PT <= y <= at(up, x) + _IN_BAND_PT]
        # (not the band's own outline, stroked over it: on its edges -
        # wp_21_1036-019's grey ribbon)
        edge = sum(1 for x, y in inside if min(abs(y - at(lo, x)), abs(y - at(up, x))) <= _OUTLINE_PT)
        if len(inside) >= _IN_BAND_SHARE * len(pts) and edge < _IN_BAND_SHARE * len(inside):
            return True
    return False
