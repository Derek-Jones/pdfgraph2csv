"""Bars of bar charts and histograms: upright and lying, filled, outlined,
hanging, stacked, floating, thick strokes drawn as bars, rounded bars.  Lying
bars are found as upright ones in the frame with x and y exchanged
(charts.frame).
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import NamedTuple

from ..colours import is_grey
from ..geometry import (
    bbox_of,
    height,
    median,
    mid_x,
    path_bbox,
    rectilinear,
    steps_between,
    tolerance,
    vertices,
    width,
)
from ..model import RGB, Bar, Box, GraphOut, Path, Pt, is_nominal
from ..model.basic import resolve_named_tuple
from .bar_ranges import (
    floating_columns,
    floating_stacks,
    signed_ranges,
    span_bars,
    stacked_bars,
    time_ranges,
    waterfall_steps,
)
from .bar_rules import (
    AXIS_BAR_PT,
    BAR_BASE_PT,
    BAR_FOOT_FRAC,
    BARS_MIN,
    EDGE_WHITE,
    LAYER_PT,
    PLOT_FILL_FRAC,
    ROW_WIDE_MAX,
    WHITE_EDGE_LONG,
    WHITE_EDGE_PT,
    ZERO_BAR_SAME,
    abutting_wide_bars,
    apart_rows,
    drop_bands,
    drop_dash_feet,
    drop_legend_boxes,
    even_row,
    flat_bars,
    floating_numbered,
    is_tick,
    least_step,
    lone_wide_bar,
    numbered_places,
    one_of_thin,
    rect_grid,
    thin_bars,
    uncut_ends,
    white_cuts,
    white_sides,
    with_floating_columns,
    zero_bars,
)
from .bar_shapes import (
    ABUT_PT,
    BAR_MIN_PT,
    BAR_WIDTH_SAME,
    CATEGORY_CENTRED_FRAC,
    TICK_SAME_PT,
    PaintedRect,
    bar_paint,
    open_bar_outlines,
    rect_corners,
    rounded_bar_box,
    shouldered_bins,
    thick_strokes,
)
from .frame import Frame, frame_of, turn_symbols, turned_paths

_BAR_BASE_FRAC = 0.005      # or 0.5% of the plot's height
_CATEGORY_WIDTH_FRAC = 0.95  # a bar is at most 95% of the category spacing wide (ggplot2's fill 90%, 2020.01.30.927558.full-030; base R's lone bar 0.93: 303edd45e93f)
_OUTLINE_SAME_FRAC = 0.05   # outlined bars as wide as the filled ones within 5% (a second series)
_GRID_THIN_FRAC = 0.1   # d50e91f87859: a grid line no more than a tenth as wide as the widest bar (0.02)
_DOWN_END_PT = 0.01    # 2411.16433v1-211: a bar lower than the tolerance (0.25 pt) whose top is on the line of zero, within 0.01 pt (0.0), goes down from it
_LAYER_SAME_PT = 0.01  # 2505.02346v1-006: of one width and place, within 0.01 pt (0.0)
_BAR_MAX_FRAC = 0.25        # and at most a quarter of the plot wide (or past the top)
_BAR_CLIP_PT = 1.0          # a clip box that is the plot's own: sides and foot within 1 pt
_ACROSS_FRAC = 0.95    # from side to side: 95% of the plot or more (83e89bb37257: 0.988)
_TICK_BAR_PT = 5.0     # a tick crossing the axis line is 5 pt long or less (Dev_productivity_commercial_software-005: 4)
_THIN_PLACE_PT = 1.0    # its middle, and the plot's far side, within 1 pt (the same PDF: 0.5; its frame 1 pt short of the ticks)
_BACKGROUND_PT = 0.15  # one-bar-134656f72cc6 (pdf-stress): a rectangle filling the plot box within 0.15 pt is its background (matplotlib: 0; octave's gnuplot, pdf-stress case c947a69e6ca5: 0.1, its frame's corners rounded to 0.05 pt)
_WHITE_GROUND = 0.85     # white, or a light grey (pdf-stress seed 20: 1.0 in 7aa7247c5061, seaborn's 0.92 in e1175643466f)
_GROUND_OFF_PT = 0.5       # its foot and top the plot's within 0.5 pt (pdf-stress seed 21, 4e0a7c1dd6a7: 0.2)
_WHITE_GROUND_LEVEL = 0.9  # pdf-stress seed 27, 07c3003435f8: a white one 0.9 as wide or more, its sides as far in (0.92)
_WHITE_GROUND_FRAC = 0.95  # pdf-stress seed 20, 7aa7247c5061: over 95% of the plot box's width (0.98)
_AXIS_SPAN_FRAC = 0.9  # 787c29bea4c8 (pdf-stress): a level stroke that thin across 90% of the plot is the x axis line
_GRID_STROKE_PT = 1.5  # gg-tests geom-path "lines": ggplot2's grid lines at the categories, 1.07 pt, from side to side
_ROW_ON_TICK_FRAC = 0.1  # a numbered row's bar centred on its tick within a tenth of the tick step (icsme22-007)
_ROW_THICK_FRAC = 0.3    # and 0.3 of the step thick or more: icsme22-007's 0.7; Ernkvist_PhD-090's grid bands are none
_WHITE_GRID_PT = 2.0     # 2 pt wide or less (1.1)
_BESIDE_FOOT_PT = 0.1    # its foot on the plot's within 0.1 pt (0.0)
_AXIS_THIN_FRAC = 1 / 500  # or as thin as a 500th of its length (1/800)
_LEFT_STROKE_PT = 1.0     # a level stroke left of the plot under 1 pt thick is no bar (3dc5ac8fab7e, pdf-stress)
_ZERO_ROW_FRAC = 0.5    # (or, with no bar, half its facet panel's row) (phd-thesis-048)
_FLAT_BARS_PT = 1.0   # bars all within 1 pt of the baseline are a line on it
_FLAT_LINE_MIN = 5    # on a category axis five of them or more (ssrn-305481-031: 21; s10664-023-10339-2-027: two bars of tiny values)
_WIDE_MAX_FRAC = 0.9    # a wide bar is under 90% of the plot wide
_HBINS_MIN = 3      # horizontal bins: three bars or more
_LOG_BINS_MIN = 5         # bins from the line of 1, side by side, along an axis of numbers: five or more (Maj-Petr_PhD-084: 10)
_CLEAR_ALPHA = 0.95       # see-through: painted at an opacity under 0.95 (Maj-Petr_PhD-154: 0.5)
_CORNER_PT = 0.5          # an axis line over 0.5 pt inside the plot box (Energy-Efficient_GPU_AllocFreqMan-008: 1.9)


def find_bars(graph: GraphOut, paths: list[Path]) -> list[Bar]:
    """Bars of a bar chart: filled axis-aligned rectangles standing on the
    graph's baseline (its x axis line, or the line of value 0).  Each bar is
    one data point at the middle of its top edge (its value is its height;
    a bar going down from 0 has its value at its bottom edge).  With
    categories up the y axis and numbers along x, lying bars
    (2020.01.30.927558.full-026: model names, bars of delta AIC to the
    right): the same with x and y exchanged, a point at each far end."""
    if keyed := _key_grounds(paths):
        paths = [p for p in paths if p.idx not in keyed]
    if is_nominal(graph["y"]) and graph["x"]["map"]["kind"] in ("linear", "log"):
        # (bars along a log x axis too, standing on the plot's left edge:
        # 2503.15021v1-004's forges by SBOM files, 10^2 to 10^4)
        bars = _BarSearch(graph, turned_paths(paths), lying=True).lying_bars()
        return _turned_back(_in_plot(bars, frame_of(graph, lying=True).rect))
    search = _BarSearch(graph, paths)
    bars = search.standing_bars()
    if not bars and not search.on_axis and _by_number(graph):
        return _numbered_lying(graph, paths) or lone_wide_bar(graph, paths)
    return bars


def _by_number(graph: GraphOut) -> bool:
    return not graph.get("rot") and graph["x"]["map"]["kind"] in ("linear", "log") and \
        graph["y"]["map"]["kind"] in ("linear", "log")


def _turned_back(bars: list[Bar]) -> list[Bar]:
    """Lying bars found as upright ones, in the page's frame."""
    turn_symbols(bars)
    for b in bars:
        b.horizontal = True
        b.base_x, b.floor_y = b.floor_y, None
        b.span_y, b.span_x = b.span_x, None
    return bars


