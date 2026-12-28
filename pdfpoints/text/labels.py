"""Tick labels: pairing ticks with the label texts beyond them, and
category names (names of several lines: label_lines; a legend's words and
running text, no labels: keyed_labels; labels two axes claim:
shared_labels).  (Turning the
labels into a scale - linear, log, months and years, durations - is
scales.py's.)
"""

from __future__ import annotations

import bisect
import math
import sys
from typing import TYPE_CHECKING, NamedTuple

from ..geometry import (
    exact_sum,
    median,
    mid_x,
    mid_y,
)
from ..model import (
    Label,
    Line,
    NameLabel,
    Orient,
    Point,
    Pt,
    TickGroup,
    centres_of,
    resolve_named_tuple,
    text_of,
)
from ..normalise.outlined_text.common import readable as outline_readable
from ..parse import parse_number
from ..parts import map_boxes, parts_of
from ..scales import fit_axis
from .axis_notes import ScaleNote
from .keyed_labels import in_prose, marker_keyed, prose_lines
from .label_lines import (
    Placed,
    join_block_lines,
    join_second_lines,
    joined_word_runs,
    words_on_places,
)
from .tick_labels import ANCHOR_UP, SIDEWAYS_DEG, SLANT_DEG

if TYPE_CHECKING:
    from ..page import Page


_GG_GREY = 0.302         # ggplot2's axis text, grey30 (0.3 through tikz)
_GG_GREY_OFF = 0.004     # within 0.004
_GG_ANCHOR_UP = 0.76     # its slanted labels (hjust = 1, vjust = 1) hang from their top right corner: pdf-stress seeds 18, 20 and 21, 0.67 to 0.86 of their size up (04fe5ee13971: 0.86)


def label_anchor(tx: Label, orient: Orient, axis_pos: float) -> float:
    """Coordinate along the axis that a (possibly slanted) label points at:
    the end of the text nearest to the axis line."""
    i = 0 if orient == "x" else 1
    if centres_of(tx):                     # outlined word: nearest glyph
        c = min(centres_of(tx), key=lambda c: abs(c[1 - i] - axis_pos))
        return c[i]
    ang = abs(tx.angle) % 180
    if orient == "x" and tx.rotated and abs(ang - 90) <= SLANT_DEG:
        return tx.center[i]             # upright text: centred on its tick
    if orient == "y" and tx.rotated and abs(ang - 90) <= SLANT_DEG:
        # (text along a y axis: centred on its tick too - its two ends are
        # as near the line, the top one taken: 2604.07769v1-006's heat map
        # rows CP20B ... CP100B, set between the ticks)
        return tx.center[i]
    if (orient == "x" and tx.rotated) or (orient == "y" and abs(ang - 90) < SIDEWAYS_DEG and tx.rotated):
        p0, p1 = tx.p0, tx.p1
        end = p0 if abs(p0[1 - i] - axis_pos) < abs(p1[1 - i] - axis_pos) else p1
        # the middle of the text's end, not its baseline end: 0.35 em up
        # (3485513-020's labels slanted 60 degrees point 0.9 pt nearer
        # their columns of points)
        up = tx.up                  # (a Text's: a Blob has none)
        if up is not None and (up[0] or up[1]):
            n = math.hypot(up[0], up[1])
            by_top = orient == "x" and _gg_grey(tx)
            return float(end[i] + up[i] / n * (_GG_ANCHOR_UP if by_top else ANCHOR_UP) * tx.size)
        return end[i]
    return tx.center[i]


def _gg_grey(tx: Label) -> bool:
    """Is a label in ggplot2's grey?  Its turned labels are hung by their
    top, not by their middle height."""
    rgb = tx.rgb
    return rgb is not None and all(abs(v - _GG_GREY) <= _GG_GREY_OFF for v in rgb)


def label_middle(tx: Label) -> float:
    """The x a slanted label turned about its middle marks: its box's
    middle, or the middle of its upper edge in ggplot2's grey
    (ggplot-hung-numbers: 2.4 pt nearer its places)."""
    up = tx.up
    if _gg_grey(tx) and up is not None and (up[0] or up[1]):
        return mid_x(tx.bbox) + up[0] / math.hypot(up[0], up[1]) * (_GG_ANCHOR_UP - ANCHOR_UP) * tx.size
    return mid_x(tx.bbox)


_FLUSH_MIN = 3        # a flush column has 3 labels or more
_FLUSH_GAP_EMS = 25   # within 25 font sizes of its axis
_FLUSH_ON_TICK = 0.3  # its labels on ticks within 0.3 of the spacing
_FLUSH_NEAR_EMS = 4   # one of them within 4 font sizes
_FLUSH_RAGGED = 0.6   # right ends ragged by over 0.6 of a font size


def _flush_column(apos: float, places: list[float], *, page: Page) -> Point | None:
    """(left edge, least gap) of y category labels set flush left beside a
    y axis line at `apos` with ticks at `places`, or None: three or more
    labels left of the line, each level with a tick (within 0.3 of the
    ticks' spacing), within 25 text sizes of the line, whose left edges
    agree within 2 pt (" IIAB, ε=|Δ|" starts 1.7 pt in), one of them within 4 text sizes of the line, their
    distances from it differing by more than 0.6 of a size
    (2020.01.30.927558.full-048: the model names beside the heat map's 12
    ticks, "IIAB, ε=|Δ|" ending 35 pt short of them)."""
    if len(places) < _FLUSH_MIN:
        return None
    ps = sorted(places)
    spacing = min(b - a for a, b in zip(ps, ps[1:]))
    cands = []
    for tx in page.text_facts.nominal_labels:
        b = tx.bbox
        sz = tx.size
        gap = apos - b[2]
        if not -1.0 <= gap <= _FLUSH_GAP_EMS * sz:
            continue
        c = mid_y(b)
        if min(abs(c - p) for p in ps) <= _FLUSH_ON_TICK * spacing:
            cands.append((b[0], gap, sz))
    best = None
    for x0, _, _ in cands:
        col = [r for r in cands if abs(r[0] - x0) <= 2.0]
        # (their distances from the line differing by more than 0.6 of a
        # size: the one row at one distance would not take them)
        if len(col) >= _FLUSH_MIN and any(r[1] <= _FLUSH_NEAR_EMS * r[2] for r in col) and \
                max(r[1] for r in col) - min(r[1] for r in col) > _FLUSH_RAGGED * median(r[2] for r in col) and \
                (best is None or len(col) > len(best)):
            best = col
    if not best:
        return None
    return (median(r[0] for r in best), min(r[1] for r in best))


