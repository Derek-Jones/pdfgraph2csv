"""The names at a group of ticks that no numbers name: a category axis's
labels, drawn as outlines at times, or a heat map's rows (axes.build)."""

from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..geometry import (
    bbox_of,
    even_step,
    height,
    mid_x,
    mid_y,
    union_box,
    vertices,
    width,
)
from ..model import (
    Axis,
    AxisMap,
    Blob,
    Box,
    Label,
    LabelPairs,
    Line,
    NameLabel,
    NameTicks,
    Orient,
    ScaleTicks,
    Text,
    TickGroup,
    above_0,
    has_box,
    is_nominal,
    text_copy,
    text_of,
    up_of,
)
from ..parse import month_index, parse_number
from ..parts import filled_rects, parts_of
from ..scales import fit_axis, nominal_map
from ..spatial import SortedIndex
from ..text.keyed_labels import names_keyed
from ..text.label_values import (
    compose_month_axis,
)
from ..text.labels import label_anchor, nominal_axis
from .alternating import alternating_names
from .date_scales import date_time_axis, month_pieces
from .group_tools import (
    FEW_LABELS_TICKS,
    FIT_MIN_TICKS,
    GAP_EVEN_FRAC,
    GROUP_TOL_PT,
    all_coded,
    is_slanted,
    labels_in_use,
    nearest_index,
)
from .tick_labels import every_few_named

if TYPE_CHECKING:
    from ..page import Page


_PANEL_TALL_FRAC = 0.05  # cheyette2024limited-010-12: the panels of the next row as tall as the grid lines within 5% (0.0)


def _in_next_panels(lab: list[NameLabel], g: TickGroup, page: Page) -> bool:
    """Is every name an unread piece of drawing inside a panel of the next
    row, a box as tall as the lines taken for this axis's grid (the y axis
    lines of three panels side by side, and slivers of the curves in the
    row above: cheyette2024limited-010-12)?"""
    if any(isinstance(tx, Text) and not str(n[1]).startswith("#") for n, tx in lab):
        return False
    tall = g["hi"] - g["lo"]
    panels = [b for r in parts_of(page).rects for b in (r["box"],) if abs(r["h"] - tall) <= _PANEL_TALL_FRAC * tall]
    return all(has_box(tx) and any(b[0] <= tx.bbox[0] and tx.bbox[2] <= b[2] and b[1] <= tx.bbox[1] and tx.bbox[3] <= b[3]
                                   for b in panels) for _n, tx in lab)


_LOW_LABEL_LINE_PT = 1.5  # labels set low: the y axis starts within 1.5 pt of the x line
_LOW_LABEL_DROP_PT = 3.0  # and runs 3 pt below it


def _low_category_labels(g: TickGroup, orient: Orient, line: Line | None, m: AxisMap | None, axes: list[Axis],
                        debug: bool, page: Page) -> list[NameLabel] | None:
    """Category labels of an x axis drawn at a zero line inside the plot
    and set below the plot, at the foot of its y axis (Excel's "label
    position: low" - 3832783.3834484-004: the ticks at 0.00%, the names
    SELECT ... TPC-C under -5.00%, the bars below 0 kept clear of them).
    For an x axis line with ticks whose numbers are none or two (bar value
    labels by the line, "0.42%", "2.88%"), starting within 1.5 pt of a
    lined y axis with a scale that runs on below it (by 3 pt or more):
    category labels found as if the axis line were at that y axis's foot,
    one between each pair of ticks or at each tick, all of them.  Returns
    the labels, or None."""
    if orient != "x" or line is None or (m is not None and m["n"] > 2):
        return None
    alo, ahi, apos = line
    for y in axes:
        if y["orient"] != "y" or not y["has_line"] or is_nominal(y) or \
                abs(y["pos"] - alo) > _LOW_LABEL_LINE_PT or not y["lo"] < apos - _LOW_LABEL_DROP_PT < y["hi"]:
            continue
        lab = nominal_axis(g, orient, Line(alo, ahi, y["lo"]), debug, page=page)
        if lab is not None and len(lab) >= len(g["pos"]) - 1:
            return lab
    return None


