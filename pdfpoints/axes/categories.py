"""Category axes: rows of words, unread outlines or numbers that fit no
scale under (beside) a line, evenly spaced (which texts: category_labels).
"""

from __future__ import annotations

import bisect
import re
from typing import TYPE_CHECKING, NamedTuple, cast

from ..geometry import median, mid_x, mid_y
from ..model import (
    Axis,
    Box,
    Label,
    Line,
    Orient,
    ScaleTicks,
    Text,
    is_nominal,
    text_copy,
    text_of,
)
from ..parts import parts_of
from ..scales import fit_axis
from .build import axes_from_group
from .category_labels import (
    CAT_GAP_X_EMS,
    CATS_MIN,
    FLUSH_ALIGN_PT,
    ROW_SAME_EMS,
    CatSearch,
    NearLabel,
    joined_words,
    labels_beside,
    lone_name,
    nearest_row_side,
    numbers_between,
    one_per_place,
    unblocked,
    without_caption,
)
from .group_tools import (
    FRAME_MIN_PT,
    LABEL_LEVEL_EMS,
    LINE_TOL_FRAC,
    evenly_spaced,
    fitted_grid,
    is_slanted,
    label_tick_group,
    labels_in_use,
    middles_straighter,
)

if TYPE_CHECKING:
    from ..page import Page


def drop_part_category_axes(axes: list[Axis]) -> list[Axis]:
    """A category axis whose labels are all labels of a longer category axis
    of the same direction is a part of that row on another line (the edge
    of a shaded band across the plot): dropped, so that the row's labels
    stay together (2411.16433v1-066: the lower edge of the green band over
    the last categories of chart B, nearer the labels than the axis line,
    took four of its eight names)."""
    noms = [a for a in axes if is_nominal(a)]
    # (each axis's labels as a set once: BehavioralNetworkScience-319 made
    # them again for every pair, a million times)
    labs = [frozenset(id(tx) for _, tx in a.get("labels", ())) for a in noms]
    drop = set()
    for a, mine in zip(noms, labs):
        if mine and any(b is not a and b["orient"] == a["orient"] and id(b) not in drop and mine < theirs
                        for b, theirs in zip(noms, labs)):
            drop.add(id(a))
    return [a for a in axes if id(a) not in drop] if drop else axes


_SMALL_MIN_PT = 10       # a small multiple's side: 10 pt long or more
_SMALL_ROW_MIN = 3       # in a row of 3 or more
_SMALL_SAME_FRAC = 0.02  # as long within 2%
_SMALL_LEVEL_PT = 0.5    # on one line within 0.5 pt


def small_multiple_lines(lines: list[Line]) -> set[Line]:
    """Lines shorter than a frame side (30 pt) that are the sides of small
    multiples: three or more lines as long (within 2%), on one line (within
    0.5 pt), side by side - 2411.16433v1-066's twelve bar charts, 24 pt
    wide, each with its zero line over its category labels.  Returns a set
    of (lo, hi, pos)."""
    out = set()
    short = sorted((ln for ln in lines if _SMALL_MIN_PT <= ln[1] - ln[0] < FRAME_MIN_PT),
                   key=lambda ln: (ln[2], ln[0]))
    # (looked up by position: discrate-023's thousands of short column
    # edges were each compared with all the others)
    ps = [ln[2] for ln in short]
    for ln in short:
        L = ln[1] - ln[0]
        near = short[bisect.bisect_left(ps, ln[2] - _SMALL_LEVEL_PT):bisect.bisect_right(ps, ln[2] + _SMALL_LEVEL_PT)]
        row = [o for o in near if abs(o[2] - ln[2]) <= _SMALL_LEVEL_PT and
               abs((o[1] - o[0]) - L) <= _SMALL_SAME_FRAC * L]
        row.sort()
        if len(row) >= _SMALL_ROW_MIN and all(b[0] > a[1] for a, b in zip(row, row[1:])):
            out.update(row)
    return out


_TITLE_LEVEL_EMS = 0.5   # a row of labels at one level: their gaps to the line within half a font size
_CAT_LEVEL_EMS = 1.0   # a label level with a text inside the plot: baselines within a font size,
_CAT_NEAR_FRAC = 1 / 3 # that text in the third of the plot nearest the side
_FRAME_SIDE_PT = 1.0   # an axis line within 1 pt of a side of a frame round its labels is no line through it