_NOM_REACH_LO = 0.3      # category labels from 0.3 of a font size inside
_NOM_REACH_EMS = 4       # to 4 font sizes outside the axis
_NOM_OVER_EMS = 0.5    # (names known to lie beyond the line may cross it by half a size)
_SLANTED_ROW_MIN = 3   # a row of three slanted names or more (ed3c4f3318e6: 7)
_END_GAPS_MIN = 5      # pdf-stress seed 20, ed3c4f3318e6: a row of 6 ticks or more with its frame's sides (9)
_END_GAP_FRAC = 0.55   # each half a step off the outer ticks (0.5)
_NOM_ON_TICK = 0.3       # a label on a tick within 0.3 of the spacing or font size
_NOM_ANCHOR_EMS = 1.0    # (its anchor within a font size of its box along the axis: ESEUR page 308)
_NOM_ROW_SIZE = 0.25     # labels of a row: sizes within 25%
_NOM_UNREAD_PLACES = 5   # unread words by their height in a row of 5 places or more (zheng-phd-129: 10)
_NOM_ROW_GAP = 0.6       # rows within 0.6 of the median size
_END_TICK_PT = 0.5       # a tick at an axis end: within 0.5 pt
_NOM_MIN_PLACES = 0.6    # labels on 60% of the places
_GAP_FILL_MIN = 4        # a run of ticks filled and extended: four or more (3030207.3030221-007: 28; table (d)'s rows, 5)
_GAP_FILL_K = 3          # a gap of up to three steps (3030207.3030221-007)
_GAP_FILL_FRAC = 0.05    # each gap a whole number of steps within 5% (3030207.3030221-007)
_GAP_FILL_ONES = 0.6     # most gaps (60%) one step (3030207.3030221-007: 21 of 27)
_NOM_MIDDLE_FIT = 0.25   # slanted names by their middles: each within a quarter step of its tick (2016syllogisms-indvl-diffs-003: up to 0.21, "NVC")
_NOM_SIDE = 0.8          # labels mostly on one side: 80%
_NOM_FRACTION_STEP = 20  # coverage compared in steps of 1/20
_NOM_COVERED = 0.85      # candidate rows both covering 85% of places
_NOM_SPREAD = 0.5        # gaps within half of each other
_NOM_MIN = 3             # a category axis has 3 labels or more
_NOM_MIN_LENGTH_PT = 30  # and is 30 pt long or more
_NOM_MIN_GAP_PT = 3.0    # labels 3 pt apart or more
_NOM_INNER = 0.8         # labels for 80% of the inner ticks
_NOM_TWO_CENTRE = 0.5    # two names on the only two ticks: each within half a font size of its tick
_END_PLACE_FRAC = 0.25  # a place between the last tick and the axis end: the end a spacing away, within 25%
_END_PLACE_FULL = 0.8   # when names fill 80% of the places between the ticks
_END_PLACE_ROW = 5      # of five places or more
_END_BOTH_FRAC = 0.1    # AnalAppTypeDomainProductivity-133: both ends a spacing beyond the outer ticks, within 10% (61.2 and 57.5 pt for 57.6)
_END_BOTH_CELLS = 3     # (a name in every cell, three or more)
_NOM_TWO_GRID = 0        # two names on grid lines standing in for ticks: no category axis (1: they may be)


_NOM_SCALE_MIN = 3   # three fractions or more on a scale beside a heat map are its scale (2610.03095v1-019)


_FACET_EDGE_PT = 4.0  # an axis on a panel's side: within 4 pt of it (a tick's length)
_FACET_PANELS = 3    # among three panels or more of one colour, sides level


def facet_side(orient: Orient, apos: float, ticks: list[float], *, page: Page) -> bool:
    """Does an axis lie along the side of a facet panel - a light block among
    three or more of its colour (or a frame among three or more frames)
    whose sides along the axis line up (a stack
    of panels for a y axis, a row for an x axis) - with its ticks within
    it?  A free-space facet's panel holds few categories in a short stretch:
    ggplot2's facet_grid(space = "free"), three car models in 23 pt
    (gg-tests, ggplot2 3.4.4's "align facet labels")."""
    if not ticks:
        return False
    across = 1 if orient == "x" else 0          # (the axis's position: y for an x axis)
    along = 1 - across
    pt = parts_of(page)
    for rects in [*pt.light_rects.values(), [r["box"] for r in pt.frames]]:
        if len(rects) < _FACET_PANELS:
            continue
        for r in rects:
            if not (r[along] - 1.0 <= min(ticks) and max(ticks) <= r[along + 2] + 1.0):
                continue
            if min(abs(apos - r[across]), abs(apos - r[across + 2])) > _FACET_EDGE_PT:
                continue
            same = [q for q in rects if abs(q[across] - r[across]) <= 1.0 and abs(q[across + 2] - r[across + 2]) <= 1.0]
            if len(same) >= _FACET_PANELS:
                return True
    return False


class _Cand(NamedTuple):
    """A candidate pairing of a place with a label."""
    off: float        # off centre by this much
    place: int        # the place's index
    label: int        # the label's index
    gap: Pt        # its distance from the axis line
    size: float       # the label's size


resolve_named_tuple(_Cand, globals())


# a layout of names: (its key, the pairs, "on" or "between" the ticks, places)
_Layout = tuple[tuple[float, float], list[Placed], str, int]


