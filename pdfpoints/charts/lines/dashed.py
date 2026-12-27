"""Dashed lines drawn as small filled shapes: dashes chained by colour,
corners where their direction changes, holes where values are missing.
"""

from __future__ import annotations

import itertools
import math
from collections.abc import Sequence
from typing import Callable, NamedTuple, Optional

from ...geometry import (
    bbox_of,
    capsule,
    exact_sum,
    flatten_subpath,
    height,
    line_intersection,
    median,
    mid_x,
    mid_y,
    nearest_on_segment,
    path_bbox,
    polygon_area,
    strip_ends,
    vertices,
    width,
)
from ...model import (
    RGB,
    AnyLine,
    DashLine,
    GraphOut,
    Path,
    Point,
    Subpath,
    is_nominal,
)
from ...spatial import SortedIndex
from .resample import slot_places
from .shared import SAME_POINT_PT, Dash, simplify
from .stroked import DASH_JOIN_PT

_BENT_MIN_SEGS = 5       # a dash bent at a corner: a closed outline of 5 to 8 straight edges (Ernkvist_PhD-109: 6)
_BENT_MAX_SEGS = 8        # (Ernkvist_PhD-109: 5 to 7)
_BENT_SHARE = 0.5         # at most half a dashed line's dashes bent (Ernkvist_PhD-109: 3 of 12)
_HOLE_GAPS = 3           # a gap over 3 times the usual dash gap: a hole in the line (Ernkvist_PhD-090: 8)


_DASH_ASPECT = 2.5       # a dash is 2.5 times as long as wide or more


_SHORT_DASH_ASPECT = 1.8  # (1.8 when one colour draws several dashed lines)


_DASH_MAX_FRAC = 0.1     # and under 10% of the plot
_DASH_RIGHT_MAX_PT = 15  # beside a scale on the right, a line's dashes 15 pt or shorter (ssrn-282172-031: 6; w11093-031's notes 20 to 32)


_DASHED_MIN = 6          # 6 dashes or more


_DASHED_GAP_FRAC = 0.05  # a dash gap under 5% of the plot's width


_GRID_ROW_PT = 0.05      # a dashed grid line: its dashes level and in one row within 0.05 pt,


_GRID_ROW_SPAN = 0.8     # across 80% of the plot's width or more,


_GRID_ROW_TICK_PT = 0.5  # on a y tick within 0.5 pt


_DOT_MAX_PT = 1.5        # dots: dashes 1.5 pt long or less


_NEAR_PT = 5.0           # a round or bent dash's outline starts within 5 pt of the plot's box
_DOT_SAME_DEG = 5        # all slanted one way (within 5 degrees)


_DOT_TOL_FRAC = 0.5      # their line's corners kept to within half a dot


def _round_or_bent(sp: Subpath, may_bend: bool) -> tuple[Point, Point, float, float, bool] | None:
    """A dash drawn as a filled outline that is no quadrilateral: (one end,
    the other, tip-to-tip length, thickness, bent).  A round-capped dash
    (geometry.capsule) by its centre line, its length that and its
    thickness; else, `may_bend`, a dash bent round a corner of its line
    (geometry.strip_ends) by its spread.  None if neither is slender
    enough (1.8 : 1)."""
    cap = capsule(sp) if sp.segs.has_curves() else None
    if cap is not None:
        a, b, thick = cap
        ln = math.dist(a, b) + thick       # (its centre line stops half its thickness short of each tip)
        if ln / thick >= _SHORT_DASH_ASPECT:
            return a, b, ln, thick, False
    if may_bend:
        st = strip_ends(vertices(sp))
        if st is not None and st[2] > 0 and math.dist(st[0], st[1]) / st[2] >= _SHORT_DASH_ASPECT:
            return st[0], st[1], math.dist(st[0], st[1]), st[2], True
    return None


_BAR_UPRIGHT_FRAC = 0.05  # Derex_Mesoudi_TICS_2020 p3: an upright dash, leaning under 0.05 of its height (0.02)
_BAR_MIN_PT = 3.0         # a bar's side 3 pt tall or more (Derex_Mesoudi_TICS_2020 p3: 5.9)
_BAR_PATH_PIECES = 2     # a bar's path gives 2 pieces at most (its outline: a side and a slant)
_BAR_FOOT_PT = 0.5      # its foot on a common level within 0.5 pt (0.0)


