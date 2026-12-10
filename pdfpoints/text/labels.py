"""Tick labels: pairing ticks with the label texts beyond them, splitting
strings that hold several labels, category labels, labels shared by
neighbouring axes and axis multipliers such as "x10^-9".  (Turning the
labels into a scale - linear, log, months and years, durations - is
scales.py's.)
"""

from __future__ import annotations

import bisect
import math
import re
import sys
from collections.abc import Sequence
from typing import TYPE_CHECKING, Any, NamedTuple, cast

from ..geometry import median
from ..model import (
    Axis,
    AxisMap,
    Label,
    Labelled,
    LabelPairs,
    Line,
    Point,
    ScaleTicks,
    Text,
    TickGroup,
    centres_of,
    resolve_named_tuple,
    text_of,
)
from ..scales import fit_axis, nominal_map
from .items import SHORT_YEAR_RE, duration_parts, parse_number

if TYPE_CHECKING:
    from ..page import Page


_SLANT_DEG = 15     # turned labels within 15 degrees of upright
_SIDEWAYS_DEG = 75  # sideways labels: within 75 degrees of vertical
_ANCHOR_UP = 0.35   # a turned label's anchor: 0.35 of its size up from its end
_ENDS_TURN_DEG = 1.0  # x labels paired by their ends: all turned by 1 degree or more


def label_anchor(tx: Label, orient: str, axis_pos: float) -> float:
    """Coordinate along the axis that a (possibly slanted) label points at:
    the end of the text nearest to the axis line."""
    i = 0 if orient == "x" else 1
    if centres_of(tx):                     # outlined word: nearest glyph
        c = min(centres_of(tx), key=lambda c: abs(c[1 - i] - axis_pos))
        return c[i]
    ang = abs(tx.get("angle", 0.0)) % 180
    if orient == "x" and tx["rotated"] and abs(ang - 90) <= _SLANT_DEG:
        return tx["center"][i]             # upright text: centred on its tick
    if (orient == "x" and tx["rotated"]) or (orient == "y" and abs(ang - 90) < _SIDEWAYS_DEG and tx["rotated"]):
        p0, p1 = tx["p0"], tx["p1"]
        end = p0 if abs(p0[1 - i] - axis_pos) < abs(p1[1 - i] - axis_pos) else p1
        # the middle of the text's end, not its baseline end: 0.35 em up
        # (3485513-020's labels slanted 60 degrees point 0.9 pt nearer
        # their columns of points)
        up = tx.get("up")                  # (a Text's: a Blob has none)
        if isinstance(up, tuple) and (up[0] or up[1]):
            n = math.hypot(up[0], up[1])
            return float(end[i] + up[i] / n * _ANCHOR_UP * (tx.get("size") or 0.0))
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
        c = 0.5 * (b[1] + b[3])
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
_NOM_ROW_SIZE = 0.25     # labels of a row: sizes within 25%
_NOM_ROW_GAP = 0.6       # rows within 0.6 of the median size
_END_TICK_PT = 0.5       # a tick at an axis end: within 0.5 pt
_NOM_MIN_PLACES = 0.6    # labels on 60% of the places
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
_NOM_TWO_GRID = 0        # two names on grid lines standing in for ticks: no category axis (1: they may be)


_LINE_GAP_EMS = 0.6    # a category name's second line: under 0.6 of a font size from the first
_LINE_ALIGN_EMS = 0.5  # centred on it (x) or level with it on the axis side (y), within half a size
_LINE_SIZE_FRAC = 0.1  # in the same size, within 10%
_LINE_LEVEL_EMS = 0.3  # and alone on its line: no word level with it (within 0.3 size) a size away


# a label paired with a category place: (place, the label, its distance off it)
_Placed = tuple[float, Label, float]


