"""Building graphs: x and y axes paired into plot boxes, and the graphs
looked up once built.

The steps of building graphs (GRAPH_STEPS) run in order on one search
(GraphSearch), each changing its pairs of axes or its graphs:

  strip_sides       an axis set off from its plot by a facet strip moved to
                    the plot's side (pairing.py)
  lined_axes        axes with lines preferred (pairing.py)
  corner_pairs      axes meeting at corners; an axis borrowed along a row
                    or column when it shares the scale (pairing.py)
  stacked_panels    stacked panels on the bottom one's x axis (sharing.py)
  row_panels        a row of panels on the first one's y axis (sharing.py)
  crossing_pairs    axes crossing inside the plot (pairing.py)
  pair_graphs       each pair a graph with its plot box (pairing.py)
  twin_graphs       one plot with two scales joined; reading order (twins.py)
  stacked_band_graphs  one frame divided into bands, a scale each (bands.py)
  panel_graphs      panels of small multiples, framed or open (shared_panels.py)
  same_plot_graphs  one plot found twice (panels.py)
  broken_axis_graphs  two stretches of one broken axis joined (broken.py)
  facet_graphs      the cells of facet grids, named by their strips (facets.py)
  row_scale_graphs  small multiples on one y scale (sharing.py)
  frame_twin_graphs  a frame beside a graph, of its size, on its scales (sharing.py)
  strip_cell_graphs  a frame under a strip, on its column's and row's scales (sharing.py)
  grid_cell_graphs  a grid's cell with no labels of its own (sharing.py)
  twin_rows         a row of panels on two scales, labelled at its ends (twins.py)
  no_table_graphs   tables and text are no graphs (nongraphs.py)
  resolve_graphs    the proposals made one consistent set (resolve.py)

same_plot_graphs, broken_axis_graphs and twin_graphs propose alternatives
that the resolver settles (resolve.settle), each rejection noted on the
graph kept; resolve_graphs, last, settles the whole set.  The plot boxes
(plotboxes.py), found before any pairing, are evidence in corner_pairs and
panel_graphs.  `--debug` reports the axes, pairs and graphs after each step
that changes them.  lookup.py answers questions about the graphs once built: reading
order, turned graphs, plot backgrounds, the graph of a symbol.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING, Callable

from ..geometry import fmt_rect
from ..model import Axis, Box, GraphGeometry, Path, Text, check_step
from ..rules import PlugPoint, Step, note_made_by, run_steps
from .bands import stacked_band_graphs
from .broken import broken_axis_graphs
from .facets import facet_graphs
from .invariants import strict_problems
from .lookup import GraphLocator as GraphLocator
from .lookup import clip_graph as clip_graph
from .lookup import graph_for_symbol as graph_for_symbol
from .lookup import graph_locator as graph_locator
from .lookup import graph_rotation as graph_rotation
from .lookup import graphs_at as graphs_at
from .lookup import nearest_to_frame as nearest_to_frame
from .lookup import set_graph_backgrounds as set_graph_backgrounds
from .pairing import corner_pairs, crossing_pairs, lined_axes, pair_graphs, strip_sides
from .panels import same_plot_graphs
from .plotboxes import find_plot_boxes, match_plot_boxes
from .shared_panels import panel_graphs
from .sharing import (
    frame_twin_graphs,
    grid_cell_graphs,
    row_panels,
    row_scale_graphs,
    stacked_panels,
    strip_cell_graphs,
)
from .twins import twin_graphs, twin_rows
from .unread import unread_scale_graphs

if TYPE_CHECKING:
    from ..page import Page


class GraphSearch:
    """What the steps of building graphs share on one page: the axes found,
    the x and y axes taken for pairing (`xs`, `ys`), the pairs chosen so far
    (`pairs`: (index into xs, index into ys)), and the graphs made from them
    (`graphs`: {'x': axis, 'y': axis, 'rect': plot box})."""

    def __init__(self, axes: list[Axis], paths: list[Path], texts: list[Text], boxes: list[Box], debug: bool, *, page: Page) -> None:
        self.axes, self.paths, self.texts, self.boxes, self.debug, self.page = \
            axes, paths, texts, boxes, debug, page
        self.xs = [a for a in axes if a["orient"] == "x"]
        self.ys = [a for a in axes if a["orient"] == "y"]
        self.pairs: set[tuple[int, int]] = set()
        self.pair_by: dict[tuple[int, int], str] = {}        # pair -> the step that chose it
        self.graphs: list[GraphGeometry] = []
        # the regions that look like plots, found from the drawing before
        # any pairing (graphs.plotboxes)
        self.plot_boxes = find_plot_boxes(paths, page)


def resolve_graphs(s: GraphSearch) -> None:
    """The graphs the steps proposed made one consistent set: no two the
    same pair of axes, no plot read twice; of each conflicting pair the
    better-scored kept, the decision and its margin noted on it
    (graphs.resolve)."""
    from .resolve import note_decisions, resolve
    for g in s.graphs:
        # (the plot box each fits: evidence for the scores)
        g.pop("plot_box", None)
        g.pop("plot_reach", None)
    match_plot_boxes(s.graphs, s.plot_boxes, checks=False)
    kept, decisions = resolve(s.graphs, s.plot_boxes)
    if s.debug:
        for d in decisions:
            print(f"[debug] page {s.page.number} resolve: kept {fmt_rect(d.kept['rect'])} over "
                  f"{fmt_rect(d.dropped['rect'])} ({d.why}), margin {100 * d.margin:.0f}%", file=sys.stderr)
    if decisions:
        note_decisions(decisions)
        s.graphs = kept


def no_table_graphs(s: GraphSearch) -> None:
    """Candidates that are tables or text, not graphs, go
    (nongraphs.drop_tables)."""
    from .nongraphs import drop_tables
    s.graphs = drop_tables(s.graphs, s.texts, s.debug, s.boxes, s.paths, page=s.page)


# the steps of building graphs, in order (each sees what those before made)
GraphStep = Step[Callable[[GraphSearch], None]]
GRAPH_STEPS: PlugPoint[GraphStep] = PlugPoint("GRAPH_STEPS", [Step(f.__name__, f, f.__doc__) for f in (
    strip_sides, lined_axes, corner_pairs, stacked_panels, row_panels, crossing_pairs, pair_graphs, twin_graphs, panel_graphs,
    stacked_band_graphs, same_plot_graphs, broken_axis_graphs, facet_graphs, row_scale_graphs, frame_twin_graphs, strip_cell_graphs, grid_cell_graphs, twin_rows, unread_scale_graphs,
    no_table_graphs,
    resolve_graphs)])


def build_page_graphs(axes: list[Axis], paths: list[Path], texts: list[Text], boxes: list[Box], debug: bool = False, *,
                      page: Page) -> list[GraphGeometry]:
    """The graphs of a page from its axes: the steps of GRAPH_STEPS run in
    order on one search (GraphSearch).  `--debug` reports the pairs and
    graphs after each step that changes them."""
    s = GraphSearch(axes, paths, texts, boxes, debug, page=page)

    def held(_st: GraphStep) -> tuple[tuple[int, int, int, int], set[tuple[int, int]], set[int]]:
        return (len(s.xs), len(s.ys), len(s.pairs), len(s.graphs)), set(s.pairs), {id(g) for g in s.graphs}

    def checked(where: str, _held: object) -> None:
        check_step(where, graphs=s.graphs)
        broken = strict_problems(s.graphs)
        if broken:
            raise ValueError(f"page {page.number} {where}: " + "; ".join(broken))

    def noted(step: GraphStep, was: tuple[tuple[int, int, int, int], set[tuple[int, int]], set[int]], _r: None) -> bool:
        # (the record of why each graph exists: the step that chose each
        # pair, then those that made or remade each graph)
        before, pairs, graphs = was
        for p in s.pairs - pairs:
            s.pair_by[p] = step.name
        note_made_by(s.graphs, graphs, step.name, extend=step.name != "pair_graphs")
        after = (len(s.xs), len(s.ys), len(s.pairs), len(s.graphs))
        if debug and after != before:
            print(f"[debug] page {page.number} graphs {step.name}: axes {before[0]}+{before[1]} -> {after[0]}+{after[1]}, pairs {before[2]} -> {after[2]}, graphs {before[3]} -> {after[3]}", file=sys.stderr)
        return False
    run_steps(GRAPH_STEPS, lambda st: st.run(s), where="graph step", before=held, after=noted, check=checked)
    # (each graph matched with the plot box its rect fits; a rect well
    # short of its box is a check - graphs.plotboxes)
    match_plot_boxes(s.graphs, s.plot_boxes)
    return s.graphs
