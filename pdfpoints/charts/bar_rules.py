"""Rules of the bar finder (charts.bars) that tell bars from what is drawn
like them - grid lines, ticks, backgrounds, bands, legend boxes, dashes -
and the bars found by comparing them with one another.
"""

from __future__ import annotations

import math
from collections.abc import Sequence

from ..colours import is_coloured
from ..geometry import (
    axis_aligned,
    bbox_of,
    exact_sum,
    height,
    median,
    mid_x,
    path_bbox,
    rect_area,
    rect_of,
    shorter_side,
    steps_between,
    straight_segments,
    vertices,
    width,
)
from ..model import (
    RGB,
    Axis,
    Bar,
    Box,
    GraphOut,
    Path,
    Point,
    Pt,
    Symbol,
    Text,
    is_nominal,
)
from ..scope import once_a_page
from .bar_ranges import COLUMNS_UNEVEN, floating_columns
from .bar_shapes import (
    ABUT_PT,
    BAR_MIN_PT,
    BAR_WIDTH_SAME,
    CATEGORY_CENTRED_FRAC,
    TICK_SAME_PT,
    PaintedRect,
    rect_corners,
)
from .frame import Frame, box_inside_axes, frame_of

BAR_BASE_PT = 0.75         # a bar stands on the baseline: within 0.75 pt
PLOT_FILL_FRAC = 0.98  # a rectangle over 98% of the plot both ways is its background (pdf-stress seed 14, 37f63b4fab11: 1.0 both ways)
BARS_MIN = 3               # 3 bars or more (outlined, hanging)
LAYER_PT = 0.3             # a second layer of a bar (a frame): every side within 0.3 pt
_STEP_BARS_MIN = 3     # 2020.01.30.927558.full-048: a flat bar drawn one step of its program's grid high, three other bars or more (7)
_STEP_OFF = 0.1        # each a whole number of such steps, to a tenth of one (0.01)
BAR_FOOT_FRAC = 0.1  # an x axis line above the plot box's foot: within 10% of its height
AXIS_BAR_PT = 1.1    # a filled strip on the y axis line, up to 1.1 pt wide, is that line (1.0 is the usual width: stress-octave-dotted-grid)
_RULED_WIDE_PT = 1.5   # pdf-stress seed 13, f92e67dacd10: grid lines as rectangles up to 1.5 pt wide (1.0)
_RECT_SEGS = 5         # a rectangle's segments, five at most
_RULED_MIN = 3         # three or more (7), of one size within 0.05 pt
_RULED_AT_PT = 0.3     # each at a tick of a number scale within 0.3 pt (0.0)
_RULED_TALL = 0.9      # 0.9 of the plot's height or more (0.975: the plot box reaches to the outer ticks' ends)
_CUT_IN_PT = 0.5         # a cut over 0.5 pt from the bar's sides and the next cut
_LONE_CENTRED_FRAC = 0.01  # mpltest-bar-single: the one bar's middle on the plot's within 1% of its width (0)
_LONE_ZERO_FRAC = 0.005    # and its foot at the value 0, within 0.5% of the plot's height (0)
_LONE_WHITE = 0.85         # its background white or light grey
_LONE_LINE_PT = 2.0        # grid lines are 2 pt thick or less
_FLOAT_NUMBERED_FRAC = 0.12  # mpltest-bar-offset: floating bars on a number scale 12% of the plot wide or more (26%; a marker is 10% at most)
EDGE_WHITE = 0.99       # white: every channel 0.99 or more
WHITE_EDGE_PT = 0.3     # a white outline's side 0.3 pt thick or less (f6e8d32146cc: 0.12)
WHITE_EDGE_LONG = 5.0   # and five times as long or more (56)
_BESIDE_MIN = 6          # pdf-stress seed 18, 9d9240aa72c0: thin bars of one paint, width and foot, one beside the y axis: six others or more (24)
_APART_ROWS_MIN = 3      # rows off the ticks: three or more
_APART_FOOT_PT = 0.1     # standing on one upright within 0.1 pt (0.0)
_FLOAT_WITH_STANDING = 3  # floating columns with standing bars among them: three columns or more
_FLOAT_LEAST = 2          # two of them floating at least (650cc9906531, pdf-stress)
ZERO_BAR_SAME = 0.1    # a bar of no length: as thick as a bar within 10% (phd-thesis-048)
_ZERO_FLAT_PT = 1e-3  # a bar of no height: level within 0.001 pt (s10664-022-10192-9-032)
_ZERO_LINE_POINTS = 3  # drawn there and back: 3 vertices at most (s10664-022-10192-9-032)
_ZERO_BOX_POINTS = 5   # or, outlined, a rectangle of no height: 5 vertices at most (2309.13638-013)
_ZERO_CENTRED_FRAC = 0.02  # at the middle of its category within 2% of their step (5a32a4b5d307: 0.0)
_NUMBERED_WIDE = 0.95      # bars named by numbers: under 95% of the ticks' step wide (1ff2625ff381: 0.8)
_GROUP_MIN = 2             # a group: bars of two colours or more (83d1cb84005b: 2)
_ZERO_EDGE_WHITE = 0.97  # its outline not white: some channel under 0.97 (2403.16218v4-016)
_END_TICK_PT = 6.0    # and one no longer than 6 pt, within as much of an end of an axis (its line run on by the other's tick) without ticks of its own (stress-reportlab-one-hbar: 5)
_BAND_LIGHT = 0.6  # a band of one light colour (channels 0.6 or more) is no bar
_NEAR_GAP_FRAC = 0.25   # or stand near one of their colour: within a quarter of its width
_ROW_SAME_FRAC = 0.02   # wide bars in a row: widths and gaps alike within 2% of the step (mpl-tests, test_data_kwarg[bar])
ROW_WIDE_MAX = 0.5     # each under half the plot wide (matplotlib's three bars 0.8 wide: 27% of the plot)
_KEY_MIDDLE_FRAC = 0.02  # a key's sample across its middle, within 2% of its sides (c712461705c7: 0.0)
_LEGEND_SAMPLES = 2  # a legend box holds two line samples or more (paper2-011)
_DASH_FOOT_PT = 0.1   # a dashed line's dashes in one column: sides within 0.1 pt (Memory_systems_cacheDRAMdisk-788)
_DASH_FOOT_MIN = 3    # three dashes or more above it, each over a gap
_DASH_FOOT_W_PT = 1.5  # a dash foot 1.5 pt wide or less (Memory_systems_cacheDRAMdisk-788: 0.3; stress-octave-dotted-grid: 1.0)
_FRAME_TOP_FRAC = 0.05   # a frame's top within 5% of the plot's height of its box's (pdf-stress seed 20, 21eaf61e918a: 1.4%)
_FRAME_TOP_SPAN = 0.8    # and running over 80% of its width (98%)
_DARK_SUM = 1.5          # a dark frame: its colour's channels sum under 1.5
_INNER_FRAME_AREA = 3    # an inner frame is under a third of the plot
_INNER_FRAME_MIN_PT = 5  # and 5 pt or more across
_INNER_FRAME_PT = 0.5    # inside the plot box within 0.5 pt


