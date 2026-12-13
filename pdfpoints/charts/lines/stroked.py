"""Stroked data lines: polylines joined across pieces, stroked dashes
chained, staircases, step points, arrowheads, ends sampled level.
"""

from __future__ import annotations

import math
from typing import Callable

from ...geometry import (
    axis_aligned,
    inside_rect,
    line_intersection,
    median,
    polyline_distance,
    vertices,
)
from ...model import RGB, Box, LinePiece, LineSeries, Path, Point, Subpath
from ...spatial import PointGrid
from .shared import _SAME_POINT_PT

_STAIR_MIN_STEPS = 8    # a staircase line has 8 axis-parallel steps or more


def on_frame(pts: list[Point], rect: Box, tol: float) -> bool:
    """A polyline of axis-parallel strokes along the plot box's edges is the
    box's frame, no data (1209.1411v2-012: Origin draws each panel's axes
    as one open polyline round the plot, read as a black series with a
    point at every corner)."""
    x0, y0, x1, y1 = rect
    corners = sum(1 for cx, cy in ((x0, y0), (x1, y0), (x0, y1), (x1, y1))
                  if any(abs(x - cx) <= tol and abs(y - cy) <= tol for x, y in pts))
    # (three corners or more: a step line along the bottom and the top -
    # 2602.03839v2-029's 0/1 series - touches two)
    return corners >= _FRAME_CORNERS and \
        all(min(abs(x - x0), abs(x - x1), abs(y - y0), abs(y - y1)) <= tol for x, y in pts) and \
        all(axis_aligned(a, b) or math.hypot(b[0] - a[0], b[1] - a[1]) <= _SAME_POINT_PT for a, b in zip(pts, pts[1:]))


_FRAME_CORNERS = 3      # a frame polyline passes three of the plot's corners or more


_ON_LINE_PT = 0.5       # a point on a line: within 0.5 pt


_HEAD_MAX_FRAC = 0.05   # an arrowhead's sides are under 5% of the plot's diagonal


_HEAD_SIDES_FRAC = 0.1  # and equal within 10%


def drop_arrowheads(series: list[LineSeries], rect: Box) -> list[LineSeries]:
    """Arrowheads are no data lines: a line of two strokes of one length
    (within 10%), each under 5% of the plot's diagonal, whose tip lies on
    another line (within 0.5 pt of one of its segments).  song2025rigorous-
    002's phase plot draws its yearly path with an arrowhead on every step:
    21 corners and 60 arrowhead corners."""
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
        if not (0 < l1 < _HEAD_MAX_FRAC * diag and 0 < l2 < _HEAD_MAX_FRAC * diag and abs(l1 - l2) <= _HEAD_SIDES_FRAC * max(l1, l2)):
            continue
        if any(on_line(pts[1], o["points"]) for j, o in enumerate(series) if j != i and len(o["points"]) > 3):
            heads.add(i)
    return [s for i, s in enumerate(series) if i not in heads]


_MOSTLY_STRAIGHT_MIN = 20    # a line of 20 segments or more


_MOSTLY_STRAIGHT_RATIO = 20  # may have one true curve in 20


_STRAIGHT_PT = 0.02  # a vertex this far (pt) from the chord makes a bend


