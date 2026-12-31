"""Which symbols may be a graph's data points: near it (or drawn in it)
and of a marker's size.  Asked by chart recognition (stages/charts.py:
whether a graph has markers of its own) and by naming and output alike,
so the decision lives here, below them all (it was in output/rows.py,
which recognition then had to import)."""

from __future__ import annotations

from collections.abc import Set as AbstractSet
from typing import TYPE_CHECKING

from ..axes import page_segments
from ..colours import color_name
from ..geometry import longer_side, overlap_area, rect_area
from ..graphs import clip_graph
from ..model import GraphOut, Legend, Line, LineWay, Shape, Symbol
from ..parts import parts_of
from . import BOX_SHAPES
from .finance import PRICE_SHAPES

if TYPE_CHECKING:
    from ..options import Options
    from ..page import Page


def legend_looks(legend: Legend) -> set[tuple[str, str]]:
    """(shape, colour) of the legend keys: markers that look like a key."""
    return {(k.shape, color_name(k.rgb)[1]) for k in legend.symbols()}


_MARKER_MAX_PT = 3.5    # markers up to 3.5 pt are reported in any plot
_MARKER_MAX_SIDE = 0.4  # (or 0.4 of a small plot's side)
_ROUND_MAX_SIDE = 0.15  # 2609.37725v1-026: a circle up to 0.15 of the plot's shorter side (0.127)
_ROUND_MAX_PT = 8.0     # and 8 pt across (2609.37725v1-026: 6.4; rationality-handbook-244's 17 pt rings in table cells are none)
_KEY_MAX_SIDE = 0.25    # a bigger legend-like marker up to a quarter of the side
_LONG_PANEL_PT = 45.0   # (a narrow one: 45 pt wide at most - 2206.11102v2-018's 4:1 beeswarm plot, 90 pt tall, keeps its legend keys out)
_LONG_PANEL_CATS = 4     # (its narrow side a category axis of 4 categories at most: a free-space facet's panel)
_ONE_CATEGORY_SIDE = 0.6  # a panel of one category: up to 0.6 of its height (gg-free-space-facets: 0.46)
_LONG_PANEL = 4.0       # a panel four times as long as wide or more: its markers up to 0.4 of its width, uncapped (gg-tests: 4.3 pt dots in 23 pt panels)


def marker_sized(s: Symbol, g: GraphOut, opts: Options, keyed: AbstractSet[tuple[str, str]] = frozenset()) -> bool:
    """Whether a symbol is small enough to be a marker of graph g.  Markers
    are small: at most --max-symbol-frac (0.1) of the plot's shorter side,
    but in tiny panels (small multiples) a few points of marker are still
    a large share of the panel, so 3.5 pt (at most 0.4 of the side) always
    passes (in a panel four times as long as wide and at most 45 pt wide,
    across a category axis of four categories at most: 0.4 of its width).
    A shape with the shape and colour of a legend key is a marker
    up to a quarter of the side (charts that print an id inside each big
    marker); the keys themselves are not (ggplot draws a big white square
    behind each key).  Bars, line corners, lone error bars and heat-map
    tiles have no marker size (2602.04824v1-010: a 5 x 5 map's tiles, 36
    pt wide)."""
    if s.shape in ("bar", "line", "stem", "tick", "errorbar", "tile") or s.shape in BOX_SHAPES or s.shape in PRICE_SHAPES or \
            s.cell or s.marker:
        return True
    x0, y0, x1, y1 = g["rect"]
    side = min(x1 - x0, y1 - y0)
    # (a long narrow panel: a free-space facet of few categories - gg-
    # tests, ggplot2 3.4.4's "align facet labels", 23 by 291 pt panels of
    # 4.3 pt dots)
    narrow = g["x"] if x1 - x0 <= y1 - y0 else g["y"]
    long_panel = max(x1 - x0, y1 - y0) >= _LONG_PANEL * side and side <= _LONG_PANEL_PT and \
        narrow["map"]["kind"] == "nominal" and len(narrow["map"]["ticks"]) <= _LONG_PANEL_CATS
    # (as low as its one category: gg-free-space-facets' "civic", 9.3 pt)
    most = _ONE_CATEGORY_SIDE if narrow["map"]["kind"] == "nominal" and long_panel and len(narrow["map"]["ticks"]) == 1 else _MARKER_MAX_SIDE
    cap = most * side if long_panel else _MARKER_MAX_PT
    if s.size <= max(opts.max_frac * side, min(cap, most * side)):
        return True
    # (a round mark is no box or tile: up to 0.15 of the side - 2609.37725v1-
    # 026's 5.6 pt circles in panels 44 pt tall, 0.127; nor is an outlined
    # triangle or diamond: pdf-stress seed 13, cbfaa62c9902, 0.128)
    if s.shape == "circle" and s.size <= min(_ROUND_MAX_SIDE * side, _ROUND_MAX_PT):
        return True
    if s.shape in _OPEN_MARKS and not s.filled and s.size <= min(_ROUND_MAX_SIDE * side, _OPEN_MAX_PT):
        return True
    # (and so is a small square filled and edged in another colour, a
    # marker's face and outline: Complex_networks_Principles_methods_apps-
    # 363's grey squares edged black, 5.3 pt in panels 42 pt tall)
    if s.shape == "square" and s.filled and s.outline_rgb not in (None, s.rgb) and \
            s.size <= min(_ROUND_MAX_SIDE * side, _ROUND_MAX_PT):
        return True
    return s.size <= _KEY_MAX_SIDE * side and (s.shape, color_name(s.rgb)[1]) in keyed


