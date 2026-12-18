"""Filters judged from the drawn shapes alone: dots hidden in a line of
their own colour, bits covered by a later marker, one-off specks, outline
rings and highlight circles drawn round a point, marker faces drawn under
their outlines, white halos drawn under markers, boxes round a point,
arrowheads, lone turned shapes.
"""

from __future__ import annotations

import collections
import math
from collections.abc import Iterator, Sequence
from typing import Callable

from ...geometry import (
    box_of,
    flatten_subpath,
    median,
    single_line,
    subpath_bbox,
    vertices,
)
from ...model import RGB, Box, Path, Point, Symbol
from ...parts import upright_rect
from ...spatial import BoxGrid, PointGrid

_HIDDEN_CELL_PT = 5.0          # line segments filed in cells of 5 pt
_HIDDEN_MIN_LINE_PT = 0.5      # only lines 0.5 pt wide or more hide dots
_HIDDEN_DOT_WIDTHS = 1.3       # a hidden dot is at most 1.3 line widths across
_HIDDEN_DOT_PT = 0.05          # plus 0.05 pt
_HIDDEN_ON_LINE_WIDTHS = 0.25  # its centre within a quarter of a width of the line
_HIDDEN_KIND_FRAC = 0.5        # dropped when half the dots of their kind are so hidden


_HALO_WHITE = 0.95             # a halo's fill: every channel 0.95 or more
_HALO_CENTRE_FRAC = 0.05       # the marker's centre within 5% of the halo's size of its own
_HALO_SIZE_MIN = 0.3           # the marker 0.3 to 0.95 of the halo's size
_HALO_SIZE_MAX = 0.95
_HALO_STEPS = 2                # drawn within 2 drawing steps after it


def drop_marker_halos(symbols: list[Symbol]) -> list[Symbol]:
    """A white filled shape drawn just before a smaller filled marker of
    its shape in another colour, on the same centre, is the marker's halo,
    not a point (pdf-stress seed 6 bundle, 0925ca372d63: gnuplot's
    PostScript draws a white disc 1.6 pt across under each blue one of
    1.05 pt, every point reported twice)."""
    if len(symbols) < 2:
        return symbols
    grid: dict[tuple[int, int], list[Symbol]] = collections.defaultdict(list)
    for s in symbols:
        if s.get("filled") and s.get("rgb") is not None:
            grid[(int(s["cx"]), int(s["cy"]))].append(s)
    halos: set[int] = set()
    for s in symbols:
        rgb = s.get("rgb")
        if not s.get("filled") or rgb is None or min(rgb) < _HALO_WHITE:
            continue
        cx, cy, size = s["cx"], s["cy"], s["size"]
        near = _HALO_CENTRE_FRAC * size
        for gx in (int(cx) - 1, int(cx), int(cx) + 1):
            for gy in (int(cy) - 1, int(cy), int(cy) + 1):
                for t in grid.get((gx, gy), ()):
                    trgb = t.get("rgb")
                    if t is s or t["shape"] != s["shape"] or trgb is None or min(trgb) >= _HALO_WHITE:
                        continue
                    if abs(t["cx"] - cx) <= near and abs(t["cy"] - cy) <= near and \
                            _HALO_SIZE_MIN * size <= t["size"] <= _HALO_SIZE_MAX * size and \
                            0 < (t.get("idx") or 0) - (s.get("idx") or 0) <= _HALO_STEPS:
                        halos.add(id(s))
    return [s for s in symbols if id(s) not in halos] if halos else symbols