def rect_grid(f: Frame, paths: list[Path]) -> set[int]:
    """The paths (their numbers) of upright grid lines written as thin
    rectangles: three or more of one colour and size, as tall as the plot,
    each at a tick of its x scale of numbers (Octave's through pdftocairo:
    f92e67dacd10, read as bars to the top); and of the ticks of the value
    scale repeated at the plot's far side, thin strips one over another
    (Octave's: 47efcf646dc1)."""
    at = [] if is_nominal(f.places) else f.places["tick_pos"]
    x0, y0, x1, y1 = f.rect
    tall = _RULED_TALL * (y1 - y0)
    rows: dict[tuple[RGB | None, float, float], dict[int, float]] = {}
    for p in paths if at else ():
        if p.fill and not p.stroke and len(p.subpaths) == 1 and len(p.subpaths[0].segs) <= _RECT_SEGS:
            b = path_bbox(p)
            if b[2] - b[0] <= _RULED_WIDE_PT and b[3] - b[1] >= tall and x0 <= b[0] and b[2] <= x1 and y0 - 1.0 <= b[1] and b[3] <= y1 + 1.0:
                rows.setdefault((p.fill_rgb, round(b[1], 1), round(b[3], 1)), {})[p.idx] = (b[0] + b[2]) / 2
    return {i for row in rows.values() if len(row) >= _RULED_MIN and
            all(min(abs(c - t) for t in at) <= _RULED_AT_PT for c in row.values()) for i in row} | _far_ticks(f, paths)


def _far_ticks(f: Frame, paths: list[Path]) -> set[int]:
    """The thin strips at the ticks of the value scale that end at the
    plot's far side, three or more of one colour and one width, no longer
    than the scale's own (not discrate-023's top row of cells)."""
    at, x1 = [] if is_nominal(f.values) else f.values["tick_pos"], f.rect[2]
    rows: dict[tuple[RGB | None, float, float], dict[int, float]] = {}
    for p in paths if at else ():
        if p.fill and not p.stroke and len(p.subpaths) == 1 and len(p.subpaths[0].segs) <= _RECT_SEGS:
            b = path_bbox(p)
            if b[3] - b[1] <= AXIS_BAR_PT and abs(b[2] - x1) <= _RULED_AT_PT and \
                    b[2] - b[0] <= f.values["tick_len"] + 1.0 and \
                    min(abs((b[1] + b[3]) / 2 - t) for t in at) <= _RULED_AT_PT:
                rows.setdefault((p.fill_rgb, round(b[0], 1), round(b[2], 1)), {})[p.idx] = b[1]
    return {i for row in rows.values() if len({round(y, 1) for y in row.values()}) >= _RULED_MIN for i in row}


def white_sides(paths: list[Path], rect: Box) -> list[Box]:
    """The upright white slivers in the plot, sides of white outlines drawn
    as rectangles."""
    x0, y0, x1, y1 = rect
    return [b for p in paths if p.fill and p.fill_rgb is not None and min(p.fill_rgb) >= EDGE_WHITE and len(p.subpaths) == 1
            for b in (path_bbox(p),) if b[2] - b[0] <= WHITE_EDGE_PT and b[3] - b[1] >= WHITE_EDGE_LONG * (b[2] - b[0]) and
            x0 < (b[0] + b[2]) / 2 < x1 and y0 < (b[1] + b[3]) / 2 < y1]


def white_cuts(bar: Box, sides: list[Box]) -> list[float]:
    """Where white slivers as high as a bar cut it: bars as high as each
    other side by side, their fills joined into one on the way (Ghostscript:
    pdf-stress seed 13's f6e8d32146cc, two bins of 13)."""
    out: list[float] = []
    for b in sorted(sides):
        c = (b[0] + b[2]) / 2
        if bar[0] + _CUT_IN_PT < c < bar[2] - _CUT_IN_PT and abs(b[1] - bar[1]) <= WHITE_EDGE_PT and abs(b[3] - bar[3]) <= WHITE_EDGE_PT and \
                (not out or c - out[-1] > _CUT_IN_PT):
            out.append(c)
    return out


def thin_bars(paths: list[Path], y_line: float) -> dict[tuple[RGB | None, float, float], int]:
    """The page's thin filled rectangles right of the y axis line, counted
    by (paint, width, foot)."""
    out: dict[tuple[RGB | None, float, float], int] = {}
    for p in paths:
        r = rect_corners(p.subpaths[0]) if p.fill and len(p.subpaths) == 1 else None
        if r is None:
            continue
        x0, y0, x1, _y1 = bbox_of(r)
        if x0 > y_line and x1 - x0 <= AXIS_BAR_PT:
            key = (p.fill_rgb, round(x1 - x0, 1), round(y0, 1))
            out[key] = out.get(key, 0) + 1
    return out


