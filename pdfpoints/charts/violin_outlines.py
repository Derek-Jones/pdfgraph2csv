"""Violins drawn as outlines alone: no inner box, no bar (ggplot2's
geom_violin, filled white, over a category x axis: Krueger_PhD-066's seven
violins, a dot each for its median); dodged by a fill, lying on a category
y axis (coord_flip), or standing on a number x axis (gg-tests geom-violin)."""

from __future__ import annotations

import math

from ..geometry import subpath_bbox, vertices
from ..model import Box, GraphOut, Path, Point, Shape, Subpath, Symbol, is_nominal
from .boxes import BoxPoints
from .frame import Frame, frame_of, lies

_OUTLINE_SEGS = 20       # a violin's outline: 20 edges or more (Krueger_PhD-066: 490 to 795)
_OUTLINE_CENTRE_PT = 0.5  # centred on its category within 0.5 pt (Krueger_PhD-066: 0.05)
_OUTLINE_MIRROR_PT = 0.5  # its sides mirror each other within 0.5 pt (Krueger_PhD-066: 0.01)
_OUTLINE_MIN = 2         # two violins or more
_OUTLINE_REACHES = 5     # its width varying: five reaches or more (Krueger_PhD-066: over 100)
_OUTLINE_WIDE_FRAC = 1.0  # each narrower than the spacing of the categories (Krueger_PhD-066: 0.9)
_DODGE_EVEN_PT = 0.5     # gg-violin-dodged: dodged violins evenly spaced within 0.5 pt (0.0)
_NUMBER_TALL_FRAC = 0.25  # gg-violin-number-x: on a number axis, 25% of the plot's height or more (0.9)
_NUMBER_TIP_FRAC = 0.05  # gg-violin-number-x: its tips, the outline's top and bottom 5% of its height
_NUMBER_TIP_WIDTH = 0.5  # gg-violin-number-x: narrower there than half its widest (0.01 to 0.3)
_ROUND_FIT = 0.03        # e5c1fff7722e: a circle's corners as far from its middle within 3% (0.6%)
_REACH_UNIT = 0.1        # reaches told apart to a tenth of the widest
_ELLIPSE_FIT = 0.05      # gg-violin-number-x: an ellipse has every reach within 5% of the widest of an ellipse's (the violin: 0.2 or more off)
_TWIN_FRAC = 0.9         # 2604.07769v1-006's band: 90% of the corners have a twin across the centre line (gg-violin-number-x: 1.0)


def _mirrored(pts: list[tuple[float, float]], cx: float) -> bool:
    """Whether the outline's corners mirror about x = cx: the widest reach
    either side alike (within 0.5 pt), its width varying along it (five
    reaches or more, to 0.1 pt: no box squashed flat, S1383762124002030's
    graph 1)."""
    left = max((cx - x for x, _ in pts if x < cx), default=0.0)
    right = max((x - cx for x, _ in pts if x > cx), default=0.0)
    # (or to a tenth of the widest: pdf-stress seed 25's 6e2e0a90dec6, a
    # violin 0.9 pt wide and 128 tall)
    unit = min(0.1, _REACH_UNIT * max(left, right)) or 0.1
    reaches = {round(abs(x - cx) / unit) for x, _ in pts}
    return left > 0 and right > 0 and abs(left - right) <= _OUTLINE_MIRROR_PT and len(reaches) >= _OUTLINE_REACHES


_BOX_CORNER_PT = 0.1     # a box's corners on its bounding box's within 0.1 pt


def _box_like(sp: Subpath) -> Box | None:
    """The box of a subpath of 3 to 5 straight edges whose corners all lie
    on its bounding box's corners (within 0.1 pt), else None."""
    if not 3 <= len(sp.segs) <= 5 or any(s[0] != "l" for s in sp.segs):
        return None
    b = subpath_bbox(sp)
    if b[2] - b[0] <= _BOX_CORNER_PT or b[3] - b[1] <= _BOX_CORNER_PT:
        return None
    corners = [(b[0], b[1]), (b[2], b[1]), (b[2], b[3]), (b[0], b[3])]
    if all(min(abs(x - cx) + abs(y - cy) for cx, cy in corners) <= _BOX_CORNER_PT for x, y in vertices(sp)):
        return b
    return None