def _bar_sides(ds: list[Dash], bases: Sequence[float]) -> list[Dash]:
    """The "dashes" that are upright pieces standing side by side on one
    of the `bases`, 6 or more, with the other
    pieces of their paths: thin bars of a histogram, or their outlines
    (Derex_Mesoudi_TICS_2020 page 3's red bars 2.6 pt wide, each outlined
    in black - an outline drawn as a filled shape gives its side and a
    slant across it - chained into a red and a black line zigzagging
    along the foot of the plot, the black one taking in the dashed line
    across it; a dashed line's upright dashes, where it runs straight
    up, stand one on another, not side by side)."""
    per_path: dict[int, int] = {}
    for d in ds:
        per_path[d[2]] = per_path.get(d[2], 0) + 1
    # (each bar a path of its own, its outline another: not one of many
    # pieces of a path - Modern_Directional_Statistics-054's contours
    # meeting the plot's foot)
    # (and taller than a tick: Modern_Directional_Statistics-054's ticks
    # drawn inwards, 1.2 to 1.9 pt, stand along its foot too)
    sides = [d for d in ds if per_path[d[2]] <= _BAR_PATH_PIECES and abs(d[0][1] - d[1][1]) >= _BAR_MIN_PT and
             abs(d[0][0] - d[1][0]) <= _BAR_UPRIGHT_FRAC * abs(d[0][1] - d[1][1]) and
             any(abs(min(d[0][1], d[1][1]) - b) <= _BAR_FOOT_PT for b in bases)]
    if len(sides) < _DASHED_MIN:
        return []
    own = {d[2] for d in sides}
    return [d for d in ds if d[2] in own]


def _grid_rows(ds: list[tuple[int, Point, Point]], ticks: Sequence[float], span: float, level: bool,
               middles: bool = False) -> set[int]:
    """The ids of the dashes (id, end, end) that make up grid lines: rows
    level (or upright columns), of three dashes or more, across 80% of the
    plot, on a tick; `middles`: dots, by their middles."""
    k = 1 if level else 0
    rows: dict[int, list[tuple[int, Point, Point]]] = {}
    for d in ds:
        if middles or abs(d[1][k] - d[2][k]) <= _GRID_ROW_PT:
            rows.setdefault(round((d[1][k] + d[2][k]) / 2 / _GRID_ROW_PT), []).append(d)
    grid: set[int] = set()
    for row in rows.values():
        at = (row[0][1][k] + row[0][2][k]) / 2
        if len(row) >= _DASHED_MIN and any(abs(at - t) <= _GRID_ROW_TICK_PT for t in ticks) and \
                max(max(d[1][1 - k], d[2][1 - k]) for d in row) - min(min(d[1][1 - k], d[2][1 - k]) for d in row) >= _GRID_ROW_SPAN * span:
            grid |= {d[0] for d in row}
    return grid


_ByColour = dict[Optional[RGB], list[Dash]]
_Dots = dict[Optional[RGB], list[tuple[list[Point], int]]]


class _Pieces(NamedTuple):
    """A plot's small filled quadrilaterals, by colour."""

    dashes: _ByColour
    bent_ends: set[tuple[Point, Point]]    # the ends of dashes bent round a corner
    stubs: _ByColour                       # shorter dashes, under 2.5 : 1
    dots: _Dots                            # small four-sided pieces
    right: bool                            # is the plot's scale at the right?