def one_of_thin(p: Path, bw: float, by0: float, thin: dict[tuple[RGB | None, float, float], int]) -> bool:
    """Is a thin rectangle beside the y axis line, not on it, one of a row
    of thin bars, no axis line drawn as a rectangle (pdf-stress seed 18's
    9d9240aa72c0: 50 bars 0.7 pt wide, the first 0.5 pt from the axis)?"""
    return thin.get((p.fill_rgb, round(bw, 1), round(by0, 1)), 0) > _BESIDE_MIN


_ROW_MIN = 20         # libprobe-ease-25-009: a row of bars of one paint and width at even steps: twenty or more (24)
_ROW_EVEN = 0.02      # their steps alike within 2% (0.006)
_ROW_FILL = (0.5, 0.95)  # each half to 95% of its step wide (0.8: bins side by side are a histogram's, empty ones no data)
_ROW_FOOT_PT = 0.05   # on one foot within 0.05 pt (0.0)


@once_a_page
def _painted_feet(paths: list[Path]) -> dict[RGB, list[tuple[Box, Path]]]:
    """The filled rectangles of a page by paint, those of no height too."""
    out: dict[RGB, list[tuple[Box, Path]]] = {}
    for p in paths:
        if p.fill and p.fill_rgb is not None:
            for sp in p.subpaths:
                if not sp.segs.has_curves() and len(sp.segs) <= _ZERO_BOX_POINTS and width(b := bbox_of(vertices(sp))) > 0:
                    out.setdefault(p.fill_rgb, []).append((b, p))
    return out


def _even_part(row: list[tuple[Box, Path]]) -> list[tuple[Box, Path]]:
    """The longest part of a row, from the left, whose steps are all alike
    (the same PDF: the left axis's tick at its foot is as wide as the bars
    of VORBIS, 4.7 pt before the first, their step 1.0)."""
    best: list[tuple[Box, Path]] = []
    part = row[:1]
    for bp in row[1:]:
        step = mid_x(bp[0]) - mid_x(part[-1][0])
        if len(part) > 1 and abs(step - (first := mid_x(part[1][0]) - mid_x(part[0][0]))) > _ROW_EVEN * first:
            best, part = max(best, part, key=len), part[-1:]
        part.append(bp)
    return max(best, part, key=len)


def even_row(paths: list[Path], rect: Box, bases: Sequence[float], tol: Pt) -> list[PaintedRect]:
    """The rectangles of a long row of bars on a base of the plot: one
    paint and width at even steps, however thin, those of no height too
    (the user's libprobe-ease-25-009: 24 to 5142 bars a panel, one for each
    function of a library, 0.01 to 3 pt wide, a value of 0 drawn flat)."""
    for rgb, drawn in _painted_feet(paths).items():
        if len(drawn) < _ROW_MIN:
            continue
        inside = [(b, p) for b, p in drawn if rect[0] - tol <= mid_x(b) <= rect[2] + tol]
        for base in bases:
            row = [(b, p) for b, p in inside if abs(b[1] - base) <= _ROW_FOOT_PT]
            if len(row) < _ROW_MIN:
                continue
            wide = median(width(b) for b, _ in row)
            row = _even_part(sorted((bp for bp in row if abs(width(bp[0]) - wide) <= _ROW_EVEN * wide), key=lambda bp: bp[0][0]))
            if len(row) < _ROW_MIN or not _ROW_FILL[0] <= wide / (mid_x(row[1][0]) - mid_x(row[0][0])) <= _ROW_FILL[1]:
                continue
            tall = [height(b) for b, _ in row]
            if max(tall) - min(tall) > tol:
                return [PaintedRect(*b, p, rgb) for b, p in row]
    return []


def flat_bars(bars: list[Bar], tol: Pt) -> None:
    """A bar going down from zero by one step of the grid its program
    rounds to is a bar of 0, its value at its top: every other bar's
    height is a whole number of such steps (2020.01.30.927558.full-048's
    best model, 0.1 pt high among bars of 18 and 45: MATLAB)."""
    heights = [abs(b.cy - b.foot()) for b in bars if b.base is not None]
    for b in bars:
        step = b.foot() - b.cy if b.base is not None else 0.0
        if 0 < step <= tol:
            others = [h / step for h in heights if h > (1 + _STEP_OFF) * step]
            if len(others) >= _STEP_BARS_MIN and all(abs(q - round(q)) <= _STEP_OFF for q in others):
                b.cy, b.base = b.foot(), b.cy


_CUT_MIN = 4           # pellegrin2021-042: four bars or more of one width at even steps (30), then one cut
_CUT_SAME = 0.02       # widths and steps alike within 2% (0.004)
_CUT_GAP = 0.95        # with gaps between them: each under 95% of its step wide (0.8)
_CUT_SIDE_PT = 0.3     # the cut bar ends on the plot's side within 0.3 pt (0.02)


def uncut_ends(bars: list[Bar], rect: Box) -> None:
    """The last (or first) of a row of bars at even steps, cut off by the
    side of the plot: its middle is where the whole bar's would be (the
    user's pellegrin2021-042, gnuplot: the bar of 30 at the end of an axis
    to 30, half of it drawn, read as 29.6)."""
    row = sorted(bars, key=lambda b: b.cx)
    for sign, side in ((1, rect[2]), (-1, rect[0])):
        whole, cut = (row[:-1], row[-1:]) if sign > 0 else (row[1:], row[:1])
        if len(whole) < _CUT_MIN:
            return
        wide = median(b.size for b in whole)
        step = min(b.cx - a.cx for a, b in zip(whole, whole[1:]))
        last = cut[0]
        near = last.cx - sign * last.size / 2
        beside = whole[-1] if sign > 0 else whole[0]
        steps = abs(near + sign * wide / 2 - beside.cx) / step if step > 0 else 0.0
        if last.size < (1 - _CUT_SAME) * wide and all(abs(b.size - wide) <= _CUT_SAME * wide for b in whole) and wide < _CUT_GAP * step and \
                abs(last.cx + sign * last.size / 2 - side) <= _CUT_SIDE_PT and steps >= 1 - _CUT_SAME and abs(steps - round(steps)) <= _CUT_SAME:
            last.cx, last.size = near + sign * wide / 2, wide


