"""Labels of groups of bars: a second row of labels along the x axis.

A bar chart may label its x axis twice (Memory_systems_cacheDRAMdisk-051):
the axis ticks carry one label each (the system bandwidth, 0.8 ... 25.6),
while each group of bars between them carries a name of its own (its
channel configuration, "1 chan x 1 byte", slanted under the axis labels in
the GCC and BZIP charts; "1 x 8-bit x 100 Mhz", slanted above the bars
inside the PERL chart).  Each bar is given its group's name ("x_group").
"""

from __future__ import annotations

import math
import re
from typing import cast

from ..geometry import median
from ..model import GraphGeometry, GraphText, Path, Symbol, Text, above_0, is_nominal
from ..parse import parse_range, shift_range_label

# the end of a slanted label that points at its group: 0.35 em up from the
# baseline (as for slanted category labels, labels.label_anchor)
_UP = 0.35


_GROUP_GAP = 1.5       # bars of one group: gaps under 1.5 median gaps
_GROUP_EDGE_PT = 0.01  # a bar in its group within 0.01 pt


def bar_groups(bars: list[Symbol]) -> list[tuple[float, float, list[Symbol]]]:
    """Bars side by side in groups: [(left edge, right edge, [bars])], left
    to right.  Bars whose centres lie closer than twice a bar's width (and
    than 1.5 times the usual spacing between neighbours) belong together;
    stacked segments share their bar's centre."""
    if not bars:
        return []
    w = median(b.size for b in bars)
    xs = sorted({round(b.cx, 2) for b in bars})
    gaps = [b - a for a, b in zip(xs, xs[1:])]
    if not gaps:
        return []
    cut = max(2.0 * w, _GROUP_GAP * median(gaps))
    runs, cur = [], [xs[0]]
    for x in xs[1:]:
        if x - cur[-1] > cut:
            runs.append(cur)
            cur = [x]
        else:
            cur.append(x)
    runs.append(cur)
    out = []
    for r in runs:
        lo, hi = r[0] - w / 2, r[-1] + w / 2
        out.append((lo, hi, [b for b in bars if lo - _GROUP_EDGE_PT <= b.cx <= hi + _GROUP_EDGE_PT]))
    return out


def _anchor(t: Text, below: bool) -> float:
    """Where along x a label points at its group: the middle of a level
    label; for a slanted or turned one, the middle of the end nearest the
    bars (its upper end under the axis, its lower end above the bars)."""
    if not t.rotated:
        return t.center[0]
    up = t.up or (0.0, 0.0)
    ends = [(p[0] + _UP * up[0], p[1] + _UP * up[1]) for p in (t.p0, t.p1)]
    end = max(ends, key=lambda e: e[1]) if below else min(ends, key=lambda e: e[1])
    return end[0]


_GROUPS_MIN = 3             # group labels need 3 groups or more
_GROUP_LABEL_MAX = 40       # a group label is at most 40 characters
_GROUP_LABEL_SIZE = 1.5     # and at most 1.5 times the tick labels' size
_GROUP_LABEL_BELOW_EMS = 8  # within 8 font sizes below the axis
_GROUP_ANGLE_DEG = 30       # labels of a row slanted alike within 30 degrees
_GROUP_REACH = 0.5          # a label within half the spacing of its group
_GROUP_FOUND = 0.6          # labels for 60% of the groups


