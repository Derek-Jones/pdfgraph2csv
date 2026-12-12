"""One plot found twice; the dark frame lines of panels.  (The panels of
small multiples, framed or drawn open between a column's x axis and a
row's y axis, are R's habit: producers/habits/r.py.)
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..geometry import (
    axis_aligned,
    merge_collinear,
    overlap_area,
    rect_area,
    straight_segments,
)
from ..model import GraphGeometry, Line, Path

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
        return sum(g[k]["map"].get("n", 0) for k in ("x", "y"))
    by_id = {id(g): g for g in graphs}
    props = [Proposal("same_plot_graphs", "the same plot", (id(g),), None, (-labels(g), k))
             for k, g in enumerate(graphs)]

    def clash(p: Proposal, q: Proposal) -> bool:
        g, o = by_id[p.parts[0]], by_id[q.parts[0]]
        a = rect_area(g["rect"])
        return a > 0 and overlap_area(g["rect"], o["rect"]) >= _SAME_PLOT * max(a, rect_area(o["rect"]))
    return props, clash


_DARK_SUM = 1.5  # a dark line: channels sum under 1.5


def dark_frame_lines(paths: list[Path]) -> tuple[list[Line], list[Line]]:
    """Merged dark horizontal and vertical stroked lines (frames, borders)."""
    hs, vs = [], []
    for p in paths:
        if not p.stroke or sum(p.stroke_rgb or (0, 0, 0)) >= _DARK_SUM:
            continue
        for a, b in straight_segments(p.subpaths):
            aa = axis_aligned(a, b)
            if aa:
                (hs if aa[0] == "h" else vs).append(aa[1:])
    return merge_collinear(hs), merge_collinear(vs)


