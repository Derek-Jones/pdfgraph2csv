"""Charts with no x and y axes: polar plots (angles labelled in degrees
round a ring, radii along a spoke), radar (spider) charts (categories at
the ends of spokes, values out from the centre), ternary plots (three
scales on the sides of a triangle, each point a composition) and parallel
coordinates (upright axes side by side, each with a scale of its own and
a name, records drawn as lines across them).

They are found apart from the graphs of the graphs package
(find_radial), before the page's markers are read; the markers inside
them are then taken from the page's symbols (take_symbols), and once the
other graphs are done each chart gives its rows (radial_rows):

* polar: x_coord the angle (degrees, as the labels count them), y_coord
  the radius on the radial scale;
* radar: x_coord the category of the nearest spoke, y_coord the value;
* ternary: x_coord, y_coord and z_coord the components read on the
  bottom, right and left sides (each point's barycentric weight of the
  corner its side's labels rise towards, on that side's scale);
* parallel coordinates: x_coord the name of the axis a point stands on,
  y_coord its value on that axis's scale.

Markers are points; so are the corners of data lines and filled
polygons (the polygon's closing corner, a repeat of its first, is not;
nor a filled polygon drawn again as its outline; nor a line joining
markers).  Series take the name of a legend sample of their colour (a
short line or patch beside a text) outside the chart.
"""

from __future__ import annotations

import math
import re
from collections.abc import Iterable, Sequence
from typing import Any

from ..colours import color_name
from ..geometry import median, overlap_share, path_bbox, vertices
from ..model import (
    RGB,
    Axis,
    Box,
    GraphGeometry,
    GraphOut,
    LinearMap,
    NameTicks,
    NominalMap,
    Path,
    Point,
    ScaleTicks,
    Symbol,
    Text,
    Ticks,
    text_of,
)
from ..scales import fit_axis, map_number, value_digits

# --- rings, spokes and triangles ------------------------------------------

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
_MERGE_PT = 0.01         # corners within 0.01 pt are one


def _corners(sp_pts: Sequence[Point]) -> list[Point]:
    """A subpath's corners less repeats (and less the closing corner)."""
    q: list[Point] = []
    for v in sp_pts:
        if not q or math.dist(v, q[-1]) >= _MERGE_PT:
            q.append(v)
    if len(q) > 2 and math.dist(q[0], q[-1]) < _MERGE_PT:
        q.pop()
    return q


class Ring:
    """A grid ring: a circle, or a regular polygon (a radar chart's grid),
    round (cx, cy) at radius r; `n` its corners (0 for a circle) and
    `angles` their directions (degrees)."""

    def __init__(self, idx: int, cx: float, cy: float, r: float, n: int, angles: list[float]) -> None:
        self.idx, self.cx, self.cy, self.r, self.n, self.angles = idx, cx, cy, r, n, angles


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
    pts = _corners(raw)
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


def _ring_groups(paths: list[Path]) -> list[list[Ring]]:
    """Rings sharing a centre, two or more of one kind (circles, or
    polygons of one number of corners), largest last."""
    rings = [r for p in paths if (r := _ring(p)) is not None]
    groups: list[list[Ring]] = []
    for r in sorted(rings, key=lambda r: r.r):
        for g in groups:
            o = g[0]
            if o.n == r.n and math.hypot(o.cx - r.cx, o.cy - r.cy) <= max(_CENTRE_PT, _CENTRE_FRAC * r.r):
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
        pts = _corners(vertices(sp))
        if len(pts) != 2 or sp.segs.has_curves():
            continue
        a, b = sorted(pts, key=lambda q: math.hypot(q[0] - cx, q[1] - cy))
        if math.hypot(a[0] - cx, a[1] - cy) > _SPOKE_END * big:
            continue
        length = math.hypot(b[0] - cx, b[1] - cy)
        if _SPOKE_REACH * big <= length <= (1 + _SPOKE_END) * big:
            out.append((math.degrees(math.atan2(b[1] - cy, b[0] - cx)) % 360, p.idx))
    return out


# --- the scales -------------------------------------------------------------