def _in_plot(bars: list[Bar], rect: Box) -> list[Bar]:
    """Lying bars (in their frame) but those wholly beyond the plot's ends:
    the "i" and "l" of names drawn as outlines beside it, one to a row, read
    as floating bars (pdf-stress seed 20's 2feffbc8e50b); and the plot's
    top and foot lines, drawn as thin rectangles (seed 21's 9a3936512307)."""
    x0, y0, x1, y1 = rect
    out: list[Bar] = []
    for b in bars:
        lo, hi = sorted((b.cy, b.foot(b.cy)))
        side = min(abs(b.cx - x0), abs(b.cx - x1)) <= _THIN_PLACE_PT
        through = abs(max(b.cy, b.foot(y0)) - y1) <= _THIN_PLACE_PT and \
            abs(min(b.cy, b.foot(y0)) - y0) <= _THIN_PLACE_PT
        if not (hi < y0 - BAR_BASE_PT or lo > y1 + BAR_BASE_PT or (b.size <= AXIS_BAR_PT and side and through)):
            out.append(b)
    return out


def _numbered_lying(graph: GraphOut, paths: list[Path]) -> list[Bar]:
    """Lying bars on two number scales, tried only when no upright ones are
    found: a histogram turned on its side (_side_bins), or bars in rows
    numbered up a y scale (icsme22-007's rules 1 to 8, ggplot2's geom_col
    on a numeric y turned flat), stacks too, when every one is centred on a
    labelled y tick (within a tenth of the tick step), 0.3 of the step
    thick or more (grid lines drawn as thin filled bands at the ticks are
    none: Ernkvist_PhD-090), and they stand in two rows or more.  Up to
    half the plot thick: matplotlib's barh of three values, 0.8 thick, is
    27% of it (mpl-tests, the barh twin of test_data_kwarg[bar]).  []
    otherwise."""
    turned = turned_paths(paths)
    bins = _side_bins(graph, turned)
    if bins:
        return _turned_back(bins)
    ticks = sorted(t for (t, _v), _tx in graph["y"]["labels"])
    if len(ticks) < 2:
        return []
    step = median(steps_between(ticks))
    for thick in (0.0, ROW_WIDE_MAX * height(graph["rect"])):
        # (the thicker bars only when none of the usual thickness are rows:
        # icsme22-007's grey bands would join its rows)
        bars = _BarSearch(graph, turned, lying=True, widest=thick).lying_bars()
        if apart_rows(bars):
            return _turned_back(bars)
        if not bars or step <= 0 or any(min(abs(b.cx - t) for t in ticks) > _ROW_ON_TICK_FRAC * step or
                                        b.size < _ROW_THICK_FRAC * step for b in bars):
            continue
        # (the thicker ones of one colour only, one series: a heat map of
        # 2 x 2 tiles, each half the plot, is no rows of bars - 2407.03385v3
        # page 21)
        if len({round(b.cx, 1) for b in bars}) >= 2 and \
                (not thick or len({b.rgb for b in bars}) == 1):
            return _turned_back(bars)
    return []


def _side_bins(graph: GraphOut, turned: list[Path]) -> list[Bar]:
    """A histogram turned on its side, its bins up the y axis (mpl-varwidth-
    horizontal: unequal bins of age, the widest 40% of the plot's height),
    in the frame of lying bars: filled axis-aligned rectangles standing on
    the plot's side (or the line of value 0), three or more edge to edge
    along it, none overlapping another.  Each carries its bin's edges
    (`span_x`)."""
    f = frame_of(graph, lying=True)
    x0, y0, x1, y1 = f.rect
    m = f.values["map"]
    bases = [y0]
    if m["kind"] == "linear" and m.get("a") and y0 < -m["b"] / m["a"] < y1:
        bases.append(-m["b"] / m["a"])
    tol = tolerance(BAR_BASE_PT, _BAR_BASE_FRAC, y1 - y0)
    found: dict[tuple[float, float], PaintedRect] = {}
    for p in turned:
        for sp in p.subpaths if p.fill else ():
            pts = rect_corners(sp)
            if pts is None or not _level_sides(pts):
                continue
            b = bbox_of(pts)
            if BAR_MIN_PT < width(b) <= _WIDE_MAX_FRAC * (x1 - x0) and height(b) > BAR_MIN_PT and \
                    b[0] >= x0 - tol and b[2] <= x1 + tol and b[3] <= y1 + tol and any(abs(b[1] - at) <= tol for at in bases):
                found.setdefault((round(b[0], 1), round(b[2], 1)), PaintedRect(*b, p, p.fill_rgb))
    rects = sorted(found.values(), key=lambda r: r.x0)
    if len(rects) < _HBINS_MIN or any(abs(b.x0 - a.x1) > ABUT_PT for a, b in zip(rects, rects[1:])):
        return []                           # (not one row of bins edge to edge)
    return [Bar(shape="bar", cx=mid_x(r.box), cy=r.y1, size=width(r.box), filled=True,
             rgb=r.rgb, idx=r.path.idx, base=r.y0, span_x=(r.x0, r.x1)) for r in rects]


