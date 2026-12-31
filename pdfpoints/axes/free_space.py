"""Facets of free space (ggplot2's facet_grid(space = "free")): a column of
panels each as high as it has categories, or a row of them each as wide, a
grey strip as long against the side of each naming it (the user's
gg-free-space-facets, fifteen makes of car, one to six models each, and
gg-free-space-turned-names, the same turned: a lattice each, whatever the
panels' heights).  A panel of one category has one tick, too few for the
other ways of finding an axis.
"""

from __future__ import annotations

import operator
import sys
from typing import TYPE_CHECKING

from ..model import Box, Line, Orient, Text, is_nominal
from ..panel_grid import lend_scales
from ..parts import parts_of
from ..spatial import SortedIndex
from ..text.labels import label_anchor
from .build import axes_from_group
from .group_tools import FRAME_MIN_PT, label_tick_group
from .lone_names import one_name

if TYPE_CHECKING:
    from . import AxisSearch

_STRIP_GREY = (0.5, 0.96)   # a strip's ground (ggplot2's grey85: 0.85)
_SIDE_PT = 0.6              # strip and panel side by side, from and to the same places, within 0.6 pt (0.01)
_PANELS_MIN = 3             # three panels or more (15)
_STRIPS_MAX = 500           # a page of more grey boxes is a picture (ESEUR-030; gg-free-space-facets: 15)
_LONGER = 2.0               # a panel twice as long as its strip is thick or more (6.5)
_UNLIKE = 1.2               # of unlike heights: the highest 1.2 times the lowest or more (5.2)
_NAME_EMS = 1.5             # a name ending within 1.5 of its size of the panel (0.6)
_TICK_OFF_EMS = 0.6         # its tick within 0.6 of its size of its middle (0.0)
_TICK_PT = 8.0              # a tick 8 pt long or less (2.7)

FreePanel = tuple[Box, Orient, str]     # a panel, the way its strip names it ("y" beside it, "x" over it), its strip's name


def detect_free_space_axes(s: AxisSearch) -> None:
    """The panels of facets of free space, each with the name on its strip
    (page.axis_facts.free_panels), and the axes of those of one category."""
    found: list[FreePanel] = []
    rects = [(r.box, r.fill) for r in parts_of(s.page).rects]
    strips = sorted({b for b, fill in rects if fill is not None and _STRIP_GREY[0] <= min(fill) and max(fill) <= _STRIP_GREY[1]})
    if not _PANELS_MIN <= len(strips) <= _STRIPS_MAX:
        return
    # (as drawn: names wider than their strips run into each other once
    # words are joined, "hyundai" and "jeep")
    words: list[tuple[str, float, float]] = []
    for t in s.page.drawn.texts:
        if t.text.strip():
            up = t.up or (0.0, 0.0)
            # (its middle; of one cut off at its strip's side, "land" of
            # "land rover", the middle of the window it is drawn in)
            x, y = (t.p0[0] + t.p1[0] + up[0]) / 2, (t.p0[1] + t.p1[1] + up[1]) / 2
            if t.clip is not None and t.clip[2] - t.clip[0] < abs(t.p1[0] - t.p0[0]) + t.size:
                x = (t.clip[0] + t.clip[2]) / 2
            words.append((t.text.strip(), x, y))
    # (ac: the way the panels follow each other; al: the way they are long)
    for way, ac in (("y", 1), ("x", 0)):
        al = 1 - ac
        named: list[tuple[Box, str]] = []
        # (by the place of the side the strip stands on: ESEUR-030's
        # 189 000 little rectangles)
        ends = SortedIndex([p for p, _f in rects if p[al + 2] - p[al] >= FRAME_MIN_PT], key=operator.itemgetter(al + 2))
        for b in strips:
            name = " ".join(w for w, x, y in words if b[0] < x < b[2] and b[1] < y < b[3])
            panel = name and next((p for p in ends.between(b[al] - _SIDE_PT, b[al] + _SIDE_PT) if abs(p[ac] - b[ac]) <= _SIDE_PT and
                          abs(p[ac + 2] - b[ac + 2]) <= _SIDE_PT and p[al + 2] - p[al] >= _LONGER * (b[al + 2] - b[al])), None)
            if panel and name:
                named.append((panel, name))
        long = [(p, name) for p, name in named if abs(p[al] - named[0][0][al]) <= _SIDE_PT and abs(p[al + 2] - named[0][0][al + 2]) <= _SIDE_PT]
        sizes = [p[ac + 2] - p[ac] for p, _name in long]
        if len(long) < _PANELS_MIN or len({name for _p, name in long}) < len(long) or max(sizes) < _UNLIKE * min(sizes):
            continue
        orient: Orient = "y" if way == "y" else "x"
        found += [(p, orient, name) for p, name in long]
        for p, _name in long:
            _one_category(s, p, orient)
    s.page.axis_facts.free_panels = found
    if s.debug and found:
        print(f"[debug] page {s.page.number} facets of free space: {[name for _p, _w, name in found]}", file=sys.stderr)


