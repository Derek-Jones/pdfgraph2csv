"""Line series named or set apart before a chart is read (charts.assemble):
lines a legend names by line samples (legend_named_lines), lines tagged
by a word beside them (text_tagged_lines), legends of swatches
(swatch_keys), lines joining markers (mark_grid, joins) and lines inside
a confidence band (in_band)."""

from __future__ import annotations

import bisect
import math
import re
from typing import TYPE_CHECKING, Optional

from ..colours import is_grey
from ..context import PRODUCER
from ..geometry import encloses, inside_rect, mid_x, mid_y, polyline_distance
from ..model import (
    RGB,
    Box,
    GraphOut,
    LineSeries,
    Point,
    Pt,
    RectPart,
    Symbol,
    Text,
    text_of,
)
from ..parts import filled_rects, parts_of
from ..spatial import PointGrid
from .assembly import Assembly, Chart, reach_box
from .line_legend import legend_for_lines
from .lines import two_corner_lines

if TYPE_CHECKING:
    from ..page import Page

_ON_LINE_MIN = 3       # its own markers: three or more
_OWN_INK_OFF = 0.5    # ipdps25-1-010: a marker of the line's colour within half its size of a vertex (0.1)
_MARKED_SHARE = 0.4   # markers on two fifths of a line's vertices or more: theirs (Rescaling_reliability_bounds_new_opprof-002: over half; none on "1/eT")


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
    by_colour = marks_by_colour(marks)
    own = [ln for ln in unmarked_lines(every, marks, by_colour, g["rect"]) if not _markers_hidden(ln, marks, g["rect"], page=a.page)]
    # (no sign alone is a name, and a sample with a marker on it is a marker
    # series': Rescaling_reliability_bounds_new_opprof-002's "1/eT", whose
    # line took the "<" of an equation beside the legend)
    words = [t for t in a.texts if any(ch.isalnum() for ch in t.text)]
    spots = [(sy.cx, sy.cy) for sy in a.symbols if sy.shape not in ("line", "tick", "rectangle") and sy.size > 0]
    named: dict[int, str] = {}
    keyed: set[str] = set()       # the names with a marker on their sample
    # (the names in the plot first, then those round it)
    x0, y0, x1, y1 = g["rect"]
    within = [t for t in words if x0 <= t.center[0] <= x1 and y0 <= t.center[1] <= y1]
    # (round it no lone character: 0307278v2-007's "E" of an axis title)
    for names in (within, [t for t in words if sum(ch.isalnum() for ch in t.text) >= 2 or t in within]):
        if own and not named:
            named = legend_for_lines(own, a.paths, names, g["rect"], page=a.page, labelled=reach_box(g, a.graphs),
                                     grid="facet" in g, markers=spots, marked=keyed)
    # (a name whose sample has a marker on it, for a line through markers of
    # another colour, no more than four to a vertex: 3276496-014's grey lines
    # through its black squares are their connecting lines; Liyanage_PhD-
    # 051's curves cross clouds of twelve to a vertex, and log-inset's model
    # line runs through its data, its sample bare)
    inks = [q for q, got in by_colour.items() if got[0] <= _INKS_PER_VERTEX * max(len(ln["points"]) for ln in every)]
    named = {i: n for i, n in named.items() if n not in keyed or
             not any(_runs_through({**own[i], "rgb": q}, by_colour, near=_INK_OFF) for q in inks if q != own[i]["rgb"])}
    # (nor a line through markers of its own colour set a little off its
    # vertices, polygons and triangles by the middles of their boxes:
    # ipdps25-1-010)
    if keyed & set(named.values()):
        inked = marks_by_colour([sy for sy in a.symbols if sy.shape not in ("line", "tick", "rectangle") and sy.size > 0])
        named = {i: n for i, n in named.items() if n not in keyed or not any(
            _runs_through({**own[i], "rgb": q}, inked, near=_OWN_INK_OFF) for q in inked if _one_ink(q, own[i]["rgb"]))}
    # (nor a dashed line in the colour of the markers its name's sample
    # carries, a trend drawn through their cloud: the name is the markers' -
    # Fuchs_PhD-046, whose dashed curves were read in some panels and not in
    # others)
    named = {i: n for i, n in named.items() if n not in keyed or not own[i]["dashed"] or not _trend(own[i], marks)}
    # (a name given to one line only, with a letter or digit in it: two
    # lines of one style both took the "<" of an equation beside
    # Rescaling_reliability_bounds_new_opprof-002's legend)
    # (nor a panel's title: 0609184v2-003's fitted lines, no legend, took
    # "Melissa", the next panel's title inside its corner)
    # (of lines given one name, those with markers on a good part of their
    # vertices are the marker series': the same figure's "0.01" squares)
    if len(set(named.values())) < len(named):
        def marked(ln: LineSeries) -> bool:
            on = sum(1 for x, y in ln["points"] if any(math.hypot(x - q[0], y - q[1]) <= _JOIN_PT for q in spots))
            return on >= _MARKED_SHARE * len(ln["points"])
        bare = {i: n for i, n in named.items() if not marked(own[i])}
        if len(set(bare.values())) == len(bare):
            named = bare
    taken = [n for n in named.values()]
    titles = {h["title"].strip() for h in a.graphs}
    named = {i: n for i, n in named.items() if taken.count(n) == 1 and any(ch.isalnum() for ch in n)
             and n.strip() not in titles and not _prose_name(n, a.texts, a.graphs)}
    if not named:
        return False
    order = sorted(named)
    lines = [own[i] for i in order]
    tol = max(_JOIN_PT, PRODUCER.tolerance_pt)
    on_line = set()
    for ln in lines:
        verts: PointGrid[Point] = PointGrid(1.0)
        for q in ln["points"]:
            verts.add(q, q[0], q[1])
        here: set[int] = set()
        for m in marks:
            if m.rgb != ln["rgb"]:
                continue
            r = tol             # (on a vertex: markevery's markers stand on them exactly)
            if any(math.hypot(q[0] - m.cx, q[1] - m.cy) <= r
                   for q in verts.near(m.cx, m.cy, rings=math.ceil(r) + 1)):
                here.add(id(m))
        # (one or two, among others of their kind off it, are another series' points where it touches the line:
        # Rescaling_reliability_bounds_new_opprof-002's 0.1 on "1/eT")
        kinds = {(m.shape, bool(m.filled)) for m in marks if id(m) in here}
        apart = sum(1 for m in marks if id(m) not in here and m.rgb == ln["rgb"] and
                    (m.shape, bool(m.filled)) in kinds)
        if len(here) >= _ON_LINE_MIN or apart < _ON_LINE_MIN:
            on_line |= here
    if on_line:
        a.drop(on_line)
    a.add_line_points(g, lines)
    for k, i in enumerate(order):
        for sy in a.sym_of.get((id(g), k), ()):
            a.line_names[id(sy)] = named[i]
    return True


