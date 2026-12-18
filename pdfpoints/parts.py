"""The catalogue of a page's graph parts, built once per page.

Many steps used to rediscover the same things from the raw paths, each
with its own tolerances: the upright rectangles of the page (for bars,
heat-map tiles, legend patches, backgrounds), the light filled blocks
behind plots, the stroked frames round legends, the tiles of heat maps.
The catalogue finds them once, after the normalisation stage, and gives
each path a role that later steps ask about instead of looking again:

  rects        every filled or stroked upright rectangle (a subpath of 3
               or 4 straight segments with two x and two y values):
               {box, pts, w, h, cx, cy, path, filled, stroked}
  tiles        the rectangles of heat maps (tile_boxes: the box of each
               map's tiles): fifty or more filled ones (or a full grid
               of 3 x 3 or more: _full_grid), their middles
               inside their clipping boxes,
               without outline, of one size (within 5%), in three or
               more colours, half or more beside another one tile away -
               found over the whole page, whatever the graphs
  light_rects  filled rectangles in a light, not white, colour (plot
               backgrounds: seaborn, ggplot2), by colour
  frames       stroked rectangles (legend frames, plot frames)
  rings        rectangle outlines drawn as filled bands (ring_box,
               paired_rings): no rectangles, no tiles; paths of several
               (ring_groups) no bars either
  pattern_paths the pieces of fill patterns drawn one by one: lattices
               of touching crosses (_pattern_crosses), dots on a lattice
               over a legend swatch (_swatch_patterns)

A heat map's tiles are neither tick marks nor axis lines
(axes.segments._page_segments leaves them out): Energy-Efficient_GPU_AllocFreqMan-
008's 24 400 tiles, 3 pt wide and 0.36 pt high, were read as strokes
converted to thin rectangles - 24 400 tick candidates making false axes
along every column of the map - and BehavioralNetworkScience-319's grids
of coloured squares as thousands of tick groups.

Built on first use through the page's index (page.index), keyed by the
paths it was built from: parts_of(page).  `--debug` reports what it holds.
"""

from __future__ import annotations

import bisect
import math
import sys
from collections.abc import Iterable, Sequence
from collections.abc import Set as AbstractSet
from typing import TYPE_CHECKING, TypeVar, cast

from .geometry import bbox_of, median, on_box_outline, outline_corners, vertices
from .model import Box, Path, Point, RectPart, Subpath, Symbol
from .spatial import DisjointSets, PointGrid

if TYPE_CHECKING:
    from .page import Page

_GRID_FILLED = 0.5    # a grid of tiles: half its places filled or more (ICSE24_Extrapolation-007: the user asked for 50%)
_TILES_MIN = 50        # a heat map has 50 tiles or more
_GRID_SIDE_MIN = 3     # or is a full grid of 3 x 3 tiles or more
_TILE_COLOURS_MIN = 3  # of 3 colours or more
_TILE_SAME = 0.05      # tiles of one size within 5%
_TILE_GRID = 0.25      # tile places to a quarter of a tile
_TILES_TOUCH = 0.5     # half the tiles touch a neighbour
_OWN_CLIP = 1.5        # 32638aae217e (pdf-stress): a clip at most 1.5 tiles across either way is a tile's own (1.01)
_LIGHT_MIN = 0.75      # a light colour: every channel 0.75 or more
_LIGHT_MAX = 0.995     # and not white


_B = TypeVar("_B", bound=tuple[float, ...])   # a box, perhaps with more fields after

def upright_rect(sp: Subpath) -> Box | None:
    """(x0, y0, x1, y1) of a subpath that is an upright rectangle (3 or 4
    straight segments, two x and two y values to 0.001 pt), else None."""
    segs = sp.segs
    if len(segs) < 3 or any(s[0] != "l" for s in segs):
        return None
    pts = [sp.start] + [s[-1] for s in segs]
    if len(segs) > 4:
        # (started partway along a side: madsk-mysql-on-itanium-020)
        if not on_box_outline(pts, 0.001):
            return None
        pts = outline_corners(pts, 0.001)
        if len(pts) != 4:
            return None
    xs, ys = sorted({round(q[0], 3) for q in pts}), sorted({round(q[1], 3) for q in pts})
    if len(xs) != 2 or len(ys) != 2:
        return None
    return xs[0], ys[0], xs[1], ys[1]