_KEY_MIN_CAP_PT = 6.0  # a legend key up to 6 pt is written whatever its plot's size (ipdps25-1-010: 5.6 over plots 26.5 pt high)
_KEY_WHITE = 0.97       # white: every channel over 0.97 (green-fuzzing-011: 1.0)
_OPEN_MAX_PT = 16.0   # up to 16 pt across (807e4c18604d: 12.3)
_OPEN_MARKS: tuple[Shape, ...] = ("triangle", "diamond", "plus", "cross", "asterisk")  # (their outlines and strokes are markers' alone; 807e4c18604d's pluses: 12.3 pt, 0.1004 of the side)
_OUTSIDE_SIDES = 0.5  # a point outside its graph by half its size is not reported
_CLIP_SHARE = 0.1     # a clip sharing under 10% with its graph belongs elsewhere
_STRIP_ON_PT = 3.0   # a strip over a graph: its foot within 3 pt of the plot's top (2309.13638-027: 0)
_FRAME_SIZES = 1.5    # a frame round a marker: over 1.5 times its size
_LEVEL_SIZES = 2      # level with the plot, or under it by 2 sizes or less (AER-2022-0522_app-094: 1.3; a key 2311.12139-014: 4.8)
_EDGE_SIZES = 0.25    # (unless it holds the graph, the marker's middle within a quarter of its size)


def reportable(graphs: list[GraphOut], s: Symbol, g: GraphOut, d: float, opts: Options, key: bool = False, keyed: AbstractSet[tuple[str, str]] = frozenset(), *, page: Page) -> bool:
    """Whether a symbol at distance d from its graph g may be one of its
    data points: not far from every graph (more than half the graph's
    larger side) nor drawn in a plot box that is not a graph found, unless
    drawn in g or a legend key; and of marker size (a legend key: up to
    6 pt, or of marker size)."""
    x0, y0, x1, y1 = g["rect"]
    w, h = x1 - x0, y1 - y0
    if not key and clip_graph(graphs, s, page=page) is not g:
        if d > _OUTSIDE_SIDES * max(w, h):
            return False                  # far from every graph (and not drawn in one)
        c = s.clip
        # (a clip holding the whole graph - the page's - is no other plot's
        # box for a marker on the box's edge, its middle within a quarter
        # of its size: SensitizationDegenChanges-010's triangles at 0, their
        # middles 0.04 pt under the x axis, the page their clip; drawings
        # further off stay out: song2025rigorous-002's stippled hare)
        if d > 0 and c and overlap_area(g["rect"], c) < _CLIP_SHARE * max(rect_area(c), 1e-9) and \
                not (d <= _EDGE_SIZES * s.size and c[0] <= x0 and c[1] <= y0 and c[2] >= x1 and c[3] >= y1):
            return False                  # drawn in a plot box that is not a graph found
        # (or inside a stroked frame that is no part of g: AD1044882-087's
        # Minitab box plot in its own frame over the confidence intervals,
        # its box read as a square of the "Mean" row)
        # (beyond a strip over g: the strip ends g's panel - 2309.13638-
        # 027's highlight boxes of an example text above the "Character"
        # strip, read as three squares of its panel)
        if d > 0 and s.cy > y1 and any(
                abs(b[1] - y1) <= _STRIP_ON_PT and b[0] < x1 and x0 < b[2] and s.cy > b[3]
                for b in page.graph_facts.strips):
            return False
        # (clear of g by more than its size: not a point on g's edge -
        # horowitz2014-004's first years)
        # (a frame, not the marker's own outline: AER-2022-0522_app-094's
        # squares level with the plot, past the last tick; a key's under the
        # plot stays out, 2311.12139-014)
        if d > s.size and any(
                (longer_side(f) > _FRAME_SIZES * s.size or not y0 - _LEVEL_SIZES * s.size <= s.cy <= y1) and f[0] <= s.cx <= f[2] and f[1] <= s.cy <= f[3] and
                overlap_area(g["rect"], f) < _CLIP_SHARE * max(rect_area(f), 1e-9)
                for f in (r.box for r in parts_of(page).frames)):
            return False
        # (beyond another plot's axis line: a line between g and the
        # symbol, across it - song2025rigorous-004's panels d and e, drawn
        # without scales over panel f, their markers read on f's scales)
        if d > max(s.size, _BETWEEN_FAR_PT) and _line_between(g["rect"], s, page):
            return False
    # (a legend's keys are as large beside a small plot as beside a large
    # one; not the white square behind a ggplot2 key: green-fuzzing-011)
    behind = s.filled and s.outline_rgb is None and s.rgb is not None and min(s.rgb) > _KEY_WHITE
    return key and not behind and s.size <= _KEY_MIN_CAP_PT or marker_sized(s, g, opts, keyed if not key else frozenset())


