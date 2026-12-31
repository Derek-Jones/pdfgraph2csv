"""Reading text that was converted to filled glyph outlines.  The stage
(`outlined_text`) is here; `glyphs` finds and groups the glyph outlines,
`letters` reads names by the exact shapes of their letters, `words` joins them into words and lines, `digits` reads digits by shape
(templates) and makes text items of the numbers read, and `blobs` keeps
the words that cannot be read as text items without text.
"""

from __future__ import annotations

import collections
import math
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ...colours import is_grey
from ...geometry import (
    exact_sum,
    longer_side,
    mid_x,
    mid_y,
    rects_gap,
    shorter_side,
    subpath_bbox,
    union_box,
)
from ...model import QUARTERS, RGB, TURN_BACK, Blob, Box, PartKey, Path, Text, Turn
from ...shapes import as_closed, subpath_shape
from ..occlusion import Cover
from .blobs import blob_items, small_blob_pt
from .close import close_readings, rows_way_up
from .common import READ_QUALITY, WORD_MAX, readable
from .digits import (
    exponent_minus,
    join_e_notation,
    join_split_exponents,
    leading_minus,
    read_word,
    text_item,
)
from .glyphs import (
    glyph_parts,
    group_glyphs,
    is_upright_poly,
    letter_dots,
    merge_repeated,
)
from .letters import (
    equal_notes,
    exponents_after,
    members,
    read_letters,
    times_tens,
    variable_values,
)
from .letters import (
    exponents_of_text as exponents_of_text,
)
from .ratios import ratio_words
from .records import UNREAD, Best, Glyph, Part, Reading, ReadWord
from .slanted import slanted_strays, slanted_words
from .words import (
    crowded_words,
    group_words,
    near_real,
    split_lines,
    split_unread,
    words_with_markerlike,
)

if TYPE_CHECKING:
    from ...page import Page


_KEY_BARS_MIN = 2      # a legend key of little bars: two (apiace-jwe-2024-033) to three
_KEY_BARS_MAX = 3      # (single specks stay as they were: cumulative-evol-hollywood-film-crews-007)
_KEY_BAR_MIN_PT = 1.0  # each 1 pt to 8 pt long (apiace-jwe-2024-033: 5.1 and 6.8)
_KEY_BAR_MAX_PT = 8.0  # (8 pt at most)
_KEY_BAR_ASPECT = 0.7  # and bars, not squares: under 0.7 as wide as long (apiace-jwe-2024-033: 0.42, 0.56; ITRS_2011ExecSum-031's red squares are bullets)
_DRAWN_MIN = 6       # stress-mpl-crowded-values: a number among overprinted labels, six glyphs or more (8), is sure
_VOTE_MIN = 3       # words of 3 real glyphs or more vote for the page's direction
_VOTE_MARGIN = 0.2  # a two-glyph word votes when 0.2 better one way
_TURNED_COLUMN_MIN = 3   # Derex_Mesoudi_TICS_2020 p3: a column of 3 or more short words turned against the page
_TURNED_ALIGN_PT = 1.0   # their glyph columns' near edges within 1 pt (0.1)
_TURNED_STEP_FRAC = 0.1  # their values' spacing equal within 0.1 of a step (0.02)
_PAGE_ROT_MARGIN = 0.1  # a longer word takes the page's direction when it reads within 0.1 as well so
_LEVEL_COS = 0.999      # a text set at a quarter turn: its up direction within 2.5 degrees of it
_UPS: dict[Turn, tuple[int, int]] = {0: (0, 1), 90: (-1, 0), -90: (1, 0), 180: (0, -1)}  # the up direction of a word read turned by so much
_TWIN_PT = 0.01         # a dot and its stroked outline: boxes alike within 0.01 pt (0)
_RING_CENTRE_FRAC = 0.1  # a ring: a circle and its hole centred within 0.1 of its size (zheng-phd-129: 0)


def _stroked_too(gl: Glyph, by_idx: dict[int, Path]) -> bool:
    """Is the path drawn right after a glyph's its own outline stroked?"""
    a, b = by_idx.get(gl["path"]), by_idx.get(gl["path"] + 1)
    if a is None or b is None or b.fill or not b.stroke or len(a.subpaths) != 1 or len(b.subpaths) != 1:
        return False
    return all(abs(u - v) <= _TWIN_PT for u, v in zip(subpath_bbox(a.subpaths[0]), subpath_bbox(b.subpaths[0])))