class Parts:
    """The catalogue of one page's paths (see the module's docstring)."""

    def __init__(self, paths: list[Path], reuse: Parts | None = None) -> None:
        self.paths = paths
        self.rects: list[RectPart] = []
        self.rings = []                  # boxes of rectangle outlines drawn as filled bands
        self.ring_paths = set()
        self.ring_groups = set()         # paths outlining several boxes so (paired_rings)
        # (each path's own parts taken from a catalogue of the same page made
        # before, for the paths it has too: the normalisation stage hands
        # on a new list, most or all of its paths the same)
        # (kept for the paths that have parts only: most have none, and an
        # entry for each of 2305.15675v1-015's 612 000 paths took 30 MB;
        # a path the old catalogue has no entry for is looked at again)
        known = reuse.by_path if reuse is not None else {}
        self.by_path: dict[int, tuple[Path, Sequence[Box], Sequence[RectPart]]] = {}
        for p in paths:
            if not (p.fill or p.stroke):
                continue
            got = known.get(id(p))
            if got is not None and got[0] is p:
                _p, rings, rects = got
            else:
                rings, rects = _path_parts(p)
            if rings or rects:
                self.by_path[id(p)] = (p, rings, rects)
            if rings:
                self.rings += rings
                self.ring_paths.add(p.idx)
                if len(rings) > 1:
                    self.ring_groups.add(p.idx)
                continue
            if rects:
                self.rects += rects
        # (a tile may be edged in white: seaborn's cell separators, 0.006 pt
        # white round each of 2610.03095v1-019's 1760 cells; edged in grey
        # or black only in a full grid - 2510.06844v1-039's correlation
        # matrix; outlined squares crowding a scatter plot are markers,
        # horowitz2014-004's)
        plain = [r for r in self.rects if r["filled"] and _shown(r) and (not r["stroked"] or white_edge(r))]
        edged = [r for r in self.rects if r["filled"] and _shown(r) and r["stroked"] and not white_edge(r)]
        self.tiles = _tile_blocks(plain) + [
            b for b in _tile_blocks(edged)
            if _full_grid(b, median(r["w"] for r in b), median(r["h"] for r in b))]
        self.tile_paths = {r["path"].idx for block in self.tiles for r in block}
        # each heat map's outline: the box of its tiles (its frame's sides)
        self.tile_boxes = [(min(r["box"][0] for r in b), min(r["box"][1] for r in b),
                            max(r["box"][2] for r in b), max(r["box"][3] for r in b)) for b in self.tiles]
        self.light_rects = {}
        light = set()
        for r in self.rects:
            rgb = r["fill"]
            if rgb is not None and not r["stroked"] and _LIGHT_MIN <= min(rgb) <= _LIGHT_MAX and \
                    r["path"].idx not in self.tile_paths:
                light.add(r["path"].idx)
                b2 = _corners_box(r)
                if b2 is not None:
                    self.light_rects.setdefault(tuple(round(c, 2) for c in rgb), []).append(b2)
        self.frames = [r for r in self.rects if r["stroked"] and len(r["path"].subpaths) == 1 and
                       r["path"].idx not in self.tile_paths]
        shapes = [(r["box"], fill) for r in self.rects
                  if (fill := r["fill"]) is not None and r["path"].idx not in light and
                  r["path"].idx not in self.tile_paths and min(fill) < _WHITE_MIN]
        self.pattern_paths = _pattern_crosses(paths, shapes) | _swatch_patterns(self.rects, paths)

    def same_paths(self, paths: list[Path]) -> bool:
        """Whether `paths` holds this catalogue's paths, the same objects in
        the same order (paths are not changed in place once drawn)."""
        return len(paths) == len(self.paths) and all(a is b for a, b in zip(paths, self.paths))

    def describe(self) -> str:
        """One line for --debug."""
        return f"{len(self.rects)} rectangles, {sum(len(b) for b in self.tiles)} tiles in {len(self.tiles)} heat map(s), {sum(len(v) for v in self.light_rects.values())} light blocks, {len(self.frames)} frames, {len(self.pattern_paths)} pattern strokes"


_SHAPE_CELL_PT = 20     # (the filled shapes filed in cells of 20 pt)
_WHITE_MIN = 0.98       # white: every channel 0.98 or more
_CROSS_MIN_PT = 0.5     # a pattern cross's strokes: 0.5 to 6 pt long
_CROSS_MAX_PT = 6.0
_CROSS_TOL_PT = 0.05    # equal lengths, midpoints together, within 0.05 pt
_CROSS_SQUARE = 0.05    # at right angles: cosine under 0.05
_CROSS_STEP_PT = 0.1    # neighbours one stroke length apart, within 0.1 pt
_CROSS_NEIGHBOURS = 2   # a lattice cross has two such neighbours or more
_PATTERN_MIN = 12       # and a pattern twelve such crosses or more
_FILL_MIN = 8           # a patterned shape: 8 lattice crosses inside or more,
_FILL_ROOM = 16         # room for 16 (its area over the stroke length squared)
_FILL_FRAC = 0.5        # and at least half as many as there is room for


_SWATCH_MAX_PT = 15     # a swatch: an outlined rectangle 3 to 15 pt each way
_SWATCH_MIN_PT = 3
_DOT_SWATCH_FRAC = 0.4  # its pattern's shapes no larger than 0.4 of its smaller side
_DOT_MAX_PT = 4         # its pattern's shapes up to 4 pt
_DOTS_MIN = 4           # four or more of them
_DOT_SAME_PT = 0.05     # of one size, and on even steps, within 0.05 pt
_DOT_STEP_MAX = 3       # steps up to three dot sizes