_LONE_GAP_EMS = 3.0     # 5763139c15a4 (pdf-stress): a lone name within 3 sizes of its line (base R: 2.54)


class _NameRow(NamedTuple):
    """A row of names beside a line: one a place, whether they are slanted,
    one name alone, set flush left (left edge, least gap), and the numbers
    beside the line."""
    cats: list[NearLabel]
    slanted: bool
    lone: bool
    flush: tuple[float, float] | None
    numbers: list[Label]


def _name_row(cs: CatSearch) -> _NameRow | None:
    """The row of names nearest the line, or None (the steps of
    category_label_ticks_axis up to one category a place)."""
    orient, least = cs.orient, cs.least
    near, lone_numbers = labels_beside(cs)
    near = nearest_row_side(cs, near)
    near = unblocked(cs, near)
    near = without_caption(cs, near)
    found = lone_name(cs, near, lone_numbers)
    if found is None:
        return None
    near, lone = found
    if orient == "x" and len(near) > 2:
        near = _without_title_row(near)
    flush = None
    if orient == "y":
        near, flush = _flush_left_column(near, cs.pos)
    if len(near) < least and not lone:
        return None
    slanted = sum(1 for r in near if is_slanted(r[3], orient)) > 0.5 * len(near)
    if slanted:
        near = [r for r in near if is_slanted(r[3], orient)]
    near = joined_words(cs, near, slanted, bool(flush), lone)
    cats = one_per_place(near)
    return _NameRow(cats, slanted, lone, flush, lone_numbers)


def category_label_ticks_axis(orient: Orient, line: Line, axes: list[Axis], debug: bool, *, page: Page, small: bool = False,
                              least: int = CATS_MIN, numbers: bool = False) -> bool:
    """An axis line without tick marks whose category labels mark the
    positions: a row of at least three labels (words, or outlined words that
    cannot be read) beside the line, within its span, evenly spaced; the
    centres of the labels (a label of two lines counts once) are the
    category positions.  `small`: the line is a side of small multiples
    (small_multiple_lines), which may be shorter than an axis otherwise.
    `least`: the fewest labels (two for a facet cell whose neighbours show
    the layout: graphs/facets.py).  `numbers`: numbers are names too (one
    under each group of bars: axes/bar_feet.py).

    The steps: the labels beside the line (labels_beside), its nearest
    row on one side (nearest_row_side), less words cut off by a heading
    (unblocked) and a subfigure caption (without_caption); or one name
    alone (lone_name); less an axis title's row (_without_title_row);
    pieces of words joined (joined_words), one category a place
    (one_per_place), and the tests of a row of names (_category_places).
    (Split from one function of 423 lines, 2026-12-20.)"""
    cs = CatSearch(orient, line, axes, page, least, numbers)
    row = _name_row(cs)
    if orient == "x" and _slanted_under(line, page):
        # (slanted names turned about their middles: by their ends the last
        # may hang past the line, or two change places)
        by_middle = CatSearch(orient, line, axes, page, least, numbers, middles=True)
        mids = _name_row(by_middle)
        if mids is not None and mids.slanted and not mids.lone and middles_straighter(
                [r[0] for r in row.cats] if row else [], [r[0] for r in mids.cats], median(r[2] for r in mids.cats)):
            cs, row = by_middle, mids
    if row is None:
        return False
    cats, slanted, lone, flush, lone_numbers = row
    # (a lone name under its tick may stand further off: base R sets it a
    # line under the tick's end, 2.5 sizes from the box - pdf-stress bundle
    # of 2026-12-15, seed 2, 5763139c15a4)
    between = numbers_between(cs, lone_numbers, cats) if cats else 0.0
    if (len(cats) < least and not lone) or not cats or \
            min(r[1] for r in cats) - between > (_LONE_GAP_EMS if lone else 2) * cats[0][2]:
        return False
    places = _category_places(cs, cats, line, slanted, lone)
    if places is None:
        return False
    g = label_tick_group(line, places, median(r[2] for r in cats), extended=True)
    if cs.middles and len(places) == len(cats):
        # (the names found by their middles, each for its own place:
        # ggplot-hung-names's longest reach over the line)
        g["label_pairs"] = [(c, r[3]) for c, r in zip(places, cats)]
    if between and not slanted and len(places) == len(cats):
        # (the names, not the numbers nearer the line, for the ticks:
        # WRL-98-9-098's CPI row)
        g["label_pairs"] = [(c, r[3]) for c, r in zip(places, cats)]
    if small:
        g["small_multiple"] = True        # (nominal_axis: shorter than 30 pt)
    if flush:
        g["flush_left"] = flush           # (nominal_axis: one row at the column's gap)
    if (least < CATS_MIN or lone) and len(cats) < CATS_MIN:
        # (the labels found here, taken as they are: a facet cell's two
        # slanted names, their ends level at the line - nominal_axis's own
        # test for two names wants their baselines level)
        g["label_pairs"] = list(zip(places, [t for _c, _g, _s, t in cats]))
        g["two_known"] = True
        g["small_multiple"] = True        # (a facet cell may be shorter than an axis)
    return axes_from_group(g, orient, line, [], axes, debug, page=page)


