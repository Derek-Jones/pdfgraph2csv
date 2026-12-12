"""Polar and radar charts: rings round one centre crossed by spokes, the radius
read from the labels along a spoke, the angle from the labels round the
outer ring.
"""

from __future__ import annotations

import math
import re

from ..geometry import tolerance, union_box, vertices
from ..model import (
    LinearMap,
    Path,
    Text,
    text_of,
)
from ..scales import fit_axis
from .radial_common import Chart, Ring, distinct_corners

_RING_MIN_PT = 10        # a ring (grid circle or polygon) is 10 pt across or more
_RING_ROUND = 0.02       # its corners at one distance from its middle within 2%
_RING_CLOSE = 0.02       # closed: its ends within 2% of its radius
_RING_EVEN_DEG = 3.0     # a polygon's corners evenly spread within 3 degrees
_POLY_MAX = 16           # a polygon ring has 3 to 16 corners
_CIRCLE_LINES = 24       # a circle drawn with lines has 24 corners or more
_CENTRE_PT = 1.5         # rings share a centre within 1.5 pt (or 1% of their radius)
_CENTRE_FRAC = 0.01
_SPOKE_REACH = 0.5       # a spoke reaches half the outer ring or more
_SPOKE_END = 0.05        # (starting within 5% of it from the centre)


def _ring(p: Path) -> Ring | None:
    """The ring a stroked path draws (one closed subpath whose corners all
    lie at one distance from their middle: a circle of curves or of 24 or
    more lines, or a regular polygon of 3 to 16 corners), or None."""
    if not p.stroke or len(p.subpaths) != 1:
        return None
    sp = p.subpaths[0]
    if len(sp.segs) < 3:
        return None                       # (most strokes: a quick no)
    raw = vertices(sp)
    pts = distinct_corners(raw)
    curves = sp.segs.has_curves()
    n = len(pts)
    if n < 3 or (not curves and _POLY_MAX < n < _CIRCLE_LINES) or (curves and n < 4):
        return None
    cx, cy = sum(q[0] for q in pts) / n, sum(q[1] for q in pts) / n
    ds = [math.hypot(q[0] - cx, q[1] - cy) for q in pts]
    r = sum(ds) / n
    if 2 * r < _RING_MIN_PT or max(abs(d - r) for d in ds) > _RING_ROUND * r:
        return None
    if math.dist(raw[0], raw[-1]) > _RING_CLOSE * r and not sp.closed:
        return None
    angles = sorted(math.degrees(math.atan2(q[1] - cy, q[0] - cx)) % 360 for q in pts)
    if curves or n >= _CIRCLE_LINES:
        return Ring(p.idx, cx, cy, r, 0, [])
    step = 360.0 / n
    gaps = [(b - a) for a, b in zip(angles, angles[1:] + [angles[0] + 360])]
    if any(abs(g - step) > _RING_EVEN_DEG for g in gaps):
        return None
    return Ring(p.idx, cx, cy, r, n, angles)


def ring_groups(paths: list[Path]) -> list[list[Ring]]:
    """Rings sharing a centre, two or more of one kind (circles, or
    polygons of one number of corners), largest last."""
    rings = [r for p in paths if (r := _ring(p)) is not None]
    groups: list[list[Ring]] = []
    for r in sorted(rings, key=lambda r: r.r):
        for g in groups:
            o = g[0]
            if o.n == r.n and math.hypot(o.cx - r.cx, o.cy - r.cy) <= tolerance(_CENTRE_PT, _CENTRE_FRAC, r.r):
                g.append(r)
                break
        else:
            groups.append([r])
    return [g for g in groups if len({round(r.r, 1) for r in g}) >= 2]


def _spokes(paths: list[Path], cx: float, cy: float, big: float) -> list[tuple[float, int]]:
    """(direction in degrees, drawing step) of the straight strokes from
    the centre out to half the outer radius or more."""
    out = []
    for p in paths:
        if not p.stroke or len(p.subpaths) != 1:
            continue
        sp = p.subpaths[0]
        pts = distinct_corners(vertices(sp))
        if len(pts) != 2 or sp.segs.has_curves():
            continue
        a, b = sorted(pts, key=lambda q: math.hypot(q[0] - cx, q[1] - cy))
        if math.hypot(a[0] - cx, a[1] - cy) > _SPOKE_END * big:
            continue
        length = math.hypot(b[0] - cx, b[1] - cy)
        if _SPOKE_REACH * big <= length <= (1 + _SPOKE_END) * big:
            out.append((math.degrees(math.atan2(b[1] - cy, b[0] - cx)) % 360, p.idx))
    return out