def category_names(g: TickGroup, orient: Orient, line: Line | None, m: AxisMap | None, pairs: ScaleTicks,
                    axes: list[Axis], debug: bool, page: Page) -> tuple[list[NameLabel] | None, list[NameLabel] | None]:
    """(The names set low, at the foot of the y axis, the category names of the ticks): names when no
    scale fits, or two stray numbers on a long row of ticks."""
    low = _low_category_labels(g, orient, line, m, axes, debug, page)
    if low is not None:
        return (None, None) if line is not None and _named_nearer(low, g, axes) else (low, low)
    if orient == "x" and line is not None and (m is None or m["n"] < len(g["pos"])) and \
            (by_turns := alternating_names(g["pos"], line, page)) is not None:
        return None, by_turns
    lab = None
    if m is not None and m["n"] <= 2 and orient == "y" and line is not None and _values_inside(pairs, line.pos):
        # (a name at every tick, the two numbers printed on bars)
        lab = nominal_axis(g, orient, line, debug, page=page)
        if lab is not None and len(lab) == len(g["pos"]) and all(has_box(tx) and tx.bbox[2] <= line.pos for _, tx in lab):
            return None, lab
        lab = None
    if m is None or (m["n"] <= 2 and len(g["pos"]) >= FEW_LABELS_TICKS) or \
            (m["kind"] == "linear" and m["n"] <= 2 and len(pairs) >= FIT_MIN_TICKS and all_coded(pairs)):
        # no numbers, or two stray "numbers" (misread letters) on a long
        # row of ticks: try category labels (also when only two of three
        # codes or more fit a scale: numbers naming categories,
        # BayesianModelsCog_ReverseEngMind-445's figure codes 224, 324, 514)
        lab = nominal_axis(g, orient, line, debug, page=page)
        if lab is None and m is None and line is not None:
            few, side = every_few_named(g["pos"], orient, line.pos, page)
            if few:
                lab = nominal_axis({**g, "pos": few, "label_side": side}, orient, line, debug, page=page)
        if lab is not None and m is not None and len(pairs) >= 2 and \
                {id(tx) for _, tx in lab if isinstance(tx, Text)} <= {id(tx) for tx in pairs.items} | labels_in_use(axes, strong=True) and \
                not _uneven_values(g["pos"], pairs):
            # (two numbers that fit, the rest unread outlines: a scale, its
            # other numbers printed over - pdf-stress seed 13's d073bc8968f2;
            # not two of ten outlined names misread, zheng-phd-182's "acct"
            # as 8001 and "oracolo2" as 1800)
            lab = None
        if lab is not None and orient == "x" and names_keyed([tx for _, tx in lab if isinstance(tx, Text)], page=page):
            lab = None
        if lab is not None and orient == "y" and all(
                tx.rotated and not tx.bbox[1] <= t <= tx.bbox[3] for (t, _n), tx in lab if has_box(tx)):
            # (names of a y axis straddle their ticks: turned labels all off
            # them are the x labels of plots stacked one over another, their
            # x axis lines taken for grid lines - BayesianModelsCog_Reverse-
            # EngMind-445's right column, "423", "432", "344")
            lab = None
        if lab is not None and orient == "y" and all(isinstance(tx, Text) and tx.value is not None for _, tx in lab) and \
                len({tx.value for _, tx in lab if isinstance(tx, Text)}) < len(lab):
            # (one number at two places up the page: the scales of plots one
            # over another, their feet lined up as ticks - cheyette2024
            # limited-010-12's "0.0" of three rows, "0.5" "0.0" "0.5" "0.0")
            lab = None
        if lab is not None and orient == "x" and _shares_of_bars([tx for _, tx in lab], page):
            lab = None
        if lab is not None and orient == "x" and g["grid"] and _in_next_panels(lab, g, page):
            lab = None
        if lab is not None and orient == "x":
            lab = _slanted_second_lines(lab, page)
        if lab is None and m is None and line is not None and \
                (not pairs or (len(pairs) >= _UNREAD_MIN and all(tx.outlined for tx in pairs.items))):
            # (three numbers or more read from outlines that fit no scale are
            # digits inside outlined names: 2355585.2355594-022's rows
            # "[000]-O3 A B C." ... "[006]-O3 C.", read as -3, 8, -3, ...)
            lab = _unread_tick_labels(g, orient, line, page=page)
            if lab is None and not pairs:
                lab = _heat_row_labels(g, orient, line, page=page)
    return low, lab