def _dodged(centres: list[float], place: float) -> bool:
    """Whether violin centres (sorted) are two or more evenly spaced
    (within 0.5 pt) with their middle on the category's place (within 0.5
    pt): violins dodged about it."""
    if len(centres) < 2:
        return False
    steps = [b - a for a, b in zip(centres, centres[1:])]
    return max(steps) - min(steps) <= _DODGE_EVEN_PT and abs((centres[0] + centres[-1]) / 2 - place) <= _OUTLINE_CENTRE_PT


def _twinned(pts: list[Point], cx: float) -> bool:
    """Whether 90% of the corners or more have a twin mirrored across x =
    cx (within 0.5 pt either way): a shape truly mirrored, not just as
    wide either side (2604.07769v1-006's shaded band, panel 4).  Corners
    are looked up in cells of 0.5 pt, stopping once too many lack a twin
    (ESEUR-161's fitted lines of thousands of corners)."""
    t = _OUTLINE_MIRROR_PT
    cells: dict[tuple[int, int], list[Point]] = {}
    for q in pts:
        cells.setdefault((math.floor(q[0] / t), math.floor(q[1] / t)), []).append(q)
    allowed = (1 - _TWIN_FRAC) * len(pts)
    misses = 0
    for x, y in pts:
        mx = 2 * cx - x
        i, j = math.floor(mx / t), math.floor(y / t)
        if not any(abs(qx - mx) <= t and abs(qy - y) <= t
                   for di in (-1, 0, 1) for dj in (-1, 0, 1) for qx, qy in cells.get((i + di, j + dj), ())):
            misses += 1
            if misses > allowed:
                return False
    return True


def _violin_profile(pts: list[Point], b: Box) -> bool:
    """Whether a mirrored outline (box b) is shaped as a violin standing
    alone on a number axis: truly mirrored (_twinned), narrow at both tips (its top and bottom 5%
    under half its widest reach) and no ellipse (some reach more than 5%
    of the widest off an ellipse's - a confidence ellipse, a round
    marker), nor mirrored top to bottom too (a contour round a middle, the
    user's 2001.10488v4-126)."""
    cx, cy = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2
    half_w, half_h = (b[2] - b[0]) / 2, (b[3] - b[1]) / 2
    if half_w <= 0 or half_h <= 0:
        return False
    tip = _NUMBER_TIP_FRAC * 2 * half_h
    ends = [abs(x - cx) for x, y in pts if y <= b[1] + tip or y >= b[3] - tip]
    if not ends or max(ends) > _NUMBER_TIP_WIDTH * half_w:
        return False
    off = max(abs(abs(x - cx) - half_w * math.sqrt(max(0.0, 1 - ((y - cy) / half_h) ** 2))) for x, y in pts)
    return off > _ELLIPSE_FIT * half_w and _twinned(pts, cx) and not _twinned([(y, x) for x, y in pts], cy)


def _round(pts: list[Point], b: Box) -> bool:
    """Is the outline a circle: every corner as far from its middle?"""
    r = (b[2] - b[0]) / 2
    return r > 0 and all(abs(math.hypot(x - (b[0] + b[2]) / 2, y - (b[1] + b[3]) / 2) - r) <= _ROUND_FIT * r for x, y in pts)


def find_outline_violins(g: GraphOut, paths: list[Path]) -> list[BoxPoints]:
    """Violins drawn as closed outlines of 20 edges or more (filled or
    not), their two sides reaching as far (within 0.5 pt): box-min at each
    one's foot and box-max at its top (ggplot2 trims a violin to its data's
    range).  Upright over a category x axis (_outline_violins), else lying
    over a category y axis (coord_flip), else standing on a number x axis."""
    f = frame_of(g, lying=False)
    out = _outline_violins(f, paths)
    if not out and lies(g):
        f = frame_of(g, lying=True)
        out = _outline_violins(f, paths)
    if not out and is_nominal(g["x"]) != is_nominal(g["y"]):
        out = _flat_violins(f, paths)
    return f.back(out)


_FLAT_PT = 0.01          # a violin of one value: level within 0.01 pt (pdf-stress seed 13, d0b98a96065d: 0)
_FLAT_MIN = 3            # three categories or more, one violin to each (7)
_FLAT_SAME_FRAC = 0.01   # all as wide within 1%
_FLAT_WIDE = 0.5         # drawn in one stroke: half the categories' spacing wide, matplotlib's own width


