"""Ridgeline (joy) plots: a curve per category, each drawn over its own
baseline at the category's place up the y axis (no y scale), overlapping
the next.
"""

from __future__ import annotations

from ..geometry import median, vertices
from ..model import RGB, GraphOut, Path, Point, Symbol, text_of
from .areas import band_chains

_RIDGE_MIN = 3          # a ridgeline plot has 3 ridges or more
_RIDGE_EVEN = 0.1       # its baselines evenly spaced within 10%
_RIDGE_POINTS = 5       # a ridge has 5 corners or more
_RIDGE_SPAN = 0.3       # spanning 30% of the plot or more
_RIDGE_BASE = 0.25      # its lowest corner within a quarter of the spacing above its baseline
_RIDGE_SHARE = 0.5      # ridges at half the categories or more


def _even_step(places: list[float]) -> float | None:
    """The spacing of evenly spaced places (each gap within the allowed
    share of the median gap), or None."""
    gaps = [b - a for a, b in zip(places, places[1:])]
    step = median(gaps)
    if step <= 0 or any(abs(g - step) > _RIDGE_EVEN * step for g in gaps):
        return None
    return step


def _curve(p: Path) -> list[Point] | None:
    """The corners of a stroked line running left to right (or right to
    left) with no curves, or None."""
    if not p.stroke or len(p.subpaths) != 1 or p.subpaths[0].segs.has_curves():
        return None
    pts = vertices(p.subpaths[0])
    if len(pts) < _RIDGE_POINTS:
        return None
    xs = [q[0] for q in pts]
    if not (all(b >= a for a, b in zip(xs, xs[1:])) or all(b <= a for a, b in zip(xs, xs[1:]))):
        return None
    return pts


def find_ridges(graph: GraphOut, paths: list[Path]) -> list[Symbol]:
    """The ridges of a ridgeline plot (mpl-ridgeline: five densities, a
    filled area and a black line each, over the days up a category y
    axis): in a graph with a category y axis of 3 categories or more,
    evenly spaced (within 10%), and a numeric x axis, the stroked lines
    running left to right (5 corners or more, over 30% of the plot) whose
    lowest corner lies within a quarter of the spacing above a category's
    place - that category's ridge; failing lines, the tops of filled
    areas over a level bottom at a category's place.  Ridges at half the
    categories or more (three at least) make a ridgeline plot.  Each
    corner is a point ("line") recording its category and its height
    over the baseline in units of the spacing (`ridge`: written y
    "category,height").  [] otherwise."""
    my, mx = graph["y"]["map"], graph["x"]["map"]
    if graph.get("rot") or mx["kind"] == "nominal":
        return []
    if my["kind"] == "nominal":
        ticks = sorted(my["ticks"], key=lambda t: t[0])
    else:
        # (names read as dates make a date scale, not categories: rows
        # labelled Jan, Apr, Jul - make-test-pdfs.sh's
        # thr-charts.ridges._RIDGE_MIN; every label a word, they name the rows)
        labs = [(t, text_of(tx).strip()) for (t, _v), tx in (graph["y"].get("labels") or ())]
        if not labs or not all(any(c.isalpha() for c in n) and not any(c.isdigit() for c in n) for _, n in labs):
            return []
        ticks = sorted(labs)
    if len(ticks) < _RIDGE_MIN:
        return []
    places = [p for p, _ in ticks]
    step = _even_step(places)
    if step is None:
        return []
    x0, _y0, x1, _y1 = graph["rect"]
    w = x1 - x0

    def category(base: float) -> int | None:
        k = min(range(len(places)), key=lambda i: abs(places[i] - base))
        return k if -0.02 * step <= base - places[k] <= _RIDGE_BASE * step else None

    ridges: list[tuple[int, list[Point], RGB | None, int]] = []
    for p in paths:
        pts = _curve(p)
        if pts is None or abs(pts[-1][0] - pts[0][0]) < _RIDGE_SPAN * w or \
                not all(x0 - 1 <= q[0] <= x1 + 1 for q in pts):
            continue
        k = category(min(q[1] for q in pts))
        if k is not None:
            ridges.append((k, pts, p.stroke_rgb, p.idx))
    if len({k for k, *_ in ridges}) < max(_RIDGE_MIN, _RIDGE_SHARE * len(places)):
        ridges = []
        tol = max(1.0, 0.01 * w)
        for p in paths:
            ch = band_chains(p, graph["rect"], tol, _RIDGE_POINTS, inside=False, repeats=True)
            if ch is None or ch[0][-1] - ch[0][0] < _RIDGE_SPAN * w or max(ch[2]) - min(ch[2]) > 0.01 * step:
                continue
            k = category(min(ch[2]))
            if k is not None:
                ridges.append((k, list(zip(ch[0], ch[1])), p.fill_rgb, p.idx))
        if len({k for k, *_ in ridges}) < max(_RIDGE_MIN, _RIDGE_SHARE * len(places)):
            return []
    out: list[Symbol] = []
    for k, pts, rgb, idx in ridges:
        name = str(ticks[k][1])
        for x, y in pts:
            out.append({"shape": "line", "cx": x, "cy": y, "size": 0.0, "filled": False, "rgb": rgb,
                        "idx": idx, "ridge": (name, (y - places[k]) / step)})
    return out


