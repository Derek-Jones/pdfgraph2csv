"""Facet grids (ggplot2's facet_grid): panels in rows and columns, a strip
naming each column along the top and a strip naming each row down the
right side, the x axis drawn under the bottom row only and the y axis left
of the first column only (Strategies of Deception UnderLies-016: four
grids of bar charts, columns all ... some, rows cooperative / unstrategic /
strategic).  Every cell is a graph read against its column's x axis and
its row's y axis; the cells of one grid are reported as one graph whose
category values carry the strips' names ("win,all,cooperative").
"""

from __future__ import annotations

import bisect
import re
from typing import TYPE_CHECKING, TypedDict

from ..geometry import as_box, height, mid_x, mid_y, union_box, width
from ..model import (
    Axis,
    Box,
    GraphGeometry,
    GraphText,
    LabelPairs,
    Line,
    NameLabel,
    NominalMap,
    Text,
    axis_copy,
    is_nominal,
    new_axis,
    text_of,
)
from ..panel_grid import borrowed
from ..parse import parse_number
from ..parts import parts_of
from .lookup import order_graphs

if TYPE_CHECKING:
    from ..page import Page
    from . import GraphSearch


_STRIP_THIN = 0.4      # a strip is at most 0.4 as thick as it is long (more-is-easier-testing-role-of-fluency-024: two-line strips over narrow panels, 0.36)
_STRIP_SAME_PT = 0.5   # the strips of a row (or column) line up within 0.5 pt
_STRIPS_MIN = 2        # a grid has two column strips or more
_PLACED_THIN_PT = 50.0  # (50 pt or less across: no.ntnu_inspera_146721987_149459097-060's panels, 95 pt, hold words; phd-thesis-055's strips 41 pt)
_PLACED_STRIPS = 3     # strips known by their places: three or more in a line (phd-thesis-055: 4 columns, 11 rows)
_COLUMN_GAP = 2.0      # the columns of a grid within 2 strip thicknesses of each other
_TITLE_REACH = 3.0     # its title within 3 strip thicknesses above the strips
_PANEL_LETTER = re.compile(r"^\(?[A-Za-z0-9]\)?$")


def facet_graphs(s: GraphSearch) -> None:
    """Facet grids (find_facet_grids): a graph for every cell, each tagged
    with its grid and the names of its column and row."""
    s.graphs = add_facet_graphs(s.graphs, s.axes, s.texts, page=s.page)


def _inside(t: Text, b: Box) -> bool:
    x0, y0, x1, y1 = t.bbox
    cx, cy = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    return b[0] <= cx <= b[2] and b[1] <= cy <= b[3]


# (the words of the last text list, by the x of their centres: ESEUR page
# 30's thousands of boxes each looked through every word, 11 s)
class _WordIndex:
    """A list of texts, the x of their centres in order and their places
    in the list."""
    __slots__ = ("order", "texts", "xs")

    def __init__(self, texts: list[Text]) -> None:
        self.texts = texts
        mid = [0.5 * (t.bbox[0] + t.bbox[2]) for t in texts]
        self.order = sorted(range(len(texts)), key=mid.__getitem__)
        self.xs = [mid[k] for k in self.order]


_LAST_WORDS: list[_WordIndex] = []      # (one at most)


def _words_near(b: Box, texts: list[Text]) -> list[Text]:
    """The words of `texts` whose centres lie within b's x span (in the
    order of texts)."""
    if not _LAST_WORDS or _LAST_WORDS[0].texts is not texts or len(_LAST_WORDS[0].order) != len(texts):
        _LAST_WORDS[:] = [_WordIndex(texts)]
    xs, order = _LAST_WORDS[0].xs, _LAST_WORDS[0].order
    ks = sorted(order[bisect.bisect_left(xs, b[0]):bisect.bisect_right(xs, b[2])])
    return [texts[k] for k in ks]


_STACKED: dict[Box, str] = {}   # (merged stacked strips' names, the current page's: _stack_strips)
_STACK_PT = 1.0                  # 460-171: strips stacked, sides and meeting edges within 1 pt (0.0)


def _stack_strips(flat: list[Box], texts: list[Text]) -> list[Box]:
    """Strips stacked one on another over the same columns (sides level,
    each foot on the next one's top, within 1 pt) are one strip of several
    levels, named by its strips' names from the top, joined by commas
    (460-171's R lattice: "vitamin A sufficient", "female", "short for
    age" over each panel - the x of four dimensions with the axis)."""
    _STACKED.clear()
    out: list[Box] = []
    used: set[Box] = set()
    for b in sorted(flat, key=lambda b: b[1]):
        if b in used:
            continue
        stack = [b]
        while True:
            top = stack[-1]
            nxt = next((q for q in flat if q not in used and q not in stack and abs(q[0] - top[0]) <= _STACK_PT and
                        abs(q[2] - top[2]) <= _STACK_PT and abs(q[1] - top[3]) <= _STACK_PT), None)
            if nxt is None:
                break
            stack.append(nxt)
        used.update(stack)
        if len(stack) == 1:
            out.append(b)
            continue
        box = (min(q[0] for q in stack), stack[0][1], max(q[2] for q in stack), stack[-1][3])
        _STACKED[box] = ",".join(_strip_name(q, texts) for q in reversed(stack))
        out.append(box)
    return out


def _strip_name(b: Box, texts: list[Text]) -> str:
    """The words in strip `b`, in reading order (down a turned strip)."""
    if b in _STACKED:
        return _STACKED[b]
    words = [t for t in _words_near(b, texts) if t.text.strip() and _inside(t, b)]
    if height(b) > width(b):
        # (lines turned a quarter: read down (-90), the first line is the
        # rightmost, each from the top; read up, the leftmost, each from
        # the foot - 2309.13638-027's "Counting" right of "characters")
        down = sum(1 for t in words if t.angle < 0) > len(words) / 2
        cols: list[list[Text]] = []
        for t in sorted(words, key=lambda t: -mid_x(t.bbox) if down else mid_x(t.bbox)):
            if cols and abs(mid_x(cols[-1][0].bbox) - mid_x(t.bbox)) <= _LINE_SAME * width(t.bbox):
                cols[-1].append(t)
            else:
                cols.append([t])
        words = [t for col in cols for t in sorted(col, key=lambda t: -t.bbox[3] if down else t.bbox[1])]
    else:
        # line by line from the top, each line from the left (2309.13638-
        # 013's strips of two lines, "Pig Latin" over "encoding")
        lines: list[list[Text]] = []
        for t in sorted(words, key=lambda t: -mid_y(t.bbox)):
            if lines and abs(mid_y(lines[-1][0].bbox) - mid_y(t.bbox)) <= _LINE_SAME * height(t.bbox):
                lines[-1].append(t)
            else:
                lines.append([t])
        words = [t for ln in lines for t in sorted(ln, key=lambda t: t.bbox[0])]
    return " ".join(text_of(t).strip() for t in words)