# (a degree sign, or the ring operator or the "?" of an unmapped glyph
# in its place: matplotlib's pgf backend sets $^\\circ$ in a TeX font with
# no Unicode map - the user's matplotlib-pgfpdflatex-kinds page 6)
_DEGREE_RE = re.compile(r"\s*([+\-−]?\d+(?:\.\d+)?)\s*[°∘◦?]\s*")
_OUTER_EMS = 4.0         # labels round a ring within 4 font sizes past it
_OUTER_IN = 0.9          # (from 0.9 of its radius)
_ANGLE_FIT_DEG = 3.0     # angle labels agree with one turn within 3 degrees
_ANGLE_MIN = 3           # a polar plot has 3 angle labels or more
_SPOKE_SNAP_DEG = 5.0    # an angle label's spoke within 5 degrees of it
_ANGLE_ZERO = 1e-5       # an angle within 1e-5 degrees of 0 (or 360) is 0
_ANGLE_ZERO_PT = 0.002   # (or within 0.002 pt of its direction)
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


class Chart:
    """A polar, radar or ternary chart found on a page: its kind, region
    (`box`) and the scales that turn a page position into its values."""

    def __init__(self, kind: str, box: Box) -> None:
        self.kind = kind
        self.box = box
        self.cx = self.cy = self.big = 0.0
        self.rmap: LinearMap | None = None
        self.radial_ticks: list[tuple[float, float]] = []   # (radius, value) of its labels
        self.turn: tuple[float, float] = (1.0, 0.0)
        self.angle_ticks: list[float] = []
        self.spokes: list[tuple[float, str]] = []           # radar: (direction, category)
        self.grid: set[int] = set()                         # drawing steps of its grid
        self.corners: list[Point] = []                      # ternary: A, B, C
        self.sides: list[dict[str, Any]] = []               # ternary: per side (bottom, right, left)
        self.symbols: list[Symbol] = []
        self.parallel: list[tuple[float, str, Axis]] = []  # parallel: (x of each axis, its name, the axis)
        self.label_box: Box = box                           # its box and labels (its graph's box)
        self.labels: set[int] = set()                       # ids of its scales' labels (no titles)

    # polar and radar
    def inside(self, x: float, y: float, slack: float = 0.0) -> bool:
        if self.kind == "parallel":
            x0, y0, x1, y1 = self.box
            mx, my = slack * (x1 - x0) + _ON_AXIS_PT, slack * (y1 - y0) + _ON_AXIS_PT
            return x0 - mx <= x <= x1 + mx and y0 - my <= y <= y1 + my
        if self.kind == "ternary":
            w = self.weights(x, y)
            return min(w) >= -slack
        return math.hypot(x - self.cx, y - self.cy) <= self.big * (1 + slack)

    def radius_value(self, x: float, y: float) -> float:
        assert self.rmap is not None
        return map_number(self.rmap, math.hypot(x - self.cx, y - self.cy))

    def angle_value(self, x: float, y: float) -> float:
        phi = math.degrees(math.atan2(y - self.cy, x - self.cx))
        v = (self.turn[0] * phi + self.turn[1]) % 360
        # (within 1e-5 degrees of 0, or 0.002 pt of its direction at this
        # radius: rsvg rounds coordinates, its 0 degree points read 359.9998
        # at 125 pt - the user's matplotlib-svg-rsvg-kinds page 6)
        r = math.hypot(x - self.cx, y - self.cy)
        zero = max(_ANGLE_ZERO, math.degrees(_ANGLE_ZERO_PT / r)) if r > 0 else _ANGLE_ZERO
        return 0.0 if abs(v - 360) < zero or abs(v) < zero else v

    def axis_at(self, x: float) -> int | None:
        """The parallel axis a point at x stands on (within 1 pt)."""
        for k, (ax, _name, _a) in enumerate(self.parallel):
            if abs(x - ax) <= _ON_AXIS_PT:
                return k
        return None

    def spoke_of(self, x: float, y: float) -> tuple[int, str]:
        """(rank clockwise from the top, category) of the spoke nearest the
        direction of (x, y)."""
        phi = math.degrees(math.atan2(y - self.cy, x - self.cx)) % 360
        k = min(range(len(self.spokes)), key=lambda i: abs((self.spokes[i][0] - phi + 180) % 360 - 180))
        return k, self.spokes[k][1]

    # ternary
    def weights(self, x: float, y: float) -> tuple[float, float, float]:
        (ax, ay), (bx, by), (cx, cy) = self.corners
        det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
        wa = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / det
        wb = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / det
        return wa, wb, 1.0 - wa - wb

    def components(self, x: float, y: float) -> list[float]:
        """The value of each side's component (bottom, right, left) at
        (x, y): v0 + (S - v0) * weight of the corner its labels rise to."""
        w = self.weights(x, y)
        return [sd["v0"] + (sd["top"] - sd["v0"]) * w[sd["corner"]] for sd in self.sides]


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


