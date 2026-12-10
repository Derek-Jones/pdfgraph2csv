"""Building graphs: x and y axes paired into plot boxes, and the graphs
looked up once built.

The steps of building graphs (GRAPH_STEPS) run in order on one search
(GraphSearch), each changing its pairs of axes or its graphs:

  lined_axes        axes with lines preferred (pairing.py)
  corner_pairs      axes meeting at corners; an axis borrowed along a row
                    or column when it shares the scale (pairing.py)
  stacked_panels    stacked panels on the bottom one's x axis (sharing.py)
  row_panels        a row of panels on the first one's y axis (sharing.py)
  crossing_pairs    axes crossing inside the plot (pairing.py)
  pair_graphs       each pair a graph with its plot box (pairing.py)
  twin_graphs       one plot with two scales joined; reading order (twins.py)
  panel_graphs      panels of small multiples, framed or open (panels.py)
  same_plot_graphs  one plot found twice (panels.py)
  facet_graphs      the cells of facet grids, named by their strips (facets.py)
  row_scale_graphs  small multiples on one y scale (sharing.py)
  grid_cell_graphs  a grid's cell with no labels of its own (sharing.py)
  no_table_graphs   tables and text are no graphs (nongraphs.py)

`--debug` reports the axes, pairs and graphs after each step that changes
them.  lookup.py answers questions about the graphs once built: reading
order, turned graphs, plot backgrounds, the graph of a symbol.
"""

from __future__ import annotations

import sys
from typing import TYPE_CHECKING, Any, Callable

from ..model import CHECKING, Axis, Box, GraphGeometry, Path, Text, check_step
from .broken import broken_axis_graphs
from .facets import facet_graphs
from .lookup import GraphLocator as GraphLocator
from .lookup import clip_graph as clip_graph
from .lookup import graph_for_symbol as graph_for_symbol
from .lookup import graph_locator as graph_locator
from .lookup import graph_rotation as graph_rotation
from .lookup import graphs_at as graphs_at
from .lookup import nearest_to_frame as nearest_to_frame
from .lookup import set_graph_backgrounds as set_graph_backgrounds
from .pairing import corner_pairs, crossing_pairs, lined_axes, pair_graphs
from .panels import panel_graphs, same_plot_graphs
from .sharing import grid_cell_graphs, row_panels, row_scale_graphs, stacked_panels
from .twins import twin_graphs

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
        self.pairs = set()
        self.pair_by = {}        # pair -> the step that chose it
        self.graphs = []


def no_table_graphs(s: GraphSearch) -> None:
    """Candidates that are tables or text, not graphs, go
    (nongraphs.drop_tables)."""
    from .nongraphs import drop_tables
    s.graphs = drop_tables(s.graphs, s.texts, s.debug, s.boxes, s.paths, page=s.page)


class GraphStep:
    """One step of building graphs: a name, a function that changes the
    search's pairs or graphs, and why it exists."""

    def __init__(self, name: str, run: Callable[..., Any], why: str | None) -> None:
        self.name, self.run, self.why = name, run, why


# the steps of building graphs, in order (each sees what those before made)
GRAPH_STEPS = [GraphStep(f.__name__, f, f.__doc__) for f in (
    lined_axes, corner_pairs, stacked_panels, row_panels, crossing_pairs, pair_graphs, twin_graphs,
    panel_graphs, same_plot_graphs, broken_axis_graphs, facet_graphs, row_scale_graphs, grid_cell_graphs, no_table_graphs)]


def build_page_graphs(axes: list[Axis], paths: list[Path], texts: list[Text], boxes: list[Box], debug: bool = False, *,
                      page: Page) -> list[GraphGeometry]:
    """The graphs of a page from its axes: the steps of GRAPH_STEPS run in
    order on one search (GraphSearch).  `--debug` reports the pairs and
    graphs after each step that changes them."""
    s = GraphSearch(axes, paths, texts, boxes, debug, page=page)
    for step in GRAPH_STEPS:
        before = (len(s.xs), len(s.ys), len(s.pairs), len(s.graphs))
        pairs = set(s.pairs)
        graphs = {id(g) for g in s.graphs}
        step.run(s)
        if CHECKING:
            check_step("graph step " + step.name, graphs=s.graphs)
        # (the record of why each graph exists: the step that chose each
        # pair, then those that made or remade each graph)
        for p in s.pairs - pairs:
            s.pair_by[p] = step.name
        for g in s.graphs:
            if id(g) in graphs:
                continue
            old = g.get("made_by")
            if not old:
                g["made_by"] = step.name
            elif not old.endswith(step.name) and step.name != "pair_graphs":
                g["made_by"] = old + " > " + step.name
        after = (len(s.xs), len(s.ys), len(s.pairs), len(s.graphs))
        if debug and after != before:
            print(f"[debug] page {page.number} graphs {step.name}: axes {before[0]}+{before[1]} -> {after[0]}+{after[1]}, pairs {before[2]} -> {after[2]}, graphs {before[3]} -> {after[3]}", file=sys.stderr)
    return s.graphs
