"""Heat maps: tiles coloured by a value read off a colour bar.

The user asked for heat maps to be read (Maj-Petr_PhD-077: four ggplot
geom_bin2d panels, thousands of grey tiles whose shade gives a count on a
log colour bar): one point per tile, at its centre, with the value its
colour stands for on the colour bar beside the graph.

A colour bar is a gradient image one pixel wide or tall (ggplot draws it as
an inline image, the interpreter records it as a colour strip), with
numeric labels along one long side and its title above it.  A tile's colour
is matched along the bar's pixels (between the two neighbouring pixels it
lies between, as the image is drawn interpolated), and the place found is
turned into a value by a scale fitted to the bar's labels (linear or log,
as for an axis).
"""

from __future__ import annotations

import math
import re
from collections.abc import Sequence
from typing import Callable

from .. import parts as partsmod
from ..geometry import (
    height,
    median,
    mid_x,
    mid_y,
    path_bbox,
    transform_box,
    vertices,
    width,
)
from ..graphs.nongraphs import numbers_on_colour
from ..model import (
    RGB,
    AxisMap,
    Box,
    ColourBar,
    ColourStrip,
    GraphOut,
    Matrix,
    Path,
    Picture,
    Point,
    RectPart,
    ScaleTicks,
    Symbol,
    Text,
    is_nominal,
    text_of,
)
from ..parts import Parts, beside_tile, tile_place, tile_sized, tile_symbol, white_edge
from ..scales import fit_axis, map_number, map_value
from ..scope import PageCache
from ..spatial import PointGrid
from ..text.axis_notes import scale_notes

# a tile colour farther than this (RGB, 0..1) from the bar's colours has no value
_FAR = 0.08


def _apply(ctm: Matrix, u: float, v: float) -> Point:
    a, b, c, d, e, f = ctm
    return (a * u + c * v + e, b * u + d * v + f)


_BAR_MIN_PT = 5              # a colour bar is 5 pt long or more
_BAR_LABEL_REACH_EMS = 0.6   # bar labels within its extent plus 0.6 of a font size
_BAR_LABEL_BEFORE_EMS = 0.2  # from 0.2 of a font size inside
_BAR_LABEL_AFTER_EMS = 3     # to 3 font sizes beside it


def colour_bars(strips: list[ColourStrip], texts: list[Text]) -> list[ColourBar]:
    """The colour bars of a page: [{"box", "orient" ("y" for an upright
    bar, "x" for a level one), "stops" [(place along the bar, rgb)], "map"
    (the scale of its labels), "title"}] for each colour strip with two or
    more numeric labels beside one long side."""
    bars: list[ColourBar] = []
    for st in strips:
        w, h, ctm, rgb = st["w"], st["h"], st["ctm"], st["rgb"]
        box = transform_box(ctm)
        bw, bh = width(box), height(box)
        if max(bw, bh) < _BAR_MIN_PT or min(bw, bh) <= 0:
            continue
        orient = "y" if bh >= bw else "x"
        k = 1 if orient == "y" else 0
        n = len(rgb)
        stops: list[tuple[float, RGB]] = []
        for i, col in enumerate(rgb):
            # pixel i's centre: along the image's long side (rows run top
            # to bottom, from v = 1 down)
            u, v = ((i + 0.5) / w, 0.5) if h == 1 else (0.5, 1 - (i + 0.5) / h)
            stops.append((_apply(ctm, u, v)[k], col))
        stops.sort(key=lambda s: s[0])
        if n < 2:
            continue
        # the bar runs half a pixel past its end pixels' centres: the
        # gradient carried on to its edges (the darkest tiles of
        # Maj-Petr_PhD-077, #000000, lie past the last centre's #0d0d0d)
        lo_e, hi_e = (box[1], box[3]) if orient == "y" else (box[0], box[2])
        for (pa, ca), (pb, cb), edge in ((stops[0], stops[1], lo_e), (stops[-1], stops[-2], hi_e)):
            if abs(pb - pa) > 1e-9 and abs(edge - pa) > 1e-9:
                f = (edge - pa) / (pa - pb)
                ext = [min(1.0, max(0.0, a + (a - b) * f)) for a, b in zip(ca, cb)]
                stops.append((edge, (ext[0], ext[1], ext[2])))
        stops.sort(key=lambda s: s[0])
        # labels: numbers beside one long side, within the bar's length
        lo, hi = (box[1], box[3]) if orient == "y" else (box[0], box[2])
        side: list[tuple[float, Text]] = []
        for t in texts:
            if t.get("value") is None or t.get("rotated") or t.get("date"):
                continue
            s = t["size"] or 1.0
            c = t["center"][k]
            if not lo - _BAR_LABEL_REACH_EMS * s <= c <= hi + _BAR_LABEL_REACH_EMS * s:
                continue
            if orient == "y":
                gap = max(t["bbox"][0] - box[2], box[0] - t["bbox"][2])
            else:
                gap = max(t["bbox"][1] - box[3], box[1] - t["bbox"][3])
            if -_BAR_LABEL_BEFORE_EMS * s <= gap <= _BAR_LABEL_AFTER_EMS * s:
                side.append((c, t))
        if len(side) < 2:
            continue
        pairs = ScaleTicks([(c, tv) for c, t in side if (tv := t["value"]) is not None], [0.0] * len(side),
                           [t for _, t in side])
        m = fit_axis(pairs)
        if m is None or m["kind"] not in ("linear", "log"):
            continue
        e, _mult = _bar_multiplier(box, orient, texts, side)
        if e:
            m = m.copy()
            if m["kind"] == "linear":
                m["a"], m["b"] = m["a"] * 10.0 ** e, m["b"] * 10.0 ** e
                m["range"] = m.get("range", 1.0) * 10.0 ** e
            else:
                m["b"] = m["b"] + e
        bars.append({"box": box, "orient": orient, "stops": stops, "map": m,
                     "title": _bar_title(box, texts, [t for _, t in side]), "labels": {id(t) for _, t in side},
                     "label_values": [lv for _, t in side if (lv := t["value"]) is not None]})
    return bars


