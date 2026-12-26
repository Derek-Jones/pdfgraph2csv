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
    bbox_of,
    distinct_places,
    exact_sum,
    height,
    median,
    path_bbox,
    straight_segments,
    subpath_bbox,
    union_box,
    vertices,
    width,
)
from ..model import Box, Line, Path, Point, Subpath, Text, has_centre
from ..normalise.skyline import SKYLINE_FEET, skyline_feet
from ..outlined_strokes import long_strokes, thin_stroke
from ..parts import parts_of, touching_groups
from ..spatial import SortedIndex
from .group_tools import LINE_TOL_FRAC

if TYPE_CHECKING:
    from ..page import Page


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
_THIN_BOX_PT = 1.5       # an axis line drawn as a filled box at most 1.5 pt wide (Dev_productivity_commercial_software-005: 1.0)
_RING_MIN_SEGS = 3      # an open path of 3 segments or more
_RING_END_PT = 0.01     # ending at its start (within 0.01 pt) is an outline


def _stub_ticks(paths: Sequence[Path]) -> dict[tuple[int, int], tuple[str, Line]]:
    """Filled rectangles too stubby for thin_stroke (up to 0.6 times as
    wide as long), at most 12 pt long, standing on a long stroked line with
    one end: tick marks, {(path idx, subpath no): (direction, centre line)}.
    zheng-phd-129's x ticks, 0.9 to 1.1 pt wide and 2.3 pt long: those
    over 0.4 of their length (thin_stroke) were lost, four of ten."""
    flat: list[Line] = []
    upright: list[Line] = []
    for p in paths:
        if p.stroke and len(p.subpaths) == 1 and len(p.subpaths[0].segs) == 1 and p.subpaths[0].segs[0][0] == "l":
            (ax, ay), (bx, by) = p.subpaths[0].start, p.subpaths[0].segs[0][1]
            if abs(ay - by) < _STUB_ON_PT and abs(ax - bx) >= _STUB_AXIS_MIN_PT:
                flat.append(Line(min(ax, bx), max(ax, bx), ay))
            elif abs(ax - bx) < _STUB_ON_PT and abs(ay - by) >= _STUB_AXIS_MIN_PT:
                upright.append(Line(min(ay, by), max(ay, by), ax))
        # (or a thin filled box, both its long sides: Dev_productivity_
        # commercial_software-005's axis lines, boxes 1 pt wide, its ticks
        # filled boxes 2 by 1 pt against their left side)
        elif p.fill and not p.stroke and len(p.subpaths) == 1:
            x0, y0, x1, y1 = subpath_bbox(p.subpaths[0])
            if x1 - x0 <= _THIN_BOX_PT and y1 - y0 >= _STUB_AXIS_MIN_PT:
                upright += [Line(y0, y1, x0), Line(y0, y1, x1)]
            elif y1 - y0 <= _THIN_BOX_PT and x1 - x0 >= _STUB_AXIS_MIN_PT:
                flat += [Line(x0, x1, y0), Line(x0, x1, y1)]
    out: dict[tuple[int, int], tuple[str, Line]] = {}
    if not flat and not upright:
        return out
    for p in paths:
        if not p.fill or p.stroke:
            continue
        for k, sp in enumerate(p.subpaths):
            # (four sides, or five with the last back to the start: Dev_productivity's)
            if len(sp.segs) not in (3, 4, 5) or any(q[0] != "l" for q in sp.segs):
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


def _skyline(sp: Subpath) -> bool:
    """Whether an open chain of straight pieces is the outline of a row of
    bars (normalise.skyline: six or more upright sides on its foot) - its
    sides are no ticks (WRL-98-9-012's stacked bars, each layer's outline
    stroked as one path of 64 pieces, their short sides on the x axis read
    as 32 ticks)."""
    return skyline_feet(sp) >= SKYLINE_FEET


_LEVEL_CHAIN_MIN = 3   # a chain of 3 pieces or more on one line is one line (460-310: 100 pieces of 0.47 pt)
_LEVEL_OFF_PT = 0.01   # its points within 0.01 pt of the line (460-310: 0)


def _level_chain(sp: Subpath) -> tuple[Point, Point] | None:
    """The ends of an open chain of three or more straight pieces that all
    run on along one level or upright line, else None: a function drawn
    through a hundred points, its value the same at each (460-310: R's
    dotted lines at 0 and 1 in every panel, whose pieces of 0.47 pt stood
    on each upright grid line as its tick marks)."""
    if sp.closed or len(sp.segs) < _LEVEL_CHAIN_MIN or sp.segs.has_curves():
        return None
    vs = vertices(sp)
    for k in (0, 1):
        if max(v[1 - k] for v in vs) - min(v[1 - k] for v in vs) <= _LEVEL_OFF_PT:
            along = [v[k] for v in vs]
            if all(a < b for a, b in zip(along, along[1:])) or all(a > b for a, b in zip(along, along[1:])):
                return vs[0], vs[-1]
    return None