def _round_chart(group: list[Ring], paths: list[Path], texts: list[Text]) -> Chart | None:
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
    chart.label_box = _union(box, [t["bbox"] for _, t in outer] + [t["bbox"] for _, t in inner])
    chart.labels = {id(t) for _, t in outer} | {id(t) for _, t in inner}
    return chart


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


def _triangles(paths: list[Path]) -> list[tuple[list[Point], set[int]]]:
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
        pts = _corners(vertices(sp))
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


def _ternary_chart(corners: list[Point], grid: set[int], paths: list[Path], texts: list[Text]) -> Chart | None:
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
        pts = _corners(vertices(p.subpaths[0]))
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
            pts = _corners(vertices(sp))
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
    fits: list[dict[str, Any]] = []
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
        fits.append({"side": k, "corner": rise, "v0": min(lo, hi), "top": max(lo, hi), "map": m, "ticks": sorted(pairs), "a": a, "b": b, "length": length})
    # bottom, right, left
    level = min(fits, key=lambda f: abs(f["b"][1] - f["a"][1]) / f["length"])
    rest = [f for f in fits if f is not level]
    rest.sort(key=lambda f: -(f["a"][0] + f["b"][0]))
    xs, ys = [q[0] for q in corners], [q[1] for q in corners]
    chart = Chart("ternary", (min(xs), min(ys), max(xs), max(ys)))
    chart.corners = list(corners)
    chart.sides = [level] + rest
    chart.grid = set(grid)
    chart.label_box = _union(chart.box, used)
    chart.labels = used_ids
    return chart


def _union(box: Box, more: Iterable[Box]) -> Box:
    x0, y0, x1, y1 = box
    for b in more:
        x0, y0, x1, y1 = min(x0, b[0]), min(y0, b[1]), max(x1, b[2]), max(y1, b[3])
    return x0, y0, x1, y1


_ON_AXIS_PT = 1.0        # a point on a parallel axis: within 1 pt of its line
_PAR_MIN = 3             # parallel coordinates: 3 axes or more
_PAR_SAME = 0.03         # of one extent within 3% of their length
_PAR_EVEN = 0.1          # evenly spaced within 10%
_PAR_NAME_EMS = 2.5      # each named by a word centred within 2.5 font sizes past an end
_PAR_LABELS_MIN = 3      # each with a scale of 3 labels or more


