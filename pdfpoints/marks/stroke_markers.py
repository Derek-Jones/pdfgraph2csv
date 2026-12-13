"""Markers drawn as a single short stroke: the "|" (or "-") mark that
pgfplots and matplotlib put at each vertex of a line (shapes "vline" and
"hline").  A lone stroke is
otherwise no marker (tick marks, grid lines, error bars, hatching), so a
set must show itself to be one: strokes of one colour and length sitting
on the vertices of a data line of their colour.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, NamedTuple

from ..geometry import single_line
from ..model import RGB, GraphGeometry, Path, Point, Symbol
from ..parts import upright_rect
from ..spatial import PointGrid

if TYPE_CHECKING:
    from ..page import Page


_STROKE_MARKER_MAX_PT = 6.0  # a stroke marker is no longer than 6 pt
_STROKE_LEVEL_PT = 0.01      # upright or level: its ends within 0.01 pt across
_STROKE_WIDTH_FRAC = 0.1     # drawn at least a tenth as wide as it is long (not a hairline)
_STROKE_SAME_FRAC = 0.05     # a set's strokes of one length within 5%
_ON_VERTEX_PT = 0.5          # its middle on a vertex of the line within 0.5 pt
_LINE_MIN_VERTICES = 5       # a data line of 5 vertices or more
_ON_VERTICES_MIN = 5         # five strokes or more on its vertices
_ON_VERTICES_SHARE = 0.8     # at 80% of its vertices or more
_CAP_PT = 0.2                # a stroke capped at an end (an error bar): a crossing stroke within 0.2 pt
_STACK_FRAC = 0.5            # a stroke in a stack (a shape drawn in strokes): a parallel one within half its length across


class _Stroke(NamedTuple):
    """A short upright or level stroke drawn alone: its middle, length,
    direction, colour, drawing step and the path it belongs to."""
    mid: Point
    length: float
    upright: bool
    rgb: RGB | None
    path: Path


def _strokes(paths: list[Path], have: set[int]) -> list[_Stroke]:
    """The upright or level strokes of one segment, 6 pt long or less and
    at least a tenth as wide as long (hairlines are the pixel columns of a
    marker drawn in strokes: 2021-GPCE's squares, 0.04 pt wide and 0.83 pt
    long), of stroked paths with no fill that no symbol was made from."""
    out: list[_Stroke] = []
    for p in paths:
        if not p.stroke or p.fill or p.idx in have:
            continue
        for sp in p.subpaths:
            seg = single_line(sp)
            if seg is None:
                continue
            a, b = seg
            if abs(a[0] - b[0]) <= _STROKE_LEVEL_PT:
                ln, up = abs(a[1] - b[1]), True
            elif abs(a[1] - b[1]) <= _STROKE_LEVEL_PT:
                ln, up = abs(a[0] - b[0]), False
            else:
                continue
            lw = p.style[0] if p.style is not None else None     # (line width)
            if 0 < ln <= _STROKE_MARKER_MAX_PT and (lw is None or lw >= _STROKE_WIDTH_FRAC * ln):
                out.append(_Stroke(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), ln, up, p.stroke_rgb, p))
    return out


def _alone(ss: list[_Stroke]) -> list[_Stroke]:
    """The strokes neither capped at an end by a crossing stroke of their
    colour (within 0.2 pt: an error bar's cap) nor beside a parallel stroke
    of their colour (within half their length across, overlapping along:
    one of the stacked hairlines a marker is drawn with - 2021-GPCE's
    discs drawn as rows of pixels)."""
    # (a partner lies within the longest stroke, or half a stroke and a
    # cap, of a stroke's middle, either way: one ring of cells that size -
    # two rings looked at 25 cells, ESEUR page 308's 50 000 strokes 15 s)
    reach = max((s.length for s in ss), default=1.0)
    grid: PointGrid[_Stroke] = PointGrid(max(reach, reach / 2 + _CAP_PT))
    for s in ss:
        grid.add(s, s.mid[0], s.mid[1])
    out = []
    for s in ss:
        h = s.length / 2
        ends = ((s.mid[0], s.mid[1] - h), (s.mid[0], s.mid[1] + h)) if s.upright else \
            ((s.mid[0] - h, s.mid[1]), (s.mid[0] + h, s.mid[1]))
        k = 0 if s.upright else 1             # across the stroke
        bad = False
        for o in grid.near(s.mid[0], s.mid[1]):
            if o is s or o.rgb != s.rgb:
                continue
            if o.upright != s.upright:
                if any(abs(o.mid[0] - e[0]) <= _CAP_PT and abs(o.mid[1] - e[1]) <= _CAP_PT for e in ends):
                    bad = True
                    break
            elif abs(o.mid[k] - s.mid[k]) <= _STACK_FRAC * s.length and \
                    abs(o.mid[1 - k] - s.mid[1 - k]) < (o.length + s.length) / 2:
                bad = True
                break
        if not bad:
            out.append(s)
    return out


def _line_vertices(paths: list[Path], graphs: list[GraphGeometry]) -> dict[RGB | None, list[list[Point]]]:
    """The vertices of the stroked lines of each colour (five or more,
    straight segments), starting inside a graph (Bach-PhD-132's line of
    233 vertices under its "|" marks)."""
    rects = [g["rect"] for g in graphs]
    lines: dict[RGB | None, list[list[Point]]] = {}
    for p in paths:
        if not p.stroke or p.fill:
            continue
        for sp in p.subpaths:
            if len(sp.segs) + 1 < _LINE_MIN_VERTICES or sp.segs.has_curves():
                continue
            q = [sp.start] + [seg[-1] for seg in sp.segs]
            if any(r[0] <= q[0][0] <= r[2] and r[1] <= q[0][1] <= r[3] for r in rects):
                lines.setdefault(p.stroke_rgb, []).append(q)
    return lines


_RECT_SAME_PT = 0.2  # rectangles of one size (their shorter side) within 0.2 pt
_OBLONG_MIN = 0.3    # a box marker is at least 0.3 as wide as long
_OBLONG_MAX = 0.85   # and under 0.85 (squares are shapes of their own: the outline of a square marker is none)


def mark_line_rectangles(symbols: list[Symbol], paths: list[Path], graphs: list[GraphGeometry]) -> list[Symbol]:
    """Oblong boxes as markers: Employee_Retention_and_Turnover-239's
    hazard curves, an open box 4.2 x 1.9 pt at each of a line's vertices.
    An oblong is otherwise no marker (legend keys, bars, frames), so a set
    must show itself to be one: rectangles of one size (within 0.2 pt),
    fill and colour, whose middles lie on the vertices of a stroked line
    of their colour (within 0.5 pt) - five or more, at 80% of the line's
    vertices or more.  Each is then marked a marker (rows keep it)."""
    if not graphs:
        return symbols
    # (the oblong boxes found as shapes, and those too thin for shapes -
    # shapes.py takes boxes under 1 : 2 for none: that page's are 0.47)
    # (all read from the paths, those found as shapes too: the shape's size
    # is not the box's longer side)
    def spot(idx: int, x: float, y: float) -> tuple[int, float, float]:
        return idx, round(x, 1), round(y, 1)
    have = {spot(sy["idx"], sy["cx"], sy["cy"]) for sy in symbols
            if sy["shape"] != "rectangle" or sy.get("marker")}
    cands: list[Symbol] = []
    # (one path may draw them all: that page's twelve boxes of a series)
    for p in paths:
        for sp in p.subpaths:
            b = upright_rect(sp)
            if b is None or spot(p.idx, (b[0] + b[2]) / 2, (b[1] + b[3]) / 2) in have:
                continue
            w, h = b[2] - b[0], b[3] - b[1]
            if not (0 < min(w, h) and max(w, h) <= _STROKE_MARKER_MAX_PT and
                    _OBLONG_MIN * max(w, h) <= min(w, h) < _OBLONG_MAX * max(w, h)):
                continue
            filled = bool(p.fill) and p.fill_rgb is not None and p.fill_rgb != (1.0, 1.0, 1.0)
            cands.append({"shape": "rectangle", "cx": (b[0] + b[2]) / 2, "cy": (b[1] + b[3]) / 2,
                          "size": max(w, h), "h": min(w, h), "filled": filled,
                          "rgb": p.fill_rgb if filled else p.stroke_rgb, "idx": p.idx, "clip": p.clip,
                          "res": p.draw.res, "tool": p.draw.tool})
    # (by the shorter side: a box cut short by the next one drawn over it
    # is narrower - that page's boxes at 9 and 11, 3.4 pt of 4.2)
    groups: dict[tuple[RGB | None, bool, int], list[Symbol]] = {}
    for sy in cands:
        groups.setdefault((sy["rgb"], bool(sy["filled"]), round(sy["h"] / _RECT_SAME_PT)), []).append(sy)
    groups = {k: v for k, v in groups.items() if len(v) >= _ON_VERTICES_MIN}
    if not groups:
        return symbols
    lines = _line_vertices(paths, graphs)
    marked: set[int] = set()
    for (rgb, _f, _n), ss in groups.items():
        grid: PointGrid[Symbol] = PointGrid(_ON_VERTEX_PT)
        for sy in ss:
            grid.add(sy, sy["cx"], sy["cy"])
        for q in lines.get(rgb, ()):
            on = sum(1 for v in q if any(abs(sy["cx"] - v[0]) <= _ON_VERTEX_PT and abs(sy["cy"] - v[1]) <= _ON_VERTEX_PT
                                         for sy in grid.near(v[0], v[1])))
            if on >= _ON_VERTICES_MIN and on >= _ON_VERTICES_SHARE * len(q):
                marked |= {id(sy) for sy in ss}
                break
    if not marked:
        return symbols
    new: list[Symbol] = []
    for sy in cands:
        if id(sy) in marked:
            sym: Symbol = {**sy, "marker": True}
            del sym["h"]
            new.append(sym)
    taken = {spot(sy["idx"], sy["cx"], sy["cy"]) for sy in new}
    return [sy for sy in symbols if spot(sy["idx"], sy["cx"], sy["cy"]) not in taken] + new


_ALONG_PT = 0.1  # a stroke along a line: both its ends on the line's segments by a vertex within 0.1 pt


def _along(s: _Stroke, q: list[Point], k: int) -> bool:
    """Does stroke s lie along line q at its vertex k (both ends on the
    segments that meet there)?"""
    h = s.length / 2
    ends = [(s.mid[0], s.mid[1] - h), (s.mid[0], s.mid[1] + h)] if s.upright else \
        [(s.mid[0] - h, s.mid[1]), (s.mid[0] + h, s.mid[1])]
    segs = [(q[i], q[i + 1]) for i in (k - 1, k) if 0 <= i < len(q) - 1]

    def on(e: Point) -> bool:
        for a, b in segs:
            dx, dy = b[0] - a[0], b[1] - a[1]
            L2 = dx * dx + dy * dy
            t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((e[0] - a[0]) * dx + (e[1] - a[1]) * dy) / L2))
            if math.dist((a[0] + t * dx, a[1] + t * dy), e) <= _ALONG_PT:
                return True
        return False
    return all(on(e) for e in ends)


def add_stroke_markers(symbols: list[Symbol], paths: list[Path], graphs: list[GraphGeometry], *, page: Page) -> list[Symbol]:
    """Single short strokes as markers (Bach-PhD-132's "best of 100 random
    shuffles", pgfplots' "|" mark at each of a line's 233 vertices, 1.6 pt
    long): upright or level strokes drawn alone, 6 pt long or less, of one
    colour, direction and length (within 5%), each alone (_alone: no
    cap, no parallel stroke of its colour beside it), whose middles lie on the
    vertices of a stroked line of their colour (within 0.5 pt) - five or
    more, at 80% of the line's vertices or more (a line of five vertices
    or more, inside a graph).  Every stroke of such a set on the page is
    then a marker (its legend sample too) of shape "vline" (upright) or
    "hline" (level), matplotlib's names for its "|" and "_" markers."""
    if not graphs:
        return symbols
    have = {s["idx"] for s in symbols}
    strokes = _strokes(paths, have)
    if len(strokes) < _ON_VERTICES_MIN:
        return symbols
    # (copies on one spot judged once: ThomasBockPhD-073's 49 000 plus
    # markers on one spot, each with a stroke of its own)
    copies: dict[tuple[float, float, float, bool, RGB | None], list[_Stroke]] = {}
    for s in strokes:
        copies.setdefault((round(s.mid[0], 2), round(s.mid[1], 2), round(s.length, 2), s.upright, s.rgb), []).append(s)
    kept = {id(s) for s in _alone([c[0] for c in copies.values()])}
    strokes = [s for c in copies.values() if id(c[0]) in kept for s in c]
    lines = _line_vertices(paths, graphs)
    if not lines:
        return symbols
    groups: dict[tuple[RGB | None, bool], list[_Stroke]] = {}
    for s in strokes:
        if s.rgb in lines:
            groups.setdefault((s.rgb, s.upright), []).append(s)
    out = list(symbols)
    for (rgb, _up), ss in groups.items():
        ref = sorted(s.length for s in ss)[len(ss) // 2]
        ss = [s for s in ss if abs(s.length - ref) <= _STROKE_SAME_FRAC * ref]
        grid: PointGrid[_Stroke] = PointGrid(_ON_VERTEX_PT)
        for s in ss:
            grid.add(s, s.mid[0], s.mid[1])
        found = False
        for q in lines[rgb]:
            # (a stroke lying along the line is a piece of it, no marker:
            # langdon_2022_TELO-019's gnuplot steps, drawn level piece by
            # piece beside their lines)
            on = sum(1 for k, v in enumerate(q) if any(
                abs(s.mid[0] - v[0]) <= _ON_VERTEX_PT and abs(s.mid[1] - v[1]) <= _ON_VERTEX_PT and
                not _along(s, q, k) for s in grid.near(v[0], v[1])))
            if on >= _ON_VERTICES_MIN and on >= _ON_VERTICES_SHARE * len(q):
                found = True
                break
        if not found:
            continue
        for s in ss:
            p = s.path
            out.append({"shape": "vline" if s.upright else "hline", "cx": s.mid[0], "cy": s.mid[1],
                        "size": s.length, "filled": False,
                        "rgb": s.rgb, "idx": p.idx, "clip": p.clip, "res": p.draw.res, "tool": p.draw.tool})
    return out
