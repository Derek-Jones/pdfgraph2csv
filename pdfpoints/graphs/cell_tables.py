"""Tables ruled cell by cell: a word processor's table, each cell drawn
with borders of its own.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..geometry import distinct_places, exact_sum, median, path_bbox, vertices
from ..model import Box, LineWay, Path, Text

if TYPE_CHECKING:
    from ..page import Page

_JOIN_PT = 1.5         # the pieces of a rule, a cell each, within 1.5 pt of each other (ssrn-282172-029: 0.8)
_SAME_PT = 1.0         # rules of one table: their ends and sides within 1 pt
_LONG_PT = 60.0        # a table's rules across it 60 pt long or more (ssrn-282172-029: 397)
_ROWS_MIN = 3          # three rules across or more, so two rows (AnalAppTypeDomainProductivity-078: 6)
_THIN_ROW_EMS = 1.0    # a row lower than its table's words is a gap between rules (ssrn-282172-029's double rules)
_ROW_MAX_EMS = 8.0     # the middling row at most eight of the words' sizes high (3.3; a chart: 13)
_UP_FRAC = 0.7         # a column's rule runs over 0.7 of the table's height (AnalApp...-078: 0.89, under a title cell)
_CELLS_MIN = 6         # six cells or more
_HELD_FRAC = 0.6       # six tenths of them holding words (AnalApp...-078: 1.0; ssrn-282172-029: 0.98)
_CURVE_STEPS = 10      # a data line: ten slanted steps or more (WorkFragDevInteractiondata-015: 14 to 20 of its 21)


def _holds_curve(box: Box, paths: Sequence[Path]) -> bool:
    """Is a data line drawn in the box: a stroke of ten slanted steps or
    more, each going on to the right (WorkFragDevInteractiondata-015's
    three plots one under another, their frames, dotted lines and middle
    line taken for a table's rules, "before", "after" and the numbers
    between the frames for its words)?"""
    for p in paths:
        if not p.stroke or p.fill:
            continue
        for sp in p.subpaths:
            if len(sp.segs) < _CURVE_STEPS or sp.segs.has_curves():
                continue
            pts = vertices(sp)
            if all(b[0] >= a[0] for a, b in zip(pts, pts[1:])) and \
                    sum(b[0] > a[0] and b[1] != a[1] for a, b in zip(pts, pts[1:])) >= _CURVE_STEPS:  # whole numbers
                b = path_bbox(p)
                if box[0] < b[0] and b[2] < box[2] and box[1] < b[1] and b[3] < box[3]:
                    return True
    return False
_PALE = 0.95           # white or nearly is no bar
_BARS_MIN = 6          # bars across a table's columns: six or more (2609.12708v2-033: 24)
_OFF_RULE_PT = 3.0     # a side three points or more from every upright rule (a cell's shading ends at them)


def _holds_bars(box: Box, ups: Sequence[float], rows: Sequence[float], size: float, page: Page) -> bool:
    """Do coloured bars lie in the box, six or more, as high as its words
    or higher, each with a side away from every upright rule
    (2609.12708v2-033's stacked bars, their grid lines and axis lines taken
    for a table's rules and the shares printed on them for its words)?
    Not the shading behind the words of one row, its heading's (the user's
    embeddedsystems-study-181105_en-143, blue, 5 pt in from its rules)."""
    from ..parts import filled_rects
    n = 0
    at: set[int] = set()                   # (the rows they stand in)
    for r in filled_rects(page):
        b, rgb = r.box, r.path.fill_rgb
        if rgb is None or min(rgb) > _PALE or b[3] - b[1] < size or b[2] - b[0] < size or \
                not (box[0] - _SAME_PT <= b[0] and b[2] <= box[2] + _SAME_PT and box[1] <= b[1] and b[3] <= box[3]):
            continue
        if any(min(abs(x - u) for u in ups) >= _OFF_RULE_PT for x in (b[0], b[2])):
            n += 1
            at.add(sum(1 for y in rows if y <= (b[1] + b[3]) / 2))
    return n >= _BARS_MIN and len(at) > 1


def _rules(paths: Sequence[Path], page: Page) -> dict[LineWay, list[tuple[float, float, float]]]:
    """The page's level and upright rules, the pieces drawn a cell each
    joined: {"h" or "v": [(low end, high end, place)]}."""
    from ..axes import page_segments
    _, segs, _ = page_segments(paths, page=page)
    out: dict[LineWay, list[tuple[float, float, float]]] = {}
    for k in ("h", "v"):
        by_pos: dict[int, list[tuple[float, float, float]]] = {}
        for lo, hi, pos in segs[k]:
            by_pos.setdefault(round(pos), []).append((lo, hi, pos))
        rules = out.setdefault(k, [])
        for pieces in by_pos.values():
            pieces.sort()
            lo, hi, pos = pieces[0]
            for lo2, hi2, pos2 in pieces[1:]:
                if lo2 <= hi + _JOIN_PT:
                    hi = max(hi, hi2)
                else:
                    rules.append((lo, hi, pos))
                    lo, hi, pos = lo2, hi2, pos2
            rules.append((lo, hi, pos))
    return out


_OPEN_UPS_MIN = 3     # rules between columns of a table with none at its sides: three or more (2011.11942v1-014: 6)


def cell_tables(paths: Sequence[Path], texts: list[Text], *, page: Page) -> list[Box]:
    """The boxes of the page's tables ruled into cells: three rules or more
    of one extent one under another, closed at both ends by upright rules
    and parted by one or more between them (broken or not), six cells or more, six tenths
    of them holding words (ssrn-282172-029, AnalAppTypeDomain-
    Productivity-078: a column's two numbers beside two row lines passed
    for a scale).  The cells between a chart's grid lines hold none."""
    rules = _rules(paths, page)
    groups: list[tuple[float, float, list[float]]] = []
    for lo, hi, pos in rules["h"]:
        if hi - lo < _LONG_PT:
            continue
        for g in groups:
            if abs(g[0] - lo) <= _SAME_PT and abs(g[1] - hi) <= _SAME_PT:
                g[2].append(pos)
                break
        else:
            groups.append((lo, hi, [pos]))
    out: list[Box] = []
    for lo, hi, ps in groups:
        if len(ps) < _ROWS_MIN:
            continue
        y0, y1 = min(ps), max(ps)
        # (a column's rule in pieces, broken by headings across the table:
        # AnalAppTypeDomainProductivity-115, a heading over each of three
        # sections - the pieces at one place together)
        up: dict[int, list[tuple[float, float]]] = {}
        for a, b, p in rules["v"]:
            if lo - _SAME_PT <= p <= hi + _SAME_PT and min(b, y1) > max(a, y0):
                up.setdefault(round(p), []).append((min(b, y1) - max(a, y0), p))
        ups = distinct_places([v[0][1] for v in up.values() if exact_sum(ln for ln, _ in v) >= _UP_FRAC * (y1 - y0)], _JOIN_PT)
        if len(ups) >= _OPEN_UPS_MIN and ups[0] - lo > _JOIN_PT and hi - ups[-1] > _JOIN_PT:
            # (open at both sides, as LaTeX's "c|c|c" is: 2011.11942v1-014)
            ups = [lo, *ups, hi]
        if len(ups) < _ROWS_MIN or abs(ups[0] - lo) > _JOIN_PT or abs(ups[-1] - hi) > _JOIN_PT:
            continue
        inside = [t for t in texts if t.text.strip() and lo < t.center[0] < hi and y0 < t.center[1] < y1]
        if not inside:
            continue
        size = median(t.size for t in inside)
        rows = distinct_places(ps, _JOIN_PT)
        # (rows of a few lines of words each, no charts in frames, their
        # labels the words: ab-testing-p-hacking-029)
        if sorted(b - a for a, b in zip(rows, rows[1:]))[(len(rows) - 1) // 2] > _ROW_MAX_EMS * size:
            continue
        cells = held = 0
        for a, b in zip(rows, rows[1:]):
            if b - a < _THIN_ROW_EMS * size:
                continue
            for u, v in zip(ups, ups[1:]):
                cells += 1
                held += any(u < t.center[0] < v and a < t.center[1] < b for t in inside)
        if cells >= _CELLS_MIN and held >= _HELD_FRAC * cells and not _holds_curve((lo, y0, hi, y1), paths) and \
                not _holds_bars((lo, y0, hi, y1), ups, rows, size, page):
            out.append((lo, y0, hi, y1))
    return out