_BAR_MULT_EMS = 3  # a colour bar's multiplier within 3 font sizes past its end


def _bar_note_distance(box: Box, orient: str, t: Text) -> float | None:
    """How far a note is past a colour bar's top (right) end, or None when
    it is not where a bar's note is written: from half a font size before
    the end to 3 past it, and across the bar within 3 sizes."""
    sz = t["size"] or 1.0
    b = t["bbox"]
    if orient == "y":
        ok = box[3] - 0.5 * sz <= b[1] <= box[3] + _BAR_MULT_EMS * sz and \
            box[0] - _BAR_MULT_EMS * sz <= b[0] <= box[2] + _BAR_MULT_EMS * sz
        d = abs(b[1] - box[3])
    else:
        ok = box[2] - 0.5 * sz <= b[0] <= box[2] + _BAR_MULT_EMS * sz and \
            abs(t["center"][1] - mid_y(box)) <= _BAR_MULT_EMS * sz
        d = abs(b[0] - box[2])
    return d if ok else None


def _bar_multiplier(box: Box, orient: str, texts: list[Text], side: list[tuple[float, Text]]) -> tuple[int, Text | None]:
    """The power of ten written once past the top (right) end of a colour
    bar - matplotlib's offset text "1e7", or "x10^7" - not one of its
    labels: (exponent, text) or (0, None) (Energy-Efficient_GPU_AllocFreqMan-
    008's EDP bar, labelled 2 ... 6 under "1e7").  The notes are the axes'
    (text.axis_notes.scale_notes: "\u00b710^7" and matplotlib's "1e\u22127"
    too); where a bar takes one is _bar_note_distance."""
    used = {id(t) for _, t in side}
    best: tuple[float, int, Text] | None = None
    for n in scale_notes(texts):
        if n.power is None or id(n.text) in used:
            continue
        d = _bar_note_distance(box, orient, n.text)
        if d is not None and (best is None or d < best[0]):
            best = (d, n.power, n.text)
    return (best[1], best[2]) if best else (0, None)


_TITLE_REACH_PT = 40     # a turned bar title within 40 pt right of the bar
_TITLE_COLUMN_EMS = 0.5  # title pieces in one column within half a font size
_TITLE_GAP_EMS = 1.2     # the title starts within 1.2 font sizes past the labels


def _bar_title(box: Box, texts: list[Text], labels: Sequence[Text] = ()) -> str:
    """The text just above a colour bar ("count"): not a number, within 3
    of its sizes above the bar's top, overlapping it across; else the
    words turned along the right side of an upright bar (within 40 pt),
    level with it, in one column, in reading order, starting within 1.2 of
    their sizes past the bar's labels (horowitz2014-004's right axis title,
    two sizes past its bar's years, is the axis's)."""
    best = None
    for t in texts:
        if t.get("value") is not None or t.get("rotated") or not text_of(t).strip():
            continue
        s = t["size"] or 1.0
        gap = t["bbox"][1] - box[3]
        if -_BAR_LABEL_BEFORE_EMS * s <= gap <= _BAR_LABEL_AFTER_EMS * s and t["bbox"][0] <= box[2] + s and t["bbox"][2] >= box[0] - s and \
                (best is None or gap < best[0]):
            best = (gap, text_of(t).strip())
    if best:
        return best[1]
    # (none: words turned along an upright bar's right side, past its
    # labels, level with it - 2020.01.30.927558.full-048's "Log likelihood
    # difference", three words read top to bottom)
    _bx0, by0, bx1, by1 = box
    col = [t for t in texts if t.get("rotated") and text_of(t).strip() and
           bx1 < t["center"][0] <= bx1 + _TITLE_REACH_PT and by0 - 2 <= t["center"][1] <= by1 + 2]
    if not col:
        return ""
    x = min(col, key=lambda t: t["center"][0])["center"][0]
    col = [t for t in col if abs(t["center"][0] - x) <= _TITLE_COLUMN_EMS * (t["size"] or 1.0)]
    edge = max([t["bbox"][2] for t in labels if t["center"][0] > bx1] or [bx1])
    if min(t["bbox"][0] for t in col) - edge > _TITLE_GAP_EMS * (col[0]["size"] or 1.0):
        return ""
    down = (col[0].get("angle") or 0) < 0
    col.sort(key=lambda t: -t["center"][1] if down else t["center"][1])
    return " ".join(text_of(t).strip() for t in col)


# readings of colours on colour bars, by bar (the stops' identity: the
# stops kept with them) and colour: a heat map repeats its colours
# (Energy-Efficient_GPU_AllocFreqMan-008: 24 400 tiles, 255 colours -
# 96 s to under 1 s); a page cache
_READINGS: PageCache[tuple[int, str], tuple[list[tuple[float, RGB]], dict[tuple, float | None]]] = PageCache()


def _memo(bar: ColourBar, kind: str) -> dict[tuple, float | None]:
    """The readings of `kind` already made on `bar`: a dict colour -> value."""
    key = (id(bar["stops"]), kind)
    hit = _READINGS.get(key)
    if hit is None or hit[0] is not bar["stops"]:
        hit = _READINGS[key] = (bar["stops"], {})
    return hit[1]


def bar_value(bar: ColourBar, rgb: Sequence[float]) -> float | None:
    """The value colour `rgb` stands for on colour bar `bar` (None if it is
    not among the bar's colours).  Each colour is read once per bar."""
    memo = _memo(bar, "rgb")
    key = tuple(rgb)
    if key not in memo:
        memo[key] = _bar_value(bar, key)
    return memo[key]


def _bar_value(bar: ColourBar, rgb: Sequence[float]) -> float | None:
    best = None
    stops = bar["stops"]
    for (p0, c0), (p1, c1) in zip(stops, stops[1:]):
        d = [b - a for a, b in zip(c0, c1)]
        dd = sum(x * x for x in d)
        t = 0.0 if dd == 0 else max(0.0, min(1.0, sum((r - a) * x for r, a, x in zip(rgb, c0, d)) / dd))
        far = math.dist(rgb, [a + t * x for a, x in zip(c0, d)])
        if best is None or far < best[0]:
            best = (far, p0 + t * (p1 - p0))
    if best is None or best[0] > _FAR:
        return None
    return map_value(bar["map"], best[1])


