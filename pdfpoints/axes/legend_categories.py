"""Category x axes named by a legend: bar charts with no x axis line and no
x labels, each bar a category of its own colour, named by the legend entry
of that colour.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from ..geometry import median, mid_y, union_box
from ..model import RGB, Axis, Label, Line, RectPart, Text, above_0, text_copy, text_of
from ..parts import filled_rects
from .build import axes_from_group
from .group_tools import label_tick_group, zero_lines

if TYPE_CHECKING:
    from . import AxisSearch

_LEGCAT_BASE_PT = 0.75   # bars stand on the zero line within 0.75 pt
_LEGCAT_BARS_MIN = 2     # two bars or more
_LEGCAT_MIN_PT = 0.1     # a bar taller than 0.1 pt (a count of 1 may be half a point)
_LEGCAT_SWATCH_EMS = 2.2  # a legend swatch no larger than 2.2 font sizes
# (matplotlib's patches are 2 font sizes long, as drawn just over:
# 2604.20779v1-029's 11.817 pt beside 5.908 pt words)
_LEGCAT_GAP_EMS = 1.5    # its text starting within 1.5 font sizes to its right
_LEGCAT_LEVEL_EMS = 0.6  # level with it within 0.6 of a font size
_LEGCAT_WORD_EMS = 1.0   # words of one entry no more than a font size apart
_LEGCAT_BELOW_PT = 80    # the legend below the zero line, within 80 pt
_LEGCAT_SIDE_FRAC = 0.25  # and starting no more than a quarter of the chart's width to its side
_LEGBOX_WHISKER_PT = 0.75  # a box's whisker: a vertical stroke at its middle, from its top or bottom within 0.75 pt
_LEGBOX_ROW_PT = 1.0     # charts of a row: y axes of one extent within 1 pt


def detect_legend_category_axes(s: AxisSearch) -> None:
    """Category x axes named by a legend (2408.10327v1-008: four survey bar
    charts drawn with no axis lines, only grid lines and the numbers up the
    side; each bar a colour of its own, named by the entry of that colour
    in the legend under the chart, a count printed over each).  For a y
    axis with a linear scale and no x axis on its zero line: the filled
    rectangles standing on that line within the grid's width are the bars,
    two or more of different colours; each must match a legend swatch (a
    small filled square of its colour, below the line, a line of text just
    to its right).  The zero line becomes a category x axis, a category at
    each bar's middle named by its legend entry."""
    axes, debug, page = s.axes, s.debug, s.page
    rects = filled_rects(page)
    for ya, y0 in zero_lines(axes):
        if not ya["lo"] - _LEGCAT_BASE_PT <= y0 <= ya["hi"] + _LEGCAT_BASE_PT:
            continue
        if any(a["orient"] == "x" and abs(a["pos"] - y0) <= _LEGCAT_BASE_PT and
               a["lo"] - 1 <= ya["pos"] <= a["hi"] + 1 for a in axes):
            continue
        if _legend_boxes(s, ya, rects):
            continue
        # the zero line: the grid line there, starting at the axis
        lines = [(lo, hi) for lo, hi, p in s.hs_lines if abs(p - y0) <= _LEGCAT_BASE_PT and
                 abs(lo - ya["pos"]) <= 2 * _LEGCAT_BASE_PT]
        if not lines:
            continue
        lo, hi = max(lines, key=lambda ln: ln[1] - ln[0])
        bars = [r for r in rects if abs(r["box"][1] - y0) <= _LEGCAT_BASE_PT and r["h"] > _LEGCAT_MIN_PT
                and lo - 1 <= r["box"][0] and r["box"][2] <= hi + 1 and r["w"] < 0.5 * (hi - lo)]
        bars.sort(key=lambda r: r["cx"])
        if len(bars) < _LEGCAT_BARS_MIN or len({r["path"].fill_rgb for r in bars}) < len(bars):
            continue
        pairs: list[tuple[float, Label]] = []
        for b in bars:
            entry = _legend_entry(s, rects, b["fill"] or (0.0, 0.0, 0.0), y0, lo, hi) or \
                _side_entry(s, rects, b, ya)
            if entry is None:
                break
            pairs.append((b["cx"], entry))
        else:
            line = Line(lo, hi, y0)
            size = median(e.size for _, e in pairs)
            zeros = _bars_of_zero(s, rects, bars, pairs, y0)
            pairs = sorted([*pairs, *((c, e) for c, e, _rgb in zeros)], key=lambda p: p[0])
            g = label_tick_group(line, [c for c, _ in pairs], size, extended=True)
            g["label_pairs"] = pairs
            if len(pairs) == 2:
                # (two bars named by the legend beside a small chart: boxer
                # 28, 22 pt wide)
                g["two_known"] = True
                g["small_multiple"] = True
            n0 = len(axes)
            if axes_from_group(g, "x", line, [], axes, debug, page=page):
                for a in axes[n0:]:
                    a["legend_names"] = True
                    if zeros:
                        a["zero_bars"] = [(c, rgb) for c, _e, rgb in zeros]
                if debug:
                    print(f"[debug] legend-named x-axis at y={y0:.2f}: {[text_of(e) for _, e in pairs]}",
                          file=sys.stderr)