def _swatch_patterns(rects: list[RectPart], paths: list[Path]) -> set[int]:
    """The shapes of a fill pattern drawn over a legend swatch: four or
    more small filled shapes of one colour and size, their middles on even
    steps both ways (two columns and two rows or more), no more than three
    shapes apart and covering it (half its area over a step squared or
    more: markers do not), no larger than 0.4 of its smaller side, over an
    outlined rectangle of 3 to 15 pt, some of them crossing its outline (a pattern clipped
    to the swatch: a key's marker stands inside it).  heuristics-improve-
    precision-erroneous-010's "Framework" key, nine dots of 1.24 pt 2.49
    pt apart over a 5.5 x 6.8 pt swatch, were nine markers in the plot,
    and markers in a graph keep its bars from being read.  Returns the
    paths' idx."""
    swatches = [r["box"] for r in rects if r["stroked"] and _SWATCH_MIN_PT <= r["w"] <= _SWATCH_MAX_PT and
                _SWATCH_MIN_PT <= r["h"] <= _SWATCH_MAX_PT]
    if not swatches:
        return set()
    cells = {}
    for b in swatches:
        for i in range(int(b[0] // _SWATCH_MAX_PT) - 1, int(b[2] // _SWATCH_MAX_PT) + 2):
            for j in range(int(b[1] // _SWATCH_MAX_PT) - 1, int(b[3] // _SWATCH_MAX_PT) + 2):
                cells.setdefault((i, j), []).append(b)
    over = {}                        # swatch box -> [(dot box, colour, idx)]
    for p in paths:
        if not p.fill or p.stroke or len(p.subpaths) != 1:
            continue
        sp = p.subpaths[0]
        if not sp.closed or not sp.segs:
            continue
        db = bbox_of(vertices(sp))
        if db[2] - db[0] > _DOT_MAX_PT or db[3] - db[1] > _DOT_MAX_PT:
            continue
        cx, cy = (db[0] + db[2]) / 2, (db[1] + db[3]) / 2
        for b in cells.get((int(cx // _SWATCH_MAX_PT), int(cy // _SWATCH_MAX_PT)), ()):
            if db[0] < b[2] and db[2] > b[0] and db[1] < b[3] and db[3] > b[1] and \
                    max(db[2] - db[0], db[3] - db[1]) <= _DOT_SWATCH_FRAC * min(b[2] - b[0], b[3] - b[1]):
                over.setdefault(b, []).append((db, p.fill_rgb, p.idx))
    out = set()
    for b, dots in over.items():
        groups = {}
        for db, rgb, idx in dots:
            key = (rgb, round((db[2] - db[0]) / _DOT_SAME_PT), round((db[3] - db[1]) / _DOT_SAME_PT))
            groups.setdefault(key, []).append((db, idx))
        for group in groups.values():
            if len(group) < _DOTS_MIN:
                continue
            xs = sorted({round((d[0] + d[2]) / 2 / _DOT_SAME_PT) for d, _ in group})
            ys = sorted({round((d[1] + d[3]) / 2 / _DOT_SAME_PT) for d, _ in group})
            if len(xs) < 2 or len(ys) < 2 or \
                    max(v - u for u, v in zip(xs, xs[1:])) - min(v - u for u, v in zip(xs, xs[1:])) > 1 or \
                    max(v - u for u, v in zip(ys, ys[1:])) - min(v - u for u, v in zip(ys, ys[1:])) > 1:
                continue
            # (close set, covering the swatch: steps up to three dots, and
            # dots for at least half its area over a step squared)
            sx, sy = (xs[1] - xs[0]) * _DOT_SAME_PT, (ys[1] - ys[0]) * _DOT_SAME_PT
            d0 = group[0][0]
            dot = max(d0[2] - d0[0], d0[3] - d0[1])
            if max(sx, sy) > _DOT_STEP_MAX * dot or \
                    len(group) < _FILL_FRAC * (b[2] - b[0]) * (b[3] - b[1]) / (sx * sy):
                continue
            if any(d[0] < b[0] - _DOT_SAME_PT or d[2] > b[2] + _DOT_SAME_PT or
                   d[1] < b[1] - _DOT_SAME_PT or d[3] > b[3] + _DOT_SAME_PT for d, _ in group):
                out.update(idx for _, idx in group)
    return out


def _pattern_crosses(paths: list[Path], shapes: list[tuple]) -> set[int]:
    """The paths drawing a fill pattern piece by piece: crosses ("+" or
    "x": two straight strokes of one length, 0.5 to 6 pt, at right angles,
    meeting at their middles) of one length set side by side, each with
    two neighbours or more exactly one stroke length away, twelve or more
    such crosses.  heuristics-improve-precision-erroneous-010 (pgfplots
    patterns through Illustrator CS5) draws each tile of a grid pattern
    as a 3 pt "+" and of a cross-hatch as a 3 pt "x", every stroke a path
    of its own (and a white copy under each): 1 900 strokes made dozens
    of tick groups along the bars' columns and rows, eight false graphs,
    and the "x" tiles were read as markers.  A pattern fills a shape: the
    twelve crosses are looked for only on filled rectangles in a colour
    (not white, not a light plot background: `shapes`, their boxes),
    within a stroke length of one - the "+" markers of a scatter plot, on
    whole numbers, stand a stroke length apart too (ESEUR-102) - and fill
    them: eight crosses or more inside a shape with room for sixteen (its
    area over the stroke length squared), at least half as many as there
    is room for (plus-symbols-log-axes' markers over its small legend
    swatches do not), and so is every shape of such a shape's colour.  From them the lattice grows to every cross, and
    every single stroke, of its length one step from a cross of it within
    two stroke lengths of a coloured shape: the tiles beyond the clipping of
    the shape, and those cut by its edge (the bottom row of a "+" grid
    keeps only the upright strokes).  Returns the paths' idx."""
    if not shapes:
        return set()
    cells = {}
    for bx, _rgb in shapes:
        for i in range(int(bx[0] // _SHAPE_CELL_PT), int(bx[2] // _SHAPE_CELL_PT) + 1):
            for j in range(int(bx[1] // _SHAPE_CELL_PT), int(bx[3] // _SHAPE_CELL_PT) + 1):
                cells.setdefault((i, j), []).append(bx)

    def on_shape(x: float, y: float, reach: float) -> bool:
        return any(bx[0] - reach <= x <= bx[2] + reach and bx[1] - reach <= y <= bx[3] + reach
                   for bx in cells.get((int(x // _SHAPE_CELL_PT), int(y // _SHAPE_CELL_PT)), ()))
    strokes = []                     # (cx, cy, length, ux, uy, key)
    seen = {}                        # key -> idx (a stroke drawn over and over once: ThomasBockPhD-073)
    for p in paths:
        if not (p.fill or p.stroke):
            continue
        for sp in p.subpaths:
            segs = sp.segs
            if not segs or len(segs) > 2 or any(g[0] != "l" for g in segs):
                continue
            pts = [sp.start] + [g[-1] for g in segs]
            (ax, ay), (bx, by) = pts[0], pts[-1]
            dx, dy = bx - ax, by - ay
            ln = (dx * dx + dy * dy) ** 0.5
            if not _CROSS_MIN_PT <= ln <= _CROSS_MAX_PT:
                continue
            if len(pts) == 3 and abs(dx * (pts[1][1] - ay) - dy * (pts[1][0] - ax)) > _CROSS_TOL_PT * ln:
                continue                 # (a bent stroke)
            mx, my = (ax + bx) / 2, (ay + by) / 2
            ux, uy = (dx / ln, dy / ln) if (dx, dy) > (0, 0) else (-dx / ln, -dy / ln)
            key = (round(mx / _CROSS_TOL_PT), round(my / _CROSS_TOL_PT), round(ln / _CROSS_TOL_PT),
                   round(ux / _CROSS_SQUARE), round(uy / _CROSS_SQUARE))
            if key in seen:
                seen[key].add(p.idx)
                continue
            seen[key] = {p.idx}
            strokes.append((mx, my, ln, ux, uy, key))

    def crosses_of(sts: list[tuple]) -> dict[tuple[float, float, float], set[int]]:
        """{(cx, cy, length) to 0.05 pt: idx set} of the crosses among sts."""
        grid = {}
        for st in sts:
            grid.setdefault((round(st[0] / 0.5), round(st[1] / 0.5)), []).append(st)
        out = {}
        for (i, j), group in grid.items():
            near = [t for di in (-1, 0, 1) for dj in (-1, 0, 1) for t in grid.get((i + di, j + dj), ())]
            for a in group:
                for c in near:
                    if c[5] == a[5] or abs(a[2] - c[2]) > _CROSS_TOL_PT or abs(a[0] - c[0]) > _CROSS_TOL_PT or \
                            abs(a[1] - c[1]) > _CROSS_TOL_PT or abs(a[3] * c[3] + a[4] * c[4]) > _CROSS_SQUARE:
                        continue
                    k = (round(a[0] / _CROSS_TOL_PT), round(a[1] / _CROSS_TOL_PT), round(a[2] / _CROSS_TOL_PT))
                    out.setdefault(k, set()).update(seen[a[5]] | seen[c[5]])
        return out

    def filed(keys: Iterable[tuple[float, float, float]]) -> PointGrid[tuple[float, float, float, tuple[float, float, float]]]:
        grid: PointGrid[tuple[float, float, float, tuple[float, float, float]]] = PointGrid(_CROSS_MAX_PT)
        for k in keys:
            x, y, ln = (v * _CROSS_TOL_PT for v in k)
            grid.add((x, y, ln, k), x, y)
        return grid

    def step_away(grid: PointGrid[tuple[float, float, float, tuple[float, float, float]]], x: float, y: float, ln: float) -> list[tuple[float, float, float]]:
        return [k for u, v, l2, k in grid.near(x, y)
                if abs(l2 - ln) <= _CROSS_STEP_PT and abs(((u - x) ** 2 + (v - y) ** 2) ** 0.5 - ln) <= _CROSS_STEP_PT]
    # seeds: lattice crosses over the shapes
    seeds = crosses_of([st for st in strokes if on_shape(st[0], st[1], st[2])])
    if len(seeds) < _PATTERN_MIN:
        return set()
    grid = filed(seeds)
    kept = []
    for k in seeds:
        x, y, ln = (v * _CROSS_TOL_PT for v in k)
        if len([o for o in step_away(grid, x, y, ln) if o != k]) >= _CROSS_NEIGHBOURS:
            kept.append((x, y, ln, k))
    # (a pattern fills its shape: crosses inside it at least half its area
    # over the stroke length squared - markers on a coloured band do not)
    colours = set()
    for bx, rgb in shapes:
        inside = [c for c in kept if bx[0] <= c[0] <= bx[2] and bx[1] <= c[1] <= bx[3]]
        if len(inside) >= _FILL_MIN:
            ln = median(c[2] for c in inside)
            area = (bx[2] - bx[0]) * (bx[3] - bx[1]) / (ln * ln)
            if area >= _FILL_ROOM and len(inside) >= _FILL_FRAC * area:
                colours.add(rgb)
    # (and so is every shape of a patterned shape's colour: the pattern
    # goes with the series - the cross-hatched segments too thin to show it)
    filled = [bx for bx, rgb in shapes if rgb in colours]
    if not filled:
        return set()

    def by_filled(x: float, y: float, reach: float) -> bool:
        return any(bx[0] - reach <= x <= bx[2] + reach and bx[1] - reach <= y <= bx[3] + reach for bx in filled)
    lattice = {c[3] for c in kept if by_filled(c[0], c[1], c[2])}
    if len(lattice) < _PATTERN_MIN:
        return set()
    # grow: crosses one step from the lattice, within two stroke lengths of
    # a patterned shape (the pattern's tiles beyond its clipping), then
    # single strokes
    allx = crosses_of(strokes)
    agrid = filed(allx)
    todo = list(lattice)
    while todo:
        k = todo.pop()
        x, y, ln = (v * _CROSS_TOL_PT for v in k)
        for o in step_away(agrid, x, y, ln):
            if o not in lattice and on_shape(o[0] * _CROSS_TOL_PT, o[1] * _CROSS_TOL_PT, 2 * ln):
                lattice.add(o)
                todo.append(o)
    out = set()
    for k in lattice:
        out |= allx.get(k, set())
    lgrid = filed(lattice)
    for st in strokes:
        if not seen[st[5]] <= out and step_away(lgrid, st[0], st[1], st[2]):
            out |= seen[st[5]]
    return out


# a tile's neighbours one tile away (places are kept to a quarter of a
# tile: 3 to 5 quarters across or up)
_NEIGHBOUR_STEPS = ((4, 0), (-4, 0), (0, 4), (0, -4), (3, 0), (5, 0), (-3, 0), (-5, 0),
                    (0, 3), (0, 5), (0, -3), (0, -5))


def tile_place(r: RectPart, tw: float, th: float) -> Point:
    """A tile's place on the grid of quarter tiles (tw x th tiles)."""
    return round(r["cx"] / (_TILE_GRID * tw)), round(r["cy"] / (_TILE_GRID * th))


def beside_tile(place: Point, places: set[Point]) -> bool:
    """Whether a tile at `place` has a neighbour among `places`."""
    return any((place[0] + dx, place[1] + dy) in places for dx, dy in _NEIGHBOUR_STEPS)


def tile_sized(r: RectPart, tw: float, th: float) -> bool:
    """Whether rectangle r has the tiles' size (within 5%)."""
    return abs(r["w"] - tw) <= _TILE_SAME * tw and abs(r["h"] - th) <= _TILE_SAME * th


_RUN_MAX = 50   # a run of one colour holds 50 tiles at most (460-022's 50 x 50 mesh)


def split_runs(rects: list[RectPart], tw: float, th: float, tiles: Sequence[RectPart] = ()) -> list[RectPart]:
    """The rectangles of `rects` that are runs of tiles of one colour drawn
    as one - a tile wide and two or more tiles high, or a tile high and
    two or more wide (each within 5% of a tile) - cut into their tiles
    (R's image() through some devices joins a column's like cells: 460-
    022's 50 x 50 longitude by latitude mesh, 836 cells in 509
    rectangles).  Given the map's single `tiles`, a run is cut only when it
    starts on their lattice: a column (or row) of theirs within 5% of a
    tile, and a whole number of tiles from one of them along the run."""
    cols = {round(t["box"][0] / (_TILE_SAME * tw)) for t in tiles}
    rows = {round(t["box"][1] / (_TILE_SAME * th)) for t in tiles}
    ref = tiles[0]["box"] if tiles else (0.0, 0.0, 0.0, 0.0)

    def on_side(v: float, step: float, have: set[int]) -> bool:
        return any(round(v / (_TILE_SAME * step)) + d in have for d in (-1, 0, 1))

    def whole(v: float, r0: float, step: float) -> bool:
        f = (v - r0) / step
        return abs(f - round(f)) <= _TILE_SAME

    out: list[RectPart] = []
    for r in rects:
        x0, y0 = r["box"][0], r["box"][1]
        if tiles and not ((on_side(x0, tw, cols) and whole(y0, ref[1], th)) or
                          (on_side(y0, th, rows) and whole(x0, ref[0], tw))):
            continue
        for along_w in (False, True):
            ln, tl, across, ta = (r["w"], tw, r["h"], th) if along_w else (r["h"], th, r["w"], tw)
            if abs(across - ta) > _TILE_SAME * ta:
                continue
            k = round(ln / tl)
            if not 2 <= k <= _RUN_MAX or abs(ln - k * tl) > _TILE_SAME * tl:
                continue
            x0, y0, x1, y1 = r["box"]
            for j in range(k):
                if along_w:
                    b = (x0 + j * (x1 - x0) / k, y0, x0 + (j + 1) * (x1 - x0) / k, y1)
                else:
                    b = (x0, y0 + j * (y1 - y0) / k, x1, y0 + (j + 1) * (y1 - y0) / k)
                q = dict(r)
                q.update(box=b, w=b[2] - b[0], h=b[3] - b[1], cx=(b[0] + b[2]) / 2, cy=(b[1] + b[3]) / 2)
                out.append(cast(RectPart, q))
            break
    return out


def tile_symbol(r: RectPart) -> Symbol:
    """The point of a heat map tile (rectangle record r)."""
    p = r["path"]
    return {"shape": "tile", "cx": r["cx"], "cy": r["cy"], "size": r["w"], "w": r["w"], "h": r["h"],
            "filled": True, "rgb": p.fill_rgb, "idx": p.idx, "res": p.draw.res,
            "tool": p.draw.tool, "clip": p.clip}


def _shown(r: RectPart) -> bool:
    """Is the rectangle's middle inside its clipping box?  (The bars of a
    log chart reach far below the plot, their feet at 0, clipped at its
    foot: 2401.16279-023's 74 bars, nearly of one size, are no tiles.)"""
    c = r["path"].clip
    return not c or (c[0] <= r["cx"] <= c[2] and c[1] <= r["cy"] <= c[3])


_RING_BAND_PT = 2.0  # a ring: an inner rectangle within 2 pt of the outer one


_RING_PAIRS_MIN = 2  # outlines of several boxes in one path: 2 or more


def paired_rings(p: Path) -> list[Box]:
    """The outer boxes of a filled path that draws several rectangle
    outlines as bands, each an outer contour and an inner one inside it,
    every side 0.1 to 2 pt in from the outer box (corners may be rounded
    by curves up to 0.5 pt long): Google-consumer-workloads-data-movement-
    004's bar segments, outlined by Office in one path for each colour
    band of seven stacks, read as seven black bars each.  Every contour
    must pair up, or none counts.  [] when they do not."""
    sps = p.subpaths
    if len(sps) < 2 * _RING_PAIRS_MIN or len(sps) % 2:
        return []
    boxes = []
    for sp in sps:
        prev = sp.start
        for g in sp.segs:
            if g[0] == "c" and math.dist(prev, g[-1]) > _RING_CORNER_PT:
                return []
            prev = g[-1]
        boxes.append(bbox_of(vertices(sp)))
    order = sorted(range(len(boxes)), key=lambda i: -(boxes[i][2] - boxes[i][0]) * (boxes[i][3] - boxes[i][1]))
    used: set[int] = set()
    out = []
    for i in order:
        if i in used:
            continue
        o = boxes[i]
        mate = next((j for j in order if j != i and j not in used and all(
            _RING_INNER_PT <= d <= _RING_BAND_PT for d in (boxes[j][0] - o[0], boxes[j][1] - o[1],
                                                           o[2] - boxes[j][2], o[3] - boxes[j][3]))), None)
        if mate is None:
            return []
        # (a box three times as wide and high as its band, at least: the
        # band no filled box itself)
        q = boxes[mate]
        band = max(q[0] - o[0], q[1] - o[1], o[2] - q[2], o[3] - q[3])
        if min(o[2] - o[0], o[3] - o[1]) <= 3 * band:
            return []
        used |= {i, mate}
        out.append(o)
    return out


def ring_box(p: Path) -> Box | None:
    """The outer box of a filled path that is a rectangle's outline drawn
    as a band - a stroke turned into a fill: every vertex within 2 pt of
    the box's edge, and three or more of them 0.1 to 2 pt inside it (the
    inner outline; a bevelled corner stands nearer the edge), or two boxes
    the inner one sharing sides with the outer, or one contour enclosing a
    quarter of the box at most - or None.  Each of
    rationality-handbook-244's table cells is framed so (InDesign), as an
    outer and an inner contour, one contour joining them or an open band
    with an inner box: the outer box was a black tile and the hole another,
    and the frames were unread words and markers."""
    pts = []
    for sp in p.subpaths:
        pts.append(sp.start)
        for g in sp.segs:
            # (corners rounded by tiny curves still make a ring: the
            # outlines of Google-consumer-workloads-data-movement-004's bar
            # segments, Office's, 0.13 pt wide with curves 0.2 pt long - a
            # circle's quarters are no such corners)
            if g[0] == "c" and math.dist(pts[-1], g[-1]) > _RING_CORNER_PT:
                return None
            pts.append(g[-1])
    if len(pts) < 6:
        return None
    o = bbox_of(pts)
    if o[2] - o[0] <= 3 * _RING_BAND_PT or o[3] - o[1] <= 3 * _RING_BAND_PT:
        return None
    inner = 0
    for x, y in pts:
        d = min(x - o[0], y - o[1], o[2] - x, o[3] - y)
        if d > _RING_BAND_PT:
            return None
        if d >= _RING_INNER_PT:
            inner += 1
    if inner >= 3:
        return o
    # (or one contour enclosing a quarter of its box at most: a band traced
    # round part of the cell)
    if len(p.subpaths) == 1:
        q = pts
        area = abs(sum(q[k][0] * q[k + 1][1] - q[k + 1][0] * q[k][1] for k in range(-1, len(q) - 1))) / 2
        if area <= _RING_AREA_FRAC * (o[2] - o[0]) * (o[3] - o[1]):
            return o
    # (or two boxes, the inner one sharing sides with the outer one: a
    # band down two sides of a cell)
    if len(p.subpaths) == 2:
        boxes = []
        for sp in p.subpaths:
            boxes.append(bbox_of(vertices(sp)))
        big, small = sorted(boxes, key=lambda b: -(b[2] - b[0]) * (b[3] - b[1]))
        gaps = (small[0] - big[0], small[1] - big[1], big[2] - small[2], big[3] - small[3])
        if all(-0.01 <= g <= _RING_BAND_PT for g in gaps) and any(g > 0.01 for g in gaps):
            return o
    return None


_RING_INNER_PT = 0.1    # its inner outline 0.1 pt inside the outer box or more
_RING_AREA_FRAC = 0.25  # or one contour enclosing a quarter of its box at most
_RING_CORNER_PT = 0.5   # its corners may be curves up to 0.5 pt long


_TILE_APART = 0.5   # tiles more than half a tile apart are in two maps


_WHITE_EDGE = 0.97    # a white edge: every channel 0.97 or more


def white_edge(r: RectPart) -> bool:
    """Is a filled rectangle's outline white (a heat map's cell separator)?"""
    rgb = r["path"].stroke_rgb
    return rgb is not None and min(rgb) >= _WHITE_EDGE


_LATTICE_PT = 0.5       # tile corners in columns and rows within 0.5 pt
_LATTICE_FILL = 4       # the grid of those columns and rows at most 4 times the tiles


def on_lattice(g: list[RectPart], tw: float, th: float) -> bool:
    """Do the tiles stand in columns and rows - a grid of their distinct
    left edges and bottoms (within 0.5 pt) at most four times as many
    places as there are tiles?  A heat map's cells do, gaps, uneven
    columns and missing cells allowed; scattered square markers of one
    size, crowded enough to touch, have a column and a row each (25 000
    squares of five series - pdf-stress bundle of 2026-12-15, seed 4,
    1897c3b50559).  `tw`, `th`: the tile's size (unused: the edges alone
    decide)."""
    del tw, th
    xs = {round(r["box"][0] / _LATTICE_PT) for r in g}
    ys = {round(r["box"][1] / _LATTICE_PT) for r in g}
    return len(xs) * len(ys) <= _LATTICE_FILL * len(g)


def _tile_blocks(rects: list[RectPart]) -> list[list[RectPart]]:
    """The heat maps' tiles among filled unoutlined rectangles: groups of
    one size (within 5%) of fifty or more, in three or more colours, half
    of them or more beside another one tile away (the dots of dotted grid
    lines stand apart: 2355585.2355594-006), split into blocks by their
    clipping box (fifty or more each, or a full grid).  Returns [[rect]]."""
    if len(rects) < _GRID_SIDE_MIN ** 2:
        return []
    groups: list[list[RectPart]] = []
    # (the groups' first widths, increasing as the rectangles come sorted:
    # a rectangle tries only the groups at most 5% narrower -
    # LogicProbPragSyllogistic_Reasoning-013's 31 000 slivers of many
    # sizes, each against every group, took 65 s)
    w0s: list[float] = []
    for r in sorted(rects, key=lambda r: (r["w"], r["h"])):
        for g in groups[bisect.bisect_left(w0s, r["w"] / (1 + _TILE_SAME) - 1e-9):]:
            w0, h0 = g[0]["w"], g[0]["h"]
            if tile_sized(r, w0, h0):
                g.append(r)
                break
        else:
            groups.append([r])
            w0s.append(r["w"])
    out = []
    for g in groups:
        if len(g) < _GRID_SIDE_MIN ** 2 or len({r["path"].fill_rgb for r in g}) < _TILE_COLOURS_MIN:
            continue
        tw, th = median(r["w"] for r in g), median(r["h"] for r in g)
        if tw <= 0 or th <= 0:
            continue
        at = {tile_place(r, tw, th) for r in g}
        if sum(1 for r in g if beside_tile(tile_place(r, tw, th), at)) < _TILES_TOUCH * len(g):
            continue
        if not on_lattice(g, tw, th):
            continue
        # one block per heat map: the tiles clipped alike (two matrices
        # side by side, 2308.04785-006, are two maps, each in its own axes)
        # (a clip round one tile alone is that tile's own, no map's: base
        # R's image() through cairo_pdf clips each cell to itself - pdf-
        # stress case 32638aae217e's 3 x 3 map, nine blocks of one)
        blocks = {}
        for r in g:
            c = r["path"].clip
            if c and c[2] - c[0] <= _OWN_CLIP * tw and c[3] - c[1] <= _OWN_CLIP * th:
                c = None
            blocks.setdefault(tuple(round(v, 1) for v in c) if c else None, []).append(r)
        # (and by touching: tiles more than half a tile apart are two maps,
        # rationality-handbook-244's tables side by side, not clipped)
        split = []
        for b in blocks.values():
            for grp in touching_groups([r["box"] + (k,) for k, r in enumerate(b)], _TILE_APART * min(tw, th)):
                split.append([b[q[4]] for q in grp])
        out += [_uneven_columns(b, rects, tw, th) for b in split if len(b) >= _TILES_MIN or _full_grid(b, tw, th, coloured=True)]
    return out


_COLUMN_FRAC = 0.25  # a spreadsheet column's cells up to a quarter wider or narrower (3030207.3030221-007)
ABUT_PT = 0.5       # side by side with a tile of the block within 0.5 pt


def _uneven_columns(block: list[RectPart], rects: list[RectPart], tw: float, th: float) -> list[RectPart]:
    """A block of tiles with the cells of columns a little wider or
    narrower (a spreadsheet's column widths: 3030207.3030221-007's "remove
    1M" column 5.3 pt wide, "copy 100" 6.8, the others 6.1): rectangles of
    the tiles' height (5%), up to a quarter wider or narrower, side by side
    with a tile of the block on its row (within 0.5 pt), added until none
    is left - and the cells of the tiles' own size beyond them, cut off
    from the block by the odd column (its "copy" columns)."""
    y0 = min(r["box"][1] for r in block) - ABUT_PT
    y1 = max(r["box"][3] for r in block) + ABUT_PT
    have = {id(r) for r in block}
    # (on the block's rows, anywhere along them: each joins only beside a
    # cell already in)
    odd = [r for r in rects if id(r) not in have and y0 <= r["cy"] <= y1 and
           abs(r["h"] - th) <= _TILE_SAME * th and abs(r["w"] - tw) <= _COLUMN_FRAC * tw]
    if not odd:
        return block
    out = list(block)
    rows: dict[int, list[RectPart]] = {}
    for r in out:
        rows.setdefault(round(r["cy"] / th), []).append(r)
    grew = True
    while odd and grew:
        grew = False
        for r in list(odd):
            row = rows.get(round(r["cy"] / th), [])
            if any(abs(t["cy"] - r["cy"]) <= ABUT_PT and
                   min(abs(t["box"][0] - r["box"][2]), abs(t["box"][2] - r["box"][0])) <= ABUT_PT for t in row):
                out.append(r)
                row.append(r)
                rows[round(r["cy"] / th)] = row
                odd.remove(r)
                grew = True
    return out


_TOUCH_SPAN_CELLS = 16  # ESEUR page 30: a box over more than 16 grid cells is compared with every box
_TOUCH_LATTICE_MAX = 64  # (ESEUR page 30: one holding more than 64 lattice points is not joined by them)


def touching_groups(boxes: Sequence[_B], gap: float) -> list[list[_B]]:
    """Boxes (x0, y0, x1, y1, ...) in groups that touch, or face each other
    across a gap of `gap` pt at most (each group in the boxes' order, the
    groups in the order of their first box).
    Two tables of cells side by side are two groups (rationality-handbook-
    244: two heat maps, and two tiled backgrounds, 129 pt apart)."""
    if len(boxes) < 2:
        return [list(boxes)]
    sets = DisjointSets(len(boxes))

    def near(a: _B, c: _B) -> bool:
        return c[0] - a[2] <= gap and a[0] - c[2] <= gap and c[1] - a[3] <= gap and a[1] - c[3] <= gap

    # (a grid of cells as large as the middle box: sized by the largest
    # box, one box as large as ESEUR page 30's diagram put its 189 000
    # little boxes in one cell, compared pair by pair.  A box over more
    # than _TOUCH_SPAN_CELLS cells is compared with every box.)
    sides = sorted(max(b[2] - b[0], b[3] - b[1]) for b in boxes)
    mid = sides[len(sides) // 2]
    size = max(mid + gap, 1e-3)
    # (first, boxes holding one point of a lattice, grown by half the gap,
    # touch: joined at once.  Overlapping boxes packed many to a cell,
    # page 30's, then need no comparing.)
    step = max(0.5 * max(mid, gap), 1e-3)
    h = 0.5 * gap
    first: dict[tuple[int, int], int] = {}
    for i, b in enumerate(boxes):
        x0, x1 = math.ceil((b[0] - h) / step), math.floor((b[2] + h) / step)
        y0, y1 = math.ceil((b[1] - h) / step), math.floor((b[3] + h) / step)
        if (x1 - x0 + 1) * (y1 - y0 + 1) > _TOUCH_LATTICE_MAX:
            continue
        for px in range(x0, x1 + 1):
            for py in range(y0, y1 + 1):
                k = first.setdefault((px, py), i)
                if k != i:
                    sets.union(min(i, k), max(i, k))
    cells: dict[tuple[int, int], list[int]] = {}
    big: list[int] = []
    for i, b in enumerate(boxes):
        x0, x1 = int((b[0] - gap) // size), int((b[2] + gap) // size)
        y0, y1 = int((b[1] - gap) // size), int((b[3] + gap) // size)
        if (x1 - x0 + 1) * (y1 - y0 + 1) > _TOUCH_SPAN_CELLS:
            big.append(i)
            continue
        for cx in range(x0, x1 + 1):
            for cy in range(y0, y1 + 1):
                cells.setdefault((cx, cy), []).append(i)
    for members in cells.values():
        # (a cell's members by their set: only boxes of two sets compared,
        # up to the first pair that touch)
        by_set: dict[int, list[int]] = {}
        for i in members:
            by_set.setdefault(sets.find(i), []).append(i)
        groups = list(by_set.values())
        for x in range(len(groups)):
            for y in range(x + 1, len(groups)):
                gx, gy = groups[x], groups[y]
                if sets.find(gx[0]) == sets.find(gy[0]):
                    continue
                if any(near(boxes[i], boxes[j]) for i in gx for j in gy):
                    sets.union(min(gx[0], gy[0]), max(gx[0], gy[0]))
    for i in big:
        a = boxes[i]
        for j in range(len(boxes)):
            if j != i and near(a, boxes[j]) and sets.find(i) != sets.find(j):
                sets.union(min(i, j), max(i, j))
    return [[boxes[i] for i in group] for group in sets.groups()]


def _full_grid(block: list[RectPart], tw: float, th: float, coloured: bool = False) -> bool:
    """Are the tiles a grid - every place of rows x columns filled, or half
    of them or more in a staircase (_staircase) - (3 x 3 or more), each tile edge to edge with the next (within 5%),
    in three colours or more?  A small heat map (2602.04824v1-010: seaborn's
    5 x 5 maps of answers, 25 tiles each) is a heat map all the same, and so
    is a triangular one (ICSE24_Extrapolation-007's maps of 33 cells in 6 x
    9 places, 61%: the user asked for half, not every place).  `coloured`:
    the tiles of its size on the page are in three colours or more already
    (ICSE24_Extrapolation-007's freetype2 map, every cell one colour, beside
    maps of many)."""
    places = {tile_place(r, tw, th) for r in block}
    xs, ys = {q[0] for q in places}, {q[1] for q in places}
    if len(xs) < _GRID_SIDE_MIN or len(ys) < _GRID_SIDE_MIN or len(places) < _GRID_FILLED * len(xs) * len(ys) or \
            len(places) != len(block):
        return False
    if len(places) < len(xs) * len(ys) and not _staircase(places):
        return False
    if not coloured and len({r["path"].fill_rgb for r in block}) < _TILE_COLOURS_MIN:
        return False
    cx = sorted({round(r["cx"], 2) for r in block})
    cy = sorted({round(r["cy"], 2) for r in block})
    return len(cx) == len(xs) and len(cy) == len(ys) and \
        all(abs((b - a) - tw) <= _TILE_SAME * tw for a, b in zip(cx, cx[1:])) and \
        all(abs((b - a) - th) <= _TILE_SAME * th for a, b in zip(cy, cy[1:]))


def _staircase(places: set[Point]) -> bool:
    """Do the filled places of a grid not full make a triangle, a staircase:
    each row's places one unbroken run from a common first column, or to a
    common last one (ICSE24_Extrapolation-007's maps, 6, 6, 5, 5, 4, 3, 2,
    1, 1 cells from the left)?  Scattered cells are none: 2308.04785-006's
    correlation matrices, only the strong correlations drawn."""
    rows: dict[float, list[float]] = {}
    for x, y in places:
        rows.setdefault(y, []).append(x)
    lo = min(x for x, _ in places)
    hi = max(x for x, _ in places)
    runs = [sorted(r) for r in rows.values()]
    # (places are counted in quarter tiles: one tile on is round(1 / _TILE_GRID) on)
    step = round(1 / _TILE_GRID)
    if not all(abs((r[-1] - r[0]) - step * (len(r) - 1)) <= 1 for r in runs):
        return False
    return all(r[0] == lo for r in runs) or all(r[-1] == hi for r in runs)


_NO_RECTS: tuple[RectPart, ...] = ()


_NO_RINGS: tuple[Box, ...] = ()


def _path_parts(p: Path) -> tuple[Sequence[Box], Sequence[RectPart]]:
    """One path's own parts: the boxes of the rectangle outlines it draws
    as filled bands (rings), or else its upright rectangles (one shared
    empty tuple for none: most paths of a big page have none)."""
    if p.fill and not p.stroke:
        ring = ring_box(p)
        if ring is not None:
            return (ring,), _NO_RECTS
        rings = paired_rings(p)
        if rings:
            return rings, _NO_RECTS
    return _NO_RINGS, _upright_rects(p)


def _upright_rects(p: Path) -> Sequence[RectPart]:
    """A path's upright rectangles (the shared empty tuple for none)."""
    rects: list[RectPart] | None = None
    for sp in p.subpaths:
        b = upright_rect(sp)
        if b is None:
            continue
        if rects is None:
            rects = []
        rects.append({"box": b, "sp": sp, "w": b[2] - b[0], "h": b[3] - b[1],
                      "cx": (b[0] + b[2]) / 2, "cy": (b[1] + b[3]) / 2, "path": p,
                      "filled": bool(p.fill) and p.fill_rgb is not None,
                      "fill": p.fill_rgb if p.fill else None,
                      "stroked": bool(p.stroke)})
    return rects if rects is not None else _NO_RECTS


def parts_of(page: Page, debug: bool = False) -> Parts:
    """The page's catalogue, built once (page.index) from the drawn paths."""
    assert page.drawn is not None, "the page is drawn before its parts are read"
    paths = page.drawn.paths

    def build() -> Parts:
        # (the same paths in a new list - the normalisation stage's steps
        # return new lists - keep the catalogue made for them: 460-201's
        # 150 000 paths were catalogued twice, 2.9 s)
        prev = page.index.last("parts", Parts)
        if prev is not None and prev.same_paths(paths):
            prev.paths = paths
            return prev
        parts = Parts(paths, reuse=prev)
        if debug or getattr(page, "debug", False):
            print(f"[debug] page {page.number} parts: {parts.describe()}", file=sys.stderr)
        return parts
    return page.index.get("parts", paths, build)


def filled_rects(page: Page) -> list[RectPart]:
    """The page's rectangles filled with a colour: bar candidates for the
    axis steps that read an axis from bars (bar_feet, bare_bars,
    legend_categories)."""
    return [r for r in parts_of(page).rects if r["filled"] and r["path"].fill_rgb is not None]


def _corners_box(r: RectPart) -> Box | None:
    """A rectangle's box from its drawn corners, to 0.01 pt (as axes reads
    them), at least 2 pt each way; None if its corners are not those of
    one upright box."""
    pts = [r["sp"].start] + r["sp"].segs.ends()
    xs = sorted({round(q[0], 2) for q in pts})
    ys = sorted({round(q[1], 2) for q in pts})
    if len(xs) != 2 or len(ys) != 2:
        return None
    b2 = (xs[0], ys[0], xs[1], ys[1])
    return b2 if b2[2] - b2[0] >= 2 and b2[3] - b2[1] >= 2 else None


def untiled(paths: list[Path], page: Page) -> list[Path]:
    """The paths less the tiles of heat maps and the strokes of fill
    patterns (parts.py): no markers, no bars (gopinath2014mutations-004's
    63 504 smoothScatter tiles were each a square marker, then checked
    against every bar; heuristics-improve-precision-erroneous-010's
    cross-hatch tiles were "x" markers), and the outlines of several
    boxes drawn as filled bands (Google-consumer-workloads-data-movement-
    004's bar segments' outlines, each a black bar)."""
    tiles: AbstractSet[int] = frozenset()
    if page.drawn is not None and page.drawn.paths is paths:
        pt = parts_of(page)
        tiles = pt.tile_paths | pt.pattern_paths | pt.ring_groups
    return [p for p in paths if p.idx not in tiles] if tiles else paths
