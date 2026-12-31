"""Grids of panels drawn with grid lines only, one category to a panel: a
single upright grid line up the middle of each, its name under the column.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from ..geometry import mid_x, path_bbox, rect_of
from ..model import Axis, Box, Line, Orient, Text, TickGroup
from ..panel_grid import at_side, lend_scales
from ..parts import parts_of
from ..spatial import SortedIndex
from ..text.label_lines import joined_word_runs
from ..text.labels import label_anchor
from .build import axes_from_group
from .group_tools import FRAME_MIN_PT, label_tick_group, labels_in_use

if TYPE_CHECKING:
    from . import AxisSearch

_LONE_PT = 0.5          # pdf-stress seed 18, 2662ba303294: the line up the panel's middle within 0.5 pt (0.0)
_LONE_LEVELS = 2        # crossed by two level lines or more (3)
_LONE_COLUMNS = 2       # panels side by side: two or more (3)
_LONE_GAP_EMS = 1.5     # the name under the lowest panel by up to one and a half of its size (0.5)
_LONE_OFF_EMS = 0.6     # pointing at the line within 0.6 of its size (0.35)


def detect_lone_name_axes(s: AxisSearch) -> None:
    """Panels of grid lines alone, a single upright one up the middle of
    each: one category, named under the column (pdf-stress seed 18's
    2662ba303294: ggplot2's 3 x 3 violins, "0 to 0.5" under each column;
    the strips' "P7", "P8" and "P9" over the row passed for the names)."""
    _on_own_grounds(s)
    _one_bar_sides(s)
    if any(a["orient"] == "x" and a["map"].get("kind") != "nominal" for a in s.axes):
        return
    panels = _panels(s)
    columns = sorted({round(p[1], 1) for p in panels})
    if len(columns) < _LONE_COLUMNS:
        return
    names: dict[float, Text] = {}
    for c in columns:
        foot = min(p[0][1] for p in panels if round(p[1], 1) == c)
        under = [t for t in s.texts if t.value is None and t.text.strip() and
                 0 < foot - t.bbox[3] <= _LONE_GAP_EMS * t.size and
                 abs(label_anchor(t, "x", foot) - c) <= _LONE_OFF_EMS * t.size]
        if len(under) != 1:
            return
        names[c] = under[0]
    # (names that are ticked categories already: the panels are the boxes
    # of a letter-value plot - pdf-stress seed 20's b03e1141313f)
    if {id(t) for t in names.values()} & labels_in_use(s.axes):
        return
    # (the strips over a row of panels, taken for its names)
    s.axes[:] = [a for a in s.axes if a["orient"] == "y" or not all(
        any(abs(t - c) <= _LONE_PT for c in columns) for t in a["tick_pos"] or [0.0])]
    # (each name and each scale is read once; the other panels share it)
    given: set[int] = set()
    scales = [a for a in s.axes if a["orient"] == "y" and a["map"].get("kind") != "nominal"]
    for box, at in sorted(panels, key=lambda p: p[0][1]):
        name = names[round(at, 1)]
        line = Line(box[0], box[2], box[1])
        n = len(s.axes)
        axes_from_group(one_name(line, at, name), "x", line, [], s.axes, s.debug, page=s.page)
        for i in range(n, len(s.axes)):
            s.axes[i]["from_labels"] = True
            if id(name) in given:
                s.axes[i] = at_side(s.axes[i], line.pos)
        given.add(id(name))
    for a in scales:
        row = [box for box, _at in panels if box[1] - _LONE_PT <= a["lo"] and a["hi"] <= box[3] + _LONE_PT]
        own = [box for box in row if box[0] - _LONE_PT <= a["pos"] <= box[2] + _LONE_PT]
        if len(own) != 1:
            continue
        # (each panel as high as its upright grid line)
        a["lo"], a["hi"] = own[0][1], own[0][3]
        s.axes += [ln.axis for ln in lend_scales([a], [(box[0], a["lo"], box[2], a["hi"]) for box in row], _LONE_PT)]
    if s.debug:
        print(f"[debug] one name under each column of panels: {[t.text for t in names.values()]}", file=sys.stderr)


_GROUND_LIGHT = 0.85     # a panel's ground: grey92 or so, not white (0.922)
_GROUND_PT = 1.0         # its foot on the axis within 1 pt
_SCALE_PT = 3.0          # its y scale's line within 3 pt of its side (1.1)
_CENTRED_FRAC = 0.05     # its one tick at its middle, within 5% of its width


def _on_own_grounds(s: AxisSearch) -> None:
    """A category axis whose ticks stand each at the middle of a grey ground
    of its own, each ground with a y scale of its own at its side: not one
    axis but a panel's one category each (2020-sbes-003: "Issues", "Bugs"
    and "Enhancements" under three ggplot2 violins side by side, their
    single ticks in one row)."""
    for a in list(s.axes):
        if a["orient"] != "x" or a["map"].get("kind") != "nominal" or len(a["ticks"]) < _LONE_COLUMNS or len(a["labels"]) != len(a["ticks"]):
            continue
        grounds = sorted({r for p in s.page.drawn.paths if p.fill and p.fill_rgb is not None and _GROUND_LIGHT <= min(p.fill_rgb) < 1.0
                          for sp in p.subpaths if (r := rect_of(sp)) is not None and r[2] - r[0] >= FRAME_MIN_PT and
                          r[3] - r[1] >= FRAME_MIN_PT and abs(r[1] - a["pos"]) <= _GROUND_PT})
        at = sorted(((c, t) for (c, _), t in a["labels"]), key=lambda e: e[0])
        if len(grounds) != len(at) or any(q[0] < p[2] for p, q in zip(grounds, grounds[1:])) or \
                any(abs(c - (r[0] + r[2]) / 2) > _CENTRED_FRAC * (r[2] - r[0]) for (c, _), r in zip(at, grounds)) or \
                not all(any(y["orient"] == "y" and y["map"].get("kind") != "nominal" and
                            abs(y["pos"] - r[0]) <= _SCALE_PT for y in s.axes) for r in grounds):
            continue
        s.axes[:] = [b for b in s.axes if b is not a]
        for (c, name), r in zip(at, grounds):
            if isinstance(name, Text):
                line = Line(r[0], r[2], a["pos"])
                n = len(s.axes)
                axes_from_group(one_name(line, c, name), "x", line, [], s.axes, s.debug, page=s.page)
                for b in s.axes[n:]:
                    b["from_labels"] = True


_BAR_TICK_PT = 8.0       # the side's one tick 8 pt long or less (2.9)
_BAR_ON_PT = 0.5         # ending on the frame's side, the bar centred on it, within 0.5 pt (0.0)
_BAR_THICK_FRAC = 0.3    # the bar 0.3 of the frame thick or more (0.75)
_BOX_THICK_FRAC = 0.1    # a box between whiskers 0.1 of it (matplotlib's lone box, stress-lone-box-ruled: 0.15)
_VIOLIN_SEGS = 20        # a violin's outline: 20 pieces or more (f7f2469bb5d9: 201)
_BOX_SEGS_MIN = 3        # a box: a closed outline of three pieces or more (2f0d7be9e89b: 10)
_BOXES_LOOKED = 200      # a page of more such outlines is no plot of one box
_MARGIN_FRAC = 0.05      # a plot's margin under its lowest mark: matplotlib's 5% (seed 24's 4ff240e3a50b)
_BAR_NAME_EMS = 1.5      # its name ends within 1.5 of its size of the tick (0.2)
_BAR_NAME_FAR_EMS = 3.0  # or within 3, nothing nearer (stress-lone-bar-ruled, base R: 2.5)


def _upright_line(s: AxisSearch, a: Axis, at: float) -> Line | None:
    """The upright grid line at x = `at` across all of y scale a."""
    return next((ln for ln in s.vs_all if abs(ln.pos - at) <= _BAR_ON_PT and ln.lo <= a["lo"] and ln.hi >= a["hi"]), None)


def _ruled_box(s: AxisSearch, a: Axis, shapes: list[Box]) -> list[Box]:
    """The plot of scale a drawn as level grid lines alone, all from and to
    the same places, up to its line's end or the top of a bar standing on
    it (pdf-stress seed 23's 602c9b17470b: a bar on four grid lines, higher
    than the last): [its box], or []."""
    # (or closed by lines at both its ends and one opposite: Asymptote's
    # frame, four lines - seed 24's d4ddf2387e7a)
    along, across = (s.hs_all, s.vs_all) if a["orient"] == "x" else (s.vs_all, s.hs_all)
    sides = [{(round(ln.lo, 1), round(ln.hi, 1)) for ln in across if abs(ln.pos - e) <= _BAR_ON_PT and ln.hi - ln.lo >= FRAME_MIN_PT and
              min(abs(ln.lo - a["pos"]), abs(ln.hi - a["pos"])) <= _BAR_ON_PT} for e in (a["lo"], a["hi"])]
    for lo, hi in sorted(sides[0] & sides[1]):
        far = hi if abs(lo - a["pos"]) <= abs(hi - a["pos"]) else lo
        if any(abs(ln.pos - far) <= _BAR_ON_PT and ln.lo <= a["lo"] + _BAR_ON_PT and ln.hi >= a["hi"] - _BAR_ON_PT for ln in along):
            return [(a["lo"], lo, a["hi"], hi) if a["orient"] == "x" else (lo, a["lo"], hi, a["hi"])]
    if a["orient"] != "y":
        return []
    # (the numbers at either side)
    ends = {(round(x0, 1), round(x1, 1)) for x0, x1, y in s.hs_all if x1 - x0 >= FRAME_MIN_PT and
            min(abs(x0 - a["pos"]), abs(x1 - a["pos"])) <= _BAR_TICK_PT and any(abs(y - t) <= _BAR_ON_PT for t in a["tick_pos"])}
    if len(ends) != 1:
        return []
    x0, x1 = next(iter(ends))
    # (one upright grid line, at the one category, runs from foot to top:
    # pgfplots' axis that starts below its lowest labelled line - stress-
    # lone-bar-upright)
    if (whole := _upright_line(s, a, (x0 + x1) / 2)) is not None:
        return [(x0, whole.lo, x1, whole.hi)]
    # (a box plot's whiskers past the outer grid lines: seaborn's one box
    # on a white grid, its lower whisker 23 pt under the lowest - seed 24's
    # 4ff240e3a50b)
    upright = SortedIndex(s.vs_all, key=lambda ln: ln.pos)
    whiskers = [ln for b in shapes if x0 <= b[0] and b[2] <= x1 and b[1] < a["hi"] and b[3] > a["lo"]
                for ln in upright.between(mid_x(b) - _BAR_ON_PT, mid_x(b) + _BAR_ON_PT)
                if min(abs(ln.lo - b[3]), abs(ln.hi - b[1])) <= _BAR_ON_PT and ln.hi - ln.lo > _BAR_TICK_PT]
    if whiskers and min(ln.lo for ln in whiskers) < a["lo"]:
        return [(x0, min(ln.lo for ln in whiskers), x1, max(a["hi"], *(ln.hi for ln in whiskers)))]
    return [(x0, a["lo"], x1, max([a["hi"], *(b[3] for b in shapes if x0 <= b[0] and b[2] <= x1 and abs(b[1] - a["lo"]) <= _BAR_ON_PT)]))]


def one_shapes(s: AxisSearch) -> tuple[list[Box], list[Box], set[Box]]:
    """The boxes of the coloured rectangles on the page, those of the
    violins (outlines of many pieces), and which of the first stand between
    whiskers."""
    rects = [r.box for r in parts_of(s.page).rects if r.filled and r.path.fill_rgb is not None and min(r.path.fill_rgb) < _GROUND_LIGHT]
    violins = [path_bbox(p) for p in s.page.drawn.paths if (p.fill or p.stroke) and len(p.subpaths) == 1 and
               len(p.subpaths[0].segs) >= _VIOLIN_SEGS]
    # (and the boxes of box plots, a whisker from the middle of each end:
    # lattice's one box with no tick - seed 24's 2f0d7be9e89b)
    boxes = [path_bbox(p) for p in s.page.drawn.paths if p.stroke and len(p.subpaths) == 1 and
             _BOX_SEGS_MIN <= len(p.subpaths[0].segs) < _VIOLIN_SEGS]
    whiskered: set[Box] = set()
    for b in boxes[:_BOXES_LOOKED]:
        mid = (b[0] + b[2]) / 2
        up = [ln for ln in s.vs_all if abs(ln.pos - mid) <= _BAR_ON_PT]
        if any(abs(ln.lo - b[3]) <= _BAR_ON_PT for ln in up) and any(abs(ln.hi - b[1]) <= _BAR_ON_PT for ln in up):
            rects.append(b)
            whiskered.add(b)
    return rects, violins, whiskered


def _one_bar_sides(s: AxisSearch) -> None:
    """Frames holding one bar or violin, a scale along it and one tick at most on
    the side the bar starts from: one category, named beside the tick, or
    the bar's middle, by a number too (pdf-stress seed 13's f3ffb5731d38:
    ggplot2's bar "1990" in a panel of its own; read as no graph, a y side
    with no scale; seed 23's 53dc864271f0, gnuplot's bar with no tick, and
    f7f2469bb5d9, seaborn's violin "2013" a panel)."""
    rects = parts_of(s.page).rects
    framed = sorted({r.box for r in rects if (r.filled or r.stroked) and min(r.w, r.h) >= FRAME_MIN_PT})
    bars, violins, whiskered = one_shapes(s)
    for a in [a for a in s.axes if a["map"].get("kind") != "nominal"]:
        # (al along the scale, ac across it: the bar's thickness)
        al, ac = (0, 1) if a["orient"] == "x" else (1, 0)
        ticks = [ln for ln in (s.hs_open if al == 0 else s.vs_open) if ln[1] - ln[0] <= _BAR_TICK_PT]
        other: Orient = "y" if al == 0 else "x"
        for b in [b for b in framed if abs(b[ac] - a["pos"]) <= _BAR_ON_PT and abs(b[al] - a["lo"]) <= _BAR_ON_PT and
                  abs(b[al + 2] - a["hi"]) <= _BAR_ON_PT] + _ruled_box(s, a, bars):
            if any(o["orient"] == other and o["lo"] < b[ac + 2] and b[ac] < o["hi"] and
                   b[al] - _BAR_ON_PT <= o["pos"] <= b[al + 2] + _BAR_ON_PT for o in s.axes):
                break
            on = {round(ln[2], 1): ln for ln in ticks if abs(ln[1] - b[al]) <= _BAR_ON_PT and b[ac] < ln[2] < b[ac + 2]}
            inside = [r for r in (bars + violins if on else bars) if b[ac] < r[ac] and r[ac + 2] < b[ac + 2] and b[al] - _BAR_ON_PT <= r[al] and r[al + 2] <= b[al + 2] + _BAR_ON_PT and
                      r[ac + 2] - r[ac] >= (_BOX_THICK_FRAC if r in whiskered else _BAR_THICK_FRAC) * (b[ac + 2] - b[ac])]
            if not inside or len(on) > 1:
                continue
            lo, _hi, at = next(iter(on.values())) if on else (b[al], b[al], (b[ac] + b[ac + 2]) / 2)
            if any(abs((r[ac] + r[ac + 2]) / 2 - at) > _BAR_ON_PT for r in inside):
                continue
            # (the plot's own margin under a whisker past the grid; an
            # upright grid line ends at the plot's foot)
            below = b[al] < a["lo"] - _BAR_ON_PT
            past = _MARGIN_FRAC * (b[al + 2] - b[al]) if below and (
                al == 0 or _upright_line(s, a, (b[ac] + b[ac + 2]) / 2) is None) else 0.0
            under = [t for t in s.texts if t.text.strip() and (al == 1 or not t.rotated) and
                     -_BAR_ON_PT <= lo - t.bbox[al + 2] <= _BAR_NAME_FAR_EMS * t.size + past and
                     (t.bbox[ac] < at < t.bbox[ac + 2] or t.rotated and abs(label_anchor(t, other, lo) - at) <= _LONE_OFF_EMS * t.size)]
            # (or, none so near, the first further off: base R sets names a
            # tick and a margin under the plot)
            names = [t for t in under if lo - t.bbox[al + 2] <= _BAR_NAME_EMS * t.size + past] or \
                [t for t in under if t.bbox[al + 2] >= max(u.bbox[al + 2] for u in under) - _BAR_ON_PT]
            # (a scale's description stands beside every panel: "Time (s)" in
            # seed 18's 0bea66188c4d; not a name over one)
            if len(names) != 1 or \
                    names[0].value is None and sum(1 for t in s.texts if t.text == names[0].text) > 1 and not (
                        below and any(0 < names[0].bbox[1] - t.bbox[3] <= _BAR_NAME_EMS * t.size and t.bbox[0] < at < t.bbox[2] for t in s.texts)):
                continue
            # (one word of it, the others set apart: lattice's name through
            # Ghostscript - seed 24's 05d9e99bb2bd, "with")
            name = next((t for t in joined_word_runs([t for t in s.page.text_facts.nominal_labels if al == 1 and not t.rotated and
                                                      abs(t.bbox[1] - names[0].bbox[1]) <= _BAR_ON_PT])
                         if isinstance(t, Text) and t.bbox[0] <= names[0].bbox[0] and names[0].bbox[2] <= t.bbox[2]), names[0])
            axes_from_group(one_name(Line(b[ac], b[ac + 2], b[al]), at, name), other, Line(b[ac], b[ac + 2], b[al]), [], s.axes,
                            s.debug, page=s.page)
            a["lo"], a["hi"] = min(a["lo"], b[al]), max(a["hi"], b[al + 2])
            break


def one_name(line: Line, at: float, name: Text) -> TickGroup:
    """The tick group of an axis of one category."""
    g = label_tick_group(line, [at], name.size, extended=True)
    g["label_pairs"] = [(at, name)]
    g["two_known"] = True
    g["small_multiple"] = True
    return g


def _panels(s: AxisSearch) -> list[tuple[Box, float]]:
    """The panels of level grid lines with one upright line up the middle:
    (box, the upright line's place)."""
    out: list[tuple[Box, float]] = []
    for lo, hi, x in s.vs_all:
        if hi - lo < FRAME_MIN_PT:
            continue
        levels = [ln for ln in s.hs_all if lo < ln[2] < hi and ln[0] < x < ln[1] and
                  abs((ln[0] + ln[1]) / 2 - x) <= _LONE_PT and ln[1] - ln[0] >= FRAME_MIN_PT]
        ends = {(round(ln[0], 1), round(ln[1], 1)) for ln in levels}
        if len({round(ln[2], 1) for ln in levels}) < _LONE_LEVELS or len(ends) != 1:
            continue
        x0, x1 = levels[0][0], levels[0][1]
        if any(v[2] != x and x0 - _LONE_PT <= v[2] <= x1 + _LONE_PT and v[0] < hi and v[1] > lo and
               v[1] - v[0] >= FRAME_MIN_PT for v in s.vs_all):
            continue
        box = (x0, lo, x1, hi)
        if box not in [b for b, _x in out]:
            out.append((box, x))
    return out
