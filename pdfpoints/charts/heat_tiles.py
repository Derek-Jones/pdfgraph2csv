"""Heat maps' tiles: rectangles (heat_tiles), hexbin hexagons (hex_tiles)
and the cells of a picture (image_tiles) of a graph with a colour bar,
each valued by its colour on the bar (charts.colourbar); framed cells and
cells holding printed numbers (add_number_cells).  add_heat_tiles runs
them for a page."""

from __future__ import annotations

import math
import re
from collections.abc import Sequence

from .. import parts as partsmod
from ..geometry import (
    exact_sum,
    height,
    inside_rect,
    marks_in,
    median,
    mid_x,
    mid_y,
    path_bbox,
    steps_between,
    vertices,
    width,
)
from ..graphs.nongraphs import numbers_on_colour
from ..model import (
    AxisMap,
    Box,
    ColourBar,
    ColourStrip,
    GraphOut,
    Path,
    Picture,
    Point,
    RectPart,
    Symbol,
    Text,
    Tile,
    is_nominal,
)
from ..parts import Parts, beside_tile, tile_place, tile_sized, tile_symbol, white_edge
from ..scales import map_number
from ..spatial import PointGrid
from .colour_key import Key, find_range_keys, key_tiles
from .colourbar import (
    bar_value,
    bar_value_luma,
    colour_bars,
    graph_bar,
    rect_strips,
    value_name,
)

_ON_TILE = 0.25  # a mark on a tile: within a quarter of the tile


def _on_tile(s: Symbol, grid: PointGrid[Symbol]) -> bool:
    """Does mark s lie on a tile's place (within a quarter of its size),
    fitting inside it?  (A marker bigger than the tile across it is a point
    over the heat map: Energy-Efficient_GPU_AllocFreqMan-008's red and
    yellow circles, 2.9 pt across tiles 0.36 pt high.)"""
    return any(abs(t.cx - s.cx) <= _ON_TILE * t.wide and abs(t.cy - s.cy) <= _ON_TILE * t.tall
               and s.size <= _IN_TILE * min(t.wide, t.tall)
               for t in grid.near(s.cx, s.cy))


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
    lw = r.path.line_width
    return lw is not None and lw <= _TILE_FRAME_MAX * min(r.w, r.h)