_LINE_SAME = 0.5  # words of one line of a strip: middles level within half their height (2309.13638-013)


def _lines_of(blocks: list[Box], k: int) -> list[list[tuple]]:
    """Blocks grouped by their extent across direction k (0: the same
    x0, x1 - a column of row strips; 1: the same y0, y1 - a row of column
    strips), each group sorted along the other direction."""
    groups: list[list[Box]] = []
    for b in sorted(blocks, key=lambda b: (b[k], b[k + 2])):
        for gr in groups:
            if abs(gr[0][k] - b[k]) <= _STRIP_SAME_PT and abs(gr[0][k + 2] - b[k + 2]) <= _STRIP_SAME_PT:
                gr.append(b)
                break
        else:
            groups.append([b])
    j = 1 - k
    return [sorted(gr, key=lambda b: b[j]) for gr in groups]


class FacetGrid(TypedDict):
    """A facet grid's strips (find_facet_grids): column strips with their
    names, row strips with theirs (a one-row grid's row has no strip and
    no name), and the grid's title."""
    cols: list[tuple[Box, str | None]]
    rows: list[tuple[Box, str | None]]
    title: str
    groups: list[str]   # each column's group, named over its strip ([]: none - _grouped_columns)


def find_facet_grids(texts: list[Text], *, page: Page) -> list[FacetGrid]:
    """Facet grids from the page's light blocks holding words: a row of two
    or more column strips (level, thin, one above each panel, each within
    two strip thicknesses of the next) and a run of row strips (likewise)
    (upright, thin) whose top meets the column strips'
    bottom and whose left side meets the last column strip's right end
    (within half a strip's thickness, at least 1 pt).  Returns
    [{"cols": [(box, name)], "rows": [(box, name)], "title": str}]."""
    blocks = [b for bs in parts_of(page).light_rects.values() for b in bs]
    blocks = list(dict.fromkeys(blocks))
    flat = _stack_strips([b for b in blocks if 0 < height(b) <= _STRIP_THIN * (width(b)) and _strip_name(b, texts)], texts)
    tall = [b for b in blocks if 0 < width(b) <= _STRIP_THIN * (height(b)) and _strip_name(b, texts)]
    # (narrow panels' strips, two lines of words over each, are not thin:
    # a row of them standing on frames of their width counts - s10664-022-
    # 10192-9-032's twelve strips "Changing scope", "Clarification", "Other")
    frames = [as_box(r["box"]) for r in parts_of(page).frames]
    on_frames = [b for b in blocks if b not in flat and _strip_name(b, texts) and width(b) > height(b) and
                 any(0 <= b[1] - f[3] <= _ABOVE_PT and abs(f[0] - b[0]) <= 1.0 and abs(f[2] - b[2]) <= 1.0
                     for f in frames)]
    flat += [b for b in on_frames if sum(1 for q in on_frames if abs(q[1] - b[1]) <= _STRIP_SAME_PT and
                                         abs(q[3] - b[3]) <= _STRIP_SAME_PT) >= _STRIPS_MIN]
    # (strips are known by their places too: phd-thesis-055's column strips
    # stand tall, their names turned, and its row strips lie wide - named
    # blocks level side by side are column strips, blocks one above another
    # in one column row strips, whatever their shape)
    # (only for grids with row strips: the one-row search below keeps to
    # thin strips)
    named = [b for b in blocks if min(width(b), height(b)) <= _PLACED_THIN_PT and _strip_name(b, texts)]
    flat_by_place = flat + [b for b in named if b not in flat and sum(
        1 for q in named if abs(q[1] - b[1]) <= _STRIP_SAME_PT and abs(q[3] - b[3]) <= _STRIP_SAME_PT) >= _PLACED_STRIPS]
    # (row strips of any size, so placed: phd-thesis-053's three row strips
    # wider and taller than 50 pt, a long class name on each, their grid
    # known by the column strips their top meets)
    wide_named = [b for b in blocks if _strip_name(b, texts)]
    tall += [b for b in wide_named if b not in tall and sum(
        1 for q in wide_named if abs(q[0] - b[0]) <= _STRIP_SAME_PT and abs(q[2] - b[2]) <= _STRIP_SAME_PT) >= _PLACED_STRIPS]
    if len(flat_by_place) < _STRIPS_MIN:
        return []
    grids: list[FacetGrid] = []
    for line in _lines_of(flat_by_place, 1):
        thick = min(min(height(b), width(b)) for b in line)
        tol = max(1.0, 0.5 * thick)
        for column in _lines_of(tall, 0):
            # (the rows: the run of strips down from the one meeting the
            # column strips, each within two strip thicknesses of the next -
            # grids one above another share one column of strips)
            column = sorted(column, key=lambda b: -b[3])
            top = next((i for i, b in enumerate(column) if abs(b[3] - line[0][1]) <= tol), None)
            if top is None:
                continue
            j = top
            while j + 1 < len(column) and column[j][1] - column[j + 1][3] <= _COLUMN_GAP * thick:
                j += 1
            rows = column[top:j + 1]
            # (a block just under a column strip and as wide is its panel,
            # a note in it, no row strip: pdf-stress seed 21's 4d8767b227a3,
            # "peak load" in each of twelve grey panels)
            if any(abs(b[0] - rows[0][0]) <= _STRIP_SAME_PT and abs(b[2] - rows[0][2]) <= _STRIP_SAME_PT for b in line):
                continue
            # (the columns: the run of strips ending at the row strips, each
            # within two strip thicknesses of the next - grids side by side
            # share one line of strips)
            end = next((i for i, b in enumerate(line) if abs(rows[0][0] - b[2]) <= tol), None)
            if end is None:
                continue
            i = end
            while i > 0 and line[i][0] - line[i - 1][2] <= _COLUMN_GAP * thick:
                i -= 1
            cols = line[i:end + 1]
            if len(cols) < _STRIPS_MIN:
                continue
            grids.append({"cols": [(b, _strip_name(b, texts)) for b in cols],
                          "rows": [(b, _strip_name(b, texts)) for b in rows],
                          "title": _grid_title(cols, rows, texts), "groups": []})
    # a row of column strips with no row strips (one row of panels, as
    # facet_wrap or a one-row facet_grid draws it: s10664-022-10192-9-024's
    # seven projects AS ... XD): a grid of one row, its height found from
    # the axes (add_facet_graphs)
    used = {b for g in grids for b, _ in g["cols"]}
    # (a strip of a short name is not thin, but level with thin ones, of
    # their height, it is one of their row: s10664-022-10192-9-024's "UG")
    level = flat + [b for b in blocks if b not in flat and _strip_name(b, texts) and
                    any(abs(b[1] - f[1]) <= _STRIP_SAME_PT and abs(b[3] - f[3]) <= _STRIP_SAME_PT for f in flat)]

    lone: list[Box] = []                     # strips alone in their line
    for line in _lines_of(level, 1):
        thick = height(line[0])
        run: list[Box] = []
        for b in line + [None]:              # (None closes the last run)
            if b is not None and b not in used and (not run or b[0] - run[-1][2] <= _COLUMN_GAP * thick):
                run.append(b)
                continue
            if len(run) >= _STRIPS_MIN:
                # (no title of its own: the words above may be the page's
                # running head)
                cols, groups = _grouped_columns(run, texts)
                grids.append({"cols": cols, "rows": [], "title": "", "groups": groups})
            elif run:
                lone.append(run[0])
            run = [b] if b is not None and b not in used else []
    # a lone strip under a column strip of such a row, of its width: the
    # last row of a facet_wrap whose panels did not fill it (s10664-022-
    # 10192-9-033: XD alone under AS, ME and TI)
    wrap = [b for g in grids if not g["rows"] for b, _ in g["cols"]]
    for b in lone:
        if any(f[1] > b[3] and abs(f[0] - b[0]) <= _STRIP_SAME_PT and abs(f[2] - b[2]) <= _STRIP_SAME_PT
               for f in wrap):
            grids.append({"cols": [(b, _strip_name(b, texts))], "rows": [], "title": "", "groups": []})
    return grids