def _parallel_chart(axes: Sequence[Axis], used: set[int], texts: list[Text]) -> Chart | None:
    """Parallel coordinates: three or more upright axes that no graph
    pairs, each with a line, a numeric scale of 3 labels or more and a
    name (a text with letters centred on it within 2.5 font sizes past
    its foot or its top), of one extent (within 3% of their length) and
    evenly spaced (within 10%).  None otherwise.  mpl-parallel."""
    cands = [a for a in axes if a["orient"] == "y" and id(a) not in used and a.get("has_line") and
             a["map"]["kind"] in ("linear", "log", "func") and len(a.get("labels") or ()) >= _PAR_LABELS_MIN]
    best: list[tuple[float, str, Axis]] = []
    for a in cands:
        length = a["hi"] - a["lo"]
        row = [b for b in cands if abs(b["lo"] - a["lo"]) <= _PAR_SAME * length and
               abs(b["hi"] - a["hi"]) <= _PAR_SAME * length]
        row.sort(key=lambda b: b["pos"])
        named = []
        for b in row:
            name = None
            for t in texts:
                s = t.get("size") or 1.0
                if not re.search(r"[^\W\d_]", t.get("text") or "") or abs(t["center"][0] - b["pos"]) > _PAR_NAME_EMS * s:
                    continue
                if 0 < b["lo"] - t["center"][1] <= _PAR_NAME_EMS * s or 0 < t["center"][1] - b["hi"] <= _PAR_NAME_EMS * s:
                    name = (t.get("text") or "").strip()
                    break
            if name:
                named.append((b["pos"], name, b))
        if len(named) < _PAR_MIN or len(named) <= len(best):
            continue
        gaps = [q[0] - p[0] for p, q in zip(named, named[1:])]
        g = median(gaps)
        if g <= 0 or any(abs(d - g) > _PAR_EVEN * g for d in gaps) or len({n for _, n, _ in named}) < len(named):
            continue
        best = named
    if not best:
        return None
    xs = [x for x, _, _ in best]
    box = (min(xs), min(b["lo"] for _, _, b in best), max(xs), max(b["hi"] for _, _, b in best))
    c = Chart("parallel", box)
    c.parallel = best
    used_ids = {id(t) for _, _, b in best for _, t in b.get("labels") or ()}
    names = {n for _, n, _ in best}
    c.labels = used_ids | {id(t) for t in texts if (t.get("text") or "").strip() in names}
    c.label_box = _union(box, [t["bbox"] for _, _, b in best for _, t in b.get("labels") or ()] +
                         [t["bbox"] for t in texts if (t.get("text") or "").strip() in names])
    c.grid = set()
    return c


def find_radial(paths: list[Path], texts: list[Text], axes: Sequence[Axis] = (),
                graphs: Sequence[GraphGeometry] = ()) -> list[Chart]:
    """The polar, radar, ternary and parallel-coordinates charts of a page
    (see the module's docstring); `axes` the page's axes and `graphs` its
    graphs of axes (whose axes parallel coordinates do not take)."""
    charts: list[Chart] = []
    used = {id(g[k]) for g in graphs for k in ("x", "y", "x2", "y2") if k in g}
    par = _parallel_chart(axes, used, texts)
    if par is not None:
        charts.append(par)
    for group in _ring_groups(paths):
        c = _round_chart(group, paths, texts)
        if c is not None and not any(_overlap(c.box, o.box) for o in charts):
            charts.append(c)
    for corners, steps in _triangles(paths):
        t = _ternary_chart(corners, steps, paths, texts)
        if t is not None and not any(_overlap(t.box, o.box) for o in charts):
            charts.append(t)
    return charts


def _overlap(a: Box, b: Box) -> bool:
    """Whether two boxes share half the smaller one's area or more."""
    return overlap_share(a, b) >= 0.5


_GRAPH_INSIDE = 0.5  # a graph of axes half inside a chart is a misreading of it


def drop_covered_graphs(graphs: list[GraphGeometry], charts: list[Chart]) -> list[GraphGeometry]:
    """The graphs of x and y axes less those lying half or more inside a
    polar, radar or ternary chart (its labels and grid read as axes)."""
    def covered(g: GraphGeometry) -> bool:
        r = g["rect"]
        area = max((r[2] - r[0]) * (r[3] - r[1]), 1e-9)
        for c in charts:
            b = c.box
            w = min(r[2], b[2]) - max(r[0], b[0])
            h = min(r[3], b[3]) - max(r[1], b[1])
            if w > 0 and h > 0 and w * h >= _GRAPH_INSIDE * area:
                return True
        return False
    return [g for g in graphs if not covered(g)]


_MARK_MAX_FRAC = 0.15  # a chart's marker is under 15% of its radius (or side)
_EDGE_SLACK = 0.03     # inside it within 3%


def take_symbols(charts: list[Chart], symbols: list[Symbol]) -> list[Symbol]:
    """Give each chart the marker-sized symbols inside it; returns the
    page's other symbols."""
    rest = []
    for s in symbols:
        for c in charts:
            size = c.big if c.kind not in ("ternary", "parallel") else \
                c.sides[0]["length"] if c.kind == "ternary" else c.box[3] - c.box[1]
            if s["idx"] not in c.grid and s.get("size", 0.0) <= _MARK_MAX_FRAC * size and \
                    c.inside(s["cx"], s["cy"], _EDGE_SLACK):
                c.symbols.append(s)
                break
        else:
            rest.append(s)
    return rest