_BETWEEN_FAR_PT = 10.0   # and the symbol over 10 pt off the plot (song2025rigorous-004: 50 or more)
_BETWEEN_LINE_PT = 20.0  # song2025rigorous-004: a line 20 pt long or more between a plot and a symbol (126)


def _line_between(r: tuple[float, float, float, float], s: Symbol, page: Page) -> bool:
    """Whether another plot's axis corner lies between plot box r and
    symbol s: a straight line 20 pt or longer, parallel to the side s is
    beyond, reaching across s, with a line of the other direction rising
    from its first end and no line closing the box at that one's far end
    (the L of an axis pair, no note's frame - ITRS_2011ExecSum-031's
    boxed notes over its plot)."""
    corners = _axis_corners(page)
    x0, y0, x1, y1 = r
    cx, cy = s.cx, s.cy
    if cy > y1 or cy < y0:
        a, b = (y1, cy) if cy > y1 else (cy, y0)
        return any(lo <= cx <= hi and a < pos < b for lo, hi, pos in corners["h"])
    if cx > x1 or cx < x0:
        a, b = (x1, cx) if cx > x1 else (cx, x0)
        return any(lo <= cy <= hi and a < pos < b for lo, hi, pos in corners["v"])
    return False


_CORNER_PT = 1.0  # an axis corner: the lines' ends within 1 pt (song2025rigorous-004: 0.0)


def _axis_corners(page: Page) -> dict[LineWay, list[Line]]:
    """The page's level ("h") and upright ("v") lines that are one arm of
    an axis pair's corner (_corner), 20 pt long or longer."""
    paths = page.drawn.paths

    def find() -> dict[LineWay, list[Line]]:
        _open, lines, _dark = page_segments(paths, page=page)
        hs, vs = ([ln for ln in lines[k] if ln[1] - ln[0] >= _BETWEEN_LINE_PT] for k in ("h", "v"))
        return {"h": [ln for ln in hs if _corner(*ln, vs, lines["h"])], "v": [ln for ln in vs if _corner(*ln, hs, lines["v"])]}
    return page.index.get("axis corners", paths, find)


def _corner(lo: float, hi: float, pos: float, across: list[Line], along: list[Line]) -> bool:
    """Whether a line from `lo` to `hi` at `pos` has a line across it rising
    from its low end, `pos` its foot, with no line like it at its top."""
    for alo, ahi, apos in across:
        if abs(apos - lo) <= _CORNER_PT and abs(alo - pos) <= _CORNER_PT and ahi - alo >= _BETWEEN_LINE_PT and \
                not any(abs(p2 - ahi) <= _CORNER_PT and l2 <= lo + _CORNER_PT and h2 >= hi - _CORNER_PT
                        for l2, h2, p2 in along):
            return True
    return False
