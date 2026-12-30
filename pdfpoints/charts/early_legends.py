"""The words of the page's legends, found before its axes and titles are, so
that none of them is taken for a category's name, a title or an axis's
description.  The finder is that of charts.legend_blocks, with no graph known
yet; only legends that are sure are kept, a word's place being taken from it
for good."""

from __future__ import annotations

import sys
from collections.abc import Set as AbstractSet
from typing import TYPE_CHECKING

from ..geometry import mid_x, mid_y, path_bbox
from ..marks.symbols import find_symbols, merge_fill_outline
from ..model import Box, Path, Symbol, Text
from ..parse import parse_number
from ..parts import parts_of
from ..spatial import SortedIndex
from .legend_blocks import LEVEL_EMS, PLACE_PT, REACH_EMS, Block, Entry, find_blocks

if TYPE_CHECKING:
    from ..model import PartKey
    from ..page import Page

_CELL_PT = 8.0          # shapes filed in cells of 8 pt (speed only)
_KEY_LONG_PT = 45.0     # a symbol or line sample 45 pt long or less before its name (418878main_FSWC_Final_Report-031: 28)
_NAME_MAX = 60          # a name: 60 characters or fewer, as in legend_blocks
_SHAPES_MAX = 20000     # a page with more shapes than this just before its texts is left to the later steps (ESEUR-030: speed only)
_TOUCH_PT = 0.6         # cells side by side: within 0.6 pt (3030207.3030221-007)
_REST_EMS = 0.5         # the next word of a name within half its size
_ROW_MIN = 3            # a row of three entries or more, or of two lines or patches (2607.05188v1-008: two titles, a point before each)


def _before_names(paths: list[Path], texts: list[Text]) -> list[Path]:
    """The small shapes just before a short text, level with it."""
    cells: set[tuple[int, int]] = set()
    for t in texts:
        if t.rotated or not 0 < len(t.text.strip()) <= _NAME_MAX or t.size <= 0:
            continue
        x0, _, _, _ = t.bbox
        y, z = mid_y(t.bbox), t.size
        for gx in range(int((x0 - REACH_EMS * z - _KEY_LONG_PT) // _CELL_PT), int((x0 + z) // _CELL_PT) + 1):
            for gy in range(int((y - LEVEL_EMS * z) // _CELL_PT), int((y + LEVEL_EMS * z) // _CELL_PT) + 1):
                cells.add((gx, gy))
    out: list[Path] = []
    for p in paths:
        b = path_bbox(p)
        if b[2] - b[0] <= _KEY_LONG_PT and b[3] - b[1] <= _KEY_LONG_PT and (int(mid_x(b) // _CELL_PT), int(mid_y(b) // _CELL_PT)) in cells:
            out.append(p)
    return out


def _cells(r: Block, rects: SortedIndex[Box]) -> bool:
    """Are the patches of r cells of a table or heat map, each touching
    another as high at its left (3030207.3030221-007: the last cells of one
    table before the names of the next one's rows)?"""
    boxes: list[Box] = [e.key.box for e in r if e.key.patch is not None]
    return any(any(abs(o[2] - b[0]) <= _TOUCH_PT and abs(o[1] - b[1]) <= _TOUCH_PT and abs(o[3] - b[3]) <= _TOUCH_PT
                   for o in rects.between(b[0] - _TOUCH_PT, b[0] + _TOUCH_PT)) for b in boxes)


def _sure(r: Block) -> bool:
    """Is it a legend, whatever the graphs of the page turn out to be?  Its
    names follow their symbols (a name before a bar or the cell of a table is
    a category's: 3030207.3030221-007, rationality-handbook-244), are words,
    no numbers (ICSE24_Extrapolation-007's scale beside its boxes), and two
    entries alone are alike in kind and in a column, or samples or patches."""
    def kind(e: Entry) -> str:
        return "patch" if e.key.patch is not None else "line" if e.key.bare() else "mark"
    if any(e.key.box[2] > e.text.bbox[0] + e.text.size / 2 or parse_number(e.name) is not None or not any(c.isalpha() for c in e.name) for e in r):
        return False
    level = abs(mid_y(r[0].key.box) - mid_y(r[-1].key.box)) <= PLACE_PT
    kinds = {kind(e) for e in r}
    return len(r) >= _ROW_MIN or len(kinds) == 1 and (not level or kinds != {"mark"})


def _names(r: Block, level: SortedIndex[Text]) -> set[int]:
    """The ids of all the texts of a legend's names: the first of each, and
    those that go on with it on its line."""
    out: set[int] = set()
    for e in r:
        t: Text | None = e.text
        while t is not None:
            out.add(id(t))
            end, z, y = t.bbox[2], t.size, mid_y(t.bbox)
            t = next((u for u in level.between(y - z / 2, y + z / 2) if id(u) not in out and u.text.strip() and
                      u.text.strip() in e.name and -_REST_EMS * z / 2 <= u.bbox[0] - end <= _REST_EMS * z), None)
    return out


def legend_words(paths: list[Path], glyphs: list[Symbol], texts: list[Text], text_parts: AbstractSet[PartKey], *, page: Page) -> set[tuple[str, Box]]:
    """The texts that are names in the page's sure legends, each as its words
    and box (page.TextFacts.legend_words)."""
    small = _before_names(paths, texts)
    if not small or len(small) > _SHAPES_MAX:
        return set()
    symbols = merge_fill_outline(find_symbols(small, glyphs, text_parts))
    parts = parts_of(page)
    found = [r for r in find_blocks(symbols, texts, small, [], parts.rects, [f.box for f in parts.frames]) if _sure(r)]
    if found:
        rects = SortedIndex([q.box for q in parts.rects], key=lambda b: b[2])
        found = [r for r in found if not _cells(r, rects)]
    level = SortedIndex([t for t in texts if not t.rotated], key=lambda t: mid_y(t.bbox))
    if page.debug:
        for r in found:
            print(f"[debug] page {page.number} legend before the axes: {[e.name for e in r]}", file=sys.stderr)
    ids: set[int] = set().union(*(_names(r, level) for r in found))
    return {(t.text, t.bbox) for t in texts if id(t) in ids}
