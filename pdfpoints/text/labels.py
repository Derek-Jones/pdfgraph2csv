"""Tick labels: pairing ticks with the label texts beyond them, splitting
strings that hold several labels, category labels, labels shared by
neighbouring axes and axis multipliers such as "x10^-9".  (Turning the
labels into a scale - linear, log, months and years, durations - is
scales.py's.)
"""

from __future__ import annotations

import math
import sys
from collections.abc import Sequence
from typing import TYPE_CHECKING, TypeVar, cast

from ..geometry import median, mid_x, mid_y
from ..model import (
    Axis,
    Box,
    Label,
    LabelPairs,
    Line,
    NameLabel,
    NumberLabel,
    Point,
    Text,
    TickGroup,
    centres_of,
    is_nominal,
    new_axis,
    resolve_named_tuple,
    text_of,
)
from ..normalise.outlined_text.common import readable as outline_readable
from ..normalise.words import split_at_capitals, split_into_words
from ..parse import parse_number
from ..parts import parts_of
from ..scales import fit_axis, map_number, nominal_map
from .axis_notes import ScaleNote
from .tick_labels import ANCHOR_UP, SIDEWAYS_DEG, SLANT_DEG

if TYPE_CHECKING:
    from ..page import Page




_L = TypeVar("_L", NumberLabel, NameLabel)   # labelled ticks of one kind

def label_anchor(tx: Label, orient: str, axis_pos: float) -> float:
    """Coordinate along the axis that a (possibly slanted) label points at:
    the end of the text nearest to the axis line."""
    i = 0 if orient == "x" else 1
    if centres_of(tx):                     # outlined word: nearest glyph
        c = min(centres_of(tx), key=lambda c: abs(c[1 - i] - axis_pos))
        return c[i]
    ang = abs(tx.get("angle", 0.0)) % 180
    if orient == "x" and tx["rotated"] and abs(ang - 90) <= SLANT_DEG:
        return tx["center"][i]             # upright text: centred on its tick
    if orient == "y" and tx["rotated"] and abs(ang - 90) <= SLANT_DEG:
        # (text along a y axis: centred on its tick too - its two ends are
        # as near the line, the top one taken: 2604.07769v1-006's heat map
        # rows CP20B ... CP100B, set between the ticks)
        return tx["center"][i]
    if (orient == "x" and tx["rotated"]) or (orient == "y" and abs(ang - 90) < SIDEWAYS_DEG and tx["rotated"]):
        p0, p1 = tx["p0"], tx["p1"]
        end = p0 if abs(p0[1 - i] - axis_pos) < abs(p1[1 - i] - axis_pos) else p1
        # the middle of the text's end, not its baseline end: 0.35 em up
        # (3485513-020's labels slanted 60 degrees point 0.9 pt nearer
        # their columns of points)
        up = tx.get("up")                  # (a Text's: a Blob has none)
        if isinstance(up, tuple) and (up[0] or up[1]):
            n = math.hypot(up[0], up[1])
            return float(end[i] + up[i] / n * ANCHOR_UP * (tx.get("size") or 0.0))
        return end[i]
    return tx["center"][i]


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
        b = tx["bbox"]
        sz = tx["size"] or 1.0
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


_LINE_GAP_EMS = 0.6    # a category name's second line: under 0.6 of a font size from the first
_LINE_ALIGN_EMS = 0.5  # centred on it (x) or level with it on the axis side (y), within half a size
_LINE_EDGE_EMS = 0.1   # (an x name's: or flush with it, an edge level within 0.1 size)
_LINE_SIZE_FRAC = 0.1  # in the same size, within 10%
_LINE_LEVEL_EMS = 0.3  # and alone on its line: no word level with it (within 0.3 size)
_LINE_WORD_EMS = 0.5   # half a size away or nearer (a space is about a quarter)
_TITLE_NAMES_MIN = 3    # ggplot-title-joined-de3c9fa27f81 (pdf-stress): a lone second line centred on an axis of 3 names or more is its title


# a label paired with a category place: (place, the label, its distance off it)
_Placed = tuple[float, Label, float]


_LEVEL_OFF_DEG = 15.0   # a slanted name: turned 15 to 75 degrees (electronics-11-03827-016)


def _under_other(u: Label, t: Label, tx: Label, pairs: list[_Placed], size: float, labels: list[Label]) -> bool:
    """Is text u (beside t, the line taken for tx's second) the second line
    of another paired name than tx: centred on it (within half a size),
    within 0.6 of a size of it, up or down, and alone on its line but for
    t?  (Not a word of a longer line: 2408.10327v1-008's legend line
    "Deprecated package with ...".)"""
    c = u["bbox"]

    def under(w: Label, skip: Label) -> bool:
        cw = w["bbox"]
        for _p, o, _d in pairs:
            if o is skip:
                continue
            b = o["bbox"]
            gap = max(cw[1] - b[3], b[1] - cw[3])
            if 0 <= gap <= _LINE_GAP_EMS * size and abs(mid_x(cw) - mid_x(b)) <= _LINE_ALIGN_EMS * size:
                return True
        return False
    # (its other neighbours on the line are second lines too: a row of them)
    if any(w is not u and w is not t and abs(w["bbox"][1] - c[1]) <= _LINE_LEVEL_EMS * size and
           max(w["bbox"][0] - c[2], c[0] - w["bbox"][2]) <= _LINE_WORD_EMS * size and not under(w, tx)
           for w in labels):
        return False
    return under(u, tx)


