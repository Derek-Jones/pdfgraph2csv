"""Stroked data lines: polylines joined across pieces, stroked dashes
chained, staircases, step points, arrowheads, ends sampled level.
"""

from __future__ import annotations

import collections
import math
from collections.abc import Sequence
from typing import Callable, Literal, Optional

from ...geometry import (
    axis_aligned,
    flatten_subpath,
    inside_rect,
    line_intersection,
    median,
    path_bbox,
    polyline_distance,
    vertices,
)
from ...model import RGB, Box, LineSeries, Path, Point, Pt, StrokePiece, Subpath
from ...spatial import PointGrid
from .shared import SAME_POINT_PT, level_trend, trend_bands

# lines drawn alike: their colour, whether dashed, and stroke width
_SeriesKey = tuple[Optional[RGB], bool, Optional[float]]   # (Optional: runs on Python 3.9)

_LEVEL_CURVE_MIN = 8   # a level line of 8 vertices or more, clipped to the plot, is a curve (dpqv-049: 13)
_STAIR_MIN_STEPS = 8    # a staircase line has 8 axis-parallel steps or more
_STAIR_SHORT_STEPS = 4   # 2d72549bc375 (pdf-stress): 4 alternating steps or more (a step plot of 3 values)
_STAIR_SHORT_LEVEL_PT = 5.0  # each level 5 pt long or more (2d72549bc375: 130; langdon_2022_TELO-019: 1)


def on_frame(pts: list[Point], rect: Box, tol: Pt) -> bool:
    """A polyline of axis-parallel strokes along the plot box's edges is the
    box's frame, no data (1209.1411v2-012: Origin draws each panel's axes
    as one open polyline round the plot, read as a black series with a
    point at every corner), its corner perhaps cut off by a slanted piece
    under a point long (460-016: Acrobat's flattening of R's axes)."""
    x0, y0, x1, y1 = rect
    corners = sum(1 for cx, cy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1))
                  if any(abs(x - cx) <= tol and abs(y - cy) <= tol for x, y in pts))
    # (three corners or more: a step line along the bottom and the top -
    # 2602.03839v2-029's 0/1 series - touches two)
    return corners >= _FRAME_CORNERS and \
        all(min(abs(x - x0), abs(x - x1), abs(y - y0), abs(y - y1)) <= tol for x, y in pts) and \
        all(axis_aligned(a, b) or math.hypot(b[0] - a[0], b[1] - a[1]) <= _FRAME_CUT_PT for a, b in zip(pts, pts[1:]))


_FRAME_CUT_PT = 1.0     # a cut corner under 1 pt long (460-016: 0.87)
_FRAME_CORNERS = 3      # a frame polyline passes three of the plot's corners or more


_ON_LINE_PT = 0.5       # a point on a line: within 0.5 pt


_HEAD_MAX_FRAC = 0.05   # an arrowhead's sides are under 5% of the plot's diagonal


_HEAD_SIDES_FRAC = 0.1  # and equal within 10%


def _shaft_at(tip: Point, sides: tuple[Point, Point], rgb: RGB | None, paths: Sequence[Path]) -> bool:
    """Does a stroke of colour `rgb` end at `tip` (within 0.5 pt), longer
    than twice the head's sides, running away from it between the two
    sides (its far end within the head's angle, widened by 10 degrees)?"""
    a = math.atan2(sides[0][1] - tip[1], sides[0][0] - tip[0])
    b = math.atan2(sides[1][1] - tip[1], sides[1][0] - tip[0])
    half = abs(math.remainder(a - b, math.tau)) / 2
    mid = a + math.remainder(b - a, math.tau) / 2
    side = max(math.dist(tip, sides[0]), math.dist(tip, sides[1]))
    for p in paths:
        if not p.stroke or p.stroke_rgb != rgb:
            continue
        for sp in p.subpaths:
            v = vertices(sp)
            if len(v) < 2:
                continue
            for end, far in ((v[0], v[-1]), (v[-1], v[0])):
                if math.dist(end, tip) > _ON_LINE_PT or math.dist(far, tip) <= _SHAFT_SIDES * side:
                    continue
                c = math.atan2(far[1] - tip[1], far[0] - tip[0])
                if abs(math.remainder(c - mid, math.tau)) <= half + math.radians(_SHAFT_SLACK_DEG):
                    return True
    return False


_SHAFT_SIDES = 2         # an arrow's shaft is over twice its head's sides long
_SHAFT_SLACK_DEG = 10    # and runs between the head's sides, within 10 degrees


_HEAD_SHAFT_FRAC = 0.15  # a head with a shaft: under 15% of the plot's diagonal (19e102a55037: 8%)
_HEAD_SEGS = (3, 5)   # a closed head: 3 to 5 pieces, back to its start (pdf-stress seed 20, 44822e820e35: 4)


def _slanted_end(sp: Subpath) -> Point | None:
    """The end of a subpath of one straight piece, neither level nor
    upright; None for any other."""
    end = sp.segs.single_line_end()
    return end if end is not None and axis_aligned(sp.start, end) is None else None


_CURVE_FLAT_PT = 0.05    # a curve whose points lie on the line between its ends within 0.05 pt (cairo's arrows, 907598baba1b)


def _straight_curve_end(sp: Subpath) -> Point | None:
    """The end of a subpath of one curve that is a straight line, slanted."""
    if not sp.segs.has_curves():
        return None
    v = vertices(sp)
    pts = flatten_subpath(sp)
    if axis_aligned(v[0], v[-1]) is not None or any(polyline_distance(q, [v[0], v[-1]]) > _CURVE_FLAT_PT for q in pts):
        return None
    return v[-1]


_HEAD_STEPS = 3          # an open head's two sides drawn within three steps of the shaft (pdf-stress seed 24, 907598baba1b: 1, 2)
_HEAD_TURN_COS = 0.7     # each less than 45 degrees off it (12 and 38)
_HEAD_SIDES_SAME = 0.1   # as long as each other within a tenth (0.0)