def _slanted_under(line: Line, page: Page) -> bool:
    """Do three slanted labels or more reach the line's span?"""
    lo, hi, pos = line
    slanted = page.index.get("slanted labels", page.text_facts.nominal_labels,
                             lambda: [t for t in page.text_facts.nominal_labels if is_slanted(t, "x")])
    return sum(1 for t in slanted if t.bbox[0] <= hi and lo <= t.bbox[2] and
               max(t.bbox[1] - pos, pos - t.bbox[3]) <= CAT_GAP_X_EMS * t.size) >= CATS_MIN


def _without_title_row(near: list[NearLabel]) -> list[NearLabel]:
    """One label on a farther row, not the second line of a label of the
    row nearest the line, is the axis title under the names:
    BehavioralNetworkScience-303's "Subcorpus", centred between
    "Conspiracy" and "Mainstream", made three evenly spaced categories."""
    g0 = min(r[1] for r in near)
    row0 = [r for r in near if r[1] <= g0 + ROW_SAME_EMS * r[2]]
    rest = [r for r in near if r not in row0]
    if len(rest) == 1 and len(row0) >= 2 and not any(
            q[3].bbox[0] <= rest[0][0] <= q[3].bbox[2] for q in row0):
        return row0
    return near


_ON_BAR_FRAC = 0.25      # a name centred on its bar: within a quarter of the bar's width of its middle (WRL-98-9-098: 0.0)
_BAR_FOOT_PT = 1.0       # a bar standing on the line: its foot within 1 pt of it (WRL-98-9-098: 0.0)


def _on_bars(cs: CatSearch, places: list[float]) -> bool:
    """Is every name centred on a filled bar standing on the line?  Bars
    may be set in uneven groups, their names with them (WRL-98-9-098's
    OLTP, six DSS queries and AV, 33 pt apart at the group's ends, 19.8 pt
    within it)."""
    if cs.orient != "x" or len(places) < 2:
        return False
    pos, lo, hi = cs.pos, cs.lo, cs.hi
    # (bars on this line, within its span: s10664-023-10339-2-027's "#3"
    # stood over a bar of the chart beside)
    feet = [b for r in parts_of(cs.page).rects if r["filled"]
            for b in (r["box"],)
            if min(abs(b[1] - pos), abs(b[3] - pos)) <= _BAR_FOOT_PT and lo <= (b[0] + b[2]) / 2 <= hi]
    under = [next((k for k, b in enumerate(feet) if abs(c - (b[0] + b[2]) / 2) <= _ON_BAR_FRAC * (b[2] - b[0])), None)
             for c in places]
    return None not in under and len(set(under)) == len(under)


_TICKS_ON_MIN = 2       # two or more under the middles, more than under the ends (2505.12925v1-009)
_TICK_ON_PT = 1.0   # a tick mark on a place: within 1 pt of it, touching the line (2505.12925v1-009: 0.0)


def _ticks_on(places: list[float], line: Line, page: Page) -> int:
    """How many of the places have an upright stroke touching the x axis
    line at them (a tick mark, or a whisker standing on it), no side of a
    rectangle."""
    pos = line[2]
    # (not a bar's side: Seongmin-PhD-036's R barplot, its bars' edges on
    # the line between slanted names)
    sides = sorted(x for r in parts_of(page).rects for x in (r["box"][0], r["box"][2]))
    ups = [u for u in page.axis_facts.all_lines[1]
           if not any(abs(x - u[2]) <= _TICK_ON_PT for x in sides[bisect.bisect_left(sides, u[2] - _TICK_ON_PT):
                                                                bisect.bisect_right(sides, u[2] + _TICK_ON_PT)])]
    return sum(1 for c in places if any(abs(u[2] - c) <= _TICK_ON_PT and u[0] - _TICK_ON_PT <= pos <= u[1] + _TICK_ON_PT
                                        for u in ups))