_INSIDE_EMS = 3.0         # phd-thesis-101: two numbers starting over 3 sizes right of the y axis line are none of its labels (4.6)


def _values_inside(pairs: ScaleTicks, pos: float) -> bool:
    """Do the numbers taken for a y axis's labels all stand well inside the
    plot, right of its line (the user's phd-thesis-101: 61 and 63 printed
    at the ends of two short bars, level with their ticks)?"""
    return len(pairs) > 0 and all(has_box(t) and t.bbox[0] - pos >= _INSIDE_EMS * t.size for t in pairs.items)


_STEP_DIGITS = 3          # the step of a scale's ticks has three digits or fewer (zheng-phd-182's misread names: 2067)


def _uneven_values(pos: Sequence[float], pairs: ScaleTicks) -> bool:
    """Would the ticks between two numbers read from outlines stand at
    values no scale has: their step not a number of three digits or fewer?"""
    if not all(isinstance(t, Text) and t.outlined for t in pairs.items):
        return False
    (c0, v0), (c1, v1) = pairs[0], pairs[len(pairs) - 1]
    between = sum(1 for p in pos if min(c0, c1) + GROUP_TOL_PT < p < max(c0, c1) - GROUP_TOL_PT) + 1
    step = abs(v1 - v0) / between
    return step > 0 and abs(float(f"{step:.{_STEP_DIGITS - 1}e}") - step) > 1e-6 * step


_SHARE_WIDTHS = 0.1       # bars of different lengths: over a tenth apart (2609.12708v2-033: 23 pt to 137)


def _shares_of_bars(texts: Sequence[Label], page: Page) -> bool:
    """Are the names numbers, each printed in the middle of a lying bar, the
    bars of different lengths: the values of the plot above or below, no
    category names (2609.12708v2-033's "6.6%", "49.9%", "43.5%" on the
    foot row of stacked bars)?"""
    if len(texts) < 2 or any(not isinstance(tx, Text) or tx.value is None for tx in texts):
        return False
    lengths: list[float] = []
    for tx in texts:
        x, y = tx.center
        on = [b for r in filled_rects(page) if min(r["path"].fill_rgb or (1.0,)) < 1.0 and
              (b := r["box"])[0] <= tx.bbox[0] and tx.bbox[2] <= b[2] and b[1] <= y <= b[3] and
              abs((b[0] + b[2]) / 2 - x) <= tx.size]
        if not on:
            return False
        lengths.append(min(b[2] - b[0] for b in on))
    return max(lengths) - min(lengths) > _SHARE_WIDTHS * max(lengths)


def _named_nearer(lab: list[NameLabel], g: TickGroup, axes: list[Axis]) -> bool:
    """Do all the names name the ticks of an x axis found already, at the
    same places and nearer them than these ticks?  Then this row of ticks
    has none of its own, and its plot shares that axis (2355585.2355594-
    011: the ticks on the border between two rows of violins, the programs
    named under the lower)."""
    names = {id(tx) for _, tx in lab}
    foot = max(tx.bbox[3] for _, tx in lab)
    return any(b["orient"] == "x" and b["map"]["kind"] == "nominal" and names <= {id(tx) for _, tx in b["labels"]} and
               foot <= b["pos"] + GROUP_TOL_PT < g["lo"] and
               all(any(abs(c - t) <= GROUP_TOL_PT for (t, _n), _tx in b["labels"]) for (c, _w), _tx in lab) for b in axes)