def _one_category(s: AxisSearch, p: Box, orient: Orient) -> None:
    """The category axis of panel p where it has one name, and none yet."""
    ac, al = (1, 0) if orient == "y" else (0, 1)
    if any(a["orient"] == orient and abs(a["pos"] - p[al]) <= _SIDE_PT and a["lo"] < p[ac + 2] and p[ac] < a["hi"] for a in s.axes):
        return
    names = [t for t in s.page.text_facts.nominal_labels if isinstance(t, Text) and p[ac] < label_anchor(t, orient, p[al]) < p[ac + 2] and
             -_SIDE_PT <= p[al] - t.bbox[al + 2] <= _NAME_EMS * t.size]
    if len(names) != 1:
        return
    t = names[0]
    at = label_anchor(t, orient, p[al])
    ticks = [ln for ln in (s.hs_open if orient == "y" else s.vs_open) if abs(ln[1] - p[al]) <= _SIDE_PT and ln[1] - ln[0] <= _TICK_PT and
             abs(ln[2] - at) <= _TICK_OFF_EMS * t.size]
    if not ticks:
        return
    line = Line(p[ac], p[ac + 2], p[al])
    axes_from_group(one_name(line, min(ticks, key=lambda ln: abs(ln[2] - at))[2], t), orient, line, [], s.axes, s.debug, page=s.page)


_LOW_PT = (8.0, 30.0)       # a row of strips over panels lower than a frame (FRAME_MIN_PT): 8 to 30 pt (Story_Points_Changes_in_Agile-050: 15.5)
_LOW_LONGER = 1.5           # yet 1.5 times as high as their strips or more (2.5)
_LINE_LEFT_PT = 3.0         # their scale's line within 3 pt left of the first (0.0)
_NAMES_DOWN_EMS = 2.0       # their names from 2 of their size under them (0.6)


def detect_low_strip_rows(s: AxisSearch) -> None:
    """A row of low panels as wide as each other, each under a grey strip as
    wide naming it and over names of its own, one to each upright grid line,
    a scale at the left of the first for all (Story_Points_Changes_in_Agile-
    050: seven rows of ten or so numbered panels 15 pt high, one to nine
    box plots each; their strips' numbers passed for an x scale): the
    panels' axes, and their names (page.axis_facts.free_panels)."""
    rects = [(r.box, r.fill) for r in parts_of(s.page).rects if r.fill is not None and _STRIP_GREY[0] <= min(r.fill) and max(r.fill) <= _STRIP_GREY[1]]
    if not 2 * _PANELS_MIN <= len(rects) <= _STRIPS_MAX:
        return
    boxes = sorted({b for b, _f in rects})
    rows: dict[tuple[float, float], list[tuple[Box, Box]]] = {}
    for p in boxes:
        if not _LOW_PT[0] <= p[3] - p[1] < _LOW_PT[1]:
            continue
        over = next((b for b in boxes if abs(b[1] - p[3]) <= _SIDE_PT and abs(b[0] - p[0]) <= _SIDE_PT and abs(b[2] - p[2]) <= _SIDE_PT and
                     p[3] - p[1] >= _LOW_LONGER * (b[3] - b[1])), None)
        if over is not None:
            rows.setdefault((round(p[1]), round(p[3])), []).append((p, over))
    for row in rows.values():
        if len(row) < _PANELS_MIN or any(abs((p[2] - p[0]) - (row[0][0][2] - row[0][0][0])) > _SIDE_PT for p, _b in row):
            continue
        _low_row(s, sorted(row))


def _low_row(s: AxisSearch, row: list[tuple[Box, Box]]) -> None:
    """The axes of one row of low panels (detect_low_strip_rows)."""
    x0, y0, x1, y1 = row[0][0][0], row[0][0][1], row[-1][0][2], row[0][0][3]
    names = [[t for t in s.texts if b[0] < (t.bbox[0] + t.bbox[2]) / 2 < b[2] and b[1] < (t.bbox[1] + t.bbox[3]) / 2 < b[3]] for _p, b in row]
    scale = next((a for a in s.axes if a["orient"] == "y" and not is_nominal(a) and a["labels"] and y0 - 1 <= a["lo"] and a["hi"] <= y1 + 1 and
                  -1 <= x0 - a["pos"] <= _LINE_LEFT_PT), None)
    if scale is None or not all(names):
        return
    found = []
    for p, _b in row:
        lines = sorted({round(ln.pos, 2) for ln in s.vs_all if p[0] < ln.pos < p[2] and ln.lo <= y0 + 1 and ln.hi >= y1 - 1})
        under = sorted((t for t in s.texts if t.value is None and t.text.strip() and p[0] < label_anchor(t, "x", y0) < p[2] + t.size / 2 and
                        0 <= y0 - t.bbox[3] <= _NAMES_DOWN_EMS * t.size), key=lambda t: label_anchor(t, "x", y0))
        if not lines or len(lines) != len(under):
            return
        found.append((p, lines, under))
    # (what was read along the row before: the strips' numbers as a scale)
    s.axes[:] = [a for a in s.axes if not (a["orient"] == "x" and a["lo"] < x1 and x0 < a["hi"] and y0 - 1 <= a["pos"] <= row[0][1][3] + 1)]
    scale["lo"], scale["hi"], scale["pos"] = y0, y1, x0
    for (p, lines, under), words in zip(found, names):
        line = Line(p[0], p[2], y0)
        g = label_tick_group(line, lines, under[0].size, extended=True)
        g["label_pairs"], g["two_known"], g["small_multiple"] = list(zip(lines, under)), True, True
        axes_from_group(g, "x", line, [], s.axes, s.debug, page=s.page)
        s.page.axis_facts.free_panels.append((p, "x", " ".join(t.text.strip() for t in words)))
    s.axes += [ln.axis for ln in lend_scales([scale], [(p[0], y0, p[2], y1) for p, _lines, _under in found], 1.0)]