def drop_hidden_dots(symbols: list[Symbol], paths: list[Path]) -> list[Symbol]:
    """Dots hardly wider than a line of their colour drawn through them
    (at most 1.3 times its width: points at the vertices of a model curve,
    the curve drawn about as thick as they are) cannot be told from the
    line: they are not data points.  Only when they are at least half the
    filled circles of their colour and size: those are the curve's
    vertices.  A few of a scatter's dots that happen to lie under the
    smooth drawn through it are data (monotonicity-025: 194 of 9 928 Stata
    dots under the lowess curves, 17 of graph 1's 1 638)."""
    cell = _HIDDEN_CELL_PT
    # (only lines wide enough to hide the smallest filled circle of their
    # colour are filed: 16016-064's 34 468 stacked percentile dots, each
    # outlined in its own colour, otherwise compared every dot with every
    # outline in its cell)
    smallest = {}
    for s in symbols:
        if s["filled"] and s["shape"] == "circle":
            smallest[s["rgb"]] = min(smallest.get(s["rgb"], s["size"]), s["size"])
    segs = {}                            # (colour, cell) -> [(p, q, half width)]
    for p in paths:
        lw = (p.style or (None,))[0]
        if not p.stroke or not lw or lw < _HIDDEN_MIN_LINE_PT or p.stroke_rgb is None:
            continue
        if p.stroke_rgb not in smallest or smallest[p.stroke_rgb] > _HIDDEN_DOT_WIDTHS * lw + _HIDDEN_DOT_PT:
            continue
        for sp in p.subpaths:
            pts = flatten_subpath(sp)
            for a, b in zip(pts, pts[1:]):
                for gx in range(int(min(a[0], b[0]) // cell), int(max(a[0], b[0]) // cell) + 1):
                    for gy in range(int(min(a[1], b[1]) // cell), int(max(a[1], b[1]) // cell) + 1):
                        segs.setdefault((p.stroke_rgb, gx, gy), []).append((a, b, lw))
    if not segs:
        return symbols

    memo = {}                            # stacked copies of a dot share one answer

    def hidden(s: Symbol) -> bool:
        if not s["filled"] or s["shape"] != "circle":
            return False
        k = (s["rgb"], s["cx"], s["cy"], s["size"])
        if k not in memo:
            memo[k] = on_line(s)
        return memo[k]

    def on_line(s: Symbol) -> bool:
        for a, b, lw in segs.get((s["rgb"], int(s["cx"] // cell), int(s["cy"] // cell)), ()):
            if s["size"] > _HIDDEN_DOT_WIDTHS * lw + _HIDDEN_DOT_PT:
                continue
            dx, dy = b[0] - a[0], b[1] - a[1]
            L2 = dx * dx + dy * dy
            t = 0.0 if L2 == 0 else max(0.0, min(1.0, ((s["cx"] - a[0]) * dx + (s["cy"] - a[1]) * dy) / L2))
            if math.hypot(a[0] + t * dx - s["cx"], a[1] + t * dy - s["cy"]) <= _HIDDEN_ON_LINE_WIDTHS * lw:
                return True
        return False
    gone = [s for s in symbols if hidden(s)]
    if not gone:
        return symbols
    kind: Callable[[Symbol], tuple] = lambda s: (s["rgb"], round(s["size"], 2))
    total = collections.Counter(kind(s) for s in symbols if s["filled"] and s["shape"] == "circle")
    under = collections.Counter(kind(s) for s in gone)
    drop = {id(s) for s in gone if under[kind(s)] >= _HIDDEN_KIND_FRAC * total[kind(s)]}
    return [s for s in symbols if id(s) not in drop]


_COVER_MAX_PT = 20        # an opaque marker that covers bits is at most 20 pt
_BIT_MAX_FRAC = 0.4       # a covered bit is at most 0.4 times the biggest (and its cover's) size
_COVER_CELL_MIN_PT = 0.5  # covers filed in cells of their median size, at least 0.5 pt
_SQUARE_INSCRIBED = 0.95  # a square cover's inner radius: 0.95 of its half side


def drop_covered_bits(symbols: list[Symbol], paths: list[Path]) -> list[Symbol]:
    """Small shapes painted before an opaque filled marker that covers them
    entirely (pieces of error bars traced from a bitmap, under the points
    drawn over them) are not seen and are no data points.  Only shapes at
    most 0.4 times the covering marker's size count: a duplicate point
    under an equal marker is still reported."""
    opaque = {p.idx for p in paths if p.opaque}
    covers = [s for s in symbols if s["filled"] and s.get("idx") in opaque and 0 < s["size"] <= _COVER_MAX_PT]
    if not covers:
        return symbols
    biggest = max(c["size"] for c in covers)
    if not any(s["size"] <= _BIT_MAX_FRAC * biggest for s in symbols):
        return symbols
    # of a stack of identical covers only the last painted one matters
    last = {}
    for c in covers:
        k = (c["shape"], round(c["cx"], 2), round(c["cy"], 2), round(c["size"], 2))
        if k not in last or c["idx"] > last[k]["idx"]:
            last[k] = c
    covers = list(last.values())
    grid = BoxGrid(max(median(c["size"] for c in covers), _COVER_CELL_MIN_PT))
    for c in covers:
        r = c["size"] / 2
        grid.add(id(c), (c["cx"] - r, c["cy"] - r, c["cx"] + r, c["cy"] + r))
    by_id = {id(c): c for c in covers}

    def covered(s: Symbol) -> bool:
        if s["size"] > _BIT_MAX_FRAC * biggest:
            return False
        r = s["size"] / 2
        for k in grid.near((s["cx"] - r, s["cy"] - r, s["cx"] + r, s["cy"] + r)):
            c = by_id[k]
            if c is s or c["idx"] <= s.get("idx", -1) or s["size"] > _BIT_MAX_FRAC * c["size"]:
                continue
            R = c["size"] / 2 if c["shape"] == "circle" else c["size"] / 2 * _SQUARE_INSCRIBED
            if math.hypot(s["cx"] - c["cx"], s["cy"] - c["cy"]) + r <= R:
                return True
        return False
    return [s for s in symbols if not covered(s)]


_SPECK_PAGE_MIN = 100     # only on pages of 100 markers or more
_SPECK_MAX_FRAC = 0.35    # a speck is under 0.35 of the median size
_SPECK_RARE_MIN = 2       # of a look seen at most twice
_SPECK_RARE_FRAC = 0.005  # or on 0.5% of the markers
_SPECKS_MAX_FRAC = 0.02   # more than 2% such shapes are a series, not specks


def drop_specks(symbols: list[Symbol]) -> list[Symbol]:
    """On a page of many markers, a few tiny one-off shapes - each far
    smaller than the markers and of a shape and colour seen only a few
    times on the page (at most twice, or 0.5% of the markers: specks of a
    figure traced from a bitmap) - are no data points.  A
    series of small dots repeats its look and is kept."""
    if len(symbols) < _SPECK_PAGE_MIN:
        return symbols
    typical = median(s["size"] for s in symbols)
    small = [s for s in symbols if s["size"] < _SPECK_MAX_FRAC * typical]
    if not small:
        return symbols
    looks = collections.Counter((s["shape"], s["filled"], s["rgb"]) for s in symbols)
    rare = max(_SPECK_RARE_MIN, _SPECK_RARE_FRAC * len(symbols))
    specks = {id(s) for s in small if looks[(s["shape"], s["filled"], s["rgb"])] <= rare}
    if len(specks) > _SPECKS_MAX_FRAC * len(symbols):
        return symbols
    return [s for s in symbols if id(s) not in specks]


_RING_CENTRE_SIZES = 0.15    # a ring and its body share a centre within 0.15 of the ring's size
_BODY_MIN_SIZES = 0.5        # the body is 0.5 to 1.2 times the ring's size
_BODY_MAX_SIZES = 1.2        # (the biggest body, in ring sizes)
_RING_BODY_MIN_SIZES = 0.75  # (a ring right after its body: 0.75 of its size or more)
_RING_INNER_MIN_SIZES = 0.8  # an inner disc of the ring's colour is 0.8 of its size or more
_HIGHLIGHT_BIGGER = 1.02     # a highlight over a marker: 2% bigger or more


_DOTS_MIN = 8             # a dotted outline: 8 small squares or more in one path
_DOT_MAX_PT = 2.0         # each 2 pt across at most
_DOT_SAME_PT = 0.1        # all of one size, within 0.1 pt
_DOT_SQUARE = 0.1         # square within 10%
_DOTTED_MAX_PT = 40.0     # round a filled shape drawn just before, 40 pt across at most
_DOT_SHAPE_FRAC = 0.25    # the dots under a quarter of its smaller side
_RING_LO, _RING_HI = 0.6, 1.6  # each dot 0.6 to 1.6 of the way from its middle to its edge


def drop_dotted_outlines(symbols: list[Symbol], paths: list[Path]) -> list[Symbol]:
    """A filled shape's dotted outline, drawn as small filled squares in the
    next path, ringing it (eight or more of one size, each 0.6 to 1.6 of
    the way from the shape's middle to its edge, on every side of it), is
    no data: neither the dots nor the shape (ITRS_2011ExecSum-031: a 12 pt
    yellow burst over the plot, ringed by 16 black squares of 1.5 pt, read
    as points of the black 2005 series).  A series' markers in one path
    lie along their curve, not round the shape before them."""
    by_idx = {p.idx: p for p in paths}
    gone: set[int] = set()
    for p in paths:
        if not p.fill or p.stroke or len(p.subpaths) < _DOTS_MIN:
            continue
        dots = [box_of(sp) for sp in p.subpaths]
        if any(b is None for b in dots):
            continue
        boxes = [b for b in dots if b is not None]
        sides = [max(b[2] - b[0], b[3] - b[1]) for b in boxes]
        if max(sides) > _DOT_MAX_PT or max(sides) - min(sides) > _DOT_SAME_PT or \
                any(abs((b[2] - b[0]) - (b[3] - b[1])) > _DOT_SQUARE * sd for b, sd in zip(boxes, sides)):
            continue
        prev = by_idx.get(p.idx - 1)
        if prev is None or not prev.fill or not prev.subpaths:
            continue
        bbs = [subpath_bbox(sp) for sp in prev.subpaths]
        sx0, sy0 = min(b[0] for b in bbs), min(b[1] for b in bbs)
        sx1, sy1 = max(b[2] for b in bbs), max(b[3] for b in bbs)
        hw, hh = (sx1 - sx0) / 2, (sy1 - sy0) / 2
        if min(hw, hh) <= 0 or 2 * max(hw, hh) > _DOTTED_MAX_PT or max(sides) >= _DOT_SHAPE_FRAC * 2 * min(hw, hh):
            continue
        mx, my = (sx0 + sx1) / 2, (sy0 + sy1) / 2
        quads = set()
        ok = True
        for b in boxes:
            dx, dy = ((b[0] + b[2]) / 2 - mx) / hw, ((b[1] + b[3]) / 2 - my) / hh
            if not _RING_LO <= math.hypot(dx, dy) <= _RING_HI:
                ok = False
                break
            quads.add((dx > 0, dy > 0))
        if ok and len(quads) == 4:
            gone.update((p.idx, prev.idx))
    return [s for s in symbols if s.get("idx") not in gone] if gone else symbols


def drop_outline_rings(symbols: list[Symbol]) -> list[Symbol]:
    """A marker's outline drawn as a filled ring right after its filled
    body (or stroked just before it, ccd7235919f9) (a stroke converted to an outline: ggplot2 points through some
    converters) is found as an open circle round a filled one: the same
    colour, the same centre, a little bigger, painted next.  Drop the ring.
    A ring of another colour painted directly after a body that nearly
    fills it is the border of a filled point (ggplot2's shape 21: coloured
    inside, black border) and is dropped too.  So is a filled marker of the
    same shape but another look painted directly over a filled marker,
    a little bigger (up to 1.25 times) and on the same centre: it
    highlights that point (a blue dot under a white circle with a blue
    outline), which keeps its own series.  (A marker as big as the one
    under it - within 2% - is a point of its own, close to the other:
    2411.16433v1-066's triangles of two series, 0.3 pt apart.)"""
    filled, filled_any, rings = {}, {}, {}
    for s in symbols:
        if not s["filled"] and s["shape"] == "circle" and s.get("idx") is not None:
            rings.setdefault(s["idx"], []).append(s)
        if s["filled"] and s.get("idx") is not None:
            filled_any.setdefault(s["idx"], []).append(s)
            if s["shape"] == "circle":
                filled.setdefault(s["idx"], []).append(s)
    white_faces = set()
    out = []
    for s in symbols:
        if not s["filled"] and s["shape"] == "circle" and s.get("idx") is not None:
            # (three steps back when the step before is a ring on the same
            # centre, and the ring's inner edge a little inside the body:
            # 2020.01.30.927558.full-012 fills a disc, strokes it, fills its
            # outline as a ring and strokes that too, leaving two circles,
            # 0.9 and 1.1 times the disc; an open circle three steps after a
            # filled one with no ring between is a point of its own,
            # horowitz2014-004)
            chain = any(math.hypot(o["cx"] - s["cx"], o["cy"] - s["cy"]) < _RING_CENTRE_SIZES * s["size"]
                        for o in rings.get(s["idx"] - 1, ()))
            body = [f for d in ((1, 2, 3) if chain else (1, 2)) for f in filled.get(s["idx"] - d, ())
                    if ((f["rgb"] == s["rgb"] and _BODY_MIN_SIZES * s["size"] <= f["size"] <= _BODY_MAX_SIZES * s["size"]) or
                        (d == 1 and s.get("ring") and _RING_BODY_MIN_SIZES * s["size"] <= f["size"] <= s["size"]))
                    and math.hypot(f["cx"] - s["cx"], f["cy"] - s["cy"]) < _RING_CENTRE_SIZES * s["size"]]
            # (or a filled body of its colour painted just after it, up to
            # three steps on: Octave's qt toolkit strokes each marker's
            # outline, then draws its error bar, then fills it - pdf-stress
            # bundle of 2026-12-15, seed 2, ccd7235919f9)
            if not body and any(f["rgb"] == s["rgb"] and _BODY_MIN_SIZES * s["size"] <= f["size"] <= _BODY_MAX_SIZES * s["size"]
                                and math.hypot(f["cx"] - s["cx"], f["cy"] - s["cy"]) < _RING_CENTRE_SIZES * s["size"]
                                for d in (1, 2, 3) for f in filled.get(s["idx"] + d, ())):
                continue
            if body:
                if s.get("ring") and all(min(f["rgb"] or (0.0,)) >= _WHITE_FACE for f in body):
                    # (a white face under a ring is no colour of the
                    # marker: the ring is the open circle seen -
                    # 1-s2.0-S2001037021003627-main's atomic and molecular
                    # media, grey and black rings over white discs)
                    white_faces.update(id(f) for f in body)
                    out.append(s)
                continue
        if s["filled"] and s.get("idx") is not None and any(
                f["shape"] == s["shape"] and (f["rgb"], f.get("outline_rgb")) != (s["rgb"], s.get("outline_rgb"))
                and _RING_INNER_MIN_SIZES * s["size"] <= f["size"] <= s["size"] / _HIGHLIGHT_BIGGER
                and math.hypot(f["cx"] - s["cx"], f["cy"] - s["cy"]) < _RING_CENTRE_SIZES * s["size"]
                for f in filled_any.get(s["idx"] - 1, ())):
            continue
        out.append(s)
    return [s for s in out if id(s) not in white_faces] if white_faces else out


_WHITE_FACE = 0.98     # a white face: every channel 0.98 or more
_HIGHLIGHT_WHITE = 0.98  # a white marker inside a ring is its face, not a highlighted point,
_FACE_FILL = 0.6         # when painted just before it and 0.6 of its size or more


_TINT_MIX_TOL = 0.08   # a pale tint: its whiteness-mix ratios agree within 0.08
_TINT_DARKER = 0.02    # a tint no darker than its base, by 0.02 in any channel
_TINT_COLOURED = 0.05  # a base colour at least 0.05 from white
_TINT_MIN_MIX = 0.3    # a tint mixes in 30% white or more


def _tint_of(light: RGB | None, base: RGB | None, tol: float = _TINT_MIX_TOL) -> bool:
    """Is colour `light` the colour `base` mixed with white (each channel
    the same fraction of the way to white, at least 0.3 of it: a face is
    plainly lighter - small dots of one colour beside bigger ones are a
    stippled drawing's, song2025rigorous-002)?"""
    if light is None or base is None:
        return False
    ts = []
    for a, b in zip(light, base):
        if a < b - _TINT_DARKER:
            return False
        if 1.0 - b > _TINT_COLOURED:
            ts.append((a - b) / (1.0 - b))
    return bool(ts) and min(ts) >= _TINT_MIN_MIX and max(ts) - min(ts) <= tol


_FACE_CELL_PT = 4.0       # marker centres filed in cells of 4 pt
_FACE_MAX_SIZES = 0.8     # a face is at most 0.8 times its marker's size
_FACE_CENTRE_SIZES = 0.2  # centred on it within 0.2 of its size
_SLIVER_MAX_SIZES = 0.3   # a sliver of a face is at most 0.3 times the size
_FACES_MIN = 3            # faces of one colour and size on whole rings: 3 or more stand for markers
_WHITE_LEVEL = 0.97       # a face this light in every channel is white (an open marker)
_LENS_MAX_SIZES = 0.45    # pieces within a ring: lenses at most 0.45 of its size
_LENS_REACH_SIZES = 0.75  # within 0.75 of its size of the face
_UNDER_MAX_SIZES = 1.1    # pieces painted before a face: at most 1.1 times its size
_UNDER_REACH_SIZES = 0.5  # within half its size of it


def drop_marker_faces(symbols: list[Symbol], paths: Sequence[Path] = ()) -> list[Symbol]:
    """A marker drawn in layers, each layer for all markers in turn
    (cheyette2024limited-011, strokes converted to outlines: a coloured
    disc, its ring, then a pale disc and annulus inside it): a smaller
    circle (at most 0.8 times the size), painted later on the centre of a
    circle, filled or open (within 0.2 of its size), in a pale tint of its
    colour (or white), is that marker's face, not another point; so is a
    sliver of a face (at most 0.3 times the size, within one size of the
    centre), cut where two markers overlap.  It is dropped; the marker
    keeps its own colour.  Copies of one size (stacked points) are never
    faces.

    Translucent markers flattened into pieces (panel (b): open rings cut
    by the lines crossing them and by each other into pieces of blended
    colours) may keep no whole ring, but their opaque faces, painted last,
    stay whole.  When three or more faces of one colour and size lie on
    whole rings, every other face like them stands for a marker of its
    own: a circle of the rings' usual size and kind, coloured by the fill
    that covers most of the pieces painted before it within the ring.  The
    small pieces (at most 0.45 of the ring's size) within 0.75 of a ring's
    size of a face (lenses where two rings overlap),
    and the circles painted before a face, centred within its ring and no
    bigger (pieces of the disc and ring under it), are no points.  A marker
    with a white face is an open marker."""
    cell = _FACE_CELL_PT
    grid = {}
    for s in symbols:
        # (the base may be a ring too: an open marker whose inside is
        # painted later, as cheyette2024limited-011's panel (b) does in white)
        if s["shape"] == "circle" and s.get("idx") is not None and s["size"] > 0:
            grid.setdefault((int(s["cx"] // cell), int(s["cy"] // cell)), []).append(s)
    if not grid:
        return symbols
    # (largest first in each cell: a face looks only at bigger circles, so
    # thousands of stacked markers of one size are never compared -
    # 2001.10488v4-56's 200 000)
    # (each cell's circles are kept by colour too, each with its place in
    # the cell, so a face skips at once the colours it is no tint of:
    # 16016-064's 34 468 stacked dots of each percentile, beside thousands
    # of rings of other colours)
    by_colour = {}
    for key, lst in grid.items():
        lst.sort(key=lambda b: -b["size"])
        cols = by_colour[key] = {}
        for pos, b in enumerate(lst):
            cols.setdefault(b["rgb"], []).append((pos, b))
    tints = {}

    def base_of(s: Symbol) -> Symbol | None:
        # (a filled disc rather than its ring, when the face lies on both;
        # of several, the first in the cell's order, largest first)
        found = None
        paint = _symbol_paint(s)
        gx, gy = int(s["cx"] // cell), int(s["cy"] // cell)
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                best_filled: tuple[int, Symbol] | None = None
                best_open: tuple[int, Symbol] | None = None
                for rgb, lst in by_colour.get((gx + dx, gy + dy), {}).items():
                    tk = (paint, rgb)
                    if tk not in tints:
                        tints[tk] = _tint_of(paint, rgb)
                    if not tints[tk]:
                        continue
                    for pos, b in lst:
                        if s["size"] > _FACE_MAX_SIZES * b["size"]:
                            break
                        d = math.hypot(b["cx"] - s["cx"], b["cy"] - s["cy"])
                        if b is not s and b["idx"] < s["idx"] and \
                                (d <= _FACE_CENTRE_SIZES * b["size"] or (s["size"] <= _SLIVER_MAX_SIZES * b["size"] and d <= b["size"])):
                            if b["filled"]:
                                if best_filled is None or pos < best_filled[0]:
                                    best_filled = (pos, b)
                                break             # (later ones of this colour come after it)
                            if best_open is None or pos < best_open[0]:
                                best_open = (pos, b)
                if best_filled is not None:
                    return best_filled[1]
                if found is None and best_open is not None:
                    found = best_open[1]
        return found
    # id(face) -> its base: (the base's identity, its size, the marker made
    # for the face or None) - a base may be shared by several faces; a
    # twin's stand-in has an identity of its own (a negative number)
    faces: dict[int, tuple[int, float, Symbol | None]] = {}
    base_symbol: dict[int, Symbol] = {}     # id(face) -> its base, found under it
    for s in symbols:
        if s["shape"] == "circle" and s.get("idx") is not None:
            b = base_of(s)
            if b is not None:
                faces[id(s)] = (id(b), b["size"], None)
                base_symbol[id(s)] = b
    # faces whose ring was flattened into pieces
    kinds = {}
    for s in symbols:
        b = base_symbol.get(id(s))
        if b is not None and s["size"] > _SLIVER_MAX_SIZES * b["size"]:
            kinds.setdefault((_symbol_paint(s), round(s["size"], 1)), []).append(b)
    made: list[Symbol] = []
    for s in symbols:
        if id(s) in faces or s["shape"] != "circle" or s.get("idx") is None:
            continue
        bases = kinds.get((_symbol_paint(s), round(s["size"], 1)))
        if not bases or len(bases) < _FACES_MIN:
            continue
        # (a face of two parts - a disc and an annulus round it, painted
        # one after the other - stands for one marker)
        twin = next((m for m in made if abs(m["idx"] - s["idx"]) <= 2 and
                     math.hypot(m["cx"] - s["cx"], m["cy"] - s["cy"]) <= _FACE_CENTRE_SIZES * m["size"]), None)
        if twin is not None:
            faces[id(s)] = (-1 - len(faces), twin["size"], None)
            continue
        size = median(b["size"] for b in bases)
        filled = sum(1 for b in bases if b["filled"]) * 2 > len(bases) and \
            not ((pr := _symbol_paint(s)) and min(pr) >= _WHITE_LEVEL)     # (white face: open)
        rgb = _ring_colour(s, size, paths)
        if rgb is None:
            continue
        m: Symbol = {**s, "size": size, "filled": filled, "rgb": rgb, "w": size, "h": size, "face_of": True}
        m.pop("outline_rgb", None)
        made.append(m)
        faces[id(s)] = (id(m), m["size"], m)
    # pieces within the ring of a face
    centres = PointGrid(cell)
    for s in symbols:
        fb = faces.get(id(s))
        # (whole faces only: a sliver of a face lies off its marker's centre)
        if fb is not None and s["size"] > _SLIVER_MAX_SIZES * fb[1]:
            centres.add((s, fb[1]), s["cx"], s["cy"])

    # (the bases of whole faces: a sliver of white may lie on any piece)
    base_ids = {faces[id(s)][0] for s in symbols
                if id(s) in faces and s["size"] > _SLIVER_MAX_SIZES * faces[id(s)][1]}
    # a marker whose face is white is an open marker (panel (b)'s rings
    # with white insides), whether its base is the ring or a disc under it
    white_faced = {faces[id(s)][0] for s in symbols
                   if id(s) in faces and (pr := _symbol_paint(s)) and min(pr) >= _WHITE_LEVEL and
                   s["size"] > _SLIVER_MAX_SIZES * faces[id(s)][1]}

    def piece(s: Symbol) -> bool:
        # a small piece near a face, or (painted before the face, on its
        # ring, no bigger than it) a piece of the ring or disc under it
        for f, z in centres.near(s["cx"], s["cy"]):
            if f is s:
                continue
            d = math.hypot(f["cx"] - s["cx"], f["cy"] - s["cy"])
            if (s["size"] <= _LENS_MAX_SIZES * z and d <= _LENS_REACH_SIZES * z) or \
                    (s["idx"] < f["idx"] and s["size"] <= _UNDER_MAX_SIZES * z and d <= _UNDER_REACH_SIZES * z):
                return True
        return False
    out = []
    for s in symbols:
        if id(s) in faces:
            made_face = faces[id(s)][2]
            if made_face is not None:
                out.append(made_face)  # the face stands for its marker
            continue
        if s["shape"] == "circle" and centres.cells and id(s) not in base_ids and piece(s):
            continue
        if id(s) in white_faced and s["filled"]:
            s = {**s, "filled": False}
            s.pop("outline_rgb", None)
        out.append(s)
    return out


def _symbol_paint(s: Symbol) -> RGB | None:
    """The colour a symbol is painted in (a ring filled in one colour may
    carry a leftover stroke colour as its own)."""
    return s.get("paint_rgb") or s["rgb"]


_RING_PIECE_MAX_SIZES = 1.2  # pieces of a ring lie within 1.2 of its size
_TINT_TOL = 0.005            # a colour no lighter than another, channel by channel, within 0.005
_GREY_SPREAD = 0.05          # a colour whose channels differ by more than 0.05 is no grey


def _ring_colour(face: Symbol, size: float, paths: Sequence[Path]) -> RGB | None:
    """The fill covering most of the pieces painted before `face` within a
    ring of `size` around it (by the area of their boxes); None if none.
    Not the face's own colour (other faces nearby), nor a darker shade of
    another colour found there (pieces where a translucent line or another
    marker lies over the ring)."""
    r = 0.5 * size
    area: dict[RGB, float] = {}
    for p in paths:
        if p.idx >= face["idx"] or not p.fill or p.fill_rgb is None:
            continue
        for sp in p.subpaths:
            if not sp.segs:
                continue
            x0, y0, x1, y1 = subpath_bbox(sp)
            if x1 - x0 > _RING_PIECE_MAX_SIZES * size or y1 - y0 > _RING_PIECE_MAX_SIZES * size:
                continue
            if math.hypot((x0 + x1) / 2 - face["cx"], (y0 + y1) / 2 - face["cy"]) > r:
                continue
            fc = p.fill_rgb                    # (not None: tested above)
            if fc != _symbol_paint(face):
                area[fc] = area.get(fc, 0.0) + (x1 - x0) * (y1 - y0)
    pure = [c for c in area
            if not any(d != c and all(a <= b + _TINT_TOL for a, b in zip(c, d)) for d in area)]
    # (the grey lines joining the points cross the rings: a grey is the
    # ring's colour only when nothing coloured is there)
    coloured = [c for c in pure if max(c) - min(c) > _GREY_SPREAD]
    pure = coloured or pure
    if not pure:
        return None
    return max(pure, key=lambda c: area.get(c, 0.0))


_HIGHLIGHT_CELL_PT = 4            # markers filed in cells of 4 pt
_HIGHLIGHT_INNER_MAX_SIZES = 0.8  # the highlighted marker is under 0.8 of the box's size
_HIGHLIGHT_CENTRE_SIZES = 0.25    # centred within a quarter of its size


def drop_highlight_boxes(symbols: list[Symbol]) -> list[Symbol]:
    """An open square or circle drawn round a smaller marker of another
    colour highlights that point (not a white disc painted just before it
    and filling most of it: that is its face); it is not a data point
    itself."""
    # grid cell -> colour -> symbols: only markers of another colour count,
    # so thousands of stacked markers of one colour are never compared
    grid = {}
    for t in symbols:
        if t["size"] > 0:
            cell = grid.setdefault((int(t["cx"] // _HIGHLIGHT_CELL_PT), int(t["cy"] // _HIGHLIGHT_CELL_PT)), {})
            cell.setdefault(t["rgb"], []).append(t)
    def highlights(s: Symbol) -> bool:
        gx, gy = int(s["cx"] // _HIGHLIGHT_CELL_PT), int(s["cy"] // _HIGHLIGHT_CELL_PT)
        r = int(_HIGHLIGHT_CENTRE_SIZES * s["size"] // _HIGHLIGHT_CELL_PT) + 1
        own, lim, cut = s["rgb"], _HIGHLIGHT_INNER_MAX_SIZES * s["size"], _HIGHLIGHT_CENTRE_SIZES * s["size"]
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                cell = grid.get((gx + dx, gy + dy))
                if not cell or (len(cell) == 1 and own in cell):
                    continue                  # empty, or only its own colour
                for rgb, ts in cell.items():
                    if rgb == own:
                        continue
                    white = rgb and min(rgb) >= _HIGHLIGHT_WHITE
                    for t in ts:
                        # (a white disc painted just before, filling most of
                        # it, is the ring's face, no point it highlights:
                        # 1-s2.0-S2001037021003627-main's black and grey
                        # rings over white discs)
                        if white and t.get("idx") is not None and s.get("idx") is not None and \
                                0 < s["idx"] - t["idx"] <= 2 and t["size"] >= _FACE_FILL * s["size"]:
                            continue
                        if t["size"] < lim and \
                                math.hypot(t["cx"] - s["cx"], t["cy"] - s["cy"]) < cut:
                            return True
        return False

    # highlight boxes are a style of their own, each around a point; open
    # markers of a series that only sometimes surround another marker
    # (means drawn over the per-generator markers at the same value) stay
    cand = [s for s in symbols
            if not s.get("filled") and s["shape"] in ("square", "circle") and s["size"] > 0]
    def style(s: Symbol) -> tuple[str, RGB | None, float]:
        return (s["shape"], s["rgb"], round(s["size"], 1))
    total, hits = collections.Counter(), collections.Counter()
    hl = set()
    memo = {}                     # stacked copies of a marker share one answer
    for s in cand:
        total[style(s)] += 1
        k = (s["rgb"], s["cx"], s["cy"], s["size"])
        if k not in memo:
            memo[k] = highlights(s)
        if memo[k]:
            hl.add(id(s))
            hits[style(s)] += 1
    return [s for s in symbols
            if not (id(s) in hl and hits[style(s)] == total[style(s)])]


_ARROW_CELL_PT = 5.0      # symbols filed in cells of 5 pt
_SHAFT_REACH_SIZES = 0.7  # a shaft starts within 0.7 of the triangle's size of its centre
_SHAFT_ANGLE_DEG = 25     # and points through its farthest corner within 25 degrees
_SHAFT_END_MIN_PT = 1.0   # no symbol at the shaft's other end: within 1 pt
_SHAFT_END_SIZES = 0.7    # or 0.7 of that symbol's size
_SHAFT_END_PT = 5         # (symbols looked for within 5 pt of the end)
_SHAFT_THIN = 4           # a shaft filled as a rectangle: 4 times as long as wide or more
_SHAFT_SLANT_FRAC = 0.45  # a slanted shaft: under 0.45 of the head's size wide,
_SHAFT_PARALLEL = 0.02    # its long sides parallel (sine of the angle between them under 0.02)
_LINE_HEAD_SIZES = 4      # an axis's arrowhead: on a straight line 4 times its size or longer (RankPseudo-RankIndependentObs-282)
_LINE_HEAD_TIP_FRAC = 0.25  # its tip within 0.25 of its size of the line's end
_LINE_HEAD_OFF_FRAC = 0.2   # its middle within 0.2 of its size of the line


FRAME_MIN_PT = 10    # a callout's frame: a stroked closed upright rectangle 10 pt across or more
_FROM_FRAME_PT = 2.5  # a slanted shaft starts on it, within 2.5 pt of its edge


def _frames(paths: list[Path]) -> list[Box]:
    """The boxes of stroked closed upright rectangles 10 pt across or
    more: the frames callouts are written in (a filled box with no stroke
    is no frame: ITRS_2011ExecSum-031's yellow notes, their borders
    dashed, the arrow from one to the 2005 triangle that point's line)."""
    out = []
    for p in paths:
        if not p.stroke:
            continue
        for sp in p.subpaths:
            b = upright_rect(sp)
            if b is not None and min(b[2] - b[0], b[3] - b[1]) >= FRAME_MIN_PT:
                out.append(b)
    return out


def _from_box(shaft: tuple[Point, Point], head: Point, frames: list[Box]) -> bool:
    """Whether a slanted shaft's free end (the one away from the head)
    lies on a frame's edge, within 2.5 pt: an arrow from a callout - a
    slanted bar ending at a marker otherwise is a line to it
    (ITRS_2011ExecSum-031's 2005 triangle)."""
    a, b = shaft
    end = a if math.dist(a, head) > math.dist(b, head) else b
    return any(f[0] - _FROM_FRAME_PT <= end[0] <= f[2] + _FROM_FRAME_PT and
               f[1] - _FROM_FRAME_PT <= end[1] <= f[3] + _FROM_FRAME_PT and
               min(abs(end[0] - f[0]), abs(end[0] - f[2]), abs(end[1] - f[1]), abs(end[1] - f[3])) <= _FROM_FRAME_PT
               for f in frames)


def _thin_shaft(q: list[Point], size: float) -> Iterator[tuple[Point, Point]]:
    """The centre line (end, end) of a slanted four-cornered shaft under
    0.35 of a head's size wide, 4 times as long or more, its long sides
    parallel; nothing for any other shape."""
    e1, e2 = math.dist(q[0], q[1]), math.dist(q[1], q[2])
    if min(e1, e2) <= 0 or max(e1, e2) < _SHAFT_THIN * min(e1, e2) or min(e1, e2) > _SHAFT_SLANT_FRAC * size:
        return
    a, b, c, d = (q[0], q[1], q[2], q[3]) if e1 < e2 else (q[1], q[2], q[3], q[0])
    s1 = (d[0] - a[0], d[1] - a[1])
    s2 = (c[0] - b[0], c[1] - b[1])
    if abs(s1[0] * s2[1] - s1[1] * s2[0]) > _SHAFT_PARALLEL * math.hypot(*s1) * math.hypot(*s2):
        return
    yield (((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), ((c[0] + d[0]) / 2, (c[1] + d[1]) / 2))


def drop_arrowheads(symbols: list[Symbol], paths: list[Path], arrows: list[tuple[Point, Point, Point, float]] | None = None) -> list[Symbol]:
    """Triangles that are the heads of arrows pointing at points
    (1356058.1356080-007: arrows from the labels "-O1" ... "-Os" to the '+'
    markers, each a 6 pt shaft and an open triangle) are no points: a
    triangle with a separate straight stroked shaft, drawn within two paths
    of it, or a thin upright or level filled rectangle in its own path (4
    times as long as wide or more: an arrow filled as one shape), one end of the shaft within 0.7 of its size of the triangle's
    centre, the shaft at least as long as the triangle is big, pointing
    through it to its farthest corner (within 25 degrees), and no symbol at
    the shaft's other end (a line joining markers leads to another one).
    Each arrow (tip, unit direction, free end, head size) is added to
    `arrows`, for labelling the point it points at."""
    by_idx = {p.idx: p for p in paths}
    tri = [s for s in symbols if s["shape"] == "triangle"]
    if not tri:
        return symbols
    near = BoxGrid(_ARROW_CELL_PT)
    for i, s in enumerate(symbols):
        near.add(i, (s["cx"], s["cy"], s["cx"], s["cy"]))
    gone = set()
    # (the frames, read only when a slanted shaft asks: most pages have none)
    known: list[list[Box]] = []

    def frames() -> list[Box]:
        if not known:
            known.append(_frames(paths))
        return known[0]

    def shafts(s: Symbol) -> Iterator[tuple[Point, Point]]:
        """Straight stroked lines drawn within two paths of the head, and
        thin filled rectangles in the head's own path (an arrow filled as
        one shape: pgag090_supplementary_data-003's arrows round its heat
        maps, a 1 pt bar and a triangle), as (end, end)."""
        for d in (-2, -1, 1, 2):
            p = by_idx.get(s["idx"] + d)
            if p is None:
                continue
            if len(p.subpaths) != 1:
                # (a stroked path of many lines may end in the shaft: gordon_
                # cpu-014's axes, ticks and the "Predicted" arrow's shaft all
                # one path - its lines starting by the head)
                if p.stroke and not p.fill:
                    c = (s["cx"], s["cy"])
                    for sp in p.subpaths:
                        seg = None if sp.closed else single_line(sp)
                        if seg is not None and min(math.dist(seg[0], c), math.dist(seg[1], c)) <= \
                                _SHAFT_REACH_SIZES * s["size"]:
                            yield seg
                continue
            sp = p.subpaths[0]
            if p.fill and not p.stroke:
                # (or a thin slanted shaft filled in a path of its own, drawn
                # next to the head: that page's survival-curve callouts)
                q = vertices(sp)
                if not sp.segs.has_curves() and len(q) == 4 and \
                        not all(abs(u[0] - v[0]) < 1e-3 or abs(u[1] - v[1]) < 1e-3 for u, v in zip(q, q[1:] + q[:1])):
                    yield from (e for e in _thin_shaft(q, s["size"]) if _from_box(e, (s["cx"], s["cy"]), frames()))
                continue
            if not p.stroke or p.fill:
                continue
            seg = None if sp.closed else single_line(sp)
            if seg is not None:
                yield seg
        p = by_idx.get(s["idx"])
        if p is not None and p.fill and len(p.subpaths) > 1:
            for sp in p.subpaths:
                if sp.segs.has_curves() or len(sp.segs) not in (3, 4):
                    continue
                q = vertices(sp)
                if len(q) != 4:
                    continue
                e1, e2 = math.dist(q[0], q[1]), math.dist(q[1], q[2])
                if min(e1, e2) <= 0 or max(e1, e2) < _SHAFT_THIN * min(e1, e2):
                    continue
                # (upright or level: a slanted bar ending at a marker is a
                # line to it, ITRS_2011ExecSum-031's 2005 triangle - unless
                # far thinner than the head, its sides parallel
                # Employee_Retention_and_Turnover-239's callout arrows, 1.1 to 1.5
                # pt shafts under 3.7 pt heads)
                if not all(abs(u[0] - v[0]) < 1e-3 or abs(u[1] - v[1]) < 1e-3 for u, v in zip(q, q[1:] + q[:1])):
                    d1 = (q[1][0] - q[0][0], q[1][1] - q[0][1])
                    d3 = (q[2][0] - q[3][0], q[2][1] - q[3][1])
                    if min(e1, e2) > _SHAFT_SLANT_FRAC * s["size"] or \
                            abs(d1[0] * d3[1] - d1[1] * d3[0]) > _SHAFT_PARALLEL * math.hypot(*d1) * math.hypot(*d3) or \
                            not any(_from_box(e, (s["cx"], s["cy"]), frames()) for e in _thin_shaft(q, s["size"])):
                        continue
                if e1 < e2:     # the short sides q0-q1 and q2-q3
                    yield (((q[0][0] + q[1][0]) / 2, (q[0][1] + q[1][1]) / 2),
                           ((q[2][0] + q[3][0]) / 2, (q[2][1] + q[3][1]) / 2))
                else:
                    yield (((q[1][0] + q[2][0]) / 2, (q[1][1] + q[2][1]) / 2),
                           ((q[3][0] + q[0][0]) / 2, (q[3][1] + q[0][1]) / 2))

    # (the long straight strokes, read only when a head has no shaft of
    # its own: most pages have no triangles)
    long_lines: list[list[tuple[Point, Point]]] = []

    def lines() -> list[tuple[Point, Point]]:
        if not long_lines:
            long_lines.append([seg for p in paths if p.stroke and not p.fill for sp in p.subpaths
                               if not sp.closed and (seg := single_line(sp)) is not None])
        return long_lines[0]

    for s in tri:
        size = s["size"]
        if _line_end_head(s, by_idx, lines):
            gone.add(id(s))
            continue
        for a, b in shafts(s):
            if math.dist(a, b) < size:
                continue
            if math.dist(b, (s["cx"], s["cy"])) < math.dist(a, (s["cx"], s["cy"])):
                a, b = b, a                          # a: the end at the head
            if math.dist(a, (s["cx"], s["cy"])) > _SHAFT_REACH_SIZES * size:
                continue
            p_head = by_idx.get(s["idx"])
            corners = vertices(p_head.subpaths[0]) if p_head else []
            tip = a
            if corners:
                tip = max(corners, key=lambda q: math.dist(q, b))
                v1 = (a[0] - b[0], a[1] - b[1])
                v2 = (tip[0] - b[0], tip[1] - b[1])
                n1, n2 = math.hypot(*v1), math.hypot(*v2)
                if n1 == 0 or n2 == 0 or \
                        (v1[0] * v2[0] + v1[1] * v2[1]) / (n1 * n2) < math.cos(math.radians(_SHAFT_ANGLE_DEG)):
                    continue
            if any(symbols[i] is not s and
                   math.dist((symbols[i]["cx"], symbols[i]["cy"]), b) <= max(_SHAFT_END_MIN_PT, _SHAFT_END_SIZES * symbols[i]["size"])
                   for i in near.near((b[0] - _SHAFT_END_PT, b[1] - _SHAFT_END_PT, b[0] + _SHAFT_END_PT, b[1] + _SHAFT_END_PT))):
                continue
            gone.add(id(s))
            if arrows is not None:
                L = math.dist(b, tip) or 1.0
                arrows.append((tip, ((tip[0] - b[0]) / L, (tip[1] - b[1]) / L), b, size))
            break
    if arrows is not None:
        arrows += _drawn_arrows(paths, {s["idx"] for s in tri}, frames)
    return [s for s in symbols if id(s) not in gone]


def _line_end_head(s: Symbol, by_idx: dict[int, Path], lines: Callable[[], list[tuple[Point, Point]]]) -> bool:
    """Is triangle `s` the arrowhead at the end of a long straight line (an
    axis drawn as an arrow: RankPseudo-RankIndependentObs-282's x and y
    axes, each head with a stub shorter than itself drawn next to it, the
    axis line long before)?  The line is 4 times the head's size or longer
    and runs under the head: the head's middle within 0.2 of its size of
    the line, short of its end, and its tip - the corner farthest from the
    line's other end - within 0.25 of its size of that end.  (A marker on
    a line's end is centred on it: its tip stands beyond.)"""
    p = by_idx.get(s["idx"])
    if p is None or not p.subpaths:
        return False
    corners = vertices(p.subpaths[0])
    size = s["size"]
    if not corners or size <= 0:
        return False
    c = (s["cx"], s["cy"])
    for a, b in lines():
        L = math.dist(a, b)
        if L < _LINE_HEAD_SIZES * size:
            continue
        for far, end in ((a, b), (b, a)):
            if math.dist(end, c) > size:
                continue
            u = ((end[0] - far[0]) / L, (end[1] - far[1]) / L)
            along = (c[0] - far[0]) * u[0] + (c[1] - far[1]) * u[1]
            off = abs((c[0] - far[0]) * u[1] - (c[1] - far[1]) * u[0])
            tip = max(corners, key=lambda q: math.dist(q, far))
            if off <= _LINE_HEAD_OFF_FRAC * size and along < L and \
                    math.dist(tip, end) <= _LINE_HEAD_TIP_FRAC * size:
                return True
    return False


def _drawn_arrows(paths: list[Path], seen: set[int], frames: Callable[[], list[Box]]) -> list[tuple[Point, Point, Point, float]]:
    """Arrows filled as one path of a thin slanted shaft and a triangular
    head that made no symbol (Employee_Retention_and_Turnover-239's "RJP
    Nurses" callout: the shaft drawn first): (tip, unit direction, free
    end, head size) each."""
    out = []
    for p in paths:
        if not p.fill or p.idx in seen or len(p.subpaths) != 2:
            continue
        heads = [vertices(sp) for sp in p.subpaths if len(vertices(sp)) == 3 and not sp.segs.has_curves()]
        quads = [vertices(sp) for sp in p.subpaths if len(vertices(sp)) == 4 and not sp.segs.has_curves()]
        if len(heads) != 1 or len(quads) != 1:
            continue
        h = heads[0]
        c = (sum(q[0] for q in h) / 3, sum(q[1] for q in h) / 3)
        size = max(math.dist(u, v) for u in h for v in h)
        for a, b in _thin_shaft(quads[0], size):
            if not _from_box((a, b), c, frames()):
                continue
            if math.dist(b, c) < math.dist(a, c):
                a, b = b, a
            if math.dist(a, c) > _SHAFT_REACH_SIZES * size or math.dist(a, b) < size:
                continue
            tip = max(h, key=lambda q: math.dist(q, b))
            L = math.dist(b, tip) or 1.0
            out.append((tip, ((tip[0] - b[0]) / L, (tip[1] - b[1]) / L), b, size))
    return out


_TURNED_MIN = 20  # squares turned by an odd angle are markers in groups of 20 or more


def drop_lone_turned(symbols: list[Symbol]) -> list[Symbol]:
    """Squares turned by an odd angle are markers only in numbers: 20 or
    more of one colour and size (the nodes of a network drawing).  A few
    are the dashes of a line or bits of a drawing (month-axis)."""
    turned = [s for s in symbols if s.get("turned")]
    if not turned:
        return symbols
    groups = collections.Counter((s["rgb"], round(s["w"], 2)) for s in turned)
    lone = {id(s) for s in turned if groups[(s["rgb"], round(s["w"], 2))] < _TURNED_MIN}
    return [s for s in symbols if id(s) not in lone] if lone else symbols