_SECOND_MIN = 3           # slanted names of two lines: three or more, every one of them (pdf-stress seed 21, 8e1b5a2d3507: 25)
_SECOND_LINE_EMS = 1.8    # the second line's foot within 1.8 font sizes of the first's (gnuplot: 0.96 to 1.4)
_SECOND_UNDER_EMS = 0.8   # of fewer names: 0.8 of the size or more under it (b7ddd5d147bb: 1.1)
_SECOND_SQUARE_EMS = 0.1  # and its end, start or middle under the first's within 0.1 (0.02)
_SECOND_LEVEL_EMS = 0.3   # as far along and off in every name, within 0.3 of the size


def _slanted_second_lines(lab: list[NameLabel], page: Page) -> list[NameLabel]:
    """Slanted names of two lines, the second in a row of its own under the
    first ("Ant" over "setting 1", gnuplot's at 45 degrees: pdf-stress
    seed 21's 8e1b5a2d3507): the two joined, where every name has one at
    the same offset from it; or, of one or two names, where the second
    stands squarely under the first, their ends or middles level (ggplot2's
    in a facet of one category: pdf-stress seed 13's b7ddd5d147bb)."""
    few = len(lab) < _SECOND_MIN
    if any(not isinstance(tx, Text) or tx.up is None or min(abs(tx.up[0]), abs(tx.up[1])) <
           _SECOND_LEVEL_EMS * math.hypot(*tx.up) for _, tx in lab):
        return lab
    first = {id(tx) for _, tx in lab}
    names = [t for t in page.text_facts.nominal_texts if id(t) not in first and t.up is not None and t.text.strip()]
    t0 = lab[0][1]
    size = t0.size

    def near(tx: Text) -> list[tuple[float, float, Text]]:
        return [(t.p1[0] - tx.p1[0], t.p1[1] - tx.p1[1], t) for t in names
                if abs(t.size - size) <= _SECOND_LEVEL_EMS * size and t.up is not None and tx.up is not None and
                abs(t.up[0] * tx.up[1] - t.up[1] * tx.up[0]) <= GAP_EVEN_FRAC * math.hypot(*t.up) * math.hypot(*tx.up) and
                math.hypot(t.p1[0] - tx.p1[0], t.p1[1] - tx.p1[1]) <= _SECOND_LINE_EMS * size]

    def squarely(tx: Text, t: Text) -> bool:
        ux, uy = up_of(tx)
        n = math.hypot(ux, uy)
        off = [((b[0] - a[0]) * ux + (b[1] - a[1]) * uy, abs((b[0] - a[0]) * uy - (b[1] - a[1]) * ux))
               for a, b in ((tx.p0, t.p0), (tx.p1, t.p1), (tx.center, t.center))]
        return -_SECOND_LINE_EMS * size * n <= off[1][0] <= -_SECOND_UNDER_EMS * size * n and \
            min(along for _down, along in off) <= _SECOND_SQUARE_EMS * size * n
    around = [near(tx) for _, tx in lab if isinstance(tx, Text)]
    if few:
        around = [[(u, v, t) for u, v, t in ns if squarely(tx, t)] for ns, (_, tx) in zip(around, lab) if isinstance(tx, Text)]
    for dx, dy, _t in around[0]:
        rest = [[t for u, v, t in ns if math.hypot(u - dx, v - dy) <= _SECOND_LEVEL_EMS * size] for ns in around]
        if all(len(r) == 1 for r in rest) and len({id(r[0]) for r in rest}) == len(rest):
            return [((c, f"{name} {r[0].text.strip()}"), tx) for ((c, name), tx), r in zip(lab, rest)]
    return lab


