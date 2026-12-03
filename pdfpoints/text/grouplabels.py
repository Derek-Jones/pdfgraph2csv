"""Labels of groups of bars: a second row of labels along the x axis.

A bar chart may label its x axis twice (Memory_systems_cacheDRAMdisk-051):
the axis ticks carry one label each (the system bandwidth, 0.8 ... 25.6),
while each group of bars between them carries a name of its own (its
channel configuration, "1 chan x 1 byte", slanted under the axis labels in
the GCC and BZIP charts; "1 x 8-bit x 100 Mhz", slanted above the bars
inside the PERL chart).  Each bar is given its group's name ("x_group").
"""

from __future__ import annotations

from ..geometry import median
from ..model import Graph, Symbol, Text

# the end of a slanted label that points at its group: 0.35 em up from the
# baseline (as for slanted category labels, labels.label_anchor)
_UP = 0.35


_GROUP_GAP = 1.5       # bars of one group: gaps under 1.5 median gaps
_GROUP_EDGE_PT = 0.01  # a bar in its group within 0.01 pt


def bar_groups(bars: list[Symbol]) -> list[tuple]:
    """Bars side by side in groups: [(left edge, right edge, [bars])], left
    to right.  Bars whose centres lie closer than twice a bar's width (and
    than 1.5 times the usual spacing between neighbours) belong together;
    stacked segments share their bar's centre."""
    if not bars:
        return []
    w = median(b["size"] for b in bars)
    xs = sorted({round(b["cx"], 2) for b in bars})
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
        out.append((lo, hi, [b for b in bars if lo - _GROUP_EDGE_PT <= b["cx"] <= hi + _GROUP_EDGE_PT]))
    return out


def _anchor(t: Text, below: bool) -> float:
    """Where along x a label points at its group: the middle of a level
    label; for a slanted or turned one, the middle of the end nearest the
    bars (its upper end under the axis, its lower end above the bars)."""
    if not t.get("rotated"):
        return t["center"][0]
    up = t.get("up") or (0.0, 0.0)
    ends = [(p[0] + _UP * up[0], p[1] + _UP * up[1]) for p in (t["p0"], t["p1"])]
    end = max(ends, key=lambda e: e[1]) if below else min(ends, key=lambda e: e[1])
    return end[0]


_GROUPS_MIN = 3             # group labels need 3 groups or more
_GROUP_LABEL_MAX = 40       # a group label is at most 40 characters
_GROUP_LABEL_SIZE = 1.5     # and at most 1.5 times the tick labels' size
_GROUP_LABEL_BELOW_EMS = 8  # within 8 font sizes below the axis
_GROUP_ANGLE_DEG = 30       # labels of a row slanted alike within 30 degrees
_GROUP_REACH = 0.5          # a label within half the spacing of its group
_GROUP_FOUND = 0.6          # labels for 60% of the groups