_PRINTED_END_EMS = 1.5   # a value printed at a bar's end starts within 1.5 of its size of it (2017-sqj-024: 0.7)
_PRINTED_OFF_FRAC = 0.25  # and stands on its middle within a quarter of the bar's width (0.03)


def printed_zeros(g: GraphOut, found: Sequence[Symbol], texts: Sequence[Text]) -> list[Bar]:
    """The bars of value 0 not drawn at all, a "0" printed where each would
    end: in groups of bars, each colour at its own place in them, their
    values printed at their ends (the user's 2017-sqj-024: "0" under the 4
    of "Rarely followed")."""
    bars = [b for b in found if isinstance(b, Bar)]
    f = frame_of(g, bool(bars and bars[0].horizontal))
    places = f.ticks()
    if len(places) < _GROUP_MIN or not bars or any(bool(b.horizontal) != f.lying for b in bars):
        return []

    def end(b: Bar) -> tuple[float, float]:
        """(its place, the value end)"""
        return f.point((b.cx, b.cy))
    slots: dict[RGB | None, float] = {}
    held: set[tuple[float, RGB | None]] = set()
    for b in bars:
        at = min(places, key=lambda c: abs(end(b)[0] - c))
        off = end(b)[0] - at
        if abs(slots.setdefault(b.rgb, off) - off) > _PRINTED_OFF_FRAC * b.size:
            return []
        held.add((at, b.rgb))
    offs = sorted(slots.values())
    if len(slots) < _GROUP_MIN or any(v - u <= _PRINTED_OFF_FRAC * bars[0].size for u, v in zip(offs, offs[1:])):
        return []
    numbers = [(f.box(t.bbox), t) for t in texts if t.value is not None and not t.rotated]

    def printed(at: float, top: float, size: float) -> list[Text]:
        return [t for b, t in numbers if abs(mid_x(b) - at) <= _PRINTED_OFF_FRAC * size and 0 <= b[1] - top <= _PRINTED_END_EMS * t.size]
    if not all(printed(*end(b), b.size) for b in bars):
        return []
    out = []
    for rgb, off in slots.items():
        like = next(b for b in bars if b.rgb == rgb)
        base = f.rect[1] if like.base is None else like.base
        for c in places:
            if (c, rgb) not in held and any(t.value == 0 for t in printed(c + off, base, like.size)):
                b = like.copy()
                b.cx, b.cy = f.point((c + off, base))
                out.append(b)
    return out


def least_step(places: Sequence[float]) -> float:
    """The smallest step between places in order."""
    return min(steps_between(places), default=0.0)


def numbered_places(bars: list[Bar], axis: Axis) -> list[float]:
    """The ticks of a number scale whose numbers name the bars: one at the
    middle of each bar, the bars apart (pdf-stress seed 25's 1ff2625ff381:
    "2013" to "2019", two of value 0; a histogram's bins touch).  Else
    nothing."""
    ticks = sorted(axis["tick_pos"])
    step = least_step(ticks)
    if len(bars) < BARS_MIN or not all(b.size < _NUMBERED_WIDE * step and any(abs(b.cx - t) <= _ZERO_CENTRED_FRAC * step for t in ticks) for b in bars):
        return []
    return ticks