def _flat_violins(f: Frame, paths: list[Path]) -> list[BoxPoints]:
    """The violins of samples of one value each, squashed flat: at every
    category one level piece and no more, all as wide, centred on it - an
    outline of 20 edges or more there and back, or one stroke half the
    spacing wide (matplotlib's, its outline cut down to a line on the way:
    pdf-stress seed 13's d0b98a96065d).  Foot and top at the value."""
    x0, y0, x1, y1 = f.rect
    places = sorted(f.ticks())
    if len(places) < _FLAT_MIN:
        return []
    spacing = min(b - a for a, b in zip(places, places[1:]))
    found: dict[int, tuple[Box, Path, int]] = {}
    tall: list[Box] = []
    for p in paths:
        for sp in p.subpaths:
            b = f.box(subpath_bbox(sp))
            w = b[2] - b[0]
            if b[3] - b[1] > _FLAT_PT and w < spacing:
                tall.append(b)
            if b[3] - b[1] > _FLAT_PT or w <= _FLAT_PT or w >= spacing or not (x0 <= b[0] and b[2] <= x1 and y0 < b[1] < y1):
                continue
            k = min(range(len(places)), key=lambda i: abs(places[i] - (b[0] + b[2]) / 2))
            if k in found or abs(places[k] - (b[0] + b[2]) / 2) > _OUTLINE_CENTRE_PT:
                return []
            found[k] = (b, p, len(sp.segs))
    if len(found) < len(places):
        return []
    w = max(b[2] - b[0] for b, _p, _n in found.values())
    if any(w - (b[2] - b[0]) > _FLAT_SAME_FRAC * w for b, _p, _n in found.values()) or not (
            all(n >= _OUTLINE_SEGS for _b, _p, n in found.values()) or
            all(p.stroke and not p.fill for _b, p, _n in found.values()) and abs(w - _FLAT_WIDE * spacing) <= _FLAT_SAME_FRAC * spacing):
        return []
    # (nor the medians of boxes, each across its own: TSE19-006)
    if any(t[1] <= b[1] <= t[3] and abs(t[0] - b[0]) <= _FLAT_SAME_FRAC * spacing and abs(t[2] - b[2]) <= _FLAT_SAME_FRAC * spacing
           for b, _p, _n in found.values() for t in tall):
        return []
    out: list[BoxPoints] = []
    for k, (b, p, _n) in sorted(found.items()):
        out.append((b, [Symbol(shape=name, cx=places[k], cy=b[1], size=b[2] - b[0], filled=True,
                         rgb=p.stroke_rgb if p.stroke else p.fill_rgb, idx=p.idx, clip=p.clip)
                        for name in ("box-min", "box-max")]))
    return out


