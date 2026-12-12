"""The records passed between the steps of reading outlined text: contours
that may be parts of glyphs, glyphs, and the readings of words.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Callable, NamedTuple, TypedDict

from ...model import RGB, Box, PartKey, Point, Subpath, resolve_named_tuple

if TYPE_CHECKING:                       # (typing has it from Python 3.11)
    from typing_extensions import Required
else:
    try:
        from typing import Required
    except ImportError:
        try:
            from typing_extensions import Required
        except ImportError:
            pass



class Part(NamedTuple):
    """One filled contour that may be (part of) a glyph (glyphs.glyph_parts)."""
    path: int                 # the drawing step of its path
    sub: int                  # its subpath number in the path
    poly: Sequence[Point]     # its outline, curves flattened
    box: Box                  # the outline's box
    rgb: RGB | None           # its path's fill colour


resolve_named_tuple(Part, globals())


class Disc(NamedTuple):
    """A path of one round contour in a marker colour: a marker, or a round
    letter ('o', '.') beside other letters; flattened only when the page
    has glyphs at all (glyphs.glyph_parts)."""
    path: int
    sp: Subpath
    rgb: RGB | None


resolve_named_tuple(Disc, globals())


class Glyph(TypedDict):
    """An outer contour and the contours of its path inside it (the hole of
    '0'): one character (glyphs.group_glyphs)."""
    path: Required[int]                     # the drawing step of its path
    box: Required[Box]                      # the outer contour's box
    polys: Required[list[Sequence[Point]]]  # the outlines, outer first
    members: Required[list[PartKey]]        # the contours (repeats merged in too)
    rgb: Required[RGB | None]               # the fill colour


# a word read one way: (rotation, quality, text, box in the reading frame)
Best = tuple[int, float, str, Box]
# a word and its best reading
Reading = tuple[list[Glyph], Best]
# reads a word one way: (word, rotation) -> (text, quality, box)
ReadWord = Callable[[list[Glyph], int], tuple[str, float, Box]]