def _progression(placed: list[tuple[float, str]]) -> bool:
    """Whole numbers in order along a line, equally spaced and stepping
    equally: an axis's tick labels."""
    try:
        vals = [(c, int(t)) for c, t in sorted(placed)]
    except ValueError:
        return False
    steps = [(b[0] - a[0], b[1] - a[1]) for a, b in zip(vals, vals[1:])]
    if any(dv == 0 for _dc, dv in steps) or len({dv > 0 for _dc, dv in steps}) > 1:
        return False
    rates = [dc / dv for dc, dv in steps]
    return max(rates) - min(rates) <= _TURNED_STEP_FRAC * abs(exact_sum(rates) / len(rates))


def _turned_columns(readings: list[Reading], read: ReadWord, page_rot: Turn | None) -> dict[int, Best]:
    """Short words in one sideways column whose own direction is the page's
    turned upside down, read their own way when so they count up evenly
    and the page's way they do not: R's right-hand axis, its labels turned
    a quarter clockwise where the left one's are turned anticlockwise
    (Derex_Mesoudi_TICS_2020 page 3's counts 0 ... 10, read the page's way
    as "0", "9", "9", "01").  Keyed by id(word)."""
    if page_rot is None or page_rot % 180 == 0:
        return {}
    back = TURN_BACK[page_rot]
    # each short word, by its glyphs' left edge on the page, read the other
    # way round (its own best may tie with the page's: "0", "10")
    cands = []
    for word, _best in readings:
        if not word or len(word) >= _VOTE_MIN:
            continue
        text, q, wb = read(word, back)
        if q >= READ_QUALITY and text.isdigit():
            box = union_box(g["box"] for g in word)
            cands.append((box, word, Best(back, q, text, wb)))
    out: dict[int, Best] = {}
    cands.sort(key=lambda c: c[0][0])
    while cands:
        x0 = cands[0][0][0]
        col = [c for c in cands if abs(c[0][0] - x0) <= _TURNED_ALIGN_PT]
        cands = [c for c in cands if abs(c[0][0] - x0) > _TURNED_ALIGN_PT]
        if len(col) < _TURNED_COLUMN_MIN:
            continue
        own = [((bx[1] + bx[3]) / 2, b[2]) for bx, _w, b in col]
        theirs = [((bx[1] + bx[3]) / 2, read(w, page_rot)[0]) for bx, w, _b in col]
        if _progression(own) and not _progression(theirs):
            out.update((id(w), b) for _bx, w, b in col)
    return out


_BIG_COVER_PT = 20.0     # a plot's ground, 20 pt or more each way (pdf-stress seed 13, 807e4c18604d: 122 by 163)
_BIG_COVERS_MAX = 200    # (not on a page of hundreds of them)
_CUT_FRAC = 0.1          # its side through a glyph, a tenth of the glyph or more to either side (0.34)


def _cut_by(gl: Glyph, covers: list[Cover]) -> bool:
    """Is a glyph cut through, up its height, by the side of an opaque box
    drawn over it later (the first letters of a legend's names, "T", left
    showing beside the next plot's ground, read as sevens: 807e4c18604d)?"""
    x0, y0, x1, y1 = gl["box"]
    slack = _CUT_FRAC * (x1 - x0)
    return any(i > gl["path"] and b[1] <= y0 and y1 <= b[3] and any(x0 + slack < e < x1 - slack for e in (b[0], b[2]))
               for b, i in covers)


def _ring_glyph(gl: Glyph, by_idx: dict[int, Path]) -> bool:
    """A glyph of rings only (one, or several drawn on one spot): each a
    path of a circle and the circle of its hole, centred alike - an open
    circle marker drawn as its outline, or an 'o'."""
    idxs = {m[0] for m in gl["members"]}
    if not idxs:
        return False
    for idx in idxs:
        p = by_idx.get(idx)
        if p is None or not p.fill or len(p.subpaths) != 2 or any(subpath_shape(as_closed(sp)) != "circle" for sp in p.subpaths):
            return False
        (b0, b1) = (subpath_bbox(sp) for sp in p.subpaths)
        size = max(b0[2] - b0[0], b0[3] - b0[1], b1[2] - b1[0], b1[3] - b1[1])
        if abs(mid_x(b0) - mid_x(b1)) + abs(mid_y(b0) - mid_y(b1)) > _RING_CENTRE_FRAC * size:
            return False
    return True


