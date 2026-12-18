"""Bars that do not stand on the baseline: floating columns, waterfall steps,
time ranges and signed ranges, floating stacks, spans (timelines), and bars
stacked on one another.
"""

from __future__ import annotations

import bisect
from collections.abc import Sequence

from ..geometry import (
    height,
    median,
    mid_x,
    width,
)
from ..model import Box, GraphOut, Path, Symbol
from ..parts import ring_box
from ..spatial import PointGrid
from .bar_shapes import (
    ABUT_PT,
    BAR_WIDTH_SAME,
    CATEGORY_CENTRED_FRAC,
    PaintedRect,
    RectOf,
)

_COLUMNS_MIN = 3        # floating columns: three or more,
_COLUMNS_UNEVEN = 1.2   # their heights uneven (the tallest 1.2 times the lowest or more)
_COLUMNS_LONG = 2.0     # or typically twice as tall as wide


def _box(r: PaintedRect) -> Box:
    """The box of a painted rectangle (its first four numbers)."""
    return (r[0], r[1], r[2], r[3])


def floating_columns(loose: list[PaintedRect], cs: list[float], step: float, rect: Box, tol: float,
                     least: int = _COLUMNS_MIN) -> list[Symbol]:
    """Upright bars that each span a stretch of the scale, standing on
    nothing, in a chart with no bar on its baseline: matplotlib's
    bar(bottom=...) - the user's matplotlib-pdf-styles page 28, five
    ranges from low to low + v2.  Three or more rectangles of one width
    (within 5%), one to a column, within the plot, of uneven heights or
    tall (square markers in a row are neither), each centred on a category
    of the x axis (only on a category axis: thin rectangles of a line
    chart's legend or frame are none - Statistical_Test_Coverage_for_Linux
    page 11).  Each is a point at its top with its bottom
    in floor_y (y_coord "min,max", like a floating horizontal bar's x)."""
    x0, y0, x1, y1 = rect
    rs: list[PaintedRect] = []
    seen = set()
    for bx0, by0, bx1, by1, p, paint in loose:
        if not (x0 - tol <= bx0 and bx1 <= x1 + tol and y0 - tol <= by0 and by1 <= y1 + tol):
            continue
        key = (round(bx0, 2), round(by0, 2), round(bx1, 2), round(by1, 2))
        if key not in seen:                 # (a fill and its outline: one bar)
            seen.add(key)
            rs.append((bx0, by0, bx1, by1, p, paint))
    if len(rs) < least:
        return []
    groups: list[tuple[float, list[PaintedRect]]] = []
    for r in sorted(rs, key=lambda r: r[2] - r[0]):
        wd = r[2] - r[0]
        if groups and wd - groups[-1][0] <= BAR_WIDTH_SAME * groups[-1][0]:
            groups[-1][1].append(r)
        else:
            groups.append((wd, [r]))
    cols = max((g for _, g in groups), key=lambda g: sum(height(_box(r)) for r in g))
    if len(cols) < least:
        return []
    cols.sort(key=lambda r: r[0])
    # (two or more in one column: a floating stack when they part the
    # column's stretch between them without overlapping, the columns three
    # or more - EarlyComputerIndustry-065's rental ranges, each column a
    # stack of systems starting above 0; else markers)
    columns: list[list[PaintedRect]] = []
    for r in cols:
        if columns and r[0] < columns[-1][-1][2] - tol:
            columns[-1].append(r)
        else:
            columns.append([r])
    if len(columns) < len(cols):
        if len(columns) < _COLUMNS_MIN:
            return []
        for col in columns:
            col.sort(key=lambda r: r[1])
            if any(b[1] < a[3] - tol or abs(b[0] - a[0]) > tol for a, b in zip(col, col[1:])):
                return []
    # (a painted rectangle carries its path and paint after its box: the
    # box alone is measured - 1-s2.0-S0166497225000653-main page 18, where
    # typeguard caught the six-number tuple passed as a Box)
    wd = median(width(_box(r)) for r in cols)
    hs = [height(_box(r)) for r in cols]
    if min(hs) <= 0 or (max(hs) < _COLUMNS_UNEVEN * min(hs) and median(hs) < _COLUMNS_LONG * wd):
        return []
    if cs and step > 0 and any(min(abs(c - mid_x(_box(r))) for c in cs) > CATEGORY_CENTRED_FRAC * step
                               for r in cols):
        return []
    return [{"shape": "bar", "cx": (bx0 + bx1) / 2, "cy": by1, "size": bx1 - bx0, "filled": True,
             "rgb": paint, "idx": p.idx, "base": by0, "floor_y": by0}
            for bx0, by0, bx1, by1, p, paint in sorted(cols, key=lambda r: r[4].idx)]