def _filled_dashes(graph: GraphOut, paths: list[Path], inside: Callable[[Point], bool]) -> _Pieces:
    """The plot's small filled quadrilaterals that may be dashes or dots."""
    x0, y0, x1, y1 = graph["rect"]
    w, h = x1 - x0, y1 - y0
    ya, xa = graph["y"], graph["x"]
    dashes: _ByColour = {}
    bent_ends: set[tuple[Point, Point]] = set()
    stubs: _ByColour = {}
    dots: _Dots = {}
    # (the plot box may reach past the axis lines to the ends of ticks
    # drawn outwards as filled dashes: those outside the lines are ticks -
    # Google-consumer-workloads-data-movement-004's y ticks, read as a line)
    # (a y axis at the right side has its ticks beyond it: ssrn-282172-031's
    # Excel charts, the scale on the right - every dash lay left of it)
    left = ya["pos"] if ya["has_line"] and ya.get("orient") == "y" and x0 + 0.5 < ya["pos"] < (x0 + x1) / 2 \
        else None
    # (so, beside a scale on the right, long strokes drawn as filled shapes
    # are no dashes of a line: w11093-031's arrowed notes and period marks,
    # 20 to 32 pt, made a line once that scale no longer hid every dash)
    right = bool(ya["has_line"]) and ya.get("orient") == "y" and ya["pos"] >= (x0 + x1) / 2
    foot = xa["pos"] if xa["has_line"] and xa.get("orient") == "x" and xa["pos"] > y0 + 0.5 else None
    for p in paths:
        if not p.fill or p.stroke:
            continue
        for sp in p.subpaths:
            # (round-capped dashes, and dashes bent where the line turns -
            # Ernkvist_PhD-109's, six edges at each year - by their ends)
            # (a round-capped dash by its centre line; else one bent where
            # the line turns, 5 to 8 edges, by its spread - Ernkvist_PhD-109's,
            # square-capped, its bend at times rounded)
            closed = sp.closed or math.dist(sp.start, sp.segs[-1][-1]) <= SAME_POINT_PT
            may_bend = _BENT_MIN_SEGS <= len(sp.segs) <= _BENT_MAX_SEGS and closed
            if sp.segs.has_curves() or may_bend:
                # (only near this plot: a dash is within it, so its outline
                # starts within the box and a few points round it - every
                # graph measured every round marker of the page as a dash,
                # lattice-panels' 216 panels: 120 s, of 6 before)
                sx, sy = sp.start
                if not (x0 - _NEAR_PT <= sx <= x1 + _NEAR_PT and y0 - _NEAR_PT <= sy <= y1 + _NEAR_PT):
                    continue
                got = _round_or_bent(sp, may_bend)
                if got is None:
                    continue
                a, b, ln, thick, bent = got
                if not (inside(a) and inside(b)) or ln > _DASH_MAX_FRAC * max(w, h):
                    continue
                # (a bent dash is a long dash folded at a corner: never a stub)
                (stubs if ln / thick < _DASH_ASPECT and not bent else dashes).setdefault(p.fill_rgb, []).append(
                    (min(a, b), max(a, b), p.idx))
                if bent:
                    bent_ends.add((min(a, b), max(a, b)))
                continue
            if len(sp.segs) not in (3, 4):
                continue
            q = vertices(sp)[:4]
            if not all(inside(v) for v in q) or (left is not None and all(v[0] <= left + 0.5 for v in q)) or \
                    (foot is not None and all(v[1] <= foot + 0.5 for v in q)):
                continue
            e = [math.hypot(q[(i + 1) % 4][0] - q[i][0], q[(i + 1) % 4][1] - q[i][1]) for i in range(4)]
            longs = max(e[0], e[1]), min(e[0], e[1])
            if 0 < longs[1] and longs[0] <= _DOTTED_PIECE_PT:
                dots.setdefault(p.fill_rgb, []).append((q, p.idx))   # (perhaps a dot of a dotted line)
            if longs[1] <= 0 or longs[0] / longs[1] < _SHORT_DASH_ASPECT or longs[0] > _DASH_MAX_FRAC * max(w, h):
                continue        # not slender, or too long for a dash
            stubby = longs[0] / longs[1] < _DASH_ASPECT
            # the dash's centre line runs between the middles of its short sides
            if e[0] >= e[1]:     # short sides are 1-2 and 3-0
                a = ((q[1][0] + q[2][0]) / 2, (q[1][1] + q[2][1]) / 2)
                b = ((q[3][0] + q[0][0]) / 2, (q[3][1] + q[0][1]) / 2)
            else:
                a = ((q[0][0] + q[1][0]) / 2, (q[0][1] + q[1][1]) / 2)
                b = ((q[2][0] + q[3][0]) / 2, (q[2][1] + q[3][1]) / 2)
            (stubs if stubby else dashes).setdefault(p.fill_rgb, []).append((min(a, b), max(a, b), p.idx))
    return _Pieces(dashes, bent_ends, stubs, dots, right)


def _drop_grid_dashes(graph: GraphOut, dashes: _ByColour, stubs: _ByColour, dots: _Dots) -> None:
    """Leave out the dashes that make the plot's grid lines."""
    # (dashed grid lines drawn as filled dashes are no data: level rows
    # across the plot on the y ticks - Google-consumer-workloads-data-
    # movement-004's, all of a figure in one path, with no drawing order
    # to part them, chained into one line zigzagging between them)
    # (and upright columns on the x ticks, from foot to top: Octave's dotted
    # grid through its Qt device - pdf-stress seed 21's 638f1467da11)
    w, h = width(graph["rect"]), height(graph["rect"])
    for level, at, span in ((True, graph["y"], w), (False, graph["x"], h)):
        ticks = [t for t, _ in at.get("ticks", ())]
        if not ticks:
            continue
        for kind in (dashes, stubs):
            for rgb, ds in list(kind.items()):
                grid = _grid_rows([(id(d), d[0], d[1]) for d in ds], ticks, span, level)
                if grid:
                    kind[rgb] = [d for d in ds if id(d) not in grid]
        for rgb, dq in list(dots.items()):
            grid = _grid_rows([(id(d), (min(v[0] for v in d[0]), min(v[1] for v in d[0])),
                                (max(v[0] for v in d[0]), max(v[1] for v in d[0]))) for d in dq], ticks, span, level, middles=True)
            if grid:
                dots[rgb] = [d for d in dq if id(d) not in grid]