def _outline_violins(f: Frame, paths: list[Path]) -> list[BoxPoints]:
    """Violins over a category axis, each centred on a category (within
    0.5 pt) and narrower than the categories' spacing; two or more at a
    category, evenly spaced about it (_dodged), are violins dodged by a
    fill: each stays at its own centre, in its fill's colour.  [] for
    fewer than two, unless the axis has one category.  On a number x axis
    (not lying): each outline a quarter of the plot's height or more,
    narrow at its tips and no ellipse (_violin_profile), at its centre's
    value (gg-tests geom-violin "continuous x axis").  (In the
    frame `f` they stand upright.)"""
    numeric = not is_nominal(f.places)
    if numeric and (f.lying or is_nominal(f.values)):
        return []
    x0, y0, x1, y1 = f.rect
    places = sorted(f.ticks())
    # (or one, on the one category's place, narrower than the plot: a
    # violin of one group - pdf-stress case c085315c2adf, matplotlib)
    lone = len(places) == 1
    if not numeric and len(places) < _OUTLINE_MIN and not lone:
        return []
    spacing = min(b - a for a, b in zip(places, places[1:])) if len(places) > 1 else x1 - x0
    # (each violin's outline box, centre, path and nearest category)
    found: list[tuple[Box, float, Path, int]] = []
    blunt: list[tuple[Box, float, Path, list[Point]]] = []     # (mirrored, not narrow at its tips)
    for p in paths:
        if not p.stroke or len(p.subpaths) != 1 or len(p.subpaths[0].segs) < _OUTLINE_SEGS:
            continue
        sp = p.subpaths[0]
        b = f.box(subpath_bbox(sp))
        if not (x0 <= b[0] and b[2] <= x1 and y0 <= b[1] and b[3] <= y1) or b[2] - b[0] >= _OUTLINE_WIDE_FRAC * spacing:
            continue
        cx = (b[0] + b[2]) / 2
        pts = [f.point(q) for q in vertices(sp)]
        # (mirrored about its own middle: a place taken from a name's middle
        # may be off the drawn tick by a third of a point - c085315c2adf)
        if not _mirrored(pts, cx):
            continue
        if numeric and (b[3] - b[1] < _NUMBER_TALL_FRAC * (y1 - y0) or not _violin_profile(pts, b)):
            blunt.append((b, cx, p, pts))
            continue
        # (nor a round marker of many edges, at a category in a chart of
        # dots joined by a line: pdf-stress seed 25's e5c1fff7722e)
        if _round(pts, b):
            continue
        # (one holding a box - a rectangle inside it - is a box plot in a
        # violin, left to the box plots: fuzzing-effectiveness-004,
        # icsme22-007; ggplot2's three, pdf-stress bundle of 2026-12-15,
        # seed 2, ac85e26876a5)
        # (centred on it and within its height, however wide: violins
        # narrower than their boxes, slivers beside a wide one - pdf-stress
        # bundle of 2026-12-18, seed 17, b72290bd6fa1)
        if any(q is not p and (r := _box_like(qs)) is not None and
                        abs(((r := f.box(r))[0] + r[2]) / 2 - cx) <= _OUTLINE_CENTRE_PT and b[1] <= r[1] and r[3] <= b[3]
                        for q in paths for qs in q.subpaths):
            continue
        k = min(range(len(places)), key=lambda i: abs(places[i] - cx)) if places else -1
        found.append((b, cx, p, k))

    # (those beside a violin, drawn as it is with as many edges, are violins
    # too, however wide at their ends or short: ggplot2 trims them to their
    # data, gg-violin-number-blunt's of 4 and 6 cylinders)
    drawn_as = {(len(p.subpaths[0].segs), p.fill_rgb, p.stroke_rgb) for _b, _cx, p, _k in found}
    found += [(b, cx, p, -1) for b, cx, p, pts in blunt
              if (len(p.subpaths[0].segs), p.fill_rgb, p.stroke_rgb) in drawn_as and _twinned(pts, cx)]
    found.sort(key=lambda e: e[2].idx)
    # (told apart by their outlines, all filled alike: aes(colour = ...),
    # gg-violin-dodged-outlines)
    by_outline = len({p.fill_rgb for _b, _cx, p, _k in found}) == 1 and len({p.stroke_rgb for _b, _cx, p, _k in found}) > 1

    def points(b: Box, at: float, p: Path, dodged: bool) -> BoxPoints:
        rgb = p.fill_rgb if not by_outline and dodged and p.fill and p.fill_rgb is not None else p.stroke_rgb
        ends: tuple[tuple[Shape, float], ...] = (("box-min", b[1]), ("box-max", b[3]))
        return b, [Symbol(shape=name, cx=at, cy=v, size=b[2] - b[0], filled=True, rgb=rgb, idx=p.idx,
                    clip=p.clip) for name, v in ends]
    if numeric:
        # (each at its own centre, in its fill's colour when several)
        return [points(b, cx, p, len(found) > 1) for b, cx, p, _k in found]
    out: list[BoxPoints] = []
    for k, place in enumerate(places):
        here = sorted((e for e in found if e[3] == k), key=lambda e: e[1])
        # (in drawing order: the first centred on the place)
        on = [e for e in found if e[3] == k and abs(place - e[1]) <= _OUTLINE_CENTRE_PT]
        if _dodged([e[1] for e in here], place):
            # (violins dodged by a fill, side by side about their category,
            # each at its own centre and in its own fill: gg-tests
            # geom-violin "dodging", "grouping on x and fill")
            out += [points(b, cx, p, True) for b, cx, p, _k in here]
        elif on:
            b, _cx, p, _k = on[0]
            out.append(points(b, place, p, False))
    return out if len(out) >= _OUTLINE_MIN or (lone and out) else []