_ZERO_STEP_FRAC = 0.05   # I4R-DP107-120: bars evenly spaced, a place left out, within 5% of their step (0.0002)
_ZERO_OVER_EMS = 1.0     # the "0.00" printed over the place, its foot within a font size of the zero line (0.61)
_ZERO_MIN = 3            # beside three bars or more (5)


def _bars_of_zero(s: AxisSearch, rects: list[RectPart], bars: list[RectPart], pairs: list[tuple[float, Label]],
                  y0: float) -> list[tuple[float, Text, RGB]]:
    """The bars of no height among a legend's bars, not drawn: [(place,
    legend entry, colour)].  Where the bars leave one place out of their
    even row, a nought is printed over it, and the legend has one entry
    more between those of its neighbours (I4R-DP107-120's "0.00" for "No
    intermediate data", the second of six)."""
    out: list[tuple[float, Text, RGB]] = []
    if len(bars) < _ZERO_MIN:
        return out
    step = min(b["cx"] - a["cx"] for a, b in zip(bars, bars[1:]))
    used = {r["path"].fill_rgb for r in bars}
    for a, b, (_ca, ea), (_cb, eb) in zip(bars, bars[1:], pairs, pairs[1:]):
        if abs(b["cx"] - a["cx"] - 2 * step) > _ZERO_STEP_FRAC * step:
            continue
        c = (a["cx"] + b["cx"]) / 2
        if not any(t.value == 0 and abs(t.center[0] - c) <= _ZERO_STEP_FRAC * step and
                   0 <= t.bbox[1] - y0 <= _ZERO_OVER_EMS * t.size for t in s.texts):
            continue
        lo, hi = sorted((mid_y(ea.bbox), mid_y(eb.bbox)))
        for r in rects:
            rgb = r["path"].fill_rgb
            if rgb is None or rgb in used or not lo < r["cy"] < hi or r["w"] >= a["w"]:
                continue
            words = [t for t in s.texts if t.text.strip() and abs(mid_y(t.bbox) - r["cy"]) <= _LEGCAT_LEVEL_EMS * t.size and
                     abs(t.bbox[0] - ea.bbox[0]) <= 1.0 and 0 <= t.bbox[0] - r["box"][2] <= _LEGCAT_GAP_EMS * t.size]
            if len(words) == 1:
                out.append((c, words[0], rgb))
                used.add(rgb)
                break
    return out


