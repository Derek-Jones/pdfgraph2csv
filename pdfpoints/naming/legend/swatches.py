"""The oblong patches of a bar chart's legend, too oblong to be markers.
"""

from __future__ import annotations

from collections.abc import Sequence

from ...context import PRODUCER
from ...geometry import (
    encloses,
    height,
    inside_rect,
    mid_x,
    mid_y,
    path_bbox,
    shorter_side,
    union_box,
    width,
)
from ...model import RGB, Box, GraphOut, Path, Symbol, Text, label_box
from ...parts import Parts

_SWATCH_MIN_W = 4        # a bar swatch is 4 to 24 pt wide
_SWATCH_MAX_W = 24       # (the widest: Excel's 21.8 pt patches, 418878main_FSWC_Final_Report-031)
_SWATCH_MIN_H = 1.5      # 1.5 to 5 pt tall
_SWATCH_MAX_H = 5        # (the tallest)
_SWATCH_EDGED_MAX_H = 6  # (outlined in another colour: pgfplots' area legend patches, 17 x 5.7 pt, Bach-PhD-132;
                         # plain oblongs 5 to 6 pt tall are bar segments, 2028-36058-001-007)
_SWATCH_OUT_MAX_H = 8    # (outside every plot: matplotlib's 20 x 7 pt patches at its default 10 pt font, mpl-marimekko)
_SWATCH_TALL_EMS = 0.9   # (or as tall as 0.9, as wide as 2.5 of its name's font size)
_SWATCH_WIDE_EMS = 2.5
_SWATCH_ASPECT = 1.8     # and 1.8 times as wide as tall (or as tall as wide)
_SWATCH_BELOW = 0.5      # upright patches: under a graph within half its height
_SWATCH_LABEL_EMS = 1.5  # its label within 1.5 font sizes
_SWATCH_LEVEL = 0.5      # level within half its size
_SWATCH_CENTRED_EMS = 12  # or, centred on another patch's label, within 12 font sizes
_SWATCH_CENTRED_PT = 1.5  # (centres within 1.5 pt)


# (a coloured patch that may be a swatch: its left edge, to 0.1 pt, its
# middle, width and height, its path, and whether it lies in a plot unedged)
_Patch = tuple[float, float, float, float, float, Path, bool]


def _fill_rgb(p: Path) -> RGB | None:
    rgb = p.fill_rgb
    return None if rgb is None else (rgb[0], rgb[1], rgb[2])


_SWATCH_FRAMED_MAX_W = 30  # in a legend's frame, in a bar's colour: up to 30 pt wide
_SWATCH_FRAMED_MAX_H = 8   # and 8 pt tall (diss_finalfinal-067: 27.2 x 6.4 pt, edged black)


def _framed_big_patch(b: Box, rgb: RGB | None, frames: list[Box], bar_rgbs: list[tuple[float, ...]]) -> bool:
    """A patch too big for a swatch alone that stands in a legend's frame
    (a stroked rectangle round it, at most 15 patches wide) in the colour
    of some bar: a swatch (diss_finalfinal-067's "regular", "regular*",
    "long-term", 27.2 x 6.4 pt, in a frame over the top right plot).
    Lying, as wide as tall 1.8 times or more."""
    w, h = width(b), height(b)
    if rgb is None or not (_SWATCH_MIN_W <= w <= _SWATCH_FRAMED_MAX_W and _SWATCH_MIN_H <= h <= _SWATCH_FRAMED_MAX_H
                           and w >= _SWATCH_ASPECT * h):
        return False
    if not any(max(abs(u - v) for u, v in zip(rgb, q)) <= _SWATCH_BAR_RGB for q in bar_rgbs):
        return False
    return any(f[0] < b[0] and b[2] < f[2] and f[1] < b[1] and b[3] < f[3] and width(f) < _SWATCH_FRAME_MAX * w
               for f in frames)