def _luma(c: Sequence[float]) -> float:
    return 0.299 * c[0] + 0.587 * c[1] + 0.114 * c[2]


_LUMA_DROP = 0.01  # a bar's brightness rises steadily (drops of 0.01 allowed)


def bar_value_luma(bar: ColourBar, rgb: Sequence[float]) -> float | None:
    """bar_value by brightness alone, each colour read once per bar (see
    _bar_value_luma)."""
    memo = _memo(bar, "luma")
    key = tuple(rgb)
    if key not in memo:
        memo[key] = _bar_value_luma(bar, key)
    return memo[key]


def _bar_value_luma(bar: ColourBar, rgb: Sequence[float]) -> float | None:
    """The value colour `rgb` stands for on colour bar `bar` by brightness
    alone, when the bar's brightness rises (or falls) all along it (no step
    back over 0.01: MATLAB's parula, 0.24 to 0.89), else None.  For heat
    maps stored as JPEG pictures, whose colour is kept at half resolution:
    cells narrower than two pixels blend their neighbours' colours, while
    brightness is kept per pixel (2020.01.30.927558.full-048: where a
    cell's colour is on the bar, the two readings differ by 0.7 in median,
    1.6 at the 90th percentile, on a scale of 0 to 50)."""
    st = [(p, _luma(c)) for p, c in bar["stops"]]
    if len(st) < 2:
        return None
    if st[-1][1] < st[0][1]:
        st = [(p, -y) for p, y in st]
        y = -_luma(rgb)
    else:
        y = _luma(rgb)
    if any(b < a - _LUMA_DROP for (_, a), (_, b) in zip(st, st[1:])):
        return None
    mono, m = [], -math.inf
    for p, v in st:
        m = max(m, v)
        mono.append((m, p))
    if y <= mono[0][0]:
        return map_value(bar["map"], mono[0][1])
    for (y0, p0), (y1, p1) in zip(mono, mono[1:]):
        if y0 <= y <= y1:
            t = 0.0 if y1 == y0 else (y - y0) / (y1 - y0)
            return map_value(bar["map"], p0 + t * (p1 - p0))
    return map_value(bar["map"], mono[-1][1])


_ON_TILE = 0.25  # a mark on a tile: within a quarter of the tile


def _on_tile(s: Symbol, grid: PointGrid[Symbol]) -> bool:
    """Does mark s lie on a tile's place (within a quarter of its size),
    fitting inside it?  (A marker bigger than the tile across it is a point
    over the heat map: Energy-Efficient_GPU_AllocFreqMan-008's red and
    yellow circles, 2.9 pt across tiles 0.36 pt high.)"""
    return any(abs(t["cx"] - s["cx"]) <= _ON_TILE * t["w"] and abs(t["cy"] - s["cy"]) <= _ON_TILE * t["h"]
               and s.get("size", 0.0) <= _IN_TILE * min(t["w"], t["h"])
               for t in grid.near(s["cx"], s["cy"]))


_IN_TILE = 1.1  # a mark in a tile: at most 1.1 times its smaller side


_TILE_MAX_FRAC = 0.2    # a tile is at most a fifth of the plot one way
_TILE_HALF = 0.5        # and half of it the other (3030207.3030221-007: three rows)
_TILE_COLUMN_FRAC = 0.25  # a column's cells up to a quarter wider or narrower (3030207.3030221-007)
_TILE_ABUT_PT = 0.5     # side by side with a tile within 0.5 pt (3030207.3030221-007)
_TILE_EDGE_FRAC = 0.05  # tiles past the plot box: within 5% of its size
_ON_BOX_PT = 1.0        # a small map's tile middles on the plot box: within 1 pt
_TILE_FRAME_MAX = 0.1   # a tile's own outline: at most 0.1 of its smaller side wide (2016syllogisms-indvl-diffs-003)


def _thin_frame(r: RectPart) -> bool:
    """Is a filled rectangle's outline thin, at most a tenth of its smaller
    side (the cell frames of 2016syllogisms-indvl-diffs-003's grey tables,
    each cell filled and outlined in one path, 0.16 pt round 6 x 5.4 pt)?"""
    st = r["path"].style
    return st is not None and st[0] is not None and float(st[0]) <= _TILE_FRAME_MAX * min(r["w"], r["h"])