_LONE_DISCS_MIN = 5       # pdf-stress seed 21, 4d8767b227a3: five discs alike or more, touching no word (11)
_LONE_DISC_PT = 1.0       # each 1 pt across or more (1.7)


def _disc_look(gl: Glyph) -> tuple[float, float, RGB | None]:
    """A glyph's size and colour, as a disc is told from another."""
    b = gl["box"]
    return round(b[2] - b[0], 1), round(b[3] - b[1], 1), gl["rgb"]


def _on_letters(gl: Glyph, word: list[Glyph], lone_discs: set[tuple[float, float, RGB | None]]) -> bool:
    """A disc like those standing alone, in a word whose letters are all
    of one colour, half of them or more with a counter, as "ea" of "peak"
    (not a heap of discs and pieces of discs,
    cumulative-evol-hollywood-film-crews-007's)."""
    others = [g for g in word if g is not gl]
    return _disc_look(gl) in lone_discs and len({g["rgb"] for g in others}) == 1 and \
        2 * sum(len(g["members"]) > 1 for g in others) >= len(others)


_NEXT_EMS = 0.35          # stress-mpl-crowded-values: the digit drawn next stands within 0.35 of a size (0.14)


def _whole_numbers(lettered: list[tuple[list[Glyph], Text]], parts: list[Part]) -> list[tuple[list[Glyph], Text]]:
    """The words read letter by letter less the numbers that are a piece of
    one: a digit or two beside a shape of their colour drawn just before
    or after them (the "0" that ends "1.00e+11" where other labels are
    printed over its "1": stress-mpl-crowded-values)."""
    box_of: dict[int, Part] = {}
    if any(t.text.replace(".", "").isdigit() for _w, t in lettered):
        box_of = {g[0]: g for g in parts}
    out: list[tuple[list[Glyph], Text]] = []
    for word, t in lettered:
        if t.text.replace(".", "").isdigit() and len(word) < _VOTE_MIN + 1:
            mine = {m[0] for g in word for m in g["members"]}
            wb = union_box([g["box"] for g in word])
            beside = [p for k in (min(mine) - 1, max(mine) + 1) if (p := box_of.get(k)) is not None and k not in mine and p[4] == word[0]["rgb"] and
                      rects_gap(p[3], wb) <= _NEXT_EMS * t.size]
            if beside:
                continue
        out.append((word, t))
    return out


def _reader() -> ReadWord:
    """read_word, each word and direction read once."""
    cache: dict[tuple[tuple[int, ...], int], tuple[str, float, Box]] = {}

    def read(word: list[Glyph], rot: Turn) -> tuple[str, float, Box]:
        key = (tuple(id(g) for g in word), rot)
        got = cache.get(key)
        if got is None:
            got = cache[key] = read_word(word, rot)
        return got
    return read


def _n_real(word: list[Glyph], markerlike_keys: set[PartKey]) -> int:
    """The glyphs of a word that are not marker-like ('.', 'o')."""
    return sum(1 for g in word if not set(g["members"]) <= markerlike_keys)


def _little_bars(word: list[Glyph], boxy: set[PartKey]) -> bool:
    """An unread word of two or three small bars, 1 to 8 pt long: they stay
    shapes, no text parts - apiace-jwe-2024-033's legend keys, pgfplots'
    two little bars of each colour, were letters of no word, so no key was
    filled; longer runs stay as they were, cumulative-evol-hollywood-film-
    crews-007's and 2204.07073-010's."""
    def bar(b: Box) -> bool:
        long, across = longer_side(b), shorter_side(b)
        return _KEY_BAR_MIN_PT <= long <= _KEY_BAR_MAX_PT and across <= _KEY_BAR_ASPECT * long
    return _KEY_BARS_MIN <= len(word) <= _KEY_BARS_MAX and \
        all(m in boxy for gl in word for m in gl["members"]) and all(bar(gl["box"]) for gl in word)