def names_scale(lab: list[NameLabel], pairs: ScaleTicks, numeric: list[Text], orient: Orient,
                 at: float) -> tuple[AxisMap | None, ScaleTicks, NameTicks | None]:
    """(The scale, its labels and the category names) of names found by the
    ticks: month names or dates make a date axis after all; one name at
    every tick none; else a category axis."""
    mi = [month_index(w) if (w := text_of(tx)) else None for _, tx in lab]
    dated = None
    if all(v is not None for v in mi):
        # category labels that are month names: a date axis after all
        items: list[Label] = [text_copy(tx, value=float(v or 0), month=v) for (_, tx), v in zip(lab, mi)]
        mp = ScaleTicks([(t, float(v or 0)) for ((t, _), _), v in zip(lab, mi)],
                        [0.0] * len(lab), items)
        mp = compose_month_axis(mp, numeric, orient, at)
        mm = fit_axis(mp)
        if mm is not None and mm["n"] == len(lab):
            dated = (month_pieces(mm, mp), mp)
    if dated is None:
        dated = date_time_axis(lab)
    if dated is None and len(lab) >= _DATED_MIN and all(getattr(tx, "date", False) and tx.value is not None for _, tx in lab):
        # (dates each, too slanted to be numbers of the ticks: matplotlib's
        # "Jan 2020" ... "Jan 2024" turned 25 degrees - pdf-stress seed
        # 24's b78d024c18d9)
        mp = ScaleTicks([(t, tx.value or 0.0) for (t, _), tx in lab], [0.0] * len(lab), [tx for _, tx in lab])
        mm = fit_axis(mp)
        if mm is not None and mm["n"] == len(lab):
            dated = (mm, mp)
    if dated:
        return dated[0], dated[1], None
    if len(lab) > 1 and len({text_of(tx).strip().lower() for _, tx in lab}) == 1 and \
            len({v for (_t, v), _tx in lab}) == 1 and text_of(lab[0][1]).strip():
        # (one name at every tick is no category axis: categories
        # differ - Seongmin-PhD-036's "W-ORBS" under each of two charts,
        # at the feet of their left axes, taken for ticks; a lone
        # category's one name is its own: icsme22-007)
        return None, pairs, None
    # (the category names - NameTicks; their angles left 0: the
    # reading direction is the scale labels')
    names = LabelPairs.of(lab)
    names.angles = [0.0] * len(lab)
    return nominal_map(lab), pairs, names


_DATED_MIN = 3           # names that are dates: three or more on one scale (7)
_UNREAD_MIN = 3          # unread labels: three ticks or more, evenly spaced
_UNREAD_CELL_FRAC = 0.9  # shapes by a tick 0.9 of a step wide or more are cells, not names (Fuchs_PhD-062)
_UNREAD_EVEN_FRAC = 0.1  # (within 10%)
_UNREAD_REACH_LEN = 4.0  # each mark within 4 tick lengths beyond the axis line and its ticks
_UNREAD_REACH_PT = 12.0  # (or 12 pt)
_UNREAD_REACH_MAX_PT = 24.0  # but never beyond 24 pt (gridlines taken for ticks: 2510.06844v1-028)
_UNREAD_BIG_PT = 30      # its pieces no larger than 30 pt
_UNREAD_MAX_SHAPES = 40  # and a name is at most 40 of them (not a bitmap traced in slivers)


_UNREAD_WORDS_EMS = 2  # words by every tick (within 2 font sizes of the line beyond their own half): names (phd-thesis-048)


