"""Unreadable words as text items without text, usable as category labels
and legend labels.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from ...geometry import bbox_of, median, union_box
from ...model import Blob
from .common import _CAP_HEIGHT
from .records import Glyph

if TYPE_CHECKING:
    from .digits import Dash


_BLOB_MIN_PT = 1.5      # unread words of glyphs under 1.5 pt are no labels
_BLOB_LINE = 1.5        # an unread word spans at most 1.5 glyph heights
_BLOB_MAX = 60          # and 60 glyphs
_BLOB_GLYPH_FRAC = 0.5  # its glyph boxes: those half the median height or more
_BLOB_COLUMN = 0.6      # a word turned upright: glyph middles within 0.6 of the widest glyph across
_BLOB_ROW_GAP = 0.8     # merged lines: glyph middles in rows over 0.8 glyph heights apart,
_BLOB_ROW_ALIGN = 0.5   # starting within half a glyph height of each other (a column of names)


def blob_items(word: list[Glyph], dashes: Sequence[Dash] = ()) -> list[Blob]:
    """Unreadable words as text items without text, usable as category
    labels and legend labels.  Slanted (or merged) words are offered letter
    by letter (flag 'glyph')."""
    gb = [gl["box"] for gl in word]
    hmed = median(b[3] - b[1] for b in gb)
    if hmed < _BLOB_MIN_PT:
        return []
    idx = min(gl["path"] for gl in word)
    xs = [(b[0] + b[2]) / 2 for b in gb]
    ys = [(b[1] + b[3]) / 2 for b in gb]
    if max(ys) - min(ys) > _BLOB_LINE * hmed and len(word) <= _BLOB_MAX:
        # lines of words merged into one (a legend's column of names,
        # 1-s2.0-S2001037021003627-main page 4's "Magnetic", "Optical",
        # "Magneto-Optical", "Atomic"): a word for each line, when the
        # glyphs' middles fall into rows apart by over 0.8 glyph heights,
        # two glyphs or more each, starting level (left-aligned names) - a
        # slanted word's middles climb evenly
        order = sorted(range(len(word)), key=lambda k: ys[k])
        rows, cur = [], [order[0]]
        for a, b in zip(order, order[1:]):
            if ys[b] - ys[a] > _BLOB_ROW_GAP * hmed:
                rows.append(cur)
                cur = []
            cur.append(b)
        rows.append(cur)
        starts = [min(gb[k][0] for k in r) for r in rows]
        if len(rows) >= 2 and all(len(r) >= 2 for r in rows) and \
                all(max(ys[k] for k in r) - min(ys[k] for k in r) <= _BLOB_LINE * hmed for r in rows) and \
                max(starts) - min(starts) <= _BLOB_ROW_ALIGN * hmed:
            return [item for r in rows for item in blob_items([word[k] for k in r], dashes)]
    if max(ys) - min(ys) > _BLOB_LINE * hmed or len(word) > _BLOB_MAX:
        boxes = [b for b in gb if b[3] - b[1] >= _BLOB_GLYPH_FRAC * hmed]
        wmax = max(b[2] - b[0] for b in gb)
        if len(gb) >= 2 and max(xs) - min(xs) <= _BLOB_COLUMN * wmax < max(ys) - min(ys):
            # a word turned a quarter turn, its glyphs one above another:
            # with its thin glyphs drawn as dashes that continue its column
            # within a glyph of either end ("-I" at the end of "C,CV-I"):
            # without them the names' nearest glyphs stood at different
            # distances from the axis, and two of six names fell out of the
            # row (heuristics-improve-precision-erroneous-010)
            box = union_box(gb)
            mx = sum(xs) / len(xs)
            dboxes = [bbox_of(d) for d in dashes]
            grown = True
            while grown:
                grown = False
                for db in dboxes:
                    if db not in boxes and abs((db[0] + db[2]) / 2 - mx) <= wmax and db[2] - db[0] <= 1.5 * wmax and \
                            (box[3] < db[1] <= box[3] + wmax or box[1] - wmax <= db[3] < box[1]):
                        box = (min(box[0], db[0]), min(box[1], db[1]), max(box[2], db[2]), max(box[3], db[3]))
                        boxes.append(db)
                        grown = True
        return [{"value": None, "rotated": True, "angle": 0.0,
                 "p0": (b[0], b[1]), "p1": (b[2], b[1]),
                 "center": ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2),
                 "bbox": b, "centres": [((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)],
                 "size": hmed / _CAP_HEIGHT, "idx": idx, "glyph": True}
                for b in boxes]
    ub = union_box(gb)
    return [{"value": None, "rotated": True, "angle": 0.0,
             "p0": (ub[0], ub[1]), "p1": (ub[2], ub[1]),
             "center": (sum((b[0] + b[2]) / 2 for b in gb) / len(gb),
                        sum((b[1] + b[3]) / 2 for b in gb) / len(gb)),
             "bbox": union_box(gb),
             "centres": [((b[0] + b[2]) / 2, (b[1] + b[3]) / 2) for b in gb],
             "size": hmed / _CAP_HEIGHT, "idx": idx}]
