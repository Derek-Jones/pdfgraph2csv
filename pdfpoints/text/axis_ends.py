"""Axis descriptions set at the axes' ends (Mathematica's habit, the
user's 2001.10488v4-210: "n" just past the x axis's right end, level with
it; "MS(4)" just over the y axis's top): the words of a graph's x
description beyond its x axis, and of its y description over its y axis.
They describe the axes: no series is named by them (charts.assemble.
_name_slope_lines), no panel (graphs.panel_names), and a graph
with one at its x axis's end takes no title from under its labels
(text.titles).
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence

from ..geometry import mid_x, mid_y
from ..model import Axis, Label, Text, text_of
from .items import PART_LETTER_RE, is_number

_PAST_EMS = 2.5          # 2001.10488v4-210: an x description starting within 2.5 of its size past the axis's end (0.8)
_LONG_EMS = 12.0         # a description over an axis up to 12 of its size long (2001.10488v4-210's fraction: 6; 2305.15675v1's running header 24)
_CAPTION_RE = re.compile(r"\s*(fig(ure)?|table|tab|chart|graph|listing)s?\b\.?\s*[A-Z]?\.?\d", re.IGNORECASE)
_LINE_WORDS_MAX = 5      # nor a piece of a longer line (2507.19457v2-030's titles, set over the y axis word by word: 12)
_LEVEL_EMS = 1.2         # level with the axis line within 1.2 of its size (0.1)
_OVER_EMS = 2.5          # a y description's foot within 2.5 of its size over the axis's top (1.0)
_ACROSS_EMS = 4.0        # its middle within 4 of its size of the axis line, across (0.0; the fraction E(...)/K: 1.5)
_STACK_EMS = 1.5         # its lines stacked within 1.5 of their size of each other (the fraction's K and E(...))
_SLACK_PT = 0.5          # starting from 0.5 pt short of the end
_COLUMN_EMS = 2.0        # ESEUR-intro: a line starting where another does, within 2 of its size above or below, is running text (1.2)
_COLUMN_PT = 1.0         # starting at one place within 1 pt


def end_texts(axis: Axis, texts: list[Text]) -> list[Text]:
    """The words of the description set at the end of `axis`, or []
    (line_end_texts)."""
    return line_end_texts(axis["orient"] == "x", axis["pos"], axis["hi"], texts)


def line_end_texts(level: bool, pos: float, hi: float, texts: list[Text]) -> list[Text]:
    """The words of the description set at the end `hi` of an axis line at
    `pos` (a level one, an x axis: past its right end, level with it; a y
    axis: over its top, about its line, with the lines stacked over them),
    or []."""
    out: list[Text] = []
    for t in texts:
        if t.rotated or not t.text.strip() or is_number(t):
            continue
        b, s = t.bbox, t.size
        if level:
            if -_SLACK_PT <= b[0] - hi <= _PAST_EMS * s and abs(mid_y(b) - pos) <= _LEVEL_EMS * s and \
                    not in_text_column(t, texts):
                out.append(t)
        elif -_SLACK_PT <= b[1] - hi <= _OVER_EMS * s and abs(mid_x(b) - pos) <= _ACROSS_EMS * s and \
                not PART_LETTER_RE.fullmatch(t.text.strip()) and not _CAPTION_RE.match(t.text) and b[2] - b[0] <= _LONG_EMS * s and \
                _line_words(t, texts) <= _LINE_WORDS_MAX:
            # (no panel's letter, "(G)" - 2304.10304v3-007 -, no caption of
            # the figure above - 2305.15675v1-015 -, no running header)
            out.append(t)
    if out and not level:
        # (lines stacked over the first: a fraction's numerator)
        top = max(t.bbox[3] for t in out)
        first = top
        for t in sorted(texts, key=lambda t: t.bbox[1]):
            b, s = t.bbox, t.size
            if t in out or t.rotated or not t.text.strip():
                continue
            # (or beside a word of the line just taken: "(-X" by "-X>K")
            if -s <= b[1] - top <= _STACK_EMS * s and b[1] >= first and abs(mid_x(b) - pos) <= _ACROSS_EMS * s:
                out.append(t)
                top = max(top, b[3])
    return out


_LEFT_CACHE_MAX = 8   # (indexes of texts kept at once)
_CHAIN_EMS = 1.5   # 2105.11679-003: pieces of one printed line within 1.5 of their size (a formula's pieces, 1.2)


def _line_words(t: Label, texts: Sequence[Label]) -> int:
    """The words of the printed line text t is a piece of: the pieces on
    its baseline (within half its size) chained to it by gaps of 1.5 of
    its size at most (2105.11679-003's "critical value", "γ", "=",
    "|ln(1-r)/lnµ|", "is compatible with a prob-": 10)."""
    idx = _index(texts)
    got = idx.words.get(id(t))
    if got is not None:
        return got
    s = t.size
    top = t.bbox[3]
    same = [o for k in range(math.floor(top - 0.5 * s), math.floor(top + 0.5 * s) + 1)
            for o in idx.by_top.get(k, ()) if abs(o.bbox[3] - top) <= 0.5 * s]
    lo, hi = t.bbox[0], t.bbox[2]
    line = {id(t)}
    grown = True
    while grown:
        grown = False
        for o in same:
            if id(o) not in line and -_CHAIN_EMS * s <= o.bbox[0] - hi <= _CHAIN_EMS * s or \
                    id(o) not in line and -_CHAIN_EMS * s <= lo - o.bbox[2] <= _CHAIN_EMS * s:
                line.add(id(o))
                lo, hi, grown = min(lo, o.bbox[0]), max(hi, o.bbox[2]), True
    n = sum(len(text_of(o).split()) for o in same if id(o) in line)
    idx.words[id(t)] = n
    idx.ends[id(t)] = hi
    return n


def in_text_column(t: Label, texts: Sequence[Label], min_words: int = 0, justified: bool = False) -> bool:
    """Does another line start where `t` does, just above or below it -
    `t` a line of running text beside the figure (ESEUR-intro's "If",
    "gone." past the end of its plots' x axes), not a description?
    `min_words`: both lines that many words or more (a legend's labels
    stand in a column too).  `justified`: the two lines ending level too."""
    b, s = t.bbox, t.size
    # (the lines starting where it does first, from an index of the
    # texts by their left ends: the words are counted for those alone -
    # counting every line's words for every label took minutes on
    # 2610.03095v1-019's page of heat-map cells)
    index = _index(texts).by_left
    k = round(b[0])
    aligned = [o for kk in (k - 1, k, k + 1) for o in index.get(kk, ())
               if o is not t and not o.rotated and abs(o.bbox[0] - b[0]) <= _COLUMN_PT and
               0 < abs(o.bbox[1] - b[1]) <= _COLUMN_EMS * s]
    if not aligned:
        return False
    if not min_words:
        return True
    if _line_words(t, texts) < min_words:
        return False
    idx = _index(texts)
    end = idx.ends[id(t)]
    return any(_line_words(o, texts) >= min_words and (not justified or abs(idx.ends[id(o)] - end) <= _COLUMN_PT)
               for o in aligned)


class _TextIndex:
    """The upright texts with words of one list: by their left ends and by
    their tops, rounded to points, and the words of each one's printed
    line once counted (_line_words)."""

    def __init__(self, texts: Sequence[Label]) -> None:
        self.by_left: dict[int, list[Label]] = {}
        self.by_top: dict[int, list[Label]] = {}
        self.words: dict[int, int] = {}
        self.ends: dict[int, float] = {}     # (each one's printed line's right end)
        for o in texts:
            if text_of(o).strip() and not o.rotated:
                self.by_left.setdefault(round(o.bbox[0]), []).append(o)
                self.by_top.setdefault(math.floor(o.bbox[3]), []).append(o)


_INDEX_CACHE: dict[tuple[int, int, int], _TextIndex] = {}


def _index(texts: Sequence[Label]) -> _TextIndex:
    """The index of a list of texts (made once a list; the last few kept)."""
    key = (id(texts), len(texts), id(texts[0]) if texts else 0)
    got = _INDEX_CACHE.get(key)
    if got is None:
        if len(_INDEX_CACHE) > _LEFT_CACHE_MAX:
            _INDEX_CACHE.clear()
        got = _INDEX_CACHE[key] = _TextIndex(texts)
    return got


def end_description(axis: Axis, texts: list[Text]) -> str:
    """The description at the end of `axis` as one string (end_texts), the
    lines from the top, each from the left; "" when there is none."""
    words = end_texts(axis, texts)
    words.sort(key=lambda t: (-round(t.bbox[1]), t.bbox[0]))
    return " ".join(text_of(t).strip() for t in words)