def _trend(ln: LineSeries, marks: list[Symbol]) -> bool:
    """Is a line drawn through a cloud of markers of its colour, three or
    more, under half of them on its vertices (2205.01842-004's dashed lines
    have every marker of their colour on one)?"""
    mine = [m for m in marks if m.rgb == ln["rgb"]]
    on = sum(1 for m in mine if any(math.hypot(x - m.cx, y - m.cy) <= _JOIN_PT for x, y in ln["points"]))
    return len(mine) >= _ON_LINE_MIN and 2 * on < len(mine)


_LEGEND_FIRST_MARKS_MAX = 1000  # lines named by the legend looked for among 1000 markers at most (ESEUR-161's 14 565: tracing the lines took minutes)
_INKS_PER_VERTEX = 4   # markers of another colour a line may be the connecting line of: 4 a vertex at most (3276496-014: 3; Liyanage_PhD-051: 12)
_INK_OFF = 0.75         # its vertices within three quarters of a marker's size (3276496-014: 0.6)
_THROUGH_SHARE = 0.8   # a line through markers: 80% of its vertices within half a marker of one of its colour (Rescaling_reliability_bounds_new_opprof-002)


def _runs_through(ln: LineSeries, by_colour: _MarksByColour, near: Pt = 0.5) -> bool:
    """Whether a line has about as many markers of its colour as vertices
    (80%), and 80% of its vertices or more lie within half a marker's
    size of one: the line drawn through its markers, its vertices a
    little off their middles (Rescaling_reliability_bounds_new_opprof-
    002's lambda = 0.01, open squares) - not a line of its own.
    `by_colour`: marks_by_colour; `near`: the share of a marker's size."""
    got = by_colour.get(ln["rgb"])
    pts = ln["points"]
    if got is None or got[0] < _THROUGH_SHARE * len(pts):
        return False                  # (fewer markers than vertices: markevery's, 2205.01842-004)
    _n, reach, grid = got
    rings = math.ceil(2 * near * reach) + 1
    need = _THROUGH_SHARE * len(pts)
    on = 0
    for k, (x, y) in enumerate(pts):
        if any(math.hypot(m.cx - x, m.cy - y) <= near * m.size for m in grid.near(x, y, rings=rings)):
            on += 1
            if on >= need:
                return True
        elif on + len(pts) - k - 1 < need:
            return False
    return on >= need