def label_bar_groups(g: GraphGeometry, bars: list[Symbol], texts: list[Text]) -> int:
    """Name the groups of bars of graph g from a row of labels along its x
    axis that are not the axis's own labels: three or more texts (words,
    not bare numbers) of one kind - all level, or all slanted alike (within
    30 degrees) - each pointing at a different group of two or more bars,
    either under the plot (within 8 label sizes of its bottom) or inside it
    (where the tallest bars of a group may reach past its name).  Sets b["x_group"] on the bars of each named group.
    Returns the number of groups named."""
    groups = [gr for gr in bar_groups(bars) if len({round(b.cx, 2) for b in gr[2]}) >= 2]
    if len(groups) < _GROUPS_MIN:
        return 0
    m = g["x"]["map"]
    ncx = len({round(b.cx, 2) for b in bars})
    if m["kind"] == "nominal" and 2 * len(m["ticks"]) < ncx:
        # (categories naming groups of bars, not bars, each group holding
        # one or more: the words under them are a legend - 2411.16433v1-
        # 050's "Core", "Main Verb" under ACT, PASS, PO, DO)
        gap = min((b[0] - a[1] for a, b in zip(groups, groups[1:])), default=0.0)
        if all(any(lo - gap / 2 <= c <= hi + gap / 2 for c, _ in m["ticks"]) for lo, hi, _bs in groups):
            return 0
    # (each group already named by one category of its own: the words under
    # the axis are its title and the next graph's title - gordon_cpu-014's
    # pairs of bars, "Time since PC was purchased")
    if m["kind"] == "nominal" and all(sum(1 for c, _ in m["ticks"] if lo <= c <= hi) == 1 for lo, hi, _bs in groups):
        return 0
    x0, y0, x1, y1 = g["rect"]
    own = {id(tx) for a in ("x", "y") for _, tx in g[a]["labels"]}
    size = median([tx.size for a in ("x", "y") for _, tx in g[a]["labels"]]
                  or [above_0(1.0)])
    spacing = min(b[0] - a[1] for a, b in zip(groups, groups[1:]))
    cands = []
    for t in texts:
        s = t.text.strip()
        if not s or id(t) in own or len(s) > _GROUP_LABEL_MAX or t.value is not None or \
                not any(ch.isalpha() for ch in s):
            continue
        ts = t.size
        if ts > _GROUP_LABEL_SIZE * size:
            continue                                   # titles
        cy = t.center[1]
        below = cy < y0
        if below and cy < y0 - _GROUP_LABEL_BELOW_EMS * size:
            continue
        if not below and (cy > y1 or t.bbox[1] < min(b.foot() for b in bars if b.base is not None)):
            continue
        if not below and g["x"]["map"].get("kind") in ("linear", "log"):
            # (inside the plot of a histogram on a scale, words are its
            # legend and notes - 2607.25333v1-009's "median 9", "BFS (187)",
            # "Simulation (13)" - not names of groups of bars)
            continue
        a = _anchor(t, below)
        if not x0 - ts <= a <= x1 + ts:
            continue
        ang = abs(t.angle) % 180 if t.rotated else 0.0
        cands.append((a, below, ang, t))
    best: list[tuple[float, bool, float, Text]] = []
    for side in (True, False):
        for kind in ("level", "slanted"):
            row = [c for c in cands if c[1] == side and (c[2] == 0.0) == (kind == "level")]
            if kind == "slanted" and row:
                ma = median(c[2] for c in row)
                row = [c for c in row if abs(c[2] - ma) <= _GROUP_ANGLE_DEG]
            if len(row) > len(best):
                best = row
    if len(best) < _GROUPS_MIN:
        return 0
    # each label to the nearest group (by its anchor's distance from the
    # group's span), greedily, nearest first; within half the gap between
    # groups (or a label size)
    reach = max(_GROUP_REACH * spacing, size)
    pairs = []
    for a, _below, _ang, t in best:
        for k, (lo, hi, _bs) in enumerate(groups):
            d = max(lo - a, a - hi, 0.0)
            if d <= reach:
                pairs.append((d, k, id(t), t))
    pairs.sort(key=lambda p: (p[0], p[1]))
    used_g, used_t, got = set(), set(), {}
    for d, k, tid, t in pairs:
        if k in used_g or tid in used_t:
            continue
        used_g.add(k)
        used_t.add(tid)
        got[k] = t
    if len(got) < _GROUPS_MIN or len(got) < _GROUP_FOUND * len(best):
        return 0
    for k, t in got.items():
        name = " ".join(t.text.split())
        for b in groups[k][2]:
            b.x_group = name
    return len(got)


