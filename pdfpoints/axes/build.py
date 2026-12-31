"""Making an axis from a group of tick places and its labels: the scale
fitted to its numbers (tick_labels), to dates (date_scales) or to the
ticks' own spacing (log_patterns), or names (tick_names).  The helpers
the ways of finding axes share are in group_tools.
"""

from __future__ import annotations

import math
import sys
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..geometry import (
    median,
    mid_y,
    path_bbox,
    steps_between,
)
from ..model import (
    Axis,
    AxisMap,
    BareAxis,
    Line,
    NameLabel,
    NameTicks,
    NumberLabel,
    Orient,
    Pt,
    ScaleTicks,
    Text,
    TickGroup,
    Ticks,
    is_nominal,
    new_axis,
    text_of,
)
from ..scales import (
    axis_without_zero,
    between_ticks,
    decimal_commas,
    fit_axis,
    fit_log,
    fits_no_scale,
    map_number,
    piecewise_axis,
    rounded_repeats,
    without_stray_end,
)
from ..text.keyed_labels import colour_keyed, marker_keyed, swatch_keyed
from ..text.label_values import (
    compose_month_axis,
    duration_axis,
    fix_short_year_centuries,
    mixed_unit_durations,
    month_day_axis,
    spread_unit_prefix,
)
from ..text.labels import facet_side, nominal_axis
from ..text.shared_labels import snapped_angle
from .date_scales import date_time_axis, has_clock_times, month_pieces
from .expected_values import expected_readings, without_strays
from .group_tools import (
    FEW_LABELS_TICKS,
    FIT_MIN_TICKS,
    GAP_EVEN_FRAC,
    GROUP_TOL_PT,
    GROUP_TOL_TICKS,
    LABEL_REACH_EMS,
    SIDE_MIN,
    SPREAD_LEVEL_EMS,
    labels_in_use,
)
from .log_patterns import POWER_LABEL, log_by_decades, log_by_tick_pattern
from .tick_labels import (
    column_between,
    first_digit_apart,
    label_spread,
    labels_near,
    mirrored_scale,
    on_lines_between,
    paired_labels,
    scaled_unit,
    values_inside,
)
from .tick_names import category_names, names_scale

if TYPE_CHECKING:
    from ..page import Page


_KEYED_MAX = 12             # a legend's numbers: 12 at most (pdf-stress seed 20, 3b0c8407a8ab: 3)


_EXT_SPACING_FRAC = 0.03  # an extended tick: on the spacing within 3%
_EXTRA_GAPS_FRAC = 0.02   # extra ticks: gaps within 2% of the spacing
_RESID_SLACK = 1e-4       # residual allowance when comparing fits
_MARK_LEN_PT = 10.0       # tick marks, not strokes of the plot: up to 10 pt long (Multitasking_Mind-202: 4.2; 2310.07991-003's: 70)
_LONG_TICKS_PT = 8.0      # ticks spanning less than 8 pt


_DECADE_TICKS = 8         # a log axis by its decades: 8 ticks or more (Fuchs_PhD-062: 34)


_CLOSE_LEVEL_EMS = 0.25   # 2605.22535v1-018: a close tick's number level with it within a quarter of its size (0.03)
_CLOSE_BESIDE_EMS = 1.5   # ending within 1.5 of its size left of the axis line (0.5)
_CLOSE_APART_EMS = 1.0    # the ticks further apart than the numbers are high, their size (1.18)


def _numbered_ticks(g: TickGroup, line: Line, numeric: list[Text]) -> bool:
    """Has every tick of a y axis's group a number of its own just left of
    the axis line, level with it, the ticks further apart than the numbers
    are high (2605.22535v1-018: the upper stretch of a broken axis, 18 pt
    tall, 200 and 300 at ticks 7.2 pt apart)?  No strokes of markers do."""
    sizes: list[float] = []
    for p in g["pos"]:
        mine = [t for t in numeric if not t.rotated and abs(mid_y(t.bbox) - p) <= _CLOSE_LEVEL_EMS * t.size and
                0 <= line[2] - t.bbox[2] <= _CLOSE_BESIDE_EMS * t.size]
        if len(mine) != 1:
            return False
        sizes.append(mine[0].size)
    return len(sizes) > 1 and all(b - a >= _CLOSE_APART_EMS * max(sizes) for a, b in zip(g["pos"], g["pos"][1:]))