_ONE_INK = 0.02       # one ink: channels within 0.02 (ipdps25-1-010's fills and strokes, rounded apart: 0.0002)


def _one_ink(a: RGB | None, b: RGB | None) -> bool:
    """Are two colours one ink?"""
    return a is not None and b is not None and all(abs(p - q) <= _ONE_INK for p, q in zip(a, b))


# colour -> (how many markers, half the largest one's size, their middles)
_MarksByColour = dict[Optional[RGB], tuple[int, float, PointGrid[Symbol]]]


def unmarked_lines(lines: list[LineSeries], marks: list[Symbol], by_colour: _MarksByColour,
                    rect: Box) -> list[LineSeries]:
    """The lines that join no markers, run through none of their colour and
    are no flat ring."""
    on_marks = mark_grid(marks)
    return [ln for ln in lines if not joins(ln, on_marks, rect) and not _runs_through(ln, by_colour) and
            not _flat_ring(ln["points"])]


_HIDDEN_KEYS_MIN = 3     # a legend's box: three markers or more on it (pdf-stress seed 13, 9955e8d45ed6: 8)


def _markers_hidden(ln: LineSeries, marks: list[Symbol], rect: Box, *, page: Page) -> bool:
    """Is a line one that joins markers, those not seen lying under the
    legend's box or beyond the plot: every vertex on a marker of its
    colour, under an opaque white box drawn later that holds the legend's
    markers, one of its colour among them, or on the plot's edge, where the
    line is cut (pdf-stress seed 13's 9955e8d45ed6, a legend over two
    thirds of the plot: a series with one marker in sight, another with
    none)?"""
    tol = max(_JOIN_PT, PRODUCER.tolerance_pt)
    def white() -> list[RectPart]:
        return [r for r in filled_rects(page) if r.fill is not None and min(r.fill) >= _COVER_WHITE]
    for r in page.index.get("white covers", parts_of(page).rects, white):
        b = r.box
        if r.path.idx <= ln["idx"] or not encloses(rect, b):
            continue
        keys = [m for m in marks if m.idx > r.path.idx and b[0] < m.cx < b[2] and b[1] < m.cy < b[3]]
        if len(keys) < _HIDDEN_KEYS_MIN or not any(m.rgb == ln["rgb"] for m in keys):
            continue
        if all(b[0] <= x <= b[2] and b[1] <= y <= b[3] or
               min(x - rect[0], rect[2] - x, y - rect[1], rect[3] - y) <= _CUT_END_PT or
               any(m.rgb == ln["rgb"] and math.hypot(m.cx - x, m.cy - y) <= tol for m in marks) for x, y in ln["points"]):
            return True
    return False


_COVER_WHITE = 0.97      # (white: every channel 0.97 or more)