def _voted_turn(readings: list[Reading],
                markerlike_keys: set[PartKey], read: ReadWord,
                lettered: list[tuple[list[Glyph], Text]]) -> Turn | None:
    """The way up (0, 90, -90 or 180) that the page's longer words agree on,
    or None."""
    # short words (one or two glyphs) are ambiguous: use the reading
    # direction that the longer numeric words on the page agree on
    # (marker-like glyphs do not count towards the length: a full stop must
    # not let "0.5" vote where "05" would not)
    votes = collections.Counter(
        rot for word, (rot, q, text, wb) in readings
        if _n_real(word, markerlike_keys) >= _VOTE_MIN and q >= READ_QUALITY and readable(text))
    # words of two real glyphs vote too when they read clearly better one
    # way than any other (3576042-018: matplotlib's outlined "0.1" ... "0.8"
    # outvote "(b)" of a caption, read upside down as "191", so that the x
    # labels' "6" and "9" are read upright)
    for word, (rot, q, text, _wb) in readings:
        if _n_real(word, markerlike_keys) == 2 and q >= READ_QUALITY and readable(text) and \
                all(read(word, r)[1] <= q - _VOTE_MARGIN for r in QUARTERS if r != rot):
            votes[rot] += 1
    # and the names and numbers read letter by letter, whose way up is
    # certain (Fine_grainedDataSetAndAnalysi-033's x label "6", alone of its
    # axis left to the digit reader, read best upside down, slivers of
    # lines outvoting it)
    votes.update(rot for _word, t in lettered if len(t.text) >= _VOTE_MIN and t.up is not None
                 for rot, (ux, uy) in _UPS.items() if t.up[0] * ux + t.up[1] * uy >= _LEVEL_COS * math.hypot(*t.up))
    return max(votes, key=lambda r: votes[r], default=None)


def _marker_shapes(paths: list[Path], markerlike_keys: set[PartKey], words: list[list[Glyph]],
                   named: set[PartKey],
                   markerlike: list[Part]) -> tuple[dict[int, Path], set[PartKey], set[tuple[float, float, RGB | None]]]:
    """The diamonds among the marker-like parts, never letters, and the looks
    of the discs that stand alone, several of a kind."""
    by_idx = {p.idx: p for p in paths}
    diamonds = set()
    for key in markerlike_keys:
        p = by_idx.get(key[0])
        if p is not None and key[1] < len(p.subpaths) and subpath_shape(p.subpaths[key[1]]) in ("diamond", "thin-diamond"):
            diamonds.add(key)
    # (discs standing alone, several of one size and colour: markers, and
    # so is one that touches a word - pdf-stress seed 21's 4d8767b227a3,
    # a point on the "e" of the note "peak load")
    worded = {m for word in words for g in word for m in g["members"]} | named
    alone = collections.Counter(_disc_look({"path": g[0], "box": g[3], "polys": [g[2]], "members": [(g[0], g[1])], "rgb": g[4]})
                                for g in markerlike if (g[0], g[1]) not in worded and
                                subpath_shape(by_idx[g[0]].subpaths[g[1]]) == "circle")
    lone_discs = {look for look, n in alone.items() if n >= _LONE_DISCS_MIN and look[0] >= _LONE_DISC_PT}
    return by_idx, diamonds, lone_discs


def _page_way_up(word: list[Glyph], turned: dict[int, Best], page_rot: Turn | None,
                 best: Best,
                 read: ReadWord) -> Best:
    """A word's reading, the way up its column or its page is read."""
    if id(word) in turned:
        best = turned[id(word)]
    elif len(word) < _VOTE_MIN and page_rot is not None:
        # a short word is read in the page's direction - unless it reads
        # well as a number in its own direction and that direction is
        # not the page's turned upside down (6 / 9): R writes y labels
        # sideways and x labels upright on one plot
        own_rot, own_q, own_text, _ = best
        # (nor when it was read that way with a minus found since:
        # 2355585.2355594-010's "-50", its minus cut short by the
        # figure's edge)
        keep_own = own_q >= READ_QUALITY and readable(own_text) and (
            own_rot == page_rot and own_text.startswith("-") or
            own_rot != page_rot and abs(own_rot - page_rot) != 180)
        if not keep_own:
            text, q, wb = read(word, page_rot)
            best = Best(page_rot, q, text, wb)
    elif page_rot is not None and abs(best.turn - page_rot) == 180:
        # a longer word that reads as a number the page's way up too,
        # nearly as well, is read so - not upside down: 2518106-005's
        # years, turned a quarter, read best the other way round as
        # "9661", "6661" (1996, 1999: 0.95 against 0.94)
        text, q, wb = read(word, page_rot)
        if q >= READ_QUALITY and q >= best.quality - _PAGE_ROT_MARGIN and readable(text):
            best = Best(page_rot, q, text, wb)
    return best