def _dash_groups(graph: GraphOut, dashes: _ByColour, stubs: _ByColour) -> list[tuple[RGB | None, list[Dash]]]:
    """The dashes of each line: (colour, dashes left to right)."""
    y0, ya, xa = graph["rect"][1], graph["y"], graph["x"]
    groups: list[tuple[RGB | None, list[Dash]]] = []
    for rgb, ds in dashes.items():
        # (on the plot's foot, the x axis line or the y axis's foot: Derex_
        # Mesoudi_TICS_2020 page 3's bars from the left scale's 0, 0.7 pt
        # above the foot of the right one)
        bars = {d[2] for d in _bar_sides(ds, [y0, ya["lo"]] + ([xa["pos"]] if xa.get("orient") == "x" else []))}
        ds = [d for d in ds if d[2] not in bars]
        if bars and stubs.get(rgb):
            stubs[rgb] = [d for d in stubs[rgb] if d[2] not in bars]
        if not ds:
            continue
        ds.sort()
        # (several dashed lines of one colour: chained apart - ssrn-305481-
        # 031's three black series, short, long and long-and-short dashes,
        # sorted together by x made one line jumping between them)
        chains = _dash_chains(ds)
        if stubs.get(rgb) and median(math.dist(a, b) for a, b, _ in ds) <= _DOT_MAX_PT:
            # (dots: those a little stubbier are dots of the same line -
            # BassModelWithExplanatoryParameters-003's 0.75 x 0.3 pt dots,
            # 18 of 101 slender enough alone)
            ds = sorted(ds + stubs[rgb])
            chains = _dash_chains(ds)
        elif len(chains) > 1 and stubs.get(rgb):
            # (several lines of one colour: their dashes as short as 1.8 : 1
            # count too - ssrn-305481-031's line of short dashes, each
            # 1.5 x 0.75 pt, is the third)
            ds = sorted(ds + stubs[rgb])
            chains = _dash_chains(ds)
        groups += [(rgb, c) for c in chains]
    return groups


_PATTERN_MIN = 8          # a dash pattern's pieces in one path: 8 or more in the plot (fmcad-2016-proceedings page 83: 76 and 144)
_PATTERN_EVEN = 0.1       # their outlines' lengths and areas alike within 10% (0.05)
_PATTERN_STEP_EVEN = 0.3  # their steps within 30%: shorter where the line turns (99% within 20%, one 0.2 short)
_PATTERN_SHARE = 0.9      # 90% of them or more (0.98)
_PATTERN_STEP = 1.5       # a step at most 1.5 times half the outline's length (1.12 dashes, 1.28 dots)
_PATTERN_PIECE_PT = 6.0   # a piece's box 6 pt at most, its sides added (3.6)


def _pattern_line(p: Path, graph: GraphOut, inside: Callable[[Point], bool]) -> DashLine | None:
    """A line whose dash pattern was drawn as one path of round-capped
    outlines - round dots, or
    dashes bent along the line (fmcad-2016-proceedings page 83, Word's
    copy of an Excel chart: a dotted line of 2028 dots and a dashed one of
    1020 dashes, most of both below the plot).  A pattern's pieces are of
    one length and one step along the line, and are drawn in its order: the
    line runs through their middles and, of dashes, their ends."""
    sps = p.subpaths
    if len(sps) < _PATTERN_MIN or not sps[0].segs.has_curves():
        return None
    pieces: list[tuple[list[Point], float, float, Point]] = []       # (outline, its length, area, middle)
    for sp in sps:
        x, y = sp.start
        if not inside((x, y)):
            continue
        q = list(flatten_subpath(sp))
        b = bbox_of(q)
        if width(b) + height(b) > _PATTERN_PIECE_PT:
            return None
        round_ = exact_sum(math.dist(u, v) for u, v in zip(q, [*q[1:], q[0]]))
        pieces.append((q, round_, abs(polygon_area(q)), (mid_x(b), mid_y(b))))
    n = len(pieces)
    if n < _PATTERN_MIN:
        return None
    steps = [math.dist(a[3], b[3]) for a, b in zip(pieces, pieces[1:])]
    for sizes, even in (([c[1] for c in pieces], _PATTERN_EVEN), ([c[2] for c in pieces], _PATTERN_EVEN), (steps, _PATTERN_STEP_EVEN)):
        m = median(sizes)
        if m <= 0 or sum(1 for x in sizes if abs(x - m) <= even * m) < _PATTERN_SHARE * len(sizes):
            return None
    length = median(c[1] for c in pieces) / 2
    if median(steps) > _PATTERN_STEP * length:
        return None
    thick = median(c[2] for c in pieces) / length
    pts: list[Point] = []
    for q, _round, _area, mid in pieces:
        d, u, v = max((math.dist(a, b), a, b) for i, a in enumerate(q) for b in q[i + 1:])
        if d < _SHORT_DASH_ASPECT * thick:
            pts.append(mid)                    # (a dot)
            continue
        # (a dash's ends, half its thickness in, the nearer to the line so far first)
        t = thick / 2 / d
        ends: list[Point] = [(u[0] + t * (v[0] - u[0]), u[1] + t * (v[1] - u[1])), (v[0] + t * (u[0] - v[0]), v[1] + t * (u[1] - v[1]))]
        near = pts[-1] if pts else min(ends)
        pts += ends if math.dist(ends[0], near) <= math.dist(ends[1], near) else ends[::-1]
    box = bbox_of(pts)
    if width(box) < _DOTTED_SPAN_FRAC * width(graph["rect"]) or height(box) <= thick:
        return None                            # (a level one: a grid line)
    return {"pts": simplify(pts, max(SAME_POINT_PT, thick / 2)), "rgb": p.fill_rgb, "dashed": True, "width": None, "idx": p.idx,
            "dash_lens": [length] * n, "steps": [p.idx], "holes": []}