def _open_heads(shafts: dict[tuple[int, int], list[tuple[Path, Point, float]]], diag: float) -> set[int]:
    """The ids of arrows drawn as three strokes: the shaft, and two equal
    short ones from its tip back along it, drawn just before or after it."""
    gone: set[int] = set()
    for meet in shafts.values():
        if not 3 <= len(meet) <= _HEAD_MEET_MAX:
            continue
        for p, tip, long in meet:
            def back(q: Path, tip: Point = tip) -> Point:
                a, b = q.subpaths[0].start, vertices(q.subpaths[0])[-1]
                far = b if math.dist(a, tip) <= math.dist(b, tip) else a
                d = math.dist(far, tip) or 1.0
                return (far[0] - tip[0]) / d, (far[1] - tip[1]) / d
            u = back(p)
            # (nothing else of its colour ends there: a curve drawn a stroke
            # a piece goes on - ISSRE21-006, stress-seaborn-dash-strokes)
            if sum(1 for q, e, _n in meet if q.stroke_rgb == p.stroke_rgb and math.dist(e, tip) <= _ON_LINE_PT) != 3:
                continue
            sides = [(q, n) for q, e, n in meet if q is not p and q.stroke_rgb == p.stroke_rgb and math.dist(e, tip) <= _ON_LINE_PT and
                     abs(q.idx - p.idx) <= _HEAD_STEPS and _SHAFT_SIDES * n < long and n < _HEAD_MAX_FRAC * diag and
                     u[0] * back(q)[0] + u[1] * back(q)[1] >= _HEAD_TURN_COS]
            # (one each side of the shaft)
            turns = [u[0] * back(q)[1] - u[1] * back(q)[0] for q, _n in sides]
            if len(sides) == 2 and turns[0] * turns[1] < 0 and abs(sides[0][1] - sides[1][1]) <= _HEAD_SIDES_SAME * sides[0][1]:
                gone |= {id(p), *(id(q) for q, _n in sides)}
    return gone


_HEAD_MEET_MAX = 12      # strokes' ends about one point: more are no arrow