class _NominalSearch:
    """What the search for an axis's category names keeps: the tick group
    (with its column of flush-left labels, once found), the axis's side and
    line, its ticks, the page's heat-map blocks and the page."""

    __slots__ = ("ahi", "alo", "apos", "g", "maps", "orient", "page", "ticks")

    def __init__(self, g: TickGroup, orient: Orient, line: Line, page: Page) -> None:
        self.g, self.orient, self.page = g, orient, page
        self.alo, self.ahi, self.apos = line
        self.ticks = g["pos"]
        self.maps = map_boxes(page)


def nominal_axis(g: TickGroup, orient: Orient, line: Line | None, debug: bool, *, page: Page) -> list[NameLabel] | None:
    """Ticks labelled with words (category names): the axis maps a position
    to the label of the nearest category.  Categories sit at the ticks or,
    as in Excel, midway between ticks that separate them.  Labels that
    cannot be read (text drawn as outlines) are numbered #1, #2, ... in
    axis order.  The steps: the layout that names more of its places, on
    or between the ticks (_best_layout, each by _match_places), refined
    (_slanted_middles, _filled_gaps, _end_places, _between_ends), tested as
    a row of names (_accepted_pairs) and named (_named_labels).  (Split
    from one function of 402 lines, 2026-12-20.)"""
    # (one position only with its label known: a lone category centred on
    # the line - axes.categories.category_label_ticks_axis, icsme22-007)
    if line is None or (len(g["pos"]) < 2 and len(g.get("label_pairs") or ()) != 1):
        return None
    ns = _NominalSearch(g, orient, line, page)
    if orient == "y" and not g.get("flush_left"):
        fl = _flush_column(ns.apos, ns.ticks, page=page)
        if fl:
            ns.g = {**g, "flush_left": fl}
    best, n_on = _best_layout(ns)
    best = _slanted_middles(ns, best, n_on)
    best = _name_for_each(ns, best)
    best = _filled_gaps(ns, best)
    best = _end_places(ns, best)
    best = _between_ends(ns, best)
    best = _as_many_as_ticks(ns, best)
    if ns.g.get("label_pairs"):
        # the labels are known: one at each position (axes.
        # number_category_ticks_axis, two alternating rows merged - too
        # close together to be matched again: VaskeBeaman2006-Lessonslearned-003)
        lp = ns.g["label_pairs"]
        best = ((1.0, 0.0), [(c, tx, 0.0) for c, tx in lp], "on", len(lp))
    if best is None:
        return None
    pairs = _accepted_pairs(ns, best)
    if pairs is None:
        return None
    return _named_labels(ns, pairs, best, debug)


def _label_gap(ns: _NominalSearch, tx: Label) -> float:
    """Distance of a label from the axis line (for grid lines standing
    in for ticks: from the nearer end of the grid, the label wholly
    beyond it - the labels may be at the end with no axis line)."""
    g, apos = ns.g, ns.apos
    b = tx.bbox
    lo, hi = (b[1], b[3]) if ns.orient == "x" else (b[0], b[2])
    # (labels set flush left in a column: the column's gap -
    # 2020.01.30.927558.full-026's model names)
    fl = g.get("flush_left")
    if fl and ns.orient == "y" and abs(b[0] - fl[0]) <= 2.0 and hi <= apos + 1.0:
        return fl[1]
    if g["grid"]:
        if hi <= g["lo"]:
            return g["lo"] - hi
        if lo >= g["hi"]:
            return lo - g["hi"]
        return -1e9                       # across the grid: no label of it
    return max(lo - apos, apos - hi)


def _match_places(ns: _NominalSearch, places: list[float], centred: bool = False,
                  edge_row: bool = False) -> list[Placed]:
    """Pair category positions with label candidates beside the axis:
    [(position, text item, off-centre distance)]; `centred`: slanted
    labels by the middles of their boxes, not their ends; `edge_row`:
    their row by their nearer edges, not their middles."""
    if len(places) < 2:
        return []
    labels = words_on_places(ns.page.text_facts.nominal_labels, places, ns.orient, ns.page.text_facts.joined_labels)
    if ns.orient == "y":
        labels = joined_word_runs(labels)
    cands = _place_candidates(ns, places, labels, centred, edge_row)
    if not cands:
        return []
    cands = _one_row(ns, places, labels, cands)
    cands.sort()
    used_t, used_l, pairs = set(), set(), []
    for d, i, j, _gp, _s in cands:
        if i in used_t or j in used_l:
            continue
        used_t.add(i)
        used_l.add(j)
        pairs.append((places[i], labels[j], d))
    return pairs


