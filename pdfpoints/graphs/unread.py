"""Graphs one of whose axes cannot be read: a numeric axis and, meeting it
at the plot's corner, a row of ticks with no labels that can be read (an
axis line kept as bare: axes.build).  The unread axis reads every place as
unknown, written NA (the user asked for this: a signal of a problem in the
drawing or in pdfgraph2csv); output.rows keeps such a graph only when it
is a scatter plot of more than four points.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING

from ..model import (
    Axis,
    BareAxis,
    GraphGeometry,
    LinearMap,
    ScaleTicks,
    axis_copy,
    new_axis,
)
from .lookup import order_graphs
from .pairing import on_grid_lines

if TYPE_CHECKING:
    from . import GraphSearch

_CORNER_PT = 1.5          # the two axes meet at a corner within 1.5 pt (mpl-combo-unread-y)
_CORNER_FRAC = 0.02       # or 2% of the shorter axis
_UNREAD_TICKS_MIN = 3     # the bare axis has 3 ticks or more
_UNREAD_SCALE_MIN = 3     # the read axis is fitted to 3 labels or more


def unread_axis(bare: BareAxis) -> Axis:
    """An axis for a bare row of ticks (page.axis_facts.bare_axes): every
    place unknown (a linear map with no coefficients, NaN)."""
    m = LinearMap(kind="linear", a=math.nan, b=math.nan, n=0, resid=0.0, range=0.0)
    return new_axis({"orient": bare["orient"], "lo": bare["lo"], "hi": bare["hi"], "pos": bare["pos"],
                     "has_line": True, "map": m, "ticks": ScaleTicks([], [], []), "labels": [],
                     "tick_pos": list(bare["tick_pos"]), "tick_len": bare["tick_len"] or 0.0,
                     "unread": True})


def _meets(a: Axis, bare: BareAxis) -> bool:
    """Do numeric axis a and bare axis `bare` (of the other direction) meet
    at a corner: each one's line ending on the other's?"""
    # (or a tick length and that: an axis's extent may take in the other's
    # ticks, pointing out past the corner)
    tick = max(a.get("tick_len") or 0.0, bare["tick_len"] or 0.0)
    tol = max(_CORNER_PT, _CORNER_FRAC * min(a["hi"] - a["lo"], bare["hi"] - bare["lo"])) + tick
    return min(abs(bare["pos"] - a["lo"]), abs(bare["pos"] - a["hi"])) <= tol and \
        min(abs(a["pos"] - bare["lo"]), abs(a["pos"] - bare["hi"])) <= tol


_SAME_TICK_PT = 0.5     # ticks of a panel at another's ticks: within 0.5 pt (Complex_networks_Principles_methods_apps-363)
_SAME_TICKS_FRAC = 0.8  # 80% of them or more


def _same_ticks_scale(bare: BareAxis, axes: list[Axis]) -> Axis | None:
    """The scale of a bare row of ticks when a read axis of its direction
    and extent (ends within half a tick spacing) has its ticks at the
    same places (80% of its labelled ticks among the row's, within 0.5 pt): a panel stacked on
    another's scale, labelled under the bottom one only - Complex_networks_
    Principles_methods_apps-363's two panels on one x scale.  A copy of
    that axis on the bare line, shared; else None."""
    tp = sorted(bare["tick_pos"])
    if len(tp) < 2:
        return None
    step = min(b - a for a, b in zip(tp, tp[1:]) if b > a) if any(b > a for a, b in zip(tp, tp[1:])) else 0.0
    for a in axes:
        m = a.get("map")
        if a["orient"] != bare["orient"] or m is None or m["kind"] == "nominal" or a.get("unread") or \
                abs(a["lo"] - bare["lo"]) > step / 2 or abs(a["hi"] - bare["hi"]) > step / 2:
            continue
        theirs = a.get("tick_pos") or []
        # (its labelled ticks among the bare row's, which may hold minor
        # ticks as well)
        # (or on the even pitch of the row: its minor ticks only, the
        # major ones found apart - Complex_networks_Principles_methods_
        # apps-363's upper panel)

        def on_row(u: float) -> bool:
            if any(abs(t - u) <= _SAME_TICK_PT for t in tp):
                return True
            k = round((u - tp[0]) / step) if step > 0 else 0
            return step > 0 and abs(tp[0] + k * step - u) <= _SAME_TICK_PT and tp[0] - step / 2 <= u <= tp[-1] + step / 2
        if len(theirs) >= 2 and sum(1 for u in theirs if on_row(u)) >= _SAME_TICKS_FRAC * len(theirs):
            return axis_copy(a, pos=bare["pos"], labels=[], shared=True)
    return None


def unread_scale_graphs(s: GraphSearch) -> None:
    """A numeric axis in no graph, fitted to three labels or more, whose
    line meets at a corner a bare axis line of the other direction with
    three ticks or more and no graph over it: a graph whose other axis is
    unread (unread_axis), its values NA (mpl-combo-unread-y: a scatter plot
    whose y ticks carry no labels)."""
    used = {id(g[k]) for g in s.graphs for k in ("x", "y")}
    have = [g["rect"] for g in s.graphs]
    before = len(have)
    bares = s.page.axis_facts.bare_axes
    for a in s.axes:
        m = a.get("map")
        if id(a) in used or not a.get("has_line") or m is None or m["kind"] == "nominal" or \
                m.get("n", 0) < _UNREAD_SCALE_MIN:
            continue
        for b in bares:
            if b["orient"] == a["orient"] or len(b["tick_pos"]) < _UNREAD_TICKS_MIN or not _meets(a, b):
                continue
            other = _same_ticks_scale(b, s.axes) or unread_axis(b)
            xa, ya = (a, other) if a["orient"] == "x" else (other, a)
            rect = (xa["lo"], ya["lo"], xa["hi"], ya["hi"])
            if any(r[0] < rect[2] and rect[0] < r[2] and r[1] < rect[3] and rect[1] < r[3] for r in have):
                continue
            # (as far as its grid lines run, as the panel under it - pdf-
            # stress seed 20's 7549621eb875)
            g: GraphGeometry = {"x": xa, "y": ya, "rect": on_grid_lines(rect, xa, ya, s.page)}
            s.graphs.append(g)
            have.append(rect)
            used.add(id(a))
            break
    if len(have) > before:
        s.graphs = order_graphs(s.graphs)       # (reading order: the upper panel first)