def _category_places(cs: CatSearch, cats: list[NearLabel], line: Line, slanted: bool, lone: bool) -> list[float] | None:
    """The categories' places along the line, when the names make an axis
    (not a note beside a plot, not a framed legend; evenly spaced, or
    fitted to a grid when slanted); else None."""
    k, orient, page = cs.k, cs.orient, cs.page
    places = [r[0] for r in cats]
    # beside a plot that has a numeric y axis, words level with text inside
    # the plot near that side are a note set beside it, no second axis: its
    # lines stand level with the legend's (Memory systems_cacheDRAMdisk-602's
    # "tRC = 60 ns", "8B wide channel", "Burst Length = 8" beside the right
    # side, level with "Filled ...", "Outline ...", "close-F-1-8" inside;
    # no tick marks).  A horizontal bar chart's names may be level with
    # value labels in its bars, but its y axis is the category axis
    if orient == "y" and _level_with_plot_text(cats, cs.boxes, line, page):
        return None
    # words framed all round, apart from the line (it one side of the
    # frame, or outside it), are a legend or note box:
    # 418878main_FSWC_Final_Report-031's list of missions ("1969 Mariner-6
    # (30)" ... "1989 ISS (1.5M)") boxed right of its plot made a nominal
    # right axis on the plot's side and a second graph on the box's
    if _framed_words([t for _c, _g, _s, t in cats], orient, line, page):
        return None
    if slanted and not (lone and len(places) == 1):
        # (a lone name keeps the place lone_at gave it: one place fits no grid)
        # the ends of slanted words wander with their last letters (0.36 to
        # 1.06 pt in 3485513-020): evenly spaced positions fitted to them,
        # each end within 15% of a step of its place
        fitted = fitted_grid(places)
        middles = fitted_grid([0.5 * (t.bbox[k] + t.bbox[k + 2]) for _c, _g, _s, t in cats])
        # (labels of one length fit both: the middles when more tick
        # marks stand on them - 2505.12925v1-009's bins "0.45-0.50" ...,
        # turned 45 degrees about their middles, ticks under the boxes)
        if fitted is not None and middles is not None and \
                _ticks_on(middles, line, page) >= max(_TICKS_ON_MIN, _ticks_on(fitted, line, page) + 1):
            fitted = middles
        if fitted is None:
            # names turned about their middles (matplotlib's ha="center")
            # point at their categories with their middles, their ends as
            # uneven as their lengths: 2604.20779v1-027's "Expert
            # Nitpicker" ... "Mind Changer", turned 30 degrees
            fitted = fitted_grid([0.5 * (t.bbox[k] + t.bbox[k + 2]) for _c, _g, _s, t in cats])
        if fitted is None:
            return None
        return fitted
    if not evenly_spaced(places) and not _on_bars(cs, places):
        return None
    return places


def _framed_words(texts: list[Label], orient: Orient, line: Line, page: Page) -> bool:
    """Do the labels all lie inside one frame (stroked, or an outline drawn
    as a filled band) that the line does not run through - the line one of
    its sides, or outside it?  Words boxed apart from the line are a legend
    or a note, not its labels."""
    lo, hi, pos = line
    pt = parts_of(page)
    cs = [(mid_x(t.bbox), mid_y(t.bbox)) for t in texts]
    # (stroked frames, and outlines drawn as filled bands: the mission list's)
    for x0, y0, x1, y1 in [r["box"] for r in pt.frames] + list(pt.rings):
        if not all(x0 <= cx <= x1 and y0 <= cy <= y1 for cx, cy in cs):
            continue
        a0, a1, b0, b1 = (x0, x1, y0, y1) if orient == "y" else (y0, y1, x0, x1)
        if a0 + _FRAME_SIDE_PT < pos < a1 - _FRAME_SIDE_PT and min(hi, b1) > max(lo, b0):
            continue             # the line runs through the frame with its labels
        return True
    return False