def heat_tiles(g: GraphOut, paths: list[Path], parts: Parts | None = None) -> list[Symbol]:
    """The tiles of a heat map in graph g: a small map's full grid
    (parts._full_grid) on the plot box, else fifty or more filled rectangles
    (no outline), upright, of one size (within 5%), centred inside the
    plot, in three or more colours, half of them or more beside another
    one tile away; tiles just past the box (within 5% of its size) that
    join on to them count too.  Returns [tile symbol] or [].  (Sizes,
    counts and neighbours as parts.py reads them.)"""
    x0, y0, x1, y1 = g["rect"]
    # a small heat map, a full grid of tiles (parts._full_grid), whose
    # tiles' middles all lie in the plot box or on its sides: the box of a
    # map with category labels at its tiles runs from the first tile's
    # middle to the last's (2602.04824v1-010's 5 x 5 maps)
    if parts is not None:
        for block in parts.tiles:
            if len(block) < partsmod._TILES_MIN and all(x0 - _ON_BOX_PT <= r["cx"] <= x1 + _ON_BOX_PT and
                                                        y0 - _ON_BOX_PT <= r["cy"] <= y1 + _ON_BOX_PT for r in block):
                return [tile_symbol(r) for r in block]
    cands, edge = [], []
    mx, my = _TILE_EDGE_FRAC * (x1 - x0), _TILE_EDGE_FRAC * (y1 - y0)
    # (the page's upright rectangles, read once: parts.py)
    rects = parts.rects if parts is not None else Parts(paths).rects
    for r in rects:
        if not r["filled"] or (r["stroked"] and not white_edge(r) and not _thin_frame(r)):
            continue                    # (a white edge parts cells: parts.white_edge; a thin frame outlines one)
        if x0 < r["cx"] < x1 and y0 < r["cy"] < y1:
            cands.append(r)
        elif x0 - mx < r["cx"] < x1 + mx and y0 - my < r["cy"] < y1 + my:
            edge.append(r)
    if len(cands) < partsmod._TILES_MIN:
        return []
    tw = median(r["w"] for r in cands)
    th = median(r["h"] for r in cands)
    # (a fifth of the plot one way at most - a map of three rows has tall
    # tiles, its 35 columns narrow: 3030207.3030221-007's table (a) - and
    # half of it either way)
    if tw <= 0 or th <= 0 or (tw > _TILE_MAX_FRAC * (x1 - x0) and th > _TILE_MAX_FRAC * (y1 - y0)) or \
            tw > _TILE_HALF * (x1 - x0) or th > _TILE_HALF * (y1 - y0):
        return []
    tiles = [r for r in cands if tile_sized(r, tw, th)]
    if len(tiles) < partsmod._TILES_MIN or len({r["path"].fill_rgb for r in tiles}) < partsmod._TILE_COLOURS_MIN:
        return []
    # (a spreadsheet's columns differ in width: cells of the tiles' height,
    # up to a quarter wider or narrower, side by side with a tile on its
    # row - 3030207.3030221-007's "remove 1M" column 5.3 pt wide, the
    # others 6.1)
    have = {id(r) for r in tiles}
    odd = [r for r in cands if id(r) not in have and abs(r["h"] - th) <= partsmod._TILE_SAME * th and
           abs(r["w"] - tw) <= _TILE_COLUMN_FRAC * tw]
    grew = True
    while odd and grew:
        grew = False
        for r in list(odd):
            if any(abs(t["cy"] - r["cy"]) <= _TILE_ABUT_PT and
                   min(abs((t["cx"] - t["w"] / 2) - (r["cx"] + r["w"] / 2)), abs((t["cx"] + t["w"] / 2) - (r["cx"] - r["w"] / 2)))
                   <= _TILE_ABUT_PT for t in tiles):
                tiles.append(r)
                odd.remove(r)
                grew = True
    # tiles abut: half of them or more have a neighbour one tile across or
    # up (the dots of dotted grid lines, 2355585.2355594-006, stand apart)
    at = {tile_place(r, tw, th) for r in tiles}
    if sum(1 for r in tiles if beside_tile(tile_place(r, tw, th), at)) < partsmod._TILES_TOUCH * len(tiles):
        return []
    # rows and columns of the same tiles just past the plot box, joined on
    # to the block (a box made by the outer labels ends at their centres:
    # Energy-Efficient_GPU_AllocFreqMan-008's GPUs 0 and 396 ... 399, past
    # the labels 0 ... 396)
    # (not the cells cut off by the plot's clipping: gopinath2014mutations-
    # 004's smoothScatter edge columns, hidden)
    more = [r for r in edge if tile_sized(r, tw, th) and partsmod._shown(r)]
    while more:
        joined = [r for r in more if beside_tile(tile_place(r, tw, th), at)]
        if not joined:
            break
        tiles += joined
        at.update(tile_place(r, tw, th) for r in joined)
        gone = {id(r) for r in joined}
        more = [r for r in more if id(r) not in gone]
    return [tile_symbol(r) for r in tiles]


_HEX_MIN = 5           # a hexbin plot has 5 hexagons or more
_HEX_SIDES = 0.15      # a hexagon's sides equal within 15%
_HEX_SAME = 0.05       # hexagons of one size within 5%
_HEX_TOUCH = 0.5       # half of them beside another
_HEX_NEXT = 0.1        # (centres one hexagon width apart, within 10%)
_HEX_OVERLAP = 0.1     # at most 10% of them over another (nearer than 0.9 of a width: Fuchs_PhD-062's markers)
_HEX_MERGE_PT = 0.01   # (a vertex repeated within 0.01 pt is one)


def _hexagon(p: Path) -> tuple[float, float, float, float] | None:
    """(centre x, centre y, width, height) of a filled path that is one
    hexagon - six corners, no curves, its sides equal within 15% and
    convex - or None."""
    if not p.fill or len(p.subpaths) != 1:
        return None
    sp = p.subpaths[0]
    if sp.segs.has_curves() or not 5 <= len(sp.segs) <= 8:
        return None
    pts = vertices(sp)
    q: list[Point] = []
    for v in pts:
        if not q or math.dist(v, q[-1]) >= _HEX_MERGE_PT:
            q.append(v)
    if len(q) > 1 and math.dist(q[0], q[-1]) < _HEX_MERGE_PT:
        q.pop()
    if len(q) != 6:
        return None
    sides = [math.dist(q[k], q[(k + 1) % 6]) for k in range(6)]
    if min(sides) <= 0 or max(sides) > (1 + _HEX_SIDES) * min(sides):
        return None
    turns = [(q[(k + 1) % 6][0] - q[k][0]) * (q[(k + 2) % 6][1] - q[(k + 1) % 6][1]) -
             (q[(k + 1) % 6][1] - q[k][1]) * (q[(k + 2) % 6][0] - q[(k + 1) % 6][0]) for k in range(6)]
    if not (all(t > 0 for t in turns) or all(t < 0 for t in turns)):
        return None
    xs, ys = [v[0] for v in q], [v[1] for v in q]
    return sum(xs) / 6, sum(ys) / 6, max(xs) - min(xs), max(ys) - min(ys)


