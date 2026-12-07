"""Glyph outlines: the paths that are parts of glyphs, letters' dots,
round blobs, glyphs grouped by place and repeated copies merged.
"""

from __future__ import annotations

from ...parts import parts_of
from ...geometry import bbox_of, encloses, flatten_subpath, median, polygon_area, subpath_bbox, thin_rect_line
from ...spatial import BoxGrid
from ..occlusion import Cover, CoverIndex
from ...marks.symbols import is_marker_subpath, subpath_shape
from .digits import Dash
from ...model import Box, Path, Point, Subpath
from .records import Disc, Glyph, Part, PartKey
from typing import Any, Callable, Sequence, TYPE_CHECKING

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
        w = min(a[2], b[2]) - max(a[0], b[0])
        h = min(a[3], b[3]) - max(a[1], b[1])
        if w <= 0 or h <= 0:
            return False
        area = min((a[2] - a[0]) * (a[3] - a[1]), (b[2] - b[0]) * (b[3] - b[1]))
        return w * h > _OVERLAP_FRAC * max(area, 1e-12)

    if len(word) <= _OVERLAP_MAX_WORD:
        return lambda g, _w: any(o is not g and overlap(g["box"], o["box"]) for o in word)
    grid = BoxGrid(max(median(max(o["box"][2] - o["box"][0], o["box"][3] - o["box"][1])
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


def glyph_parts(paths: list[Path], covers: Sequence[Cover], *, page: Page | None
                ) -> tuple[list[Part], list[Dash], list[Part], list[Box]]:
    """Contours of filled paths that may be characters:
    [(path idx, subpath no, polygon, bbox, rgb)], the short thin shapes
    that may be minus signs, and the contours of paths made only of
    marker-like shapes (letters such as 'o' and '.' look like markers;
    see words_with_markerlike)."""
    cover_ix = CoverIndex(covers) if covers else None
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
    if page is not None and page.drawn is not None and page.drawn.paths is paths:
        pt = parts_of(page)
        skip = pt.tile_paths | pt.ring_paths
    paths = [p for p in paths if not p.rebuilt and p.idx not in skip]
    for p in paths:
        if p.fill and len(p.subpaths) == 1:
            if subpath_shape(p.subpaths[0]) == "circle":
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
        if len(info) == 1 and is_upright_poly(info[0][1], info[0][2]):
            b = info[0][2]
            lo, hi = sorted((b[2] - b[0], b[3] - b[1]))
            if lo >= _BOXY_MIN_PT and hi >= _BOXY_RATIO * lo:
                # a solid oblong this thick is a bar (or a segment of
                # one), no glyph: 2028-36058-001-007's stacked bars 5.8 pt
                # thick, the darkest as black as the outlined names beside
                # them, joined every row's name and value into one "word"
                continue
        if all(is_marker_subpath(sp) or thin_rect_line(sp) is not None
               for _, _, _, sp in info):
            is_bar = len(info) == 1 and thin_rect_line(info[0][3]) is not None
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
                stems.extend(b for _, _, b, sp in info if thin_rect_line(sp) is not None)
            continue                               # markers / lines only
        for k, poly, b, _sp in info:
            if cover_ix is not None:
                hid = cover_ix.over((b[0] + b[2]) / 2, (b[1] + b[3]) / 2, p.idx)
                if hid:                            # painted over: not visible
                    if page is not None:
                        page.text_facts.hiding_paths.update(hid)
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
    index = BoxGrid(max(1.0, median(bar[3][3] - bar[3][1] for bar in tall)) if tall else 1.0)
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
    dots = set()
    if not stems:
        return dots
    grid = BoxGrid(max(_DOT_CELL_STEMS * median(min(s[2] - s[0], s[3] - s[1]) for s in stems), 1.0))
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


def merge_repeated(glyphs: list[Glyph]) -> list[Glyph]:
    """A glyph drawn again in the same place (same colour, box and outline,
    to 0.01 pt) is one glyph: its repeats join its members (they are text,
    not markers) but add no outline.  cumulative-evol-hollywood-film-crews-007
    draws its axes and tick labels up to four times over; each "1910" was
    eight overlapping glyphs, no line of text, and no label was read."""
    def shape(gl: Glyph) -> tuple[tuple[Point, ...], ...]:
        return tuple(tuple((round(q[0], 2), round(q[1], 2)) for q in poly)
                     for poly in sorted(gl["polys"], key=len))
    # (outlines compared only between glyphs of one colour and box: their
    # keys for every glyph cost 460-201 seconds)
    out: list[Glyph] = []
    seen: dict[tuple, list[list[Any]]] = {}     # (colour, box) -> [[glyph, its outline or None]]
    for gl in glyphs:
        key = (gl["rgb"], tuple(round(v, 2) for v in gl["box"]))
        firsts = seen.get(key)
        if firsts is None:
            seen[key] = [[gl, None]]
            out.append(gl)
            continue
        mine = shape(gl)
        for entry in firsts:
            if entry[1] is None:
                entry[1] = shape(entry[0])
            if entry[1] == mine:
                entry[0]["members"].extend(gl["members"])
                break
        else:
            firsts.append([gl, mine])
            out.append(gl)
    return out
