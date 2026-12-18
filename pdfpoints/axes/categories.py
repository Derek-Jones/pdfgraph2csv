"""Category axes: rows of words, unread outlines or numbers that fit no
scale under (beside) a line, evenly spaced.
"""

from __future__ import annotations

import bisect
import re
from typing import TYPE_CHECKING, Any, cast

from ..geometry import height, median, mid_x, mid_y
from ..model import (
    Axis,
    Box,
    Label,
    Line,
    Path,
    ScaleTicks,
    Text,
    centres_of,
    is_nominal,
    text_of,
)
from ..parts import parts_of
from ..scales import fit_axis
from ..spatial import SortedIndex
from ..text.labels import label_anchor
from .build import (
    FRAME_MIN_PT,
    LABEL_LEVEL_EMS,
    LINE_TOL_FRAC,
    axes_from_group,
    evenly_spaced,
    fitted_grid,
    is_slanted,
    label_tick_group,
    labels_in_use,
    small_filled_boxes,
)

# a label beside an axis line: (centre along the line, gap from it, size, the label)
NearLabel = tuple[float, float, float, Label]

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


_CAT_GAP_X_EMS = 4     # category labels within 4 font sizes of an x axis
_CAT_GAP_Y_EMS = 25    # or 25 of a y axis (names may be long)
CATS_MIN = 3          # a category axis has 3 labels or more
_ROW_SAME_EMS = 0.6    # labels of one row: off the line alike within 0.6 of a font size
_CAPTION_SIZES = 1.3   # a caption under the labels: in a font 1.3 times theirs or larger
_WORD_LEVEL_EMS = 0.4  # words of one label: level within 0.4 of a font size
_WORD_GAP_EMS = 0.6    # and 0.6 of a font size apart
_CAT_SAME_EMS = 0.3    # labels at one place within 0.3 of a font size
_TITLE_ROW_EMS = 0.5   # a row of labels at one level: their gaps to the line within half a font size
_CAT_LEVEL_EMS = 1.0   # a label level with a text inside the plot: baselines within a font size,
_CAT_NEAR_FRAC = 1 / 3 # that text in the third of the plot nearest the side
_FRAME_SIDE_PT = 1.0   # an axis line within 1 pt of a side of a frame round its labels is no line through it


_FRAMED_FRAC = 0.9  # a frame under 0.9 of the line's length holds no category labels of it


_LABEL_LINE_FRAC = 0.5  # lines of one label overlap by half the narrower's width or more
_BLOCK_FAR_EMS = 2.0    # (a word between a label and its line counts beyond 2 font sizes off,
_LONE_TICK_PT = 1.0      # a lone name's tick: at the line's middle within 1 pt, its end on the line (fuzzing-effectiveness-004: 0)
_LONE_TICK_LEN_PT = 8.0  # and 8 pt long or less (fuzzing-effectiveness-004: 2.7)
_LONE_GAP_EMS = 3.0     # 5763139c15a4 (pdf-stress): a lone name within 3 sizes of its line (base R: 2.54)
_LONE_CENTRE_EMS = 0.5  # a lone category's name centred on the axis line within half its size (icsme22-007)
_BLOCK_SIZE_FRAC = 0.25  # its size another than the label's by over 25%)
_KEY_GAP_EMS = 1.0  # a legend key: a small filled box ending within a font size before a name,
_KEY_SIZES = 2.5    # at its height, at most 2.5 font sizes tall