def _level_with_plot_text(cats: list[NearLabel], boxes: list[Box], line: Line, page: Page) -> bool:
    """Every label level (baselines within a font size) with a text inside
    the plot whose side the line is (a box of a numeric x and numeric y
    axis, the line one of its vertical sides, along its span), that text
    in the third of the plot nearest the side."""
    lo, hi, pos = line
    tol = max(1.0, LINE_TOL_FRAC * (hi - lo))
    sides = [bx for bx in boxes
             if min(abs(pos - bx[0]), abs(pos - bx[2])) <= tol and bx[1] - tol <= lo and hi <= bx[3] + tol]
    if not sides:
        return False
    # (texts in the third of the plot nearest the side)
    inside = [t.bbox[1] for t in page.text_facts.nominal_labels
              if any(y0 < mid_y(t.bbox) < y1 and x0 < t.bbox[0] and t.bbox[2] < x1 and
                     min(abs(pos - t.bbox[0]), abs(pos - t.bbox[2])) <= _CAT_NEAR_FRAC * (x1 - x0)
                     for x0, y0, x1, y1 in sides)]
    return bool(inside) and all(
        any(abs(t.bbox[1] - y) <= _CAT_LEVEL_EMS * size for y in inside) for _c, _gap, size, t in cats)


_FLUSH_GAP_EMS = 4  # a flush column within 4 font sizes of its axis
_FLUSH_MIN = 3      # of 3 labels or more


def _flush_left_column(near: list[NearLabel], pos: float) -> tuple[list[NearLabel], tuple[float, float] | None]:
    """Category labels of a y axis: those within 4 text sizes of the line,
    and labels set flush left in a column with them (2020.01.30.927558.
    full-026: model names left of horizontal bars, "M-Avg, ε=KL(Δ)×n"
    reaching the axis, "IIAB, ε=|Δ|" ending 40 pt short): three or more
    labels on the line's left whose left edges agree within 1 pt, evenly
    spaced, one of them within 4 text sizes of the line, all count, one
    name per line.  Returns the labels and (left edge, the column's least
    gap), or None if there is no such column."""
    close = [r for r in near if r[1] <= _FLUSH_GAP_EMS * r[2]]
    left = [r for r in near if r[3].bbox[2] <= pos + 1.0]
    keep = {id(r) for r in close}
    flush: tuple[float, float] | None = None
    for r in close:
        col = [o for o in left if abs(o[3].bbox[0] - r[3].bbox[0]) <= FLUSH_ALIGN_PT]
        # (evenly spaced, one name per line: lines of two-line labels
        # are closer together than their categories)
        if len(col) >= _FLUSH_MIN and evenly_spaced(sorted(o[3].center[1] for o in col)):
            keep.update(id(o) for o in col)
            flush = (r[3].bbox[0], min(o[1] for o in col))
    return [r for r in near if id(r) in keep], flush


_NUMCAT_GAP_EMS = 4     # number categories within 4 font sizes of the axis
_NUMCAT_ROW_MIN = 4     # a row of 4 numbers or more
_SECOND_ROW_EMS = 1.8   # a second row within 1.8 font sizes
_SECOND_ROW_FRAC = 0.8  # its gaps 80% of its labels


_NUMCAT_TURN_DEG = 15  # number categories turned a quarter turn: within 15 degrees of 90


_GROUP_CENTRE_FRAC = 0.2  # a group's middle within 0.2 of the groups' spacing of its name (RankPseudo-RankIndependentObs-282)