def _place_candidates(ns: _NominalSearch, places: list[float], labels: list[Label], centred: bool,
                      edge_row: bool) -> list[_Cand]:
    """Each label beside the axis paired with each place it may name."""
    orient, apos, alo, ahi, g = ns.orient, ns.apos, ns.alo, ns.ahi, ns.g
    page = ns.page
    gaps = [b - a for a, b in zip(places, places[1:])]
    # (a heat map's frame sides stand half a step off its outer ticks:
    # pdf-stress seed 20, ed3c4f3318e6)
    if centred and len(gaps) >= _END_GAPS_MIN and max(gaps[0], gaps[-1]) <= _END_GAP_FRAC * min(gaps[1:-1]):
        gaps = gaps[1:-1]
    spacing = min(gaps)
    cands: list[_Cand] = []
    p_lo, p_hi = min(places), max(places)
    k_along = 0 if orient == "x" else 1
    prose = prose_lines(page)
    # (plot frames: names beyond one, across from the axis, are not its
    # own - ESEUR-333's code listing right of the lower figure, read as
    # names of the ticks on the right panel's left side)
    frames = [r["box"] for r in parts_of(page).frames if min(r["w"], r["h"]) >= _NAME_FRAME_MIN_PT] \
        if orient == "y" else []
    for j, tx in enumerate(labels):
        b = tx.bbox
        if frames and any(f[1] <= mid_y(b) <= f[3] and
                          ((apos - 1.0 <= f[0] and f[2] <= b[0] + 1.0) or (b[2] - 1.0 <= f[0] and f[2] <= apos + 1.0))
                          for f in frames):
            continue
        # (a word of a line of prose running on past the axis, three
        # of its words or more beyond the axis's ends, is no name: BayesianModelsCog_ReverseEngMind-114's
        # caption under its bar charts, "shows" and "the" of "Each row
        # shows the three stimuli" taken for two bars' names)
        if orient == "x" and in_prose(tx, alo, ahi, prose):
            continue
        # (a word within a heat map's block of tiles is a cell's value,
        # no name: 10.1515_lingvan-2022-0035-004's last column "29", "0"
        # ... read as the names of the rows - as axes.build's numbers)
        if ns.maps and any(m[0] < tx.center[0] < m[2] and m[1] < tx.center[1] < m[3] for m in ns.maps):
            continue
        s = tx.size
        # (no anchor of a label lies over a font size beyond its box
        # along the axis: one out of reach of every place is none -
        # ESEUR page 308's 19 000 matches each read every label, 11 s)
        reach = max(_NOM_ON_TICK * spacing, _NOM_ON_TICK * s) + _NOM_ANCHOR_EMS * s
        if b[k_along + 2] + reach < p_lo or b[k_along] - reach > p_hi:
            continue
        lo, hi = (b[1], b[3]) if orient == "x" else (b[0], b[2])
        gp = _label_gap(ns, tx)
        side = g.get("label_side")
        if side:
            # names beyond the line, not the bar values inside; a
            # slanted name's corner may cross the line a little
            # (issta21-004: "1-5" ... 0.4 pt over it)
            if (0.5 * (lo + hi) - apos) * side < 0:
                continue
            over = (hi - apos) if side < 0 else (apos - lo)
            if over > _NOM_OVER_EMS * s or gp > _NOM_REACH_EMS * s:
                continue
        elif (lo <= apos <= hi and not g["grid"]) or not (-_NOM_REACH_LO * s <= gp <= _NOM_REACH_EMS * s):
            continue
        # where along the axis the label points (for unreadable outlined
        # words any of its glyphs or ends may be the anchor)
        ancs = [label_anchor(tx, orient, apos)]
        if centred and orient == "x" and tx.rotated and not centres_of(tx) and \
                abs(abs(tx.angle) % 180 - 90) > SLANT_DEG:
            ancs = [0.5 * (b[0] + b[2])]   # (slanted, turned about its middle)
            # (its row by its middle too: names turned about their
            # middles hang to different depths by their lengths -
            # LLMisBoxChocolatesNon-determinis-05's short "APPS", its
            # top 4 pt below its neighbours', left the row)
            if not edge_row:
                gp = abs(0.5 * (b[1] + b[3]) - apos)
        if centres_of(tx) and not tx.glyph:     # short outlined word
            k = 0 if orient == "x" else 1
            ancs += [c[k] for c in centres_of(tx)] + [b[k], b[k + 2]]
        near = max(_NOM_ON_TICK * spacing, _NOM_ON_TICK * s) + 1e-9
        for i in range(bisect.bisect_left(places, min(ancs) - near), bisect.bisect_right(places, max(ancs) + near)):
            d = min(abs(a - places[i]) for a in ancs)
            if d <= near:
                cands.append(_Cand(d, i, j, gp, s))
    # (a row of slanted names holds no level one: a heading over the next
    # row of panels, on the middle tick - ed3c4f3318e6's "Group 2")
    if centred and orient == "x" and len({j for _, _, j, _, _ in cands if labels[j].rotated}) >= _SLANTED_ROW_MIN:
        cands = [c for c in cands if labels[c.label].rotated]
    return cands


def _one_row(ns: _NominalSearch, places: list[float], labels: list[Label], cands: list[_Cand]) -> list[_Cand]:
    """The candidates in the row of names: category labels form one row at
    one distance from the axis, the nearest candidate of each place
    defining it (captions, titles and the inner letters of slanted labels
    lie further away)."""
    orient, apos = ns.orient, ns.apos
    nearest: dict[int, float] = {}
    for _d, i, _j, gp, _s in cands:
        nearest[i] = min(nearest.get(i, gp), gp)
    mg = median(nearest.values())
    ms = median(s for d, i, j, gp, s in cands if abs(gp - nearest[i]) < 1e-9)
    # long names staggered over two rows, alternate places in each
    # (Teaching-disciplined-softdev-008, Fig. 4: "Exercise 2", "Exercise
    # 4" ... on the first row, "Exercise 3", "Exercise 5" ... a line
    # further out): the places whose nearest label lies a line beyond
    # the first row take their labels from the second row
    row2: dict[int, float] = {}
    first = sorted(i for i, gp in nearest.items() if abs(gp - mg) <= _NOM_ROW_GAP * ms)
    far = sorted(i for i, gp in nearest.items() if _NOM_ROW_GAP * ms < gp - mg <= 2.0 * ms)
    if len(first) >= 2 and len(far) >= 2:
        both = sorted(first + far)
        rows = [i in far for i in both]
        if all(a != b for a, b in zip(rows, rows[1:])):
            mg2 = median(nearest[i] for i in far)
            row2 = dict.fromkeys(far, mg2)
    # (an unread outlined word's size is a guess from its box: zheng-
    # phd-129's capitals "EPWIC" and "CADP" measured 8.3 pt, "space"
    # and "userv" 6.1, and the names on four of ten ticks were lost:
    # such a word may be as tall as the row's labels instead)
    kh = 1 if orient == "x" else 0
    mh = median(labels[c.label].bbox[kh + 2] - labels[c.label].bbox[kh] for c in cands)

    def row_size(c: _Cand) -> bool:
        if abs(c.size - ms) <= _NOM_ROW_SIZE * ms:
            return True
        b = labels[c.label].bbox
        # (in a row of five places or more: s10664-023-10339-2-027's
        # rows of two names took a letter's stem among their ticks)
        return len(places) >= _NOM_UNREAD_PLACES and not text_of(labels[c.label]).strip() and \
            abs((b[kh + 2] - b[kh]) - mh) <= _NOM_ROW_SIZE * mh
    cands = [c for c in cands if row_size(c) and
             abs(c.gap - row2.get(c.place, mg)) <= _NOM_ROW_GAP * ms]
    # (unread words on one side of the line: the side of most places'
    # nearest names - Fine_grainedDataSetAndAnalysi-033's middle panel,
    # pieces of its curves drawn as filled slivers, unread "words"
    # inside the plot as near the line as the dates under it, took a
    # place; read names on the other side stay, 2510.06844v1-039's)
    if not ns.g["grid"]:
        ka = 1 if orient == "x" else 0

        def side_of(c: _Cand) -> int:
            b = labels[c.label].bbox
            return 1 if 0.5 * (b[ka] + b[ka + 2]) > apos else -1
        row_sides = [side_of(c) for c in cands if abs(c.gap - nearest[c.place]) < 1e-9]
        major = 1 if sum(row_sides) > 0 else -1 if sum(row_sides) < 0 else 0  # whole numbers
        if major:
            cands = [c for c in cands if side_of(c) == major or text_of(labels[c.label]).strip()]
    return cands