def category_label_ticks_axis(orient: str, line: Line, axes: list[Axis], debug: bool, *, page: Page, small: bool = False,
                              least: int = CATS_MIN, numbers: bool = False) -> bool:
    """An axis line without tick marks whose category labels mark the
    positions: a row of at least three labels (words, or outlined words that
    cannot be read) beside the line, within its span, evenly spaced; the
    centres of the labels (a label of two lines counts once) are the
    category positions.  `small`: the line is a side of small multiples
    (small_multiple_lines), which may be shorter than an axis otherwise.
    `least`: the fewest labels (two for a facet cell whose neighbours show
    the layout: graphs/facets.py).  `numbers`: numbers are names too (one
    under each group of bars: axes/bar_feet.py)."""
    lo, hi, pos = line
    tol = max(1.0, LINE_TOL_FRAC * (hi - lo))
    taken = labels_in_use(axes)
    k = 0 if orient == "x" else 1
    # labels inside a plot (the box of a numeric x axis and a numeric y
    # axis) are no axis labels: wp_21_1036-019's legend names, in the plot's
    # top right corner, beside its right side.  (For a y axis the x axis
    # may be nominal: Memory_systems_cacheDRAMdisk-051's notes "32-Byte
    # Burst" ... inside the GCC plot by its right side, over bandwidths
    # that fit no scale, made a second y axis once a misread log axis
    # among its slanted labels was gone - Energy-Efficient_GPU_AllocFreqMan-002)
    boxes = [(xa["lo"], ya["lo"], xa["hi"], ya["hi"])
             for xa in axes if xa["orient"] == "x" and (not is_nominal(xa) or orient == "y")
             for ya in axes if ya["orient"] == "y" and not is_nominal(ya)]
    # names inside a framed box shorter than the line (a legend standing on
    # the axis line) are no category labels: heuristics-improve-precision-
    # erroneous-010's seven legend names, in a box 0.2 pt above the axis,
    # outnumbered the six outlined names under it
    framed = [r["box"] for r in parts_of(page).frames
              if r["box"][k + 2] - r["box"][k] < _FRAMED_FRAC * (hi - lo)] if page.drawn is not None else []
    # nor, for a row of fewer than three names along x, are names beside
    # another plot's numeric y axis, within its span and the line's length
    # of it: zheng-phd-129's panel titles "Global PV" and "Union PV", in
    # the top right corners of the stacked panels under the line, named two
    # categories of the panel above
    walled = [(ya["pos"], ya["lo"], ya["pos"] + (hi - lo), ya["hi"]) for ya in axes
              if ya["orient"] == "y" and not is_nominal(ya) and not ya["lo"] - tol <= pos <= ya["hi"] + tol] \
        if orient == "x" and least < CATS_MIN else []
    near: list[NearLabel] = []
    lone_numbers: list[Label] = []        # (numbers beside an x line: no names, unless alone)
    keys = None
    gap_ems = _CAT_GAP_X_EMS if orient == "x" else _CAT_GAP_Y_EMS
    for t in page.text_facts.nominal_labels:
        b, size = t["bbox"], t.get("size") or 1.0
        # (beside the line first: the cheapest test, failed by nearly every
        # word of a page of text - cbook1_2's 1600 pages, each line against
        # every word)
        g0 = max((b[1] if orient == "x" else b[0]) - pos, pos - (b[3] if orient == "x" else b[2]))
        if not 0 <= g0 <= gap_ems * size:
            continue
        # (a name that reads as a quantity with a unit, "2mm", is a word
        # among words: 3485513-020's benchmark names)
        if id(t) in taken:
            continue
        if t.get("value") is not None and not numbers and not re.search(r"[A-Za-z]", text_of(t)):
            if orient == "x" and not t.get("rotated"):
                lone_numbers.append(t)    # (a lone category's name, below)
            continue
        # a name with a small filled box just before it, at its height, is
        # a legend entry, not a category: 2003.04755v1-024's Java ... Ruby,
        # keyed by swatches beside the plot's right side, read as a
        # category y axis there
        if (drawn := page.drawn) is not None:
            if keys is None:
                paths = drawn.paths

                def by_right_side(paths: list[Path] = paths) -> SortedIndex[Box]:
                    return SortedIndex(small_filled_boxes(paths), key=lambda box: box[2])
                keys = page.index.get("small filled boxes by right side", paths, by_right_side)
            if any(q[1] <= mid_y(b) <= q[3] and height(q) <= _KEY_SIZES * size
                   for q in keys.between(b[0] - _KEY_GAP_EMS * size, b[0] + 0.5)):
                continue
        lo2, hi2 = (b[1], b[3]) if orient == "x" else (b[0], b[2])
        mx, my = mid_x(b), mid_y(b)
        if any(x0 < mx < x1 and y0 < my < y1 for x0, y0, x1, y1 in boxes):
            continue
        gap = max(lo2 - pos, pos - hi2)
        # a slanted label points at its category with its end nearest the
        # line (3485513-020: names slanted 60 degrees under a line chart)
        c = label_anchor(t, orient, pos) if is_slanted(t, orient) else 0.5 * (b[k] + b[k + 2])
        # (a slanted label's end may stand a little past the line's end:
        # 3485513-020's last name, 2.9 pt beyond it)
        tl = max(tol, size) if is_slanted(t, orient) else tol
        # (y labels set flush left stand further off: kept below if their
        # column holds one near the line)
        # (the frames last, for the names near the line only:
        # rationality-handbook-579's ternary plot, thousands of frames, made
        # 900 million comparisons first, 47 s)
        if lo - tl <= c <= hi + tl and 0 <= gap <= (_CAT_GAP_X_EMS if orient == "x" else _CAT_GAP_Y_EMS) * size \
                and not any(x0 <= b[0] and b[2] <= x1 and y0 <= b[1] and b[3] <= y1 for x0, y0, x1, y1 in framed) \
                and not any(w[0] < mx < w[2] and w[1] < my < w[3] for w in walled):
            near.append((c, gap, size, t))
    # labels stand on one side of the line: the side most of them are on
    # (Peruma_PhD-096: the rounded tops of its lowest bars, read as
    # outlined words just above the axis line, broke the row of names
    # below it)
    above = [r for r in near if 0.5 * (r[3]["bbox"][1 - k] + r[3]["bbox"][3 - k]) > pos]
    below = [r for r in near if 0.5 * (r[3]["bbox"][1 - k] + r[3]["bbox"][3 - k]) <= pos]
    near = above if len(above) > len(below) else below
    # a label stands next to its axis: a word of another size (a heading,
    # not another row of labels: 2411.16433v1-066's two rows of names)
    # between it and the line (not another line of the same label, under
    # half of the narrower's width beside it) leaves it out -
    # 2406.11717v3-011's table cells above the plot, beyond its title
    # "Bypass score", read as categories along its top grid line
    if near:
        mine = {id(r[3]) for r in near}

        def same_label(u: Label, b: Box) -> bool:
            over = min(u["bbox"][k + 2], b[k + 2]) - max(u["bbox"][k], b[k])
            return id(u) in mine and over >= _LABEL_LINE_FRAC * min(u["bbox"][k + 2] - u["bbox"][k], b[k + 2] - b[k])
        kept = []
        for r in near:
            b = r[3]["bbox"]
            lo3, hi3 = (b[1], b[3]) if orient == "x" else (b[0], b[2])
            up = lo3 >= pos
            # (only for labels set well off the line: subscripts and the
            # lines of stacked names close to it are no such words -
            # 2411.16433v1-066's N2, Peruma_PhD-096's outlined names)
            # (nor unread outlined names, nor numbers for headings:
            # heuristics-improve-precision-erroneous-010's ".5")
            if r[1] <= _BLOCK_FAR_EMS * r[2] or not text_of(r[3]).strip():
                kept.append(r)
                continue
            ls = r[2]
            # (the place first, the cheapest test: cbook1_2's pages of
            # text, every word against every word)
            if any(u["bbox"][k] < b[k + 2] and b[k] < u["bbox"][k + 2] and
                   ((up and u["bbox"][1 - k] >= pos - 0.5 and u["bbox"][3 - k] <= lo3 + 0.5) or
                    (not up and u["bbox"][3 - k] <= pos + 0.5 and u["bbox"][1 - k] >= hi3 - 0.5)) and
                   u is not r[3] and u.get("value") is None and
                   abs((u.get("size") or 1.0) - ls) > _BLOCK_SIZE_FRAC * max(u.get("size") or 1.0, ls) and
                   text_of(u).strip() and not same_label(u, b)
                   for u in page.text_facts.nominal_labels):
                continue
            kept.append(r)
        near = kept
    # a subfigure caption under the axis ("(a) Code Comprehension", in a
    # larger font, further off than every label) is no category label:
    # 2602.04824v1-008, 19 pt below the axis, its names 4 pt
    if len(near) > CATS_MIN:
        for r in sorted(near, key=lambda r: -r[1])[:1]:
            rest = [q for q in near if q is not r]
            if r[2] >= _CAPTION_SIZES * median(q[2] for q in rest) and \
                    r[1] > max(q[1] for q in rest) + median(q[2] for q in rest) or (row := [q for q in rest if not any(
                    o is not q and o[1] < q[1] and o[3]["bbox"][k] <= q[0] <= o[3]["bbox"][k + 2] for o in rest)]) and \
                    max(q[1] for q in row) - min(q[1] for q in row) <= _TITLE_ROW_EMS * median(q[2] for q in row) and \
                    r[1] > max(q[1] for q in row) + median(q[2] for q in row) and \
                    not any(q[3]["bbox"][k] <= r[0] <= q[3]["bbox"][k + 2] for q in rest):
                near = rest
    # (two names at a plot's corner stand on one row, in one size:
    # icsme22-007's axis title "Partially Correct Rules" and, 9 pt under
    # it, the subfigure caption "(a) Edit distance distribution" twice its
    # size, were two categories)
    # The nearer is kept: alone, it names one category when centred on the
    # line's middle (ggplot2 puts a lone category there: the violin's, its
    # tick unlabelled, the axis title under it).
    lone = False
    # (one name alone names its one category only under a tick at the
    # line's middle: ggplot2's, fuzzing-effectiveness-004 - not the axis
    # title under a scale, Bach-PhD-132's "Time Frame from ...", nor a facet
    # strip's name under the panel above, s10664-022-10192-9-033's "ME")
    # (a y line's tick likewise, level: base R's horizontal bar of one
    # category - pdf-stress bundle of 2026-12-15, seed 2, 303edd45e93f)
    def mid_tick(at: float | None = None) -> bool:
        """`at`: the tick's place (else the line's middle)."""
        if page.drawn is None:
            return False
        m = (lo + hi) / 2 if at is None else at
        mid = False
        ends = [False, False]       # ticks at the line's two ends
        # (a tick at a crossing axis is at an end: the line may run on past
        # the corner by that axis's own tick - reportlab, 1fc75b2d70f7)
        cross = [a["pos"] for a in axes if a["orient"] != orient]
        # (each piece of a path on its own: gnuplot draws a tick and its
        # mirror at the frame's far side as one path of two pieces - pdf-
        # stress bundle of 2026-12-15, seed 3, 1b5bc16f8c65)
        for sp in (sp for q in page.drawn.paths if q.stroke for sp in q.subpaths):
            if len(sp.segs) != 1:
                continue
            (ax, ay), (bx, by) = sp.start, sp.segs[0][-1]
            if orient == "y":
                (ax, ay), (bx, by) = (ay, ax), (by, bx)
            if abs(ax - bx) <= 0.1 and 0 < abs(ay - by) <= _LONE_TICK_LEN_PT and \
                    min(abs(ay - pos), abs(by - pos)) <= _LONE_TICK_PT:
                at_cross = any(abs(ax - c) <= _LONE_TICK_PT for c in cross)
                if at_cross or not lo + _LONE_TICK_PT < ax < hi - _LONE_TICK_PT:
                    if abs(ax - lo) <= _LONE_TICK_PT or (at_cross and ax < m):
                        ends[0] = True
                    elif abs(ax - hi) <= _LONE_TICK_PT or (at_cross and ax > m):
                        ends[1] = True
                    continue
                if abs(ax - m) > _LONE_TICK_PT:
                    # (another tick inside the line: a ticked axis whose
                    # ticks are unlabelled, its title under the middle -
                    # 3626717-019's "Datasets")
                    return False
                mid = True
        # (or, for the line's middle, no tick inside and one at each end:
        # the bounds of its one category - reportlab's bar chart of one
        # bar, "Ant" between ticks at the ends - pdf-stress seed 6,
        # 1fc75b2d70f7, 5 of 5 such cases unread)
        return mid or (at is None and all(ends))
    if not near and least < CATS_MIN and orient == "x" and mid_tick():
        # (a lone name may be longer than a category label is taken to be:
        # fuzzing-effectiveness-004's "#[Reachable and not covered] /
        # #Reachable", 41 characters, centred under its violin)
        for t in page.text_facts.joined_labels:
            b, size = t["bbox"], t.get("size") or 1.0
            gap = max(b[1] - pos, pos - b[3])
            if 0 <= gap <= _CAT_GAP_X_EMS * size and abs(mid_x(b) - (lo + hi) / 2) <= _LONE_CENTRE_EMS * size and \
                    id(t) not in taken:
                near = [(mid_x(b), gap, size, t)]
                break
    if not near and least < CATS_MIN and orient == "x" and len(lone_numbers) == 1:
        # (or a number alone, centred under the one tick at the line's
        # middle: matplotlib's box plot of one data set, its box at 1
        # with only "1" under it, no scale to fit - mpl-tests,
        # test_boxplot_masked)
        t = lone_numbers[0]
        b, size = t["bbox"], t.get("size") or 1.0
        gap = max(b[1] - pos, pos - b[3])
        if 0 <= gap <= _CAT_GAP_X_EMS * size and abs(mid_x(b) - (lo + hi) / 2) <= _LONE_CENTRE_EMS * size and \
                not any(x0 < mid_x(b) < x1 and y0 < mid_y(b) < y1 for x0, y0, x1, y1 in boxes) and mid_tick():
            near = [(mid_x(b), gap, size, t)]

    def lone_at(r: NearLabel) -> NearLabel:
        """A lone name with its place: a slanted name's end or its middle,
        whichever is nearer the line's middle.  Turned about its middle
        (matplotlib's and seaborn's ha="center"), its end stands off its
        tick by half its length: pdf-stress bundle of 2026-12-16, seed 10,
        10f7eb63e8df's one seaborn boxen named "Ant" at 25 degrees, no x
        axis (297 cases: one category, names at 25 or 45 degrees)."""
        if not is_slanted(r[3], orient):
            return r
        b = r[3]["bbox"]
        m = (lo + hi) / 2
        c = min((r[0], 0.5 * (b[k] + b[k + 2])), key=lambda v: abs(v - m))
        return (c, r[1], r[2], r[3])

    if len(near) == 2 and least < CATS_MIN and (
            abs(near[0][2] - near[1][2]) > _BLOCK_SIZE_FRAC * max(near[0][2], near[1][2]) or
            abs(near[0][1] - near[1][1]) > _ROW_SAME_EMS * min(near[0][2], near[1][2])):
        r = lone_at(min(near, key=lambda r: r[1]))
        if abs(r[0] - (lo + hi) / 2) > _LONE_CENTRE_EMS * r[2]:
            return False
        near, lone = [r], True
    elif len(near) == 1 and least < CATS_MIN and abs(lone_at(near[0])[0] - (lo + hi) / 2) <= _LONE_CENTRE_EMS * near[0][2] and \
            mid_tick():
        # (or one name alone, centred on the line: fuzzing-effectiveness-
        # 004's ggplot2 violins, each named only by the title under it)
        near, lone = [lone_at(near[0])], True
    elif near and (least < CATS_MIN or orient == "y"):
        # (or one name nearest the line, alone on its row - the axis title's
        # words on a farther row - centred on it under its one tick: an
        # upright axis of one category, or the title in two words -
        # pdf-stress bundle of 2026-12-15, seed 2, 303edd45e93f's base R
        # bar, 752f198a6fff's "Time" "(s)")
        g0 = min(r[1] for r in near)
        row0 = [lone_at(r) for r in near if r[1] <= g0 + _ROW_SAME_EMS * r[2]]
        if len(row0) == 1 and abs(row0[0][0] - (lo + hi) / 2) <= _LONE_CENTRE_EMS * row0[0][2] and mid_tick(row0[0][0]):
            near, lone = row0, True
    if lone:
        # (a number centred under the lone tick, nearer the line than the
        # name taken, is the category's name, the word under it the axis
        # title: seaborn's one group "2013" - pdf-stress bundle of
        # 2026-12-15, seed 2, 578cabdf8a20)
        r = near[0]
        for t in page.text_facts.nominal_labels:
            if t.get("value") is None or id(t) in taken or t.get("rotated"):
                continue
            b, size = t["bbox"], t.get("size") or 1.0
            gap = max(b[1] - pos, pos - b[3]) if orient == "x" else max(b[0] - pos, pos - b[2])
            at = mid_x(b) if orient == "x" else mid_y(b)
            if 0 <= gap < r[1] and abs(at - r[0]) <= _LONE_CENTRE_EMS * size:
                near = [(at, gap, size, t)]
                break
    if orient == "x" and len(near) > 2:
        # (one label on a farther row, not the second line of a label of the
        # row nearest the line, is the axis title under the names:
        # BehavioralNetworkScience-303's "Subcorpus", centred between
        # "Conspiracy" and "Mainstream", made three evenly spaced categories)
        g0 = min(r[1] for r in near)
        row0 = [r for r in near if r[1] <= g0 + _ROW_SAME_EMS * r[2]]
        rest = [r for r in near if r not in row0]
        if len(rest) == 1 and len(row0) >= 2 and not any(
                q[3]["bbox"][0] <= rest[0][0] <= q[3]["bbox"][2] for q in row0):
            near = row0
    flush = None
    if orient == "y":
        near, flush = _flush_left_column(near, pos)
    if len(near) < least and not lone:
        return False
    slanted = sum(1 for r in near if is_slanted(r[3], orient)) > 0.5 * len(near)
    if slanted:
        near = [r for r in near if is_slanted(r[3], orient)]
    # pieces of one word (an outlined word read glyph by glyph) joined:
    # beside each other on one line, less than 0.6 of a font size apart
    near.sort(key=lambda r: r[3]["bbox"][k])
    words: list[dict[str, Any]] = []
    for c, gap, size, t in near:
        b = t["bbox"]
        # (slanted labels' boxes overlap; a flush-left column's names are
        # one per line, its lines no two-line labels)
        for w in (() if slanted or flush else words):
            wb = w["bbox"]
            if _whole_word(t) and all(_whole_word(u) for u in w["items"]):
                continue
            # (words turned upright, their lines across the axis, join along
            # their own line: Peruma_PhD-096's outlined names, turned 90
            # degrees, joined to the next name beside them shifted its place)
            across = _turned_upright(t) or any(_turned_upright(u) for u in w["items"])
            if (orient == "x") != across:
                same = abs(b[1] - wb[1]) <= _WORD_LEVEL_EMS * size and b[0] - wb[2] <= _WORD_GAP_EMS * size and wb[0] - b[2] <= _WORD_GAP_EMS * size
            else:
                same = abs(b[0] - wb[0]) <= _WORD_LEVEL_EMS * size and b[1] - wb[3] <= _WORD_GAP_EMS * size and wb[1] - b[3] <= _WORD_GAP_EMS * size
            if same:
                w["bbox"] = (min(wb[0], b[0]), min(wb[1], b[1]), max(wb[2], b[2]), max(wb[3], b[3]))
                w["gap"] = min(w["gap"], gap)
                w["items"].append(t)
                break
        else:
            words.append({"bbox": tuple(b), "gap": gap, "size": size, "items": [t], "c": c})
    near = [(w["c"] if slanted else 0.5 * (w["bbox"][k] + w["bbox"][k + 2]), w["gap"], w["size"],
             w["items"][0]) for w in words]
    # one category per position (the lines of a two-line label share it)
    near.sort(key=lambda r: r[0])
    cats: list[NearLabel] = []
    for c, gap, size, t in near:
        if cats and abs(c - cats[-1][0]) <= _CAT_SAME_EMS * size:
            if gap < cats[-1][1]:
                cats[-1] = (c, gap, size, t)
            continue
        cats.append((c, gap, size, t))
    # (a lone name under its tick may stand further off: base R sets it a
    # line under the tick's end, 2.5 sizes from the box - pdf-stress bundle
    # of 2026-12-15, seed 2, 5763139c15a4)
    if (len(cats) < least and not lone) or not cats or \
            min(r[1] for r in cats) > (_LONE_GAP_EMS if lone else 2) * cats[0][2]:
        return False
    cs = [r[0] for r in cats]
    # beside a plot that has a numeric y axis, words level with text inside
    # the plot near that side are a note set beside it, no second axis: its
    # lines stand level with the legend's (Memory systems_cacheDRAMdisk-602's
    # "tRC = 60 ns", "8B wide channel", "Burst Length = 8" beside the right
    # side, level with "Filled ...", "Outline ...", "close-F-1-8" inside;
    # no tick marks).  A horizontal bar chart's names may be level with
    # value labels in its bars, but its y axis is the category axis
    if orient == "y" and _level_with_plot_text(cats, boxes, line, page):
        return False
    # words framed all round, apart from the line (it one side of the
    # frame, or outside it), are a legend or note box:
    # 418878main_FSWC_Final_Report-031's list of missions ("1969 Mariner-6
    # (30)" ... "1989 ISS (1.5M)") boxed right of its plot made a nominal
    # right axis on the plot's side and a second graph on the box's
    if _framed_words([t for _c, _g, _s, t in cats], orient, line, page):
        return False
    if slanted and not (lone and len(cs) == 1):
        # (a lone name keeps the place lone_at gave it: one place fits no grid)
        # the ends of slanted words wander with their last letters (0.36 to
        # 1.06 pt in 3485513-020): evenly spaced positions fitted to them,
        # each end within 15% of a step of its place
        fitted = fitted_grid(cs)
        if fitted is None:
            # names turned about their middles (matplotlib's ha="center")
            # point at their categories with their middles, their ends as
            # uneven as their lengths: 2604.20779v1-027's "Expert
            # Nitpicker" ... "Mind Changer", turned 30 degrees
            fitted = fitted_grid([0.5 * (t["bbox"][k] + t["bbox"][k + 2]) for _c, _g, _s, t in cats])
        if fitted is None:
            return False
        cs = fitted
    elif not evenly_spaced(cs):
        return False
    g = label_tick_group(line, cs, median(r[2] for r in cats), extended=True)
    if small:
        g["small_multiple"] = True        # (nominal_axis: shorter than 30 pt)
    if flush:
        g["flush_left"] = flush           # (nominal_axis: one row at the column's gap)
    if (least < CATS_MIN or lone) and len(cats) < CATS_MIN:
        # (the labels found here, taken as they are: a facet cell's two
        # slanted names, their ends level at the line - nominal_axis's own
        # test for two names wants their baselines level)
        g["label_pairs"] = list(zip(cs, [t for _c, _g, _s, t in cats]))
        g["two_known"] = True
        g["small_multiple"] = True        # (a facet cell may be shorter than an axis)
    return axes_from_group(g, orient, line, [], axes, debug, page=page)