def grouped_category_ticks_axis(orient: Orient, line: Line, axes: list[Axis], debug: bool, *, page: Page) -> bool:
    """An x axis line without tick marks named in two rows: an inner row
    naming the categories, the same names over again in every group, and
    an outer row naming the groups, each name centred on its group
    (RankPseudo-RankIndependentObs-282's box plots by dose and sex: M F
    M F ... just above the line, inside the plot, P D1 ... D4 under it).
    Both rows lie within 4 label sizes of the line, on either side; the
    inner row's labels are as many as two or more for each group name.
    The inner labels' centres are the category positions, each named by
    its two labels ("P,M", to keep the categories apart), written apart:
    the inner label as the category, the outer one in the group column
    (the user asked for each value in its own column)."""
    if orient != "x":
        return False
    lo, hi, pos = line
    tol = max(1.0, LINE_TOL_FRAC * (hi - lo))
    taken = labels_in_use(axes)
    near: list[Label] = []
    for t in page.text_facts.nominal_labels:
        b, size = t.bbox, t.size
        # (numbers too, for the inner row only: WRL-98-9-012's line sizes
        # 32 64 128 256 under every group of bars, the workloads under them)
        if id(t) in taken or t.rotated or not (re.search(r"[A-Za-z]", text_of(t)) or t.value is not None):
            continue
        gap = max(b[1] - pos, pos - b[3])
        if lo - tol <= mid_x(b) <= hi + tol and 0 <= gap <= CAT_GAP_X_EMS * size:
            near.append(t)
    # rows of labels by baseline
    rows: list[list[Label]] = []
    for t in sorted(near, key=lambda t: t.bbox[1]):
        if rows and abs(rows[-1][0].bbox[1] - t.bbox[1]) <= LABEL_LEVEL_EMS * t.size:
            rows[-1].append(t)
        else:
            rows.append([t])
    for inner in rows:
        for outer in rows:
            if outer is inner or len(outer) < 2 or len(inner) < 2 * len(outer) or len(inner) % len(outer) or \
                    not all(re.search(r"[A-Za-z]", text_of(t)) for t in outer):
                continue
            ins = sorted(inner, key=lambda t: mid_x(t.bbox))
            outs = sorted(outer, key=lambda t: mid_x(t.bbox))
            oc = [mid_x(t.bbox) for t in outs]
            if len(oc) > 2 and not evenly_spaced(oc):
                continue
            step = median([b - a for a, b in zip(oc, oc[1:])])
            m = len(ins) // len(outs)
            groups = [ins[i * m:(i + 1) * m] for i in range(len(outs))]
            names = [[text_of(t).strip() for t in grp] for grp in groups]
            # (the same names in every group, each group narrower than the
            # groups' spacing and centred on its name)
            if any(n != names[0] for n in names) or any(
                    mid_x(grp[-1].bbox) - mid_x(grp[0].bbox) >= step or
                    abs(median([mid_x(t.bbox) for t in grp]) - c) > _GROUP_CENTRE_FRAC * step
                    for grp, c in zip(groups, oc)):
                continue
            if _framed_words(ins + outs, orient, line, page):
                continue
            lower_inner = inner[0].bbox[1] < outer[0].bbox[1]
            pairs: list[tuple[float, Label]] = []
            for grp, o in zip(groups, outs):
                for t in grp:
                    low, up = (t, o) if lower_inner else (o, t)
                    # (every label here is read text: words were asked for)
                    label = text_copy(t, text=f"{text_of(low).strip()},{text_of(up).strip()}")
                    # (written apart: the group's name in the group column)
                    label.group_name = (text_of(o).strip(), text_of(t).strip())
                    label.pieces = [cast("Text", t), cast("Text", o)]   # (both rows in use: labels_in_use)
                    pairs.append((mid_x(t.bbox), label))
            g = label_tick_group(line, [c for c, _ in pairs], median(t.size for t in ins),
                                 extended=True)
            g["label_pairs"] = pairs
            return axes_from_group(g, orient, line, [], axes, debug, page=page)
    return False


