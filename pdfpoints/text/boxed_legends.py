"""Legends in a white box whose entries are named by numbers: the numbers
are no axis labels, and the marks level with them no data."""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..geometry import bbox_of, mid_y, path_bbox
from ..model import Box, Path, Text, has_centre
from ..spatial import SortedIndex

if TYPE_CHECKING:
    from ..page import Page

# (all from pdf-stress seed 13, cbfaa62c9902: legend boxes 35 x 76 pt, "5" ... "1"
# in 8.4 pt type, their triangles 5.7 pt across and 13 pt before the names)
_NAMES_MIN = 3          # three names or more in the box (5)
_WHITE = 0.98           # the box filled with white (1.0)
_KEY_LEVEL_EMS = 0.5    # a key's middle within half a font size of its name's (0.1)
_KEY_TALL_EMS = 1.5     # a key 1.5 font sizes tall or less (0.7)
_KEY_ALIGN_PT = 0.3     # the keys' left sides within 0.3 pt of each other (0)
_BOX_EMS = 40.0         # the box 40 font sizes across or less (4)


def boxed_number_legends(texts: list[Text], paths: list[Path], *, page: Page) -> list[list[tuple[Text, Box]]]:
    """The boxed legends with numbers for names, each as its (name, box of
    its key): a white box with an outline whose texts are a column of three
    numbers or more - and at most a title - each with something drawn level
    with it, all one below another (pdf-stress seed 13, cbfaa62c9902:
    legends "5" ... "1" wider than half their plots, drawn over the right
    side where the y scale's own numbers stand: read as a scale 1 ... 5,
    and their keys as data)."""
    return page.index.get("boxed number legends", texts, lambda: _find(texts, paths))


def _find(texts: list[Text], paths: list[Path]) -> list[list[tuple[Text, Box]]]:
    numbers = [t for t in texts if t.value is not None and has_centre(t)]
    if len(numbers) < _NAMES_MIN:
        return []
    boxes = [path_bbox(p) for p in paths
             if p.fill and p.stroke and p.subpaths and p.fill_rgb is not None and min(p.fill_rgb) >= _WHITE]
    if not boxes:
        return []
    by_y = SortedIndex([t for t in texts if has_centre(t)], key=lambda t: t.center[1])
    out: list[list[tuple[Text, Box]]] = []
    drawn: SortedIndex[Box] | None = None
    for b in dict.fromkeys(boxes):
        inside = [t for t in by_y.between(b[1], b[3]) if b[0] < t.center[0] < b[2]]
        names = [t for t in inside if t.value is not None]
        if len(names) < _NAMES_MIN or len(inside) - len(names) > 1:
            continue
        size = max(t.size for t in names)
        if b[2] - b[0] > _BOX_EMS * size or len({round(t.center[1] / (0.5 * size)) for t in names}) < len(names):
            continue
        if drawn is None:
            drawn = SortedIndex([path_bbox(p) for p in paths if p.subpaths], key=mid_y)
        first = min(t.bbox[0] for t in names)
        sides: list[dict[int, Box]] = []
        for t in names:
            near = drawn.between(t.center[1] - _KEY_LEVEL_EMS * size, t.center[1] + _KEY_LEVEL_EMS * size)
            sides.append({round(k[0] / _KEY_ALIGN_PT): k for k in near
                          if b[0] < k[0] and k[2] <= first and k[3] - k[1] <= _KEY_TALL_EMS * size})
        for x in sides[0]:
            keys = [next((s[q] for q in (x, x - 1, x + 1) if q in s), None) for s in sides]
            if None not in keys:
                out.append([(t, k) for t, k in zip(names, keys) if k is not None])
                break
    return out


# (pdf-stress seed 13, 572eb6b5a02d: ggplot2's legend "3", "2", "1" in one row
# over four panels, its keys pluses of two strokes 0.77 pt long)
_ROW_KEY_GAP_EMS = 4.0  # a key ends within 4 font sizes before its name (2.4)
_ROW_PITCH_EMS = 10.0   # an entry begins within 10 font sizes of the one before (5.4)
_ROW_KEY_EMS = 3.0      # and is 3 font sizes across or less (0.5)
_ROW_KEY_SAME_EMS = 0.2  # keys of one size, as far before the names, within 0.2 of a font size (0.03)
_ROW_KEY_THIN = 0.3     # no stroke alone: its short side 0.3 of its long one or more (1.0)


def row_number_legends(texts: list[Text], paths: list[Path], *, page: Page) -> list[list[tuple[Text, Box]]]:
    """The rows of three numbers or more that are legends' names: each with
    a marker key just before it, the keys all of one size and as far before
    their names - no axis labels; as (name, box of its key)."""
    return page.index.get("row number legends", texts, lambda: _find_rows(texts, paths))


def _find_rows(texts: list[Text], paths: list[Path]) -> list[list[tuple[Text, Box]]]:
    rows: dict[int, list[Text]] = {}
    for t in texts:
        if t.value is not None and not t.rotated and has_centre(t):
            rows.setdefault(round(t.center[1] * 10), []).append(t)
    small: SortedIndex[Box] | None = None
    out: list[list[tuple[Text, Box]]] = []
    for row in rows.values():
        if len(row) < _NAMES_MIN:
            continue
        row.sort(key=lambda t: t.bbox[0])
        size = max(t.size for t in row)
        # (names all different, an entry not far from the next: no scales'
        # labels of a row of panels - 59c0dd7d8015, 19 font sizes)
        if len({t.value for t in row}) < len(row) or any(
                b.bbox[0] - a.bbox[0] > _ROW_PITCH_EMS * size for a, b in zip(row, row[1:])):
            continue
        if small is None:
            small = SortedIndex([path_bbox(p) for p in paths if p.subpaths and (p.fill or p.stroke)], key=mid_y)
        cy = row[0].center[1]
        near = [b for b in small.between(cy - _KEY_LEVEL_EMS * size, cy + _KEY_LEVEL_EMS * size)
                if max(b[2] - b[0], b[3] - b[1]) <= _ROW_KEY_EMS * size]
        keys: list[tuple[float, float, float]] = []
        boxes: list[Box] = []
        for t in row:
            x0 = t.bbox[0]
            own = [b for b in near if x0 - _ROW_KEY_GAP_EMS * size <= b[2] <= x0]
            if not own:
                break
            last = max(b[2] for b in own)
            own = [b for b in own if b[2] >= last - _ROW_KEY_EMS * size / 2 and b[2] > last - max(b[2] - b[0], b[3] - b[1]) - 0.5 * size]
            k = bbox_of([q for b in own for q in ((b[0], b[1]), (b[2], b[3]))])
            w, h = k[2] - k[0], k[3] - k[1]
            if not 0 < max(w, h) <= _ROW_KEY_EMS * size or min(w, h) < _ROW_KEY_THIN * max(w, h) or \
                    any(o is not t and o.bbox[2] > k[0] and o.bbox[0] < x0 for o in row):
                break
            keys.append((w, h, x0 - k[2]))
            boxes.append(k)
        else:
            if all(max(c) - min(c) <= _ROW_KEY_SAME_EMS * size for c in zip(*keys)):
                out.append(list(zip(row, boxes)))
    return out