_GROUP_REACH = 1.5   # a group's name: within 1.5 strip thicknesses over the strips (s10664-022-10192-9-032)


def _grouped_columns(run: list[Box], texts: list[Text]) -> tuple[list[tuple[Box, str | None]], list[str]]:
    """A row of column strips and their names, and each strip's group
    ([] if none): where words stand just over the strips (within 1.5 strip
    thicknesses), each starting over a strip, the strips are in groups:
    each word names its strip's group, that strip and the ones after it
    up to the next such word (s10664-022-10192-9-032's four projects DM,
    MU, TI, XD over three panels each; the user asked for the panels to
    be one graph with the group names, each in its own column: rows.py's
    x_top_group)."""
    top, thick = max(b[3] for b in run), height(run[0])
    heads = [t for t in texts if t.text.strip() and not t.rotated and
             top - 0.5 <= t.bbox[1] <= top + _GROUP_REACH * thick and
             any(b[0] - 0.5 <= t.bbox[0] <= b[2] for b in run)]
    names = [_strip_name(b, texts) for b in run]
    starts: dict[int, list[Text]] = {}
    for t in heads:
        i = next(i for i, b in enumerate(run) if b[0] - 0.5 <= t.bbox[0] <= b[2])
        starts.setdefault(i, []).append(t)
    # (numbers over every strip are the tick labels of the panels above:
    # stress-ggplot-free-tight-rows, facet_wrap(scales = "free") at 3 pt)
    if heads and all(parse_number(t.text) is not None for t in heads):
        starts = {}
    cols: list[tuple[Box, str | None]] = list(zip(run, names))
    if len(starts) < _STRIPS_MIN or 0 not in starts:
        return cols, []
    groups: list[str] = []
    group = ""
    for i in range(len(run)):
        if i in starts:
            group = " ".join(t.text.strip() for t in sorted(starts[i], key=lambda t: t.bbox[0]))
        groups.append(group)
    return cols, groups


_SIDE_STRIPS_MIN = 2     # a column of row strips beside one column of panels: 2 strips or more
_SIDE_GAP_PT = 2.0       # the strips (and panels) of the column within 2 pt of each other
_SIDE_MEET_PT = 1.0      # each panel's frame level with its strip and ending on it, within 1 pt
_SIDE_LIGHT = (0.6, 0.95)  # strips filled light grey (outlined or not)
_SIDE_THIN_FRAC = 0.6    # a side strip under 0.6 of its panel's width (phd-thesis-048: 0.42; 16016-065: Stata panels side by side, 1.0)


_ABOVE_PT = 3.0   # a column strip over a panel: its foot within 3 pt above the panel's top


def _strip_above(f: Box, blocks: list[Box], texts: list[Text]) -> bool:
    """Is a light strip holding words standing on frame f's top (its foot
    within 3 pt above it, over half f's width, flatter than tall)?"""
    return any(0 <= b[1] - f[3] <= _ABOVE_PT and width(b) > height(b) and
               min(b[2], f[2]) - max(b[0], f[0]) > 0.5 * width(f) for b in blocks)


def _side_strip_grids(texts: list[Text], *, page: Page) -> list[FacetGrid]:
    """Facet grids of one column of panels, each named by a strip down its
    right side and none along the top (ggplot2's facet_grid(rows ~ .)):
    phd-thesis-048's sixteen panels of horizontal bars, Alloc ... Volatile
    Put, the x axis under the last one only.  The strips: light filled
    rectangles holding words, of one left and right side (within 0.5 pt),
    stacked within 2 pt of each other, two or more, each beside a stroked
    frame level with it whose right side meets its left one (within 1 pt),
    the strip under 0.6 of the frame's width (phd-thesis-048's long
    method names: 0.42; 16016-065: the
    light panels of a Stata figure's right column, B and D, beside the
    frames of A and C, are panels, not strips naming them).  One column,
    unnamed (its box the frames' span across)."""
    pt = parts_of(page)
    blocks: list[Box] = list(dict.fromkeys(as_box(r["box"]) for r in pt.rects
                                           if r["fill"] is not None and _SIDE_LIGHT[0] <= min(r["fill"]) <= _SIDE_LIGHT[1]))
    blocks = [b for b in blocks if _strip_name(b, texts)]
    if len(blocks) < _SIDE_STRIPS_MIN:
        return []
    blocks_all = list(blocks)
    frames = [as_box(r["box"]) for r in pt.frames]
    grids: list[FacetGrid] = []
    for column in _lines_of(blocks, 0):
        column = sorted(column, key=lambda b: -b[3])
        run: list[tuple[Box, Box]] = []
        for b in column + [None]:                  # (None closes the last run)
            f = None if b is None else next(
                (f for f in frames if abs(f[1] - b[1]) <= _SIDE_MEET_PT and abs(f[3] - b[3]) <= _SIDE_MEET_PT and
                 abs(f[2] - b[0]) <= _SIDE_MEET_PT and f[0] < b[0] - (b[2] - b[0]) and
                 b[2] - b[0] <= _SIDE_THIN_FRAC * (f[2] - f[0])), None)
            if b is not None and f is not None and (not run or run[-1][0][1] - b[3] <= _SIDE_GAP_PT):
                run.append((b, f))
                continue
            # (a column strip over the top panel: the run is the row strips
            # of a two-way grid, its last column - Liyanage_PhD-051's
            # Residual Risk, Mean Bias, Variance down the right of 3 x 6
            # panels under zlib ... freetype - whose panels are graphs of
            # their own, not one column)
            if len(run) >= _SIDE_STRIPS_MIN and not _strip_above(run[0][1], blocks_all, texts):
                x0 = min(f[0] for _b, f in run)
                x1 = max(f[2] for _b, f in run)
                y0, y1 = min(f[1] for _b, f in run), max(f[3] for _b, f in run)
                cols: list[tuple[Box, str | None]] = [((x0, y0, x1, y1), None)]
                # (columns of panels further left, a frame level with each
                # row's: the strips name their rows too, each column named
                # by the turned title left of it - ICSE24_Extrapolation-
                # 009's figure 7a, relative bias left of the differences)
                more = _columns_left(run, frames, x0)
                if more:
                    cols = [(c, None) for c in more] + cols
                    cols = [(c, _column_title(c, cols[i - 1][0][2] if i else None, texts))
                            for i, (c, _n) in enumerate(cols)]
                grids.append({"cols": cols,
                              "rows": [(sb, _strip_name(sb, texts)) for sb, _f in run], "title": "", "groups": []})
            run = [(b, f)] if b is not None and f is not None else []
    return grids