def _framed_words(texts: list[Label], orient: str, line: Line, page: Page) -> bool:
    """Do the labels all lie inside one frame (stroked, or an outline drawn
    as a filled band) that the line does not run through - the line one of
    its sides, or outside it?  Words boxed apart from the line are a legend
    or a note, not its labels."""
    lo, hi, pos = line
    pt = parts_of(page)
    cs = [(mid_x(t["bbox"]), mid_y(t["bbox"])) for t in texts]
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
    inside = [t["bbox"][1] for t in page.text_facts.nominal_labels
              if any(y0 < mid_y(t["bbox"]) < y1 and x0 < t["bbox"][0] and t["bbox"][2] < x1 and
                     min(abs(pos - t["bbox"][0]), abs(pos - t["bbox"][2])) <= _CAT_NEAR_FRAC * (x1 - x0)
                     for x0, y0, x1, y1 in sides)]
    return bool(inside) and all(
        any(abs(t["bbox"][1] - y) <= _CAT_LEVEL_EMS * size for y in inside) for _c, _gap, size, t in cats)


def _turned_upright(t: Label) -> bool:
    """A word turned a quarter turn, its line running up or down the page:
    text at 90 degrees, or an outlined word whose glyphs stand one above
    another."""
    if text_of(t):
        return abs(abs(t.get("angle") or 0.0) - 90.0) < 1.0
    cs = centres_of(t)
    if len(cs) < 2 or t.get("glyph"):
        return False
    xs, ys = [c[0] for c in cs], [c[1] for c in cs]
    return max(ys) - min(ys) > max(xs) - min(xs)