# --- rows -------------------------------------------------------------------

_LINE_MIN_FRAC = 0.05   # a data line spans 5% of the radius or more
_OUTLINE_SIZE = 1.5     # a marker's outline at most 1.5 times its size
_ON_MARK_SHARE = 0.8    # a line joining markers: 80% of its corners on one
_ON_MARK_PT = 1.0       # (within 1 pt, or half the marker's size)
_SAMPLE_MAX_PT = 40     # a legend sample is under 40 pt long
_SAMPLE_TEXT_EMS = 1.5  # its text starts within 1.5 font sizes past it
_SAMPLE_LEVEL_EMS = 0.7  # level with it within 0.7 of a font size


def _data_lines(c: Chart, paths: list[Path], texts: Sequence[Text] = ()) -> list[tuple[Path, list[Point]]]:
    """The data lines and filled polygons inside a polar or radar chart:
    [(path, corners)], a polygon drawn both filled and as its outline
    once (the outline), its closing corner left out.  Paths within a
    text's box are its glyphs (labels drawn as outlines: the user's
    matplotlib-svg-rsvg-kinds page 6, its radius labels)."""
    marks = {s["idx"] for s in c.symbols}
    boxes = [t["bbox"] for t in texts if t.get("outlined") and "bbox" in t]
    out: list[tuple[Path, list[Point]]] = []
    seen: dict[tuple[tuple[Point, ...], tuple[float, ...]], int] = {}
    for p in paths:
        if p.idx in c.grid or p.idx in marks or len(p.subpaths) != 1:
            continue
        sp = p.subpaths[0]
        pts = _corners(vertices(sp))
        if len(pts) < 2 or not all(c.inside(x, y, _EDGE_SLACK) for x, y in pts):
            continue
        b = path_bbox(p)
        if math.hypot(b[2] - b[0], b[3] - b[1]) < _LINE_MIN_FRAC * c.big:
            continue
        if any(t[0] - 0.5 <= b[0] and b[2] <= t[2] + 0.5 and t[1] - 0.5 <= b[1] and b[3] <= t[3] + 0.5 for t in boxes):
            continue
        rgb = p.stroke_rgb if p.stroke else p.fill_rgb
        if rgb is None or (not p.stroke and all(v > 0.97 for v in rgb)):
            continue                       # (a white background)
        ds = [math.hypot(x - c.cx, y - c.cy) for x, y in pts]
        if len(pts) > 2 and max(ds) - min(ds) <= _RING_ROUND * max(ds):
            continue                       # (a ring of another kind)
        key = (tuple(sorted((round(x, 1), round(y, 1)) for x, y in pts)), tuple(round(v, 3) for v in rgb))
        if key in seen:
            k = seen[key]
            if p.stroke and not out[k][0].stroke:
                out[k] = (p, pts)          # (the outline kept)
            continue
        seen[key] = len(out)
        out.append((p, pts))
    if c.symbols:
        def on_mark(q: Point) -> bool:
            return any(math.dist(q, (s["cx"], s["cy"])) <= max(_ON_MARK_PT, 0.5 * s.get("size", 0.0))
                       for s in c.symbols)
        # (nor a marker's own outline, drawn apart from its fill: centred
        # on it, no bigger - pdftocairo's copies, the user's
        # pdftocairo-outlines matplotlib-pdf-kinds page 6)
        def outline(p: Path) -> bool:
            b = path_bbox(p)
            mx, my, d = (b[0] + b[2]) / 2, (b[1] + b[3]) / 2, max(b[2] - b[0], b[3] - b[1])
            return any(math.dist((mx, my), (s["cx"], s["cy"])) <= max(_ON_MARK_PT, 0.25 * s.get("size", 0.0)) and
                       d <= _OUTLINE_SIZE * max(s.get("size", 0.0), _ON_MARK_PT) for s in c.symbols)
        out = [(p, pts) for p, pts in out
               if sum(1 for q in pts if on_mark(q)) < _ON_MARK_SHARE * len(pts) and not outline(p)]
    return out


