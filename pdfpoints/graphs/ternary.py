"""Ternary plots: an equilateral triangle of three axes, each read from 0 to
100 along one side, their labels and ticks found along the sides.
"""

from __future__ import annotations

import math

from ..geometry import union_box, vertices
from ..model import (
    Box,
    Path,
    Point,
    Text,
)
from ..scales import fit_axis, map_number
from .radial_common import Chart, TernarySide, distinct_corners

_TRI_SIDES = 0.06        # a ternary triangle's sides equal within 6%
_TRI_MIN_PT = 40         # and 40 pt or more long
_TRI_LABEL_EMS = 4.0     # its labels within 4 font sizes outside a side
_TRI_LABEL_FRAC = 0.1    # (or a tenth of the side)
_TRI_ALONG = 0.15        # and along it within 15% past its ends
_TRI_LABELS_MIN = 2      # two or more labels on every side
_TRI_SEG_MAX = 300       # (triangles of separate lines looked for among 300 long strokes at most)
_TICK_MAX_FRAC = 0.1     # a side's tick is under a tenth of the side long,
_TICK_ON_PT = 0.6        # one end on the side within 0.6 pt
_TICK_LABEL_EMS = 3.0    # its label within 3 font sizes of its outer end


def triangles_of(paths: list[Path]) -> list[tuple[list[Point], set[int]]]:
    """Equilateral triangles (sides within 6%, 40 pt or more) drawn as one
    stroked closed polygon, or as three straight strokes meeting at their
    ends: [(corners, drawing steps)]."""
    out: list[tuple[list[Point], set[int]]] = []
    segs: list[tuple[Point, Point, int]] = []
    for p in paths:
        if not p.stroke or len(p.subpaths) != 1:
            continue
        sp = p.subpaths[0]
        n = len(sp.segs)
        if not (n == 1 or 3 <= n <= 4) or sp.segs.has_curves():
            continue
        if n == 1:
            end = sp.segs.ends()[0]
            if math.dist(sp.start, end) >= _TRI_MIN_PT:
                segs.append((sp.start, end, p.idx))
            continue
        pts = distinct_corners(vertices(sp))
        if len(pts) == 3 and _equilateral(pts):
            out.append((pts, {p.idx}))
    if len(segs) <= _TRI_SEG_MAX:
        def meet(a: Point, b: Point) -> bool:
            return math.dist(a, b) <= 1.0
        for i, (a0, a1, ai) in enumerate(segs):
            for j in range(i + 1, len(segs)):
                b0, b1, bj = segs[j]
                for e0, e1 in ((a0, a1), (a1, a0)):
                    for f0, f1 in ((b0, b1), (b1, b0)):
                        if not meet(e1, f0):
                            continue
                        for k in range(j + 1, len(segs)):
                            c0, c1, ck = segs[k]
                            if (meet(f1, c0) and meet(c1, e0)) or (meet(f1, c1) and meet(c0, e0)):
                                tri = [e0, e1, f1]
                                if _equilateral(tri) and not any(
                                        all(min(math.dist(v, w) for w in t) <= 1.0 for v in tri) for t, _ in out):
                                    out.append((tri, {ai, bj, ck}))
    return out


def _equilateral(pts: list[Point]) -> bool:
    sides = [math.dist(pts[k], pts[(k + 1) % 3]) for k in range(3)]
    return min(sides) >= _TRI_MIN_PT and max(sides) <= (1 + _TRI_SIDES) * min(sides)


