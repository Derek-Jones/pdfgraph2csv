"""Reference lines named by a legend: straight dashed lines across a plot
(a baseline's level, a target) whose legend sample shares their colour,
width and dash pattern.
"""

from __future__ import annotations

from typing import Sequence, TypedDict

from ..geometry import bbox_of, path_bbox, vertices
from ..text.items import is_number
from ..model import RGB, Box, Graph, Path, Point, Text, text_of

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
_OWN_LABEL_EMS = 1.0      # words along a line: within a font size over or under it


def _straight(p: Path) -> tuple[str, Box] | None:
    """The ends of a stroked path that is one straight level or upright
    line, and which ("h" or "v"); else None."""
    if not p.stroke or p.fill or len(p.subpaths) != 1:
        return None
    sp = p.subpaths[0]
    if not sp.segs or sp.segs.has_curves():
        return None
    pts = vertices(sp)
    b = bbox_of(pts)
    if b[3] - b[1] <= _REF_LEVEL_PT and b[2] - b[0] > _REF_LEVEL_PT:
        return "h", b
    if b[2] - b[0] <= _REF_LEVEL_PT and b[3] - b[1] > _REF_LEVEL_PT:
        return "v", b
    return None


def _alike(p: Path, q: Path) -> bool:
    """Same colour, line width and dash pattern."""
    if p.stroke_rgb != q.stroke_rgb:
        return False
    wp, wq = (p.style or (None,))[0], (q.style or (None,))[0]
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
        if t.get("rotated") or not (t.get("text") or "").strip() or is_number(t):
            continue
        tb = t["bbox"]
        size = t.get("size") or 1.0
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
            best = (gap, text_of(t).strip())
    return best[1] if best else None


class RefLine(TypedDict):
    """A named reference line across a graph (reference_lines)."""
    points: list[Point]     # its two ends
    rgb: RGB | None
    idx: int                # its path's drawing step
    name: str
    clip: Box | None


def reference_lines(graph: Graph, paths: list[Path], texts: list[Text]) -> list[RefLine]:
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
        if kind == "h" and y0 <= b[1] <= y1 and b[2] - b[0] >= _REF_SPAN * w and \
                b[0] <= x0 + (1 - _REF_SPAN) * w and b[2] >= x1 - (1 - _REF_SPAN) * w:
            lines.append((p, kind, b))
        elif kind == "v" and x0 <= b[0] <= x1 and b[3] - b[1] >= _REF_SPAN * h and \
                b[1] <= y0 + (1 - _REF_SPAN) * h and b[3] >= y1 - (1 - _REF_SPAN) * h:
            lines.append((p, kind, b))
        elif kind == "h" and _REF_SAMPLE_MIN <= b[2] - b[0] <= _REF_SAMPLE_MAX and \
                x0 - mx <= b[0] and b[2] <= x1 + mx and y0 - my <= b[1] <= y1 + my:
            samples.append((p, b))
    if not lines:
        return []
    named = []
    for p, b in samples:
        cy = b[1]
        best = None
        for t in texts:
            if t.get("rotated") or not (t.get("text") or "").strip() or is_number(t):
                continue
            size = t.get("size") or 1.0
            gap = t["bbox"][0] - b[2]
            if -_REF_LABEL_BEFORE_EMS * size <= gap <= _REF_LABEL_AFTER_EMS * size and \
                    abs(t["center"][1] - cy) <= _REF_LEVEL_EMS * size and (best is None or gap < best[0]):
                best = (gap, text_of(t).strip())
        if best:
            named.append((p, best[1]))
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