_WEDGE_CENTRE_PT = 0.5   # a polar bar reaches the centre within 0.5 pt (or starts from an inner arc)
_WEDGE_ROUND = 0.02      # its outer arc round the centre within 2% of its radius
_WEDGE_MAX_DEG = 180.0   # and less than half a turn
_WEDGE_DEPTH = 0.2       # a bar from a bottom value: 20% of its outer radius deep or more


def _wedge_top(c: Chart, p: Path) -> Point | None:
    """The data point of a polar bar (a rose or wind-rose sector: matplotlib's
    bar() on polar axes): a filled sector whose corners lie at the centre
    (or on an inner arc round it, a bar from a bottom value, 20% of the
    outer radius deep or more: not a marker far out) and on an outer
    arc round it (within 2% of its radius), spanning less than half a turn.
    The point is the outer arc's middle - the bar's angle and its value - in
    place of the sector's corners; None if `p` is no such sector."""
    if not p.fill or len(p.subpaths) != 1:
        return None
    pts = vertices(p.subpaths[0])
    if len(pts) < 3:
        return None
    ds = [math.hypot(x - c.cx, y - c.cy) for x, y in pts]
    r_out = max(ds)
    if r_out <= _WEDGE_CENTRE_PT:
        return None
    outer = [(q, d) for q, d in zip(pts, ds) if d >= (1 - _WEDGE_ROUND) * r_out]
    rest = [d for d in ds if d < (1 - _WEDGE_ROUND) * r_out]
    if len(outer) < 2 or not rest:
        return None
    r_in = max(rest)
    if any(abs(d - r_in) > max(_WEDGE_CENTRE_PT, _WEDGE_ROUND * r_out) for d in rest):
        return None                        # (corners at more than two radii: no sector)
    if r_in > _WEDGE_CENTRE_PT and r_out - r_in < _WEDGE_DEPTH * r_out:
        return None                        # (a marker far out: no bar from the centre or a bottom)
    angs = [math.atan2(q[1] - c.cy, q[0] - c.cx) for q, _ in outer]
    ref = angs[0]
    rel = [(a - ref + math.pi) % (2 * math.pi) - math.pi for a in angs]
    lo, hi = min(rel), max(rel)
    if math.degrees(hi - lo) >= _WEDGE_MAX_DEG or hi - lo <= 1e-6:
        return None
    mid = ref + (lo + hi) / 2
    return (c.cx + r_out * math.cos(mid), c.cy + r_out * math.sin(mid))


def _parallel_lines(c: Chart, paths: list[Path]) -> list[tuple[Path, list[Point]]]:
    """The records of parallel coordinates: stroked lines with corners on
    two axes or more ([(path, its corners on the axes)]); a line along an
    axis, or a tick, stands on one."""
    out = []
    for p in paths:
        if not p.stroke or len(p.subpaths) != 1:
            continue
        pts = _corners(vertices(p.subpaths[0]))
        on = [q for q in pts if c.axis_at(q[0]) is not None and c.inside(q[0], q[1])]
        if len({c.axis_at(q[0]) for q in on}) >= 2 and len(on) == len(pts):
            out.append((p, on))
    return out


def _legend_names(c: Chart, paths: list[Path], texts: list[Text], colours: Iterable[RGB]) -> dict[tuple[float, ...], str]:
    """Series names: for each colour, the text just right of a legend
    sample of that colour outside the chart (a level stroke or a small
    filled patch, under 40 pt), when one text is found."""
    names: dict[tuple[float, ...], str] = {}
    want = {tuple(round(v, 3) for v in rgb) for rgb in colours}
    x0, y0, x1, y1 = c.box
    found: dict[tuple[float, ...], set[str]] = {}
    for p in paths:
        b = path_bbox(p)
        if b[2] - b[0] > _SAMPLE_MAX_PT or b[3] - b[1] > _SAMPLE_MAX_PT / 2 or b[2] - b[0] <= 0:
            continue
        if x0 <= 0.5 * (b[0] + b[2]) <= x1 and y0 <= 0.5 * (b[1] + b[3]) <= y1 and c.kind != "ternary" and \
                c.inside(0.5 * (b[0] + b[2]), 0.5 * (b[1] + b[3])):
            continue
        rgb = p.stroke_rgb if p.stroke else p.fill_rgb
        if rgb is None:
            continue
        key = tuple(round(v, 3) for v in rgb)
        if key not in want:
            continue
        mid = 0.5 * (b[1] + b[3])
        for t in texts:
            s = t.get("size") or 1.0
            if 0 <= t["bbox"][0] - b[2] <= _SAMPLE_TEXT_EMS * s and abs(t["center"][1] - mid) <= _SAMPLE_LEVEL_EMS * s:
                found.setdefault(key, set()).add(text_of(t).strip())
    for key, got in found.items():
        if len(got) == 1:
            names[key] = got.pop()
    return names


