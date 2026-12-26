"""Words that are no tick labels: a legend's, each beside its key, and the
lines of running text."""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from ..geometry import (
    mid_x,
    mid_y,
    path_bbox,
    rect_of,
    subpath_bbox,
)
from ..model import (
    RGB,
    Box,
    Label,
    text_of,
)
from ..spatial import SortedIndex

if TYPE_CHECKING:
    from ..page import Page


_PROSE_WORDS = 6          # BayesianModelsCog_ReverseEngMind-114: a line of prose, six words or more (12)
_PROSE_GAP_EMS = 1.0      # its words within a font size of each other (0.3)
_PROSE_LETTERS = 2        # 2411.16433v1-066: a word of prose, two letters or more ("." pieces of outlined names are none)
_PROSE_LOWER = 0.5        # 2512.09742v1-059: half its words or more starting lower case (BayesianModelsCog-114: 0.75; 0 for its names)
_PROSE_OUTSIDE = 3        # BayesianModelsCog_ReverseEngMind-114: three of its words or more beyond the axis's ends (9)
_PROSE_CACHE: dict[tuple[int, int], dict[int, list[float]]] = {}


def in_prose(t: Label, lo: float, hi: float, prose: dict[int, list[float]]) -> bool:
    """Is word t, by an x axis running from lo to hi, a word of a line of
    prose (prose_lines) with three of its words or more beyond the axis's
    ends (within a font size)?"""
    run = prose.get(id(t))
    s = t.size
    return run is not None and sum(1 for c in run if not lo - s <= c <= hi + s) >= _PROSE_OUTSIDE


def prose_lines(page: Page) -> dict[int, list[float]]:
    """The page's upright words that stand in lines of prose - six words or
    more (of two letters or more, not outlined) on one baseline, each within a font size of the next - as {id of
    word: the middles of its line's words}; made once a page."""
    words = page.text_facts.nominal_labels
    key = (id(page), len(words))
    got = _PROSE_CACHE.get(key)
    if got is not None:
        return got
    rows: dict[tuple[int, int], list[Label]] = {}
    for t in words:
        # (words of two letters or more, read from text: glyph pieces of
        # outlined names, read as ".", make no prose - 2411.16433v1-066)
        if t.rotated or t.outlined or sum(ch.isalpha() for ch in text_of(t)) < _PROSE_LETTERS:
            continue
        rows.setdefault((round(t.bbox[1]), round(t.size)), []).append(t)
    out: dict[int, list[float]] = {}
    for row in rows.values():
        row.sort(key=lambda t: t.bbox[0])
        runs: list[list[Label]] = [[row[0]]]
        for t in row[1:]:
            last = runs[-1][-1]
            if t.bbox[0] - last.bbox[2] <= _PROSE_GAP_EMS * t.size:
                runs[-1].append(t)
            else:
                runs.append([t])
        for r in runs:
            # (prose is mostly lower case: a row of capitalized names over
            # two panels side by side is none - 2512.09742v1-059's "Obama
            # Trigger Trump Trigger ...", 0 of 10)
            lower = sum(1 for t in r if text_of(t).strip()[:1].islower())
            if len(r) >= _PROSE_WORDS and lower >= _PROSE_LOWER * len(r):
                mids = [mid_x(t.bbox) for t in r]
                for t in r:
                    out[id(t)] = mids
    _PROSE_CACHE.clear()        # (one page's at a time)
    _PROSE_CACHE[key] = out
    return out


_KEY_NAMES_MIN = 3        # 2612.26678v1-016: three names or more, each led by a marker (4)
_KEY_GAP_EMS = 1.5        # 2612.26678v1-016: the marker ending within 1.5 font sizes before the name (0.5)
_KEY_LEVEL_EMS = 0.5      # 2612.26678v1-016: its middle level with the name's within half a font size (0.1)
_KEY_SIZE_EMS = (0.3, 1.5)  # 2612.26678v1-016: a marker 0.3 to 1.5 font sizes across (0.8)
_KEY_FONT_MAX_PT = 20      # 2612.26678v1-016: markers sought for names up to 20 pt (7)
_KEYS_CACHE: dict[tuple[int, int, int], dict[int, list[tuple[float, float, float]]]] = {}