def _add_slanted(unread: list[list[Glyph]], all_glyphs: list[Glyph], read_keys: set[PartKey],
                 rings: set[PartKey], diamonds: set[PartKey], texts: list[Text],
                 used: set[PartKey],
                 alone_read: list[tuple[Glyph, Text]]) -> tuple[set[PartKey], list[Text]]:
    """Add the words set on a slant, among the glyphs left unread, to the
    texts; returned: these (some read upright are parts of slanted words)
    and the parts of the slanted words."""
    # words set on a slant, among the glyphs left unread (slanted.py)
    slanted_keys: set[PartKey] = set()
    slants: list[Text] = []
    if unread:
        # (diamonds are never letters: a run of them along a fitted curve
        # of slivers is no word - MollickMooresLawIEEE-009)
        # (but a small diamond inside a slanted word is its decimal point,
        # turned 45 degrees with it: slanted._inner_dots)
        for word, item in slanted_words([gl for gl in all_glyphs if not read_keys.intersection(gl["members"])
                                         and not set(gl["members"]) <= rings], diamonds):
            texts.append(item)
            slants.append(item)
            slanted_keys.update(m for gl in word for m in gl["members"])
            used.update(m for gl in word for m in gl["members"])
        lone = {m for gl, _ in alone_read for m in gl["members"]}
        for word, item in slanted_strays([gl for gl in all_glyphs if lone.issuperset(gl["members"]) or not (
                read_keys | slanted_keys).intersection(gl["members"])], slants) if slants else []:
            wrong = {id(t) for gl, t in alone_read if any(set(gl["members"]) & set(q["members"]) for q in word)}
            texts = [t for t in texts if id(t) not in wrong] + [item]
            slanted_keys.update(m for gl in word for m in gl["members"])
            used.update(m for gl in word for m in gl["members"])
    return slanted_keys, texts


_DASH_ONES = 5   # 1-s2.0-S0166497225000653-main-018: five lone "1"s or more in a colour of their own are dashes (17 to a curve)


def _dash_words(readings: list[Reading], by_idx: dict[int, Path]) -> set[PartKey]:
    """The parts of words of one glyph read as "1" in a colour in which
    nothing else is read, five or more of them, no black or grey: the
    dashes of a curve filled as slivers (1-s2.0-S0166497225000653-main-018's
    green ones, taken for the labels of the axes beside them).  Several
    such colours are the pieces of flattened markers (cumulative-evol-
    hollywood-film-crews-007), no curve's."""
    ones: dict[RGB, list[PartKey]] = {}
    other: set[RGB | None] = set()
    for word, best in readings:
        if not word or not (best.quality >= READ_QUALITY and readable(best.text)):
            continue
        rgb = by_idx[word[0]["members"][0][0]].fill_rgb
        if len(word) == 1 and best.text == "1" and rgb is not None and not is_grey(rgb):
            ones.setdefault(rgb, []).append(word[0]["members"][0])
        else:
            other.add(rgb)
    found = [keys for rgb, keys in ones.items() if rgb not in other and len(keys) >= _DASH_ONES]
    return set(found[0]) if len(found) == 1 else set()


def _ring_words(readings: list[Reading], by_idx: dict[int, Path]) -> set[PartKey]:
    """The parts of unread "words" of rings alone: open circle markers drawn
    as outlines, no letters, nor letters of a slanted word (a word read as
    "0" or "o" stays text): zheng-phd-129's columns of red circles, every
    glyph of all its figures' text outlined too, were words of "o"s."""
    return {m for word, best in readings
            if word and not (best.quality >= READ_QUALITY and readable(best.text)) and all(_ring_glyph(gl, by_idx) for gl in word)
            for gl in word for m in gl["members"]}


