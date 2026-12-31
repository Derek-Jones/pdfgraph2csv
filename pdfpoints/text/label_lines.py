"""Category names of several words or lines put together: the second line
under a name, the lines of a block, words set apart on a row."""

from __future__ import annotations

import bisect
import math
import re
from collections.abc import Sequence
from typing import TYPE_CHECKING, cast

from ..geometry import (
    median,
    mid_point,
    mid_x,
    mid_y,
    steps_between,
    union_box,
)
from ..model import (
    Box,
    Label,
    Orient,
    Text,
    has_box,
    text_copy,
    text_of,
)
from ..normalise.words import capital_runs, run_text, word_runs
from ..parse import parse_number

if TYPE_CHECKING:
    from ..page import Page


_LINE_GAP_EMS = 0.61   # a category name's second line: within 0.61 of a font size of the first (matplotlib's own: 0.6; pdf-stress seed 27, 3014142fc565)
_LINE_GAP_WIDE_EMS = 0.85  # or 0.85 when every name has one, all different (seed 17's 798b617ad1e4: gnuplot, 0.68; seed 20's 4920c7f87ea1: 0.79; not boxer-45's "um" under each)
_LINE_ALIGN_EMS = 0.5  # centred on it (x) or level with it on the axis side (y), within half a size
_LINE_EDGE_EMS = 0.1   # (an x name's: or flush with it, an edge level within 0.1 size)
_LINE_SIZE_FRAC = 0.1  # in the same size, within 10%
_LINE_LEVEL_EMS = 0.3  # and alone on its line: no word level with it (within 0.3 size)
_LINE_WORD_EMS = 0.5   # half a size away or nearer (a space is about a quarter)
_TITLE_NAMES_MIN = 3    # ggplot-title-joined-de3c9fa27f81 (pdf-stress): a lone second line centred on an axis of 3 names or more is its title

_TITLE_UNDER_EMS = 1.5  # the title within 1.5 sizes under a lone name's second line (pdf-stress seed 27's 543d6062158a: 0.8)


# a label paired with a category place: (place, the label, its distance off it)
Placed = tuple[float, Label, float]


_LEVEL_OFF_DEG = 15.0   # a slanted name: turned 15 to 75 degrees (electronics-11-03827-016)


def _under_other(u: Label, t: Label, tx: Label, pairs: list[Placed], size: float, labels: list[Label]) -> bool:
    """Is text u (beside t, the line taken for tx's second) the second line
    of another paired name than tx: centred on it (within half a size),
    within 0.6 of a size of it, up or down, and alone on its line but for
    t?  (Not a word of a longer line: 2408.10327v1-008's legend line
    "Deprecated package with ...".)"""
    c = u.bbox

    def under(w: Label, skip: Label) -> bool:
        cw = w.bbox
        for _p, o, _d in pairs:
            if o is skip:
                continue
            b = o.bbox
            gap = max(cw[1] - b[3], b[1] - cw[3])
            if 0 <= gap <= _LINE_GAP_EMS * size and abs(mid_x(cw) - mid_x(b)) <= _LINE_ALIGN_EMS * size:
                return True
        return False
    # (its other neighbours on the line are second lines too: a row of them)
    if any(w is not u and w is not t and abs(w.bbox[1] - c[1]) <= _LINE_LEVEL_EMS * size and
           max(w.bbox[0] - c[2], c[0] - w.bbox[2]) <= _LINE_WORD_EMS * size and not under(w, tx)
           for w in labels):
        return False
    return under(u, tx)


_BRACKET_LINE = re.compile(r"\((-?(?:\d+(?:\.\d*)?|\.\d+))\)")   # a line "(17.1)": a number in brackets


def join_second_lines(pairs: list[Placed], orient: Orient, apos: float, *, page: Page) -> list[Placed]:
    """_join_lines_at at the usual gap (0.6 of a size); when that joins
    nothing, at 0.75 if then every name has a second line and no two are
    alike (gnuplot's two-line names at a pitch of 1.37 sizes - pdf-stress
    bundle of 2026-12-18, seed 17, 798b617ad1e4 - and not a unit set under
    each name, boxer-45's "um")."""
    seconds: list[Label] = []
    out = _join_lines_at(pairs, orient, apos, _LINE_GAP_EMS, seconds, page=page)
    if seconds or len(pairs) < 2:
        return out
    wide = _join_lines_at(pairs, orient, apos, _LINE_GAP_WIDE_EMS, seconds, page=page)
    texts = [text_of(t).strip() for t in seconds]
    return wide if len(seconds) == len(pairs) and len(set(texts)) == len(texts) else out


