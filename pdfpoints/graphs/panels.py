"""One plot found twice; the dark frame lines of panels.  (The panels of
small multiples, framed or drawn open between a column's x axis and a
row's y axis, are shared_panels.py's.)
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..geometry import (
    axis_aligned,
    exact_sum,
    merge_collinear,
    overlap_area,
    rect_area,
    straight_segments,
)
from ..model import GraphGeometry, Line, Path, is_nominal

if TYPE_CHECKING:
    from . import GraphSearch
    from .resolve import Clash, Proposal


def same_plot_graphs(s: GraphSearch) -> None:
    """One plot found twice: the graph with more labels stays
    (same_plot_proposals, settled by the resolver)."""
    from .resolve import note_decisions, settle
    props, clash = same_plot_proposals(s.graphs)
    s.graphs, decisions = settle(s.graphs, props, clash)
    note_decisions(decisions)


_OWN_SIDE_PT = 4.0  # an axis on the plot's own side, within 4 pt (ticks drawn outwards; a3d778b0cb00: 0)
_SAME_PLOT = 0.85  # graphs overlapping by 85% are one plot


def same_plot_proposals(graphs: list[GraphGeometry]) -> tuple[list[Proposal], Clash]:
    """Two graphs whose plot boxes overlap by 85% or more of each are one
    plot found twice (ArianeWuerbach-Phd-219: a trace plot's own axis, and
    the scale of the plot at the foot of its column borrowed along the
    shared iteration axis): each graph proposed kept, ranked by the labels
    its axes carry (more first; on a tie, the first), and two such graphs
    clash - the one with more labels stays."""
    from .resolve import Proposal

    def labels(g: GraphGeometry) -> int:
        return sum(g[k]["map"].get("n", 0) for k in ("x", "y"))  # whole numbers
    # (axes on the plot's own sides before one borrowed from the next panel
    # of its row or column, however many labels: pdf-stress seed 21's
    # a3d778b0cb00, a third column's own 40 ... 70 against 20 ... 90)
    def on_sides(g: GraphGeometry) -> int:
        r = g["rect"]
        at = ((g["x"], (r[1], r[3])), (g["y"], (r[0], r[2])))
        return sum(1 for a, sides in at if a.get("labels") and min(abs(a["pos"] - q) for q in sides) <= _OWN_SIDE_PT)

    def own(g: GraphGeometry) -> int:
        # (number scales only: 3030207.3030221-007's tables of cells, their
        # columns named over and under them, go by their labels)
        if is_nominal(g["x"]) or is_nominal(g["y"]):
            return 2
        return on_sides(g)
    by_id = {id(g): g for g in graphs}
    # (as many labels: the axes on the plot's sides before a colour bar's
    # beside it - pdf-stress seed 13's 93e3993a4212, six rows, six numbers)
    props = [Proposal("same_plot_graphs", "the same plot", (id(g),), None, (-own(g), -labels(g), -on_sides(g), k))
             for k, g in enumerate(graphs)]

    def clash(p: Proposal, q: Proposal) -> bool:
        g, o = by_id[p.parts[0]], by_id[q.parts[0]]
        a = rect_area(g["rect"])
        return a > 0 and overlap_area(g["rect"], o["rect"]) >= _SAME_PLOT * max(a, rect_area(o["rect"]))
    return props, clash


_DARK_SUM = 1.5  # a dark line: channels sum under 1.5


def dark_frame_lines(paths: list[Path]) -> tuple[list[Line], list[Line]]:
    """Merged dark horizontal and vertical stroked lines (frames, borders)."""
    hs: list[tuple[float, float, float]]
    vs: list[tuple[float, float, float]]
    hs, vs = [], []
    for p in paths:
        if not p.stroke or exact_sum(p.stroke_rgb or (0, 0, 0)) >= _DARK_SUM:
            continue
        for a, b in straight_segments(p.subpaths):
            aa = axis_aligned(a, b)
            if aa:
                (hs if aa[0] == "h" else vs).append(aa[1:])
    return merge_collinear(hs), merge_collinear(vs)