def _best_layout(ns: _NominalSearch) -> tuple[_Layout | None, int]:
    """(The layout of labels at the ticks or (Excel) midway between ticks
    that names the larger share of its places, then the better centred;
    the places on the ticks)."""
    ticks, orient, apos, alo, ahi = ns.ticks, ns.orient, ns.apos, ns.alo, ns.ahi
    on_ticks = _match_places(ns, ticks)
    between = _match_places(ns, [(a + b) / 2 for a, b in zip(ticks, ticks[1:])])
    best: _Layout | None = None
    # (ticks at the ends of the axis line - a frame's sides - carry no
    # category label: 2355585.2355594-006's 31 benchmarks between its
    # panels' sides)
    n_on = len(ticks) - sum(1 for t in ticks if min(abs(t - alo), abs(t - ahi)) <= _END_TICK_PT
                            and not any(abs(t - p) < 1e-9 for p, _, _ in on_ticks))
    for pairs, n_places in ((on_ticks, n_on), (between, len(ticks) - 1)):
        layout = "between" if pairs is between else "on"
        if len(pairs) < max(2, _NOM_MIN_PLACES * n_places):
            continue
        side = [1 if tx.bbox[1 if orient == "x" else 0] > apos else -1 for _, tx, _ in pairs]
        if abs(sum(side)) < _NOM_SIDE * len(side):  # whole numbers
            continue                          # labels on both sides: not a label row
        # (shares within 5% are alike: then the better centred layout -
        # the same page's slanted names, 0.6 pt off their ticks and 1.3 pt
        # off the midpoints)
        key = (math.floor(len(pairs) / n_places * _NOM_FRACTION_STEP + 1e-9) / _NOM_FRACTION_STEP,
               -exact_sum(d for _, _, d in pairs) / len(pairs))
        if best is None:
            best = (key, pairs, layout, n_places)
        elif min(key[0], best[0][0]) >= _NOM_COVERED and \
                min(-key[1], -best[0][1]) <= _NOM_SPREAD * max(-key[1], -best[0][1]):
            # both label most of their places, one less than half as far
            # off centre: that one (an outlined word may be anchored at
            # any of its glyphs, which pairs it loosely with any place)
            if -key[1] < -best[0][1]:
                best = (key, pairs, layout, n_places)
        elif key > best[0]:
            best = (key, pairs, layout, n_places)
    return best, n_on


def _slanted_middles(ns: _NominalSearch, best: _Layout | None, n_on: int) -> _Layout | None:
    """Slanted names turned about their middles, each box's middle on its
    tick, their ends all half a step off (2016syllogisms-indvl-diffs-003:
    names turned 55 degrees on nine cell centres, their top ends between
    the ticks for eight, the first left out): the names by their middles,
    when that places more of them, a name on every tick (not a bar's
    value among them: s10664-022-10192-9-024's "2%"), every one within a
    quarter step.  (Only when the ticks are not all named already: no
    second pass over the page's words for every axis of a book - ESEUR,
    cbook1_2.)"""
    ticks = ns.ticks
    if ns.orient == "x" and len(ticks) >= 2 and (best is None or len(best[1]) < len(ticks)) and \
            any(tx.rotated and abs(abs(tx.angle) % 180 - 90) > SLANT_DEG
                for tx in ns.page.text_facts.nominal_labels):
        mids = _match_places(ns, ticks, centred=True)
        if len(mids) < n_on:
            # (or by their nearer edges: matplotlib's names turned about
            # their middles hang from one level, their middles as deep as
            # their lengths - 2604.20779v1-027's short "Other", its middle
            # 9 pt above the rest)
            edged = _match_places(ns, ticks, centred=True, edge_row=True)
            if len(edged) > len(mids):
                mids = edged
        # (the ticks named: a heat map's frame sides, half a step off its
        # outer ticks, are no names' places - pdf-stress seed 20,
        # ed3c4f3318e6)
        named = sorted(t for t, _, _ in mids)
        step = min((b - a for a, b in zip(named, named[1:])), default=min(b - a for a, b in zip(ticks, ticks[1:])))
        if mids and len(mids) > (len(best[1]) if best is not None else 0) and \
                all(d <= _NOM_MIDDLE_FIT * step for _, _, d in mids) and len(mids) >= n_on:
            best = ((1.0, -exact_sum(d for _, _, d in mids) / len(mids)), mids, "on", n_on)
    return best


_EACH_MIN = 8             # 2355585.2355594-011: a slanted name for each of eight ticks or more (32)
_EACH_OFF_FRAC = 0.5      # its end within half a step of its tick (0.33)
_EACH_SPREAD_FRAC = 0.3   # all off their ticks alike, within 0.3 of a step (0.2)