def marks_by_colour(marks: list[Symbol]) -> _MarksByColour:
    """The markers of each colour: (how many, half the largest one's size,
    their middles in a grid of 1 pt) - made once for _runs_through."""
    out: _MarksByColour = {}
    for m in marks:
        rgb = m.rgb
        n, reach, grid = out.get(rgb) or (0, 0.0, PointGrid(1.0))
        grid.add(m, m.cx, m.cy)
        out[rgb] = (n + 1, max(reach, m.size / 2), grid)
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
    return any(text_of(t).strip() == name.strip() and (t.bbox[0] < gx0 - reach or t.bbox[2] > gx1 + reach)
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
    own = unmarked_lines(every, marks, marks_by_colour(marks), g["rect"])
    if not own:
        return False
    x0, y0, x1, y1 = g["rect"]
    titles = {h["title"].strip() for h in a.graphs}
    tagged: dict[int, str] = {}
    for t in a.texts:
        name = t.text.strip()
        # (no equation - "R2 = 0.5165" of an Excel trend line, swed-bank -
        # nor a letter alone: evolution-debian-linux-software-net-005's "s")
        if not name or t.value is not None or t.rotated or len(name) > _TAG_MAX_CHARS or \
                name in titles or sum(1 for ch in name if ch.isalnum()) < 2 or "=" in name:
            continue
        b = t.bbox
        q = (mid_x(b), mid_y(b))
        if not (x0 <= q[0] <= x1 and y0 <= q[1] <= y1):
            continue
        size = t.size
        best = min(range(len(own)), key=lambda k: polyline_distance(q, own[k]["points"]))
        pts = own[best]["points"]
        d_line = polyline_distance(q, pts)
        # (no data label: a word nearer a marker than the line names the
        # marker - Korotayev_Doomsday_preprint-005's "Abbevillian",
        # 2609.00744v2-025's "rent per step")
        if any(math.dist(q, (m.cx, m.cy)) - m.size / 2 <= d_line for m in marks):
            continue
        # (nor one in the ink of a marker and not the line's: 2023-78840-
        # 001-010's red "(1/3,1/3)" by its red point)
        if t.rgb is not None and any(_one_ink(m.rgb, t.rgb) for m in marks) and not _one_ink(own[best]["rgb"], t.rgb):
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
            sym.series_name = tagged[k]
    return True


_TAGGED_CURVES_MIN = 2   # words naming curves beside them: two curves or more so named (roache_fundamentals_2009-266: three a plot)
_JOIN_END_PT = 0.5       # a curve drawn in pieces: one piece's end within 0.5 pt of a vertex of the other (roache: 0.0)


def name_tagged_curves(a: Assembly, g: GraphOut, series: list[LineSeries]) -> None:
    """Data lines of one colour named by words set beside them in the plot,
    as a family of curves is labelled when its lines are all of one style
    (roache_fundamentals_2009-266: black curves "T1", "T2" and "SS4" in
    each of three plots, each word 0.8 to 1.3 font sizes off its curve).
    A short word (no number, 20 characters at most, not turned, inside the
    plot) whose middle lies within 1.5 of its size of a line names the
    nearest line, when two lines or more are so named, each by one word;
    a line drawn on from a named one (an end within half a point of that
    one's end, roache's curves drawn in two halves meeting at the top)
    takes its name too.  Lines named already (a word past an end) are
    left as they are."""
    sym_of, line_names = a.sym_of, a.line_names
    unnamed = [k for k in range(len(series)) if not any(id(sym) in line_names for sym in sym_of.get((id(g), k), ()))]
    if len(unnamed) < _TAGGED_CURVES_MIN:
        return
    x0, y0, x1, y1 = g["rect"]
    titles = {h["title"].strip() for h in a.graphs}
    tags: dict[int, list[str]] = {}
    for t in a.texts:
        name = t.text.strip()
        if not name or t.value is not None or t.rotated or len(name) > _TAG_MAX_CHARS or name in titles or \
                sum(1 for ch in name if ch.isalnum()) < 2 or "=" in name or not any(ch.isalpha() for ch in name):
            continue
        q = (mid_x(t.bbox), mid_y(t.bbox))
        if not (x0 <= q[0] <= x1 and y0 <= q[1] <= y1):
            continue
        dist = {k: polyline_distance(q, series[k]["points"]) for k in unnamed}
        best = min(dist, key=lambda k: dist[k])
        if dist[best] <= _TAG_EMS * t.size:
            tags.setdefault(best, []).append(name)
    named = {k: v[0] for k, v in tags.items() if len(v) == 1}
    # (lines of one colour only, which no legend could tell apart: words by
    # coloured lines are a legend's labels - ESEUR-213's squares over its lines)
    if len(named) < _TAGGED_CURVES_MIN or len(set(named.values())) != len(named) or \
            len({series[k].get("rgb") for k in unnamed}) != 1:
        return
    # (the pieces drawn on from a named line: an end of one on the other -
    # roache's halves each drawn out and back, so the meeting point may lie
    # amid the other's vertices)
    for k in unnamed:
        if k in named:
            continue
        pk = series[k]["points"]
        gaps = {j: min(_end_gap(pk, series[j]["points"]), _end_gap(series[j]["points"], pk))
                for j in named if series[j].get("rgb") == series[k].get("rgb")}
        near = sorted((d, j) for j, d in gaps.items() if d <= _JOIN_END_PT)
        # (the nearest, when one is nearest: roache's middle plot, a half
        # 0.0 pt from T2's and 0.5 from SS4's where the curves cross)
        if near and (len(near) == 1 or near[0][0] < near[1][0]):
            named[k] = named[near[0][1]]
    for k, name in named.items():
        for sym in sym_of.get((id(g), k), ()):
            line_names[id(sym)] = name
            sym.series_name = name


_VALUE_NOTE_RE = re.compile(r"([^\W\d_]\w{0,3}) = \S+")   # a note giving a quantity's value: "r = 0.08"
_VALUE_NEAR_FRAC = 0.5   # its line half as far or less as the next (2105.11679-003: 1.8 pt against 21, 2.8 against 13)


def name_valued_curves(a: Assembly, g: GraphOut, series: list[LineSeries]) -> None:
    """Every line of a plot named by a note giving one quantity's value,
    "r = 0.08" and "r = 0.12" (2105.11679-003): as many such notes in the
    plot as lines, two or more, of one quantity and all different, each by
    a line of its own - an end of the note within 1.5 of its size of it and
    half as far as from any other line.  Pieces of one colour are one line
    (its black one, in two)."""
    lines: dict[RGB | None, list[int]] = {}
    for k, ls in enumerate(series):
        lines.setdefault(ls.get("rgb"), []).append(k)
    if len(lines) < _TAGGED_CURVES_MIN or any(
            id(sym) in a.line_names for k in range(len(series)) for sym in a.sym_of.get((id(g), k), ())):
        return
    x0, y0, x1, y1 = g["rect"]
    notes = [(t, m.group(1)) for t in a.texts if not t.rotated and (m := _VALUE_NOTE_RE.fullmatch(t.text.strip())) and
             x0 <= mid_x(t.bbox) <= x1 and y0 <= mid_y(t.bbox) <= y1]
    if len(notes) != len(lines) or len({v for _t, v in notes}) != 1 or len({t.text for t, _v in notes}) != len(notes):
        return
    named: dict[RGB | None, str] = {}
    for t, _v in notes:
        y = mid_y(t.bbox)
        dist = sorted((min(polyline_distance((x, y), series[k]["points"]) for k in ks for x in (t.bbox[0], t.bbox[2])), n)
                      for n, ks in enumerate(lines.values()))
        if dist[0][0] > _TAG_EMS * t.size or dist[0][0] > _VALUE_NEAR_FRAC * dist[1][0]:
            return
        named[list(lines)[dist[0][1]]] = t.text.strip()
    if len(named) != len(lines):
        return
    for key, name in named.items():
        for sym in (sym for k in lines[key] for sym in a.sym_of.get((id(g), k), ())):
            a.line_names[id(sym)] = name
            sym.series_name = name


_CONTOUR_GAP_EMS = 1.5   # ab-testing-p-hacking-057: a contour line ends within 1.5 sizes of its value's end (0.4 to 1.2)
_SLANT_MIN = 0.02         # one at least slanted: its up direction off both axes by 0.02 of its size (0.2)
_CONTOURS_MIN = 2        # two such values or more in the plot (4)


def name_contours(a: Assembly, g: GraphOut, series: list[LineSeries]) -> None:
    """The contour lines of a plot named by their values, each printed in a
    gap of its line, along it (matplotlib's clabel: ab-testing-p-hacking-
    057's 0.950, 0.800, 0.500 and 0.250): the line ending nearest each
    end of the number, beside it."""
    if any(id(sym) in a.line_names for k in range(len(series)) for sym in a.sym_of.get((id(g), k), ())):
        return
    named: dict[int, str] = {}
    values = 0
    # (written along the lines: some of them slanted - not a legend's
    # numbers, ESEUR-213, nor a heat map's, 2610.03095v1-019)
    inside = [t for t in a.texts if t.value is not None and inside_rect(g["rect"], *t.center)]
    if not any(t.up and min(abs(t.up[0]), abs(t.up[1])) > _SLANT_MIN * t.size for t in inside):
        return
    for t in inside:
        # (the middles of the number's two ends, and the line end nearest each)
        up = t.up or (0.0, t.size)
        met = []
        for p in (t.p0, t.p1):
            e = (p[0] + up[0] / 2, p[1] + up[1] / 2)
            d, k = min(((math.dist(e, q), k) for k, ls in enumerate(series) if len(ls["points"]) > 1 for q in (ls["points"][0], ls["points"][-1])),
                       default=(math.inf, -1))
            if d <= _CONTOUR_GAP_EMS * t.size:
                met.append(k)
        values += bool(met)
        for k in met:
            named.setdefault(k, t.text.strip())
    # (all numbers of one kind, no two lines' the same but for a line cut in
    # pieces, and as many as lines or so: not the "1"s of a curve's ends -
    # cheyette2024limited-006)
    if values < _CONTOURS_MIN or len(set(named.values())) < _CONTOURS_MIN or len({len(n) for n in named.values()}) > 1 or \
            any("." not in n for n in named.values()):
        return
    for k, name in named.items():
        for sym in a.sym_of.get((id(g), k), ()):
            a.line_names[id(sym)] = name
            sym.series_name = name


def _end_gap(p: list[Point], q: list[Point]) -> float:
    """How far an end of line `p` lies from the nearest vertex of line `q`."""
    return min(math.dist(e, v) for e in (p[0], p[-1]) for v in q)


_SWATCH_KEYS_MIN = 2     # a legend of swatches: two or more (stress-reportlab-line-swatches: three)
_SWATCH_NAME_EMS = 1.5   # a swatch's name starting within 1.5 font sizes right of it, level within half a size (stress-reportlab-line-swatches: 0.6)


def swatch_keys(marks: list[Symbol], texts: list[Text]) -> bool:
    """Are the markers a legend's swatches: two or more filled squares, each
    with a word (no number) starting just right of it and level with it?
    (All of one colour for lines told apart by their dashes: e124ed00dd08's
    black swatches.)"""
    if len(marks) < _SWATCH_KEYS_MIN or any(m.shape != "square" or not m.filled for m in marks):
        return False
    for m in marks:
        half = m.size / 2
        if not any(t.text.strip() and t.value is None and not t.rotated and
                   0 <= t.bbox[0] - (m.cx + half) <= _SWATCH_NAME_EMS * t.size and
                   abs(t.center[1] - m.cy) <= 0.5 * t.size for t in texts):
            return False
    return True


_SWATCH_BOX_WHITE = 0.95  # the legend's box round its keys: white (each channel 0.95 or more)
_SWATCH_SQUARE = 0.15    # a bar as tall as it is wide within 15%: a key's square (gg-tests' ggplot2 keys, 15.9 by 15.9 pt)


def swatch_bars(bars: list[Symbol], texts: list[Text]) -> set[int]:
    """The ids of upright bars that are a legend's keys: squares (with a
    base: as tall as wide), each with a word (no number) starting just right
    of it and level with it, two or more (with their backgrounds, squares
    as well) - ggplot2's legend placed at the foot of a bar chart's plot,
    its keys read as stacked segments of the first bar (gg-tests, ggplot2
    3.4.4's "legend inside plot, bottom left")."""
    out = set()
    for b in bars:
        if b.base is None:
            continue
        w, h = b.size, abs(b.cy - b.foot())
        if abs(w - h) > _SWATCH_SQUARE * max(w, h):
            continue
        mid, right = (b.cy + b.foot()) / 2, b.cx + w / 2
        if any(t.text.strip() and t.value is None and not t.rotated and
               0 <= t.bbox[0] - right <= _SWATCH_NAME_EMS * t.size and
               abs(t.center[1] - mid) <= 0.5 * t.size for t in texts):
            out.add(id(b))
    coloured = [b for b in bars if id(b) in out and (rgb := b.rgb) is not None and not is_grey(rgb)]
    if len(coloured) < _SWATCH_KEYS_MIN:
        return set()

    def box(b: Symbol) -> tuple[float, float, float, float]:
        return (b.cx - b.size / 2, min(b.cy, b.foot()), b.cx + b.size / 2, max(b.cy, b.foot()))
    # (and the legend's own box round them, white, standing on the plot's foot)
    keys = [box(b) for b in coloured]
    for b in bars:
        if id(b) not in out and b.base is not None and ((rgb := b.rgb) is None or min(rgb) >= _SWATCH_BOX_WHITE):
            x0, y0, x1, y1 = box(b)
            if any(x0 <= k[0] and k[2] <= x1 and y0 <= k[1] and k[3] <= y1 for k in keys) and \
                    not any(x0 <= k[0] and k[2] <= x1 and y0 <= k[1] and k[3] <= y1 for k in
                            (box(o) for o in bars if id(o) not in out and o is not b and o.base is not None)):
                out.add(id(b))
    return out


_OVERPAINT_MIN = 3   # WRL-98-9-012: a legend of 3 keys or more painted one over another (5)
_OVERPAINT_PT = 0.5  # in one column, their sides within 0.5 pt (0.0)


def overpainted_keys(bars: list[Symbol], texts: list[Text]) -> tuple[set[int], dict[tuple[float, ...], str], list[tuple[tuple[float, ...], str]]]:
    """The ids of upright bars that are a legend's keys painted one over
    another: three or more of one column standing on one foot, each a band
    showing from the next lower top to its own, a word (no number) starting
    just right of the column at the band's height beside three bands or
    more (WRL-98-9-012's five swatches, each a box from the x axis up to
    its key's top, the next drawn over it 6 pt lower: read as bars of 1.39
    to 1.96 among the DSS-Q5 bars).  With them, each band's name by the
    colour it shows (the last painted of its top), for colours one band
    shows only (two greys alike name nothing); and the keys in order from
    the top, (colour, name), for name_by_stack_order."""
    cols: dict[tuple[int, int, int], list[Symbol]] = {}
    for b in bars:
        if b.base is None:
            continue
        k = (round((b.cx - b.size / 2) / _OVERPAINT_PT), round((b.cx + b.size / 2) / _OVERPAINT_PT),
             round(b.foot() / _OVERPAINT_PT))
        cols.setdefault(k, []).append(b)
    out: set[int] = set()
    names: dict[tuple[float, ...], list[str]] = {}
    order: list[tuple[tuple[float, ...], str]] = []
    for col in cols.values():
        tops = sorted({round(b.cy, 2) for b in col}, reverse=True)
        if len(tops) < _OVERPAINT_MIN:
            continue
        right = col[0].cx + col[0].size / 2
        found: list[tuple[tuple[float, ...], str]] = []
        for hi, lo in zip(tops, tops[1:] + [col[0].foot()]):
            word = next((t for t in texts if t.text.strip() and t.value is None and
                         not t.rotated and
                         0 <= t.bbox[0] - right <= _SWATCH_NAME_EMS * t.size and
                         min(lo, hi) <= t.center[1] <= max(lo, hi)), None)
            shown = max((b for b in col if round(b.cy, 2) == hi), key=lambda b: b.idx)
            if word is not None and (rgb := shown.rgb) is not None:
                found.append((tuple(round(c, 3) for c in rgb), word.text.strip()))
        if len(found) >= _OVERPAINT_MIN:
            out.update(id(b) for b in col)
            order = order or found
            for key, nm in found:
                names.setdefault(key, []).append(nm)
    return out, {key: nms[0] for key, nms in names.items() if len(set(nms)) == 1}, order


def name_by_stack_order(bars: list[Symbol], order: list[tuple[tuple[float, ...], str]], names: dict[int, str]) -> None:
    """Stacked bars of a colour two legend keys show, named by the layer
    under them: the layers stack in the legend's order (WRL-98-9-098's
    right chart, white for both "TLB", at the top, and "issues", over the
    grey of "Bcache_Misses").  A bar of such a colour takes the name of the
    key of its colour nearest above a key of the colour of the next lower
    layer in its column (each layer a bar from the axis up, painted over
    the taller ones, so the next lower top).  `names`: id(bar) -> name,
    given here."""
    def colour(b: Symbol) -> tuple[float, ...] | None:
        rgb = b.rgb
        return None if rgb is None else tuple(round(c, 3) for c in rgb)
    shared = {c for c, _ in order if sum(1 for d, _ in order if d == c) > 1}
    if not shared:
        return
    cols: dict[int, list[Symbol]] = {}
    for b in bars:
        cols.setdefault(round(b.cx / _OVERPAINT_PT), []).append(b)
    for col in cols.values():
        col.sort(key=lambda b: -b.cy)
        for k, b in enumerate(col):
            c = colour(b)
            if c not in shared or id(b) in names:
                continue
            below = next((colour(u) for u in col[k + 1:] if colour(u) != c), None)
            best: tuple[int, str] | None = None
            for i, (ci, nm) in enumerate(order):
                if ci != c:
                    continue
                j = next((j for j in range(i + 1, len(order)) if order[j][0] == below), None) if below else None
                # (the bottom layer: the last key of its colour)
                d = (j - i) if j is not None else (len(order) - i if below is None else None)
                if d is not None and (best is None or d < best[0]):
                    best = (d, nm)
            if best is not None:
                names[id(b)] = best[1]


_JOIN_SHARE = 0.8      # a line joining markers: 80% of its vertices on one
_JOIN_PT = 0.25        # (a marker's middle within 0.25 pt: drawn there)


def mark_grid(marks: list[Symbol]) -> PointGrid[Symbol]:
    """The markers' middles in a grid of 1 pt, for joins (made once for
    all the lines held against them)."""
    grid: PointGrid[Symbol] = PointGrid(1.0)
    for m in marks:
        grid.add(m, m.cx, m.cy)
    return grid


_CUT_END_PT = 2.0     # a line's end cut at the plot's edge, within 2 pt of it (9b1ec656fe6f: 1.5, the box run on by a corner tick)


def joins(ln: LineSeries, grid: PointGrid[Symbol], rect: Box | None = None) -> bool:
    """Whether 80% of a line's vertices or more are the middles of markers
    (it joins them: the markers are the points) - not a curve through a
    dense cloud of dots, whose vertices few dots fall on so exactly
    (monotonicity-025's lowess curves).  `grid`: the markers (mark_grid).
    The vertices are looked at until the answer is sure.  `rect`: the plot
    box, whose edge an end vertex may be where the line is cut, on its way
    to a marker beyond (pdf-stress seed 21's 9b1ec656fe6f): not counted."""
    join = max(_JOIN_PT, PRODUCER.tolerance_pt)       # (the producer's own: context.PRODUCER)
    pts = ln["points"]
    if rect is not None and len(pts) >= 2:
        def cut(q: Point) -> bool:
            return min(q[0] - rect[0], rect[2] - q[0], q[1] - rect[1], rect[3] - q[1]) <= _CUT_END_PT
        turned = len(pts) == 3 and pts[0] == pts[2]       # (drawn out and back)
        # (or two together inside it, where it leaves the plot and comes
        # back, drawn in pieces: pdf-stress seed 13's 6ee5deb8ffbd)
        edge = [cut(q) for q in pts]
        pts = [q for k, q in enumerate(pts) if not (edge[k] and (
            k in (0, len(pts) - 1) or turned or edge[k - 1] or edge[k + 1]))] or pts
    need = _JOIN_SHARE * len(pts)
    on = 0
    for k, (x, y) in enumerate(pts):
        if any(math.hypot(m.cx - x, m.cy - y) <= join for m in grid.near(x, y)):
            on += 1
            if on >= need:
                return True
        if on + len(pts) - k - 1 < need:
            return False
    return on >= need


_OUTLINE_PT = 0.05     # a band's outline: its vertices on its edges within 0.05 pt
_IN_BAND_SHARE = 0.8   # a band's line: 80% of its vertices within the band
_IN_BAND_PT = 0.5      # (within 0.5 pt of its edges)


def in_band(ln: LineSeries, bands: list[list[Symbol]]) -> bool:
    """Whether a line runs inside a confidence band of its colour (or a
    grey one): 80% of its vertices (3 or more) over the band's x positions
    and between its edges there (interpolated)."""
    pts = ln["points"]
    if len(pts) < 3 or any(ln["idx"] == b[0].idx or ln.get("last") == b[0].idx for b in bands):
        return False                       # (traced from a band's own outline)
    for band in bands:
        rgb = band[0].rgb
        # (of the line's colour, or grey: Stata's and ggplot2's grey bands
        # round coloured curves - monotonicity-025)
        if rgb != ln["rgb"] and not (rgb is not None and is_grey(rgb)):
            continue
        up = sorted((s.cx, s.cy) for s in band if s.shape == "band-upper")
        lo = sorted((s.cx, s.cy) for s in band if s.shape == "band-lower")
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