_COLUMN_LEFT_GAP_FRAC = 0.5  # a column further left: within half a panel's width of the next (ICSE24_Extrapolation-009)


def _columns_left(run: list[tuple[Box, Box]], frames: list[Box], x0: float) -> list[Box]:
    """Columns of panels left of a side-strip column `run` [(strip, frame)]
    whose left side is x0: frames level with every row's frame (within
    1 pt), each column within half a panel's width of the next; their
    boxes, left to right ([] for none)."""
    out: list[Box] = []
    left = x0
    w = min(f[2] - f[0] for _b, f in run)
    while True:
        found = []
        for _b, f in run:
            g = max((q for q in frames if abs(q[1] - f[1]) <= _SIDE_MEET_PT and abs(q[3] - f[3]) <= _SIDE_MEET_PT and
                     q[2] < left and left - q[2] <= _COLUMN_LEFT_GAP_FRAC * w), key=lambda q: q[2], default=None)
            if g is None:
                return out
            found.append(g)
        box = union_box(found)
        out.insert(0, box)
        left = box[0]


def _column_title(col: Box, prev_right: float | None, texts: list[Text]) -> str | None:
    """A column's name: the turned words (its y axis title) left of it,
    right of the column before (if any), their middle level with the
    column's span - the longest such line; None if there is none."""
    cand = [t for t in texts if t.text.strip() and t.rotated and
            abs(abs(t.angle) - 90.0) < 1.0 and t.bbox[2] <= col[0] and
            (prev_right is None or t.bbox[0] >= prev_right) and col[1] <= mid_y(t.bbox) <= col[3] and
            parse_number(t.text.strip()) is None]
    if not cand:
        return None
    return text_of(max(cand, key=lambda t: len(text_of(t).strip()))).strip()


def _grid_title(cols: list[Box], rows: list[Box], texts: list[Text]) -> str:
    """The line of words just above the column strips (within three strip
    thicknesses), across the grid, a panel letter "(A)" left out."""
    top, thick = cols[0][3], height(cols[0])
    x0, x1 = cols[0][0], (rows[0][2] if rows else cols[-1][2])
    cand = [t for t in texts if t.text.strip() and not t.rotated and
            top - 0.5 <= t.bbox[1] <= top + _TITLE_REACH * thick and
            x0 <= mid_x(t.bbox) <= x1 and
            not _PANEL_LETTER.match(t.text.strip())]
    if not cand:
        return ""
    low = min(t.bbox[1] for t in cand)
    line = sorted((t for t in cand if t.bbox[1] - low <= 0.5 * t.size),
                  key=lambda t: t.bbox[0])
    # (no line of the caption of a figure above, a caption between two
    # grids: ICSE24_Extrapolation-007's Figure 5 took the last line of
    # Figure 4's caption, "by another half of ...", for its title)
    size = max(t.size for t in line)
    if any(_CAPTION_HEAD.match(t.text.strip()) and not t.rotated and
           0 <= t.bbox[1] - line[0].bbox[3] <= _CAPTION_ABOVE_LINES * size for t in texts):
        return ""
    return " ".join(text_of(t).strip() for t in line)


_CAPTION_HEAD = re.compile(r"(?i)^(fig(ure|\.)?|table)\s*\d")
_CAPTION_ABOVE_LINES = 3.0  # a caption's head within 3 line heights above a line: that line is the caption's (ICSE24_Extrapolation-007)