# (a degree sign, or the ring operator or the "?" of an unmapped glyph
# in its place: matplotlib's pgf backend sets $^\\circ$ in a TeX font with
# no Unicode map - the user's matplotlib-pgfpdflatex-kinds page 6)
_DEGREE_RE = re.compile(r"\s*([+\-−]?\d+(?:\.\d+)?)\s*[°∘◦?]\s*")
_OUTER_EMS = 4.0         # labels round a ring within 4 font sizes past it
_OUTER_IN = 0.9          # (from 0.9 of its radius)
_ANGLE_FIT_DEG = 3.0     # angle labels agree with one turn within 3 degrees
_ANGLE_MIN = 3           # a polar plot has 3 angle labels or more
_SPOKE_SNAP_DEG = 5.0    # an angle label's spoke within 5 degrees of it
_CATEGORY_MIN = 3        # a radar chart has 3 categories or more
_RADIAL_PAIR_EMS = 1.0   # a radius label within a font size of its ring
_RADIAL_PAIR_FRAC = 0.06  # (or 6% of the outer radius)
_RADIAL_FIT = 0.02       # radius labels fit one scale within 2% of their range
_RADIAL_SHIFT_EMS = 0.3  # (each off its ring by one shift within 0.3 of a font size)


def _turn(labels: list[tuple[float, float]]) -> tuple[float, float, float] | None:
    """(direction +1 counter-clockwise or -1 clockwise, offset, worst
    misfit in degrees) of the angle labels [(page direction, value)]: value
    = direction * page direction + offset (mod 360).  None if neither
    direction fits within 3 degrees."""
    best = None
    for s in (1.0, -1.0):
        offs = [(v - s * phi) % 360 for phi, v in labels]
        # circular mean of the offsets, and the worst one's distance
        mx = sum(math.cos(math.radians(o)) for o in offs)
        my = sum(math.sin(math.radians(o)) for o in offs)
        o0 = math.degrees(math.atan2(my, mx)) % 360
        worst = max(abs((o - o0 + 180) % 360 - 180) for o in offs)
        if best is None or worst < best[2]:
            best = (s, o0, worst)
    return best if best is not None and best[2] <= _ANGLE_FIT_DEG else None


def _radial_map(rings: list[Ring], inner: list[tuple[float, Text]], big: float
                ) -> tuple[LinearMap, list[tuple[float, float]]] | None:
    """The radial scale: each number inside the outer ring paired with the
    ring nearest its distance from the centre (within a font size, or 6%
    of the outer radius), the values fitted to the rings' radii (value = a
    r + b) within 2% of their range; failing pairs, the labels' own
    distances (three or more).  Returns (scale, [(radius, label value)])
    or None."""
    radii = sorted({round(r.r, 2) for r in rings})
    nums = [(d, float(v), t.get("size") or 1.0) for d, t in inner if isinstance((v := t.get("value")), (int, float))]
    # (a label stands off its ring by the same amount as the others: the
    # shift that pairs every label with a ring of its own and fits one
    # scale best - not each label's nearest ring, which may be the frame
    # just past the last grid ring, radar3)
    best: tuple[tuple[int, float, float], list[tuple[float, float]]] | None = None
    for d0, _v0, s0 in nums:
        for r0 in radii:
            if abs(d0 - r0) > max(_RADIAL_PAIR_EMS * s0, _RADIAL_PAIR_FRAC * big):
                continue
            shift = d0 - r0
            got: dict[float, float] = {}
            for d, v, sz in nums:
                near = min(radii, key=lambda rr: abs(rr - (d - shift)))
                if abs(near - (d - shift)) <= _RADIAL_SHIFT_EMS * sz and near not in got:
                    got[near] = v
            cand = sorted(got.items())
            if len(cand) < 2 or len({v for _, v in cand}) < 2:
                continue
            m = fit_axis(cand)
            if m is None or m["kind"] != "linear" or m["n"] < len(cand):
                continue
            key = (-len(cand), m["resid"], abs(shift))
            if best is None or key < best[0]:
                best = (key, cand)
    pairs: dict[float, float] = dict(best[1]) if best is not None else {}
    pts = sorted(pairs.items())
    if len(pts) < 2 or len({v for _, v in pts}) < 2:
        pts = sorted((d, float(v)) for d, t in inner if isinstance((v := t.get("value")), (int, float)))
        if len(pts) < 3:
            return None
    m = fit_axis(pts)
    if m is None or m["kind"] != "linear" or m["n"] < len(pts) or m["resid"] > _RADIAL_FIT:
        return None
    return m, pts