_KEY_ROUND = 0.2   # a marker's smaller side at least a fifth of its larger (a tick's: 0)


_SWATCH_GAP_EMS = 2.5       # pdf-stress seed 21, 8e1b5a2d3507: a swatch within 2.5 font sizes after its number (0.6)
_SWATCH_LONG_EMS = 6.0      # six sizes long or less (2.9)
_SWATCH_FILLS_MIN = 3       # in three fills or more (8)


_TILE_NEXT_FRAC = 0.2   # a tile: another as wide starts where it ends, within a fifth of its width (0.0)


def swatch_keyed(labels: list[Label], *, page: Page) -> bool:
    """Are numbers in a column a legend's: each with a filled box after it,
    level with it, all of one size at one distance, in three fills or more
    (gnuplot's keys, the names left of the swatches: pdf-stress seed 21's
    8e1b5a2d3507, 8 ... 1 read as the scale of the next panel)?"""
    if len(labels) < _KEY_NAMES_MIN:
        return False
    boxes = page.index.get("filled boxes by left side", page.drawn.paths, lambda: SortedIndex(
        [(r, p.fill_rgb) for p in page.drawn.paths if p.fill and p.fill_rgb is not None and len(p.subpaths) == 1 and
         (r := rect_of(p.subpaths[0])) is not None], key=lambda e: e[0][0]))
    # (nor the tiles of a heat map beside its scale: ESEUR-slowpages,
    # gopinath2014mutations-004)
    def tiled(b: Box) -> bool:
        return any(abs(o[0] - b[2]) <= _TILE_NEXT_FRAC * (b[2] - b[0]) and o[1] <= mid_y(b) <= o[3] and abs((o[2] - o[0]) - (b[2] - b[0])) <=
                   _TILE_NEXT_FRAC * (b[2] - b[0]) for o, _rgb in boxes.between(b[2] - (b[2] - b[0]) / 2, b[2] + (b[2] - b[0]) / 2))
    seen: list[dict[tuple[int, int, int], RGB]] = []
    for t in labels:
        size, x1, cy = t.size, t.bbox[2], mid_y(t.bbox)
        seen.append({(round((b[0] - x1) / _COLOUR_KEY_PT), round((b[2] - b[0]) / _COLOUR_KEY_PT), round((b[3] - b[1]) / _COLOUR_KEY_PT)): rgb
                     for b, rgb in boxes.between(x1, x1 + _SWATCH_GAP_EMS * size)
                     if b[1] <= cy <= b[3] and b[2] - b[0] <= _SWATCH_LONG_EMS * size and b[3] - b[1] <= _COLOUR_KEY_TALL_EMS * size and not tiled(b)})
    return any(all(d in s for s in seen[1:]) and len({s[d] for s in seen}) >= _SWATCH_FILLS_MIN for d in seen[0])


def marker_keyed(labels: list[Label], *, page: Page) -> bool:
    """Are names a legend's: three or more, each with a small closed shape
    (a marker, filled or outlined) ending just before it, level with it,
    nothing drawn just left of the marker?"""
    if len(labels) < _KEY_NAMES_MIN:
        return False
    drawn = page.drawn
    key = (id(page), id(drawn), len(drawn.paths))
    marks = _KEYS_CACHE.get(key)
    if marks is None:
        marks = {}
        for p in drawn.paths:
            for k, sp in enumerate(p.subpaths):
                # (no letter of a turned axis title drawn as outlines:
                # cellBiologyByTheNumbersJuly2015-255's "number of species")
                if len(sp.segs) < 2 or (p.idx, k) in page.text_facts.outlined_parts:
                    continue
                b = subpath_bbox(sp)
                # (nor a tick: Derex_Mesoudi_TICS_2020-003's right scale)
                if max(b[2] - b[0], b[3] - b[1]) <= _KEY_SIZE_EMS[1] * _KEY_FONT_MAX_PT and \
                        min(b[2] - b[0], b[3] - b[1]) >= _KEY_ROUND * max(b[2] - b[0], b[3] - b[1]):
                    marks.setdefault(round(mid_y(b)), []).append((b[2], max(b[2] - b[0], b[3] - b[1]), b[0]))
        _KEYS_CACHE.clear()          # (one page's at a time)
        _KEYS_CACHE[key] = marks
    for t in labels:
        size = t.size
        x0, cy = t.bbox[0], mid_y(t.bbox)
        reach = math.ceil(_KEY_LEVEL_EMS * size)
        near = [m for r in range(round(cy) - reach, round(cy) + reach + 1) for m in marks.get(r, ())]
        # (a marker alone: nothing drawn within a font size left of it - not
        # a table's cell beside the row's name, 3030207.3030221-007's)
        if not any(0 <= x0 - right <= _KEY_GAP_EMS * size and
                   _KEY_SIZE_EMS[0] * size <= across <= _KEY_SIZE_EMS[1] * size and
                   not any(0 <= left - o_right <= size for o_right, _a, _l in near)
                   for right, across, left in near):
            return False
    return True