def heat_tiles(g: GraphOut, paths: list[Path], parts: Parts | None = None, colours: int = partsmod._TILE_COLOURS_MIN) -> list[Symbol]:
    """The tiles of a heat map in graph g: a small map's full grid
    (parts._full_grid) on the plot box, else fifty or more filled rectangles
    (no outline), upright, of one size (within 5%), centred inside the
    plot, in `colours` or more, half of them or more beside another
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
            if len(block) < partsmod._TILES_MIN and all(x0 - _ON_BOX_PT <= r.cx <= x1 + _ON_BOX_PT and
                                                        y0 - _ON_BOX_PT <= r.cy <= y1 + _ON_BOX_PT for r in block):
                return [tile_symbol(r) for r in block]
    cands, edge = [], []
    mx, my = _TILE_EDGE_FRAC * (x1 - x0), _TILE_EDGE_FRAC * (y1 - y0)
    # (the page's upright rectangles, read once: parts.py)
    rects = parts.rects if parts is not None else Parts(paths).rects
    for r in rects:
        if not r.filled or (r.stroked and not white_edge(r) and not _thin_frame(r)):
            continue                    # (a white edge parts cells: parts.white_edge; a thin frame outlines one)
        if x0 < r.cx < x1 and y0 < r.cy < y1:
            cands.append(r)
        elif x0 - mx < r.cx < x1 + mx and y0 - my < r.cy < y1 + my:
            edge.append(r)
    if len(cands) < partsmod._TILES_MIN:
        return []
    tw = median(r.w for r in cands)
    th = median(r.h for r in cands)
    # (a fifth of the plot one way at most - a map of three rows has tall
    # tiles, its 35 columns narrow: 3030207.3030221-007's table (a) - and
    # half of it either way)
    if tw <= 0 or th <= 0 or (tw > _TILE_MAX_FRAC * (x1 - x0) and th > _TILE_MAX_FRAC * (y1 - y0)) or \
            tw > _TILE_HALF * (x1 - x0) or th > _TILE_HALF * (y1 - y0):
        return []
    tiles = [r for r in cands if tile_sized(r, tw, th)]
    # (runs of like cells drawn as one rectangle, cut into their tiles:
    # 460-022's columns of the Sydney mesh)
    # (only beside a map of its own: fifty single tiles or more, on whose
    # columns and rows the runs stand - not the segments of stacked bars,
    # madsk-mysql-on-itanium-020's)
    if len(tiles) >= partsmod._TILES_MIN:
        tiles += partsmod.split_runs([r for r in cands if not tile_sized(r, tw, th)], tw, th, tiles)
    if len(tiles) < partsmod._TILES_MIN or len({r.path.fill_rgb for r in tiles}) < colours:
        return []
    # (a spreadsheet's columns differ in width: cells of the tiles' height,
    # up to a quarter wider or narrower, side by side with a tile on its
    # row - 3030207.3030221-007's "remove 1M" column 5.3 pt wide, the
    # others 6.1)
    have = {id(r) for r in tiles}
    odd = [r for r in cands if id(r) not in have and abs(r.h - th) <= partsmod._TILE_SAME * th and
           abs(r.w - tw) <= _TILE_COLUMN_FRAC * tw]
    grew = True
    while odd and grew:
        grew = False
        for r in list(odd):
            if any(abs(t.cy - r.cy) <= _TILE_ABUT_PT and
                   min(abs((t.cx - t.w / 2) - (r.cx + r.w / 2)), abs((t.cx + t.w / 2) - (r.cx - r.w / 2)))
                   <= _TILE_ABUT_PT for t in tiles):
                tiles.append(r)
                odd.remove(r)
                grew = True
    # tiles abut: half of them or more have a neighbour one tile across or
    # up (the dots of dotted grid lines, 2355585.2355594-006, stand apart)
    at = {tile_place(r, tw, th) for r in tiles}
    if sum(1 for r in tiles if beside_tile(tile_place(r, tw, th), at)) < partsmod._TILES_TOUCH * len(tiles):
        return []
    # (on one lattice: not crowded square markers - parts.on_lattice)
    if not partsmod.on_lattice(tiles, tw, th):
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
    return exact_sum(xs) / 6, exact_sum(ys) / 6, max(xs) - min(xs), max(ys) - min(ys)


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
    grid: PointGrid[Box] = PointGrid(max(hw, hh))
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
        out.append(Tile(shape="tile", cx=cx, cy=cy, size=w, w=w, h=hgt, filled=True,
                    rgb=p.fill_rgb, idx=p.idx, res=p.draw.res, tool=p.draw.tool,
                    clip=p.clip))
    return out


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
    if not math.isfinite(span):      # (an axis of unread labels: heat-matplotlib-ps-f984cf07894c, pdf-stress)
        return []
    n = round(span)
    if not 2 <= n <= npx:
        return []
    a, b = sorted((map_number(m, lo), map_number(m, hi)))
    if abs(abs(span - n) - 0.5) < _CELLS_EVEN and abs(a - math.floor(a) - 0.5) < _CELLS_EVEN:
        # (a cell to each whole number, the picture's own end half a cell
        # past the last: Logemann_MSc-077's 0 to 28 in a plot of -0.5 to 29)
        return sorted((v - m["b"]) / m["a"] for v in range(math.floor(a) + 1, math.floor(b + 0.5 + _CELLS_EVEN)))
    if abs(span - n) > _CELLS_EVEN * n:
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
        w, h, rgb, alpha = img
        # (cells left out are clear, where the picture has a mask:
        # Logemann_MSc-077)
        masked = pic["xobj"].get("SMask") is not None
        xs = _cells(g["x"]["map"], bx0, bx1, w)
        ys = _cells(g["y"]["map"], by0, by1, h)
        if len(xs) < 2 or len(ys) < 2 or len(xs) * len(ys) > _PICTURE_MAX_CELLS:
            continue
        cw, ch = (min(steps_between(cs)) for cs in (xs, ys))
        tiles: list[Symbol] = []
        for cy in ys:
            r = min(h - 1, max(0, int((by1 - cy) / (by1 - by0) * h)))
            for cx in xs:
                col = min(w - 1, max(0, int((cx - bx0) / (bx1 - bx0) * w)))
                if masked and alpha[r * w + col] == 0:
                    continue
                tiles.append(Tile(shape="tile", cx=cx, cy=cy, size=min(cw, ch), w=cw,
                              h=ch, filled=True, rgb=rgb[r * w + col], idx=0,   # (pictures get no step number)
                              picture=True))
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
    on = sum(1 for t in sample if (c := t.rgb) is not None and bar_value(b, c) is not None)
    need = _LUMA_SHARE if sample[0].picture and (c0 := sample[0].rgb) is not None and \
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


def _inner_bar(g: GraphOut, bars: list[ColourBar], tiles: list[Symbol]) -> ColourBar | None:
    """The one colour bar standing inside graph g's plot, clear of its
    tiles, that holds their colours: the legend of a row of triangular
    maps, set in the empty corner of the last (ICSE24_Extrapolation-007)."""
    x0, y0, x1, y1 = g["rect"]
    inside = [b for b in bars if x0 <= b["box"][0] and b["box"][2] <= x1 and y0 <= b["box"][1] and b["box"][3] <= y1 and
              not any(inside_rect(b['box'], t.cx, t.cy) for t in tiles)]
    return inside[0] if len(inside) == 1 and _holds_colours(inside[0], tiles) else None


_CELL_BAR_WIDTH = 1.05  # a cell's bar is at most 1.05 tile widths wide
_CORNER_FRAC = 0.15     # a line's corner on a tile's corner within 0.15 of a tile (2610.03095v1-019)


def _cell_outlines(symbols: list[Symbol], tiles: list[Symbol], box: Box) -> set[int]:
    """The ids of the line points of lines drawn along a heat map's cell
    edges, every corner of the line on a corner of the tiles (within 0.15 of
    a tile): outlines marking cells, no series (2610.03095v1-019's red
    staircases round each map's diagonal)."""
    tw = median(t.wide for t in tiles)
    th = median(t.tall for t in tiles)
    corners: PointGrid[Point] = PointGrid(max(tw, th))
    for t in tiles:
        for dx in (-0.5, 0.5):
            for dy in (-0.5, 0.5):
                q = (t.cx + dx * t.wide, t.cy + dy * t.tall)
                corners.add(q, q[0], q[1])
    by_path: dict[int, list[Symbol]] = {}
    for s in symbols:
        if s.shape == "line" and box[0] <= s.cx <= box[2] and box[1] <= s.cy <= box[3]:
            by_path.setdefault(s.idx, []).append(s)
    out: set[int] = set()
    for pts in by_path.values():
        if len(pts) >= 2 and all(any(abs(q[0] - s.cx) <= _CORNER_FRAC * tw and abs(q[1] - s.cy) <= _CORNER_FRAC * th
                                     for q in corners.near(s.cx, s.cy)) for s in pts):
            out.update(id(s) for s in pts)
    return out


_CELL_FRAMED = 0.8   # framed cells: 80% of the tiles or more in a frame of their own
_CELL_FIT = 0.25     # a tile's frame: its middle within a quarter of the tile, its size within 25%
_CELL_SQUARE = 0.85  # a cell is square when its sides are within 15%


def _framed_cells(tiles: list[Symbol], parts: Parts | None) -> bool:
    """Is each of the tiles (80% or more) framed: in a rectangle outline of
    its own size - a ring drawn as a filled band (parts.rings) or a stroked
    rectangle - as a table of shaded cells is (rationality-handbook-244)?"""
    if parts is None:
        return False
    boxes = list(parts.rings) + [r.box for r in parts.rects if r.stroked]
    if not boxes:
        return False
    tw = median(t.wide for t in tiles)
    grid: PointGrid[Box] = PointGrid(max(tw, 1.0))
    for b in boxes:
        grid.add(b, mid_x(b), mid_y(b))

    def framed(t: Symbol) -> bool:
        return any(abs(mid_x(b) - t.cx) <= _CELL_FIT * t.wide and
                   abs(mid_y(b) - t.cy) <= _CELL_FIT * t.tall and
                   abs((width(b)) - t.wide) <= _CELL_FIT * t.wide and
                   abs((height(b)) - t.tall) <= _CELL_FIT * t.tall
                   for b in grid.near(t.cx, t.cy))
    return sum(1 for t in tiles if framed(t)) >= _CELL_FRAMED * len(tiles)


def _marked_cells(tiles: list[Symbol]) -> list[Symbol]:
    """The cells of a matrix of two colours drawn as a picture, one of them
    white: the others, each a filled square at its row and column
    (griffiths11a-030: samples of a buffet process, 100 customers by the
    dishes each took, a pixel to a cell); [] for a picture of any other
    colours."""
    inks = {t.rgb for t in tiles}
    marked = [t for t in tiles if t.rgb is not None and min(t.rgb) < 1.0]
    if len(inks) != 2 or not 0 < len(marked) < len(tiles):  # whole numbers
        return []
    for t in marked:
        t.shape = "square"
        if isinstance(t, Tile):
            t.cell = True
    return marked


_ABUT_PT = 0.5  # Derex_etal_NatHumBeh_2019-004: the quarters of a map share their sides within 0.5 pt (0.0)


def _abutting(g: GraphOut, graphs: list[GraphOut]) -> list[GraphOut]:
    """The graphs whose plots share a whole side with g's: the other
    quarters of one map."""
    a = g["rect"]
    return [h for h in graphs if h is not g and any(
        all(abs(p - q) <= _ABUT_PT for p, q in ((a[i], h["rect"][i]), (a[i + 2], h["rect"][i + 2]))) and
        min(abs(a[1 - i] - h["rect"][3 - i]), abs(a[3 - i] - h["rect"][1 - i])) <= _ABUT_PT for i in (0, 1))]


_CONTOUR_FRAC = 0.5    # 1-s2.0-S0166497225000653-main-018: a contour's arc under half the plot long (0.27)


def _drop_contours(symbols: list[Symbol], rect: Box) -> None:
    """The points of lines within a heat map drawn as a picture go, unless
    the line runs along half the plot or more: contours round its hills are
    no series."""
    lines: dict[int, list[Symbol]] = {}
    for s in symbols:
        if s.shape == "line" and inside_rect(rect, s.cx, s.cy):
            lines.setdefault(s.idx, []).append(s)
    gone = {id(s) for ln in lines.values() if max(s.cx for s in ln) - min(s.cx for s in ln) < _CONTOUR_FRAC * (rect[2] - rect[0]) for s in ln}
    if gone:
        symbols[:] = [s for s in symbols if id(s) not in gone]


def add_heat_tiles(graphs: list[GraphOut], symbols: list[Symbol], paths: list[Path], strips: list[ColourStrip], texts: list[Text],
                   pictures: Sequence[Picture] = (), parts: Parts | None = None) -> None:
    """Heat maps: for each graph with heat tiles, its other marks on the
    tiles' places go and each tile becomes a point, with the value its
    colour stands for on the nearest colour bar outside the plot (within
    half the plot's width; else a bar level with it further right,
    _level_bar).  A picture filling a plot is read as a heat map too
    (image_tiles).  The bar's title is the graph's
    value name."""
    # (and bars of coloured rectangles: rect_strips, 460-022)
    more = rect_strips(parts.rects if parts is not None else Parts(paths).rects)
    bars = colour_bars(list(strips) + more, texts) if strips or more else []
    keys: list[Key] | None = None
    tiled = {id(g): heat_tiles(g, paths, parts) for g in graphs}
    for g in graphs:
        # (a map all of one colour, a quarter of a larger one)
        tiles = tiled[id(g)] or (heat_tiles(g, paths, parts, 1) if any(tiled[id(h)] for h in _abutting(g, graphs)) else []) or \
            hex_tiles(g, paths)
        # (the dashes of lines read already, their outlines rectangles of
        # one size: PhysRevA.104.012214-007)
        lined = {s.idx for s in symbols if s.shape == "line"} if tiles else set()
        if tiles and all(t.idx in lined for t in tiles):
            tiles = []
        if not tiles:
            tiles = image_tiles(g, pictures)
        if not tiles and pictures:
            # (a picture read against a key of labelled ranges:
            # variability-ibm-2006-002 - charts.colour_key)
            keys = find_range_keys(pictures, texts) if keys is None else keys
            tiles = key_tiles(g, pictures, keys) if keys else []
        if not tiles:
            continue
        bar = graph_bar(g, bars, graphs) or _level_bar(g, bars, tiles) or _only_bar(g, bars, tiles) or \
            _inner_bar(g, bars, tiles) or next((b for h in _abutting(g, graphs) if (b := graph_bar(h, bars, graphs))), None)
        # (a picture between number scales, with nothing to read its colours
        # by, is a photograph or a map of shades: its pixels are no data, and
        # the picture is warned of - variability-ibm-2006-004's three
        # simulated images in greys, 230 x 230 pixels each, read as 10 x 201
        # cells of no value)
        if bar is None and all(t.picture and t.key_value is None for t in tiles) and \
                not is_nominal(g["x"]) and not is_nominal(g["y"]):
            symbols += _marked_cells(tiles)
            continue
        for t in tiles:
            if t.key_value is not None:
                continue            # (its value a range, not a number)
            t.value = bar_value(bar, c) if bar and (c := t.rgb) is not None else None
            if bar and t.value is None and t.picture and (c := t.rgb) is not None:
                t.value = bar_value_luma(bar, c)
        if bar:
            g["value_name"] = value_name(bar, g.get("caption", ""), g.get("title", ""))
        elif _framed_cells(tiles, parts):
            # framed cells and no colour bar: a table of shaded squares, each
            # a filled square (or rectangle) of its colour - the user asked
            # so for rationality-handbook-244's grey cells, "larger than
            # usual"; tiles are kept for colour bars' values and unframed maps
            for t in tiles:
                w, h = t.wide, t.tall
                t.shape = "square" if min(w, h) >= _CELL_SQUARE * max(w, h) else "rectangle"
                t.filled = True
                if isinstance(t, Tile):
                    t.cell = True
        if bar and tiles[0].picture:
            _drop_contours(symbols, g["rect"])
        # (marks on a tile's place, within a quarter of its size: the cell
        # squares of 2308.04785-006's correlation matrices)
        grid: PointGrid[Symbol] = PointGrid(max(tiles[0].wide, tiles[0].tall))
        for t in tiles:
            grid.add(t, t.cx, t.cy)
        # (and bars made of the tiles' paths, or of the cut cells at the
        # plot's edges drawn among them: gopinath2014mutations-004's
        # smoothScatter columns of tiles read as 16 000 stacked bars)
        # (a bar no wider than a tile, its middle within a tile's width of
        # the tiles' area: the cells of the edge columns, drawn before and
        # after the rest and cut by the plot, are bars no more)
        tw = median(t.wide for t in tiles)
        ax0 = min(t.cx - t.wide / 2 for t in tiles) - tw
        ax1 = max(t.cx + t.wide / 2 for t in tiles) + tw
        ay0 = min(t.cy - t.tall / 2 for t in tiles) - tw
        ay1 = max(t.cy + t.tall / 2 for t in tiles) + tw

        def cell(s: Symbol, widest: float = _CELL_BAR_WIDTH * tw, box: Box = (ax0, ay0, ax1, ay1)) -> bool:
            return s.shape == "bar" and s.size <= widest and \
                box[0] <= s.cx <= box[2] and box[1] <= s.cy <= box[3]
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
        mine = marks_in((x0, y0, x1, y1), symbols)
        if any(s.shape == "tile" or s.cell for s in mine):
            continue
        nums = [t for t in texts if _CELL_NUMBER.match(t.text.strip()) and
                x0 <= t.center[0] <= x1 and y0 <= t.center[1] <= y1]
        if not numbers_on_colour(g, nums, paths):
            continue
        xs = sorted(p for p, _n in mx["ticks"])
        ys = sorted(p for p, _n in my["ticks"])
        if len(xs) < 2 or len(ys) < 2:
            continue
        hx = median(steps_between(xs)) / 2
        hy = median(steps_between(ys)) / 2
        fills = [p for p in paths if p.fill and p.fill_rgb is not None]
        cells: list[Symbol] = []
        for cx in xs:
            for cy in ys:
                inside = [t for t in nums if abs(t.center[0] - cx) < hx and abs(t.center[1] - cy) < hy]
                if not inside:
                    continue
                # (clockwise from the top: the quarter round the top first)
                def turn(t: Text, cx: float = cx, cy: float = cy) -> float:
                    return (math.atan2(t.center[0] - cx, t.center[1] - cy) + math.pi / 4) % (2 * math.pi)
                inside.sort(key=turn)
                words = [t.text.strip().replace("\u2212", "-") for t in inside]
                # (the colour under the first number: the cell's top)
                tx, ty = inside[0].center
                under = [p for p in fills if (b := path_bbox(p))[0] <= tx <= b[2] and b[1] <= ty <= b[3]]
                top = under[-1] if under else None
                cells.append(Tile(shape="square", cx=cx, cy=cy, size=2 * min(hx, hy), w=2 * hx, h=2 * hy,
                              filled=True, rgb=top.fill_rgb if top is not None else None,
                              idx=top.idx if top is not None else inside[0].idx,
                              cell=True, label=",".join(words)))
        if not cells:
            continue
        gone = {id(s) for s in mine}
        symbols[:] = [s for s in symbols if id(s) not in gone] + cells
