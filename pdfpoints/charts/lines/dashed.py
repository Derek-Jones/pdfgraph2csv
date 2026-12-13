"""Dashed lines drawn as small filled shapes: dashes chained by colour,
corners where their direction changes, holes where values are missing.
"""

from __future__ import annotations

import math
from typing import Callable

from ...geometry import (
    capsule,
    line_intersection,
    median,
    strip_ends,
    vertices,
)
from ...model import RGB, GraphOut, LinePiece, Path, Point, Subpath, is_nominal
from .resample import slot_places
from .shared import _SAME_POINT_PT, Dash, simplify
from .stroked import _DASH_JOIN_PT

_BENT_MIN_SEGS = 5       # a dash bent at a corner: a closed outline of 5 to 8 straight edges (Ernkvist_PhD-109: 6)
_BENT_MAX_SEGS = 8        # (Ernkvist_PhD-109: 5 to 7)
_BENT_SHARE = 0.5         # at most half a dashed line's dashes bent (Ernkvist_PhD-109: 3 of 12)
_HOLE_GAPS = 3           # a gap over 3 times the usual dash gap: a hole in the line (Ernkvist_PhD-090: 8)


_DASH_ASPECT = 2.5       # a dash is 2.5 times as long as wide or more


_SHORT_DASH_ASPECT = 1.8  # (1.8 when one colour draws several dashed lines)


_DASH_MAX_FRAC = 0.1     # and under 10% of the plot


_DASHED_MIN = 6          # 6 dashes or more


_DASHED_GAP_FRAC = 0.05  # a dash gap under 5% of the plot's width


_GRID_ROW_PT = 0.05      # a dashed grid line: its dashes level and in one row within 0.05 pt,


_GRID_ROW_SPAN = 0.8     # across 80% of the plot's width or more,


_GRID_ROW_TICK_PT = 0.5  # on a y tick within 0.5 pt


_DOT_MAX_PT = 1.5        # dots: dashes 1.5 pt long or less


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


def dashed_lines(graph: GraphOut, paths: list[Path], inside: Callable[[Point], bool]) -> list[LinePiece]:
    """Dashed lines drawn as small filled quadrilaterals: per colour, the
    dashes chained left to right, with a corner wherever the direction of
    successive dashes changes (or, on a dense labelled x axis, the line read
    at each label)."""
    x0, y0, x1, y1 = graph["rect"]
    w, h = x1 - x0, y1 - y0
    dashes: dict[RGB | None, list[Dash]] = {}   # colour -> its dashes
    bent_ends: set[tuple[Point, Point]] = set()  # (the ends of dashes bent round a corner)
    stubs: dict[RGB | None, list[Dash]] = {}    # (shorter dashes, under 2.5 : 1 - see below)
    # (the plot box may reach past the axis lines to the ends of ticks
    # drawn outwards as filled dashes: those outside the lines are ticks -
    # Google-consumer-workloads-data-movement-004's y ticks, read as a line)
    ya, xa = graph["y"], graph["x"]
    left = ya["pos"] if ya.get("has_line") and ya.get("orient") == "y" and ya["pos"] > x0 + 0.5 else None
    foot = xa["pos"] if xa.get("has_line") and xa.get("orient") == "x" and xa["pos"] > y0 + 0.5 else None
    for p in paths:
        if not p.fill or p.stroke:
            continue
        for sp in p.subpaths:
            # (round-capped dashes, and dashes bent where the line turns -
            # Ernkvist_PhD-109's, six edges at each year - by their ends)
            # (a round-capped dash by its centre line; else one bent where
            # the line turns, 5 to 8 edges, by its spread - Ernkvist_PhD-109's,
            # square-capped, its bend at times rounded)
            closed = sp.closed or math.dist(sp.start, sp.segs[-1][-1]) <= _SAME_POINT_PT
            may_bend = _BENT_MIN_SEGS <= len(sp.segs) <= _BENT_MAX_SEGS and closed
            if sp.segs.has_curves() or may_bend:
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
    # (dashed grid lines drawn as filled dashes are no data: level rows
    # across the plot on the y ticks - Google-consumer-workloads-data-
    # movement-004's, all of a figure in one path, with no drawing order
    # to part them, chained into one line zigzagging between them)
    yticks = [t for t, _ in graph["y"].get("ticks", ())]
    if yticks:
        for kind in (dashes, stubs):
            for rgb, ds in list(kind.items()):
                rows: dict[int, list[Dash]] = {}
                for d in ds:
                    if abs(d[0][1] - d[1][1]) <= _GRID_ROW_PT:
                        rows.setdefault(round(d[0][1] / _GRID_ROW_PT), []).append(d)
                grid = set()
                for row in rows.values():
                    y = row[0][0][1]
                    if len(row) >= _DASHED_MIN and \
                            max(d[1][0] for d in row) - min(d[0][0] for d in row) >= _GRID_ROW_SPAN * w and \
                            any(abs(y - t) <= _GRID_ROW_TICK_PT for t in yticks):
                        grid |= {id(d) for d in row}
                if grid:
                    kind[rgb] = [d for d in ds if id(d) not in grid]
    series: list[LinePiece] = []
    groups = []
    for rgb, ds in dashes.items():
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
    for rgb, ds in groups:
        # (bent dashes only among straight ones, half the chain or more: a
        # stacked area's band pieces of five to eight edges are no dashes -
        # 1-s2.0-S0166497225000653-main-010)
        if len(ds) < _DASHED_MIN or _BENT_SHARE * len(ds) < sum(1 for a, b, _ in ds if (a, b) in bent_ends):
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
                if v and b1[0] - _DASH_JOIN_PT <= v[0] <= a2[0] + _DASH_JOIN_PT:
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
            pts = simplify([ds[0][0], *mids, ds[-1][1]], max(_SAME_POINT_PT, _DOT_TOL_FRAC * median(lens)))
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
        series.append({"pts": pts, "rgb": rgb, "style": ("dashed",), "idx": min(d[2] for d in ds),
                       "dash_lens": [math.dist(a, b) for a, b, _ in ds], "steps": sorted({d[2] for d in ds}),
                       "holes": holes})
    return series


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
    chains = []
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