def axes_from_group(g: TickGroup, orient: Orient, line: Line | None, numeric: list[Text], axes: list[Axis], debug: bool, *, page: Page) -> bool:
    """Turn one group of ticks (and the axis line it touches, if any) into
    an axis with a value mapping; appends to `axes`.  The steps: the
    frame's ends as ticks (_frame_end_ticks), the line's sides
    (_line_sides), the labels near the ticks (labels_near) paired on the
    better side (paired_labels), less bar values inside the plot
    (values_inside), the scale fitted (_fitted_scale); else category
    names (category_names), which may be months or dates after all
    (names_scale); then the axis (_new_group_axis)."""
    small, g = g, _majors_in_gaps(g, orient, numeric, page)
    # (with no axis line and a grid line at every place added, those grid
    # lines are the axis - pdf-stress seed 20's b7ed8718767f; 6ae47e41edf7
    # draws none at its 0, on the plot's edge)
    if g is not small and line is None and all(any(
            abs(ln[2] - p) <= GROUP_TOL_PT and ln[1] - ln[0] > _GRID_TICKS * g["len"]
            for ln in page.axis_facts.all_lines[1 if orient == "x" else 0]) for p in g["pos"] if p not in small["pos"]):
        g = small
    if g is not small and line is not None and (g["pos"][0] < line.lo or g["pos"][-1] > line.hi):
        line = Line(min(line.lo, g["pos"][0]), max(line.hi, g["pos"][-1]), line.pos)
    if line is not None and not g["grid"] and not g.get("frame_ends") \
            and not g.get("extended") and len(g["pos"]) >= FIT_MIN_TICKS:
        g = _frame_end_ticks(g, orient, line, numeric, page)
    tol = max(GROUP_TOL_PT, GROUP_TOL_TICKS * g["len"])
    tmin, tmax = g["pos"][0], g["pos"][-1]
    # (not for places of labels already found: boxer 3's two slanted
    # names under a chart 20 pt wide, 6.9 pt apart)
    # (nor on a facet panel's side: two categories of a free-space facet,
    # 7.8 pt apart - gg-tests, ggplot2 3.4.4's "align facet labels")
    if tmax - tmin < _LONG_TICKS_PT and not g.get("label_pairs") and \
            not (line is not None and facet_side(orient, line[2], g["pos"], page=page)) and \
            not (orient == "y" and line is not None and _numbered_ticks(g, line, numeric)):
        # ticks within a few points of each other: strokes of markers or
        # error bars (with misread "labels" among them), not an axis
        if debug:
            print("[debug] {}-axis candidate: ticks at {} span under 8 pt".format(
                orient, [f"{p:.2f}" for p in g["pos"]]), file=sys.stderr)
        return False
    alo, ahi, apos, far, outers = _line_sides(g, line, tol)
    near = labels_near(g, orient, line, numeric, axes, outers, page)
    pairs, outer = paired_labels(g, orient, near, outers, apos, far, page)
    if orient == "y" and 0 < len(pairs) <= _KEYED_MAX and (
            marker_keyed(list(pairs.items), page=page) or swatch_keyed(list(pairs.items), page=page)):
        # (a legend's numbers, a marker before each, left of the next
        # panel: its series 3, 2, 1 taken for that panel's scale - pdf-
        # stress seed 20's 3b0c8407a8ab)
        pairs = ScaleTicks([], [], [])
    if orient == "x" and 0 < len(pairs) <= _KEYED_MAX and colour_keyed(list(pairs.items), page=page):
        pairs = ScaleTicks([], [], [])
    pairs, g = values_inside(g, orient, line, apos, far, outer, tol, pairs, page)
    m, pairs = _fitted_scale(g, orient, line, (alo, ahi), apos, outer, pairs, numeric, near, debug, page)
    # (a number that does not fit and labels another axis already is that
    # one's: "1000" of the plot at the left over this one's "100" - pdf-
    # stress seed 13's d073bc8968f2; not beyond a break in the scale:
    # grid-line-axes)
    if g["grid"] and not page.text_facts.break_marks and m is not None and m["kind"] == "linear" and SIDE_MIN <= m["n"] == len(pairs) - 1:
        odd = [i for i, (c, v) in enumerate(pairs) if abs(m["a"] * c + m["b"] - v) > _ODD_FRAC * abs(m["a"]) * (ahi - alo)]
        if len(odd) == 1 and id(pairs.items[odd[0]]) in labels_in_use(axes, strong=True):
            keep = [i for i in range(len(pairs)) if i != odd[0]]
            pairs = ScaleTicks([pairs[i] for i in keep], [pairs.angles[i] for i in keep], [pairs.items[i] for i in keep])
    # (nor a small number beside the axis's title, the only one off the
    # scale and smaller than the others: the 2 of "CO2" - 220222_2-166)
    if m is not None and m["n"] == len(pairs) - 1 >= FIT_MIN_TICKS:
        odd = [i for i, (c, v) in enumerate(pairs) if abs(map_number(m, c) - v) > _ODD_FRAC * m["range"]] if m["kind"] != "nominal" else []
        if len(odd) == 1 and pairs.items[odd[0]].size < _SUBSCRIPT_FRAC * min(t.size for i, t in enumerate(pairs.items) if i != odd[0]):
            pairs = ScaleTicks([p for i, p in enumerate(pairs) if i != odd[0]], [q for i, q in enumerate(pairs.angles) if i != odd[0]],
                               [t for i, t in enumerate(pairs.items) if i != odd[0]])
    # (not where the two are level with their grid lines and those between
    # with none: another scale's numbers set over these - pdf-stress seed
    # 13's d073bc8968f2)
    if m is not None and m["kind"] == "linear" and g["grid"] and len(pairs) == 2 and column_between(orient, pairs, numeric) and \
            not (orient == "y" and label_spread(pairs, orient) <= SPREAD_LEVEL_EMS and not on_lines_between(g, pairs, numeric, labels_in_use(axes, strong=True))):
        m = None
    # (nor two numbers of another axis, level by chance with two of six
    # ticks: the colour bar's at the left, the rows' own names not looked
    # at - 95374c0fd1c3, pdf-stress seed 1)
    if g["grid"] and m is not None and m["kind"] == "linear" and orient == "y" and len(pairs) == 2 and len(g["pos"]) >= _BORROWED_OF * len(pairs) and \
            all(id(t) in labels_in_use(axes, strong=True) for t in pairs.items):
        m, pairs = None, ScaleTicks([], [], [])
    # (nor two upright strokes of two plots side by side, each at a name of
    # its own plot's: the middles of two violins, the values printed over
    # them - Liao_Large-scale_Empirical_Study-011's 24461 and 5.54)
    if g["grid"] and orient == "x" and m is not None and len(pairs) == 2:
        named = [{id(a) for a in axes if a["orient"] == "x" and is_nominal(a) and any(abs(p - c) <= GROUP_TOL_PT for p in a["tick_pos"])}
                 for c, _v in pairs]
        if all(named) and not named[0] & named[1]:
            m, pairs = None, ScaleTicks([], [], [])
    # (nor two numbers turned differently: those printed along the contour
    # lines in the plot, or one of them and the next plot's label - ab-
    # testing-p-hacking-057)
    if m is not None and len(pairs) == 2 and abs(pairs.items[0].angle - pairs.items[1].angle) > _TURN_SAME_DEG:
        m, pairs = None, ScaleTicks([], [], [])
    if debug:
        print("[debug] {}-axis candidate: ticks at {}, line={}, labels={}, map={}".format(
            orient, [f"{p:.2f}" for p in g["pos"]], line is not None,
            [(round(c, 2), v) for c, v in pairs], m), file=sys.stderr)
    # (numbers that fit no scale: the names of their ticks where every tick
    # has one, else each stretch between two ticks divided evenly)
    evened = None
    if m is not None and line is not None and fits_no_scale(m, pairs):
        evened = between_ticks(pairs)
        m = None
    read_items = list(pairs.items)
    low, lab = category_names(g, orient, line, m, pairs, axes, debug, page)
    if evened is not None and (lab is None or len(lab) < len(g["pos"])):
        m, low, lab = evened, None, None
    names: NameTicks | None = None
    if lab is not None:
        m, pairs, names = names_scale(lab, pairs, numeric, orient, apos if apos is not None else outer)
    if g.get("frame_ends") and m is not None and (m["kind"] == "nominal" or m["n"] < FIT_MIN_TICKS):
        m = None
    if m is None:
        if line is not None and not g.get("frame_ends"):
            # a graph sharing another graph's labelled axis (stacked panels
            # with the labels under the bottom one only) keeps its own ticks
            bare: BareAxis = {"orient": orient, "pos": line.pos, "lo": alo, "hi": ahi, "tick_pos": list(g["pos"]), "tick_len": g["len"]}
            # (its numbers one digit over and over, a font that has lost its
            # digits: told of - graphs.unread.misread_scales; not the zero lines
            # of several panels, a "0" beside each: sarroRE15-008)
            read = {ch for t in read_items for ch in text_of(t).strip()}
            if len(read_items) >= FIT_MIN_TICKS and len(read) == 1 and not g["grid"] and g["len"] <= _MARK_LEN_PT:
                bare["read_as"] = read.pop()
            page.axis_facts.bare_axes.append(bare)
        return False
    axes.append(_new_group_axis(g, orient, line, (alo, ahi), apos, outer, m, pairs, names, low is not None and lab is low))
    return True