_TICK_ON_PT = 0.3       # 1-s2.0-S0166497225000653-main-018: a filled tick mark ends on the plot's side, at a tick, within 0.3 pt (0.15)
_TICK_LONGEST = 1.5     # and is at most 1.5 times as long as the axis's ticks (1.0)
_TICKS_MIN = 3          # three or more of them to a side (Modern_Directional_Statistics-054: 7)
_TICK_ASPECT = 2.0      # and twice as long as wide or more (7.9, Modern_Directional_Statistics-054)


def _filled_ticks(graph: GraphOut, paths: list[Path]) -> set[int]:
    """The steps of the tick marks filled as slivers along the plot's
    sides, an axis's own and those mirrored opposite: no dashes, though
    level with one another (1-s2.0-S0166497225000653-main-018, a page
    Adobe outlined: a "line" from the left side's ticks across to the
    top's).  The shorter ones between them are its minor ticks
    (Modern_Directional_Statistics-054's)."""
    x0, y0, x1, y1 = graph["rect"]
    at: dict[tuple[int, int], set[int]] = {(k, side): set() for k in (0, 1) for side in (0, 1)}
    between: tuple[set[int], set[int]] = (set(), set())
    sides = [(k, ends, SortedIndex(list(a.get("tick_pos") or []), key=lambda t: t), a["tick_len"])
             for k, ends, a in ((0, (y0, y1), graph["x"]), (1, (x0, x1), graph["y"]))]
    for p in paths:
        if not p.fill or p.stroke or len(p.subpaths) != 1:
            continue
        b = path_bbox(p)
        for k, ends, ticks, long in sides:
            u, lo, hi = (b[k] + b[k + 2]) / 2, b[1 - k], b[3 - k]
            if _TICK_ASPECT * (b[k + 2] - b[k]) <= hi - lo <= _TICK_LONGEST * long and \
                    (side := next((i for i, e in enumerate(ends) if min(abs(lo - e), abs(hi - e)) <= _TICK_ON_PT), None)) is not None:
                on = any(True for _ in ticks.between(u - _TICK_ON_PT, u + _TICK_ON_PT))
                (at[(k, side)] if on else between[k]).add(p.idx)
    return {i for k in (0, 1) if min(len(at[(k, 0)]), len(at[(k, 1)])) >= _TICKS_MIN for i in at[(k, 0)] | at[(k, 1)] | between[k]}


