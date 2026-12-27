"""Reference lines named by a legend: straight dashed lines across a plot
(a baseline's level, a target) whose legend sample shares their colour,
width and dash pattern.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Literal, TypedDict

from ..colours import is_coloured
from ..geometry import bbox_of, flatten_subpath, height, path_bbox, vertices, width
from ..model import RGB, Box, GraphOut, LineSeries, Path, Point, Subpath, Text
from ..text.items import is_number

_REF_SPAN = 0.9           # across 90% of the plot or more
_REF_LEVEL_PT = 0.01      # level (or upright) within 0.01 pt
_REF_SAMPLE_MIN = 3.0     # a legend sample 3 to 30 pt long
_REF_SAMPLE_MAX = 30.0
_REF_WIDTH_PT = 0.05      # line widths alike within 0.05 pt
_REF_DASH_PT = 0.05       # dash patterns alike within 0.05 pt
_REF_NEAR_FRAC = 0.25     # the sample within a quarter of the graph's size of it
_REF_LABEL_BEFORE_EMS = 0.2  # its label from 0.2 of a font size before its end
_REF_LABEL_AFTER_EMS = 2.0   # to 2 font sizes after it
_REF_LEVEL_EMS = 0.6      # level with it within 0.6 of a font size
_REF_LEVEL_OVER_PT = 0.5   # a drawn level line within 0.5 pt of level (ReliabilityCompSystems-Networks-447: 0.13)
_OWN_LABEL_EMS = 1.0      # words along a line: within a font size over or under it


def _straight(p: Path) -> tuple[str, Box] | None:
    """The ends of a stroked path that is one straight level or upright
    line, and which ("h" or "v"); else None."""
    if not p.stroke or p.fill or len(p.subpaths) != 1:
        return None
    return _straight_piece(p.subpaths[0])


def _straight_piece(sp: Subpath) -> tuple[str, Box] | None:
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


def _alike(p: Path, q: Path) -> bool:
    """Same colour, line width and dash pattern."""
    if p.stroke_rgb != q.stroke_rgb:
        return False
    wp, wq = p.line_width, q.line_width
    if wp is None or wq is None or abs(wp - wq) > _REF_WIDTH_PT:
        return False
    dp, dq = p.dash, q.dash
    return bool(dp and dq and len(dp) == len(dq) and all(abs(a - b) <= _REF_DASH_PT for a, b in zip(dp, dq)))


def _own_label(kind: str, b: Box, texts: list[Text], rect: Box, covers: Sequence[Box] = ()) -> str | None:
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


def _named_samples(samples: list[tuple[Path, Box]], texts: list[Text]) -> list[tuple[Path, str]]:
    """The line samples with a name just to the right, or, none having one
    there, to the left (gnuplot's: pdf-stress seed 23's 764ba8347b32), and
    it."""
    return _names_beside(samples, texts, 1) or _names_beside(samples, texts, -1)


def _names_beside(samples: list[tuple[Path, Box]], texts: list[Text], side: Literal[1, -1]) -> list[tuple[Path, str]]:
    """The line samples with a name just past their right end (`side` 1) or
    before their left (-1), and it."""
    named: list[tuple[Path, str]] = []
    for p, b in samples:
        cy = b[1]
        best = None
        for t in texts:
            if t.rotated or not t.text.strip() or is_number(t):
                continue
            size = t.size
            gap = t.bbox[0] - b[2] if side > 0 else b[0] - t.bbox[2]
            if -_REF_LABEL_BEFORE_EMS * size <= gap <= _REF_LABEL_AFTER_EMS * size and \
                    abs(t.center[1] - cy) <= _REF_LEVEL_EMS * size and (best is None or gap < best[0]):
                best = (gap, t.text.strip())
        if best:
            named.append((p, best[1]))
    return named


def reference_lines(graph: GraphOut, paths: list[Path], texts: list[Text]) -> list[RefLine]:
    """Dashed straight lines across a graph named by a legend
    (agentic-compiler-auto-tuning-reinforcement-learning-008: three
    GRPO baselines, blue, red and green dashed lines across a plot of
    marker series, keyed "GRPO-1.5B", "GRPO-3B", "GRPO-7B").  A stroked
    level (or upright) line with a dash pattern, inside the plot and
    across 90% of it or more, is a series when a legend sample matches
    it: a level stroke 3 to 30 pt long near the graph (within a quarter of
    its size) of the same colour, width (within 0.05 pt) and dash pattern
    (within 0.05 pt), a word that is no number just to its right (from 0.2
    of a font size before its end to 2 after, level within 0.6), and no
    other sample alike.  With no such sample, a level line is named by the
    words written along it in the plot (_own_label).  Returns [{"points": its two ends, "rgb", "idx",
    "name"}]."""
    x0, y0, x1, y1 = graph["rect"]
    w, h = x1 - x0, y1 - y0
    mx, my = _REF_NEAR_FRAC * w, _REF_NEAR_FRAC * h
    lines, samples = [], []
    for p in paths:
        if not p.dash:
            continue
        st = _straight(p)
        if st is None:
            continue
        kind, b = st
        if kind == "h" and y0 <= b[1] <= y1 and width(b) >= _REF_SPAN * w and \
                b[0] <= x0 + (1 - _REF_SPAN) * w and b[2] >= x1 - (1 - _REF_SPAN) * w or kind == "v" and x0 <= b[0] <= x1 and height(b) >= _REF_SPAN * h and \
                b[1] <= y0 + (1 - _REF_SPAN) * h and b[3] >= y1 - (1 - _REF_SPAN) * h:
            lines.append((p, kind, b))
        elif kind == "h" and _REF_SAMPLE_MIN <= width(b) <= _REF_SAMPLE_MAX and \
                x0 - mx <= b[0] and b[2] <= x1 + mx and y0 - my <= b[1] <= y1 + my:
            samples.append((p, b))
    if not lines:
        return []
    named = _names_beside(samples, texts, 1)
    out: list[RefLine] = []
    for p, kind, b in lines:
        names = {n for q, n in named if _alike(p, q)}
        if len(names) != 1 and sum(1 for q, _k, _b in lines if _alike(p, q)) == 1:
            # (only a line unlike any other across the plot: grid lines
            # come in sets - 10.5445IR1000121285-038's dashed decades, with
            # "L = 10.0" written beside one)
            # (translucent too: matplotlib's legend frame, alpha 0.8)
            covers = [path_bbox(q) for q in paths if q.fill and q.idx > p.idx]
            names = {n for n in (_own_label(kind, b, texts, graph["rect"], covers),) if n is not None}
        if len(names) != 1:
            continue
        pts = vertices(p.subpaths[0])
        out.append({"points": [pts[0], pts[-1]], "rgb": p.stroke_rgb, "idx": p.idx,
                    "name": names.pop(), "clip": p.clip})
    return out


_CONST_PIECES = 2        # 8612e0b47e70: a line and its legend sample in one path
_CONST_MIN = 2           # pdf-stress seed 12, 2f4193997e71: two level lines or more of one extent (3)
_CONST_SAME_PT = 0.05    # their ends at the same places within 0.05 pt (0)
_CONST_SPAN = 0.5        # across half the plot or more (0.91)
_CONST_CLEAR_FRAC = 0.01  # and clear of its sides by 1% of its width (4.5%), so no grid lines


def constant_series(graph: GraphOut, paths: list[Path], texts: list[Text]) -> list[RefLine]:
    """Series of constant values, their points between the ends left out by
    the program that wrote the PDF (cairo's straight lines, pdf-stress seed
    12's 2f4193997e71): solid level lines, two or more from one place to
    another inside the plot, each of a colour of its own that one named
    sample of the legend has."""
    x0, y0, x1, y1 = graph["rect"]
    w, h = x1 - x0, y1 - y0
    lines: list[tuple[Path, Box]] = []
    samples: list[tuple[Path, Box]] = []
    # (the sample and the line in one path: gnuplot's 8612e0b47e70)
    for p, st in [(q, _straight_piece(sp)) for q in paths if q.stroke and not q.fill and not q.dash and len(q.subpaths) <= _CONST_PIECES for sp in q.subpaths]:
        if st is None or st[0] != "h":
            continue
        b = st[1]
        # (a line in colour is no grid line: 764ba8347b32's from side to side)
        clear = p.stroke_rgb is not None and is_coloured(p.stroke_rgb) or \
            b[0] - x0 >= _CONST_CLEAR_FRAC * w and x1 - b[2] >= _CONST_CLEAR_FRAC * w
        if min(b[1] - y0, y1 - b[1]) <= _REF_LEVEL_OVER_PT and not (p.stroke_rgb is not None and is_coloured(p.stroke_rgb)):
            continue                       # (the axis line: 9e4fc47f69c1)
        if width(b) >= _CONST_SPAN * w and y0 <= b[1] <= y1 and clear:
            lines.append((p, b))
        elif _REF_SAMPLE_MIN <= width(b) <= _REF_SAMPLE_MAX and x0 - _REF_NEAR_FRAC * w <= b[0] and b[2] <= x1 + _REF_NEAR_FRAC * w and \
                y0 - _REF_NEAR_FRAC * h <= b[1] <= y1 + _REF_NEAR_FRAC * h:
            samples.append((p, b))
    colours = [p.stroke_rgb for p, _b in lines]
    if len(lines) < _CONST_MIN or len(set(colours)) < len(lines) or \
            any(max(b[k] for _p, b in lines) - min(b[k] for _p, b in lines) > _CONST_SAME_PT for k in (0, 2)):
        return []
    named = _named_samples(samples, texts)
    out: list[RefLine] = []
    for p, b in lines:
        names = [n for q, n in named if q.stroke_rgb == p.stroke_rgb]
        if len(names) != 1:
            return []
        out.append({"points": [(b[0], b[1]), (b[2], b[1])], "rgb": p.stroke_rgb, "idx": p.idx, "name": names[0], "clip": p.clip})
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