def _unread_tick_labels(g: TickGroup, orient: Orient, line: Line, *, page: Page) -> list[NameLabel] | None:
    """Category labels that cannot be read at all: an evenly spaced row of
    ticks on an axis line with no text by them, but under each tick (on the
    side away from the plot) a cluster of small filled shapes - glyph
    outlines too distorted to read (2308.16729-015: ggplot box plots whose
    category names were squashed into slanted slivers).  Each becomes an
    unnamed category, numbered #1, #2, ... as unread outlined names are;
    None unless every tick has one and nothing else stands there."""
    pos = g["pos"]
    if len(pos) < _UNREAD_MIN:
        return None
    sp = even_step(pos, _UNREAD_EVEN_FRAC)
    if sp is None:
        return None
    _alo, _ahi, apos = line
    k = 0 if orient == "x" else 1           # along the axis
    # (words read by every tick are its names, not shapes: phd-thesis-048's
    # method names left of each ggplot panel, its bars right of it taken
    # for slivers of names)
    words = [t for t in page.text_facts.nominal_texts if t.text.strip() and
             parse_number(t.text.strip()) is None]
    # (a slanted word points at its tick with its end nearest the line:
    # electronics-11-03827-016's Excel months "2014-02" ..., turned 45
    # degrees, their middles half a step off)
    def at(t: Label) -> float:
        return label_anchor(t, orient, apos) if is_slanted(t, orient) else t.center[k]

    def off(t: Label) -> float:
        # (a slanted word's nearer edge from the line; else its middle,
        # less half its height)
        b = t.bbox
        if is_slanted(t, orient):
            return min(abs(b[1 - k] - apos), abs(b[3 - k] - apos))
        return abs(t.center[1 - k] - apos) - 0.5 * (b[2 + 1 - k] - b[1 - k])
    if words and all(any(abs(at(t) - q) <= 0.5 * sp and
                         off(t) <= _UNREAD_WORDS_EMS * t.size for t in words) for q in pos):
        return None
    # the plot lies on the side of the line the ticks' far ends do not -
    # or, for ticks pointing in, on theirs: take the side with the marks
    # (no further than 24 pt: 2510.06844v1-028's facet panels, their
    # gridlines taken for ticks 47 pt long, found the markers of the panels
    # below - up to 130 pt away - under every tick, and the panels above
    # took that row of "names" for their x axis)
    reach = min(max(_UNREAD_REACH_LEN * g["len"], _UNREAD_REACH_PT), _UNREAD_REACH_MAX_PT)
    found = None
    index = _small_fills(page)[k]
    cands = index.between(pos[0] - 0.5 * sp, pos[-1] + 0.5 * sp)
    for sign in (-1, 1):
        marks: list[list[Box]] = [[] for _ in pos]
        for b in cands:
            near_edge = b[3 - k] if sign < 0 else b[1 - k]      # the side facing the line
            # (from the ticks' far ends when they point that way)
            start = min(apos, g["lo"]) if sign < 0 else max(apos, g["hi"])
            gap = (start - near_edge) if sign < 0 else (near_edge - start)
            if not 0 < gap <= reach:
                continue
            c = 0.5 * (b[k] + b[k + 2])
            i = nearest_index(pos, c)
            if abs(pos[i] - c) <= 0.5 * sp:
                marks[i].append(b)
        if all(marks) and max(map(len, marks)) <= _UNREAD_MAX_SHAPES:
            # (LogicProbPragSyllogistic_Reasoning-013's traced facets put
            # thousands of slivers by any three ticks)
            found = marks
            break
    if found is None:
        return None
    # (cells filling the spaces between the ticks are no names: Fuchs_PhD-
    # 062's diagram of green grids, each cell as wide as the grid's step,
    # its grid lines taken for ticks)
    if sum(1 for bs in found if union_box(bs)[k + 2] - union_box(bs)[k] >= _UNREAD_CELL_FRAC * sp) * 2 >= len(found):
        return None
    lab: list[NameLabel] = []
    for n, (t, bs) in enumerate(zip(pos, found), 1):
        b = union_box(bs)
        size = max(min(width(b), height(b)), 1.0)
        tx: Blob = Blob(bbox=b, center=(mid_x(b), mid_y(b)), size=above_0(size),
                    value=None, rotated=True, angle=0.0, unread=True, idx=-1,
                    p0=(b[0], b[1]), p1=(b[2], b[1]))
        lab.append(((t, f"#{n}"), tx))
    return lab