def dashed_lines(graph: GraphOut, paths: list[Path], inside: Callable[[Point], bool]) -> list[DashLine]:
    """Dashed lines drawn as small filled quadrilaterals: per colour, the
    dashes chained left to right, with a corner wherever the direction of
    successive dashes changes (or, on a dense labelled x axis, the line read
    at each label)."""
    w = width(graph["rect"])
    series: list[DashLine] = [ln for p in paths if p.fill and not p.stroke and (ln := _pattern_line(p, graph, inside)) is not None]
    whole = {sr["idx"] for sr in series}
    whole |= _filled_ticks(graph, paths)
    dashes, bent_ends, stubs, dots, right = _filled_dashes(graph, [p for p in paths if p.idx not in whole] if whole else paths, inside)
    _drop_grid_dashes(graph, dashes, stubs, dots)
    groups = _dash_groups(graph, dashes, stubs)
    if right:
        # (pieces end to end, a solid line drawn in pieces, stay: ssrn-
        # 282172-031's "software high", a piece from year to year)
        def joined(ds: list[tuple[Point, Point, int]]) -> bool:
            gaps = [math.dist(p[1], q[0]) for p, q in zip(ds, ds[1:])]
            return bool(gaps) and sum(1 for g in gaps if g <= _SOLID_GAP_PT) >= _SOLID_SHARE * len(gaps)
        groups = [(rgb, ds) for rgb, ds in groups
                  if median(math.dist(a, b) for a, b, _ in ds) <= _DASH_RIGHT_MAX_PT or joined(ds)]
    for rgb, ds in groups:
        # (bent dashes only among straight ones, half the chain or more: a
        # stacked area's band pieces of five to eight edges are no dashes -
        # 1-s2.0-S0166497225000653-main-010)
        if len(ds) < _DASHED_MIN or _BENT_SHARE * len(ds) < exact_sum(1 for a, b, _ in ds if (a, b) in bent_ends):
            continue
        # gaps between dashes are short; the chain must run left to right
        gap = median(ds[i + 1][0][0] - ds[i][1][0] for i in range(len(ds) - 1))
        if gap > _DASHED_GAP_FRAC * w:
            continue
        pts = [ds[0][0]]
        for (a1, b1, _), (a2, b2, _) in zip(ds, ds[1:]):
            d1 = (b1[0] - a1[0], b1[1] - a1[1])
            d2 = (b2[0] - a2[0], b2[1] - a2[1])
            ang = abs(math.atan2(d1[0] * d2[1] - d1[1] * d2[0], d1[0] * d2[0] + d1[1] * d2[1]))
            if ang > math.radians(2):
                v = line_intersection(a1, d1, a2, d2)
                if v and b1[0] - DASH_JOIN_PT <= v[0] <= a2[0] + DASH_JOIN_PT:
                    pts.append(v)              # corner in the gap
                elif v and a1[0] <= v[0] <= b1[0]:
                    pts.append(v)              # corner inside a dash
        pts.append(ds[-1][1])
        lens = [math.dist(a, b) for a, b, _ in ds]
        dirs = [math.atan2(b[1] - a[1], b[0] - a[0]) for a, b, _ in ds]
        if median(lens) <= _DOT_MAX_PT and max(dirs) - min(dirs) <= math.radians(_DOT_SAME_DEG):
            # (dots all slanted one way, like a pen's nib, whatever the
            # curve does: the line runs through their middles -
            # BassModelWithExplanatoryParameters-003's Excel dotted curves,
            # 101 parallelograms 0.75 x 0.3 pt each)
            mids = [((a[0] + b[0]) / 2, (a[1] + b[1]) / 2) for a, b, _ in ds]
            pts = simplify([ds[0][0], *mids, ds[-1][1]], max(SAME_POINT_PT, _DOT_TOL_FRAC * median(lens)))
        # on a dense labelled x axis (dates, categories) every series has its
        # corners at the label positions: read the dashed line there, as
        # gentle bends between dashes are easy to miss
        xs_lab = sorted(t for t, _ in graph["x"].get("ticks", ()))
        # (on a scale whose ticks part categories the corners are read at
        # each category afterwards: lines.resample.at_slots)
        if graph["x"]["map"]["kind"] != "log" and len(xs_lab) >= _DASHED_MIN and \
                slot_places(graph, ds[0][0][0], ds[-1][1][0]) is None:
            samp = _sample_chain(ds, xs_lab)
            # (on a category axis a line's points can only be at the
            # categories: ssrn-305481-031's dashed lines bend a little at
            # many dash joints, and gave 40 corners for 23 years)
            if len(samp) >= len(pts) - 1 or (is_nominal(graph["x"]) and samp):
                pts = samp
        # (gaps far wider than the dash pattern's: no line there - a value
        # missing, Ernkvist_PhD-090's 1989, its two neighbours not joined)
        gaps = [(ds[i][1][0], ds[i + 1][0][0], math.dist(ds[i][1], ds[i + 1][0])) for i in range(len(ds) - 1)]
        usual = median([g for *_, g in gaps]) if gaps else 0.0
        # (less a usual gap at either end: the line may end in a gap of its
        # pattern - Ernkvist_PhD-090's 1988, 1.2 pt past its last dash)
        holes = [(u + usual, v - usual) for u, v, g in gaps
                 if usual > 0 and g > _HOLE_GAPS * usual and v - u > 2 * usual]
        # (pieces end to end with no gaps are a solid line drawn in pieces,
        # one a segment: ssrn-282172-031's "software high", named by the
        # legend's solid sample, not the dashed ones)
        solid = bool(gaps) and sum(1 for *_, g in gaps if g <= _SOLID_GAP_PT) >= _SOLID_SHARE * len(gaps)
        series.append({"pts": pts, "rgb": rgb, "dashed": not solid, "width": 0.0 if solid else None, "idx": min(d[2] for d in ds),
                       "dash_lens": [math.dist(a, b) for a, b, _ in ds], "steps": sorted({d[2] for d in ds}),
                       "holes": holes})
    used = {i for sr in series for i in sr["steps"]}   # (dashes of a chain too short for a line are free)
    series += _dotted_lines(dots, dashes, used, w, series)
    return series