_TURN_SAME_DEG = 3.0       # two labels of one axis turned alike within 3 degrees (ab-testing-p-hacking-057's: 32 and 40, 0 and 29)
_BORROWED_OF = 3           # two numbers of another axis at a third of the ticks or fewer (2 of 6)
_SUBSCRIPT_FRAC = 0.9      # a subscript is under 0.9 of the labels' size (220222_2-166: 0.8)
_ODD_FRAC = 0.05           # off the scale by a twentieth of the axis's range or more (5.6)
_GRID_TICKS = 10.0         # a grid line: longer than ten of the small ticks (56)
_GAPS_MIN = 3              # places left out of a row of ticks: three or more (9)
_GAP_TICKS_MIN = 8         # in a row of eight ticks or more (34)
_GAP_TICK_LENS = 4.0       # no stroke there up to four times the ticks' length (Mathematica's major ticks: 1.7)
_GAP_LABEL_FRAC = 0.4      # a number within 0.4 of the ticks' spacing of each gap's middle (0.19)


def _majors_in_gaps(g: TickGroup, orient: Orient, numeric: list[Text], page: Page) -> TickGroup:
    """Small ticks with places left out at even steps, a number standing at
    every such place: the labelled ticks, drawn as grid lines only
    (pdf-stress seed 21's 6ae47e41edf7, matplotlib with minor ticks and no
    major ones; the years were paired with the small ticks next to their
    own places).  Those places join the ticks."""
    pos = g["pos"]
    if g["grid"] or g.get("label_pairs") or len(pos) < _GAP_TICKS_MIN:
        return g
    gaps = steps_between(pos)
    sp = median(gaps)
    wide = [i for i, d in enumerate(gaps) if abs(d - 2 * sp) <= GAP_EVEN_FRAC * sp]
    if len(wide) < _GAPS_MIN or len({b - a for a, b in zip(wide, wide[1:])}) != 1 or \
            any(abs(d - sp) > GAP_EVEN_FRAC * sp for i, d in enumerate(gaps) if i not in set(wide)):
        return g
    k = 0 if orient == "x" else 1
    mids = [(pos[i] + pos[i + 1]) / 2 for i in wide]
    level = [t for t in numeric if min(abs(t.center[1 - k] - g["lo"]), abs(t.center[1 - k] - g["hi"])) <=
             LABEL_REACH_EMS * t.size]
    if not all(any(abs(t.center[k] - c) <= _GAP_LABEL_FRAC * sp for t in level) for c in mids):
        return g
    # (nor longer ticks at those places, a row of their own: Mathematica's
    # major ticks - 0307278v2-007, 2001.10488v4-210)
    boxes = page.index.get("stroke boxes", page.drawn.paths, lambda: [path_bbox(p) for p in page.drawn.paths if p.stroke or p.fill])
    longest = _GAP_TICK_LENS * (g["hi"] - g["lo"])
    if any(b[k + 2] - b[k] < sp / 2 and 0 < b[3 - k] - b[1 - k] <= longest and b[1 - k] <= g["hi"] + 1.0 and b[3 - k] >= g["lo"] - 1.0 and
           any(abs((b[k] + b[k + 2]) / 2 - c) <= _GAP_LABEL_FRAC * sp for c in mids) for b in boxes):
        return g
    # (and one at either end, a label there too: the y axis's 0)
    ends = [e for e in (pos[0] - sp, pos[-1] + sp) if any(abs(t.center[k] - e) <= _GAP_LABEL_FRAC * sp for t in level)]
    return {**g, "pos": sorted(pos + mids + ends)}


