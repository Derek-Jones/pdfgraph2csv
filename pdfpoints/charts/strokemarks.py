"""Short straight strokes that are data marks of their own: censor ticks
across a survival curve, and the ticks of a rug or event plot.

Both are reported as points of shape "tick" at the stroke's middle.
"""

from __future__ import annotations

import math

from ..geometry import exact_sum, polyline_distance, single_line, tolerance
from ..marks.stroke_markers import Stroke, straight_stroke
from ..model import Box, GraphOut, LineSeries, Path, Symbol

_AXIS_PARALLEL_PT = 0.01   # a step line's pieces: upright or level within 0.01 pt
_STROKE_MIN_PT = 0.1       # shorter ones are a dotted line's dots, their round caps all that shows (ISSRE21-006: 0.02)
_STROKE_MAX_FRAC = 0.6     # a mark is under 60% of the plot's height (upright) or width (level)
_CENSOR_MAX_FRAC = 0.15    # (a censor tick under 15%: event plots' rows are taller)
_SAME_LENGTH = 0.05        # strokes of one kind of mark: lengths within 5%
_PLUS_PT = 0.25            # an upright and a level stroke whose middles meet (within a 0.25 pt cell): a plus


def short_strokes(paths: list[Path], rect: Box) -> list[Stroke]:
    """Every upright or level straight stroke of one segment (a fill paints
    nothing on it: matplotlib fills and strokes its "|" marker), whose
    middle is inside the plot `rect` and that is shorter than 60% of the
    plot along its direction; not the two strokes of a plus marker."""
    x0, y0, x1, y1 = rect
    out: list[Stroke] = []
    for p in paths:
        if not p.stroke:
            continue
        for sp in p.subpaths:
            seg = single_line(sp)
            if seg is None:
                continue
            st = straight_stroke(p, *seg)
            if st is None or not (x0 <= st.mid[0] <= x1 and y0 <= st.mid[1] <= y1):
                continue
            span = y1 - y0 if st.upright else x1 - x0
            if _STROKE_MIN_PT < st.length <= _STROKE_MAX_FRAC * span:
                out.append(st)
    # (an upright and a level stroke crossing at their middles are a plus
    # marker's)
    mids: dict[tuple[int, int], set[bool]] = {}
    for st in out:
        mids.setdefault((round(st.mid[0] / _PLUS_PT), round(st.mid[1] / _PLUS_PT)), set()).add(st.upright)
    return [st for st in out if len(mids[(round(st.mid[0] / _PLUS_PT), round(st.mid[1] / _PLUS_PT))]) < 2]


_ON_LINE_PT = 0.5        # a censor tick's middle on its line: within 0.5 pt (or 10% of its length)
_ON_LINE_FRAC = 0.1
_ENDS_OFF_FRAC = 0.25    # and its ends off the line, by a quarter of its length
_CENSOR_MIN = 2          # two ticks or more, of one length