def _join_lines_at(pairs: list[Placed], orient: Orient, apos: float | None, gap_ems: float, seconds: list[Label], *,
                   page: Page) -> list[Placed]:
    """Category names of two lines joined (2602.04824v1-010: seaborn's
    "Strongly" over "Disagree", at the top of its heat maps and beside
    them): a label line of the same size that no category took, next to
    a paired name - under an x axis's name (or over it), centred on it or
    flush with it, the far side from the axis line; beside a y axis's name, above or
    below it, its edge on the axis side level with the name's, bringing
    the pair's middle nearer the tick; alone on its line.  Lines read top
    to bottom."""
    used = {id(tx) for _, tx, _ in pairs}
    # (nor a name itself, paired as a copy: a legend's entries naming the
    # bars, each the line under the last - 2408.10327v1-008)
    named = {(text_of(tx).strip(), round(tx.bbox[0]), round(tx.bbox[1])) for _, tx, _ in pairs}
    others = [t for t in page.text_facts.nominal_texts if id(t) not in used and t.text.strip()
              and (not t.outlined or any(ch.isalpha() for ch in t.text)) and (t.text.strip(), round(t.bbox[0]), round(t.bbox[1])) not in named]
    if not others:
        return pairs
    out = []
    taken = set()
    joins: list[tuple[int, Text]] = []
    for place, tx, d in pairs:
        t0 = text_of(tx).strip()
        # (nor a slanted name: its next line would stand beside it, not
        # under it - electronics-11-03827-016's "2015-10" took the legend's
        # "DEV" below its end)
        if not t0 or (parse_number(t0) is not None and not any(ch.isalpha() for ch in t0)) or \
                (tx.rotated and 0 < abs(tx.angle) % 180 < 90 - _LEVEL_OFF_DEG):
            # (an unread name, outlines: no line of words to join to it -
            # Memory_systems_cacheDRAMdisk-095's diagram failed the page;
            # nor a number, whose line below is the axis title:
            # 1217935.1217942-011's "n" under "30" made "30 n"; a name that
            # reads as a quantity is still a name - argumentative_theory-
            # predictions_evidence-007's "10 year" over "olds")
            out.append((place, tx, d))
            continue
        b, size = tx.bbox, tx.size
        best = None
        for t in others:
            if id(t) in taken or abs(t.size - size) > _LINE_SIZE_FRAC * size:
                continue
            c = t.bbox
            gap = max(c[1] - b[3], b[1] - c[3])         # apart up or down
            if not 0 <= gap <= gap_ems * size:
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
            if any(u is not t and abs(u.bbox[1] - c[1]) <= _LINE_LEVEL_EMS * size and
                   max(u.bbox[0] - c[2], c[0] - u.bbox[2]) <= _LINE_WORD_EMS * size and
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
        seconds.append(t)
        joins.append((len(out), t))
        top, low = (t, tx) if t.bbox[3] > b[3] else (tx, t)
        c = t.bbox
        # (a word broken at a hyphen is joined again: "Ani-" over "mation"
        # is "Animation"; before a capital the hyphen stays, "Word-Press")
        up_s, low_s = text_of(top).strip(), text_of(low).strip()
        pair = None
        if len(up_s) > 1 and up_s.endswith("-") and up_s[-2].isalpha() and low_s[:1].isalpha():
            words = up_s[:-1] + low_s if low_s[0].islower() else up_s + low_s
        elif orient == "x" and (m := _BRACKET_LINE.fullmatch(up_s)) and parse_number(low_s) is None:
            # (a number in brackets over the name: the name, the number its
            # pair, written in x_coord_2 - 2401.16228v1-005's "(17.1)"
            # over "=", the average uses per file of each operator)
            words, pair = low_s, float(m.group(1))
        else:
            words = f"{up_s} {low_s}"
        joined = text_copy(tx, text=words, pair=pair,
                           bbox=union_box((b, c)))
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
        size = pairs[i][1].size
        # (or on the middle of the whole row of names, of the panels beside
        # this one too: ggplot2's facets of free x, "Ant Time (s)" under
        # the second - stress-ggplot-facet-title-under-name)
        foot = pairs[i][1].bbox[1]
        row = [u.bbox for u in page.text_facts.nominal_labels if abs(u.bbox[1] - foot) <= _LINE_LEVEL_EMS * size]
        middles = [(min(places) + max(places)) / 2]
        if len(row) > len(pairs) >= _TITLE_NAMES_MIN:
            middles.append((min(b[0] for b in row) + max(b[2] for b in row)) / 2)
        # (not where the title stands under it: a lone name of two lines -
        # pdf-stress seed 27's 543d6062158a)
        titled = len(pairs) == 1 and any(
            u is not t and 0 < t.bbox[1] - u.bbox[3] <= _TITLE_UNDER_EMS * size and abs(mid_x(u.bbox) - middles[0]) <= _LINE_ALIGN_EMS * size
            for u in page.text_facts.nominal_labels)
        if not titled and min(abs(mid_x(t.bbox) - m) for m in middles) <= _LINE_ALIGN_EMS * size:
            out[i] = pairs[i]
    return out


_BLOCK_LINES_MIN = 3     # a y name of 3 lines or more, centred on its tick (technology-and-development-exploration-data-031: 3 to 5)
_BLOCK_LEADING_PT = 0.5  # its lines at one gap within 0.5 pt (technology-and-development-exploration-data-031: 0.54 within, 3.5 between names)
_BLOCK_CENTRE_EMS = 0.5  # its middle on the tick within half a size (technology-and-development-exploration-data-031: 0.07)
_IN_BOX_PT = 0.5         # a line inside a name's box within 0.5 pt is one of its lines


def join_block_lines(pairs: list[Placed], apos: float | None, *, page: Page) -> list[Placed]:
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
        c = t.bbox
        return c[0] >= b[0] - _IN_BOX_PT and c[2] <= b[2] + _IN_BOX_PT and c[1] >= b[1] - _IN_BOX_PT and c[3] <= b[3] + _IN_BOX_PT

    lines = [t for t in page.text_facts.nominal_texts if t.text.strip() and (not t.outlined or any(ch.isalpha() for ch in t.text))]
    places = sorted(p for p, _tx, _d in pairs)
    boxes = [tx.bbox for _p, tx, _d in pairs]
    out = []
    for i, (place, tx, d) in enumerate(pairs):
        b, size = tx.bbox, tx.size
        left = apos is None or mid_x(b) < apos
        edge = 2 if left else 0
        col = sorted((t for t in lines if abs(t.size - size) <= _LINE_SIZE_FRAC * size and
                      abs(t.bbox[edge] - b[edge]) <= _LINE_ALIGN_EMS * size and
                      not any(u is not t and abs(u.bbox[1] - t.bbox[1]) <= _LINE_LEVEL_EMS * size and
                              max(u.bbox[0] - t.bbox[2], t.bbox[0] - u.bbox[2]) <= _LINE_WORD_EMS * size
                              for u in lines)), key=lambda t: t.bbox[1])
        own = [j for j, t in enumerate(col) if inside(t, b)]
        if not own or own != list(range(own[0], own[-1] + 1)):
            out.append((place, tx, d))
            continue
        gaps = [col[j + 1].bbox[1] - col[j].bbox[3] for j in range(len(col) - 1)]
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
                if not all(-reach_lo < mid_y(t.bbox) - place < reach_hi for t in run):
                    continue
                if abs((run[0].bbox[1] + run[-1].bbox[3]) / 2 - place) > _BLOCK_CENTRE_EMS * size:
                    continue
                if best is None or len(run) > len(best):
                    best = run
        if best is None:
            out.append((place, tx, d))
            continue
        words = " ".join(t.text.strip() for t in reversed(best))
        bb = (min(t.bbox[0] for t in best), best[0].bbox[1], max(t.bbox[2] for t in best), best[-1].bbox[3])
        out.append((place, text_copy(tx, text=words, bbox=bb), d))
    return out


_NOM_WORD_ON = 0.05  # a joined label's word on a place: its middle within 5% of the spacing (zheng-phd-143: 0.5%; 2020.01.30.927558.full-012's prose, 25%)
_NOM_JOINED_WORDS = 3  # a text too long to be a label: three words or more on places (zheng-phd-143: 7)


def _nearest_place(places: list[float], x: float) -> int:
    """The index of the place nearest x, of places in rising order (the
    first of two as near)."""
    k = bisect.bisect_left(places, x)
    return k - 1 if k == len(places) or k and x - places[k - 1] <= places[k] - x else k


def words_on_places(labels: list[Label], places: list[float], orient: Orient, joined: Sequence[Text] = ()) -> list[Label]:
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
    spacing = min(steps_between(places))
    if spacing <= 0:
        return labels
    out: list[Label] = []
    # (joined texts within the places' span only, with no more words than
    # places: a line of prose crosses the page)
    lo, hi = places[0] - spacing, places[-1] + spacing
    whole = {id(tx) for tx in labels}
    near = [j for j in joined if id(j) not in whole and lo <= j.bbox[0] and j.bbox[2] <= hi and
            _NOM_JOINED_WORDS <= (len(j.text.split()) if " " in text_of(j).strip()
                                  else len(capital_runs(j)) or 1) <= len(places)]
    for tx in [*labels, *near]:
        alone = not any(tx is j for j in near)          # (a joined text is no label whole)
        if tx.rotated or tx.glyphs is None or tx.bbox[2] - tx.bbox[0] < spacing:
            if alone:
                out.append(tx)
            continue
        if " " not in tx.text.strip():
            # (names run together into one word, each capitalised: cut
            # at the capitals - normalise.words.capital_runs)
            runs = capital_runs(tx)
        else:
            runs = word_runs(tx)
        if not runs:
            if alone:
                out.append(tx)
            continue
        middles = [r.middle for r in runs]
        at = [_nearest_place(places, x) for x in middles]
        # (each on its place, or all off it alike: glyph widths a little off
        # move every word the same way - pdf-stress bundle of 2026-12-15,
        # seed 5, d96c9f635a0d's 25 names through cairolatex, each 0.5 pt
        # left of its tick, 4.6% of the spacing to 5.1%)
        offs = [x - places[i] for i, x in zip(at, middles)]
        if len(set(at)) == len(runs) and (
                all(abs(d) <= _NOM_WORD_ON * spacing for d in offs) or
                (len(runs) >= _NOM_JOINED_WORDS and max(offs) - min(offs) <= _NOM_WORD_ON * spacing and
                 abs(median(offs)) <= _NOM_WORD_SHIFT * spacing)):
            out.extend(run_text(tx, r) for r in runs)
        elif alone:
            out.append(tx)
    return out


_NOM_WORD_SHIFT = 0.25  # words all off their places alike: by a quarter of the spacing at most (d96c9f635a0d)


_RUN_SPACE_EMS = 0.4    # stress-tex-words-hbar: words of one name within 0.4 of a size (Computer Modern at 8 pt: 0.354; wkhtmltopdf: 0.28; 2408.10327v1-008's legend entries, further)
_RUN_WORDS_MIN = 3     # a name of three words or more so set


def joined_word_runs(labels: list[Label]) -> list[Label]:
    """The labels, with names whose words were set one by one (each word a
    text of its own: wkhtmltopdf) joined again: level words of one size,
    each within 0.4 of a size of the next, three or more - "Configuration
    Ant with a rather long name" beside an hbar, read word by word as the
    name "name" at every tick (pdf-stress bundle of 2026-12-17, seed 15,
    d56514736765).  Each run takes its words' place."""
    level = [t for t in labels if not t.rotated and text_of(t).strip() and has_box(t)]
    level.sort(key=lambda t: (round(t.bbox[1], 1), t.bbox[0]))
    out = list(labels)
    gone: set[int] = set()
    run: list[Label] = []

    def flush() -> None:
        if len(run) >= _RUN_WORDS_MIN:
            gone.update(id(t) for t in run)
            b = union_box(t.bbox for t in run)
            words = " ".join(text_of(t).strip() for t in run)
            out.append(cast(Label, text_copy(run[0], text=words, value=None, bbox=b, center=mid_point(b), glyphs=[g for t in run for g in cast(Text, t).glyphs or []])))
    for t in level:
        if run:
            o = run[-1]
            size = o.size
            if abs(t.bbox[1] - o.bbox[1]) <= 0.1 * size and \
                    abs(t.size - size) <= 0.1 * size and \
                    0 <= t.bbox[0] - o.bbox[2] <= _RUN_SPACE_EMS * size:
                run.append(t)
                continue
            flush()
        run = [t]
    flush()
    return [t for t in out if id(t) not in gone]