_SOLID_GAP_PT = 1.0      # pieces under 1 pt apart end to end: a solid line (ssrn-282172-031)
_SOLID_SHARE = 0.8       # (80% of the gaps: a piece may be missing)
_DOTTED_PIECE_PT = 2.0   # a dot of a dotted line: a four-sided piece 2 pt long or less (logpaper5Rediscoveries-008)
_DOTTED_REACH_PT = 6.0   # dots within 6 pt of one another make one run
_DOTTED_MIN = 8          # a dotted line: 8 dots or more (a legend's sample has fewer)
_DOTTED_SPAN_FRAC = 0.1  # spanning a tenth of the plot's width or more
_DOTTED_SQUARE = 0.1     # a tile: an axis-aligned square, sides equal within 10% (ESEUR-slowpages)
_DOTTED_CROWD = 5        # a dot with over five others within reach is in a crowd: tiles (gopinath2014mutations-004)
_DOTTED_STRAY = 2.0      # a dot off the line through its neighbours by over 2 dot sizes is a stray (logpaper5Rediscoveries-007)
_DOTTED_ON_LINE_PT = 1.0  # a dot within 1 pt of a line found is that line's (BassModelWithExplanatoryParameters-003)
_DOTTED_JOINT_PT = 0.3   # a piece sharing a corner with a dash (within 0.3 pt) is the dashed line's joint


def _tile_like(q: list[Point]) -> bool:
    """Whether a four-sided piece is an axis-aligned square (sides level or
    upright, within 0.01 pt, of one length within 10%)."""
    if len(q) != 4:
        return False
    e = [(q[(k + 1) % 4][0] - q[k][0], q[(k + 1) % 4][1] - q[k][1]) for k in range(4)]
    if not all(abs(dx) <= 0.01 or abs(dy) <= 0.01 for dx, dy in e):
        return False
    a, b = math.hypot(*e[0]), math.hypot(*e[1])
    return max(a, b) > 0 and abs(a - b) <= _DOTTED_SQUARE * max(a, b)