def _join_second_lines(pairs: list[_Placed], orient: str, apos: float | None, *, page: Page) -> list[_Placed]:
    """Category names of two lines joined (2602.04824v1-010: seaborn's
    "Strongly" over "Disagree", at the top of its heat maps and beside
    them): a label line of the same size that no category took, next to
    a paired name - under an x axis's name (or over it), centred on it or
    flush with it, the far side from the axis line; beside a y axis's name, above or
    below it, its edge on the axis side level with the name's, bringing
    the pair's middle nearer the tick; alone on its line.  Lines read top
    to bottom."""
    used = {id(tx) for _, tx, _ in pairs}
    others = [t for t in page.text_facts.nominal_labels if id(t) not in used and text_of(t).strip()
              and not t.get("outlined")]
    if not others:
        return pairs
    out = []
    taken = set()
    joins: list[tuple[int, Label]] = []
    for place, tx, d in pairs:
        t0 = text_of(tx).strip()
        # (nor a slanted name: its next line would stand beside it, not
        # under it - electronics-11-03827-016's "2015-10" took the legend's
        # "DEV" below its end)
        if not t0 or (parse_number(t0) is not None and not any(ch.isalpha() for ch in t0)) or \
                (tx.get("rotated") and 0 < abs(tx.get("angle") or 0.0) % 180 < 90 - _LEVEL_OFF_DEG):
            # (an unread name, outlines: no line of words to join to it -
            # Memory_systems_cacheDRAMdisk-095's diagram failed the page;
            # nor a number, whose line below is the axis title:
            # 1217935.1217942-011's "n" under "30" made "30 n"; a name that
            # reads as a quantity is still a name - argumentative_theory-
            # predictions_evidence-007's "10 year" over "olds")
            out.append((place, tx, d))
            continue
        b, size = tx["bbox"], tx.get("size") or 1.0
        best = None
        for t in others:
            if id(t) in taken or abs((t.get("size") or 1.0) - size) > _LINE_SIZE_FRAC * size:
                continue
            c = t["bbox"]
            gap = max(c[1] - b[3], b[1] - c[3])         # apart up or down
            if not 0 <= gap <= _LINE_GAP_EMS * size:
                continue
            if orient == "x":
                # (or set flush with it, left or right: SoftwareCostEstMetrics-
                # ManualDefenseSystems-103's pgfplots names "Ground" over
                # "Site", "Maritime" over "Vessel", their left edges level)
                if abs(mid_x(c) - mid_x(b)) > _LINE_ALIGN_EMS * size and \
                        abs(c[0] - b[0]) > _LINE_EDGE_EMS * size and abs(c[2] - b[2]) > _LINE_EDGE_EMS * size:
                    continue
                # (the far side: away from the axis line)
                if apos is not None and abs(mid_y(c) - apos) < abs(mid_y(b) - apos):
                    continue
            else:
                left = apos is None or mid_x(b) < apos
                edge = (c[2], b[2]) if left else (c[0], b[0])
                if abs(edge[0] - edge[1]) > _LINE_ALIGN_EMS * size:
                    continue
                mid = (min(b[1], c[1]) + max(b[3], c[3])) / 2
                if abs(mid - place) >= abs(mid_y(b) - place):
                    continue
            # (a line of its own: not a word of a longer line - 2408.10327v1-
            # 008's "bug" of "No future bug patches supported", under "No
            # more new features" in its legend)
            # (a second line 0.6 of a size from the next one is still one
            # of its own: Google-consumer-workloads-data-movement-004's
            # "Calendar" and "Press", under "Google" and "Word-")
            # (a word of the line that is another name's second line, under
            # that name, is none of it: pgfplots' "setting 1" and "setting
            # 2" 1.5 pt apart under "Ant" and "Bee" - pdf-stress bundle of
            # 2026-12-17, seed 15, 871e78722ae7)
            if any(u is not t and abs(u["bbox"][1] - c[1]) <= _LINE_LEVEL_EMS * size and
                   max(u["bbox"][0] - c[2], c[0] - u["bbox"][2]) <= _LINE_WORD_EMS * size and
                   not _under_other(u, t, tx, pairs, size, page.text_facts.nominal_labels)
                   for u in page.text_facts.nominal_labels):
                continue
            if best is None or gap < best[0]:
                best = (gap, t)
        if best is None:
            out.append((place, tx, d))
            continue
        t = best[1]
        taken.add(id(t))
        joins.append((len(out), t))
        top, low = (t, tx) if t["bbox"][3] > b[3] else (tx, t)
        c = t["bbox"]
        # (a word broken at a hyphen is joined again: "Ani-" over "mation"
        # is "Animation"; before a capital the hyphen stays, "Word-Press")
        up_s, low_s = text_of(top).strip(), text_of(low).strip()
        if len(up_s) > 1 and up_s.endswith("-") and up_s[-2].isalpha() and low_s[:1].isalpha():
            words = up_s[:-1] + low_s if low_s[0].islower() else up_s + low_s
        else:
            words = f"{up_s} {low_s}"
        joined = cast(Text, {**tx, "text": words,
                             "bbox": (min(b[0], c[0]), min(b[1], c[1]), max(b[2], c[2]), max(b[3], c[3]))})
        out.append((place, joined, d))
    # (one line joined to one name of three or more, centred on the middle
    # of the axis, is the axis title under the middle name, not its second
    # line: pdf-stress's ggplot2 bars wrote "Dog Time (s)" for the fourth
    # of seven names - ggplot-title-joined-de3c9fa27f81)
    # (so is a line under a lone name: ggplot2 4.0 sets the axis title 0.55
    # of a size under its one category's name, pdf-stress case b6a0eb3501f6's
    # "Ant Time (s)")
    if orient == "x" and len(joins) == 1 and (len(pairs) >= _TITLE_NAMES_MIN or len(pairs) == 1):
        i, t = joins[0]
        places = [p for p, _tx, _d in pairs]
        size = pairs[i][1].get("size") or 1.0
        if abs(mid_x(t["bbox"]) - (min(places) + max(places)) / 2) <= _LINE_ALIGN_EMS * size:
            out[i] = pairs[i]
    return out


_BLOCK_LINES_MIN = 3     # a y name of 3 lines or more, centred on its tick (technology-and-development-exploration-data-031: 3 to 5)
_BLOCK_LEADING_PT = 0.5  # its lines at one gap within 0.5 pt (technology-and-development-exploration-data-031: 0.54 within, 3.5 between names)
_BLOCK_CENTRE_EMS = 0.5  # its middle on the tick within half a size (technology-and-development-exploration-data-031: 0.07)
_IN_BOX_PT = 0.5         # a line inside a name's box within 0.5 pt is one of its lines


