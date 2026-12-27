"""What the submodules of this package share.
"""

import re

READ_QUALITY = 0.75        # a word reads as a number at quality 0.75 or more
_RATIO_RE = re.compile(r"\d+:\d+")
_ISO_DATE = re.compile(r"(1[89]|2[01])\d\d-(0?[1-9]|1[0-2])(-(0?[1-9]|[12]\d|3[01]))?")
WORD_MAX = 12      # words longer than 12 glyphs are no tick labels
CAP_HEIGHT = 0.7  # digits are 0.7 of the font size tall


def readable(text: str) -> bool:
    """A word read from outlines worth keeping: a number, an angle (a
    number and a degree sign: polar labels, "45°"), or a date written
    year-month(-day) ("2014-10": electronics-11-03827-016's Excel month
    labels, slanted outlines), or a ratio ("1:7": ratios.py)."""
    from ...parse import parse_number
    return parse_number(text) is not None or (text.endswith("\u00b0") and parse_number(text[:-1]) is not None) or \
        _ISO_DATE.fullmatch(text) is not None or _RATIO_RE.fullmatch(text) is not None
