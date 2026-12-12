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

from ..model import Axis, BareAxis, GraphGeometry, LinearMap, ScaleTicks, new_axis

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


def unread_scale_graphs(s: GraphSearch) -> None:
    """A numeric axis in no graph, fitted to three labels or more, whose
    line meets at a corner a bare axis line of the other direction with
    three ticks or more and no graph over it: a graph whose other axis is
    unread (unread_axis), its values NA (mpl-combo-unread-y: a scatter plot
    whose y ticks carry no labels)."""
    used = {id(g[k]) for g in s.graphs for k in ("x", "y")}
    have = [g["rect"] for g in s.graphs]
    bares = s.page.axis_facts.bare_axes
    for a in s.axes:
        m = a.get("map")
        if id(a) in used or not a.get("has_line") or m is None or m["kind"] == "nominal" or \
                m.get("n", 0) < _UNREAD_SCALE_MIN:
            continue
        for b in bares:
            if b["orient"] == a["orient"] or len(b["tick_pos"]) < _UNREAD_TICKS_MIN or not _meets(a, b):
                continue
            xa, ya = (a, unread_axis(b)) if a["orient"] == "x" else (unread_axis(b), a)
            rect = (xa["lo"], ya["lo"], xa["hi"], ya["hi"])
            if any(r[0] < rect[2] and rect[0] < r[2] and r[1] < rect[3] and rect[1] < r[3] for r in have):
                continue
            g: GraphGeometry = {"x": xa, "y": ya, "rect": rect}
            s.graphs.append(g)
            have.append(rect)
            used.add(id(a))
            break
