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
               map's tiles): fifty or more filled ones, their middles
               inside their clipping boxes,
               without outline, of one size (within 5%), in three or
               more colours, half or more beside another one tile away -
               found over the whole page, whatever the graphs
  light_rects  filled rectangles in a light, not white, colour (plot
               backgrounds: seaborn, ggplot2), by colour
  frames       stroked rectangles (legend frames, plot frames)

  role(idx)    "tile", "background", "frame", "rect" or None for the path
               drawn at step idx

A heat map's tiles are neither tick marks nor axis lines
(axes.segments._page_segments leaves them out): Energy-Efficient_GPU_AllocFreqMan-
008's 24 400 tiles, 3 pt wide and 0.36 pt high, were read as strokes
converted to thin rectangles - 24 400 tick candidates making false axes
along every column of the map - and BehavioralNetworkScience-319's grids
of coloured squares as thousands of tick groups.

Built on first use through the page's index (page.index), keyed by the
paths it was built from: parts_of(page).  `--debug` reports what it holds.
"""

import sys

from .geometry import median

_TILES_MIN = 50        # a heat map has 50 tiles or more
_TILE_COLOURS_MIN = 3  # of 3 colours or more
_TILE_SAME = 0.05      # tiles of one size within 5%
_TILE_GRID = 0.25      # tile places to a quarter of a tile
_TILES_TOUCH = 0.5     # half the tiles touch a neighbour
_LIGHT_MIN = 0.75      # a light colour: every channel 0.75 or more
_LIGHT_MAX = 0.995     # and not white


def upright_rect(sp):
    """(x0, y0, x1, y1) of a subpath that is an upright rectangle (3 or 4
    straight segments, two x and two y values to 0.001 pt), else None."""
    segs = sp["segs"]
    if len(segs) not in (3, 4) or any(s[0] != "l" for s in segs):
        return None
    pts = [sp["start"]] + [s[-1] for s in segs]
    xs, ys = sorted({round(q[0], 3) for q in pts}), sorted({round(q[1], 3) for q in pts})
    if len(xs) != 2 or len(ys) != 2:
        return None
    return xs[0], ys[0], xs[1], ys[1]


class Parts:
    """The catalogue of one page's paths (see the module's docstring)."""

    def __init__(self, paths):
        self.paths = paths
        self.rects = []
        for p in paths:
            if not (p["fill"] or p["stroke"]):
                continue
            for sp in p["subpaths"]:
                b = upright_rect(sp)
                if b is None:
                    continue
                pts = [sp["start"]] + [sg[-1] for sg in sp["segs"]]
                self.rects.append({"box": b, "pts": pts, "w": b[2] - b[0], "h": b[3] - b[1],
                                   "cx": (b[0] + b[2]) / 2, "cy": (b[1] + b[3]) / 2, "path": p,
                                   "filled": bool(p["fill"]) and p.get("fill_rgb") is not None,
                                   "stroked": bool(p["stroke"])})
        self.tiles = _tile_blocks([r for r in self.rects if r["filled"] and not r["stroked"] and _shown(r)])
        self.tile_paths = {r["path"]["idx"] for block in self.tiles for r in block}
        # each heat map's outline: the box of its tiles (its frame's sides)
        self.tile_boxes = [(min(r["box"][0] for r in b), min(r["box"][1] for r in b),
                            max(r["box"][2] for r in b), max(r["box"][3] for r in b)) for b in self.tiles]
        self.light_rects = {}
        light = set()
        for r in self.rects:
            rgb = r["path"].get("fill_rgb")
            if r["filled"] and not r["stroked"] and _LIGHT_MIN <= min(rgb) <= _LIGHT_MAX and \
                    r["path"]["idx"] not in self.tile_paths:
                light.add(r["path"]["idx"])
                # (to 0.01 pt from the drawn corners, as axes reads them)
                xs = sorted({round(q[0], 2) for q in r["pts"]})
                ys = sorted({round(q[1], 2) for q in r["pts"]})
                if len(xs) != 2 or len(ys) != 2:
                    continue
                b2 = (xs[0], ys[0], xs[1], ys[1])
                if b2[2] - b2[0] >= 2 and b2[3] - b2[1] >= 2:
                    self.light_rects.setdefault(tuple(round(c, 2) for c in rgb), []).append(b2)
        self.frames = [r for r in self.rects if r["stroked"] and len(r["path"]["subpaths"]) == 1]
        self._roles = {}
        for r in self.rects:
            self._roles.setdefault(r["path"]["idx"], "rect")
        for r in self.frames:
            self._roles[r["path"]["idx"]] = "frame"
        for idx in light:
            self._roles[idx] = "background"
        for idx in self.tile_paths:
            self._roles[idx] = "tile"

    def role(self, idx):
        """The role of the path drawn at step idx: "tile", "background",
        "frame", "rect" or None."""
        return self._roles.get(idx)

    def describe(self):
        """One line for --debug."""
        return "%d rectangles, %d tiles in %d heat map(s), %d light blocks, %d frames" % (
            len(self.rects), sum(len(b) for b in self.tiles), len(self.tiles),
            sum(len(v) for v in self.light_rects.values()), len(self.frames))


def _shown(r):
    """Is the rectangle's middle inside its clipping box?  (The bars of a
    log chart reach far below the plot, their feet at 0, clipped at its
    foot: 2401.16279-023's 74 bars, nearly of one size, are no tiles.)"""
    c = r["path"].get("clip")
    return not c or (c[0] <= r["cx"] <= c[2] and c[1] <= r["cy"] <= c[3])