_STEPS_MIN = 2    # a waterfall: two steps or more


def waterfall_steps(bars: list[Symbol], loose: list[PaintedRect], cs: list[float], step: float, rect: Box,
                     tol: float) -> list[Symbol]:
    """The steps of a waterfall chart (mpl-waterfall: a start and an end
    total on the baseline, six changes between them): on a category axis,
    rectangles standing on nothing, as wide as the bars on the baseline
    (within 5%), each centred alone on a category no bar stands on, read
    left to right with the bars, each step starting where the bar before it
    ends (within the tolerance: its bottom at that level, rising, or its
    top, falling) - two steps or more, all in the chain.  Each is a point
    at its top with its bottom in floor_y (y_coord "min,max", like a
    floating column)."""
    x0, y0, x1, y1 = rect
    wd = median(b["size"] for b in bars)
    taken = {min(range(len(cs)), key=lambda k: abs(cs[k] - b["cx"])) for b in bars}
    cand: dict[int, list[PaintedRect]] = {}
    for r in loose:
        bx0, by0, bx1, by1 = r[:4]
        if not (x0 - tol <= bx0 and bx1 <= x1 + tol and y0 - tol <= by0 and by1 <= y1 + tol) or \
                abs((bx1 - bx0) - wd) > BAR_WIDTH_SAME * wd:
            continue
        k = min(range(len(cs)), key=lambda k: abs(cs[k] - (bx0 + bx1) / 2))
        if k in taken or abs(cs[k] - (bx0 + bx1) / 2) > CATEGORY_CENTRED_FRAC * step:
            continue
        if all(max(abs(a - b) for a, b in zip(q[:4], r[:4])) > tol for q in cand.get(k, [])):
            cand.setdefault(k, []).append(r)     # (a fill and its outline: one)
    if len(cand) < _STEPS_MIN or any(len(v) > 1 for v in cand.values()):
        return []
    grounded = {min(range(len(cs)), key=lambda k: abs(cs[k] - b["cx"])): b for b in bars}
    level = None
    for k in range(len(cs)):
        if k in grounded:
            level = grounded[k]["cy"]
        elif k in cand:
            r = cand[k][0]
            if level is None:
                return []
            if abs(r[1] - level) <= tol:
                level = r[3]
            elif abs(r[3] - level) <= tol:
                level = r[1]
            else:
                return []
    return [{"shape": "bar", "cx": mid_x(_box(r)), "cy": r[3], "size": r[2] - r[0], "filled": True,
             "rgb": r[5], "idx": r[4].idx, "base": r[1], "floor_y": r[1]}
            for k in sorted(cand) for r in cand[k]]


_RANGES_MIN = 2   # signed ranges: two bars or more off 0
_SPANS_MIN = 3      # a chart of spans (a timeline): three bars or more,
_SPANS_SAME = 0.05  # all of one thickness within 5%, most standing on nothing
_SPAN_WHITE = 0.98     # a white bar: every channel 0.98 or more
_SPAN_LONG = 2.0       # spans typically twice as long as thick or more
_SPAN_FRAME_PT = 2.0   # framed by a band within 2 pt of its edges


