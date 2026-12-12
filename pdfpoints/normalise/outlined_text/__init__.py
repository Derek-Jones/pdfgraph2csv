"""Reading text that was converted to filled glyph outlines.  The stage
(`outlined_text`) is here; `glyphs` finds and groups the glyph outlines,
`words` joins them into words and lines, `digits` reads digits by shape
(templates) and makes text items of the numbers read, and `blobs` keeps
the words that cannot be read as text items without text.
"""

from __future__ import annotations

import collections
from collections.abc import Sequence
from typing import TYPE_CHECKING

from ...model import Blob, Box, PartKey, Path, Text
from ...shapes import subpath_shape
from ..occlusion import Cover
from .blobs import blob_items
from .common import _READ_QUALITY, _WORD_MAX, readable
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
from .records import Best, Glyph, Reading
from .slanted import slanted_words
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


_VOTE_MIN = 3       # words of 3 real glyphs or more vote for the page's direction
_VOTE_MARGIN = 0.2  # a two-glyph word votes when 0.2 better one way
_PAGE_ROT_MARGIN = 0.1  # a longer word takes the page's direction when it reads within 0.1 as well so


def outlined_text(paths: list[Path], blobs: list[Blob] | None = None, covers: Sequence[Cover] = (),
                  read_parts: set[PartKey] | None = None, *, page: Page) -> tuple[list[Text], set[PartKey]]:
    """Find words drawn as filled outlines and read the numeric ones.

    Returns (text items like those of the interpreter, set of
    (path idx, subpath no) that belong to text and are not markers).
    Unreadable words are appended to `blobs` (as text items without text),
    and outline parts hidden under a later opaque box (`covers`) are
    ignored."""
    parts, dashes, markerlike, stems = glyph_parts(paths, covers, page=page)
    if not parts:
        return [], set()
    markerlike_keys = {(g[0], g[1]) for g in markerlike}
    all_glyphs = merge_repeated(group_glyphs(parts + markerlike))
    words = words_with_markerlike(split_lines(group_words(near_real(all_glyphs, markerlike_keys))), markerlike_keys)

    def n_real(word: list[Glyph]) -> int:          # glyphs that are not marker-like ('.', 'o')
        return sum(1 for g in word if not set(g["members"]) <= markerlike_keys)
    cache = {}

    def read(word: list[Glyph], rot: int) -> tuple[str, float, Box]:       # read_word, each word and direction read once
        key = (tuple(id(g) for g in word), rot)
        got = cache.get(key)
        if got is None:
            got = cache[key] = read_word(word, rot)
        return got
    readings: list[Reading] = []
    for word in words:
        if len(word) > _WORD_MAX:          # far too long for a tick label
            readings.append((word, (0, 0.0, "", (0, 0, 0, 0))))
            continue
        # read the word in each of the four directions, keep the best
        # (the first of the best: max keeps the earliest of equals)
        cands: list[Best] = [(rot, q, text, wb) for rot in (0, 90, -90, 180)
                             for text, q, wb in (read(word, rot),)]
        best = max(cands, key=lambda c: c[1])
        readings.append((word, best))
    readings = split_unread(readings, read, markerlike_keys)
    words = [word for word, _ in readings]
    # short words (one or two glyphs) are ambiguous: use the reading
    # direction that the longer numeric words on the page agree on
    # (marker-like glyphs do not count towards the length: a full stop must
    # not let "0.5" vote where "05" would not)
    votes = collections.Counter(
        rot for word, (rot, q, text, wb) in readings
        if n_real(word) >= _VOTE_MIN and q >= _READ_QUALITY and readable(text))
    # words of two real glyphs vote too when they read clearly better one
    # way than any other (3576042-018: matplotlib's outlined "0.1" ... "0.8"
    # outvote "(b)" of a caption, read upside down as "191", so that the x
    # labels' "6" and "9" are read upright)
    for word, (rot, q, text, _wb) in readings:
        if n_real(word) == 2 and q >= _READ_QUALITY and readable(text) and \
                all(read(word, r)[1] <= q - _VOTE_MARGIN for r in (0, 90, -90, 180) if r != rot):
            votes[rot] += 1
    page_rot = max(votes, key=lambda r: votes[r]) if votes else None
    readings = [exponent_minus(word, best, dashes, page=page) for word, best in readings]
    readings = join_split_exponents(readings, read, dashes, page_rot, page=page)
    readings = join_e_notation(readings, read, dashes, page_rot, page=page)
    readings = leading_minus(readings, read, dashes, page_rot, page=page)
    texts, used = [], set()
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
    by_idx = {p.idx: p for p in paths}
    diamonds = set()
    for key in markerlike_keys:
        p = by_idx.get(key[0])
        if p is not None and key[1] < len(p.subpaths) and subpath_shape(p.subpaths[key[1]]) in ("diamond", "thin-diamond"):
            diamonds.add(key)
    unread: list[list[Glyph]] = []
    read_keys: set[PartKey] = set()
    for word, best in readings:
        if len(word) < _VOTE_MIN and page_rot is not None:
            # a short word is read in the page's direction - unless it reads
            # well as a number in its own direction and that direction is
            # not the page's turned upside down (6 / 9): R writes y labels
            # sideways and x labels upright on one plot
            own_rot, own_q, own_text, _ = best
            keep_own = (own_rot != page_rot and abs(own_rot - page_rot) != 180 and
                        own_q >= _READ_QUALITY and readable(own_text))
            if not keep_own:
                text, q, wb = read(word, page_rot)
                best = (page_rot, q, text, wb)
        elif page_rot is not None and abs(best[0] - page_rot) == 180:
            # a longer word that reads as a number the page's way up too,
            # nearly as well, is read so - not upside down: 2518106-005's
            # years, turned a quarter, read best the other way round as
            # "9661", "6661" (1996, 1999: 0.95 against 0.94)
            text, q, wb = read(word, page_rot)
            if q >= _READ_QUALITY and q >= best[1] - _PAGE_ROT_MARGIN and readable(text):
                best = (page_rot, q, text, wb)
        rot, q, text, wb = best
        if q >= _READ_QUALITY and readable(text) and not crowded(word):
            texts.append(text_item(word, rot, text, wb))
            read_keys.update(m for gl in word for m in gl["members"])
        else:
            # (a diamond in an unread word stays a marker, not text)
            word = [gl for gl in word if not set(gl["members"]) <= diamonds]
            unread.append(word)
        for gl in word:
            used.update(gl["members"])
    # words set on a slant, among the glyphs left unread (slanted.py)
    slanted_keys: set[PartKey] = set()
    if unread:
        # (diamonds are never letters: a run of them along a fitted curve
        # of slivers is no word - MollickMooresLawIEEE-009)
        for word, item in slanted_words([gl for gl in all_glyphs if not read_keys.intersection(gl["members"])
                                         and not set(gl["members"]) <= diamonds]):
            texts.append(item)
            slanted_keys.update(m for gl in word for m in gl["members"])
            used.update(m for gl in word for m in gl["members"])
    read_keys |= slanted_keys
    if read_parts is not None:              # (the parts of words read as text)
        read_parts.update(read_keys)
    for word in unread:
        word = [gl for gl in word if not set(gl["members"]) <= slanted_keys]
        if word and blobs is not None and not all(
                all(m in boxy for m in gl["members"]) for gl in word):
            blobs.extend(blob_items(word, dashes))
    return texts, used