def _legend_boxes(s: AxisSearch, ya: Axis, rects: list[RectPart]) -> bool:
    """Box plots named by a legend (2604.20779v1-029: four box plots side
    by side, no x labels, each box a colour of its own named by the one
    legend under the row).  The x axis is the frame line at the y axis's
    foot, starting at it, with no x axis on it already; the boxes are the
    filled rectangles over that line within its width, each of its own
    colour and with a whisker (a vertical stroke at its middle leaving its
    top or bottom).  The legend may lie under the whole row of charts (y
    axes of the same extent): its swatches are sought within the row's
    width."""
    axes, debug, page = s.axes, s.debug, s.page
    y0 = ya["lo"]
    if any(a["orient"] == "x" and abs(a["pos"] - y0) <= _LEGCAT_BASE_PT and
           a["lo"] - 1 <= ya["pos"] <= a["hi"] + 1 for a in axes):
        return False
    lines = [(lo, hi) for lo, hi, p in s.hs_lines if abs(p - y0) <= _LEGCAT_BASE_PT and
             abs(lo - ya["pos"]) <= 2 * _LEGCAT_BASE_PT]
    if not lines:
        return False
    lo, hi = max(lines, key=lambda ln: ln[1] - ln[0])

    def whisker(r: RectPart) -> bool:
        t = _LEGBOX_WHISKER_PT
        return any(abs(p - r["cx"]) <= t and (abs(a - r["box"][3]) <= t or abs(b - r["box"][1]) <= t) and b - a > t
                   for a, b, p in s.vs_all)
    boxes = [r for r in rects if r["box"][1] >= y0 - _LEGCAT_BASE_PT and r["box"][3] <= ya["hi"] + _LEGCAT_BASE_PT
             and lo - 1 <= r["box"][0] and r["box"][2] <= hi + 1 and r["h"] > _LEGCAT_MIN_PT
             and r["w"] < 0.5 * (hi - lo)]
    boxes.sort(key=lambda r: r["cx"])
    if len(boxes) < _LEGCAT_BARS_MIN or len({r["path"].fill_rgb for r in boxes}) < len(boxes) or \
            not all(whisker(r) for r in boxes):
        return False
    row = [a for a in axes if a["orient"] == "y" and abs(a["lo"] - ya["lo"]) <= _LEGBOX_ROW_PT and
           abs(a["hi"] - ya["hi"]) <= _LEGBOX_ROW_PT]
    rlo, rhi = min([lo] + [a["pos"] for a in row]), max([hi] + [a["pos"] for a in row])
    rhi = max(rhi, hi + (rhi - rlo > hi - lo) * (hi - lo))   # (the last chart's own width)
    pairs: list[tuple[float, Label]] = []
    for b in boxes:
        entry = _legend_entry(s, rects, b["fill"] or (0.0, 0.0, 0.0), y0, rlo, rhi)
        if entry is None:
            return False
        pairs.append((b["cx"], entry))
    line = Line(lo, hi, y0)
    size = median(e.size for _, e in pairs)
    g = label_tick_group(line, [c for c, _ in pairs], size, extended=True)
    g["label_pairs"] = pairs
    n0 = len(axes)
    if not axes_from_group(g, "x", line, [], axes, debug, page=page):
        return False
    for a in axes[n0:]:
        a["legend_names"] = True
    if debug:
        print(f"[debug] legend-named x-axis under boxes at y={y0:.2f}: {[text_of(e) for _, e in pairs]}",
              file=sys.stderr)
    return True


_SIDE_LINE_EMS = 0.6   # a line of a side entry: its middle within the swatch's height, 0.6 font sizes slack
_SIDE_GAP_EMS = 1.5    # ending (or starting) within 1.5 font sizes of the swatch
_SIDE_LEADING = 1.6    # lines of one name no more than 1.6 font sizes apart


