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
)
from ..model import (
    Axis,
    AxisMap,
    Labelled,
    Line,
    NameLabel,
    NameTicks,
    NumberLabel,
    Orient,
    ScaleTicks,
    Text,
    TickGroup,
    Ticks,
    is_nominal,
    new_axis,
)
from ..scales import axis_without_zero, fit_axis, piecewise_axis, rounded_repeats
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
from .log_patterns import log_by_decades, log_by_tick_pattern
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
    without_stray_end,
)
from .tick_names import category_names, names_scale

if TYPE_CHECKING:
    from ..page import Page


_KEYED_MAX = 12             # a legend's numbers: 12 at most (pdf-stress seed 20, 3b0c8407a8ab: 3)


_EXT_SPACING_FRAC = 0.03  # an extended tick: on the spacing within 3%
_EXTRA_GAPS_FRAC = 0.02   # extra ticks: gaps within 2% of the spacing
_RESID_SLACK = 1e-4       # residual allowance when comparing fits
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
    (names_scale); then the axis (_new_group_axis).  (Split from one function
    of 301 lines, 2026-12-20.)"""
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
    if line is not None and not g.get("grid") and not g.get("frame_ends") \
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
    if g.get("grid") and not page.text_facts.break_marks and m is not None and m["kind"] == "linear" and SIDE_MIN <= m["n"] == len(pairs) - 1:
        odd = [i for i, (c, v) in enumerate(pairs) if abs(m["a"] * c + m["b"] - v) > _ODD_FRAC * abs(m["a"]) * (ahi - alo)]
        if len(odd) == 1 and id(pairs.items[odd[0]]) in labels_in_use(axes, strong=True):
            keep = [i for i in range(len(pairs)) if i != odd[0]]
            pairs = ScaleTicks([pairs[i] for i in keep], [pairs.angles[i] for i in keep], [pairs.items[i] for i in keep])
    # (not where the two are level with their grid lines and those between
    # with none: another scale's numbers set over these - pdf-stress seed
    # 13's d073bc8968f2)
    if m is not None and m["kind"] == "linear" and g.get("grid") and len(pairs) == 2 and column_between(orient, pairs, numeric) and \
            not (orient == "y" and label_spread(pairs, orient) <= SPREAD_LEVEL_EMS and not on_lines_between(g, pairs, numeric, labels_in_use(axes, strong=True))):
        m = None
    if debug:
        print("[debug] {}-axis candidate: ticks at {}, line={}, labels={}, map={}".format(
            orient, [f"{p:.2f}" for p in g["pos"]], line is not None,
            [(round(c, 2), v) for c, v in pairs], m), file=sys.stderr)
    low, lab = category_names(g, orient, line, m, pairs, axes, debug, page)
    names: NameTicks | None = None
    if lab is not None:
        m, pairs, names = names_scale(lab, m, pairs, numeric, orient, apos if apos is not None else outer)
    if g.get("frame_ends") and m is not None and (m["kind"] == "nominal" or m["n"] < FIT_MIN_TICKS):
        m = None
    if m is None:
        if line is not None and not g.get("frame_ends"):
            # a graph sharing another graph's labelled axis (stacked panels
            # with the labels under the bottom one only) keeps its own ticks
            page.axis_facts.bare_axes.append({"orient": orient, "pos": line.pos, "lo": alo, "hi": ahi,
                                              "tick_pos": list(g["pos"]), "tick_len": g["len"]})
        return False
    axes.append(_new_group_axis(g, orient, line, (alo, ahi), apos, outer, m, pairs, names, low is not None and lab is low))
    return True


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
    if g.get("grid") or g.get("label_pairs") or len(pos) < _GAP_TICKS_MIN:
        return g
    gaps = [b - a for a, b in zip(pos, pos[1:])]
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
    gaps = [b - a for a, b in zip(pos, pos[1:])]
    sp = median(gaps)
    extra = [e for e, t in ((line[0], pos[0]), (line[1], pos[-1]))
             if abs(abs(t - e) - sp) <= _EXT_SPACING_FRAC * sp]
    if extra and all(abs(d - sp) <= _EXTRA_GAPS_FRAC * sp for d in gaps):
        nb = len(page.axis_facts.bare_axes)
        trial: list[Axis] = []
        axes_from_group({**g, "pos": sorted(pos + extra), "extended": True}, orient, line,
                        numeric, trial, False, page=page)
        base: list[Axis] = []
        axes_from_group({**g, "extended": True}, orient, line, numeric, base, False, page=page)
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
                tol: float) -> tuple[float, float, float | None, float, list[float]]:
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
        return alo, ahi, apos, far, ([apos, far] if g.get("grid") else [far, apos])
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
    dur = duration_axis(pairs)
    work = None
    if dur is not None:
        pairs, work = dur
    m: AxisMap | None = fit_axis(pairs, rescue=line is not None)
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
        mirrored = mirrored_scale(pairs)
        mm = fit_axis(mirrored, rescue=line is not None) if mirrored is not None else None
        if mirrored is not None and mm is not None and mm.get("n", 0) == len(pairs) and mm["kind"] == "linear":
            m, pairs = mm, mirrored
    if m is not None and m["kind"] == "linear" and getattr(pairs, "between", None):
        # labels between the ticks (tick_labels._between_ticks): the ticks part
        # categories, one value step (between_step) each
        m["between_step"] = abs(pairs.between)
        m["between_at"] = pairs[0][1]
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
            m["n"] < FIT_MIN_TICKS):
        # without an axis line, short parallel strokes (e.g. of '+'
        # markers) easily pass for ticks: demand a convincing labelling
        m = None
    if m is not None and line is not None and m["kind"] == "linear" and m["n"] < len(g["pos"]) and \
            has_clock_times(page):
        # numbers that fit only some ticks may be pieces of date-time labels
        # read on their own ("01/03" as the fraction 1/3: pgfplots' styles
        # axis-datetime page); the whole labels may fit every tick
        nl = nominal_axis(g, orient, line, False, page=page)
        dta = date_time_axis(nl) if nl else None
        if dta is not None and dta[0]["n"] > m["n"]:
            m, pairs = dta
    if m is not None and m["kind"] == "linear" and line is not None and (cut := without_stray_end(pairs)) is not None:
        m = cut
    if orient == "y" and m is not None and m["kind"] == "linear" and m["n"] == len(pairs) - 1:
        joined = first_digit_apart(m, pairs, numeric)
        if joined is not None:
            pairs = joined
            m = fit_axis(pairs, rescue=line is not None) or m
    return m, pairs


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
        unc = label_tick_uncertainty(m, labels)
        if unc is not None:
            axis["tick_unc"] = unc
    return axis


_UNC_EMS = 0.2  # tick uncertainty: 0.2 of the label size


def label_tick_uncertainty(m: AxisMap, labels: Sequence[Labelled]) -> float | None:
    """How far (page points) the true positions may be from an axis whose
    ticks are its label centres: programs centre a label on its cap height,
    its em box or its ink - up to 0.2 of the font size apart (an R plot's
    labels sit 0.15 em above their ticks: the error bars against the
    paper's confidence intervals show it) - and the centres stray from the
    fitted scale by the largest residual.  None for
    category and broken axes."""
    if m["kind"] not in ("linear", "log") or not labels or m["a"] == 0:
        return None
    dev = 0.0
    for (c, v), _t in labels:
        if isinstance(v, str):
            continue                     # (a linear or log scale's labels are numbers)
        if m["kind"] == "log":
            if v <= 0:
                continue
            v = math.log10(v)
        dev = max(dev, abs((v - m["b"]) / m["a"] - c))
    return _UNC_EMS * median(t.size for _, t in labels) + dev