def _dotted_lines(dots: dict[RGB | None, list[tuple[list[Point], int]]], dashes: dict[RGB | None, list[Dash]],
                  used: set[int], w: float,
                  found: Sequence[AnyLine] = ()) -> list[DashLine]:
    """Dotted lines of dots too square to show a direction (Excel through
    PScript5: logpaper5Rediscoveries-008's W and BadFix curves, rectangles
    0.78 x 1.56 pt and rhombi turned along the curve): per colour, the small
    four-sided pieces (2 pt or less) that are no dash of a line found, nor a
    joint of a dashed line (sharing a corner with a dash, within 0.3 pt), in runs of pieces within 6 pt of one another - 8 or more,
    spanning a tenth of the plot's width.  The line runs through their
    middles, left to right, simplified to within half a dot."""
    out: list[DashLine] = []
    # (every colour's dots, for the crowds: a heat map's tiles of one colour
    # stand apart, among others' - ESEUR-slowpages)
    cell = _DOTTED_REACH_PT
    grid: dict[tuple[int, int], list[Point]] = {}
    for qs in dots.values():
        for q0, _i0 in qs:
            grid.setdefault((int(q0[0][0] // cell), int(q0[0][1] // cell)), []).append(q0[0])
    for rgb, ps in dots.items():
        # (stubs are free: a dotted line's dots may be 2 : 1, chained as
        # stubs only beside dashes of their own colour)
        ends = [v for a, b, _ in dashes.get(rgb, []) for v in (a, b)]
        dash_idx = {d[2] for d in dashes.get(rgb, [])}
        dash_pts = [q for q, i in ps if i in dash_idx]
        free = [(q, i) for q, i in ps if i not in used and i not in dash_idx]
        if len(free) < _DOTTED_MIN:
            continue
        # (the corners of every dash of the colour, for the joints)
        # (dots in a crowd - over five others of any colour within reach - are tiles, no
        # dotted line: gopinath2014mutations-004's and ESEUR's heat maps; a
        # dotted line's dot has two or so either side)
        def crowded(q: list[Point]) -> bool:
            k = (int(q[0][0] // cell), int(q[0][1] // cell))
            n = -1                                    # (itself)
            for dx, dy in itertools.product((-1, 0, 1), repeat=2):
                for o in grid.get((k[0] + dx, k[1] + dy), ()):
                    if math.dist(o, q[0]) <= _DOTTED_REACH_PT:
                        n += 1
                        if n > _DOTTED_CROWD:
                            return True
            return False
        free = [(q, i) for q, i in free if not crowded(q)]
        joints = [v for q in dash_pts for v in q] + ends
        free = [(q, i) for q, i in free if not any(math.dist(v, c) <= _DOTTED_JOINT_PT for v in q for c in joints)]
        # (dots on a line found already are its own, left over:
        # BassModelWithExplanatoryParameters-003's dotted curves, read
        # through the middles of most of their dots)
        segs = [(a, b) for sr in found if sr["rgb"] == rgb for a, b in zip(sr["pts"], sr["pts"][1:])]
        if segs:
            def on_line(q: list[Point], segs: list[tuple[Point, Point]] = segs) -> bool:
                c = (exact_sum(v[0] for v in q) / len(q), exact_sum(v[1] for v in q) / len(q))
                return any(math.dist(c, nearest_on_segment(c, a, b)) <= _DOTTED_ON_LINE_PT for a, b in segs
                           if min(a[0], b[0]) - 2 <= c[0] <= max(a[0], b[0]) + 2)
            free = [(q, i) for q, i in free if not on_line(q)]
        # (axis-aligned squares are tiles: the sparse edges of ESEUR-
        # slowpages' heat maps; Excel's dots are oblongs and rhombi turned
        # along the curve)
        free = [(q, i) for q, i in free if not _tile_like(q)]
        mids = [((exact_sum(v[0] for v in q) / len(q), exact_sum(v[1] for v in q) / len(q)), max(math.dist(q[k], q[(k + 1) % len(q)]) for k in range(len(q))), i)
                for q, i in free]
        mids.sort()
        runs: list[list[tuple[Point, float, int]]] = []
        for m in mids:
            for r in runs:
                if any(math.dist(m[0], o[0]) <= _DOTTED_REACH_PT for o in r[-4:]):
                    r.append(m)
                    break
            else:
                runs.append([m])
        for r in runs:
            if len(r) < _DOTTED_MIN or r[-1][0][0] - r[0][0][0] < _DOTTED_SPAN_FRAC * w:
                continue
            size = median(z for _, z, _ in r)
            # (a stray dot of a line beside it, off the line through its
            # neighbours by over two dot sizes, is left out: logpaper5-
            # Rediscoveries-007's Year 3 took a dot 6.6 pt off at one x)
            cs = [c for c, _, _ in r]
            keep = [cs[0]] + [b for a, b, c in zip(cs, cs[1:], cs[2:])
                              if math.dist(b, nearest_on_segment(b, a, c)) <= _DOTTED_STRAY * size] + [cs[-1]]
            pts = simplify(keep, max(SAME_POINT_PT, 0.5 * size))
            out.append({"pts": pts, "rgb": rgb, "dashed": True, "width": None, "idx": min(i for *_, i in r),
                        "dash_lens": [z for _, z, _ in r], "steps": sorted({i for *_, i in r}), "holes": []})
    return out


_CHAIN_OVERLAP_FRAC = 0.1  # several lines: 10% of successive dashes side by side in x


_CHAIN_APART_PT = 2.0      # (more than 2 pt apart across)


_CHAIN_BACK_PT = 10.0      # a dash starting 10 pt left of the last one drawn begins another line


def _dash_chains(ds: list[Dash]) -> list[list[Dash]]:
    """The dashes of one colour (sorted by left end) as the lines they make.
    One line when they follow one another in x; when one in ten successive
    pairs or more stand side by side (overlapping in x, over 2 pt apart),
    several lines, parted by drawing order: a program draws a line's dashes
    one after another from left to right, so a dash starting well left of
    the one drawn before it (by 10 pt or more) begins another line
    (ssrn-305481-031: Excel's three series, one after another)."""
    if len(ds) < 2:
        return [ds]
    side = sum(1 for d1, d2 in zip(ds, ds[1:]) if d2[0][0] < d1[1][0] - 0.1 and
               abs(d2[0][1] - _y_at(d1, d2[0][0])) > _CHAIN_APART_PT)
    if side < _CHAIN_OVERLAP_FRAC * (len(ds) - 1):
        return [ds]
    chains: list[list[tuple[Point, Point, int]]] = []
    for d in sorted(ds, key=lambda d: d[2]):
        if chains and d[0][0] >= chains[-1][-1][1][0] - _CHAIN_BACK_PT:
            chains[-1].append(d)
        else:
            chains.append([d])
    return [sorted(c) for c in chains]


def _y_at(d: tuple[Point, Point, float], x: float) -> float:
    """The height of dash d's centre line at x (its nearer end beyond it)."""
    (ax, ay), (bx, by), _ = d
    if bx == ax:
        return ay
    f = min(1.0, max(0.0, (x - ax) / (bx - ax)))
    return ay + f * (by - ay)


def _sample_chain(ds: list[Dash], xs: list[float]) -> list[Point]:
    """The chained dashes `ds` read (interpolated) at each x of `xs` that
    the chain reaches, within half a label spacing of its ends (a dash
    pattern may stop short of the line's last corner)."""
    chain = []
    for a, b, _ in ds:
        chain += [a, b]
    samp = []
    reach = 0.5 * min(b - a for a, b in zip(xs, xs[1:]))
    for xv in xs:
        if not (chain[0][0] - reach <= xv <= chain[-1][0] + reach):
            continue
        for (u, v) in zip(chain, chain[1:]):
            if u[0] - 1e-9 <= xv <= v[0] + 1e-9 or (xv < chain[0][0] and u is chain[0]) \
                    or (xv > chain[-1][0] and v is chain[-1]):
                f = 0.0 if v[0] == u[0] else (xv - u[0]) / (v[0] - u[0])
                samp.append((xv, u[1] + f * (v[1] - u[1])))
                break
    return samp
