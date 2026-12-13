"""Category axes drawn as brackets: no axis line, one bracket per
category - an upright stroke with a short tick at each end pointing into
the plot - and the category's name, perhaps over several lines, beside it.
"""

from __future__ import annotations

import collections
import sys
from typing import TYPE_CHECKING, cast

from ..geometry import median, mid_x, mid_y, union_box
from ..model import Box, Label, Line, Text, is_nominal, text_of

Piece = tuple[float, float, float]   # a straight stroke: (low end, high end, place across)
from .build import axes_from_group, label_tick_group

if TYPE_CHECKING:
    from . import AxisSearch

_BRACKET_TOL_PT = 0.6     # a bracket's ticks meet its ends within 0.6 pt
_BRACKET_TICK_MAX = 0.6   # its ticks shorter than 0.6 of its height
_BRACKET_TICK_SAME = 0.1  # all of one length within 10%
_BRACKET_COLUMN_PT = 0.6  # the brackets of one axis in a column within 0.6 pt
_BRACKETS_MIN = 2         # two brackets or more
_BRACKET_LABEL_EMS = 3    # names end within 3 font sizes of the bracket
_BRACKET_LINE_EMS = 0.3   # words of one line: level within 0.3 of a font size


def detect_bracket_axes(s: AxisSearch) -> None:
    """Category axes made of brackets (emse-20-perf-bugs-033: three plots
    of survival times, each category a group of rows - its minimum and
    maximum estimates - marked by a bracket at the left, its name in two or
    three lines beside it, no axis line, the x axis above the plot): two or
    more brackets in a column, each an upright stroke with a tick of one
    length at either end pointing the same way, the names wholly on the
    other side, no tick between its ends (an axis line has some), the
    ticks' far ends free (a frame's sides meet there), on no line that
    already carries a scale; numbers are no names.  Its name is the lines of text
    beside it joined top to bottom."""
    axes = s.axes
    t = _BRACKET_TOL_PT
    # (pieces drawn more than once counted once, filed by their ends in
    # cells of 1 pt: ThomasBockPhD-073 strokes 49 000 markers on one spot)
    hs = {(round(a, 2), round(b, 2), round(p, 2)) for a, b, p in s.hs_all}
    vs = {(round(a, 2), round(b, 2), round(p, 2)) for a, b, p in s.vs_all}
    ends: dict[tuple[int, int, int], list[Piece]] = collections.defaultdict(list)   # (side, cell x, cell y) -> pieces
    column: dict[tuple[int, int], list[Piece]] = collections.defaultdict(list)      # (side, cell x) -> pieces
    for a, b, p in hs:
        for side, xe in ((1, a), (-1, b)):
            ends[(side, round(xe), round(p))].append((a, b, p))
            column[(side, round(xe))].append((a, b, p))
    uprights: dict[int, list[Piece]] = collections.defaultdict(list)  # cell x -> upright pieces
    for a, b, p in vs:
        uprights[round(p)].append((a, b, p))

    def near(key: tuple[int, int, int]) -> list[Piece]:
        """The level pieces ending in the cell `key` or one beside it."""
        side, cx, cy = key
        return [sg for i in (-1, 0, 1) for j in (-1, 0, 1) for sg in ends.get((side, cx + i, cy + j), ())]

    def free(xe: float, y: float) -> bool:
        """No upright line meets a tick's far end (a frame's side does)."""
        return not any(abs(p - xe) <= t and a - t <= y <= b + t
                       for i in (-1, 0, 1) for a, b, p in uprights.get(round(xe) + i, ()))
    by_x = {}
    for lo, hi, x in sorted(vs):
        h = hi - lo
        if h <= 2 * t:
            continue
        for side in (1, -1):
            lens = []
            for y in (lo, hi):
                ticks = [(a, b) for a, b, p in near((side, round(x), round(y)))
                         if abs(p - y) <= t and abs((a if side == 1 else b) - x) <= t]
                spans = [b - a for a, b in ticks if 2 * t < b - a < _BRACKET_TICK_MAX * h
                         and free(b if side == 1 else a, y)]
                if not spans:
                    break
                lens.append(max(spans))
            if len(lens) < 2 or abs(lens[0] - lens[1]) > _BRACKET_TICK_SAME * max(lens):
                continue
            # (only its ends ticked: an axis line has ticks between - R's
            # axes run from the first tick to the last)
            between = any(lo + t < p < hi - t and abs((a if sd == 1 else b) - x) <= t
                          for sd in (1, -1) for i in (-1, 0, 1)
                          for a, b, p in column.get((sd, round(x) + i), ()))
            if not between:
                by_x.setdefault((round(x / _BRACKET_COLUMN_PT), side), []).append((lo, hi, x, lens[0]))
                break
    for (_, side), brs in sorted(by_x.items()):
        brs.sort()
        # (one bracket per place: a stroke drawn twice counts once)
        brs = [b for k, b in enumerate(brs) if k == 0 or b[0] > brs[k - 1][1] - t]
        # a column of brackets through several plots one above another:
        # one axis per plot, parted where an x axis runs between brackets
        cuts = sorted(a["pos"] for a in axes if a["orient"] == "x" and a["lo"] - t <= brs[0][2] + 50 * t)
        runs, cur = [], []
        for br in brs:
            if cur and any(cur[-1][1] < c < br[0] for c in cuts):
                runs.append(cur)
                cur = []
            cur.append(br)
        runs.append(cur)
        for run in runs:
            _bracket_axis(s, run, side)