def add_facet_graphs(graphs: list[GraphGeometry], axes: list[Axis], texts: list[Text], *, page: Page) -> list[GraphGeometry]:
    """Each cell of a facet grid (a column strip's span across, a row
    strip's span up) that holds no graph becomes one: its x axis that of
    its column (the nearest x axis below the cell within the column's
    span), its y axis that of its row (the nearest y axis left of the cell
    within the row's span), both marked "shared" and moved to the cell's
    sides.  A grid with no graph in any cell is left alone.  Every cell's
    graph is tagged "facet": its grid, the column's and row's names and
    the grid's title."""
    grids = find_facet_grids(texts, page=page)
    side = _side_strip_grids(texts, page=page)
    grids += side
    if not grids:
        return graphs
    out = list(graphs)
    tagged: dict[int, list[tuple[Box, GraphGeometry]]] = {}
    for gi, grid in enumerate(grids):
        # (a strip's thickness its smaller side: phd-thesis-055's column
        # strips stand tall, 56 pt, and took the neighbouring rows' graphs)
        thick = min(min(b[3] - b[1], b[2] - b[0]) for b, _n in grid["cols"])
        # (side strips: the column's box is the panels' span, no strip; its
        # cells stand under 1 pt apart)
        tol = _SIDE_MEET_PT if grid in side else max(1.0, 0.5 * thick)
        one_row = not grid["rows"]
        if one_row:
            # (column strips only: the row runs from the strips down to the
            # x axes under them, the highest one lying within the grid)
            gx0, gx1, sb = grid["cols"][0][0][0], grid["cols"][-1][0][2], grid["cols"][0][0][1]
            # (no deeper than the strips of a grid below it in its span: a
            # facet_wrap's upper row, its x axis shared and unlabelled, ran
            # down to the lower row's axis and took its panels -
            # mpl-combo-facet-log)
            floor = max((b[3] for other in grids if other is not grid for b, _n in other["cols"]
                         if b[3] < sb - tol and b[0] < gx1 and gx0 < b[2]), default=None)
            under = [a["pos"] for a in axes if a["orient"] == "x" and a["pos"] < sb - tol and
                     a["lo"] >= gx0 - tol and a["hi"] <= gx1 + tol and (floor is None or a["pos"] >= floor - tol)]
            foot = max(under) if under else floor
            if foot is None:
                continue
            grid["rows"] = [((gx1, foot, gx1, sb), None)]
        col_group = {id(cb): grp for (cb, _cn), grp in zip(grid["cols"], grid["groups"])}
        cells = [((cb[0], rb[1], cb[2], rb[3]), cn, rn, col_group.get(id(cb), ""))
                 for rb, rn in grid["rows"] for cb, cn in grid["cols"]]
        # (one row of panels on one y scale, labelled left of the first:
        # the axis each cell is read against)
        row_y = None
        at_right = False
        if one_row:
            c0 = cells[0][0]
            lefts = [a for a in axes if a["orient"] == "y" and a.get("labels") and not is_nominal(a) and
                     a["pos"] <= c0[0] + tol and a["lo"] < c0[3] and c0[1] < a["hi"]]
            row_y = max(lefts, key=lambda a: a["pos"]) if lefts else None
            if row_y is None:
                # (or right of the last: pdf-stress seed 13's b7ddd5d147bb)
                end = cells[-1][0]
                rights = [a for a in axes if a["orient"] == "y" and a.get("labels") and not is_nominal(a) and
                          abs(a["pos"] - end[2]) <= tol and a["lo"] < end[3] and end[1] < a["hi"] and
                          all(tx.center[0] > a["pos"] for _, tx in a["labels"])]
                row_y = min(rights, key=lambda a: a["pos"]) if rights else None
                at_right = row_y is not None

        def holder(cell: Box, tol: float = tol) -> GraphGeometry | None:
            for g in out:
                r = g["rect"]
                cx, cy = mid_x(r), mid_y(r)
                if cell[0] - tol <= cx <= cell[2] + tol and cell[1] - tol <= cy <= cell[3] + tol:
                    return g
            return None

        # (a grid of column and row strips both is a facet grid even with no
        # graph found in it yet: phd-thesis-053's free-space columns, each
        # x axis only its column's ticks, none meeting the rows' y axes -
        # each cell is made from its column's and row's axes below)
        if not any(holder(c[0]) for c in cells) and (one_row or len(grid["rows"]) < 2):
            continue
        if one_row:
            # (strips over panels: a cell's graph spans its strip, sides
            # within half a strip's thickness, for half the cells or more -
            # not a line of highlighted words over a plot: 2308.16729-015's
            # "Overhead on resources usage (RQ4)")
            fits = sum(1 for c, _n, _r, _g in cells if (h := holder(c)) is not None and
                       abs(h["rect"][0] - c[0]) <= tol and abs(h["rect"][2] - c[2]) <= tol)
            # (or a panel's own ground there, from the strip down to the axis:
            # b7ddd5d147bb, its scale at the right of the last)
            fits += sum(1 for c, _n, _r, _g in cells if holder(c) is None and at_right and any(
                max(abs(u - v) for u, v in zip(r["box"], c)) <= tol for r in parts_of(page).rects if r["filled"]))
            if fits * 2 < len(cells):
                grid["rows"] = []
                continue
        for cell, cn, rn, grp in cells:
            g = holder(cell)
            if g is not None and row_y is not None and g["y"] is not row_y and g["y"].get("labels") and \
                    sum(1 for _, tx in g["y"]["labels"]
                        if any(c[0] + 0.5 < tx.center[0] < c[2] - 0.5 for c, _n, _r, _g in cells)) * 2 > len(g["y"]["labels"]):
                # (a "scale" read from numbers inside the cells - the values
                # printed in its bars or the panel's before it, 12% 16% 18% -
                # gives way to the row's; a free scale labelled in the gap
                # left of its own panel stays: 2308.16729-015's facets)
                sy = borrowed(row_y, cell)
                g["y"] = sy
                g["rect"] = (g["rect"][0], sy["lo"], g["rect"][2], sy["hi"])
            if g is None:
                xs = [a for a in axes if a["orient"] == "x" and a["lo"] >= cell[0] - tol and
                      a["hi"] <= cell[2] + tol and a["pos"] <= cell[1] + tol]
                ys = [a for a in axes if a["orient"] == "y" and a["lo"] >= cell[1] - tol and
                      a["hi"] <= cell[3] + tol and a["pos"] <= cell[0] + tol]
                if not ys and row_y is not None:
                    ys = [row_y]
                if grid in side:
                    # (side strips: the x axis under the column, running on
                    # under the strips; a panel of one or two names, too few
                    # for an axis, read from the words left of it)
                    xs = [a for a in axes if a["orient"] == "x" and a["lo"] <= cell[0] + tol and
                          a["hi"] >= cell[2] - tol and a["pos"] <= cell[1] + tol and not is_nominal(a)]
                    if not ys:
                        ys = _side_names_axis(cell, texts)
                if not xs and ys and one_row:
                    # (a panel of two categories, too few for an axis of
                    # its own: read with two in the grid, on the line at
                    # its foot - s10664-022-10192-9-024's "UG", Bug and Story)
                    xs = _cell_category_axis(cell, axes, tol, page=page)
                if not xs and ys and not one_row:
                    xs = _cell_share_of_axis(cell, axes, tol) or \
                        _cell_lone_category(cell, axes, texts, min(rb[1] for rb, _rn in grid["rows"]), tol)
                if not xs or not ys:
                    continue
                xa = max(xs, key=lambda a: a["pos"])
                ya = row_y if row_y is not None else max(ys, key=lambda a: a["pos"])
                if abs(xa["pos"] - cell[1]) > tol:
                    xa = borrowed(xa, cell)
                if abs(ya["pos"] - cell[0]) > tol:
                    ya = borrowed(ya, cell)
                g = {"x": xa, "y": ya, "rect": (xa["lo"], ya["lo"], xa["hi"], ya["hi"])}
                out.append(g)
            g["facet"] = {"grid": f"{page.number}.{gi}", "names": [n for n in (cn, rn) if n is not None],
                          "title": grid["title"], "x_names": [cn] if cn is not None else [],
                          "x_group": grp,
                          "y_names": [rn] if rn is not None else []}
            tagged.setdefault(gi, []).append((cell, g))
    _join_stacked_rows(grids, tagged, page=page)
    return order_graphs(out) if len(out) > len(graphs) else out