def time_ranges(every: list[RectOf], loose: list[RectOf], lo: float, hi: float, paths: Sequence[Path] = ()) -> list[Symbol]:
    """Bars that each span a stretch of the scale, standing on nothing: a
    timeline (Gantt chart) of one bar per row - 1-s2.0-S2001037021003627-
    main page 4's storage media, each bar from the year a medium came in to
    the year it went out (or 2020).  Three bars or more, of one thickness
    (within 5%), most of them clear of the plot's side and of 0
    (one may start at the side: drum memory's 1932).  Each is a point at
    its far (right) end with its near end in base_x (x_coord "min,max").
    Only rectangles within the plot across (lo .. hi) count: the pieces of
    names drawn as outlines beside it are none; of those, the bars are the
    ones of one thickness covering the most length.  A white bar framed by
    a band drawn as a filled outline (within 2 pt) has the band's colour."""
    every = [r for r in every if lo <= r[0] and r[2] <= hi]
    if len(every) < _SPANS_MIN:
        return []
    # (the bars: the rectangles of one thickness covering the most length -
    # not the tick marks drawn as thin filled rectangles, 2.54 pt tall)
    groups = []
    for r in sorted(every, key=lambda r: r[3] - r[1]):
        hgt = r[3] - r[1]
        if groups and hgt - groups[-1][0] <= _SPANS_SAME * groups[-1][0]:
            groups[-1][1].append(r)
        else:
            groups.append((hgt, [r]))
    every = max((g for _, g in groups), key=lambda g: sum(r[2] - r[0] for r in g))
    taken = {(r[0], r[1], r[2], r[3], r[4].idx) for r in every}
    loose = [r for r in loose if (r[0], r[1], r[2], r[3], r[4].idx) in taken]
    if len(every) < _SPANS_MIN or 2 * len(loose) <= len(every):
        return []
    # (spans are long: their typical length twice their thickness or more -
    # not square markers floating in rows, emse-20-perf-bugs-033)
    ws = sorted(r[2] - r[0] for r in every)
    if ws[len(ws) // 2] < _SPAN_LONG * (every[0][3] - every[0][1]):
        return []
    # (a white bar framed by a band drawn as a filled outline takes the
    # band's colour: the atomic and molecular media, white boxes framed in
    # grey and black - parts.ring_box)
    rings = []
    for q in paths:
        if q.fill and not q.stroke and q.fill_rgb is not None:
            b = ring_box(q)
            if b is not None:
                rings.append((b, q.fill_rgb))
    out: list[Symbol] = []
    seen = set()
    for rx0, ry0, rx1, ry1, p in sorted(every, key=lambda r: r[4].idx):
        key = (round(rx0, 2), round(ry0, 2), round(rx1, 2), round(ry1, 2))
        if key in seen:
            continue
        seen.add(key)
        rgb = p.fill_rgb
        if rgb and min(rgb) >= _SPAN_WHITE:
            for b, ring_rgb in rings:
                if b[0] - _SPAN_FRAME_PT <= rx0 and rx1 <= b[2] + _SPAN_FRAME_PT and \
                        b[1] - _SPAN_FRAME_PT <= ry0 and ry1 <= b[3] + _SPAN_FRAME_PT and \
                        rx0 - b[0] <= _SPAN_FRAME_PT and b[2] - rx1 <= _SPAN_FRAME_PT:
                    rgb = ring_rgb
                    break
        out.append({"shape": "bar", "cx": rx1, "cy": (ry0 + ry1) / 2, "size": ry1 - ry0,
                    "filled": True, "rgb": rgb, "idx": p.idx, "base": rx0,
                    "base_x": rx0, "horizontal": True})
    return out


def signed_ranges(every: list[RectOf], xz: float, tol: float) -> list[Symbol]:
    """Horizontal bars that are ranges on either side of 0: the bars of one
    colour all left of 0 and of another all right of it (by their middles,
    none across 0), two or more of them with neither end on 0 - workload-icse-2023-007's red ranges of
    negative and green ranges of positive influences, each from its least
    to its greatest value.  Each is a point at its far (right) end with its
    near end in base_x (x_coord "min,max": cli.x_cell, the zero end left
    out).  [] if the bars are not such."""
    # (off 0: neither end on it - a bar from the plot's left side, Mono's
    # from -3, stands on no 0 either)
    if sum(1 for r in every if abs(r[0] - xz) > tol and abs(r[2] - xz) > tol) < _RANGES_MIN:
        return []
    side = {}
    for bx0, by0, bx1, by1, p in every:
        if bx0 < xz - tol and bx1 > xz + tol:
            return []                    # (a bar across 0)
        side.setdefault(p.fill_rgb, set()).add(-1 if (bx0 + bx1) / 2 < xz else 1)
    if len(side) < 2 or any(len(v) > 1 for v in side.values()) or \
            {next(iter(v)) for v in side.values()} != {-1, 1}:
        return []
    out: list[Symbol] = []
    for bx0, by0, bx1, by1, p in sorted(every, key=lambda r: r[4].idx):
        out.append({"shape": "bar", "cx": bx1, "cy": (by0 + by1) / 2, "size": by1 - by0,
                    "filled": True, "rgb": p.fill_rgb, "idx": p.idx, "base": bx0,
                    "base_x": bx0, "horizontal": True})
    return out


_FLOAT_ROWS_MIN = 2   # floating stacks: two rows or more
_FLOAT_SEGS_MIN = 2   # each of two segments or more, edge to edge


def floating_stacks(loose: list[RectOf], flat: list[RectOf], tol: float, min_segs: int = _FLOAT_SEGS_MIN) -> list[Symbol]:
    """Stacks of horizontal bars that stand on nothing: in a row, two or
    more rectangles of one thickness, each starting where the one before
    it ends, in colours that change at each joint - a diverging stacked bar
    chart of Likert answers, the neutral share centred on 0
    (3368089.3417046-009: six questions, five answers each).  Each segment
    is a point at its far (right) end, with its near end in base_x (its
    x_coord is written "min,max": cli.x_cell).  A segment drawn with no
    width within the row's span is a share of 0, a point too.  Two rows or
    more.  When such stacks are found, find_bars reads every row so (a
    row may start or end on 0 and pass for bars standing there).  A row of
    one segment is a stack of one."""
    rows: dict[tuple[float, float], list[RectOf]] = {}
    for r in loose:
        rows.setdefault((round(r[1], 1), round(r[3], 1)), []).append(r)
    chains: list[tuple[tuple[float, float], list[RectOf]]] = []
    for key, rs in rows.items():
        rs.sort(key=lambda r: r[0])
        cur = [rs[0]]
        for r in rs[1:]:
            if abs(r[0] - cur[-1][2]) <= tol and r[4].fill_rgb != cur[-1][4].fill_rgb:
                cur.append(r)
                continue
            if len(cur) >= min_segs:
                chains.append((key, cur))
            cur = [r]
        if len(cur) >= min_segs:          # (the row's last chain)
            chains.append((key, cur))
    if sum(1 for _, c in chains if len(c) >= _FLOAT_SEGS_MIN) < _FLOAT_ROWS_MIN:
        return []
    out: list[Symbol] = []
    # each share of 0 joins one chain of its row: the one it lies in, else
    # the nearest within tol (discrate pages 23, 40 and 43: 31 000 shares
    # of 0 packed at the right end of rows of thousands of one-segment
    # chains; each was reported once per chain within tol of it, 822 times
    # over at the most - 1.5 million points for 66 000 cells)
    by_row: dict[tuple[float, float], list[tuple[float, float, int]]] = {}
    for ci, (key, chain) in enumerate(chains):
        by_row.setdefault(key, []).append((chain[0][0], chain[-1][2], ci))
    starts: dict[tuple[float, float], list[float]] = {}
    for key, spans in by_row.items():
        spans.sort()
        starts[key] = [sp[0] for sp in spans]
    joined: dict[int, list[RectOf]] = {}
    for r in flat:
        key = (round(r[1], 1), round(r[3], 1))
        row = by_row.get(key)
        if not row:
            continue
        x = r[0]
        k = bisect.bisect_right(starts[key], x)      # row[k - 1]: the last starting at or before x
        best: tuple[float, int] | None = None
        for j in (k - 1, k):
            if 0 <= j < len(row):
                lo, hi, ci = row[j]
                d = 0.0 if lo <= x <= hi else min(abs(x - lo), abs(x - hi))
                if d <= tol and (best is None or d < best[0]):
                    best = (d, ci)
        if best is not None:
            joined.setdefault(best[1], []).append(r)
    for ci, (_key, chain) in enumerate(chains):
        segs = list(chain) + joined.get(ci, [])
        for rx0, ry0, rx1, ry1, p in sorted(segs, key=lambda r: r[4].idx):
            out.append({"shape": "bar", "cx": rx1, "cy": (ry0 + ry1) / 2, "size": ry1 - ry0,
                        "filled": True, "rgb": p.fill_rgb, "idx": p.idx, "base": rx0,
                        "base_x": rx0, "horizontal": True})
    return out


_STACK_CELL_PT = 0.5  # stacked segments' corners filed in cells of at least 0.5 pt
_STACK_END_PT = 0.1   # a segment's top above the bar's by 0.1 pt
_STACK_EDGE_FRAC = 0.1  # its sides on the bar's within a tenth of its width (tests/perf_pdfs.py squares100k)
_STACK_LIGHT_SUM = 1.5  # (or less, in a light colour: channels summing to 1.5 or more)


def stacked_bars(bars: list[Symbol], loose: list[PaintedRect], tol: float, seen: set[tuple[float, float, float]]) -> None:
    """Stacked bars: a rectangle as wide as a bar, standing on its top, is
    the next segment of the stack (2204.07073-010: the share of physical
    jobs on that of cognitive ones).  It is a data point at its own top, as
    every bar is.  Adds to `bars`."""
    tops = list(bars)
    # (rectangles filed once by their bottom left corner, a bar looking
    # only around its top left one: 460-201's Q-Q plot gave 6 000 "bars"
    # against 31 000 squares, each pair tried - 90 s; candidates in their
    # order in `loose`, those taken skipped by their key - refiling the
    # rest for each layer cost gopinath2014mutations-004 seconds)
    # (an exact copy of an earlier rectangle - its corners and colour - can
    # add no segment the first does not: it is never filed; 460-201's Q-Q
    # plot, drawn twice, left 2 650 candidates to each look, 16 s)
    corners = PointGrid(max(tol, _STACK_CELL_PT))
    copies = set()
    for i, r in enumerate(loose):
        copy_key = (r[0], r[1], r[2], r[3], r[5])
        if copy_key in copies:
            continue
        copies.add(copy_key)
        corners.add((i, r), r[0], r[1])
    while tops and loose:
        nxt: list[Symbol] = []
        for b in tops:
            bx0, bx1 = b["cx"] - b["size"] / 2, b["cx"] + b["size"] / 2
            by = b["cy"]
            # (a segment's sides lie on the bar's within a tenth of its
            # width too: the bars' tolerance grows with the plot's height -
            # 2 pt in a plot 400 pt high - and squares of a dense scatter,
            # 2.4 pt across, chained up from those lying on the axis into
            # "stacks": 99 700 of tests/perf_pdfs.py squares100k's 100 000.
            # Its foot keeps the whole tolerance: Memory_systems_cacheDRAM
            # disk-051's segments start up to 0.65 pt above the black ones,
            # drawn as thick strokes)
            t = min(tol, _STACK_EDGE_FRAC * b["size"])
            # (the corner's place checked before the candidates are put in
            # order: most fail it)
            for _i, r in sorted((ir for ir in corners.near(bx0, by)
                                 if abs(ir[1][0] - bx0) <= t and abs(ir[1][1] - by) <= tol),
                                key=lambda ir: ir[0]):
                rx0, ry0, rx1, ry1, p, rgb = r
                # (a segment may be thin: Memory_systems_cacheDRAMdisk-051's
                # 0.17 pt grey layers between the black and white ones)
                # (thinner still in a light colour of its own, no edge:
                # heuristics-improve-precision-erroneous-010's "C Arrays",
                # 0.04 to 0.07 pt, between two segments)
                if abs(rx0 - bx0) <= t and abs(rx1 - bx1) <= t and abs(ry0 - b["cy"]) <= tol and \
                        (ry1 > b["cy"] + _STACK_END_PT or
                         (ry1 > b["cy"] and rgb != b["rgb"] and rgb is not None and sum(rgb) >= _STACK_LIGHT_SUM)):
                    place = (round(rx0, 2), round(rx1, 2), round(ry1, 2))
                    if place in seen:
                        continue
                    seen.add(place)
                    seg: Symbol = {"shape": "bar", "cx": (rx0 + rx1) / 2, "cy": ry1, "size": rx1 - rx0,
                                   "filled": True, "rgb": rgb, "idx": p.idx, "base": ry0}
                    bars.append(seg)
                    nxt.append(seg)
        tops = nxt


_SPAN_WIDTHS = 0.05     # bars of widths apart by over 5% ...


def span_bars(graph: GraphOut, bars: list[Symbol]) -> None:
    """Bars of different widths (over 5% apart) on a numeric x axis, that
    abut one another, carry a value in their width: each records its span
    (`span_x`, its left and right edges), written as x "min,max" (rows),
    and its foot (y_base): a histogram of unequal bins, a Marimekko
    chart's columns as wide as their share (mpl-varwidth, mpl-marimekko)."""
    if graph["x"]["map"]["kind"] not in ("linear", "log") or graph.get("rot") or len(bars) < 2:
        return
    ws = [b["size"] for b in bars]
    if max(ws) <= (1 + _SPAN_WIDTHS) * min(ws):
        return
    lefts = sorted(b["cx"] - b["size"] / 2 for b in bars)
    rights = [b["cx"] + b["size"] / 2 for b in bars]
    if not all(any(abs(r - lft) <= ABUT_PT for lft in lefts) or r >= max(rights) - ABUT_PT for r in rights):
        return                             # (bars standing apart)
    for b in bars:
        b["span_x"] = (b["cx"] - b["size"] / 2, b["cx"] + b["size"] / 2)