def _digits(per_pt: float, v: float, res: float | None) -> int:
    """Significant digits for value v that changes by per_pt a page unit."""
    return value_digits(LinearMap(kind="linear", a=per_pt, b=0.0, n=0, resid=0.0, range=0.0), v, res)


def _numbers(ticks: Sequence[tuple[float, float]]) -> ScaleTicks:
    return ScaleTicks(ticks, [0.0] * len(ticks))


def _names(ticks: Sequence[tuple[float, str]]) -> NameTicks:
    return NameTicks(ticks, [0.0] * len(ticks))


def _axis(orient: str, box: Box, ticks: Ticks, m: LinearMap | NominalMap) -> Axis:
    """A stand-in axis record for the meta file: the chart's labels
    (numbers on a scale, the spokes' names around a radar chart)."""
    lo, hi = (box[0], box[2]) if orient == "x" else (box[1], box[3])
    return {"orient": orient, "pos": box[1] if orient == "x" else box[0], "lo": lo, "hi": hi,
            "ticks": ticks, "map": m, "labels": [],
            "made_by": "radial"}


def chart_graph(c: Chart) -> GraphGeometry:
    """The graph record of a chart (for numbering, titles and the meta
    file): its box, and stand-in axes holding its scales' labels - polar:
    the angles and the radii; radar: the categories and the radii;
    ternary: the bottom and right sides (the left one as `third`)."""
    g: GraphGeometry
    if c.kind == "parallel":
        ticks0: list[tuple[float, str]] = [(float(k), name) for k, (_, name, _) in enumerate(c.parallel)]
        nom0: NominalMap = {"kind": "nominal", "ticks": list(ticks0), "a": 0.0, "b": 0.0, "n": len(ticks0),
                            "resid": 0.0, "range": 1.0}
        first = c.parallel[0][2]
        g = {"rect": c.label_box, "x": _axis("x", c.box, _names(ticks0), nom0), "y": first}
    elif c.kind == "ternary":
        axes = []
        for f in c.sides:
            axes.append(_axis("x", c.box, _numbers([(u, v) for u, v in f["ticks"]]), f["map"]))
        g = {"rect": c.label_box, "x": axes[0], "y": {**axes[1], "orient": "y"},
             "third": {**axes[2], "orient": "y"}}
    else:
        assert c.rmap is not None
        rad = _axis("y", c.box, _numbers([(r, v) for r, v in c.radial_ticks]), c.rmap)
        if c.kind == "polar":
            m = LinearMap(kind="linear", a=1.0, b=0.0, n=len(c.angle_ticks), resid=0.0,
                          range=max(c.angle_ticks) - min(c.angle_ticks))
            ang = _axis("x", c.box, _numbers([(v, v) for v in c.angle_ticks]), m)
        else:
            ticks: list[tuple[float, str]] = [(float(k), name) for k, (_, name) in enumerate(c.spokes)]
            nom: NominalMap = {"kind": "nominal", "ticks": list(ticks), "a": 0.0, "b": 0.0, "n": len(ticks),
                               "resid": 0.0, "range": 1.0}
            ang = _axis("x", c.box, _names(ticks), nom)
        g = {"rect": c.label_box, "x": ang, "y": rad}
    g["radial"] = c.kind
    g["made_by"] = f"radial ({c.kind})"
    return g