def outlined_text(paths: list[Path], blobs: list[Blob] | None = None, covers: Sequence[Cover] = (),
                  read_parts: set[PartKey] | None = None, set_texts: list[Text] | None = None, *, page: Page) -> tuple[list[Text], set[PartKey]]:
    """Find words drawn as filled outlines and read the numeric ones.

    Returns (text items like those of the interpreter, set of
    (path idx, subpath no) that belong to text and are not markers).
    Unreadable words are appended to `blobs` (as text items without text),
    and outline parts hidden under a later opaque box (`covers`) are
    ignored.  `set_texts`: the page's texts set in fonts; one that begins
    an outlined "r = 0.12" is taken from it."""
    parts, dashes, markerlike, stems = glyph_parts(paths, covers, page=page)
    if not parts:
        return [], set()
    # (names first, letter by letter, by the exact shapes of their fonts'
    # glyphs; numbers and what no font fits are left to the rest)
    lettered = _whole_numbers(read_letters(paths, covers, page=page), parts + markerlike)
    named = members(lettered)
    if named:
        parts = [g for g in parts if (g[0], g[1]) not in named]
        markerlike = [g for g in markerlike if (g[0], g[1]) not in named]
        dashes = [d for d in dashes if (d.idx, 0) not in named]
        if read_parts is not None:
            read_parts.update(named)
        if not parts:
            return [t for _word, t in lettered], named
    markerlike_keys = {(g[0], g[1]) for g in markerlike}
    all_glyphs = merge_repeated(group_glyphs(parts + markerlike))
    big_covers = [(b, i) for b, i in covers if shorter_side(b) >= _BIG_COVER_PT]
    # (what shows of a name's first letter beside a plot drawn over the rest,
    # next to a number, is no digit of it: "1000" and a "T"; a marker is no
    # letter: 0f5f81684666's dots half under a legend's box)
    cut = {id(gl) for gl in all_glyphs if big_covers and not set(gl["members"]) <= markerlike_keys and _cut_by(gl, big_covers)} if len(big_covers) <= _BIG_COVERS_MAX else set()
    cut_keys = {m for gl in all_glyphs if id(gl) in cut for m in gl["members"]}
    all_glyphs = [gl for gl in all_glyphs if id(gl) not in cut]
    words = words_with_markerlike(split_lines(group_words(near_real(all_glyphs, markerlike_keys))), markerlike_keys)

    read = _reader()
    readings: list[Reading] = []
    for word in words:
        if len(word) > WORD_MAX:          # far too long for a tick label
            readings.append((word, UNREAD))
            continue
        # read the word in each of the four directions, keep the best
        # (the first of the best: max keeps the earliest of equals)
        cands: list[Best] = [Best(rot, q, text, wb) for rot in QUARTERS
                             for text, q, wb in (read(word, rot),)]
        best = max(cands, key=lambda c: c.quality)
        readings.append((word, best))

    def apart(word: list[Glyph]) -> list[Glyph]:       # its glyphs path by path, however they overlap
        paths_in = {m[0] for g in word for m in g["members"]}
        # (and a "+" drawn between two of them, taken for a marker)
        paths_in |= {k + 1 for k in paths_in if k + 2 in paths_in}
        of: dict[int, list[Part]] = {}
        for g in parts + markerlike:
            if g[0] in paths_in:
                of.setdefault(g[0], []).append(g)
        return [g for k in sorted(of) for g in group_glyphs(of[k])]
    whole = {id(word) for word, _ in readings}
    big = [word for word, _ in readings if len(word) > WORD_MAX]
    readings = split_unread(readings, read, markerlike_keys, apart)
    words = [word for word, _ in readings]
    # (numbers whose glyphs were drawn one after the other among labels
    # printed over them: read, however crowded)
    in_big = {m for word in big for g in word for m in g["members"]}
    drawn_apart = {id(word) for word, best in readings if id(word) not in whole and best.quality >= READ_QUALITY and
                   len(word) >= _DRAWN_MIN and {m for g in word for m in g["members"]} & in_big}
    page_rot = _voted_turn(readings, markerlike_keys, read, lettered)
    readings = [exponent_minus(word, best, dashes, page=page) for word, best in readings]
    readings = join_split_exponents(readings, read, dashes, page_rot, page=page)
    readings = join_e_notation(readings, read, dashes, page_rot, page=page)
    readings = leading_minus(readings, read, dashes, page=page)
    turned = {**rows_way_up(readings, page_rot, read), **_turned_columns(readings, read, page_rot)}
    texts, used = [t for _word, t in lettered], set(named) | cut_keys
    # an unreadable "word" made only of plain upright rectangles is the
    # segments of bars standing side by side, not a label
    # (Memory_systems_cacheDRAMdisk-051: the stacks of a bar chart offered
    # as category labels beside its axis)
    boxy = {(g[0], g[1]) for g in parts + markerlike
            if is_upright_poly(g[2], g[3])}
    used.update(letter_dots(markerlike, stems, {m for word in words for g in word
                                                 for m in g["members"]}))
    # diamonds are never letters: one in a word that reads as no number is
    # a marker beside other shapes (seen: data points on a fitted curve
    # drawn as a chain of small filled slivers)
    crowded = crowded_words(parts + markerlike)
    by_idx, diamonds, lone_discs = _marker_shapes(paths, markerlike_keys, words, named, markerlike)
    unread: list[list[Glyph]] = []
    unread_word: list[Glyph] = []
    read_keys: set[PartKey] = set()
    rings = _ring_words(readings, by_idx) | _dash_words(readings, by_idx)
    alone_read: list[tuple[Glyph, Text]] = []       # (words of one glyph, read)
    for word, best in readings:
        if word and {m for gl in word for m in gl["members"]} <= rings:
            continue
        best = _page_way_up(word, turned, page_rot, best, read)
        rot, q, text, wb = best
        if id(word) in drawn_apart and crowded(word):
            # (a value printed among others: text, no marker's piece, but no
            # tick's label, wherever it lies)
            read_keys.update(m for gl in word for m in gl["members"])
        elif q >= READ_QUALITY and readable(text) and not crowded(word) and wb[3] > wb[1]:
            # (of some height: every later step's texts have a size)
            texts.append(text_item(word, rot, text, wb))
            texts[-1].close = close_readings(word, best, read)
            read_keys.update(m for gl in word for m in gl["members"])
            if len(word) == 1:
                alone_read.append((word[0], texts[-1]))
        else:
            # (a diamond in an unread word stays a marker, not text)
            word = [gl for gl in word if not set(gl["members"]) <= diamonds]
            unread.append(word)
            unread_word = word
            if _little_bars(word, boxy):
                continue
        for gl in word:
            # (a dot with a stroke of its own outline drawn next, in a word
            # that reads as nothing, is a marker beside slivers of lines:
            # pdf-stress seed 21's e6627bbb6250)
            if word is unread_word and set(gl["members"]) <= markerlike_keys and (_stroked_too(gl, by_idx) or _on_letters(gl, word, lone_discs)):
                continue
            used.update(gl["members"])
    slanted_keys, texts = _add_slanted(unread, all_glyphs, read_keys, rings, diamonds, texts, used, alone_read)
    read_keys |= slanted_keys
    texts, tens = times_tens(texts, all_glyphs, read_keys, read)
    texts, noted = variable_values(texts, all_glyphs, set_texts if set_texts is not None else [])
    noted += tens
    for word, item in equal_notes([gl for w in unread for gl in w], {id(gl) for gl in noted}):
        texts.append(item)
        noted += word
    for word, item in ratio_words(unread, read):
        texts.append(item)
        noted += word
    read_keys.update(m for gl in noted for m in gl["members"])
    used.update(m for gl in noted for m in gl["members"])
    if noted:
        taken = {id(gl) for gl in noted}
        unread = [w for w in ([gl for gl in word if id(gl) not in taken] for word in unread) if w]
    if read_parts is not None:              # (the parts of words read as text)
        read_parts.update(read_keys)
    least = small_blob_pt(texts)
    for word in unread:
        word = [gl for gl in word if not set(gl["members"]) <= slanted_keys]
        if word and blobs is not None and not all(
                all(m in boxy for m in gl["members"]) for gl in word):
            blobs.extend(blob_items(word, dashes, least))
    return exponents_after(texts), used