_HEAT_ROW_MIN = 3       # a heat map's unnamed rows: three ticks or more
_HEAT_ROW_REACH = 2.0   # its tiles within two tick steps of the axis line
_HEAT_ROW_FIT = 0.25    # each tick within a quarter step of a row's middle
_HEAT_ROW_ROWS = 0.8    # on 80% of the map's rows or more


def _heat_row_labels(g: TickGroup, orient: Orient, line: Line, *, page: Page) -> list[NameLabel] | None:
    """The rows of a heat map ticked but not named (2510.06844v1-047: each
    project's modules, one tick per row left of the first panel of each
    row of the lattice, no label; the user: nominal values can be used): a
    y axis line with three ticks or more, evenly spaced (10%), no text by
    them, beside a heat map (its tiles from within two steps of the line,
    on either side), every tick within a quarter step of the middle of one
    of its rows, on 80% of its rows or more.  Each row an unnamed category,
    numbered #1, #2, ... up the axis as unread names are; None otherwise,
    or when words stand level with half the ticks or more anywhere left of
    the line (the rows named there, a neighbour's names shared)."""
    pos = sorted(g["pos"])
    if orient != "y" or len(pos) < _HEAT_ROW_MIN:
        return None
    sp = even_step(pos, _UNREAD_EVEN_FRAC)
    if sp is None:
        return None
    _alo, _ahi, apos = line
    # (words level with the ticks somewhere left of the line name the rows
    # already: a map sharing its neighbour's y names - 2016syllogisms-
    # indvl-diffs-003's second and third tables)
    named = sum(1 for t in pos if any(tx.bbox[2] <= apos and tx.bbox[1] <= t <= tx.bbox[3]
                                     for tx in page.text_facts.nominal_texts if tx.text.strip()))
    if named * 2 >= len(pos):
        return None
    pt = parts_of(page)
    for block, box in zip(pt.tiles, pt.tile_boxes):
        if min(abs(box[0] - apos), abs(box[2] - apos)) > _HEAT_ROW_REACH * sp or \
                box[1] > pos[0] + sp or box[3] < pos[-1] - sp:
            continue
        rows = sorted({round((r["box"][1] + r["box"][3]) / 2, 2) for r in block})
        merged: list[float] = []
        for c in rows:
            if not merged or c - merged[-1] > _HEAT_ROW_FIT * sp:
                merged.append(c)
        hit = [min(merged, key=lambda c: abs(c - t)) for t in pos]
        if any(abs(c - t) > _HEAT_ROW_FIT * sp for c, t in zip(hit, pos)) or \
                len(set(hit)) < _HEAT_ROW_ROWS * len(merged):
            continue
        lab: list[NameLabel] = []
        for n, t in enumerate(pos, 1):
            b = (apos - 1.0, t - 0.5, apos, t + 0.5)
            tx: Blob = Blob(bbox=b, center=(apos - 0.5, t), size=above_0(1.0),
                        value=None, rotated=False, angle=0.0, unread=True, idx=-1,
                        p0=(b[0], b[1]), p1=(b[2], b[1]))
            lab.append(((t, f"#{n}"), tx))
        return lab
    return None


def _small_fills(page: Page) -> tuple[SortedIndex[Box], SortedIndex[Box]]:
    """The boxes of the page's small filled shapes, filed by their middle
    along x and along y (made once per drawing, kept on the page)."""
    drawn = page.drawn
    paths = drawn.paths

    def build() -> tuple[SortedIndex[Box], SortedIndex[Box]]:
        boxes = []
        for p in paths:
            if not p.fill or p.stroke:
                continue
            pts = [q for sp in p.subpaths for q in vertices(sp)]
            if pts:
                b = bbox_of(pts)
                if max(width(b), height(b)) <= _UNREAD_BIG_PT:
                    boxes.append(b)
        return (SortedIndex(boxes, key=lambda b: mid_x(b)),
                SortedIndex(boxes, key=lambda b: mid_y(b)))
    return page.index.get("small fills by middle", paths, build)