def _side_entry(s: AxisSearch, rects: list[RectPart], bar: RectPart, ya: Axis) -> Text | None:
    """The legend entry of a bar's colour beside its chart, left of the y
    axis or right of the bars: a filled box of that colour (not the bar),
    within the y axis's height, no larger than the bar is wide twice over,
    and the lines of words just left (or right) of it, level with it, read
    top to bottom as one name (boxer 28: two bars, the legend left of the
    y axis title, "Intra-domain" over "Hoxb cluster" left of each swatch)."""
    rgb = bar["path"].fill_rgb
    found: list[tuple[float, Text]] = []
    for r in rects:
        if r is bar or r["path"].fill_rgb != rgb or not (ya["lo"] - 1 <= r["cy"] <= ya["hi"] + 1):
            continue
        if not (r["box"][2] <= ya["pos"] or r["box"][0] >= bar["box"][2]) or \
                max(r["w"], r["h"]) > 2 * max(bar["w"], 1.0):
            continue
        for side in (-1, 1):
            lines = []
            for tx in s.texts:
                b = tx.bbox
                size = tx.size
                if not tx.text.strip() or tx.rotated:
                    continue
                mid = mid_y(b)
                if not r["box"][1] - _SIDE_LINE_EMS * size <= mid <= r["box"][3] + _SIDE_LINE_EMS * size:
                    continue
                gap = r["box"][0] - b[2] if side < 0 else b[0] - r["box"][2]
                if -0.5 <= gap <= _SIDE_GAP_EMS * size:
                    lines.append(tx)
            if not lines:
                continue
            lines.sort(key=lambda t: -t.bbox[3])
            size = above_0(median(t.size for t in lines))
            if any(a.bbox[1] - b.bbox[3] > _SIDE_LEADING * size for a, b in zip(lines, lines[1:])):
                continue
            box = union_box(t.bbox for t in lines)
            name = " ".join(t.text.strip() for t in lines)
            found.append((abs(r["cy"] - bar["cy"]),
                          text_copy(lines[0], text=name, bbox=box, value=None, size=size, center=((box[0] + box[2]) / 2, (box[1] + box[3]) / 2), parts=lines)))
            break
    return min(found, key=lambda f: f[0])[1] if found else None


def _legend_entry(s: AxisSearch, rects: list[RectPart], rgb: RGB, y0: float, lo: float, hi: float) -> Text | None:
    """The legend entry of a colour under a chart: a small filled square of
    that colour below the zero line, within the chart's width, and the line
    of words just to its right (as one text item)."""
    found: list[tuple[tuple, Text]] = []
    for r in rects:
        if r["path"].fill_rgb != rgb or r["box"][3] > y0 or y0 - r["box"][3] > _LEGCAT_BELOW_PT:
            continue
        # (under the chart: the legend may start left of the grid; of the
        # swatches of a colour, the nearest - neighbouring charts' legends
        # use the same colours)
        if max(lo - r["box"][0], r["box"][0] - hi, 0.0) > _LEGCAT_SIDE_FRAC * (hi - lo):
            continue
        words = []
        for tx in s.texts:
            b = tx.bbox
            size = tx.size
            if max(r["w"], r["h"]) > _LEGCAT_SWATCH_EMS * size or not tx.text.strip():
                continue
            if abs(mid_y(b) - r["cy"]) <= _LEGCAT_LEVEL_EMS * size and b[0] >= r["box"][2] - 0.5:
                words.append(tx)
        words.sort(key=lambda t: t.bbox[0])
        if not words or words[0].bbox[0] - r["box"][2] > _LEGCAT_GAP_EMS * words[0].size:
            continue
        line: list[Text] = [words[0]]
        for w in words[1:]:
            if w.bbox[0] - line[-1].bbox[2] > _LEGCAT_WORD_EMS * w.size:
                break
            line.append(w)
        b = (line[0].bbox[0], min(w.bbox[1] for w in line), line[-1].bbox[2], max(w.bbox[3] for w in line))
        name = " ".join(w.text.strip() for w in line)
        # (the entry lying most under the chart, then the nearest below it:
        # 2408.10327v1-008's legends start left of their grids, the next
        # chart's legend as far to the right)
        over = min(b[2], hi) - max(r["box"][0], lo)
        found.append(((-over, y0 - r["box"][3]),
                      text_copy(line[0], text=name, bbox=b, value=None, size=above_0(median(w.size for w in line)), center=((b[0] + b[2]) / 2, (b[1] + b[3]) / 2), parts=line)))
    return min(found, key=lambda f: f[0])[1] if found else None