def _bracket_axis(s: AxisSearch, brs: list[Box], side: int) -> None:
    """One category axis from a column of brackets (see detect_bracket_axes);
    the axes found before on its line (two bracket ends and two words taken
    for ticks and names) give way to it."""
    axes, debug, page = s.axes, s.debug, s.page
    t = _BRACKET_TOL_PT
    if len(brs) < _BRACKETS_MIN:
        return
    x = median(b[2] for b in brs)
    L = median(b[3] for b in brs)
    # (no line that already carries a scale, or names of three or more)
    if any(a["orient"] == "y" and abs(a["pos"] - x) <= 1.0 and a["lo"] < brs[-1][1] and brs[0][0] < a["hi"]
           and (not is_nominal(a) or a["map"].get("n", 0) > 2) for a in axes):
        return
    pairs: list[tuple[float, Label]] = []
    for lo, hi, _, _ in brs:
        words = []
        for tx in s.texts:
            b = tx["bbox"]
            size = tx.get("size") or 1.0
            cy = mid_y(b)
            if not text_of(tx).strip() or tx.get("value") is not None or not lo - t <= cy <= hi + t:
                continue                  # (numbers are tick labels, no names)
            gap = x - b[2] if side == 1 else b[0] - x
            if 0 <= gap <= _BRACKET_LABEL_EMS * size:
                words.append(tx)
        if not words:
            return
        # (one bracket may hold several names, set apart by more than a
        # line's gap: each its own category at its middle - the bracket
        # round both "bugs (unrelated to perf.)" groups)
        for block in _name_blocks(words):
            name = _lines_joined(block)
            b = union_box(w["bbox"] for w in block)
            size = median(w.get("size") or 1.0 for w in block)
            # (the first word's keys, its text, box and place the name's)
            label = cast(Text, dict(block[0], text=name, bbox=b, size=size, value=None, rotated=False, angle=0.0,
                                    center=(mid_x(b), mid_y(b)), parts=block))
            pairs.append((mid_y(b), label))
    pairs.sort(key=lambda p: p[0])
    line = Line(brs[0][0], brs[-1][1], x)
    axes[:] = [a for a in axes if not (a["orient"] == "y" and abs(a["pos"] - x) <= 1.0 and
                                       a["lo"] < line[1] and line[0] < a["hi"])]
    cs = [c for c, _ in pairs]
    g = label_tick_group(line, cs, median(lab["size"] for _, lab in pairs), extended=True)
    g["label_pairs"] = pairs
    g["lo"], g["hi"], g["len"] = (x, x + L, L) if side == 1 else (x - L, x, L)
    n0 = len(axes)
    if axes_from_group(g, "y", line, [], axes, debug, page=page):
        for a in axes[n0:]:
            a["brackets"] = True
        if debug:
            print(f"[debug] bracket y-axis at x={x:.2f}: {[text_of(lab) for _, lab in pairs]}",
                  file=sys.stderr)


_BRACKET_BLOCK_EMS = 1.0  # names in one bracket parted by over a font size of space


def _name_blocks(words: list[Text]) -> list[list[Text]]:
    """The words beside one bracket parted into names: runs of lines no
    more than a font size apart (top to bottom)."""
    ws = sorted(words, key=lambda w: -w["bbox"][3])
    out = [[ws[0]]]
    for w in ws[1:]:
        lowest = min(u["bbox"][1] for u in out[-1])
        if lowest - w["bbox"][3] > _BRACKET_BLOCK_EMS * (w.get("size") or 1.0):
            out.append([w])
        else:
            out[-1].append(w)
    return out


def _lines_joined(words: list[Text]) -> str:
    """The words of a name set over several lines, read line by line from
    the top, left to right, joined by spaces."""
    rows: list[tuple[float, list[Text]]] = []     # (baseline, its words)
    for w in sorted(words, key=lambda w: -w["p0"][1]):
        size = w.get("size") or 1.0
        for base, row in rows:
            if abs(base - w["p0"][1]) <= _BRACKET_LINE_EMS * size:
                row.append(w)
                break
        else:
            rows.append((w["p0"][1], [w]))
    return " ".join(" ".join(text_of(w).strip() for w in sorted(row, key=lambda w: w["bbox"][0]))
                    for _, row in rows)