def _join_block_lines(pairs: list[_Placed], apos: float | None, *, page: Page) -> list[_Placed]:
    """y-axis category names of three lines or more, centred on their ticks
    (ggplot2's): technology-and-development-exploration-data-031's "% children
    who / received a MCV1 / immunization / (1980 - 2019)", its tick at the
    middle, was "received a MCV1 immunization", and "Cellular /
    subscriptions / (1985 - 2020)" was "subscriptions".  The longest run of
    lines through the paired name - same size, their edges on the axis side
    level, each at the usual gap between lines, alone on its line -
    whose middle is on the tick and whose lines are nearer it than the next
    tick is the name, its lines top to bottom."""
    if len(pairs) < 2:
        return pairs

    def inside(t: Label, b: Box) -> bool:
        c = t["bbox"]
        return c[0] >= b[0] - _IN_BOX_PT and c[2] <= b[2] + _IN_BOX_PT and c[1] >= b[1] - _IN_BOX_PT and c[3] <= b[3] + _IN_BOX_PT

    lines = [t for t in page.text_facts.nominal_labels if text_of(t).strip() and not t.get("outlined")]
    places = sorted(p for p, _tx, _d in pairs)
    boxes = [tx["bbox"] for _p, tx, _d in pairs]
    out = []
    for i, (place, tx, d) in enumerate(pairs):
        b, size = tx["bbox"], tx.get("size") or 1.0
        left = apos is None or mid_x(b) < apos
        edge = 2 if left else 0
        col = sorted((t for t in lines if abs((t.get("size") or 1.0) - size) <= _LINE_SIZE_FRAC * size and
                      abs(t["bbox"][edge] - b[edge]) <= _LINE_ALIGN_EMS * size and
                      not any(u is not t and abs(u["bbox"][1] - t["bbox"][1]) <= _LINE_LEVEL_EMS * size and
                              max(u["bbox"][0] - t["bbox"][2], t["bbox"][0] - u["bbox"][2]) <= _LINE_WORD_EMS * size
                              for u in lines)), key=lambda t: t["bbox"][1])
        own = [j for j, t in enumerate(col) if inside(t, b)]
        if not own or own != list(range(own[0], own[-1] + 1)):
            out.append((place, tx, d))
            continue
        gaps = [col[j + 1]["bbox"][1] - col[j]["bbox"][3] for j in range(len(col) - 1)]
        pos = [g for g in gaps if 0 <= g <= _LINE_GAP_EMS * size]
        if not pos:
            out.append((place, tx, d))
            continue
        leading = median(pos)
        k = places.index(place)
        reach_lo = (place - places[k - 1]) / 2 if k > 0 else math.inf
        reach_hi = (places[k + 1] - place) / 2 if k + 1 < len(places) else math.inf
        others = [bx for j, bx in enumerate(boxes) if j != i]
        best = None
        for lo in range(own[0], -1, -1):
            if lo < own[0] and not 0 <= gaps[lo] <= leading + _BLOCK_LEADING_PT:
                break
            for hi in range(own[-1], len(col)):
                if hi > own[-1] and not 0 <= gaps[hi - 1] <= leading + _BLOCK_LEADING_PT:
                    break
                run = col[lo:hi + 1]
                if len(run) < _BLOCK_LINES_MIN or any(inside(t, bx) for t in run for bx in others):
                    continue
                if not all(-reach_lo < mid_y(t["bbox"]) - place < reach_hi for t in run):
                    continue
                if abs((run[0]["bbox"][1] + run[-1]["bbox"][3]) / 2 - place) > _BLOCK_CENTRE_EMS * size:
                    continue
                if best is None or len(run) > len(best):
                    best = run
        if best is None:
            out.append((place, tx, d))
            continue
        words = " ".join(text_of(t).strip() for t in reversed(best))
        bb = (min(t["bbox"][0] for t in best), best[0]["bbox"][1], max(t["bbox"][2] for t in best), best[-1]["bbox"][3])
        out.append((place, cast(Text, {**tx, "text": words, "bbox": bb}), d))
    return out


_NOM_WORD_ON = 0.05  # a joined label's word on a place: its middle within 5% of the spacing (zheng-phd-143: 0.5%; 2020.01.30.927558.full-012's prose, 25%)
_NOM_JOINED_WORDS = 3  # a text too long to be a label: three words or more on places (zheng-phd-143: 7)


def _nearest_place(places: list[float], x: float) -> int:
    """The index of the place nearest x."""
    return min(range(len(places)), key=lambda i: abs(places[i] - x))


def _words_on_places(labels: list[Label], places: list[float], orient: str, joined: Sequence[Text] = ()) -> list[Label]:
    """The labels, those that are several x labels set close together and
    read as one text split into their words: a level text of two words or
    more whose words' middles each lie on a different place (within 5% of
    the places' spacing: words of prose fall within a quarter by chance,
    2020.01.30.927558.full-012) - zheng-phd-143's "acct EPWIC space
    oracolo2 CADP userv indent", seven programs under seven ticks.  A name
    of several words over one place stays whole.  The `joined` texts, too
    long to be labels, are added only so split, three words or more."""
    if orient != "x" or len(places) < 2:
        return labels
    spacing = min(b - a for a, b in zip(places, places[1:]))
    if spacing <= 0:
        return labels
    out: list[Label] = []
    # (joined texts within the places' span only, with no more words than
    # places: a line of prose crosses the page)
    lo, hi = places[0] - spacing, places[-1] + spacing
    near = [j for j in joined if lo <= j["bbox"][0] and j["bbox"][2] <= hi and
            _NOM_JOINED_WORDS <= (len(text_of(j).split()) if " " in text_of(j).strip()
                                  else len(split_at_capitals(j))) <= len(places)]
    for tx in [*labels, *near]:
        alone = not any(tx is j for j in near)          # (a joined text is no label whole)
        if tx.get("rotated") or "glyphs" not in tx or tx["bbox"][2] - tx["bbox"][0] < spacing:
            if alone:
                out.append(tx)
            continue
        if " " not in text_of(tx).strip():
            # (names run together into one word, each capitalised: cut
            # at the capitals - normalise.words.split_at_capitals)
            words = split_at_capitals(cast(Text, tx))
            if len(words) < 2:
                if alone:
                    out.append(tx)
                continue
        else:
            words = split_into_words(cast(Text, tx))
        at = [_nearest_place(places, mid_x(w["bbox"])) for w in words]
        # (each on its place, or all off it alike: glyph widths a little off
        # move every word the same way - pdf-stress bundle of 2026-12-15,
        # seed 5, d96c9f635a0d's 25 names through cairolatex, each 0.5 pt
        # left of its tick, 4.6% of the spacing to 5.1%)
        offs = [mid_x(w["bbox"]) - places[i] for i, w in zip(at, words)]
        if len(words) >= 2 and len(set(at)) == len(words) and (
                all(abs(d) <= _NOM_WORD_ON * spacing for d in offs) or
                (len(words) >= _NOM_JOINED_WORDS and max(offs) - min(offs) <= _NOM_WORD_ON * spacing and
                 abs(median(offs)) <= _NOM_WORD_SHIFT * spacing)):
            out.extend(words)
        elif alone:
            out.append(tx)
    return out