def radial_rows(pno: int, charts: list[Chart], graphs: list[GraphOut], paths: list[Path], texts: list[Text]) -> list[dict[str, Any]]:
    """The rows of each chart (graphs[i] is charts[i]'s graph record, its
    number in "no"), as dicts of output.rows.Row's columns."""
    rows: list[dict[str, Any]] = []
    for c, g in zip(charts, graphs):
        points: list[tuple[str, Symbol | None, Point, RGB | None, float | None, int]] = []
        by_idx = {p.idx: p for p in paths} if c.kind == "polar" else {}
        for s in c.symbols:
            name = s["shape"] if s["shape"] in ("bar", "line", "tile") else \
                ("filled-" if s.get("filled") else "open-") + s["shape"]
            rgb = s.get("rgb") if s.get("rgb") is not None or not s.get("paint_rgb") else s.get("paint_rgb")
            # (a short polar bar is small enough to pass for a marker)
            sp = by_idx.get(s["idx"])
            top = _wedge_top(c, sp) if sp is not None else None
            if top is not None:
                points.append(("bar", None, top, rgb, sp.draw.res if sp is not None else None, s["idx"]))
                continue
            points.append((name, s, (s["cx"], s["cy"]), rgb, s.get("res"), s["idx"]))
        if c.kind == "parallel":
            for p, pts in _parallel_lines(c, paths):
                rgb = p.stroke_rgb
                for q in pts:
                    points.append(("line", None, q, rgb, p.draw.res, p.idx))
        elif c.kind != "ternary":
            for p, pts in _data_lines(c, paths, texts):
                rgb = p.stroke_rgb if p.stroke else p.fill_rgb
                top = _wedge_top(c, p) if c.kind == "polar" else None
                if top is not None:
                    points.append(("bar", None, top, rgb, p.draw.res, p.idx))
                    continue
                for q in pts:
                    points.append(("line", None, q, rgb, p.draw.res, p.idx))
        names = _legend_names(c, paths, texts, [rgb for *_, rgb, _r, _i in points if rgb is not None])
        out: list[tuple[tuple[float, int], dict[str, Any]]] = []
        for n, (name, sym, (x, y), rgb, res, _idx) in enumerate(points):
            cname, hexs = color_name(rgb)
            key = tuple(round(v, 3) for v in rgb) if rgb is not None else None
            row: dict[str, Any] = {"page": pno, "graph": g["no"], "symbol": name,
                         "series": names.get(key, "") if key is not None else "",
                         "color": cname, "color_hex": hexs, "rotation": 0,
                         "symbol_size": (sym.get("w", sym.get("size", 0.0)) + sym.get("h", sym.get("size", 0.0))) / 2
                         if sym is not None else 0.0,
                         "legend_key": 0, "pdf_x": x, "pdf_y": y}
            d = math.hypot(x - c.cx, y - c.cy)
            order: tuple[float, int]
            if c.kind == "parallel":
                k = c.axis_at(x)
                if k is None:
                    continue
                _ax, name, a = c.parallel[k]
                v = map_number(a["map"], y)
                row["x_coord"], row["x_digits"] = name, 6
                row["y_coord"] = v
                row["y_digits"] = _digits(a["map"]["a"] if a["map"]["kind"] == "linear" else 0.0, v, res)
                order = (k, n)
            elif c.kind == "ternary":
                vals = c.components(x, y)
                height = c.sides[0]["length"] * math.sqrt(3) / 2
                for col, v, f in zip(("x", "y", "z"), vals, c.sides):
                    row[col + "_coord"] = v
                    row[col + "_digits"] = _digits((f["top"] - f["v0"]) / height, v, res)
                order = (vals[0], n)
            else:
                assert c.rmap is not None
                rv = c.radius_value(x, y)
                row["y_coord"] = rv
                row["y_digits"] = _digits(c.rmap["a"], rv, res)
                if c.kind == "polar":
                    av = c.angle_value(x, y)
                    row["x_coord"] = av
                    row["x_digits"] = _digits(180 / math.pi / max(d, 1e-9), av, res)
                    order = (av, n)
                else:
                    k, cat = c.spoke_of(x, y)
                    row["x_coord"] = cat
                    row["x_digits"] = 6
                    order = (k, n)
            out.append((order, row))
        out.sort(key=lambda o: o[0])
        rows += [r for _, r in out]
    return rows