def _name_for_each(ns: _NominalSearch, best: _Layout | None) -> _Layout | None:
    """Slanted names, read, as many as the ticks: in order, each within half
    a step of its tick and off it as the others are, one name a tick, though
    some stand further off than a name matched alone may (2355585.2355594-
    011's 32 programs at 50 degrees, their ends 1.2 to 3.2 pt before ticks
    9.8 pt apart, 25 of them matched on the ticks and as many between)."""
    ticks = sorted(ns.ticks)
    if ns.orient != "x" or len(ticks) < _EACH_MIN or (best is not None and len(best[1]) >= len(ticks)):
        return best
    step = min(b - a for a, b in zip(ticks, ticks[1:]))
    names: list[tuple[float, Label]] = []
    for tx in ns.page.text_facts.nominal_labels:
        if not (tx.text or "").strip() or not tx.rotated or abs(abs(tx.angle) % 180 - 90) <= SLANT_DEG or \
                not -_NOM_REACH_LO * tx.size <= max(tx.bbox[1] - ns.apos, ns.apos - tx.bbox[3]) <= _NOM_REACH_EMS * tx.size:
            continue                # (beside the line itself: not under the next panel, its ticks grid lines through both)
        at = label_anchor(tx, ns.orient, ns.apos)
        if ticks[0] - step <= at <= ticks[-1] + step:
            names.append((at, tx))
    if len(names) != len(ticks):
        return best
    names.sort(key=lambda q: q[0])
    offs = [at - t for (at, _tx), t in zip(names, ticks)]
    if max(map(abs, offs)) > _EACH_OFF_FRAC * step or max(offs) - min(offs) > _EACH_SPREAD_FRAC * step:
        return best
    return ((1.0, -exact_sum(map(abs, offs)) / len(offs)), [(t, tx, abs(d)) for t, (_at, tx), d in zip(ticks, names, offs)], "on", len(ticks))


def _filled_gaps(ns: _NominalSearch, best: _Layout | None) -> _Layout | None:
    """Names between the ticks of a run with some missing - longer rules in
    their places, taken for ticks of their own - and one step past either
    end where the axis line reaches: 3030207.3030221-007's Excel tables,
    the sizes 100 ... 1M under five columns per scenario, the scenarios'
    rules apart from the cells' lines, and table (d)'s six libraries by
    its four inner row lines; the filled run taken when it names more and
    keeps every name placed."""
    ticks, alo, ahi = ns.ticks, ns.alo, ns.ahi
    if best is not None and best[2] == "between" and len(ticks) >= _GAP_FILL_MIN:
        gaps = [b - a for a, b in zip(ticks, ticks[1:])]
        step = median(gaps)
        ks = [round(d / step) if step > 0 else 0 for d in gaps]
        if step > 0 and all(1 <= k <= _GAP_FILL_K and abs(d - k * step) <= _GAP_FILL_FRAC * step for d, k in zip(gaps, ks)) \
                and sum(1 for k in ks if k == 1) >= _GAP_FILL_ONES * len(ks):
            edges = [ticks[0]]
            for d, k in zip(gaps, ks):
                edges += [edges[-1] + d * i / k for i in range(1, k + 1)]
            if ticks[0] - step >= alo - _GAP_FILL_FRAC * step:
                edges.insert(0, ticks[0] - step)
            if ticks[-1] + step <= ahi + _GAP_FILL_FRAC * step:
                edges.append(ticks[-1] + step)
            filled = _match_places(ns, [(a + b) / 2 for a, b in zip(edges, edges[1:])])
            placed_ids = {id(tx) for _, tx, _ in best[1]}
            if len(filled) > len(best[1]) and placed_ids <= {id(tx) for _, tx, _ in filled}:
                best = (best[0], filled, "between", len(edges) - 1)
    return best


def _end_places(ns: _NominalSearch, best: _Layout | None) -> _Layout | None:
    """Names between the ticks: and between an outer tick and the axis
    line's end when that lies one tick spacing beyond it, a frame's corner
    having taken the last tick - madsk-mysql-on-itanium-020's eleventh
    bar, "5", past the last of eleven ticks - when names fill 80% of five
    places or more between the ticks and every one keeps its place:
    S1383762124002030's three stray stem numbers are no such row."""
    ticks, alo, ahi = ns.ticks, ns.alo, ns.ahi
    if best is not None and best[2] == "between" and len(ticks) - 1 >= _END_PLACE_ROW and \
            len(best[1]) >= _END_PLACE_FULL * (len(ticks) - 1):
        step = median([b - a for a, b in zip(ticks, ticks[1:])])
        edges = list(ticks)
        if abs((ticks[0] - alo) - step) <= _END_PLACE_FRAC * step:
            edges.insert(0, alo)
        if abs((ahi - ticks[-1]) - step) <= _END_PLACE_FRAC * step:
            edges.append(ahi)
        if len(edges) > len(ticks):
            wider = _match_places(ns, [(a + b) / 2 for a, b in zip(edges, edges[1:])])
            kept = {(round(p, 6), id(tx)) for p, tx, _ in best[1]}
            if len(wider) > len(best[1]) and kept <= {(round(p, 6), id(tx)) for p, tx, _ in wider}:
                best = (best[0], wider, "between", len(edges) - 1)
    return best


_AS_MANY_MIN = 4   # pdf-stress seed 20, a480def045fd: as many slanted names as ticks, four or more (25)


def _as_many_as_ticks(ns: _NominalSearch, best: _Layout | None) -> _Layout | None:
    """As many slanted names as ticks, their ends all half a step before
    them: each names the tick after its end, not the gaps between the
    ticks and one place outside them (pgfplots' rotated labels hang from
    a corner 4 pt off a tick, half a step when 25 stand in 208 pt:
    pdf-stress seed 20's a480def045fd, every bar under the next one's
    name)."""
    if ns.orient != "x" or best is None or best[2] != "between":
        return best
    ticks, pairs = sorted(ns.ticks), sorted(best[1], key=lambda p: p[0])
    if len(pairs) != len(ticks) or len(ticks) < _AS_MANY_MIN or \
            not all(tx.rotated and abs(abs(tx.angle) % 180 - 90) > SLANT_DEG for _, tx, _ in pairs):
        return best
    up = pairs[0][1].angle % 180 < 90
    before = pairs[0][0] < ticks[0] if up else pairs[-1][0] > ticks[-1]
    if not before or not all((c < t) == up for (c, _, _), t in zip(pairs, ticks)):
        return best
    return (best[0], [(t, tx, d) for t, (_, tx, d) in zip(ticks, pairs)], "on", len(ticks))


