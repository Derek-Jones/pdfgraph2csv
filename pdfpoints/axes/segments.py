"""The page's strokes and lines: open strokes (tick candidates), all lines
(axis lines), dark lines (panel borders); background blocks and tiled
backgrounds giving grid and axis lines.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from collections.abc import Set as AbstractSet
from typing import TYPE_CHECKING

from ..geometry import (
    axis_aligned,
    height,
    straight_segments,
    subpath_bbox,
    thin_rect_line,
    vertices,
    width,
)
from ..model import Box, Line, Path, Subpath
from ..parts import parts_of, touching_groups
from .build import LINE_TOL_FRAC

if TYPE_CHECKING:
    from ..page import Page


_OUTLINED_OVERLAP_FRAC = 0.8  # the two sides of an outlined stroke overlap by 80%
_OUTLINED_SIDE_PT = 0.01      # and are more than 0.01 pt apart


def outlined_stroke_lines(subpaths: list[Subpath], min_len: float = 20.0, max_width: float = 2.0) -> list[tuple[str, float, float, float]]:
    """The centre lines of long straight strokes converted to filled
    outlines that are not thin bars on their own: a panel border drawn as
    the band between an outer and an inner rectangle (two contours, or one
    contour joining them).  Two parallel edges at most `max_width` apart,
    each at least `min_len` long and overlapping along most of their
    length, are the two sides of one stroke."""
    edges: dict[str, list[tuple[float, float, float]]] = {"h": [], "v": []}
    for a, b in straight_segments(subpaths):
        aa = axis_aligned(a, b)
        if aa and aa[2] - aa[1] >= min_len:
            edges[aa[0]].append(aa[1:])
    out = []
    for k, es in edges.items():
        es.sort(key=lambda e: e[2])
        used = set()
        for i, (lo, hi, pos) in enumerate(es):
            if i in used:
                continue
            for j in range(i + 1, len(es)):
                lo2, hi2, pos2 = es[j]
                if pos2 - pos > max_width:
                    break
                if j in used or pos2 - pos <= _OUTLINED_SIDE_PT:
                    continue
                ov = min(hi, hi2) - max(lo, lo2)
                if ov >= _OUTLINED_OVERLAP_FRAC * min(hi - lo, hi2 - lo2):
                    out.append((k, max(lo, lo2), min(hi, hi2), (pos + pos2) / 2))
                    used.update((i, j))
                    break
    return out


def page_segments(paths: Sequence[Path], *, page: Page) -> tuple[dict[str, list[Line]], dict[str, list[Line]], dict[str, list[Line]]]:
    """The page's horizontal and vertical pieces (_page_segments), made once
    for find_axes and nongraphs.ruled_tables (page.index).  Not to be
    changed: take copies."""
    return page.index.get("segments", paths, lambda: _page_segments(paths, page=page))


_DARK_SUM = 1.5    # a dark line: its colour's channels sum under 1.5
_TICK_MAX_PT = 12  # tick candidates are at most 12 pt long
_CHAIN_TICKS_MAX = 500  # pieces of an open chain of 500 or fewer may be ticks
_STUB_FRAC = 0.6         # a filled tick may be stubby: as wide as 0.6 of its length (zheng-phd-129: 0.48)
_STUB_AXIS_MIN_PT = 30   # when it stands on a stroked line 30 pt long or more (zheng-phd-129: 302)
_STUB_ON_PT = 0.2        # its end on the line within 0.2 pt (zheng-phd-129: 0)
_RING_MIN_SEGS = 3      # an open path of 3 segments or more
_RING_END_PT = 0.01     # ending at its start (within 0.01 pt) is an outline


def _stub_ticks(paths: Sequence[Path]) -> dict[tuple[int, int], tuple[str, Line]]:
    """Filled rectangles too stubby for thin_rect_line (up to 0.6 times as
    wide as long), at most 12 pt long, standing on a long stroked line with
    one end: tick marks, {(path idx, subpath no): (direction, centre line)}.
    zheng-phd-129's x ticks, 0.9 to 1.1 pt wide and 2.3 pt long: those
    over 0.4 of their length (thin_rect_line) were lost, four of ten."""
    flat: list[Line] = []
    upright: list[Line] = []
    for p in paths:
        if p.stroke and len(p.subpaths) == 1 and len(p.subpaths[0].segs) == 1 and p.subpaths[0].segs[0][0] == "l":
            (ax, ay), (bx, by) = p.subpaths[0].start, p.subpaths[0].segs[0][1]
            if abs(ay - by) < _STUB_ON_PT and abs(ax - bx) >= _STUB_AXIS_MIN_PT:
                flat.append(Line(min(ax, bx), max(ax, bx), ay))
            elif abs(ax - bx) < _STUB_ON_PT and abs(ay - by) >= _STUB_AXIS_MIN_PT:
                upright.append(Line(min(ay, by), max(ay, by), ax))
    out: dict[tuple[int, int], tuple[str, Line]] = {}
    if not flat and not upright:
        return out
    for p in paths:
        if not p.fill or p.stroke:
            continue
        for k, sp in enumerate(p.subpaths):
            if len(sp.segs) not in (3, 4) or any(q[0] != "l" for q in sp.segs):
                continue
            vs = vertices(sp)
            if any(abs(a[0] - b[0]) > _STUB_ON_PT and abs(a[1] - b[1]) > _STUB_ON_PT
                   for a, b in zip(vs, vs[1:] + vs[:1])):
                continue
            x0, y0, x1, y1 = subpath_bbox(sp)
            w, h = x1 - x0, y1 - y0
            if h >= w and 0 < h <= _TICK_MAX_PT and w <= _STUB_FRAC * h and any(
                    ln[0] <= x0 and x1 <= ln[1] and (abs(y0 - ln[2]) <= _STUB_ON_PT or abs(y1 - ln[2]) <= _STUB_ON_PT)
                    for ln in flat):
                out[(p.idx, k)] = ("v", Line(y0, y1, (x0 + x1) / 2))
            elif w > h and 0 < w <= _TICK_MAX_PT and h <= _STUB_FRAC * w and any(
                    ln[0] <= y0 and y1 <= ln[1] and (abs(x0 - ln[2]) <= _STUB_ON_PT or abs(x1 - ln[2]) <= _STUB_ON_PT)
                    for ln in upright):
                out[(p.idx, k)] = ("h", Line(x0, x1, (y0 + y1) / 2))
    return out


def _page_segments(paths: Sequence[Path], *, page: Page) -> tuple[dict[str, list[Line]], dict[str, list[Line]], dict[str, list[Line]]]:
    """The page's horizontal and vertical straight pieces, as three
    {"h": [(lo, hi, pos)], "v": [...]} collections:
      open: pieces of open strokes (and strokes converted to thin filled
            rectangles), the candidates for tick marks and grid lines;
      all:  every straight piece, of which axis lines are made;
      dark: the dark ones, frames and panel borders.
    The minus signs of outlined labels (page.text_facts.minus_paths) are no ticks, and
    the tiles of heat maps (parts.py) are neither ticks nor lines: the box
    of each map's tiles gives its frame's four sides instead."""
    open_: dict[str, list[Line]] = {"h": [], "v": []}
    all_: dict[str, list[Line]] = {"h": [], "v": []}
    dark_: dict[str, list[Line]] = {"h": [], "v": []}
    # (heat map tiles are no ticks and no lines: parts.py)
    # (nor are the strokes of fill patterns: parts._pattern_crosses)
    if page.drawn is not None and page.drawn.paths is paths:
        pt = parts_of(page)
        tiles, skip = pt.tile_paths, pt.tile_paths | pt.pattern_paths
    else:
        tiles = skip = set()
    # the colours of the open strokes at each position, for telling the
    # line samples of a legend (one colour each) from tick marks
    tick_colours: dict[str, dict[float, set[tuple[float, ...] | None]]] = {"h": {}, "v": {}}
    page.axis_facts.tick_colours = tick_colours
    stubs = _stub_ticks(paths)
    for p in paths:
        if p.idx in skip:
            continue
        if not p.stroke:
            if p.fill and p.idx not in page.text_facts.minus_paths:
                # strokes converted to thin filled rectangles
                wide = []
                for ki, sp in enumerate(p.subpaths):
                    ln = thin_rect_line(sp)
                    aa = axis_aligned(*ln) if ln else None
                    if aa is None and (p.idx, ki) in stubs:
                        d, stub = stubs[(p.idx, ki)]
                        aa = (d, stub[0], stub[1], stub[2])
                    if aa:
                        piece = Line(aa[1], aa[2], aa[3])
                        all_[aa[0]].append(piece)
                        open_[aa[0]].append(piece)
                    else:
                        wide.append(sp)
                if wide:
                    dark = sum(p.fill_rgb or (0, 0, 0)) < _DARK_SUM
                    for k, lo, hi, pos in outlined_stroke_lines(wide):
                        piece = Line(lo, hi, pos)
                        all_[k].append(piece)
                        if dark:
                            dark_[k].append(piece)
            continue
        dark = sum(p.stroke_rgb or (0, 0, 0)) < _DARK_SUM
        for sp in p.subpaths:
            # (an outline drawn back to its start without closing it is
            # closed too: BayesianModelsCog_ReverseEngMind-445's white bars,
            # whose sides stood on the x axis as tick marks)
            ring = sp.closed or (len(sp.segs) >= _RING_MIN_SEGS and
                                 math.dist(sp.start, sp.segs[-1][-1]) <= _RING_END_PT)
            if ring and p.idx not in page.text_facts.minus_paths:
                # a tick drawn as a tiny outlined (and maybe filled)
                # rectangle (InDesign): its centre line is the tick
                ln = thin_rect_line(sp)
                aa = axis_aligned(*ln) if ln else None
                if aa and aa[2] - aa[1] <= _TICK_MAX_PT:
                    piece = Line(aa[1], aa[2], aa[3])
                    open_[aa[0]].append(piece)
                    # its edges are no lines: the ends of a row of such
                    # ticks would join into a false axis line at their tips
                    all_[aa[0]].append(piece)
                    continue
            # (the pieces of a long chain are a curve's steps, no ticks:
            # RAPL_in_Action_Experiences-023's line of 157 000 pieces gave
            # as many tick candidates)
            # (a closed subpath of one line is a line drawn out and back:
            # reportlab's SVG ticks "M x y L x y Z", drawn by cairo as
            # "m l h S" - the user's reportlab-svg-rsvg-sigdigits)
            ticks_too = (not sp.closed or len(sp.segs) == 1) and len(sp.segs) <= _CHAIN_TICKS_MAX
            for a, b in straight_segments([sp]):
                aa = axis_aligned(a, b)
                if not aa:
                    continue
                # (only the part inside its clip box is drawn:
                # 2604.20779v1-027's stacked areas, a rolling average
                # starting 54 pt left of the plot, gave the x axis line
                # their bottom edge out there, and the y axes stood
                # within it, no twin scales)
                if p.clip is not None:
                    aa = _clipped(aa, p.clip)
                    if aa is None:
                        continue
                piece = Line(aa[1], aa[2], aa[3])
                all_[aa[0]].append(piece)
                if dark:
                    dark_[aa[0]].append(piece)
                # (an outline drawn back to its start gives no short sides:
                # its long ones may still be grid lines - 2407.03385v3's
                # heat-map tile edges, 29 pt)
                if ticks_too and not (ring and not sp.closed and aa[2] - aa[1] <= _TICK_MAX_PT):
                    open_[aa[0]].append(piece)
                    rgb = p.stroke_rgb
                    tick_colours[aa[0]].setdefault(round(aa[3], 1), set()).add(
                        tuple(round(c, 2) for c in rgb) if rgb else None)
    # (a heat map's tiles are no lines, but the box they fill is its frame)
    for x0, y0, x1, y1 in (parts_of(page).tile_boxes if tiles else ()):
        all_["h"] += [Line(x0, x1, y0), Line(x0, x1, y1)]
        all_["v"] += [Line(y0, y1, x0), Line(y0, y1, x1)]
    return open_, all_, dark_


_CLIP_EDGE_PT = 0.5  # a line on a clip box's side (within 0.5 pt) is half drawn: kept


def _clipped(aa: tuple[str, float, float, float], clip: Box) -> tuple[str, float, float, float] | None:
    """An axis-aligned piece (direction, lo, hi, pos) cut to the clip box
    it is drawn in; None when none of it is inside."""
    k, lo, hi, pos = aa
    a0, p0, a1, p1 = (clip[0], clip[1], clip[2], clip[3]) if k == "h" else (clip[1], clip[0], clip[3], clip[2])
    if not p0 - _CLIP_EDGE_PT <= pos <= p1 + _CLIP_EDGE_PT:
        return None
    lo, hi = max(lo, a0), min(hi, a1)
    return (k, lo, hi, pos) if hi > lo else None


_LIGHT_MIN = 0.75   # a light background block: channels 0.75 to 0.995
_LIGHT_MAX = 0.995  # (white is no block)


def _light_rects(paths: Iterable[Path]) -> dict[tuple[float, ...], list[Box]]:
    """Light blocks by colour, for paths other than the page's own (the
    catalogue holds those)."""
    rects: dict[tuple[float, ...], list[Box]] = {}
    for p in paths:
        if p.stroke or p.fill_rgb is None:
            continue
        for sp in p.subpaths:
            r = _light_rect(p, sp)
            if r is not None and width(r) >= 2 and height(r) >= 2:
                rects.setdefault(tuple(round(c, 2) for c in p.fill_rgb), []).append(r)
    return rects


def _light_rect(p: Path, sp: Subpath) -> Box | None:
    """(x0, y0, x1, y1) of a filled axis-aligned rectangle in a light,
    not white, colour (a plot background: seaborn, ggplot2), else None."""
    rgb = p.fill_rgb
    if not p.fill or rgb is None or min(rgb) < _LIGHT_MIN or min(rgb) > _LIGHT_MAX:
        return None
    if sp.segs.has_curves() or not 3 <= len(sp.segs) <= 4:
        return None
    pts = vertices(sp)
    xs = sorted({round(x, 2) for x, _ in pts})
    ys = sorted({round(y, 2) for _, y in pts})
    if len(xs) != 2 or len(ys) != 2:
        return None
    return xs[0], ys[0], xs[1], ys[1]


_BLOCK_MIN_PT = 40     # background blocks are 40 pt or more each way
_BLOCKS_MIN = 4        # a tiled background has 4 blocks or more
_TILED_FRAC = 0.8      # covering 80% of their box
_TILE_GAP_PT = 8.0     # the gaps between tiles at most 8 pt
_TILE_GAP_FRAC = 0.15  # and 15% of the blocks beside them
_CLIPPED_BLOCKS = 2  # blocks that are the clipping boxes of drawing: 2 or more
_CLIP_SAME_PT = 0.5  # a block that is a clipping box: its sides within 0.5 pt


def _clips_drawing(r: Box, clips: AbstractSet[tuple[float, ...]]) -> bool:
    """Is box r (within 0.5 pt) the clipping box of some drawing?"""
    return any(all(abs(a - b) <= _CLIP_SAME_PT for a, b in zip(r, c)) for c in clips)


def background_grid(paths: list[Path], hs_all: list[Line], vs_all: list[Line], hs_open: list[Line], vs_open: list[Line], *, page: Page) -> None:
    """Plots without tick marks or axis lines whose grid is drawn on a light
    background (seaborn's darkgrid, ggplot2's theme_grey):
      * one background rectangle with grid lines running across it: its
        edges are the axis lines the grid lines start on;
      * the background tiled with blocks of one colour separated by thin
        gaps (the grid shows through): each gap is a grid line, and the
        outline of the tiled area gives the axis lines - unless two or more
        of the blocks are boxes that drawing is clipped to: those are plots
        side by side, each with its own background (2411.16433v1-066's six
        scatter plots, 5.5 pt apart, their y labels in the gaps).
    Adds the lines (and the gap grid lines) to the segment lists."""
    # (the light blocks of the page's catalogue: parts.py)
    rects = parts_of(page).light_rects if page.drawn is not None and page.drawn.paths is paths else \
        _light_rects(paths)
    clips = {tuple(pc) for p in paths if (pc := p.clip)}

    def edges(box: Box) -> None:
        x0, y0, x1, y1 = box
        hs_all.extend([Line(x0, x1, y0), Line(x0, x1, y1)])
        vs_all.extend([Line(y0, y1, x0), Line(y0, y1, x1)])

    # (blocks in groups that touch across a thin gap: the white cells of
    # rationality-handbook-244's two tables, 129 pt apart, made one tiled
    # background, its outline and gaps axis and grid lines across both)
    for rs in (group for colour in rects.values() for group in touching_groups(colour, _TILE_GAP_PT)):
        big = [r for r in rs if width(r) >= _BLOCK_MIN_PT and height(r) >= _BLOCK_MIN_PT]
        for r in big:
            x0, y0, x1, y1 = r
            tol = max(1.0, LINE_TOL_FRAC * max(x1 - x0, y1 - y0))
            across = sum(1 for lo, hi, pos in vs_open
                         if abs(lo - y0) <= tol and abs(hi - y1) <= tol and x0 < pos < x1) + \
                sum(1 for lo, hi, pos in hs_open
                    if abs(lo - x0) <= tol and abs(hi - x1) <= tol and y0 < pos < y1)
            if across >= 2:
                edges(r)
        if len(rs) < _BLOCKS_MIN:
            continue
        # tiles: blocks whose sides face each other across a thin gap
        ux0, uy0 = min(r[0] for r in rs), min(r[1] for r in rs)
        ux1, uy1 = max(r[2] for r in rs), max(r[3] for r in rs)
        if ux1 - ux0 < _BLOCK_MIN_PT or uy1 - uy0 < _BLOCK_MIN_PT:
            continue
        area = sum((width(r)) * (height(r)) for r in rs)
        if area < _TILED_FRAC * (ux1 - ux0) * (uy1 - uy0):
            continue                          # not a tiled background
        if sum(1 for r in rs if _clips_drawing(r, clips)) >= _CLIPPED_BLOCKS:
            continue                          # plots side by side, each clipped to its own
        xgaps, ygaps = set(), set()
        # a gap is thin: at most 8 pt and 15% of the blocks beside it
        for a in rs:
            for b in rs:
                gx, gy = b[0] - a[2], b[1] - a[3]
                if 0 < gx <= min(_TILE_GAP_PT, _TILE_GAP_FRAC * min(width(a), width(b))) and \
                        min(a[3], b[3]) - max(a[1], b[1]) > 1:
                    xgaps.add(round((a[2] + b[0]) / 2, 2))
                if 0 < gy <= min(_TILE_GAP_PT, _TILE_GAP_FRAC * min(height(a), height(b))) and \
                        min(a[2], b[2]) - max(a[0], b[0]) > 1:
                    ygaps.add(round((a[3] + b[1]) / 2, 2))
        if len(xgaps) + len(ygaps) < 2:
            continue
        for x in xgaps:
            vs_open.append(Line(uy0, uy1, x))
            vs_all.append(Line(uy0, uy1, x))
        for y in ygaps:
            hs_open.append(Line(ux0, ux1, y))
            hs_all.append(Line(ux0, ux1, y))
        edges((ux0, uy0, ux1, uy1))