def _by_large_name(b: Box, texts: list[Text]) -> bool:
    """Is a patch in proportion to a name just to its right, whatever its
    size: matplotlib's patches are 2 by 0.7 of the legend's font, 24 x 8.4
    pt at 12 pt?"""
    w, h, cy = width(b), height(b), (b[1] + b[3]) / 2
    return any(0 <= t.bbox[0] - b[2] <= _SWATCH_LABEL_EMS * t.size and abs(t.center[1] - cy) <= _SWATCH_LEVEL * t.size and
               h <= _SWATCH_TALL_EMS * t.size and w <= _SWATCH_WIDE_EMS * t.size and t.text.strip() and not t.rotated for t in texts)


def _touches(f: Box, rects: list[Box]) -> bool:
    """Does frame f start within _SWATCH_PAST of a graph's size past its
    box, across its width (or overlap it)?"""
    return any(f[0] < r[2] and r[0] < f[2] and
               r[1] - _SWATCH_PAST * height(r) <= f[3] and f[1] <= r[3] + _SWATCH_PAST * height(r) for r in rects)


_ROW_REACH = 1.0       # a row of patches over a figure: within a plot's height of its top (2020.01.30.927558.full-029: 0.93, marginal histograms between)
_ROW_PATCHES_MIN = 2   # two patches or more
_ROW_COLOUR = 0.01     # each of a marker's colour, each channel within 0.01


def heading_patches(paths: list[Path], texts: list[Text], graphs: list[GraphOut], markers: Sequence[Symbol],
                    parts: Parts | None = None) -> list[Symbol]:
    """The legend of a figure of scatter plots or bar charts set as a row of oblong
    patches over it, each with its name just to its right, each of the
    colour of some of the markers or bars, all different (2020.01.30.927558.full-
    029: MATLAB's thick line samples "Participant", "IIAB", "M-Avg", 13.6 x
    2.6 pt, over a row of three plots and over a grid of 24, their marginal
    histograms between; ipdps25-1-010: matplotlib's patches 16 x 5.6 pt in a
    round-cornered frame over the titles of four bar charts 26 pt high).
    Farther from the plots than patch_swatches looks:
    within a plot's height of the top of one under the row.  Returned as
    square swatch symbols."""
    colours = {tuple(rgb) for m in markers if (rgb := m.rgb)}
    if len(colours) < _ROW_PATCHES_MIN:
        return []
    rows: dict[float, list[tuple[Path, Box]]] = {}
    for r in (parts or Parts(paths)).rects:
        p, b, w, h = r.path, r.box, r.w, r.h
        rgb = _fill_rgb(p)
        if not r.filled or len(p.subpaths) != 1 or rgb is None or \
                not (_SWATCH_MIN_W <= w <= _SWATCH_MAX_W and _SWATCH_MIN_H <= h <= _SWATCH_OUT_MAX_H and w >= _SWATCH_ASPECT * h) or \
                not any(max(abs(u - v) for u, v in zip(rgb, q)) <= _ROW_COLOUR for q in colours):
            continue
        cy = 0.5 * (b[1] + b[3])
        if any(g["rect"][1] <= cy <= g["rect"][3] and g["rect"][0] <= b[2] and b[0] <= g["rect"][2] for g in graphs) or \
                not any(0 <= t.bbox[0] - b[2] <= _SWATCH_LABEL_EMS * t.size and
                        abs(t.center[1] - cy) <= _SWATCH_LEVEL * t.size and t.text.strip() and not t.rotated
                        for t in texts):
            continue
        rows.setdefault(round(b[1], 1), []).append((p, b))
    out: list[Symbol] = []
    for row in rows.values():
        x0, x1 = min(b[0] for _p, b in row), max(b[2] for _p, b in row)
        foot = min(b[1] for _p, b in row)
        if len(row) < _ROW_PATCHES_MIN or len({_fill_rgb(p) for p, _b in row}) != len(row) or \
                not any(0 <= foot - g["rect"][3] <= _ROW_REACH * height(g["rect"]) and
                        g["rect"][0] <= x1 and x0 <= g["rect"][2] for g in graphs):
            continue
        for p, b in row:
            out.append(Symbol(shape="square", cx=0.5 * (b[0] + b[2]), cy=0.5 * (b[1] + b[3]),
                        size=shorter_side(b), w=width(b), h=height(b), filled=True,
                        rgb=p.fill_rgb, idx=p.idx, clip=p.clip, patch=True))
    return out