def zero_bars(bars: list[Bar], paths: list[Path], bases: list[float], tol: Pt, places: Sequence[float] = (), step: float = 0.0) -> None:
    """Bars of value 0 standing among bars on a category axis: a filled
    level line drawn there and back (two or three vertices, no rectangle)
    on a baseline, as wide as the bars (within ZERO_BAR_SAME), where no
    bar stands.  R draws geom_col's zeros so: s10664-022-10192-9-032's
    bars printed "0" in MU's and TI's panels.  A rectangle of no height
    filled and outlined is one too: its outline draws a line on the
    baseline (2309.13638-013, ggplot2's geom_col with a black outline).
    (Rectangles of no height not outlined - matplotlib's empty bins,
    2403.16218v4-016's bar not drawn, one of a group - are left as they
    were; but one at the middle of a category (`places`, a `step` apart),
    where every bar stands at the middle of its own, is that category's:
    pdf-stress seed 23's 5a32a4b5d307; so is one of a group, without an
    outline, where the bars of its colour stand in the others: seed 25's
    83d1cb84005b.)  With fewer
    than three bars (a facet panel of one or two) a zero bar must also be
    filled in a bar's colour (2309.13638-013).  Appended to bars."""
    if not bars:
        return
    few = len(bars) < BARS_MIN
    colours = {b.rgb for b in bars}
    wm = median(b.size for b in bars)
    spans = [(b.cx - b.size / 2, b.cx + b.size / 2) for b in bars]
    done: set[tuple[float, float]] = set()

    def centred(x: float) -> bool:
        return any(abs(x - c) <= _ZERO_CENTRED_FRAC * step for c in places)
    alone = all(centred(b.cx) for b in bars)

    def slot(x: float) -> float:
        """How far x is off the middle of its category."""
        return min((x - c for c in places), key=abs)
    slots: dict[RGB | None, float] = {}
    if places and not alone:
        slots = {b.rgb: slot(b.cx) for b in bars}
        if len(slots) < _GROUP_MIN or any(abs(slot(b.cx) - slots[b.rgb]) > _ZERO_CENTRED_FRAC * step for b in bars):
            slots = {}                           # (no groups, each colour at its own place in them)

    def grouped(p: Path, x: float) -> bool:
        return p.fill_rgb in slots and not p.stroke and abs(slot(x) - slots[p.fill_rgb]) <= _ZERO_CENTRED_FRAC * step
    # (the boxes of no height outlined, not in white: by the filled path
    # itself or by a stroke of the same box drawn after it - 2309.13638-013;
    # seaborn's white bar edges draw no zero: 2403.16218v4-016)
    outlined: set[tuple[float, ...]] = set()
    for p in paths:
        if p.stroke and (rgb := p.stroke_rgb) is not None and min(rgb) < _ZERO_EDGE_WHITE:
            for sp in p.subpaths:
                if sp.segs and not sp.segs.has_curves() and len(pts := vertices(sp)) <= _ZERO_BOX_POINTS:
                    b = bbox_of(pts)
                    if b[3] - b[1] <= _ZERO_FLAT_PT:
                        outlined.add(tuple(round(v, 2) for v in b))
    for p in paths:
        if not p.fill or (few and p.fill_rgb not in colours):
            continue
        for sp in p.subpaths:
            if not sp.segs or sp.segs.has_curves():
                continue
            pts = vertices(sp)
            if len(pts) > _ZERO_BOX_POINTS or (len(pts) > _ZERO_LINE_POINTS and
                                               tuple(round(v, 2) for v in bbox_of(pts)) not in outlined and
                                               not (alone and centred(mid_x(bbox_of(pts)))) and not grouped(p, mid_x(bbox_of(pts)))):
                continue                         # (a rectangle of no height, not outlined: four corners)
            fx0, fy0, fx1, fy1 = bbox_of(pts)
            fw = fx1 - fx0
            if fy1 - fy0 > _ZERO_FLAT_PT or abs(fw - wm) > ZERO_BAR_SAME * wm or \
                    not any(abs(fy0 - base) <= tol for base in bases):
                continue
            if any(min(fx1, b1) - max(fx0, b0) > 0.5 * fw for b0, b1 in spans):
                continue                         # (a bar's own foot)
            key = (round(fx0, 2), round(fx1, 2))
            if key in done:
                continue
            done.add(key)
            bars.append(Bar(shape="bar", cx=(fx0 + fx1) / 2, cy=fy0, size=fw, filled=True,
                         rgb=p.fill_rgb, idx=p.idx, base=fy0))


_PARTING_MIN = 3       # slanted-hbar-excel-libreoffice-638a: three categories or more (7)
_PARTING_PT = 1.0      # a tick parting them touches their axis line within 1 pt (0.0)
_PARTING_LEN = 0.2     # and is a fifth of their step long or less (0.12)
_PARTING_OFF = 0.02    # midway within 2% of the step (0.0004)


def is_tick(places: Axis, y0: float, y1: float, x: float) -> bool:
    """Is a stroke from y0 to y1 at x one of the tick marks of the axis the
    bars stand along: as long as they are, at one of them, touching the axis
    line?  ggplot2's ticks of a category axis, stroked 0.78 pt wide, were
    read as seven bars beside the lying ones (hbar-ticks-as-bars-
    82d907f64160, pdf-stress)."""
    L = places["tick_len"]
    # (or a short one midway between two categories, parting them: slanted-
    # hbar-excel-libreoffice-638a, pdf-stress, Excel's ticks as thick as
    # 1.5 pt on the line of 0)
    at = sorted(places["tick_pos"])
    if len(at) >= _PARTING_MIN and min(abs(y0 - places["pos"]), abs(y1 - places["pos"])) <= _PARTING_PT:
        step = (at[-1] - at[0]) / (len(at) - 1)
        off = (x - at[0]) / step if step > 0 else 0.0
        if y1 - y0 <= _PARTING_LEN * step and abs(off - math.floor(off) - 0.5) <= _PARTING_OFF:
            return True
    # (or a short one at an end of the axis line, on its outer side: the
    # bounds of a lone category - reportlab's chart of one lying bar)
    if places.get("label_ticks") and y1 - y0 <= _END_TICK_PT and abs(y1 - places["pos"]) <= TICK_SAME_PT and \
            min(abs(x - places["lo"]), abs(x - places["hi"])) <= _END_TICK_PT:
        return True
    return L > 0 and abs((y1 - y0) - L) <= TICK_SAME_PT and \
        any(abs(t - x) <= TICK_SAME_PT for t in places["tick_pos"]) and \
        min(abs(y0 - places["pos"]), abs(y1 - places["pos"])) <= TICK_SAME_PT


_TICK_START_PT = 0.05   # Teaching-disciplined-softdev-012: the y axis's inward ticks start at the first bar's side, within 0.05 pt (0.001)