_NOM_WORD_SHIFT = 0.25  # words all off their places alike: by a quarter of the spacing at most (d96c9f635a0d)
_NOM_SCALE_MIN = 3   # three fractions or more on a scale beside a heat map are its scale (2610.03095v1-019)


_RUN_SPACE_EMS = 0.35  # words of one name set apart: a word space under 0.35 of a size (wkhtmltopdf: 0.28; 2408.10327v1-008's legend entries, further)
_RUN_WORDS_MIN = 3     # a name of three words or more so set


def _word_runs(labels: list[Label]) -> list[Label]:
    """The labels, with names whose words were set one by one (each word a
    text of its own: wkhtmltopdf) joined again: level words of one size,
    each within 0.35 of a size of the next, three or more - "Configuration
    Ant with a rather long name" beside an hbar, read word by word as the
    name "name" at every tick (pdf-stress bundle of 2026-12-17, seed 15,
    d56514736765).  Each run takes its words' place."""
    level = [t for t in labels if not t.get("rotated") and text_of(t).strip() and "bbox" in t]
    level.sort(key=lambda t: (round(t["bbox"][1], 1), t["bbox"][0]))
    out = list(labels)
    gone: set[int] = set()
    run: list[Label] = []

    def flush() -> None:
        if len(run) >= _RUN_WORDS_MIN:
            gone.update(id(t) for t in run)
            b = (min(t["bbox"][0] for t in run), min(t["bbox"][1] for t in run),
                 max(t["bbox"][2] for t in run), max(t["bbox"][3] for t in run))
            words = " ".join(text_of(t).strip() for t in run)
            out.append(cast(Label, {**run[0], "text": words, "value": None, "bbox": b,
                                    "center": (mid_x(b), mid_y(b)), "glyphs": None}))
    for t in level:
        if run:
            o = run[-1]
            size = o.get("size") or 1.0
            if abs(t["bbox"][1] - o["bbox"][1]) <= 0.1 * size and \
                    abs((t.get("size") or 1.0) - size) <= 0.1 * size and \
                    0 <= t["bbox"][0] - o["bbox"][2] <= _RUN_SPACE_EMS * size:
                run.append(t)
                continue
            flush()
        run = [t]
    flush()
    return [t for t in out if id(t) not in gone]