def _frame_end_ticks(g: TickGroup, orient: Orient, line: Line, numeric: list[Text], page: Page) -> TickGroup:
    """Evenly spaced ticks on a frame whose corners carry the end labels
    without a tick (InDesign, Illustrator): the line's ends one spacing
    beyond the outer ticks may be ticks too.  Kept only when they let more
    labels fit than the ticks alone; the group marked as tried."""
    pos = g["pos"]
    gaps = steps_between(pos)
    sp = median(gaps)
    extra = [e for e, t in ((line[0], pos[0]), (line[1], pos[-1]))
             if abs(abs(t - e) - sp) <= _EXT_SPACING_FRAC * sp]
    if extra and all(abs(d - sp) <= _EXTRA_GAPS_FRAC * sp for d in gaps):
        nb = len(page.axis_facts.bare_axes)
        trial: list[Axis] = []
        axes_from_group({**g, "pos": sorted(pos + extra), "extended": True}, orient, line,
                        numeric, trial, debug=False, page=page)
        base: list[Axis] = []
        axes_from_group({**g, "extended": True}, orient, line, numeric, base, debug=False, page=page)
        del page.axis_facts.bare_axes[nb:]
        mt = trial[0]["map"] if trial and not is_nominal(trial[0]) else None
        mb = base[0]["map"] if base and not is_nominal(base[0]) else None
        n_ext = mt["n"] if mt else 0
        n_base = mb["n"] if mb else 0
        # more labels, and (unless the ticks alone fit too few) a fit as
        # good: a label at the line's end that is not at a tick (an
        # axis starting before its first value) spoils the fit
        if mt is not None and n_ext > n_base and (n_base < FIT_MIN_TICKS or
                                                  mt["resid"] <= FIT_MIN_TICKS * (mb.get("resid", 0.0) if mb else 0.0) + _RESID_SLACK):
            g = {**g, "pos": sorted(pos + extra)}
        g = {**g, "extended": True}
    return g