def drop_legend_boxes(bars: list[Bar], paths: list[Path]) -> list[Bar]:
    """Bars holding two level strokes or more of different colours wholly
    inside them, each a
    straight level line (in one piece or several) shorter than the bar is
    wide, are legend boxes whose
    line samples they hold: paper2-011's white rounded legend box (eight
    samples r=1 ... r -> inf) stood on the plot's foot as a bar, and the
    eight curves were never read."""
    lines = []
    for p in paths:
        if not p.stroke or p.fill:
            continue
        for sp in p.subpaths:
            # (a sample may be drawn in pieces along its line: paper2-011's, three points)
            if sp.segs and not sp.segs.has_curves():
                q = [sp.start] + [g[-1] for g in sp.segs]
                xs = [v[0] for v in q]
                if max(v[1] for v in q) - min(v[1] for v in q) <= 0.01 and max(xs) > min(xs):
                    lines.append((min(xs), max(xs), q[0][1], p.stroke_rgb))

    def holds_samples(b: Bar) -> bool:
        x0, x1 = b.cx - b.size / 2, b.cx + b.size / 2
        lo, hi = sorted((b.foot(b.cy), b.cy))
        inside = [rgb for u, v, y, rgb in lines if x0 + _TICK_START_PT < u and v < x1 and lo < y < hi and v - u < x1 - x0]
        return len(inside) >= _LEGEND_SAMPLES and len(set(inside)) >= _LEGEND_SAMPLES
    # (or the ground of a key each, one over another, a line sample across
    # the middle of each: ggplot2's white keys, pdf-stress seed 23's
    # c712461705c7)
    grounds: dict[tuple[float, float], list[Bar]] = {}
    for b in bars:
        x0, x1 = b.cx - b.size / 2, b.cx + b.size / 2
        lo, hi = sorted((b.foot(b.cy), b.cy))
        if any(x0 < u and v < x1 and abs(y - (lo + hi) / 2) <= _KEY_MIDDLE_FRAC * (hi - lo) and
               abs(x0 + x1 - u - v) <= 2 * _KEY_MIDDLE_FRAC * (x1 - x0) for u, v, y, _rgb in lines):
            grounds.setdefault((round(b.cx, 1), round(hi - lo, 1)), []).append(b)
    keys = {id(b) for same in grounds.values() if len(same) >= _LEGEND_SAMPLES and len({b.rgb for b in same}) == 1 for b in same}
    return [b for b in bars if id(b) not in keys and not holds_samples(b)]


def drop_dash_feet(bars: list[Bar], loose: list[PaintedRect]) -> list[Bar]:
    """A bar 1.5 pt wide or less with three rectangles or more of its width
    over it in its column, each above a gap over the one below (stacked
    segments abut), is the first dash of an
    upright dashed line (Memory_systems_cacheDRAMdisk-788's "Average =
    18.46", 0.3 pt dashes, the lowest on the baseline): no bar."""
    def foot(b: Bar) -> bool:
        if b.size > _DASH_FOOT_W_PT:
            return False
        x0, x1 = b.cx - b.size / 2, b.cx + b.size / 2
        col = sorted((r for r in loose if abs(r[0] - x0) <= _DASH_FOOT_PT and abs(r[2] - x1) <= _DASH_FOOT_PT and
                      r[1] >= b.cy), key=lambda r: r[1])
        # (dashes apart, each over a gap: stacked segments abut)
        ends = [b.cy] + [r[3] for r in col]
        return len(col) >= _DASH_FOOT_MIN and all(r[1] - e > _DASH_FOOT_PT for r, e in zip(col, ends))
    return [b for b in bars if not foot(b)]


def with_floating_columns(bars: list[Bar], loose: list[PaintedRect], cs: list[float], step: float,
                           rect: Box, tol: Pt) -> list[Bar]:
    """Floating columns with a bar or two among them that stand on the
    baseline: EarlyComputerIndustry-067's rental ranges, GE's range
    starting at 0 and the other systems' above it.  The floating columns
    (floating_columns: three or more) must outnumber the standing bars,
    which must be as wide as them (within BAR_WIDTH_SAME), each on a
    category none of them takes.  The standing bars join them as ranges
    from the baseline (floor_y), so every segment is written "min,max";
    in drawing order.  Else nothing."""
    # (three columns or more with the standing ones: matplotlib's three
    # ranges, the lowest starting at 0.63 on a scale from 0, read as
    # standing - pdf-stress bundle of 2026-12-15, seed 4, 650cc9906531)
    floating = floating_columns(loose, cs, step, rect, tol, least=max(_FLOAT_LEAST, _FLOAT_WITH_STANDING - len(bars)), standing=bars)
    # (a segment stacked on a standing bar is the standing bar's, not a
    # floating column's - ESEUR-382)
    stacked = {(round(b.cx, 1), round(b.foot(), 1)) for b in bars if b.base is not None}
    floating = [f for f in floating if (round(f.cx, 1), round(f.foot(), 1)) not in stacked]
    if len({round(f.cx, 1) for f in floating}) <= len({round(b.cx, 1) for b in bars}):
        return []
    wd = median(f.size for f in floating)

    def category(x: float) -> int:
        return min(range(len(cs)), key=lambda k: abs(cs[k] - x))

    taken = {category(f.cx) for f in floating}
    if any(abs(b.size - wd) > BAR_WIDTH_SAME * wd or category(b.cx) in taken for b in bars):
        return []
    standing: list[Bar] = [b.replace(floor_y=b.foot(rect[1])) for b in bars]
    return sorted(floating + standing, key=lambda s: s.idx)