def nominal_axis(g: TickGroup, orient: str, line: Line | None, debug: bool, *, page: Page) -> list[NameLabel] | None:
    """Ticks labelled with words (category names): the axis maps a position
    to the label of the nearest category.  Categories sit at the ticks or,
    as in Excel, midway between ticks that separate them.  Labels that
    cannot be read (text drawn as outlines) are numbered #1, #2, ... in
    axis order."""
    # (one position only with its label known: a lone category centred on
    # the line - axes.categories.category_label_ticks_axis, icsme22-007)
    if line is None or (len(g["pos"]) < 2 and len(g.get("label_pairs") or ()) != 1):
        return None
    alo, ahi, apos = line
    ticks = g["pos"]
    maps = parts_of(page).tile_boxes if page.drawn is not None else []

    def gap_of(tx: Label) -> float:
        """Distance of a label from the axis line (for grid lines standing
        in for ticks: from the nearer end of the grid, the label wholly
        beyond it - the labels may be at the end with no axis line)."""
        b = tx["bbox"]
        lo, hi = (b[1], b[3]) if orient == "x" else (b[0], b[2])
        # (labels set flush left in a column: the column's gap -
        # 2020.01.30.927558.full-026's model names)
        fl = g.get("flush_left")
        if fl and orient == "y" and abs(b[0] - fl[0]) <= 2.0 and hi <= apos + 1.0:
            return fl[1]
        if g.get("grid"):
            if hi <= g["lo"]:
                return g["lo"] - hi
            if lo >= g["hi"]:
                return lo - g["hi"]
            return -1e9                       # across the grid: no label of it
        return max(lo - apos, apos - hi)

    if orient == "y" and not g.get("flush_left"):
        fl = _flush_column(apos, ticks, page=page)
        if fl:
            g = {**g, "flush_left": fl}

    def match(places: list[float], centred: bool = False, edge_row: bool = False) -> list[_Placed]:
        """Pair category positions with label candidates beside the axis:
        [(position, text item, off-centre distance)]; `centred`: slanted
        labels by the middles of their boxes, not their ends; `edge_row`:
        their row by their nearer edges, not their middles."""
        if len(places) < 2:
            return []
        spacing = min(b - a for a, b in zip(places, places[1:]))
        cands = []
        p_lo, p_hi = min(places), max(places)
        k_along = 0 if orient == "x" else 1
        labels = _words_on_places(page.text_facts.nominal_labels, places, orient, page.text_facts.joined_labels)
        if orient == "y":
            labels = _word_runs(labels)
        for j, tx in enumerate(labels):
            b = tx["bbox"]
            # (a word within a heat map's block of tiles is a cell's value,
            # no name: 10.1515_lingvan-2022-0035-004's last column "29", "0"
            # ... read as the names of the rows - as axes.build's numbers)
            if maps and any(m[0] < tx["center"][0] < m[2] and m[1] < tx["center"][1] < m[3] for m in maps):
                continue
            s = tx["size"] or 1.0
            # (no anchor of a label lies over a font size beyond its box
            # along the axis: one out of reach of every place is none -
            # ESEUR page 308's 19 000 matches each read every label, 11 s)
            reach = max(_NOM_ON_TICK * spacing, _NOM_ON_TICK * s) + _NOM_ANCHOR_EMS * s
            if b[k_along + 2] + reach < p_lo or b[k_along] - reach > p_hi:
                continue
            lo, hi = (b[1], b[3]) if orient == "x" else (b[0], b[2])
            gp = gap_of(tx)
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
            elif (lo <= apos <= hi and not g.get("grid")) or not (-_NOM_REACH_LO * s <= gp <= _NOM_REACH_EMS * s):
                continue
            # where along the axis the label points (for unreadable outlined
            # words any of its glyphs or ends may be the anchor)
            ancs = [label_anchor(tx, orient, apos)]
            if centred and orient == "x" and tx.get("rotated") and not centres_of(tx) and \
                    abs(abs(tx.get("angle", 0.0)) % 180 - 90) > SLANT_DEG:
                ancs = [0.5 * (b[0] + b[2])]   # (slanted, turned about its middle)
                # (its row by its middle too: names turned about their
                # middles hang to different depths by their lengths -
                # LLMisBoxChocolatesNon-determinis-05's short "APPS", its
                # top 4 pt below its neighbours', left the row)
                if not edge_row:
                    gp = abs(0.5 * (b[1] + b[3]) - apos)
            if centres_of(tx) and not tx.get("glyph"):     # short outlined word
                k = 0 if orient == "x" else 1
                ancs += [c[k] for c in centres_of(tx)] + [b[k], b[k + 2]]
            for i, t in enumerate(places):
                d = min(abs(a - t) for a in ancs)
                if d <= max(_NOM_ON_TICK * spacing, _NOM_ON_TICK * s) + 1e-9:
                    cands.append((d, i, j, gp, s))
        if not cands:
            return []
        # category labels form one row at one distance from the axis: the
        # nearest candidate of each place defines the row (captions, titles
        # and the inner letters of slanted labels lie further away)
        nearest = {}
        for _d, i, _j, gp, _s in cands:
            nearest[i] = min(nearest.get(i, gp), gp)
        mg = median(nearest.values())
        ms = median(s for d, i, j, gp, s in cands if abs(gp - nearest[i]) < 1e-9)
        # long names staggered over two rows, alternate places in each
        # (Teaching-disciplined-softdev-008, Fig. 4: "Exercise 2", "Exercise
        # 4" ... on the first row, "Exercise 3", "Exercise 5" ... a line
        # further out): the places whose nearest label lies a line beyond
        # the first row take their labels from the second row
        row2 = {}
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
        mh = median(labels[c[2]]["bbox"][kh + 2] - labels[c[2]]["bbox"][kh] for c in cands)

        def row_size(c: tuple[float, int, int, float, float]) -> bool:
            if abs(c[4] - ms) <= _NOM_ROW_SIZE * ms:
                return True
            b = labels[c[2]]["bbox"]
            # (in a row of five places or more: s10664-023-10339-2-027's
            # rows of two names took a letter's stem among their ticks)
            return len(places) >= _NOM_UNREAD_PLACES and not text_of(labels[c[2]]).strip() and \
                abs((b[kh + 2] - b[kh]) - mh) <= _NOM_ROW_SIZE * mh
        cands = [c for c in cands if row_size(c) and
                 abs(c[3] - row2.get(c[1], mg)) <= _NOM_ROW_GAP * ms]
        # (unread words on one side of the line: the side of most places'
        # nearest names - Fine_grainedDataSetAndAnalysi-033's middle panel,
        # pieces of its curves drawn as filled slivers, unread "words"
        # inside the plot as near the line as the dates under it, took a
        # place; read names on the other side stay, 2510.06844v1-039's)
        if not g.get("grid"):
            ka = 1 if orient == "x" else 0

            def side_of(c: tuple[float, int, int, float, float]) -> int:
                b = labels[c[2]]["bbox"]
                return 1 if 0.5 * (b[ka] + b[ka + 2]) > apos else -1
            row_sides = [side_of(c) for c in cands if abs(c[3] - nearest[c[1]]) < 1e-9]
            major = 1 if sum(row_sides) > 0 else -1 if sum(row_sides) < 0 else 0
            if major:
                cands = [c for c in cands if side_of(c) == major or text_of(labels[c[2]]).strip()]
        cands.sort()
        used_t, used_l, pairs = set(), set(), []
        for d, i, j, _gp, _s in cands:
            if i in used_t or j in used_l:
                continue
            used_t.add(i)
            used_l.add(j)
            pairs.append((places[i], labels[j], d))
        return pairs

    # labels at the ticks, or (Excel) midway between ticks: keep the layout
    # that labels the larger share of its places, then the better centred
    on_ticks = match(ticks)
    between = match([(a + b) / 2 for a, b in zip(ticks, ticks[1:])])
    best = None
    # (ticks at the ends of the axis line - a frame's sides - carry no
    # category label: 2355585.2355594-006's 31 benchmarks between its
    # panels' sides)
    n_on = len(ticks) - sum(1 for t in ticks if min(abs(t - alo), abs(t - ahi)) <= _END_TICK_PT
                            and not any(abs(t - p) < 1e-9 for p, _, _ in on_ticks))
    for pairs, n_places in ((on_ticks, n_on), (between, len(ticks) - 1)):
        layout = "between" if pairs is between else "on"
        if len(pairs) < max(2, _NOM_MIN_PLACES * n_places):
            continue
        side = [1 if tx["bbox"][1 if orient == "x" else 0] > apos else -1 for _, tx, _ in pairs]
        if abs(sum(side)) < _NOM_SIDE * len(side):
            continue                          # labels on both sides: not a label row
        # (shares within 5% are alike: then the better centred layout -
        # the same page's slanted names, 0.6 pt off their ticks and 1.3 pt
        # off the midpoints)
        key = (math.floor(len(pairs) / n_places * _NOM_FRACTION_STEP + 1e-9) / _NOM_FRACTION_STEP,
               -sum(d for _, _, d in pairs) / len(pairs))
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
    # slanted names turned about their middles, each box's middle on its
    # tick, their ends all half a step off (2016syllogisms-indvl-diffs-003:
    # names turned 55 degrees on nine cell centres, their top ends between
    # the ticks for eight, the first left out): the names by their middles,
    # when that places more of them, a name on every tick (not a bar's
    # value among them: s10664-022-10192-9-024's "2%"), every one within a
    # quarter step
    # (only when the ticks are not all named already: no second pass over
    # the page's words for every axis of a book - ESEUR, cbook1_2)
    if orient == "x" and len(ticks) >= 2 and (best is None or len(best[1]) < len(ticks)) and \
            any(tx.get("rotated") and abs(abs(tx.get("angle", 0.0)) % 180 - 90) > SLANT_DEG
                for tx in page.text_facts.nominal_labels):
        mids = match(ticks, centred=True)
        if len(mids) < n_on:
            # (or by their nearer edges: matplotlib's names turned about
            # their middles hang from one level, their middles as deep as
            # their lengths - 2604.20779v1-027's short "Other", its middle
            # 9 pt above the rest)
            edged = match(ticks, centred=True, edge_row=True)
            if len(edged) > len(mids):
                mids = edged
        step = min(b - a for a, b in zip(ticks, ticks[1:]))
        if mids and len(mids) > (len(best[1]) if best is not None else 0) and \
                all(d <= _NOM_MIDDLE_FIT * step for _, _, d in mids) and len(mids) >= n_on:
            best = ((1.0, -sum(d for _, _, d in mids) / len(mids)), mids, "on", n_on)
    if best is not None and best[2] == "between" and len(ticks) >= _GAP_FILL_MIN:
        # (names between the ticks of a run with some missing - longer rules
        # in their places, taken for ticks of their own - and one step past
        # either end where the axis line reaches: 3030207.3030221-007's
        # Excel tables, the sizes 100 ... 1M under five columns per
        # scenario, the scenarios' rules apart from the cells' lines, and
        # table (d)'s six libraries by its four inner row lines; the filled
        # run taken when it names more and keeps every name placed)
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
            filled = match([(a + b) / 2 for a, b in zip(edges, edges[1:])])
            placed_ids = {id(tx) for _, tx, _ in best[1]}
            if len(filled) > len(best[1]) and placed_ids <= {id(tx) for _, tx, _ in filled}:
                best = (best[0], filled, "between", len(edges) - 1)
    if best is not None and best[2] == "between" and len(ticks) - 1 >= _END_PLACE_ROW and \
            len(best[1]) >= _END_PLACE_FULL * (len(ticks) - 1):
        # (names between the ticks: and between an outer tick and the axis
        # line's end when that lies one tick spacing beyond it, a frame's
        # corner having taken the last tick - madsk-mysql-on-itanium-020's
        # eleventh bar, "5", past the last of eleven ticks - when names
        # fill 80% of five places or more between the ticks and every one
        # keeps its place: S1383762124002030's three stray stem numbers are
        # no such row)
        step = median([b - a for a, b in zip(ticks, ticks[1:])])
        edges = list(ticks)
        if abs((ticks[0] - alo) - step) <= _END_PLACE_FRAC * step:
            edges.insert(0, alo)
        if abs((ahi - ticks[-1]) - step) <= _END_PLACE_FRAC * step:
            edges.append(ahi)
        if len(edges) > len(ticks):
            wider = match([(a + b) / 2 for a, b in zip(edges, edges[1:])])
            kept = {(round(p, 6), id(tx)) for p, tx, _ in best[1]}
            if len(wider) > len(best[1]) and kept <= {(round(p, 6), id(tx)) for p, tx, _ in wider}:
                best = (best[0], wider, "between", len(edges) - 1)
    if len(ticks) >= 2 and (best is None or best[2] == "between" and len(best[1]) < len(ticks) + 1):
        # (ticks between the categories, the axis line's ends bounding the
        # outer two: both ends one spacing beyond the outer ticks (within
        # 10%), a name in every cell, three cells or more, all on one side -
        # JMP's category axes, AnalAppTypeDomainProductivity-133's AIS,
        # ENG, MS, RT (outlined) between three ticks; numbers are no
        # such names)
        step = median([b - a for a, b in zip(ticks, ticks[1:])])
        if step > 0 and abs((ticks[0] - alo) - step) <= _END_BOTH_FRAC * step and \
                abs((ahi - ticks[-1]) - step) <= _END_BOTH_FRAC * step:
            edges = [alo] + list(ticks) + [ahi]
            cells = match([(a + b) / 2 for a, b in zip(edges, edges[1:])])
            side = [1 if tx["bbox"][1 if orient == "x" else 0] > apos else -1 for _, tx, _ in cells]
            # (names, not numbers: S1383762124002030's stray stem numbers
            # 6, 51, 62, 84 filled a row of cells)
            if len(cells) == len(edges) - 1 >= _END_BOTH_CELLS and abs(sum(side)) == len(side) and \
                    not any(parse_number(text_of(tx).strip()) is not None for _, tx, _ in cells):
                best = ((1.0, -sum(d for _, _, d in cells) / len(cells)), cells, "between", len(cells))
    if g.get("label_pairs"):
        # the labels are known: one at each position (axes.
        # number_category_ticks_axis, two alternating rows merged - too
        # close together to be matched again: VaskeBeaman2006-Lessonslearned-003)
        lp = g["label_pairs"]
        best = ((1.0, 0.0), [(c, tx, 0.0) for c, tx in lp], "on", len(lp))
    if best is None:
        return None
    pairs = sorted(best[1], key=lambda p: p[0])
    # two stray words are no category axis; but two readable names, one in
    # each of the two gaps between three ticks on an axis line, are an Excel
    # bar chart of two categories ("Yes", "No") - and two readable names on
    # the only two ticks of an axis line, level with each other, are an R
    # strip chart's two groups (BehavioralNetworkScience-121: "early",
    # "late")
    level = len(pairs) == 2 and abs(pairs[0][1]["bbox"][1 if orient == "x" else 0] -
                                    pairs[1][1]["bbox"][1 if orient == "x" else 0]) <= \
        _NOM_ON_TICK * max(pairs[0][1]["size"] or 1.0, 1.0)
    # (on the ticks means centred on them, within half a font size: two
    # headings of a filled-in form's cells, "security" and "UNCLASSIFIED",
    # each 0.6 of a font size off a rule's end towards the other, took
    # those rules for an axis - 2000_005_001_13754-051)
    centred = all(d <= _NOM_TWO_CENTRE * (tx["size"] or 1.0) for _, tx, d in pairs)
    # (on real ticks: two error bars ending on a grid line inside the plot,
    # taken for grid lines standing in for ticks, reached the names of the
    # categories under the plot - 2602.04824v1-008's panel (b), where the
    # names are of four categories and the axis has no tick marks)
    two = (len(pairs) == 2 and best[3] == 2 and (_NOM_TWO_GRID or not g.get("grid")) and
           (best[2] == "between" or (best[2] == "on" and len(ticks) == 2 and level and centred))
           and all(tx.get("text") and not tx.get("outlined") and
                   any(ch.isalpha() for ch in text_of(tx)) for _, tx, _ in pairs))
    if len(pairs) < _NOM_MIN and not two and not (g.get("two_known") and len(pairs) in (1, 2)):
        return None
    # categories are spread along a real axis, not crowded into specks
    # (the sides of small multiples may be shorter: 2411.16433v1-066's bar
    # charts, 24 pt wide)
    # (categories 3 pt apart at least - 1 pt when the labels are known, two
    # rows of rising numbers merged: VaskeBeaman2006-Lessonslearned-003's
    # Figure 1f, 2.8 pt apart)
    if (ahi - alo < _NOM_MIN_LENGTH_PT and not g.get("small_multiple")) or min((b[0] - a[0] for a, b in zip(pairs, pairs[1:])), default=math.inf) < \
            (1.0 if g.get("label_pairs") else _NOM_MIN_GAP_PT):
        return None
    # (on a page of heat maps, fractions on a scale beside a map are its
    # scale, read from its labels later, not names: 2610.03095v1-019's
    # 0.0 ... 1.0, once its cells' printed values no longer stood among
    # them - see `maps` above; whole numbers may number the categories,
    # 2407.03385v3's 1 ... 4)
    if maps and len(pairs) >= _NOM_SCALE_MIN and \
            all(isinstance(tx.get("value"), (int, float)) and not tx.get("outlined") for _, tx, _ in pairs) and \
            not all(float(cast(float, tx["value"])).is_integer() for _, tx, _ in pairs):
        fm = fit_axis([(t, float(cast(float, tx["value"]))) for t, tx, _ in pairs])
        if fm is not None and fm["kind"] == "linear" and fm["n"] == len(pairs):
            return None
    pairs = _join_second_lines(pairs, orient, apos, page=page)
    if orient == "y":
        pairs = _join_block_lines(pairs, apos, page=page)
    out: list[NameLabel] = []
    # names drawn as outlines cannot be read reliably: number them instead
    # (outlined names read as numbers are read: 2518106-005's years, drawn
    # as outlines and turned a quarter, between the ticks)
    # (or as dates: electronics-11-03827-016's Excel months "2014-02",
    # read off slanted outlines - normalise/outlined_text/slanted.py)
    readable = all(tx.get("text") and (not tx.get("outlined") or tx.get("value") is not None or
                                       outline_readable(text_of(tx).strip()))
                   for _, tx, _ in pairs)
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
    if debug:
        print(f"[debug] nominal {orient}-axis: {[(round(t, 1), v) for (t, v), _ in out]}",
              file=sys.stderr)
    return out