def group_categories(g: GraphGeometry, bars: list[Symbol]) -> None:
    """On a category x axis whose labels each stand for a set of groups of
    bars (Memory_systems_cacheDRAMdisk-051: a bandwidth centred under the
    one to eight channel configurations that give it), a group belongs to
    one category as a whole: between two neighbouring category labels the
    sets part at the widest gap between groups (a bar of the first group of
    a set may lie nearer the previous label than its own).  Sets
    b["slot"] (and its place along the axis) on every
    bar of such groups.  Only when there are more
    groups (of two or more bars) than categories."""
    m = g["x"]["map"]
    if m["kind"] != "nominal":
        return
    ticks = sorted(m["ticks"])
    groups = [gr for gr in bar_groups(bars) if len({round(b.cx, 2) for b in gr[2]}) >= 2]
    if len(ticks) < 2 or len(groups) <= len(ticks):
        return
    # (the first name on the first group, the groups evenly spaced: the
    # names of every k-th group, no set's - pdf-stress seed 18's
    # 9d9240aa72c0, 13 years under 25 pairs; unlabelled_groups)
    mids = [(lo + hi) / 2 for lo, hi, _bs in groups]
    step = (mids[-1] - mids[0]) / (len(mids) - 1)
    if abs(ticks[0][0] - mids[0]) <= _SLOT_ON_FRAC * step and \
            all(abs(q - p - step) <= _SLOT_WHOLE_FRAC * step for p, q in zip(mids, mids[1:])):
        return
    cuts = []
    for (ca, _), (cb, _) in zip(ticks, ticks[1:]):
        # gaps between consecutive groups lying between the two labels
        gaps = [(b[0] - a[1], (a[1] + b[0]) / 2) for a, b in zip(groups, groups[1:])
                if ca <= (a[1] + b[0]) / 2 <= cb and a[0] <= cb and b[1] >= ca]
        cuts.append(max(gaps)[1] if gaps else (ca + cb) / 2)
    for lo, hi, bs in groups:
        c = (lo + hi) / 2
        k = sum(1 for x in cuts if x < c)
        for b in bs:
            b.slot = (ticks[k][1], k)


_NUMBERED_ON_FRAC = 0.02  # a group's middle on its number's tick within 2% of the ticks' step (451eed63766a: 0.0)
_NUMBERED_MIN = 3         # three groups or more


def groups_on_numbers(g: GraphText, bars: list[Symbol]) -> None:
    """Groups of bars side by side, one colour each and the same colours in
    every group, each group's middle on the tick of a whole number and a
    group at every tick, the numbers one apart: years for categories, not
    a scale the bars stand on at 2012.83 and 2013.17 (pdf-stress seed 1's
    451eed63766a and 4ac3418fc0ba, gnuplot's clustered histograms).  Sets
    b["slot"], the number as written."""
    m = g["x"]["map"]
    if m["kind"] != "linear" or g["rot"] or any(b.slot is not None or b.horizontal for b in bars):
        return
    named = sorted((c, float(v), t.text.strip()) for (c, v), t in g["x"]["labels"] if t.text and not isinstance(v, str))
    if len(named) < _NUMBERED_MIN or len(named) != len(g["x"]["tick_pos"]) or \
            any(not v.is_integer() for _c, v, _n in named) or any(q[1] - p[1] != 1 for p, q in zip(named, named[1:])):
        return
    # (by the tick each is nearest)
    step = (named[-1][0] - named[0][0]) / (len(named) - 1)
    groups: dict[int, list[Symbol]] = {}
    for b in bars:
        groups.setdefault(round((b.cx - named[0][0]) / step), []).append(b)
    if set(groups) != set(range(len(named))):
        return
    rows = [sorted(gr, key=lambda b: b.cx) for _k, gr in sorted(groups.items())]
    colours = [b.rgb for b in rows[0]]
    if len(colours) < 2 or len(set(colours)) < len(colours) or any([b.rgb for b in r] != colours for r in rows) or \
            any(abs((r[0].cx + r[-1].cx) / 2 - c) > _NUMBERED_ON_FRAC * step for r, (c, _v, _n) in zip(rows, named)) or \
            any(q.cx - p.cx < p.size / 2 for r in rows for p, q in zip(r, r[1:])):
        return
    for k, r in enumerate(rows):
        for b in r:
            b.slot = (named[k][2], k)


_SKIP_STEP_FRAC = 0.2   # bars evenly spaced: steps within 20% of the mean
_SKIP_WHOLE_FRAC = 0.15  # the labels' spacing a whole number (2 or more) of steps, within 0.15
_SKIP_ON_FRAC = 0.25     # each label within a quarter step of a bar


