"""Ratios drawn as outlines, "1:7": digits either side of two dots."""

from __future__ import annotations

from ...geometry import union_box
from ...model import Text
from .common import READ_QUALITY
from .digits import text_item
from .records import Glyph, ReadWord

_RATIOS_MIN = 3          # n9qCEP9fd2QoJRYZr-010: three such labels on the page or more (14)
_DOT_FRAC = 0.35         # each dot under 0.35 of the digits' height (0.16)
_DOTS_LEVEL_FRAC = 0.05  # one over the other: their sides within 0.05 of it (0.0)


def _dots(word: list[Glyph]) -> tuple[Glyph, Glyph] | None:
    """The two dots of a colon in a word of level digits: alike, one over
    the other, between other glyphs."""
    tall = max(g["box"][3] - g["box"][1] for g in word)
    small = [g for g in word if max(g["box"][3] - g["box"][1], g["box"][2] - g["box"][0]) < _DOT_FRAC * tall]
    if len(small) != 2 or len(word) < len(small) + 2:
        return None
    low, high = sorted(small, key=lambda g: g["box"][1])
    a, b = low["box"], high["box"]
    if max(abs(a[0] - b[0]), abs(a[2] - b[2])) > _DOTS_LEVEL_FRAC * tall or b[1] <= a[3]:
        return None
    return low, high


def ratio_words(words: list[list[Glyph]], read: ReadWord) -> list[tuple[list[Glyph], Text]]:
    """The unread words that are ratios, three on the page or more: a
    number each side of a colon, read by its digits (n9qCEP9fd2QoJRYZr-
    010's "1:7", "1:3" ... "7:1", names of categories)."""
    out: list[tuple[list[Glyph], Text]] = []
    for word in words:
        if not word or (dots := _dots(word)) is None:
            continue
        at = dots[0]["box"]
        sides = [[g for g in word if g["box"][2] <= at[0]], [g for g in word if g["box"][0] >= at[2]]]
        if not all(sides) or len(sides[0]) + len(sides[1]) + 2 != len(word):
            continue
        got = [read(s, 0) for s in sides]
        if any(q < READ_QUALITY or not text.isdigit() for text, q, _b in got):
            continue
        out.append((word, text_item(word, 0, ":".join(text for text, _q, _b in got), union_box([g["box"] for g in word]))))
    return out if len(out) >= _RATIOS_MIN else []