_SNAP_DEG = 15  # angles snapped to 0, 90, 180 within 15 degrees


def snapped_angle(angles: list[float]) -> int | None:
    """Common reading direction of labels: 0, 90, -90 or 180 (None if mixed
    or oblique)."""
    if not angles:
        return None
    snaps = []
    for a in angles:
        s = min((0, 90, -90, 180, -180), key=lambda r: abs(a - r))
        if abs(a - s) > _SNAP_DEG:
            return None
        snaps.append(180 if s == -180 else s)
    return snaps[0] if all(s == snaps[0] for s in snaps) else None


_OTHER_SIDE_COST = 1000.0  # a label on the far side costs this much more
_SHARED_SLACK_PT = 0.5     # a label within an axis's extent: 0.5 pt
_SHARED_MIN = 3            # a shared axis keeps 3 labels or more


_MISFIT_MIN = 3        # a scale judges a label it shares when fitted to 3 labels or more
_MISFIT_FRAC = 0.05    # and the label is off it by over 5% of its range (log: 0.05 decade) (2308.04748-008)


def _misfits(a: Axis, tick: float, v: object) -> bool:
    """Does axis a's scale, fitted to three labels or more, leave out the
    label of value v at `tick` (off by over 5% of its range; log scales
    0.05 decade)?  2308.04748-008: the x axis's 0 under the plot's corner,
    straddling the y axis line, taken by the y axis for its lowest tick
    (8, 10 ... 16 above it; the fit dropped it)."""
    m = a["map"]
    if m["kind"] not in ("linear", "log") or m.get("n", 0) < _MISFIT_MIN or \
            not isinstance(v, (int, float)) or isinstance(v, bool):
        return False
    got = map_number(m, tick)
    if m["kind"] == "log":
        return v > 0 and got > 0 and abs(math.log10(got / v)) > _MISFIT_FRAC
    return abs(got - v) > _MISFIT_FRAC * (m.get("range") or 0.0)


