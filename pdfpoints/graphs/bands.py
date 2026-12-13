"""Stacked panels drawn in one frame: one x axis under the frame, full-width
rules dividing it into bands, each band with a y scale of its own on the
frame's left or right side (w11093-031's Figure 19).
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..geometry import overlap_area, rect_area
from ..model import Axis, GraphGeometry, axis_copy
from .lookup import order_graphs

if TYPE_CHECKING:
    from . import GraphSearch


_BAND_RULE_FRAC = 0.9  # a rule dividing the frame spans 90% of its width
_BAND_TOL_PT = 1.0     # a scale's labelled ticks within its band, to 1 pt
_BAND_OVERLAP = 0.5    # graphs found over each other: by half the smaller or more (w11093-031)


def _label_span(a: Axis) -> tuple[float, float] | None:
    """The stretch of a y axis its labelled ticks cover, or None for fewer
    than two labels."""
    ps = [c for (c, _v), _tx in a.get("labels") or ()]
    return (min(ps), max(ps)) if len(ps) >= 2 else None


def stacked_band_graphs(s: GraphSearch) -> None:
    """Stacked panels in one frame (w11093-031: three series over 1890 to
    2003 on one x axis, the frame divided by two full-width rules, the
    scales written right, left, right in turn - 0 ... 6, 0 ... 12, 0 ...
    12): graphs on one x axis, with no second scale, whose y scales (two or
    more, each with two labels or more, standing on the frame's left or
    right side) are labelled over stretches that do not overlap, in a frame
    cut by dark horizontal rules (each across 90% of the width between the
    sides) into as many bands, each scale's labels within one band of its
    own (to 1 pt), two of the graphs found overlapping by half the smaller
    or more (one over another's band, as w11093-031's, not lattice panels
    each framed apart): a graph for each band, its plot the band, read on its
    scale.  The graphs they replace go; the graphs in reading order."""
    groups: dict[int, list[GraphGeometry]] = {}
    for g in s.graphs:
        if "y2" in g or "x2" in g or g["y"]["map"]["kind"] not in ("linear", "log"):
            continue
        groups.setdefault(id(g["x"]), []).append(g)
    lines = s.page.axis_facts.dark_lines[0]
    for gs in groups.values():
        if len(gs) < 2:
            continue
        # (only plots found overlapping, one over the bands of the others:
        # lattice panels, each a frame of its own, are found apart -
        # lattice-panels)
        if not any(overlap_area(a["rect"], b["rect"]) > _BAND_OVERLAP * min(rect_area(a["rect"]), rect_area(b["rect"]))
                   for i, a in enumerate(gs) for b in gs[i + 1:]):
            continue
        xa = gs[0]["x"]
        axes: dict[int, Axis] = {}
        for g in gs:
            axes.setdefault(id(g["y"]), g["y"])
        spans = [(sp, a) for a in axes.values() if (sp := _label_span(a)) is not None]
        if len(spans) < 2 or len(spans) != len(axes):
            continue
        spans.sort(key=lambda r: r[0][0])
        if any(b[0][0] < a[0][1] - _BAND_TOL_PT for a, b in zip(spans, spans[1:])):
            continue                        # (scales overlapping: not stacked)
        left = min(a["pos"] for a in axes.values())
        right = max(a["pos"] for a in axes.values())
        if right - left <= 0 or any(min(abs(a["pos"] - left), abs(a["pos"] - right)) > _BAND_TOL_PT
                                    for a in axes.values()):
            continue
        base, top = xa["pos"], max(a["hi"] for a in axes.values())
        rules = sorted({round(pp, 3) for lo, hi, pp in lines
                        if base + _BAND_TOL_PT < pp < top - _BAND_TOL_PT and
                        min(hi, right) - max(lo, left) >= _BAND_RULE_FRAC * (right - left)})
        cuts = [base] + rules + [top]
        if len(cuts) - 1 != len(spans):
            continue
        bands = list(zip(cuts, cuts[1:]))
        if not all(lo - _BAND_TOL_PT <= sp[0] and sp[1] <= hi + _BAND_TOL_PT
                   for (lo, hi), (sp, _a) in zip(bands, spans)):
            continue
        mine = {id(g) for g in gs}
        s.graphs = [g for g in s.graphs if id(g) not in mine]
        for (lo, hi), (_sp, a) in zip(bands, spans):
            ya = axis_copy(a, lo=lo, hi=hi)
            s.graphs.append({"x": xa, "y": ya, "rect": (xa["lo"], lo, xa["hi"], hi),
                             "made_by": "stacked_band_graphs"})
        s.graphs = order_graphs(s.graphs)       # (reading order: the top band first)
