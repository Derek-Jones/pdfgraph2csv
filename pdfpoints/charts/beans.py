"""Bean plots of two halves (R's beanplot, side="both"): two filled
densities meeting on one upright middle line, one category's to each side,
a level line in each half from the middle (its mean, by default), and a
dotted line across the plot (Mohamed_Rakha_PhD-101's nine plots:
"Classical" grey, "Realistic" yellow; axes.inside_names finds their
categories)."""

from __future__ import annotations

from ..geometry import level_line, subpath_bbox, vertices
from ..model import GraphOut, Path, Point, Symbol, is_nominal

_BEAN_SEGS = 20        # a half: a filled outline of 20 edges or more (Mohamed_Rakha_PhD-101: 513)
_BEAN_MIDDLE_PT = 0.5  # the halves meet on one upright line within 0.5 pt (Mohamed_Rakha_PhD-101: 0)
_BEAN_ON_PT = 0.05     # outline corners on the middle line are its side, no density
_BEAN_LINE_PT = 0.5    # a half's line starts at the middle line within 0.5 pt (Mohamed_Rakha_PhD-101: 0)
_BEAN_ACROSS = 0.9     # a line across 90% of the plot's width or more is the overall line


def find_beans(g: GraphOut, paths: list[Path]) -> list[Symbol]:
    """The points of a two-sided bean plot over a category x axis of two
    places: each half's density outline, a corner per vertex off the middle
    line, written like a ridgeline turned on its side (`ridge`, `ridge_x`:
    x "category,width"), the width the corner's distance from the middle
    line in units of the widest corner of the two halves; each half's line
    (shape bean-line) at its category; a line across the plot (shape line)
    at both categories.  [] if the plot is no such bean."""
    xa = g["x"]
    if not is_nominal(xa) or len(xa["map"].get("ticks") or ()) != 2:
        return []
    x0, y0, x1, y1 = g["rect"]
    halves = []
    for p in paths:
        if not p.fill or p.fill_rgb is None or len(p.subpaths) != 1 or len(p.subpaths[0].segs) < _BEAN_SEGS:
            continue
        b = subpath_bbox(p.subpaths[0])
        # (running out of the plot, clipped: Mohamed_Rakha_PhD-101's
        # OpenOffice "Realistic" half below 0.2)
        if x0 <= b[0] and b[2] <= x1 and b[1] < y1 and b[3] > y0:
            halves.append((b, p))
    if len(halves) != 2:
        return []
    (lb, lp), (rb, rp) = sorted(halves, key=lambda h: h[0][0])
    if abs(lb[2] - rb[0]) > _BEAN_MIDDLE_PT or lp.fill_rgb == rp.fill_rgb:
        return []
    mid = (lb[2] + rb[0]) / 2
    places = sorted(xa["map"]["ticks"])
    names = [name for _, name in places]
    sides: list[tuple[str, list[Point], Path]] = []
    for name, p in zip(names, (lp, rp)):
        sides.append((name, [q for q in vertices(p.subpaths[0]) if abs(q[0] - mid) > _BEAN_ON_PT and y0 <= q[1] <= y1], p))
    widest = max((abs(q[0] - mid) for _, pts, _ in sides for q in pts), default=0.0)
    if widest <= 0:
        return []
    out: list[Symbol] = []
    for name, pts, p in sides:
        for x, y in pts:
            out.append({"shape": "line", "cx": x, "cy": y, "size": 0.0, "filled": False, "rgb": p.fill_rgb,
                        "idx": p.idx, "ridge": (name, abs(x - mid) / widest), "ridge_x": True})
    for p in paths:
        lv = level_line(p, _BEAN_ON_PT)
        if lv is None or not (y0 <= lv[2] <= y1):
            continue
        lo, hi, y = lv
        if hi - lo >= _BEAN_ACROSS * (x1 - x0):
            for cx, _name in places:
                out.append({"shape": "line", "cx": cx, "cy": y, "size": 0.0, "filled": False, "rgb": p.stroke_rgb,
                            "idx": p.idx})
        elif abs(hi - mid) <= _BEAN_LINE_PT and lo >= x0 - _BEAN_LINE_PT:
            out.append({"shape": "bean-line", "cx": places[0][0], "cy": y, "size": hi - lo, "filled": True,
                        "rgb": p.stroke_rgb, "idx": p.idx})
        elif abs(lo - mid) <= _BEAN_LINE_PT and hi <= x1 + _BEAN_LINE_PT:
            out.append({"shape": "bean-line", "cx": places[1][0], "cy": y, "size": hi - lo, "filled": True,
                        "rgb": p.stroke_rgb, "idx": p.idx})
    for sym in out:
        sym["bean"] = True        # (no legend key: naming.legend.keys)
    return out
