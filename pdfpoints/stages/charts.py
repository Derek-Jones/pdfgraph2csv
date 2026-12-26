"""The chart rules: once the graphs are described, the points that are not
marker symbols - bars, line vertices, bands, box plots ... (charts.
assemble's CHART_STEPS, graph by graph), heat-map tiles valued by their
colour bar, and capped error bars standing alone - added to a page's
symbols as a rule chain (rules.py), so that they are traced, counted and
watched the way the filter rules are.
"""

from __future__ import annotations

from ..charts.assemble import add_bars_and_lines
from ..charts.eligible import reportable
from ..charts.errbars import lone_capped_bars
from ..charts.heat_tiles import add_heat_tiles, add_number_cells
from ..charts.tick_names import numbers_at_points
from ..graphs import graph_for_symbol
from ..model import CHECKING, GraphOut, Symbol, check_step
from ..observe import changes, found
from ..parts import parts_of
from ..rules import ChartContext, Rule


def bars_and_lines(symbols: list[Symbol], ctx: ChartContext) -> list[Symbol]:
    """Graphs without marker symbols give their bars, or failing that the
    vertices of their data lines (charts.assemble.add_bars_and_lines: each
    of its steps tells the page's observers its own effect); the names of
    the lines from their legends go to ctx.line_names."""
    graphs, opts, page = ctx.graphs, ctx.opts, ctx.page

    def can_report(s: Symbol, g: GraphOut, d: float) -> bool:
        return reportable(graphs, s, g, d, opts, page=page)
    ctx.line_names = add_bars_and_lines(graphs, symbols, ctx.it.paths, ctx.texts, can_report, page=page)
    page.index.changed(symbols)
    if CHECKING:
        check_step("bars and lines", symbols=symbols, described=graphs)
    return symbols


def heat_tiles(symbols: list[Symbol], ctx: ChartContext) -> list[Symbol]:
    """Heat maps: a point per tile, valued by the colour bar beside it
    (charts.heat_tiles.add_heat_tiles)."""
    it = ctx.it
    # (told here, not by the chain: the tiles before the colour bars)
    with changes(ctx.page, symbols, "heat_tiles"):
        add_heat_tiles(ctx.graphs, symbols, it.paths, it.colour_strips, ctx.texts, it.pictures,
                       parts_of(ctx.page))
        add_number_cells(ctx.graphs, symbols, ctx.texts, it.paths)
    ctx.page.index.changed(symbols)
    found(ctx.page, "colour bars", strips=it.colour_strips, texts=ctx.texts)
    if CHECKING:
        check_step("heat tiles", symbols=symbols)
    return symbols


def capped_bars(symbols: list[Symbol], ctx: ChartContext) -> list[Symbol]:
    """Capped error bars with no marker: a group's mean (an "H" on its
    side; charts.errbars.lone_capped_bars)."""
    graphs, page = ctx.graphs, ctx.page
    symbols += lone_capped_bars(graphs, symbols, ctx.it.paths, lambda s: graph_for_symbol(graphs, s, page=page)[1],
                                page=page)
    return symbols


def tick_names(symbols: list[Symbol], ctx: ChartContext) -> list[Symbol]:
    """Numbers that fit no scale, every point at one of them, made category
    names (charts.tick_names.numbers_at_points)."""
    numbers_at_points(ctx.graphs, symbols)
    return symbols


CHART_RULES: list[Rule[ChartContext]] = [
    Rule("bars_and_lines", bars_and_lines, told=None),
    Rule("heat_tiles", heat_tiles, told=None),
    Rule("lone_capped_bars", capped_bars, told="lone_capped_bars", level=2),
    Rule("tick_names", tick_names, told=None),
]