def unlabelled_categories(g: GraphText, bars: list[Symbol]) -> None:
    """A category axis that names only every k-th bar (k = 2, 3, ...):
    bars of one colour, evenly spaced, the labels k steps apart with a bar
    at each.  Google Sheets leaves out the names of the bars between when
    there is no room for them all (Peruma_PhD-096: every second bar of
    Fig. 6.2 named, every third of Fig. 6.1).  The bars between are
    categories of their own whose names are not shown: their x is left
    empty rather than given the nearest name.  Sets b["slot"] (the name,
    or "", and the place along the axis) on every bar."""
    m = g["x"]["map"]
    if m["kind"] != "nominal" or g["rot"] or not bars or \
            any(b.slot is not None for b in bars):
        return
    ticks = sorted(m["ticks"])
    # (of one colour: the bars, or the lowest segment of each stack -
    # ESEUR-382's middle chart, 15 stacks of six parts, red at the foot of
    # each, every second named; one name left out beside the long
    # SPEC_CPU2006_FP)
    feet: dict[float, Symbol] = {}
    for b in bars:
        x = round(b.cx, 2)
        if x not in feet or b.foot(b.cy) < feet[x].foot(feet[x].cy):
            feet[x] = b
    if len(ticks) < 3 or len({b.rgb for b in feet.values()}) != 1:
        return
    xs = sorted({round(b.cx, 2) for b in bars})
    if len(xs) < 2 * len(ticks):
        return
    steps = [q - p for p, q in zip(xs, xs[1:])]
    # (the mean step: bars set on a grid of device pixels step unevenly,
    # 2.2 to 2.7 pt in Fig. 6.1, where three steps make 7.58 pt exactly)
    step = (xs[-1] - xs[0]) / (len(xs) - 1)
    if step <= 0 or any(abs(d - step) > _SKIP_STEP_FRAC * step for d in steps):
        return
    pitch = median([q[0] - p[0] for p, q in zip(ticks, ticks[1:])])
    k = round(pitch / step)
    if k < 2 or abs(pitch / step - k) > _SKIP_WHOLE_FRAC:
        return
    named = {}
    for c, name in ticks:
        x = min(xs, key=lambda v: abs(v - c))
        if abs(x - c) > _SKIP_ON_FRAC * step or x in named:
            return
        named[x] = name
    rank = {x: i for i, x in enumerate(xs)}
    for b in bars:
        x = round(b.cx, 2)
        b.slot = (named.get(x, ""), rank[x])


_SLOT_TOUCH_FRAC = 0.25  # bars of a group: apart by under a quarter of a bar width
_SLOT_ON_FRAC = 0.25     # a label within a quarter of a slot of a group's middle
_SLOT_WHOLE_FRAC = 0.15  # groups' spacings whole numbers of slots, within 0.15


def unlabelled_groups(g: GraphText, bars: list[Symbol]) -> None:
    """A category axis that names only every k-th group of bars (k = 2,
    3, ...): R leaves out labels that would overlap (boxer 29: ten pairs
    of bars, "[-Inf,0]", "(2,4]" ... "(14,16]" under every second pair).
    Groups are bars side by side, touching, each whole group the same
    colours in the same order; the groups stand on a grid of
    slots (the narrowest spacing of whole groups), each label at a slot's
    middle, the labels every k-th slot (one k of 2 or more).  Bars in a labelled slot take its label.  Bars in another slot
    take the range of its neighbour moved by whole bins when the labels
    are ranges stepping by their own width per slot ("(8,10]" between
    "(6,8]" and "(10,12]"), else no name (unlabelled_categories).  Sets
    b["slot"] (the category's name and place)."""
    m = g["x"]["map"]
    if m["kind"] != "nominal" or g["rot"] or len(bars) < 2 or \
            any(b.slot is not None for b in bars):
        return
    ticks = sorted(m["ticks"])
    if len(ticks) < 2:
        return
    bs = sorted(bars, key=lambda b: b.cx)
    groups = [[bs[0]]]
    for b in bs[1:]:
        p = groups[-1][-1]
        w = min(b.wide, p.wide)
        if abs(b.cx - p.cx) <= 0.01 or \
                (b.cx - b.wide / 2) - (p.cx + p.wide / 2) <= _SLOT_TOUCH_FRAC * w:
            groups[-1].append(b)
        else:
            groups.append([b])
    full = [gr for gr in groups if len({round(b.cx, 2) for b in gr}) >= 2]
    if len(full) < 2:
        return
    # (one bar of each series in every whole group, in one order: the
    # parts of a group of eight colours, three to a category, are no
    # groups - 2407.03385v3's page 16)
    if len({tuple(b.rgb for b in gr) for gr in full}) != 1:
        return
    cs = [(min(b.cx - b.wide / 2 for b in gr) + max(b.cx + b.wide / 2 for b in gr)) / 2
          for gr in full]
    step = min(q - p for p, q in zip(cs, cs[1:]))
    if step <= 0 or any(abs((q - p) / step - round((q - p) / step)) > _SLOT_WHOLE_FRAC for p, q in zip(cs, cs[1:])):
        return
    origin = cs[0]

    def slot(x: float) -> float:
        return (x - origin) / step
    named: dict[int, str] = {}
    for c, name in ticks:
        j = slot(c)
        if abs(j - round(j)) > _SLOT_ON_FRAC or round(j) in named:
            return
        named[round(j)] = name
    # (the labels every k-th slot, one k of 2 or more: groups of uneven
    # sizes all named - 2407.03385v3's page 16 - stand on no such grid)
    js = sorted(named)
    ks = {b - a for a, b in zip(js, js[1:])}
    if len(ks) != 1 or min(ks) < 2:
        return
    slots = {}
    for b in bars:
        j = slot(b.cx)
        if abs(j - round(j)) >= 0.5:
            return
        slots[id(b)] = round(j)
    if set(slots.values()) <= set(named):
        return                        # (every group named: no slot unlabelled)
    names = _slot_ranges(named, set(slots.values()))
    first = min(min(slots.values()), min(named))
    for b in bars:
        j = slots[id(b)]
        b.slot = (named.get(j, names.get(j, "")), j - first)


