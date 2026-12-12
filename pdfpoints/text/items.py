"""Text items as the analysis asks of them: whether a text is a number,
and what counts as a word of running text.  (How glyph runs become words,
minus signs drawn as dashes, subscripts, repeated texts and dashed dates
are the normalisation stage's: normalise/.)
"""

from __future__ import annotations

import re

from ..model import Text

# a word of running text: three letters or more (shorter ones - "of",
# "a", unit symbols, variable names - turn up in labels and legends too)
WORD_RE = re.compile(r"[^\W\d_]{3,}")


def is_number(t: Text) -> bool:
    """A numeric label (a date such as "May 2020" may also be a title or a
    legend label)."""
    return t["value"] is not None and not t.get("date")


