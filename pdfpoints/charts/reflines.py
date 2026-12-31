"""Reference lines named by the words along them: straight dashed lines
across a plot (a baseline's level, a target); and the curves drawn dashed
over bars.  (Lines named by a legend: charts.expected_lines.)
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import TypedDict

from ..geometry import bbox_of, flatten_subpath, height, path_bbox, vertices, width
from ..model import RGB, Box, GraphOut, LineSeries, LineWay, Path, Point, Subpath, Text
from ..text.items import is_number

_REF_SPAN = 0.9           # across 90% of the plot or more
_REF_LEVEL_PT = 0.01      # level (or upright) within 0.01 pt
_REF_WIDTH_PT = 0.05      # line widths alike within 0.05 pt
_REF_DASH_PT = 0.05       # dash patterns alike within 0.05 pt
_REF_LEVEL_OVER_PT = 0.5   # a drawn level line within 0.5 pt of level (ReliabilityCompSystems-Networks-447: 0.13)
_OWN_LABEL_EMS = 1.0      # words along a line: within a font size over or under it


def _straight(p: Path) -> tuple[LineWay, Box] | None:
    """The ends of a stroked path that is one straight level or upright
    line, and which ("h" or "v"); else None."""
    if not p.stroke or p.fill or len(p.subpaths) != 1:
        return None
    return straight_piece(p.subpaths[0])


def straight_piece(sp: Subpath) -> tuple[LineWay, Box] | None:
    """The same of one subpath."""
    if not sp.segs or sp.segs.has_curves():
        return None
    pts = vertices(sp)
    b = bbox_of(pts)
    if height(b) <= _REF_LEVEL_PT and width(b) > _REF_LEVEL_PT:
        return "h", b
    if width(b) <= _REF_LEVEL_PT and height(b) > _REF_LEVEL_PT:
        return "v", b
    return None


def drawn_alike(p: Path, q: Path) -> bool:
    """Same colour, line width and dash pattern, or both solid."""
    if p.stroke_rgb != q.stroke_rgb:
        return False
    wp, wq = p.line_width, q.line_width
    if wp is None or wq is None or abs(wp - wq) > _REF_WIDTH_PT:
        return False
    dp, dq = p.dash, q.dash
    return (dp or None) is (dq or None) is None or bool(dp and dq and len(dp) == len(dq) and all(abs(a - b) <= _REF_DASH_PT for a, b in zip(dp, dq)))


def _own_label(kind: LineWay, b: Box, texts: list[Text], rect: Box, covers: Sequence[Box] = ()) -> str | None:
    """The words written along a level reference line inside the plot: a
    text that is no number, within the line's span, on it or just over or
    under it (within a font size) - "Noise ceiling" over a dashed line,
    "Ref. 38" on one (s41586-025-09215-4-005's panel c).  Not a text inside
    a filled box painted over the line (`covers`): a legend's frame hides
    the line there (2406.11717v3-011's "pos -1: '\\n\\n'", the last legend
    entry, level with the dashed line under the legend)."""
    if kind != "h":
        return None
    y = b[1]
    best = None
    for t in texts:
        if t.rotated or not t.text.strip() or is_number(t):
            continue
        tb = t.bbox
        size = t.size
        # (inside the plot - set flush with its edge, a text may pass it by
        # a little: "Noise ceiling" 0.4 pt)
        if not (rect[0] - 0.5 * size <= tb[0] and tb[2] <= rect[2] + 0.5 * size and
                rect[1] <= tb[1] and tb[3] <= rect[3]):
            continue
        if tb[0] < b[0] - 0.5 * size or tb[2] > b[2] + 0.5 * size:
            continue
        if any(c[0] <= tb[0] and c[1] <= tb[1] and tb[2] <= c[2] and tb[3] <= c[3] for c in covers):
            continue
        gap = max(tb[1] - y, y - tb[3], 0.0)
        if gap <= _OWN_LABEL_EMS * size and (best is None or gap < best[0]):
            best = (gap, t.text.strip())
    return best[1] if best else None


class RefLine(TypedDict):
    """A named reference line across a graph (reference_lines)."""
    points: list[Point]     # its two ends
    rgb: RGB | None
    idx: int                # its path's drawing step
    name: str
    clip: Box | None


def reference_lines(graph: GraphOut, paths: list[Path], texts: list[Text]) -> list[RefLine]:
    """Dashed level lines across a graph named by the words written along
    them in the plot (_own_label): stroked with a dash pattern, inside the
    plot, across 90% of it or more, and unlike any other there.  (Those a
    legend names: charts.expected_lines.)"""
    x0, y0, x1, y1 = graph["rect"]
    w, h = x1 - x0, y1 - y0
    lines = []
    for p in paths:
        st = _straight(p) if p.dash else None
        if st is None:
            continue
        kind, b = st
        if kind == "h" and y0 <= b[1] <= y1 and width(b) >= _REF_SPAN * w and \
                b[0] <= x0 + (1 - _REF_SPAN) * w and b[2] >= x1 - (1 - _REF_SPAN) * w or kind == "v" and x0 <= b[0] <= x1 and height(b) >= _REF_SPAN * h and \
                b[1] <= y0 + (1 - _REF_SPAN) * h and b[3] >= y1 - (1 - _REF_SPAN) * h:
            lines.append((p, kind, b))
    out: list[RefLine] = []
    for p, kind, b in lines:
        # (only a line unlike any other across the plot: grid lines
        # come in sets - 10.5445IR1000121285-038's dashed decades, with
        # "L = 10.0" written beside one)
        if sum(1 for q, _k, _b in lines if drawn_alike(p, q)) != 1:
            continue
        # (translucent too: matplotlib's legend frame, alpha 0.8)
        covers = [path_bbox(q) for q in paths if q.fill and q.idx > p.idx]
        name = _own_label(kind, b, texts, graph["rect"], covers)
        if name is None:
            continue
        pts = vertices(p.subpaths[0])
        out.append({"points": [pts[0], pts[-1]], "rgb": p.stroke_rgb, "idx": p.idx, "name": name, "clip": p.clip})
    return out


_FIT_SPAN = 0.5        # a dashed curve over bars runs over half the plot or more (0.93)
_FIT_FALL_PT = 5.0     # and rises or falls by 5 pt or more (54)
_FIT_STEPS = 20        # each curved segment written as 20 steps


def dashed_curves_over_bars(graph: GraphOut, paths: list[Path]) -> list[LineSeries]:
    """The curves drawn dashed over a graph's bars in the bars' own colour
    (ReliabilityCompSystems-Networks-447: the density fitted to histogram
    (a), one dashed Bezier curve): one curved segment or more, x going one
    way over half the plot or more, each segment written as 20 steps.  And a level
    line drawn in one path with such a curve, across this plot or the next:
    the same model's line ((b)'s constant hazard)."""
    x0, y0, x1, y1 = graph["rect"]
    out: list[LineSeries] = []
    for p in paths:
        if not p.stroke or p.fill or not p.dash:
            continue
        curves, levels = [], []
        for sp in p.subpaths:
            pts = list(flatten_subpath(sp, steps=_FIT_STEPS))
            bx0, by0, bx1, by1 = bbox_of(pts)
            if bx1 - bx0 < _FIT_SPAN * (x1 - x0):
                continue
            xs = [q[0] for q in pts]
            if sp.segs.has_curves() and by1 - by0 >= _FIT_FALL_PT and \
                    (all(b > a for a, b in zip(xs, xs[1:])) or all(b < a for a, b in zip(xs, xs[1:]))):
                curves.append(pts)
            elif not sp.segs.has_curves() and by1 - by0 <= _REF_LEVEL_OVER_PT:
                levels.append(pts)
        if not curves:
            continue
        for pts in curves + levels:
            bx0, by0, bx1, by1 = bbox_of(pts)
            if x0 - 1 <= bx0 and bx1 <= x1 + 1 and y0 - 1 <= by0 and by1 <= y1 + 1 and p.stroke_rgb is not None:
                out.append({"pts": pts, "points": pts, "rgb": p.stroke_rgb, "dashed": True, "width": None, "idx": p.idx})
    return out
