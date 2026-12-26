"""The characters glyph names stand for (the Adobe Glyph List, through
fontTools): loaded with the first name asked for, a tenth of the program's
start otherwise, for files whose fonts name no glyph.
"""

from __future__ import annotations

import functools


@functools.cache
def to_unicode(name: str) -> str:
    """The character or characters a glyph's name stands for, or ""."""
    from fontTools.agl import toUnicode
    return str(toUnicode(name))


@functools.cache
def in_glyph_list(name: str) -> bool:
    """Is it a name of the Adobe Glyph List?"""
    from fontTools.agl import AGL2UV
    return name in AGL2UV
