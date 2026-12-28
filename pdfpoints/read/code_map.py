"""A font's code to character map kept small.

A ToUnicode map may name all 65 536 codes of a two-byte font though the
page uses a few dozen (Acrobat's ClearScan fonts, BYTE-Printers-1993-11-018:
15 such fonts, 150 MB as pdfminer's dicts).
"""

from __future__ import annotations

import array
from collections.abc import Iterator, Mapping
from typing import Any

_CODES_MIN = 4096      # a map of more codes than this is packed (65 535; a dict takes 10 MB for them, this 130 KB)
_NONE = 0xFFFF         # no character (U+FFFF is none)


class CodeMap(Mapping[int, str]):
    """An unchanging map of codes to characters, two bytes a code; what is
    not one 16-bit character a dict beside them."""

    __slots__ = ("chars", "n", "rest")

    def __init__(self, codes: Mapping[int, str]) -> None:
        packed = {c: ord(u) for c, u in codes.items() if len(u) == 1 and ord(u) < _NONE and 0 <= c <= _NONE}
        self.chars = array.array("H", [_NONE]) * (max(packed, default=-1) + 1)
        for c, v in packed.items():
            self.chars[c] = v
        self.rest = {c: u for c, u in codes.items() if c not in packed}
        self.n = len(codes)

    def __getitem__(self, code: int) -> str:
        v = self.chars[code] if 0 <= code < len(self.chars) else _NONE
        return self.rest[code] if v == _NONE else chr(v)

    def __iter__(self) -> Iterator[int]:
        yield from (c for c, v in enumerate(self.chars) if v != _NONE)
        yield from self.rest

    def __len__(self) -> int:
        return self.n


def pack_codes(font: Any) -> None:
    """The ToUnicode map of a font just read packed, when it is large."""
    umap: Any = getattr(font, "unicode_map", None)
    codes = getattr(umap, "cid2unichr", None)
    if isinstance(codes, dict) and len(codes) > _CODES_MIN:
        umap.cid2unichr = CodeMap(codes)