def _beside_sample(c: _Patch, paths: list[Path]) -> bool:
    """Is patch c just over or under a line's sample of its own width?"""
    for p in paths:
        if not p.stroke or p.fill or len(p.subpaths) != 1 or len(p.subpaths[0].segs) != 1:
            continue
        b = path_bbox(p)
        if abs(b[0] - c[0]) <= _SAMPLE_SAME_PT and abs(b[2] - c[1] - c[3] / 2) <= _SAMPLE_SAME_PT and \
                b[3] - b[1] <= _SAMPLE_SAME_PT and c[4] / 2 < abs(b[1] - c[2]) <= _SAMPLE_NEAR * c[4]:
            return True
    return False


def _patch_sized(long: float, across: float, most: float) -> bool:
    """Of a patch's length and height (or, upright, its height and width),
    the smaller up to `most`?"""
    return _SWATCH_MIN_W <= long <= _SWATCH_MAX_W and _SWATCH_MIN_H <= across <= most and long >= _SWATCH_ASPECT * across


def patch_swatches(paths: list[Path], texts: list[Text], graphs: list[GraphOut], bars: Sequence[Symbol] = (),
                   parts: Parts | None = None) -> list[Symbol]:
    """Legend patches of a bar chart, too oblong to be markers
    (2401.16279-023's Figure 6: matplotlib's 7.4 x 2.6 pt patches before
    "t_RCD", "CAS latency", "t_RAS", "t_RC"): filled rectangles without
    outline, 4 to 24 pt wide, 1.5 to 5 pt tall and 1.8 times as wide as
    tall or more, inside a graph (or within 10% of its size past it), each
    with a text just to its right on
    its line (within 1.5 of its size), two or more standing in a column
    (one left edge) in different colours.  Returned as square swatch
    symbols (filled rectangles are swatches) for the legend to find.
    Patches outlined in another colour count too, as do two or more in a
    row (one baseline) in different colours, and a lone patch of the
    colour of some bar (`bars`) in a legend's frame (a stroked rectangle
    round it, at most 15 patches wide); a legend's frame may reach further
    off the graph, starting within 10% of its size (Energy-Efficient_GPU_AllocFreqMan-008:
    Excel's outlined patches side by side over the bars, "default-WN",
    "default-BN", "V-FORGE"; one "V-FORGE" patch beside a line sample)."""
    rects = [g["rect"] for g in graphs]
    # (each graph's reach downwards: past its x labels, turned or not, by
    # three of their sizes - ARTEAGA_PhD-056's legend "Passed", "Failed"
    # under the slanted agent names of the middle of three bar charts,
    # 23 pt under its plot of 100)
    feet = []
    for g in graphs:
        labs = [tx for _, tx in g["x"]["labels"] if label_box(tx)] if g["x"].get("orient") == "x" else []
        feet.append(min(tx.bbox[1] for tx in labs) - _SWATCH_UNDER_EMS * max(tx.size for tx in labs)
                    if labs else g["rect"][1])
    if parts is None:
        parts = Parts(paths)
    frame_boxes = [f.box for f in parts.frames]
    bar_rgbs = [tuple(rgb) for b in bars if (rgb := b.rgb)]
    cands: list[_Patch] = []
    far: list[tuple[_Patch, list[Text], list[Text]]] = []
    # (the page's upright rectangles and frames, read once: parts.py)
    for r in parts.rects:
        p = r.path
        # (or filled with a pattern, hatched: 2411.16433v1-050's "Core")
        hatched = bool(p.fill) and p.fill_rgb is None
        if not (r.filled or hatched) or len(p.subpaths) != 1:
            continue
        xs, ys = (r.box[0], r.box[2]), (r.box[1], r.box[3])
        w, h = r.w, r.h
        # (or upright: 2411.16433v1-050's 4.1 x 10.5 pt patches, two lines
        # of words beside some)
        cx, cy = (xs[0] + xs[1]) / 2, (ys[0] + ys[1]) / 2
        # (taller outside every plot: a legend beside it)
        edged = bool(p.stroke) and p.stroke_rgb is not None and p.stroke_rgb != p.fill_rgb
        outside = not any(inside_rect(g, cx, cy) for g in rects)
        hmax = _SWATCH_OUT_MAX_H if outside \
            else _SWATCH_EDGED_MAX_H if edged else _SWATCH_MAX_H
        if not _patch_sized(w, h, hmax) \
                and not (outside and h > _SWATCH_MIN_H and w >= _SWATCH_ASPECT * h and _by_large_name(r.box, texts)) \
                and not _patch_sized(h, w, hmax) \
                and not _framed_big_patch(r.box, _fill_rgb(p), frame_boxes, bar_rgbs):
            continue
        # (or just past its box: the top patch of 2305.15675v1's legend,
        # its frame reaching above the plot)
        # (upright patches: or under it within half its height - 2411.
        # 16433v1-050's legends of two rows under each bar panel)
        below = _SWATCH_BELOW if h > w else _SWATCH_PAST
        if not any(r[0] - _SWATCH_PAST * (width(r)) < cx < r[2] + _SWATCH_PAST * (width(r)) and
                   min(r[1] - below * (height(r)), foot) < cy < r[3] + _SWATCH_PAST * (height(r))
                   for r, foot in zip(rects, feet)) and \
                not any(f[0] <= xs[0] and xs[1] <= f[2] and f[1] <= ys[0] and ys[1] <= f[3] and _touches(f, rects)
                        for f in frame_boxes):
            # (or in a legend's frame starting within that reach: ISCME2019
            # Zeinab-008's legends over each box plot, their patches 7 pt
            # above plots 51 pt high)
            continue
        inside = any(r[0] < cx < r[2] and r[1] < cy < r[3] for r in rects)
        if h > w and inside:
            continue    # (upright patches lie outside the plots: not the bars of 1 of VaskeBeaman2006-Lessonslearned-003)
        level = [t for t in texts if 0 <= t.bbox[0] - xs[1] <= _SWATCH_CENTRED_EMS * t.size and
                 abs(t.center[1] - cy) <= _SWATCH_LEVEL * max(t.size, h)
                 and t.text.strip() and not t.rotated]
        near = [t for t in level if t.bbox[0] - xs[1] <= _SWATCH_LABEL_EMS * t.size]
        if level:
            far.append(((round(xs[0], 1), cx, cy, w, h, p, inside and not p.stroke), near, level))
    # (a label beyond 1.5 font sizes counts when centred on the near label
    # of another patch of its column: pgfplots centres its legend's text -
    # Bach-PhD-132's "Standard Greedy (SG)" under "Overlap-Aware Greedy
    # (OAG)")
    for c, near, level in far:
        if near or any(o is not c and o[0] == c[0] and any(
                abs(t.center[0] - u.center[0]) <= _SWATCH_CENTRED_PT for t in level for u in onear)
                for o, onear, _l in far):
            cands.append(c)
    out: list[Symbol] = []
    taken = set()
    cols: dict[float, list[_Patch]]
    rows: dict[tuple[float, int], list[_Patch]]
    cols, rows = {}, {}
    for c in cands:
        cols.setdefault(c[0], []).append(c)
        # (a row within one graph's width: 2609.01527v1-004's two figures
        # side by side, their legends on one baseline in the same colours -
        # one row, it had each colour twice and named none of the lone
        # "SMT" patches of each)
        own = next((k for k, r in enumerate(rects) if r[0] <= c[1] <= r[2]), -1)
        rows.setdefault((round(c[2] - c[4] / 2, 1), own), []).append(c)
    bar_idx = {b.idx for b in bars}
    # (a lone patch that is itself a bar is no key: 2020.01.30.927558.full-
    # 023's short bars with a "*" beside them)
    cands = [c for c in cands if c[5].idx not in bar_idx]

    def bar_colour(rgb: RGB | None) -> bool:
        if rgb is None:
            return any(b.rgb is None for b in bars)       # (hatched, as some bars)
        tol = max(_SWATCH_BAR_RGB, PRODUCER.colour_tolerance)    # (the producer's own: context.PRODUCER)
        return any(max(abs(u - v) for u, v in zip(rgb, q)) <= tol for q in bar_rgbs)
    groups = list(cols.values()) + list(rows.values())
    # (a lone patch: in a legend's frame, a stroked rectangle round it)
    frames = [f.box for f in parts.frames]

    def framed(c: tuple) -> bool:
        return any(f[0] < c[1] - c[3] / 2 and c[1] + c[3] / 2 < f[2] and f[1] < c[2] - c[4] / 2 and
                   c[2] + c[4] / 2 < f[3] and (width(f)) < _SWATCH_FRAME_MAX * c[3] for f in frames)
    # (or under or over a line's sample of its own width: 2101.10789-010's
    # "Data" under "Combined fit", in a frame with rounded corners)
    lone = [c for c in cands if bar_colour(_fill_rgb(c[5]))]
    lone = [c for c in lone if framed(c) or _beside_sample(c, paths)]
    groups += [[c] for c in lone]
    lone_ids = {id(c) for c in lone}
    col_ids = {id(c) for col in cols.values() for c in col if len(col) > 1}
    for col in groups:
        if len(col) == 1 and id(col[0]) not in lone_ids:
            continue
        if len({c[5].fill_rgb for c in col}) != len(col):
            continue
        # (outlined patches, patches past the plot and rows of them name
        # bars of their colours: not the band line samples of 2020.01.30.
        # 927558.full-012's legend)
        # (or a legend of fill styles: one hatched patch and one plain, the
        # bars hatched and plain in colours of their own - 2512.09742v1-
        # 059's grey Test and hatched grey Control over bars of four colours)
        by_fill = len(col) == 2 and {c[5].hatched for c in col} == {True, False} and \
            {bool(b.hatched) for b in bars} == {True, False}
        if not by_fill and any(not (c[6] and id(c) in col_ids) and not bar_colour(_fill_rgb(c[5])) for c in col):
            continue
        for _, cx, cy, w, h, p, _plain in col:
            if id(p) in taken:
                continue
            taken.add(id(p))
            sym: Symbol = Symbol(shape="square", cx=cx, cy=cy, size=min(w, h), w=w, h=h,
                           filled=True, rgb=p.fill_rgb, idx=p.idx, clip=p.clip, patch=True)
            if p.hatched:
                sym.hatched = True       # (a legend of fill styles: blocks._entry_of)
            out.append(sym)
    return out


