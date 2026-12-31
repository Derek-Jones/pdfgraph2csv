"""Text items as the analysis asks of them: whether a text is a number,
and what counts as a word of running text.  (How glyph runs become words,
minus signs drawn as dashes, subscripts, repeated texts and dashed dates
are the normalisation stage's: normalise/.)
"""

from __future__ import annotations

import re

from ..geometry import median
from ..model import Text

# a word of running text: three letters or more (shorter ones - "of",
# "a", unit symbols, variable names - turn up in labels and legends too)
WORD_RE = re.compile(r"[^\W\d_]{3,}")
PART_LETTER_RE = re.compile(r"\(?[A-Za-z][.)]$")   # a panel's letter: "A.", "b)", "(G)"


def is_number(t: Text) -> bool:
    """A numeric label (a date such as "May 2020" may also be a title or a
    legend label)."""
    return t.value is not None and not t.date




# a point's own values, printed beside it or at an arrow to it: "(31, 90%)",
# "(2.9×10^6, 100%)" (Liao_Large-scale_Empirical_Study-009); no name
_POINT_NOTE_RE = re.compile(r"\([^\s,;()]*\d[^\s,;()]*,\s*[+\-\u2212]?\d+(?:\.\d+)?\s*%\)")


def is_point_note(t: Text) -> bool:
    """Do t's words give the two values of a point, the second a percentage?"""
    return _POINT_NOTE_RE.fullmatch(t.text.strip()) is not None


_SPECK_FRAC = 0.4   # an outlined lone character under 0.4 of the outlined words' size is a speck (Fine_grainedDataSetAndAnalysi-033)


def outline_specks(texts: list[Text]) -> set[int]:
    """The ids of outlined lone characters under 0.4 of the median size of
    the page's outlined words (two characters or more): slivers of curves
    drawn as filled shapes, read as "1" - Fine_grainedDataSetAndAnalysi-
    033's middle panel, "1"s 0.04 to 1.9 pt high on its curves among
    labels 5.4 pt high, one taken for the x axis's label 1 next to its
    "0", the others for category names beside its ticks."""
    words = [t.size for t in texts if t.outlined and len(t.text.strip()) >= 2]
    if not words:
        return set()
    least = _SPECK_FRAC * median(words)
    return {id(t) for t in texts if t.outlined and len(t.text.strip()) == 1 and t.size < least}