def abutting_wide_bars(bars: list[Bar], wide: list[Bar], plot_w: float) -> None:
    """A bar over a quarter of the plot wide (under 90%) is a bar when it
    abuts another (its edge on the other's within 0.75 pt) and overlaps
    none: the widest columns of a Marimekko chart (mpl-marimekko: North,
    40% of the market) or a histogram of unequal bins (mpl-varwidth's
    30-50).  A plot's background box overlaps the bars.  Adds to `bars`."""
    def edges(b: Bar) -> Point:
        return b.cx - b.size / 2, b.cx + b.size / 2
    if not bars and len(wide) >= 2:
        # (no narrower bar: wide bars of one colour edge to edge, none
        # over another, are a histogram of few bins - pgfplots' three
        # bins, each 28% of the plot: pdf-stress bundle of 2026-12-15,
        # seed 3, 80a6c49b7f2f)
        row = sorted(wide, key=lambda b: b.cx)
        if len({b.rgb for b in row}) == 1 and all(
                abs(edges(a)[1] - edges(b)[0]) <= ABUT_PT for a, b in zip(row, row[1:])):
            bars.extend(row)
            wide.clear()
            return
        # (or wide bars of one colour, one width, evenly spaced with gaps
        # between them, their tops not all level: a bar chart of two or
        # three values at matplotlib's width 0.8 - 27% of the plot each
        # for three, mpl-tests' test_data_kwarg[bar], 4, 5, 6 unread; a
        # row of background bands spans the plot's height alike)
        step = row[1].cx - row[0].cx if len(row) >= 2 else 0.0
        if step > 0 and len({b.rgb for b in row}) == 1 and \
                all(abs(b.size - row[0].size) <= _ROW_SAME_FRAC * step for b in row) and \
                all(abs((b.cx - a.cx) - step) <= _ROW_SAME_FRAC * step for a, b in zip(row, row[1:])) and \
                row[0].size < step - ABUT_PT and \
                max(b.cy for b in row) - min(b.cy for b in row) > ABUT_PT and \
                all(b.size < ROW_WIDE_MAX * plot_w for b in row):
            bars.extend(row)
            wide.clear()
            return
    changed = True
    while wide and changed:
        changed = False
        for wb in list(wide):
            lo, hi = edges(wb)
            if any(min(hi, e[1]) - max(lo, e[0]) > ABUT_PT for e in map(edges, bars)):
                wide.remove(wb)            # (overlapping a bar: a background)
                continue
            # (or stands near one of its colour: a histogram of unequal
            # bins with gaps between its bars - make-test-pdfs.sh's
            # thr-charts.bar_shapes.ABUT_PT, bars 0.8 pt apart; a background
            # band is seldom the colour of the bars)
            if any(abs(lo - e[1]) <= ABUT_PT or abs(hi - e[0]) <= ABUT_PT for e in map(edges, bars)) or \
                    any(b.rgb == wb.rgb and
                        0 <= max(lo - edges(b)[1], edges(b)[0] - hi) <= _NEAR_GAP_FRAC * b.size for b in bars):
                bars.append(wb)
                wide.remove(wb)
                changed = True


def drop_bands(bars: list[Bar], rect: Box, tol: Pt, paths: list[Path]) -> list[Bar]:
    """Bars that all run the full height of the plot box in one light
    colour are bands shading periods of the x axis (2204.07073-010: grey
    bands behind the years of some editions), not data: a bar chart's bars
    differ in height.  A colour painted translucent is light too
    (1209.1411v2-012's "Scaling Regime" band, turquoise at low opacity:
    read as the panel's one bar, it hid its four curves).  The full height:
    to the plot box's top, or to a line across the plot there (pdf-stress
    seed 20's 21eaf61e918a: gnuplot's shaded years up to the frame, the
    plot box 2.9 pt taller by its y axis's end ticks)."""
    if not bars:
        return bars
    y1 = rect[3]
    full = [b for b in bars if abs(b.cy - y1) <= tol]
    if 0 < len(full) < len(bars) and all(b.foot(rect[1]) <= rect[1] + tol for b in full):    # (no top parts of stacks to 100%)
        # (among bars of other colours too: King_PhD-248's histograms, the
        # days a project did not run blocked out in grey)
        rgbs = {b.rgb for b in full}
        only = next(iter(rgbs))
        if len(rgbs) == 1 and only is not None and min(only) >= _BAND_LIGHT and all(b.rgb != only for b in bars if b not in full):
            return [b for b in bars if b.rgb != only]
    if len(full) < len(bars):
        top = bars[0].cy
        x0, x1 = rect[0], rect[2]
        if any(abs(b.cy - top) > tol for b in bars) or top < y1 - _FRAME_TOP_FRAC * (y1 - rect[1]) or not any(
                aa[0] == "h" and abs(aa[3] - top) <= tol and aa[2] - aa[1] >= _FRAME_TOP_SPAN * (x1 - x0)
                for p in paths if p.stroke for a, b in straight_segments(p.subpaths)
                if (aa := axis_aligned(a, b)) is not None):
            return bars
    rgbs = {b.rgb for b in bars}
    if len(rgbs) != 1 or (only := next(iter(rgbs))) is None:
        return bars
    if min(only) >= _BAND_LIGHT:
        return []
    idx = {b.idx for b in bars}
    if all(not p.opaque for p in paths if p.idx in idx):
        return []
    return bars


@once_a_page
def _dark_frames(paths: list[Path]) -> list[Box]:
    """The dark outlined rectangles of a page."""
    return [b for p in paths if p.stroke and exact_sum(p.stroke_rgb or (0, 0, 0)) < _DARK_SUM
            for sp in p.subpaths if (b := rect_of(sp)) is not None]


def inner_frames(rect: Box, paths: list[Path]) -> list[Box]:
    """Dark outlined rectangles well inside a plot box and smaller than a
    third of it: the frames of insets and legends."""
    area = rect_area(rect)
    return [b for b in _dark_frames(paths)
            if rect_area(b) < area / _INNER_FRAME_AREA and shorter_side(b) >= _INNER_FRAME_MIN_PT and
            rect[0] - _INNER_FRAME_PT <= b[0] and b[2] <= rect[2] + _INNER_FRAME_PT and
            rect[1] - _INNER_FRAME_PT <= b[1] and b[3] <= rect[3] + _INNER_FRAME_PT]


def apart_rows(bars: list[Bar]) -> bool:
    """Are lying bars (in their frame) one series whatever their places and thickness:
    three or more in one clear colour from one foot, none over another,
    their ends not level (matplotlib's test_barh_decimal_center and
    test_barh_decimal_height, centres off the ticks)?"""
    if len(bars) < _APART_ROWS_MIN or any(b.base is None for b in bars):
        return False
    rgb = bars[0].rgb
    if rgb is None or not is_coloured(rgb) or any(b.rgb != rgb for b in bars):
        return False
    feet, ends = [b.foot() for b in bars], [b.cy for b in bars]
    rows = sorted(bars, key=lambda b: b.cx)
    return max(feet) - min(feet) <= _APART_FOOT_PT and max(ends) - min(ends) > ABUT_PT and \
        all(q.cx - q.size / 2 >= p.cx + p.size / 2 - _APART_FOOT_PT for p, q in zip(rows, rows[1:]))