def number_category_ticks_axis(orient: Orient, line: Line, axes: list[Axis], debug: bool, *, page: Page) -> bool:
    """An x axis line without tick marks whose labels are numbers that
    follow no scale: categories named by numbers (Memory_systems_cacheDRAMdisk-051's
    PERL chart: system bandwidths 0.1, 0.2, 0.4 ... 25.6, each centred under
    its group of bars, unevenly spaced).  A row of four or more level
    numbers beside the line (within 2 label sizes, one baseline), within
    its span, rising along it (or codes: whole numbers of one number of
    digits, all different, in any order), not fitting a linear or log scale; their
    centres are the category positions.  A second row just below (within
    1.8 label sizes) whose labels fall one in each gap of the first's (80%
    of them or more) is merged with it: labels set alternately in two rows
    (VaskeBeaman2006-Lessonslearned-003: 1 3 5 ... over 2 4 6 ...)."""
    if orient != "x":
        return False
    lo, hi, pos = line
    tol = max(1.0, LINE_TOL_FRAC * (hi - lo))
    taken = labels_in_use(axes)
    found: list[tuple[float, Label, float]] = []   # (centre, label, gap from the line)
    # (labels turned a quarter turn count too, read up or down the page,
    # their end nearest the line level: 2605.17119v1-005's size bins 8,
    # 16 ... 4096 under its bars)
    def quarter(t: Label) -> bool:
        return bool(t.rotated) and abs(abs(t.angle) - 90) <= _NUMCAT_TURN_DEG

    def level(t: Label) -> float:
        return t.bbox[3] if quarter(t) else t.bbox[1]
    for t in page.text_facts.nominal_labels:
        v = t.value
        if v is None or (t.rotated and not quarter(t)) or t.date or id(t) in taken:
            continue
        b, size = t.bbox, t.size
        gap = max(b[1] - pos, pos - b[3])
        c = mid_x(b)
        if lo - tol <= c <= hi + tol and 0 <= gap <= _NUMCAT_GAP_EMS * size and b[3] <= pos + 0.5 * size:
            found.append((c, t, gap))
    if len({quarter(t) for _, t, _g in found}) > 1:
        found = [r for r in found if quarter(r[1]) == (sum(quarter(q[1]) for q in found) * 2 > len(found))]  # whole numbers
    # (the first row within 2 label sizes of the line; a second further)
    if sum(1 for r in found if r[2] <= 2 * r[1].size) < 2:
        return False
    row: list[tuple[float, Label]] = [(c, t) for c, t, _ in found]
    # rows of labels by baseline, the nearest the line first
    rows: list[tuple[float, list[tuple[float, Label]]]] = []   # (level, its labels)
    for r in sorted(row, key=lambda r: -level(r[1])):
        if rows and abs(rows[-1][0] - level(r[1])) <= LABEL_LEVEL_EMS * r[1].size:
            rows[-1][1].append(r)
        else:
            rows.append((level(r[1]), [r]))
    level_rows = [rw for rw in rows if max(rw[1][0][1].bbox[1] - pos, pos - rw[1][0][1].bbox[3])
            <= 2 * rw[1][0][1].size]
    if not level_rows:
        return False
    first = max(level_rows, key=lambda rw: len(rw[1]))
    row = sorted(first[1], key=lambda r: r[0])
    # a second row just below whose labels fall in the first row's gaps,
    # alternating with them (labels too crowded for one row: 1 3 5 ... over
    # 2 4 6 ..., VaskeBeaman2006-Lessonslearned-003's right-hand charts)
    below = [rw for rw in rows if rw is not first and
             0 < first[0] - rw[0] <= _SECOND_ROW_EMS * median(t.size for _, t in row)]
    if below and len(row) >= 2:
        second = sorted(max(below, key=lambda rw: len(rw[1]))[1], key=lambda r: r[0])
        cs = [c for c, _ in row]
        gaps = [k for c, _ in second for k in range(len(cs) - 1) if cs[k] < c < cs[k + 1]]
        if len(second) >= 2 and len(gaps) >= _SECOND_ROW_FRAC * len(second) and len(set(gaps)) == len(gaps):
            row = sorted(row + second, key=lambda r: r[0])
    if len(row) < _NUMCAT_ROW_MIN:
        return False
    # a label drawn turned upside down among upright ones (S1383762124002030
    # page 7: the "7" of 1, 7, 18, 29 ... read as "6") is a misreading
    # that makes a scale look uneven: no categories then
    if any(abs(t.angle % 360 - 180) < 1 for _, t in row):
        return False
    vals = [t.value or 0.0 for _, t in row]    # (every value is set: those without were passed over)
    # (or codes in any order: whole numbers of one number of digits -
    # BayesianModelsCog_ReverseEngMind-445's figure codes 424, 224, 324, 514)
    words = [text_of(t).strip() for _, t in row]
    codes = all(w.isdigit() for w in words) and len({len(w) for w in words}) == 1 and len(set(words)) == len(words)
    if not codes and any(q <= p for p, q in zip(vals, vals[1:])):
        return False
    pairs = ScaleTicks([(c, v) for c, t in row if (v := t.value) is not None], [0.0] * len(row), [t for _, t in row])
    m = fit_axis(pairs)
    if m is not None and m["n"] == len(row):
        return False                     # a scale after all (not this rule's)
    if _framed_words([t for _, t in row], orient, line, page):
        return False                     # a legend or note box (_framed_words)
    g = label_tick_group(line, [c for c, _ in row], median(t.size for _, t in row),
                          extended=True)
    g["label_pairs"] = list(row)
    n0 = len(axes)
    ok = axes_from_group(g, orient, line, [], axes, debug, page=page)
    for a in axes[n0:]:
        a["number_categories"] = True
    return ok