def _between_ends(ns: _NominalSearch, best: _Layout | None) -> _Layout | None:
    """Ticks between the categories, the axis line's ends bounding the
    outer two: both ends one spacing beyond the outer ticks (within 10%),
    a name in every cell, three cells or more, all on one side - JMP's
    category axes, AnalAppTypeDomainProductivity-133's AIS, ENG, MS, RT
    (outlined) between three ticks; numbers are no such names."""
    ticks, alo, ahi, orient, apos = ns.ticks, ns.alo, ns.ahi, ns.orient, ns.apos
    if len(ticks) >= 2 and (best is None or best[2] == "between" and len(best[1]) < len(ticks) + 1):
        step = median([b - a for a, b in zip(ticks, ticks[1:])])
        if step > 0 and abs((ticks[0] - alo) - step) <= _END_BOTH_FRAC * step and \
                abs((ahi - ticks[-1]) - step) <= _END_BOTH_FRAC * step:
            edges = [alo] + list(ticks) + [ahi]
            cells = _match_places(ns, [(a + b) / 2 for a, b in zip(edges, edges[1:])])
            side = [1 if tx.bbox[1 if orient == "x" else 0] > apos else -1 for _, tx, _ in cells]
            # (names, not numbers: S1383762124002030's stray stem numbers
            # 6, 51, 62, 84 filled a row of cells)
            if len(cells) == len(edges) - 1 >= _END_BOTH_CELLS and abs(exact_sum(side)) == len(side) and \
                    not any(parse_number(text_of(tx).strip()) is not None for _, tx, _ in cells):
                best = ((1.0, -exact_sum(d for _, _, d in cells) / len(cells)), cells, "between", len(cells))
    return best


_NOM_CLOSE_FULL_MIN = 10   # a name at every one of ten ticks or more
_NOM_CLOSE_HEIGHT = 0.9    # may stand 0.9 of their height apart (94c84370e5ff: 2.0 pt, 2.1 high)


def _accepted_pairs(ns: _NominalSearch, best: _Layout) -> list[Placed] | None:
    """The layout's names in axis order, if they make an axis of names (not
    two stray words, not specks, not a heat map's scale), second lines and
    blocks of lines joined; else None."""
    g, orient, apos, alo, ahi, ticks, page = ns.g, ns.orient, ns.apos, ns.alo, ns.ahi, ns.ticks, ns.page
    pairs = sorted(best[1], key=lambda p: p[0])
    # two stray words are no category axis; but two readable names, one in
    # each of the two gaps between three ticks on an axis line, are an Excel
    # bar chart of two categories ("Yes", "No") - and two readable names on
    # the only two ticks of an axis line, level with each other, are an R
    # strip chart's two groups (BehavioralNetworkScience-121: "early",
    # "late")
    level = len(pairs) == 2 and abs(pairs[0][1].bbox[1 if orient == "x" else 0] -
                                    pairs[1][1].bbox[1 if orient == "x" else 0]) <= \
        _NOM_ON_TICK * max(pairs[0][1].size, 1.0)
    # (on the ticks means centred on them, within half a font size: two
    # headings of a filled-in form's cells, "security" and "UNCLASSIFIED",
    # each 0.6 of a font size off a rule's end towards the other, took
    # those rules for an axis - 2000_005_001_13754-051)
    centred = all(d <= _NOM_TWO_CENTRE * tx.size for _, tx, d in pairs)
    # (on real ticks: two error bars ending on a grid line inside the plot,
    # taken for grid lines standing in for ticks, reached the names of the
    # categories under the plot - 2602.04824v1-008's panel (b), where the
    # names are of four categories and the axis has no tick marks)
    two = (len(pairs) == 2 and best[3] == 2 and (_NOM_TWO_GRID or not g["grid"]) and
           (best[2] == "between" or (best[2] == "on" and len(ticks) == 2 and level and centred))
           and all(tx.text and not tx.outlined and
                   any(ch.isalpha() for ch in tx.text) for _, tx, _ in pairs))
    # (names with letters only: the printed values "0 (0)" by a facet's
    # bars are none - phd-thesis-048)
    facet = facet_side(orient, apos, ticks, page=page) and \
        all(any(ch.isalpha() for ch in text_of(tx)) for _, tx, _ in pairs)
    if len(pairs) < _NOM_MIN and not two and not (g.get("two_known") and len(pairs) in (1, 2)) and \
            not (facet and len(pairs) == 2 and centred):
        return None
    # categories are spread along a real axis, not crowded into specks
    # (the sides of small multiples may be shorter: 2411.16433v1-066's bar
    # charts, 24 pt wide)
    # (categories 3 pt apart at least - 1 pt when the labels are known, two
    # rows of rising numbers merged: VaskeBeaman2006-Lessonslearned-003's
    # Figure 1f, 2.8 pt apart)
    # (or closer, a name at every one of ten ticks or more, the names as
    # close as their own height: the user's pdf-stress seed 18,
    # 94c84370e5ff, base R's 25 rows 2 pt apart named in 3.1 pt type)
    least = 1.0 if g.get("label_pairs") else _NOM_MIN_GAP_PT
    if len(pairs) >= _NOM_CLOSE_FULL_MIN and len(pairs) == len(ticks):
        along = 1 if orient == "y" else 0
        least = min(least, _NOM_CLOSE_HEIGHT * median([tx.bbox[along + 2] - tx.bbox[along] for _p, tx, _d in pairs]))
    if (ahi - alo < _NOM_MIN_LENGTH_PT and not g.get("small_multiple") and not facet) or min((b[0] - a[0] for a, b in zip(pairs, pairs[1:])), default=math.inf) < \
            least:
        return None
    # (on a page of heat maps, fractions on a scale beside a map are its
    # scale, read from its labels later, not names: 2610.03095v1-019's
    # 0.0 ... 1.0, once its cells' printed values no longer stood among
    # them - see `maps` above; whole numbers may number the categories,
    # 2407.03385v3's 1 ... 4)
    if ns.maps and len(pairs) >= _NOM_SCALE_MIN:
        nums = [(t, num) for t, tx, _ in pairs
                if (num := tx.value) is not None and not tx.outlined]
        if len(nums) == len(pairs) and not all(v.is_integer() for _, v in nums):
            fm = fit_axis(nums)
            if fm is not None and fm["kind"] == "linear" and fm["n"] == len(pairs):
                return None
    pairs = join_second_lines(pairs, orient, apos, page=page)
    if orient == "y":
        pairs = join_block_lines(pairs, apos, page=page)
    return pairs