def floating_numbered(loose: list[PaintedRect], standing: list[Bar], graph: GraphOut, tol: Pt) -> list[Bar]:
    """Bars floating over a number scale (matplotlib's bar(bottom=...),
    mpltest-bar-offset: three of one height from 20000.6, 20000.7 and
    20000.8, the scale starting at the first one's foot): three or more
    rectangles of one clear colour and width, evenly spaced with gaps
    between them, one to a place, their feet not level, most of them off
    the plot's foot; each a fifth of the plot wide, or on a tick of the x
    axis and of uneven heights (bars of numbered years: pdf-stress seed 1's
    7d3a63c1476b, 0961b49328bf - one of seven was read).  Each is a point
    at its top with its foot in floor_y."""
    x0, y0, x1, y1 = graph["rect"]
    # (not the axis's ticks, thin rectangles under the plot: 0961b49328bf)
    loose = [r for r in loose if r[3] > y0 + tol]
    if len(loose) + len(standing) < BARS_MIN or len(standing) >= len(loose):
        return []
    drawn: list[Bar] = [Bar(shape="bar", cx=(r[0] + r[2]) / 2, cy=r[3], size=r[2] - r[0], filled=True,
                            rgb=r[5], idx=r[4].idx, base=r[1]) for r in loose]
    drawn += standing
    row = sorted({(round(b.cx, 2), round(b.cy, 2), round(b.foot(), 2)): b for b in drawn}.values(), key=lambda b: b.cx)
    rgb, w = row[0].rgb, row[0].size
    if len(row) < BARS_MIN or rgb is None or not is_coloured(rgb) or any(b.rgb != rgb for b in row) or \
            any(b.cx - w / 2 < x0 - tol or b.cx + w / 2 > x1 + tol or b.foot() < y0 - tol or b.cy > y1 + tol for b in row):
        return []
    step, feet = row[1].cx - row[0].cx, [b.foot() for b in row]
    tall = [b.cy - b.foot() for b in row]
    on_ticks = max(tall) >= COLUMNS_UNEVEN * min(tall) and all(
        any(abs(b.cx - t) <= CATEGORY_CENTRED_FRAC * step for t in graph["x"]["tick_pos"]) for b in row)
    if (w < _FLOAT_NUMBERED_FRAC * (x1 - x0) and not on_ticks) or step <= w + ABUT_PT or \
            any(abs(b.size - w) > _ROW_SAME_FRAC * step for b in row) or \
            any(abs((q.cx - p.cx) - step) > _ROW_SAME_FRAC * step for p, q in zip(row, row[1:])) or \
            max(feet) - min(feet) <= tol:
        return []
    out: list[Bar] = [b.replace(floor_y=b.foot()) for b in row]
    return out


def lone_wide_bar(graph: GraphOut, paths: list[Path]) -> list[Bar]:
    """The one bar of a bar chart of one value on two number scales
    (matplotlib's bar([1], [3]), 91% of the plot wide - mpltest-bar-
    single; barh's lies): a rectangle of a clear colour from the value 0
    at the plot's side, its middle on the plot's, not reaching the far
    side, with nothing else drawn in the plot but its ground and grid
    lines."""
    x0, y0, x1, y1 = box_inside_axes(graph)
    held: list[tuple[Box, Path]] = []
    for p in paths:
        for sp in p.subpaths:
            b = bbox_of(vertices(sp))
            if b[2] <= x0 + BAR_BASE_PT or b[0] >= x1 - BAR_BASE_PT or b[3] <= y0 + BAR_BASE_PT or b[1] >= y1 - BAR_BASE_PT:
                continue                    # (outside, or along a side)
            light = p.fill and p.fill_rgb is not None and min(p.fill_rgb) >= _LONE_WHITE
            if light and width(b) >= PLOT_FILL_FRAC * (x1 - x0) and height(b) >= PLOT_FILL_FRAC * (y1 - y0):
                continue                    # (its ground)
            across = width(b) >= PLOT_FILL_FRAC * (x1 - x0) and height(b) <= _LONE_LINE_PT
            up = height(b) >= PLOT_FILL_FRAC * (y1 - y0) and width(b) <= _LONE_LINE_PT
            if across or up:
                continue                    # (a grid line)
            held.append((b, p))
    if not held or any(max(abs(u - v) for u, v in zip(b, held[0][0])) > LAYER_PT for b, _p in held):
        return []
    b, p = next(((b, p) for b, p in held if p.fill), held[0])
    rgb = p.fill_rgb
    if not p.fill or rgb is None or not is_coloured(rgb) or rect_of(p.subpaths[0]) is None:
        return []

    def stands(lo: float, hi: float, foot: float, end: float, side: tuple[float, float], up: tuple[float, float], scale: Axis) -> bool:
        m = scale["map"]
        span, far = side[1] - side[0], up[1] - up[0]
        return m["kind"] == "linear" and abs(m["a"] * up[0] + m["b"]) <= _LONE_ZERO_FRAC * abs(m["a"]) * far and \
            abs(foot - up[0]) <= BAR_BASE_PT and foot + BAR_MIN_PT < end < up[1] - BAR_BASE_PT and \
            abs((lo + hi) / 2 - (side[0] + side[1]) / 2) <= _LONE_CENTRED_FRAC * span
    if stands(b[0], b[2], b[1], b[3], (x0, x1), (y0, y1), graph["y"]):
        return [Bar(shape="bar", cx=(b[0] + b[2]) / 2, cy=b[3], size=b[2] - b[0], filled=True, rgb=rgb,
                 idx=p.idx, base=b[1])]
    if stands(b[1], b[3], b[0], b[2], (y0, y1), (x0, x1), graph["x"]):
        return [Bar(shape="bar", cx=b[2], cy=(b[1] + b[3]) / 2, size=b[3] - b[1], filled=True, rgb=rgb,
                 idx=p.idx, base=b[0], horizontal=True)]
    return []