_COLOUR_KEY_EMS = 2.5     # pdf-stress seed 20, b7ed8718767f: a key ending within 2.5 font sizes before its number (1.4)
_COLOUR_KEY_TALL_EMS = 2.0  # and two sizes tall or less (1.0)
_COLOUR_KEY_PT = 0.3      # all at one distance within 0.3 pt (0)
_COLOUR_KEY_GREY = 0.1    # in colours, no greys: channels over 0.1 apart


def colour_keyed(labels: list[Label], *, page: Page) -> bool:
    """Are numbers in a level row a legend's: three or more, each with an
    upright stroke or shape in a colour of its own just before it, all at
    one distance (pdf-stress seed 20's b7ed8718767f: error bar keys, "5"
    ... "2" over the panel read as its x scale)?"""
    if len(labels) < _KEY_NAMES_MIN:
        return False
    seen = _key_colours(labels, page=page)
    return any(all(d in s for s in seen[1:]) and len({s[d] for s in seen}) == len(seen) for d in seen[0])


_KEYED_NAMES_MIN = 2      # names keyed so: two or more, over half of the row (pdf-stress seed 21, 9bf9a4d1506e: 2 of 3)


def names_keyed(labels: list[Label], *, page: Page) -> bool:
    """Are the names of a level row a legend's, two of them or more and
    most of the row, not all, each with a shape in a colour of its own
    before it at one distance (pdf-stress seed 21's 9bf9a4d1506e: a legend over a plot,
    "Treatment arm gamma", "... delta" over its middle and right side)?"""
    seen = _key_colours(labels, page=page)
    for d in {d for s in seen for d in s}:
        with_key = [s[d] for s in seen if d in s]
        ys = [mid_y(t.bbox) for t, s in zip(labels, seen) if d in s]
        if max(ys) - min(ys) > max(t.size for t in labels):
            continue                # (a column of names over each other: 2408.10327v1-008)
        # (names all keyed may be the bars' own, a legend set under them)
        if _KEYED_NAMES_MIN <= len(with_key) < len(labels) < 2 * len(with_key) and len(set(with_key)) == len(with_key):
            return True
    return False


def _key_colours(labels: list[Label], *, page: Page) -> list[dict[int, RGB]]:
    """The coloured shapes just before each label: {distance: colour}."""
    boxes = page.index.get("coloured strokes and shapes", page.drawn.paths, lambda: SortedIndex(
        [(path_bbox(p), rgb) for p in page.drawn.paths
         if (rgb := p.stroke_rgb if p.stroke else p.fill_rgb) is not None and max(rgb) - min(rgb) > _COLOUR_KEY_GREY],
        key=lambda e: e[0][2]))
    seen: list[dict[int, RGB]] = []
    for t in labels:
        size, x0, cy = t.size, t.bbox[0], mid_y(t.bbox)
        seen.append({round((x0 - b[2]) / _COLOUR_KEY_PT): rgb for b, rgb in boxes.between(x0 - _COLOUR_KEY_EMS * size, x0)
                     if b[1] <= cy <= b[3] and size / 2 <= b[3] - b[1] <= _COLOUR_KEY_TALL_EMS * size})
    return seen