_PACKED_MIN = 3        # three bars side by side or more (pdf-stress seed 13, 5b2ca938d15d: 8)
_PACKED_GAP_FRAC = 0.05  # touching within 0.05 of their width (0)


_SPACED_MIN = 8        # pdf-stress seed 13, ff0cd2a74b69: eight bars in a row or more (25)
_SPACED_GAP_FRAC = 0.5  # half their width apart or less (0.25)
_SPACED_GAP_MOST = 3.0  # (where one is too short for a line, 3 times it: 1.75)
_SPACED_ENDS = 0.5     # ending at half as many places or more (0.96)


def _packed_bars(paths: Sequence[Path]) -> set[int]:
    """The paths (their numbers) of thin bars standing side by side on one
    foot, touching, to different heights: bars, not strokes drawn as thin
    rectangles (pdf-stress seed 13, 5b2ca938d15d: groups of eight bars 1.2
    pt wide, two as high of which gave an x axis its ticks)."""
    rows: dict[tuple[str, float, float], list[tuple[float, float, float, int]]] = {}
    for p in paths:
        if p.stroke or not p.fill or len(p.subpaths) != 1 or thin_stroke(p.subpaths[0]) is None:
            continue
        x0, y0, x1, y1 = path_bbox(p)
        if x1 - x0 < y1 - y0:
            rows.setdefault(("v", round(x1 - x0, 1), round(y0, 1)), []).append((x0, x1, y1, p.idx))
        else:
            rows.setdefault(("h", round(y1 - y0, 1), round(x0, 1)), []).append((y0, y1, x1, p.idx))
    out: set[int] = set()
    for (_k, wide, _foot), bars in rows.items():
        if len(bars) < _PACKED_MIN:
            continue
        bars.sort()
        run = [bars[0]]
        for b in [*bars[1:], None]:
            if b is not None and abs(b[0] - run[-1][1]) <= _PACKED_GAP_FRAC * wide:
                run.append(b)
                continue
            if len(run) >= _PACKED_MIN and max(q[2] for q in run) - min(q[2] for q in run) > wide:
                out.update(q[3] for q in run)
            if b is not None:
                run = [b]
        # (or a little apart, most to an end of their own: ff0cd2a74b69's
        # 25 lying bars, two as long of which gave a y axis its ticks)
        gaps = [b[0] - a[1] for a, b in zip(bars, bars[1:])]
        if len(bars) >= _SPACED_MIN and median(gaps) <= _SPACED_GAP_FRAC * wide and max(gaps) <= _SPACED_GAP_MOST * wide and \
                len({round(q[2], 1) for q in bars}) >= _SPACED_ENDS * len(bars):
            out.update(q[3] for q in bars)
    return out


_PLUS_SAME_PT = 0.1     # pdf-stress seed 13, 807e4c18604d: a plus's strokes as long as each other, crossing at their middles, within 0.1 pt (0)
_PLUS_MAX_PT = 20.0     # and 20 pt long or less (12.3)


def _plus_mark(p: Path) -> bool:
    """Is a coloured path a plus marker: a level and an upright stroke as
    long, crossing at their middles (they stood for ticks and lines where
    five series of them stand at the same places)?"""
    c = p.stroke_rgb
    if c is None or max(c) - min(c) <= _PLUS_COLOUR or any(len(sp.segs) != 1 for sp in p.subpaths):
        return False
    a, b = (subpath_bbox(sp) for sp in p.subpaths)
    if a[2] - a[0] < b[2] - b[0]:
        a, b = b, a
    long = a[2] - a[0]
    return 0 < long <= _PLUS_MAX_PT and a[3] - a[1] <= _PLUS_SAME_PT and b[2] - b[0] <= _PLUS_SAME_PT and \
        abs(b[3] - b[1] - long) <= _PLUS_SAME_PT and abs(a[0] + a[2] - b[0] - b[2]) <= 2 * _PLUS_SAME_PT and \
        abs(a[1] + a[3] - b[1] - b[3]) <= 2 * _PLUS_SAME_PT


_PLUS_COLOUR = 0.2      # in a colour, no grey: channels over 0.2 apart
_WHOLE_SIDE = 0.99      # Bach-PhD-132: the whole of its box's side (1.00)
_CURVE_SEGS = 200       # pdf-stress seed 13, f9b83748c7b0: an open chain of 200 pieces or more is a data line (4997)