def _line_sides(g: TickGroup, line: Line | None,
                tol: Pt) -> tuple[float, float, float | None, float, list[float]]:
    """(The axis's ends, the line's place (None without a line), the end
    of the ticks away from it, and the places beyond which to look for
    labels, the likelier first)."""
    if line is not None:
        alo, ahi, apos = line
        # the end of the ticks away from the axis line
        far = g["lo"] if abs(apos - g["hi"]) < abs(apos - g["lo"]) else g["hi"]
        if g["lo"] + tol < apos < g["hi"] - tol:      # ticks cross the axis
            return alo, ahi, apos, far, [g["lo"], g["hi"]]
        # ticks normally point outwards with the labels beyond them, but
        # some programs (e.g. Excel) draw them inwards with the labels on
        # the other side of the axis line: try both, keep the better one
        # (grid lines standing in for ticks: labels beyond the axis line
        # first, then beyond the far ends of the grid lines)
        return alo, ahi, apos, far, ([apos, far] if g["grid"] else [far, apos])
    # (not used without a line: far)
    return g["pos"][0], g["pos"][-1], None, g["hi"], [g["lo"], g["hi"]]


def _fitted_scale(g: TickGroup, orient: Orient, line: Line | None, ends: tuple[float, float], apos: float | None,
                  outer: float, pairs: ScaleTicks, numeric: list[Text], near: list[Text], debug: bool,
                  page: Page) -> tuple[AxisMap | None, ScaleTicks]:
    """The scale the labels fit, and the labels it was fitted to (read as
    years, month days, months, durations, units, a piecewise scale, a log
    scale by its tick pattern or decades, or date-times)."""
    alo, ahi = ends
    pairs = fix_short_year_centuries(pairs)
    pairs = month_day_axis(pairs)
    pairs = compose_month_axis(pairs, numeric, orient, apos if apos is not None else outer)
    if (commas := decimal_commas(pairs)) is not None and ((mt := fit_axis(pairs)) is None or mt["n"] < len(pairs)) and \
            (mc := fit_axis(commas)) is not None and mc["n"] == len(commas):
        pairs = commas
    dur = duration_axis(pairs)
    work = None
    if dur is not None:
        pairs, work = dur
    m: AxisMap | None = fit_axis(pairs, rescue=line is not None)
    if m is None or m.get("n", 0) < len(pairs):
        if m is not None and (own := without_strays(pairs, m, orient)) is not None:
            pairs, m = own, fit_axis(own, rescue=line is not None)
        if (told := expected_readings(pairs, m)) is not None:
            if debug:
                print(f"[debug] {orient}-axis: read as the others lead to expect: " + ", ".join(
                    f"{t.first_read!r} as {t.text!r}" for t in told.items if isinstance(t, Text) and t.first_read), file=sys.stderr)
            pairs, m = told, fit_axis(told, rescue=line is not None)
    if len(pairs) > 2 and (m is None or m.get("n", 0) < len(pairs)):
        # (years and months that pass for decimals until the year turns:
        # "2020.12", "2021.01" - electronics-11-03827-017)
        dated = date_time_axis([((pair[0], text_of(tx)), tx) for pair, tx in zip(pairs, pairs.items)])
        if dated is not None and dated[0]["n"] == len(pairs):
            return dated
    if m is None or m.get("n", 0) < len(pairs):
        # (a unit written on one label only: "0, 50, 256 MB" -
        # 2609.19924v1-0017; kept when it fits every label)
        spread = spread_unit_prefix(pairs)
        ms = fit_axis(spread, rescue=line is not None) if spread is not None else None
        if spread is not None and ms is not None and ms.get("n", 0) == len(pairs):
            m, pairs = ms, spread
    if m is None or m.get("n", 0) < len(pairs):
        # (labels falling to a least value and rising again, as many steps
        # each way: a scale mirrored about its middle, the labels on one
        # side the sizes of negative values - the user's ESEUR-382, 38 33
        # ... 3 below its middle line, 2 7 ... 37 above)
        mirrored = mirrored_scale(pairs, few=orient == "y")
        mm = fit_axis(mirrored, rescue=line is not None) if mirrored is not None else None
        if mirrored is not None and mm is not None and mm.get("n", 0) == len(pairs) and mm["kind"] == "linear":
            m, pairs = mm, mirrored
    if m is not None and m["kind"] == "linear" and getattr(pairs, "between", None):
        # labels between the ticks (tick_labels._between_ticks): the ticks part
        # categories, one value step (between) each
        m["between"] = abs(pairs.between), pairs[0][1]
    if dur is not None and work is not None and (m is None or m["n"] < len(pairs)):
        # (a day of work, 8 hours, may be what the ticks are spaced by)
        mw = fit_axis(work, rescue=line is not None)
        if mw is not None and (m is None or mw["n"] > m["n"]):
            m, pairs = mw, work
    if m is None and line is not None and (unit := scaled_unit(pairs)) is not None:
        m = rounded_repeats(pairs, unit)
    if apos is not None and (m is None or m["n"] < len(pairs)):
        pw = piecewise_axis(pairs, orient, apos, page=page)
        if pw is not None:
            m = pw
    if line is not None and m is not None and m["kind"] == "linear" and (gapped := axis_without_zero(pairs, g["pos"])) is not None:
        m = gapped
    if dur is not None and len(pairs) == 2 and mixed_unit_durations(pairs):
        # two durations in different units ("2 d", "8 w") are no scale of
        # two points but the names of two times: boxer 31's two groups of
        # bars
        m = None
    if m is not None and m["kind"] == "linear" and len(pairs) == 2 and all(POWER_LABEL.match(text_of(t).strip()) for t in pairs.items):
        # (two labels tell no scale by their values, but by their writing:
        # 10^0 and 10^1 - 0609184v2-002)
        m = fit_log(pairs) or m
    if line is not None and m is not None and m["kind"] == "linear" and m["n"] <= 2 and \
            len(g["pos"]) >= FEW_LABELS_TICKS:
        lm = log_by_tick_pattern(m, pairs, list(g["pos"]), alo, ahi)
        if lm is not None:
            if debug:
                print(f'[debug] {orient}-axis: two labels and {lm["n"] - 2} other ticks on d x 10^n: log scale', file=sys.stderr)
            m = lm
    if line is not None and m is not None and m["kind"] == "linear" and m["n"] <= 2 and pairs.items and \
            len(g["pos"]) >= _DECADE_TICKS:
        dec = log_by_decades(list(g["pos"]), pairs, near, orient, alo, ahi)
        if dec is not None:
            if debug:
                print(f'[debug] {orient}-axis: powers of ten placed on the decades of the minor ticks: log scale', file=sys.stderr)
            m, pairs = dec
    if line is None and m is not None and m["kind"] != "nominal" and (
            m["n"] < FIT_MIN_TICKS or m["kind"] == "func" and m["n"] < len(g["pos"])):
        # without an axis line, short parallel strokes (e.g. of '+'
        # markers) easily pass for ticks: demand a convincing labelling
        # (nor any curve through three labels: the boxes of a diagram in the
        # plot, near 0.4, 0.6 and 0.8 of the scale - cellBiologyByThe
        # NumbersJuly2015-174)
        m = None
    if m is not None and line is not None and m["kind"] == "linear" and m["n"] < len(g["pos"]) and \
            has_clock_times(page):
        # numbers that fit only some ticks may be pieces of date-time labels
        # read on their own ("01/03" as the fraction 1/3: pgfplots' styles
        # axis-datetime page); the whole labels may fit every tick
        nl = nominal_axis(g, orient, line, debug=False, page=page)
        dta = date_time_axis(nl) if nl else None
        if dta is not None and dta[0]["n"] > m["n"]:
            m, pairs = dta
    if m is not None and m["kind"] == "linear" and line is not None and (cut := without_stray_end(pairs, m, g["pos"])) is not None:
        m = cut
    if orient == "y" and m is not None and m["kind"] == "linear" and m["n"] == len(pairs) - 1:
        joined = first_digit_apart(m, pairs, numeric)
        if joined is not None:
            pairs = joined
            m = fit_axis(pairs, rescue=line is not None) or m
    if m is not None and m["kind"] == "log" and m["n"] == len(pairs) - 1 and (zero := _zero_before(pairs)) is not None:
        m["zero_at"] = zero
    return m, pairs