_LONE_PATCHES = 1        # a legend of one entry has one patch of its size with a name (two or more: patch_swatches, legend_blocks)
_LONE_REACH = 0.35       # it stands in the plot or within 0.35 of its size of it (matplotlib's beside, over or under it: 0.13)
_LONE_GAP_EMS = (0.2, 1.5)  # its name 0.2 to 1.5 of its size after it (matplotlib: 0.8)
_LONE_THICK_EMS = 0.4    # and the patch 0.4 of the name's size thick or more (0.7; a bar's sliver before its value is less)


def _round_frames(paths: list[Path]) -> list[Box]:
    """The boxes of the outlines with curved corners and straight sides that
    may frame a legend (matplotlib's fancybox)."""
    return [path_bbox(p) for p in paths if len(p.subpaths) == 1 and (p.stroke or p.fill) and
            p.subpaths[0].segs.curves() == _FRAME_CORNERS and len(p.subpaths[0].segs) <= 2 * _FRAME_CORNERS + 1]


_FRAME_CORNERS = 4       # four corners


def lone_patches(paths: list[Path], texts: list[Text], graphs: list[GraphOut], bars: Sequence[Symbol], parts: Parts) -> list[Symbol]:
    """The patch of a legend of one entry (the user, 2026-12-30: "One entry
    legends do exist"): the one oblong in proportion to the name just after
    it, in the colour of some bars, boxes or areas and none of them itself,
    in a plot or beside it.  The name is words; or a number, outside every
    plot or in a frame of the two alone, for a number after an oblong in a
    plot is a bar's value."""
    drawn = {b.idx for b in bars}
    found: list[tuple[Path, Box, Text]] = []
    for r in parts.rects:
        rgb = _fill_rgb(r.path)
        if not r.filled or rgb is None or r.path.idx in drawn or len(r.path.subpaths) != 1 or r.w < _SWATCH_ASPECT * r.h or r.h < _SWATCH_MIN_H or \
                not any(b.rgb is not None and max(abs(u - v) for u, v in zip(rgb, b.rgb)) <= _SWATCH_BAR_RGB for b in bars) or \
                not any(g["rect"][0] - _LONE_REACH * width(g["rect"]) <= r.cx <= g["rect"][2] + _LONE_REACH * width(g["rect"]) and
                        g["rect"][1] - _LONE_REACH * height(g["rect"]) <= r.cy <= g["rect"][3] + _LONE_REACH * height(g["rect"]) for g in graphs):
            continue
        after = [t for t in texts if t.text.strip() and not t.rotated and _LONE_GAP_EMS[0] * t.size <= t.bbox[0] - r.box[2] <= _LONE_GAP_EMS[1] * t.size and
                 abs(t.center[1] - r.cy) <= _SWATCH_LEVEL * t.size and _LONE_THICK_EMS * t.size <= r.h <= _SWATCH_TALL_EMS * t.size and
                 r.w <= _SWATCH_WIDE_EMS * t.size]
        if len(after) == 1:
            found.append((r.path, r.box, after[0]))
    if len(found) != _LONE_PATCHES:
        return []
    p, b, t = found[0]
    if (t.value is not None or not any(ch.isalpha() for ch in t.text)) and any(inside_rect(g["rect"], mid_x(b), mid_y(b)) for g in graphs):
        both = union_box([b, t.bbox])
        frames = [f for f in [*(f.box for f in parts.frames), *_round_frames(paths)] if encloses(f, both) and height(f) <= _LONE_FRAME * height(both)]
        if not frames:
            return []
    return [Symbol(shape="square", cx=mid_x(b), cy=mid_y(b), size=shorter_side(b), w=width(b), h=height(b), filled=True,
                   rgb=p.fill_rgb, idx=p.idx, clip=p.clip, patch=True)]


_LONE_FRAME = 3.0        # its frame three times as high as the entry or less (matplotlib: 1.9)
_SAMPLE_SAME_PT = 0.1   # 2101.10789-010: a line sample's ends over its patch's within 0.1 pt (0.0)
_SAMPLE_NEAR = 4.0      # within four of its heights of it (2.1)
_SWATCH_BAR_RGB = 0.01  # a lone patch of a bar's colour: each channel within 0.01
_SWATCH_PAST = 0.1      # patches inside a graph or within 10% of its size past it
_SWATCH_UNDER_EMS = 3   # or under its x labels within 3 of their sizes (ARTEAGA_PhD-056)
_SWATCH_FRAME_MAX = 15  # a lone patch's legend frame at most 15 patches wide