def _whole_word(t: Label) -> bool:
    """A label read as text of two characters or more: a word in its own
    right, never a piece of another (2411.16433v1-066's category labels
    "N2", "P1", "DT3", "N3", set under 0.1 of a font size apart)."""
    return len(text_of(t).strip()) >= 2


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
    left = [r for r in near if r[3]["bbox"][2] <= pos + 1.0]
    keep = {id(r) for r in close}
    flush: tuple[float, float] | None = None
    for r in close:
        col = [o for o in left if abs(o[3]["bbox"][0] - r[3]["bbox"][0]) <= 1.0]
        # (evenly spaced, one name per line: lines of two-line labels
        # are closer together than their categories)
        if len(col) >= _FLUSH_MIN and evenly_spaced(sorted(o[3]["center"][1] for o in col)):
            keep.update(id(o) for o in col)
            flush = (r[3]["bbox"][0], min(o[1] for o in col))
    return [r for r in near if id(r) in keep], flush


_NUMCAT_GAP_EMS = 4     # number categories within 4 font sizes of the axis
_NUMCAT_ROW_MIN = 4     # a row of 4 numbers or more
_SECOND_ROW_EMS = 1.8   # a second row within 1.8 font sizes
_SECOND_ROW_FRAC = 0.8  # its gaps 80% of its labels


