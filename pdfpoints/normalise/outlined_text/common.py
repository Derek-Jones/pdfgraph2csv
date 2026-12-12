"""What the submodules of this package share.
"""


_READ_QUALITY = 0.75        # a word reads as a number at quality 0.75 or more
_WORD_MAX = 12      # words longer than 12 glyphs are no tick labels
_CAP_HEIGHT = 0.7  # digits are 0.7 of the font size tall


def readable(text: str) -> bool:
    """A word read from outlines worth keeping: a number, or an angle (a
    number and a degree sign: polar labels, "45°")."""
    from ...parse import parse_number
    return parse_number(text) is not None or (text.endswith("\u00b0") and parse_number(text[:-1]) is not None)