_WEAK_NEAR_PT = 4.0  # a two-label axis within 4 pt of a stronger one yields
_ROWS_SAME_PT = 1.0  # two tick rows of one axis: line and ends within 1 pt


def _same_axis_rows(a: Axis, b: Axis) -> bool:
    """Whether axes a and b are two tick rows (major and minor) of one
    axis: one orientation, one line, the same ends (within 1 pt)."""
    return (a["orient"] == b["orient"] and a["has_line"] and b["has_line"] and
            abs(a["pos"] - b["pos"]) <= _ROWS_SAME_PT and
            abs(a["lo"] - b["lo"]) <= _ROWS_SAME_PT and abs(a["hi"] - b["hi"]) <= _ROWS_SAME_PT)


def resolve_shared_labels(axes: list[Axis]) -> list[Axis]:
    """A tick label belongs to one axis only.  Mirrored tick rows (ticks on
    all four sides of a box) and neighbouring panels can reach the same
    labels; each label goes to the axis line nearest to it, and axes left
    with too few labels are dropped.  Labels that one axis reads as a
    numeric scale go to it rather than to a nearer axis that takes them for
    categories (a grid line of a plot beside the y labels of an inset in
    it) - but never across another claimant's axis line: a label lies on
    the outside of its axis, so an axis whose line runs between the label
    and a second claimant takes it (Memory_systems_cacheDRAMdisk-051: bar
    edges inside a bar chart read as ticks and fitted its category labels
    0.8, 1.6, ... 25.6 to log and linear scales).  A scale fitted to three
    labels or more that leaves a shared label out yields it to a claimant
    whose scale fits it (2308.04748-008)."""
    def dist(a: Axis, tx: Label) -> float:
        b = tx["bbox"]
        lo, hi = (b[0], b[2]) if a["orient"] == "y" else (b[1], b[3])
        d = max(lo - a["pos"], a["pos"] - hi, 0.0)
        # a label never lies inside the box of the axis it belongs to
        if a.get("inside") and ((lo + hi) / 2 - a["pos"]) * a["inside"] > 0:
            d += _OTHER_SIDE_COST
        return d
    def across(a: Axis, b: Axis, tx: Label) -> bool:
        """The line of axis a runs between label tx and axis b."""
        if not a["has_line"] or a["orient"] != b["orient"]:
            return False
        k = 0 if a["orient"] == "x" else 1
        c = tx["center"][k]
        if not a["lo"] - _SHARED_SLACK_PT <= c <= a["hi"] + _SHARED_SLACK_PT:
            return False
        lab = tx["center"][1 - k]
        return (lab - a["pos"]) * (b["pos"] - a["pos"]) < 0 and abs(b["pos"] - a["pos"]) > _SHARED_SLACK_PT
    claims = {}
    for ai, a in enumerate(axes):
        for _, tx in a.get("labels", ()):
            claims.setdefault(id(tx), []).append(ai)
    def scale_n(a: Axis) -> int:
        m = a["map"]
        return 0 if m["kind"] == "nominal" else m.get("n", 0)

    def weak(a: Axis, k: int) -> bool:
        """Fitted to two labels where another claimant of the label, its
        line another within 4 pt and along all of this one's (on one line,
        a long line's panels share labels as before: histogram.pdf), fits a scale to
        three or more (s41586-025-09215-4-005's panel c: stray
        strokes of error bars below the x axis, read as ticks on a line of
        their own, fitted 10, 20 and 30, 40 apart; the axis itself fits
        all four)."""
        return 0 < scale_n(a) <= 2 and any(
            scale_n(axes[aj]) >= 3 and axes[aj]["orient"] == a["orient"] and
            _SHARED_SLACK_PT < abs(axes[aj]["pos"] - a["pos"]) <= _WEAK_NEAR_PT and
            axes[aj]["lo"] - 1.0 <= a["lo"] and a["hi"] <= axes[aj]["hi"] + 1.0 for aj in claims[k])
    owner = {}
    for ai, a in enumerate(axes):
        cat = 1 if is_nominal(a) else 0
        for (tick, v), tx in a.get("labels", ()):
            k = id(tx)
            wk = 1 if weak(a, k) else 0
            if any(aj != ai and across(axes[aj], a, tx) and (wk or not weak(axes[aj], k)) for aj in claims[k]):
                continue
            # (a scale that leaves the label out yields it to one that
            # fits it: 2308.04748-008's corner 0 - only between claimants)
            mis = 1 if len(claims[k]) > 1 and _misfits(a, tick, v) else 0
            # (a scale that leaves the label out ranks with the category
            # axes, not before them: ICSE24_Extrapolation-007's heat maps,
            # each map's last name "3" also reached by the next map's y
            # scale 25 ... 125, which it misfits, lost to it)
            d = (max(cat, mis), wk + mis, dist(a, tx))
            if k not in owner or d[:2] < owner[k][0][:2] or \
                    (d[:2] == owner[k][0][:2] and d[2] < owner[k][0][2] - 1e-6) or \
                    (d[:2] == owner[k][0][:2] and abs(d[2] - owner[k][0][2]) <= 1e-6 and
                     _same_axis_rows(a, axes[owner[k][1]]) and scale_n(a) > scale_n(axes[owner[k][1]])):
                # (two tick rows of one axis, as near: the scale fitting
                # more labels takes it - 0307278v2-004's right graph, major
                # ticks fitting 10^-3 ... 10^-1 and minor ticks fitting two
                # of them, a tick off; panels sharing a long line keep the
                # first claimant: histogram.pdf)
                owner[k] = (d, ai)
    out: list[Axis] = []
    for ai, a in enumerate(axes):
        def owned(labels: list[_L], ai: int = ai) -> list[_L]:
            return [(tv, tx) for tv, tx in labels if id(tx) in owner and owner[id(tx)][1] == ai]
        b: Axis | None
        if is_nominal(a):
            names = a.get("labels") or []
            kept_names = owned(names)
            if len(kept_names) == len(names):
                out.append(a)
                continue
            name_ticks = LabelPairs.of(kept_names)
            b = None if len(kept_names) < _SHARED_MIN else new_axis(
                {**a, "map": nominal_map(kept_names), "ticks": name_ticks, "labels": kept_names,
                 "label_angle": snapped_angle(name_ticks.angles)})
        else:
            nums = a.get("labels") or []
            kept_nums = owned(nums)
            if len(kept_nums) == len(nums):
                out.append(a)
                continue
            pairs = LabelPairs.of(kept_nums)
            m = fit_axis(pairs)
            b = None if m is None else new_axis({**a, "map": m, "ticks": pairs, "labels": kept_nums,
                                                 "label_angle": snapped_angle(pairs.angles)})
        if b is not None:
            out.append(b)
    return out


resolve_named_tuple(ScaleNote, globals())


# label values read as a whole axis: durations, months under years, short
# years (moved here from scales, which no longer reads text)