_NUMCAT_TURN_DEG = 15  # number categories turned a quarter turn: within 15 degrees of 90


_GROUP_CENTRE_FRAC = 0.2  # a group's middle within 0.2 of the groups' spacing of its name (RankPseudo-RankIndependentObs-282)


def grouped_category_ticks_axis(orient: str, line: Line, axes: list[Axis], debug: bool, *, page: Page) -> bool:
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
        b, size = t["bbox"], t.get("size") or 1.0
        if id(t) in taken or t.get("rotated") or not re.search(r"[A-Za-z]", text_of(t)):
            continue
        gap = max(b[1] - pos, pos - b[3])
        if lo - tol <= mid_x(b) <= hi + tol and 0 <= gap <= _CAT_GAP_X_EMS * size:
            near.append(t)
    # rows of labels by baseline
    rows: list[list[Label]] = []
    for t in sorted(near, key=lambda t: t["bbox"][1]):
        if rows and abs(rows[-1][0]["bbox"][1] - t["bbox"][1]) <= LABEL_LEVEL_EMS * (t.get("size") or 1.0):
            rows[-1].append(t)
        else:
            rows.append([t])
    for inner in rows:
        for outer in rows:
            if outer is inner or len(outer) < 2 or len(inner) < 2 * len(outer) or len(inner) % len(outer):
                continue
            ins = sorted(inner, key=lambda t: mid_x(t["bbox"]))
            outs = sorted(outer, key=lambda t: mid_x(t["bbox"]))
            oc = [mid_x(t["bbox"]) for t in outs]
            if len(oc) > 2 and not evenly_spaced(oc):
                continue
            step = median([b - a for a, b in zip(oc, oc[1:])])
            m = len(ins) // len(outs)
            groups = [ins[i * m:(i + 1) * m] for i in range(len(outs))]
            names = [[text_of(t).strip() for t in grp] for grp in groups]
            # (the same names in every group, each group narrower than the
            # groups' spacing and centred on its name)
            if any(n != names[0] for n in names) or any(
                    mid_x(grp[-1]["bbox"]) - mid_x(grp[0]["bbox"]) >= step or
                    abs(median([mid_x(t["bbox"]) for t in grp]) - c) > _GROUP_CENTRE_FRAC * step
                    for grp, c in zip(groups, oc)):
                continue
            if _framed_words(ins + outs, orient, line, page):
                continue
            lower_inner = inner[0]["bbox"][1] < outer[0]["bbox"][1]
            pairs: list[tuple[float, Label]] = []
            for grp, o in zip(groups, outs):
                for t in grp:
                    low, up = (t, o) if lower_inner else (o, t)
                    # (every label here is read text: words were asked for)
                    label = cast("Text", dict(t))
                    label["text"] = f"{text_of(low).strip()},{text_of(up).strip()}"
                    # (written apart: the group's name in the group column)
                    label["group_name"] = (text_of(o).strip(), text_of(t).strip())
                    label["pieces"] = [cast("Text", t), cast("Text", o)]   # (both rows in use: labels_in_use)
                    pairs.append((mid_x(t["bbox"]), label))
            g = label_tick_group(line, [c for c, _ in pairs], median(t.get("size") or 1.0 for t in ins),
                                 extended=True)
            g["label_pairs"] = pairs
            return axes_from_group(g, orient, line, [], axes, debug, page=page)
    return False