def without_arrows(paths: list[Path], rect: Box) -> list[Path]:
    """The paths less the annotation arrows whose heads are closed
    outlines: a small closed figure of three to five straight pieces (under
    5% of the plot's diagonal) with a corner on the end of a straight
    stroke of its colour over twice as long, and that stroke (gnuplot's
    arrows - pdf-stress seed 20's 44822e820e35: the shaft and the head,
    filled and stroked twice, joined into a data line of eleven corners)."""
    diag = math.hypot(rect[2] - rect[0], rect[3] - rect[1])
    closed: list[Path] = []                # (heads, perhaps: looked at when there are shafts)
    # (slanted strokes' two ends, filed by the point: path, end, length)
    shafts: dict[tuple[int, int], list[tuple[Path, Point, float]]] = {}
    for p in paths:
        if len(p.subpaths) != 1:
            continue
        sp = p.subpaths[0]
        if p.stroke and len(sp.segs) == 1:
            if (end := _slanted_end(sp) or _straight_curve_end(sp)) is not None:
                long = math.dist(sp.start, end)
                for q in (sp.start, end):
                    shafts.setdefault((round(q[0]), round(q[1])), []).append((p, q, long))
        elif _HEAD_SEGS[0] <= len(sp.segs) <= _HEAD_SEGS[1] and not sp.segs.has_curves():
            closed.append(p)
    if not shafts:
        return paths
    gone = _open_heads(shafts, diag)
    if not closed:
        return [p for p in paths if id(p) not in gone] if gone else paths
    beside = {(kx + dx, ky + dy) for kx, ky in shafts for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
    for h in closed:
        v = vertices(h.subpaths[0])
        if not (math.dist(v[0], v[-1]) <= _ON_LINE_PT or h.subpaths[0].closed or not h.stroke) or \
                not any((round(q[0]), round(q[1])) in beside for q in v):
            continue
        side = max(math.dist(a, b) for a in v for b in v)
        if not 0 < side < _HEAD_MAX_FRAC * diag:
            continue
        rgb = h.stroke_rgb if h.stroke else h.fill_rgb
        for q in v:
            for dx in (-1, 0, 1):
                for dy in (-1, 0, 1):
                    for p, e, long in shafts.get((round(q[0]) + dx, round(q[1]) + dy), ()):
                        if p.stroke_rgb == rgb and long > _SHAFT_SIDES * side and math.dist(q, e) <= _ON_LINE_PT:
                            gone |= {id(p), id(h)}
    return [p for p in paths if id(p) not in gone] if gone else paths


def drop_arrowheads(series: list[LineSeries], rect: Box, paths: Sequence[Path] = ()) -> list[LineSeries]:
    """Arrowheads are no data lines: a line of two strokes of one length
    (within 10%), each under 5% of the plot's diagonal, whose tip lies on
    another line (within 0.5 pt of one of its segments).  song2025rigorous-
    002's phase plot draws its yearly path with an arrowhead on every step:
    21 corners and 60 arrowhead corners.  Or whose tip is the end of a
    stroke of its colour running back between its sides (_shaft_at): an
    annotation's arrow, its shaft a curve (matplotlib's annotate - pdf-
    stress bundle of 2026-12-15, seed 5, 2b07bf6f1caa)."""
    diag = math.hypot(rect[2] - rect[0], rect[3] - rect[1])

    def on_line(q: Point, pts: list[Point]) -> bool:
        return polyline_distance(q, pts) <= _ON_LINE_PT

    heads = set()
    for i, s in enumerate(series):
        pts = s["points"]
        if len(pts) != 3:
            continue
        l1 = math.hypot(pts[1][0] - pts[0][0], pts[1][1] - pts[0][1])
        l2 = math.hypot(pts[2][0] - pts[1][0], pts[2][1] - pts[1][1])
        if not (0 < min(l1, l2) and max(l1, l2) < _HEAD_SHAFT_FRAC * diag and abs(l1 - l2) <= _HEAD_SIDES_FRAC * max(l1, l2)):
            continue
        # (a bigger head only with its shaft: in an inset, drawn for the
        # plot round it - pdf-stress seed 20's 19e102a55037)
        if max(l1, l2) < _HEAD_MAX_FRAC * diag and any(on_line(pts[1], o["points"]) for j, o in enumerate(series) if j != i and len(o["points"]) > 3) or \
                _shaft_at(pts[1], (pts[0], pts[2]), s.get("rgb"), paths):
            heads.add(i)
    return [s for i, s in enumerate(series) if i not in heads]


_MOSTLY_STRAIGHT_MIN = 20    # a line of 20 segments or more


_MOSTLY_STRAIGHT_RATIO = 9  # may have one true curve in 9 (cellBiologyByTheNumbersJuly2015-174: 3 of 28)


_STRAIGHT_PT = 0.03  # a vertex this far (pt) from the chord makes a bend (460-282: 0.022, a straight line's middle piece)


def _straight_segs(sp: Subpath) -> bool:
    """Are all the subpath's segments straight?  A curve whose control
    points lie on its chord (within 0.03 pt) is a straight segment written
    as a curve (ArianeWuerbach-Phd-219: about 400 of each trace plot's 5 254
    segments).  A long polyline with a few true curves among its straight
    segments passes too, its curves' ends taken as vertices: one curve in
    nine or fewer, in a line of 20 segments or more (2308.00088v1-005's
    spectrum, 3 curves among 468 segments, was lost from 600 to 1300 nm)."""
    q = sp.start
    bent = 0
    for s in sp.segs:
        if s[0] == "c":
            a, b = q, s[-1]
            dx, dy = b[0] - a[0], b[1] - a[1]
            L = math.hypot(dx, dy)
            for c in s[1:3]:
                d = abs(dx * (c[1] - a[1]) - dy * (c[0] - a[0])) / L if L else math.dist(c, a)
                if d > _STRAIGHT_PT:
                    bent += 1
                    break
        q = s[-1]
    n = len(sp.segs)
    return bent == 0 or (n >= _MOSTLY_STRAIGHT_MIN and bent * _MOSTLY_STRAIGHT_RATIO <= n)


_SMOOTH_MIN = 5          # a smooth line: five curves or more
_SMOOTH_UP_MIN = 50      # one running back along x but never down: 50 or more (fmcad-2016-proceedings page 83: 2407)


def _smooth_through_points(sp: Subpath) -> bool:
    """A line drawn smooth through its points (pgfplots' "smooth": a chain
    of cubic curves joined at the data points - BanditAlgorithms_book-102's
    two regret curves of 19 and 29 pieces): five curves or more, every
    segment a curve, the joints running strictly one way along x (a
    function's plot: circles and arcs turn back).  Its joints are its
    points.  Straight pieces may stand among the curves (variability-ibm-
    2006-002's white trajectory B: 6 curves, 13 lines).  Or strictly one
    way up, in a long chain: a cumulative count, one curve to each count,
    that Excel's smoothing sends back a little along x (fmcad-2016-
    proceedings page 83)."""
    if len(sp.segs) < _SMOOTH_MIN or not any(seg[0] == "c" for seg in sp.segs):
        return False
    for k in (0, 1) if len(sp.segs) >= _SMOOTH_UP_MIN else (0,):
        at = [sp.start[k]] + [seg[-1][k] for seg in sp.segs]
        steps = [b - a for a, b in zip(at, at[1:])]
        if all(d > 0 for d in steps) or all(d < 0 for d in steps):
            return True
    return False


_CLIP_INSIDE_PT = 3.0  # 2309.04414v1-003: a clip inside the plot box by 3 pt or less is the box's (2.8)


_CLIP_OWN_PT = 2.0   # a clip's side at the line's own reach within 2 pt, its stroke's half width (f9b83748c7b0: 1.2)


def _clipped_to(p: Path, rect: Box, tol: Pt) -> bool:
    """Was the path drawn clipped to the plot box (within tol, or a side
    inside it by up to 3 pt: 2309.04414v1-003's panels B to D, their x
    lines run on left of the y axis by a minor tick, the box with them,
    the fitted lines clipped at the axis)?"""
    c = p.clip
    if not c:
        return False
    inner = (c[0] - rect[0], c[1] - rect[1], rect[2] - c[2], rect[3] - c[3])
    # (or to the plot's box less what the line does not reach, some
    # writers': cairo's through rsvg - pdf-stress seed 13's f9b83748c7b0,
    # sides 5 pt in from three of the plot's, about the line's own)
    if all(-tol <= d for d in inner) and any(d <= tol for d in inner):
        b = path_bbox(p)
        out = (c[0] - b[0], c[1] - b[1], b[2] - c[2], b[3] - c[3])
        if any(o > tol for o in out) and all(d <= tol or abs(o) <= _CLIP_OWN_PT for d, o in zip(inner, out)):
            return True
    return all(-tol <= d <= tol + _CLIP_INSIDE_PT for d in inner) and \
        sum(1 for d in inner if d > tol) <= 1


_DASH_GAP_MIN_PT = 0.05    # dash gaps are 0.05 pt or more


_DASHES_MIN = 6            # a dashed line has 6 dashes or more


_DASH_GAPS_MIN = 5         # (5 gaps or more)


_DASH_GAP_MAX_FRAC = 0.03  # its gaps under 3% of the plot


_DASH_GAP_LO = 0.5         # and within 0.5 to 1.3 times the median gap


_DASH_GAP_HI = 1.3         # (the longest gap, in median gaps)


DASH_JOIN_PT = 0.1        # dashes join across a gap within 0.1 pt of a vertex


_DASH_ALONG_DEG = 45       # a dash runs on into its gap: turning by 45 degrees at most


_DASH_ACROSS_FRAC = 0.25   # (no more than a quarter of the dashes turn more)


_DASH_MEASURE_PT = 0.2     # (dashes shorter than 0.2 pt have no direction to judge)


_DOT_LEN_PT = 0.1          # a dot: a stroke no longer than 0.1 pt, its round caps all that shows (0.02)


_GAP_LEAST_PT = 0.005     # (a gap across so sharp a corner that its ends nearly touch: 0.048 apart in 7d7c758fc028)


_GAP_ROUND_FRAC = 0.05     # within a twentieth of the gap (0.001)


_DOT_TURNS_FRAC = 0.1      # a dotted line's dots nearer each other across a sharp corner: a tenth of the gaps at most (7 of 230)


def _corner_between(a: list[Point], b: list[Point], gap: Pt) -> Point | None:
    """Where dash a run on and dash b run back meet, when the way round by
    there is as long as the line's gaps (pdf-stress seed 13's 7d7c758fc028);
    None else."""
    d1 = (a[-1][0] - a[-2][0], a[-1][1] - a[-2][1])
    d2 = (b[1][0] - b[0][0], b[1][1] - b[0][1])
    v = line_intersection(a[-1], d1, b[0], d2)
    if v is None or abs(math.dist(v, a[-1]) + math.dist(v, b[0]) - gap) > _GAP_ROUND_FRAC * gap or \
            d1[0] * (v[0] - a[-1][0]) + d1[1] * (v[1] - a[-1][1]) < -_ON_CHORD_PT * math.hypot(*d1) or \
            d2[0] * (b[0][0] - v[0]) + d2[1] * (b[0][1] - v[1]) < -_ON_CHORD_PT * math.hypot(*d2):
        return None
    return v


def _dots(ps: list[StrokePiece]) -> bool:
    """Are the pieces the dots of a dotted line, each drawn right after the
    one before (ISSRE21-006's "6": across a peak two dots stand less than
    half a gap apart)?"""
    return all(math.dist(p["pts"][0], p["pts"][-1]) <= _DOT_LEN_PT for p in ps) and \
        all(b["idx"] - a["idx"] <= 1 for a, b in zip(ps, ps[1:]))


def _chain_stroked_dashes(pieces: list[StrokePiece], rect: Box | None) -> list[StrokePiece]:
    """Dashed lines whose dashes are stroked one by one (Sovinsky-paper-017:
    PDF-XChange prints Stata's dashed line as one two-point stroke per dash,
    a dash bent at a corner as two strokes that touch).  The pieces of one
    colour and width, in drawing order, are one dashed line when five or
    more breaks between them are gaps of one length (0.5 to 1.3 times their
    median, which is at most 3% of the plot's larger side: a gap across a
    corner is shorter) and every other break touches (within 0.05 pt).  A corner inside a gap is where the two dashes
    either side, extended, meet (when they turn by more than 2 degrees and
    the meeting point lies in the gap).  The chain is one piece, style
    ("dashed",); the dash ends stay vertices, to be dropped by regrid.
    The dashes run along the line: no more than a quarter of them (those
    0.2 pt long or more) turn by more than 45 degrees into the gap after
    them - not stems drawn one by one, each across the line their gaps
    make (S1383762124002030 page 7: autocorrelation stems, once pieces of
    different stroke widths stopped sharing one group)."""
    if rect is None:
        return pieces
    big = max(rect[2] - rect[0], rect[3] - rect[1])
    groups: dict[tuple[RGB | None, bool, float | None], list[StrokePiece]] = {}
    for pc in pieces:
        groups.setdefault((pc["rgb"], pc["dashed"], pc["width"]), []).append(pc)
    out: list[StrokePiece] = []
    ends = []                               # (the chains, with their gaps' length)
    for ps, several in [(run, len(runs) > 1) for runs in map(_line_by_line, groups.values()) for run in runs]:
        breaks = [math.dist(a["pts"][-1], b["pts"][0]) for a, b in zip(ps, ps[1:])]
        gaps = [d for d in breaks if d >= _DASH_GAP_MIN_PT]
        med = median(gaps) if gaps else 0.0   # (no gaps: too few, the test stops there)
        if len(ps) < _DASHES_MIN or len(gaps) < _DASH_GAPS_MIN or med > _DASH_GAP_MAX_FRAC * big or \
                any(d > _DASH_GAP_HI * med for d in gaps):
            out += ps
            continue
        # (gaps shorter than half: those across a corner, their dashes
        # meeting as far round as the others are long - a sharp peak's stand
        # side by side)
        # (dots have no direction to meet by)
        dots = _dots(ps)
        short = [k for k, d in enumerate(breaks) if (_DASH_GAP_MIN_PT if dots else _GAP_LEAST_PT) <= d < _DASH_GAP_LO * med]
        round_ = {} if dots else {k: v for k in short if (v := _corner_between(ps[k]["pts"], ps[k + 1]["pts"], med)) is not None}
        low = sum(1 for k in short if k not in round_ and breaks[k] >= _DASH_GAP_MIN_PT)
        if low > 0 and not (dots and low <= _DOT_TURNS_FRAC * len(gaps)) or _dashes_across(ps):
            out += ps
            continue
        pts = list(ps[0]["pts"])
        for k, pc in enumerate(ps[1:]):
            q = pc["pts"]
            if len(pts) >= 2 and (math.dist(pts[-1], q[0]) >= _DASH_GAP_MIN_PT or k in round_):
                a1, a2 = pts[-2], pts[-1]
                d1 = (a2[0] - a1[0], a2[1] - a1[1])
                d2 = (q[1][0] - q[0][0], q[1][1] - q[0][1])
                ang = abs(math.atan2(d1[0] * d2[1] - d1[1] * d2[0], d1[0] * d2[0] + d1[1] * d2[1]))
                if ang > math.radians(2):
                    v = round_.get(k) or line_intersection(a2, d1, q[0], d2)
                    if v and (k in round_ or not dots and _corner_between(ps[k]["pts"], q, med) is not None or
                              min(a2[0], q[0][0]) - DASH_JOIN_PT <= v[0] <= max(a2[0], q[0][0]) + DASH_JOIN_PT and
                              math.dist(v, a2) + math.dist(v, q[0]) <= 2 * math.dist(a2, q[0])):
                        pts.append(v)    # (a peak lies above both dash ends)
                pts += q
            else:
                pts += q[1:]
        # (one of several lines of one colour; one alone keeps its dash ends,
        # read at the other lines' x values: ISSRE21-006)
        if several and not dots:
            pts = _corners_only(pts)
        chain: StrokePiece = {**ps[0], "pts": pts, "dashed": True, "width": None, "idx": ps[0]["idx"],
                            "pieces": len(pts) - 1,        # (every dash and gap a segment of its own)
                            "flat": all(axis_aligned(a, b) for a, b in zip(pts, pts[1:]))}
        out.append(chain)
        ends.append((chain, med))
    _ends_in_gaps(ends)
    return out


_ENDS_MIN = 3            # three other lines or more end at that x (4 of the 8)


def _ends_in_gaps(chains: list[tuple[StrokePiece, float]]) -> None:
    """A dashed line whose last dash ends less than a gap short of the x
    where other lines end, itself ends there, in its gap (pdf-stress seed
    13's 7d7c758fc028: 0.14 pt short, read 3.75 for 3.83)."""
    if len(chains) <= _ENDS_MIN:
        return
    for k in (0, -1):
        xs = [pc["pts"][k][0] for pc, _med in chains]
        for pc, med in chains:
            pts = pc["pts"]
            (x, y), (bx, by) = pts[k], pts[1 if k == 0 else -2]
            on = [v for v in xs if _GAP_LEAST_PT < (v - x) * (1 if x > bx else -1) < med]
            if x == bx or not on:
                continue
            far = max(on, key=lambda v: abs(v - x))
            end = (far, y + (y - by) / (x - bx) * (far - x))
            if sum(1 for v in on if abs(v - far) <= _GAP_LEAST_PT) >= _ENDS_MIN and math.dist(end, (x, y)) < med:
                pts[k] = end


_ON_CHORD_PT = 0.002     # a dash's end on the straight piece it lies on within 0.002 pt (7d7c758fc028: 0.000; Sovinsky-paper-017 rounds to 0.2)
_CHORD_LOOKS = 40        # looked at: 40 points of a chord at most, evenly (a side of 7d7c758fc028 has 35 dashes)
_BEND_PT = 0.02          # that vertex within 0.02 pt of where they meet (0.005)
_CORNERS_SHARE = 0.3     # corners: three tenths of the vertices or fewer (0.04)


def _corners_only(pts: list[Point]) -> list[Point]:
    """A chain of exact dashes without their ends: its corners, where the
    line turns; as it is when the dashes are too loose to tell (regrid
    reads those)."""
    at = [0]
    i = 0
    while i < len(pts) - 1:
        # (on from vertex i while all between lie on the chord)
        j = i + 1
        while j + 1 < len(pts):
            (ax, ay), (bx, by) = pts[i], pts[j + 1]
            long = math.hypot(bx - ax, by - ay)
            if long <= 0 or any(abs((bx - ax) * (y - ay) - (by - ay) * (x - ax)) > _ON_CHORD_PT * long or
                                (bx - ax) * (x - ax) + (by - ay) * (y - ay) < 0 or
                                (bx - ax) * (bx - x) + (by - ay) * (by - y) < 0
                                for x, y in pts[i + 1:j + 1:1 + (j - i) // _CHORD_LOOKS]):
                break
            j += 1
        at.append(j)
        i = j
    if len(at) > _CORNERS_SHARE * len(pts):
        return pts
    # (a slight bend shows only some way past it: back to the vertex by
    # which the far halves of the two sides meet)
    for k in range(1, len(at) - 1):
        a, m, n, b = at[k - 1], (at[k - 1] + at[k]) // 2, (at[k] + at[k + 1] + 1) // 2, at[k + 1]
        if a < m and n < b and (v := line_intersection(
                pts[a], (pts[m][0] - pts[a][0], pts[m][1] - pts[a][1]),
                pts[n], (pts[b][0] - pts[n][0], pts[b][1] - pts[n][1]))) is not None:
            w = min(range(m, n + 1), key=lambda i: math.dist(pts[i], v))
            if math.dist(pts[w], v) <= _BEND_PT:
                at[k] = w
    return [pts[i] for i in at]


_GAPS_SHARE = 0.5        # half the breaks between them gaps or more (0.93)
_LINES_SHARE = 0.9       # nine tenths of the dashes in runs long enough (7d7c758fc028: all but 3 of 2500)


def _line_by_line(ps: list[StrokePiece]) -> list[list[StrokePiece]]:
    """The dashes of several lines of one colour and width, drawn one line
    after another, line by line: cut where a break is longer than the gaps
    (pdf-stress seed 13's 7d7c758fc028, eight black dashed lines); all
    together when that leaves too many over."""
    breaks = [math.dist(a["pts"][-1], b["pts"][0]) for a, b in zip(ps, ps[1:])]
    gaps = [d for d in breaks if d >= _DASH_GAP_MIN_PT]
    # (sides of squares, end to end, are no dashes: 2021-GPCE_Gabriela-010)
    if len(gaps) < max(2 * _DASHES_MIN, _GAPS_SHARE * len(breaks)):
        return [ps]
    long = _DASH_GAP_HI * median(gaps)
    runs = [[ps[0]]]
    for d, b in zip(breaks, ps[1:]):
        if d > long:
            runs.append([])
        runs[-1].append(b)
    if len(runs) < 2 or sum(len(r) for r in runs if len(r) >= _DASHES_MIN) < _LINES_SHARE * len(ps):
        return [ps]
    return runs


def _dashes_across(ps: list[StrokePiece]) -> bool:
    """Do more than a quarter of the pieces (those long enough to have a
    direction) turn by more than _DASH_ALONG_DEG into the gap after them?"""
    judged = across = 0
    for a, b in zip(ps, ps[1:]):
        p1, p2 = a["pts"][-2], a["pts"][-1]
        q = b["pts"][0]
        d1 = (p2[0] - p1[0], p2[1] - p1[1])
        d2 = (q[0] - p2[0], q[1] - p2[1])
        if math.hypot(*d1) < _DASH_MEASURE_PT or math.hypot(*d2) < _DASH_GAP_MIN_PT:
            continue
        judged += 1
        ang = abs(math.atan2(d1[0] * d2[1] - d1[1] * d2[0], d1[0] * d2[0] + d1[1] * d2[1]))
        if ang > math.radians(_DASH_ALONG_DEG):
            across += 1
    return judged > 0 and across > _DASH_ACROSS_FRAC * judged


_JOIN_PT = 0.01  # series pieces meet within 0.01 pt


_SQUEEZED_TURNS = 2  # a line squeezed upright turns back twice or more (pdf-stress seed 15, stack2)


def _squeezed(pts: list[Point]) -> bool:
    """A line of upright pieces only that turns back up and down twice or
    more, each turn at a new x: a data line squeezed against one x by a
    shared x scale (pdf-stress bundle of 2026-12-17, seed 15, seaborn ln
    stack2: seven values at x 0 to 6 on a scale to 2000, 0.76 pt wide) -
    no grid line, axis or tick (straight, one way)."""
    if len(pts) < _SQUEEZED_TURNS + 2:
        return False
    if any((axis_aligned(a, b) or ("", 0, 0, 0))[0] != "v" for a, b in zip(pts, pts[1:])):
        return False
    ups = [b[1] > a[1] for a, b in zip(pts, pts[1:])]
    turns = sum(1 for u, v in zip(ups, ups[1:]) if u != v)
    xs = [q[0] for q in pts]
    return turns >= _SQUEEZED_TURNS and all(b > a for a, b in zip(xs, xs[1:]))


def staircase(pts: list[Point]) -> bool:
    """A polyline of axis-parallel steps that is a data line: eight steps
    or more, never turning back along x (a step plot or survival curve,
    J41-010's Kaplan-Meier curves drawn with level and upright pieces
    only), unlike a frame, grid line or tick."""
    if len(pts) - 1 < _STAIR_MIN_STEPS:
        # (fewer, four or more, when level and upright pieces alternate
        # throughout, each of some length, the line going one way: a step
        # plot of three values - matplotlib's where="post", pdf-stress
        # bundle of 2026-12-15, seed 2, 2d72549bc375; a frame turns back)
        if len(pts) - 1 < _STAIR_SHORT_STEPS:
            return False
        level = [abs(b[1] - a[1]) <= SAME_POINT_PT and abs(b[0] - a[0]) > SAME_POINT_PT for a, b in zip(pts, pts[1:])]
        upright = [abs(b[0] - a[0]) <= SAME_POINT_PT and abs(b[1] - a[1]) > SAME_POINT_PT for a, b in zip(pts, pts[1:])]
        if not all(lv or up for lv, up in zip(level, upright)) or any(a == b for a, b in zip(level, level[1:])):
            return False
        # (its levels long: langdon_2022_TELO-019's gnuplot step traces,
        # a point wide each, come in short pieces joined later)
        if any(abs(b[0] - a[0]) < _STAIR_SHORT_LEVEL_PT for (a, b), lv in zip(zip(pts, pts[1:]), level) if lv):
            return False
    dx = [b[0] - a[0] for a, b in zip(pts, pts[1:]) if abs(b[0] - a[0]) > SAME_POINT_PT]
    return bool(dx) and (all(d > 0 for d in dx) or all(d < 0 for d in dx)) and \
        any(abs(b[1] - a[1]) > SAME_POINT_PT for a, b in zip(pts, pts[1:]))


def step_points(pts: list[Point]) -> list[Point]:
    """The data points of a staircase (staircase): one per level, not
    both corners of every step.
      * A histogram drawn as its outline (matplotlib's histtype="step"),
        rising from a baseline, back on it at its end, and never below it:
        each bin's middle and height, as a filled histogram's bars give
        (empty bins too: levels along the baseline).
      * A line that starts with an upright piece is drawn "pre" (each value
        held up to its x): its first corner (the first value, before the
        upright start) and the right end of each level.
      * Otherwise "post" (each value held from its x: survival curves,
        cumulative distributions, matplotlib's where="post"): the left end
        of each level, and the line's last corner (the last value, after
        an upright end, or where the curve stops).
    Corners closer than SAME_POINT_PT are one corner."""
    q: list[Point] = []
    for p in pts:
        if not q or abs(p[0] - q[-1][0]) > SAME_POINT_PT or abs(p[1] - q[-1][1]) > SAME_POINT_PT:
            q.append(p)
    # runs of pieces along one direction are one piece
    c: list[Point] = q[:2]
    for p in q[2:]:
        a, b = c[-2], c[-1]
        if (abs(a[0] - b[0]) <= SAME_POINT_PT and abs(b[0] - p[0]) <= SAME_POINT_PT) or \
                (abs(a[1] - b[1]) <= SAME_POINT_PT and abs(b[1] - p[1]) <= SAME_POINT_PT):
            c[-1] = p
        else:
            c.append(p)
    if len(c) < 2:
        return pts

    def level(a: Point, b: Point) -> bool:
        return abs(a[1] - b[1]) <= SAME_POINT_PT and abs(a[0] - b[0]) > SAME_POINT_PT

    levels = [(a, b) for a, b in zip(c, c[1:]) if level(a, b)]
    if not levels:
        return pts
    up_first, up_last = not level(c[0], c[1]), not level(c[-2], c[-1])
    base = c[0][1]
    if up_first and abs(c[-1][1] - base) <= SAME_POINT_PT and \
            all(a[1] >= base - SAME_POINT_PT for a, _ in levels):
        return [((a[0] + b[0]) / 2, a[1]) for a, b in levels]          # an outlined histogram
    if up_first and not up_last:
        return [c[0]] + [b for _, b in levels]                         # "pre" (and its first value)
    out = [a for a, _ in levels]                                       # "post"
    if out[-1] != c[-1]:
        out.append(c[-1])
    return out


_ENDS_OUT_IN = 0.8       # a line out of the plot at its ends only: 80% of its vertices in


_ENDS_OUT_MIN = 3        # (three at least)


def _ends_out(pts: list[Point], inside: Callable[[Point], bool]) -> bool:
    """Only the first and last vertices of a polyline (runs from either
    end) lie outside the plot, and 80% of them, three or more, inside."""
    flags = [inside(q) for q in pts]
    n_in = sum(flags)  # whole numbers
    if n_in < max(_ENDS_OUT_MIN, _ENDS_OUT_IN * len(pts)):
        return False
    i = 0
    while not flags[i]:
        i += 1
    j = len(flags) - 1
    while not flags[j]:
        j -= 1
    return all(flags[i:j + 1])


_BEHIND_MIN = 2        # 460-282: a line behind a box: two vertices or more beside it (2)
_BEHIND_FRAC = 0.5     # and half of all or more (0.86)


def _behind_a_box(pts: list[Point], n_in: int, rect: Box | None, tol: Pt) -> bool:
    """Does a line, most of its vertices in the open plot (`n_in`), run on
    behind a box in it, a legend painted over it (bae8c3ef4dc7, a line of
    seven lost for one vertex)?"""
    return rect is not None and n_in >= max(_BEHIND_MIN, _BEHIND_FRAC * len(pts)) and \
        all(rect[0] - tol <= x <= rect[2] + tol and rect[1] - tol <= y <= rect[3] + tol for x, y in pts)


def _stroked_pieces(paths: list[Path], rect: Box | None, tol: Pt,
                    inside: Callable[[Point], bool]) -> list[StrokePiece]:
    """The open stroked polylines that may be data lines, or pieces of one."""
    pieces: list[StrokePiece] = []
    bands = trend_bands(paths)
    for p in paths:
        if not p.stroke or p.fill:
            continue
        clipped = rect is not None and _clipped_to(p, rect, tol)
        for sp in p.subpaths:
            if sp.closed or not sp.segs or not (_straight_segs(sp) or _smooth_through_points(sp)):
                continue
            pts = vertices(sp)
            n_in = sum(1 for q in pts if inside(q))
            if n_in < len(pts) and not clipped and not _ends_out(pts, inside) and not _behind_a_box(pts, n_in, rect, tol):
                # (a line may run out of the plot at its ends, unclipped:
                # s41586-025-09215-4-005's panel b, its layer-0 points 3.3
                # pt left of the y axis drawn outward, and panel c's, below
                # its y range)
                continue
            # (axis-parallel pieces - grid lines, ticks, axes, steps of a
            # frame - are no lines alone, but may be the level stretches of
            # a line printed piece by piece: Sovinsky-paper-017's flat runs
            # and level dashes)
            # (a point repeated moves nowhere: SciCompMATLAB-Octave-379's
            # grid lines, MATLAB's, each ending on its last point again,
            # and exactly level: 2602.03839v2-029's "iter=8" is not)
            exact = len({q[0] for q in pts}) == 1 or len({q[1] for q in pts}) == 1
            flat = all((a == b and exact) or axis_aligned(a, b) for a, b in zip(pts, pts[1:])) and not staircase(pts) and \
                not _squeezed(pts)
            # (a level curve of many vertices drawn in the plot's clip is a
            # curve all the same: dpqv-049's uniform densities, 12 pieces
            # at one height, drawn by R's curve() in each panel's clip)
            if flat and clipped and len(pts) >= _LEVEL_CURVE_MIN and \
                    all(abs(q[1] - pts[0][1]) <= SAME_POINT_PT for q in pts):
                flat = False
            if flat and level_trend(pts, p.stroke_rgb, bands):
                flat = False
            # (a stroke with a dash pattern is a dashed line, apart from the
            # solid ones of its colour: 640000.640010-007's dotted "Actual
            # Output" curves, dash 0.646 0.646, beside the solid "Model
            # Output" ones)
            dash = list(p.dash or ())          # (floats: Interpreter._dash)
            piece: StrokePiece = {"pts": pts, "rgb": p.stroke_rgb, "dashed": True, "width": None, "idx": p.idx,
                                "clip": p.clip if clipped else None, "seen": n_in >= 2, "flat": flat,
                                "pieces": 1, "last": p.idx}
            if dash and any(d > 0 for d in dash):
                piece["dash_lens"] = dash[0::2]
            else:
                # (solid pieces of different stroke widths are different
                # series: the width is the first item of the path's style)
                piece["dashed"], piece["width"] = False, round(p.line_width or 0, 2)
            pieces.append(piece)
    return pieces


def stroked_lines(paths: list[Path], inside: Callable[[Point], bool], rect: Box | None = None, tol: Pt = 1.0) -> list[StrokePiece]:
    """Open stroked polylines inside the plot, not all axis-parallel,
    joined where they continue each other (same colour and width).

    A polyline drawn clipped to the plot box may run outside it: R draws
    every vertex of lines() and lets the clip hide those beyond the axis
    limits (ESEUR-intro page 7: the lower regions' sales fall below the y
    range set by the world total; page 10: Wang's counts start in 1985,
    left of xlim, and E-Commerce rises far above ylim).  Such a line is
    kept when two or more of its vertices are inside, and all its
    vertices are reported, as markers clipped out of view are.  A clipped
    piece wholly out of view is kept when a line of its colour and width
    is in view: R breaks a line at each missing value, and the lower
    regions' first ten months (1976, before two missing months) lie below
    the plot.  Where a line leaves the device altogether R cuts it there
    and starts a new polyline where it comes back: the two cut ends,
    outside the clip box at one x or one y (within 0.01 pt), are no data;
    the pieces are joined without them (E-Commerce's last piece runs from
    the cut to its 2003 count, both above the plot)."""
    pieces = _stroked_pieces(paths, rect, tol, inside)

    pieces = _chain_stroked_dashes(pieces, rect)

    def out_of_clip(pc: StrokePiece, q: Point) -> bool:
        c = pc["clip"]
        return c is not None and not inside_rect(c, q[0], q[1], _JOIN_PT)

    def cut_pair(a: StrokePiece, b: StrokePiece) -> bool:
        return out_of_clip(a, a["pts"][-1]) and out_of_clip(b, b["pts"][0]) and (
            abs(a["pts"][-1][0] - b["pts"][0][0]) <= _JOIN_PT or abs(a["pts"][-1][1] - b["pts"][0][1]) <= _JOIN_PT)

    # programs split long lines into pieces (R: one per few hundred points);
    # an axis-parallel piece joins only pieces drawn next to it (within two
    # drawing steps), so a grid line or frame is no part of a line.  A piece
    # joins the first series (in the order they were begun) of its colour
    # and width that it continues; the series' ends are filed by colour and
    # width in cells of 0.05 pt, so only those that may meet it are tried
    # (every piece against every series took minutes on ESEUR-slowpages'
    # thousands of separate strokes)
    # (only series not flat are filed: an axis-parallel piece joins, or is
    # joined by, only series drawn within two steps of it, which are kept
    # apart in `recent` - ThomasBockPhD-073's 49 000 plus markers on one
    # spot, each two strokes: every stroke tried every earlier one ending
    # there, 112 million tries, over 2 minutes)
    series: list[StrokePiece] = []
    # (by colour and width)
    heads: dict[_SeriesKey, PointGrid[int]] = {}
    tails: dict[_SeriesKey, PointGrid[int]] = {}
    members: dict[_SeriesKey, list[int]] = {}  # (series numbers)

    recent: dict[_SeriesKey, collections.deque[tuple[int, int]]] = {}

    def file_ends(k: _SeriesKey, n: int) -> None:
        s = series[n]
        recent[k].append((s["last"], n))
        if s["flat"]:
            return
        heads[k].add(n, *s["pts"][0])
        tails[k].add(n, *s["pts"][-1])

    def unfile_ends(k: _SeriesKey, n: int) -> None:
        s = series[n]
        for grid, q in ((heads[k], s["pts"][0]), (tails[k], s["pts"][-1])):
            cell = grid.cells.get(grid.key(*q))
            if cell is not None and n in cell:
                cell.remove(n)

    for pc in sorted(pieces, key=lambda pc: pc["idx"]):
        k = (pc["rgb"], pc["dashed"], pc["width"])
        if k not in heads:
            heads[k], tails[k], members[k] = PointGrid(SAME_POINT_PT), PointGrid(SAME_POINT_PT), []
            recent[k] = collections.deque()
        a0, a1 = pc["pts"][0], pc["pts"][-1]
        near = recent[k]
        while near and near[0][0] < pc["idx"] - 2:
            near.popleft()
        cands = {n for _, n in near if series[n]["last"] >= pc["idx"] - 2}
        if not pc["flat"]:
            cands.update(tails[k].near(*a0))
            cands.update(heads[k].near(*a1))
        if out_of_clip(pc, a0):
            cands.update(members[k])             # (a cut pair may be anywhere)
        for n in sorted(cands):
            s = series[n]
            if not (not (pc["flat"] or s["flat"]) or abs(pc["idx"] - s["last"]) <= 2):
                continue
            if math.hypot(s["pts"][-1][0] - a0[0], s["pts"][-1][1] - a0[1]) < SAME_POINT_PT:
                unfile_ends(k, n)
                s["pts"] += pc["pts"][1:]
            elif math.hypot(a1[0] - s["pts"][0][0], a1[1] - s["pts"][0][1]) < SAME_POINT_PT:
                unfile_ends(k, n)
                s["pts"] = pc["pts"][:-1] + s["pts"]
            elif cut_pair(s, pc):
                unfile_ends(k, n)
                s["pts"] = s["pts"][:-1] + pc["pts"][1:]
            elif not (pc["flat"] and s["flat"]) and s["last"] == pc["idx"] - 1 and \
                    math.hypot(s["pts"][-1][0] - a0[0], s["pts"][-1][1] - a0[1]) < _DRIFT_PT:
                # (the next piece drawn starting a hair from where the last
                # ended: groff's relative moves rounded, grap's line drawn
                # piece by piece 0.1 pt apart at its corners - pdf-stress
                # seed 18, b3e85e7ddf99, each corner read twice; a level
                # piece too, seed 20's f7a214f56811)
                unfile_ends(k, n)
                s["pts"] += pc["pts"][1:]
            else:
                continue
            file_ends(k, n)
            s["seen"] = s["seen"] or pc["seen"]
            s["flat"] = s["flat"] and pc["flat"]
            s["pieces"] += pc["pieces"]
            s["last"] = pc["idx"]
            break
        else:
            series.append({"pts": list(pc["pts"]), "rgb": pc["rgb"], "dashed": pc["dashed"], "width": pc["width"],
                           "idx": pc["idx"], "clip": pc["clip"], "seen": pc["seen"],
                           "flat": pc["flat"], "last": pc["idx"], "pieces": pc["pieces"]})
            if pc.get("dash_lens"):
                series[-1]["dash_lens"] = pc["dash_lens"]
            members[k].append(len(series) - 1)
            file_ends(k, len(series) - 1)
    shared = _shared_levels([s["pts"] for s in series if s["flat"]], rect)
    series = [s for s in series if not s["flat"] or _sampled_level(s["pts"]) or
              _level_xs(s["pts"]) in shared]
    shown = {(s["rgb"], s["dashed"], s["width"]) for s in series if s["seen"]}
    return [s for s in series if s["seen"] or (s["rgb"], s["dashed"], s["width"]) in shown]


_DRIFT_PT = 0.15   # a piece drawn next, starting within 0.15 pt of the last one's end, goes on it (b3e85e7ddf99: 0.1)
_LEVEL_SAMPLES = 8     # a level line of 8 vertices or more is a function sampled (dm-book-596: 100; HasanHassan-PhDMarch2023-054: 8)


_LEVEL_SAME_PT = 0.05  # (all on one level within 0.05 pt: HasanHassan-PhDMarch2023-054, 0.02)
_LEVEL_SPAN_FRAC = 0.5  # flat-lines-7f82b6fce9ca (pdf-stress): such lines across half the plot or more (0.84)
_LEVEL_SHARED_MIN = 4  # flat-lines-7f82b6fce9ca (pdf-stress): level lines of 4 vertices or more at the same places (7)
_LEVEL_STEP_RATIO = 4  # flat-lines-7f82b6fce9ca (pdf-stress): their steps alike within a factor of 4 (1)


def _level_steps(pts: list[Point]) -> tuple[Literal[0, 1], list[float]] | None:
    """(Along x or y, 0 or 1, the steps from vertex to vertex) of a line on
    one level going one way, else None."""
    ks: tuple[Literal[0, 1], ...] = (0, 1)
    for k in ks:
        if max(q[1 - k] for q in pts) - min(q[1 - k] for q in pts) <= _LEVEL_SAME_PT:
            steps = [b[k] - a[k] for a, b in zip(pts, pts[1:])]
            if all(d > _LEVEL_SAME_PT for d in steps) or all(d < -_LEVEL_SAME_PT for d in steps):
                return k, steps
    return None


def _level_xs(pts: list[Point]) -> tuple[int, ...] | None:
    """The places along a level line of four vertices or more, each further
    along than the one before by a step like the others (rounded to 0.05
    pt), else None."""
    if len(pts) < _LEVEL_SHARED_MIN or (level := _level_steps(pts)) is None:
        return None
    # (in steps alike, within a factor of 4: month-axis's grid lines
    # run on from their ticks, 0.2 pt and then across the plot)
    k, steps = level
    return (k, *sorted(round(q[k] / _LEVEL_SAME_PT) for q in pts)) if \
        max(abs(d) for d in steps) <= _LEVEL_STEP_RATIO * min(abs(d) for d in steps) else None


def _shared_levels(lines: list[list[Point]], rect: Box | None) -> set[tuple[int, ...]]:
    """Level lines sampled at the same places as another, two or more at
    other levels, across half the plot or more: series of constant values
    drawn through their points, not grid lines, which are drawn end to end,
    nor a legend's samples (pdf-stress's three constant series of 7
    points, flat-lines-7f82b6fce9ca)."""
    seen: dict[tuple[int, ...], set[float]] = {}
    if rect is None:
        return set()
    for pts in lines:
        key = _level_xs(pts)
        k = key[0] if key else 0
        if key is not None and (max(q[k] for q in pts) - min(q[k] for q in pts) >=
                                _LEVEL_SPAN_FRAC * (rect[k + 2] - rect[k])):
            seen.setdefault(key, set()).add(round(pts[0][1 - key[0]], 2))
    return {key for key, levels in seen.items() if len(levels) >= 2}


def _sampled_level(pts: list[Point]) -> bool:
    """Is an axis-parallel line a function's samples rather than a grid
    line, axis or frame: eight distinct vertices or more, all on
    one level, each further along than the one before?  dm-book-596's
    Beta(1, 1) density, 100 samples at p(x) = 1 across the plot, in the
    legend with the curves; grid lines and axes are drawn end to end."""
    return len(pts) >= _LEVEL_SAMPLES and _level_steps(pts) is not None