def hex_tiles(g: GraphOut, paths: list[Path]) -> list[Symbol]:
    """The hexagons of a hexbin plot in graph g (mpl-hexbin: matplotlib's
    hexbin, a hexagon per bin, coloured by its count): five or more filled
    hexagons of one size (within 5%) centred in the plot (or within 5% of
    its size past it), half of them or more one hexagon width or height
    (within 10%) from another, at most a tenth of them over another (their
    centres nearer than 0.9 of a width).  Each is a tile (a heat map's: valued by a
    colour bar) at its centre.  Returns [tile symbol] or []."""
    x0, y0, x1, y1 = g["rect"]
    mx, my = _TILE_EDGE_FRAC * (x1 - x0), _TILE_EDGE_FRAC * (y1 - y0)
    cands = []
    for p in paths:
        h = _hexagon(p)
        if h is not None and x0 - mx < h[0] < x1 + mx and y0 - my < h[1] < y1 + my and \
                h[2] <= _TILE_MAX_FRAC * 2 * (x1 - x0):
            cands.append((p, h))
    if len(cands) < _HEX_MIN:
        return []
    hw = median(h[2] for _, h in cands)
    hh = median(h[3] for _, h in cands)
    hexes = [(p, h) for p, h in cands if abs(h[2] - hw) <= _HEX_SAME * hw and abs(h[3] - hh) <= _HEX_SAME * hh]
    if len(hexes) < _HEX_MIN:
        return []
    grid = PointGrid(max(hw, hh))
    for _p, h in hexes:
        grid.add(h, h[0], h[1])
    # (neighbours: across a side - pointed-top hexagons side by side one
    # width apart, flat-topped ones one height apart - or diagonally, at
    # three quarters of the larger extent across and half the smaller up)
    steps = (hw, hh, math.hypot(0.75 * hh, 0.5 * hw), math.hypot(0.75 * hw, 0.5 * hh))

    def beside(h: tuple) -> bool:
        return any(o is not h and any(abs(math.dist(o[:2], h[:2]) - d) <= _HEX_NEXT * d for d in steps)
                   for o in grid.near(h[0], h[1]))
    if sum(1 for _p, h in hexes if beside(h)) < _HEX_TOUCH * len(hexes):
        return []
    # (bins tile the plane: hexagons over each other are markers -
    # Fuchs_PhD-062's 5nm series, columns of overlapping hexagons)
    close = min(hw, hh) * (1 - _HEX_NEXT)
    if sum(1 for _p, h in hexes if any(o is not h and math.dist(o[:2], h[:2]) < close
                                       for o in grid.near(h[0], h[1]))) > _HEX_OVERLAP * len(hexes):
        return []
    out: list[Symbol] = []
    for p, (cx, cy, w, hgt) in hexes:
        out.append({"shape": "tile", "cx": cx, "cy": cy, "size": w, "w": w, "h": hgt, "filled": True,
                    "rgb": p.fill_rgb, "idx": p.idx, "res": p.draw.res, "tool": p.draw.tool,
                    "clip": p.clip})
    return out


_BAR_OVERLAP = 0.5  # a bar beside a graph overlaps it by half


def _bar_gap(rect: Box, b: ColourBar) -> float | None:
    """How far colour bar b lies outside plot `rect`, if beside it - an
    upright bar level with half the plot's height or more, a level one
    over half its width or more (beside the right axis, above the plot) -
    else None."""
    x0, y0, x1, y1 = rect
    bx0, by0, bx1, by1 = b["box"]
    if bx0 < x1 and bx1 > x0 and by0 < y1 and by1 > y0:
        return None                        # inside the plot: not its bar
    if b["orient"] == "y":
        if min(by1, y1) - max(by0, y0) < _BAR_OVERLAP * min(by1 - by0, y1 - y0):
            return None
    elif min(bx1, x1) - max(bx0, x0) < _BAR_OVERLAP * min(bx1 - bx0, x1 - x0):
        return None
    return math.hypot(max(bx0 - x1, x0 - bx1, 0.0), max(by0 - y1, y0 - by1, 0.0))


_BAR_REACH_FRAC = 0.5  # within half the graph's width


def graph_bar(g: GraphOut, bars: list[ColourBar], graphs: Sequence[GraphOut] = ()) -> ColourBar | None:
    """The colour bar of graph g: the nearest one beside its plot (_bar_gap)
    within half the plot's width, and no nearer to another of `graphs`
    (horowitz2014-004: the bars of the bottom row are not the middle
    row's)."""
    near = None
    for b in bars:
        d = _bar_gap(g["rect"], b)
        if d is None or d > _BAR_REACH_FRAC * (width(g["rect"])):
            continue
        if any(h is not g and (_bar_gap(h["rect"], b) or math.inf) < d for h in graphs):
            continue
        if near is None or d < near[0]:
            near = (d, b)
    return near[1] if near else None


# a caption naming what colour shows: "colour indicates the year", "points
# coloured by temperature", "colour represents density (a.u.)"
_COLOUR_SAYS = re.compile(
    r"\bcolou?r(?:s|ed|ing)?(?: scale| bar| map| code)?\s+"
    r"(?:by|indicates?|shows?|represents?|denotes?|gives?|encodes?|is|are|of)\s+"
    r"(?:the\s+|their\s+|its\s+|each\s+(?:point's\s+)?)?"
    r"([A-Za-z][\w\-]*(?:\s+[a-z][\w\-]*)?)", re.IGNORECASE)
# a caption naming the matrix or heat map: "Correlation matrices for ...",
# "the confusion matrix", "heat map of the response time"
_MATRIX_OF = re.compile(r"\b([A-Za-z][\w\-]*)\s+(?:matrix|matrices|heat\s*-?\s*maps?)\b", re.IGNORECASE)
_MAP_OF = re.compile(r"\bheat\s*-?\s*maps?\s+(?:of|for|showing)\s+(?:the\s+)?"
                     r"([A-Za-z][\w\-]*(?:\s+[a-z][\w\-]*)?)", re.IGNORECASE)
_STOP = {"and", "with", "in", "on", "for", "from", "of", "to", "at", "as", "the", "a", "an",
         "while", "where", "which", "that", "versus", "vs", "between", "among"}
# words that name a relation between things, not a quantity the colours
# stand for ("Heatmap showing the relationship between developers ...":
# 2602.04824v1-010)
_RELATION = {"relationship", "relationships", "relation", "relations", "association",
             "associations", "comparison", "comparisons", "link", "links", "overview"}


_YEAR_MIN = 1800  # colour values 1800 to 2100 are years
_YEAR_MAX = 2100  # (the latest year)