def _zero_before(pairs: Sequence[tuple[float, float]]) -> float | None:
    """Where the label 0 stands before the least of the others, on a scale
    otherwise logarithmic (Liao_Large-scale_Empirical_Study-009's 0, 10^0,
    10^2, 10^4 and 10^6: a point there is 0, no 0.01)."""
    ps = sorted(pairs)
    if ps[0][1] > ps[-1][1]:
        ps = ps[::-1]
    return ps[0][0] if ps[0][1] == 0 and all(v > 0 for _c, v in ps[1:]) else None


def _new_group_axis(g: TickGroup, orient: Orient, line: Line | None, ends: tuple[float, float], apos: float | None,
                    outer: float, m: AxisMap, pairs: ScaleTicks, names: NameTicks | None, low_labels: bool) -> Axis:
    """The axis of a tick group, its scale and labels found."""
    alo, ahi = ends
    if names is None and m["kind"] == "linear" and pairs.items and \
            all(t.month is not None for t in pairs.items):
        m = month_pieces(m, pairs)          # (month names alone: month by month)
    ticks: Ticks = pairs if names is None else names
    labels: list[NumberLabel] | list[NameLabel] = list(zip(pairs, pairs.items)) if names is None else \
        list(zip(names, names.items))
    if g.get("implicit") and labels and m["kind"] == "nominal":
        # (a category axis with no line of its own, grid lines standing
        # in: at the end of the grid its names stand beyond -
        # 2602.04824v1-010's column names over the top of its heat maps,
        # not at the foot; numbers keep the low end: a ruled form's,
        # 2000_005_001_13754-051)
        kc = 1 if orient == "x" else 0
        cs = [tx.bbox[kc] + tx.bbox[kc + 2] for _, tx in labels]
        if all(c / 2 > g["hi"] for c in cs):
            apos = g["hi"]
        elif all(c / 2 < g["lo"] for c in cs):
            apos = g["lo"]
    axis = new_axis({"orient": orient, "lo": alo, "hi": ahi,
                    "pos": apos if apos is not None else outer,
                    "has_line": line is not None, "map": m, "ticks": ticks, "labels": labels,
                    "tick_len": g["len"], "tick_pos": list(g["pos"]),
                    "label_ticks": bool(g.get("label_ticks")),
                    "low_labels": low_labels,
                    # (the labels' reading direction: a graph turned on the page)
                    "label_angle": snapped_angle(ticks.angles)})
    if g.get("label_ticks"):
        # label centres as ticks: the error bound the user asked for
        unc = label_tick_uncertainty(axis)
        if unc is not None:
            axis["tick_unc"] = unc
    return axis


_UNC_EMS = 0.2  # tick uncertainty: 0.2 of the label size


def label_tick_uncertainty(a: Axis) -> float | None:
    """How far (page points) the true positions may be from an axis whose
    ticks are its label centres: programs centre a label on its cap height,
    its em box or its ink - up to 0.2 of the font size apart (an R plot's
    labels sit 0.15 em above their ticks: the error bars against the
    paper's confidence intervals show it) - and the centres stray from the
    fitted scale by the largest residual.  None for
    category and broken axes."""
    m = a["map"]
    if is_nominal(a) or m["kind"] not in ("linear", "log") or not a["labels"] or m["a"] == 0:
        return None
    dev = 0.0
    for (c, v), _t in a["labels"]:
        if m["kind"] == "log":
            if v <= 0:
                continue
            v = math.log10(v)
        dev = max(dev, abs((v - m["b"]) / m["a"] - c))
    return _UNC_EMS * median(t.size for _, t in a["labels"]) + dev