def _outer_and_inner(texts: list[Text], cx: float, cy: float, big: float) -> tuple[list[tuple[float, Text]], list[tuple[float, Text]]]:
    """Texts round the outer ring ([(direction, text)]) and numbers inside
    it ([(distance, text)])."""
    outer: list[tuple[float, Text]] = []
    inner: list[tuple[float, Text]] = []
    for t in texts:
        if not text_of(t).strip():
            continue
        x, y = t["center"]
        d = math.hypot(x - cx, y - cy)
        s = t.get("size") or 1.0
        number = t.get("value") is not None and not _DEGREE_RE.fullmatch(text_of(t))
        if number and d < big + _RADIAL_PAIR_EMS * s:
            inner.append((d, t))           # (the outer ring's own label stands just past it)
        elif _OUTER_IN * big <= d <= big + _OUTER_EMS * s:
            outer.append((math.degrees(math.atan2(y - cy, x - cx)) % 360, t))
    return outer, inner


def round_chart(group: list[Ring], paths: list[Path], texts: list[Text]) -> Chart | None:
    """A polar plot or a radar chart on a group of rings, or None."""
    big = group[-1].r
    cx, cy = group[-1].cx, group[-1].cy
    outer, inner = _outer_and_inner(texts, cx, cy, big)
    spokes = _spokes(paths, cx, cy, big)
    box = (cx - big, cy - big, cx + big, cy + big)
    degrees = [(phi, float(m.group(1).replace("−", "-"))) for phi, t in outer
               if (m := _DEGREE_RE.fullmatch(t["text"]))]
    chart: Chart
    if len(degrees) >= _ANGLE_MIN:
        turn = _turn(degrees)
        if turn is None:
            return None
        # (a label's middle stands only near its angle: the spokes drawn
        # at the labels' angles, where there are, give them exactly -
        # matplotlib's grid every 45 degrees, mpl-polar)
        on_spokes = []
        for phi, v in degrees:
            near = min((abs((a - phi + 180) % 360 - 180), a) for a, _ in spokes) if spokes else None
            if near is not None and near[0] <= _SPOKE_SNAP_DEG:
                on_spokes.append((near[1], v))
        if len(on_spokes) == len(degrees):
            exact = _turn(on_spokes)
            if exact is not None:
                turn = exact
        chart = Chart("polar", box)
        chart.turn = (turn[0], turn[1])
        chart.angle_ticks = sorted(v % 360 for _, v in degrees)
    else:
        words = [(phi, t) for phi, t in outer if re.search(r"[^\W\d_]", t["text"]) and t.get("value") is None]
        if len(words) < _CATEGORY_MIN:
            return None
        # the spokes' directions: the polygon rings' corners, else the
        # spokes drawn, else the categories' own
        if group[-1].n:
            dirs = list(group[-1].angles)
        elif len(spokes) >= _CATEGORY_MIN:
            dirs = sorted({round(a, 1) for a, _ in spokes})
        else:
            dirs = sorted(phi for phi, _ in words)
        half = 180.0 / max(len(dirs), 1)
        named: list[tuple[float, str]] = []
        for a in dirs:
            cands = [(abs((phi - a + 180) % 360 - 180), t) for phi, t in words]
            cands = [(d, t) for d, t in cands if d <= half]
            if cands:
                named.append((a, text_of(min(cands, key=lambda dt: dt[0])[1]).strip()))
        if len(named) < _CATEGORY_MIN or len({n for _, n in named}) < len(named):
            return None
        chart = Chart("radar", box)
        # (ranked clockwise from the top)
        chart.spokes = sorted(named, key=lambda an: (90.0 - an[0]) % 360)
    chart.cx, chart.cy, chart.big = cx, cy, big
    got = _radial_map(group, inner, big)
    if got is None:
        return None
    chart.rmap, chart.radial_ticks = got
    chart.grid = {r.idx for r in group} | {i for _, i in spokes}
    chart.label_box = union_box([box, *[t["bbox"] for _, t in outer], *[t["bbox"] for _, t in inner]])
    chart.labels = {id(t) for _, t in outer} | {id(t) for _, t in inner}
    return chart