_DASHES_MIN = 12        # pdf-stress seed 13, 7d7c758fc028: a line in twelve dashes or more (28)
_DASH_MAX_PT = 6.0      # each 6 pt long or less (0.5)
_DASH_GAP_PT = 6.0      # the gaps 6 pt or less (0.8)
_DASH_STEP_PT = 0.02    # repeating to 0.02 pt (0.00), in a pattern of one dash or two


def _dashed_lines(paths: Sequence[Path]) -> tuple[set[tuple[int, int]], list[tuple[str, Line, Path]]]:
    """Level and upright lines drawn dash by dash, each dash a stroke of its
    own (a dash pattern written out): (the dashes' (path, subpath), the
    lines).  The dashes of a dotted grid's upright lines, level with each
    other, are rows of ticks otherwise, one on every level (pdf-stress seed
    13, 7d7c758fc028: 43 x axes)."""
    rows: dict[tuple[str, float, tuple[float, ...] | None], list[tuple[float, float, Path, int]]] = {}
    at: dict[tuple[str, float], float] = {}          # (a line's place as drawn)
    for p in paths:
        if not p.stroke or p.fill or p.dash:
            continue
        for k, sp in enumerate(p.subpaths):
            if sp.closed or len(sp.segs) != 1 or sp.segs[0][0] != "l":
                continue
            aa = axis_aligned(sp.start, sp.segs[0][-1])
            if aa and 0 < aa[2] - aa[1] <= _DASH_MAX_PT:
                rows.setdefault((aa[0], round(aa[3], 2), p.stroke_rgb), []).append((aa[1], aa[2], p, k))
                at.setdefault((aa[0], round(aa[3], 2)), aa[3])
    gone: set[tuple[int, int]] = set()
    lines: list[tuple[str, Line, Path]] = []
    for (d, pos, _rgb), row in rows.items():
        if len(row) < _DASHES_MIN:
            continue
        row.sort(key=lambda r: r[0])
        run = [row[0]]
        for r in [*row[1:], None]:
            if r is not None and 0 < r[0] - run[-1][1] <= _DASH_GAP_PT and (
                    len(run) < 3 or abs((r[0] - run[-2][0]) - (run[-1][0] - run[-3][0])) <= _DASH_STEP_PT):
                run.append(r)
                continue
            if len(run) >= _DASHES_MIN:
                gone.update((p.idx, k) for _lo, _hi, p, k in run)
                lines.append((d, Line(run[0][0], run[-1][1], at[d, pos]), run[0][2]))
            if r is not None:
                run = [r]
    return gone, lines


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
    if page.drawn.paths is paths:
        pt = parts_of(page)
        tiles, skip = pt.tile_paths, pt.tile_paths | pt.pattern_paths
    else:
        tiles = skip = set()
    skip = skip | _packed_bars(paths)
    # the colours of the open strokes at each position, for telling the
    # line samples of a legend (one colour each) from tick marks
    tick_colours: dict[str, dict[float, set[tuple[float, ...] | None]]] = {"h": {}, "v": {}}
    page.axis_facts.tick_colours = tick_colours
    stubs = _stub_ticks(paths)
    dashes, dashed = _dashed_lines(paths)
    for d, dl, p in dashed:
        all_[d].append(dl)
        open_[d].append(dl)
        if exact_sum(p.stroke_rgb or (0, 0, 0)) < _DARK_SUM:
            dark_[d].append(dl)
    for p in paths:
        if p.idx in skip:
            continue
        if not p.stroke:
            if p.fill and p.idx not in page.text_facts.minus_paths:
                # strokes converted to thin filled rectangles
                wide = []
                for ki, sp in enumerate(p.subpaths):
                    ln = thin_stroke(sp)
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
                    dark = exact_sum(p.fill_rgb or (0, 0, 0)) < _DARK_SUM
                    for k, lo, hi, pos in long_strokes(wide):
                        piece = Line(lo, hi, pos)
                        all_[k].append(piece)
                        if dark:
                            dark_[k].append(piece)
            continue
        dark = exact_sum(p.stroke_rgb or (0, 0, 0)) < _DARK_SUM
        if len(p.subpaths) == 2 and _plus_mark(p):
            continue
        for ki, sp in enumerate(p.subpaths):
            # (an outline drawn back to its start without closing it is
            # closed too: BayesianModelsCog_ReverseEngMind-445's white bars,
            # whose sides stood on the x axis as tick marks)
            if dashes and (p.idx, ki) in dashes:
                continue
            ring = sp.closed or (len(sp.segs) >= _RING_MIN_SEGS and
                                 math.dist(sp.start, sp.segs[-1][-1]) <= _RING_END_PT)
            if ring and p.idx not in page.text_facts.minus_paths:
                # a tick drawn as a tiny outlined (and maybe filled)
                # rectangle (InDesign): its centre line is the tick
                ln = thin_stroke(sp)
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
            ticks_too = (not sp.closed or len(sp.segs) == 1) and len(sp.segs) <= _CHAIN_TICKS_MAX and \
                not _skyline(sp)
            level = _level_chain(sp)
            # (a data line of 5000 points over 126 pt: 131 of its steep
            # pieces passed for y axis lines, an inset's own among them)
            # (an area's outline keeps the side running its whole height:
            # Bach-PhD-132's right end, the second scale's axis line)
            pieces = [level] if level else straight_segments([sp])
            if level is None and not ring and len(sp.segs) >= _CURVE_SEGS and not p.fill:
                bx = bbox_of([q for ab in pieces for q in ab])
                pieces = [(a, b) for a, b in pieces if abs(a[0] - b[0]) >= _WHOLE_SIDE * (bx[2] - bx[0]) or
                          abs(a[1] - b[1]) >= _WHOLE_SIDE * (bx[3] - bx[1])]
            for a, b in pieces:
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