def censor_ticks(line: LineSeries, strokes: list[Stroke], rect: Box) -> list[Stroke]:
    """The ticks crossing a step line (level and upright pieces only) in its
    colour: strokes across the line (upright across a level part, level across an upright part) whose
    middles lie on it and whose ends lie off it - the censored times on a
    Kaplan-Meier curve (matplotlib's "|" markers on the step line).  Two
    or more, all of one length (within 5%), each under 15% of the plot
    `rect` along its direction.  A line drawn as separate level
    and upright pieces (J41-010) is not crossed by its own pieces: their
    ends lie on the line.  Sloping lines are left alone: the strokes across
    them are error bars (s41586-025-09215-4-005)."""
    pts = list(line["pts"])
    if not all(abs(a[0] - b[0]) <= _AXIS_PARALLEL_PT or abs(a[1] - b[1]) <= _AXIS_PARALLEL_PT
               for a, b in zip(pts, pts[1:])):
        return []                       # (only on step lines: error bars cross sloping lines)
    rgb = line["rgb"]
    found: list[Stroke] = []
    x0, y0, x1, y1 = rect
    for s in strokes:
        if s.rgb != rgb or s.length > _CENSOR_MAX_FRAC * ((y1 - y0) if s.upright else (x1 - x0)):
            continue
        tol = tolerance(_ON_LINE_PT, _ON_LINE_FRAC, s.length)
        if polyline_distance(s.mid, pts) > tol:
            continue
        if all(polyline_distance(e, pts) > _ENDS_OFF_FRAC * s.length for e in s.ends):
            found.append(s)
    if len(found) < _CENSOR_MIN:
        return []
    ref = sorted(s.length for s in found)[len(found) // 2]
    found = [s for s in found if abs(s.length - ref) <= _SAME_LENGTH * ref]
    return found if len(found) >= _CENSOR_MIN else []


_RUG_MIN = 5             # a rug: five ticks or more
_ROW_PT = 0.5            # in one row: middles within 0.5 pt across
_EVEN_GAPS = 0.15        # not evenly spaced (tick marks, hatching): gaps vary by more than 15%
_AT_TICK_PT = 0.5        # a stroke at a labelled tick: within 0.5 pt of it
_FROM_EDGE_PT = 1.0      # a stroke from the plot's edge: an end within 1 pt of it


def rug_ticks(g: GraphOut, strokes: list[Stroke]) -> list[Stroke]:
    """The ticks of a rug or event plot: five or more strokes of one
    colour and length (within 5%) in one row - upright strokes with their
    middles level, or level strokes with their middles upright - whose
    gaps are uneven (tick marks and hatching are evenly spaced, or at
    multiples of one spacing where some are left out) and which are not,
    for the most part, at the axis's labelled ticks.  Strokes from the
    plot's edge (within 1 pt) are tick marks, not rug ticks."""
    x0, y0, x1, y1 = g["rect"]
    groups: dict[tuple[bool, tuple[float, ...], float, float], list[Stroke]] = {}
    for s in strokes:
        h = s.length / 2
        lo, hi = (s.mid[1] - h, s.mid[1] + h) if s.upright else (s.mid[0] - h, s.mid[0] + h)
        e0, e1 = (y0, y1) if s.upright else (x0, x1)
        # (or from the axis line, the plot's edge a corner tick below it:
        # 460-282's last panel)
        if min(abs(lo - e0), abs(hi - e1), abs(lo - (g["x"] if s.upright else g["y"])["pos"])) <= _FROM_EDGE_PT:
            continue                    # (from the plot's edge: an axis's tick marks, minor ones too)
        across = s.mid[1] if s.upright else s.mid[0]
        key = (s.upright, tuple(s.rgb or ()), round(across / _ROW_PT), round(math.log(s.length) / _SAME_LENGTH))
        groups.setdefault(key, []).append(s)
    out: list[Stroke] = []
    for (upright, _, _, _), ss in groups.items():
        if len(ss) < _RUG_MIN:
            continue
        along = sorted(s.mid[0] if upright else s.mid[1] for s in ss)
        gaps = [b - a for a, b in zip(along, along[1:]) if b - a > 1e-6]
        if len(gaps) < 2:
            continue
        mean = exact_sum(gaps) / len(gaps)
        sd = math.sqrt(exact_sum((d - mean) ** 2 for d in gaps) / len(gaps))
        if sd <= _EVEN_GAPS * mean:
            continue
        unit = min(gaps)
        if all(abs(d / unit - round(d / unit)) <= _EVEN_GAPS for d in gaps):
            continue                    # (even, with some left out: a grid's or ticks' places)
        axis = g["x"] if upright else g["y"]
        ticks = [pos for (pos, _), _ in axis["labels"]]
        at = sum(1 for v in along if any(abs(v - t) <= _AT_TICK_PT for t in ticks))
        if at * 2 >= len(along):
            continue
        out += ss
    return out


def tick_symbols(strokes: list[Stroke]) -> list[Symbol]:
    """Points of shape "tick" at the strokes' middles."""
    return [Symbol(shape="tick", cx=s.mid[0], cy=s.mid[1], size=s.length, filled=True,
             rgb=s.rgb, idx=s.path.idx) for s in strokes]