_CUT_NAMES_MIN = 2   # names cut alike at the page's edge: two or more (pdf-stress seed 20, 4ec4678ec975: 7)


_CELL_TICKS_MIN = 3    # pdf-stress seed 20, 0586ace7de62: ticks in the middles of cells, three or more (6)
_CELL_TOL_FRAC = 0.02  # its ticks within 2% of a cell of the middles (0.005)


def _ticks_fill_cells(ticks: list[float], lo: float, hi: float) -> bool:
    """Whether the ticks are the middles of equal cells that fill the axis
    line from lo to hi (a heat map's rows)."""
    n = len(ticks)
    if n < _CELL_TICKS_MIN:
        return False
    cell = (hi - lo) / n
    return all(abs(t - (lo + (k + 0.5) * cell)) <= _CELL_TOL_FRAC * cell for k, t in enumerate(sorted(ticks)))


def _named_labels(ns: _NominalSearch, pairs: list[Placed], best: _Layout, debug: bool) -> list[NameLabel] | None:
    """The names of the places (numbered #1, #2 ... where they cannot be
    read), or None for a legend's names."""
    orient, alo, ahi, ticks, page = ns.orient, ns.alo, ns.ahi, ns.ticks, ns.page
    out: list[NameLabel] = []
    # names drawn as outlines cannot be read reliably: number them instead
    # (outlined names read as numbers are read: 2518106-005's years, drawn
    # as outlines and turned a quarter, between the ticks)
    # (or read letter by letter, outlined_text.letters: s10664-023-10339-
    # 2-027's "Non Confusing" and "Confusing")
    # (or as dates: electronics-11-03827-016's Excel months "2014-02",
    # read off slanted outlines - normalise/outlined_text/slanted.py)
    # (nor can names whose every character is unknown: pdftocairo's copies
    # of TeX's bitmap fonts map each glyph to U+FFFD - pdf-stress seed 20's
    # 586b63ca3ce5, all seven alike, read as no names)
    readable = all(tx.text and tx.text.replace("\ufffd", "").strip() and (not tx.outlined or tx.value is not None or
                                       outline_readable(tx.text.strip()) or any(ch.isalpha() for ch in tx.text))
                   for _, tx, _ in pairs)
    # (nor are names cut off at the page's edge until all that is left of
    # them is alike: base R's "Configuration Ant with a rather long name" ...
    # beside a bar chart, "ather long name" seven times - pdf-stress seed
    # 20's 4ec4678ec975, no axis and so no graph)
    if readable and len(pairs) >= _CUT_NAMES_MIN and page.media is not None and \
            len({text_of(tx).strip() for _, tx, _ in pairs}) == 1:
        mx0, my0, mx1, my1 = page.media
        readable = not all((b := tx.bbox)[0] < mx0 or b[1] < my0 or b[2] > mx1 or b[3] > my1 for _, tx, _ in pairs)
    if not readable and best[2] != "on" and _ticks_fill_cells(ticks, alo, ahi):
        # (unread names seem to stand between the ticks, but the ticks are
        # the middles of cells that fill the line: one name a tick -
        # pdf-stress seed 20's 0586ace7de62, seaborn's heat map through
        # pdftocairo, its long slanted names in pieces)
        pairs = [(t, pairs[0][1], 0.0) for t in ticks]
    if not readable and best[2] == "on":
        # (numbered, the names may as well be the ticks: every tick inside
        # the line's ends a category, when labels were found for 80% of
        # them - two slanted names run together, or one lost, would leave a
        # tick without one and give its points to a neighbour:
        # 2355585.2355594-006's 32 benchmarks, 31 names made out)
        inner = [t for t in ticks if min(abs(t - alo), abs(t - ahi)) > _END_TICK_PT]
        if len(pairs) >= _NOM_INNER * len(inner) and len(inner) > len(pairs):
            got = {round(t, 3): tx for t, tx, _ in pairs}
            ref = pairs[0][1]
            pairs = [(t, got.get(round(t, 3), ref), 0.0) for t in inner]
    for k, (t, tx, _) in enumerate(pairs, 1):
        # (unread names numbered in reading order: down a y axis from its
        # top - 1-s2.0-S2001037021003627-main's storage media, numbered so
        # from the top of its timeline and from the left of its scatter,
        # carry the same numbers)
        n = len(pairs) + 1 - k if orient == "y" else k
        out.append(((t, text_of(tx).strip() if readable else f"#{n}"), tx))
    # (names each led by a marker swatch are a legend's: 2612.26678v1-016's
    # model names right of panel (b), four of them level with its grid
    # lines, made a y axis of names)
    if orient == "y" and readable and marker_keyed([tx for _, tx in out], page=page):
        if debug:
            print(f"[debug] nominal y-axis: names {[v for (_t, v), _ in out]} are a legend's (a marker before each)",
                  file=sys.stderr)
        return None
    if debug:
        print(f"[debug] nominal {orient}-axis: {[(round(t, 1), v) for (t, v), _ in out]}",
              file=sys.stderr)
    return out


_NAME_FRAME_MIN_PT = 20   # ESEUR-333: a plot frame between a y axis and names, 20 pt across or more (85)


resolve_named_tuple(ScaleNote, globals())


# label values read as a whole axis: durations, months under years, short
# years (moved here from scales, which no longer reads text)