_ROW_EVEN_FRAC = 0.2    # stress-r-barh-beside: rows of lying bars evenly spaced within 20% (0)
_ROW_ON_FRAC = 0.25     # each name within a quarter of a step of its row's middle (0.02)
_ROWS_MIN = 3           # three rows or more (4)


def unlabelled_rows(g: GraphText, bars: list[Symbol]) -> None:
    """Rows of lying bars with no name of their own among named ones: base
    R's barplot(horiz = TRUE) leaves out names set along the axis that
    would run into each other (stress-r-barh-beside: "Alpha", "Beta",
    "Delta" beside four pairs).  Each is a category whose name is not
    shown: its y is left empty rather than given the nearest name.  The
    rows (bars touching are one row) must stand evenly, every name on one
    of its own."""
    ya = g["y"]
    lying = sorted((b for b in bars if b.horizontal), key=lambda b: b.cy)
    if not is_nominal(ya) or g["rot"] or not lying or len(lying) != len(bars):
        return
    m = ya["map"]
    rows: list[list[float]] = []
    for b in lying:
        lo, hi = b.cy - b.size / 2, b.cy + b.size / 2
        if rows and lo - rows[-1][1] <= _SLOT_TOUCH_FRAC * b.size / 2:
            rows[-1][1] = max(rows[-1][1], hi)
        else:
            rows.append([lo, hi])
    mids = [(lo + hi) / 2 for lo, hi in rows]
    if len(mids) < _ROWS_MIN or len(mids) <= len(m["ticks"]):
        return
    step = (mids[-1] - mids[0]) / (len(mids) - 1)
    if any(abs((q - p) - step) > _ROW_EVEN_FRAC * step for p, q in zip(mids, mids[1:])):
        return
    named: set[int] = set()
    for c, _name in m["ticks"]:
        k = min(range(len(mids)), key=lambda i: abs(mids[i] - c))
        if k in named or abs(mids[k] - c) > _ROW_ON_FRAC * step:
            return
        named.add(k)
    axis = ya.copy()
    ticks = sorted([*m["ticks"], *((c, "") for k, c in enumerate(mids) if k not in named)])
    named_map = m.copy()
    named_map["ticks"] = ticks
    axis["map"] = named_map
    g["y"] = axis


_WHOLE_NAME = r"[1-9]\d*"
_WHOLE_MIN = 3           # three names or more (pdf-stress seed 18, 9d9240aa72c0: 13)