def value_name(bar: ColourBar, caption: str, title: str = "") -> str:
    """The name of what a colour bar's colours stand for: its title; else
    what the graph's caption or title says colour shows ("colour indicates
    year"); else what they name the heat map ("heat map of latency") or
    the matrix ("Correlation matrices": correlation, 2308.04785-006's
    unlabelled bars), in lower case; else "year" when its labels are all
    whole years (1800-2100: the unlabelled bars of horowitz2014-004,
    1986 ... 2002); else ""."""
    if bar["title"]:
        return bar["title"]
    for rx, lower in ((_COLOUR_SAYS, False), (_MAP_OF, True), (_MATRIX_OF, True)):
        for text in (caption or "", title or ""):
            m = rx.search(text)
            if not m:
                continue
            words = m.group(1).split()
            while words and words[-1].lower() in _STOP:
                words.pop()
            if words and words[0].lower() not in _STOP and words[0].lower() not in _RELATION and \
                    words[0].lower() not in ("a", "this", "these", "each", "our"):
                name = " ".join(words)
                return name.lower() if lower else name
    vals = bar.get("label_values") or []
    if vals and all(float(v).is_integer() and _YEAR_MIN <= v <= _YEAR_MAX for v in vals):
        return "year"
    return ""


def heatmap_values(graphs: list[GraphOut], symbols: list[Symbol], strips: list[ColourStrip], texts: list[Text], graph_of: Callable[[Symbol], GraphOut]) -> None:
    """Each marker of a graph with a colour bar gets the value
    its colour stands for on that bar (graph_bar, bar_value) - the year of
    each point of horowitz2014-004's bottom two graphs, read off their
    jet bars.  A colour not on the bar (the grey points of Figure 1.1.6,
    shown for comparison) has none.  Lines, tiles (valued already) and
    lone error bars get no value; bars do, when their colour is on the bar.  The graph's value_name is the
    bar's (value_name)."""
    bars = colour_bars(strips, texts) if strips else []
    if not bars:
        return
    of = {}
    for g in graphs:
        if any(s["shape"] == "tile" for s in symbols if graph_of(s) is g):
            continue
        bar = graph_bar(g, bars, graphs)
        if bar:
            of[id(g)] = bar
            g["value_name"] = value_name(bar, g.get("caption", ""), g.get("title", ""))
    if not of:
        return
    for s in symbols:
        if s["shape"] in ("line", "stem", "tick", "tile", "errorbar") or s["shape"].startswith("box-"):
            continue
        # (bars too: a bar coloured by its value - 2020.01.30.927558.full-
        # 048's "Average" bars, yellow to blue; a bar whose colour is not
        # on the colour bar has none)
        bar = of.get(id(graph_of(s)))
        if bar and (rgb := s.get("rgb")) is not None:
            s["value"] = bar_value(bar, rgb)


_CELLS_EVEN = 0.05  # picture cells: a whole number of pixels within 5%


def _cells(m: AxisMap, lo: float, hi: float, npx: int) -> list[float]:
    """Cell centres (page positions) along one side of a heat map picture
    spanning lo..hi: a category axis's ticks within it; on a linear axis
    one cell per whole unit when the span is a whole number of units, 2 to
    npx of them (within 5%).  [] if neither."""
    if m["kind"] == "nominal":
        return sorted(c for c, _ in m["ticks"] if lo <= c <= hi)
    if m["kind"] != "linear" or not m.get("a"):
        return []
    span = abs(map_number(m, hi) - map_number(m, lo))
    n = round(span)
    if not 2 <= n <= npx or abs(span - n) > _CELLS_EVEN * n:
        return []
    step = (hi - lo) / n
    return [lo + (i + 0.5) * step for i in range(n)]


_PICTURE_COVER = 0.9        # a heat-map picture fills 90% of its graph
_PICTURE_MAX_CELLS = 50000  # and has at most 50 000 cells


def image_tiles(g: GraphOut, pictures: Sequence[Picture]) -> list[Symbol]:
    """The cells of a heat map drawn as a picture (2020.01.30.927558.full-
    048: MATLAB's image of 12 models by 408 datasets, a 556 x 319 pixel
    JPEG): a picture placed upright that fills the plot (90% of it or
    more, within it but for 2 pt).  Cells along each side by _cells; each
    is a tile at its centre, coloured by the pixel there.  [] if none."""
    from ..read.images import read_image
    x0, y0, x1, y1 = g["rect"]
    area = (x1 - x0) * (y1 - y0)
    for pic in pictures or ():
        bx0, by0, bx1, by1 = pic["box"]
        a, b, c, d, _, _ = pic["ctm"]
        if abs(b) > 1e-6 or abs(c) > 1e-6 or a <= 0 or d <= 0:
            continue
        if bx0 < x0 - 2 or by0 < y0 - 2 or bx1 > x1 + 2 or by1 > y1 + 2 or \
                (bx1 - bx0) * (by1 - by0) < _PICTURE_COVER * area:
            continue
        img = read_image(pic["xobj"])
        if not img:
            continue
        w, h, rgb, _ = img
        xs = _cells(g["x"]["map"], bx0, bx1, w)
        ys = _cells(g["y"]["map"], by0, by1, h)
        if len(xs) < 2 or len(ys) < 2 or len(xs) * len(ys) > _PICTURE_MAX_CELLS:
            continue
        cw = (bx1 - bx0) / len(xs) if not is_nominal(g["x"]) else \
            min(q - p for p, q in zip(xs, xs[1:]))
        ch = (by1 - by0) / len(ys) if not is_nominal(g["y"]) else \
            min(q - p for p, q in zip(ys, ys[1:]))
        tiles: list[Symbol] = []
        for cy in ys:
            r = min(h - 1, max(0, int((by1 - cy) / (by1 - by0) * h)))
            for cx in xs:
                col = min(w - 1, max(0, int((cx - bx0) / (bx1 - bx0) * w)))
                tiles.append({"shape": "tile", "cx": cx, "cy": cy, "size": min(cw, ch), "w": cw,
                              "h": ch, "filled": True, "rgb": rgb[r * w + col], "idx": 0,   # (pictures get no step number)
                              "picture": True})
        return tiles
    return []