_NUMBER_MAP_ROWS = 2     # a map drawn as a picture: two rows and two columns of numbers or more (12 x 5)
_NUMBER_MAP_LEVEL = 0.5  # a number's row: its middle within half its size of the others'


def number_maps(texts: Sequence[Text], *, page: Page) -> list[Box]:
    """The boxes of the pictures that are heat maps with their values
    printed: a number at every crossing of two rows and two columns or
    more, and nothing else, over the picture (matplotlib's imshow with its
    axes switched off, its names set as text beside it: 2612.26678v1-018's
    12 x 5 map).  The box is the map's frame, as a grid of tiles' is, and
    the numbers are its cells' values, no tick labels."""
    out: list[Box] = []
    for pic in page.drawn.pictures:
        x0, y0, x1, y1 = pic["box"]
        inside = [t for t in texts if has_centre(t) and x0 < t.center[0] < x1 and y0 < t.center[1] < y1]
        if len(inside) < _NUMBER_MAP_ROWS ** 2 or any(t.value is None or t.rotated for t in inside):
            continue
        near = _NUMBER_MAP_LEVEL * max(t.size for t in inside)
        cols, rows = distinct_places([t.center[0] for t in inside], near), distinct_places([t.center[1] for t in inside], near)
        if min(len(cols), len(rows)) >= _NUMBER_MAP_ROWS and len(cols) * len(rows) == len(inside):
            out.append((x0, y0, x1, y1))
    return out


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
_TICKED_BLOCK_MIN_PT = 20.0  # pdf-stress seed 13, b42ad769da72: panels of 54.7 by 25.1 pt, their dotted grid drawn dot by dot
_BLOCK_TICK_PT = 6.0   # its ticks 6 pt long or less (0.6)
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
    rects = parts_of(page).light_rects if page.drawn.paths is paths else \
        _light_rects(paths)
    clips = {tuple(pc) for p in paths if (pc := p.clip)}

    def edges(box: Box) -> None:
        x0, y0, x1, y1 = box
        hs_all.extend([Line(x0, x1, y0), Line(x0, x1, y1)])
        vs_all.extend([Line(y0, y1, x0), Line(y0, y1, x1)])

    ends: list[tuple[SortedIndex[Line], SortedIndex[Line]]] = []

    def ticked(box: Box) -> bool:
        """Do two ticks or more end on the block's left (or right) side, and
        two on its foot, all outside it?  Its grid may be cut into dots,
        no line of which runs across (_TICKED_BLOCK_MIN_PT)."""
        if not ends:
            short = [[ln for ln in lines if ln[1] - ln[0] <= _BLOCK_TICK_PT] for lines in (hs_open, vs_open)]
            ends.append((SortedIndex(short[0], key=lambda ln: ln[2]), SortedIndex(short[1], key=lambda ln: ln[2])))
        x0, y0, x1, y1 = box
        level, upright = (ix.between(lo, hi) for ix, lo, hi in zip(ends[0], (y0, x0), (y1, x1)))
        return max(sum(1 for ln in level if abs(ln[1] - x0) <= _CLIP_SAME_PT),
                   sum(1 for ln in level if abs(ln[0] - x1) <= _CLIP_SAME_PT)) >= 2 and \
            sum(1 for ln in upright if abs(ln[1] - y0) <= _CLIP_SAME_PT) >= 2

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
        for r in rs:
            if min(width(r), height(r)) >= _TICKED_BLOCK_MIN_PT and _clips_drawing(r, clips) and ticked(r):
                edges(r)
        if len(rs) < _BLOCKS_MIN:
            continue
        # tiles: blocks whose sides face each other across a thin gap
        ux0, uy0, ux1, uy1 = union_box(rs)
        if ux1 - ux0 < _BLOCK_MIN_PT or uy1 - uy0 < _BLOCK_MIN_PT:
            continue
        area = exact_sum((width(r)) * (height(r)) for r in rs)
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