def _join_stacked_rows(grids: list[FacetGrid], tagged: dict[int, list[tuple[Box, GraphGeometry]]], *,
                       page: Page) -> None:
    """Rows of panels each named by its own strip, stacked so that every
    panel of the upper row ends on a strip of the lower one (within half a
    strip's thickness, at least 1 pt), the columns lined up (likewise),
    are one grid (R's lattice, facet_wrap: 460-066's 2 x 2 districts, one
    plot the user counts as one).  The lowest row may be short, its strips
    under the first columns (s10664-022-10192-9-033: XD alone under the
    pairs AS DM, ME MU, TI UG)."""
    rows = sorted((gi for gi, g in enumerate(grids) if gi in tagged and all(rn is None for _, rn in g["rows"])),
                  key=lambda gi: -grids[gi]["cols"][0][0][3])
    for a, b in zip(rows, rows[1:]):
        ca, cb = grids[a]["cols"], grids[b]["cols"]
        thick = ca[0][0][3] - ca[0][0][1]
        tol = max(1.0, 0.5 * thick)
        if len(cb) > len(ca) or (len(cb) < len(ca) and b != rows[-1]) or \
                any(abs(p[0][0] - q[0][0]) > tol or abs(p[0][2] - q[0][2]) > tol for p, q in zip(ca, cb)):
            continue
        above = {round(c[0], 1): g for c, g in tagged[a]}
        if len(above) != len(ca) or any(
                abs(g["rect"][1] - q[3]) > tol for (q, _n), g in zip(cb, (above[k] for k in sorted(above)))):
            continue
        ga = tagged[a][0][1]["facet"]["grid"]
        for _c, g in tagged[b]:
            g["facet"]["grid"] = ga
        tagged[a] = tagged[a] + tagged[b]


def _cell_share_of_axis(cell: Box, axes: list[Axis], tol: float) -> list[Axis]:
    """The categories of a category x axis under a grid's cell that lie in
    the cell's span, as the cell's own axis: phd-thesis-055's columns
    "Off-Heap Get" and "Off-Heap Put", one category each, read as one axis
    of their names across the two (free x scales, the names slanted under
    the bottom row).  [] when no such axis has a category in the cell."""
    for a in sorted((a for a in axes if a["orient"] == "x" and is_nominal(a) and a["pos"] <= cell[1] + tol),
                    key=lambda a: -a["pos"]):
        ticks = [(t, n) for t, n in a["map"]["ticks"] if cell[0] - tol <= t <= cell[2] + tol]
        if ticks and len(ticks) < len(a["map"]["ticks"]):
            m: NominalMap = {**a["map"], "ticks": ticks, "n": len(ticks)}
            labels = [lab for lab in (a.get("labels") or []) if cell[0] - tol <= lab[0][0] <= cell[2] + tol]
            return [axis_copy(a, map=m, labels=labels, lo=cell[0], hi=cell[2])]
    return []


_LONE_END_EMS = 1.0    # a lone category's turned name ends within a font size right of the cell's middle (phd-thesis-055: 0.62)
_LONE_FOOT_EMS = 2.0   # its top within two sizes under the grid's foot (phd-thesis-055: 0.6)


def _cell_lone_category(cell: Box, axes: list[Axis], texts: list[Text], foot: float, tol: float) -> list[Axis]:
    """A cell of one category, in a grid of free x scales whose names are
    turned under the bottom row: the category at the cell's middle (where
    ggplot2 puts a lone one), named by the turned label whose right end
    stands within a font size right of it and whose top lies within two
    sizes under the grid's foot (phd-thesis-055's "getLong (Off-Heap)",
    "putLong (Off-Heap)", "putLongVolatile", one under each narrow
    column).  The axis is a copy of a category x axis of the grid's, so
    of its look; [] when there is no such label or axis."""
    c = mid_x(cell)
    names = [t for t in texts if t.text.strip() and (t.up or (0, 1))[0] != 0 and
             0 <= t.bbox[2] - c <= _LONE_END_EMS * t.size and
             0 <= foot - t.bbox[3] <= _LONE_FOOT_EMS * t.size]
    like = [a for a in axes if a["orient"] == "x" and is_nominal(a) and abs(a["pos"] - foot) <= tol]
    if len(names) != 1 or not like:
        return []
    t = names[0]
    name = t.text.strip()
    m: NominalMap = {**like[0]["map"], "ticks": [(c, name)], "n": 1}
    return [axis_copy(like[0], map=m, labels=[((c, name), t)], lo=cell[0], hi=cell[2], pos=cell[1], shared=True)]


_SIDE_NAME_GAP_PT = 8.0  # a side-strip panel's names: ending within 8 pt left of it


def _side_names_axis(cell: Box, texts: list[Text]) -> list[Axis]:
    """The category y axis of a side-strip panel that has none (too few
    names for an axis: phd-thesis-048's "allocateInstance" alone beside
    Alloc, four names beside Class): the words (no numbers) ending within
    8 pt left of the panel, their middles within its height, each a
    category at its middle.  [] when there are none."""
    names = sorted((t for t in texts if t.text.strip() and not t.rotated and
                    parse_number(t.text.strip()) is None and
                    cell[0] - _SIDE_NAME_GAP_PT <= t.bbox[2] <= cell[0] and cell[1] < mid_y(t.bbox) < cell[3]),
                   key=lambda t: mid_y(t.bbox))
    if not names:
        return []
    labelled: list[NameLabel] = [((mid_y(t.bbox), t.text.strip()), t) for t in names]
    ticks: list[tuple[float, str]] = [(c, str(n)) for (c, n), _t in labelled]
    ax = new_axis({"orient": "y", "pos": cell[0], "lo": cell[1], "hi": cell[3], "has_line": True,
                   "made_by": "side_names", "ticks": LabelPairs.of(labelled), "labels": labelled,
                   "tick_pos": [c for c, _n in ticks],
                   "map": {"kind": "nominal", "ticks": ticks, "a": 0.0, "b": 0.0, "n": len(ticks), "resid": 0.0,
                           "range": 1.0}})
    return [ax]


_CELL_PAIR_MIN = 2       # a facet cell's category axis: 2 labels or more


