"""Markers drawn in layers: the pale face over a disc or ring is no marker
of its own."""

from __future__ import annotations

import math
from collections.abc import Sequence

from ...geometry import (
    median,
    subpath_bbox,
)
from ...model import RGB, Path, Symbol
from ...spatial import PointGrid, SortedIndex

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


def _add_faces_on_pieces(symbols: list[Symbol], base_symbol: dict[int, Symbol],
                         faces: dict[int, tuple[int, float, Symbol | None]], paths: Sequence[Path]) -> None:
    """Add the faces whose ring was flattened into pieces, each with a marker
    made for it."""
    # faces whose ring was flattened into pieces
    pieces: SortedIndex[_RingPiece] | None = None        # (made when first asked for)
    kinds: dict[tuple[RGB | None, float], list[Symbol]] = {}
    for s in symbols:
        b = base_symbol.get(id(s))
        if b is not None and s.size > _SLIVER_MAX_SIZES * b.size:
            kinds.setdefault((_symbol_paint(s), round(s.size, 1)), []).append(b)
    made: list[Symbol] = []
    for s in symbols:
        if id(s) in faces or s.shape != "circle":
            continue
        bases = kinds.get((_symbol_paint(s), round(s.size, 1)))
        if not bases or len(bases) < _FACES_MIN:
            continue
        # (a face of two parts - a disc and an annulus round it, painted
        # one after the other - stands for one marker)
        twin = next((m for m in made if abs(m.idx - s.idx) <= 2 and
                     math.hypot(m.cx - s.cx, m.cy - s.cy) <= _FACE_CENTRE_SIZES * m.size), None)
        if twin is not None:
            faces[id(s)] = (-1 - len(faces), twin.size, None)
            continue
        size = median(b.size for b in bases)
        filled = sum(1 for b in bases if b.filled) * 2 > len(bases) and \
            not ((pr := _symbol_paint(s)) and min(pr) >= _WHITE_LEVEL)     # (white face: open)
        if pieces is None:
            pieces = _ring_pieces(paths)
        rgb = _ring_colour(s, size, pieces)
        if rgb is None:
            continue
        m: Symbol = s.replace(size=size, filled=filled, rgb=rgb, w=size, h=size, face_of=True)
        m.outline_rgb = None
        made.append(m)
        faces[id(s)] = (id(m), m.size, m)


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
    grid: dict[tuple[int, int], list[Symbol]] = {}
    for s in symbols:
        # (the base may be a ring too: an open marker whose inside is
        # painted later, as cheyette2024limited-011's panel (b) does in white)
        if s.shape == "circle" and s.size > 0:
            grid.setdefault((int(s.cx // cell), int(s.cy // cell)), []).append(s)
    if not grid:
        return symbols
    # (largest first in each cell: a face looks only at bigger circles, so
    # thousands of stacked markers of one size are never compared -
    # 2001.10488v4-56's 200 000)
    # (each cell's circles are kept by colour too, each with its place in
    # the cell, so a face skips at once the colours it is no tint of:
    # 16016-064's 34 468 stacked dots of each percentile, beside thousands
    # of rings of other colours)
    by_colour: dict[tuple[int, int], dict[RGB | None, list[tuple[int, Symbol]]]] = {}
    for key, lst in grid.items():
        lst.sort(key=lambda b: -b.size)
        cols = by_colour[key] = {}
        for pos, b in enumerate(lst):
            cols.setdefault(b.rgb, []).append((pos, b))
    tints = {}

    def base_of(s: Symbol) -> Symbol | None:
        # (a filled disc rather than its ring, when the face lies on both;
        # of several, the first in the cell's order, largest first)
        found = None
        paint = _symbol_paint(s)
        gx, gy = int(s.cx // cell), int(s.cy // cell)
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
                        if s.size > _FACE_MAX_SIZES * b.size:
                            break
                        d = math.hypot(b.cx - s.cx, b.cy - s.cy)
                        if b is not s and b.idx < s.idx and \
                                (d <= _FACE_CENTRE_SIZES * b.size or (s.size <= _SLIVER_MAX_SIZES * b.size and d <= b.size)):
                            if b.filled:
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
        if s.shape == "circle":
            base = base_of(s)
            if base is not None:
                faces[id(s)] = (id(base), base.size, None)
                base_symbol[id(s)] = base
    _add_faces_on_pieces(symbols, base_symbol, faces, paths)
    # pieces within the ring of a face
    centres: PointGrid[tuple[Symbol, float]] = PointGrid(cell)
    for s in symbols:
        fb = faces.get(id(s))
        # (whole faces only: a sliver of a face lies off its marker's centre)
        if fb is not None and s.size > _SLIVER_MAX_SIZES * fb[1]:
            centres.add((s, fb[1]), s.cx, s.cy)

    # (the bases of whole faces: a sliver of white may lie on any piece)
    base_ids = {faces[id(s)][0] for s in symbols
                if id(s) in faces and s.size > _SLIVER_MAX_SIZES * faces[id(s)][1]}
    # a marker whose face is white is an open marker (panel (b)'s rings
    # with white insides), whether its base is the ring or a disc under it
    white_faced = {faces[id(s)][0] for s in symbols
                   if id(s) in faces and (pr := _symbol_paint(s)) and min(pr) >= _WHITE_LEVEL and
                   s.size > _SLIVER_MAX_SIZES * faces[id(s)][1]}

    def piece(s: Symbol) -> bool:
        # a small piece near a face, or (painted before the face, on its
        # ring, no bigger than it) a piece of the ring or disc under it
        for f, z in centres.near(s.cx, s.cy):
            if f is s:
                continue
            d = math.hypot(f.cx - s.cx, f.cy - s.cy)
            if (s.size <= _LENS_MAX_SIZES * z and d <= _LENS_REACH_SIZES * z) or \
                    (s.idx < f.idx and s.size <= _UNDER_MAX_SIZES * z and d <= _UNDER_REACH_SIZES * z):
                return True
        return False
    out = []
    for s in symbols:
        if id(s) in faces:
            made_face = faces[id(s)][2]
            if made_face is not None:
                out.append(made_face)  # the face stands for its marker
            continue
        if s.shape == "circle" and centres.cells and id(s) not in base_ids and piece(s):
            continue
        if id(s) in white_faced and s.filled:
            s = s.replace(filled=False)
            s.outline_rgb = None
        out.append(s)
    return out


def _symbol_paint(s: Symbol) -> RGB | None:
    """The colour a symbol is painted in (a ring filled in one colour may
    carry a leftover stroke colour as its own)."""
    return s.paint_rgb or s.rgb


_RING_PIECE_MAX_SIZES = 1.2  # pieces of a ring lie within 1.2 of its size
_TINT_TOL = 0.005            # a colour no lighter than another, channel by channel, within 0.005
_GREY_SPREAD = 0.05          # a colour whose channels differ by more than 0.05 is no grey


_RingPiece = tuple[float, float, float, float, RGB, int]   # a piece's middle, its width and height, its colour, its path's drawing step


def _ring_pieces(paths: Sequence[Path]) -> SortedIndex[_RingPiece]:
    """The filled pieces of a drawing, by the x of their middles (each of
    294 rings compared with all of them took 4 s of cheyette2024limited-
    010-12's second page)."""
    out: list[_RingPiece] = []
    for p in paths:
        if p.fill and p.fill_rgb is not None:
            for sp in p.subpaths:
                if sp.segs:
                    x0, y0, x1, y1 = subpath_bbox(sp)
                    out.append(((x0 + x1) / 2, (y0 + y1) / 2, x1 - x0, y1 - y0, p.fill_rgb, p.idx))
    return SortedIndex(out, key=lambda q: q[0])


def _ring_colour(face: Symbol, size: float, pieces: SortedIndex[_RingPiece]) -> RGB | None:
    """The fill covering most of the pieces painted before `face` within a
    ring of `size` around it (by the area of their boxes); None if none.
    Not the face's own colour (other faces nearby), nor a darker shade of
    another colour found there (pieces where a translucent line or another
    marker lies over the ring)."""
    r = 0.5 * size
    area: dict[RGB, float] = {}
    own = _symbol_paint(face)
    for mx, my, w, h, fc, idx in pieces.between(face.cx - r, face.cx + r):
        if idx < face.idx and fc != own and max(w, h) <= _RING_PIECE_MAX_SIZES * size and \
                math.hypot(mx - face.cx, my - face.cy) <= r:
            area[fc] = area.get(fc, 0.0) + w * h
    pure = [c for c in area
            if not any(d != c and all(a <= b + _TINT_TOL for a, b in zip(c, d)) for d in area)]
    # (the grey lines joining the points cross the rings: a grey is the
    # ring's colour only when nothing coloured is there)
    coloured = [c for c in pure if max(c) - min(c) > _GREY_SPREAD]
    pure = coloured or pure
    if not pure:
        return None
    return max(pure, key=lambda c: area.get(c, 0.0))
