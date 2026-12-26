"""Plots whose scales are their labels alone: no axis line, no tick, no
grid - a column of numbers, a row of numbers under it, and the points
beside the one and over the other, or the plot's white ground.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING

from ..geometry import height, median, mid_x, mid_y, path_bbox, width
from ..model import Axis, Box, Line, Orient, Text
from ..parts import parts_of
from .group_tools import FRAME_MIN_PT, axes_on, unlabelled_copy
from .labelled import label_ticks_axis

if TYPE_CHECKING:
    from . import AxisSearch

_COLUMN_MIN = 3          # stress-ggplot-labels-alone: a column of three numbers or more (4), flush right
_ROW_MIN = 2             # over a row of two or more (2), on one baseline
_FLUSH_PT = 0.5          # flush, and on one baseline, within 0.5 pt (0.0)
_EVEN_FRAC = 0.03        # each evenly spaced for its values within 3% of a step (0.002)
_SIZE_PT = 0.1           # all in one size within 0.1 pt (0.0)
_MARKS_MIN = 3           # with three points or more beside it (7)
_MARK_MIN_PT = 1.0       # each 1 to 12 pt across (3.7)
_MARK_MAX_PT = 12.0
_DRAWN_COLOUR = 0.2      # background-band-base-r-tikz-83f1: or a line or band in a clear colour (0.55)
_DRAWN_WIDE = 0.8        # along 80% of the row's numbers or more (1.0)
_DRAWN_TALL = 0.5        # and up half the column's (1.1)
_CORNER_EMS = 6.0        # the row starts within 6 sizes below the column's foot (2.2; stress-base-r-labels-alone 3.5)
_LINE_EMS = 0.3          # the axes stand 0.3 of a size clear of their labels


def _evenly(vals: list[float], at: list[float]) -> bool:
    """Do the places run up in step with the values?"""
    if len(set(vals)) < len(vals) or at[-1] <= at[0] or vals[-1] <= vals[0]:
        return False
    k = (at[-1] - at[0]) / (vals[-1] - vals[0])
    step = (at[-1] - at[0]) / (len(at) - 1)
    return all(abs(at[0] + k * (v - vals[0]) - a) <= _EVEN_FRAC * step for v, a in zip(vals, at))


def _runs(items: list[Text], k: int, edge: int, least: int) -> list[list[Text]]:
    """The labels of one size whose `edge` sides are level, `least` or
    more, in order along k (0: rows, 1: columns), in step with their
    values."""
    groups: list[list[Text]] = []
    for t in sorted(items, key=lambda t: t.bbox[edge]):
        if groups and abs(groups[-1][0].bbox[edge] - t.bbox[edge]) <= _FLUSH_PT and \
                abs(groups[-1][0].size - t.size) <= _SIZE_PT:
            groups[-1].append(t)
        else:
            groups.append([t])
    out = []
    for g in groups:
        g.sort(key=lambda t: t.center[k])
        if len(g) >= least and _evenly([float(t.value or 0.0) for t in g], [t.center[k] for t in g]):
            out.append(g)
    return out


def _marks(s: AxisSearch, left: float, foot: float) -> list[Box]:
    """The small shapes right of `left` and above `foot`."""
    boxes: Sequence[Box] = [path_bbox(p) for p in s.paths if p.fill or p.stroke]
    return [b for b in boxes if _MARK_MIN_PT <= width(b) <= _MARK_MAX_PT and _MARK_MIN_PT <= height(b) <= _MARK_MAX_PT and
            mid_x(b) > left and mid_y(b) > foot]


def _drawn(s: AxisSearch, left: float, foot: float, row: list[Text], col: list[Text]) -> list[Box]:
    """A line or a band of its own colour that runs along most of the row
    of numbers and up a good part of the column, in their corner (base R's
    line in a band, no axis drawn: background-band-base-r-tikz-83f1, pdf-
    stress)."""
    out = []
    for p in s.paths:
        rgb = p.fill_rgb if p.fill else p.stroke_rgb if p.stroke else None
        if rgb is None or max(rgb) - min(rgb) < _DRAWN_COLOUR:
            continue
        b = path_bbox(p)
        if b[0] > left and b[1] > foot and width(b) >= _DRAWN_WIDE * (row[-1].center[0] - row[0].center[0]) and \
                height(b) >= _DRAWN_TALL * (col[-1].center[1] - col[0].center[1]) and \
                b[2] <= row[-1].bbox[2] + _CORNER_EMS * row[-1].size:
            out.append(b)
    return out


def detect_bare_label_axes(s: AxisSearch) -> None:
    """On a page with no axis found, or none but the column's: one column of numbers and one row of
    numbers starting right of it and just below its foot, all in one size
    and none between them, each in step with its values, and three points
    or more, or a line or band, in the corner they make (stress-ggplot-
    labels-alone: ggplot2's theme with axis lines, ticks, grid and panel
    blank).  The scales stand
    on lines just clear of the labels, meeting at the corner."""
    # (or only the column's own scale, by ticks of no length: base R's
    # axis(lwd = 0), stress-base-r-labels-alone)
    if len(s.axes) > 1 or any(a["orient"] != "y" or a["has_line"] for a in s.axes):
        return
    numbers = [t for t in s.numeric if not t.rotated and t.month is None and t.value is not None]
    cols, rows = _runs(numbers, 1, 2, _COLUMN_MIN), _runs(numbers, 0, 1, _ROW_MIN)
    if len(cols) != 1 or not rows:
        return
    col = cols[0]
    size = median([t.size for t in col])
    right, low = col[0].bbox[2], col[0].bbox[1]
    under = [r for r in rows if abs(r[0].size - size) <= _SIZE_PT and r[0].center[0] > right and
             0 < low - r[0].bbox[3] <= _CORNER_EMS * size]
    if len(under) != 1 or len(numbers) != len(col) + len(under[0]):
        return
    row = under[0]
    x, y = right + _LINE_EMS * size, max(t.bbox[3] for t in row) + _LINE_EMS * size
    marks = _marks(s, x, y)
    if len(marks) < _MARKS_MIN and not (marks := _drawn(s, x, y, row, col)):
        return
    top = max([col[-1].bbox[3]] + [b[3] for b in marks])
    end = max([row[-1].bbox[2]] + [b[2] for b in marks])
    if s.axes and {id(t) for t in col} != {id(t) for _c, t in s.axes[0].get("labels") or ()}:
        return
    trial: list[Axis] = []
    if label_ticks_axis("y", Line(y, top, x), s.numeric, trial, s.debug, page=s.page) and \
            label_ticks_axis("x", Line(x, end, y), s.numeric, trial, s.debug, page=s.page):
        s.axes[:] = trial


_GROUND_WHITE = 0.99     # a white ground (matplotlib's axes patch), every channel 0.99 or more (1.0)
_GROUND_CLIP_PT = 0.5    # that something is clipped to: sides within 0.5 pt (pdf-stress seed 13, 7be5f26fd738: 0.0)
_GROUND_NEAR_PT = 1.0    # with no axis on its sides, within 1 pt


def detect_ground_label_axes(s: AxisSearch) -> None:
    """A plot's white ground, its marks clipped to it, with numbers along
    its foot and beside its left side, or its right: the scales stand on
    its sides (pdf-stress seed 13's 7be5f26fd738: matplotlib's histograms,
    four panels with no axis lines, ticks or grid).  Both scales must be
    read, each from three labels or more or from the panel labelled in its
    row or column, and the ground have no axis yet."""
    grounds = sorted({r["box"] for r in parts_of(s.page).rects if r["fill"] is not None and min(r["fill"]) >= _GROUND_WHITE and
                      not r["stroked"] and min(r["w"], r["h"]) >= FRAME_MIN_PT})
    if not grounds:
        return
    clips = {p.clip for p in s.paths if p.clip}
    read: dict[Box, list[Axis]] = {}
    for b in grounds:
        x0, y0, x1, y1 = b
        sides: list[tuple[Orient, Line]] = [("x", Line(x0, x1, y0)), ("y", Line(y0, y1, x0)), ("x", Line(x0, x1, y1)), ("y", Line(y0, y1, x1))]
        if not any(max(abs(u - v) for u, v in zip(b, c)) <= _GROUND_CLIP_PT for c in clips) or \
                any(axes_on(s.axes, k, ln, _GROUND_NEAR_PT) for k, ln in sides):
            continue
        found: list[Axis] = []
        for lines in (sides[:1], sides[1::2]):
            for k, line in lines:
                trial = [*s.axes, *found]
                if label_ticks_axis(k, line, s.numeric, trial, s.debug, page=s.page):
                    found = trial[len(s.axes):]
                    break
        read[b] = found
    # (a grid of them, the outer ones labelled only: matplotlib's sharex and
    # sharey - pdf-stress seed 13's 6ee5deb8ffbd, two rows of two)
    for b, found in read.items():
        bare = [q for q in read if q != b]
        have = {a["orient"] for a in found}
        for k, i in (("x", 0), ("y", 1)):
            if k in have:
                continue
            lent = [a for q in bare if abs(q[i] - b[i]) <= _GROUND_CLIP_PT and abs(q[i + 2] - b[i + 2]) <= _GROUND_CLIP_PT
                    for a in read[q] if a["orient"] == k and not a.get("shared")]
            if len(lent) == 1:
                # (on the side the lender's stands on)
                q = next(q for q in bare if any(a is lent[0] for a in read[q]))
                side = 1 - i if abs(lent[0]["pos"] - q[1 - i]) <= _GROUND_NEAR_PT else 3 - i
                found.append(unlabelled_copy(lent[0], b[side]))
    for found in read.values():
        if {a["orient"] for a in found} == {"x", "y"}:
            s.axes += found