_LEVEL_OVERLAP = 0.5  # a level bar overlaps the picture's rows by half
_LUMA_SHARE = 0.25    # cells valued by brightness: 25% must match
_COLOUR_SHARE = 0.8   # by colour: 80%


def _level_bar(g: GraphOut, bars: list[ColourBar], tiles: list[Symbol]) -> ColourBar | None:
    """A colour bar level with graph g (over half of the shorter of the two
    heights shared) anywhere to its right, on which 80% or more of the
    tiles' colours lie: a bar beside the panel at the right of a row,
    serving the row (2020.01.30.927558.full-048)."""
    _x0, y0, x1, y1 = g["rect"]
    best = None
    for b in bars:
        bx0, by0, _bx1, by1 = b["box"]
        if bx0 < x1 or min(by1, y1) - max(by0, y0) < _LEVEL_OVERLAP * min(by1 - by0, y1 - y0):
            continue
        if _holds_colours(b, tiles) and (best is None or bx0 < best[0]):
            best = (bx0, b)
    return best[1] if best else None


def _holds_colours(b: ColourBar, tiles: list[Symbol]) -> bool:
    """Do 80% or more of the tiles' colours lie on bar b (a picture's
    cells: a quarter of them, if the bar's brightness reads the rest -
    bar_value_luma)?"""
    sample = tiles[::max(1, len(tiles) // 200)]
    on = sum(1 for t in sample if (c := t["rgb"]) is not None and bar_value(b, c) is not None)
    need = _LUMA_SHARE if sample[0].get("picture") and (c0 := sample[0]["rgb"]) is not None and \
        bar_value_luma(b, c0) is not None \
        else _COLOUR_SHARE
    return on >= need * len(sample)


def _only_bar(g: GraphOut, bars: list[ColourBar], tiles: list[Symbol]) -> ColourBar | None:
    """The page's one colour bar, right of graph g, holding its tiles'
    colours (_holds_colours): one bar serving a grid of heat maps, beside
    one of its rows only (2610.03095v1-019's sixteen maps, the bar level
    with the middle two rows)."""
    if len(bars) != 1 or bars[0]["box"][0] < g["rect"][2]:
        return None
    return bars[0] if _holds_colours(bars[0], tiles) else None


_CELL_BAR_WIDTH = 1.05  # a cell's bar is at most 1.05 tile widths wide
_CORNER_FRAC = 0.15     # a line's corner on a tile's corner within 0.15 of a tile (2610.03095v1-019)


def _cell_outlines(symbols: list[Symbol], tiles: list[Symbol], box: Box) -> set[int]:
    """The ids of the line points of lines drawn along a heat map's cell
    edges, every corner of the line on a corner of the tiles (within 0.15 of
    a tile): outlines marking cells, no series (2610.03095v1-019's red
    staircases round each map's diagonal)."""
    tw = median(t["w"] for t in tiles)
    th = median(t["h"] for t in tiles)
    corners: PointGrid[Point] = PointGrid(max(tw, th))
    for t in tiles:
        for dx in (-0.5, 0.5):
            for dy in (-0.5, 0.5):
                q = (t["cx"] + dx * t["w"], t["cy"] + dy * t["h"])
                corners.add(q, q[0], q[1])
    by_path: dict[int, list[Symbol]] = {}
    for s in symbols:
        if s["shape"] == "line" and box[0] <= s["cx"] <= box[2] and box[1] <= s["cy"] <= box[3]:
            by_path.setdefault(s["idx"], []).append(s)
    out: set[int] = set()
    for pts in by_path.values():
        if len(pts) >= 2 and all(any(abs(q[0] - s["cx"]) <= _CORNER_FRAC * tw and abs(q[1] - s["cy"]) <= _CORNER_FRAC * th
                                     for q in corners.near(s["cx"], s["cy"])) for s in pts):
            out.update(id(s) for s in pts)
    return out


_CELL_FRAMED = 0.8   # framed cells: 80% of the tiles or more in a frame of their own
_CELL_FIT = 0.25     # a tile's frame: its middle within a quarter of the tile, its size within 25%
_CELL_SQUARE = 0.85  # a cell is square when its sides are within 15%


def _framed_cells(tiles: list[Symbol], paths: list[Path], parts: Parts | None) -> bool:
    """Is each of the tiles (80% or more) framed: in a rectangle outline of
    its own size - a ring drawn as a filled band (parts.rings) or a stroked
    rectangle - as a table of shaded cells is (rationality-handbook-244)?"""
    if parts is None:
        return False
    boxes = list(parts.rings) + [r["box"] for r in parts.rects if r["stroked"]]
    if not boxes:
        return False
    tw = median(t["w"] for t in tiles)
    grid = PointGrid(max(tw, 1.0))
    for b in boxes:
        grid.add(b, mid_x(b), mid_y(b))

    def framed(t: Symbol) -> bool:
        return any(abs(mid_x(b) - t["cx"]) <= _CELL_FIT * t["w"] and
                   abs(mid_y(b) - t["cy"]) <= _CELL_FIT * t["h"] and
                   abs((width(b)) - t["w"]) <= _CELL_FIT * t["w"] and
                   abs((height(b)) - t["h"]) <= _CELL_FIT * t["h"]
                   for b in grid.near(t["cx"], t["cy"]))
    return sum(1 for t in tiles if framed(t)) >= _CELL_FRAMED * len(tiles)


def add_heat_tiles(graphs: list[GraphOut], symbols: list[Symbol], paths: list[Path], strips: list[ColourStrip], texts: list[Text],
                   pictures: Sequence[Picture] = (), parts: Parts | None = None) -> None:
    """Heat maps: for each graph with heat tiles, its other marks on the
    tiles' places go and each tile becomes a point, with the value its
    colour stands for on the nearest colour bar outside the plot (within
    half the plot's width; else a bar level with it further right,
    _level_bar).  A picture filling a plot is read as a heat map too
    (image_tiles).  The bar's title is the graph's
    value name."""
    bars = colour_bars(strips, texts) if strips else []
    for g in graphs:
        tiles = heat_tiles(g, paths, parts) or hex_tiles(g, paths)
        if not tiles:
            tiles = image_tiles(g, pictures)
        if not tiles:
            continue
        bar = graph_bar(g, bars, graphs) or _level_bar(g, bars, tiles) or _only_bar(g, bars, tiles)
        for t in tiles:
            t["value"] = bar_value(bar, c) if bar and (c := t["rgb"]) is not None else None
            if bar and t["value"] is None and t.get("picture") and (c := t["rgb"]) is not None:
                t["value"] = bar_value_luma(bar, c)
        if bar:
            g["value_name"] = value_name(bar, g.get("caption", ""), g.get("title", ""))
        elif _framed_cells(tiles, paths, parts):
            # framed cells and no colour bar: a table of shaded squares, each
            # a filled square (or rectangle) of its colour - the user asked
            # so for rationality-handbook-244's grey cells, "larger than
            # usual"; tiles are kept for colour bars' values and unframed maps
            for t in tiles:
                w, h = t["w"], t["h"]
                t["shape"] = "square" if min(w, h) >= _CELL_SQUARE * max(w, h) else "rectangle"
                t["filled"] = True
                t["cell"] = True
        # (marks on a tile's place, within a quarter of its size: the cell
        # squares of 2308.04785-006's correlation matrices)
        grid: PointGrid[Symbol] = PointGrid(max(tiles[0]["w"], tiles[0]["h"]))
        for t in tiles:
            grid.add(t, t["cx"], t["cy"])
        # (and bars made of the tiles' paths, or of the cut cells at the
        # plot's edges drawn among them: gopinath2014mutations-004's
        # smoothScatter columns of tiles read as 16 000 stacked bars)
        # (a bar no wider than a tile, its middle within a tile's width of
        # the tiles' area: the cells of the edge columns, drawn before and
        # after the rest and cut by the plot, are bars no more)
        tw = median(t["w"] for t in tiles)
        ax0 = min(t["cx"] - t["w"] / 2 for t in tiles) - tw
        ax1 = max(t["cx"] + t["w"] / 2 for t in tiles) + tw
        ay0 = min(t["cy"] - t["h"] / 2 for t in tiles) - tw
        ay1 = max(t["cy"] + t["h"] / 2 for t in tiles) + tw

        def cell(s: Symbol, widest: float = _CELL_BAR_WIDTH * tw, box: Box = (ax0, ay0, ax1, ay1)) -> bool:
            return s["shape"] == "bar" and s["size"] <= widest and \
                box[0] <= s["cx"] <= box[2] and box[1] <= s["cy"] <= box[3]
        outlines = _cell_outlines(symbols, tiles, (ax0, ay0, ax1, ay1))
        symbols[:] = [s for s in symbols if not _on_tile(s, grid) and not cell(s) and id(s) not in outlines]
        symbols += tiles


_CELL_NUMBER = re.compile(r"^[+-\u2212]?(\d+\.?\d*|\.\d+)%?$")


def add_number_cells(graphs: list[GraphOut], symbols: list[Symbol], texts: list[Text], paths: list[Path]) -> None:
    """Heat maps drawn without tiles: a graph with a category axis each
    way, no tiles, whose numbers stand on coloured shapes in three colours
    or more (graphs.nongraphs.numbers_on_colour) - 2510.06844v1-039's lower
    matrix, each cell cut into four triangles, a value in each.  Every
    crossing of the two axes' categories is a cell: a point there whose
    value is the numbers in the cell (half the categories' spacing each
    way), read clockwise from the top ("top,right,bottom,left", as that
    figure's caption names the four: the user asked that each cell's
    contents be reported).  The graph's other marks (the triangles read
    as bars) go."""
    for g in graphs:
        mx, my = g["x"]["map"], g["y"]["map"]
        if mx["kind"] != "nominal" or my["kind"] != "nominal" or g.get("rot"):
            continue
        x0, y0, x1, y1 = g["rect"]
        mine = [s for s in symbols if x0 <= s["cx"] <= x1 and y0 <= s["cy"] <= y1]
        if any(s["shape"] == "tile" or s.get("cell") for s in mine):
            continue
        nums = [t for t in texts if _CELL_NUMBER.match(text_of(t).strip()) and
                x0 <= t["center"][0] <= x1 and y0 <= t["center"][1] <= y1]
        if not numbers_on_colour(g, nums, paths):
            continue
        xs = sorted(p for p, _n in mx["ticks"])
        ys = sorted(p for p, _n in my["ticks"])
        if len(xs) < 2 or len(ys) < 2:
            continue
        hx = median([b - a for a, b in zip(xs, xs[1:])]) / 2
        hy = median([b - a for a, b in zip(ys, ys[1:])]) / 2
        fills = [p for p in paths if p.fill and p.fill_rgb is not None]
        cells: list[Symbol] = []
        for cx in xs:
            for cy in ys:
                inside = [t for t in nums if abs(t["center"][0] - cx) < hx and abs(t["center"][1] - cy) < hy]
                if not inside:
                    continue
                # (clockwise from the top: the quarter round the top first)
                def turn(t: Text, cx: float = cx, cy: float = cy) -> float:
                    return (math.atan2(t["center"][0] - cx, t["center"][1] - cy) + math.pi / 4) % (2 * math.pi)
                inside.sort(key=turn)
                words = [text_of(t).strip().replace("\u2212", "-") for t in inside]
                # (the colour under the first number: the cell's top)
                tx, ty = inside[0]["center"]
                under = [p for p in fills if (b := path_bbox(p))[0] <= tx <= b[2] and b[1] <= ty <= b[3]]
                top = under[-1] if under else None
                cells.append({"shape": "square", "cx": cx, "cy": cy, "size": 2 * min(hx, hy), "w": 2 * hx, "h": 2 * hy,
                              "filled": True, "rgb": top.fill_rgb if top is not None else None,
                              "idx": top.idx if top is not None else inside[0].get("idx", 0),
                              "cell": True, "label": ",".join(words)})
        if not cells:
            continue
        gone = {id(s) for s in mine}
        symbols[:] = [s for s in symbols if id(s) not in gone] + cells