def _cell_category_axis(cell: Box, axes: list[Axis], tol: float, *, page: Page) -> list[Axis]:
    """A category x axis for a facet cell that has none, on the page line
    at the cell's foot (within `tol`, along the cell), its labels two or
    more (axes.categories.category_label_ticks_axis with least=2); [] if
    none is found."""
    from ..axes.categories import category_label_ticks_axis
    lines = page.axis_facts.all_lines[0]
    foot = [ln for ln in lines if abs(ln[2] - cell[1]) <= tol and ln[0] <= cell[0] + tol and ln[1] >= cell[2] - tol]
    if not foot:
        return []
    ln = min(foot, key=lambda q: abs(q[2] - cell[1]))
    n0 = len(axes)
    if not category_label_ticks_axis("x", Line(max(ln[0], cell[0]), min(ln[1], cell[2]), ln[2]), axes, False,
                                     page=page, least=_CELL_PAIR_MIN):
        return []
    return axes[n0:]


_ROW_SAME_PT = 1.0       # panels named under their x names: their plots level within 1 pt (2016syllogisms-indvl-diffs-003)


def category_names(g: GraphGeometry) -> list[str]:
    """The names along a graph's category x axis, in order ([] for an x
    axis of numbers)."""
    m = g["x"]["map"]
    return [str(n) for _, n in m.get("ticks") or ()] if m["kind"] == "nominal" else []


_UNDER_GAP_FRAC = 1.0     # panels named underneath: gaps under one panel's width
_UNDER_REACH_EMS = 1.5    # the name's first line within 1.5 of its size under the x names (2016syllogisms-indvl-diffs-003)
_UNDER_LINE_EMS = 1.5     # its next lines within 1.5 sizes of the line before (2016syllogisms-indvl-diffs-003)
_UNDER_CENTRE_FRAC = 0.15  # each line centred under the panel within 15% of its width (2016syllogisms-indvl-diffs-003)


def _name_under(g: GraphText, texts: list[Text]) -> str:
    """The name set under a panel's x names: level lines of text (not
    numbers, not turned) centred under the plot (within 15% of its width),
    the first within 1.5 of its size below the lowest x name, each next one
    within 1.5 sizes of the line before; their words joined ("" if none)."""
    x0, _y0, x1, _y1 = g["rect"]
    w = x1 - x0
    labs = [tx for _, tx in g["x"].get("labels") or ()]
    if not labs:
        return ""
    floor = min(tx.bbox[1] for tx in labs)
    mine = {id(tx) for tx in labs}
    cands = [t for t in texts if id(t) not in mine and not t.rotated and t.text.strip() and
             parse_number(t.text.strip()) is None and t.bbox[3] <= floor + 0.5]
    lines: list[list[Text]] = []
    top = floor
    while True:
        below = [t for t in cands if 0 <= top - t.bbox[3] <= (_UNDER_REACH_EMS if not lines else _UNDER_LINE_EMS) *
                 t.size and t.bbox[0] < x1 and t.bbox[2] > x0]
        if not below:
            break
        hi = max(t.bbox[3] for t in below)
        line = sorted((t for t in below if abs(t.bbox[3] - hi) <= 0.5 * t.size), key=lambda t: t.bbox[0])
        lx0, lx1 = min(t.bbox[0] for t in line), max(t.bbox[2] for t in line)
        if abs((lx0 + lx1) / 2 - (x0 + x1) / 2) > _UNDER_CENTRE_FRAC * w:
            break
        lines.append(line)
        top = min(t.bbox[1] for t in line)
    return " ".join(text_of(t).strip() for line in lines for t in line)


def under_named_rows(graphs: list[GraphText], texts: list[Text]) -> None:
    """Panels side by side on one category y axis, labelled beside the
    first only, every one with the same category x names, each named by a
    line or two set under its x names, the names all different: each panel
    titled by its name (2016syllogisms-indvl-diffs-003: three grey tables of
    64 syllogisms by 9 responses, "Meta-analysis", "mReasoner (r = 0.82)"
    and "Johnson-Laird & Steedman (1978)" under them - three graphs, the
    user's three heat maps; the lattice step joins such panels only when
    closer together: lattice.find_lattices)."""
    cand = sorted((g for g in graphs if not g.get("facet") and not g.get("title") and len(category_names(g)) >= 2 and
                   is_nominal(g["y"])), key=lambda g: g["rect"][0])
    used: set[int] = set()
    for i, first in enumerate(cand):
        if id(first) in used or not first["y"].get("labels") or first["y"]["pos"] > first["rect"][0] + 1.0:
            continue
        row = [first]
        for g in cand[i + 1:]:
            last = row[-1]
            if id(g) in used or abs(g["rect"][1] - first["rect"][1]) > _ROW_SAME_PT or \
                    abs(g["rect"][3] - first["rect"][3]) > _ROW_SAME_PT or \
                    not 0 < g["rect"][0] - last["rect"][2] <= _UNDER_GAP_FRAC * width(last["rect"]) or \
                    category_names(g) != category_names(first) or g["y"] is not first["y"]:
                continue
            row.append(g)
        if len(row) < 2:
            continue
        names = [_name_under(g, texts) for g in row]
        if not all(names) or len(set(names)) < len(names):
            continue
        for g, n in zip(row, names):
            used.add(id(g))
            g["title"] = n


_OWN_BOX_PT = 1.0         # a light box on a graph's own box (sides within 1 pt) is its background (diss_finalfinal-101: 0.0)
_PANEL_STRIP_PT = 3.0     # a strip over (or beside) a panel within 3 pt of its side (ICSE24_Extrapolation-009)
_PANEL_SPAN_FRAC = 0.9    # spanning 90% of it, its column (row) the panels over 90% within its span
_PANEL_TOUCH_PT = 0.5     # (or overlapping it by 0.5 pt: drawn on its side)