def _tile_blocks(rects):
    """The heat maps' tiles among filled unoutlined rectangles: groups of
    one size (within 5%) of fifty or more, in three or more colours, half
    of them or more beside another one tile away (the dots of dotted grid
    lines stand apart: 2355585.2355594-006), split into blocks by their
    clipping box (fifty or more each).  Returns [[rect]]."""
    if len(rects) < _TILES_MIN:
        return []
    groups = []
    for r in sorted(rects, key=lambda r: (r["w"], r["h"])):
        for g in groups:
            w0, h0 = g[0]["w"], g[0]["h"]
            if abs(r["w"] - w0) <= _TILE_SAME * w0 and abs(r["h"] - h0) <= _TILE_SAME * h0:
                g.append(r)
                break
        else:
            groups.append([r])
    out = []
    for g in groups:
        if len(g) < _TILES_MIN or len({r["path"]["fill_rgb"] for r in g}) < _TILE_COLOURS_MIN:
            continue
        tw, th = median(r["w"] for r in g), median(r["h"] for r in g)
        if tw <= 0 or th <= 0:
            continue
        at = {(round(r["cx"] / (_TILE_GRID * tw)), round(r["cy"] / (_TILE_GRID * th))) for r in g}

        def touching(r):
            kx, ky = round(r["cx"] / (_TILE_GRID * tw)), round(r["cy"] / (_TILE_GRID * th))
            return any((kx + dx, ky + dy) in at for dx, dy in
                       ((4, 0), (-4, 0), (0, 4), (0, -4), (3, 0), (5, 0), (-3, 0), (-5, 0),
                        (0, 3), (0, 5), (0, -3), (0, -5)))
        if sum(1 for r in g if touching(r)) < _TILES_TOUCH * len(g):
            continue
        # one block per heat map: the tiles clipped alike (two matrices
        # side by side, 2308.04785-006, are two maps, each in its own axes)
        blocks = {}
        for r in g:
            c = r["path"].get("clip")
            blocks.setdefault(tuple(round(v, 1) for v in c) if c else None, []).append(r)
        out += [b for b in blocks.values() if len(b) >= _TILES_MIN]
    return out


def parts_of(page, debug=False):
    """The page's catalogue, built once (page.index) from the drawn paths."""
    paths = page.drawn.paths

    def build():
        parts = Parts(paths)
        if debug or getattr(page, "debug", False):
            print("[debug] page %d parts: %s" % (page.number, parts.describe()), file=sys.stderr)
        return parts
    return page.index.get("parts", paths, build)