def _level_sides(pts: list[tuple[float, float]]) -> bool:
    """Is each side of an outline upright or level?"""
    return rectilinear(pts)


class _Rect(NamedTuple):
    """A rectangle that may be a bar, and how it is drawn: filled, as a
    thick stroke, or as an outline only."""
    x0: float
    y0: float
    x1: float
    y1: float
    path: Path
    thick: bool
    opened: bool

    @property
    def box(self) -> Box:
        return (self.x0, self.y0, self.x1, self.y1)


resolve_named_tuple(_Rect, globals())


class _Hanging(NamedTuple):
    """A bar going down from the plot's foot."""
    cx: float
    end: float
    size: float
    path: Path


resolve_named_tuple(_Hanging, globals())


_KEY_MIDDLE_PT = 0.3     # pdf-stress seed 24, 9ff04d17d1a6: a line's sample along the middle of its key within 0.3 pt (0.0)


def _key_grounds(paths: list[Path]) -> set[int]:
    """The steps of the white boxes drawn just before a level coloured
    stroke along their middle, within them: the keys of a legend of lines
    in the plot (ggplot2's, on a white ground: three boxes one on another
    at the plot's foot, read as a stack of bars)."""
    out: set[int] = set()
    for p, q in zip(paths, paths[1:]):
        if p.stroke or p.fill_rgb is None or min(p.fill_rgb) < _WHITE_GROUND or len(p.subpaths) != 1 or not q.stroke or q.fill or \
                len(q.subpaths) != 1 or len(q.subpaths[0].segs) != 1:
            continue
        b, s = path_bbox(p), path_bbox(q)
        if s[3] - s[1] <= _KEY_MIDDLE_PT and b[0] < s[0] and s[2] < b[2] and abs((b[1] + b[3]) / 2 - s[1]) <= _KEY_MIDDLE_PT:
            out.add(p.idx)
    return out