def strip_named_panels(graphs: list[GraphText], texts: list[Text], *, page: Page) -> None:
    """Panels named by the strips of their grid, where the graph search
    found no grid of light strips for them (strips outlined darker, as
    theme_bw draws them): a light strip holding words (outlined or not)
    just over the top panel of a column names every panel of that column,
    and one just right of the last panel of a row every panel of that row
    (ICSE24_Extrapolation-009's figure 8: alpha, beta over two columns of
    five panels, freetype2 ... readelf down the right; 2510.06844v1-028,
    Liyanage_PhD-051): `strip_names` {"x": column, "y": row}.  The names
    are one of the lattice step's signs of a lattice (lattice.find_lattices),
    which names a lattice's panels by them; a panel that stays a graph of
    its own writes them with its values, as a top or right axis's are (the
    user's rule)."""
    pt = parts_of(page)
    # (light, or white and outlined: theme_bw with a white strip
    # background - pdf-stress bundle of 2026-12-16, seed 13, 9962afe7b0c4)
    # (or words drawn as outlines it could not read - ggplot2's strips
    # through rsvg or with outlined text, "P1" ... "P9": numbered in
    # reading order, pdf-stress bundle of 2026-12-16, seed 13,
    # 2f61290195ef, d43a1b910050)
    blobs = [t.bbox for t in page.text_facts.nominal_blobs]

    def unread(b: Box) -> bool:
        return any(b[0] <= mid_x(q) <= b[2] and b[1] <= mid_y(q) <= b[3] for q in blobs)
    # (its outline a stroke of its own: cheyette2024limited-006's converted
    # ggplot2 strips, where some stand beside the rows; over the columns alone
    # they are read as titles)
    framed = {tuple(round(v) for v in r["box"]) for r in pt.frames}
    sided = any(tuple(round(v) for v in r["box"]) in framed and r["h"] > r["w"] and r["fill"] is not None and min(r["fill"]) > _SIDE_LIGHT[1] and
                not r["path"].stroke and _strip_name(as_box(r["box"]), texts) for r in pt.rects)
    strips = [b for b in dict.fromkeys(as_box(r["box"]) for r in pt.rects
                                       if r["fill"] is not None and (_SIDE_LIGHT[0] <= min(r["fill"]) <= _SIDE_LIGHT[1] or
                                                                     min(r["fill"]) > _SIDE_LIGHT[1] and
                                                                     (r["path"].stroke or sided and tuple(round(v) for v in r["box"]) in framed)))
              if _strip_name(b, texts) or unread(b)]
    # (not a plot's own background, its legend's words inside: diss_
    # finalfinal-101's seaborn histograms, wide and flat, two stacked)
    strips = [b for b in strips if not any(all(abs(u - v) <= _OWN_BOX_PT for u, v in zip(g["rect"], b)) for g in graphs)]
    # (strips are thin and come in sets: two or more in a line, of one
    # thickness - not a legend or a note box holding words over a plot,
    # 2205.01842-004's, 2017_End-of-Moores-Law-002's)
    # (strips stacked over the same columns are one strip of several
    # levels: 460-171's three over each panel)
    level = _stack_strips([b for b in strips if height(b) <= _STRIP_THIN * width(b)], texts)
    upright = [b for b in strips if width(b) <= _STRIP_THIN * height(b)]
    # (or level strips stacked in a column, of one span and thickness: a
    # one-column facet_wrap, a strip over each panel - pdf-stress bundle of
    # 2026-12-16, seed 13, 3c73b68ee051)
    strips = [b for b in level if sum(1 for q in level if abs(q[1] - b[1]) <= _STRIP_SAME_PT and
                                      abs(q[3] - b[3]) <= _STRIP_SAME_PT) >= _STRIPS_MIN or
              sum(1 for q in level if abs(q[0] - b[0]) <= _STRIP_SAME_PT and abs(q[2] - b[2]) <= _STRIP_SAME_PT and
                  abs(height(q) - height(b)) <= _STRIP_SAME_PT) >= _STRIPS_MIN] + \
             [b for b in upright if sum(1 for q in upright if abs(q[0] - b[0]) <= _STRIP_SAME_PT and
                                        abs(q[2] - b[2]) <= _STRIP_SAME_PT) >= _STRIPS_MIN]
    if not strips:
        return
    # (each graph's box without the strips lying inside it along its top
    # and right side: a grid's top right panel, its axes running on under
    # both strips, takes them in - Liyanage_PhD-051's zlib panels)
    def trimmed(r: Box) -> Box:
        x0, y0, x1, y1 = r
        for b in strips:
            if r[0] - _PANEL_TOUCH_PT <= b[0] and b[2] <= r[2] + _PANEL_TOUCH_PT and \
                    r[1] - _PANEL_TOUCH_PT <= b[1] and b[3] <= r[3] + _PANEL_TOUCH_PT:
                if width(b) > height(b) and abs(b[3] - r[3]) <= _PANEL_TOUCH_PT:
                    y1 = min(y1, b[1])
                elif height(b) > width(b) and abs(b[2] - r[2]) <= _PANEL_TOUCH_PT:
                    x1 = min(x1, b[0])
        return (x0, y0, x1, y1)
    rects = {id(g): trimmed(g["rect"]) for g in graphs}
    # (the nearest strip over a panel, or right of it, names it: the
    # lowest strips first, the leftmost - multiparty-tangrams-005's strip
    # row over each row of panels)
    strips.sort(key=lambda b: b[1] if width(b) > height(b) else b[0])
    # (panels outside the light-strip grids of the graph search, whose
    # cells carry their names already)
    panels = [g for g in graphs if not g.get("facet") or "x_names" not in g["facet"]]

    def across(a: tuple[float, float], b: tuple[float, float]) -> bool:
        over = min(a[1], b[1]) - max(a[0], b[0])
        return over >= _PANEL_SPAN_FRAC * (a[1] - a[0]) and over >= _PANEL_SPAN_FRAC * (b[1] - b[0])
    numbered = {b: str(k) for k, b in enumerate(sorted((b for b in strips if not _strip_name(b, texts)),
                                                       key=lambda b: (-round(b[3]), b[0])), 1)}
    for b in strips:
        flat = width(b) > height(b)
        name = _strip_name(b, texts) or numbered[b]
        if flat:
            # (over a panel: its foot on the panel's top)
            if not any(-_PANEL_TOUCH_PT <= b[1] - (r := rects[id(g)])[3] <= _PANEL_STRIP_PT and
                       across((b[0], b[2]), (r[0], r[2])) for g in graphs):
                continue
            for g in panels:
                r = rects[id(g)]
                if r[3] <= b[1] + _PANEL_STRIP_PT and across((b[0], b[2]), (r[0], r[2])):
                    if "x" not in g.setdefault("strip_names", {}) and b[1] - r[3] <= _PANEL_STRIP_PT:
                        g["strip_own"] = True
                    g["strip_names"].setdefault("x", name)
        else:
            # (beside a panel: its left side on the panel's right)
            if not any(-_PANEL_TOUCH_PT <= b[0] - (r := rects[id(g)])[2] <= _PANEL_STRIP_PT and
                       across((b[1], b[3]), (r[1], r[3])) for g in graphs):
                continue
            for g in panels:
                r = rects[id(g)]
                if r[2] <= b[0] + _PANEL_STRIP_PT and across((b[1], b[3]), (r[1], r[3])):
                    g.setdefault("strip_names", {}).setdefault("y", name)
