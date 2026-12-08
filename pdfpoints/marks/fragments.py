"""Markers that a converter flattened into many clipped fragments: the
circles are rebuilt by fitting circles to the fragments' arcs, and points
drawn on top of each other are counted from the colour of overlapping
semi-transparent layers.
"""

from __future__ import annotations

import collections
import colorsys
import math
from typing import AbstractSet, Any, Optional

from ..geometry import (
    bbox_of,
    bezier_point,
    circumcircle,
    flatten_subpath,
    is_polygon,
    point_in_polys,
    polygon_area,
    subpath_bbox,
    union_box,
    vertices)
from ..spatial import PointGrid
from ..model import RGB, Box, PartKey, Path, Point, Poly, Seg, Segs, Subpath, Symbol

# an arc of a circle fitted to a curve: (cx, cy, r, path idx, colour, (start angle, sweep) in degrees)
Arc = tuple[float, float, float, int, Optional[RGB], Point]   # (Optional: not a quoted "RGB | None", which typeguard cannot resolve - dyn6)


_CLUSTER_CELL_R = 0.2    # arc centres filed in cells of 0.2 radii
_CLUSTER_CELL_PT = 0.05  # at least 0.05 pt
_CLUSTER_R = 0.08        # arc centres within 0.08 radii are one centre