def ternary_chart(corners: list[Point], grid: set[int], paths: list[Path], texts: list[Text]) -> Chart | None:
    """A ternary plot on a triangle whose three sides each have two or more
    numbers outside them that fit a linear scale along the side (placed
    at their tick marks where they have them, else at their own middles);
    None otherwise.  The bottom side (the most level) gives x, of the other two
    the one further right y, the third z."""
    g = (sum(q[0] for q in corners) / 3, sum(q[1] for q in corners) / 3)
    sides = []
    for k in range(3):
        a, b = corners[k], corners[(k + 1) % 3]
        length = math.dist(a, b)
        ux, uy = (b[0] - a[0]) / length, (b[1] - a[1]) / length
        nx, ny = -uy, ux
        if (g[0] - a[0]) * nx + (g[1] - a[1]) * ny > 0:
            nx, ny = -nx, -ny              # (pointing out of the triangle)
        sides.append((k, a, b, length, (ux, uy), (nx, ny)))
    # tick marks: short straight strokes from a side outwards ([(side, place
    # along it, outer end)])
    ticks: list[tuple[int, float, Point]] = []
    for p in paths:
        if not p.stroke or len(p.subpaths) != 1 or p.subpaths[0].segs.has_curves():
            continue
        pts = distinct_corners(vertices(p.subpaths[0]))
        if len(pts) != 2:
            continue
        for k, a, _b, length, (ux, uy), (nx, ny) in sides:
            if math.dist(*pts) > _TICK_MAX_FRAC * length:
                continue
            ds = [(q[0] - a[0]) * nx + (q[1] - a[1]) * ny for q in pts]
            on, off = (0, 1) if abs(ds[0]) <= abs(ds[1]) else (1, 0)
            if abs(ds[on]) <= _TICK_ON_PT and ds[off] > _TICK_ON_PT:
                u = ((pts[on][0] - a[0]) * ux + (pts[on][1] - a[1]) * uy)
                if -_TICK_ON_PT <= u <= length + _TICK_ON_PT:
                    ticks.append((k, u, pts[off]))
    # grid lines' ends on a side, where a side has no tick marks: a label
    # set off from its line's end level with it, not across the side
    # (mpl-ternary drawn by hand: the slanted sides' labels 13 pt to the
    # side of the place, read 0.026 off along the side)
    def inside(q: Point) -> bool:
        # (in the triangle or on its edge: a grid line runs side to side)
        return all((q[0] - a[0]) * nx + (q[1] - a[1]) * ny <= _TICK_ON_PT for _k, a, _b, _l, _u, (nx, ny) in sides)
    ticked = {k for k, _u, _q in ticks}
    for p in paths:
        if not p.stroke or p.subpaths[0].segs.has_curves() if p.subpaths else True:
            continue
        for sp in p.subpaths:
            pts = distinct_corners(vertices(sp))
            if len(pts) != 2:
                continue
            for k, a, _b, length, (ux, uy), (nx, ny) in sides:
                if k in ticked:
                    continue
                for on, off in ((0, 1), (1, 0)):
                    d = (pts[on][0] - a[0]) * nx + (pts[on][1] - a[1]) * ny
                    u = (pts[on][0] - a[0]) * ux + (pts[on][1] - a[1]) * uy
                    d2 = (pts[off][0] - a[0]) * nx + (pts[off][1] - a[1]) * ny
                    if abs(d) <= _TICK_ON_PT and _TICK_ON_PT < u < length - _TICK_ON_PT and inside(pts[off]) and \
                            d2 < -_TICK_ON_PT:
                        ticks.append((k, u, pts[on]))
    labels: dict[int, list[tuple[float, float]]] = {k: [] for k in range(3)}
    used: list[Box] = []
    used_ids: set[int] = set()
    at_ticks: dict[int, dict[float, tuple[float, float]]] = {k: {} for k in range(3)}
    for t in texts:
        v = t.get("value")
        if not isinstance(v, (int, float)) or t.get("date"):
            continue
        x, y = t["center"]
        s = t.get("size") or 1.0
        best = None
        for k, a, _b, length, (ux, uy), (nx, ny) in sides:
            u = ((x - a[0]) * ux + (y - a[1]) * uy) / length
            d = (x - a[0]) * nx + (y - a[1]) * ny
            if -_TRI_ALONG <= u <= 1 + _TRI_ALONG and 0 < d <= max(_TRI_LABEL_EMS * s, _TRI_LABEL_FRAC * length) and \
                    (best is None or d < best[0]):
                best = (d, k, u * length)
        if best is not None:
            labels[best[1]].append((best[2], float(v)))
            used.append(t["bbox"])
            used_ids.add(id(t))
            # (its tick: the one whose outer end is nearest, within 3 font
            # sizes - a label stands off its tick along the tick's slant,
            # so its own place along the side is off by as much)
            mine = [(math.dist(q, (x, y)), u) for k, u, q in ticks if k == best[1]]
            if mine:
                dd, u = min(mine)
                # (one label to a tick, the nearest: a corner's tick has
                # the next side's first label near it too)
                if dd <= _TICK_LABEL_EMS * s and (u not in at_ticks[best[1]] or dd < at_ticks[best[1]][u][0]):
                    at_ticks[best[1]][u] = (dd, float(v))
    fits: list[TernarySide] = []
    for k, a, b, length, _u, _n in sides:
        pairs = labels[k]
        if len(at_ticks[k]) >= _TRI_LABELS_MIN:
            pairs = sorted((u, v) for u, (_d, v) in at_ticks[k].items())
        if len(pairs) < _TRI_LABELS_MIN:
            return None
        m = fit_axis(pairs, rescue=True)
        if m is None or m["kind"] != "linear" or m["a"] == 0:
            return None
        lo, hi = map_number(m, 0.0), map_number(m, length)
        # (the corner its values rise towards: b at the side's end, else a)
        rise = (k + 1) % 3 if hi > lo else k
        fits.append(TernarySide(side=k, corner=rise, v0=min(lo, hi), top=max(lo, hi), map=m, ticks=sorted(pairs),
                                a=a, b=b, length=length))
    # bottom, right, left
    level = min(fits, key=lambda f: abs(f["b"][1] - f["a"][1]) / f["length"])
    rest = [f for f in fits if f is not level]
    rest.sort(key=lambda f: -(f["a"][0] + f["b"][0]))
    xs, ys = [q[0] for q in corners], [q[1] for q in corners]
    chart = Chart("ternary", (min(xs), min(ys), max(xs), max(ys)))
    chart.corners = list(corners)
    chart.sides = [level] + rest
    chart.grid = set(grid)
    chart.label_box = union_box([chart.box, *used])
    chart.labels = used_ids
    return chart
