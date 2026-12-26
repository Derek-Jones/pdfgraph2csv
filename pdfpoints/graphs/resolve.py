"""The last graph step: the graphs the steps propose, made one consistent
set.

The graph steps (GRAPH_STEPS) each propose graphs: pairs of axes, panels,
twins, broken axes, facet grids.  Each proposal is scored on its evidence -
how many labels its scales read, how well its labels fit its scales, whether
a plot box (graphs.plotboxes) fits its rect, how many ticks its axes have -
and the resolver keeps a set in which

* no two graphs are the same pair of axes;
* no two plots are one plot read twice (each over 80% of the other,
  neither a panel grid's cell, an inset, or a second scale's graph);

keeping the better-scored of each conflicting pair.  The steps converted
to proposers (same_plot_graphs, broken_axis_graphs, twin_graphs) put
their alternatives through the same `settle`, ranked by their own
preference.  Every decision is
recorded with its margin (the score difference over the larger score) on
the graph kept ("checks": "kept over a rival by 12%"), so that a choice
that nearly went the other way is seen in the record of why each graph
exists; a margin under 10% is a fragile choice.
"""

from __future__ import annotations

import math
from typing import Any, Callable, NamedTuple, cast

from ..geometry import covered_share
from ..model import Axis, GraphGeometry
from ..model.basic import resolve_named_tuple
from .figures import grouped, page_figures
from .plotboxes import PlotBox

_SAME_PLOT_FRAC = 0.8     # one plot read twice: each covers over 80% of the other
_LABELS_CAP = 10          # labels count up to 10 a scale
_W_LABELS = 1.0           # score: each label read (up to 10 a scale)
_W_FIT = 5.0              # labels on their scale (1 a scale when exact, 0 at 10% off)
_W_BOX = 5.0              # a plot box fits the rect
_W_TICKS = 0.2            # each tick (up to 10 a scale)
_FIT_OFF = 0.1            # (labels 10% of their range off their scale score no fit)
_FRAGILE = 0.1            # a decision with a margin under 10% is fragile


class Proposal(NamedTuple):
    """One alternative a graph step puts forward: the graphs it takes
    (`parts`, by id), and either the graph it makes of them (`made`: a
    join, put where its first part was) or None (a keep: the parts stay as
    they are, and a part no accepted keep takes is dropped).  `rank` is the
    step's own order of preference (lower first); `why` names what it is
    ("the same plot", "a broken y axis")."""
    step: str
    why: str
    parts: tuple[int, ...]
    made: GraphGeometry | None
    rank: tuple[float, ...]


resolve_named_tuple(Proposal, globals())


class Decision(NamedTuple):
    """A conflict decided: the graph kept (made by the accepted proposal,
    or its part), the rival it beat (a graph dropped, or the graph a
    rejected join would have made), why they conflict, the step whose
    proposals they were, and the margin of the evidence scores (the
    difference over the larger; negative when the step's preference went
    against the evidence)."""
    kept: GraphGeometry
    dropped: GraphGeometry
    why: str
    margin: float
    step: str
    beat_by: str = ""        # what the accepted rival was (its why)
    same_first: bool = False  # the rival and the rejected proposal share their first part


resolve_named_tuple(Decision, globals())


Clash = Callable[[Proposal, Proposal], bool]


def _result(p: Proposal, by_id: dict[int, GraphGeometry]) -> GraphGeometry:
    return p.made if p.made is not None else by_id[p.parts[0]]