def _join_second_lines(pairs: list[_Placed], orient: str, apos: float | None, *, page: Page) -> list[_Placed]:
    """Category names of two lines joined (2602.04824v1-010: seaborn's
    "Strongly" over "Disagree", at the top of its heat maps and beside
    them): a label line of the same size that no category took, next to
    a paired name - under an x axis's name (or over it), centred on it,
    the far side from the axis line; beside a y axis's name, above or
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
    for place, tx, d in pairs:
        if not text_of(tx).strip():
            # (an unread name, outlines: no line of words to join to it -
            # Memory_systems_cacheDRAMdisk-095's diagram failed the page)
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
                if abs((c[0] + c[2]) / 2 - (b[0] + b[2]) / 2) > _LINE_ALIGN_EMS * size:
                    continue
                # (the far side: away from the axis line)
                if apos is not None and abs((c[1] + c[3]) / 2 - apos) < abs((b[1] + b[3]) / 2 - apos):
                    continue
            else:
                left = apos is None or (b[0] + b[2]) / 2 < apos
                edge = (c[2], b[2]) if left else (c[0], b[0])
                if abs(edge[0] - edge[1]) > _LINE_ALIGN_EMS * size:
                    continue
                mid = (min(b[1], c[1]) + max(b[3], c[3])) / 2
                if abs(mid - place) >= abs((b[1] + b[3]) / 2 - place):
                    continue
            # (a line of its own: not a word of a longer line - 2408.10327v1-
            # 008's "bug" of "No future bug patches supported", under "No
            # more new features" in its legend)
            if any(u is not t and abs(u["bbox"][1] - c[1]) <= _LINE_LEVEL_EMS * size and
                   max(u["bbox"][0] - c[2], c[0] - u["bbox"][2]) <= size
                   for u in page.text_facts.nominal_labels):
                continue
            if best is None or gap < best[0]:
                best = (gap, t)
        if best is None:
            out.append((place, tx, d))
            continue
        t = best[1]
        taken.add(id(t))
        top, low = (t, tx) if t["bbox"][3] > b[3] else (tx, t)
        c = t["bbox"]
        joined = cast(Text, {**tx, "text": f"{text_of(top).strip()} {text_of(low).strip()}",
                             "bbox": (min(b[0], c[0]), min(b[1], c[1]), max(b[2], c[2]), max(b[3], c[3]))})
        out.append((place, joined, d))
    return out


def nominal_axis(g: TickGroup, orient: str, line: Line | None, debug: bool, *, page: Page) -> list[Labelled] | None:
    """Ticks labelled with words (category names): the axis maps a position
    to the label of the nearest category.  Categories sit at the ticks or,
    as in Excel, midway between ticks that separate them.  Labels that
    cannot be read (text drawn as outlines) are numbered #1, #2, ... in
    axis order."""
    if line is None or len(g["pos"]) < 2:
        return None
    alo, ahi, apos = line
    ticks = g["pos"]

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

    def match(places: list[float]) -> list[_Placed]:
        """Pair category positions with label candidates beside the axis:
        [(position, text item, off-centre distance)]."""
        if len(places) < 2:
            return []
        spacing = min(b - a for a, b in zip(places, places[1:]))
        cands = []
        for j, tx in enumerate(page.text_facts.nominal_labels):
            b = tx["bbox"]
            s = tx["size"] or 1.0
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
        cands = [c for c in cands if abs(c[4] - ms) <= _NOM_ROW_SIZE * ms and
                 abs(c[3] - row2.get(c[1], mg)) <= _NOM_ROW_GAP * ms]
        cands.sort()
        used_t, used_l, pairs = set(), set(), []
        for d, i, j, _gp, _s in cands:
            if i in used_t or j in used_l:
                continue
            used_t.add(i)
            used_l.add(j)
            pairs.append((places[i], page.text_facts.nominal_labels[j], d))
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
    if len(pairs) < _NOM_MIN and not two and not (g.get("two_known") and len(pairs) == 2):
        return None
    # categories are spread along a real axis, not crowded into specks
    # (the sides of small multiples may be shorter: 2411.16433v1-066's bar
    # charts, 24 pt wide)
    # (categories 3 pt apart at least - 1 pt when the labels are known, two
    # rows of rising numbers merged: VaskeBeaman2006-Lessonslearned-003's
    # Figure 1f, 2.8 pt apart)
    if (ahi - alo < _NOM_MIN_LENGTH_PT and not g.get("small_multiple")) or min(b[0] - a[0] for a, b in zip(pairs, pairs[1:])) < \
            (1.0 if g.get("label_pairs") else _NOM_MIN_GAP_PT):
        return None
    pairs = _join_second_lines(pairs, orient, apos, page=page)
    out: list[Labelled] = []
    # names drawn as outlines cannot be read reliably: number them instead
    # (outlined names read as numbers are read: 2518106-005's years, drawn
    # as outlines and turned a quarter, between the ticks)
    readable = all(tx.get("text") and (not tx.get("outlined") or tx.get("value") is not None)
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


_JOIN_GAP_EMS = 0.5   # digit strings under half a font size apart may be one number
_JOIN_SIZE = 0.1      # in one size, within 10%
_JOIN_LEVEL = 0.2     # on one baseline, within 0.2 of the size
_JOIN_CLOSER = 0.5    # joined, centred on a tick twice as closely as each part


def join_digits_at_ticks(ticks: list[float], orient: str, numeric: list[Text]) -> list[Text]:
    """The digits of one label may be set as separate numbers: drawn one
    by one, or moved apart in a TJ, by more than a space (make-test-pdfs.sh's
    thr-read.interpreter._SPACE_EMS and _TJ_SPLIT_EMS above their
    thresholds: 2 and 0 for 20, which read alone make a scale ten times
    too small that fits as well).  Upright digit strings in one size on one
    baseline, under half a size apart, are joined when the joined number is
    centred on a tick (within 0.12 of the spacing), every part nearest
    that tick and the join at most half as far from it as each part."""
    if len(ticks) < 2 or orient != "x":
        return numeric
    spacing = min(b - a for a, b in zip(ticks, ticks[1:]))
    if spacing <= 0:
        return numeric

    def digits(tx: Text) -> bool:
        t = (tx.get("text") or "").strip()
        return bool(t) and not tx.get("rotated") and t.lstrip("-\u2212").isdigit() and "bbox" in tx

    def nearest(lo: float, hi: float) -> tuple[float, float]:
        c = (lo + hi) / 2
        t = min(ticks, key=lambda t: abs(c - t))
        return abs(c - t), t

    used: set[int] = set()
    out: list[Text] = []
    cand = sorted((tx for tx in numeric if digits(tx)), key=lambda tx: tx["bbox"][0])
    joined: dict[int, Text] = {}
    for i, a in enumerate(cand):
        if id(a) in used:
            continue
        run = [a]
        for b in cand[i + 1:]:
            last = run[-1]
            sz = last["size"]
            gap = b["bbox"][0] - last["bbox"][2]
            if id(b) in used or abs(b["size"] - sz) > _JOIN_SIZE * sz or \
                    abs(b["p0"][1] - last["p0"][1]) > _JOIN_LEVEL * sz or (b.get("text") or "").strip()[:1] in "-\u2212":
                continue
            if gap < -_JOIN_LEVEL * sz or gap > _JOIN_GAP_EMS * sz:
                if gap > _JOIN_GAP_EMS * sz:
                    break
                continue
            run.append(b)
        if len(run) < 2:
            continue
        off, tick = nearest(run[0]["bbox"][0], run[-1]["bbox"][2])
        parts = [nearest(t["bbox"][0], t["bbox"][2]) for t in run]
        # (the joined number on a tick, nearer it than each part by half,
        # and every part nearest that tick: not neighbouring labels)
        if off > _SPLIT_OFF * spacing or any(t != tick or off > _JOIN_CLOSER * d for d, t in parts):
            continue
        txt = "".join((t["text"] or "").strip() for t in run)
        v = parse_number(txt)
        if v is None:
            continue
        b0 = run[0]["bbox"]
        bb = (b0[0], min(t["bbox"][1] for t in run), run[-1]["bbox"][2], max(t["bbox"][3] for t in run))
        j: Text = {**run[0], "text": txt, "value": v, "p1": run[-1]["p1"], "bbox": bb,
                   "center": ((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2),
                   "glyphs": [g for t in run for g in t.get("glyphs", ())]}
        j.pop("apart", None)
        used.update(id(t) for t in run)
        joined[id(run[0])] = j
    if not used:
        return numeric
    for tx in numeric:
        if id(tx) in joined:
            out.append(joined[id(tx)])
        elif id(tx) not in used:
            out.append(tx)
    return out


_PIECE_GAP_EMS = 0.8    # a label's pieces under 0.8 of a font size apart
_PIECE_LEVEL_EMS = 0.2  # on one baseline within 0.2 of a size
_PIECE_SIZE = 0.4       # sizes within 40% (an outlined piece with superscripts is read taller)


def join_label_pieces(numeric: list[Text]) -> list[Text]:
    """Tick labels set in pieces that read as other numbers alone: a logit
    axis's "1−10^−2" as "1" and "−10^−2" (matplotlib's pgf backend sets
    the binary minus with space round it, rsvg's outlines too: the
    user's matplotlib-pgfpdflatex-kinds and -svg-rsvg-kinds page 2) - an
    upright "1" with a negative power of ten just after it on its
    baseline ("−10^−2", under 0.8 of a size apart, sizes within 40%) is 1
    minus that much.  (A stacked fraction, pgf's "1/2" set as \\frac12,
    stays two numbers: close y labels look the same.)"""
    ups = [t for t in numeric if not t.get("rotated") and "bbox" in t and t.get("value") is not None]
    used: set[int] = set()
    made: dict[int, Text] = {}
    for a in ups:
        ta = (a.get("text") or "").strip()
        if id(a) in used or not ta.isdigit():
            continue
        for b in ups:
            if b is a or id(b) in used:
                continue
            tb = (b.get("text") or "").strip()
            sa, sb = a["size"], b["size"]
            sz = min(sa, sb)
            if abs(sa - sb) > _PIECE_SIZE * max(sa, sb):
                continue
            vb = float(b["value"] or 0.0)
            if ta == "1" and tb[:1] in "-\u2212" and "^" in tb and -1 < vb < 0 and \
                    abs(a["bbox"][1] - b["bbox"][1]) <= _PIECE_LEVEL_EMS * sz and \
                    0 <= b["bbox"][0] - a["bbox"][2] <= _PIECE_GAP_EMS * sz:
                txt, v = "1\u2212" + tb[1:], 1 + vb
            else:
                continue
            bb = (min(a["bbox"][0], b["bbox"][0]), min(a["bbox"][1], b["bbox"][1]),
                  max(a["bbox"][2], b["bbox"][2]), max(a["bbox"][3], b["bbox"][3]))
            j: Text = {**a, "text": txt, "value": v, "bbox": bb,
                       "center": ((bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2)}
            j.pop("apart", None)
            used.update((id(a), id(b)))
            made[id(a)] = j
            break
    if not used:
        return numeric
    return [made.get(id(t), t) for t in numeric if id(t) in made or id(t) not in used]


_SPLIT_REACH = 0.3  # labels within 0.3 of a spacing of the ticks
_SPLIT_OFF = 0.12   # a label over 0.12 of a spacing off its tick is between ticks


def split_labels_at_ticks(ticks: list[float], orient: str, numeric: list[Text]) -> list[Text]:
    """Labels of neighbouring ticks may be written as one string ('510 20'
    for 5, 10 and 20).  A numeric text covering two or more ticks is cut
    into digit groups, each centred on one tick; no group spans a word
    space."""
    if len(ticks) < 2:
        return numeric
    spacing = min(b - a for a, b in zip(ticks, ticks[1:]))
    k = 0 if orient == "x" else 1
    out = []
    for tx in numeric:
        allg = list(tx.get("glyphs", ()))
        gl = [g for g in allg if not g[0].isspace()]
        if tx["rotated"] or len(gl) < 2:
            out.append(tx)
            continue
        # (a group never spans a word space: 460-066's "1940 1960 1980
        # 2000" over a lattice's right column was cut at the panels' grid
        # lines into "1940196", "1", "9802000")
        spaced = set()                       # gl indexes with a space before them
        chars = [g[0] for g in allg]
        txt0 = tx.get("text") or ""
        if sum(1 for c in txt0 if not c.isspace()) == len(gl):
            chars = list(txt0)               # (the spaces kept in the text only)
        n_seen = 0
        for ch in chars:
            if ch.isspace():
                spaced.add(n_seen)
            else:
                n_seen += 1
        lo, hi = tx["bbox"][k], tx["bbox"][k + 2]
        inside = [t for t in ticks if lo - _SPLIT_REACH * spacing <= t <= hi + _SPLIT_REACH * spacing]
        if len(inside) < 2:
            out.append(tx)
            continue
        n = len(gl)
        def centre(i: int, j: int, gl: list[tuple[str, Point, Point]] = gl) -> float:
            return (gl[i][1][k] + gl[j - 1][2][k]) / 2
        # dynamic programme: best[i][m] = (cost, number of groups, previous
        # state) for glyphs[:i] cut into groups, the last one centred on
        # tick m-1 (ticks may stay unlabelled)
        INF = float("inf")
        best: list = [[(INF, 0, None)] * (len(inside) + 1) for _ in range(n + 1)]
        best[0][0] = (0.0, 0, None)
        for i in range(n):
            for m in range(len(inside) + 1):
                c0, k0, _ = best[i][m]
                if c0 == INF:
                    continue
                for j in range(i + 1, n + 1):
                    if any(q in spaced for q in range(i + 1, j)):
                        break                            # (across a space)
                    cj = centre(i, j)
                    for m2 in range(m, len(inside)):
                        d = abs(cj - inside[m2])
                        if d > _SPLIT_OFF * spacing:      # labels are centred on ticks
                            continue
                        # every label found earns a bonus: prefer the cut
                        # into the most labels, then the best centred one
                        cost = c0 + d - spacing
                        if cost < best[j][m2 + 1][0]:
                            best[j][m2 + 1] = (cost, k0 + 1, (i, m))
        ends = [(best[n][m][0], m) for m in range(1, len(inside) + 1)
                if best[n][m][0] < INF and best[n][m][1] >= 2]
        if not ends:
            out.append(tx)
            continue
        _, m = min(ends)
        groups, j = [], n
        while m:
            i, pm = best[j][m][2]
            groups.append((i, j))
            j, m = i, pm
        groups.reverse()
        parts = []
        for i, j in groups:
            txt = "".join(g[0] for g in gl[i:j])
            v = parse_number(txt)
            if v is None:
                break
            p0, p1 = gl[i][1], gl[j - 1][2]
            part: Text = {**tx, "text": txt, "value": v, "p0": p0, "p1": p1, "glyphs": gl[i:j]}
            b = tx["bbox"]
            nb = list(b)
            nb[k], nb[k + 2] = min(p0[k], p1[k]), max(p0[k], p1[k])
            part["bbox"] = (nb[0], nb[1], nb[2], nb[3])
            c = list(tx["center"])
            c[k] = (nb[k] + nb[k + 2]) / 2
            part["center"] = (c[0], c[1])
            parts.append(part)
        out.extend(parts if len(parts) == len(groups) else [tx])
    return out


def assign_labels(ticks: list[float], orient: str, outer: float, sign: int, numeric: list[Text]) -> ScaleTicks:
    """Pair each tick with the numeric label just beyond it (on the `sign`
    side of `outer`, centred on the tick).  Each label and each tick is used
    once, best matches first.  Returns a ScaleTicks list of (tick, value).

    A y label turned along the axis may end at its tick instead
    (Seongmin-PhD-044: ggplot's turned y labels, justified to the tick),
    and so may x labels all slanted (1 to 75 degrees):
    pairing by either end is used only when it pairs two or more labels
    more than centring does (an end may lie near the next tick)."""
    centred = _assign_labels(ticks, orient, outer, sign, numeric, False)
    between = _between_ticks(ticks, orient, outer, sign, numeric, centred)
    if between is not None:
        return between
    if len(centred) < len(ticks):
        # (labels reaching over the tick ends: reportlab places them by
        # Helvetica's widths, an SVG renderer draws them in a wider font -
        # the user's reportlab-svg-libreoffice-sigdigits page 4, its y
        # labels up to 5.5 pt into the ticks and over the axis line)
        loose = _assign_labels(ticks, orient, outer, sign, numeric, False, loose=True)
        if len(loose) >= len(centred) + 2:
            centred = loose
    # (x labels by their ends only when slanted - make-test-pdfs.sh's
    # thr-axes.build._SLANT_MIN_DEG, labels turned 4.5 to 5.5 degrees ending at
    # their ticks; upright or quarter-turned years between the ticks stay
    # centred: 2518106-005, ssrn-305481-031)
    turned = numeric if orient == "y" else \
        [t for t in numeric if _ENDS_TURN_DEG <= abs(((t.get("angle") or 0.0) + 90) % 180 - 90) <= _SIDEWAYS_DEG]
    if not turned:
        return centred
    ends = _assign_labels(ticks, orient, outer, sign, turned, True)
    return ends if len(ends) >= len(centred) + 2 else centred


_BETWEEN_MIN = 3        # labels between ticks: three or more
_BETWEEN_NEARER = 0.5   # their mean offset from the midpoints under half that from the ticks


def _between_ticks(ticks: list[float], orient: str, outer: float, sign: int, numeric: list[Text], centred: ScaleTicks) -> ScaleTicks | None:
    """Labels centred between the ticks, as Excel sets them when the ticks
    separate the categories (418878main_FSWC_Final_Report-031: years
    1968, 1970 ... each centred in its year's slot, half a slot past the
    tick before it): paired with the ticks' midpoints when pairing at the
    ticks pairs three or more but leaves some out, the midpoints pair more,
    and their mean offset is under half that from the ticks.  The pairs are marked .between with the
    value of one slot (the labels' values over the slots between them);
    None when the labels are at the ticks."""
    if len(ticks) < 3 or not all(a < b for a, b in zip(ticks, ticks[1:])):
        return None
    mids = [0.5 * (a + b) for a, b in zip(ticks, ticks[1:])]
    halves = _assign_labels(mids, orient, outer, sign, numeric, False)
    # (more labels than at the ticks: 19 years against 12 - labels that
    # pair as well at the ticks are at the ticks, swed-bank's and
    # 2407.03385v3's category numbers)
    if len(halves) < _BETWEEN_MIN or len(halves) <= len(centred):
        return None
    # (and only labels already made a scale at the ticks, leaving some out:
    # fewer go on to be read as categories midway between the ticks,
    # nominal_axis - 2014_JPL-State_of_SW_Jun-29-031's years)
    if len(centred) < _BETWEEN_MIN:
        return None
    k = 0 if orient == "x" else 1

    def off(pairs: ScaleTicks) -> float:
        total: float = sum(abs(tx["center"][k] - t) for (t, _), tx in zip(pairs, pairs.items))
        return total / len(pairs)
    if centred and off(halves) >= _BETWEEN_NEARER * off(centred):
        return None
    # (the value of one slot: the labels' values over the slots between
    # them - the ticks are drawn on whole points, 7.26 or 7.86 pt apart)
    i0, i1 = mids.index(halves[0][0]), mids.index(halves[-1][0])
    if i1 == i0 or not all(isinstance(v, (int, float)) for _, v in halves):
        return None
    halves.between = (halves[-1][1] - halves[0][1]) / (i1 - i0)
    return halves


_PAIR_REACH_EMS = 0.8   # a label within 0.8 font sizes along
_PAIR_ENDS_EMS = 0.3    # a turned label's ends within 0.3 of a font size
_PAIR_FAR_EMS = 1.5     # 1.5 font sizes for turned labels
_PAIR_BEFORE_EMS = 0.5  # a label from half a font size inside
_PAIR_LOOSE_EMS = 1.0   # (a font size when that pairs more: assign_labels, its middle still outside)
_PAIR_AFTER_EMS = 5     # to 5 font sizes outside its axis
_PAIR_LIMIT = 0.5       # at most half a spacing from its tick
_PAIR_GAP_COST = 0.2    # cost of a label's distance from the axis


def _assign_labels(ticks: list[float], orient: str, outer: float, sign: int, numeric: list[Text], by_ends: bool,
                   loose: bool = False) -> ScaleTicks:
    spacing = min((b - a for a, b in zip(ticks, ticks[1:])), default=0) or 1e9
    ordered = all(a <= b for a, b in zip(ticks, ticks[1:]))
    cands = []
    for j, tx in enumerate(numeric):
        size = tx["size"] or 1.0
        x0, y0, x1, y1 = tx["bbox"]
        cx, cy = tx["center"]
        # ref: the label's position along the axis; gap: its distance
        # beyond the tick ends; ptol: how far off-centre it may be
        refs = None
        if orient == "y":           # tick is horizontal, labels left/right
            ref = cy
            gap = (outer - x1) if sign < 0 else (x0 - outer)
            ptol = _PAIR_REACH_EMS * size
            ang = abs(tx.get("angle", 0.0)) % 180
            if by_ends and tx["rotated"] and abs(ang - 90) <= _SLANT_DEG:
                # (either end may point at the tick, at a small cost)
                refs = [(cy, 0.0), (y0, _PAIR_ENDS_EMS * size), (y1, _PAIR_ENDS_EMS * size)]
        else:                       # tick is vertical, labels below/above
            ang = abs(tx.get("angle", 0.0)) % 180
            if tx["rotated"] and abs(ang - 90) > _SLANT_DEG:
                # oblique labels point at their tick with the end
                # nearest to the axis
                p0, p1 = tx["p0"], tx["p1"]
                anc = p1 if abs(p1[1] - outer) < abs(p0[1] - outer) else p0
                ref = anc[0]
                ptol = _PAIR_FAR_EMS * size
            else:
                ref = cx
                ptol = _PAIR_REACH_EMS * size
                if by_ends:
                    # (either end may point at the tick: labels turned a
                    # little, right end at the tick - make-test-pdfs.sh's
                    # thr-axes.build._SLANT_MIN_DEG, 4.5 to 5.5 degrees)
                    refs = [(cx, 0.0), (x0, _PAIR_ENDS_EMS * size), (x1, _PAIR_ENDS_EMS * size)]
            gap = (outer - y1) if sign < 0 else (y0 - outer)
        if gap < -(_PAIR_LOOSE_EMS if loose else _PAIR_BEFORE_EMS) * size or gap > _PAIR_AFTER_EMS * size:
            continue                          # on the wrong side, or too far
        if loose and ((cx if orient == "y" else cy) - outer) * sign <= 0:
            continue                          # (its middle on the label side)
        lim = min(ptol, _PAIR_LIMIT * spacing + 1e-9)
        for at, cost in refs or [(ref, 0.0)]:
            # the ticks it may be centred on (by bisection: rows of ticks
            # can be long and labels many)
            if ordered:
                near = range(bisect.bisect_left(ticks, at - lim),
                             bisect.bisect_right(ticks, at + lim))
            else:
                near = range(len(ticks))
            for i in near:
                dperp = abs(at - ticks[i])
                if dperp > lim:
                    continue                  # not centred on this tick
                cands.append((dperp + cost + _PAIR_GAP_COST * max(gap, 0), i, j))
    # greedy matching: the best centred, closest pairs first
    cands.sort()
    used_t, used_x, trip = set(), set(), []
    for _, i, j in cands:
        v = numeric[j]["value"]
        if i in used_t or j in used_x or v is None:
            continue
        used_t.add(i)
        used_x.add(j)
        trip.append((ticks[i], v, numeric[j]))
    trip.sort(key=lambda t: t[0])
    return ScaleTicks([(t, v) for t, v, _ in trip], [tx.get("angle", 0.0) for _, _, tx in trip],
                      [tx for _, _, tx in trip])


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
    0.8, 1.6, ... 25.6 to log and linear scales)."""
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
        cat = 1 if a["map"]["kind"] == "nominal" else 0
        for _, tx in a.get("labels", ()):
            k = id(tx)
            wk = 1 if weak(a, k) else 0
            if any(aj != ai and across(axes[aj], a, tx) and (wk or not weak(axes[aj], k)) for aj in claims[k]):
                continue
            d = (cat, wk, dist(a, tx))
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
    out = []
    for ai, a in enumerate(axes):
        labels = a.get("labels")
        if not labels:
            out.append(a)
            continue
        kept = [(tv, tx) for tv, tx in labels if id(tx) in owner and owner[id(tx)][1] == ai]
        if len(kept) == len(labels):
            out.append(a)
            continue
        pairs = LabelPairs.of(kept)
        m: AxisMap | None
        if a["map"]["kind"] == "nominal":
            m = nominal_map(kept) if len(kept) >= _SHARED_MIN else None
        else:
            assert isinstance(pairs, ScaleTicks)      # (a scale's labels are numbers)
            m = fit_axis(pairs)
        if m is None:
            continue
        b: Axis = {**a, "map": m, "ticks": pairs, "labels": kept,
                   "label_angle": snapped_angle(pairs.angles)}
        out.append(b)
    return out


_MULT_RE = re.compile(r"^(?:[x\u00d7*\u00b7\u22c5]\s*)?(?:10\^|1e)([+-]?\d+)$")
# matplotlib's offset at an axis's end, added to every value: "+1e6",
# "-2.5e3", "+1000000" (unicode minus read as "-")
# (a "+" or an exponent: a plain negative number beside an axis's end is a
# value - 2028-36058-001-007's mean valence "-1.55" printed beside its last bar)
_OFFSET_RE = re.compile(r"^(?:(\+)\s*(\d+(?:\.\d*)?)(?:e([+-]?\d+))?|([+-])\s*(\d+(?:\.\d*)?)e([+-]?\d+))$")


_MULT_BELOW_EMS = 0.5  # a multiplier from half a font size below the axis's end
_MULT_REACH_EMS = 3    # to 3 font sizes past it
_MULT_SIDE_EMS = 6     # beside the axis within 6 font sizes
_MULT_LEVEL_EMS = 2.5  # level with its labels within 2.5 font sizes


class ScaleNote(NamedTuple):
    """A note written once at a scale's end (scale_notes): a power of ten
    ("x10^-9", "1e7": `power`) or an offset added to every value ("+1e6":
    `offset`), never both."""
    text: Text
    power: int | None
    offset: float | None


resolve_named_tuple(ScaleNote, globals())


def scale_notes(texts: Sequence[Text]) -> list[ScaleNote]:
    """The detector of scale-end notes, for axes (apply_axis_multipliers)
    and colour bars (charts.colourbar): every unturned text that reads as a
    power of ten or as an offset, in text order.  Where a scale takes one
    is each scale's own decision (_axis_note_distance, colourbar's
    _bar_note_distance): the nearest in place."""
    out: list[ScaleNote] = []
    for t in texts:
        if t["rotated"]:
            continue
        s = _plain(t)
        m = _MULT_RE.match(s)
        if m:
            out.append(ScaleNote(t, int(m.group(1)), None))
            continue
        o = _OFFSET_RE.match(s)
        if o:
            sign, mant, ex = (o.group(1), o.group(2), o.group(3)) if o.group(1) else \
                (o.group(4), o.group(5), o.group(6))
            v = float(mant) * 10.0 ** int(ex or 0)
            out.append(ScaleNote(t, None, -v if sign == "-" else v))
    return out


def _axis_note_distance(a: Axis, labels: Sequence[Labelled], t: Text) -> float | None:
    """How far a note is from axis a's end, or None when it is not where
    an axis's note is written: above a y axis's top (from half a font size
    below it to 3 above, beside the axis within 6 sizes), or past an x
    axis's end within 3 sizes, level with its labels within 2.5."""
    s = t["size"] or 1.0
    b = t["bbox"]
    if a["orient"] == "y":
        ok = (a["hi"] - _MULT_BELOW_EMS * s <= b[1] <= a["hi"] + _MULT_REACH_EMS * s and
              a["pos"] - _MULT_SIDE_EMS * s <= b[0] <= a["pos"] + 2 * s)
        d = abs(b[1] - a["hi"])
    else:
        lab_c = sum(tx["center"][1] for _, tx in labels) / len(labels)
        # (its span reaching the axis's end: pgfplots sets "·10^-6"
        # under the end, ending there, 2.3 font sizes long)
        d = max(b[0] - a["hi"], a["hi"] - b[2], 0.0)
        ok = d <= _MULT_REACH_EMS * s and abs(t["center"][1] - lab_c) <= _MULT_LEVEL_EMS * s
    return d if ok else None


def apply_axis_multipliers(axes: list[Axis], texts: list[Text]) -> list[Axis]:
    """Scale factors written once at the end of an axis, e.g. 'x10^-9' above
    the top of a y axis or at the right end of an x axis.  (The 'x' itself
    is often a symbol glyph or a drawing, so only '10^n' may remain.)
    matplotlib writes them "1e-6", and an offset added to every value
    "+1e6" (the user's matplotlib-pdf-sigdigits pages 3 and 4).  The
    texts used so are taken out of `texts`: notes of their axes.
    (scale_notes finds the notes; _axis_note_distance decides which an
    axis takes.)"""
    used = {id(tx) for a in axes for _, tx in a.get("labels", ())}
    notes: set[int] = set()          # the multipliers and offsets used
    found = scale_notes(texts)
    for a in axes:
        labels = a.get("labels") or []
        if a["map"]["kind"] == "nominal" or not labels:
            continue
        if any(_MULT_RE.match(_plain(tx)) for _, tx in labels):
            continue                 # labels are powers of ten themselves
        best: tuple[float, int, Text] | None = None
        offset: tuple[float, float, Text] | None = None
        linear = a["map"]["kind"] == "linear"
        for n in found:
            t = n.text
            if id(t) in used or (n.power is None and not linear):
                continue
            d = _axis_note_distance(a, labels, t)
            if d is None:
                continue
            if n.power is not None and (best is None or d < best[0]):
                best = (d, n.power, t)
            elif n.offset is not None and (offset is None or d < offset[0]):
                # (matplotlib's offset text: the user's matplotlib-pdf-
                # sigdigits page 3, x 1000000 .. 1000001 labelled 0 ... 1
                # and "+1e6")
                offset = (d, n.offset, t)
        if offset:
            mp = a["map"].copy()
            if mp["kind"] == "linear":
                mp["b"] += offset[1]
                a["map"] = mp
                a["offset"] = offset[1]
                used.add(id(offset[2]))
                notes.add(id(offset[2]))
        if best:
            e = best[1]
            mp = a["map"].copy()
            if mp["kind"] == "log":
                mp["b"] += e
            elif mp["kind"] == "func":
                mp["mult"] *= 10.0 ** e
                if mp["fn"] == "symlog":
                    mp["lt"] = mp.get("lt", 1.0) * 10.0 ** e
                mp["range"] = mp.get("range", 1.0) * 10.0 ** e
            else:
                mp["a"] *= 10.0 ** e
                mp["b"] *= 10.0 ** e
                if mp["kind"] == "piecewise":
                    mp["a2"] *= 10.0 ** e
                    mp["b2"] *= 10.0 ** e
                mp["range"] = mp.get("range", 1.0) * 10.0 ** e
            a["map"] = mp
            a["multiplier"] = e
            if "offset" in a and mp["kind"] == "linear":
                # (an offset is in the axis's own units, not multiplied:
                # "1e-6" and "+1e6" together read value * 1e-6 + 1e6)
                mp["b"] += a["offset"] - a["offset"] * 10.0 ** e
            used.add(id(best[2]))
            notes.add(id(best[2]))
    # (the multipliers and offsets are notes of their axes: no data labels,
    # titles or legend names)
    if notes:
        texts[:] = [t for t in texts if id(t) not in notes]
    return axes


def _plain(t: Label) -> str:
    """A text stripped, with a unicode minus as "-" (matplotlib's "1e\u22126")."""
    return text_of(t).strip().replace("\u2212", "-")


# label values read as a whole axis: durations, months under years, short
# years (moved here from scales, which no longer reads text)

def duration_axis(pairs: ScaleTicks) -> tuple[ScaleTicks, ScaleTicks | None] | None:
    """Labels that are all durations ('1 min', '1 hour', '1 day') are read
    in the smallest unit among them (the user's rule: an axis labelled in
    minutes, hours and days gives values in minutes; one labelled 1 s ...
    64 h gives seconds).  Returns (the pairs in that unit, the same counted
    in working time - a day of 8 hours, a week of 40 - or None when no label
    is in days or longer); None if the labels are not all durations.

    Charts of the length of tasks place '1 day' at 8 hours and '1 week' at
    40 on a log axis; the caller keeps the reading that fits the ticks."""
    items = getattr(pairs, "items", None)
    if not items or len(items) != len(pairs):
        return None
    found = [duration_parts(tx["text"]) for tx in items]
    parts = [p for p in found if p is not None]
    if len(parts) < len(found):
        return None
    unit = min(u for _, u, _ in parts)
    calendar = ScaleTicks([(c, n * u / unit) for (c, _), (n, u, _) in zip(pairs, parts)],
                          pairs.angles, items)
    if all(u == w for _, u, w in parts):
        return calendar, None
    work = ScaleTicks([(c, n * w / unit) for (c, _), (n, _, w) in zip(pairs, parts)],
                      pairs.angles, items)
    return calendar, work


def mixed_unit_durations(pairs: ScaleTicks) -> bool:
    """Are the labels durations in more than one unit ("2 d", "8 w")?"""
    items = getattr(pairs, "items", None)
    if not items:
        return False
    parts = [duration_parts(tx["text"]) for tx in items]
    return all(p is not None for p in parts) and len({p[1] for p in parts if p is not None}) > 1


_YEAR_MIN = 1000        # a four-digit year: 1000 to 2999


_YEAR_MAX = 2999        # (the latest year)


_MONTH_ROW_FAR = 0.8    # a month row farther than 0.8 of the year row


_MONTH_RUN_STEPS = 0.6  # a year's months span its run of ticks plus 0.6 of a step


def compose_month_axis(pairs: ScaleTicks, numeric: list[Text], orient: str, apos: float) -> ScaleTicks:
    """Month names on an axis read as 0..11.  When year numbers are written
    beyond the month labels (one per run of months), each tick becomes
    year + month/12; months of runs without a year continue the count."""
    items = getattr(pairs, "items", None)
    if not items or not all(tx.get("month") is not None for tx in items):
        return pairs
    k = 0 if orient == "x" else 1
    ticks = [t for t, _ in pairs]
    months = [int(v) for _, v in pairs]
    # runs: a new run starts where the month number goes down
    runs, cur = [], [0]
    for i in range(1, len(months)):
        if months[i] <= months[i - 1]:
            runs.append(cur)
            cur = []
        cur.append(i)
    runs.append(cur)
    if len(runs) == 1 and not any(_YEAR_MIN <= t["value"] <= _YEAR_MAX for t in numeric
                                  if t.get("month") is None and t["value"] is not None):
        return pairs                                  # plain months 0..11
    far = max(abs((tx["bbox"][1 - k] + tx["bbox"][3 - k]) / 2 - apos) for tx in items)
    years = [t for t in numeric if t.get("month") is None and t["value"] is not None
             and float(t["value"]).is_integer() and _YEAR_MIN <= t["value"] <= _YEAR_MAX
             and abs(t["center"][1 - k] - apos) > far * _MONTH_ROW_FAR]
    # a year is written under its run of months (centred on it, or under
    # its first month), a little beyond the month names
    step = ticks[1] - ticks[0] if len(ticks) > 1 else 10
    run_year = []
    for run in runs:
        lo = min(ticks[i] for i in run) - _MONTH_RUN_STEPS * step
        hi = max(ticks[i] for i in run) + _MONTH_RUN_STEPS * step
        ys = [t for t in years if lo <= t["center"][k] <= hi]
        nearest = min(ys, key=lambda t: abs(t["center"][1 - k] - apos)) if ys else None
        run_year.append(int(cast(float, nearest["value"])) if nearest else None)
    if not any(y is not None for y in run_year):
        out = []
        for r, run in enumerate(runs):
            for i in run:
                out.append((ticks[i], float(months[i] + 12 * r)))
        return ScaleTicks(out, pairs.angles, items)
    base = next((y - r for r, y in enumerate(run_year) if y is not None))
    out = []
    for r, run in enumerate(runs):
        ry = run_year[r]
        y = ry if ry is not None else base + r
        for i in run:
            out.append((ticks[i], y + months[i] / 12.0))
    return ScaleTicks(out, pairs.angles, items)


def fix_short_year_centuries(pairs: ScaleTicks) -> ScaleTicks:
    """Short years ('95) next to full years on one axis: give each the
    century that keeps the labels in axis order."""
    items = getattr(pairs, "items", None)
    if not items:
        return pairs
    short = [k for k, tx in enumerate(items) if SHORT_YEAR_RE.fullmatch(text_of(tx).strip())]
    full = [k for k, tx in enumerate(items) if k not in short and _YEAR_MIN <= pairs[k][1] <= _YEAR_MAX]
    if not short or not full:
        return pairs
    out = list(pairs)
    for k in short:
        c, v = out[k]
        yy = int(v) % 100
        best: Any = None
        for cent in (1800, 1900, 2000, 2100):
            cand = cent + yy
            # count full-year labels on the wrong side of this candidate
            bad = sum(1 for f in full if (out[f][0] - c) * (out[f][1] - cand) < 0)
            near = min(abs(out[f][1] - cand) for f in full)
            if best is None or (bad, near) < best[0]:
                best = ((bad, near), cand)
        out[k] = (c, float(best[1]))
    return ScaleTicks(out, pairs.angles, items)