class _BarSearch:
    """The bars of one graph, in the frame of values running upward (its
    `paths` turned for a graph of `lying` bars).  `log_origin`: on a log
    axis, bars from the line of value 1.  `widest`: bars may be at least so
    wide (_numbered_lying: half the plot)."""

    def __init__(self, graph: GraphOut, paths: list[Path], lying: bool = False, log_origin: bool = False,
                 widest: float = 0.0) -> None:
        self.graph, self.paths, self.lying, self.log_origin = graph, paths, lying, log_origin
        f: Frame = frame_of(graph, lying)
        self.f = f
        self.x0, self.y0, self.x1, self.y1 = f.rect
        self.w, self.h = width(f.rect), height(f.rect)
        self.tol = tolerance(BAR_BASE_PT, _BAR_BASE_FRAC, self.h)
        self._lines()
        self._bases()
        self._rooms(widest)
        self.bars: list[Bar] = []
        self.wide: list[Bar] = []            # bars over a quarter of the plot wide
        self.hanging: list[_Hanging] = []       # bars going down from the lowest line
        self.loose: list[PaintedRect] = []      # rectangles off the baseline: stacked segments?
        self.every: list[PaintedRect] = []      # (lying: every rectangle, for ranges)
        self.flat: list[PaintedRect] = []       # (lying: rectangles of no height)
        self.on_axis = False                    # what stands on the foot is a line along it, or ticks
        self.seen: set[tuple[float, float, float]] = set()
        self.at_place: dict[int, list[Bar]] = {}    # the bars by their middle, for those painted over one another
        self._clear: dict[int, Path] | None = None    # the see-through fills (made when first asked for)
        self.row: list[PaintedRect] = []        # a long row of bars at even steps

    def _lines(self) -> None:
        """Where the axis lines are, inside the plot box: axis lines and
        ticks drawn as thin filled rectangles are no bars (Google-consumer-
        workloads-data-movement-004's y axis line, standing on the x axis;
        the tick of 0 left of it, on the x axis's line; and the x ticks
        hanging from that line to the plot box's foot, the corner tick
        having carried the y axis line down so far)."""
        places, values = self.f.places, self.f.values
        across, up = ("y", "x") if self.lying else ("x", "y")
        # (the x axis line itself, when the plot box reaches past it: the
        # corner ticks of Energy-Efficient_GPU_AllocFreqMan-008's bar charts,
        # drawn outwards, continue the axis lines 1.9 pt beyond the corner;
        # LibreOffice's lying log bars, pdf-stress seed 20's 321d19383a28)
        self.x_line = places["pos"] if places["has_line"] and places.get("orient") == across and \
            self.y0 + _CORNER_PT < places["pos"] < self.y0 + BAR_FOOT_FRAC * self.h else None
        # (the y axis line on the left, at most a tenth of the width in: boxer-
        # 15's stands on the right, its bars all left of it)
        self.y_line = values["pos"] if values["has_line"] and values.get("orient") == up and \
            values["pos"] <= self.x0 + BAR_FOOT_FRAC * self.w else None

    def _bases(self) -> None:
        """The levels bars stand on: the plot's foot, the axis line above
        it, the line of value 0."""
        self.bases = [self.y0]
        if self.x_line is not None:
            self.bases.append(self.x_line)
        self.zero: float | None = None          # where value 0 (1 on a log axis) is
        m = self.f.values["map"]
        # (on a log axis bars from the line of value 1, 10^0: pgfplots and
        # ggplot2 draw log bars from it - pdf-stress bundle of 2026-12-16,
        # seed 11, 84e7805b1d8d, lying bars of 0.146 and 0.482 going left of
        # 1; upright ones when none stand elsewhere (`log_origin`): e1cf193c7616,
        # one bar of 633 on 1, 10, 100; not the boxes at 1 of 2017_End-of-
        # Moores-Law-004 or ESEUR-intro's legend)
        on_log = m["kind"] == "log" and (self.lying or self.log_origin)
        if (m["kind"] == "linear" or on_log) and m.get("a"):
            zero = -m["b"] / m["a"]
            # (at the plot's far side too: bars of negative values going
            # left from 0 there - 2311.12139-014's negative impacts)
            if (self.y0 + (self.tol if self.log_origin else 0.0) < zero < self.y1) or \
                    (self.lying and abs(zero - self.y1) <= self.tol):
                self.bases.append(zero)
                self.zero = zero

    def _rooms(self, widest: float) -> None:
        """How wide a bar may be: a quarter of the plot, or on a category
        axis up to 95% of the categories' spacing (2020.01.30.927558.full-
        030's panel A, three bars 17 pt wide in a plot 64 pt wide;
        ggplot2's bars fill 90%, 58.7 pt of a 209 pt plot with three
        categories - pdf-stress, seed 3, c0dddf66fc59), or of the plot for
        one category (a facet cell of free x scales - phd-thesis-055's
        "Off-Heap Get", 90% of the cell; base R's barplot of one, 0.93:
        seed 2, 303edd45e93f)."""
        self.cs = sorted(self.f.ticks())
        self.step = 0.0
        if len(self.cs) == 1:
            self.step = self.w
        elif self.cs:
            gaps = steps_between(self.cs)
            self.step = median(gaps) if self.lying else min(gaps)
        self.category = _CATEGORY_WIDTH_FRAC * self.step
        self.widest = max(_BAR_MAX_FRAC * self.w, self.category, widest)

    # --- the rectangles

    def _rects(self) -> Iterator[_Rect]:
        """The rectangles that may be bars, in drawing order, outlined ones
        after all others: a filled bar's own outline, drawn before or after
        it, must not take its place."""
        outlines = {id(p): open_bar_outlines(p) for p in self.paths if not p.fill}
        outlines.update(shouldered_bins(self.paths))
        first = [p for p in self.paths if not outlines.get(id(p))]
        for p in first + [p for p in self.paths if outlines.get(id(p))]:
            thick = thick_strokes(p)
            if thick:
                for b in thick:
                    yield _Rect(*b, p, True, False)
            elif not p.fill:
                for b in outlines.get(id(p), ()):
                    yield _Rect(*b, p, False, True)
            else:
                for sp in p.subpaths:
                    pts = rect_corners(sp)
                    if pts is None:
                        rounded = rounded_bar_box(sp)    # a bar with rounded corners?
                        if rounded is not None:
                            yield from self._parted(rounded, p)
                        elif self.lying and sp.segs.straight():
                            self._no_height(bbox_of(vertices(sp)), p)
                    elif _level_sides(pts):
                        yield from self._parted(bbox_of(pts), p)

    def _parted(self, b: Box, p: Path) -> Iterator[_Rect]:
        """A filled rectangle, cut where white slivers cross it."""
        cuts = white_cuts(b, self.slivers) if self.slivers and p.fill_rgb is not None and min(p.fill_rgb) < EDGE_WHITE else []
        for lo, hi in zip([b[0], *cuts], [*cuts, b[2]]):
            yield _Rect(lo, b[1], hi, b[3], p, False, False)

    def _no_height(self, b: Box, p: Path) -> None:
        """A rectangle of no height may be drawn as a line there and back:
        a share of 0 (3368089.3417046-009)."""
        if height(b) <= 0 and BAR_MIN_PT < width(b) <= self.widest and self.x0 - self.tol <= mid_x(b) <= self.x1 + self.tol:
            self.flat.append(PaintedRect(*b, p, p.fill_rgb))

    def _is_ground(self, r: _Rect) -> bool:
        """Is a rectangle the plot's own background or a part of its grid?"""
        x0, y0, x1, y1 = self.f.rect
        p, bw, bh = r.path, r.x1 - r.x0, r.y1 - r.y0
        rgb = p.stroke_rgb if r.thick else p.fill_rgb
        white = rgb is not None and min(rgb) >= _WHITE_GROUND and not r.opened
        # (the plot's own background, filling its box, is no bar: a
        # lone category's bar may be as wide as the plot - one-bar-
        # 134656f72cc6, pdf-stress: matplotlib's white axes patch)
        # (from the y axis line: the plot box may start at the end of
        # the y axis's tick that carries the x axis line on)
        # (exactly: phd-thesis-055's lone bars fill 90% of facet cells
        # 5 pt wide, within the base tolerance of their sides)
        if (abs(r.x0 - x0) <= _BACKGROUND_PT or (self.y_line is not None and abs(r.x0 - self.y_line) <= _BACKGROUND_PT)) and \
                abs(r.x1 - x1) <= _BACKGROUND_PT and abs(r.y0 - y0) <= _BACKGROUND_PT and abs(r.y1 - y1) <= _BACKGROUND_PT:
            return True
        # (nearly so, among lying bars: 37f63b4fab11, pdf-stress seed 14)
        if self.lying and bw >= PLOT_FILL_FRAC * self.w and bh >= PLOT_FILL_FRAC * self.h:
            return True
        # (or white, all its height and nearly all its width, the plot box
        # running to the ends of the ticks on both sides: Octave's axes
        # through pdftocairo - pdf-stress seed 20, 7aa7247c5061; past
        # the top tick where no line is the plot's side: stress-mpl-
        # one-bar-open-right)
        # (of a small plot, as far in from both sides: seed 27's 07c3003435f8)
        level = abs((r.x0 - x0) - (x1 - r.x1)) <= _GROUND_OFF_PT and rgb is not None and min(rgb) >= EDGE_WHITE
        if white and not r.thick and bw >= (_WHITE_GROUND_LEVEL if level else _WHITE_GROUND_FRAC) * self.w and \
                abs(r.y0 - y0) <= _GROUND_OFF_PT and r.y1 >= y1 - _GROUND_OFF_PT:
            return True
        # (a white upright right through the plot and on past both its
        # ends: a grid line of a grey panel drawn as a rectangle - pdf-
        # stress seed 20's 1f5850a54ecf; or stroked thickly, from end to end:
        # seed 13's 86b7b2d49a6b, 1080 pt wide, its white grid lines 2 pt)
        if white and bw <= _WHITE_GRID_PT and (
                (r.y0 <= y0 + _GROUND_OFF_PT and r.y1 >= y1 - _GROUND_OFF_PT) if r.thick else (r.y0 < y0 and r.y1 > y1)):
            return True
        # (or a grey one stroked from the plot's foot to its top: b6e2b6c02262,
        # pdf-stress seed 1, ggplot2's dotted grid through rsvg, 0.6 pt wide)
        if r.thick and rgb is not None and is_grey(rgb) and bw <= _WHITE_GRID_PT and not self.lying and \
                abs(r.y0 - y0) <= _BACKGROUND_PT and abs(r.y1 - y1) <= _BACKGROUND_PT:
            return True
        # (one of a row of them at the ticks)
        if p.idx in self.ruled:
            return True
        # (a white sliver, a side of a bar's white outline drawn as a
        # rectangle, among upright ones: pdf-stress seed 13's f6e8d32146cc)
        return bool(self.slivers) and not r.thick and not r.opened and rgb is not None and min(rgb) >= EDGE_WHITE and \
            min(bw, bh) <= WHITE_EDGE_PT and max(bw, bh) >= WHITE_EDGE_LONG * min(bw, bh)

    def _is_axis(self, r: _Rect) -> bool:
        """Is a thin rectangle an axis line, a tick or the plot's side?"""
        x0, y0, x1, _y1 = self.f.rect
        bw, bh, tol = r.x1 - r.x0, r.y1 - r.y0, self.tol
        if r.opened or r.thick:
            return False
        # (the axis line under the bars, black or grey from side to side:
        # Octave's axes with their strokes made outlines, pdf-stress seed
        # 24's 47efcf646dc1)
        if bh <= AXIS_BAR_PT and bw >= _AXIS_SPAN_FRAC * self.w and abs(r.y0 - y0) <= tol and \
                r.path.fill_rgb is not None and is_grey(r.path.fill_rgb):
            return True
        if self.y_line is not None and (
                (bw <= AXIS_BAR_PT and r.x0 - tol <= self.y_line <= r.x1 + tol and
                 not (r.x0 > self.y_line and r.y0 - y0 <= _BESIDE_FOOT_PT and one_of_thin(r.path, bw, r.y0, self.thin))) or
                (self.y_line > x0 + _CORNER_PT and r.x1 <= self.y_line + tol)):
            return True
        if self.x_line is not None and abs(r.y0 - y0) <= tol and r.y1 <= self.x_line + tol:
            return True
        # (ticks crossing the axis line, and the plot's far side, each a
        # thin rectangle: Dev_productivity_commercial_software-005)
        return bw <= AXIS_BAR_PT and (
            (self.x_line is not None and abs(r.y0 - y0) <= tol and bh <= _TICK_BAR_PT and
             abs((r.y0 + r.y1) / 2 - self.x_line) <= _THIN_PLACE_PT) or
            (self.y_line is not None and abs(r.x1 - x1) <= _THIN_PLACE_PT and
             bh >= self.h - 2 * _THIN_PLACE_PT))

    def _is_rule(self, r: _Rect) -> bool:
        """Is a lying stroke a tick, an axis line or a grid line?  (In a
        chart of upright bars a stroke is only ever a segment of a stack.)"""
        bw, bh = r.x1 - r.x0, r.y1 - r.y0
        if r.thick:
            if is_tick(self.f.places, r.y0, r.y1, mid_x(r.box)):
                return True
            # (a stroke no thicker than an axis line across nearly the whole
            # plot is one: LibreOffice's Excel x axis, 0.74 pt, read as a
            # bar to 120 - pdf-stress, excel/libreoffice hbar 787c29bea4c8)
            # (on a page of any size: stress-excel-hbar-ticks's, 1.0 pt on a
            # page 1036 pt wide, was no longer one on a page 2% larger)
            if bw <= max(AXIS_BAR_PT, _AXIS_THIN_FRAC * bh) and bh >= _AXIS_SPAN_FRAC * self.h:
                return True
            # (a thin stroke from the plot's left side to its right is a grid
            # line: ggplot2's white lines at the categories, 1.07 pt, read as
            # bars to the plot's right side - gg-tests, ggplot2 3.4.4's
            # geom-path "lines", paths over a category y axis)
            if bw <= _GRID_STROKE_PT and abs(r.y0 - self.y0) <= self.tol and abs(r.y1 - self.y1) <= self.tol:
                return True
        # (wholly left of the plot and under 1 pt thick: no bar - the
        # strokes of an outlined category name, ggplot2 through SVG,
        # 0.5 pt, read as two ranges at -14 - pdf-stress bundle of
        # 2026-12-15, seed 4, 3dc5ac8fab7e; not the left chart's 5 pt
        # segments, among the rectangles the right chart's ranges are
        # read from: 2609.01527v1-004)
        # (nor a stroke as thin reaching just to the plot's left side: a
        # tick mark of an axis whose ticks is_tick does not know, its
        # names taken from the panels beside it - phd-thesis-048's ticks,
        # 0.53 pt wide, read as bars from -520 to -350)
        return bw < _LEFT_STROKE_PT and (r.y1 < self.y0 - self.tol or (r.thick and r.y1 <= self.y0 + TICK_SAME_PT))

    def gather(self) -> None:
        """Every rectangle put with the bars, the wide or hanging ones, or
        the loose ones."""
        self.slivers = white_sides(self.paths, self.f.rect)
        self.ruled = rect_grid(self.f, self.paths)
        self.thin = thin_bars(self.paths, self.y_line) if self.y_line is not None else {}
        self.row = [] if self.lying or self.cs else even_row(self.paths, self.f.rect, self.bases, self.tol)
        x0, x1, tol = self.x0, self.x1, self.tol
        for r in self._rects():
            bw = r.x1 - r.x0
            # (the box of a category axis ends at the outer categories'
            # centres: a bar's middle must be inside it, not the whole bar)
            if bw <= BAR_MIN_PT or not x0 - tol <= (r.x0 + r.x1) / 2 <= x1 + tol or \
                    self._is_ground(r) or self._is_axis(r) or (self.lying and self._is_rule(r)):
                continue
            # (or wider, up to the whole spacing, centred on a category:
            # 2401.16228v1-004's bars, 34.8 pt of a 35.65 pt spacing)
            # (one category's not quite the plot's width: phd-thesis-048's
            # strip frames fill their one-bar panels)
            centred = bool(self.cs) and bw < self.step * (PLOT_FILL_FRAC if len(self.cs) == 1 else 1.0) and \
                min(abs(c - (r.x0 + r.x1) / 2) for c in self.cs) <= CATEGORY_CENTRED_FRAC * self.step
            # (wider bars are kept aside: each joins the bars if it abuts
            # one - the widest columns of a Marimekko chart or a histogram
            # of unequal bins, mpl-marimekko and mpl-varwidth)
            too_wide = bw > self.widest and not centred and not (r.opened and r.path.hatched)
            if too_wide and (self.cs or self.lying or bw > _WIDE_MAX_FRAC * self.w):
                continue
            if r.y1 <= r.y0:
                if self.lying and not r.opened:
                    self.flat.append(PaintedRect(*r.box, r.path, r.path.fill_rgb))   # (a share of 0 in a floating stack?)
                continue
            if self.lying and not r.opened:
                self.every.append(PaintedRect(*r.box, r.path, bar_paint(r.path, r.thick)))
            self._place(r, too_wide)

    # --- where they stand

    def _row_bars(self, bars: list[Bar]) -> list[Bar]:
        """The bars of a long even row, those too thin to be taken one by
        one and those of no height with the others."""
        have = {round(b.cx, 3) for b in bars}
        return bars + [Bar(shape="bar", cx=mid_x(r.box), cy=r.y1, size=r.x1 - r.x0, filled=True, rgb=r.rgb, idx=r.path.idx, base=r.y0)
                       for r in self.row if round(mid_x(r.box), 3) not in have]

    def _stands(self, r: _Rect) -> tuple[float, float] | None:
        """A rectangle's end and foot when it stands on a base (or hangs
        from one), else None."""
        x0, y0, x1, y1 = self.f.rect
        tol, clip = self.tol, r.path.clip
        # (a bar may rise above the plot box by a quarter of its
        # height: a chart without a frame ends its box at the top
        # grid line, and 3485513-020's tallest bars pass it)
        # (or up to the box it is clipped to, when that box is the
        # plot's own, its sides and foot the plot box's: matplotlib's
        # axes box, its top above the top grid line -
        # 2609.07542v1-011's bars of 137 and 131 on a scale
        # labelled to 100)
        reach = y1 + max(tol, _BAR_MAX_FRAC * self.h)
        if clip and clip[3] > reach and abs(clip[0] - x0) <= _BAR_CLIP_PT and \
                abs(clip[2] - x1) <= _BAR_CLIP_PT and abs(clip[1] - y0) <= _BAR_CLIP_PT:
            reach = clip[3] + tol
        bases = self.bases
        # (from the plot's left side exactly to 0: a bar going left from
        # 0 to the scale's end - pdf-stress seed 21's fa3ad4739db9)
        if self.lying and self.zero is not None and self.y0 + tol < self.zero and abs(r.y1 - self.zero) <= tol and abs(r.y0 - y0) <= tol:
            bases = bases[::-1]
        for base in bases:
            lowest = base == y0
            if abs(r.y1 - base) <= _DOWN_END_PT < abs(r.y0 - base) <= tol and not lowest and r.y0 >= y0 - tol:
                return r.y0, r.y1           # a small one going down from zero
            if abs(r.y0 - base) <= tol and r.y1 <= reach:
                return r.y1, r.y0
            if lowest and r.y0 < y0 - tol and y0 + tol < r.y1 <= reach and \
                    clip and abs(clip[1] - y0) <= max(tol, 1.0):
                # (on a log axis a bar's foot, at 0, lies far below:
                # clipped at the plot's bottom, it stands there -
                # 2305.15675v1-015's histogram reaches y = -13 826; lying,
                # 2503.15021v1-004)
                return r.y1, y0
            if abs(r.y1 - base) <= tol and r.y0 >= y0 - tol and not lowest:
                return r.y0, r.y1           # a bar going down from zero
        return None

    def _place(self, r: _Rect, too_wide: bool) -> None:
        """A rectangle as a bar on its base, as one going down from the
        lowest line, or as a loose one."""
        y0, y1, p, bw = self.y0, self.y1, r.path, r.x1 - r.x0
        # (a thick stroke in a chart of upright bars stands on nothing: w21074-
        # 042's Excel line chart; lying, workload-icse-2023-007's red and
        # green ranges are matplotlib hlines 3.6 pt wide)
        may_stand = self.lying or not r.thick
        stand = self._stands(r) if may_stand else None
        if stand is None:
            if may_stand and not self.lying and abs(r.y1 - y0) <= self.tol and r.y0 >= y0 - _BAR_MAX_FRAC * self.h:
                # going down from the lowest line, which is not 0 (bars of
                # ratios from 1x): kept if as wide as the standing bars
                self.hanging.append(_Hanging((r.x0 + r.x1) / 2, r.y0, bw, p))
            # (a stacked segment may rise past the plot box as a bar
            # may: ESEUR-382's first stack, its top part 2 pt above
            # the tick of 25 where the axis ends; starting inside it -
            # Google-consumer-workloads-data-movement-004's legend
            # swatches stand over its plot)
            elif not r.opened and (self.lying or r.y1 <= y1 + self.tol or
                                   (r.y0 < y1 and r.y1 <= y1 + _BAR_MAX_FRAC * self.h)):
                self.loose.append(PaintedRect(*r.box, p, bar_paint(p, r.thick)))
            return
        end, foot = stand
        key = (round(r.x0, 2), round(r.x1, 2), round(end, 2))
        beside = key in self.seen and self._seen_through(p, key)
        if key in self.seen and not beside:
            self._repaint(r, key)
            return
        if not beside and self._drawn(r, end, foot):
            return
        self.seen.add(key)
        bar: Bar = Bar(shape="bar", cx=(r.x0 + r.x1) / 2, cy=end, size=bw,
                       filled=not r.opened, rgb=bar_paint(p, r.thick or r.opened), idx=p.idx,
                       base=foot)
        if p.hatched:
            bar.hatched = True
        if r.opened:
            bar.outline = True
        if too_wide:
            self.wide.append(bar)
        else:
            self.bars.append(bar)
            self.at_place.setdefault(round(bar.cx), []).append(bar)

    def _near(self, x: float, reach: Pt) -> Iterator[Bar]:
        """The bars found so far with their middle within `reach` of x (and
        some farther)."""
        for k in range(round(x - reach), round(x + reach) + 1):
            yield from self.at_place.get(k, ())

    def _seen_through(self, p: Path, key: tuple[float, float, float]) -> bool:
        """Is a filled bar on just the place of another a second series: both
        see-through, their colours not the same (the user's
        Maj-Petr_PhD-154: three histograms at half opacity, two of them 5
        high in the first bin)?"""
        clear = {q.idx: q for q in self.paths if q.fill and q.style is not None and q.style.alpha < _CLEAR_ALPHA} if self._clear is None else self._clear
        self._clear = clear
        there = [b for b in self._near((key[0] + key[1]) / 2, 1.0) if (round(b.cx - b.size / 2, 2), round(b.cx + b.size / 2, 2), round(b.cy, 2)) == key]
        return p.idx in clear and bool(there) and all(b.idx in clear and b.rgb != p.fill_rgb for b in there)

    def _repaint(self, r: _Rect, key: tuple[float, float, float]) -> None:
        """The fill and outline of one bar; or a bar painted over by one of
        another fill: the later shows (WRL-98-9-012's legend keys drawn
        white, then grey over them) - a plain filled rectangle, not a frame
        drawn as a filled ring round the fill: boxer 3's."""
        p = r.path
        if self.lying or r.opened or r.thick or p.fill_rgb is None or len(p.subpaths) != 1:
            return
        for b in self._near((r.x0 + r.x1) / 2, 1.0):
            if b.filled and (round(b.cx - b.size / 2, 2), round(b.cx + b.size / 2, 2),
                                round(b.cy, 2)) == key and b.rgb != p.fill_rgb:
                b.rgb, b.idx = p.fill_rgb, p.idx

    def _drawn(self, r: _Rect, end: float, foot: float) -> bool:
        """Is the bar there already: a frame drawn as a filled band a
        little bigger than the fill (boxer 3's grey frames, 0.17 pt out from
        the bars' fills - out on its sides too: a bar of another colour as
        wide, a little lower, is another value, 2505.02346v1-006's 0.08
        before 0.19), or a filled bar's outline, a stroke's width out?"""
        cx, bw = (r.x0 + r.x1) / 2, r.x1 - r.x0
        paint = bar_paint(r.path, r.thick or r.opened)
        for b in self._near(cx, 2 * LAYER_PT if not r.opened else self.tol + 0.5 * bw):
            if abs(b.cx - b.size / 2 - r.x0) <= LAYER_PT and abs(b.cx + b.size / 2 - r.x1) <= LAYER_PT and \
                    abs(b.cy - end) <= LAYER_PT and abs(b.foot(foot) - foot) <= LAYER_PT and \
                    not (abs(b.size - bw) <= _LAYER_SAME_PT and abs(b.cx - cx) <= _LAYER_SAME_PT and
                         abs(b.cy - end) > _LAYER_SAME_PT and b.rgb != paint):
                return True
            if r.opened and abs(b.cx - cx) <= self.tol + 0.5 * bw and abs(b.cy - end) <= self.tol + 2.0:
                return True
        return False

    # --- what they make together

    def standing_bars(self) -> list[Bar]:
        """The upright bars of the graph."""
        self.gather()
        graph, loose, cs = self.graph, self.loose, self.cs
        rot = bool(graph.get("rot"))
        flat_bars(self.bars, self.tol)
        self._from_zero()
        self._outlined_only()
        if loose and not cs and not rot:
            afloat = floating_numbered(loose, self.bars + self.wide, graph, self.tol)
            if afloat:
                return afloat
        if not cs:
            uncut_ends(self.bars, self.f.rect)
        abutting_wide_bars(self.bars, self.wide, self.w)
        stacked_bars(self.bars, loose, self.tol, self.seen)
        span_bars(graph, self.bars)
        self._add_hanging()
        self.on_axis = self._on_axis()
        if self.on_axis:
            return []
        bars = self._no_rules(self.bars)
        numbered = [] if cs else numbered_places(bars, graph["x"])
        if cs or numbered or "bar_feet" in (graph["x"].get("made_by") or ""):
            zero_bars(bars, self.paths, self.bases, self.tol, cs or numbered, self.step if cs else least_step(numbered))
            if bars:
                bars = bars + [Bar(shape="bar", cx=c, cy=self.y0, size=bars[0].size, filled=True, rgb=rgb, idx=bars[0].idx,
                                   base=self.y0) for c, rgb in graph["x"].get("zero_bars") or ()]
        if self.row:
            bars = self._row_bars(bars)
        else:
            bars = drop_bands(bars, self.f.rect, self.tol, self.paths)
        if bars and loose:
            bars = drop_dash_feet(bars, loose)
        if bars:
            bars = drop_legend_boxes(bars, self.paths)
        if bars and loose and cs and not rot:
            steps = waterfall_steps(bars, loose, cs, self.step, self.f.rect, self.tol)
            bars += steps
            # (in columns: a standing bar and the segments stacked on it are
            # one - ESEUR-382's top chart, two of 29 floating stacks reaching
            # the plot's foot, each with its segment on top: four "bars")
            if not steps and len({round(b.cx, 1) for b in bars}) < BARS_MIN:
                bars = with_floating_columns(bars, loose, cs, self.step, self.f.rect, self.tol) or bars
        if not bars and not self.log_origin and graph["y"]["map"]["kind"] == "log":
            # (none on the plot's foot: bars of categories from the line of 1,
            # or a histogram's)
            bars = _BarSearch(graph, self.paths, log_origin=True).standing_bars()
            if not cs and sum(1 for a, b in zip(bars, bars[1:]) if abs(b.cx - a.cx - (a.size + b.size) / 2) <= LAYER_PT) < _LOG_BINS_MIN:
                bars = []
        if not bars and loose and cs:
            bars = floating_columns(loose, cs, self.step, self.f.rect, self.tol)
        return bars

    def lying_bars(self) -> list[Bar]:
        """The lying bars of the graph, in their frame: standing on the
        plot's side or on 0, or rows of stacks, spans or ranges."""
        self.gather()
        flat_bars(self.bars, self.tol)
        self._log_side()
        self._outlined_only()
        stacked_bars(self.bars, self.loose, self.tol, self.seen)
        self._no_length()
        self.bars = self._no_rules(self.bars)
        # (taken ones skipped above: the list is cut once, not at every step of
        # a stack thousands of segments long)
        loose = [r for r in self.loose if (round(r.x0, 2), round(r.x1, 2), round(r.y1, 2)) not in self.seen]
        # stacks standing on nothing: then every row is read as a stack, those
        # that touch 0 too (a diverging chart's rows starting or ending there)
        if floating_stacks(loose, [], self.tol):
            return floating_stacks(self.every, self.flat, self.tol, 1)
        # (bars all from the line of 1 on a log axis are no ranges: pdf-
        # stress seed 23's 958ef5b62922)
        one = self.zero
        if one is not None and self.f.values["map"]["kind"] == "log" and self.bars and \
                all(abs(b.foot(self.y0) - one) <= self.tol for b in self.bars) and \
                not any(r.path.fill_rgb == b.rgb for r in loose for b in self.bars[:1]):
            return self.bars
        return time_ranges(self.every, loose, self.y0 - self.tol, self.y1 + self.tol, self.paths) or \
            (signed_ranges(self.every, self.zero, self.tol) if self.zero is not None else []) or \
            drop_dash_feet(self.bars, loose)

    def _from_zero(self) -> None:
        """A bar from the plot's foot up to the line of value 0, among bars
        standing on that line, goes down from 0 to the foot: base R's
        barplot() sets the plot's foot at the lowest negative bar's end
        (negative-bars-zero-5c238b0bc6d9, pdf-stress, -11.14 read as 0); or
        among bars all ending at that line: none is worth 0 (pdf-stress
        seed 21's 56fdf1279ac3, one bar of -32.7)."""
        zero, y0, tol, bars = self.zero, self.y0, self.tol, self.bars
        if zero is None or self.log_origin or zero <= y0 + tol or not bars:
            return
        if any(abs(b.foot(y0) - zero) <= tol and b.cy > zero + tol for b in bars) or \
                all(abs(b.cy - zero) <= tol for b in bars):
            for b in bars:
                if abs(b.foot(y0) - y0) <= tol and abs(b.cy - zero) <= tol and not b.outline:
                    b.cy, b.base = b.foot(), b.cy

    def _log_side(self) -> None:
        """On a log axis, bars from the plot's side, none from the line of
        1 on: one ending at 1 starts at the side too (pdf-stress seed 23's
        821e02c95bb5, "Eel" of 1.0 read as the side's 0.25)."""
        zero, y0, tol = self.zero, self.y0, self.tol
        if zero is None or self.f.values["map"]["kind"] != "log" or zero <= y0 + tol or \
                any(abs(b.foot(y0) - zero) <= tol and b.cy > zero + tol for b in self.bars) or \
                not any(abs(b.foot(y0) - y0) <= tol and b.cy > zero + tol for b in self.bars):
            return
        for b in self.bars:
            if abs(b.foot(y0) - zero) <= tol and abs(b.cy - y0) <= tol:
                b.cy, b.base = zero, y0

    def _no_rules(self, bars: list[Bar]) -> list[Bar]:
        """The bars but for the axis line under them, a thin rectangle from
        side to side of the plot (pdf-stress seed 18's 83e89bb37257, beside
        its one bar; seed 23's 6cb2b2c640d5), and grid lines drawn as thin
        rectangles from the plot's foot to its top, one at each name (seed
        23's d50e91f87859)."""
        if len(bars) < 2:
            return bars
        bars = [b for b in bars if b.size < _ACROSS_FRAC * self.w or b.cy - b.foot(self.y0) > AXIS_BAR_PT] or bars
        wide = max(b.size for b in bars)
        return [b for b in bars if b.size > _GRID_THIN_FRAC * wide or b.size > AXIS_BAR_PT or
                b.foot(self.y0) > self.y0 + self.tol or b.cy < self.y1 - self.tol]

    def _outlined_only(self) -> None:
        """Outlined rectangles are bars when three or more, or as wide as
        the filled ones, three bars or more in all: a second series beside
        them (BayesianModelsCog_ReverseEngMind-445's white "Model" bars
        beside the black "Human" ones, one or two of them taller than
        nothing in each chart).  A box or two: no bars, unless hatched
        (make-test-pdfs.sh's thr-stages.symbols._HATCH_MIN: one outlined
        bar filled with dots)."""
        outlined = [b for b in self.bars if b.outline]
        filled = [b for b in self.bars if not b.outline]
        paired = bool(outlined) and bool(filled) and len(self.bars) >= BARS_MIN and all(
            abs(b.size - median(f.size for f in filled)) <= _OUTLINE_SAME_FRAC * b.size for b in outlined)
        if len(outlined) < BARS_MIN and not paired:
            self.bars = [b for b in self.bars if not b.outline or b.hatched]

    def _add_hanging(self) -> None:
        """The bars going down from the lowest line, as wide as the others."""
        if not self.hanging or len(self.bars) < BARS_MIN:
            return
        wm = median(b.size for b in self.bars)
        for cx, end, bw, p in self.hanging:
            key = (round(cx - bw / 2, 2), round(cx + bw / 2, 2), round(end, 2))
            if abs(bw - wm) <= BAR_WIDTH_SAME * wm and key not in self.seen:
                self.seen.add(key)
                self.bars.append(Bar(shape="bar", cx=cx, cy=end, size=bw,
                                  filled=True, rgb=p.fill_rgb, idx=p.idx))

    def _on_axis(self) -> bool:
        """Are the "bars" a line lying on the baseline, none of them rising
        a point above it: ssrn-305481-031's dashed series at 0, drawn as
        flat filled dashes standing on the x axis (21 "bars" of 0.17) - on a
        category axis five or more: one or two bars of tiny values there
        are bars (s10664-023-10339-2-027's 1e-05 and 0.0043, printed over
        them)?  Or ticks drawn as thin rectangles, all of one height, each
        at a labelled place (s41467-018-04494-0-02-3's 1, 3, 5, 7)?"""
        bars, y0, named = self.bars, self.y0, is_nominal(self.graph["x"])
        if bars and (len(bars) >= _FLAT_LINE_MIN or not named) and \
                all(abs(b.cy - b.foot(y0)) <= _FLAT_BARS_PT for b in bars):
            return True
        xs = [t for (t, _v), _tx in self.graph["x"]["labels"]]
        return len(bars) >= 2 and bool(xs) and not named and all(
            b.size <= AXIS_BAR_PT and b.cy - b.foot(y0) <= _TICK_BAR_PT and
            abs(b.cy - bars[0].cy) <= _FLAT_BARS_PT / 10 and
            min(abs(t - b.cx) for t in xs) <= _THIN_PLACE_PT / 2 for b in bars)

    def _no_length(self) -> None:
        """Lying bars of no length: a rectangle of no width on the base, as
        thick as the bars, in a row holding no bar, is a bar of value 0 in
        each colour drawn there (phd-thesis-048's "0 (0)" rows, grey and
        black)."""
        row = self.step if self.widest > _BAR_MAX_FRAC * self.w else 0.0
        if not self.flat or not (self.bars or row):
            return
        # (a facet panel of one row of 0: as thick as half its row or more -
        # phd-thesis-048's "getLoadAverage", alone beside Misc)
        sizes = [b.size for b in self.bars] or [width(r.box) for r in self.flat if width(r.box) >= _ZERO_ROW_FRAC * row]
        spans = [(b.cx - b.size / 2, b.cx + b.size / 2) for b in self.bars]
        done: set[tuple[float, float, RGB | None]] = set()
        for r in self.flat:
            mid, size = mid_x(r.box), width(r.box)
            key = (round(r.x0, 2), round(r.x1, 2), r.rgb)
            if key in done or not any(abs(r.y0 - base) <= self.tol for base in self.bases) or \
                    any(lo <= mid <= hi for lo, hi in spans) or not any(abs(size - z) <= ZERO_BAR_SAME * z for z in sizes):
                continue
            done.add(key)
            self.bars.append(Bar(shape="bar", cx=mid, cy=r.y0, size=size, filled=True,
                              rgb=r.rgb, idx=r.path.idx, base=r.y0))
