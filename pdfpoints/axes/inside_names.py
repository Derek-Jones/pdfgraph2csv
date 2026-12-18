"""Categories named inside the plot: a framed plot with a numeric y axis
and no x scale, holding two names, each over a filled area of its own
colour on its side of a shared middle line (R's beanplot, side="both":
Mohamed_Rakha_PhD-101's nine plots, "Classical" over the grey half and
"Realistic" over the yellow half of each bean)."""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING

from ..geometry import subpath_bbox
from ..model import Axis, Box, Label, Line, is_nominal, text_of
from .build import axes_from_group, label_tick_group

if TYPE_CHECKING:
    from . import AxisSearch

_INSIDE_FRAME_PT = 1.0   # the y axis on the frame's left side within 1 pt (Mohamed_Rakha_PhD-101: 0)
_INSIDE_AREA_SEGS = 20   # an area: a filled outline of 20 edges or more (Mohamed_Rakha_PhD-101: 513)
_INSIDE_MIDDLE_PT = 0.5  # the two areas meet on one upright line within 0.5 pt (Mohamed_Rakha_PhD-101: 0)
_INSIDE_WHITE = 0.98     # (white is no area's colour)


def _frames(s: AxisSearch) -> list[Box]:
    """Rectangles drawn as one stroked subpath of four sides or more."""
    out = []
    for p in s.paths:
        if not p.stroke or p.fill or len(p.subpaths) != 1:
            continue
        sp = p.subpaths[0]
        if not 3 <= len(sp.segs) <= 5 or any(q[0] != "l" for q in sp.segs):
            continue
        pts = [sp.start] + [q[-1] for q in sp.segs]
        if all(abs(a[0] - b[0]) <= 0.1 or abs(a[1] - b[1]) <= 0.1 for a, b in zip(pts, pts[1:])):
            out.append(subpath_bbox(sp))
    return out


def detect_inside_name_axes(s: AxisSearch) -> None:
    """A category x axis along the bottom of a frame whose left side holds
    a numeric y axis (within 1 pt) and along whose bottom there is no x
    axis yet, when inside it stand exactly two names (no numbers), one
    over each of two filled areas (outlines of 20 edges or more, of two
    colours, not white) that meet on one upright line: the names are the
    categories, placed at the middles of their areas."""
    axes = s.axes
    for f in _frames(s):
        ya = [a for a in axes if a["orient"] == "y" and not is_nominal(a) and abs(a["pos"] - f[0]) <= _INSIDE_FRAME_PT
              and f[1] - _INSIDE_FRAME_PT <= a["lo"] and a["hi"] <= f[3] + _INSIDE_FRAME_PT]
        if not ya:
            continue
        along = [a for a in axes if a["orient"] == "x" and abs(a["pos"] - f[1]) <= _INSIDE_FRAME_PT and
                 a["lo"] < f[2] and a["hi"] > f[0]]
        # (an axis there read from no labels - the frames' corners in a row
        # taken for ticks, a scale of nothing - gives way)
        if any(is_nominal(a) or (a.get("map") or {}).get("n", 0) > 0 for a in along):
            continue
        names: list[Label] = [t for t in s.page.text_facts.nominal_labels
                             if f[0] < t["bbox"][0] and t["bbox"][2] < f[2] and f[1] < t["bbox"][1] and t["bbox"][3] < f[3]
                             and text_of(t).strip() and t.get("value") is None and not t.get("rotated")]
        # (an empty word - an unread outline - is none of them)
        if len(names) != 2:
            continue
        areas: list[tuple[Box, tuple[float, ...]]] = []
        for p in s.paths:
            if not p.fill or p.fill_rgb is None or min(p.fill_rgb) >= _INSIDE_WHITE or len(p.subpaths) != 1 or \
                    len(p.subpaths[0].segs) < _INSIDE_AREA_SEGS:
                continue
            b = subpath_bbox(p.subpaths[0])
            if f[0] <= b[0] and b[2] <= f[2] and b[1] < f[3] and b[3] > f[1]:     # (clipped: Mohamed_Rakha_PhD-101)
                areas.append((b, p.fill_rgb))
        if len(areas) != 2 or areas[0][1] == areas[1][1]:
            continue
        (left, _), (right, _) = sorted(areas, key=lambda a: a[0][0])
        if abs(left[2] - right[0]) > _INSIDE_MIDDLE_PT:
            continue
        middle = (left[2] + right[0]) / 2
        ln, rn = sorted(names, key=lambda t: t["center"][0])
        if not (ln["center"][0] < middle < rn["center"][0]):
            continue
        cs = [(left[0] + left[2]) / 2, (right[0] + right[2]) / 2]
        line = Line(f[0], f[2], f[1])
        g = label_tick_group(line, cs, max(ln.get("size") or 1.0, rn.get("size") or 1.0), extended=True)
        g["label_pairs"] = list(zip(cs, [ln, rn]))
        g["two_known"] = True
        made: list[Axis] = []
        if axes_from_group(g, "x", line, [], made, s.debug, page=s.page) and made:
            for a in made:
                a["inside_names"] = True     # (its labels inside the plot: axes.checks)
            axes[:] = [a for a in axes if not any(a is b for b in along)] + made
            if s.debug:
                print(f"[debug] x-axis of names inside the frame at {round(f[1], 2)}: "
                      f"{text_of(ln).strip()}, {text_of(rn).strip()}", file=sys.stderr)
