"""Text items as the analysis asks of them: whether a text is a number,
and what counts as a word of running text.  (How glyph runs become words,
minus signs drawn as dashes, subscripts, repeated texts and dashed dates
are the normalisation stage's: normalise/.)
"""

from __future__ import annotations

import re

from ..geometry import median
from ..model import Text, text_of

# a word of running text: three letters or more (shorter ones - "of",
# "a", unit symbols, variable names - turn up in labels and legends too)
WORD_RE = re.compile(r"[^\W\d_]{3,}")


def is_number(t: Text) -> bool:
    """A numeric label (a date such as "May 2020" may also be a title or a
    legend label)."""
    return t["value"] is not None and not t.get("date")




_SPECK_FRAC = 0.4   # an outlined lone character under 0.4 of the outlined words' size is a speck (Fine_grainedDataSetAndAnalysi-033)


def outline_specks(texts: list[Text]) -> set[int]:
    """The ids of outlined lone characters under 0.4 of the median size of
    the page's outlined words (two characters or more): slivers of curves
    drawn as filled shapes, read as "1" - Fine_grainedDataSetAndAnalysi-
    033's middle panel, "1"s 0.04 to 1.9 pt high on its curves among
    labels 5.4 pt high, one taken for the x axis's label 1 next to its
    "0", the others for category names beside its ticks."""
    words = [t["size"] for t in texts if t.get("outlined") and t.get("size") and len(text_of(t).strip()) >= 2]
    if not words:
        return set()
    least = _SPECK_FRAC * median(words)
    return {id(t) for t in texts if t.get("outlined") and len(text_of(t).strip()) == 1 and (t.get("size") or 0.0) < least}
