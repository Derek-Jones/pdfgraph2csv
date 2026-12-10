"""The oblong patches of a bar chart's legend, too oblong to be markers.
"""

from __future__ import annotations

from collections.abc import Sequence

from ...context import PRODUCER
from ...model import RGB, GraphOut, Path, Symbol, Text, text_of
from ...parts import Parts

_SWATCH_MIN_W = 4        # a bar swatch is 4 to 24 pt wide
_SWATCH_MAX_W = 24       # (the widest: Excel's 21.8 pt patches, 418878main_FSWC_Final_Report-031)
_SWATCH_MIN_H = 1.5      # 1.5 to 5 pt tall
_SWATCH_MAX_H = 5        # (the tallest)
_SWATCH_OUT_MAX_H = 8    # (outside every plot: matplotlib's 20 x 7 pt patches at its default 10 pt font, mpl-marimekko)
_SWATCH_ASPECT = 1.8     # and 1.8 times as wide as tall (or as tall as wide)
_SWATCH_BELOW = 0.5      # upright patches: under a graph within half its height
_SWATCH_LABEL_EMS = 1.5  # its label within 1.5 font sizes
_SWATCH_LEVEL = 0.5      # level within half its size


def _fill_rgb(p: Path) -> RGB | None:
    rgb = p.fill_rgb
    return None if rgb is None else (rgb[0], rgb[1], rgb[2])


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
    round it, at most 15 patches wide) (Energy-Efficient_GPU_AllocFreqMan-008:
    Excel's outlined patches side by side over the bars, "default-WN",
    "default-BN", "V-FORGE"; one "V-FORGE" patch beside a line sample)."""
    rects = [g["rect"] for g in graphs]
    cands = []
    # (the page's upright rectangles and frames, read once: parts.py)
    if parts is None:
        parts = Parts(paths)
    for r in parts.rects:
        p = r["path"]
        # (or filled with a pattern, hatched: 2411.16433v1-050's "Core")
        hatched = bool(p.fill) and p.fill_rgb is None
        if not (r["filled"] or hatched) or len(p.subpaths) != 1:
            continue
        xs, ys = (r["box"][0], r["box"][2]), (r["box"][1], r["box"][3])
        w, h = r["w"], r["h"]
        # (or upright: 2411.16433v1-050's 4.1 x 10.5 pt patches, two lines
        # of words beside some)
        cx, cy = (xs[0] + xs[1]) / 2, (ys[0] + ys[1]) / 2
        # (taller outside every plot: a legend beside it)
        hmax = _SWATCH_OUT_MAX_H if not any(g[0] <= cx <= g[2] and g[1] <= cy <= g[3] for g in rects) \
            else _SWATCH_MAX_H
        if not (_SWATCH_MIN_W <= w <= _SWATCH_MAX_W and _SWATCH_MIN_H <= h <= hmax and w >= _SWATCH_ASPECT * h) \
                and not (_SWATCH_MIN_W <= h <= _SWATCH_MAX_W and _SWATCH_MIN_H <= w <= hmax and h >= _SWATCH_ASPECT * w):
            continue
        # (or just past its box: the top patch of 2305.15675v1's legend,
        # its frame reaching above the plot)
        # (upright patches: or under it within half its height - 2411.
        # 16433v1-050's legends of two rows under each bar panel)
        below = _SWATCH_BELOW if h > w else _SWATCH_PAST
        if not any(r[0] - _SWATCH_PAST * (r[2] - r[0]) < cx < r[2] + _SWATCH_PAST * (r[2] - r[0]) and
                   r[1] - below * (r[3] - r[1]) < cy < r[3] + _SWATCH_PAST * (r[3] - r[1]) for r in rects):
            continue
        inside = any(r[0] < cx < r[2] and r[1] < cy < r[3] for r in rects)
        if h > w and inside:
            continue    # (upright patches lie outside the plots: not the bars of 1 of VaskeBeaman2006-Lessonslearned-003)
        label = any(0 <= t["bbox"][0] - xs[1] <= _SWATCH_LABEL_EMS * (t["size"] or 1.0) and
                    abs(t["center"][1] - cy) <= _SWATCH_LEVEL * max(t["size"] or 1.0, h)
                    and text_of(t).strip() and not t["rotated"] for t in texts)
        if label:
            cands.append((round(xs[0], 1), cx, cy, w, h, p, inside and not p.stroke))
    out: list[Symbol] = []
    taken = set()
    cols, rows = {}, {}
    for c in cands:
        cols.setdefault(c[0], []).append(c)
        # (a row within one graph's width: 2609.01527v1-004's two figures
        # side by side, their legends on one baseline in the same colours -
        # one row, it had each colour twice and named none of the lone
        # "SMT" patches of each)
        own = next((k for k, r in enumerate(rects) if r[0] <= c[1] <= r[2]), -1)
        rows.setdefault((round(c[2] - c[4] / 2, 1), own), []).append(c)
    bar_rgbs = [tuple(rgb) for b in bars if (rgb := b.get("rgb"))]
    bar_idx = {b.get("idx") for b in bars}
    # (a lone patch that is itself a bar is no key: 2020.01.30.927558.full-
    # 023's short bars with a "*" beside them)
    cands = [c for c in cands if c[5].idx not in bar_idx]

    def bar_colour(rgb: RGB | None) -> bool:
        if rgb is None:
            return any(b.get("rgb") is None for b in bars)       # (hatched, as some bars)
        tol = max(_SWATCH_BAR_RGB, PRODUCER.colour_tolerance)    # (the producer's own: context.PRODUCER)
        return any(max(abs(u - v) for u, v in zip(rgb, q)) <= tol for q in bar_rgbs)
    groups = list(cols.values()) + list(rows.values())
    # (a lone patch: in a legend's frame, a stroked rectangle round it)
    frames = [f["box"] for f in parts.frames]

    def framed(c: tuple) -> bool:
        return any(f[0] < c[1] - c[3] / 2 and c[1] + c[3] / 2 < f[2] and f[1] < c[2] - c[4] / 2 and
                   c[2] + c[4] / 2 < f[3] and (f[2] - f[0]) < _SWATCH_FRAME_MAX * c[3] for f in frames)
    lone = [c for c in cands if bar_colour(_fill_rgb(c[5])) and framed(c)]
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
        if any(not (c[6] and id(c) in col_ids) and not bar_colour(_fill_rgb(c[5])) for c in col):
            continue
        for _, cx, cy, w, h, p, _plain in col:
            if id(p) in taken:
                continue
            taken.add(id(p))
            out.append({"shape": "square", "cx": cx, "cy": cy, "size": min(w, h), "w": w, "h": h,
                        "filled": True, "rgb": p.fill_rgb, "idx": p.idx,
                        "clip": p.clip, "patch": True})
    return out


_SWATCH_BAR_RGB = 0.01  # a lone patch of a bar's colour: each channel within 0.01
_SWATCH_PAST = 0.1      # patches inside a graph or within 10% of its size past it
_SWATCH_FRAME_MAX = 15  # a lone patch's legend frame at most 15 patches wide
