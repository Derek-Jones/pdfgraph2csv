"""Letter-value plots (seaborn's boxenplot): each category a stack of
filled boxes centred on it, each half as wide as the one under it - the
fourths, eighths, sixteenths, ... of the data - with a line across the
widest at the median (vub-tr-soft-20-08-006's Figures 3 and 4: the
widest box 54 pt, then 27, 13.5, ... down to 0.1 pt)."""

from __future__ import annotations

from ..geometry import level_line
from ..model import Box, GraphOut, Path, Symbol, is_nominal
from .boxes import LETTER_DEPTHS, BoxPoints

_LV_CENTRE_PT = 0.3     # a stack's boxes centred on one x within 0.3 pt (vub-tr-soft-20-08-006: 0.05)
_LV_HALF_LO = 0.4       # each box 0.4 to 0.6 times the width of the one under it (vub-tr-soft-20-08-006: 0.5)
_LV_HALF_HI = 0.6
_LV_NEST_PT = 0.3       # and spanning it, within 0.3 pt
_LV_BOXES_MIN = 3       # a stack of 3 boxes or more (vub-tr-soft-20-08-006: 3 to 10)
_LV_STACKS_MIN = 2      # in 2 categories or more
_LV_LONE_PT = 1.0       # 8c0cded1ae33 (pdf-stress): or one on a lone category's tick within 1 pt
_LV_MEDIAN_PT = 0.5     # the median line as wide as the widest box within 0.5 pt


def _rect(p: Path) -> Box | None:
    """The box of a filled path that is one axis-aligned rectangle."""
    if not p.fill or p.fill_rgb is None or len(p.subpaths) != 1:
        return None
    sp = p.subpaths[0]
    pts = [sp.start] + [s[-1] for s in sp.segs if s[0] == "l"]
    if len(pts) != len(sp.segs) + 1 or len(pts) not in (4, 5):
        return None
    for a, b in zip(pts, pts[1:] + pts[:1]):
        if abs(a[0] - b[0]) > _LV_NEST_PT and abs(a[1] - b[1]) > _LV_NEST_PT:
            return None
    xs, ys = [q[0] for q in pts], [q[1] for q in pts]
    return (min(xs), min(ys), max(xs), max(ys))


def find_letter_values(g: GraphOut, paths: list[Path]) -> list[BoxPoints]:
    """Upright letter-value plots over categories: [(widest box, points)],
    the points box-q1, box-median and box-q3 for the widest box (the
    fourths) and lv-8-lower, lv-8-upper, lv-16-lower, ... for each
    narrower one, at the category's x; the median only when a line spans
    the widest box.  [] unless two categories or more have a stack of
    three boxes or more, each about half as wide as the one under it
    (0.4 to 0.6 times) and spanning it."""
    if not is_nominal(g["x"]) or is_nominal(g["y"]):
        return []
    x0, y0, x1, y1 = g["rect"]
    # (their middles inside the plot across: a box made by the outer
    # categories' places ends at their middles - pdf-stress bundle of
    # 2026-12-15, seed 2, ac1a6fe42488, grid lines only, no frame)
    rects = [(r, p) for p in paths if (r := _rect(p)) is not None and
             x0 - _LV_NEST_PT <= (r[0] + r[2]) / 2 <= x1 + _LV_NEST_PT and r[3] >= y0 - _LV_NEST_PT and r[1] <= y1 + _LV_NEST_PT]
    # (seaborn 0.13 draws each narrower level as two boxes, one under the
    # wider level and one over it: pdf-stress case 0b4bda53522d - joined
    # into one box spanning the gap, which must be the wider level, below)
    halves: dict[int, Box] = {}           # id of a joined box -> the gap between its halves
    rects.sort(key=lambda rp: (round(rp[0][0], 1), rp[0][1]))
    joined: list[tuple[Box, Path]] = []
    used: set[int] = set()
    for i, (r, p) in enumerate(rects):
        if i in used:
            continue
        for j in range(i + 1, len(rects)):
            q = rects[j][0]
            if j not in used and abs(q[0] - r[0]) <= _LV_NEST_PT and abs(q[2] - r[2]) <= _LV_NEST_PT and q[1] > r[3] + _LV_NEST_PT:
                used.add(j)
                box = (min(r[0], q[0]), r[1], max(r[2], q[2]), q[3])
                halves[id(box)] = (r[0], r[3], r[2], q[1])
                joined.append((box, p))
                break
        else:
            joined.append((r, p))
    rects = joined
    stacks: list[list[tuple[Box, Path]]] = []
    for r, p in sorted(rects, key=lambda rp: -(rp[0][2] - rp[0][0])):
        cx = (r[0] + r[2]) / 2
        for st in stacks:
            w, wr = st[-1][0], r
            if abs((w[0] + w[2]) / 2 - cx) <= _LV_CENTRE_PT and \
                    _LV_HALF_LO * (w[2] - w[0]) <= wr[2] - wr[0] <= _LV_HALF_HI * (w[2] - w[0]) and \
                    wr[1] <= w[1] + _LV_NEST_PT and wr[3] >= w[3] - _LV_NEST_PT and \
                    (id(r) not in halves or (abs(halves[id(r)][1] - w[1]) <= _LV_NEST_PT and
                                             abs(halves[id(r)][3] - w[3]) <= _LV_NEST_PT)):
                st.append((r, p))
                break
        else:
            stacks.append([(r, p)])
    stacks = [st for st in stacks if len(st) >= _LV_BOXES_MIN]
    # (one on the one tick of a category axis of one category: a letter-
    # value plot of one group - pdf-stress bundle of 2026-12-15, seed 2,
    # 8c0cded1ae33)
    ticks = g["x"]["map"]["ticks"]
    lone = len(ticks) == 1 and len(stacks) == 1 and \
        abs((stacks[0][0][0][0] + stacks[0][0][0][2]) / 2 - ticks[0][0]) <= _LV_LONE_PT
    if len(stacks) < _LV_STACKS_MIN and not lone:
        return []
    meds = [m for p in paths if (m := level_line(p, _LV_NEST_PT)) is not None]
    out: list[BoxPoints] = []
    for st in stacks:
        wide, p0 = st[0]
        cx = (wide[0] + wide[2]) / 2
        rgb, clip = p0.fill_rgb, p0.clip
        names: list[tuple[str, float]] = [("box-q1", wide[1])]
        med = [m for m in meds if abs(m[0] - wide[0]) <= _LV_MEDIAN_PT and abs(m[1] - wide[2]) <= _LV_MEDIAN_PT and
               wide[1] - _LV_NEST_PT <= m[2] <= wide[3] + _LV_NEST_PT]
        if med:
            names.append(("box-median", med[0][2]))
        names.append(("box-q3", wide[3]))
        for (r, _p), depth in zip(st[1:], LETTER_DEPTHS):
            names += [(f"lv-{depth}-lower", r[1]), (f"lv-{depth}-upper", r[3])]
        pts: list[Symbol] = [{"shape": name, "cx": cx, "cy": y, "size": wide[2] - wide[0], "filled": True,
                              "rgb": rgb, "idx": p0.idx, "clip": clip} for name, y in names]
        out.append((wide, pts))
    return out