def settle(graphs: list[GraphGeometry], proposals: list[Proposal],
           clash: Clash | None = None, in_place: bool = False) -> tuple[list[GraphGeometry], list[Decision]]:
    """The resolver's one way of choosing: the proposals taken in their
    rank order (stable), each accepted unless it shares a part with one
    accepted already or `clash`es with it; then the graphs rebuilt - each
    accepted join's graph in place of its first part, its other parts
    gone; a graph that only rejected keeps name dropped; every other graph
    as it was, in its place.  Each rejection is a Decision against the
    accepted proposal it lost to, with the margin of their evidence
    scores (score).  `in_place`: a join's graph is written into its first
    part, which stays the same object (a step that always edited its
    graphs: twin_graphs)."""
    by_id = {id(g): g for g in graphs}
    accepted: list[Proposal] = []
    used: set[int] = set()
    decisions: list[Decision] = []
    kept_ids: set[int] = set()
    named: set[int] = set()
    for p in sorted(proposals, key=lambda q: q.rank):
        if p.made is None:
            named.update(p.parts)
        rival = next((q for q in accepted if used.intersection(p.parts) and set(q.parts) & set(p.parts)
                      or clash is not None and clash(p, q)), None)
        if rival is not None:
            kept, lost = _result(rival, by_id), _result(p, by_id)
            sk, sl = score(kept), score(lost)
            decisions.append(Decision(kept, lost, p.why, (sk - sl) / max(abs(sk), abs(sl), 1e-9), p.step,
                                      rival.why, rival.parts[0] == p.parts[0]))
            continue
        accepted.append(p)
        used.update(p.parts)
        if p.made is None:
            kept_ids.update(p.parts)
    made_at = {p.parts[0]: p.made for p in accepted if p.made is not None}
    gone = {i for p in accepted if p.made is not None for i in p.parts[1:]}
    out: list[GraphGeometry] = []
    moved: dict[int, GraphGeometry] = {}
    for g in graphs:
        i = id(g)
        if i in made_at:
            m = made_at[i]
            assert m is not None
            if in_place:
                raw = cast("dict[str, Any]", g)    # (a TypedDict has no clear)
                raw.clear()
                raw.update(m)
                moved[id(m)] = g
                m = g
            out.append(m)
        elif i in gone or (i in named and i not in kept_ids):
            continue
        else:
            out.append(g)
    if moved:
        decisions = [d._replace(kept=moved.get(id(d.kept), d.kept)) for d in decisions]
    return out, decisions


def _fit_score(a: Axis) -> float:
    """1 when an axis's labels sit on its scale, falling to 0 when the
    largest residual is a tenth of their range; 1 for category axes."""
    m = a.get("map")
    if m is None or m["kind"] == "nominal" or not m.get("range"):
        return 1.0
    frac = m.get("resid", 0.0) / abs(m["range"])
    return max(0.0, 1.0 - frac / _FIT_OFF) if math.isfinite(frac) else 0.0


def score(g: GraphGeometry) -> float:
    """A proposal's score from its evidence (see the module's notes)."""
    s = 0.0
    for a in (g["x"], g["y"]):
        s += _W_LABELS * min(len(a.get("labels") or ()), _LABELS_CAP)
        s += _W_FIT * _fit_score(a)
        s += _W_TICKS * min(len(a.get("tick_pos") or ()), _LABELS_CAP)
    if g.get("plot_box"):
        s += _W_BOX
    return s


def resolve(graphs: list[GraphGeometry], boxes: list[PlotBox] | None = None) -> tuple[list[GraphGeometry], list[Decision]]:
    """The proposals made consistent (see the module's notes): the graphs
    kept, in their order, and the decisions taken.  Each graph is a keep
    proposal ranked by its score (settle)."""
    if len(graphs) < 2:
        return graphs, []
    figures = page_figures(graphs)
    exempt = {id(graphs[i]) for i in
              grouped(figures, "panel_grid") | grouped(figures, "inset") | grouped(figures, "twin_scale")}
    by_id = {id(g): g for g in graphs}
    props = [Proposal("resolve_graphs", "", (id(g),), None, (-score(g),)) for g in graphs]

    def clash(p: Proposal, q: Proposal) -> bool:
        gp, gq = by_id[p.parts[0]], by_id[q.parts[0]]
        return why_clash(gp, gq, exempt) != ""

    kept, decisions = settle(graphs, props, clash)
    return kept, [d._replace(why=why_clash(d.kept, d.dropped, exempt)) for d in decisions]


def why_clash(a: GraphGeometry, b: GraphGeometry, exempt: set[int]) -> str:
    """Why two graphs cannot both stand: "the same axes", "the same plot"
    (each over 80% of the other, neither exempt: a panel grid's cell, an
    inset, a second scale's graph), or ""."""
    if a["x"] is b["x"] and a["y"] is b["y"]:
        return "the same axes"
    if id(a) not in exempt and id(b) not in exempt and \
            min(covered_share(a["rect"], b["rect"]), covered_share(b["rect"], a["rect"])) > _SAME_PLOT_FRAC:
        return "the same plot"
    return ""


def note_decisions(decisions: list[Decision]) -> None:
    """Record each decision on the graph kept ("checks"): the rival it was
    kept over and the margin; "(fragile)" under 10%, "(against the
    evidence)" when the step's preference beat a better-scored rival."""
    for d in decisions:
        g = d.kept
        if d.margin < 0:
            tag = " (against the evidence)"
        elif d.margin < _FRAGILE:
            tag = " (fragile)"
        else:
            tag = ""
        by = "" if d.step == "resolve_graphs" else f" ({d.step})"
        g["checks"] = g.get("checks", []) + [f"kept over a rival on {d.why}{by} by {100 * abs(d.margin):.0f}%{tag}"]