def _straight_segs(sp: Subpath) -> bool:
    """Are all the subpath's segments straight?  A curve whose control
    points lie on its chord (within 0.02 pt) is a straight segment written
    as a curve (ArianeWuerbach-Phd-219: about 400 of each trace plot's 5 254
    segments).  A long polyline with a few true curves among its straight
    segments passes too, its curves' ends taken as vertices: one curve in
    20 or fewer, in a line of 20 segments or more (2308.00088v1-005's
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


def _smooth_through_points(sp: Subpath) -> bool:
    """A line drawn smooth through its points (pgfplots' "smooth": a chain
    of cubic curves joined at the data points - BanditAlgorithms_book-102's
    two regret curves of 19 and 29 pieces): five curves or more, every
    segment a curve, the joints running strictly one way along x (a
    function's plot: circles and arcs turn back).  Its joints are its
    points."""
    if len(sp.segs) < _SMOOTH_MIN or any(seg[0] != "c" for seg in sp.segs):
        return False
    xs = [sp.start[0]] + [seg[-1][0] for seg in sp.segs]
    steps = [b - a for a, b in zip(xs, xs[1:])]
    return all(d > 0 for d in steps) or all(d < 0 for d in steps)


def _clipped_to(p: Path, rect: Box, tol: float) -> bool:
    """Was the path drawn clipped to the plot box (within tol)?"""
    c = p.clip
    return bool(c and all(abs(a - b) <= tol for a, b in zip(c, rect)))


_DASH_GAP_MIN_PT = 0.05    # dash gaps are 0.05 pt or more


_DASHES_MIN = 6            # a dashed line has 6 dashes or more


_DASH_GAPS_MIN = 5         # (5 gaps or more)


_DASH_GAP_MAX_FRAC = 0.03  # its gaps under 3% of the plot


_DASH_GAP_LO = 0.5         # and within 0.5 to 1.3 times the median gap


_DASH_GAP_HI = 1.3         # (the longest gap, in median gaps)


_DASH_JOIN_PT = 0.1        # dashes join across a gap within 0.1 pt of a vertex


_DASH_ALONG_DEG = 45       # a dash runs on into its gap: turning by 45 degrees at most


_DASH_ACROSS_FRAC = 0.25   # (no more than a quarter of the dashes turn more)


_DASH_MEASURE_PT = 0.2     # (dashes shorter than 0.2 pt have no direction to judge)


def _chain_stroked_dashes(pieces: list[LinePiece], rect: Box | None) -> list[LinePiece]:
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
    groups = {}
    for pc in pieces:
        groups.setdefault((pc["rgb"], pc["style"]), []).append(pc)
    out = []
    for ps in groups.values():
        breaks = [math.dist(a["pts"][-1], b["pts"][0]) for a, b in zip(ps, ps[1:])]
        gaps = [d for d in breaks if d >= _DASH_GAP_MIN_PT]
        med = median(gaps) if gaps else 0.0   # (no gaps: too few, the test stops there)
        if len(ps) < _DASHES_MIN or len(gaps) < _DASH_GAPS_MIN or med > _DASH_GAP_MAX_FRAC * big or \
                any(not _DASH_GAP_LO * med <= d <= _DASH_GAP_HI * med for d in gaps) or \
                _dashes_across(ps):
            out += ps
            continue
        pts = list(ps[0]["pts"])
        for pc in ps[1:]:
            q = pc["pts"]
            if math.dist(pts[-1], q[0]) >= _DASH_GAP_MIN_PT and len(pts) >= 2:
                a1, a2 = pts[-2], pts[-1]
                d1 = (a2[0] - a1[0], a2[1] - a1[1])
                d2 = (q[1][0] - q[0][0], q[1][1] - q[0][1])
                ang = abs(math.atan2(d1[0] * d2[1] - d1[1] * d2[0], d1[0] * d2[0] + d1[1] * d2[1]))
                if ang > math.radians(2):
                    v = line_intersection(a2, d1, q[0], d2)
                    if v and min(a2[0], q[0][0]) - _DASH_JOIN_PT <= v[0] <= max(a2[0], q[0][0]) + _DASH_JOIN_PT and \
                            math.dist(v, a2) + math.dist(v, q[0]) <= 2 * math.dist(a2, q[0]):
                        pts.append(v)    # (a peak lies above both dash ends)
                pts += q
            else:
                pts += q[1:]
        out.append(dict(ps[0], pts=pts, style=("dashed",), idx=ps[0]["idx"],
                        pieces=len(pts) - 1,        # (every dash and gap a segment of its own)
                        flat=all(axis_aligned(a, b) for a, b in zip(pts, pts[1:]))))
    return out


def _dashes_across(ps: list[LinePiece]) -> bool:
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


def staircase(pts: list[Point]) -> bool:
    """A polyline of axis-parallel steps that is a data line: eight steps
    or more, never turning back along x (a step plot or survival curve,
    J41-010's Kaplan-Meier curves drawn with level and upright pieces
    only), unlike a frame, grid line or tick."""
    if len(pts) - 1 < _STAIR_MIN_STEPS:
        return False
    dx = [b[0] - a[0] for a, b in zip(pts, pts[1:]) if abs(b[0] - a[0]) > _SAME_POINT_PT]
    return bool(dx) and (all(d > 0 for d in dx) or all(d < 0 for d in dx)) and \
        any(abs(b[1] - a[1]) > _SAME_POINT_PT for a, b in zip(pts, pts[1:]))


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
    Corners closer than _SAME_POINT_PT are one corner."""
    q: list[Point] = []
    for p in pts:
        if not q or abs(p[0] - q[-1][0]) > _SAME_POINT_PT or abs(p[1] - q[-1][1]) > _SAME_POINT_PT:
            q.append(p)
    # runs of pieces along one direction are one piece
    c: list[Point] = q[:2]
    for p in q[2:]:
        a, b = c[-2], c[-1]
        if (abs(a[0] - b[0]) <= _SAME_POINT_PT and abs(b[0] - p[0]) <= _SAME_POINT_PT) or \
                (abs(a[1] - b[1]) <= _SAME_POINT_PT and abs(b[1] - p[1]) <= _SAME_POINT_PT):
            c[-1] = p
        else:
            c.append(p)
    if len(c) < 2:
        return pts

    def level(a: Point, b: Point) -> bool:
        return abs(a[1] - b[1]) <= _SAME_POINT_PT and abs(a[0] - b[0]) > _SAME_POINT_PT

    levels = [(a, b) for a, b in zip(c, c[1:]) if level(a, b)]
    if not levels:
        return pts
    up_first, up_last = not level(c[0], c[1]), not level(c[-2], c[-1])
    base = c[0][1]
    if up_first and abs(c[-1][1] - base) <= _SAME_POINT_PT and \
            all(a[1] >= base - _SAME_POINT_PT for a, _ in levels):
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
    n_in = sum(flags)
    if n_in < max(_ENDS_OUT_MIN, _ENDS_OUT_IN * len(pts)):
        return False
    i = 0
    while not flags[i]:
        i += 1
    j = len(flags) - 1
    while not flags[j]:
        j -= 1
    return all(flags[i:j + 1])


def stroked_lines(paths: list[Path], inside: Callable[[Point], bool], rect: Box | None = None, tol: float = 1.0) -> list[LinePiece]:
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
    pieces: list[LinePiece] = []
    for p in paths:
        if not p.stroke or p.fill:
            continue
        clipped = rect is not None and _clipped_to(p, rect, tol)
        for sp in p.subpaths:
            if sp.closed or not sp.segs or not (_straight_segs(sp) or _smooth_through_points(sp)):
                continue
            pts = vertices(sp)
            n_in = sum(1 for q in pts if inside(q))
            if n_in < len(pts) and not clipped and not _ends_out(pts, inside):
                # (a line may run out of the plot at its ends, unclipped:
                # s41586-025-09215-4-005's panel b, its layer-0 points 3.3
                # pt left of the y axis drawn outward, and panel c's, below
                # its y range)
                continue
            # (axis-parallel pieces - grid lines, ticks, axes, steps of a
            # frame - are no lines alone, but may be the level stretches of
            # a line printed piece by piece: Sovinsky-paper-017's flat runs
            # and level dashes)
            flat = all(axis_aligned(a, b) for a, b in zip(pts, pts[1:])) and not staircase(pts)
            # (a stroke with a dash pattern is a dashed line, apart from the
            # solid ones of its colour: 640000.640010-007's dotted "Actual
            # Output" curves, dash 0.646 0.646, beside the solid "Model
            # Output" ones)
            dash = list(p.dash or ())          # (floats: Interpreter._dash)
            piece: LinePiece = {"pts": pts, "rgb": p.stroke_rgb, "style": ("dashed",), "idx": p.idx,
                                "clip": p.clip if clipped else None, "seen": n_in >= 2, "flat": flat,
                                "pieces": 1}
            if dash and any(d > 0 for d in dash):
                piece["dash_lens"] = dash[0::2]
            else:
                # (solid pieces of different stroke widths are different
                # series: the width is the first item of the path's style)
                st = p.style
                lw = st[0] if st and st[0] is not None else 0
                piece["style"] = ("solid", round(lw, 2))
            pieces.append(piece)

    pieces = _chain_stroked_dashes(pieces, rect)

    def out_of_clip(pc: LinePiece, q: Point) -> bool:
        c = pc["clip"]
        return c is not None and not inside_rect(c, q[0], q[1], _JOIN_PT)

    def cut_pair(a: LinePiece, b: LinePiece) -> bool:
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
    series: list[LinePiece] = []
    heads, tails, members = {}, {}, {}      # (rgb, style) -> PointGrid of series numbers / list

    def file_ends(k: tuple[RGB | None, tuple], n: int) -> None:
        s = series[n]
        heads[k].add(n, *s["pts"][0])
        tails[k].add(n, *s["pts"][-1])

    def unfile_ends(k: tuple[RGB | None, tuple], n: int) -> None:
        s = series[n]
        for grid, q in ((heads[k], s["pts"][0]), (tails[k], s["pts"][-1])):
            cell = grid.cells.get(grid.key(*q))
            if cell is not None and n in cell:
                cell.remove(n)

    for pc in sorted(pieces, key=lambda pc: pc["idx"]):
        k = (pc["rgb"], pc["style"])
        if k not in heads:
            heads[k], tails[k], members[k] = PointGrid(_SAME_POINT_PT), PointGrid(_SAME_POINT_PT), []
        a0, a1 = pc["pts"][0], pc["pts"][-1]
        cands = {n for n in tails[k].near(*a0)} | {n for n in heads[k].near(*a1)}
        if out_of_clip(pc, a0):
            cands.update(members[k])             # (a cut pair may be anywhere)
        for n in sorted(cands):
            s = series[n]
            if not (not (pc["flat"] or s["flat"]) or abs(pc["idx"] - s["last"]) <= 2):
                continue
            if math.hypot(s["pts"][-1][0] - a0[0], s["pts"][-1][1] - a0[1]) < _SAME_POINT_PT:
                unfile_ends(k, n)
                s["pts"] += pc["pts"][1:]
            elif math.hypot(a1[0] - s["pts"][0][0], a1[1] - s["pts"][0][1]) < _SAME_POINT_PT:
                unfile_ends(k, n)
                s["pts"] = pc["pts"][:-1] + s["pts"]
            elif cut_pair(s, pc):
                unfile_ends(k, n)
                s["pts"] = s["pts"][:-1] + pc["pts"][1:]
            else:
                continue
            file_ends(k, n)
            s["seen"] = s["seen"] or pc["seen"]
            s["flat"] = s["flat"] and pc["flat"]
            s["pieces"] += pc["pieces"]
            s["last"] = pc["idx"]
            break
        else:
            series.append({"pts": list(pc["pts"]), "rgb": pc["rgb"], "style": pc["style"],
                           "idx": pc["idx"], "clip": pc["clip"], "seen": pc["seen"],
                           "flat": pc["flat"], "last": pc["idx"], "pieces": pc["pieces"]})
            if pc.get("dash_lens"):
                series[-1]["dash_lens"] = pc["dash_lens"]
            members[k].append(len(series) - 1)
            file_ends(k, len(series) - 1)
    series = [s for s in series if not s["flat"] or _sampled_level(s["pts"])]
    shown = {(s["rgb"], s["style"]) for s in series if s["seen"]}
    return [s for s in series if s["seen"] or (s["rgb"], s["style"]) in shown]


_LEVEL_SAMPLES = 10    # a level line of 10 vertices or more is a function sampled (dm-book-596)


_LEVEL_SAME_PT = 0.01  # (all on one level within 0.01 pt)


def _sampled_level(pts: list[Point]) -> bool:
    """Is an axis-parallel line a function's samples rather than a grid
    line, axis or frame: _LEVEL_SAMPLES distinct vertices or more, all on
    one level, each further along than the one before?  dm-book-596's
    Beta(1, 1) density, 100 samples at p(x) = 1 across the plot, in the
    legend with the curves; grid lines and axes are drawn end to end."""
    if len(pts) < _LEVEL_SAMPLES:
        return False
    for k in (0, 1):
        if max(q[1 - k] for q in pts) - min(q[1 - k] for q in pts) > _LEVEL_SAME_PT:
            continue
        steps = [b[k] - a[k] for a, b in zip(pts, pts[1:])]
        if all(d > _LEVEL_SAME_PT for d in steps) or all(d < -_LEVEL_SAME_PT for d in steps):
            return True
    return False