def label_bar_groups(g: Graph, bars: list[Symbol], texts: list[Text]) -> int:
    """Name the groups of bars of graph g from a row of labels along its x
    axis that are not the axis's own labels: three or more texts (words,
    not bare numbers) of one kind - all level, or all slanted alike (within
    30 degrees) - each pointing at a different group of two or more bars,
    either under the plot (within 8 label sizes of its bottom) or inside it
    (where the tallest bars of a group may reach past its name).  Sets b["x_group"] on the bars of each named group.
    Returns the number of groups named."""
    groups = [gr for gr in bar_groups(bars) if len({round(b["cx"], 2) for b in gr[2]}) >= 2]
    if len(groups) < _GROUPS_MIN:
        return 0
    m = g["x"]["map"]
    ncx = len({round(b["cx"], 2) for b in bars})
    if m["kind"] == "nominal" and 2 * len(m["ticks"]) < ncx:
        # (categories naming groups of bars, not bars, each group holding
        # one or more: the words under them are a legend - 2411.16433v1-
        # 050's "Core", "Main Verb" under ACT, PASS, PO, DO)
        gap = min((b[0] - a[1] for a, b in zip(groups, groups[1:])), default=0.0)
        if all(any(lo - gap / 2 <= c <= hi + gap / 2 for c, _ in m["ticks"]) for lo, hi, _bs in groups):
            return 0
    x0, y0, x1, y1 = g["rect"]
    own = {id(tx) for a in ("x", "y") for _, tx in g[a].get("labels", ())}
    size = median([tx.get("size") or 1.0 for a in ("x", "y") for _, tx in g[a].get("labels", ())]
                  or [1.0])
    spacing = min(b[0] - a[1] for a, b in zip(groups, groups[1:]))
    cands = []
    for t in texts:
        s = (t.get("text") or "").strip()
        if not s or id(t) in own or len(s) > _GROUP_LABEL_MAX or t.get("value") is not None or \
                not any(ch.isalpha() for ch in s):
            continue
        ts = t.get("size") or 1.0
        if ts > _GROUP_LABEL_SIZE * size:
            continue                                   # titles
        cy = t["center"][1]
        below = cy < y0
        if below and cy < y0 - _GROUP_LABEL_BELOW_EMS * size:
            continue
        if not below and (cy > y1 or t["bbox"][1] < min(b["base"] for b in bars if "base" in b)):
            continue
        if not below and g["x"]["map"].get("kind") in ("linear", "log"):
            # (inside the plot of a histogram on a scale, words are its
            # legend and notes - 2607.25333v1-009's "median 9", "BFS (187)",
            # "Simulation (13)" - not names of groups of bars)
            continue
        a = _anchor(t, below)
        if not x0 - ts <= a <= x1 + ts:
            continue
        ang = abs(t.get("angle", 0.0)) % 180 if t.get("rotated") else 0.0
        cands.append((a, below, ang, t))
    best = []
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
        name = " ".join(t["text"].split())
        for b in groups[k][2]:
            b["x_group"] = name
    return len(got)


def group_categories(g: Graph, bars: list[Symbol]) -> None:
    """On a category x axis whose labels each stand for a set of groups of
    bars (Memory_systems_cacheDRAMdisk-051: a bandwidth centred under the
    one to eight channel configurations that give it), a group belongs to
    one category as a whole: between two neighbouring category labels the
    sets part at the widest gap between groups (a bar of the first group of
    a set may lie nearer the previous label than its own).  Sets
    b["x_category"] (and its place along the axis, b["x_rank"]) on every
    bar of such groups.  Only when there are more
    groups (of two or more bars) than categories."""
    m = g["x"]["map"]
    if m["kind"] != "nominal":
        return
    ticks = sorted(m["ticks"])
    groups = [gr for gr in bar_groups(bars) if len({round(b["cx"], 2) for b in gr[2]}) >= 2]
    if len(ticks) < 2 or len(groups) <= len(ticks):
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
            b["x_category"] = ticks[k][1]
            b["x_rank"] = k


_SKIP_STEP_FRAC = 0.2   # bars evenly spaced: steps within 20% of the mean
_SKIP_WHOLE_FRAC = 0.15  # the labels' spacing a whole number (2 or more) of steps, within 0.15
_SKIP_ON_FRAC = 0.25     # each label within a quarter step of a bar


def unlabelled_categories(g: Graph, bars: list[Symbol]) -> None:
    """A category axis that names only every k-th bar (k = 2, 3, ...):
    bars of one colour, evenly spaced, the labels k steps apart with a bar
    at each.  Google Sheets leaves out the names of the bars between when
    there is no room for them all (Peruma_PhD-096: every second bar of
    Fig. 6.2 named, every third of Fig. 6.1).  The bars between are
    categories of their own whose names are not shown: their x is left
    empty rather than given the nearest name.  Sets b["x_category"] (the
    name, or "") and b["x_rank"] (the place along the axis) on every bar."""
    m = g["x"]["map"]
    if m["kind"] != "nominal" or g["rot"] or not bars or \
            any(b.get("x_category") is not None for b in bars):
        return
    ticks = sorted(m["ticks"])
    if len(ticks) < 3 or len({b["rgb"] for b in bars}) != 1:
        return
    xs = sorted({round(b["cx"], 2) for b in bars})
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
        x = round(b["cx"], 2)
        b["x_category"] = named.get(x, "")
        b["x_rank"] = rank[x]


__all__ = ["bar_groups", "group_categories", "label_bar_groups", "unlabelled_categories"]