_TURNED_BASE_PT = 0.02  # a turned ridge's baseline: corners level in x within 0.02 pt (Maj-Petr_PhD-135)


def find_turned_ridges(graph: GraphOut, paths: list[Path]) -> list[Symbol]:
    """A ridgeline plot turned on its side (Maj-Petr_PhD-135: a density of
    coefficients for each year, each a filled area left of an upright
    baseline at its year, the coefficients up a y scale): the labels of
    the x axis (3 or more, evenly spaced within 10%) are the categories;
    a ridge is a filled closed outline of one contour with 5 corners or
    more on an upright straight side (its baseline: corners level in x
    within 0.02 pt) and the rest on one side of it, no wider than the
    spacing, spanning 30% of the plot's height or more, its baseline
    within a quarter of the spacing of a label's place (slanted labels
    are placed by their ends).  Ridges at half the categories or more
    (three at least), at different categories.  Each corner off the
    baseline - the curve, the leftmost at each height - is a point
    ("line") recording its category and its distance from the baseline
    in units of the spacing (`ridge`, `ridge_x`: written x
    "category,height").  [] otherwise."""
    if graph.get("rot") or graph["y"]["map"]["kind"] == "nominal":
        return []
    labs = sorted((t, text_of(tx).strip()) for (t, _v), tx in (graph["x"].get("labels") or ()))
    if len(labs) < _RIDGE_MIN:
        return []
    places = [t for t, _ in labs]
    step = _even_step(places)
    if step is None:
        return []
    x0, y0, x1, y1 = graph["rect"]
    ridges: list[tuple[int, list[Point], float, RGB | None, int]] = []
    for p in paths:
        if not p.fill or len(p.subpaths) != 1:
            continue
        pts = vertices(p.subpaths[0])
        if len(pts) < 2 * _RIDGE_POINTS:
            continue
        xs = [q[0] for q in pts]
        ys = [q[1] for q in pts]
        lo, hi = min(xs), max(xs)
        if hi - lo > step or hi - lo <= 0 or max(ys) - min(ys) < _RIDGE_SPAN * (y1 - y0) or \
                lo < x0 - 1 or hi > x1 + 1:
            continue
        for base, sign in ((hi, -1.0), (lo, 1.0)):
            if sum(1 for x in xs if abs(x - base) <= _TURNED_BASE_PT) >= _RIDGE_POINTS:
                break
        else:
            continue
        k = min(range(len(places)), key=lambda i: abs(places[i] - base))
        if abs(places[k] - base) > _RIDGE_BASE * step:
            continue
        # (the curve: the corner farthest from the baseline at each height)
        far: dict[float, Point] = {}
        for q in pts:
            key = round(q[1], 3)
            if key not in far or sign * (q[0] - far[key][0]) > 0:
                far[key] = q
        ridges.append((k, sorted(far.values(), key=lambda q: q[1]), base, p.fill_rgb, p.idx))
    cats = {k for k, *_ in ridges}
    if len(cats) < max(_RIDGE_MIN, _RIDGE_SHARE * len(places)) or len(cats) < len(ridges):
        return []
    out: list[Symbol] = []
    for k, pts, base, rgb, idx in ridges:
        for x, y in pts:
            out.append({"shape": "line", "cx": x, "cy": y, "size": 0.0, "filled": False, "rgb": rgb,
                        "idx": idx, "ridge": (labs[k][1], abs(x - base) / step), "ridge_x": True})
    return out