def _cluster_centres(arcs: list[Arc], rr: float) -> list[list[float]]:
    """Merge circle centres closer than 8% of the radius `rr` (the arcs of
    one circle give nearly the same centre); returns [[x, y, count]]."""
    # (the grid of spatial.PointGrid, looked up inline as near_within
    # does - same cells, same order: 5 million lookups through the
    # generator were a third of 460-201's circle rebuilding)
    cent: list[list[float]] = []
    cell = max(_CLUSTER_CELL_R * rr, _CLUSTER_CELL_PT)
    reach = _CLUSTER_R * rr
    cells: dict[tuple[int, int], list[list[float]]] = {}
    hypot = math.hypot
    for c in arcs:
        x, y = c[0], c[1]
        gx, gy = int(x // cell), int(y // cell)
        hit = None
        for kx in range(max(gx - 1, int((x - reach) // cell)), min(gx + 1, int((x + reach) // cell)) + 1):
            for ky in range(max(gy - 1, int((y - reach) // cell)), min(gy + 1, int((y + reach) // cell)) + 1):
                got = cells.get((kx, ky))
                if got:
                    for k in got:
                        if hypot(k[0] - x, k[1] - y) < reach:
                            hit = k               # (the last one found)
        if hit:
            hit[2] += 1
        else:
            k = [x, y, 1]
            cent.append(k)
            cells.setdefault((gx, gy), []).append(k)
    return cent


_GREY_SPREAD = 0.08  # a colour whose channels differ by under 0.08 is grey
_HUE_STEPS = 24      # hues compared in 24 steps round the circle


def _hue_family(c: RGB) -> int:
    """Colours of one series blended into darker shades share a hue: the
    hue in 24 steps (0 to 23), or 24 for greys, which have none."""
    if max(c) - min(c) < _GREY_SPREAD:
        return _HUE_STEPS
    return round(colorsys.rgb_to_hls(*c)[0] * _HUE_STEPS) % _HUE_STEPS


_SHADE_SPAN = 0.05  # a stack's shades span 0.05 at least
_STACK_MAX = 40     # up to 40 markers stacked at one place
_SHADE_TOL = 0.012  # a blended shade matches a stack count within 0.012


def _stack_shade(c: RGB, base: RGB, deepest: RGB) -> bool:
    """Is colour `c` what n layers of the semi-transparent marker colour
    `base` give (one layer of alpha a over white: 1 - a (1 - m); n layers:
    1 - (1 - m)(1 - (1 - a)^n)), with `deepest` taken as the marker colour m
    itself (the saturated stack)?  Other shades in the hue are other things
    over a marker: an error bar's own transparency."""
    if c in (base, deepest):
        return True
    k = max(range(3), key=lambda i: 1 - deepest[i])
    span = 1 - deepest[k]
    if span < _SHADE_SPAN:
        return True
    a = (1 - base[k]) / span
    if not 0 < a < 1:
        return True
    for n in range(2, _STACK_MAX):
        f = 1 - (1 - a) ** n
        if all(abs((1 - (1 - deepest[i]) * f) - c[i]) <= _SHADE_TOL for i in range(3)):
            return True
    return False


_FRAGMENTS_MIN = 20          # fewer than 20 curved fragments: nothing to rebuild
_CHROMATIC = 0.15            # a colour whose channels differ by more than 0.15 is no text grey
_FRAGMENT_MAX_PT = 40        # a subpath over 40 pt is no marker fragment
_ARC_MIN_CHORD_PT = 0.05     # an arc's chord is over 0.05 pt
_ARC_MIN_R_PT = 0.2          # arc radii from 0.2 to 8 pt
_ARC_MAX_R_PT = 8            # (the largest arc radius)
_ARC_MAX_EXTENT_R = 5        # the subpath spans at most 5 radii (else round joins of a line)
_ARC_FIT_R = 0.01            # the Bezier's quarter points within 0.01 of the radius
_ARC_FIT_PT = 0.002          # plus 0.002 pt of the circle
_ARC_MIN_CHORD_R = 0.3       # and its chord over 0.3 of the radius
_ARCS_MIN = 40               # 40 arcs or more, the commonest radius 40 times or more
_RADIUS_SHARE = 0.15         # and on 15% of the arcs
_RADIUS_TOL = 0.03           # arcs of one radius: within 3%
_RADII_TRIED = 6             # the 6 commonest radii are tried as rings of one marker
_OTHER_RADIUS_SHARE = 0.2    # another radius with 20% of the commonest one's arcs
_OTHER_RADIUS_APART = 0.05   # apart from those taken by 5% of the radius
_CONCENTRIC_FRAC = 0.7       # 70% of its centres on the marker centres: the same markers
_ARC_PATHS_MIN = 20          # arcs from 20 paths or more
_CENTRES_MIN = 5             # 5 marker centres or more
_ON_CENTRE_R = 0.15          # a whole circle or arc at a centre: within 0.15 of the radius
_INTACT_FRAC = 0.6           # 60% of the markers intact: no rebuilding
_FRAGMENT_MAX_CELLS = 10000  # fragments over 10 000 one-point cells are far larger than markers


_CENTRE_INSIDE_PT = 0.02  # a sample inside a circle: by 0.02 pt
_SAMPLE_RING_1 = 0.3      # colour sampled at 0.3
_SAMPLE_RING_2 = 0.55     # 0.55
_SAMPLE_RING_3 = 0.8      # and 0.8 of the radius
_SAMPLE_STEP_DEG = 30     # every 30 degrees
_LADDER_MIN = 3           # a shade ladder of 3 steps or more


def rebuild_fragmented_circles(paths: list[Path], symbols: list[Symbol], text_parts: AbstractSet[PartKey],
                               warnings: list[str], page_number: int = 0) -> list[Symbol]:
    """Return the symbol list with flattened-marker fragments replaced by
    rebuilt circles (one entry per marker, stacked markers repeated).

    Each rebuilt circle carries "confidence", 0 to 1, that it is a data
    point (the user asked for such a measure for reconstructed symbols):
    the fraction of its outline found among the fragments' arcs (in 5
    degree steps: a marker in plain view about 1, one mostly hidden under
    others less); a further marker stacked at the same place, known only
    from the blended colour, also divides by the number of markers whose
    circles overlap where its colour was sampled (1 when the sample saw it
    alone; its count otherwise inferred by subtracting its neighbours').
    """
    # 0. fragments are filled curved shapes that are not markers themselves;
    #    without (enough of) them there is nothing to rebuild
    marker_paths = {s["idx"] for s in symbols}
    pieces = sum(1 for p in paths if p.fill and p.idx not in marker_paths and
                 any(seg[0] == "c" for sp in p.subpaths for seg in sp.segs))
    if pieces < _FRAGMENTS_MIN:
        return symbols
    # 1. every Bezier segment that is a good circular arc gives a centre
    #    and radius
    arcs: list[Arc] = []
    for p in paths:
        if not p.fill or p.fill_rgb is None:
            continue
        rgb = p.fill_rgb
        chromatic = max(rgb) - min(rgb) > _CHROMATIC
        for spi, sp in enumerate(p.subpaths):
            # outlined letters are black or grey; coloured pieces the text
            # reader claimed may still be marker fragments
            if (p.idx, spi) in text_parts and not chromatic:
                continue
            cur = sp.start
            # (round joins of a thick line drawn as an outline are arcs too;
            # their subpath runs far beyond the circle)
            sb = subpath_bbox(sp)
            extent = max(sb[2] - sb[0], sb[3] - sb[1])
            if extent > _FRAGMENT_MAX_PT:
                continue                     # (no arc of radius under 8 qualifies)
            for seg in sp.segs:
                if seg[0] == "c":
                    p0, p1, p2, p3 = cur, seg[1], seg[2], seg[3]
                    chord = math.hypot(p3[0] - p0[0], p3[1] - p0[1])
                    if chord > _ARC_MIN_CHORD_PT:
                        c = circumcircle(p0, bezier_point(p0, p1, p2, p3, .5), p3)
                        if c and _ARC_MIN_R_PT < c[2] < _ARC_MAX_R_PT and extent <= _ARC_MAX_EXTENT_R * c[2]:
                            q1, q3 = bezier_point(p0, p1, p2, p3, .25), bezier_point(p0, p1, p2, p3, .75)
                            e = max(abs(math.hypot(q[0] - c[0], q[1] - c[1]) - c[2]) for q in (q1, q3))
                            if e < _ARC_FIT_R * c[2] + _ARC_FIT_PT and chord > _ARC_MIN_CHORD_R * c[2]:
                                arcs.append((c[0], c[1], c[2], p.idx, p.fill_rgb,
                                             _arc_span(c, p0, bezier_point(p0, p1, p2, p3, .5), p3)))
                cur = seg[-1]
    if len(arcs) < _ARCS_MIN:
        return symbols
    # 2. the marker radius is the most common one; other common radii whose
    #    circles share its centres (inner edges of rings) belong to it too
    radii = collections.Counter(round(a[2], 2) for a in arcs)
    r1, n1 = radii.most_common(1)[0]
    if n1 < _ARCS_MIN or n1 < _RADIUS_SHARE * len(arcs):
        return symbols
    fam = [r1]
    base = _cluster_centres([a for a in arcs if abs(a[2] - r1) < _RADIUS_TOL * r1], r1)
    base_cells = _centre_cells(base)
    for r2, n2 in radii.most_common(_RADII_TRIED)[1:]:
        if n2 < _OTHER_RADIUS_SHARE * n1 or min(abs(r2 - f) for f in fam) < _OTHER_RADIUS_APART * r1:
            continue
        cc = _cluster_centres([a for a in arcs if abs(a[2] - r2) < _RADIUS_TOL * r2], r2)
        hit = sum(1 for k in cc if _near_centre(base_cells, k))
        if cc and hit >= _CONCENTRIC_FRAC * len(cc):
            fam.append(r2)                       # concentric: same markers
    sel = [a for a in arcs if any(abs(a[2] - f) < _RADIUS_TOL * f for f in fam)]
    cols = collections.Counter(a[4] for a in sel)
    if len({a[3] for a in sel}) < _ARC_PATHS_MIN:
        return symbols                           # arcs from a few shapes only
    # 3. the marker centres
    r_out = max(fam)
    cents: list[list[float]] = []
    # (centres filed in cells of 0.12 pt: 460-201's 150 000 open circles
    # made the check against every centre so far take two minutes)
    cells = _centre_cells(())
    for f in fam:
        for k in _cluster_centres([a for a in sel if abs(a[2] - f) < _RADIUS_TOL * f], f):
            if not _near_centre(cells, k):
                cents.append(k)
                cells.add(k, k[0], k[1])
    if len(cents) < _CENTRES_MIN:
        return symbols
    # markers that are intact need no rebuilding
    whole = [s for s in symbols if s["shape"] == "circle"]
    # (filed in cells of the reach too: in cells of a whole radius each
    # look at a centre went through hundreds of 460-201's 150 000 circles)
    wgrid = PointGrid(_ON_CENTRE_R * r_out)
    for s in whole:
        wgrid.add(s, s["cx"], s["cy"])
    # whole markers of a graph that was not flattened (a page may have
    # both) stay as they are
    # (arcs filed in cells as big as the reach, 0.15 of the radius: cells
    # of a whole radius held hundreds of arcs each in 460-201's clouds)
    agrid = PointGrid(_ON_CENTRE_R * r_out)
    for a in sel:
        agrid.add(a, a[0], a[1])
    intact, opaque = [], []
    keep_idx = set()                     # paths of opaque whole markers
    for k in cents:
        hits = [s for s in wgrid.near_within(k[0], k[1], _ON_CENTRE_R * r_out)
                if math.hypot(s["cx"] - k[0], s["cy"] - k[1]) < _ON_CENTRE_R * r_out]
        intact.append(bool(hits))
        # all the arcs there drawn by those circles themselves: whole
        # markers, not the top of a stack of fragments
        own = {s["idx"] for s in hits}
        arc_paths = {a[3] for a in agrid.near_within(k[0], k[1], _ON_CENTRE_R * r_out)
                     if math.hypot(a[0] - k[0], a[1] - k[1]) < _ON_CENTRE_R * r_out}
        op = bool(hits) and arc_paths <= own
        opaque.append(op)
        if op:
            keep_idx.update(own)
    if sum(intact) >= _INTACT_FRAC * len(cents):
        return symbols
    cents = [k for k, op in zip(cents, opaque) if not op]
    if len(cents) < _CENTRES_MIN:
        return symbols
    # 4. how many markers are stacked at each centre: semi-transparent
    #    markers blend into darker colours where they overlap, so the colour
    #    seen at a point tells how many markers cover it.
    #    Fragments in the marker colours, indexed for point queries:
    # (an arc of no known colour is in no family: its None reached
    # _hue_family and failed the page)
    fam_cols: set[RGB] = {c for c in cols if c is not None}
    frags: list[tuple[Box, list[Poly], int, RGB | None]] = []   # (box, outlines, drawing step, colour)
    grid: dict[tuple[int, int], list[int]] = {}
    for p in paths:
        if p.fill and p.fill_rgb in fam_cols:
            polys = [flatten_subpath(sp) for sp in p.subpaths if sp.segs]
            pts = [q for poly in polys for q in poly]
            if pts:
                b = bbox_of(pts)
                i = len(frags)
                frags.append((b, polys, p.idx, p.fill_rgb))
                if (int(b[2]) - int(b[0]) + 1) * (int(b[3]) - int(b[1]) + 1) > _FRAGMENT_MAX_CELLS:
                    continue                  # far larger than a marker fragment
                for gx in range(int(b[0]), int(b[2]) + 1):
                    for gy in range(int(b[1]), int(b[3]) + 1):
                        grid.setdefault((gx, gy), []).append(i)

    # (each cell's fragments topmost first - the last drawn, the first
    # filed among equals - so that the first one holding a point is the
    # answer: the even-odd test of every fragment under each sample was
    # most of cumulative-evol-hollywood-film-crews-007's time)
    for cell_frags in grid.values():
        cell_frags.sort(key=lambda i: (-frags[i][2], i))

    def colour_at(x: float, y: float) -> RGB | None:
        """Colour of the topmost fragment at (x, y)."""
        for i in grid.get((int(x), int(y)), ()):
            b, polys, _idx, col = frags[i]
            if b[0] <= x <= b[2] and b[1] <= y <= b[3] and point_in_polys(polys, x, y):
                return col
        return None

    # layer ladder: lightest colour = 1 marker, next = 2 stacked, ...; one
    # ladder per hue (several series in different colours)
    ladders = {}
    for c in fam_cols:
        ladders.setdefault(_hue_family(c), []).append(c)
    layer, lightest = {}, {}
    for ladder in ladders.values():
        ladder.sort(key=lambda c: -sum(c))
        # one marker alone: the colour with the most arcs, the darkest
        # aside (an opaque line or a saturated stack); lighter colours are
        # other things (an error bar's own colour where it meets a marker)
        first = max(ladder[:-1] or ladder, key=lambda c: cols[c])
        ladder[:] = [c for c in ladder[ladder.index(first):] if _stack_shade(c, first, ladder[-1])]
        for i, c in enumerate(ladder):
            layer[c] = i + 1
            lightest[c] = ladder[0]
    ladder_len = {c: len(ladders[_hue_family(c)]) for c in layer}
    cgrid = PointGrid(r_out)
    for j, k in enumerate(cents):
        cgrid.add(j, k[0], k[1])

    def covering(x: float, y: float) -> list[int]:
        """Indexes of the marker centres whose circle covers (x, y)."""
        return [j for j in cgrid.near_within(x, y, r_out) if math.hypot(cents[j][0] - x, cents[j][1] - y) < r_out - _CENTRE_INSIDE_PT]

    # sample each marker where it overlaps as few others as possible
    samples = []         # (overlap key, covering markers, layers seen, colour) or None
    for i, k in enumerate(cents):
        best = None
        for rr in (0, _SAMPLE_RING_1 * r_out, _SAMPLE_RING_2 * r_out, _SAMPLE_RING_3 * r_out):
            for ang in range(0, 360, _SAMPLE_STEP_DEG if rr else 360):
                x = k[0] + rr * math.cos(math.radians(ang))
                y = k[1] + rr * math.sin(math.radians(ang))
                cov = covering(x, y)
                col = colour_at(x, y)
                if i not in cov or col not in layer:
                    continue
                key = (len(cov), rr)
                if best is None or key < best[0]:
                    best = (key, cov, layer[col], col)
        samples.append(best)
    # solve for the count at each centre: the layers seen at a sample are the
    # counts of all markers covering it (iterate until stable)
    m = [1] * len(cents)
    for _ in range(60):
        changed = False
        for i, smp in enumerate(samples):
            if smp is None:
                continue
            v = max(1, smp[2] - sum(m[j] for j in smp[1] if j != i))
            if v != m[i]:
                m[i] = v
                changed = True
        if not changed:
            break
    sat = [smp for smp in samples if smp and ladder_len[smp[3]] >= _LADDER_MIN and smp[2] == ladder_len[smp[3]]]
    if sat:
        warnings.append("page %d: %d marker positions are stacked so deep that the blended colour "
                        "saturates (%d+ layers): their counts are lower bounds" % (
                            page_number, len(sat), min(ladder_len[smp[3]] for smp in sat)))
    # drop the fragment pieces that find_symbols took for symbols
    frag_paths = {f[2] for f in frags} - keep_idx
    # (only those at a rebuilt marker: whole markers elsewhere on the page,
    # in a graph that was not flattened, stay)
    def at_rebuilt(s: Symbol) -> bool:
        return any(math.hypot(cents[j][0] - s["cx"], cents[j][1] - s["cy"]) < 2 * r_out
                   for j in cgrid.near_within(s["cx"], s["cy"], 2 * r_out, 2))
    out = [s for s in symbols if s["idx"] not in frag_paths or not at_rebuilt(s)]
    default = max(fam_cols, key=sum)
    rebuilt_idx = min(frags[0][2], 0) - 1      # drawn "before" everything
    outline = _outline_found(cents, sel, r_out)
    for i, k in enumerate(cents):
        # the colour of one marker of its series alone
        smp = samples[i]
        single = lightest[smp[3]] if smp else default
        # confidence (see the docstring): the outline found; a further
        # marker stacked there also by its count's evidence
        overlap = len(smp[1]) if smp else 2
        for n in range(m[i]):
            conf = outline[i] if n == 0 else outline[i] / overlap
            out.append({"shape": "circle", "cx": k[0], "cy": k[1], "size": 2 * r_out,
                        "filled": True, "rgb": single, "idx": rebuilt_idx, "rebuilt": True,
                        "confidence": round(conf, 2)})
    # (no warning: each rebuilt point carries its confidence instead - the
    # user asked for the warning to go)
    return out


def _arc_span(c: tuple[float, float, float], p0: Point, pm: Point, p3: Point) -> Point:
    """(start, sweep) in degrees of the arc from p0 through pm to p3 about
    centre c."""
    a0, am, a3 = (math.degrees(math.atan2(q[1] - c[1], q[0] - c[0])) for q in (p0, pm, p3))
    d, dm = (a3 - a0) % 360, (am - a0) % 360
    return (a0 % 360, d) if dm <= d else (a3 % 360, 360 - d)


_SAME_CENTRE_PT = 0.12  # arcs and centres within 0.12 pt are at one centre
_OUTLINE_BINS = 72      # an outline found in 72 bins of 5 degrees


def _outline_found(cents: list[list[float]], arcs: list[Arc], r: float) -> list[float]:
    """For each centre, the fraction of its circle's outline covered by the
    arcs fitted there (centres within 0.12 pt; 72 steps of 5 degrees)."""
    grid = PointGrid(r)
    for a in arcs:
        grid.add(a, a[0], a[1])
    out = []
    for k in cents:
        bins = set()
        for a in grid.near_within(k[0], k[1], _SAME_CENTRE_PT):
            if math.hypot(a[0] - k[0], a[1] - k[1]) < _SAME_CENTRE_PT:
                start, sweep = a[5]
                bins.update(b for b in range(_OUTLINE_BINS) if (b * 5 + 2.5 - start) % 360 <= sweep)
        out.append(len(bins) / 72.0)
    return out


def _centre_cells(cents: list[list[float]] | tuple) -> PointGrid[list[float]]:
    """Centres filed in cells of 0.12 pt, for _near_centre."""
    cells: PointGrid[list[float]] = PointGrid(_SAME_CENTRE_PT)
    for k in cents:
        cells.add(k, k[0], k[1])
    return cells


def _near_centre(cells: PointGrid[list[float]], k: list[float]) -> bool:
    """Is a filed centre within 0.12 pt of k?  (A scan of every centre
    took minutes on 460-201's 150 000 open circles.)"""
    return any(math.hypot(k[0] - j[0], k[1] - j[1]) < _SAME_CENTRE_PT for j in cells.near_within(k[0], k[1], _SAME_CENTRE_PT))


_STRIP_PIECE_MIN_CORNERS = 3  # a strip piece has 3 to 5 corners
_STRIP_PIECE_MAX_CORNERS = 5  # (the most corners of a strip piece)
_STRIP_PIECE_MAX_PT = 8       # and is at most 8 pt
_STRIP_PIECES_MIN = 6         # a disc is a run of 6 or more pieces
_DISC_ROUND = 0.7             # about round: its sides 0.7 of each other or more
_DISC_AREA_MIN = 0.6          # its area 0.6 to 0.92 of its box (a disc fills pi/4)
_DISC_AREA_MAX = 0.92         # (a square of two triangles fills its box)


_DISC_POLYGON = 24             # a strip disc is redrawn as a 24-gon
_DISC_KEYS = ("shape", "cx", "cy", "size")   # (its classify_subpath memo: symbols._classify_packed)


def strip_discs_as_paths(paths: list[Path]) -> list[Path]:
    """Discs filled as a fan of thin triangles (a 20-gon cut into vertical
    strips, seen in a probability textbook's plots): a run of small filled
    triangles of one colour, painted one after another and touching, whose
    box is about square and whose area is about that of the disc in it
    (pi/4 of the box; a square of two triangles fills its box) is one filled
    circle.  Returns the paths with each such run replaced by one path: a
    filled polygon round the disc, in the first piece's place, its
    classification (a circle, the run's box's centre and larger side) set
    on it, and "rebuilt": "strip disc" (no glyph: outlined_text passes it
    by).  The pieces are gone from the drawing, for every later step."""
    discs = _strip_disc_runs(paths)
    if not discs:
        return paths
    first_of: dict[int, Path] = {}
    gone = set()
    for run, (cx, cy, size, w, h) in discs:
        first: Path = run[0][0]
        pts = [(cx + 0.5 * w * math.cos(2 * math.pi * k / _DISC_POLYGON),
                cy + 0.5 * h * math.sin(2 * math.pi * k / _DISC_POLYGON)) for k in range(_DISC_POLYGON)]
        segs: list[Seg] = [("l", q) for q in pts[1:]]
        segs.append(("l", pts[0]))
        sp = Subpath(pts[0], Segs(segs), True)
        sp._cls = (_DISC_KEYS, "circle", cx, cy, size)
        disc = first.replace(subpaths=[sp], fill=True, stroke=False, rebuilt="strip disc")
        first_of[first.idx] = disc
        gone.update(p.idx for p, _, _ in run)
    return [first_of.get(p.idx, p) for p in paths if p.idx not in gone or p.idx in first_of]


def _strip_disc_runs(paths: list[Path]) -> list[tuple[list[tuple[Path, list[Point], Box]], tuple[float, float, float, float, float]]]:
    """[(run of (path, vertices, box), (cx, cy, size, width, height))] of
    the strip discs (strip_discs_as_paths)."""
    runs, cur = [], []
    box: Any = None                    # (the run's union so far)
    for p in paths:
        piece = None
        if p.fill and not p.stroke and len(p.subpaths) == 1:
            sp = p.subpaths[0]
            if is_polygon(sp):
                v = vertices(sp)
                b = bbox_of(v)
                if _STRIP_PIECE_MIN_CORNERS <= len(v) <= _STRIP_PIECE_MAX_CORNERS and max(b[2] - b[0], b[3] - b[1]) <= _STRIP_PIECE_MAX_PT:
                    piece = (p, v, b)
        if piece and cur and cur[-1][0].idx == piece[0].idx - 1 and \
                cur[-1][0].fill_rgb == piece[0].fill_rgb and _touch(box, piece[2]):
            cur.append(piece)
            pb = piece[2]
            box = (min(box[0], pb[0]), min(box[1], pb[1]), max(box[2], pb[2]), max(box[3], pb[3]))
            if _is_cap_box(piece[2]) and not all(_is_cap_box(b) for _, _, b in cur):
                # a flat end piece after the disc's body closes it: the
                # next disc, touching or overlapping it, starts afresh
                # (prob-book-171's 2 000 dots, crowded, began and ended
                # with a sliver of no width)
                if len(cur) >= _STRIP_PIECES_MIN:
                    runs.append(cur)
                cur, box = [], None
            continue
        if len(cur) >= _STRIP_PIECES_MIN:
            runs.append(cur)
        cur = [piece] if piece else []
        box = piece[2] if piece else None
    if len(cur) >= _STRIP_PIECES_MIN:
        runs.append(cur)
    discs = []
    for run in runs:
        x0, y0, x1, y1 = union_box(b for _, _, b in run)
        w, h = x1 - x0, y1 - y0
        # (about round: prob-book-171's dots are 3.3 x 4.4 pt, their page
        # printed to PDF at unequal scales)
        if min(w, h) <= 0 or min(w, h) < _DISC_ROUND * max(w, h):
            continue
        area = sum(abs(polygon_area(v)) for _, v, _ in run)
        if not _DISC_AREA_MIN * w * h <= area <= _DISC_AREA_MAX * w * h:
            continue
        discs.append((run, ((x0 + x1) / 2, (y0 + y1) / 2, max(w, h), w, h)))
    return discs


def _is_cap_box(b: Box, tol: float = 0.01) -> bool:
    """A piece of no width or no height (its box `b`): a strip disc's end."""
    return b[2] - b[0] <= tol or b[3] - b[1] <= tol


def _touch(a: Box, b: Box, tol: float = 0.05) -> bool:
    return a[0] - tol <= b[2] and b[0] - tol <= a[2] and a[1] - tol <= b[3] and b[1] - tol <= a[3]