def _slot_ranges(named: dict[int, str], slots: set[int]) -> dict[int, str]:
    """Names for the unlabelled slots when the labels are ranges whose
    finite ends step evenly by their own width per slot: the nearest
    finite label moved by the bins between.  Or when they are whole
    numbers, one more per slot."""
    whole = {j: int(name) for j, name in named.items() if re.fullmatch(_WHOLE_NAME, name)}
    if len(whole) == len(named) >= _WHOLE_MIN:
        # (whole numbers a unit to a slot, years: pdf-stress seed 18's
        # 9d9240aa72c0, 2005, 2007 ... 2029 under every second pair)
        first = min(whole)
        if all(v - whole[first] == j - first for j, v in whole.items()):
            return {j: str(whole[first] + j - first) for j in slots if j not in named}
        return {}
    finite = {}
    for j, name in named.items():
        r = parse_range(name)
        if r is not None and math.isfinite(r[0]) and math.isfinite(r[1]):
            finite[j] = r
    if len(finite) < 2:
        return {}
    js = sorted(finite)
    width = finite[js[0]][1] - finite[js[0]][0]
    per = (finite[js[-1]][0] - finite[js[0]][0]) / (js[-1] - js[0])
    if width <= 0 or abs(per - width) > 1e-9 * max(1.0, abs(width)) or any(
            abs(finite[j][0] - (finite[js[0]][0] + per * (j - js[0]))) > 1e-9 * max(1.0, abs(per)) or
            abs(finite[j][1] - finite[j][0] - width) > 1e-9 * max(1.0, abs(width)) for j in js):
        return {}
    out = {}
    for j in slots:
        if j in named:
            continue
        near = min(js, key=lambda q: abs(q - j))
        moved = shift_range_label(named[near], per * (j - near))
        if moved is not None:
            out[j] = moved
    return out


__all__ = ["bar_groups", "group_categories", "groups_on_numbers", "label_bar_groups", "unlabelled_categories", "unlabelled_groups"]


_DIVIDER_SPAN = 0.8      # a divider runs across 80% of the plot's height or more (Krueger_PhD-066: all of it)
_DIVIDER_OFF_PT = 1.0    # and stands off every category's place by 1 pt or more
_DIVIDER_ROW_EMS = 0.5   # group names on one row: centres level within half a size
_DIVIDER_REACH_EMS = 4   # within 4 font sizes under the plot (Krueger_PhD-066: 3.6; its caption 4.8)


def divider_groups(g: GraphGeometry, symbols: list[Symbol], paths: list[Path], texts: list[Text]) -> None:
    """Groups of categories parted by dashed upright lines across the plot,
    each named by a word under the category labels (Krueger_PhD-066's
    violins: "activities", "benefits" and "costs" under FD ... total, two
    dotted lines between them): the symbols of each group get its name
    ("x_group").  The dividers stand between categories (1 pt off each
    place or more) and run across 80% of the plot or more; every group has
    a name - the lowest word centred in its span, a word (no number), under
    the plot, the names level with each other and lower than every other
    word of their groups."""
    m = g["x"]["map"]
    if m.get("kind") != "nominal":
        return
    places = sorted(c for c, _ in cast("list[tuple[float, str]]", m.get("ticks") or []))
    x0, y0, x1, y1 = g["rect"]
    cuts = []
    for p in paths:
        if not p.stroke or not p.dash or len(p.subpaths) != 1 or len(p.subpaths[0].segs) != 1:
            continue
        (ax, ay), (bx, by) = p.subpaths[0].start, p.subpaths[0].segs[0][-1]
        if abs(ax - bx) > 0.1 or not x0 + _DIVIDER_OFF_PT < ax < x1 - _DIVIDER_OFF_PT:
            continue
        if min(ay, by) > y0 + (1 - _DIVIDER_SPAN) * (y1 - y0) or max(ay, by) < y1 - (1 - _DIVIDER_SPAN) * (y1 - y0):
            continue
        if any(abs(ax - c) < _DIVIDER_OFF_PT for c in places):
            continue
        cuts.append(ax)
    if not cuts:
        return
    edges = [x0] + sorted({round(c, 2) for c in cuts}) + [x1]
    names = []
    for lo, hi in zip(edges, edges[1:]):
        under = [t for t in texts if lo < t.center[0] < hi and t.bbox[3] < y0 and t.text.strip()
                 and not t.rotated and y0 - t.bbox[1] <= _DIVIDER_REACH_EMS * t.size]
        words = [t for t in under if t.value is None]
        if not words:
            return
        low = min(words, key=lambda t: t.center[1])
        size = low.size
        if any(t is not low and t.center[1] < low.center[1] + _DIVIDER_ROW_EMS * size for t in under):
            return
        names.append((lo, hi, low))
    ys = [t.center[1] for _, _, t in names]
    if max(ys) - min(ys) > _DIVIDER_ROW_EMS * names[0][2].size:
        return
    for s in symbols:
        for lo, hi, t in names:
            if lo < s.cx < hi:
                s.x_group = t.text.strip()
