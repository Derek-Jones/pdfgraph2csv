"""Glyph outlines: the paths that are parts of glyphs, letters' dots,
round blobs, glyphs grouped by place and repeated copies merged.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TYPE_CHECKING, Callable

from ...geometry import (
    bbox_of,
    encloses,
    flatten_subpath,
    median,
    overlap_share,
    polygon_area,
    subpath_bbox,
)
from ...model import RGB, Box, PartKey, Path, Point, Subpath
from ...outlined_strokes import thin_stroke
from ...parts import parts_of
from ...shapes import is_marker_subpath, subpath_shape
from ...spatial import BoxGrid
from ..occlusion import Cover, CoverIndex
from .digits import Dash
from .records import Disc, Glyph, Part

if TYPE_CHECKING:
    from ...page import Page


_RECT_FILL = 0.98  # a contour filling 98% of its box is an upright rectangle
_BOXY_MIN_PT = 2.0  # one 2 pt thick or more and twice as long is a bar, no glyph
_BOXY_RATIO = 2.0


def is_upright_poly(poly: Sequence[Point], b: Box) -> bool:
    """A contour that fills its bounding box: a plain upright rectangle."""
    area = (b[2] - b[0]) * (b[3] - b[1])
    return area > 0 and len(poly) >= 4 and abs(polygon_area(poly)) >= _RECT_FILL * area


_OVERLAP_FRAC = 0.1       # glyphs overlap when they share 10% of the smaller's area
_OVERLAP_MAX_WORD = 64    # words tested glyph by glyph up to 64 glyphs
_OVERLAP_REACH_PT = 0.05  # the least reach of the overlap grid (pt)


def overlap_test(word: list[Glyph]) -> Callable[[Glyph, list[Glyph]], bool]:
    """overlaps_any(g, word): does glyph g overlap (by more than a tenth of
    the smaller box) another glyph of its word?  Big words (runs of
    overlapping marker fragments: thousands of shapes) use a grid."""
    def overlap(a: Box, b: Box) -> bool:
        return overlap_share(a, b) > _OVERLAP_FRAC

    if len(word) <= _OVERLAP_MAX_WORD:
        return lambda g, _w: any(o is not g and overlap(g["box"], o["box"]) for o in word)
    grid: BoxGrid[int] = BoxGrid(max(median(max(o["box"][2] - o["box"][0], o["box"][3] - o["box"][1])
                              for o in word), _OVERLAP_REACH_PT))
    for k, o in enumerate(word):
        grid.add(k, o["box"])
    index = {id(o): k for k, o in enumerate(word)}

    def test(g: Glyph, _w: list[Glyph]) -> bool:
        me = index[id(g)]
        return any(k != me and overlap(g["box"], word[k]["box"]) for k in grid.near(g["box"]))
    return test


_EMPTY_MIN_PT = 0.5     # a contour of no area 0.5 pt or more long paints nothing
_GLYPH_MAX_PT = 30      # a shape over 30 pt is far larger than a glyph
_BAR_LETTER_MAX_PT = 6  # an upright bar under 6 pt may be a letter
_BAR_TALL = 2.5         # a tall bar: 2.5 times as tall as wide
_BAR_REACH_FRAC = 0.6   # letters within 0.6 of its height
_BAR_LETTER_HI = 1.4    # of 0.6 to 1.4 times its height
_BAR_LEVEL_FRAC = 0.7   # level with it over 0.7 of its height
_STEM_TALL = 1.8        # a stem is over 1.8 median heights tall
_STEM_THIN = 4          # and over 4 times as tall as wide


_OUTLINE_GROW = 1.5   # a marker's outline band: up to 1.5 times its size (evolution-debian-linux-software-net-005)
_OUTLINE_CENTRE = 0.1  # centred on it within a tenth of its size (evolution-debian-linux-software-net-005)


def _marker_outline(prev: Path, p: Path, box: Box) -> bool:
    """Whether path p, one contour, is the outline band of the marker drawn
    just before it: a filled marker shape of its colour that it encloses,
    centred on it, at most 1.5 times its size - a stroke turned into a fill.
    evolution-debian-linux-software-net-005's triangles each come with
    their edge as one contour (outer triangle, a slit, inner triangle back):
    no glyph, and the squares later drawn over them hid no text."""
    if len(p.subpaths) != 1 or not prev.fill or prev.fill_rgb != p.fill_rgb or len(prev.subpaths) != 1 or \
            not is_marker_subpath(prev.subpaths[0]):
        return False
    q = subpath_bbox(prev.subpaths[0])
    size = max(q[2] - q[0], q[3] - q[1])
    return size > 0 and box[0] <= q[0] and box[1] <= q[1] and q[2] <= box[2] and q[3] <= box[3] and \
        max(box[2] - box[0], box[3] - box[1]) <= _OUTLINE_GROW * size and \
        abs((box[0] + box[2]) - (q[0] + q[2])) / 2 <= _OUTLINE_CENTRE * size


_SLIVER_PT = 0.3      # a sliver: a filled piece 0.3 pt thin or less
_SLIVERS_MIN = 1000   # a flattened drawing: 1000 slivers or more on the page
_SPECK_COLOURS_MIN = 10  # its specks in 10 colours or more
_BLEND_COLOURS_MIN = 400  # or, with no picture, in 400 colours or more (Fine_grainedDataSetAndAnalysi-033: 592; cheyette2024limited-011: 191)
_CUT_PARTS_MIN = 50   # and paths of 50 pieces or more
_CUT_THIN_FRAC = 0.5  # half of them slivers


def sliver_paths(paths: Sequence[Path], pictures: int) -> set[int]:
    """The filled pieces, each 0.3 pt thin or less, of a drawing whose
    transparency was flattened into thousands of them (an Acrobat or
    Illustrator export: Flexible-learning-002's range bars cut into
    0.28 pt strips and 0.05 pt shards wherever they cross a shaded band,
    a dot or a circle, 9000 pieces) - no glyphs; empty when the page has
    fewer than 1000, or no picture (`pictures`: how many it has) unless
    its specks come in 400 colours or more: a flattener draws again as
    pixels where too much overlaps, while traced or fragmented drawings
    with none are read piece by piece (LogicProbPragSyllogistic_Reasoning-
    013, cheyette2024limited-011, cumulative-evol-hollywood-film-crews-
    007: 14 to 191 colours)."""
    thin, cut = set(), set()
    speck_rgbs: dict[tuple[float, ...], int] = {}
    for p in paths:
        if not p.fill or p.stroke or not p.subpaths:
            continue
        boxes = [subpath_bbox(sp) for sp in p.subpaths]
        n = sum(1 for b in boxes if min(b[2] - b[0], b[3] - b[1]) <= _SLIVER_PT)
        if n == len(p.subpaths):
            thin.add(p.idx)
            if all(max(b[2] - b[0], b[3] - b[1]) <= _SLIVER_PT for b in boxes):
                k = tuple(round(c, 2) for c in (p.fill_rgb or ()))
                speck_rgbs[k] = speck_rgbs.get(k, 0) + 1
        elif len(p.subpaths) >= _CUT_PARTS_MIN and n >= _CUT_THIN_FRAC * len(p.subpaths):
            # (a shaded band cut round everything drawn over it, in
            # hundreds of pieces, most of them slivers: its 528)
            cut.add(p.idx)
    # (and specks, 0.3 pt each way or less, a thousand or more in many
    # colours - the blends where translucent shapes overlap: its 3900 in
    # 26 colours; not a histogram of thousands of thin bars, nor a
    # scatter of tiny markers in a few colours)
    if len(thin) < _SLIVERS_MIN or sum(speck_rgbs.values()) < _SLIVERS_MIN or len(speck_rgbs) < _SPECK_COLOURS_MIN:  # whole numbers
        return set()
    # (with no picture, only specks in hundreds of blended colours: Fine_
    # grainedDataSetAndAnalysi-033's translucent lines, 1400 specks in 592
    # colours; traced drawings have under 200)
    if pictures < 1 and len(speck_rgbs) < _BLEND_COLOURS_MIN:
        return set()
    return thin | cut


_MESH_EDGE_PT = 0.01   # facets share an edge: its ends the same within 0.01 pt
_MESH_SHARED = 2       # a facet shares two of its edges or more
_MESH_MIN = 100        # a mesh: a hundred facets or more


def mesh_facets(paths: list[Path]) -> set[int]:
    """The facets of a surface drawn as a mesh (the user's jrsssc_66_5_893
    page 20: R's persp() of a fitted density, 72 000 filled quadrilaterals,
    each sharing its edges with its neighbours - each was a glyph of an
    unread word, every axis step then trying them all as labels): filled
    paths of one straight subpath of three or four sides, two of their
    edges or more shared exactly (within 0.01 pt) with another such path,
    a hundred or more.  No glyph shares its edges so."""
    cands: list[tuple[int, list[tuple[tuple[int, int], tuple[int, int]]]]] = []
    count: dict[tuple[tuple[int, int], tuple[int, int]], int] = {}
    for p in paths:
        if not p.fill or len(p.subpaths) != 1:
            continue
        sp = p.subpaths[0]
        if len(sp.segs) not in (3, 4) or sp.segs.has_curves():
            continue
        vs = [(round(x / _MESH_EDGE_PT), round(y / _MESH_EDGE_PT)) for x, y in [sp.start] + sp.segs.ends()]
        if vs[0] != vs[-1]:
            vs.append(vs[0])
        edges = [(a, b) if a <= b else (b, a) for a, b in zip(vs, vs[1:]) if a != b]
        cands.append((p.idx, edges))
        for e in edges:
            count[e] = count.get(e, 0) + 1
    out = {i for i, edges in cands if sum(1 for e in edges if count[e] > 1) >= _MESH_SHARED}
    return out if len(out) >= _MESH_MIN else set()


def _add_bar_letters(bars: list[Part], parts: list[Part], markerlike: list[Part]) -> None:
    """Add the upright bars that are letters ('I', 'l', '1') to the
    marker-like parts."""
    # an upright bar between two glyphs of its colour and height is a
    # letter ('I', 'l', '1'): 3576042-018's outlined legend name "HINDBR"
    # fell apart at its 'I', and the 'H' alone was taken for a marker (a
    # tick mark has no glyph level with it on both sides)
    # (the glyphs - and the bars taken for letters so far - filed by box:
    # every bar against every glyph took minutes
    # on pages of tens of thousands of each - 2204.07073-010, Logic-
    # ProbPragSyllogistic_Reasoning-013)
    tall = [bar for bar in bars if bar[3][3] - bar[3][1] >= _BAR_TALL * (bar[3][2] - bar[3][0])]
    others = parts + markerlike
    # (made even with nothing to file: tall bars with no glyph or marker to
    # stand by found no index and failed the page - mypy's possibly-undefined)
    index: BoxGrid[int] = BoxGrid(max(1.0, median(bar[3][3] - bar[3][1] for bar in tall)) if tall else 1.0)
    for k, g in enumerate(others):
        index.add(k, g[3])
    for bar in tall:
        b = bar[3]
        h = b[3] - b[1]
        reach = _BAR_REACH_FRAC * h
        left = right = False
        for k in index.near(b, reach):
            g = others[k]
            gb = g[3]
            gh = gb[3] - gb[1]
            if g[4] == bar[4] and _BAR_REACH_FRAC * h <= gh <= _BAR_LETTER_HI * h and \
                    min(gb[3], b[3]) - max(gb[1], b[1]) >= _BAR_LEVEL_FRAC * h:
                left = left or 0 <= b[0] - gb[2] <= reach
                right = right or 0 <= gb[0] - b[2] <= reach
                if left and right:
                    break
        if left and right:
            markerlike.append(bar)
            index.add(len(others), b)          # (a letter for the bars after it)
            others.append(bar)


def glyph_parts(paths: list[Path], covers: Sequence[Cover], *, page: Page
                ) -> tuple[list[Part], list[Dash], list[Part], list[Box]]:
    """Contours of filled paths that may be characters:
    [(path idx, subpath no, polygon, bbox, rgb)], the short thin shapes
    that may be minus signs, and the contours of paths made only of
    marker-like shapes (letters such as 'o' and '.' look like markers;
    see words_with_markerlike)."""
    cover_ix = CoverIndex(covers) if covers else None
    fill_of = {q.idx: q.fill_rgb for q in paths if q.fill} if covers else {}
    parts: list[Part] = []
    dashes: list[Dash] = []      # short thin shapes: tick marks or minus signs
    markerlike: list[Part] = []  # contours of paths made only of marker shapes (or
                                 # round letters): text only beside real letters
    discs: list[Disc] = []       # single round contours in a marker colour (flattened at the end)
    stems: list[Box] = []        # thin straight bars: stems of 'i' and 'j' (boxes)
    bars: list[Part] = []        # the same as glyph parts (see the end)
    # colours of marker circles: a single round shape of such a colour is a
    # marker (or its converted outline ring), never a character - characters
    # like 'o' or '0' come with a hole, i.e. two contours
    marker_rgb = set()
    # (a disc rebuilt by the normalisation stage is no glyph; nor are the
    # tiles of heat maps or the cell frames drawn as filled bands:
    # rationality-handbook-244's 576 table cells were each an unread word)
    skip = set()
    if page.drawn.paths is paths:
        pt = parts_of(page)
        skip = pt.tile_paths | pt.ring_paths
    paths = [p for p in paths if not p.rebuilt and p.idx not in skip]
    slivers = sliver_paths(paths, len(page.drawn.pictures))
    if slivers:
        paths = [p for p in paths if p.idx not in slivers]
    # (after the slivers: a flattened drawing's slivers share their edges
    # too - Fine_grainedDataSetAndAnalysi-033's 2806)
    mesh = mesh_facets(paths)
    if mesh:
        paths = [p for p in paths if p.idx not in mesh]
    for p in paths:
        if p.fill and len(p.subpaths) == 1 and subpath_shape(p.subpaths[0]) == "circle":
            marker_rgb.add(p.fill_rgb)
    ml_at: list[int] = []        # the position in `paths` of each marker-like contour's path
    disc_at: list[int] = []      # and of each disc's
    for at, p in enumerate(paths):
        if not p.fill or p.stroke:
            continue
        subs = p.subpaths
        if len(subs) == 1 and p.fill_rgb in marker_rgb and _round_blob(subs[0]):
            # a marker disc - or a round letter ('c', 'o', '.') beside other
            # letters: decided by words_with_markerlike (flattened only if
            # the page has characters at all: see the end)
            if subs[0].segs:
                discs.append(Disc(p.idx, subs[0], p.fill_rgb))
                disc_at.append(at)
            continue
        info = []
        for k, sp in enumerate(subs):
            if sp.segs:
                poly = flatten_subpath(sp)
                info.append((k, poly, bbox_of(poly), sp))
        if not info:
            continue
        # a filled straight line paints nothing: 3576042-018 (matplotlib)
        # fills each tick mark, a single line segment, and that empty
        # contour joined the label below it into one unreadable word (tiny
        # curved specks of no area are kept: the glyph fragments of
        # cumulative-evol-hollywood-film-crews-007)
        if len(info) == 1 and not info[0][3].segs.has_curves():
            b = info[0][2]
            if max(b[2] - b[0], b[3] - b[1]) >= _EMPTY_MIN_PT and abs(polygon_area(info[0][1])) < 1e-4:
                continue
        big = max(max(b[2] - b[0], b[3] - b[1]) for _, _, b, _ in info)
        if big > _GLYPH_MAX_PT:                               # far larger than a glyph
            continue
        if at and _marker_outline(paths[at - 1], p, info[0][2]):
            continue
        if len(info) == 1 and is_upright_poly(info[0][1], info[0][2]):
            b = info[0][2]
            lo, hi = sorted((b[2] - b[0], b[3] - b[1]))
            if lo >= _BOXY_MIN_PT and hi >= _BOXY_RATIO * lo:
                # a solid oblong this thick is a bar (or a segment of
                # one), no glyph: 2028-36058-001-007's stacked bars 5.8 pt
                # thick, the darkest as black as the outlined names beside
                # them, joined every row's name and value into one "word"
                continue
        if all(is_marker_subpath(sp) or thin_stroke(sp) is not None
               for _, _, _, sp in info):
            is_bar = len(info) == 1 and thin_stroke(info[0][3]) is not None
            if is_bar:
                stems.append(info[0][2])
                bars.append(Part(p.idx, info[0][0], info[0][1], info[0][2], p.fill_rgb))
            if is_bar and big < _BAR_LETTER_MAX_PT:
                dashes.append(Dash(info[0][1], p.idx))  # maybe a minus sign
            elif all(is_marker_subpath(sp) for _, _, _, sp in info):
                # markers - or letters that look like them ('o', '.'): text
                # only if they join a word of real characters
                markerlike.extend(Part(p.idx, k, poly, b, p.fill_rgb) for k, poly, b, _ in info)
                ml_at.extend(at for _ in info)
            elif len(info) >= 2:
                # marker shapes and thin bars in one path: a letter such as
                # 'i', 'j', '!' (a dot and a stem)
                markerlike.extend(Part(p.idx, k, poly, b, p.fill_rgb) for k, poly, b, _ in info)
                ml_at.extend(at for _ in info)
                stems.extend(b for _, _, b, sp in info if thin_stroke(sp) is not None)
            continue                               # markers / lines only
        for k, poly, b, _sp in info:
            if cover_ix is not None:
                hid = cover_ix.over((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, p.idx)
                if hid:                            # painted over: not visible
                    # (a cover of the part's own colour is a marker on its
                    # line, hiding no text: Memory_systems_cacheDRAMdisk-788's
                    # 8KB square over two dashes of its line)
                    page.text_facts.hiding_paths.update(h for h in hid if fill_of.get(h) != p.fill_rgb)
                    continue
            parts.append(Part(p.idx, k, poly, b, p.fill_rgb))
    if not parts:
        return parts, dashes, [], stems           # (outlined_text stops here)
    # (the discs first, where they stood in the drawing order among the
    # other marker-like contours)
    full: list[tuple[int, Part]] = []
    for d, at in zip(discs, disc_at):
        disc_poly = flatten_subpath(d.sp)
        db = bbox_of(disc_poly)
        if max(db[2] - db[0], db[3] - db[1]) <= _GLYPH_MAX_PT:
            full.append((at, Part(d.path, 0, disc_poly, db, d.rgb)))
    if full:
        full.extend(zip(ml_at, markerlike))
        full.sort(key=lambda am: am[0])       # (stable: a path's contours keep their order)
        markerlike = [m for _, m in full]
    _add_bar_letters(bars, parts, markerlike)
    # tall slender pieces (axis-break wiggles, brackets) are no digits and
    # would glue neighbouring labels into one unreadable word
    hmed = median(g[3][3] - g[3][1] for g in parts)
    parts = [g for g in parts
             if not (g[3][3] - g[3][1] > _STEM_TALL * hmed and
                     g[3][3] - g[3][1] > _STEM_THIN * (g[3][2] - g[3][0]))]
    return parts, dashes, markerlike, stems


_DOT_CELL_STEMS = 10     # dots filed in cells of 10 stem widths
_DOT_REACH_SIZES = 1.5   # an i's dot within 1.5 of its size of the stem
_DOT_CENTRE_SIZES = 0.6  # centred on it within 0.6 of its size
_DOT_GAP_SIZES = 0.2     # overlapping it by at most 0.2 of its size


def letter_dots(markerlike: list[Part], stems: list[Box], in_words: set[PartKey]) -> set[PartKey]:
    """The dots of 'i' and 'j': a small marker-like shape (a tiny square or
    disc) just beyond one end of a thin bar, centred on it and smaller than
    it.  The bar is set aside as a possible minus sign or tick, so the dot
    finds no character to join; without this it would be reported as a
    marker.  Either end, so that turned text is covered too.  Returns the
    (path idx, subpath no) of the dots."""
    dots: set[tuple[int, int]] = set()
    if not stems:
        return dots
    grid: BoxGrid[Box] = BoxGrid(max(_DOT_CELL_STEMS * median(min(s[2] - s[0], s[3] - s[1]) for s in stems), 1.0))
    for s in stems:
        grid.add(s, s)
    for idx, k, _poly, b, _rgb in markerlike:
        if (idx, k) in in_words:
            continue
        w, h = b[2] - b[0], b[3] - b[1]
        sz = max(w, h)
        cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
        for s in grid.near(b, _DOT_REACH_SIZES * sz):
            sw, sh = s[2] - s[0], s[3] - s[1]
            # (a dot is about as wide as its stem: a marker disc at the end
            # of a thin error bar is several times wider)
            if sh >= sw:                         # vertical bar: dot above or below
                if sh < _DOT_REACH_SIZES * sz or abs(cx - (s[0] + s[2]) / 2) > _DOT_CENTRE_SIZES * sz or w > 2 * sw:
                    continue
                gap = max(b[1] - s[3], s[1] - b[3])
            else:                                # horizontal bar: dot left or right
                if sw < _DOT_REACH_SIZES * sz or abs(cy - (s[1] + s[3]) / 2) > _DOT_CENTRE_SIZES * sz or h > 2 * sh:
                    continue
                gap = max(b[0] - s[2], s[0] - b[2])
            if -_DOT_GAP_SIZES * sz <= gap <= _DOT_REACH_SIZES * sz:
                dots.add((idx, k))
                break
    return dots


_ROUND_ASPECT = 0.8  # a round blob: sides 0.8 of each other or more
_ROUND_CURVES = 3    # drawn with 3 curves or more


def _round_blob(sp: Subpath) -> bool:
    """A single round shape made of curves (a marker disc, not a glyph)."""
    x0, y0, x1, y1 = subpath_bbox(sp)
    w, h = x1 - x0, y1 - y0
    return (w > 0 and h > 0 and min(w, h) / max(w, h) > _ROUND_ASPECT and
            sum(1 for s in sp.segs if s[0] == "c") >= _ROUND_CURVES)


def group_glyphs(parts: list[Part]) -> list[Glyph]:
    """Glyphs = an outer contour plus the contours of the same path that lie
    inside it (holes such as the inside of '0').  Each glyph is a dict with
    its path, box, polygons, members (path idx, subpath no) and colour."""
    parts = sorted(parts, key=lambda g: -((g[3][2] - g[3][0]) * (g[3][3] - g[3][1])))
    glyphs: list[Glyph] = []
    by_path: dict[int, list[Glyph]] = {}
    for path_idx, k, poly, b, rgb in parts:
        for gl in by_path.get(path_idx, ()):
            if encloses(gl["box"], b, 1e-6):
                gl["polys"].append(poly)
                gl["members"].append((path_idx, k))
                break
        else:
            gl = Glyph(path=path_idx, box=b, polys=[poly], members=[(path_idx, k)], rgb=rgb)
            glyphs.append(gl)
            by_path.setdefault(path_idx, []).append(gl)
    return glyphs


# a glyph's outline: its polygons' corners to 0.01 pt
_Outline = tuple[tuple[Point, ...], ...]


def merge_repeated(glyphs: list[Glyph]) -> list[Glyph]:
    """A glyph drawn again in the same place (same colour, box and outline,
    to 0.01 pt) is one glyph: its repeats join its members (they are text,
    not markers) but add no outline.  cumulative-evol-hollywood-film-crews-007
    draws its axes and tick labels up to four times over; each "1910" was
    eight overlapping glyphs, no line of text, and no label was read."""
    def shape(gl: Glyph) -> _Outline:
        return tuple(tuple((round(q[0], 2), round(q[1], 2)) for q in poly)
                     for poly in sorted(gl["polys"], key=len))
    # (outlines compared only between glyphs of one colour and box: their
    # keys for every glyph cost 460-201 seconds)
    out: list[Glyph] = []
    seen: dict[tuple[RGB | None, tuple[float, ...]], list[tuple[Glyph, _Outline]]] = {}   # (colour, box) -> its glyphs
    firsts_of: dict[tuple[RGB | None, tuple[float, ...]], Glyph] = {}     # (colour, box) -> its first glyph, till a second comes
    for gl in glyphs:
        key = (gl["rgb"], tuple(round(v, 2) for v in gl["box"]))
        first = firsts_of.setdefault(key, gl)
        if first is gl:
            out.append(gl)
            continue
        kept = seen.get(key)
        if kept is None:
            kept = seen[key] = [(first, shape(first))]
        mine = shape(gl)
        for other, outline in kept:
            if outline == mine:
                other["members"].extend(gl["members"])
                break
        else:
            kept.append((gl, mine))
            out.append(gl)
    return out