def number_category_ticks_axis(orient: str, line: Line, axes: list[Axis], debug: bool, *, page: Page) -> bool:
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
        return bool(t.get("rotated")) and abs(abs(t.get("angle") or 0.0) - 90) <= _NUMCAT_TURN_DEG

    def level(t: Label) -> float:
        return t["bbox"][3] if quarter(t) else t["bbox"][1]
    for t in page.text_facts.nominal_labels:
        v = t.get("value")
        if v is None or (t.get("rotated") and not quarter(t)) or t.get("date") or id(t) in taken:
            continue
        b, size = t["bbox"], t["size"] or 1.0
        gap = max(b[1] - pos, pos - b[3])
        c = mid_x(b)
        if lo - tol <= c <= hi + tol and 0 <= gap <= _NUMCAT_GAP_EMS * size and b[3] <= pos + 0.5 * size:
            found.append((c, t, gap))
    if len({quarter(t) for _, t, _g in found}) > 1:
        found = [r for r in found if quarter(r[1]) == (sum(quarter(q[1]) for q in found) * 2 > len(found))]
    # (the first row within 2 label sizes of the line; a second further)
    if sum(1 for r in found if r[2] <= 2 * (r[1]["size"] or 1.0)) < 2:
        return False
    row: list[tuple[float, Label]] = [(c, t) for c, t, _ in found]
    # rows of labels by baseline, the nearest the line first
    rows: list[tuple[float, list[tuple[float, Label]]]] = []   # (level, its labels)
    for r in sorted(row, key=lambda r: -level(r[1])):
        if rows and abs(rows[-1][0] - level(r[1])) <= LABEL_LEVEL_EMS * (r[1]["size"] or 1.0):
            rows[-1][1].append(r)
        else:
            rows.append((level(r[1]), [r]))
    level_rows = [rw for rw in rows if max(rw[1][0][1]["bbox"][1] - pos, pos - rw[1][0][1]["bbox"][3])
            <= 2 * (rw[1][0][1]["size"] or 1.0)]
    if not level_rows:
        return False
    first = max(level_rows, key=lambda rw: len(rw[1]))
    row = sorted(first[1], key=lambda r: r[0])
    # a second row just below whose labels fall in the first row's gaps,
    # alternating with them (labels too crowded for one row: 1 3 5 ... over
    # 2 4 6 ..., VaskeBeaman2006-Lessonslearned-003's right-hand charts)
    below = [rw for rw in rows if rw is not first and
             0 < first[0] - rw[0] <= _SECOND_ROW_EMS * median(t["size"] or 1.0 for _, t in row)]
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
    if any(abs((t.get("angle") or 0.0) % 360 - 180) < 1 for _, t in row):
        return False
    vals = [t["value"] or 0.0 for _, t in row]    # (every value is set: those without were passed over)
    # (or codes in any order: whole numbers of one number of digits -
    # BayesianModelsCog_ReverseEngMind-445's figure codes 424, 224, 324, 514)
    words = [text_of(t).strip() for _, t in row]
    codes = all(w.isdigit() for w in words) and len({len(w) for w in words}) == 1 and len(set(words)) == len(words)
    if not codes and any(q <= p for p, q in zip(vals, vals[1:])):
        return False
    pairs = ScaleTicks([(c, v) for c, t in row if (v := t["value"]) is not None], [0.0] * len(row), [t for _, t in row])
    m = fit_axis(pairs)
    if m is not None and m["n"] == len(row):
        return False                     # a scale after all (not this rule's)
    if _framed_words([t for _, t in row], orient, line, page):
        return False                     # a legend or note box (_framed_words)
    g = label_tick_group(line, [c for c, _ in row], median(t["size"] or 1.0 for _, t in row),
                          extended=True)
    g["label_pairs"] = list(row)
    n0 = len(axes)
    ok = axes_from_group(g, orient, line, [], axes, debug, page=page)
    for a in axes[n0:]:
        a["number_categories"] = True
    return ok
